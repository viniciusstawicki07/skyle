# SPDX-License-Identifier: AGPL-3.0-or-later
"""Corpos de requisição e de resposta da API."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Annotated, ClassVar, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from skyle.arquivos import Arquivo
from skyle.changelog import VersaoChangelog
from skyle.deteccao import Deteccao
from skyle.models import Ator, Coluna, ModoProjeto, Severidade, TipoCard, TipoProjeto
from skyle.regras import EstadoIlha
from skyle.verificacao import Selo
from skyle.erros import LIMITE_TEXTO

Nome = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Titulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Cor = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)]
Versao = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
Limite = Annotated[int, Field(ge=1, le=99)]
# Nome de componente: letras, números, ponto, hífen e sublinhado (ex.: backend).
NomeComponente = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
]
VisiveisConcluido = Annotated[int, Field(ge=1, le=200)]
# Variante da ilha: 0 pinheiros, 1 árvores e moinho, 2 casinha e plantação (fase 24).
VarianteIlha = Annotated[int, Field(ge=0, le=2)]
# Prefixo das citações dos cards (`SK` → `SK-24`); vazio volta para `#24`.
PrefixoCards = Annotated[str, StringConstraints(pattern=r"^(|[A-Za-z][A-Za-z0-9]{0,9}-?)$")]
MotivoDispensa = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


def _lista_do_json(valor) -> list[str]:
    """Lista de textos guardada em JSON (vazia se o JSON for inválido)."""
    if isinstance(valor, str):
        try:
            valor = json.loads(valor or "[]")
        except ValueError:
            return []
    if not isinstance(valor, list):
        return []
    return [item for item in valor if isinstance(item, str) and item.strip()]


def _caminho_relativo(texto: str) -> str:
    """Caminho dentro da pasta do projeto: sem barra inicial, unidade nem `..`."""
    partes = texto.replace("\\", "/").split("/")
    if texto.startswith(("/", "\\")) or ":" in texto or ".." in partes:
        raise ValueError("use um caminho relativo à pasta do projeto, como backend/pyproject.toml")
    return "/".join(parte for parte in partes if parte)


# Caminho relativo à pasta do projeto (ex.: backend/pyproject.toml).
CaminhoRelativo = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(_caminho_relativo),
]


class _Edicao(BaseModel):
    """Base dos PATCH: campo omitido não muda; `null` só onde o campo aceita."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    obrigatorios: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def _sem_nulo_em_obrigatorio(self):
        nulos = sorted(
            campo
            for campo in self.model_fields_set & self.obrigatorios
            if getattr(self, campo) is None
        )
        if nulos:
            raise ValueError(f"não pode ser nulo: {', '.join(nulos)}")
        return self

    def alteracoes(self) -> dict:
        """Só os campos enviados."""
        return self.model_dump(exclude_unset=True)


