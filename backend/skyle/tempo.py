# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tempo das tarefas (fase 15): onde o tempo de cada sessão foi gasto.

Lê dos mesmos registros da coleta de tokens só os horários e os tipos dos eventos, e
divide a linha do tempo da sessão em trechos de quatro partes:

- `modelo`: o modelo pensando, do envio (pedido do usuário ou resultado de ferramenta)
  até a resposta;
- `ferramenta`: da chamada da ferramenta até o resultado, com o nome da ferramenta e,
  para comandos de terminal, só o nome do executável (`pytest`, `npm`), sem argumentos;
- `usuario`: esperando você, com o motivo: `aprovacao` (decisão de permissão tomada por
  você), `pergunta` (pergunta do agente pendente) ou `resposta` (o agente terminou o turno
  e espera o próximo pedido);
- `pausa`: qualquer trecho acima de 30 min, a mesma regra do tempo ativo da fase 14; não
  conta como trabalho.

Cada trecho guarda também o modelo e o esforço de raciocínio do turno.

Privacidade: como na coleta de tokens, nenhum texto de prompt, resposta, comando ou
resultado sai daqui. Do comando só se extrai o primeiro executável, e só quando ele é um
nome simples (letras, números, ponto, hífen); o resto é descartado.

Limite conhecido: o Claude Code não registra quando uma aprovação manual foi dada, só a
decisão no resultado. Quando a decisão foi sua, o intervalo inteiro da chamada conta como
espera de aprovação. Aprovações automáticas (regra, modo ou classificador) contam como
ferramenta.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func
from sqlmodel import Session, select

from skyle.leitura import CLAUDE, CODEX, hash_curto
from skyle.leitura import instante as _instante
from skyle.leitura import texto_curto as _texto_curto
from skyle.models import UsoTempo
from skyle.sessoes import PAUSA

MODELO = "modelo"
FERRAMENTA = "ferramenta"
USUARIO = "usuario"
PAUSA_PARTE = "pausa"
PARTES = (MODELO, FERRAMENTA, USUARIO, PAUSA_PARTE)
APROVACAO = "aprovacao"
PERGUNTA = "pergunta"
RESPOSTA = "resposta"

# Fases da sessão entre dois eventos (o trecho até o próximo evento herda a fase).
_FASE_MODELO = "modelo"
_FASE_FERRAMENTA = "ferramenta"
_FASE_TURNO = "turno"
_FASE_PERGUNTA = "pergunta"
_FASE_APROVACAO = "aprovacao"

# Ferramentas que esperam uma resposta sua, não um processo.
PERGUNTAS_CLAUDE = {"AskUserQuestion"}
APROVACOES_CLAUDE = {"ExitPlanMode"}
TERMINAIS = {"Bash", "PowerShell", "shell", "exec_command", "local_shell"}


@dataclass
class Trecho:  # pylint: disable=too-many-instance-attributes
    """Um intervalo da linha do tempo de uma sessão, sem nenhum texto da conversa."""

    agente: str
    sessao_hash: str
    inicio: datetime
    fim: datetime
    parte: str
    motivo: str | None = None
    ferramenta: str | None = None
    executavel: str | None = None
    modelo: str | None = None
    esforco: str | None = None
    cwd: str | None = None

    @property
    def segundos(self) -> float:
        """Duração do trecho em segundos."""
        return round((self.fim - self.inicio).total_seconds(), 3)

    def linha(self, fonte: str) -> dict:
        """Valores para gravar em `uso_tempo`. A chave repete para o mesmo trecho."""
        chave = hash_curto(
            f"{self.agente}:{self.sessao_hash}:{self.inicio.isoformat()}:"
            f"{self.fim.isoformat()}:{self.parte}"
        )
        return {
            "chave": chave,
            "fonte": fonte,
            "agente": self.agente,
            "sessao_hash": self.sessao_hash,
            "inicio_em": self.inicio,
            "fim_em": self.fim,
            "segundos": self.segundos,
            "parte": self.parte,
            "motivo": self.motivo,
            "ferramenta": self.ferramenta,
            "executavel": self.executavel,
            "modelo": self.modelo,
            "esforco": self.esforco,
            "cwd": self.cwd,
        }


# ---------- Nome do executável ----------

