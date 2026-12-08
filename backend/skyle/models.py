# SPDX-License-Identifier: AGPL-3.0-or-later
"""Modelos do banco (seção 3 do HANDOFF).

Enums são gravados como texto pelo valor (`"todo"`, `"alta"`...). Datas e
horas ficam em UTC; o tipo `DataHoraUTC` devolve sempre com fuso.
"""

import re
from datetime import UTC, date, datetime
from enum import StrEnum

import sqlalchemy as sa
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, Relationship, SQLModel


# Nomes previsíveis para índices e restrições: o SQLite só altera tabelas
# recriando-as (modo batch do Alembic), e isso exige restrições com nome.
SQLModel.metadata.naming_convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}


def agora() -> datetime:
    """Data e hora atuais em UTC."""
    return datetime.now(UTC)


class DataHoraUTC(TypeDecorator):  # pylint: disable=abstract-method,too-many-ancestors
    """Grava em UTC sem fuso (o SQLite não guarda fuso) e lê com fuso UTC."""

    impl = sa.DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is not None:
            value = value.astimezone(UTC).replace(tzinfo=None)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value



class TipoProjeto(StrEnum):
    """Tipo de projeto; define a cor dos prédios da ilha."""

    WEB = "web"
    MOBILE = "mobile"
    DESKTOP = "desktop"
    REVERSE = "reverse"
    INFRA = "infra"
    JOGO = "jogo"


class ModoProjeto(StrEnum):
    """Como o projeto é acompanhado."""

    PASTA = "pasta"
    REPO = "repo"
    IDEIA = "ideia"


class TipoCard(StrEnum):
    """Tipo do card no kanban."""

    FEATURE = "feature"
    BUG = "bug"
    TAREFA = "tarefa"


class Coluna(StrEnum):
    """Colunas do kanban, na ordem de exibição."""

    TODO = "todo"
    DOING = "doing"
    TESTING = "testing"
    DONE = "done"


class Ator(StrEnum):
    """Quem fez a ação: você, um agente ou o próprio Skyle."""

    VOCE = "voce"
    CLAUDE = "claude"
    CODEX = "codex"
    ANTIGRAVITY = "antigravity"
    SISTEMA = "sistema"

    @classmethod
    def _missing_(cls, value):
        # Agentes cadastrados usam os mesmos campos de autoria, sem alterar
        # os valores históricos. O MCP valida o cadastro antes de gravar.
        if isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,63}", value):
            membro = str.__new__(cls, value)
            membro._name_ = value  # pylint: disable=protected-access
            membro._value_ = value  # pylint: disable=protected-access
            return membro
        return None


class Severidade(StrEnum):
    """Severidade do bug."""

    ALTA = "alta"
    MEDIA = "media"
    BAIXA = "baixa"


def _texto(tamanho: int) -> sa.String:
    return sa.String(tamanho)


def _fk(alvo: str, nulo: bool = False, ao_excluir: str = "CASCADE") -> sa.Column:
    return sa.Column(
        sa.Integer,
        sa.ForeignKey(alvo, ondelete=ao_excluir),
        nullable=nulo,
        index=True,
    )


class Config(SQLModel, table=True):
    """Par chave e valor: token de acesso e preferências."""

    chave: str = Field(primary_key=True, max_length=64)
    valor: str


class Workspace(SQLModel, table=True):
    """Agrupamento de projetos, exibido como aba na home."""

    id: int | None = Field(default=None, primary_key=True)
    nome: str = Field(max_length=80)
    cor: str = Field(max_length=7)
    ordem: int = 0
    criado_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)


