"""Ponte entre o Codex CLI e o DOSVOX. Sem interface: roda e testa em qualquer console."""
from __future__ import annotations
import dataclasses
import filecmp
import json
import hashlib
import unicodedata
import http.client
import os
import platform
import queue
import re
import shlex
import shutil
import subprocess
import textwrap
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

# --- configuração ---
TEMPO_MAXIMO = 300
TEMPO_INSTRUCOES = 30
TEMPO_NAVEGADOR = 5
TEMPO_INSTALACAO = 900
TEMPO_DOWNLOAD = 3600
TEMPO_AGENTE = 1800  # um pedido que mexe em arquivos pode levar bem mais que uma pergunta
LIMITE_COPIA = 100 * 1024 * 1024  # bytes: pasta maior que isso não entra no modo agente, pois não dá para fazer a cópia de segurança
COPIAS_GUARDADAS = 3
VERIFICA = os.name == "nt"  # confere com --version; nos testes (Linux) cada teste liga ou desliga
URL_RELEASE = "https://api.github.com/repos/openai/codex/releases/latest"
URL_DIRETO = "https://github.com/openai/codex/releases/latest/download/%s"  # sem a API: ela limita os pedidos por internet (HTTP 403)
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
URL_LOGIN = re.compile(r"https://(?:[\w-]+\.)*openai\.com/\S*")
CODIGO_LOGIN = re.compile(r"^\s*([A-Z0-9]{3,6}-[A-Z0-9]{3,6})\s*$")
MAX_CARACTERES = 24000
LARGURA_EDITOR = 76  # colunas do texto no Edivox (a tela tem 80)
ID_VALIDO = re.compile(r"^[0-9a-fA-F-]{30,40}$")
ORIENTACAO = (
    "Você responde a uma pessoa cega que ouve a resposta num sintetizador de voz. "
    "Responda em português do Brasil, em texto corrido e simples, sem markdown, "
    "sem tabelas e sem links, a menos que ela peça. Seja objetivo."
)
ORIENTACAO_PASTA = (" A pasta atual tem os arquivos da pessoa: você pode lê-los para responder, "
                    "mas não altere nada.")
ORIENTACAO_AGENTE = (" Você pode criar e alterar arquivos desta pasta para cumprir o pedido, mas não mexa em nada fora dela "
                     "e não apague arquivos. Ao terminar, diga em poucas frases o que fez.")
MAX_PREFERIDAS = 40  # o Dosvox não diz quantos diretórios preferidos existem: lê DIRPREF1 a DIRPREF40 e ignora os vazios
INSTALACAO = "Instale o Codex com: npm install -g @openai/codex. Depois faça login com: codex login."

# --- erros ---
class ErroCodex(Exception):
    """Erro com mensagem já pronta para ser lida em voz. `detalhe` guarda a saída completa, para o log."""
    detalhe = ""
class Cancelado(ErroCodex):
    """O usuário apertou Esc durante o pedido."""
MESES = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
NOMES_MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
def data_em_portugues(texto: str) -> str:
    # "Dec 30th, 2026 4:21 PM" -> "30 de dezembro de 2026, às 16 horas e 21 minutos"; sem esse formato, devolve o texto como veio
    achou = re.search(r"([A-Za-z]{3})[a-z]*\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4}),? (\d{1,2}):(\d{2}) ?([AaPp][Mm])", texto)
    if not achou or achou.group(1).lower() not in MESES:
        return texto
    mes, dia, ano, hora, minuto, periodo = achou.groups()
    hora = int(hora) % 12 + (12 if periodo.lower() == "pm" else 0)
    quando = "%d de %s de %s, às %d hora%s" % (int(dia), NOMES_MESES[MESES[mes.lower()] - 1], ano, hora, "" if hora == 1 else "s")
    return quando + (" e %d minutos" % int(minuto) if int(minuto) else "")
def explica_conhecido(erro: str, retomando: bool) -> str:
    # devolve "" quando o erro não é um dos conhecidos
    if re.search(r"\bnode\b.{0,40}(reconhecido|not recognized|cannot find)", erro, re.I | re.S):
        return ("O Codex precisa do Node.js, mas este programa não o encontrou. "
                "Feche o CodexVox e abra de novo. Se continuar, reinstale o Node.js e reinicie o computador.")
    if re.search(r"usage limit|rate limit|limit reached|quota", erro, re.I):
        quando = re.search(r"try again (?:at|in|after) ([^.\"}]{3,60})", erro, re.I)
        return ("O limite de uso do Codex da sua conta acabou. "
                + ("O Codex informa para tentar de novo em " + data_em_portugues(quando.group(1).strip()) + ". " if quando else "Aguarde e tente mais tarde. ")
                + "Um plano pago do ChatGPT tem limite maior.")
    if re.search(r"not logged in|not authenticated|unauthorized|\b401\b|codex login|sign in|log in", erro, re.I):
        return "O Codex não está conectado a uma conta. Digite barra configurar para conectar, ou, no prompt de comando: codex login."
    if retomando and re.search(r"no rollout found|thread/resume", erro, re.I):
        return "O Codex não encontrou a conversa anterior. Digite barra nova para começar outra."
    return ""
def explica_erro(erro: str, retomando: bool) -> str:
    linhas = [l.strip() for l in erro.splitlines() if l.strip()]
    detalhe = linhas[-1][:200] if linhas else "sem detalhes"
    return explica_conhecido(erro, retomando) or "O Codex terminou com erro. Detalhe: " + detalhe

# --- pastas preferidas do Dosvox ---
def valor_shell_folder(nome: str) -> str:
    # pastas especiais do Windows pelo nome (Personal, My Music, Desktop...); "" fora do Windows ou se não existir
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as chave:
            return str(winreg.QueryValueEx(chave, nome)[0])
    except (ImportError, OSError):
        return ""
def pasta_especial(nome: str) -> str:
    # o Dosvox escreve "*Personal", "*Desktop"..., que o Windows não aceita como caminho: o asterisco é curinga
    chave = nome.lstrip("*").strip()
    baixados = chave.lower() == "downloads"
    achada = valor_shell_folder("{374DE290-123F-450C-8B35-FF9F5E45C9FB}" if baixados else chave)
    return achada or (str(Path.home() / "Downloads") if baixados else "")