_SEPARADORES = re.compile(r"&&|\|\||[;|\n]")
_TOKEN = re.compile(r"\"[^\"]*\"|'[^']*'|\S+")
_ATRIBUICAO = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_NOME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,39}$")
_PREFIXOS = {
    "cd", "set", "export", "pushd", "popd", "sudo", "env", "time", "nohup", "exec",
    "call", "&", "set-location", "sl", "chdir", "source", ".", "if", "then", "do",
}
_SUFIXOS = (".exe", ".cmd", ".bat", ".com")
# Lançadores cujo executável de verdade vem depois (`python -m pytest`, `npx vitest`).
_LANCADORES = {"npx": 1, "pnpx": 1, "bunx": 1}
_PYTHON = {"python", "python3", "py", "python.exe"}
_LACOS = {"for", "foreach", "while", "until", "else", "fi", "done", "{", "}"}
_SHELLS = {"pwsh", "powershell", "bash", "sh", "cmd", "zsh"}


def _limpo(token: str) -> str:
    nome = token.strip("\"'`(){}").replace("\\", "/").rsplit("/", 1)[-1].lower()
    for sufixo in _SUFIXOS:
        if nome.endswith(sufixo):
            return nome[: -len(sufixo)]
    return nome


def _sem_timeout(tokens: list[str]) -> list[str]:
    """`timeout 300 pytest -q` → `pytest -q`: o executável vem depois da duração."""
    if _limpo(tokens[0]) != "timeout":
        return tokens
    for indice, token in enumerate(tokens[1:], start=1):
        if not token.startswith("-"):
            return tokens[indice + 1 :] or tokens
    return tokens


def executavel(comando: Any) -> str | None:
    """Primeiro executável de um comando de terminal, sem argumentos; None se incerto.

    Aceita o texto do comando ou a lista de argumentos do Codex (`[pwsh, -Command, ...]`).
    """
    if isinstance(comando, list):
        partes = [str(item) for item in comando if isinstance(item, str)]
        if not partes:
            return None
        if _limpo(partes[0]) in _SHELLS and len(partes) > 1:
            return executavel(partes[-1])
        return executavel(" ".join(partes[:2]))
    if not isinstance(comando, str):
        return None
    for segmento in _SEPARADORES.split(comando[:2000]):
        tokens = _TOKEN.findall(segmento)
        while tokens and (_ATRIBUICAO.match(tokens[0]) or tokens[0].lower() in _PREFIXOS):
            # `cd pasta && x`: o segmento do cd não tem o executável; `sudo x` tem.
            if tokens[0].lower() in {"cd", "set-location", "sl", "chdir", "pushd", "popd"}:
                tokens = []
                break
            tokens = tokens[1:]
        # `$x = ...` (atribuição do PowerShell) e `#` (comentário) não executam nada.
        if not tokens or tokens[0].startswith(("$", "#", "@")) or tokens[0] in _LACOS:
            continue
        tokens = _sem_timeout(tokens)
        nome = _limpo(tokens[0])
        if nome in _PYTHON and len(tokens) > 2 and tokens[1] == "-m":
            nome = _limpo(tokens[2])
        elif nome in _LANCADORES and len(tokens) > 1:
            nome = _limpo(tokens[1])
        elif nome == "uv" and len(tokens) > 2 and tokens[1] == "run":
            nome = _limpo(tokens[2])
        return nome if _NOME.match(nome) else None
    return None


# ---------- Linha do tempo por eventos ----------


def _iso(instante: datetime) -> str:
    return instante.astimezone(UTC).isoformat()


def _emitir(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    estado: dict,
    agente: str,
    ate: datetime,
    fase: str | None = None,
    ferramenta: list | None = None,
    motivo: str | None = None,
) -> Trecho | None:
    """Fecha o trecho que vai do último evento até `ate`, pela fase atual (ou a dada).

    `ferramenta` é `[nome, executavel]`. Trecho acima de 30 min vira pausa.
    """
    anterior = _instante(estado.get("t"))
    fase = fase or estado.get("fase")
    if anterior is None or fase is None or ate <= anterior:
        return None
    parte, nome, exe = MODELO, None, None
    if fase == _FASE_FERRAMENTA:
        parte = FERRAMENTA
        if ferramenta is None and estado.get("pend"):
            ferramenta = next(iter(estado["pend"].values()))
        nome, exe = (ferramenta[0], ferramenta[1]) if ferramenta else (None, None)
    elif fase == _FASE_TURNO:
        parte, motivo = USUARIO, RESPOSTA
    elif fase == _FASE_PERGUNTA:
        parte, motivo = USUARIO, PERGUNTA
    elif fase == _FASE_APROVACAO:
        parte, motivo = USUARIO, APROVACAO
    if ate - anterior > PAUSA:
        parte, motivo, nome, exe = PAUSA_PARTE, None, None, None
    elif parte != USUARIO:
        motivo = None
    return Trecho(
        agente=agente,
        sessao_hash=estado["sessao"],
        inicio=anterior,
        fim=ate,
        parte=parte,
        motivo=motivo,
        ferramenta=nome,
        executavel=exe,
        modelo=estado.get("modelo"),
        esforco=estado.get("esforco"),
        cwd=estado.get("cwd"),
    )