class Projeto(SQLModel, table=True):
    """Um projeto; aparece como uma ilha no arquipélago."""

    id: int | None = Field(default=None, primary_key=True)
    workspace_id: int = Field(sa_column=_fk("workspace.id"))
    slug: str = Field(max_length=64, unique=True, index=True)
    nome: str = Field(max_length=120)
    descricao: str = ""
    tipo: TipoProjeto = Field(sa_type=_texto(16))
    modo: ModoProjeto = Field(sa_type=_texto(16))
    pasta_container: str | None = None
    pasta_host: str | None = None
    repo_url: str | None = None
    wiki_url: str | None = None
    ai_memory: bool | None = None
    modelo_pipeline: str | None = None
    versao: str | None = Field(default=None, max_length=40)
    onde_parei_resumo: str | None = None
    onde_parei_proximo: str | None = None
    onde_parei_autor: Ator | None = Field(default=None, sa_type=_texto(16))
    onde_parei_em: datetime | None = Field(default=None, sa_type=DataHoraUTC)
    ultima_atividade_em: datetime | None = Field(default=None, sa_type=DataHoraUTC)
    # Contador da numeração dos cards (#1, #2...). Não volta atrás: um número
    # citado num commit nunca é reaproveitado.
    ultimo_numero_card: int = 0
    # Limite de cards em "Em andamento"; ao passar dele o kanban só avisa.
    limite_em_andamento: int = 3
    # Cards visíveis na coluna "Concluído" antes do "Mostrar tudo".
    visiveis_concluido: int = 5
    # Manifesto que dá a versão do projeto (ex.: backend/pyproject.toml),
    # relativo à pasta; None usa a detecção automática.
    manifesto_versao: str | None = Field(default=None, max_length=200)
    # Variante da ilha (0 pinheiros, 1 árvores e moinho, 2 casinha e plantação);
    # None usa a padrão, que sai do id do projeto (fase 24).
    variante_ilha: int | None = None
    # Prefixo das citações dos cards nos commits e no CHANGELOG (`SK` → `SK-24`); None usa
    # `#24`. Num repositório público, `#N` é a issue N do GitHub (veja skyle.referencias).
    prefixo_cards: str | None = Field(default=None, max_length=10)
    # Quando o prefixo foi ligado: os cards criados antes valem também como `#N` (#4).
    prefixo_cards_desde: datetime | None = Field(default=None, sa_type=DataHoraUTC)
    # Manifestos fora da comparação de versões (JSON com caminhos relativos), como o de
    # uma subpasta que é outro projeto (#4).
    manifestos_ignorados: str = "[]"
    criado_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)


class Componente(SQLModel, table=True):
    """Parte de um projeto com repositório próprio (fase 15): backend, frontend...

    Todo projeto tem ao menos um. Cada componente tem pasta (host e container) ou
    repositório remoto, manifesto de versão, CHANGELOG e varredura de git próprios. Num
    projeto de um componente só, ele espelha a pasta do projeto.
    """

    __table_args__ = (sa.UniqueConstraint("projeto_id", "nome"),)

    id: int | None = Field(default=None, primary_key=True)
    projeto_id: int = Field(sa_column=_fk("projeto.id"))
    nome: str = Field(max_length=64)
    ordem: int = 0
    tipo: TipoProjeto = Field(default=TipoProjeto.WEB, sa_type=_texto(16))
    pasta_container: str | None = None
    pasta_host: str | None = None
    repo_url: str | None = None
    manifesto_versao: str | None = Field(default=None, max_length=200)
    versao: str | None = Field(default=None, max_length=40)
    criado_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)


class Marco(SQLModel, table=True):
    """Versão-alvo do projeto; o progresso vem dos cards ligados a ele."""

    id: int | None = Field(default=None, primary_key=True)
    projeto_id: int = Field(sa_column=_fk("projeto.id"))
    nome: str = Field(max_length=120)
    versao_alvo: str | None = Field(default=None, max_length=40)
    # Versão-alvo por componente, em JSON ({"<id do componente>": "1.3.0"}), opcional.
    versoes_componentes: str = "{}"
    ordem: int = 0
    concluido_em: datetime | None = Field(default=None, sa_type=DataHoraUTC)
    atual: bool = False
    # Última tag do repositório quando a sugestão "Fechar o marco?" foi dispensada;
    # a sugestão volta quando aparece outra tag (fase 23).
    sugestao_dispensada: str | None = Field(default=None, max_length=120)


class PassoCard(SQLModel, table=True):
    """Item opcional da checklist de um card."""

    __tablename__ = "passo_card"
    __table_args__ = (sa.UniqueConstraint("card_id", "ordem"),)

    id: int | None = Field(default=None, primary_key=True)
    card_id: int = Field(sa_column=_fk("card.id", ao_excluir="CASCADE"))
    ordem: int
    texto: str = Field(max_length=120)
    concluido: bool = False
    card: "Card" = Relationship(back_populates="passos")


