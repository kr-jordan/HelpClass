const pessoa = document.querySelector("#pessoa");
function trocarLogin() {
  const nome = pessoa.value ? pessoa.selectedOptions[0].text : "";
  document.querySelector("header span.text-nome").firstChild.nodeValue = nome;
  document.querySelector("#statusLogin").textContent = pessoa.value ? "" : "Sessão encerrada";
}
pessoa.onchange = trocarLogin;
trocarLogin();

// /portal só ganha o botão com a extensão carregada.
if (location.pathname === "/aluno") {
  const script = document.createElement("script");
  script.src = "/botao.js";
  document.head.append(script);
}
