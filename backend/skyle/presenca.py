# SPDX-License-Identifier: AGPL-3.0-or-later
"""Presença efêmera dos hooks e intervalos de atividade por card."""

from __future__ import annotations

import hashlib
import ntpath
import posixpath
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import PurePosixPath, PureWindowsPath

from sqlmodel import Session, select

from skyle.models import (
    Ator,
    Card,
    Coluna,
    Componente,
    IntervaloPresenca,
    Projeto,
    UsoFerramenta,
    agora,
)

TEMPO_SEM_SINAL = timedelta(seconds=120)
RETENCAO_PARADO = timedelta(seconds=120)
MAXIMO_DE_SESSOES = 512
_SEPARADOR_WINDOWS = re.compile(r"^[A-Za-z]:|^\\\\")
_ARQUIVO_PATCH = re.compile(r"(?m)^\*\*\* (?:Update|Add|Delete) File:\s*(.+?)\s*$")
_EVENTOS = {
    "pretooluse": "PreToolUse",
    "beforetoolcall": "PreToolUse",
    "posttooluse": "PostToolUse",
    "aftertoolcall": "PostToolUse",
    "userpromptsubmit": "UserPromptSubmit",
    "sessionstart": "SessionStart",
    "stop": "Stop",
    "interrupt": "Interrupt",
    "sessionend": "SessionEnd",
    "notification": "Notification",
}
# Nomes do argumento de arquivo: Claude e Codex, depois os do Antigravity.
_CAMPOS_ARQUIVO = ("file_path", "path", "TargetFile", "AbsolutePath", "target_file")
_ENCERRAMENTOS = {"Stop", "Interrupt", "SessionEnd"}


@dataclass
class _AtividadeRecente:
    """Último sinal sanitizado exibido no painel."""

    evento: str
    ferramenta: str | None
    arquivo: str | None
    em: datetime


@dataclass
class _IntervaloAtivo:
    """Referência ao intervalo persistido e seu prazo renovável."""

    id: int
    inicio_em: datetime
    fim_em: datetime


@dataclass
class _EstadoPresenca:
    """Estado em memória sem conteúdo do hook nem caminho completo."""

    projeto_id: int
    agente: Ator
    card_id: int | None
    atividade: _AtividadeRecente
    intervalo: _IntervaloAtivo
    ativa: bool = True
    reter_ate: datetime | None = None


@dataclass(frozen=True)
class SinalHook:
    """Dados estritamente necessários depois de sanitizar o JSON do hook."""

    agente: Ator
    sessao_hash: str
    cwd: str | None
    evento: str
    ferramenta: str | None
    arquivo: str | None

    @property
    def chave(self) -> tuple[str, str]:
        """Identidade efêmera da execução, separada por agente."""
        return self.agente.value, self.sessao_hash


def _primeiro(payload: dict[str, object], *nomes: str) -> object:
    """Primeiro campo presente: Claude e Codex usam snake_case; o Antigravity, camelCase."""
    for nome in nomes:
        if nome in payload:
            return payload[nome]
    return None


def _chamada_antigravity(payload: dict[str, object]) -> dict[str, object]:
    """`toolCall` do Antigravity (`name` e `args`); vazio nos demais agentes."""
    chamada = payload.get("toolCall")
    return chamada if isinstance(chamada, dict) else {}


def evento_do_hook(payload: dict[str, object]) -> str:
    """Mapeia eventos conhecidos sem persistir nomes arbitrários do payload."""
    valor = _primeiro(payload, "hook_event_name", "hookEventName", "event")
    if not isinstance(valor, str):
        return "Atividade"
    chave = re.sub(r"[^a-z]", "", valor.casefold())
    return _EVENTOS.get(chave, "Atividade")


def identidade_da_sessao(payload: dict[str, object], agente: Ator) -> str | None:
    """Retorna hash da sessão; nunca mantém nem registra o identificador recebido."""
    valor = _primeiro(payload, "session_id", "sessionId", "conversationId")
    if (
        not isinstance(valor, str)
        or not valor.strip()
        or len(valor) > 256
        or any(ord(caractere) < 32 for caractere in valor)
    ):
        return None
    material = f"{agente.value}\0{valor.strip()}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def hash_da_sessao_de_uso(payload: dict[str, object]) -> str | None:
    """Hash da sessão no formato da coleta de tokens (sha256 do id, sem o agente).

    É o que liga o passo de ferramenta às chamadas ao modelo da mesma sessão; o id
    recebido não é guardado.
    """
    valor = _primeiro(payload, "session_id", "sessionId", "conversationId")
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 256:
        return None
    return hashlib.sha256(valor.strip().encode("utf-8")).hexdigest()