class _Leitura(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# Workspaces


class WorkspaceCriar(BaseModel):
    """Novo workspace."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    nome: Nome
    cor: Cor
    ordem: int | None = None


class WorkspaceEditar(_Edicao):
    """Renomear, trocar a cor ou a ordem."""

    obrigatorios = frozenset({"nome", "cor", "ordem"})
    nome: Nome | None = None
    cor: Cor | None = None
    ordem: int | None = None


class WorkspaceLeitura(_Leitura):
    """Workspace."""

    id: int
    nome: str
    cor: str
    ordem: int
    criado_em: datetime


# Projetos


class ComponenteCriar(BaseModel):
    """Novo componente: pasta (host ou container) ou repositório remoto."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    nome: NomeComponente
    tipo: TipoProjeto | None = None
    pasta_container: str | None = None
    pasta_host: str | None = None
    repo_url: str | None = None
    manifesto_versao: CaminhoRelativo | None = None
    versao: Versao | None = None


class ComponenteEditar(_Edicao):
    """Campos editáveis de um componente."""

    obrigatorios = frozenset({"nome", "tipo"})
    nome: NomeComponente | None = None
    tipo: TipoProjeto | None = None
    pasta_container: str | None = None
    pasta_host: str | None = None
    repo_url: str | None = None
    manifesto_versao: CaminhoRelativo | None = None
    versao: Versao | None = None


class ComponenteLeitura(_Leitura):
    """Componente de um projeto."""

    id: int
    projeto_id: int
    nome: str
    ordem: int
    tipo: TipoProjeto
    pasta_container: str | None
    pasta_host: str | None
    repo_url: str | None
    manifesto_versao: str | None
    versao: str | None


class OrdemComponentes(BaseModel):
    """Nova ordem dos componentes (todos os ids do projeto)."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    ids: list[int] = Field(max_length=1000)


class ProjetoCriar(BaseModel):
    """Novo projeto. Com a raiz montada, o caminho que faltar (host ou container) é preenchido.

    Sem `componentes`, o projeto ganha um componente só, espelho da própria pasta; com eles
    (multirepo), a pasta do projeto é a pasta de cima.
    """

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    workspace_id: int
    slug: Slug
    nome: Nome
    descricao: str = ""
    tipo: TipoProjeto = TipoProjeto.WEB
    modo: ModoProjeto = ModoProjeto.PASTA
    pasta_container: str | None = None
    pasta_host: str | None = None
    repo_url: str | None = None
    wiki_url: str | None = None
    versao: Versao | None = None
    limite_em_andamento: Limite = 3
    visiveis_concluido: VisiveisConcluido = 5
    componentes: list[ComponenteCriar] | None = Field(default=None, max_length=50)
    ai_memory: bool | None = None
    modelo_pipeline: Literal["generico", "stawix-pipeline"] = "generico"


class ProjetoEditar(_Edicao):
    """Campos editáveis. O slug é fixo: os agentes o usam no AGENTS.md."""

    obrigatorios = frozenset(
        {
            "workspace_id",
            "nome",
            "descricao",
            "tipo",
            "modo",
            "limite_em_andamento",
            "visiveis_concluido",
        }
    )
    workspace_id: int | None = None
    nome: Nome | None = None
    descricao: str | None = None
    tipo: TipoProjeto | None = None
    modo: ModoProjeto | None = None
    pasta_container: str | None = None
    pasta_host: str | None = None
    repo_url: str | None = None
    wiki_url: str | None = None
    versao: Versao | None = None
    onde_parei_resumo: str | None = None
    onde_parei_proximo: str | None = None
    limite_em_andamento: Limite | None = None
    visiveis_concluido: VisiveisConcluido | None = None
    manifesto_versao: CaminhoRelativo | None = None
    ai_memory: bool | None = None
    modelo_pipeline: Literal["generico", "stawix-pipeline"] | None = None
    variante_ilha: VarianteIlha | None = None
    prefixo_cards: PrefixoCards | None = None
    # Manifestos fora da comparação de versões (subpastas que são outros projetos).
    manifestos_ignorados: list[CaminhoRelativo] | None = Field(default=None, max_length=20)


class ProjetoLeitura(_Leitura):
    """Projeto."""

    id: int
    workspace_id: int
    slug: str
    nome: str
    descricao: str
    tipo: TipoProjeto
    modo: ModoProjeto
    pasta_container: str | None
    pasta_host: str | None
    repo_url: str | None
    wiki_url: str | None
    versao: str | None
    onde_parei_resumo: str | None
    onde_parei_proximo: str | None
    onde_parei_autor: Ator | None
    onde_parei_em: datetime | None
    ultima_atividade_em: datetime | None
    limite_em_andamento: int
    visiveis_concluido: int = 5
    manifesto_versao: str | None = None
    criado_em: datetime
    componentes: list[ComponenteLeitura] = Field(default_factory=list)
    ai_memory: bool | None = None
    modelo_pipeline: str | None = None
    variante_ilha: int | None = None
    prefixo_cards: str | None = None
    manifestos_ignorados: list[str] = Field(default_factory=list)

    @field_validator("manifestos_ignorados", mode="before")
    @classmethod
    def _ignorados_do_json(cls, valor):
        return _lista_do_json(valor)


class ProjetoComIlha(ProjetoLeitura):
    """Projeto com o estado da ilha (regras derivadas) e o selo do CHANGELOG, para a home.

    `selo_changelog` é o da última verificação; None enquanto não houve nenhuma.
    """

    ilha: EstadoIlha
    selo_changelog: Selo | None = None


class MarcoLeitura(_Leitura):
    """Marco com a contagem de cards."""

    id: int
    projeto_id: int
    nome: str
    versao_alvo: str | None
    ordem: int
    concluido_em: datetime | None
    atual: bool
    versoes_componentes: dict[int, str] = Field(default_factory=dict)
    cards_total: int = 0
    cards_concluidos: int = 0
    # Cards em testes: progresso parcial na barra da Visão geral (fase 23).
    cards_em_testes: int = 0
    progresso: float = 0.0

    @field_validator("versoes_componentes", mode="before")
    @classmethod
    def _versoes_do_json(cls, valor):
        if isinstance(valor, str):
            try:
                valor = json.loads(valor or "{}")
            except ValueError:
                return {}
        return valor if isinstance(valor, dict) else {}


class VersaoComponente(BaseModel):
    """Versão e selo do CHANGELOG de um componente, para a Visão geral."""

    componente_id: int
    nome: str
    versao: str | None
    selo_changelog: Selo | None = None


class SugestaoMarco(BaseModel):
    """"A tag vX já existe. Fechar o marco?" para um marco aberto (fase 23)."""

    marco_id: int
    marco_nome: str
    tag: str


class ResumoProjeto(BaseModel):
    """Dados da Visão geral e da ilha."""

    projeto: ProjetoLeitura
    ilha: EstadoIlha
    marco_atual: MarcoLeitura | None
    colunas: dict[Coluna, int]
    bugs_abertos: int
    versoes: list[VersaoComponente] = Field(default_factory=list)
    sugestao_marco: SugestaoMarco | None = None


# Marcos


class MarcoCriar(BaseModel):
    """Novo marco."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    nome: Nome
    versao_alvo: Versao | None = None
    ordem: int | None = None
    versoes_componentes: dict[int, Versao] | None = None


class MarcoEditar(_Edicao):
    """Editar ou concluir um marco."""

    obrigatorios = frozenset({"nome", "ordem", "concluido", "atual"})
    nome: Nome | None = None
    versao_alvo: Versao | None = None
    ordem: int | None = None
    concluido: bool | None = None
    atual: bool | None = None
    versoes_componentes: dict[int, Versao] | None = None


# Cards


class CardCriar(BaseModel):
    """Novo card. Bugs com severidade e passos vão por /bugs."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    titulo: Titulo
    tipo: TipoCard = TipoCard.TAREFA
    descricao: str = ""
    marco_id: int | None = None
    componente_id: int | None = None
    coluna: Coluna = Coluna.TODO
    # Checklist opcional: até 7 passos de até 120 caracteres.
    passos: list[str] | None = Field(default=None, max_length=50)


class CardEditar(_Edicao):
    """Mover (coluna e posição) ou editar campos."""

    obrigatorios = frozenset(
        {"titulo", "tipo", "descricao", "coluna", "posicao", "changelog_dispensado"}
    )
    titulo: Titulo | None = None
    tipo: TipoCard | None = None
    descricao: str | None = None
    marco_id: int | None = None
    componente_id: int | None = None
    coluna: Coluna | None = None
    posicao: int | None = Field(default=None, ge=0)
    changelog_linha: str | None = None
    changelog_dispensado: bool | None = None
    # Motivo curto do "Sem entrada no CHANGELOG"; some quando a opção é desmarcada.
    changelog_dispensa_motivo: MotivoDispensa | None = None
    # Substitui a checklist (os passos que continuam iguais mantêm o "concluído").
    passos: list[str] | None = Field(default=None, max_length=50)


class PassoCardLeitura(_Leitura):
    """Item de checklist exibido na ordem do card."""

    texto: str
    concluido: bool


class CardLeitura(_Leitura):
    """Card."""

    id: int
    projeto_id: int
    numero: int
    marco_id: int | None
    componente_id: int | None = None
    tipo: TipoCard
    titulo: str
    descricao: str
    coluna: Coluna
    posicao: int
    autor: Ator
    agente_atual: Ator | None
    participantes: list[Ator] = Field(default_factory=list)
    nota_agente: str | None
    changelog_linha: str | None
    changelog_confirmado: bool
    changelog_dispensado: bool = False
    changelog_dispensa_motivo: str | None = None
    criado_em: datetime
    iniciado_em: datetime | None
    em_testes_em: datetime | None
    concluido_em: datetime | None
    reaberto_vezes: int
    passos: list[PassoCardLeitura] = Field(default_factory=list)
    # "Como testar" do último skyle_done e o motivo da última reabertura (fase 23).
    testar: list[str] = Field(default_factory=list)
    motivo_reabertura: str | None = None

    @field_validator("testar", mode="before")
    @classmethod
    def _testar_do_json(cls, valor):
        return _lista_do_json(valor)


# Bugs


class BugCriar(BaseModel):
    """Novo bug: cria o card (tipo bug, em "A fazer") e os detalhes."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    titulo: Titulo
    descricao: str = ""
    severidade: Severidade = Severidade.MEDIA
    passos: str = ""
    esperado: str = ""
    obtido: str = ""
    marco_id: int | None = None


class BugEditar(_Edicao):
    """Detalhes do bug. Para mover, use PATCH /api/cards/{id}."""

    obrigatorios = frozenset({"titulo", "severidade", "passos", "esperado", "obtido"})
    titulo: Titulo | None = None
    severidade: Severidade | None = None
    passos: str | None = None
    esperado: str | None = None
    obtido: str | None = None
    causa: str | None = None


class AnexoLeitura(_Leitura):
    """Anexo; o arquivo sai em GET /api/anexos/{id}."""

    id: int
    card_id: int
    mime: str
    criado_em: datetime


class BugLeitura(BaseModel):
    """Card do bug com os detalhes e os anexos."""

    card: CardLeitura
    severidade: Severidade
    passos: str
    esperado: str
    obtido: str
    causa: str | None
    anexos: list[AnexoLeitura]


# Eventos


class CommitResumo(BaseModel):
    """Commit ligado ao card, para a tela Revisar."""

    hash_curto: str
    titulo: str


class AguardandoLeitura(BaseModel):
    """Card em "Em testes", com o projeto, para "Aguardando você" e a tela Revisar.

    `commit` é o mais recente ligado ao card; `commits` traz todos, do mais novo
    para o mais antigo, e `anexos` as imagens coladas no card.
    """

    card: CardLeitura
    projeto_slug: str
    projeto_nome: str
    projeto_tipo: TipoProjeto | None = None
    marco_nome: str | None = None
    commit: CommitResumo | None = None
    commits: list[CommitResumo] = Field(default_factory=list)
    anexos: list[AnexoLeitura] = Field(default_factory=list)


MotivoRapido = Literal["nao_funciona", "visual_quebrado", "faltou_parte", "erro_console"]


class ReabrirCard(BaseModel):
    """Reabertura pela tela Revisar: os motivos rápidos e o texto vão para o card.

    Precisa de pelo menos um dos dois.
    """

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    motivos: list[MotivoRapido] = Field(default_factory=list, max_length=4)
    motivo: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""

    @model_validator(mode="after")
    def _algum_motivo(self) -> "ReabrirCard":
        if not self.motivos and not self.motivo:
            raise ValueError("informe o que não funcionou")
        return self


class DesfazerRevisao(BaseModel):
    """Desfazer da tela Revisar: volta os cards concluídos ou reabertos para "Em testes"."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    cards: list[int] = Field(min_length=1, max_length=500)


class DesfeitosEmLote(BaseModel):
    """Números dos cards que voltaram para "Em testes"."""

    devolvidos: list[int]


class ConcluirEmTestes(BaseModel):
    """"Concluir os N": os ids que a tela mostrou na confirmação."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    cards: list[int] = Field(min_length=1, max_length=500)


class ConclusaoEmLote(BaseModel):
    """Resultado do "Concluir os N"."""

    concluidos: list[int]


class VersaoRecente(BaseModel):
    """Versão publicada no período (tag nova ou seção nova do CHANGELOG)."""

    projeto_slug: str
    projeto_nome: str
    versao: str
    em: datetime


class EventoLeitura(_Leitura):
    """Evento da linha do tempo."""

    id: int
    projeto_id: int | None
    card_id: int | None
    ator: Ator
    tipo: str
    texto: str
    em: datetime


class EventoDoWorkspace(EventoLeitura):
    """Evento com o projeto, para o painel "Atividade" da home."""

    projeto_slug: str
    projeto_nome: str


# Pastas (adicionar projeto)


class PastaLeitura(BaseModel):
    """Subpasta da pasta raiz montada; `projeto` é o slug, se já cadastrada."""

    nome: str
    caminho: str
    git: bool
    projeto: str | None


class TrechoDaTrilha(BaseModel):
    """Um nível do caminho atual, para a navegação."""

    nome: str
    caminho: str


class ListagemPastas(BaseModel):
    """Conteúdo de uma pasta da raiz montada."""

    caminho: str
    caminho_host: str | None
    trilha: list[TrechoDaTrilha]
    pastas: list[PastaLeitura]
    somente_leitura: bool


class PedidoDeteccao(BaseModel):
    """Pasta a detectar, relativa à raiz montada."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    caminho: str


class DeteccaoPasta(Deteccao):
    """Detecção com os caminhos e o projeto já cadastrado na pasta, se houver."""

    caminho: str
    pasta_container: str
    pasta_host: str | None
    projeto: str | None
    somente_leitura: bool


# Letras, números, ponto, hífen, sublinhado e espaço; sem terminar em ponto ou espaço.
NomeDePasta = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9._ -]{0,78}[A-Za-z0-9_-])?$"
    ),
]


class PedidoGravacao(BaseModel):
    """Arquivos a gravar numa pasta. Com `nova_pasta`, cria `nova_pasta` dentro de
    `caminho`; com `simular`, só devolve o que seria gravado (e o conteúdo)."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    caminho: str
    slug: Slug
    nome: Nome
    arquivos: list[Arquivo] = []
    nova_pasta: NomeDePasta | None = None
    git_init: bool = False
    simular: bool = False
    # Multirepo (fase 15): grava o componente no .skyle.toml e no bloco do AGENTS.md.
    componente: NomeComponente | None = None
    modelo_pipeline: Literal["generico", "stawix-pipeline"] | None = None


class ArquivoGravado(BaseModel):
    """Resultado de um arquivo; `conteudo` só vem na simulação."""

    arquivo: Arquivo
    acao: str
    motivo: str
    conteudo: str | None = None


class ResultadoGravacao(BaseModel):
    """O que foi gravado e onde."""

    caminho: str
    pasta_container: str
    pasta_host: str | None
    git_iniciado: bool
    arquivos: list[ArquivoGravado]


class ChangelogLeitura(BaseModel):
    """CHANGELOG.md lido da pasta; sem pasta ou sem arquivo, `motivo` explica."""

    disponivel: bool
    motivo: str | None = None
    arquivo: str | None = None
    versoes: list[VersaoChangelog] = []