def _avancar(estado: dict, em: datetime) -> None:
    anterior = _instante(estado.get("t"))
    if anterior is None or em > anterior:
        estado["t"] = _iso(em)


# ---------- Claude Code ----------


def _ferramenta_claude(bloco: dict) -> list:
    nome = _texto_curto(bloco.get("name"), 64) or "?"
    entrada = bloco.get("input")
    if nome in TERMINAIS and isinstance(entrada, dict):
        return [nome, executavel(entrada.get("command"))]
    return [nome, None]


def _decidido_por_voce(decisao: Any) -> bool:
    """A decisão de permissão foi tomada por você (não por regra, modo ou classificador)."""
    if not isinstance(decisao, dict):
        return False
    origem = str(decisao.get("source") or "")
    return origem.startswith("user") and decisao.get("reasonType") != "rule"


def _resultado_claude(dados: dict, resultados: list, estado: dict) -> list[Trecho]:
    em = _instante(dados.get("timestamp"))
    pendentes = estado.setdefault("pend", {})
    fechadas = [pendentes.pop(bloco.get("tool_use_id"), None) for bloco in resultados]
    fechadas = [item for item in fechadas if item]
    fase, motivo, ferramenta = _FASE_FERRAMENTA, None, fechadas[0] if fechadas else None
    if ferramenta and ferramenta[0] in PERGUNTAS_CLAUDE:
        fase = _FASE_PERGUNTA
    elif ferramenta and (
        ferramenta[0] in APROVACOES_CLAUDE or _decidido_por_voce(dados.get("permissionDecision"))
    ):
        fase = _FASE_APROVACAO
    trecho = _emitir(estado, CLAUDE, em, fase, ferramenta, motivo) if estado.get("fase") else None
    estado["fase"] = _FASE_FERRAMENTA if pendentes else _FASE_MODELO
    _avancar(estado, em)
    return [trecho] if trecho else []


def tempo_claude(linha: bytes, _deslocamento: int, estado: dict) -> list[Trecho]:
    """Trechos fechados por uma linha de transcrito do Claude Code.

    Pedido seu (linha `user` com texto) abre o turno; linha `assistant` é resposta do
    modelo e pode abrir chamadas de ferramenta (`tool_use`); linha `user` com `tool_result`
    fecha a chamada, com a decisão de permissão (`permissionDecision`). `stop_reason`
    `end_turn` encerra o turno: daí em diante o agente espera você.
    """
    if b'"user"' not in linha and b'"assistant"' not in linha:
        return []
    dados = json.loads(linha)
    tipo = dados.get("type")
    mensagem = dados.get("message")
    em = _instante(dados.get("timestamp"))
    if tipo not in ("user", "assistant") or not isinstance(mensagem, dict) or em is None:
        return []
    # Subagentes rodam dentro da chamada da ferramenta que os abriu: não somam de novo.
    if dados.get("isSidechain") or dados.get("isMeta") or not dados.get("sessionId"):
        return []
    tempo = estado.setdefault("tempo", {})
    sessao = hash_curto(str(dados["sessionId"]))
    if tempo.get("sessao") != sessao:
        tempo.clear()
        tempo["sessao"] = sessao
    tempo["cwd"] = _texto_curto(dados.get("cwd"), 500) or tempo.get("cwd")
    conteudo = mensagem.get("content")
    conteudo = conteudo if isinstance(conteudo, list) else []
    blocos = [bloco for bloco in conteudo if isinstance(bloco, dict)]
    if tipo == "user":
        resultados = [bloco for bloco in blocos if bloco.get("type") == "tool_result"]
        if resultados:
            return _resultado_claude(dados, resultados, tempo)
        # Pedido novo (ou interrupção): o que estava pendente fica para trás.
        trecho = _emitir(tempo, CLAUDE, em)
        tempo["pend"] = {}
        tempo["fase"] = _FASE_MODELO
        _avancar(tempo, em)
        return [trecho] if trecho else []
    return _resposta_claude(dados, mensagem, blocos, tempo)