def registrar_ferramenta(
    sessao: Session, agente: Ator, payload: dict[str, object], sinal: SinalHook
) -> bool:
    """Grava o passo de um `PostToolUse`: só ferramenta, nome-base do arquivo e horário.

    O `PreToolUse` saiu dos hooks; contar só o `PostToolUse` também evita passo em dobro
    em instalações antigas, que ainda mandam os dois.
    """
    if sinal.evento != "PostToolUse" or sinal.ferramenta is None:
        return False
    sessao_hash = hash_da_sessao_de_uso(payload)
    if sessao_hash is None:
        return False
    projeto = projeto_do_cwd(sessao, sinal.cwd) if sinal.cwd else None
    sessao.add(
        UsoFerramenta(
            agente=agente.value,
            sessao_hash=sessao_hash,
            em=agora(),
            ferramenta=sinal.ferramenta,
            arquivo=sinal.arquivo,
            projeto_id=projeto.id if projeto else None,
        )
    )
    sessao.commit()
    return True


def ferramenta_do_hook(payload: dict[str, object]) -> str | None:
    """Aceita apenas nomes curtos de ferramenta; ignora o restante do input."""
    valor = _primeiro(payload, "tool_name", "tool")
    if valor is None:
        valor = _chamada_antigravity(payload).get("name")
    if not isinstance(valor, str) or not 1 <= len(valor.strip()) <= 64:
        return None
    nome = valor.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.:-]+", nome):
        return None
    return nome


def arquivo_do_hook(payload: dict[str, object], ferramenta: str | None) -> str | None:
    """Extrai e guarda somente o basename, inclusive do patch do Codex."""
    entrada = payload.get("tool_input", _chamada_antigravity(payload).get("args"))
    dados = entrada if isinstance(entrada, dict) else {}
    caminho: object = _primeiro(dados, *_CAMPOS_ARQUIVO)
    if (
        caminho is None
        and ferramenta is not None
        and ferramenta.casefold() == "apply_patch"
        and isinstance(comando := dados.get("command"), str)
    ):
        trecho = _ARQUIVO_PATCH.search(comando[:16_384])
        caminho = trecho.group(1) if trecho else None
    if not isinstance(caminho, str):
        return None
    nome = caminho.strip().replace("\\", "/").rstrip("/").rsplit("/", maxsplit=1)[-1]
    nome = re.sub(r"[\x00-\x1f\x7f]", "", nome).strip()
    if nome in {"", ".", ".."}:
        return None
    return nome[:120]


def _partes_absolutas(texto: str) -> tuple[str, tuple[str, ...]] | None:
    """Normaliza caminho lexicalmente sem consultar o filesystem do servidor."""
    if not texto or len(texto) > 4096 or "\0" in texto:
        return None
    if _SEPARADOR_WINDOWS.match(texto):
        normalizado = ntpath.normpath(texto)
        caminho = PureWindowsPath(normalizado)
        if not caminho.is_absolute():
            return None
        return "windows", tuple(parte.casefold() for parte in caminho.parts)
    normalizado = posixpath.normpath(texto)
    caminho = PurePosixPath(normalizado)
    if not caminho.is_absolute():
        return None
    return "posix", caminho.parts


def _especificidade(cwd: str, raiz: str | None) -> int | None:
    """Retorna a profundidade da raiz se ela contiver cwd por segmentos."""
    if not raiz:
        return None
    alvo = _partes_absolutas(cwd)
    base = _partes_absolutas(raiz)
    if alvo is None or base is None or alvo[0] != base[0]:
        return None
    partes_alvo, partes_base = alvo[1], base[1]
    if len(partes_alvo) < len(partes_base) or partes_alvo[: len(partes_base)] != partes_base:
        return None
    return len(partes_base)


