"""Ponto de entrada do piloto na rede do laboratório."""
import base64
import ipaddress
import json
import re
import secrets
import shutil
import sys
import threading
import time
import webbrowser
from http.server import ThreadingHTTPServer

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import servidor as app

BASE = app.BASE
endereco = BASE / "endereco.txt"
IP = endereco.read_text("utf-8-sig").strip() if endereco.exists() else "127.0.0.1"
REDE = None
PORTA = 8766
PASTA = BASE / "acessos"
DESTINO = BASE / "Alunos"


def gerar():
    """A chave de cada extensão é criada somente no computador do instrutor."""
    PASTA.mkdir(exist_ok=True)
    DESTINO.mkdir(exist_ok=True)
    ident = secrets.token_hex(16)
    segredo = AESGCM.generate_key(bit_length=256)
    pasta = DESTINO / ("HelpClass-" + ident[:8])
    shutil.copytree(BASE / "extensao", pasta)
    config = {"url": f"http://{IP}:{PORTA}", "id": ident,
              "segredo": base64.b64encode(segredo).decode("ascii")}
    manifesto = pasta / "manifest.json"
    dados = json.loads(manifesto.read_text("utf8"))
    dados["host_permissions"] = [f"http://{IP}/*"]
    manifesto.write_text(json.dumps(dados, ensure_ascii=False, indent=2), "utf8")
    (pasta / "config.js").write_text("const config = " + json.dumps(config) + ";\n", "utf8")
    (PASTA / ident).write_bytes(segredo)
    print("Extensao pronta para uma instalacao:", pasta, flush=True)
    return pasta


class Rede(ThreadingHTTPServer):
    request_queue_size = 32

    def verify_request(self, request, client_address):
        request.settimeout(6)
        return ipaddress.ip_address(client_address[0]) in REDE


class Aluno(app.Servidor):
    # Lista explícita de rotas. Nunca delegar requisições da rede para o painel.
    lock = threading.Lock()
    vistos = {}
    limites = {}

    def processar(self):
        if self.headers.get("Host") != "%s:%s" % self.server.server_address:
            raise app.Erro("Endereço inválido.", 403)
        if self.command == "GET" and self.path == "/teste":
            return self.enviar("HelpClass online. Conexão com o instrutor OK.".encode(), "text/plain")
        if self.command != "POST" or self.path != "/aluno":
            raise app.Erro("Indisponível.", 404)
        ident = self.headers.get("X-Chama", "")
        if not re.fullmatch("[a-f0-9]{32}", ident) or not re.fullmatch(
                "chrome-extension://[a-p]{32}", self.headers.get("Origin", "")):
            raise app.Erro("Acesso negado.", 403)
        tamanho = int(self.headers.get("Content-Length", "0"))
        if not 28 < tamanho <= 2048 or self.headers.get_content_type() != "application/octet-stream":
            raise app.Erro("Pedido inválido.")
        pacote = self.rfile.read(tamanho)
        iv = pacote[:12]
        try:
            chave = AESGCM((PASTA / ident).read_bytes())
            conteudo = chave.decrypt(iv, pacote[12:], ("pedido:" + ident).encode())
        except (OSError, InvalidTag):
            raise app.Erro("Acesso negado.", 403)
        pedido = json.loads(conteudo)
        agora = time.time()
        if (not isinstance(pedido, dict) or type(pedido.get("tempo")) is not int
                or abs(pedido["tempo"] - int(agora * 1000)) > 120000):
            raise app.Erro("Confira o relógio.", 400)
        rota, dados = pedido.get("rota"), pedido.get("dados")
        if rota not in ("estado", "chamar", "cancelar") or not isinstance(dados, dict):
            raise app.Erro("Operação inválida.", 403)
        if not re.fullmatch(r"[0-9a-f-]{36}", str(dados.get("sessao",""))):
            raise app.Erro("Sessão inválida.")
        dados["sessao"] = ident + "/" + str(dados["sessao"])
        if rota == "chamar" or (rota == "estado" and "aluno" in dados):
            nome = dados.get("aluno")
            partes = nome.split(" ") if isinstance(nome, str) else []
            if not 1 <= len(partes) <= 2 or any(
                    not p or not p[0].isalpha() or
                    not all(c.isalpha() or c in "'’.-" for c in p) for p in partes):
                raise app.Erro("Nome inválido.")
        with self.lock:
            while self.vistos and next(iter(self.vistos.values())) < agora - 245:
                self.vistos.pop(next(iter(self.vistos)))
            if (ident, iv) in self.vistos:
                raise app.Erro("Pedido repetido.", 409)
            recentes = [t for t in self.limites.get(ident, []) if t > agora-10]
            if len(recentes) >= 50:
                raise app.Erro("Aguarde.", 429)
            self.limites[ident] = recentes + [agora]
            self.vistos[ident, iv] = agora
        resultado = app.alterar("/api/" + rota, dados)
        if rota in ("estado", "chamar") and dados.get("aluno"):
            app.registrar(ident, dados["sessao"], dados["aluno"])
        retorno = secrets.token_bytes(12)
        return self.enviar(retorno + chave.encrypt(retorno, json.dumps(resultado).encode(), iv),
                           "application/octet-stream")


def iniciar():
    global REDE
    interface = ipaddress.IPv4Interface(IP + "/24")
    REDE = interface.network
    if not any(interface.ip in ipaddress.ip_network(bloco) for bloco in
               ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")) or interface.ip in (REDE.network_address, REDE.broadcast_address):
        raise ValueError("Confira endereco.txt e a sub-rede configurada.")
    if "--gerar" in sys.argv:
        gerar()
        return
    app.preparar()
    with Rede((IP, PORTA), Aluno) as remoto, ThreadingHTTPServer(
            (app.HOST, app.PORTA), app.Servidor) as painel:
        if endereco.exists() and (not PASTA.exists() or not any(PASTA.iterdir())):
            gerar()
        url = f"http://{app.HOST}:{app.PORTA}/painel"
        print("Painel neste computador:", url)
        print(f"Teste em outro computador: http://{IP}:{PORTA}/teste")
        print("Extensoes individuais:", DESTINO)
        print("Mantenha esta janela aberta. Ctrl+C para encerrar.", flush=True)
        threading.Thread(target=remoto.serve_forever, daemon=True).start()
        try:
            webbrowser.open(url)
            painel.serve_forever()
        finally:
            remoto.shutdown()


if __name__ == "__main__":
    try:
        iniciar()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError) as exc:
        print("Erro:", exc)
        print("Confira o IPv4 em endereco.txt e feche servidores anteriores nas portas 8765 e 8766.")
        sys.exit(1)
