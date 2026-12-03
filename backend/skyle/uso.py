# SPDX-License-Identifier: AGPL-3.0-or-later
"""Coleta de tokens dos registros que os agentes já gravam (fase 11).

Fontes, todas montadas no container somente leitura e opcionais:

- Claude Code: transcritos JSONL (`~/.claude/projects`), linhas `assistant` com `message.usage`;
- Codex: sessões JSONL (`~/.codex/sessions`), eventos `token_count`;
- ai-memory: log diário do servidor; a versão 2.6.0 registra cada consolidação por LLM,
  mas não os tokens, então conta a chamada e marca os tokens como indisponíveis.

Privacidade: esses arquivos têm as conversas inteiras. Daqui só saem números e
metadados (agente, modelo, horário, tokens e a pasta de trabalho para achar o
projeto). Nenhum texto de prompt, resposta, comando ou resultado de ferramenta é
guardado, registrado em log ou devolvido; os ids de sessão e de mensagem viram hash.
Linhas ilegíveis são só contadas: nem a linha nem a mensagem do erro vão para o log.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, case, update
from sqlalchemy.dialects.sqlite import insert
from sqlmodel import Session, col, delete, select

from skyle.leitura import (
    AI_MEMORY,
    CLAUDE,
    CODEX,
    hash_curto,
    instante,
    normalizar,
    texto_curto,
)
from skyle.componentes import componente_do_cwd, pastas_dos_componentes
from skyle.estatisticas_diarias import reconstruir_diarios
from skyle.preferencias import memoria_global
from skyle.models import (
    Ator,
    Card,
    Evento,
    IntervaloPresenca,
    Projeto,
    UsoArquivo,
    UsoFonte,
    UsoMensagem,
    UsoTempo,
    agora,
)
from skyle.tempo import LEITORES_TEMPO, Trecho

logger = logging.getLogger("skyle")

FONTES = (CLAUDE, CODEX, AI_MEMORY)
NOME_FONTE = {CLAUDE: "Claude Code", CODEX: "Codex", AI_MEMORY: "ai-memory"}
VARIAVEL_FONTE = {
    CLAUDE: "SKYLE_FONTE_CLAUDE",
    CODEX: "SKYLE_FONTE_CODEX",
    AI_MEMORY: "SKYLE_FONTE_AI_MEMORY",
}
TAMANHO_LOTE = 500
# Mensagens recentes são religadas a projeto e card a cada coleta: o skyle_done
# ou um projeto novo podem chegar depois das mensagens.
DIAS_RELIGAR = 3


def _inteiro(valor: Any) -> int:
    return valor if isinstance(valor, int) and not isinstance(valor, bool) and valor > 0 else 0


_instante = instante
_texto_curto = texto_curto


CAMPOS_TOKENS = ("entrada", "saida", "cache_lido", "cache_criado", "raciocinio")


@dataclass
class Registro:
    """Uma mensagem com uso de tokens, já sem nenhum texto da conversa.

    `tokens` tem os campos de `CAMPOS_TOKENS`; None quando a fonte não informa tokens.
    """

    chave: str
    agente: str
    sessao_hash: str
    modelo: str | None
    em: datetime
    tokens: dict[str, int] | None = None
    cwd: str | None = None

    def linha(self, fonte: str) -> dict:
        """Valores para gravar em `uso_mensagem`."""
        tokens = self.tokens or {}
        return {
            "chave": self.chave,
            "fonte": fonte,
            "agente": self.agente,
            "sessao_hash": self.sessao_hash,
            "modelo": self.modelo,
            "em": self.em,
            **{campo: tokens.get(campo) for campo in CAMPOS_TOKENS},
            "cwd": self.cwd,
        }


# ---------- Leitores: uma linha de registro → Registro (ou nada) ----------


def ler_claude(linha: bytes, _deslocamento: int, _estado: dict) -> Registro | None:
    """Linha `assistant` de um transcrito do Claude Code.

    A mesma mensagem da API aparece numa linha por bloco de conteúdo, com o mesmo
    `message.id`: a chave é esse id, e a gravação fica com o maior valor de cada campo.
    """
    if b'"usage"' not in linha or b'"assistant"' not in linha:
        return None
    dados = json.loads(linha)
    mensagem = dados.get("message")
    if dados.get("type") != "assistant" or not isinstance(mensagem, dict):
        return None
    uso = mensagem.get("usage")
    id_mensagem = mensagem.get("id")
    sessao = dados.get("sessionId")
    em = _instante(dados.get("timestamp"))
    if not isinstance(uso, dict) or not isinstance(id_mensagem, str) or not sessao or not em:
        return None
    detalhes = uso.get("output_tokens_details")
    tokens = {
        "entrada": _inteiro(uso.get("input_tokens")),
        "saida": _inteiro(uso.get("output_tokens")),
        "cache_lido": _inteiro(uso.get("cache_read_input_tokens")),
        "cache_criado": _inteiro(uso.get("cache_creation_input_tokens")),
        "raciocinio": (
            _inteiro(detalhes.get("thinking_tokens")) if isinstance(detalhes, dict) else 0
        ),
    }
    if not any(tokens.values()):
        # Mensagens sintéticas do próprio Claude Code vêm com uso zerado.
        return None
    return Registro(
        chave=hash_curto(f"{CLAUDE}:{id_mensagem}"),
        agente=CLAUDE,
        sessao_hash=hash_curto(str(sessao)),
        modelo=_texto_curto(mensagem.get("model"), 120),
        em=em,
        tokens=tokens,
        cwd=_texto_curto(dados.get("cwd"), 500),
    )


_CODEX_INTERESSA = (b'"session_meta"', b'"turn_context"', b'"token_count"')


def _tokens_codex(ultimo: dict) -> dict[str, int]:
    """O Codex conta a entrada com o cache dentro; aqui `entrada` é só a parte sem cache,
    como no Claude. A saída já inclui o raciocínio."""
    entrada = _inteiro(ultimo.get("input_tokens"))
    cache_lido = _inteiro(ultimo.get("cached_input_tokens"))
    cache_criado = _inteiro(ultimo.get("cache_write_input_tokens"))
    return {
        "entrada": max(0, entrada - cache_lido - cache_criado),
        "saida": _inteiro(ultimo.get("output_tokens")),
        "cache_lido": cache_lido,
        "cache_criado": cache_criado,
        "raciocinio": _inteiro(ultimo.get("reasoning_output_tokens")),
    }


def _atualizar_estado_codex(tipo: Any, carga: dict, estado: dict) -> None:
    """`session_meta` e `turn_context` só trazem sessão, pasta e modelo para o estado.

    Uma sessão derivada (`forked_from_id`) grava o próprio `session_meta` e, logo depois,
    o da sessão de origem: a sessão do arquivo é sempre a do primeiro. Com a da origem,
    os eventos ganhavam a chave dela e se fundiam com os da sessão original.
    """
    sessao = carga.get("id") or carga.get("session_id")
    if tipo == "session_meta" and sessao and "sessao" not in estado:
        estado["sessao"] = hash_curto(str(sessao))
    estado["cwd"] = _texto_curto(carga.get("cwd"), 500) or estado.get("cwd")
    if tipo == "turn_context":
        estado["modelo"] = _texto_curto(carga.get("model"), 120) or estado.get("modelo")


def ler_codex(linha: bytes, deslocamento: int, estado: dict) -> Registro | None:
    """Linha de uma sessão do Codex: cada `token_count` com total novo vira um registro."""
    if not any(marca in linha for marca in _CODEX_INTERESSA):
        return None
    dados = json.loads(linha)
    carga = dados.get("payload")
    if not isinstance(carga, dict):
        return None
    if dados.get("type") in ("session_meta", "turn_context"):
        _atualizar_estado_codex(dados.get("type"), carga, estado)
        return None
    info = carga.get("info") if carga.get("type") == "token_count" else None
    info = info if isinstance(info, dict) else {}
    ultimo = info.get("last_token_usage")
    total = info.get("total_token_usage")
    em = _instante(dados.get("timestamp"))
    if not isinstance(ultimo, dict) or not em or not estado.get("sessao"):
        return None
    # O Codex repete o token_count sem uso novo; só conta quando o total muda.
    soma = _inteiro(total.get("total_tokens")) if isinstance(total, dict) else None
    if soma is not None and soma == estado.get("ultimo_total"):
        return None
    estado["ultimo_total"] = soma
    ordem = dados.get("ordinal")
    marca = ordem if isinstance(ordem, int) else f"b{deslocamento}"
    return Registro(
        chave=hash_curto(f"{CODEX}:{estado['sessao']}:{marca}"),
        agente=CODEX,
        sessao_hash=estado["sessao"],
        modelo=estado.get("modelo"),
        em=em,
        tokens=_tokens_codex(ultimo),
        cwd=estado.get("cwd"),
    )


_ANSI = re.compile(rb"\x1b\[[0-9;]*m")
_CAMPO_SESSAO = re.compile(rb"\bsession=\"?([0-9A-Za-z_-]{8,80})")
_CAMPO_MODELO = re.compile(rb"\bmodel=\"([^\"]{1,120})\"")


def ler_ai_memory(linha: bytes, _deslocamento: int, estado: dict) -> Registro | None:
    """Linha do log diário do ai-memory 2.6.0 (texto, não JSON).

    Só duas linhas interessam: a que anuncia o modelo da consolidação (guardado no
    estado) e a que registra uma sessão consolidada por LLM. O log não traz tokens:
    o registro conta a chamada, com os tokens como indisponíveis.
    """
    if b"LLM" not in linha:
        return None
    limpa = _ANSI.sub(b"", linha)
    if b"checkpointing enabled" in limpa:
        if modelo := _CAMPO_MODELO.search(limpa):
            estado["modelo"] = modelo.group(1).decode("utf-8", "replace")
        return None
    if b"consolidated via LLM" not in limpa:
        return None
    sessao = _CAMPO_SESSAO.search(limpa)
    em = _instante(limpa.split(maxsplit=1)[0].decode("ascii", "replace")) if limpa else None
    if not sessao or not em:
        return None
    sessao_id = sessao.group(1).decode("ascii")
    return Registro(
        chave=hash_curto(f"{AI_MEMORY}:{sessao_id}:{em.isoformat()}"),
        agente=AI_MEMORY,
        # Mesmo hash dos transcritos: liga a consolidação ao projeto da sessão.
        sessao_hash=hash_curto(sessao_id),
        modelo=estado.get("modelo"),
        em=em,
    )


Leitor = Callable[[bytes, int, dict], Registro | None]
LEITORES: dict[str, Leitor] = {CLAUDE: ler_claude, CODEX: ler_codex, AI_MEMORY: ler_ai_memory}


def arquivos_da_fonte(fonte: str, pasta: Path) -> list[Path]:
    """Arquivos que a fonte lê, em ordem (o ai-memory em ordem de data)."""
    if fonte == AI_MEMORY:
        return sorted(pasta.glob("ai-memory.log.*"))
    return sorted(pasta.rglob("*.jsonl"))


def nome_exibido(fonte: str, relativo: str) -> str:
    """Nome do arquivo para as Configurações, sem o id de sessão que vem no nome.

    Transcritos e sessões são nomeados pelo id da sessão: mostra a pasta e um hash curto.
    """
    if fonte == AI_MEMORY:
        return relativo[:200]
    pasta, _, nome = relativo.rpartition("/")
    rotulo = f"sessão {hash_curto(nome)[:8]}"
    return f"{pasta} · {rotulo}"[-200:] if pasta else rotulo


def linhas_novas(caminho: Path, posicao: int) -> Iterator[tuple[int, bytes]]:
    """Linhas completas a partir de `posicao`, com o deslocamento de cada uma.

    Uma última linha sem quebra (o agente ainda está escrevendo) fica para a próxima leitura.
    """
    with caminho.open("rb") as arquivo:
        arquivo.seek(posicao)
        deslocamento = posicao
        for linha in arquivo:
            if not linha.endswith(b"\n"):
                return
            yield deslocamento, linha
            deslocamento += len(linha)


# ---------- Gravação ----------


def gravar(sessao: Session, fonte: str, registros: list[Registro]) -> None:
    """Grava sem duplicar: a chave é única; numa repetição, fica o maior valor de cada campo."""
    if not registros:
        return
    if fonte == AI_MEMORY:
        if not memoria_global(sessao):
            return
        desligados = {
            projeto.id for projeto in sessao.exec(select(Projeto)) if projeto.ai_memory is False
        }
        # O log de memória herda o projeto da sessão do agente; não coleta
        # chamadas de projetos que optaram por desligar a integração.
        sessoes = set(sessao.exec(select(UsoMensagem.sessao_hash).where(
            col(UsoMensagem.projeto_id).in_(desligados)
        )))
        registros = [registro for registro in registros if registro.sessao_hash not in sessoes]
        if not registros:
            return
    unicos: dict[str, dict] = {}
    for registro in registros:
        linha = registro.linha(fonte)
        anterior = unicos.get(registro.chave)
        if anterior:
            for campo in CAMPOS_TOKENS:
                if linha[campo] is not None:
                    linha[campo] = max(linha[campo], anterior[campo] or 0)
        unicos[registro.chave] = linha
    tabela = UsoMensagem.__table__  # pylint: disable=no-member
    comando = insert(tabela)
    novos = comando.excluded
    comando = comando.on_conflict_do_update(
        index_elements=["chave"],
        set_={
            campo: _maior(tabela.c[campo], getattr(novos, campo)) for campo in CAMPOS_TOKENS
        },
    )
    # Lista de parâmetros (executemany): o comando é compilado uma vez só. Com
    # `.values(lista)`, o SQLAlchemy montava um INSERT com milhares de parâmetros a cada
    # lote, e a primeira coleta de 1,5 GB de transcritos levava quase duas horas (#149).
    sessao.execute(comando, list(unicos.values()))


def gravar_tempo(sessao: Session, fonte: str, trechos: list[Trecho]) -> None:
    """Grava os trechos de tempo sem duplicar: o mesmo trecho relido tem a mesma chave."""
    if not trechos:
        return
    unicos = {linha["chave"]: linha for linha in (trecho.linha(fonte) for trecho in trechos)}
    comando = insert(UsoTempo.__table__)  # pylint: disable=no-member
    sessao.execute(
        comando.on_conflict_do_nothing(index_elements=["chave"]), list(unicos.values())
    )


def _maior(atual, novo):
    """`max` do SQLite que preserva o NULL de quem não tem tokens."""
    return case((atual.is_(None), novo), (novo.is_(None), atual), (novo > atual, novo), else_=atual)


# ---------- Ligação com projeto e card ----------


def pastas_dos_projetos(sessao: Session) -> list[tuple[str, int]]:
    """(pasta normalizada, projeto) do host e do container, da mais longa à mais curta.

    Inclui a pasta de cada componente (multirepo): um cwd dentro de qualquer componente,
    ou na pasta de cima, aponta para o projeto.
    """
    pastas = []
    for projeto in sessao.exec(select(Projeto)):
        for pasta in (projeto.pasta_host, projeto.pasta_container):
            if pasta:
                pastas.append((normalizar(pasta), projeto.id))
    pastas += [(pasta, projeto_id) for pasta, projeto_id, _ in pastas_dos_componentes(sessao)]
    return sorted(set(pastas), key=lambda item: len(item[0]), reverse=True)


def projeto_do_cwd(cwd: str | None, pastas: list[tuple[str, int]]) -> int | None:
    """Projeto cuja pasta contém o cwd da sessão; None fica "fora dos projetos"."""
    if not cwd:
        return None
    alvo = normalizar(cwd)
    for pasta, projeto_id in pastas:
        if alvo == pasta or alvo.startswith(pasta + "/"):
            return projeto_id
    return None


@dataclass
class _Janela:
    inicio: datetime
    fim: datetime | None
    card_id: int


@dataclass
class Janelas:
    """Janelas de trabalho por (agente, projeto): skyle_start → skyle_done e presença."""

    cards: dict[tuple[str, int], list[_Janela]] = field(default_factory=dict)
    presencas: dict[tuple[str, int], list[_Janela]] = field(default_factory=dict)

    def card_em(self, agente: str, projeto_id: int, em: datetime) -> int | None:
        """Card do intervalo skyle_start → skyle_done; senão, de uma presença ligada ao card."""
        for grupo in (self.cards, self.presencas):
            dentro = [
                janela
                for janela in grupo.get((agente, projeto_id), [])
                if janela.inicio <= em and (janela.fim is None or em <= janela.fim)
            ]
            if dentro:
                return max(dentro, key=lambda janela: janela.inicio).card_id
        return None


def montar_janelas(sessao: Session) -> Janelas:
    """Lê os eventos skyle_start/skyle_done e os intervalos de presença com card."""
    janelas = Janelas()
    abertas: dict[tuple[str, int], dict[int, _Janela]] = {}
    eventos = sessao.exec(
        select(Evento)
        .where(
            col(Evento.tipo).in_(("skyle_start", "skyle_done")),
            col(Evento.ator).in_((Ator.CLAUDE, Ator.CODEX)),
            col(Evento.card_id).is_not(None),
            col(Evento.projeto_id).is_not(None),
        )
        .order_by(col(Evento.em), col(Evento.id))
    )
    for evento in eventos:
        chave = (str(evento.ator), evento.projeto_id)
        do_agente = abertas.setdefault(chave, {})
        if evento.tipo == "skyle_start":
            if evento.card_id in do_agente:
                continue
            janela = _Janela(evento.em, None, evento.card_id)
            do_agente[evento.card_id] = janela
            janelas.cards.setdefault(chave, []).append(janela)
        elif janela := do_agente.pop(evento.card_id, None):
            janela.fim = evento.em
    for intervalo in sessao.exec(
        select(IntervaloPresenca).where(
            col(IntervaloPresenca.card_id).is_not(None),
            col(IntervaloPresenca.projeto_id).is_not(None),
        )
    ):
        chave = (str(intervalo.agente), intervalo.projeto_id)
        janelas.presencas.setdefault(chave, []).append(
            _Janela(intervalo.inicio_em, intervalo.fim_em, intervalo.card_id)
        )
    return janelas


def religar(
    sessao: Session,
    desde: datetime | None = None,
    *,
    confirmar_lotes: bool = True,
) -> int:
    """Liga as mensagens e os trechos de tempo (todos, ou os desde `desde`) a projeto e card.

    Devolve quantas linhas mudaram.
    """
    pastas = pastas_dos_projetos(sessao)
    janelas = montar_janelas(sessao)
    mudaram = _religar_tabela(
        sessao, UsoMensagem, UsoMensagem.em, pastas, janelas, desde, confirmar_lotes
    )
    mudaram += _religar_tabela(
        sessao, UsoTempo, UsoTempo.inicio_em, pastas, janelas, desde, confirmar_lotes
    )
    return mudaram + _religar_componentes(sessao, desde, confirmar_lotes)


def _religar_componentes(
    sessao: Session, desde: datetime | None, confirmar_lotes: bool
) -> int:
    """Componente dos trechos de tempo: pela pasta de trabalho; senão, o do card."""
    pastas = pastas_dos_componentes(sessao)
    consulta = select(UsoTempo.id, UsoTempo.cwd, UsoTempo.card_id, UsoTempo.componente_id)
    if desde is not None:
        consulta = consulta.where(UsoTempo.inicio_em >= desde)
    linhas = sessao.exec(consulta).all()
    do_card = dict(
        sessao.exec(
            select(Card.id, Card.componente_id).where(
                col(Card.id).in_({linha.card_id for linha in linhas if linha.card_id})
            )
        ).all()
    ) if linhas else {}
    mudaram = 0
    for linha in linhas:
        achado = componente_do_cwd(linha.cwd, pastas)
        componente_id = achado[1] if achado else do_card.get(linha.card_id)
        if componente_id != linha.componente_id:
            sessao.execute(
                update(UsoTempo)
                .where(col(UsoTempo.id) == linha.id)
                .values(componente_id=componente_id)
            )
            mudaram += 1
            if confirmar_lotes and mudaram % TAMANHO_LOTE == 0:
                sessao.commit()
    return mudaram


def _religar_tabela(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
    sessao: Session,
    modelo,
    coluna_em,
    pastas: list[tuple[str, int]],
    janelas: Janelas,
    desde: datetime | None,
    confirmar_lotes: bool,
) -> int:
    # Só as colunas (sem objetos do ORM): os commits por lote não forçam releituras.
    consulta = select(
        modelo.id,
        modelo.agente,
        coluna_em.label("em"),
        modelo.cwd,
        modelo.sessao_hash,
        modelo.projeto_id,
        modelo.card_id,
    )
    if desde is not None:
        consulta = consulta.where(coluna_em >= desde)
    linhas = sessao.exec(consulta).all()
    # O ai-memory não sabe a pasta: herda a da sessão de agente com o mesmo hash.
    sem_pasta = {m.sessao_hash for m in linhas if m.cwd is None}
    pasta_da_sessao: dict[str, str] = {}
    if sem_pasta:
        for sessao_hash, cwd in sessao.exec(
            select(UsoMensagem.sessao_hash, UsoMensagem.cwd)
            .where(col(UsoMensagem.sessao_hash).in_(sem_pasta), col(UsoMensagem.cwd).is_not(None))
            .distinct()
        ):
            pasta_da_sessao.setdefault(sessao_hash, cwd)
    mudaram = 0
    for linha in linhas:
        cwd = linha.cwd or pasta_da_sessao.get(linha.sessao_hash)
        projeto_id = projeto_do_cwd(cwd, pastas)
        card_id = (
            janelas.card_em(linha.agente, projeto_id, linha.em) if projeto_id is not None else None
        )
        if (linha.projeto_id, linha.card_id) != (projeto_id, card_id):
            sessao.execute(
                update(modelo)
                .where(col(modelo.id) == linha.id)
                .values(projeto_id=projeto_id, card_id=card_id)
            )
            mudaram += 1
            if confirmar_lotes and mudaram % TAMANHO_LOTE == 0:
                sessao.commit()
    return mudaram


# ---------- Coletor ----------


@dataclass
class ResultadoLeitura:
    """O que uma rodada leu de uma fonte."""

    registros: int = 0
    trechos: int = 0
    ilegiveis: int = 0
    arquivos: int = 0
    mais_antigo: datetime | None = None

    def visto(self, em: datetime) -> None:
        """Guarda o horário mais antigo lido na rodada (define até onde religar)."""
        if self.mais_antigo is None or em < self.mais_antigo:
            self.mais_antigo = em


class ColetorUso:
    """Lê as fontes montadas de forma incremental, uma rodada por vez."""

    def __init__(self, engine: Engine, pastas: dict[str, Path | None]) -> None:
        self._engine = engine
        self._pastas = pastas
        self._trava = threading.Lock()
        self.coletando = False
        self.ultimo_lido: str | None = None

    def pasta(self, fonte: str) -> Path | None:
        """Pasta montada da fonte; None quando a fonte está desligada."""
        if fonte == AI_MEMORY:
            with Session(self._engine) as sessao:
                if not memoria_global(sessao):
                    return None
        return self._pastas.get(fonte)

    def coletar(self, fontes: tuple[str, ...] = FONTES) -> dict[str, ResultadoLeitura]:
        """Uma rodada: lê o que há de novo, grava e religa as mensagens recentes."""
        with self._trava:
            self.coletando = True
            try:
                resultados = {}
                for fonte in fontes:
                    pasta = self.pasta(fonte)
                    if pasta is not None:
                        resultados[fonte] = self._coletar_fonte(fonte, pasta)
                # Religa os últimos dias e, se a rodada leu coisa mais antiga (primeira
                # leitura ou reimportação), desde o registro mais antigo lido.
                desde = _dias_atras(DIAS_RELIGAR)
                for lido in resultados.values():
                    if lido.mais_antigo is not None and lido.mais_antigo < desde:
                        desde = lido.mais_antigo
                with Session(self._engine) as sessao:
                    atualizou_linhas = any(
                        leitura.registros or leitura.trechos for leitura in resultados.values()
                    )
                    religadas = religar(sessao, desde)
                    if atualizou_linhas or religadas:
                        corte = _dias_atras(DIAS_RELIGAR)
                        for leitura in resultados.values():
                            if leitura.mais_antigo and leitura.mais_antigo < corte:
                                corte = leitura.mais_antigo
                        reconstruir_diarios(sessao, desde=corte.date())
                    sessao.commit()
                return resultados
            finally:
                self.coletando = False

    def reimportar(self, fonte: str) -> None:
        """Esquece até onde leu: a próxima rodada relê tudo, sem duplicar."""
        with self._trava, Session(self._engine) as sessao:
            sessao.exec(delete(UsoArquivo).where(col(UsoArquivo.fonte) == fonte))
            situacao = sessao.get(UsoFonte, fonte)
            if situacao:
                situacao.erro = None
                situacao.estado = "{}"
                sessao.add(situacao)
            sessao.commit()

    def _coletar_fonte(self, fonte: str, pasta: Path) -> ResultadoLeitura:
        resultado = ResultadoLeitura()
        with Session(self._engine) as sessao:
            situacao = sessao.get(UsoFonte, fonte) or UsoFonte(fonte=fonte)
            if not pasta.is_dir():
                situacao.erro = "pasta não encontrada no container (confira a montagem)"
                sessao.add(situacao)
                sessao.commit()
                return resultado
            estado_fonte = json.loads(situacao.estado or "{}")
            for caminho in arquivos_da_fonte(fonte, pasta):
                lido = self._ler_arquivo(sessao, fonte, pasta, caminho, estado_fonte, resultado)
                if lido:
                    situacao.ultimo_arquivo = self.ultimo_lido
                sessao.commit()
            situacao.lido_em = agora()
            situacao.estado = json.dumps(estado_fonte)
            situacao.erro = (
                f"{resultado.ilegiveis} linhas ilegíveis ignoradas" if resultado.ilegiveis else None
            )
            sessao.add(situacao)
            sessao.commit()
        return resultado

    def _ler_arquivo(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        sessao: Session,
        fonte: str,
        pasta: Path,
        caminho: Path,
        estado_fonte: dict,
        resultado: ResultadoLeitura,
    ) -> bool:
        relativo = caminho.relative_to(pasta).as_posix()
        # O nome do arquivo traz o id da sessão: a posição fica guardada pelo hash do caminho.
        chave = hash_curto(relativo)
        try:
            info = caminho.stat()
        except OSError:
            return False
        arquivo = sessao.get(UsoArquivo, (fonte, chave)) or UsoArquivo(fonte=fonte, caminho=chave)
        if arquivo.tamanho == info.st_size and arquivo.modificado == info.st_mtime:
            return False
        if info.st_size < arquivo.posicao:
            # Arquivo recriado ou truncado: relê do começo (a chave evita duplicar).
            arquivo.posicao = 0
            arquivo.estado = "{}"
        # No ai-memory, o modelo vem de uma linha anterior, às vezes de outro arquivo.
        estado = json.loads(arquivo.estado or "{}")
        if fonte == AI_MEMORY:
            estado = estado_fonte
        self.ultimo_lido = nome_exibido(fonte, relativo)
        try:
            posicao = _ler_linhas(sessao, fonte, caminho, arquivo.posicao, estado, resultado)
        except OSError:
            logger.warning("Falha ao ler um arquivo da fonte de uso %s", fonte)
            return False
        resultado.arquivos += 1
        arquivo.posicao = posicao
        arquivo.tamanho = info.st_size
        arquivo.modificado = info.st_mtime
        arquivo.estado = "{}" if fonte == AI_MEMORY else json.dumps(estado)
        arquivo.lido_em = agora()
        sessao.add(arquivo)
        return True


def _ler_linhas(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    sessao: Session,
    fonte: str,
    caminho: Path,
    posicao: int,
    estado: dict,
    resultado: ResultadoLeitura,
) -> int:
    """Lê e grava as linhas novas em lotes (tokens e trechos de tempo); devolve até onde leu."""
    leitor = LEITORES[fonte]
    leitor_tempo = LEITORES_TEMPO.get(fonte)
    lote: list[Registro] = []
    trechos: list[Trecho] = []
    for deslocamento, linha in linhas_novas(caminho, posicao):
        posicao = deslocamento + len(linha)
        try:
            registro = leitor(linha, deslocamento, estado)
            if leitor_tempo is not None:
                for trecho in leitor_tempo(linha, deslocamento, estado):
                    trechos.append(trecho)
                    resultado.visto(trecho.inicio)
        except (ValueError, TypeError, AttributeError):
            resultado.ilegiveis += 1
            continue
        if registro:
            lote.append(registro)
            resultado.visto(registro.em)
        if len(lote) >= TAMANHO_LOTE or len(trechos) >= TAMANHO_LOTE:
            gravar(sessao, fonte, lote)
            gravar_tempo(sessao, fonte, trechos)
            # Commit por lote: uma sessão do Codex tem centenas de MB, e uma transação
            # do arquivo inteiro travaria o banco para a API e o MCP.
            sessao.commit()
            resultado.registros += len(lote)
            resultado.trechos += len(trechos)
            lote, trechos = [], []
    gravar(sessao, fonte, lote)
    gravar_tempo(sessao, fonte, trechos)
    resultado.registros += len(lote)
    resultado.trechos += len(trechos)
    return posicao


def _dias_atras(dias: int) -> datetime:
    return agora() - timedelta(days=dias)
