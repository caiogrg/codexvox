"""CodexVox: conversa por voz com o Codex dentro do DOSVOX (dvcs + sv)."""
from __future__ import annotations
import faulthandler
import os
import subprocess
import sys
import time
import traceback
import webbrowser
from pathlib import Path
import ponte
try:
    import sv
    erro_sv = ""
except ImportError as erro:
    sv, erro_sv = None, str(erro)  # sem o sv, cai para o console comum (útil para testar)

# --- textos ---
VERSAO = "1.4"
CREDITOS = (
    "CodexVox, versão " + VERSAO + ". Primeira versão, em ScriptVox: Jonas Macedo. "
    "Pedido: Antonio Muniz. "
    "Versão em Python com dvcs e sv: Caio Gustavo Rodrigues Grizosto."
)
INICIO = "Digite sua pergunta e Enter. Enter sem texto abre o menu."
AJUDA = (
    "Digite sua pergunta e Enter. "
    "Enter sem texto ou uma seta abre o menu. "
    "Esc encerra. "
    "Comandos com barra: "
    "barra nova começa outra conversa, "
    "barra configurar conecta o Codex a uma conta pelo navegador, "
    "barra desconectar sai da conta, "
    "barra pasta escolhe a pasta de trabalho do Codex, "
    "barra agente liga ou desliga o modo agente, em que o Codex pode alterar arquivos da pasta, "
    "barra desfazer volta os arquivos ao que eram antes do último pedido, "
    "barra codex passa um comando direto ao Codex, "
    "barra editor abre a última resposta no Edivox, "
    "barra sobre mostra os créditos, "
    "barra sair encerra."
)
TAMANHO_PERGUNTA = 500
# falas fixas curtas: chave = nome do arquivo em sons/<chave>.wav; sem o arquivo, o texto é falado pelo sintetizador
FALAS = {
    "inicio": INICIO, "pergunte": "Pergunte ao Codex.", "consultando": "Consultando o Codex. Aguarde.",
    "ate_logo": "Até logo.", "conversa_nova": "Conversa nova.",
    "tecle_para_sair": "Tecle qualquer tecla para sair.", "sem_resposta": "Ainda não há resposta para abrir.",
    "menu_indisponivel": "O menu não está disponível. Use os comandos com barra.",
    "peca": "Peça ao Codex.", "trabalhando": "O Codex está trabalhando. Aguarde. Esc cancela.",
    "ja_conectado": "O Codex já está conectado a uma conta.", "login_cancelado": "Login cancelado.",
    "sem_endereco": "Ainda não tenho o endereço.", "login_pronto": "Pronto. O Codex está conectado.",
    "login_nao_concluido": "O login não foi concluído. Tente logar novamente.",
    "nao_conectado": "O Codex não está conectado a nenhuma conta.",
    "desconectar_pergunta": "Desconectar a conta do Codex? Tecle S para sim ou N para não.",
    "desconexao_cancelada": "Cancelado. A conta continua conectada.",
    "desconectada": "Conta desconectada. Para conectar de novo, use Conectar a conta, ou digite barra configurar.",
    "codex_ausente": "O Codex não foi encontrado ou não está funcionando.",
    "instalar_pergunta": "Deseja instalá-lo agora? Digite S para sim ou N para não.",
    "codex_necessario": "O Codex é necessário para utilizar este programa.",
    "preparando": "Preparando a instalação do Codex. Aguarde. Esc cancela.",
    "ainda_instalando": "Ainda instalando. Esc cancela.",
    "instalado": "Instalação concluída. Se ainda não conectou sua conta, digite barra configurar.",
}
# textos longos ou que o leitor de telas já fala sozinho (porcentagens): nunca são gravados, o sintetizador os fala
TEXTOS = {
    "sobre": CREDITOS,
    "login_navegador": "O Codex vai abrir o navegador. Entre na sua conta e aceite o acesso. "
                       "Tecle A se o navegador não abrir, ou Esc para cancelar.",
    "login_codigo": "Vou abrir o navegador. Entre na sua conta e digite o código que vou soletrar. "
                    "Este modo só funciona se o login por código estiver ativado nas configurações de segurança do ChatGPT.",
    "login_teclas": "Tecle C para ouvir o código de novo, A para abrir o navegador de novo, ou Esc para cancelar.",
    "pasta_instrucao": "Cole o caminho da pasta e tecle Enter. As setas para cima e para baixo escolhem as pastas "
                       "preferidas do Dosvox. Esc cancela.",
}
CHAVES = {texto: chave for chave, texto in FALAS.items()}  # texto -> chave, para o escreve achar o arquivo
ITENS_MENU = [("Fazer uma pergunta", ""), ("Nova conversa", "/nova"), ("Conectar a conta", "/configurar"),
              ("Desconectar a conta", "/desconectar"), ("Escolher a pasta de trabalho", "/pasta"),
              ("Modo agente", "/agente"), ("Desfazer o último pedido", "/desfazer"),
              ("Abrir a última resposta no Edivox", "/editor"), ("Ajuda", "/ajuda"),
              ("Sobre e créditos", "/sobre"), ("Sair", "/sair")]