class Card(SQLModel, table=True):
    """Card do kanban. `numero` é sequencial por projeto e aparece como #24."""

    __table_args__ = (sa.UniqueConstraint("projeto_id", "numero"),)

    id: int | None = Field(default=None, primary_key=True)
    projeto_id: int = Field(sa_column=_fk("projeto.id"))
    numero: int
    marco_id: int | None = Field(
        default=None, sa_column=_fk("marco.id", nulo=True, ao_excluir="SET NULL")
    )
    # Etiqueta opcional do componente (fase 15); vazio = o projeto todo.
    componente_id: int | None = Field(
        default=None, sa_column=_fk("componente.id", nulo=True, ao_excluir="SET NULL")
    )
    tipo: TipoCard = Field(sa_type=_texto(16))
    titulo: str = Field(max_length=200)
    descricao: str = ""
    coluna: Coluna = Field(default=Coluna.TODO, sa_type=_texto(16))
    posicao: int = 0
    autor: Ator = Field(default=Ator.VOCE, sa_type=_texto(16))
    agente_atual: Ator | None = Field(default=None, sa_type=_texto(16))
    # Resumo deixado pelo agente no último skyle_done (aparece no card).
    nota_agente: str | None = None
    changelog_linha: str | None = None
    changelog_confirmado: bool = False
    # "Não precisa de entrada" (ex.: tarefa só de documentação): fora da verificação.
    changelog_dispensado: bool = False
    # Motivo curto do "Sem entrada no CHANGELOG", mostrado no detalhe do card (#4).
    changelog_dispensa_motivo: str | None = Field(default=None, max_length=120)
    criado_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)
    iniciado_em: datetime | None = Field(default=None, sa_type=DataHoraUTC)
    em_testes_em: datetime | None = Field(default=None, sa_type=DataHoraUTC)
    concluido_em: datetime | None = Field(default=None, sa_type=DataHoraUTC)
    reaberto_vezes: int = 0
    # "Como testar" do último skyle_done, em JSON (lista de até 5 frases; fase 23).
    testar: str = "[]"
    # Motivo da última reabertura pela tela Revisar; o agente lê no skyle_start.
    motivo_reabertura: str | None = None
    passos: list[PassoCard] = Relationship(
        back_populates="card",
        sa_relationship_kwargs={
            "cascade": "all, delete-orphan",
            "order_by": "PassoCard.ordem",
            "lazy": "selectin",
        },
    )


class Bug(SQLModel, table=True):
    """Detalhes de um card do tipo bug (1:1 com o card)."""

    card_id: int = Field(
        sa_column=sa.Column(
            sa.Integer, sa.ForeignKey("card.id", ondelete="CASCADE"), primary_key=True
        )
    )
    severidade: Severidade = Field(default=Severidade.MEDIA, sa_type=_texto(8))
    passos: str = ""
    esperado: str = ""
    obtido: str = ""
    causa: str | None = None


class Anexo(SQLModel, table=True):
    """Imagem anexada a um card (print colado). O arquivo fica em /data/anexos."""

    id: int | None = Field(default=None, primary_key=True)
    card_id: int = Field(sa_column=_fk("card.id"))
    arquivo: str = Field(max_length=80)
    mime: str = Field(max_length=40)
    criado_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)


class Evento(SQLModel, table=True):
    """Registro de atividade. Sem projeto quando a ação é num workspace."""

    # Estatísticas: conclusões e versões de um conjunto de projetos num período (#149).
    __table_args__ = (sa.Index("ix_evento_projeto_tipo_em", "projeto_id", "tipo", "em"),)

    id: int | None = Field(default=None, primary_key=True)
    projeto_id: int | None = Field(default=None, sa_column=_fk("projeto.id", nulo=True))
    card_id: int | None = Field(
        default=None, sa_column=_fk("card.id", nulo=True, ao_excluir="SET NULL")
    )
    ator: Ator = Field(sa_type=_texto(16))
    tipo: str = Field(max_length=40)
    texto: str
    em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC, index=True)