def pastas_preferidas(ambiente) -> list[tuple[str, str]]:
    """(nome, caminho) das pastas preferidas do Dosvox que existem, sem repetição. `ambiente` é o sv.sintAmbiente."""
    achadas, vistas = [], set()
    for numero in range(1, MAX_PREFERIDAS + 1):
        linha = str(ambiente("PREFERIDOS", "DIRPREF%d" % numero) or "").strip()  # vazio e inexistente devolvem ""
        caminho, nome = linha.rsplit(",", 1) if "," in linha else (linha, "")
        caminho = pasta_especial(caminho.strip()) if caminho.strip().startswith("*") else os.path.expandvars(caminho.strip())
        if not caminho or not os.path.isdir(caminho):
            continue
        caminho = os.path.normpath(caminho)
        if os.path.normcase(caminho) in vistas:
            continue
        vistas.add(os.path.normcase(caminho))
        achadas.append((nome.strip() or Path(caminho).name or caminho, caminho))
    return achadas

# --- localizar e executar ---
def pasta_estado() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "CodexVox"
def proprio() -> Path:
    return pasta_estado() / "codex" / "codex.exe"
def achar_codex() -> list[str]:
    manual = os.environ.get("CODEXVOX_CODEX")
    if manual:
        return [manual]
    if proprio().is_file():
        return [str(proprio())]
    achado = shutil.which("codex")
    if achado:
        return [achado]
    appdata = os.environ.get("APPDATA")
    if appdata and (Path(appdata) / "npm" / "codex.cmd").is_file():
        return [str(Path(appdata) / "npm" / "codex.cmd")]
    raise ErroCodex("Não encontrei o Codex neste computador. " + INSTALACAO)
def procura(nome: str) -> str:
    # procura no PATH deste processo mais as pastas usuais do Node (o PATH do DOSVOX pode ser antigo)
    return shutil.which(nome, path=ambiente(pastas_node())["PATH"]) or ""
def tem_node() -> bool:
    return bool(procura("node") and procura("npm"))
def versao_do_codex(comando: list[str]) -> str:
    # o que o programa responde a --version; "" se não executa (ex.: codex.cmd do npm sem Node, que o Windows deixa para trás)
    pasta_estado().mkdir(parents=True, exist_ok=True)
    try:
        codigo, saida, erro = executa(comando + ["--version"], "", pasta_estado(), 20)
    except ErroCodex:
        return ""
    return (saida + " " + erro).strip() if codigo == 0 else ""
def precisa_instalar_codex() -> bool:
    try:
        comando = achar_codex()
    except ErroCodex:
        return True
    return VERIFICA and "codex" not in versao_do_codex(comando).lower()

