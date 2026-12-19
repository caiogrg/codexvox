# CodexVox (Python, dvcs + sv)

Conversa por voz com o Codex dentro do DOSVOX. Você digita a pergunta, o
DOSVOX fala a resposta.

Esta versão substitui a ponte em ScriptVox + `.CMD` + `.BAT`. Não há mais
arquivos de troca, caminhos para editar nem `.BAT`: um único programa faz
tudo.

## Instalação (para usuários)

1. Baixe o
[codexvox.zip](https://github.com/caiogrg/codexvox/releases/latest/download/codexvox.zip)
(sempre a versão mais recente; as anteriores estão em
[Releases](../../releases)), extraia o arquivo e será gerada a pasta CodexVox com
as suas dependências, como a DLL do dvcs.

Na primeira vez que o executável abre, ele se registra no menu de programas
de rede do DOSVOX (Dosvox.ini, Rede20): depois é só abrir o DOSVOX, tecla R de
rede e tecla K para o CodexVox.

O DOSVOX não põe aspas no comando: se o caminho da pasta tiver espaços (ou
vírgulas), o programa tenta o nome curto do Windows e, se não houver, avisa e
não registra. O mais simples é deixá-lo em `C:\Winvox\CodexVox`.

2. Abra o `CodexVox.exe` pelo DOSVOX. Se o Codex não estiver instalado, o
programa pergunta se deve baixá-lo (tecle S, sem precisar de Enter). O
download é grande, de centenas de megabytes, e Esc cancela. Não precisa de
Node.js. Se a instalação falhar, o programa fala o motivo e espera uma tecla
antes de fechar.

3. Na primeira vez, digite `/configurar`: o navegador abre, você entra na
conta do ChatGPT e aceita o acesso. Depois é só perguntar.

É preciso uma conta do ChatGPT. Cada pergunta é enviada ao serviço do Codex
(OpenAI).

Se você mudar a pasta do programa de lugar, ele atualiza o registro na
próxima vez que abrir. Rodando o `.py` (sem compilar), o programa não mexe no
Dosvox.ini.

## Como funciona

1. `codexvox.py` pergunta pelo `sv` e chama a ponte.

2. `ponte.py` roda `codex exec` com a pergunta pela entrada padrão (nunca como
argumento de comando). A primeira pergunta cria uma conversa; as seguintes a
retomam.

3. A resposta é limpa para voz (sem markdown, sem endereços longos) e lida
pelo DOSVOX.

4. A resposta completa, com links, fica em `resposta.txt` (ANSI), já formatada
para o Edivox: parágrafos em linhas de até 76 colunas, listas com recuo,
títulos e blocos de código separados por linha em branco, sem os símbolos de
markdown (os endereços ficam ao lado do texto do link). O comando `/editor` abre esse
arquivo no Edivox, onde dá para navegar linha a linha.

Menu: com Enter sem texto, ou com uma seta, abre o menu com as seguintes
opções: Fazer uma pergunta, Nova conversa, Conectar a conta, Desconectar a
conta, Abrir a última resposta no Edivox, Ajuda, Sobre e créditos, Sair.
Setas navegam, a primeira letra do item busca, Enter escolhe e Esc volta para
a pergunta.

Comandos com barra, que continuam valendo: `/nova` (outra conversa),
`/configurar` (conecta o Codex a uma conta pelo navegador;
`/configurar codigo` usa o login por código),
`/desconectar` (sai da conta, depois de confirmar com S),
`/editor` abre a resposta pelo Edivox, `/sobre` fala os créditos,
`/sair` ou Esc encerra.


## Testar sem o Codex

    python codexvox.py --demo # interface com respostas de mentira
    python -m unittest discover -s tests -v # 136 testes, com um "Codex
    falso" e um "sv" de mentira

Sem o módulo `sv` o programa usa o console comum, então roda em qualquer
sistema.

## Usar a partir do código-fonte

1. O programa instala o Codex sozinho: se não o encontrar (ou se o que existir
não funcionar), pergunta se você quer instalá-lo (S ou N) e baixa o `codex.exe` de github.com/openai/codex para
`%APPDATA%\CodexVox\codex\`, conferindo o SHA-256. Esc cancela. Windows de 64
bits (x64 ou ARM). Se o download falhar e o Node.js estiver instalado, tenta
`npm install -g @openai/codex`. Você também pode instalar do seu jeito.

2. Faça login uma vez: digite `/configurar` no programa (o Codex abre o
navegador, você entra na conta e aceita; tecle A se o navegador não abrir ou
Esc para cancelar) ou, no prompt de comando, `codex login`

3. Rode: `python codexvox.py`


Se algo falhar, o programa fala o motivo (sem login, Codex ausente, tempo
esgotado). A conversa fica em `%APPDATA%\CodexVox\conversa.id`.

## Problemas comuns

- **"node não é reconhecido" ou o Codex não é encontrado:** o ambiente do
DOSVOX guarda o PATH de quando foi aberto. Se você instalou o Node.js ou o
Codex com o DOSVOX aberto, feche e abra o DOSVOX de novo (não precisa
reiniciar o computador).

- **`codex login` diz que logou, mas o programa diz que não:** confira no
prompt com `codex login status`. Faça o login com o mesmo usuário do Windows
que roda o DOSVOX e espere o terminal terminar sozinho. Se o retorno pelo
navegador falhar, use `codex login --device-auth` (ou `/configurar codigo`),
mas esse modo só funciona se o "login com código de dispositivo" estiver
ativado nas configurações de segurança do ChatGPT; sem isso a página recusa
com um aviso em vermelho.

- **O programa pede para instalar o Codex de novo, ou fecha sem explicar:** a
mensagem de erro agora é falada, e o programa espera uma tecla antes de
fechar. O motivo também fica em `%APPDATA%\CodexVox\codexvox.log`. Se você
desinstalou o Node.js, o `codex.cmd` antigo do npm pode ter ficado para trás: o
programa o reconhece como quebrado e baixa o Codex de novo.

- **A instalação do Codex falhou, mas na segunda tentativa funcionou:** isso
costuma ser passageiro. O antivírus pode estar examinando o arquivo baixado
(cerca de 390 MB) ou a conexão pode ter caído no meio. Tente de novo alguns
minutos depois. Se persistir, libere a pasta `%APPDATA%\CodexVox` no
antivírus e confira o motivo no `codexvox.log`.

- **Nada é falado ao abrir:** o `sv` precisa de `sv.inicia()` no começo do
programa. O erro e o motivo ficam em `%APPDATA%\CodexVox\codexvox.log`.


## Empacotar

    pyinstaller --name CodexVox codexvox.py

Copie a DLL do dvcs para a pasta do executável, como nos outros programas. O
menu usa `sv.Menu`, do módulo `menu.py`: ele precisa estar junto do `sv.py`
(se faltar, o programa avisa e segue só com os comandos com barra). O
executável foi testado do início ao fim (instalação do Codex, `/configurar`,
pergunta e contexto).

## Segurança e privacidade

- O Codex roda em modo somente leitura nas duas chamadas
(`sandbox_mode="read-only"`). Somente leitura ainda permite **ler** arquivos do
computador.

- Cada pergunta é enviada ao serviço do Codex (OpenAI). Não use dados
pessoais de alunos nem senhas.

## Limites conhecidos

- Testado no PyVox (DOSVOX) e no VS Code com o módulo `sv` do autor. As
funções de voz e de teclado em `codexvox.py` (`escreve`, `inicia`, `le`,
`le_pergunta`, `tecla`, `soletra` e o menu) são os pontos que tocam o `sv`.
Atenção: o primeiro parâmetro de `sv.le` é `mudo`, então use sempre argumentos
nomeados (`sv.le(edita=True)`, `sv.le(tecla=True)`); o aviso é falado antes,
com `escreve`.

- O Codex é um agente de código: a resposta pode levar dezenas de segundos. O
tempo máximo é de 5 minutos.

## Licença

Veja o arquivo [LICENSE](LICENSE). O dvcs tem a licença do seu autor e não
faz parte desta.

## Créditos

- Primeira versão, em ScriptVox, e ideia original: Jonas Macedo
- Pedido: Antonio Muniz
- Versão em Python com dvcs e sv: Caio Gustavo Rodrigues Grizosto
- dvcs: Thiago Seus