class SnapshotAtividade(SQLModel, table=True):
    """Último estado observado para emitir eventos de mudança sem duplicá-los."""

    __tablename__ = "snapshot_atividade"

    projeto_id: int = Field(
        sa_column=sa.Column(
            sa.Integer, sa.ForeignKey("projeto.id", ondelete="CASCADE"), primary_key=True
        )
    )
    estado: str = Field(sa_type=sa.Text)


class IntervaloPresenca(SQLModel, table=True):
    """Janela ativa renovada pelos hooks; o fim é o prazo de silêncio atual."""

    __tablename__ = "intervalo_presenca"

    id: int | None = Field(default=None, primary_key=True)
    projeto_id: int | None = Field(
        default=None, sa_column=_fk("projeto.id", nulo=True, ao_excluir="SET NULL")
    )
    card_id: int | None = Field(
        default=None, sa_column=_fk("card.id", nulo=True, ao_excluir="SET NULL")
    )
    agente: Ator = Field(sa_type=_texto(16))
    inicio_em: datetime = Field(sa_type=DataHoraUTC)
    fim_em: datetime = Field(sa_type=DataHoraUTC)


class CommitCard(SQLModel, table=True):
    """Commit que cita o card (`#24` na mensagem). Um por par card e hash."""

    __tablename__ = "commit_card"
    __table_args__ = (sa.UniqueConstraint("card_id", "hash"),)

    id: int | None = Field(default=None, primary_key=True)
    projeto_id: int = Field(sa_column=_fk("projeto.id"))
    card_id: int = Field(sa_column=_fk("card.id"))
    componente_id: int | None = Field(
        default=None, sa_column=_fk("componente.id", nulo=True, ao_excluir="SET NULL")
    )
    hash: str = Field(max_length=64)
    hash_curto: str = Field(max_length=16)
    titulo: str = Field(max_length=200)
    autor: str = Field(max_length=120)
    em: datetime = Field(sa_type=DataHoraUTC)
    ligado_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)


class LeituraGit(SQLModel, table=True):
    """Último commit do HEAD já lido na varredura do git de um componente."""

    __tablename__ = "leitura_git"

    componente_id: int = Field(
        sa_column=sa.Column(
            sa.Integer, sa.ForeignKey("componente.id", ondelete="CASCADE"), primary_key=True
        )
    )
    ultimo_hash: str = Field(max_length=64)
    lido_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)


