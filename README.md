# HelpClass

**Python · SQLite · JavaScript · Chrome e Edge (Manifest V3)**

Sistema de pedidos de ajuda para laboratórios de informática. O aluno clica em **Pedir ajuda** no portal e acompanha o chamado pelo navegador. O instrutor vê a fila, o tempo de espera e as sessões conectadas. Se alguém levantar a mão, o instrutor também pode iniciar o atendimento pelo painel.

## Testar no Windows

1. Com Python 3 e pip instalados, execute `Iniciar.cmd`. Na primeira execução, ele cria um ambiente virtual e baixa as dependências.
2. Abra o [painel local](http://127.0.0.1:8765/painel) e clique em **Mostrar simulador**.
3. Selecione um perfil fictício, peça ajuda e use **Atender** e **Concluir**. Confira o resultado no histórico.

Sem `endereco.txt`, o serviço inicia em modo local. O simulador testa a fila. A aba **Conectados** mostra apenas as sessões da extensão.

## Usar em rede

1. Copie `endereco.exemplo.txt` para `endereco.txt`. Informe o IPv4 privado do instrutor, sem máscara. O piloto pressupõe uma rede /24.
2. Reinicie o serviço. No computador do aluno, abra `http://IP_DO_INSTRUTOR:8766/teste`. Se necessário, solicite à equipe de rede acesso à porta TCP 8766 somente na rede do laboratório.
3. Copie a subpasta gerada em `Alunos/` para um perfil de teste autorizado. Carregue essa pasta como extensão descompactada no Chrome ou Edge. Gere uma cópia individual por estação com `Nova-extensao.cmd`.
4. Recarregue a página inicial do portal. O botão depende do elemento `header span.text-nome`. Para outro portal, adapte o manifesto, a verificação de origem e o seletor.

Mantenha os relógios sincronizados. O servidor rejeita mensagens com mais de dois minutos de diferença. O painel do instrutor usa a porta 8765 apenas em loopback.

## Componentes

| Caminho | Função |
| --- | --- |
| `servidor.py` | Painel local, fila, presença temporária e histórico em SQLite |
| `rede.py` | Serviço dos alunos e geração de extensões com chave individual |
| `extensao/` | Modelo da extensão Manifest V3 em JavaScript |
| `web/` | Painel e simulador em HTML, CSS e JavaScript |
| `test_fila.py` | Testes de concorrência, transições de atendimento e sessões simultâneas |

Execute `python -m unittest -v` na raiz para testar a fila com bancos temporários.

## Privacidade e limites do piloto

A extensão envia o primeiro nome e o último sobrenome mesmo sem pedido. A sessão desaparece da lista após 90 segundos sem sinal. Essa lista não mede frequência ou atividade. Os atendimentos ficam no banco local, sem exclusão automática.

Use perfis fictícios na demonstração. Para uso institucional, valide autorização, controle de acesso e retenção com a escola. O painel não exige login local e a identidade vem do HTML. Os pedidos e respostas da extensão usam AES-GCM no corpo das mensagens. Quem copiar a configuração de uma instalação também copia sua chave.

Mantenha fora do Git os arquivos de configuração local, as pastas `acessos/` e `Alunos/`, as extensões geradas e o banco SQLite.
