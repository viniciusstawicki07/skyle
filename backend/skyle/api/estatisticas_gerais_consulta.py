# SPDX-License-Identifier: AGPL-3.0-or-later
"""Consultas, agregações e destinos compartilhados das estatísticas gerais."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Hashable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from statistics import median

from sqlalchemy import DateTime, Integer, and_, case, cast, column, func, literal, values
from sqlmodel import Session, col, select

from skyle.api.dependencias import invalido
from skyle.api.estatisticas import Periodo, TempoPartes, Tokens, _utc, ler_periodo, periodo_todo
from skyle.api.esquemas_estatisticas_gerais import (
    IndicadoresPeriodo,
    MedianasEficiencia,
)
from skyle.api.estatisticas_gerais_links import _links
from skyle.custos import Resumo, TabelaPrecos, resumir_linhas
from skyle.models import (
    Card,
    Coluna,
    CommitCard,
    Evento,
    Projeto,
    TipoCard,
    UsoDiarioMensagem,
    UsoDiarioTempo,
    UsoMensagem,
    UsoSessao,
    UsoTempo,
)
from skyle.tempo import Partes

MINIMO_AMOSTRA = 5
_VERSAO = re.compile(r"(?<![\w.])v?(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)(?![\w.])", re.I)


@dataclass
class _DadosPeriodo:  # pylint: disable=too-many-instance-attributes
    """Agregados de um intervalo; as chaves começam pelo projeto ou por None."""

    tokens_projeto: dict[int | None, Resumo] = field(default_factory=dict)
    tokens_agente: dict[tuple[int | None, str], Resumo] = field(default_factory=dict)
    tokens_card_agente: dict[tuple[int | None, int | None, str], Resumo] = field(
        default_factory=dict
    )
    tokens_card_modelo: dict[tuple[int | None, int, str, str | None], Resumo] = field(
        default_factory=dict
    )
    tokens_card_semana: dict[tuple[int | None, int, str, int], Resumo] = field(
        default_factory=dict
    )
    tokens_modelo: dict[tuple[int | None, str, str | None], Resumo] = field(
        default_factory=dict
    )
    tokens_semana: dict[tuple[int | None, int, str], Resumo] = field(default_factory=dict)
    tempo_projeto: dict[int | None, Partes] = field(default_factory=dict)
    tempo_agente: dict[tuple[int | None, str], Partes] = field(default_factory=dict)
    tempo_card_agente: dict[tuple[int | None, int | None, str], Partes] = field(
        default_factory=dict
    )
    tempo_card_esforco: dict[
        tuple[int | None, int | None, str, str | None, str | None], Partes
    ] = field(default_factory=dict)
    tempo_card_semana: dict[tuple[int | None, int, int | None, str], Partes] = field(
        default_factory=dict
    )
    tempo_modelo_esforco: dict[tuple[int | None, str, str | None, str | None], Partes] = field(
        default_factory=dict
    )
    tempo_semana: dict[tuple[int | None, int], Partes] = field(default_factory=dict)
    sessoes: list[dict] = field(default_factory=list)
    completados: dict[int | None, dict[int, datetime]] = field(default_factory=dict)
    versoes: dict[int | None, set[str]] = field(default_factory=dict)
    commits: dict[int | None, set[tuple[int | None, str]]] = field(default_factory=dict)
    cards_commit: dict[int | None, set[int]] = field(default_factory=dict)


def _periodo_anterior(periodo: Periodo) -> Periodo:
    duracao = periodo.ate - periodo.desde
    return Periodo(desde=periodo.desde - duracao, ate=periodo.desde, dias=periodo.dias)


def _meia_noite(dia: date) -> datetime:
    return datetime.combine(dia, time.min, tzinfo=UTC)


def _dias_bordas(periodo: Periodo, semanas: bool) -> set[date]:
    dias = {periodo.desde.date(), periodo.ate.date()}
    if semanas:
        limite = periodo.desde + timedelta(days=7)
        while limite < periodo.ate:
            dias.add(limite.date())
            limite += timedelta(days=7)
    return dias


def _janelas_bordas(
    periodo: Periodo, dias: set[date], semanas: bool
) -> list[tuple[datetime, datetime, int]]:
    limites = [periodo.desde]
    if semanas:
        limite = periodo.desde + timedelta(days=7)
        while limite < periodo.ate:
            limites.append(limite)
            limite += timedelta(days=7)
    limites.append(periodo.ate)
    janelas = []
    for indice, (inicio, fim) in enumerate(zip(limites, limites[1:])):
        for dia in dias:
            comeco_dia = _meia_noite(dia)
            inicio_janela = max(inicio, comeco_dia)
            fim_janela = min(fim, comeco_dia + timedelta(days=1))
            if inicio_janela < fim_janela:
                janelas.append((inicio_janela, fim_janela, indice if semanas else -1))
    return janelas


def _filtrar_janelas_vazias(
    janelas: list[tuple[datetime, datetime, int]], primeiro_dado: datetime | None
) -> list[tuple[datetime, datetime, int]]:
    """Descarta apenas janelas que terminam antes do primeiro dado da fonte."""
    if primeiro_dado is None:
        return []
    return [janela for janela in janelas if janela[1] > primeiro_dado]


def _validar_periodo(
    desde: datetime | None,
    ate: datetime | None,
    dias: int | None,
    todo: bool = False,
    sessao: Session | None = None,
) -> Periodo:
    if todo and sessao is not None:
        return periodo_todo(sessao)
    if desde is None and ate is None and dias not in (None, 7, 14, 30):
        raise invalido("dias deve ser 7, 14 ou 30")
    return ler_periodo(desde, ate, dias)


def agente_sem_indice(coluna):
    """`agente || ''`: mesmo valor, mas sem o índice (agente, início), que lia todo o
    histórico quando só há `inicio_em < fim` do outro lado (#166)."""
    return coluna.op("||")("")


def filtro_agentes(coluna, ids: list[int], incluir_sem_projeto: bool = False):
    """Claude e Codex; com filtro de projeto, pelo índice (projeto, data) da 0023 (#166)."""
    if ids and not incluir_sem_projeto:
        return agente_sem_indice(coluna).in_(("claude", "codex"))
    return coluna.in_(("claude", "codex"))


def _cond_projetos(coluna, ids: list[int], incluir_sem_projeto: bool = False) -> list:
    if ids:
        if incluir_sem_projeto:
            # O escopo global já contém todos os projetos; nenhum filtro evita um OR lento.
            return []
        condicao = col(coluna).in_(ids)
        return [condicao]
    return [col(coluna).is_(None)] if incluir_sem_projeto else [literal(False)]


def _tabela_janelas(
    janelas: list[tuple[datetime, datetime, int]], nome: str
):
    """Representa janelas como linhas parametrizadas de uma CTE VALUES."""
    return (
        values(
            column("semana", Integer),
            column("inicio", DateTime),
            column("fim", DateTime),
        )
        .data([(semana, inicio, fim) for inicio, fim, semana in janelas])
        .cte(nome)
    )


def _somar_resumos(resumos) -> Resumo:
    resultado = Resumo()
    for resumo in resumos:
        resultado.somar(resumo)
    return resultado


def _somar_partes(partes) -> Partes:
    resultado = Partes()
    for parte in partes:
        resultado.juntar(parte)
    return resultado


def _acumular_resumo(agregados: dict, chave: Hashable, resumo: Resumo) -> None:
    """Cria o acumulador só no primeiro valor e soma sem compartilhar mutáveis."""
    acumulado = agregados.get(chave)
    if acumulado is None:
        acumulado = Resumo()
        agregados[chave] = acumulado
    acumulado.somar(resumo)


def _juntar_resumos(dados: _DadosPeriodo, chave: tuple, resumo: Resumo) -> None:
    projeto_id, agente, card_id, modelo, bucket = chave
    _acumular_resumo(dados.tokens_projeto, projeto_id, resumo)
    _acumular_resumo(dados.tokens_agente, (projeto_id, agente), resumo)
    _acumular_resumo(dados.tokens_card_agente, (projeto_id, card_id, agente), resumo)
    if card_id is not None:
        _acumular_resumo(
            dados.tokens_card_modelo, (projeto_id, card_id, agente, modelo), resumo
        )
        if bucket is not None and bucket >= 0:
            _acumular_resumo(
                dados.tokens_card_semana, (projeto_id, bucket, agente, card_id), resumo
            )
    _acumular_resumo(dados.tokens_modelo, (projeto_id, agente, modelo), resumo)
    if bucket is not None and bucket >= 0:
        _acumular_resumo(dados.tokens_semana, (projeto_id, bucket, agente), resumo)


@dataclass(frozen=True)
class _EscopoConsulta:
    """Janelas e ids compartilhados pelas consultas de um pedido."""

    periodo: Periodo
    anterior: Periodo
    ids: list[int]
    incluir_sem_projeto: bool


def _partes_de_linha(linha) -> Partes:
    partes = Partes()
    partes.somar(linha.parte, linha.motivo or None, float(linha.segundos or 0))
    return partes


def _somar_partes_diarias(
    sessao: Session,
    dados: _DadosPeriodo,
    passado: _DadosPeriodo,
    escopo: _EscopoConsulta,
) -> tuple[set[date], set[date]]:
    dias_atual = _dias_bordas(escopo.periodo, semanas=True)
    dias_anterior = _dias_bordas(escopo.anterior, semanas=False)
    dias_crus = dias_atual | dias_anterior
    semana = case(
        (UsoDiarioTempo.dia < escopo.periodo.desde.date(), -1),
        else_=cast(
            (
                func.julianday(UsoDiarioTempo.dia)
                - func.julianday(escopo.periodo.desde.date())
            )
            / 7,
            Integer,
        ),
    ).label("semana")
    dimensoes = (
        UsoDiarioTempo.projeto_id,
        UsoDiarioTempo.card_id,
        UsoDiarioTempo.agente,
        UsoDiarioTempo.modelo,
        UsoDiarioTempo.esforco,
        UsoDiarioTempo.parte,
        UsoDiarioTempo.motivo,
    )
    consulta = select(
        semana,
        *dimensoes,
        func.sum(UsoDiarioTempo.segundos).label("segundos"),
    ).where(
        UsoDiarioTempo.dia >= escopo.anterior.desde.date(),
        UsoDiarioTempo.dia <= escopo.periodo.ate.date(),
        col(UsoDiarioTempo.dia).not_in(dias_crus),
        *_cond_projetos(
            UsoDiarioTempo.projeto_id, escopo.ids, escopo.incluir_sem_projeto
        ),
    ).group_by(semana, *dimensoes)
    for linha in sessao.exec(consulta):
        projeto_id, card_id = linha.projeto_id or None, linha.card_id or None
        partes = _partes_de_linha(linha)
        if linha.semana < 0:
            _acumular_partes(passado.tempo_projeto, projeto_id, partes)
            continue
        chave = (projeto_id, card_id, linha.agente, linha.modelo or None, linha.esforco or None)
        _juntar_partes(dados, chave, partes)
        _acumular_partes(dados.tempo_semana, (projeto_id, linha.semana), partes)
    return dias_atual, dias_anterior


def maior_trecho(sessao: Session) -> timedelta:
    """Trecho mais longo gravado: limite de baixo dos recortes de período (#166)."""
    segundos = sessao.exec(select(func.max(UsoTempo.segundos))).one()  # pylint: disable=not-callable
    return timedelta(seconds=float(segundos or 0) + 1)


def _consulta_bordas_tempo(janelas: list[tuple[datetime, datetime, int]], folga: timedelta):
    janelas_sql = (
        values(
            column("semana", Integer),
            column("inicio", DateTime),
            column("fim", DateTime),
            column("desde", DateTime),
        )
        .data([(semana, inicio, fim, inicio - folga) for inicio, fim, semana in janelas])
        .cte("janelas_borda")
    )
    inicio_recortado = case(
        (UsoTempo.inicio_em > janelas_sql.c.inicio, UsoTempo.inicio_em),
        else_=janelas_sql.c.inicio,
    )
    fim_recortado = case(
        (UsoTempo.fim_em < janelas_sql.c.fim, UsoTempo.fim_em),
        else_=janelas_sql.c.fim,
    )
    segundos = func.sum(
        (func.julianday(fim_recortado) - func.julianday(inicio_recortado)) * 86_400
    ).label("segundos")
    return (
        select(
            janelas_sql.c.semana.label("semana"),
            UsoTempo.projeto_id.label("projeto_id"),
            UsoTempo.card_id.label("card_id"),
            UsoTempo.agente.label("agente"),
            UsoTempo.modelo.label("modelo"),
            UsoTempo.esforco.label("esforco"),
            UsoTempo.parte.label("parte"),
            UsoTempo.motivo.label("motivo"),
            segundos,
        )
        .select_from(janelas_sql)
        .join(
            UsoTempo,
            and_(
                UsoTempo.inicio_em >= janelas_sql.c.desde,
                UsoTempo.inicio_em < janelas_sql.c.fim,
                UsoTempo.fim_em > janelas_sql.c.inicio,
            ),
        )
    )


def _somar_partes_bordas(
    sessao: Session,
    *,
    dados: _DadosPeriodo,
    passado: _DadosPeriodo,
    escopo: _EscopoConsulta,
    dias_atual: set[date],
    dias_anterior: set[date],
) -> None:
    janelas = [
        *_janelas_bordas(escopo.anterior, dias_anterior, semanas=False),
        *_janelas_bordas(escopo.periodo, dias_atual, semanas=True),
    ]
    if len(janelas) > 16:
        primeiro_dado = sessao.exec(
            select(UsoTempo.inicio_em)
            .order_by(UsoTempo.inicio_em)
            .limit(1)
        ).first()
        janelas = _filtrar_janelas_vazias(janelas, primeiro_dado)
    if not janelas:
        return
    consulta = _consulta_bordas_tempo(janelas, maior_trecho(sessao)).where(
        *_cond_projetos(
            UsoTempo.projeto_id, escopo.ids, escopo.incluir_sem_projeto
        )
    )
    colunas = consulta.selected_columns
    consulta = consulta.group_by(
        colunas.semana,
        colunas.projeto_id,
        colunas.card_id,
        colunas.agente,
        colunas.modelo,
        colunas.esforco,
        colunas.parte,
        colunas.motivo,
    )
    for linha in sessao.exec(consulta):
        partes = _partes_de_linha(linha)
        if linha.semana < 0:
            passado.tempo_projeto.setdefault(linha.projeto_id, Partes()).juntar(partes)
            continue
        chave = (
            linha.projeto_id,
            linha.card_id,
            linha.agente,
            linha.modelo or None,
            linha.esforco or None,
        )
        _juntar_partes(dados, chave, partes)
        dados.tempo_semana.setdefault(
            (linha.projeto_id, linha.semana), Partes()
        ).juntar(partes)


def _partes_atual(
    sessao: Session,
    dados: _DadosPeriodo,
    passado: _DadosPeriodo,
    escopo: _EscopoConsulta,
) -> None:
    """Usa diárias nos dias completos e dados originais nas bordas de janela/semana."""
    dias_atual, dias_anterior = _somar_partes_diarias(
        sessao, dados, passado, escopo
    )
    _somar_partes_bordas(
        sessao,
        dados=dados,
        passado=passado,
        escopo=escopo,
        dias_atual=dias_atual,
        dias_anterior=dias_anterior,
    )


def _juntar_partes(dados: _DadosPeriodo, chave: tuple, partes: Partes) -> None:
    projeto_id, card_id, agente, modelo, esforco = chave
    _acumular_partes(dados.tempo_projeto, projeto_id, partes)
    _acumular_partes(dados.tempo_agente, (projeto_id, agente), partes)
    _acumular_partes(dados.tempo_card_agente, (projeto_id, card_id, agente), partes)
    if card_id is not None:
        _acumular_partes(
            dados.tempo_card_esforco,
            (projeto_id, card_id, agente, modelo, esforco),
            partes,
        )
    _acumular_partes(
        dados.tempo_modelo_esforco, (projeto_id, agente, modelo, esforco), partes
    )


def _acumular_partes(agregados: dict, chave: Hashable, partes: Partes) -> None:
    """Cria o acumulador só no primeiro valor, sem compartilhar partes mutáveis."""
    acumulado = agregados.get(chave)
    if acumulado is None:
        acumulado = Partes()
        agregados[chave] = acumulado
    acumulado.juntar(partes)


def _ler_sessoes(
    sessao: Session,
    dados: _DadosPeriodo,
    periodo: Periodo,
    ids: list[int],
    incluir_sem_projeto: bool,
) -> None:
    """Lê apenas resumos numéricos das sessões, nunca as transcrições."""
    condicoes = [
        *_cond_projetos(UsoSessao.projeto_id, ids, incluir_sem_projeto),
        UsoSessao.inicio_em < periodo.ate,
        UsoSessao.fim_em >= periodo.desde,
    ]
    linhas = sessao.exec(
        select(
            UsoSessao.sessao_hash,
            UsoSessao.projeto_id,
            UsoSessao.agente,
            UsoSessao.card_id,
            UsoSessao.modelo,
            UsoSessao.inicio_em,
            UsoSessao.fim_em,
            UsoSessao.chamadas,
            UsoSessao.contexto_medio,
        ).where(*condicoes)
    )
    dados.sessoes = [
        {
            "hash": sessao_hash,
            "projeto_id": projeto_id,
            "agente": agente,
            "card_id": card_id,
            "modelo": modelo,
            "inicio": inicio,
            "fim": fim,
            "chamadas": chamadas or 0,
            "contexto": contexto or 0,
        }
        for (
            sessao_hash,
            projeto_id,
            agente,
            card_id,
            modelo,
            inicio,
            fim,
            chamadas,
            contexto,
        ) in linhas
    ]


def _resumo_diario(linha, tabela: TabelaPrecos) -> Resumo:
    tokens = {
        tipo: int(getattr(linha, tipo) or 0)
        for tipo in ("entrada", "saida", "cache_lido", "cache_criado", "raciocinio")
    }
    resumo = Resumo(
        mensagens=int(linha.mensagens),
        chamadas_sem_tokens=int(linha.mensagens) - int(linha.com_tokens),
        **tokens,
    )
    if linha.com_tokens:
        custo = tabela.custo(linha.modelo or None, int(linha.faixa), tokens)
        if custo is None:
            resumo.tokens_sem_preco = resumo.tokens_cobrados
            resumo.modelos_sem_preco.add(linha.modelo or "(sem modelo)")
        else:
            resumo.custo = custo
    return resumo


def _somar_tokens_diarios(
    sessao: Session,
    *,
    escopo: _EscopoConsulta,
    tabela: TabelaPrecos,
    bordas: set[date],
    dados: _DadosPeriodo,
    passado: _DadosPeriodo,
) -> None:
    dias_completos = sessao.exec(
        select(
            UsoDiarioMensagem.dia,
            UsoDiarioMensagem.projeto_id,
            UsoDiarioMensagem.agente,
            UsoDiarioMensagem.card_id,
            UsoDiarioMensagem.modelo,
            UsoDiarioMensagem.faixa,
            UsoDiarioMensagem.mensagens,
            UsoDiarioMensagem.com_tokens,
            UsoDiarioMensagem.entrada,
            UsoDiarioMensagem.saida,
            UsoDiarioMensagem.raciocinio,
            UsoDiarioMensagem.cache_lido,
            UsoDiarioMensagem.cache_criado,
        ).where(
            UsoDiarioMensagem.dia >= escopo.anterior.desde.date(),
            UsoDiarioMensagem.dia <= escopo.periodo.ate.date(),
            col(UsoDiarioMensagem.dia).not_in(bordas),
            *_cond_projetos(UsoDiarioMensagem.projeto_id, escopo.ids, escopo.incluir_sem_projeto),
        )
    )
    for linha in dias_completos:
        instante = _meia_noite(linha.dia)
        passado_ou_atual = passado if instante < escopo.periodo.desde else dados
        semana = (
            -1
            if passado_ou_atual is passado
            else int((instante - escopo.periodo.desde).total_seconds() // (7 * 86_400))
        )
        chave = (
            linha.projeto_id or None,
            linha.agente,
            linha.card_id or None,
            linha.modelo or None,
            semana,
        )
        _juntar_resumos(passado_ou_atual, chave, _resumo_diario(linha, tabela))

def _consulta_bordas_tokens(
    janelas: list[tuple[datetime, datetime, int]], tabela: TabelaPrecos
):
    """Agrupa mensagens nas janelas parciais sem varrer um OR de dias."""
    janelas_sql = _tabela_janelas(janelas, "janelas_token_borda")
    faixa = tabela.expressao_faixa().label("faixa")
    consulta = (
        select(
            UsoMensagem.projeto_id,
            UsoMensagem.agente,
            UsoMensagem.card_id,
            UsoMensagem.modelo,
            janelas_sql.c.semana,
            faixa,
            func.count().label("mensagens"),
            func.count(UsoMensagem.entrada).label("com_tokens"),
            *(
                func.coalesce(func.sum(getattr(UsoMensagem, tipo)), 0).label(tipo)
                for tipo in ("entrada", "saida", "cache_lido", "cache_criado", "raciocinio")
            ),
        )
        .select_from(janelas_sql)
        .join(
            UsoMensagem,
            and_(
                UsoMensagem.em >= janelas_sql.c.inicio,
                UsoMensagem.em < janelas_sql.c.fim,
            ),
        )
        .where(UsoMensagem.agente.in_(("claude", "codex")))
        .group_by(
            UsoMensagem.projeto_id,
            UsoMensagem.agente,
            UsoMensagem.card_id,
            UsoMensagem.modelo,
            janelas_sql.c.semana,
            faixa,
        )
    )
    return consulta


def _janelas_tokens(escopo: _EscopoConsulta) -> list[tuple[datetime, datetime, int]]:
    dias_anterior = _dias_bordas(escopo.anterior, semanas=False)
    dias_atual = _dias_bordas(escopo.periodo, semanas=True)
    return [
        *_janelas_bordas(escopo.anterior, dias_anterior, semanas=False),
        *_janelas_bordas(escopo.periodo, dias_atual, semanas=True),
    ]


def _primeira_mensagem(sessao: Session) -> datetime | None:
    """Obtém o primeiro horário indexado das fontes de tokens consultadas."""
    instantes = []
    for agente in ("claude", "codex"):
        instante = sessao.exec(
            select(UsoMensagem.em)
            .where(UsoMensagem.agente == agente)
            .order_by(UsoMensagem.em)
            .limit(1)
        ).first()
        if instante is not None:
            instantes.append(instante)
    return min(instantes, default=None)


def _somar_tokens_crus(
    sessao: Session,
    *,
    escopo: _EscopoConsulta,
    tabela: TabelaPrecos,
    dados: _DadosPeriodo,
    passado: _DadosPeriodo,
) -> None:
    janelas = _janelas_tokens(escopo)
    if len(janelas) > 16:
        primeiro_dado = _primeira_mensagem(sessao)
        janelas = _filtrar_janelas_vazias(janelas, primeiro_dado)
    if not janelas:
        return
    consulta = _consulta_bordas_tokens(janelas, tabela).where(
        *_cond_projetos(
            UsoMensagem.projeto_id, escopo.ids, escopo.incluir_sem_projeto
        )
    )
    linhas = sessao.exec(consulta).all()
    resumos = resumir_linhas(linhas, 5, tabela)
    for chave, resumo in resumos.items():
        destino = passado if chave[-1] < 0 else dados
        chave = (*chave[:3], chave[3] or None, chave[4])
        _juntar_resumos(destino, chave, resumo)


def _resumos_uso(
    sessao: Session,
    escopo: _EscopoConsulta,
    tabela: TabelaPrecos,
) -> tuple[_DadosPeriodo, _DadosPeriodo]:
    """Lê dias completos do rollup e recorta dias de borda do histórico bruto."""
    dados, passado = _DadosPeriodo(), _DadosPeriodo()
    bordas = _dias_bordas(escopo.periodo, semanas=True) | _dias_bordas(
        escopo.anterior, semanas=False
    )
    _somar_tokens_diarios(
        sessao, escopo=escopo, tabela=tabela, bordas=bordas, dados=dados, passado=passado
    )
    _somar_tokens_crus(
        sessao, escopo=escopo, tabela=tabela, dados=dados, passado=passado
    )
    return dados, passado


def _eventos_observados(
    sessao: Session,
    periodo: Periodo,
    anterior: Periodo,
    ids: list[int],
) -> tuple[_DadosPeriodo, _DadosPeriodo]:
    """Resume conclusões e versões vistas nos eventos existentes."""
    passado, atual = _DadosPeriodo(), _DadosPeriodo()
    if not ids:
        return passado, atual
    linhas = sessao.exec(
        select(Evento.projeto_id, Evento.card_id, Evento.tipo, Evento.texto, Evento.em).where(
            col(Evento.projeto_id).in_(ids),
            Evento.em >= anterior.desde,
            Evento.em < periodo.ate,
            col(Evento.tipo).in_(("card_movido", "versao_publicada", "tag_criada")),
        )
    )
    for projeto_id, card_id, tipo, texto, em in linhas:
        destino = passado if em < periodo.desde else atual
        if (
            tipo == "card_movido"
            and card_id is not None
            and (texto or "").endswith("movido para Concluído")
        ):
            destino.completados.setdefault(projeto_id, {})[card_id] = max(
                em, destino.completados.get(projeto_id, {}).get(card_id, em)
            )
        elif tipo in ("versao_publicada", "tag_criada"):
            versao = _VERSAO.search(texto or "")
            if versao:
                destino.versoes.setdefault(projeto_id, set()).add(versao.group(1).lstrip("vV"))
    return passado, atual


def _conclusoes_estado_atual(
    destino: _DadosPeriodo, intervalo: Periodo, cards: dict[int, Card]
) -> None:
    for card in cards.values():
        if (
            card.coluna == Coluna.DONE
            and card.concluido_em is not None
            and intervalo.desde <= _utc(card.concluido_em) < intervalo.ate
        ):
            destino.completados.setdefault(card.projeto_id, {}).setdefault(
                card.id, card.concluido_em
            )


def _eventos_periodos(
    sessao: Session,
    periodo: Periodo,
    anterior: Periodo,
    ids: list[int],
    cards: dict[int, Card],
) -> tuple[_DadosPeriodo, _DadosPeriodo]:
    """Reúsa eventos existentes e completa o estado atual dos cards concluídos."""
    passado, atual = _eventos_observados(sessao, periodo, anterior, ids)
    _conclusoes_estado_atual(passado, anterior, cards)
    _conclusoes_estado_atual(atual, periodo, cards)
    return passado, atual


_CommitsPorProjeto = dict[int, set[tuple[int | None, str]]]
_CardsPorProjeto = dict[int, set[int]]


def _commits_periodos(
    sessao: Session, periodo: Periodo, anterior: Periodo, ids: list[int]
) -> tuple[_CommitsPorProjeto, _CommitsPorProjeto, _CardsPorProjeto]:
    passado: dict[int, set[tuple[int | None, str]]] = defaultdict(set)
    atual: dict[int, set[tuple[int | None, str]]] = defaultdict(set)
    cards: dict[int, set[int]] = defaultdict(set)
    if not ids:
        return passado, atual, cards
    linhas = sessao.exec(
        select(
            CommitCard.projeto_id,
            CommitCard.card_id,
            CommitCard.componente_id,
            CommitCard.hash,
            CommitCard.em,
        ).where(
            col(CommitCard.projeto_id).in_(ids),
            CommitCard.em >= anterior.desde,
            CommitCard.em < periodo.ate,
        )
    )
    for projeto_id, card_id, componente_id, hash_commit, em in linhas:
        destino = passado if em < periodo.desde else atual
        destino[projeto_id].add((componente_id, hash_commit))
        if em >= periodo.desde:
            cards[projeto_id].add(card_id)
    return passado, atual, cards


def _tokens_escopo(dados: _DadosPeriodo, ids: set[int], fora: bool = False) -> Tokens:
    chaves = [project_id for project_id in dados.tokens_projeto if project_id in ids]
    if fora and None in dados.tokens_projeto:
        chaves.append(None)
    return Tokens.de(_somar_resumos(dados.tokens_projeto[key] for key in chaves))


def _partes_escopo(dados: _DadosPeriodo, ids: set[int], fora: bool = False) -> Partes:
    chaves = [project_id for project_id in dados.tempo_projeto if project_id in ids]
    if fora and None in dados.tempo_projeto:
        chaves.append(None)
    return _somar_partes(dados.tempo_projeto[key] for key in chaves)


def _ids_cards(dados: _DadosPeriodo, ids: set[int], fora: bool = False) -> set[int]:
    resultado: set[int] = set()
    for (project_id, card_id, _agente), resumo in dados.tokens_card_agente.items():
        if card_id is not None and (project_id in ids or (fora and project_id is None)):
            if resumo.mensagens:
                resultado.add(card_id)
    for (project_id, card_id, _agente), partes in dados.tempo_card_agente.items():
        if card_id is not None and (project_id in ids or (fora and project_id is None)):
            if partes.ativo or partes.pausa:
                resultado.add(card_id)
    for project_id in ids | ({None} if fora else set()):
        resultado |= set(dados.completados.get(project_id, {}))
        resultado |= dados.cards_commit.get(project_id, set())
    return resultado


def _agregado(
    projetos: list[Projeto],
    dados: _DadosPeriodo,
    *,
    completados: _DadosPeriodo,
    commits: dict[int | None, set[tuple[int | None, str]]],
    cards: dict[int, Card],
    sessoes: list[dict],
    include_outside: bool = False,
    open_bug_count: int | None = None,
) -> IndicadoresPeriodo:
    scope_ids = {projeto.id for projeto in projetos}
    tokens = _tokens_escopo(dados, scope_ids, include_outside)
    tempo = _partes_escopo(dados, scope_ids, include_outside)
    if include_outside:
        scope_ids.add(None)
    bug_corrigidos, releases, commit_count, total_cards = _contar_entregas(
        completados, commits, cards, scope_ids
    )
    return IndicadoresPeriodo(
        tokens=tokens,
        tempo=TempoPartes.de(tempo),
        tempo_ativo_segundos=round(tempo.ativo, 1),
        cards_concluidos=total_cards,
        bugs_abertos_atual=open_bug_count,
        bugs_corrigidos=bug_corrigidos,
        versoes_fechadas=releases,
        commits_ligados=commit_count,
        links=_links(
            projetos,
            cards,
            sessoes,
            _ids_cards(dados, scope_ids, include_outside)
            | _cards_concluidos(completados, scope_ids),
            incluir_sem_projeto=include_outside,
        ),
    )


def _cards_concluidos(
    completados: _DadosPeriodo, scope_ids: set[int | None]
) -> set[int]:
    return {
        card_id
        for project_id in scope_ids
        for card_id in completados.completados.get(project_id, {})
    }


def _contar_entregas(
    completados: _DadosPeriodo,
    commits: _CommitsPorProjeto,
    cards: dict[int, Card],
    scope_ids: set[int | None],
) -> tuple[int, int, int, int]:
    completed_ids = _cards_concluidos(completados, scope_ids)
    bugs = sum(
        cards.get(card_id) is not None and cards[card_id].tipo == TipoCard.BUG
        for card_id in completed_ids
    )
    releases = sum(
        len(completados.versoes.get(project_id, set())) for project_id in scope_ids
    )
    total_commits = sum(len(commits.get(project_id, set())) for project_id in scope_ids)
    return bugs, releases, total_commits, len(completed_ids)


def _cards_eficiencia(
    card_ids: list[int],
    cards: dict[int, Card],
    tokens_por_card: dict[int, Resumo],
    tempo_por_card: dict[int, Partes],
) -> MedianasEficiencia:
    amostras_tokens = [
        tokens_por_card[card_id]
        for card_id in card_ids
        if card_id in tokens_por_card
        and tokens_por_card[card_id].mensagens
        > tokens_por_card[card_id].chamadas_sem_tokens
    ]
    amostras_tempo = [
        tempo_por_card[card_id].ativo
        for card_id in card_ids
        if card_id in tempo_por_card and tempo_por_card[card_id].ativo > 0
    ]
    n_bug = sum(
        cards.get(card_id) is not None and cards[card_id].tipo == TipoCard.BUG
        for card_id in card_ids
    )
    n_tokens, n_tempo = len(amostras_tokens), len(amostras_tempo)
    pode_tokens, pode_tempo = n_tokens >= MINIMO_AMOSTRA, n_tempo >= MINIMO_AMOSTRA
    por_bug = _tokens_medios_por_bug(card_ids, cards, tokens_por_card, n_bug)
    taxa_reabertura = _taxa_reabertura(card_ids, cards)
    return MedianasEficiencia(
        n_cards=len(card_ids),
        minimo_amostra=MINIMO_AMOSTRA,
        aviso_amostra=n_tokens < MINIMO_AMOSTRA or n_tempo < MINIMO_AMOSTRA,
        n_tokens=n_tokens,
        aviso_amostra_tokens=not pode_tokens,
        n_tempo=n_tempo,
        aviso_amostra_tempo=not pode_tempo,
        mediana_entrada=_mediana_tipo(amostras_tokens, "entrada", pode_tokens),
        mediana_saida=_mediana_tipo(amostras_tokens, "saida", pode_tokens),
        mediana_raciocinio=_mediana_tipo(amostras_tokens, "raciocinio", pode_tokens),
        mediana_cache_lido=_mediana_tipo(amostras_tokens, "cache_lido", pode_tokens),
        mediana_cache_criado=_mediana_tipo(amostras_tokens, "cache_criado", pode_tokens),
        mediana_tempo_ativo_segundos=float(median(amostras_tempo)) if pode_tempo else None,
        mediana_custo=_mediana_custo(amostras_tokens),
        n_bugs_corrigidos=n_bug,
        tokens_por_bug_corrigido=por_bug,
        taxa_reabertura=taxa_reabertura,
    )


def _mediana_custo(amostras: list[Resumo]) -> float | None:
    precificadas = [item.custo for item in amostras
                   if item.custo is not None and not item.tokens_sem_preco]
    return float(median(precificadas)) if len(precificadas) >= MINIMO_AMOSTRA else None


def _mediana_tipo(
    amostras: list[Resumo], tipo: str, disponivel: bool
) -> float | None:
    return (
        float(median(getattr(amostra, tipo) for amostra in amostras))
        if disponivel
        else None
    )


def _tokens_medios_por_bug(
    card_ids: list[int],
    cards: dict[int, Card],
    tokens_por_card: dict[int, Resumo],
    n_bugs: int,
) -> dict[str, float] | None:
    if not n_bugs:
        return None
    tokens_bug = [
        tokens_por_card[card_id]
        for card_id in card_ids
        if cards.get(card_id) is not None
        and cards[card_id].tipo == TipoCard.BUG
        and card_id in tokens_por_card
    ]
    soma_bug = _somar_resumos(tokens_bug)
    return {
        tipo: getattr(soma_bug, tipo) / n_bugs
        for tipo in ("entrada", "saida", "raciocinio", "cache_lido", "cache_criado")
    }


def _taxa_reabertura(card_ids: list[int], cards: dict[int, Card]) -> float | None:
    if not card_ids:
        return None
    reabertos = sum(
        cards.get(card_id) is not None and cards[card_id].reaberto_vezes > 0
        for card_id in card_ids
    )
    return reabertos / len(card_ids)


def _tokens_cards(
    dados: _DadosPeriodo, project_ids: set[int], agente: str | None = None
) -> dict[int, Resumo]:
    resultado: dict[int, Resumo] = {}
    for (project_id, card_id, quem), resumo in dados.tokens_card_agente.items():
        if (
            card_id is None
            or project_id not in project_ids
            or (agente is not None and quem != agente)
        ):
            continue
        resultado.setdefault(card_id, Resumo()).somar(resumo)
    return resultado


def _tempo_cards(
    dados: _DadosPeriodo, project_ids: set[int], agente: str | None = None
) -> dict[int, Partes]:
    resultado: dict[int, Partes] = {}
    for (project_id, card_id, quem), partes in dados.tempo_card_agente.items():
        if (
            card_id is None
            or project_id not in project_ids
            or (agente is not None and quem != agente)
        ):
            continue
        resultado.setdefault(card_id, Partes()).juntar(partes)
    return resultado


def _taxa_cache(tokens: Tokens) -> float | None:
    entrada = tokens.entrada + tokens.cache_lido + tokens.cache_criado
    return round(tokens.cache_lido / entrada, 6) if entrada else None