class UsoMensagem(SQLModel, table=True):
    """Uso de tokens de uma mensagem (ou chamada) de agente, lido dos registros locais.

    Só números e metadados: nenhum texto de prompt, resposta, comando ou
    resultado de ferramenta. A sessão e a mensagem ficam só como hash.
    """

    __tablename__ = "uso_mensagem"
    __table_args__ = (
        sa.Index("ix_uso_mensagem_agente_em", "agente", "em"),
        # Estatísticas de um conjunto de projetos num período, sem ler a tabela (#166).
        sa.Index(
            "ix_uso_mensagem_projeto_em", "projeto_id", "em", "agente", "modelo", "card_id",
            "entrada", "saida", "cache_lido", "cache_criado", "raciocinio",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    # sha256 da fonte e do id da mensagem ou do evento: evita contar duas vezes.
    chave: str = Field(max_length=64, sa_column_kwargs={"unique": True})
    fonte: str = Field(max_length=16)
    agente: str = Field(max_length=16)
    sessao_hash: str = Field(max_length=64, index=True)
    modelo: str | None = Field(default=None, max_length=120)
    em: datetime = Field(sa_type=DataHoraUTC)
    # None = a fonte não informa tokens (ex.: ai-memory 2.6.0 só registra a chamada).
    entrada: int | None = None
    saida: int | None = None
    cache_lido: int | None = None
    cache_criado: int | None = None
    raciocinio: int | None = None
    cwd: str | None = Field(default=None, max_length=500)
    projeto_id: int | None = Field(
        default=None, sa_column=_fk("projeto.id", nulo=True, ao_excluir="SET NULL")
    )
    card_id: int | None = Field(
        default=None, sa_column=_fk("card.id", nulo=True, ao_excluir="SET NULL")
    )


class UsoDiarioMensagem(SQLModel, table=True):
    """Soma diária de tokens, sem texto, preservando modelo e faixa de preço."""

    __tablename__ = "uso_diario_mensagem"
    __table_args__ = (sa.Index("ix_uso_diario_mensagem_projeto_dia", "projeto_id", "dia"),)

    dia: date = Field(primary_key=True)
    # Zero e string vazia representam associação ausente, sem FK para sentinelas.
    projeto_id: int = Field(primary_key=True)
    card_id: int = Field(primary_key=True)
    agente: str = Field(primary_key=True, max_length=16)
    modelo: str = Field(primary_key=True, max_length=120)
    faixa: int = Field(primary_key=True, default=0)
    mensagens: int = 0
    com_tokens: int = 0
    # Os contadores espelham o DTO Tokens, mantendo o formato do rollup explícito.
    # pylint: disable=duplicate-code
    entrada: int = 0
    saida: int = 0
    raciocinio: int = 0
    cache_lido: int = 0
    cache_criado: int = 0
    # pylint: enable=duplicate-code


class UsoDiarioTempo(SQLModel, table=True):
    """Segundos diários por sessão e dimensão, sem guardar caminho ou texto."""

    __tablename__ = "uso_diario_tempo"
    __table_args__ = (sa.Index("ix_uso_diario_tempo_projeto_dia", "projeto_id", "dia"),)

    dia: date = Field(primary_key=True)
    projeto_id: int = Field(primary_key=True)
    card_id: int = Field(primary_key=True)
    agente: str = Field(primary_key=True, max_length=16)
    modelo: str = Field(primary_key=True, max_length=120)
    esforco: str = Field(primary_key=True, max_length=16)
    parte: str = Field(primary_key=True, max_length=16)
    motivo: str = Field(primary_key=True, max_length=16)
    sessao_hash: str = Field(primary_key=True, max_length=64)
    segundos: float = 0


class UsoArquivo(SQLModel, table=True):
    """Até onde cada arquivo de uma fonte já foi lido (leitura incremental)."""

    __tablename__ = "uso_arquivo"

    fonte: str = Field(primary_key=True, max_length=16)
    caminho: str = Field(primary_key=True, max_length=500)
    tamanho: int = 0
    posicao: int = 0
    modificado: float = 0
    # Metadados que atravessam leituras (modelo e pasta da sessão do Codex). Sem texto.
    estado: str = "{}"
    lido_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)


class UsoFonte(SQLModel, table=True):
    """Situação de cada fonte de uso: última leitura, último arquivo e erro."""

    __tablename__ = "uso_fonte"

    fonte: str = Field(primary_key=True, max_length=16)
    lido_em: datetime | None = Field(default=None, sa_type=DataHoraUTC)
    ultimo_arquivo: str | None = Field(default=None, max_length=200)
    erro: str | None = None
    estado: str = "{}"


class PrecoModelo(SQLModel, table=True):
    """Preço oficial de API por milhão de tokens, em dólares, para o custo equivalente.

    Preenchido por um agente a partir da página de preços do fornecedor: `fonte` é o
    link exato e `consultado_em` a data. `cache_criado` é a gravação de 5 min (padrão);
    `cache_criado_1h`, a de 1 h. `sem_preco_publico` marca um modelo que não tem preço
    de API (só existe numa assinatura): os preços ficam vazios e ele fica fora do custo.
    `raciocinio_como_saida`: o fornecedor cobra o raciocínio como saída (já incluído nela).
    """

    __tablename__ = "preco_modelo"

    modelo: str = Field(primary_key=True, max_length=120)
    entrada: float | None = None
    saida: float | None = None
    cache_lido: float | None = None
    cache_criado: float | None = None
    cache_criado_1h: float | None = None
    raciocinio_como_saida: bool = True
    sem_preco_publico: bool = False
    fonte: str | None = Field(default=None, max_length=500)
    consultado_em: date | None = None


class PrecoFaixa(SQLModel, table=True):
    """Preço de um modelo para requisições com mais de `acima_de` tokens de entrada.

    A entrada da requisição conta tudo: entrada nova, cache lido e cache criado.
    """

    __tablename__ = "preco_faixa"

    modelo: str = Field(
        sa_column=sa.Column(
            sa.String(120),
            sa.ForeignKey("preco_modelo.modelo", ondelete="CASCADE"),
            primary_key=True,
        )
    )
    acima_de: int = Field(primary_key=True)
    entrada: float | None = None
    saida: float | None = None
    cache_lido: float | None = None
    cache_criado: float | None = None
    cache_criado_1h: float | None = None


class UsoFerramenta(SQLModel, table=True):
    """Passo de ferramenta visto por um hook `PostToolUse` (fase 14; antes `PreToolUse`).

    Só o nome da ferramenta e o nome-base do arquivo, nunca o input. `sessao_hash` é o
    mesmo hash da coleta de tokens (sha256 do id da sessão): liga o passo às chamadas
    ao modelo da mesma sessão.
    """

    __tablename__ = "uso_ferramenta"
    __table_args__ = (sa.Index("ix_uso_ferramenta_sessao_em", "sessao_hash", "em"),)

    id: int | None = Field(default=None, primary_key=True)
    agente: str = Field(max_length=16)
    sessao_hash: str = Field(max_length=64)
    em: datetime = Field(sa_type=DataHoraUTC, index=True)
    ferramenta: str = Field(max_length=64)
    arquivo: str | None = Field(default=None, max_length=120)
    projeto_id: int | None = Field(
        default=None, sa_column=_fk("projeto.id", nulo=True, ao_excluir="SET NULL")
    )


class UsoSessao(SQLModel, table=True):
    """Resumo de uma sessão de agente, recalculado a cada coleta (fase 14). Só números."""

    __tablename__ = "uso_sessao"

    sessao_hash: str = Field(primary_key=True, max_length=64)
    agente: str = Field(max_length=16)
    projeto_id: int | None = Field(
        default=None, sa_column=_fk("projeto.id", nulo=True, ao_excluir="SET NULL")
    )
    # Card com mais chamadas na sessão; `cards` conta os cards distintos ligados.
    card_id: int | None = Field(
        default=None, sa_column=_fk("card.id", nulo=True, ao_excluir="SET NULL")
    )
    cards: int = 0
    modelo: str | None = Field(default=None, max_length=120)
    inicio_em: datetime = Field(sa_type=DataHoraUTC)
    fim_em: datetime = Field(sa_type=DataHoraUTC, index=True)
    # Tempo ativo: soma dos intervalos entre chamadas, sem as pausas de mais de 30 min.
    minutos_ativos: int = 0
    chamadas: int = 0
    contexto_medio: int = 0
    contexto_maximo: int = 0
    saida_total: int = 0
    compactacoes: int = 0
    # Maior trecho de chamadas seguidas sem compactação entre elas.
    maior_trecho_sem_compactacao: int = 0
    # Maior sequência de chamadas seguidas com saída quase nula (limiar do insight de loop).
    maior_sequencia_saida_baixa: int = 0
    sequencia_saida_baixa_em: datetime | None = Field(default=None, sa_type=DataHoraUTC)
    atualizado_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)


