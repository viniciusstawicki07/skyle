# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servidor MCP dos agentes em /mcp (seção 4 do HANDOFF).

Sete ferramentas com descrição curta e resposta enxuta, porque as definições
entram no contexto de toda sessão dos agentes. As regras ficam em
`skyle.servicos` e a leitura dos cards em `skyle.leitura_mcp`; aqui só se
identifica o agente e se formata a resposta.

Leitura (bug #84): `skyle_start` num card existente devolve descrição,
checklist e anexos; `skyle_card` e `skyle_anexo` leem sem efeitos colaterais.

Fase 23: `testar` opcional no `skyle_done` guarda o "Como testar" do card, que o
`skyle_card` devolve; o motivo de uma reabertura pela tela Revisar aparece no
`skyle_start` e no `skyle_card`.

Multirepo (fase 15): `componente` opcional no `skyle_start` e no `skyle_done` marca o
componente do card. Sem ele, o `skyle_done` procura a linha do CHANGELOG nos
componentes e marca o único que a traz.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp.types import CallToolResult, ImageContent, TextContent
from pydantic import ValidationError
from sqlalchemy import Engine
from sqlmodel import Session, select

from skyle import __version__
from skyle import componentes as comp
from skyle.caminhos import RaizMontada
from skyle.erros import mensagem_de_excecao, mensagem_de_validacao, uma_linha
from skyle.leitura_mcp import (
    AnexoRecusado,
    anexos_do_card,
    imagem_do_anexo,
    citacao_do_card,
    resumo_ao_iniciar,
    texto_do_card,
)
from skyle.models import Ator, Card, Config, Projeto, TipoCard
from skyle.servicos import (
    ErroDeRegra,
    concluir_passo,
    criar_card,
    entregar_card,
    iniciar_card,
    pegar_proximo_bug,
)
from skyle.sinais import SinaisAgentes
from skyle.verificador import componente_pela_entrada

# Só estes nomes viram ator. Nada que venha do cliente vira "voce".
AGENTES = {"claude": Ator.CLAUDE, "codex": Ator.CODEX, "antigravity": Ator.ANTIGRAVITY}
_TIPOS = {tipo.value: tipo for tipo in TipoCard}
_LIMITE_LINHA = 160
logger = logging.getLogger("skyle")

# Limites das entradas das ferramentas (caracteres). O título segue o da API.
LIMITES_TEXTO = {
    "projeto": 64,
    "titulo": 200,
    "agente": 64,
    "componente": 64,
    "tipo": 20,
    "resumo": 2000,
    "proximo": 2000,
    "changelog": 2000,
}
# Número de card e de passo: positivo e dentro do inteiro do SQLite.
MAIOR_NUMERO = 2**31 - 1


class ErroFerramenta(Exception):
    """Falha prevista; a mensagem vai ao agente como `erro: <mensagem>`."""


class ServidorSkyle(MCPServer):
    """MCPServer com erros de uma linha, em português.

    Argumento de tipo errado, ferramenta desconhecida e falha inesperada viram
    `erro: <motivo>`; o traceback de uma falha inesperada fica só no log do Skyle.
    """

    async def call_tool(self, name: str, arguments: dict[str, Any], context=None):
        try:
            return await super().call_tool(name, arguments, context)
        except UnexpectedToolError as erro:
            causa = erro.__cause__ or erro
            mensagem = mensagem_de_excecao(causa)
            if mensagem is None:
                logger.error("Ferramenta %r falhou", uma_linha(name)[:60], exc_info=causa)
                mensagem = "falha interna no Skyle; os detalhes ficaram no log"
            raise ToolError(f"erro: {mensagem}") from None
        except ToolError as erro:
            if isinstance(erro.__cause__, ValidationError):
                mensagem = mensagem_de_validacao(erro.__cause__.errors())
                raise ToolError(f"erro: {mensagem}") from None
            if self._tool_manager.get_tool(name) is None:
                nomes = ", ".join(sorted(t.name for t in self._tool_manager.list_tools()))
                raise ToolError(
                    f"erro: ferramenta {uma_linha(name)[:60]!r} não existe; use {nomes}"
                ) from None
            raise


def _caractere_ruim(caractere: str) -> bool:
    return caractere == "\0" or "\ud800" <= caractere <= "\udfff"


def validar_texto(nome: str, valor: str | None) -> None:
    """Limite de caracteres e nada de NUL ou surrogates soltos."""
    if valor is None:
        return
    limite = LIMITES_TEXTO.get(nome)
    if limite is not None and len(valor) > limite:
        raise ErroFerramenta(f"{nome} aceita no máximo {limite} caracteres")
    if any(_caractere_ruim(caractere) for caractere in valor):
        raise ErroFerramenta(f"{nome} tem caractere inválido")


def validar_numero(nome: str, valor: int | None) -> None:
    """Card e passo vão de 1 até o maior inteiro guardado."""
    if valor is None:
        return
    if valor < 1:
        raise ErroFerramenta(f"{nome} deve ser 1 ou maior")
    if valor > MAIOR_NUMERO:
        raise ErroFerramenta(f"{nome} acima do maior aceito ({MAIOR_NUMERO})")


def validar_lista(nome: str, itens: list[str] | None, maximo: int, limite: int) -> None:
    """Listas de frases (passos, testar): poucos itens, cada um curto e sem caractere ruim."""
    if itens is None:
        return
    if len(itens) > maximo:
        raise ErroFerramenta(f"{nome} aceita no máximo {maximo} itens")
    for item in itens:
        if len(item) > limite:
            raise ErroFerramenta(f"cada item de {nome} aceita no máximo {limite} caracteres")
        validar_texto(nome, item)


def validar_entradas(entradas: dict[str, Any]) -> None:
    """Confere cada argumento recebido pelo tipo: número, lista de frases ou texto."""
    for nome, valor in entradas.items():
        if isinstance(valor, bool):
            continue
        if isinstance(valor, int):
            validar_numero(nome, valor)
        elif isinstance(valor, list):
            validar_lista(nome, valor, 20, 500)
        elif isinstance(valor, str):
            validar_texto(nome, valor)


def agente_do_cliente(nome_cliente: str | None) -> Ator | None:
    """Agente reconhecido pelo nome do `clientInfo`; None quando não dá para saber."""
    nome = (nome_cliente or "").lower()
    for chave, ator in AGENTES.items():
        if chave in nome:
            return ator
    return None


def identificar_agente(
    nome_cliente: str | None, informado: str | None, sessao: Session | None = None
) -> Ator:
    """Agente pelo `clientInfo` do MCP; sem ele, pelo parâmetro `agente`."""
    ator = agente_do_cliente(nome_cliente)
    if ator is not None:
        return ator
    chave = (informado or nome_cliente or "").strip().lower()
    if sessao is not None and chave not in ("voce", "sistema"):
        cadastro = sessao.get(Config, f"agente.{chave}")
        if cadastro is not None:
            return Ator(chave)
    if informado:
        ator = AGENTES.get(informado.strip().lower())
        if ator is None:
            raise ErroFerramenta(
                f"agente {informado} desconhecido; use claude, codex ou antigravity"
            )
        return ator
    raise ErroFerramenta(
        "agente não identificado; informe agente=claude, agente=codex ou agente=antigravity"
    )


def nome_do_cliente(ctx: Context) -> str | None:
    """Nome do `clientInfo`: do handshake (2025) ou do `_meta` da requisição (2026)."""
    parametros = ctx.session.client_params
    if parametros is None or parametros.client_info is None:
        return None
    return parametros.client_info.name


def _linha(texto: str) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= _LIMITE_LINHA else texto[: _LIMITE_LINHA - 1] + "…"


def _resposta(conteudo: str | ImageContent, erro: bool = False) -> CallToolResult:
    if isinstance(conteudo, str):
        conteudo = TextContent(type="text", text=conteudo)
    return CallToolResult(content=[conteudo], is_error=erro)


def _linhas_cortadas(rotulo: str, texto: str) -> list[str]:
    """Até duas linhas de 160 caracteres, como os passos do `next_bug`."""
    linhas = [_linha(item) for item in texto.splitlines() if item.strip()][:2]
    if linhas:
        linhas[0] = _linha(f"{rotulo}: {linhas[0]}")
    return linhas


def _projeto(sessao: Session, slug: str) -> Projeto:
    projeto = sessao.exec(select(Projeto).where(Projeto.slug == slug)).first()
    if projeto is None:
        raise ErroFerramenta(f"projeto {slug} não existe")
    return projeto


def _card(sessao: Session, projeto: Projeto, numero: int) -> Card:
    card = sessao.exec(
        select(Card).where(Card.projeto_id == projeto.id, Card.numero == numero)
    ).first()
    if card is None:
        raise ErroFerramenta(f"card #{numero} não existe")
    return card


def _marcar_componente(sessao: Session, projeto: Projeto, card: Card, nome: str) -> None:
    """Marca o componente do card pelo nome (ou pelo nome da pasta do repositório)."""
    if not nome.strip():
        return
    componente = comp.por_nome(sessao, projeto.id, nome)
    if componente is None:
        nomes = ", ".join(item.nome for item in comp.listar(sessao, projeto.id))
        raise ErroFerramenta(f"componente {nome} não existe; use {nomes}")
    card.componente_id = componente.id
    sessao.add(card)


def _texto_obrigatorio(nome: str, valor: str) -> str:
    valor = valor.strip()
    if not valor:
        raise ErroFerramenta(f"{nome} vazio")
    return valor


# Mantenha os registros agrupados para expor um catálogo MCP coerente aos clientes.
def criar_servidor_mcp(  # pylint: disable=too-many-statements
    engine: Engine,
    sinais: SinaisAgentes | None = None,
    raiz: RaizMontada | None = None,
    pasta_anexos: Path | None = None,
) -> MCPServer:
    """Monta o servidor com as ferramentas ligadas ao banco do app.

    Toda chamada de ferramenta (já autenticada pelo token) de um cliente
    reconhecido pelo `clientInfo` conta como sinal de MCP do agente.
    `pasta_anexos` é onde ficam as imagens coladas nos cards.
    """
    servidor = ServidorSkyle("skyle", version=__version__)

    def executar(
        ctx: Context,
        agente: str,
        acao: Callable[[Session, Ator], str | ImageContent],
        **entradas: Any,
    ) -> CallToolResult:
        try:
            validar_entradas(entradas | {"agente": agente})
        except ErroFerramenta as erro:
            return _resposta(f"erro: {uma_linha(str(erro))}", erro=True)
        nome_cliente = nome_do_cliente(ctx)
        if sinais is not None and (do_cliente := agente_do_cliente(nome_cliente)) is not None:
            sinais.registrar(do_cliente, "mcp")
        try:
            with Session(engine) as sessao:
                ator = identificar_agente(nome_cliente, agente, sessao)
                texto = acao(sessao, ator)
                sessao.commit()
        except (ErroFerramenta, ErroDeRegra, AnexoRecusado) as erro:
            return _resposta(f"erro: {uma_linha(str(erro))}", erro=True)
        return _resposta(texto)

    @servidor.tool(
        description=(
            "Inicia ou cria card; devolve descrição, checklist e anexos. "
            "passos: até 7 frases, reinicia a checklist."
        ),
        structured_output=False,
    )
    def skyle_start(  # pylint: disable=too-many-arguments
        projeto: str,
        card: int | None = None,
        titulo: str = "",
        *,
        ctx: Context,
        agente: str = "",
        passos: list[str] | None = None,
        componente: str = "",
    ) -> CallToolResult:
        def acao(sessao: Session, ator: Ator) -> str:
            alvo_projeto = _projeto(sessao, projeto)
            if card is not None:
                alvo = _card(sessao, alvo_projeto, card)
            elif titulo.strip():
                alvo = criar_card(sessao, alvo_projeto, titulo.strip(), TipoCard.TAREFA, ator)
            else:
                raise ErroFerramenta("informe card ou titulo")
            _marcar_componente(sessao, alvo_projeto, alvo, componente)
            iniciar_card(sessao, alvo_projeto, alvo, ator, passos=passos)
            if card is None:
                citacao = citacao_do_card(sessao, alvo)
                return "; ".join(filter(None, [f"ok #{alvo.numero}", citacao]))
            sessao.flush()
            sessao.refresh(alvo)
            return resumo_ao_iniciar(sessao, alvo)

        return executar(
            ctx, agente, acao,
            projeto=projeto, card=card, titulo=titulo, passos=passos, componente=componente,
        )

    @servidor.tool(
        description="Conclui passo n (a partir de 1) e devolve o progresso atual.",
        structured_output=False,
    )
    def skyle_passo(
        projeto: str,
        card: int,
        n: int,
        ctx: Context,
        agente: str = "",
    ) -> CallToolResult:
        def acao(sessao: Session, ator: Ator) -> str:
            alvo_projeto = _projeto(sessao, projeto)
            alvo = _card(sessao, alvo_projeto, card)
            return concluir_passo(sessao, alvo_projeto, alvo, n, ator)

        return executar(ctx, agente, acao, projeto=projeto, card=card, n=n)

    @servidor.tool(
        description=(
            "Fim da tarefa: card para Em testes. resumo e proximo em 1 frase; "
            "changelog: linha do CHANGELOG; testar: até 5 passos."
        ),
        structured_output=False,
    )
    def skyle_done(  # pylint: disable=too-many-arguments
        projeto: str,
        card: int,
        resumo: str,
        proximo: str,
        *,
        ctx: Context,
        changelog: str = "",
        agente: str = "",
        componente: str = "",
        testar: list[str] | None = None,
    ) -> CallToolResult:
        def acao(sessao: Session, ator: Ator) -> str:
            alvo_projeto = _projeto(sessao, projeto)
            alvo = _card(sessao, alvo_projeto, card)
            linha = changelog.strip() or None
            entregar_card(
                sessao,
                alvo_projeto,
                alvo,
                ator,
                resumo=_texto_obrigatorio("resumo", resumo),
                proximo=_texto_obrigatorio("proximo", proximo),
                changelog=linha,
                testar=testar,
            )
            _marcar_componente(sessao, alvo_projeto, alvo, componente)
            if not componente.strip() and alvo.componente_id is None and linha:
                if comp.multirepo(sessao, alvo_projeto.id) and (
                    achado := componente_pela_entrada(alvo_projeto, alvo, raiz)
                ):
                    alvo.componente_id = achado.id
                    sessao.add(alvo)
            return f"ok #{alvo.numero}" + ("" if linha else " · sem entrada no CHANGELOG")

        return executar(
            ctx, agente, acao,
            projeto=projeto, card=card, resumo=resumo, proximo=proximo, changelog=changelog,
            componente=componente, testar=testar,
        )

    @servidor.tool(
        description="Pega o bug aberto mais grave e o move para Em andamento. Vazio se não houver.",
        structured_output=False,
    )
    def next_bug(projeto: str, ctx: Context, agente: str = "") -> CallToolResult:
        def acao(sessao: Session, ator: Ator) -> str:
            par = pegar_proximo_bug(sessao, _projeto(sessao, projeto), ator)
            if par is None:
                return ""
            card, bug = par
            passos = [_linha(p) for p in bug.passos.splitlines() if p.strip()][:2]
            linhas = [_linha(f"#{card.numero} {bug.severidade} · {card.titulo}"), *passos]
            linhas += _linhas_cortadas("esperado", bug.esperado)
            linhas += _linhas_cortadas("obtido", bug.obtido)
            if quantidade := len(anexos_do_card(sessao, card)):
                linhas.append(f"anexos: {quantidade} (skyle_anexo)")
            return "\n".join(linhas)

        return executar(ctx, agente, acao, projeto=projeto)

    @servidor.tool(
        description="Lê o card inteiro: campos do bug, checklist e anexos. Sem efeitos.",
        structured_output=False,
    )
    def skyle_card(projeto: str, card: int, ctx: Context, agente: str = "") -> CallToolResult:
        def acao(sessao: Session, _ator: Ator) -> str:
            alvo = _card(sessao, _projeto(sessao, projeto), card)
            return texto_do_card(sessao, alvo, pasta_anexos)

        return executar(ctx, agente, acao, projeto=projeto, card=card)

    @servidor.tool(
        description="Devolve o anexo n (a partir de 1) do card como imagem.",
        structured_output=False,
    )
    def skyle_anexo(
        projeto: str, card: int, n: int, ctx: Context, agente: str = ""
    ) -> CallToolResult:
        def acao(sessao: Session, _ator: Ator) -> ImageContent:
            alvo = _card(sessao, _projeto(sessao, projeto), card)
            anexos = anexos_do_card(sessao, alvo)
            if not 1 <= n <= len(anexos):
                raise ErroFerramenta(f"anexo {n} não existe no #{alvo.numero}")
            return imagem_do_anexo(anexos[n - 1], pasta_anexos)

        return executar(ctx, agente, acao, projeto=projeto, card=card, n=n)

    @servidor.tool(
        description="Cria card em A fazer. tipo: feature, bug ou tarefa.",
        structured_output=False,
    )
    def add_card(
        projeto: str,
        titulo: str,
        ctx: Context,
        tipo: str = "tarefa",
        agente: str = "",
    ) -> CallToolResult:
        def acao(sessao: Session, ator: Ator) -> str:
            tipo_card = _TIPOS.get(tipo.strip().lower())
            if tipo_card is None:
                raise ErroFerramenta(f"tipo {tipo} inválido; use feature, bug ou tarefa")
            alvo_projeto = _projeto(sessao, projeto)
            novo = criar_card(
                sessao, alvo_projeto, _texto_obrigatorio("titulo", titulo), tipo_card, ator
            )
            return f"ok #{novo.numero}"

        return executar(ctx, agente, acao, projeto=projeto, titulo=titulo, tipo=tipo)

    return servidor
