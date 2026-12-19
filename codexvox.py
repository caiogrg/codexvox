"""CodexVox: conversa por voz com o Codex dentro do DOSVOX (dvcs + sv)."""
from __future__ import annotations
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
VERSAO = "1.2"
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
    "barra editor abre a última resposta no Edivox, "
    "barra sobre mostra os créditos, "
    "barra sair encerra."
)
TAMANHO_PERGUNTA = 500
# falas fixas: chave = nome do arquivo em sons/<chave>.wav; sem o arquivo, o texto é falado pelo sintetizador
FALAS = {
    "inicio": INICIO, "pergunte": "Pergunte ao Codex.", "consultando": "Consultando o Codex. Aguarde.",
    "ate_logo": "Até logo.", "ajuda": AJUDA, "sobre": CREDITOS, "conversa_nova": "Conversa nova.",
    "tecle_para_sair": "Tecle qualquer tecla para sair.", "sem_resposta": "Ainda não há resposta para abrir.",
    "menu_indisponivel": "O menu não está disponível. Use os comandos com barra.",
    "login_navegador": "O Codex vai abrir o navegador. Entre na sua conta e aceite o acesso. "
                       "Tecle A se o navegador não abrir, ou Esc para cancelar.",
    "login_codigo": "Vou abrir o navegador. Entre na sua conta e digite o código que vou soletrar. "
                    "Este modo só funciona se o login por código estiver ativado nas configurações de segurança do ChatGPT.",
    "login_teclas": "Tecle C para ouvir o código de novo, A para abrir o navegador de novo, ou Esc para cancelar.",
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
FALAS.update({"por_cento_%d" % n: "%d por cento." % n for n in range(10, 101, 10)})
CHAVES = {texto: chave for chave, texto in FALAS.items()}  # texto -> chave, para o escreve achar o arquivo
ITENS_MENU = [("Fazer uma pergunta", ""), ("Nova conversa", "/nova"), ("Conectar a conta", "/configurar"),
              ("Desconectar a conta", "/desconectar"),
              ("Abrir a última resposta no Edivox", "/editor"), ("Ajuda", "/ajuda"),
              ("Sobre e créditos", "/sobre"), ("Sair", "/sair")]

# --- diagnóstico (a janela do dvcs pode esconder erros; tudo vai para codexvox.log) ---
def registra(texto: str) -> None:
    pasta = ponte.pasta_estado()
    pasta.mkdir(parents=True, exist_ok=True)
    with open(pasta / "codexvox.log", "a", encoding="utf-8") as arquivo:
        arquivo.write(texto + "\n")

# --- voz (únicos pontos que tocam o sv; ajuste aqui se a assinatura for outra) ---
def escreve(texto: str) -> None:
    if sv and texto in CHAVES and hasattr(sv, "mensagem"):  # fala fixa: escreve na tela e toca o WAV; sem ele, o sintetizador fala
        sv.mensagem(CHAVES[texto], texto)
    else:
        sv.escreve(texto) if sv else print(texto)
def inicia() -> None:
    if sv:
        sv.inicia()
        sv.pasta_som(str(pasta_sons()))  # onde o sv.toca e o sv.mensagem procuram os arquivos de som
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
def lista_falas() -> None:
    for chave, texto in FALAS.items():
        print("%s.wav: %s" % (chave, texto))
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
def le_pergunta(aviso: str) -> tuple[str, str]:
    # texto digitado e a tecla que terminou a leitura (sv.le com edita=True devolve as duas)
    escreve(aviso)
    if not sv:
        return input() or "", "enter"
    texto, lida = sv.le(edita=True, tamanho=TAMANHO_PERGUNTA)
    nome = nome_tecla(lida)
    if nome == "outra":  # fica no log para sabermos o valor real das teclas que o sv devolve
        registra("tecla que terminou a leitura: %r" % (lida,))
    return texto or "", nome

# --- menu ---
def escolhe_item() -> str:
    # abre o menu e devolve o comando do item escolhido; "" se o usuário só voltou (Esc ou "Fazer uma pergunta")
    nomes = [nome for nome, _ in ITENS_MENU]
    if not sv:
        escreve_linhas(["%d. %s" % (i + 1, n) for i, n in enumerate(nomes)])
        escolha = input("Número: ").strip()
        return ITENS_MENU[int(escolha) - 1][1] if escolha.isdigit() and 0 < int(escolha) <= len(nomes) else ""
    try:
        sv.tela(limpa=True)
        tecla, item = sv.Menu(1, 1, nomes).executa()
        sv.tela(limpa=True)
    except (ImportError, AttributeError) as erro:  # o menu.py não está junto do programa
        registra("menu: " + str(erro))
        escreve(FALAS["menu_indisponivel"])
        return ""
    return "" if nome_tecla(tecla) == "esc" else dict(ITENS_MENU)[item]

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
        escreve(FALAS["login_navegador"])
        return
    escreve(FALAS["login_codigo"])
    abre_endereco(url)
    soletra(codigo)
    escreve(FALAS["login_teclas"])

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
    elif texto == "/editor":
        abre_editor(codex)
    elif texto == "/sobre":
        escreve(FALAS["sobre"])
    else:
        escreve(FALAS["ajuda"])

# --- pergunta ---
def responde(texto: str, codex) -> None:
    escreve(FALAS["consultando"])
    try:
        bruta = codex.pergunta(texto)
    except ponte.ErroCodex as erro:
        registra("pergunta: " + str(erro) + ("\n" + erro.detalhe if erro.detalhe else ""))  # o texto original do Codex, para diagnóstico
        escreve(str(erro))
        return
    except Exception as erro:  # a janela do dvcs não pode fechar sem explicar
        registra("pergunta: " + traceback.format_exc())
        escreve("Erro inesperado: " + str(erro))
        return
    ponte.salva_resposta(bruta, codex.pasta)
    escreve_linhas(ponte.limpa_fala(bruta))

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
            fala(FALAS["por_cento_%d" % (estado["marco"] * 10)])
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
    if "--falas" in argv:  # lista os arquivos de sons/ que o programa sabe tocar
        lista_falas()
        return 0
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
        texto, tecla = le_pergunta(FALAS["pergunte"])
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
            comando(texto.lower(), codex)
        else:
            responde(texto, codex)
    escreve(FALAS["ate_logo"])
    toca_som("fim")
    return 0

if __name__ == "__main__":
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