# --- diagnóstico (a janela do dvcs pode esconder erros; tudo vai para codexvox.log) ---
def registra(texto: str) -> None:
    pasta = ponte.pasta_estado()
    pasta.mkdir(parents=True, exist_ok=True)
    with open(pasta / "codexvox.log", "a", encoding="utf-8") as arquivo:
        arquivo.write(texto + "\n")

ARQUIVO_FALHA = []  # mantém aberto o arquivo do faulthandler enquanto o programa roda
def ativa_registro_de_falha() -> None:
    # uma falha nativa (como a da janela do dvcs) derruba o Python sem traceback; o faulthandler deixa o rastro no log
    try:
        pasta = ponte.pasta_estado()
        pasta.mkdir(parents=True, exist_ok=True)
        ARQUIVO_FALHA.append(open(pasta / "codexvox.log", "a", encoding="utf-8"))
        faulthandler.enable(file=ARQUIVO_FALHA[-1])
    except Exception:
        pass
# --- voz (únicos pontos que tocam o sv; ajuste aqui se a assinatura for outra) ---
def largura_da_tela() -> int:
    try:
        return max(20, sv.tela(tamanho=True)[0] - 1)  # uma coluna a menos: na última o console quebra sozinho
    except Exception:
        return 79
def na_tela(texto: str) -> None:
    # escreve sem falar, quebrando por palavras na largura da janela (o console quebraria no meio das palavras)
    largura = largura_da_tela()
    sv.escreve([linha for paragrafo in str(texto).split("\n") for linha in ponte.quebra(paragrafo, largura)], mudo=True, lista=True)
def escreve(texto: str) -> None:
    if not sv:
        print(texto)
        return
    na_tela(texto)
    if texto in CHAVES:  # fala fixa: toca o WAV (uma tecla o interrompe); sem o arquivo, o sintetizador fala
        if not sv.toca(CHAVES[texto]):
            sv.fala(texto)
    else:
        sv.fala(texto, espera=False)
def inicia() -> None:
    if sv:
        sv.inicia()
        sv.pasta_som(str(pasta_sons()))  # onde o sv.toca procura os arquivos de som
def le(aviso: str, tecla: bool = False) -> str:
    escreve(aviso)  # o primeiro parâmetro de sv.le é `mudo`: passar o aviso ali deixaria a leitura sem voz
    if tecla:  # uma tecla só, sem Enter; devolve em minúsculas
        lida = sv.le(tecla=True) if sv else input()[:1]
        texto = (lida.decode("latin-1") if isinstance(lida, bytes) else str(lida or "")).lower()
    else:
        texto = (sv.le() if sv else input()) or ""
    return "" if "\x1b" in texto else texto  # Esc é o padrão do DOSVOX para sair
def espera_tecla() -> None:
    # a janela fecha assim que o programa termina: sem isso o usuário não ouve o motivo
    escreve(FALAS["tecle_para_sair"])
    sv.le(tecla=True) if sv else input()
def escreve_linhas(linhas: list[str]) -> None:
    for linha in linhas:
        escreve(linha)