def projeto_do_cwd(sessao: Session, cwd: str) -> Projeto | None:
    """Escolhe a raiz cadastrada mais específica; empates entre projetos são ignorados."""
    candidatos: dict[int, tuple[int, Projeto]] = {}
    # Multirepo: a pasta de cada componente também aponta para o projeto.
    dos_componentes: dict[int, list[str | None]] = {}
    for componente in sessao.exec(select(Componente)):
        dos_componentes.setdefault(componente.projeto_id, []).extend(
            [componente.pasta_host, componente.pasta_container]
        )
    for projeto in sessao.exec(select(Projeto)):
        profundidades = [
            _especificidade(cwd, pasta)
            for pasta in (
                projeto.pasta_host,
                projeto.pasta_container,
                *dos_componentes.get(projeto.id, []),
            )
        ]
        profundidade = max((valor for valor in profundidades if valor is not None), default=None)
        if profundidade is not None and projeto.id is not None:
            candidatos[projeto.id] = (profundidade, projeto)
    if not candidatos:
        return None
    melhor = max(profundidade for profundidade, _ in candidatos.values())
    projetos = [projeto for profundidade, projeto in candidatos.values() if profundidade == melhor]
    return projetos[0] if len(projetos) == 1 else None


def _card_unico(sessao: Session, projeto: Projeto, agente: Ator) -> int | None:
    """Associa somente quando há exatamente um card correspondente em andamento."""
    cards = sessao.exec(
        select(Card).where(
            Card.projeto_id == projeto.id,
            Card.coluna == Coluna.DOING,
            Card.agente_atual == agente,
        )
    ).all()
    return cards[0].id if len(cards) == 1 else None