class Insight(SQLModel, table=True):
    """Insight de uso calculado por regra no servidor (fase 14), sem chamar IA.

    `chave` identifica a condição (tipo e escopo) entre recálculos. `medida` é o número
    que disparou a regra, sempre "maior é pior": reabre um "entendi" quando a condição piora.
    """

    id: int | None = Field(default=None, primary_key=True)
    chave: str = Field(max_length=200, sa_column_kwargs={"unique": True})
    tipo: str = Field(max_length=32)
    projeto_id: int | None = Field(
        default=None, sa_column=_fk("projeto.id", nulo=True, ao_excluir="CASCADE")
    )
    card_id: int | None = Field(
        default=None, sa_column=_fk("card.id", nulo=True, ao_excluir="SET NULL")
    )
    sessao_hash: str | None = Field(default=None, max_length=64)
    agente: str | None = Field(default=None, max_length=16)
    severidade: str = Field(max_length=8)
    titulo: str = Field(max_length=120)
    valor: str = Field(max_length=80)
    medida: float = 0
    explicacao: str
    acao: str
    # Destino do link para os dados, em JSON ({"tipo": "sessao", ...}).
    link: str = "{}"
    ativo: bool = True
    detectado_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)
    atualizado_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)
    entendido_medida: float | None = None
    entendido_severidade: str | None = Field(default=None, max_length=8)


