# CodexVox (Python, dvcs + sv)

Conversa por voz com o Codex dentro do DOSVOX. Você digita a pergunta, o
DOSVOX fala a resposta.

## Sumário

- [Instalação (para usuários)](#instalação-para-usuários)
- [Como funciona](#como-funciona)
- [Pasta de trabalho](#pasta-de-trabalho)
- [Modo agente](#modo-agente)
- [Comando direto ao Codex](#comando-direto-ao-codex)
- [Sons e falas gravadas](#sons-e-falas-gravadas)
- [Segurança e privacidade](#segurança-e-privacidade)
- [Testar sem o Codex](#testar-sem-o-codex)
- [Usar a partir do código-fonte](#usar-a-partir-do-código-fonte)
- [Problemas comuns](#problemas-comuns)
- [Empacotar](#empacotar)
- [Limites conhecidos](#limites-conhecidos)
- [Licença](#licença)
- [Créditos](#créditos)

## Instalação (para usuários)

1. Baixe o
[codexvox.zip](https://github.com/caiogrg/codexvox/releases/latest/download/codexvox.zip)
(sempre a versão mais recente; as anteriores estão em
[Releases](../../releases)) no Github, extraia o arquivo e será gerada a pasta CodexVox com
as suas dependências, como a DLL do dvcs.

Na primeira vez que o executável abre, ele se registra no menu de programas
de rede do DOSVOX (Dosvox.ini, Rede20): depois é só abrir o DOSVOX, tecla R de
rede e tecla K para o CodexVox.

O DOSVOX não põe aspas no comando: se o caminho da pasta tiver espaços (ou
vírgulas), o programa tenta o nome curto do Windows e, se não houver, avisa e
não registra. O mais simples é deixá-lo em `C:\Winvox\CodexVox`.

2. Abra o `CodexVox.exe` pelo DOSVOX. Se o Codex não estiver instalado, o
programa pergunta se deve baixá-lo (tecle S, sem precisar de Enter). O
download é grande, de centenas de megabytes, e Esc cancela.
Se a instalação falhar, o programa fala o motivo e espera uma tecla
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
pelo DOSVOX. Ela também fica escrita na janela, em linhas inteiras, e pode
ser relida com o leitor de telas (Ctrl+Alt+F9), sem abrir o Edivox.

4. A resposta completa, com links, fica em `resposta.txt` (ANSI), já formatada
para o Edivox: parágrafos em linhas de até 76 colunas, listas com recuo,
títulos e blocos de código separados por linha em branco, sem os símbolos de
markdown (os endereços ficam ao lado do texto do link). O comando `/editor` abre esse
arquivo no Edivox, onde dá para navegar linha a linha.

Menu: com Enter sem texto, ou com uma seta, abre o menu com as seguintes
opções: Fazer uma pergunta, Nova conversa, Conectar a conta, Desconectar a
conta, Escolher a pasta de trabalho, Modo agente, Desfazer o último pedido, Abrir
a última resposta no Edivox, Ajuda, Sobre e créditos, Sair.
Setas navegam, a primeira letra do item busca, Enter escolhe e Esc volta para
a pergunta.

Comandos com barra, que continuam valendo: `/nova` (recomeça a conversa da pasta em uso),
`/configurar` (conecta o Codex a uma conta pelo navegador;
`/configurar codigo` usa o login por código),
`/desconectar` (sai da conta, depois de confirmar com S),
`/pasta` (escolhe a pasta de trabalho), `/agente` (liga ou desliga o modo
agente) e `/desfazer` (restaura os arquivos; veja abaixo),
`/codex` passa um comando direto ao Codex (veja "Comando direto ao Codex"),
`/editor` abre a resposta pelo Edivox, `/sobre` fala os créditos,
`/sair` ou Esc encerra.

## Pasta de trabalho

Por padrão o Codex só conversa: ele trabalha numa pasta vazia do CodexVox.
Para ele ler os arquivos de um projeto, escolha a pasta de trabalho no menu
(Escolher a pasta de trabalho) ou com o comando `/pasta`.

No campo que se abre, no padrão do Dosvox, cole o caminho da pasta e tecle
Enter. As setas para cima e para baixo percorrem os diretórios preferidos do
Dosvox (a seção `[PREFERIDOS]` do `Dosvox.ini`), falando o nome de cada um, e na
volta aparece "Sem pasta de trabalho", que tira a pasta. Esc cancela, e Enter
com o campo vazio também. Só entram as pastas que existem, sem repetição, e as
pastas especiais do Windows que o Dosvox escreve com asterisco, como
`*Personal` e `*Desktop`, são resolvidas pelo programa. Com `/pasta` seguido do
caminho, a escolha é direta.

Antes de trocar, o programa pede confirmação com S ou N, porque **os arquivos
que o Codex ler são enviados ao serviço da OpenAI**. Escolha a pasta do
projeto, nunca uma pasta com dados pessoais. A escolha vale só até fechar o
programa. Por padrão o Codex continua em modo somente leitura: ele lê, mas não
altera nada. Para deixá-lo mexer nos arquivos, use o modo agente.

Cada pasta de trabalho tem a sua própria conversa, guardada em
`%APPDATA%\CodexVox\conversas`. Ao voltar a uma pasta, mesmo depois de fechar o
programa, o Codex continua de onde parou, e o programa avisa. `/nova` recomeça
só a conversa da pasta em uso. O modo agente tem uma conversa separada em cada
pasta, porque o Codex mantém a permissão com que a conversa nasceu (só leitura
ou escrita).

## Modo agente

No modo agente o Codex pode **criar, alterar e apagar arquivos** da pasta de
trabalho para cumprir o que você pedir, por exemplo "crie um script que..." ou
"corrija o erro deste arquivo". Ele nunca fica ligado ao abrir o programa.

Como usar:

1. Escolha a pasta de trabalho (`/pasta`).
2. Ligue o modo (`/agente` ou o item Modo agente do menu) e confirme com S. O
programa avisa o que o Codex poderá fazer e que o que ele ler vai para a
OpenAI. Trocar de pasta desliga o modo.
3. O prompt passa a ser "Peça ao Codex.". Faça o pedido. O programa fala
"Executando um comando." e o nome de cada arquivo criado, alterado ou apagado, e
Esc cancela o pedido.
4. Ao terminar, o programa lê a resposta do Codex e diz o que mudou na pasta,
comparando com uma cópia de segurança, por exemplo: "Criou 1 arquivo: novo.py.
Alterou 2 arquivos: a.py, b.py." Essa contagem vale mesmo se o pedido falhar ou
for cancelado.
5. Se não gostou, `/desfazer` devolve à pasta os arquivos alterados ou apagados,
como estavam antes do último pedido, depois de confirmar com S. Os arquivos
novos não são apagados.

Proteções: antes de cada pedido o programa copia a pasta para
`%APPDATA%\CodexVox\copias` e guarda as três últimas. Por isso o modo agente
não liga em pastas com mais de 100 megabytes, na raiz de um disco nem na pasta
do usuário. O Codex só escreve dentro da pasta de trabalho (`workspace-write`);
o acesso total ao computador nunca é usado, e a rede costuma ficar bloqueada
nesse nível. Um pedido leva no máximo 30 minutos. Não ligue o modo agente em
pastas com dados sensíveis.

## Comando direto ao Codex

Para quem conhece a linha de comando do Codex: `/codex` seguido dos argumentos
faz o mesmo que digitar `codex` e os argumentos no prompt de comando, e o
programa mostra e fala o resultado. A palavra `codex` no começo é opcional.
Exemplos:

    /codex --version
    /codex login status
    /codex exec --help
    /codex --help

O comando roda na pasta de trabalho, sem teclado: o que pedir uma resposta
interativa falha em vez de travar, então comandos que abrem a tela do Codex não
servem aqui. Esc cancela, e o tempo máximo é de 5 minutos. Não há shell: `&`,
`|` e `>` são só argumentos, e as aspas agrupam palavras. No Windows, escreva os
caminhos com a barra invertida normal e, se tiverem espaços, entre aspas.

A saída aparece na tela, sem as cores do terminal, e é falada. Se passar de 12
linhas, ela também é gravada no `resposta.txt`, para ler no Edivox com
`/editor` (isso substitui a última resposta guardada).

Opções que tiram ou afrouxam a proteção do Codex, como `--yolo`,
`--dangerously-bypass-approvals-and-sandbox`, `--full-auto` e
`danger-full-access` ou `workspace-write` em `-c` e `--sandbox`, pedem
confirmação com S. Fora do modo agente, o que o Codex alterar por aqui **não tem
cópia de segurança nem `/desfazer`**, e o que ele ler vai para a OpenAI.

## Sons e falas gravadas

O programa toca um som ao abrir (`abertura`) e outro ao fechar (`fim`). Além
disso, as falas que nunca mudam, como "Pergunte ao Codex." e "Consultando o
Codex. Aguarde.", podem ser gravadas, em vez de passarem pelo sintetizador a
cada uso. O texto continua aparecendo na tela.

Os arquivos ficam na pasta `sons`, ao lado do `CodexVox.exe` (na versão do
código-fonte, ao lado do `codexvox.py`), em WAV ou MP3, e o nome não leva a
extensão no código. Nenhum é obrigatório: o que faltar é falado pelo
sintetizador, como antes. Falas com conteúdo variável, como as respostas do
Codex e as mensagens de erro, nunca são gravadas.

Os nomes dos arquivos e o texto de cada fala estão na tabela `FALAS`, no
`codexvox.py`: o arquivo é `nome.wav`, com o nome da esquerda. Grave o texto,
salve com aquele nome e coloque na pasta `sons`. Se mudar o texto de uma fala no código, regrave o arquivo.
Uma tecla pressionada durante uma fala gravada a interrompe e fica para a
leitura seguinte (padrão do Dosvox); durante a abertura e o fim, a tecla é
descartada.

O som usa o `sv.toca`, que depende do `som.py` (módulo do
sv, em LGPL-3.0, incluído nesta pasta). Ele precisa ficar junto do `sv.py`.

## Segurança e privacidade

- O Codex roda em modo somente leitura (`sandbox_mode="read-only"`), exceto
no modo agente, em que só pode escrever na pasta de trabalho
(`sandbox_mode="workspace-write"`). Somente leitura ainda permite **ler**
arquivos do computador.

- Cada pergunta é enviada ao serviço do Codex (OpenAI). Não use dados
pessoais sensíveis nem senhas.

## Testar sem o Codex

    python codexvox.py --demo # interface com respostas de mentira
    python -m unittest discover -s tests -v # 264 testes, com um "Codex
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
esgotado). As conversas ficam em `%APPDATA%\CodexVox\conversas`, um arquivo `.id`
por pasta de trabalho (`codexvox.id` quando não há pasta).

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

- **A instalação falha com "HTTP Error 403: rate limit exceeded" no log:** o
GitHub limita a 60 por hora os pedidos da sua internet à lista de versões, e
em rede compartilhada (escola, operadora) outras pessoas gastam esse limite. O
programa agora baixa pelo link direto quando isso acontece. Em versões
anteriores, bastava tentar de novo uma hora depois.

- **O programa fecha de repente, sem dizer nada:** envie o `codexvox.log`, em
`%APPDATA%\CodexVox`. Se foi uma falha do Windows ou do dvcs, a última linha do
log traz o rastro dela ("Windows fatal exception"), e a linha `início, versão`
mostra qual versão rodava.

- **Não sei qual versão estou usando:** digite `/sobre`. A primeira frase diz a
versão, e ela também fica na primeira linha de cada execução do
`codexvox.log`. Se você abre o programa pelo menu de rede do Dosvox, confira
se ele aponta para a pasta da versão nova.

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
menu usa `sv.Menu`, do módulo `menu.py`, e os sons usam o `som.py`: ambos
precisam estar junto do `sv.py`
(sem o `menu.py`, o programa avisa e segue só com os comandos com barra). O
executável foi testado do início ao fim (instalação do Codex, `/configurar`,
pergunta e contexto). A pasta `sons` não vai dentro do executável: copie-a ao
lado dele.


## Limites conhecidos

- Testado no PyVox (DOSVOX) e no VS Code com o módulo `sv` do autor. As
funções de voz e de teclado em `codexvox.py` (`escreve`, `inicia`, `le`,
`le_pergunta`, `tecla`, `soletra` e o menu) são os pontos que tocam o `sv`.
Atenção: o primeiro parâmetro de `sv.le` é `mudo`, então use sempre argumentos
nomeados (`sv.le(edita=True)`, `sv.le(tecla=True)`); o aviso é falado antes,
com `escreve`.

- O Codex é um agente de código: a resposta pode levar dezenas de segundos. O
tempo máximo é de 5 minutos (30 no modo agente).

## Licença

Veja o arquivo [LICENSE](LICENSE). O dvcs tem a licença do seu autor e não
faz parte desta.

## Créditos

- Primeira versão, em ScriptVox, e ideia original: Jonas Macedo
- Pedido: Antonio Muniz
- Versão em Python com dvcs e sv: Caio Gustavo Rodrigues Grizosto
- dvcs: Thiago Seus
