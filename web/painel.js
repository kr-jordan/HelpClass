const el = seletor => document.querySelector(seletor);
const lista = el("#lista");
let dados = {ativos: [], historico: [], conectados: []};
let aba = "ativos";
let audio, anteriores, ultimaLista, ocupado = false;

if (location.pathname === "/painel") {
  el("#simulador").remove();
  el(".grade").classList.add("ampla");
  el("#modo").href = "/";
  el("#modo").textContent = "Mostrar simulador";
} else {
  el("iframe").src = "/aluno";
}

function tocar() {
  if (!audio || el("#som").ariaPressed !== "true") return;
  for (const [nota, atraso] of [[660, 0], [880, 0.13]]) {
    const osc = audio.createOscillator(), ganho = audio.createGain();
    const t = audio.currentTime + atraso;
    osc.frequency.value = nota;
    ganho.gain.setValueAtTime(0.08, t);
    ganho.gain.exponentialRampToValueAtTime(0.0001, t + 0.35);
    osc.connect(ganho).connect(audio.destination);
    osc.start(t);
    osc.stop(t + 0.36);
  }
}
el("#som").onclick = async function () {
  audio ??= new AudioContext();
  await audio.resume();
  this.ariaPressed = String(this.ariaPressed !== "true");
  this.textContent = this.ariaPressed === "true" ? "Desativar som" : "Ativar som";
  tocar();
};

function tempo(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  return Math.floor(s / 60) + "min " + String(s % 60).padStart(2, "0") + "s";
}

function criar(tag, classe, texto) {
  const item = document.createElement(tag);
  item.className = classe;
  item.textContent = texto;
  return item;
}

function atualizarTempos() {
  for (const relogio of lista.querySelectorAll("time")) {
    relogio.textContent = tempo(Date.now() - Number(relogio.dataset.inicio));
  }
}