def instala_com_npm(progresso=None, intervalo: float = 1.0) -> None:
    """Instala o Codex CLI usando o npm.
    progresso: função chamada a cada `intervalo` segundos durante a instalação; se devolver True, cancela.
    Levanta ErroCodex em qualquer falha.
    """
    if not precisa_instalar_codex():
        return
    npm = procura("npm")
    if not npm:
        raise ErroCodex("O Node.js não está instalado neste computador. Instale o Node.js primeiro.")

    # --- executar o comando ---
    pasta = pasta_estado()
    pasta.mkdir(parents=True, exist_ok=True)
    processo = inicia_processo([npm, "install", "-g", "@openai/codex"], pasta,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    saida = []
    leitor = threading.Thread(target=lambda: saida.extend(decodifica(l).strip() for l in processo.stdout), daemon=True)
    leitor.start()
    limite = time.monotonic() + TEMPO_INSTALACAO
    try:
        while True:
            try:
                processo.wait(timeout=intervalo)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() > limite:
                    encerra(processo)
                    raise ErroCodex("A instalação do Codex demorou demais e foi interrompida.") from None
                if progresso and progresso():
                    encerra(processo)
                    raise ErroCodex("A instalação do Codex foi cancelada.") from None
        leitor.join(5)
    finally:
        processo.wait()
        leitor.join(5)
        if not leitor.is_alive():  # fechar com o leitor ainda preso no pipe travaria
            processo.stdout.close()

    # --- verificar o resultado ---
    if processo.returncode != 0:
        fim = "; ".join(l for l in saida[-4:] if l)
        raise ErroCodex("Não consegui instalar o Codex. " + (fim or "sem detalhes")[:500])
    if precisa_instalar_codex():
        raise ErroCodex("A instalação terminou, mas o executável do Codex não foi localizado.")

# --- download do Codex (sem Node) ---
def alvo_windows() -> str:
    arq = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
    return "codex-%s-pc-windows-msvc" % arq
def escolhe_arquivo(arquivos: list[dict], alvo: str) -> dict:
    # prefere a versão compactada (.zip) à .exe pura, que é bem maior
    por_nome = {a.get("name"): a for a in arquivos}
    for nome in (alvo + ".exe.zip", alvo + ".zip", alvo + ".exe"):
        if nome in por_nome:
            return por_nome[nome]
    raise ErroCodex("Não encontrei o Codex para Windows na página de versões da OpenAI.")
def abre_url(url: str):
    pedido = urllib.request.Request(url, headers={"User-Agent": "CodexVox", "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(pedido, timeout=30)
def fecha_erro(erro: OSError) -> None:
    # um HTTPError (403, 404) guarda a conexão aberta até ser descartado
    getattr(erro, "close", lambda: None)()
def descreve_versao() -> dict:
    try:
        with abre_url(URL_RELEASE) as resposta:
            return json.load(resposta)
    except (OSError, ValueError) as erro:
        fecha_erro(erro)
        raise ErroCodex("Não consegui consultar a versão mais recente do Codex. Verifique a internet. " + str(erro)[:150]) from erro
def escolhe_download(alvo: str) -> dict:
    # a API do GitHub só deixa 60 pedidos por hora por internet: em rede compartilhada ela recusa (403) e o link direto não
    try:
        return escolhe_arquivo(descreve_versao().get("assets", []), alvo)
    except ErroCodex as erro:
        nome = alvo + ".exe.zip"
        return {"name": nome, "browser_download_url": URL_DIRETO % nome, "size": 0, "api": str(erro)}
def baixa_arquivo(arquivo: dict, destino: Path, progresso, intervalo: float) -> None:
    tamanho = int(arquivo.get("size") or 0)
    esperado = str(arquivo.get("digest") or "").removeprefix("sha256:").lower()
    soma, feito, ultimo, limite = hashlib.sha256(), 0, time.monotonic(), time.monotonic() + TEMPO_DOWNLOAD
    cancelar = lambda: bool(progresso and progresso(feito, tamanho))  # o progresso devolve True para cancelar
    try:
        with abre_url(arquivo["browser_download_url"]) as origem, open(destino, "wb") as saida:
            tamanho = tamanho or int(origem.headers.get("Content-Length") or 0)  # o link direto não traz o tamanho antes
            if tamanho and shutil.disk_usage(destino.parent).free < tamanho * 2:
                raise ErroCodex("Não há espaço livre suficiente no disco para instalar o Codex.")
            if cancelar():
                raise ErroCodex("A instalação do Codex foi cancelada.")
            while bloco := origem.read(1 << 20):
                saida.write(bloco)
                soma.update(bloco)
                feito += len(bloco)
                if time.monotonic() - ultimo >= intervalo:
                    ultimo = time.monotonic()
                    if ultimo > limite:
                        raise ErroCodex("O download do Codex demorou demais e foi interrompido.")
                    if cancelar():
                        raise ErroCodex("A instalação do Codex foi cancelada.")
        if progresso:
            progresso(feito, tamanho)  # última chamada: deixa a interface falar 100 por cento
    except OSError as erro:
        fecha_erro(erro)
        raise ErroCodex("Não consegui baixar o Codex. Verifique a internet e tente de novo mais tarde. "
                        + (arquivo.get("api", "") + " " if arquivo.get("api") else "") + str(erro)[:150]) from erro
    if esperado and soma.hexdigest() != esperado:
        raise ErroCodex("O arquivo do Codex baixado está corrompido. Tente de novo.")
def escolhe_exe(nomes: list[str], alvo: str) -> str:
    # só vale o nome do arquivo (nunca a pasta); o do Codex é codex.exe ou o nome completo do alvo
    base = lambda n: n.replace("\\", "/").rsplit("/", 1)[-1].lower()
    for nome in nomes:
        if base(nome) in ("codex.exe", alvo.lower() + ".exe"):
            return nome
    raise ErroCodex("O pacote baixado não tem o codex.exe. Arquivos: " + ", ".join(base(n) for n in nomes)[:300])
def extrai_exe(origem: Path, destino: Path, alvo: str = "") -> None:
    # extrai o codex.exe para `destino` e os demais .exe/.dll do pacote ao lado dele (o Codex os procura ali)
    if not zipfile.is_zipfile(origem):
        shutil.copyfile(origem, destino)
        return
    with zipfile.ZipFile(origem) as pacote:
        arquivos = [n for n in pacote.namelist() if not n.endswith("/")]
        principal = escolhe_exe([n for n in arquivos if n.lower().endswith(".exe")], alvo or alvo_windows())
        for nome in arquivos:
            base = nome.replace("\\", "/").rsplit("/", 1)[-1]
            if nome != principal and base.lower().endswith((".exe", ".dll")) and base.lower() != "codex.exe":
                with pacote.open(nome) as entrada, open(destino.parent / base, "wb") as saida:
                    shutil.copyfileobj(entrada, saida)
        with pacote.open(principal) as entrada, open(destino, "wb") as saida:
            shutil.copyfileobj(entrada, saida)
def confere_exe(caminho: Path) -> None:
    # só o Codex responde "codex" a --version; assim um arquivo errado nunca fica instalado
    if not VERIFICA:
        return
    try:
        saida = subprocess.run([str(caminho), "--version"], capture_output=True, timeout=30, text=True, errors="replace",
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as erro:
        raise ErroCodex("O programa baixado não executa neste computador. " + str(erro)[:150]) from erro
    if "codex" not in (saida.stdout + saida.stderr).lower():
        raise ErroCodex("O programa baixado não é o Codex. Ele respondeu: " + (saida.stdout + saida.stderr).strip()[:150])
def baixa_codex(progresso=None, intervalo: float = 1.0) -> None:
    """Baixa o codex.exe da página de versões da OpenAI para a pasta do CodexVox. Não precisa de Node.
    progresso(feito, total): chamada a cada `intervalo` segundos com os bytes baixados; True cancela."""
    arquivo = escolhe_download(alvo_windows())
    pasta = proprio().parent
    pasta.mkdir(parents=True, exist_ok=True)
    baixado, pronto = pasta / "baixando.tmp", pasta / "codex.tmp"
    try:
        baixa_arquivo(arquivo, baixado, progresso, intervalo)
        extrai_exe(baixado, pronto)
        confere_exe(pronto)
        os.replace(pronto, proprio())
    except (OSError, zipfile.BadZipFile, http.client.HTTPException) as erro:  # disco, antivírus, zip ou rede
        raise ErroCodex("Não consegui instalar o Codex. " + str(erro)[:200]) from erro
    finally:
        for temporario in (baixado, pronto):
            temporario.unlink(missing_ok=True)
def instala_codex(progresso=None, intervalo: float = 1.0) -> None:
    """Baixa o Codex; se o download falhar e houver npm, tenta pelo npm. Levanta ErroCodex se nada der certo."""
    if not precisa_instalar_codex():
        return
    try:
        baixa_codex(progresso, intervalo)
    except ErroCodex as erro:
        if "cancelada" in str(erro) or not procura("npm"):
            raise
        instala_com_npm(progresso, intervalo)

# --- interface com o usuário ---
def argumentos(retoma: str, saida: Path, agente: bool = False) -> list[str]:
    inicio = ["exec", "resume"] if retoma else ["exec"]
    sandbox = "workspace-write" if agente else "read-only"  # workspace-write só escreve na pasta de trabalho; nunca danger-full-access
    opcoes = ["--json", "--skip-git-repo-check", "-c", 'sandbox_mode="%s"' % sandbox, "-o", str(saida)]
    return inicio + opcoes + ([retoma] if retoma else []) + ["-"]
def pastas_node() -> list[str]:
    # o codex.cmd chama `node`; se o PATH deste processo for antigo (Node instalado depois), ele não acha
    modelos = [("ProgramFiles", "nodejs"), ("ProgramW6432", "nodejs"), ("ProgramFiles(x86)", "nodejs"),
               ("LOCALAPPDATA", os.path.join("Programs", "nodejs")), ("APPDATA", "npm")]
    return [os.path.join(os.environ[var], sub) for var, sub in modelos if os.environ.get(var)]
def ambiente(extras: list[str]) -> dict:
    env = dict(os.environ)
    atuais = env.get("PATH", "").split(os.pathsep)
    novas = [p for p in extras if os.path.isdir(p) and p not in atuais]
    env["PATH"] = os.pathsep.join(atuais + novas)
    return env
def oem() -> str:
    try:
        import ctypes
        return "cp%d" % ctypes.windll.kernel32.GetOEMCP()
    except Exception:
        return "cp850"
def decodifica(dados: bytes) -> str:
    # o Codex escreve em UTF-8; mensagens do cmd.exe vêm na página de código do console (OEM)
    try:
        return dados.decode("utf-8")
    except UnicodeDecodeError:
        return dados.decode(oem(), "replace")

# --- abrir navegador ---
def encerra(processo: subprocess.Popen) -> None:
    # no Windows o codex.cmd cria processos filhos: taskkill /T leva a árvore toda
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(processo.pid)], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        processo.kill()
def mata(processo: subprocess.Popen) -> None:
    encerra(processo)
    processo.communicate()
def inicia_processo(comando: list[str], pasta: Path, **canais) -> subprocess.Popen:
    try:
        return subprocess.Popen(comando, cwd=pasta, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                env=ambiente(pastas_node() + [str(Path(comando[0]).parent)]), **canais)
    except OSError as erro:
        raise ErroCodex("Não consegui iniciar o Codex: " + str(erro)) from erro
def executa(comando: list[str], entrada: str, pasta: Path, limite: float = 0) -> tuple[int, str, str]:
    processo = inicia_processo(comando, pasta, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        saida, erro = processo.communicate(entrada.encode("utf-8"), timeout=limite or TEMPO_MAXIMO)
    except subprocess.TimeoutExpired:
        mata(processo)
        raise ErroCodex("O Codex demorou demais e foi interrompido.") from None
    return processo.returncode, decodifica(saida), decodifica(erro)

def executa_eventos(comando: list[str], entrada: str, pasta: Path, ao_evento=None, cancelar=None, limite: float = 0):
    """Como `executa`, mas lê a saída enquanto o Codex trabalha: `ao_evento(dict)` recebe cada evento JSON assim que chega e
    `cancelar()` devolvendo True mata o processo (Cancelado). Devolve (código, saída padrão, saída de erros)."""
    processo = inicia_processo(comando, pasta, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    linhas, erros, fila = [], [], queue.Queue()
    def lê_saida():
        # esta thread só lê e enfileira: quem narra chama a tela (dvcs), e o dvcs não aguenta ser chamado de outra thread
        for bruta in iter(processo.stdout.readline, b""):
            linha = decodifica(bruta)
            linhas.append(linha)
            if ao_evento:
                try:
                    evento = json.loads(linha)
                    if isinstance(evento, dict):
                        fila.put(evento)
                except ValueError:
                    pass
    def entrega():
        # roda na thread de quem chamou; um erro de quem narra nunca derruba o pedido
        while not fila.empty():
            try:
                ao_evento(fila.get_nowait())
            except Exception:
                pass
    def lê_erros():
        erros.append(processo.stderr.read())
    fios = [threading.Thread(target=lê_saida, daemon=True), threading.Thread(target=lê_erros, daemon=True)]
    for fio in fios:
        fio.start()
    fim = time.monotonic() + (limite or TEMPO_MAXIMO)
    try:
        try:
            processo.stdin.write(entrada.encode("utf-8"))
            processo.stdin.close()
        except OSError:  # o Codex já saiu; o motivo vem na saída
            pass
        while processo.poll() is None:
            entrega()
            if cancelar and cancelar():
                raise Cancelado("Pedido cancelado.")
            if time.monotonic() > fim:
                raise ErroCodex("O Codex demorou demais e foi interrompido.")
            time.sleep(0.05)
    except BaseException:
        encerra(processo)  # não o `mata`: o communicate dele brigaria com os fios que leem os canais
        processo.wait()
        raise
    finally:
        for fio in fios:
            fio.join(5)
        for canal in (processo.stdout, processo.stderr):
            canal.close()
    entrega()  # o que chegou entre a última volta do laço e o fim do processo
    return processo.returncode, "".join(linhas), decodifica(b"".join(erros))

# --- modo agente: cópia de segurança, comparação e narração ---
@dataclasses.dataclass
class Mudancas:
    criados: list = dataclasses.field(default_factory=list)
    alterados: list = dataclasses.field(default_factory=list)
    apagados: list = dataclasses.field(default_factory=list)
    def vazia(self) -> bool:
        return not (self.criados or self.alterados or self.apagados)
def arquivos_da_pasta(pasta: Path) -> dict:
    achados = {}
    for atual, _, nomes in os.walk(pasta):
        for nome in nomes:
            caminho = Path(atual) / nome
            if not caminho.is_symlink():
                achados[caminho.relative_to(pasta).as_posix()] = caminho
    return achados
def tamanho_da_pasta(pasta: Path, limite: int) -> int:
    # para de somar ao passar do limite: numa pasta enorme não vale a pena contar até o fim
    soma = 0
    for caminho in arquivos_da_pasta(pasta).values():
        try:
            soma += caminho.stat().st_size
        except OSError:
            continue
        if soma > limite:
            break
    return soma
def faz_copia(pasta: Path, base: Path) -> Path:
    """Copia a pasta de trabalho para base/copias/<data>/conteudo e devolve esse caminho. Guarda só as últimas copias."""
    raiz = Path(base) / "copias"
    destino = raiz / (time.strftime("%Y%m%d-%H%M%S") + "-%03d" % (time.time() * 1000 % 1000))
    try:
        shutil.copytree(pasta, destino / "conteudo", symlinks=True)
        (destino / "origem.txt").write_text(str(Path(pasta).resolve()), encoding="utf-8")
    except (OSError, shutil.Error) as erro:
        shutil.rmtree(destino, ignore_errors=True)
        raise ErroCodex("Não consegui fazer a cópia de segurança da pasta, então não mexi em nada. " + str(erro)[:120]) from erro
    for velha in sorted(p for p in raiz.iterdir() if p.is_dir())[:-COPIAS_GUARDADAS]:
        shutil.rmtree(velha, ignore_errors=True)
    return destino / "conteudo"
def ultima_copia(base: Path, pasta: Path) -> Path | None:
    raiz = Path(base) / "copias"
    for copia in sorted((p for p in raiz.iterdir() if p.is_dir()), reverse=True) if raiz.is_dir() else []:
        try:
            if (copia / "origem.txt").read_text(encoding="utf-8") == str(Path(pasta).resolve()):
                return copia / "conteudo"
        except OSError:
            continue
    return None
def compara(copia: Path, pasta: Path) -> Mudancas:
    antes, depois = arquivos_da_pasta(copia), arquivos_da_pasta(pasta)
    return Mudancas(criados=sorted(set(depois) - set(antes)), apagados=sorted(set(antes) - set(depois)),
                    alterados=sorted(r for r in set(antes) & set(depois) if not filecmp.cmp(antes[r], depois[r], shallow=False)))
def restaura(copia: Path, pasta: Path) -> Mudancas:
    """Devolve à pasta os arquivos alterados ou apagados, como estavam na cópia. Os arquivos novos não são apagados."""
    feito = compara(copia, pasta)
    for relativo in feito.alterados + feito.apagados:
        destino = Path(pasta) / relativo
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(copia / relativo, destino)
    return feito
def resume_mudancas(m: Mudancas, por_grupo: int = 8) -> str:
    # frase falada com o que mudou, por nome; passando de por_grupo nomes, só conta
    def grupo(verbo: str, nomes: list) -> str:
        if not nomes:
            return ""
        lista = ", ".join(nomes[:por_grupo]) + (" e mais %d" % (len(nomes) - por_grupo) if len(nomes) > por_grupo else "")
        return "%s %d arquivo%s: %s. " % (verbo, len(nomes), "s" if len(nomes) > 1 else "", lista)
    return (grupo("Criou", m.criados) + grupo("Alterou", m.alterados) + grupo("Apagou", m.apagados)).strip()
def narracao(evento: dict, base: Path) -> str:
    """Frase falada para um evento do Codex, ou "" se não vale a pena falar. Tolera nomes em camelCase e campos que faltem."""
    item = evento.get("item") if isinstance(evento.get("item"), dict) else {}
    tipo = str(item.get("type", "")).replace("_", "").lower()
    if evento.get("type") == "item.started" and tipo == "commandexecution":
        return "Executando um comando."
    if evento.get("type") != "item.completed":
        return ""
    if tipo == "commandexecution" and item.get("status") == "declined":
        return "Um comando foi recusado, porque o modo agente só deixa mexer na pasta de trabalho."
    if tipo != "filechange":
        return ""
    verbos = {"add": "Criou", "update": "Alterou", "delete": "Apagou"}
    frases = []
    for mudanca in item.get("changes") or []:
        if not isinstance(mudanca, dict):
            continue
        tipo_da_mudanca = mudanca.get("kind")
        tipo_da_mudanca = tipo_da_mudanca.get("type") if isinstance(tipo_da_mudanca, dict) else tipo_da_mudanca
        caminho = str(mudanca.get("path", ""))
        try:
            nome = os.path.relpath(caminho, base) if os.path.isabs(caminho) else caminho
        except ValueError:  # outro disco no Windows
            nome = caminho
        frases.append("%s %s." % (verbos.get(tipo_da_mudanca, "Mexeu em"), nome.replace("\\", "/")))
    return " ".join(frases[:3]) + (" E mais %d." % (len(frases) - 3) if len(frases) > 3 else "")

# --- ler o resultado ---
def le_eventos(texto: str) -> list[dict]:
    eventos = []
    for linha in texto.splitlines():
        try:
            evento = json.loads(linha)
        except ValueError:
            continue
        if isinstance(evento, dict):
            eventos.append(evento)
    return eventos
def id_da_conversa(eventos: list[dict]) -> str:
    for evento in eventos:
        achado = evento.get("thread_id", "")
        if evento.get("type") == "thread.started" and ID_VALIDO.fullmatch(achado):
            return achado
    return ""

def ultima_mensagem(eventos: list[dict]) -> str:
    # plano B se o arquivo -o faltar; o formato item.completed/agent_message não foi visto no Codex real
    itens = [e.get("item") for e in eventos if e.get("type") == "item.completed"]
    textos = [i.get("text", "") for i in itens if isinstance(i, dict) and i.get("type") == "agent_message"]
    return textos[-1] if textos else ""
def le_saida(arquivo: Path) -> str:
    if not arquivo.exists():
        return ""
    return arquivo.read_text(encoding="utf-8-sig", errors="replace")

# --- texto para voz ---
def limpa_fala(texto: str) -> list[str]:
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    texto = re.sub(r"```[A-Za-z0-9]*", "", texto)
    texto = re.sub(r"!?\[([^\]]*)\]\(\s*https?://[^)]*\)", r"\1", texto)
    texto = re.sub(r"https?://\S+", "(endereço omitido)", texto)
    texto = re.sub(r"\*\*|__|`", "", texto)
    texto = re.sub(r"(?<![\w*])\*(\S(?:[^*\n]*\S)?)\*(?![\w*])", r"\1", texto)
    texto = re.sub(r"^\s{0,3}#{1,6}\s*", "", texto, flags=re.M)
    texto = re.sub(r"^\s*[-*•]\s+", "", texto, flags=re.M)
    texto = re.sub(r"\s+[—–]\s+", ", ", texto)
    if len(texto) > MAX_CARACTERES:
        texto = texto[:MAX_CARACTERES].rsplit(" ", 1)[0] + "\nA resposta foi encurtada."
    return [l.strip() for l in texto.split("\n") if l.strip()]
# --- texto para o Edivox ---
ITEM = re.compile(r"^(\s*)([-*•]|\d{1,3}[.)])\s+(.*)$")
def limpa_marcas(linha: str) -> str:
    # tira o markdown que só atrapalha na leitura; os endereços ficam, ao lado do texto do link
    linha = re.sub(r"!?\[([^\]]*)\]\(\s*(https?://[^)\s]*)\s*\)", lambda m: (m.group(1) + " (" + m.group(2) + ")") if m.group(1) else m.group(2), linha)
    linha = re.sub(r"\*\*|__|`", "", linha)
    return re.sub(r"(?<![\w*])\*(\S(?:[^*]*\S)?)\*(?![\w*])", r"\1", linha)
def quebra(texto: str, largura: int, primeira: str = "", demais: str = "") -> list[str]:
    # nunca parte uma palavra comprida (endereço) no meio
    return textwrap.wrap(texto, largura, initial_indent=primeira, subsequent_indent=demais,
                         break_long_words=False, break_on_hyphens=False) or [primeira.rstrip()]
def formata_para_editor(texto: str, largura: int = LARGURA_EDITOR) -> str:
    """Deixa a resposta pronta para navegar linha a linha no Edivox: parágrafos em linhas curtas, itens de lista
    com recuo, títulos e blocos de código separados por linha em branco. Código e tabelas não são quebrados."""
    saida, codigo = [], False
    for linha in texto.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if linha.strip().startswith("```"):
            codigo = not codigo
            saida.append("")
        elif codigo or linha.lstrip().startswith("|"):
            saida.append(linha.rstrip())  # tal como veio
        elif not linha.strip():
            saida.append("")
        elif re.match(r"^\s{0,3}#{1,6}\s", linha):
            saida += ["", *quebra(limpa_marcas(re.sub(r"^\s*#{1,6}\s*", "", linha)), largura), ""]
        elif ITEM.match(linha):
            recuo, marca, resto = ITEM.match(linha).groups()
            marca = "-" if marca in "*•" else marca
            saida += quebra(limpa_marcas(resto), largura, recuo + marca + " ", recuo + " " * (len(marca) + 1))
        else:
            saida += quebra(limpa_marcas(linha.strip()), largura)
    texto_final = re.sub(r"\n{3,}", "\n\n", "\n".join(saida)).strip()
    return texto_final
def salva_resposta(texto: str, pasta: Path) -> Path:
    # cópia completa (com links) em ANSI, já formatada para abrir no Edivox
    arquivo = Path(pasta) / "resposta.txt"
    # write_bytes: write_text no Windows troca \n por \r\n sozinho, e o \r\r\n resultante enche o Edivox de linhas em branco
    arquivo.write_bytes((formata_para_editor(texto).replace("\n", "\r\n") + "\r\n").encode("cp1252", errors="replace"))
    return arquivo

# --- login (codex login --device-auth) ---
def limpa_ansi(texto: str) -> str:
    return ANSI.sub("", texto)
def acha_instrucoes(linhas: list[str]) -> tuple[str, str]:
    # devolve (endereço, código); "" para o que ainda não apareceu. O endereço precisa ser da openai.com
    # (no login pelo navegador o endereço é longo e não há código)
    url = codigo = ""
    for linha in linhas:
        achado, marcado = URL_LOGIN.search(linha), CODIGO_LOGIN.match(linha)
        url = url or (achado.group(0) if achado else "")
        codigo = codigo or (marcado.group(1) if marcado else "")
    return url, codigo

class Login:
    # por_codigo=False: `codex login` (o Codex abre o navegador sozinho e imprime o endereço de reserva)
    # por_codigo=True: `codex login --device-auth` (só funciona se estiver ativado nas configurações de segurança do ChatGPT)
    def __init__(self, comando: list[str], pasta: Path, por_codigo: bool = False):
        self.linhas, self.fila, self.por_codigo = [], queue.Queue(), por_codigo
        self.processo = inicia_processo(comando + ["login"] + (["--device-auth"] if por_codigo else []), pasta,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        threading.Thread(target=self.le_saida, daemon=True).start()
    def le_saida(self) -> None:
        for bruto in self.processo.stdout:
            self.fila.put(limpa_ansi(decodifica(bruto)).strip())
        self.processo.stdout.close()
        self.fila.put(None)

    # devolve as instruções de login (endereço, código) ou levanta ErroCodex se não aparecerem a tempo
    def recolhe(self) -> None:
        while not self.fila.empty():
            linha = self.fila.get()
            if linha:
                self.linhas.append(linha)
    def instrucoes(self, tempo: float = 0) -> tuple[str, str]:
        limite = time.monotonic() + (tempo or (TEMPO_INSTRUCOES if self.por_codigo else TEMPO_NAVEGADOR))
        while True:
            url, codigo = acha_instrucoes(self.linhas)
            if url and (codigo or not self.por_codigo):
                return url, codigo
            try:
                linha = self.fila.get(timeout=max(0.05, limite - time.monotonic()))
            except queue.Empty:
                if not self.por_codigo:  # o navegador pode ter aberto sem o Codex imprimir o endereço
                    return url, codigo
                self.cancela()
                raise ErroCodex("Não consegui ler as instruções de login do Codex a tempo.") from None
            if linha is None:
                self.processo.wait()
                if not self.por_codigo and self.processo.returncode == 0:
                    return url, codigo
                fim = "; ".join(self.linhas[-4:])[-350:] or "sem detalhes"
                erro = ErroCodex("O login do Codex terminou antes da hora (código %s). Detalhe: %s" % (self.processo.returncode, fim))
                erro.detalhe = "\n".join(self.linhas)
                raise erro
            if linha:
                self.linhas.append(linha)

    # devolve True se o login terminou (com sucesso ou não)
    def terminou(self) -> bool:
        return self.processo.poll() is not None
    def sucesso(self) -> bool:
        return self.processo.poll() == 0
    def cancela(self) -> None:
        if not self.terminou():
            encerra(self.processo)
        self.processo.wait()
    def bruto(self) -> str:
        self.recolhe()
        return "\n".join(self.linhas)

# --- Codex ---
class Codex:
    def __init__(self, pasta=None, comando=None):
        self.pasta = Path(pasta) if pasta else pasta_estado()
        self.padrao = self.pasta / "trabalho"  # pasta vazia: o Codex só conversa
        self.padrao.mkdir(parents=True, exist_ok=True)
        self.trabalho = self.padrao  # onde o Codex trabalha nas perguntas; /pasta troca
        self.agente = False  # modo agente: o Codex pode criar e alterar arquivos na pasta de trabalho (nunca fica ligado ao abrir)
        self.mudancas = None  # o que o último pedido mudou na pasta, comparado com a cópia de segurança
        self.conversas = self.pasta / "conversas"  # uma conversa guardada por pasta de trabalho (e uma só do modo agente)
        self.guarda_conversa_antiga()
        self.comando = comando or achar_codex()
    # --- conversas guardadas ---
    @property
    def arquivo_id(self) -> Path:
        # sem pasta de trabalho: codexvox.id. Com pasta: <nome>-<código>.id. O modo agente tem outro arquivo, porque
        # retomar uma conversa mantém a permissão com que ela nasceu (só leitura ou escrita na pasta)
        self.conversas.mkdir(parents=True, exist_ok=True)
        if self.trabalho == self.padrao:
            return self.conversas / "codexvox.id"
        return self.conversas / (chave_da_pasta(self.trabalho) + ("-agente" if self.agente else "") + ".id")
    def guarda_conversa_antiga(self) -> None:
        # versões até a 1.3 guardavam uma conversa só, em conversa.id: passa para o lugar novo
        antiga = self.pasta / "conversa.id"
        if antiga.is_file():
            alvo = self.conversas / "codexvox.id"
            self.conversas.mkdir(parents=True, exist_ok=True)
            if not alvo.exists():
                antiga.replace(alvo)
            else:
                antiga.unlink(missing_ok=True)
    def conversa(self) -> str:
        if not self.arquivo_id.exists():
            return ""
        valor = self.arquivo_id.read_text(encoding="ascii", errors="ignore").strip()
        return valor if ID_VALIDO.fullmatch(valor) else ""
    def nova(self) -> None:
        # recomeça só a conversa da pasta e do modo atuais; as das outras pastas ficam como estão
        self.arquivo_id.unlink(missing_ok=True)
    def muda_pasta(self, caminho=None) -> None:
        # a escolha vale só nesta execução (nunca fica salva); cada pasta volta à sua própria conversa, se ela existir
        if caminho and not os.path.isdir(caminho):
            raise ErroCodex("Essa pasta não existe: %s." % caminho)
        self.trabalho = Path(caminho) if caminho else self.padrao
        self.agente = False  # outra pasta, outra decisão: o modo agente precisa ser ligado de novo
    def confere_agente(self) -> None:
        # as condições para ligar o modo agente; a interface chama antes de pedir a confirmação
        if self.trabalho == self.padrao:
            raise ErroCodex("Escolha antes a pasta de trabalho. Digite barra pasta.")
        pasta = self.trabalho.resolve()
        if pasta.parent == pasta or pasta == Path.home().resolve():
            raise ErroCodex("Essa pasta é ampla demais para o modo agente. Escolha a pasta de um projeto.")
        if tamanho_da_pasta(pasta, LIMITE_COPIA) > LIMITE_COPIA:
            raise ErroCodex("Essa pasta passa de %d megabytes e não dá para fazer a cópia de segurança. "
                            "Escolha a pasta de um projeto menor." % (LIMITE_COPIA // 1024 // 1024))
    def liga_agente(self) -> None:
        self.confere_agente()
        self.agente = True  # passa a valer a conversa do modo agente desta pasta (outro arquivo)
    def desliga_agente(self) -> None:
        self.agente = False
    def mudancas_desde_a_copia(self) -> Mudancas | None:
        copia = ultima_copia(self.pasta, self.trabalho)
        return compara(copia, self.trabalho) if copia else None
    def desfaz(self) -> Mudancas:
        copia = ultima_copia(self.pasta, self.trabalho)
        if not copia:
            raise ErroCodex("Não há cópia de segurança desta pasta.")
        return restaura(copia, self.trabalho)

    # --- login ---
    def confere_login(self) -> None:
        # sem login o Codex fica tentando reconectar por minutos; `login status` responde na hora
        codigo, bruto, erro = executa(self.comando + ["login", "status"], "", self.padrao, 30)
        if codigo == 0:
            return
        detalhe = (bruto + " " + erro).strip()[:300] or "sem texto"
        conhecido = explica_conhecido(detalhe, False)
        if conhecido:
            raise ErroCodex(conhecido)
        raise ErroCodex("Não consegui conferir o login do Codex. Código %d. Resposta: %s. Programa: %s"
                        % (codigo, detalhe, " ".join(self.comando)))
    def logado(self) -> bool:
        return executa(self.comando + ["login", "status"], "", self.padrao, 30)[0] == 0
    def inicia_login(self, por_codigo: bool = False) -> Login:
        return Login(self.comando, self.padrao, por_codigo)
    def desconecta(self) -> None:
        # `codex logout` apaga o login guardado; a conversa também é da conta, então recomeça
        codigo, bruto, erro = executa(self.comando + ["logout"], "", self.padrao, 30)
        if self.logado():
            detalhe = (bruto + " " + erro).strip()[:200] or "sem detalhes"
            raise ErroCodex("Não consegui desconectar a conta. Código %d. %s" % (codigo, detalhe))
        self.nova()

    # --- comando livre ---
    def comando_livre(self, args: list[str], cancelar=None) -> tuple[int, str]:
        """Roda `codex <args>` na pasta de trabalho, sem entrada (o que pedir teclado falha em vez de travar).
        Devolve (código, texto da saída e dos erros, sem cores). `cancelar()` devolvendo True levanta Cancelado."""
        pasta = self.trabalho if self.trabalho.is_dir() else self.padrao
        codigo, bruto, erro = executa_eventos(self.comando + args, "", pasta, None, cancelar)
        return codigo, corta_saida(limpa_ansi("\n".join(t for t in (bruto.strip(), erro.strip()) if t)))

    # --- pergunta ---
    def pergunta(self, texto: str, ao_evento=None, cancelar=None) -> str:
        """`ao_evento(dict)` recebe os eventos do Codex enquanto ele trabalha; `cancelar()` devolvendo True interrompe (Cancelado)."""
        texto = texto.strip()
        if not texto:
            raise ErroCodex("A pergunta está vazia.")
        self.confere_login()
        retoma = self.conversa()
        if not self.trabalho.is_dir():
            raise ErroCodex("A pasta de trabalho não existe mais. Digite barra pasta para escolher outra.")
        if not retoma:
            orientacao = ORIENTACAO_AGENTE if self.agente else ORIENTACAO_PASTA if self.trabalho != self.padrao else ""
            texto = ORIENTACAO + orientacao + "\n\nPergunta: " + texto
        self.mudancas = None
        copia = faz_copia(self.trabalho, self.pasta) if self.agente else None
        try:
            return self.executa_pergunta(texto, retoma, ao_evento, cancelar)
        finally:
            if copia:  # também quando deu erro ou foi cancelado: o que mudou até ali precisa ser contado
                self.mudancas = compara(copia, self.trabalho)
    def executa_pergunta(self, texto: str, retoma: str, ao_evento, cancelar) -> str:
        saida = self.pasta / "ultima.utf8.tmp"
        saida.unlink(missing_ok=True)
        codigo, bruto, erro = executa_eventos(self.comando + argumentos(retoma, saida, self.agente), texto, self.trabalho,
                                              ao_evento, cancelar, TEMPO_AGENTE if self.agente else 0)
        if codigo != 0:
            # o motivo pode estar nos eventos (saída padrão) mesmo que a saída de erros traga só um aviso sem relação
            falha = ErroCodex(explica_conhecido(erro + "\n" + bruto, bool(retoma)) or explica_erro(erro or bruto, bool(retoma)))
            falha.detalhe = "código %d\n%s\n%s" % (codigo, erro.strip()[-1500:], bruto.strip()[-1500:])
            raise falha
        eventos = le_eventos(bruto)
        resposta = le_saida(saida) or ultima_mensagem(eventos)
        saida.unlink(missing_ok=True)
        if not resposta.strip():
            raise ErroCodex("O Codex não devolveu resposta.")
        novo = id_da_conversa(eventos)
        if novo:
            self.arquivo_id.write_text(novo, encoding="ascii")
        return resposta

# --- conversas guardadas por pasta ---
def chave_da_pasta(pasta: Path) -> str:
    # nome legível (sem acento nem símbolo) + código curto do caminho completo: duas pastas "projeto" não se misturam
    nome = unicodedata.normalize("NFKD", Path(pasta).name).encode("ascii", "ignore").decode()
    nome = re.sub(r"[^A-Za-z0-9]+", "-", nome).strip("-").lower()[:30] or "pasta"
    return "%s-%s" % (nome, hashlib.sha1(str(Path(pasta).resolve()).lower().encode("utf-8")).hexdigest()[:8])

# --- comando livre (/codex): argumentos entregues direto ao Codex, para quem conhece a linha de comando ---
PERIGOSOS = ("--dangerously-bypass-approvals-and-sandbox", "--yolo", "danger-full-access", "workspace-write", "--full-auto")
LIMITE_SAIDA = 12000  # caracteres da saída mostrados; passando disso corta, como nas respostas
def divide_comando(texto: str, windows: bool = os.name == "nt") -> list[str]:
    # sem shell (nada de &, | ou >); no Windows a barra invertida do caminho fica e as aspas externas saem
    try:
        partes = shlex.split(texto, posix=not windows)
    except ValueError:
        raise ErroCodex("Há aspas sem fechar no comando.") from None
    return [p[1:-1] if windows and len(p) > 1 and p[0] == p[-1] and p[0] in "\"'" else p for p in partes]
def perigoso(args: list[str]) -> bool:
    # opções que tiram ou afrouxam a proteção do Codex: pedem confirmação
    return any(marca in a.lower() for a in args for marca in PERIGOSOS)
def corta_saida(texto: str) -> str:
    return texto if len(texto) <= LIMITE_SAIDA else texto[:LIMITE_SAIDA].rsplit("\n", 1)[0] + "\nA saída foi encurtada."

# --- demonstração (sem Codex, para testar a interface) ---
class Demonstracao:
    def __init__(self):
        self.pasta = pasta_estado()
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.trabalho = self.pasta
        self.numero = 0
    def nova(self) -> None:
        self.numero = 0
    def conversa(self) -> str:
        return "demonstracao" if self.numero else ""
    def logado(self) -> bool:
        return True
    def desconecta(self) -> None:
        pass
    agente, mudancas = False, None
    def muda_pasta(self, caminho=None) -> None:
        self.agente = False
    def confere_agente(self) -> None:
        pass
    def liga_agente(self) -> None:
        self.agente = True
    def desliga_agente(self) -> None:
        self.agente = False
    def mudancas_desde_a_copia(self):
        return None
    def desfaz(self):
        raise ErroCodex("Não há cópia de segurança desta pasta.")
    def comando_livre(self, args: list[str], cancelar=None) -> tuple[int, str]:
        return 0, "Modo demonstração: codex " + " ".join(args)
    def pergunta(self, texto: str, ao_evento=None, cancelar=None) -> str:
        self.numero += 1
        return ("**Modo demonstração**, pergunta número %d. Você escreveu: `%s`.\n\n"
                "- primeiro item da lista\n- segundo item da lista\n\n"
                "Veja [o manual](https://exemplo.org/manual?a=1&b=2) para mais detalhes." % (self.numero, texto))