def soletra(texto: str) -> None:
    sv.soletra(texto) if sv else print(" ".join(texto))
def tecla() -> str:
    # tecla pendente em minúsculas ("esc" para o Esc); "" se nenhuma
    if not (sv and sv.teclado()):
        return ""
    lida = sv.le(tecla=True)
    lida = lida.decode("latin-1") if isinstance(lida, bytes) else str(lida)
    return "esc" if lida == "\x1b" else lida.lower()
# --- sons (pasta sons ao lado do programa, tocados pelo sv.toca; sem o arquivo, nada toca e a fala sai pelo sintetizador) ---
def pasta_sons() -> Path:
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    return Path(os.environ.get("CODEXVOX_SONS") or base / "sons")
def toca_som(nome: str) -> bool:
    # abertura e fim: uma tecla pula o som e é descartada (devolve=False). False se não há o arquivo
    return bool(sv and hasattr(sv, "toca") and sv.toca(nome, True, False))
def gravada(chave: str) -> bool:
    return any((pasta_sons() / (chave + extensao)).is_file() for extensao in (".wav", ".mp3"))
def linhas_das_falas(so_as_que_faltam: bool = False) -> list[str]:
    return ["%s.wav: %s" % (chave, texto) for chave, texto in FALAS.items() if not (so_as_que_faltam and gravada(chave))]
def caminho_curto(caminho: str) -> str:
    # no Windows, o nome 8.3 não tem espaços e é mais curto; se o disco não o tiver, devolve o caminho como está
    try:
        import ctypes
        saida = ctypes.create_unicode_buffer(32768)
        return saida.value if ctypes.windll.kernel32.GetShortPathNameW(caminho, saida, len(saida)) else caminho
    except Exception:
        return caminho
def configuraDosvox():
    """Registra o programa no Dosvox.ini, só na versão compilada e se a Rede20 estiver livre: a interpretada (de teste) não mexe na instalação."""
    if not sv: return
    if not getattr(sys, 'frozen', False): return
    caminho = os.path.abspath(sys.executable)  # o .exe de verdade; sys.argv[0] é relativo à pasta de onde o DOSVOX o chamou
    if " " in caminho or len(caminho) > 60:  # o Dosvox não põe aspas no comando: espaço quebra o caminho
        caminho = caminho_curto(caminho)
    if " " in caminho or "," in caminho:  # a linha do ini separa os campos por vírgula
        escreve("O CodexVox não foi registrado nos programas de rede do Dosvox, porque o caminho da pasta tem espaços ou vírgulas. "
                "Mova a pasta para C:\\Winvox\\CodexVox e abra o programa de novo.")
        return
    # Rede20: o Dosvox oficial vai só até a Rede15 (da rede21 em diante são menus de outros programas)
    atual = str(sv.sintAmbiente("PROGREDE", "Rede20") or "")
    meu_caminho_mudou = ",-codex," in atual and not atual.startswith(f"k,{caminho},")  # a pasta do programa foi movida
    if not atual or meu_caminho_mudou:
        sv.escreve("Configurando o CodexVox para abrir nos programas de rede do Dosvox. Aguarde.")
        sv.sintGravaAmbiente("PROGREDE", "Rede20", f"k,{caminho},-codex, Inteligência artificial para o Dosvox")
        escreve("Pronto. Se quiser, pode abrir o CodexVox pela Opção R de rede, e K pro Codexvox, no Dosvox.")

