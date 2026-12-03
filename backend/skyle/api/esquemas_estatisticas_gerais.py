# SPDX-License-Identifier: AGPL-3.0-or-later
"""DTOs da API de estatísticas gerais, sem expor linhas de uso individuais."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from skyle.api.estatisticas import Periodo, TempoPartes, Tokens


class LinkCard(BaseModel):
    """Destino de um card que contribuiu para um agregado."""

    id: int
    numero: int
    titulo: str
    url: str


class LinkSessao(BaseModel):
    """Destino de uma sessão já agregada, sem transcrição."""

    hash: str
    agente: str
    modelo: str | None = None
    url: str


class LinkProjeto(BaseModel):
    """Destino da ilha e da aba Estatísticas de um projeto."""

    id: int
    slug: str
    nome: str
    projeto: str
    aba_estatisticas: str


class LinksDrilldown(BaseModel):
    """Links para abrir o projeto, a aba Estatísticas, cards e sessões relacionadas."""

    projeto_id: int | None = None
    projeto_slug: str | None = None
    projeto: str | None = None
    aba_estatisticas: str | None = None
    projetos: list[LinkProjeto] = Field(default_factory=list)
    cards: list[LinkCard] = Field(default_factory=list)
    sessoes: list[LinkSessao] = Field(default_factory=list)


class IndicadoresPeriodo(BaseModel):  # pylint: disable=too-many-instance-attributes
    """Indicadores somados no intervalo; bugs abertos são um retrato atual."""

    tokens: Tokens
    tempo: TempoPartes
    tempo_ativo_segundos: float
    cards_concluidos: int
    bugs_abertos_atual: int | None = None
    bugs_corrigidos: int
    versoes_fechadas: int
    commits_ligados: int
    links: LinksDrilldown = Field(default_factory=LinksDrilldown)


class MedianasEficiencia(BaseModel):  # pylint: disable=too-many-instance-attributes
    """Medianas por card concluído; não calculadas com menos do que o mínimo."""

    n_cards: int
    minimo_amostra: int
    aviso_amostra: bool
    n_tokens: int = 0
    aviso_amostra_tokens: bool = True
    n_tempo: int = 0
    aviso_amostra_tempo: bool = True
    mediana_entrada: float | None = None
    mediana_saida: float | None = None
    mediana_raciocinio: float | None = None
    mediana_cache_lido: float | None = None
    mediana_cache_criado: float | None = None
    mediana_tempo_ativo_segundos: float | None = None
    mediana_custo: float | None = None
    n_bugs_corrigidos: int
    tokens_por_bug_corrigido: dict[str, float] | None = None
    taxa_reabertura: float | None = None
    base: str = "cards_concluidos_no_periodo_e_uso_no_periodo"


class ResumoProjeto(BaseModel):
    """Linha de comparação de um projeto no workspace ou no Skyle inteiro."""

    id: int
    slug: str
    nome: str
    workspace_id: int
    workspace: str
    metricas: IndicadoresPeriodo
    eficiencia: MedianasEficiencia
    parado: bool
    ultima_atividade_em: datetime | None = None
    fonte_atividade: str
    anterior: IndicadoresPeriodo | None = None


class ResumoWorkspace(BaseModel):
    """Indicadores de um workspace para a comparação lado a lado."""

    id: int
    nome: str
    metricas: IndicadoresPeriodo
    anterior: IndicadoresPeriodo | None = None


class ItemRankingProjeto(BaseModel):
    """Posição de um projeto num indicador comparável."""

    projeto_id: int
    slug: str
    nome: str
    posicao: int
    valor: float
    unidade: str


class RankingsProjetos(BaseModel):
    """Listas ordenadas; tokens permanecem separados por tipo."""

    por_tokens: dict[str, list[ItemRankingProjeto]]
    por_custo: list[ItemRankingProjeto]
    por_tempo_ativo: list[ItemRankingProjeto]
    por_cards_concluidos: list[ItemRankingProjeto]
    parados: list[int]


class CoberturaAnterior(BaseModel):
    """Indica em quais fontes há registros no período de comparação."""

    uso_tokens: bool
    tempo: bool
    cards: bool
    commits: bool
    versoes: bool


class Variacao(BaseModel):
    """Variação percentual; nula quando não há base comparável ou anterior zero."""

    valor_atual: float
    valor_anterior: float
    percentual: float | None = None


class BenchmarkAgente(BaseModel):  # pylint: disable=too-many-instance-attributes
    """Agregado Claude/Codex, opcionalmente separado por tipo de card."""

    agente: str
    tipo_card: str | None = None
    tokens: Tokens
    tempo: TempoPartes
    taxa_cache: float | None = None
    contexto_medio_tokens: float | None = None
    chamadas: int
    sessoes: int
    cards_concluidos: int
    medianas: MedianasEficiencia
    links: LinksDrilldown = Field(default_factory=LinksDrilldown)


class BenchmarkModelo(BaseModel):
    """Tokens por modelo e tempo observado por agente/modelo."""

    agente: str
    modelo: str | None = None
    tokens: Tokens
    tempo: TempoPartes
    sessoes: int
    medianas: MedianasEficiencia | None = None
    papel: str | None = None
    links: LinksDrilldown = Field(default_factory=LinksDrilldown)


class BenchmarkEsforco(BaseModel):
    """Tempo por esforço de raciocínio; o coletor não atribui tokens ao esforço."""

    agente: str
    modelo: str | None = None
    esforco: str | None = None
    tempo: TempoPartes
    trechos: int
    sessoes: int
    links: LinksDrilldown = Field(default_factory=LinksDrilldown)


class SemanaBenchmark(BaseModel):
    """Tendência em blocos de sete dias ancorados no início do período selecionado."""

    inicio: datetime
    fim: datetime
    tokens: Tokens
    por_agente: dict[str, Tokens]
    tempo: TempoPartes
    cards_concluidos: int
    links: LinksDrilldown = Field(default_factory=LinksDrilldown)


class Benchmarks(BaseModel):
    """Comparações agregadas de agentes, tipos de card, modelos e esforço."""

    minimo_amostra: int
    agentes: list[BenchmarkAgente]
    por_tipo_card: list[BenchmarkAgente]
    por_modelo: list[BenchmarkModelo]
    por_esforco: list[BenchmarkEsforco]
    semanal: list[SemanaBenchmark]


class RitmoSemanal(BaseModel):
    """Cards com conclusão observada em um bloco semanal."""

    inicio: datetime
    fim: datetime
    cards_concluidos: int
    links: LinksDrilldown = Field(default_factory=LinksDrilldown)


class MedianaDuracao(BaseModel):
    """Mediana de uma duração e cobertura de amostra."""

    n: int
    minimo_amostra: int
    aviso_amostra: bool
    mediana_segundos: float | None = None
    base: str
    links: LinksDrilldown = Field(default_factory=LinksDrilldown)


class Entrega(BaseModel):
    """Ritmo e durações derivadas dos timestamps atualmente armazenados nos cards."""

    concluidos_por_semana: list[RitmoSemanal]
    lead_time: MedianaDuracao
    cycle_time: MedianaDuracao
    espera_em_testes: MedianaDuracao


class SeloChangelog(BaseModel):
    """Selo em cache; projeto é o nome e url abre o CHANGELOG."""

    projeto_id: int
    projeto_slug: str
    projeto: str
    selo: Literal["verde", "amarelo", "vermelho", "cinza"] | None = None
    verificado_em: datetime | None = None
    verificacao_disponivel: bool
    url: str


class InsightSeveridade(BaseModel):
    """Quantidade de insights abertos por severidade e seus destinos de detalhe."""

    severidade: str
    quantidade: int
    links: LinksDrilldown = Field(default_factory=LinksDrilldown)


class EstadoBackup(BaseModel):
    """Última tentativa e último sucesso conhecidos, sem varrer pacotes do disco."""

    ultimo_em: datetime | None = None
    ultimo_ok: bool | None = None
    ultimo_nome: str | None = None
    ultimo_sucesso_em: datetime | None = None
    ultimo_sucesso_nome: str | None = None


class Saude(BaseModel):
    """Indicadores atuais de saúde e uso sem projeto identificado."""

    base: Literal["estado_atual"] = "estado_atual"
    changelog: list[SeloChangelog]
    insights_abertos: list[InsightSeveridade]
    backup: EstadoBackup
    uso_fora_dos_projetos: Tokens | None = None
    motivo_uso_fora_nulo: str | None = None


class DiaVisual(BaseModel):
    """Tendência diária no período, com limites semiabertos em UTC."""

    dia: str
    tokens: Tokens
    tempo_ativo_segundos: float
    cards_concluidos: int


class FerramentaVisual(BaseModel):
    """Nome do executável e duração recortada, sem comando nem argumentos."""

    nome: str
    segundos: float


class CicloProjeto(BaseModel):
    """Etapas do ciclo por projeto, com amostras independentes."""

    projeto_id: int
    fila: MedianaDuracao
    ciclo: MedianaDuracao
    espera: MedianaDuracao
    total: MedianaDuracao


class ResumoVisual(BaseModel):
    """Séries para leitura rápida; o ritmo cobre oito semanas até o fim do filtro."""

    diario: list[DiaVisual] = Field(default_factory=list)
    semanas: list[RitmoSemanal] = Field(default_factory=list)
    fila_mediana_segundos: float | None = None
    ferramentas: list[FerramentaVisual] = Field(default_factory=list)
    ciclos: list[CicloProjeto] = Field(default_factory=list)


class EstatisticasGerais(BaseModel):  # pylint: disable=too-many-instance-attributes
    """Resposta principal do workspace ou da instalação Skyle."""

    escopo: Literal["workspace", "skyle"]
    workspace_id: int | None = None
    workspace_nome: str | None = None
    periodo: Periodo
    periodo_anterior: Periodo
    cobertura_anterior: CoberturaAnterior
    totais: IndicadoresPeriodo
    totais_anterior: IndicadoresPeriodo
    variacoes: dict[str, Variacao | None]
    projetos: list[ResumoProjeto]
    rankings: RankingsProjetos
    workspaces: list[ResumoWorkspace]
    benchmarks: Benchmarks
    entrega: Entrega
    saude: Saude
    visual: ResumoVisual = Field(default_factory=ResumoVisual)


class SecaoExportacao(BaseModel):
    """Seleção de uma tabela da resposta para exportação CSV ou ZIP."""

    secao: Literal["totais", "projetos", "workspaces", "benchmarks", "entrega", "saude"]
    formato: Literal["csv", "zip"] = "csv"
