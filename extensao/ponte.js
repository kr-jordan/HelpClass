// O portal não escolhe a URL do servidor nem pode executar ações de instrutor.
importScripts("config.js");
// Uma sessão temporária por nome no perfil aberto. Nada é gravado no disco.
const pendentes = new Map();
async function sessaoPara(chave) {
  if (!pendentes.has(chave)) {
    const criar = async () => {
      const dados = await chrome.storage.session.get(chave);
      if (dados[chave]) return dados[chave];
      const sessao = crypto.randomUUID();
      await chrome.storage.session.set({[chave]:sessao});
      return sessao;
    };
    pendentes.set(chave, criar().finally(() => pendentes.delete(chave)));
  }
  return pendentes.get(chave);
}

async function executar(mensagem, remetente) {
  const origem = new URL(remetente.url);
  if (remetente.id !== chrome.runtime.id || remetente.frameId !== 0 ||
      origem.origin !== "https://portaldoaluno.microlins.com.br" ||
      !/^\/home\/?$/.test(origem.pathname)) throw new Error();

  if (!/^[a-f0-9]{64}$/.test(mensagem.chave)) throw new Error();
  const sessao = await sessaoPara(mensagem.chave);
  let rota, dados;
  switch (mensagem.acao) {
    case "estado":
      // Consulta e presença usam a mesma mensagem.
    case "chamar":
      if (typeof mensagem.aluno !== "string" ||
          mensagem.aluno.length > 80 || mensagem.aluno.split(" ").length > 2 ||
          !mensagem.aluno.split(" ").every(p => /^\p{L}[\p{L}\p{M}'’.-]*$/u.test(p))) throw new Error();
      rota = mensagem.acao;
      dados = {sessao, aluno:mensagem.aluno};
      break;
    case "cancelar":
      if (!Number.isSafeInteger(mensagem.id) || mensagem.id <= 0) throw new Error();
      rota = "cancelar";
      dados = {sessao, id:mensagem.id};
      break;
    default: throw new Error();
  }
  const encoder = new TextEncoder();
  const chave = await crypto.subtle.importKey("raw",
    Uint8Array.from(atob(config.segredo), c => c.charCodeAt(0)),
    "AES-GCM", false, ["encrypt","decrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const pacote = encoder.encode(JSON.stringify({rota,dados,tempo:Date.now()}));
  const cifra = await crypto.subtle.encrypt({name:"AES-GCM",iv,
    additionalData:encoder.encode("pedido:"+config.id)}, chave, pacote);
  const res = await fetch(config.url + "/aluno", {
    method:"POST", headers:{"Content-Type":"application/octet-stream","X-Chama":config.id},
    credentials:"omit", redirect:"error", cache:"no-store", referrerPolicy:"no-referrer",
    signal:AbortSignal.timeout(4000), body:new Uint8Array([...iv,...new Uint8Array(cifra)])
  });
  if (!res.ok) throw new Error();
  const bytes = new Uint8Array(await res.arrayBuffer());
  const resposta = await crypto.subtle.decrypt({name:"AES-GCM",iv:bytes.slice(0,12),
    additionalData:iv}, chave, bytes.slice(12));
  const {id, estado} = JSON.parse(new TextDecoder().decode(resposta));
  return {id, estado};
}
chrome.runtime.onMessage.addListener((mensagem, remetente, responder) => {
  executar(mensagem, remetente).then(responder, () => responder({erro:true}));
  return true;
});
