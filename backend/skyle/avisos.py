# SPDX-License-Identifier: AGPL-3.0-or-later
"""Avisos nativos do desktop (fase 24, #134): o que avisar, quando e para quem.

Este módulo não sabe nada de janela nem de sistema: lê os eventos novos do banco, o
último backup e os insights, aplica as preferências (chave geral, tipos, horário de
silêncio, janela em foco e workspaces), junta avisos próximos e não repete o mesmo
evento. Quem mostra o aviso é `skyle.desktop.notificacoes`, pela API de cada sistema.

Nenhum aviso leva conteúdo de conversa: só o título do card, o nome do projeto, o
agente, a versão ou o tipo do alerta.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import datetime, time, timedelta, tzinfo

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func
from sqlmodel import Session, col, select

from skyle.backup import servico as backup
from skyle.models import Card, Coluna, Config, Evento, Insight, Projeto, TipoCard

CHAVE_CONFIG = "avisos"
CHAVE_ESTADO = "avisos_estado"

CATEGORIAS = ("testes", "bug", "versao", "alertas", "semana")
# Eventos do mesmo tipo e da mesma chave dentro desta janela contam como o mesmo aviso.
JANELA_REPETICAO = timedelta(hours=6)
# A partir deste horário de segunda-feira sai o resumo da semana.
HORA_RESUMO = time(8, 0)
_MAXIMO_LEMBRADOS = 400
_MAXIMO_RETIDOS = 200
_VERSAO = re.compile(r"^v(?=\d)")
_HORARIO = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class ConfigAvisos(BaseModel):
    """Preferências de Configurações › Notificações."""

    model_config = ConfigDict(extra="forbid")
    ligado: bool = True
    testes: bool = True
    bug: bool = True
    versao: bool = True
    alertas: bool = True
    semana: bool = False
    silencio: bool = False
    silencio_de: str = "19:00"
    silencio_ate: str = "08:00"
    foco: bool = True
    # None: todos os workspaces, inclusive os criados depois.
    workspaces: list[int] | None = None

    @field_validator("silencio_de", "silencio_ate")
    @classmethod
    def _horario(cls, valor: str) -> str:
        if not _HORARIO.match(valor):
            raise ValueError("use HH:MM")
        return valor


class EstadoAvisos(BaseModel):
    """O que já foi visto, para não avisar de novo depois de um reinício."""

    cursor: int | None = None
    backup_em: str | None = None
    insights: list[int] = Field(default_factory=list)
    semana: str | None = None
    # chave do evento → quando foi avisado (ISO), para não repetir.
    lembrados: dict[str, str] = Field(default_factory=dict)
    # Avisos segurados pelo horário de silêncio, entregues quando ele acaba.
    retidos: list[dict] = Field(default_factory=list)


@dataclass
class Aviso:  # pylint: disable=too-many-instance-attributes
    """Um aviso, antes de virar texto: categoria e os dados reais que ele mostra."""

    categoria: str
    chave: str
    projeto_id: int | None = None
    projeto: str | None = None
    numero: int | None = None
    titulo: str | None = None
    agente: str | None = None
    versao: str | None = None
    # Alertas: changelog, backup ou insight. Bug: aberto ou corrigido.
    motivo: str | None = None
    # Agrupado: quantos avisos este representa e os projetos deles.
    quantidade: int = 1
    projetos: list[str] = field(default_factory=list)
    # Resumo da semana: concluídos na semana passada e esperando teste agora.
    concluidos: int | None = None
    em_testes: int | None = None

    @property
    def revisar(self) -> bool:
        """Se o aviso leva o botão Revisar (abre a tela Revisar)."""
        return self.categoria in ("testes", "bug", "versao", "semana")


@dataclass
class Ciclo:
    """Resultado de uma passada: o que mostrar agora e o que ficou segurado."""

    mostrar: list[Aviso]
    retidos: int
    em_testes: int


# ---------- Preferências e estado ----------


def _ler_json(sessao: Session, chave: str) -> dict:
    salvo = sessao.get(Config, chave)
    if salvo is None:
        return {}
    try:
        dados = json.loads(salvo.valor)
    except (TypeError, json.JSONDecodeError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _gravar_json(sessao: Session, chave: str, dados: dict) -> None:
    sessao.merge(Config(chave=chave, valor=json.dumps(dados, ensure_ascii=False)))


def ler_config(sessao: Session) -> ConfigAvisos:
    """Preferências salvas, com os padrões no que faltar ou estiver inválido."""
    try:
        return ConfigAvisos.model_validate(_ler_json(sessao, CHAVE_CONFIG))
    except ValueError:
        return ConfigAvisos()


def salvar_config(sessao: Session, config: ConfigAvisos) -> ConfigAvisos:
    """Grava as preferências (o commit fica com quem chamou)."""
    _gravar_json(sessao, CHAVE_CONFIG, config.model_dump())
    return config


def ler_estado(sessao: Session) -> EstadoAvisos:
    """Estado salvo da última passada (vazio na primeira)."""
    try:
        return EstadoAvisos.model_validate(_ler_json(sessao, CHAVE_ESTADO))
    except ValueError:
        return EstadoAvisos()


def gravar_estado(sessao: Session, estado: EstadoAvisos) -> None:
    """Grava o estado (o commit fica com quem chamou)."""
    _gravar_json(sessao, CHAVE_ESTADO, estado.model_dump())


# ---------- Contagem da bandeja ----------


def cards_em_testes(sessao: Session) -> int:
    """Cards esperando o seu teste em todos os projetos (o número da bandeja)."""
    total = sessao.exec(
        select(func.count()).select_from(Card).where(col(Card.coluna) == Coluna.TESTING)
    ).one()
    return int(total or 0)


# ---------- Silêncio ----------


def em_silencio(config: ConfigAvisos, agora: datetime, fuso: tzinfo | None = None) -> bool:
    """Se `agora` cai no horário de silêncio (que pode passar da meia-noite)."""
    if not config.silencio:
        return False
    local = agora.astimezone(fuso).time() if fuso or agora.tzinfo else agora.time()
    inicio = time.fromisoformat(config.silencio_de)
    fim = time.fromisoformat(config.silencio_ate)
    if inicio == fim:
        return False
    if inicio < fim:
        return inicio <= local < fim
    return local >= inicio or local < fim


# ---------- Coleta ----------


def _sem_v(versao: str) -> str:
    return _VERSAO.sub("", versao.strip())


def _versao_do_texto(texto: str) -> str | None:
    # "Tag v1.4.0 criada" / "Versão 1.4.0 publicada no CHANGELOG"
    partes = texto.split()
    return _sem_v(partes[1]) if len(partes) > 1 else None


def _aviso_do_evento(  # pylint: disable=too-many-return-statements
    evento: Evento, card: Card | None, projeto: Projeto | None
) -> Aviso | None:
    nome = projeto.nome if projeto else None
    if evento.tipo == "skyle_done" and card is not None:
        bug = card.tipo == TipoCard.BUG
        return Aviso(
            categoria="bug" if bug else "testes",
            chave=f"testes:{card.id}",
            projeto_id=card.projeto_id,
            projeto=nome,
            numero=card.numero,
            titulo=card.titulo,
            agente=str(evento.ator),
            motivo="corrigido" if bug else None,
        )
    if evento.tipo == "card_criado" and card is not None and card.tipo == TipoCard.BUG:
        if str(evento.ator) == "voce":
            return None
        return Aviso(
            categoria="bug",
            chave=f"bug:{card.id}",
            projeto_id=card.projeto_id,
            projeto=nome,
            numero=card.numero,
            titulo=card.titulo,
            agente=str(evento.ator),
            motivo="aberto",
        )
    if evento.tipo in ("tag_criada", "versao_publicada") and projeto is not None:
        versao = _versao_do_texto(evento.texto)
        if not versao:
            return None
        return Aviso(
            categoria="versao",
            chave=f"versao:{projeto.id}:{versao}",
            projeto_id=projeto.id,
            projeto=nome,
            versao=versao,
        )
    if evento.tipo == "selo_alterado" and projeto is not None and " para vermelho" in evento.texto:
        return Aviso(
            categoria="alertas",
            chave=f"changelog:{projeto.id}:{evento.id}",
            projeto_id=projeto.id,
            projeto=nome,
            motivo="changelog",
        )
    return None


def _eventos_novos(sessao: Session, estado: EstadoAvisos) -> list[Aviso]:
    if estado.cursor is None:
        # Primeira passada: começa do fim, sem avisar do histórico.
        estado.cursor = sessao.exec(select(func.max(Evento.id))).one() or 0
        return []
    eventos = sessao.exec(
        select(Evento).where(col(Evento.id) > estado.cursor).order_by(col(Evento.id))
    ).all()
    avisos: list[Aviso] = []
    for evento in eventos:
        estado.cursor = max(estado.cursor or 0, evento.id or 0)
        card = sessao.get(Card, evento.card_id) if evento.card_id else None
        projeto_id = evento.projeto_id or (card.projeto_id if card else None)
        projeto = sessao.get(Projeto, projeto_id) if projeto_id else None
        aviso = _aviso_do_evento(evento, card, projeto)
        if aviso is not None:
            avisos.append(aviso)
    return avisos


def _backup_falhou(sessao: Session, estado: EstadoAvisos, primeira: bool) -> list[Aviso]:
    tentativa = backup.ultimo(sessao)
    if tentativa is None or tentativa.em == estado.backup_em:
        return []
    estado.backup_em = tentativa.em
    if tentativa.ok or primeira:
        return []
    return [Aviso(categoria="alertas", chave=f"backup:{tentativa.em}", motivo="backup")]


def _insights_de_alerta(sessao: Session, estado: EstadoAvisos, primeira: bool) -> list[Aviso]:
    ativos = sessao.exec(
        select(Insight).where(col(Insight.ativo), col(Insight.severidade) == "alerta")
    ).all()
    vistos = set(estado.insights)
    estado.insights = sorted({insight.id for insight in ativos if insight.id is not None})
    if primeira:
        return []
    avisos = []
    for insight in ativos:
        if insight.id in vistos:
            continue
        projeto = sessao.get(Projeto, insight.projeto_id) if insight.projeto_id else None
        avisos.append(
            Aviso(
                categoria="alertas",
                chave=f"insight:{insight.id}",
                projeto_id=insight.projeto_id,
                projeto=projeto.nome if projeto else None,
                titulo=insight.titulo,
                motivo="insight",
            )
        )
    return avisos


def _semana_iso(local: datetime) -> str:
    ano, semana, _ = local.isocalendar()
    return f"{ano}-W{semana:02d}"


def _resumo_da_semana(
    sessao: Session, estado: EstadoAvisos, agora: datetime, fuso: tzinfo | None
) -> list[Aviso]:
    local = agora.astimezone(fuso)
    if local.weekday() != 0 or local.time() < HORA_RESUMO:
        return []
    semana = _semana_iso(local)
    if estado.semana == semana:
        return []
    estado.semana = semana
    inicio_local = (local - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
    fim_local = local.replace(hour=0, minute=0, second=0, microsecond=0)
    concluidos = sessao.exec(
        select(func.count())
        .select_from(Card)
        .where(
            col(Card.coluna) == Coluna.DONE,
            col(Card.concluido_em) >= inicio_local,
            col(Card.concluido_em) < fim_local,
        )
    ).one()
    return [
        Aviso(
            categoria="semana",
            chave=f"semana:{semana}",
            concluidos=int(concluidos or 0),
            em_testes=cards_em_testes(sessao),
        )
    ]


# ---------- Filtros e agrupamento ----------


def _permitido(
    aviso: Aviso, config: ConfigAvisos, workspace_de: Callable[[int], int | None]
) -> bool:
    if not config.ligado:
        return False
    if aviso.categoria == "bug" and aviso.motivo == "corrigido":
        # Bug corrigido também é card em testes: vale qualquer uma das duas chaves.
        if not (config.bug or config.testes):
            return False
    elif not getattr(config, aviso.categoria):
        return False
    if config.workspaces is not None and aviso.projeto_id is not None:
        return workspace_de(aviso.projeto_id) in config.workspaces
    return True


def _novo(aviso: Aviso, estado: EstadoAvisos, agora: datetime) -> bool:
    anterior = estado.lembrados.get(aviso.chave)
    if anterior is not None and agora - datetime.fromisoformat(anterior) < JANELA_REPETICAO:
        return False
    estado.lembrados[aviso.chave] = agora.isoformat()
    return True


def _podar(estado: EstadoAvisos, agora: datetime) -> None:
    limite = agora - JANELA_REPETICAO
    vivos = {
        chave: em for chave, em in estado.lembrados.items() if datetime.fromisoformat(em) >= limite
    }
    if len(vivos) > _MAXIMO_LEMBRADOS:
        vivos = dict(sorted(vivos.items(), key=lambda item: item[1])[-_MAXIMO_LEMBRADOS:])
    estado.lembrados = vivos


def agrupar(avisos: Iterable[Aviso]) -> list[Aviso]:
    """Junta avisos da mesma categoria (e do mesmo motivo) num só, na ordem de chegada."""
    grupos: dict[tuple[str, str | None], list[Aviso]] = {}
    for aviso in avisos:
        grupos.setdefault((aviso.categoria, aviso.motivo), []).append(aviso)
    juntos = []
    for (categoria, motivo), lista in grupos.items():
        if len(lista) == 1:
            juntos.append(lista[0])
            continue
        projetos = list(dict.fromkeys(a.projeto for a in lista if a.projeto))
        agentes = {a.agente for a in lista if a.agente}
        juntos.append(
            Aviso(
                categoria=categoria,
                chave="+".join(a.chave for a in lista),
                projeto=projetos[0] if len(projetos) == 1 else None,
                agente=agentes.pop() if len(agentes) == 1 else None,
                motivo=motivo,
                quantidade=len(lista),
                projetos=projetos,
            )
        )
    return juntos


# ---------- Passada ----------


def ciclo(
    sessao: Session,
    agora: datetime,
    *,
    em_foco: bool = False,
    fuso: tzinfo | None = None,
) -> Ciclo:
    """Uma passada: coleta o que é novo, filtra, segura no silêncio e agrupa.

    Com a janela do Skyle em foco (e a preferência ligada) os avisos são descartados:
    você já está olhando. No horário de silêncio eles ficam guardados e saem juntos
    quando o silêncio acaba. A contagem da bandeja sai sempre, com ou sem avisos.
    """
    config = ler_config(sessao)
    estado = ler_estado(sessao)
    primeira = estado.cursor is None
    candidatos = _eventos_novos(sessao, estado)
    candidatos += _backup_falhou(sessao, estado, primeira)
    candidatos += _insights_de_alerta(sessao, estado, primeira)
    if config.ligado and config.semana:
        candidatos += _resumo_da_semana(sessao, estado, agora, fuso)

    workspaces: dict[int, int | None] = {}

    def workspace_de(projeto_id: int) -> int | None:
        if projeto_id not in workspaces:
            projeto = sessao.get(Projeto, projeto_id)
            workspaces[projeto_id] = projeto.workspace_id if projeto else None
        return workspaces[projeto_id]

    _podar(estado, agora)
    novos = [
        aviso
        for aviso in candidatos
        if _permitido(aviso, config, workspace_de) and _novo(aviso, estado, agora)
    ]

    mostrar: list[Aviso] = []
    if config.ligado and em_silencio(config, agora, fuso):
        estado.retidos = (estado.retidos + [asdict(a) for a in novos])[-_MAXIMO_RETIDOS:]
    elif config.ligado and config.foco and em_foco:
        estado.retidos = []
    else:
        guardados = [Aviso(**dados) for dados in estado.retidos] if config.ligado else []
        estado.retidos = []
        mostrar = agrupar(guardados + novos)

    gravar_estado(sessao, estado)
    sessao.commit()
    return Ciclo(mostrar=mostrar, retidos=len(estado.retidos), em_testes=cards_em_testes(sessao))


def aviso_de_teste(sessao: Session) -> Aviso:
    """Aviso de "Enviar um aviso de teste": o card em testes mais antigo, se houver."""
    card = sessao.exec(
        select(Card)
        .where(col(Card.coluna) == Coluna.TESTING)
        .order_by(col(Card.em_testes_em))
        .limit(1)
    ).first()
    if card is None:
        return Aviso(categoria="teste", chave="teste")
    projeto = sessao.get(Projeto, card.projeto_id)
    return Aviso(
        categoria="testes",
        chave="teste",
        projeto_id=card.projeto_id,
        projeto=projeto.nome if projeto else None,
        numero=card.numero,
        titulo=card.titulo,
        agente=str(card.agente_atual) if card.agente_atual else None,
    )