function normalizar(s) {
  return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

function mostrarAlunos() {
  const termo = normalizar(el("#buscar").value);
  const filtro = el("#situacao").value;
  const pessoas = dados.conectados.filter(p =>
    normalizar(p.aluno).includes(termo) && (!filtro || p.estado === filtro));
  lista.replaceChildren();
  el("#rodape").textContent = pessoas.length + " de " + dados.conectados.length +
    " · A extensão enviou sinal nos últimos 90 segundos.";
  if (!pessoas.length) {
    const vazio = criar("div", "vazio", "");
    vazio.append(criar("h2","",dados.conectados.length ? "Nenhum resultado" : "Sem conexões no momento"),
      criar("p","",dados.conectados.length ? "Tente outro nome ou filtro." :
      "Os alunos aparecem ao abrir o início do portal com a extensão 0.5."));
    lista.append(vazio);
  }
  for (const p of pessoas) {
    const linha = criar("article", "alunoon " + p.estado, "");
    const nome = criar("div","nome","");
    const status = {livre:"Sem chamado", aguardando:"Na fila", atendendo:"Em atendimento"};
    nome.append(criar("strong","",p.aluno),
      criar("span","",status[p.estado] + (p.id ? " · #" + p.id : "")));
    const iniciais = p.aluno.split(" ").map(n => n[0]).join("").toUpperCase();
    const avatar = criar("b","avatar",iniciais);
    avatar.setAttribute("aria-hidden", "true");
    linha.append(avatar,nome);
    const botao = criar("button","principal",p.estado === "atendendo" ? "Concluir" : "Atender");
    botao.onclick = () => {
      if (p.estado === "livre") {
        if (confirm("Iniciar atendimento presencial de " + p.aluno + "?")) agir("presencial", p.ref, botao);
      } else agir(p.estado === "aguardando" ? "atender" : "concluir",p.id,botao);
    };
    linha.append(botao);
    lista.append(linha);
  }
}

function montar() {
  const fila = aba === "ativos";
  el("#fila").ariaPressed = String(fila);
  el("#historico").ariaPressed = String(aba === "historico");
  el("#online").ariaPressed = String(aba === "conectados");
  el("#filtros").hidden = aba !== "conectados";
  el("#quantos").textContent = dados.conectados.length;
  el("#total").textContent = dados.ativos.length;
  if (aba === "conectados") return mostrarAlunos();
  const espera = dados.ativos.filter(c => c.estado === "aguardando").length;
  el("#rodape").textContent = fila
    ? espera + " aguardando  ·  " + (dados.ativos.length - espera) + " em atendimento"
    : "Até 50 pedidos encerrados, do mais recente ao mais antigo.";
  lista.replaceChildren();
  if (!dados[aba].length) {
    const vazio = criar("div", "vazio", "");
    vazio.innerHTML = '<svg viewBox="0 0 96 80" aria-hidden="true"><circle cx="48" cy="40" r="38" fill="#e6f5e6"/><path d="M23 52h50M28 48a20 20 0 0 1 40 0M48 27v-5m-4 0h8m-29 36h50M20 32l4 3m52-3-4 3M30 21l3 4m33-4-3 4" fill="none" stroke="#226155" stroke-width="3" stroke-linecap="round"/></svg>';
    vazio.append(criar("h2","", fila ? "Fila livre" : "Histórico vazio"),
      criar("p","",fila ? "Os pedidos de ajuda vão aparecer aqui." : "Aqui ficam os pedidos concluídos e cancelados."));
    lista.append(vazio);
  }
  for (const c of dados[aba]) {
    const linha = criar("article", c.estado, "");
    const nome = criar("div", "nome", "");
    nome.append(criar("strong","",c.aluno));
    linha.append(criar("b","senha","#" + c.id), nome);
    if (fila) {
      const aguardando = c.estado === "aguardando";
      const status = criar("span","", aguardando ? "Na fila há " : "Em atendimento há ");
      const relogio = criar("time","","");
      relogio.dataset.inicio = c.inicio || c.criado;
      status.append(relogio);
      nome.append(status);
      const botao = criar("button","principal", aguardando ? "Atender" : "Concluir");
      botao.onclick = () => agir(aguardando ? "atender" : "concluir", c.id, botao);
      linha.append(botao);
    } else {
      const data = new Date(c.fim).toLocaleString("pt-BR");
      nome.append(criar("span","", data + " · Espera de " + tempo((c.inicio || c.fim) - c.criado)));
      linha.append(criar("small","",c.estado === "concluido" ? "Concluído" : "Cancelado"));
    }
    lista.append(linha);
  }
  atualizarTempos();
}

async function agir(acao, id, botao) {
  botao.disabled = true;
  el("#aviso").hidden = true;
  try {
    const resposta = await fetch("/api/" + acao, {
      method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(acao === "presencial" ? {ref:id} : {id})
    });
    if (!resposta.ok) throw new Error((await resposta.json()).erro);
  } catch (erro) {
    el("#aviso").textContent = erro.message;
    el("#aviso").hidden = false;
  } finally {
    botao.disabled = false;
    consultar();
  }
}

async function consultar() {
  if (ocupado) return;
  ocupado = true;
  try {
    const res = await fetch("/api/fila", {signal: AbortSignal.timeout(4000)});
    if (!res.ok) throw new Error();
    dados = await res.json();
    const ids = dados.ativos.map(c => c.id);
    if (anteriores && ids.some(id => !anteriores.includes(id))) tocar();
    anteriores = ids;
    const versao = JSON.stringify(dados);
    if (ultimaLista !== versao) montar();
    ultimaLista = versao;
    el("#rede").textContent = "Conectado";
    el("#rede").className = "online";
  } catch {
    dados.conectados = [];
    ultimaLista = null;
    montar();
    el("#quantos").textContent = "–";
    el("#rede").textContent = "Sem conexão";
    el("#rede").className = "offline";
  } finally { ocupado = false; }
}
el("#online").onclick = () => { aba = "conectados"; montar(); };
el("#buscar").oninput = mostrarAlunos;
el("#situacao").onchange = mostrarAlunos;
el("#fila").onclick = () => { aba = "ativos"; montar(); };
el("#historico").onclick = () => { aba = "historico"; montar(); };
consultar();
setInterval(consultar, 1500);
setInterval(atualizarTempos, 1000);