def _resposta_claude(dados: dict, mensagem: dict, blocos: list, tempo: dict) -> list[Trecho]:
    """Linha `assistant`: fecha o trecho do modelo e abre as chamadas de ferramenta."""
    em = _instante(dados.get("timestamp"))
    modelo = _texto_curto(mensagem.get("model"), 120)
    if modelo and not modelo.startswith("<"):
        tempo["modelo"] = modelo
    esforco = _texto_curto(dados.get("effort") or dados.get("perTurnEffort"), 16)
    tempo["esforco"] = esforco or tempo.get("esforco")
    trecho = _emitir(tempo, CLAUDE, em) if tempo.get("fase") else None
    pendentes = tempo.setdefault("pend", {})
    for bloco in blocos:
        if bloco.get("type") == "tool_use" and isinstance(bloco.get("id"), str):
            pendentes[bloco["id"]] = _ferramenta_claude(bloco)
    if pendentes:
        tempo["fase"] = _FASE_FERRAMENTA
    else:
        tempo["fase"] = _FASE_TURNO if mensagem.get("stop_reason") == "end_turn" else _FASE_MODELO
    _avancar(tempo, em)
    return [trecho] if trecho else []


# ---------- Codex ----------

_CODEX_MARCAS = (
    b'"item_completed"', b'"task_started"', b'"task_complete"', b'"turn_aborted"',
    b'"turn_context"', b'"session_meta"', b"request_user_input", b'"function_call_output"',
    b"approval_request",
)


def _ferramenta_codex(item: dict) -> list | None:
    """`[nome, executavel]` de um item de ferramenta do Codex; None se não é ferramenta."""
    tipo = item.get("type")
    if tipo == "CommandExecution":
        return ["shell", executavel(item.get("command"))]
    if tipo == "McpToolCall":
        servidor = _texto_curto(item.get("server"), 24) or "?"
        nome = _texto_curto(item.get("tool"), 32) or "?"
        return [f"mcp__{servidor}__{nome}"[:64], None]
    if tipo == "FileChange":
        return ["apply_patch", None]
    if tipo == "Extension":
        return [_texto_curto(item.get("kind"), 64) or "extension", None]
    if tipo == "CollabAgentToolCall":
        return [f"agent.{_texto_curto(item.get('tool'), 40) or '?'}", None]
    return None


def _de_ms(valor: Any) -> datetime | None:
    if not isinstance(valor, int) or isinstance(valor, bool) or valor <= 0:
        return None
    return datetime.fromtimestamp(valor / 1000, tz=UTC)


def _item_codex(carga: dict, tempo: dict) -> list[Trecho]:
    item = carga.get("item") if isinstance(carga.get("item"), dict) else {}
    ferramenta = _ferramenta_codex(item)
    inicio, fim = _de_ms(carga.get("started_at_ms")), _de_ms(carga.get("completed_at_ms"))
    if ferramenta is None or inicio is None or fim is None or fim < inicio:
        return []
    trechos = []
    if trecho := _emitir(tempo, CODEX, inicio):
        trechos.append(trecho)
    # Itens em paralelo: o começo deste já pode ter passado.
    anterior = _instante(tempo.get("t"))
    if anterior is not None and inicio < anterior:
        inicio = anterior
    fase_antes = tempo.get("fase")
    tempo["t"] = _iso(inicio)
    if fim > inicio and (trecho := _emitir(tempo, CODEX, fim, _FASE_FERRAMENTA, ferramenta)):
        trechos.append(trecho)
    tempo["fase"] = fase_antes or _FASE_MODELO
    _avancar(tempo, fim)
    return trechos