class Presencas:
    """Estado recente em memória e intervalos persistidos com prazo de silêncio."""

    def __init__(
        self,
        relogio: Callable[[], datetime] = agora,
        limite: int = MAXIMO_DE_SESSOES,
    ) -> None:
        self.relogio = relogio
        self.limite = limite
        self._estados: dict[tuple[str, str], _EstadoPresenca] = {}
        self._trava = threading.RLock()

    @property
    def quantidade(self) -> int:
        """Quantidade limitada de sessões retidas na memória."""
        with self._trava:
            return len(self._estados)

    def registrar(self, sessao: Session, sinal: SinalHook) -> bool:
        """Atualiza um hook sem guardar seu corpo nem misturar sessões."""
        agora_local = self.relogio()
        with self._trava:
            self._expirar(agora_local)
            atual = self._estados.get(sinal.chave)
            if sinal.evento in _ENCERRAMENTOS:
                return self._parar(sessao, sinal, atual, agora_local)
            projeto = projeto_do_cwd(sessao, sinal.cwd) if sinal.cwd else None
            if projeto is None or projeto.id is None:
                return self._sem_projeto(sessao, sinal, atual, agora_local)
            return self._associar(sessao, sinal, atual, projeto, agora_local)

    def _parar(
        self,
        sessao: Session,
        sinal: SinalHook,
        atual: _EstadoPresenca | None,
        instante: datetime,
    ) -> bool:
        self._encerrar(sessao, atual, instante)
        if atual is not None:
            atual.ativa = False
            atual.atividade = _AtividadeRecente(sinal.evento, None, None, instante)
            atual.intervalo.fim_em = min(instante, atual.intervalo.fim_em)
            atual.reter_ate = instante + RETENCAO_PARADO
        sessao.commit()
        return atual is not None

    def _sem_projeto(
        self,
        sessao: Session,
        sinal: SinalHook,
        atual: _EstadoPresenca | None,
        instante: datetime,
    ) -> bool:
        if atual is None:
            return False
        self._encerrar(sessao, atual, instante)
        self._estados.pop(sinal.chave, None)
        sessao.commit()
        return False

    def _associar(
        self,
        sessao: Session,
        sinal: SinalHook,
        atual: _EstadoPresenca | None,
        projeto: Projeto,
        instante: datetime,
    ) -> bool:
        card_id = _card_unico(sessao, projeto, sinal.agente)
        mesma_presenca = (
            atual is not None
            and atual.ativa
            and sinal.evento != "SessionStart"
            and atual.projeto_id == projeto.id
            and atual.card_id == card_id
        )
        if mesma_presenca and self._renovar(sessao, sinal, atual, instante):
            return True
        if atual is not None and atual.ativa:
            self._encerrar(sessao, atual, instante)
        self._limitar_memoria(sessao, instante, sinal.chave)
        return self._abrir(sessao, sinal, projeto, card_id, instante)

    def _renovar(
        self,
        sessao: Session,
        sinal: SinalHook,
        atual: _EstadoPresenca | None,
        instante: datetime,
    ) -> bool:
        if atual is None:
            return False
        intervalo = sessao.get(IntervaloPresenca, atual.intervalo.id)
        if intervalo is None:
            return False
        prazo = instante + TEMPO_SEM_SINAL
        intervalo.fim_em = prazo
        sessao.add(intervalo)
        sessao.commit()
        atual.atividade = _AtividadeRecente(
            sinal.evento, sinal.ferramenta, sinal.arquivo, instante
        )
        atual.intervalo.fim_em = prazo
        atual.reter_ate = prazo + RETENCAO_PARADO
        return True

    def _abrir(
        self,
        sessao: Session,
        sinal: SinalHook,
        projeto: Projeto,
        card_id: int | None,
        instante: datetime,
    ) -> bool:
        prazo = instante + TEMPO_SEM_SINAL
        intervalo = IntervaloPresenca(
            projeto_id=projeto.id,
            card_id=card_id,
            agente=sinal.agente,
            inicio_em=instante,
            fim_em=prazo,
        )
        sessao.add(intervalo)
        sessao.flush()
        sessao.commit()
        self._estados[sinal.chave] = _EstadoPresenca(
            projeto_id=projeto.id,
            agente=sinal.agente,
            card_id=card_id,
            atividade=_AtividadeRecente(
                sinal.evento, sinal.ferramenta, sinal.arquivo, instante
            ),
            intervalo=_IntervaloAtivo(intervalo.id, instante, prazo),
        )
        return True

    def listar(self, sessao: Session, workspace_id: int) -> list[dict[str, object]]:
        """Lista atividade atual e paradas recentes do workspace."""
        agora_local = self.relogio()
        with self._trava:
            self._expirar(agora_local)
            estados = list(self._estados.values())
            ids = {estado.projeto_id for estado in estados}
            if not ids:
                return []
            projetos = sessao.exec(
                select(Projeto).where(
                    Projeto.id.in_(ids), Projeto.workspace_id == workspace_id
                )
            ).all()
            por_id = {projeto.id: projeto for projeto in projetos}
            presencas = [
                {
                    "projeto_id": estado.projeto_id,
                    "projeto_slug": por_id[estado.projeto_id].slug,
                    "agente": estado.agente,
                    "card_id": estado.card_id,
                    "evento": estado.atividade.evento,
                    "ferramenta": estado.atividade.ferramenta,
                    "arquivo": estado.atividade.arquivo,
                    "em": estado.atividade.em,
                    "ativa": estado.ativa,
                }
                for estado in estados
                if estado.projeto_id in por_id
            ]
            return sorted(
                presencas,
                key=lambda item: (
                    item["projeto_slug"].casefold(),
                    item["agente"].value,
                    item["card_id"] or 0,
                    item["em"],
                ),
            )

    def _encerrar(
        self, sessao: Session, estado: _EstadoPresenca | None, instante: datetime
    ) -> None:
        if estado is None or not estado.ativa:
            return
        intervalo = sessao.get(IntervaloPresenca, estado.intervalo.id)
        if intervalo is not None:
            intervalo.fim_em = max(
                estado.intervalo.inicio_em, min(instante, intervalo.fim_em)
            )
            estado.intervalo.fim_em = intervalo.fim_em
            sessao.add(intervalo)

    def _expirar(self, instante: datetime) -> None:
        removidos = []
        for chave, estado in self._estados.items():
            if estado.ativa and instante >= estado.intervalo.fim_em:
                estado.ativa = False
                estado.reter_ate = estado.intervalo.fim_em + RETENCAO_PARADO
            if not estado.ativa and estado.reter_ate is not None and instante >= estado.reter_ate:
                removidos.append(chave)
        for chave in removidos:
            del self._estados[chave]

    def _limitar_memoria(
        self, sessao: Session, instante: datetime, nova_chave: tuple[str, str]
    ) -> None:
        if nova_chave in self._estados or len(self._estados) < self.limite:
            return
        chave_antiga = min(
            self._estados, key=lambda chave: self._estados[chave].atividade.em
        )
        estado = self._estados.pop(chave_antiga)
        self._encerrar(sessao, estado, instante)