class InsightIgnorado(SQLModel, table=True):
    """Tipo de insight ignorado num projeto (`projeto_id` vazio: fora dos projetos)."""

    __tablename__ = "insight_ignorado"
    __table_args__ = (sa.UniqueConstraint("projeto_id", "tipo"),)

    id: int | None = Field(default=None, primary_key=True)
    projeto_id: int | None = Field(
        default=None, sa_column=_fk("projeto.id", nulo=True, ao_excluir="CASCADE")
    )
    tipo: str = Field(max_length=32)
    criado_em: datetime = Field(default_factory=agora, sa_type=DataHoraUTC)


class UsoTempo(SQLModel, table=True):
    """Trecho da linha do tempo de uma sessão de agente (fase 15). Só horários e nomes.

    `parte`: modelo, ferramenta, usuario ou pausa (acima de 30 min, não conta como
    trabalho). `motivo` detalha a espera pelo usuário: aprovacao, pergunta ou resposta.
    `ferramenta` é o nome da ferramenta; `executavel`, só o nome do executável de um
    comando de terminal, sem argumentos. A ligação a projeto e card segue a dos tokens.
    """

    __tablename__ = "uso_tempo"
    __table_args__ = (
        sa.Index("ix_uso_tempo_sessao_inicio", "sessao_hash", "inicio_em"),
        sa.Index("ix_uso_tempo_agente_inicio", "agente", "inicio_em"),
        sa.Index("ix_uso_tempo_inicio_em", "inicio_em"),
        sa.Index("ix_uso_tempo_fim_em", "fim_em"),
        # Duração do trecho mais longo: limite de baixo do recorte das bordas (#166).
        sa.Index("ix_uso_tempo_segundos", "segundos"),
        # Recorte do período por projeto, pelo início do trecho, sem ler a tabela (#166).
        sa.Index(
            "ix_uso_tempo_projeto_inicio", "projeto_id", "inicio_em", "fim_em", "card_id", "agente",
            "modelo", "esforco", "parte", "motivo", "segundos",
        ),
        sa.Index(
            "ix_uso_tempo_borda_agregado",
            "inicio_em",
            "fim_em",
            "projeto_id",
            "card_id",
            "agente",
            "modelo",
            "esforco",
            "parte",
            "motivo",
            "segundos",
        ),
        sa.Index(
            "ix_uso_tempo_esforco_sessao",
            "agente",
            "modelo",
            "esforco",
            "projeto_id",
            "inicio_em",
            "fim_em",
            "sessao_hash",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    # sha256 de agente, sessão, início, fim e parte: o mesmo trecho relido não duplica.
    chave: str = Field(max_length=64, sa_column_kwargs={"unique": True})
    fonte: str = Field(max_length=16)
    agente: str = Field(max_length=16)
    sessao_hash: str = Field(max_length=64)
    inicio_em: datetime = Field(sa_type=DataHoraUTC)
    fim_em: datetime = Field(sa_type=DataHoraUTC)
    segundos: float = 0
    parte: str = Field(max_length=16)
    motivo: str | None = Field(default=None, max_length=16)
    ferramenta: str | None = Field(default=None, max_length=64)
    executavel: str | None = Field(default=None, max_length=40)
    modelo: str | None = Field(default=None, max_length=120)
    esforco: str | None = Field(default=None, max_length=16)
    cwd: str | None = Field(default=None, max_length=500)
    projeto_id: int | None = Field(
        default=None, sa_column=_fk("projeto.id", nulo=True, ao_excluir="SET NULL")
    )
    card_id: int | None = Field(
        default=None, sa_column=_fk("card.id", nulo=True, ao_excluir="SET NULL")
    )
    componente_id: int | None = Field(
        default=None, sa_column=_fk("componente.id", nulo=True, ao_excluir="SET NULL")
    )
