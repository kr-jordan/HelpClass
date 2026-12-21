"""HelpClass • banco e painel exclusivos do instrutor."""
import json
import re
import sqlite3
import time
import threading
import secrets
import webbrowser
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

BASE = Path(__file__).resolve().parent
BANCO = BASE / ("chama.sqlite3" if (BASE / "chama.sqlite3").exists() else "helpclass.sqlite3")
HOST = "127.0.0.1"
PORTA = 8765
ARQUIVOS = {
    "/": "web/index.html",
    "/painel": "web/index.html",
    "/aluno": "web/aluno.html",
    "/portal": "web/aluno.html",
    "/estilo.css": "web/estilo.css",
    "/painel.js": "web/painel.js",
    "/simulador.js": "web/simulador.js",
    "/botao.js": "extensao/botao.js",
}
TIPOS = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}


class Erro(Exception):
    def __init__(self, mensagem, codigo=400):
        self.codigo = codigo
        super().__init__(mensagem)


def conectar():
    db = sqlite3.connect(BANCO)
    db.row_factory = sqlite3.Row
    return db


def preparar():
    with closing(conectar()) as db, db:
        colunas = [c[1] for c in db.execute("PRAGMA table_info(chamados)")]
        if "pc" in colunas:
            db.execute("ALTER TABLE chamados RENAME COLUMN pc TO sessao")
            db.execute("DROP INDEX IF EXISTS um_aberto_por_pc")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS chamados (
                id INTEGER PRIMARY KEY,
                sessao TEXT NOT NULL,
                aluno TEXT NOT NULL,
                estado TEXT NOT NULL CHECK(estado IN
                    ('aguardando','atendendo','concluido','cancelado')),
                criado INTEGER NOT NULL,
                inicio INTEGER,
                fim INTEGER
            );
            CREATE UNIQUE INDEX IF NOT EXISTS um_aberto_por_sessao
                ON chamados(sessao) WHERE fim IS NULL;
        """)


# Uma presença por sessão de aluno. Abas da mesma sessão renovam o mesmo registro.
# Os dados de presença ficam em memória, sem histórico de acessos.
presencas = {}
trava = threading.Lock()
VALIDADE = 90


def limpar(agora):
    for chave, p in list(presencas.items()):
        if agora - p["sinal"] >= VALIDADE:
            del presencas[chave]


def registrar(dispositivo, sessao, aluno):
    with trava:
        agora = time.monotonic()
        limpar(agora)
        chave = (dispositivo, sessao)
        p = presencas.get(chave)
        if not p or p["aluno"] != aluno:
            p = {"ref": secrets.token_hex(12), "sessao": sessao, "aluno": aluno}
            presencas[chave] = p
        p["sinal"] = agora


def iniciar_presencial(ref):
    with trava:
        limpar(time.monotonic())
        p = next((p for p in presencas.values() if p["ref"] == ref), None)
        if not p:
            raise Erro("A conexão do aluno mudou. Atualize a lista.", 409)
        agora = int(time.time() * 1000)
        with closing(conectar()) as db, db:
            try:
                cur = db.execute("INSERT INTO chamados(sessao,aluno,estado,criado,inicio) "
                                 "VALUES(?,?,'atendendo',?,?)",
                                 (p["sessao"], p["aluno"], agora, agora))
            except sqlite3.IntegrityError:
                raise Erro("Esse aluno já tem um atendimento aberto.", 409)
            return {"id": cur.lastrowid}


def listar():
    with closing(conectar()) as db:
        with trava:
            limpar(time.monotonic())
            pessoas = [p.copy() for p in presencas.values()]
        db.execute("BEGIN")
        filas = db.execute("SELECT id,aluno,estado,criado,inicio,fim,sessao FROM chamados WHERE fim IS NULL ORDER BY id")
        ativos = [dict(linha) for linha in filas]
        mapa = {c.pop("sessao"): c for c in ativos}
        online = []
        for p in pessoas:
            pedido = mapa.get(p["sessao"], {})
            online.append({"aluno": p["aluno"], "ref": p["ref"],
                           "estado": pedido.get("estado", "livre"), "id": pedido.get("id")})
        online.sort(key=lambda p: p["aluno"].casefold())
        historico = db.execute("SELECT id,aluno,estado,criado,inicio,fim FROM chamados WHERE fim IS NOT NULL "
                               "ORDER BY fim DESC, id DESC LIMIT 50")
        return {"conectados": online, "ativos": ativos, "historico": [dict(linha) for linha in historico]}


def alterar(rota, dados):
    agora = int(time.time() * 1000)
    with closing(conectar()) as db, db:
        if rota in ("/api/chamar", "/api/estado", "/api/cancelar"):
            sessao = dados.get("sessao")
            if not isinstance(sessao, str) or not re.fullmatch(
                    r"(?:[a-f0-9]{32}/)?[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", sessao):
                raise Erro("Sessão inválida.")
        if rota == "/api/estado":
            linha = db.execute("SELECT id, estado FROM chamados WHERE sessao=? AND fim IS NULL",
                               (sessao,)).fetchone()
            return dict(linha) if linha else {}
        db.execute("BEGIN IMMEDIATE")
        if rota == "/api/chamar":
            aluno = dados.get("aluno")
            if not isinstance(aluno, str) or not 1 <= len(aluno.strip()) <= 80:
                raise Erro("Confira o nome do aluno.")
            try:
                cur = db.execute("INSERT INTO chamados(sessao,aluno,estado,criado) "
                                 "VALUES(?,?,'aguardando',?)", (sessao, aluno.strip(), agora))
            except sqlite3.IntegrityError:
                raise Erro("Você já tem um pedido aberto.", 409)
            return {"id": cur.lastrowid}

        identificador = dados.get("id")
        if type(identificador) != int or not 0 < identificador < 2**63:
            raise Erro("Pedido inválido.")
        comandos = {
            "/api/atender": "UPDATE chamados SET estado='atendendo', inicio=? "
                            "WHERE id=? AND estado='aguardando'",
            "/api/concluir": "UPDATE chamados SET estado='concluido', fim=? "
                             "WHERE id=? AND estado='atendendo'",
            "/api/cancelar": "UPDATE chamados SET estado='cancelado', fim=? "
                             "WHERE id=? AND estado='aguardando'",
        }
        if rota not in comandos:
            raise Erro("Rota inexistente.", 404)
        comando = comandos[rota]
        params = (agora, identificador)
        if rota == "/api/cancelar":
            comando += " AND sessao=?"
            params += (sessao,)
        if db.execute(comando, params).rowcount != 1:
            raise Erro("Esse pedido já mudou. Confira a fila.", 409)
        return {"id": identificador}


class Servidor(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def enviar(self, conteudo, tipo="application/json", codigo=200):
        if tipo == "application/json":
            conteudo = json.dumps(conteudo).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Content-Length", str(len(conteudo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(conteudo)

    def processar(self):
        host = "%s:%s" % self.server.server_address
        if self.headers.get("Host") != host:
            raise Erro("Abra o endereço local indicado no terminal.", 403)
        rota = urlsplit(self.path).path
        if self.command == "GET":
            if rota in ARQUIVOS:
                arquivo = BASE / ARQUIVOS[rota]
                return self.enviar(arquivo.read_bytes(), TIPOS[arquivo.suffix])
            if rota == "/api/fila":
                return self.enviar(listar())
            if rota == "/favicon.ico":
                return self.enviar(b"", "image/x-icon", 204)
            raise Erro("Página inexistente.", 404)
        origem = self.headers.get("Origin", "")
        if origem != "http://" + host:
            raise Erro("Origem inválida.", 403)
        tamanho = int(self.headers.get("Content-Length", "0"))
        if self.headers.get_content_type() != "application/json" or not 0 < tamanho <= 2048:
            raise Erro("Requisição inválida.")
        dados = json.loads(self.rfile.read(tamanho))
        if not isinstance(dados, dict):
            raise Erro("Entrada inválida.")
        if rota == "/api/presencial":
            return self.enviar(iniciar_presencial(dados.get("ref")), codigo=201)
        return self.enviar(alterar(rota, dados), codigo=201 if rota == "/api/chamar" else 200)

    def atender(self):
        try:
            self.processar()
        except ConnectionError:
            # Uma aba pode fechar antes de receber a resposta.
            return
        except Erro as e:
            self.enviar({"erro": str(e)}, codigo=e.codigo)
        except (ValueError, RecursionError):
            self.enviar({"erro": "Entrada inválida."}, codigo=400)
        except sqlite3.Error:
            self.enviar({"erro": "Banco indisponível. Tente novamente."}, codigo=503)

    do_GET = do_POST = atender