# --- navegador ---
def abre_endereco(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception as erro:
        registra("não consegui abrir o navegador: " + str(erro))
# --- pergunta ---
def mesma_tecla(lida, nome: str) -> bool:
    constante = getattr(sv, nome, None)
    if isinstance(lida, str) and isinstance(constante, bytes):
        lida = lida.encode("latin-1", "replace")
    return constante is not None and lida == constante
def nome_tecla(lida) -> str:
    # "enter", "esc", "seta" (cima, baixo, esquerda ou direita) ou "outra"
    if not sv:
        return "enter"
    for nome, constante in (("enter", "ENTER"), ("esc", "ESC"), ("seta", "CIMA"), ("seta", "BAIXO"),
                            ("seta", "ESQUERDA"), ("seta", "DIREITA")):
        if mesma_tecla(lida, constante):
            return nome
    return "outra"
def nova_linha() -> None:
    # a edição do sv (sv.le com edita=True) não leva o cursor para a linha de baixo ao terminar
    if sv:
        sv.escreve("", mudo=True)
def le_pergunta(aviso: str) -> tuple[str, str]:
    # texto digitado e a tecla que terminou a leitura (sv.le com edita=True devolve as duas)
    escreve(aviso)
    if not sv:
        return input() or "", "enter"
    texto, lida = sv.le(edita=True, tamanho=TAMANHO_PERGUNTA)
    if texto:
        nova_linha()  # sem isso a próxima mensagem escreve por cima do que foi digitado e deixa sobras no fim da linha
    nome = nome_tecla(lida)
    if nome == "outra":  # fica no log para sabermos o valor real das teclas que o sv devolve
        registra("tecla que terminou a leitura: %r" % (lida,))
    return texto or "", nome

# --- menu ---
def menu(itens: list[str]) -> str:
    # abre um menu e devolve o texto do item escolhido; "" se o usuário voltou com Esc ou se o menu não está disponível
    if not sv:
        escreve_linhas(["%d. %s" % (i + 1, n) for i, n in enumerate(itens)])
        escolha = input("Número: ").strip()
        return itens[int(escolha) - 1] if escolha.isdigit() and 0 < int(escolha) <= len(itens) else ""
    try:
        sv.tela(limpa=True)
        tecla, item = sv.Menu(1, 1, itens).executa()
        sv.tela(limpa=True)
    except (ImportError, AttributeError) as erro:  # o menu.py não está junto do programa
        registra("menu: " + str(erro))
        escreve(FALAS["menu_indisponivel"])
        return ""
    return "" if nome_tecla(tecla) == "esc" else item
def escolhe_item() -> str:
    # devolve o comando do item escolhido; "" se o usuário só voltou (Esc ou "Fazer uma pergunta")
    item = menu([nome for nome, _ in ITENS_MENU])
    return dict(ITENS_MENU)[item] if item else ""

# --- conversa ---
def abre_editor(codex) -> None:
    arquivo = codex.pasta / "resposta.txt"
    edivox = r"C:\Winvox\edivox.exe"
    if not arquivo.exists():
        escreve(FALAS["sem_resposta"])
    elif os.path.exists(edivox):
        subprocess.Popen([edivox, str(arquivo)])
    elif hasattr(os, "startfile"):
        os.startfile(str(arquivo))
    else:
        escreve("A resposta está em " + str(arquivo))

def avisa_login(url: str, codigo: str, por_codigo: bool) -> None:
    if not por_codigo:
        escreve(TEXTOS["login_navegador"])
        return
    escreve(TEXTOS["login_codigo"])
    abre_endereco(url)
    soletra(codigo)
    escreve(TEXTOS["login_teclas"])

# --- pasta de trabalho ---
SEM_PASTA = "Sem pasta de trabalho"
def direcao_seta(lida) -> int:
    # -1 seta para cima, +1 para baixo, 0 outra tecla; o sv devolve b"P" para a seta para baixo, que não é a constante BAIXO
    if mesma_tecla(lida, "CIMA"):
        return -1
    if mesma_tecla(lida, "BAIXO"):
        return 1
    return {b"H": -1, b"P": 1, "H": -1, "P": 1, 72: -1, 80: 1}.get(lida, 0)
def le_pasta(preferidas: list[tuple[str, str]]) -> tuple[str, str] | None:
    """Campo do caminho, no padrão do Dosvox: cole o caminho e tecle Enter; seta para cima ou para baixo percorre as pastas
    preferidas (e, no fim da volta, "Sem pasta de trabalho"). Devolve (caminho, nome falado), ("", ...) para tirar a pasta,
    ou None se o usuário desistiu (Esc, ou Enter com o campo vazio)."""
    itens = preferidas + [(SEM_PASTA, "")]
    escreve(TEXTOS["pasta_instrucao"])
    texto, atual = "", None
    while True:
        if sv:
            texto, lida = sv.le(edita=True, term=texto, tamanho=260)
            texto = texto or ""
        else:
            texto, lida = input() or "", "enter"
        nome = nome_tecla(lida)
        passo = direcao_seta(lida)
        if nome == "esc":
            return None
        if passo:
            atual = (0 if passo > 0 else len(itens) - 1) if atual is None else (atual + passo) % len(itens)
            texto = itens[atual][1]
            if sv:
                nova_linha()  # a edição deixa o cursor no começo do campo: sem a quebra de linha o nome escreve por cima dele
            escreve(itens[atual][0])
        elif nome == "enter":
            texto = texto.strip().strip('"')
            escolhido = itens[atual] if atual is not None else ("", "")
            if not texto:
                return ("", SEM_PASTA) if escolhido[0] == SEM_PASTA else None
            return texto, escolhido[0] if texto == escolhido[1] else ""  # o nome só vale se o caminho não foi editado
def pasta_de_trabalho(codex, caminho: str = "") -> None:
    nome = ""
    if not caminho:
        escolha = le_pasta(ponte.pastas_preferidas(sv.sintAmbiente) if sv else [])
        if escolha is None:
            return
        caminho, nome = escolha
    if not caminho:
        codex.muda_pasta(None)
        escreve("O Codex não tem mais pasta de trabalho e só conversa." + continua(codex))
        return
    if not os.path.isdir(caminho):
        escreve("Essa pasta não existe.")
        return
    nome = nome or os.path.basename(os.path.normpath(caminho)) or caminho  # o nome da preferida é o que o usuário conhece do Dosvox
    if le("Pasta %s. O Codex poderá ler os arquivos dela, e o que ele ler é enviado ao serviço da OpenAI. "
          "Tecle S para sim ou N para não." % nome, tecla=True).strip().lower() not in ("s", "sim"):
        escreve("Cancelado. A pasta de trabalho continua a mesma.")
        return
    try:
        codex.muda_pasta(caminho)
    except ponte.ErroCodex as erro:
        escreve(str(erro))
        return
    escreve("Pasta de trabalho: %s.%s" % (nome, continua(codex)))

# --- login ---
def configurar(codex, por_codigo: bool = False) -> None:
    if codex.logado():
        escreve(FALAS["ja_conectado"])
        return
    try:
        login = codex.inicia_login(por_codigo)
        url, codigo = login.instrucoes()
    except ponte.ErroCodex as erro:
        registra("login: " + str(erro) + "\n" + erro.detalhe)
        escreve(str(erro) + " Se continuar, no prompt de comando digite: codex login.")
        return
    avisa_login(url, codigo, por_codigo)
    while not login.terminou():
        apertada = tecla()
        if apertada == "esc":
            login.cancela()
            escreve(FALAS["login_cancelado"])
            return
        if apertada == "c" and codigo:
            soletra(codigo)
        if apertada == "a":
            login.recolhe()
            url = ponte.acha_instrucoes(login.linhas)[0]
            if url:
                abre_endereco(url)
            else:
                escreve(FALAS["sem_endereco"])
        time.sleep(0.3)
    registra("login: " + "\n".join(l for l in login.bruto().splitlines()
                                   if not (ponte.CODIGO_LOGIN.match(l) or ponte.URL_LOGIN.search(l))))
    escreve(FALAS["login_pronto"] if codex.logado() else FALAS["login_nao_concluido"])

# --- logout ---
def desconectar(codex) -> None:
    if not codex.logado():
        escreve(FALAS["nao_conectado"])
        return
    if le(FALAS["desconectar_pergunta"], tecla=True).strip().lower() not in ("s", "sim"):
        escreve(FALAS["desconexao_cancelada"])
        return
    try:
        codex.desconecta()
    except ponte.ErroCodex as erro:
        registra("logout: " + str(erro))
        escreve(str(erro))
        return
    escreve(FALAS["desconectada"])

# --- comandos ---
def comando(texto: str, codex) -> None:
    argumento = texto.partition(" ")[2].strip().strip('"')  # o que vem depois do comando, com as maiúsculas originais
    bruto = texto.partition(" ")[2].strip()  # o mesmo, com as aspas: o /codex as repassa ao Codex
    texto = texto.lower()
    if texto == "/nova":
        codex.nova()
        escreve(FALAS["conversa_nova"])
    elif texto.split()[0] in ("/configurar", "/desconectar"):
        try:
            if texto.startswith("/desconectar"):
                desconectar(codex)
            else:
                configurar(codex, "codigo" in texto or "código" in texto)
        except Exception as erro:  # a janela do dvcs não pode fechar sem explicar
            registra(traceback.format_exc())
            escreve("Erro inesperado: " + str(erro))
    elif texto.split()[0] == "/pasta":
        pasta_de_trabalho(codex, argumento)
    elif texto.split()[0] in ("/agente", "/desfazer"):
        try:
            modo_agente(codex) if texto.startswith("/agente") else desfazer(codex)
        except Exception as erro:  # a janela do dvcs não pode fechar sem explicar
            registra(traceback.format_exc())
            escreve("Erro inesperado: " + str(erro))
    elif texto.split()[0] == "/codex":
        try:
            comando_codex(codex, bruto)
        except Exception as erro:  # a janela do dvcs não pode fechar sem explicar
            registra(traceback.format_exc())
            escreve("Erro inesperado: " + str(erro))
    elif texto.split()[0] == "/falas":  # de desenvolvimento: fora da ajuda, do menu e do README
        falas_do_programa(codex, "todas" in texto)
    elif texto == "/editor":
        abre_editor(codex)
    elif texto == "/sobre":
        escreve(TEXTOS["sobre"])
    else:
        escreve(AJUDA)  # longa e sujeita a mudar a cada comando novo: fica fora das falas gravadas

# --- comando livre (/codex) ---
LINHAS_NA_TELA = 12  # saídas mais longas também vão para o resposta.txt, para ler no Edivox
def comando_codex(codex, texto: str) -> None:
    # /codex <argumentos>: o mesmo que `codex <argumentos>` no prompt de comando, na pasta de trabalho
    if not texto:
        escreve("Digite barra codex e o comando do Codex, sem a palavra codex. Exemplos: barra codex --version, barra codex login status.")
        return
    try:
        args = ponte.divide_comando(texto)
    except ponte.ErroCodex as erro:
        escreve(str(erro))
        return
    if args and args[0].lower() == "codex":
        args = args[1:]
    if ponte.perigoso(args) and le("Atenção: este comando tira ou afrouxa a proteção do Codex, que poderá mexer em arquivos sem a cópia "
                                   "de segurança e sem barra desfazer. Tecle S para executar ou N para cancelar.", tecla=True).strip().lower() not in ("s", "sim"):
        escreve("Cancelado. Nada foi executado.")
        return
    escreve("Executando no Codex. Aguarde. Esc cancela.")
    try:
        codigo, saida = codex.comando_livre(args, lambda: tecla() == "esc")
    except ponte.Cancelado:
        escreve("Comando cancelado.")
        return
    except ponte.ErroCodex as erro:
        registra("comando livre: " + str(erro))
        escreve(str(erro))
        return
    linhas = [l.rstrip() for l in saida.split("\n") if l.strip()]
    escreve_linhas(linhas or ["O comando não escreveu nada."])
    if len(linhas) > LINHAS_NA_TELA:
        ponte.salva_resposta(saida, codex.pasta)
        escreve("A saída completa está no Edivox: digite barra editor.")
    if codigo != 0:
        escreve("O comando terminou com erro, código %d." % codigo)

# --- falas gravadas (desenvolvimento) ---
def falas_do_programa(codex, todas: bool = False) -> None:
    # /falas mostra as falas fixas que ainda não têm arquivo em sons/; /falas todas, todas elas. A lista vai para a tela e para o Edivox
    linhas = linhas_das_falas(not todas)
    if not linhas:
        escreve("Todas as falas fixas já têm arquivo gravado.")
        return
    na_tela("\n".join(linhas)) if sv else print("\n".join(linhas))
    ponte.salva_resposta("\n".join(linhas), codex.pasta)
    escreve("%d de %d falas%s. A lista está na tela e no Edivox: digite barra editor." % (len(linhas), len(FALAS), "" if todas else " sem arquivo"))

# --- modo agente ---
MAX_NARRACOES = 15  # passando disso o que mudou vem só no resumo final
def continua(codex) -> str:
    # depois de trocar de pasta ou de modo: avisa se há uma conversa guardada que será retomada
    return " A conversa anterior continua. Digite barra nova para recomeçar." if codex.conversa() else ""
def nome_da_pasta(codex) -> str:
    return os.path.basename(os.path.normpath(str(codex.trabalho))) or str(codex.trabalho)
def modo_agente(codex) -> None:
    if codex.agente:
        codex.desliga_agente()
        escreve("Modo agente desligado. O Codex volta a só ler." + continua(codex))
        return
    try:
        codex.confere_agente()
    except ponte.ErroCodex as erro:
        escreve(str(erro))
        return
    if le("Modo agente na pasta %s. O Codex poderá criar, alterar e apagar arquivos dela, e o que ele ler é enviado ao serviço "
          "da OpenAI. Antes de cada pedido o programa faz uma cópia de segurança, e barra desfazer restaura. Esc cancela um "
          "pedido. Tecle S para sim ou N para não." % nome_da_pasta(codex), tecla=True).strip().lower() not in ("s", "sim"):
        escreve("Cancelado. O modo agente continua desligado.")
        return
    codex.liga_agente()
    escreve("Modo agente ligado na pasta %s.%s" % (nome_da_pasta(codex), continua(codex)))
def relata_mudancas(codex) -> None:
    # depois de cada pedido no modo agente: o que mudou na pasta, comparado com a cópia de segurança
    mudancas = getattr(codex, "mudancas", None)
    if not getattr(codex, "agente", False) or mudancas is None:
        return
    if mudancas.vazia():
        escreve("Nenhum arquivo foi alterado.")
    else:
        escreve(ponte.resume_mudancas(mudancas) + " Digite barra desfazer para voltar ao que era antes.")
def desfazer(codex) -> None:
    mudancas = codex.mudancas_desde_a_copia()
    if mudancas is None:
        escreve("Não há cópia de segurança desta pasta.")
        return
    voltam = mudancas.alterados + mudancas.apagados
    if not voltam:
        escreve("Nada para desfazer." if mudancas.vazia() else "Só há arquivos novos, e eles não são apagados. Nada foi restaurado.")
        return
    if le("Voltar %d arquivo%s ao que %s antes do último pedido: %s. Arquivos novos continuam na pasta. Tecle S para sim ou N para não."
          % (len(voltam), "s" if len(voltam) > 1 else "", "eram" if len(voltam) > 1 else "era", ", ".join(voltam[:8])), tecla=True
          ).strip().lower() not in ("s", "sim"):
        escreve("Cancelado. Nada foi restaurado.")
        return
    codex.desfaz()
    novos = (" Arquivos novos que ficaram: %s." % ", ".join(mudancas.criados[:8])) if mudancas.criados else ""
    escreve("Pronto. %d arquivo%s restaurado%s.%s" % (len(voltam), "s" if len(voltam) > 1 else "", "s" if len(voltam) > 1 else "", novos))

# --- pergunta ---
def responde(texto: str, codex) -> None:
    agente = getattr(codex, "agente", False)
    escreve(FALAS["trabalhando"] if agente else FALAS["consultando"])
    narradas = [0]
    def narra(evento: dict) -> None:
        frase = ponte.narracao(evento, codex.trabalho)
        if frase and narradas[0] < MAX_NARRACOES:
            narradas[0] += 1
            escreve(frase)
    try:
        bruta = codex.pergunta(texto, narra if agente else None, lambda: tecla() == "esc")  # Esc cancela
    except ponte.Cancelado:
        escreve("Pedido cancelado.")
        relata_mudancas(codex)
        return
    except ponte.ErroCodex as erro:
        registra("pergunta: " + str(erro) + ("\n" + erro.detalhe if erro.detalhe else ""))  # o texto original do Codex, para diagnóstico
        escreve(str(erro))
        relata_mudancas(codex)
        return
    except Exception as erro:  # a janela do dvcs não pode fechar sem explicar
        registra("pergunta: " + traceback.format_exc())
        escreve("Erro inesperado: " + str(erro))
        relata_mudancas(codex)
        return
    ponte.salva_resposta(bruta, codex.pasta)
    escreve_linhas(ponte.limpa_fala(bruta))
    relata_mudancas(codex)

# --- instalação do Codex ---
def espera_instalacao():
    # chamada pela ponte durante a instalação: Esc cancela; fala o tamanho, cada 10% e, se ficar calado, lembra
    estado = {"chamadas": 0, "ultimo": 0, "tamanho": False, "marco": 0}
    def fala(texto: str) -> None:
        estado["ultimo"] = estado["chamadas"]
        escreve(texto)
    def progresso(feito: int = 0, total: int = 0) -> bool:
        estado["chamadas"] += 1
        if tecla() == "esc":
            return True
        if total and not estado["tamanho"]:
            estado["tamanho"] = True
            fala("O Codex tem %d megabytes. Vou avisar o andamento. Esc cancela." % (total >> 20))
        elif total and feito * 10 // total > estado["marco"]:
            estado["marco"] = feito * 10 // total
            fala("%d por cento." % (estado["marco"] * 10))
        elif estado["chamadas"] - estado["ultimo"] >= 20:
            fala(FALAS["ainda_instalando"])
        return False
    return progresso

def instala_codex_se_necessario() -> int:
    """Devolve 0 se o Codex está pronto para uso; 1 se o usuário recusou ou a instalação falhou."""
    if not ponte.precisa_instalar_codex():
        return 0
    escreve(FALAS["codex_ausente"])
    if le(FALAS["instalar_pergunta"], tecla=True).strip().lower() not in ("s", "sim"):
        escreve(FALAS["codex_necessario"])
        return 1
    escreve(FALAS["preparando"])
    try:
        ponte.instala_codex(espera_instalacao())
    except ponte.ErroCodex as erro:
        registra("instalação: " + str(erro))
        escreve(str(erro))
        return 1
    except Exception as erro:  # nada pode fechar a janela sem explicar
        registra("instalação: " + traceback.format_exc())
        escreve("Erro inesperado na instalação: " + str(erro))
        return 1
    escreve(FALAS["instalado"])
    return 0

# --- programa ---
def principal(argv: list[str]) -> int:
    inicia(); toca_som("abertura"); configuraDosvox()
    if "--demo" not in argv and instala_codex_se_necessario():
        espera_tecla()
        return 1
    try:
        codex = ponte.Demonstracao() if "--demo" in argv else ponte.Codex()
    except ponte.ErroCodex as erro:
        escreve(str(erro))
        espera_tecla()
        return 1
    escreve(FALAS["inicio"])
    if sv: sv.janela("CodexVox")
    while True:
        texto, tecla = le_pergunta(FALAS["peca"] if getattr(codex, "agente", False) else FALAS["pergunte"])
        texto = texto.strip()
        if tecla == "esc" or texto.lower() == "/sair":
            break
        if not texto:  # Enter, seta ou qualquer outra tecla que termine a leitura sem texto abre o menu
            escolhido = escolhe_item()
            if escolhido == "/sair":
                break
            if escolhido:
                comando(escolhido, codex)
            continue
        if tecla != "enter":
            continue
        if texto.startswith("/"):
            comando(texto, codex)
        else:
            responde(texto, codex)
    escreve(FALAS["ate_logo"])
    toca_som("fim")
    return 0

if __name__ == "__main__":
    ativa_registro_de_falha()
    registra("início, versão %s. sv carregado: %s. erro ao carregar o sv: %s" % (VERSAO, sv is not None, erro_sv or "nenhum"))
    try:
        codigo = principal(sys.argv[1:])
    except Exception as erro:
        registra(traceback.format_exc())
        escreve("Erro inesperado: %s. Os detalhes estão no arquivo codexvox.log, na pasta CodexVox do AppData." % erro)
        espera_tecla()
        raise
    registra("fim, código %d" % codigo)
    sys.exit(codigo)
