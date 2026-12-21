(() => {
  const portal = location.origin === "https://portaldoaluno.microlins.com.br";
  const local = location.origin === "http://127.0.0.1:8765";
  if (!portal && !(local && ["/portal", "/aluno"].includes(location.pathname))) return;


  function lerPerfil() {
    if (portal && !/^\/home\/?$/.test(location.pathname)) return null;
    const campos = document.querySelectorAll("header span.text-nome");
    if (campos.length !== 1) return null;
    // O contrato fica dentro de uma div. Só os nós de texto diretos são o nome.
    const aluno = Array.from(campos[0].childNodes)
      .filter(no => no.nodeType === Node.TEXT_NODE)
      .map(no => no.nodeValue).join(" ").replace(/\s+/g, " ").trim();
    if (!aluno || aluno.length > 150 || /[0-9:]|\bcontrato\b/i.test(aluno)) return null;
    const partes = aluno.normalize("NFC").split(" ");
    const nome = partes.length === 1 ? partes[0] : partes[0] + " " + partes.at(-1);
    if (nome.length > 80 || !nome.split(" ").every(p => /^\p{L}[\p{L}\p{M}'’.-]*$/u.test(p))) return null;
    return {aluno, nome};
  }

  const area = document.createElement("div");
  const raiz = area.attachShadow({mode:"closed"});
  raiz.innerHTML = `
    <style>
      :host{position:fixed;z-index:99999;right:18px;bottom:18px;text-align:right;
        font:14px/1.4 "Segoe UI",sans-serif;color:#164c41}
      button{background:#155c4f;color:white;font:600 15px "Segoe UI",sans-serif;
        border:0;border-radius:28px;cursor:pointer;padding:13px 20px;
        box-shadow:0 4px 8px #15433820;display:inline-flex;align-items:center;gap:9px}
      button:hover{background:#124b41}
      button:disabled{cursor:default;background:#466962}
      button.cancelar{background:#f3eddf;color:#71501b}
      p{margin:0 0 6px}
      p:not(:empty){background:#fff;padding:4px 9px;border-radius:10px;box-shadow:0 1px 6px #15433820}
      .cancelar svg{display:none}
    </style>
    <p role="status"></p>
    <button type="button" disabled>
      <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="#bcff97" stroke-width="2" stroke-linecap="round"><path d="M3 17h18M5 14a7 7 0 0 1 14 0M12 7V4m-2 16h4"/></svg>
      <span>Pedir ajuda</span>
    </button>`;
  const botao = raiz.querySelector("button");
  const mensagem = raiz.querySelector("p");
  const rotulo = raiz.querySelector("span");
  let perfil, pedido, versao = 0, enviando = false;

  function mostrar(texto, detalhe = "", bloqueado = false) {
    mensagem.textContent = detalhe;
    rotulo.textContent = texto;
    botao.disabled = bloqueado;
    botao.classList.toggle("cancelar", texto === "Cancelar pedido");
  }

  async function api(rota, dados) {
    if (portal) {
      const resposta = await chrome.runtime.sendMessage({
        acao:rota, chave:perfil.chave,
        ...(rota !== "cancelar" ? {aluno:perfil.nome} : {}),
        ...(rota === "cancelar" ? {id:dados.id} : {})
      });
      if (!resposta || resposta.erro) throw new Error();
      return resposta;
    }
    const chave = "chama." + perfil.aluno;
    const sessao = sessionStorage.getItem(chave) || crypto.randomUUID();
    sessionStorage.setItem(chave, sessao);
    dados = { ...dados, sessao };
    const opcoes = {signal: AbortSignal.timeout(4000)};
    if (dados) Object.assign(opcoes, {
      method: "POST", headers: {"Content-Type":"application/json"},
      body: JSON.stringify(dados)
    });
    const resposta = await fetch("/api/" + rota, opcoes);
    const json = await resposta.json();
    if (!resposta.ok) throw new Error(json.erro);
    return json;
  }

  async function consultar() {
    if (!perfil?.chave || enviando || perfil.consultando) return;
    const alvo = perfil;
    alvo.consultando = true;
    const consulta = ++versao;
    try {
      const atual = await api("estado");
      if (consulta !== versao) return;
      pedido = atual;
      if (!pedido.id) mostrar("Pedir ajuda", portal ? perfil.nome + " · Online para o instrutor" : "");
      else if (pedido.estado === "aguardando") mostrar("Cancelar pedido", "Na fila · #" + pedido.id);
      else mostrar("Em atendimento", "O instrutor aceitou seu pedido.", true);
    } catch {
      if (consulta === versao) mostrar("Reconectando…", "Servidor indisponível.", true);
    } finally { alvo.consultando = false; }
  }

  botao.onclick = async evento => {
    if (!evento.isTrusted) return;
    verificarLogin();
    if (!perfil || botao.disabled || enviando) return;
    const envio = ++versao;
    enviando = true;
    mostrar("Enviando…", "", true);
    try {
      if (pedido.id) await api("cancelar", {id: pedido.id});
      else await api("chamar", {aluno:perfil.nome});
    } catch {
      if (envio === versao) mostrar("Verificando…", "Falha ao atualizar.", true);
    } finally {
      if (envio === versao) {
        perfil.consultando = false;
        enviando = false;
        consultar();
      }
    }
  };

  function verificarLogin() {
    const novo = lerPerfil();
    if (novo?.aluno === perfil?.aluno) return;
    ++versao;
    perfil = novo;
    pedido = {};
    enviando = false;
    area.remove();
    if (!perfil) return;
    mostrar("Conectando…", "", true);
    document.body.append(area);
    // Só a extensão usa a chave para recuperar a sessão após recarregar a página.
    if (portal) {
      crypto.subtle.digest("SHA-256", new TextEncoder().encode(novo.aluno)).then(bytes => {
        if (perfil !== novo) return;
        novo.chave = Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2,"0")).join("");
        consultar();
      });
    } else {
      novo.chave = true;
      consultar();
    }
  }
  verificarLogin();
  new MutationObserver(verificarLogin).observe(document.body, {
    subtree:true, childList:true, characterData:true, attributes:true, attributeFilter:["class"]
  });
  document.addEventListener("visibilitychange", () => { verificarLogin(); consultar(); });
  setInterval(() => { verificarLogin(); consultar(); }, 2500);
})();