def tempo_codex(  # pylint: disable=too-many-return-statements
    linha: bytes, _deslocamento: int, estado: dict
) -> list[Trecho]:
    """Trechos fechados por uma linha de sessão do Codex.

    `task_started` abre o turno e `task_complete` (ou `turn_aborted`) o encerra; cada
    `item_completed` de ferramenta traz início e fim em milissegundos; `turn_context` dá o
    modelo e o esforço. Usa o estado da coleta de tokens (sessão, pasta e modelo), que lê a
    mesma linha antes. Uma sessão derivada copia o histórico da origem: eventos anteriores
    ao próprio `session_meta` são ignorados. Sessões de subagente (`source.subagent`, como
    o revisor automático de aprovações) não somam tempo.
    """
    if not any(marca in linha for marca in _CODEX_MARCAS):
        return []
    dados = json.loads(linha)
    carga = dados.get("payload")
    em = _instante(dados.get("timestamp"))
    if not isinstance(carga, dict) or em is None or not estado.get("sessao"):
        return []
    tempo = estado.setdefault("tempo", {})
    tempo["sessao"] = estado["sessao"]
    tempo["cwd"] = estado.get("cwd")
    tempo["modelo"] = estado.get("modelo") or tempo.get("modelo")
    tipo, subtipo = dados.get("type"), carga.get("type")
    if tipo == "session_meta":
        if "desde" not in tempo:
            tempo["desde"] = _iso(em)
            # Subagentes (inclusive o revisor automático de aprovações) rodam em paralelo
            # à sessão que os abriu, cujo tempo já conta a espera por eles.
            origem = carga.get("source")
            tempo["subagente"] = isinstance(origem, dict) and "subagent" in origem
        return []
    if tempo.get("subagente"):
        return []
    desde = _instante(tempo.get("desde"))
    if desde is not None and em < desde:
        return []
    if tipo == "turn_context":
        tempo["esforco"] = _texto_curto(carga.get("effort"), 16) or tempo.get("esforco")
        return []
    if subtipo == "item_completed":
        return _item_codex(carga, tempo)
    proxima = _proxima_fase_codex(subtipo, carga, tempo)
    if proxima is None:
        return []
    trecho = _emitir(tempo, CODEX, em) if tempo.get("fase") else None
    tempo["fase"] = proxima
    _avancar(tempo, em)
    return [trecho] if trecho else []


def _proxima_fase_codex(  # pylint: disable=too-many-return-statements
    subtipo: Any, carga: dict, tempo: dict
) -> str | None:
    """Fase que um evento do Codex abre; None quando o evento não muda a fase."""
    if subtipo == "task_started":
        return _FASE_MODELO
    if subtipo in ("task_complete", "turn_aborted"):
        return _FASE_TURNO
    if subtipo == "function_call" and "request_user_input" in str(carga.get("name")):
        tempo["pergunta"] = carga.get("call_id")
        return _FASE_PERGUNTA
    if subtipo == "function_call_output" and tempo.get("pergunta"):
        if carga.get("call_id") != tempo["pergunta"]:
            return None
        tempo["pergunta"] = None
        return _FASE_MODELO
    if str(subtipo).endswith("approval_request"):
        return _FASE_APROVACAO
    return None


LEITORES_TEMPO = {CLAUDE: tempo_claude, CODEX: tempo_codex}




# ---------- Somas por card, sessão, agente ----------


@dataclass
class Partes:  # pylint: disable=too-many-instance-attributes
    """Segundos de cada parte, com a espera pelo usuário aberta por motivo."""

    modelo: float = 0
    ferramenta: float = 0
    usuario: float = 0
    pausa: float = 0
    aprovacao: float = 0
    pergunta: float = 0
    resposta: float = 0

    @property
    def ativo(self) -> float:
        """Tempo ativo: tudo menos as pausas."""
        return self.modelo + self.ferramenta + self.usuario

    def somar(self, parte: str, motivo: str | None, segundos: float) -> None:
        """Acrescenta a soma de um grupo (parte e motivo)."""
        if parte in PARTES:
            setattr(self, parte, getattr(self, parte) + segundos)
        if parte == USUARIO and motivo in (APROVACAO, PERGUNTA, RESPOSTA):
            setattr(self, motivo, getattr(self, motivo) + segundos)

    def juntar(self, outra: Partes) -> None:
        """Soma outra parcial nesta."""
        for campo in (*PARTES, APROVACAO, PERGUNTA, RESPOSTA):
            setattr(self, campo, getattr(self, campo) + getattr(outra, campo))


def partes_por(sessao: Session, condicoes: list, agrupar: list) -> dict[tuple, Partes]:
    """Segundos por parte de `uso_tempo`, agrupados pelas colunas dadas."""
    consulta = (
        select(*agrupar, UsoTempo.parte, UsoTempo.motivo, func.sum(UsoTempo.segundos))
        .where(*condicoes)
        .group_by(*agrupar, UsoTempo.parte, UsoTempo.motivo)
    )
    resultado: dict[tuple, Partes] = {}
    for linha in sessao.exec(consulta):
        *chave, parte, motivo, segundos = linha
        resultado.setdefault(tuple(chave), Partes()).somar(parte, motivo, float(segundos or 0))
    return resultado
