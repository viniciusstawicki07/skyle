# SPDX-License-Identifier: AGPL-3.0-or-later
"""Motor de insights de uso (fase 14): regras no servidor, sem chamar IA e sem gastar tokens.

Roda junto com a coleta de tokens, sobre a janela dos últimos `JANELA_DIAS` dias, e usa
só números e metadados (as mesmas regras de privacidade da coleta). Cada regra devolve
achados com severidade, título, o número que disparou, uma frase explicando, uma ação
sugerida e um link para os dados. Os limiares abaixo são os padrões documentados; o
usuário pode ajustá-los nas Configurações (guardados em `config`, chave `CHAVE_LIMIARES`).

"Tokens" nas regras de card caro, uso sem card e fora dos projetos é a soma de entrada
nova, saída, cache lido e cache criado: serve só para proporções, nunca é exibida como
total. Contexto de uma chamada é entrada nova + cache lido + cache criado.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import mean, median

from sqlalchemy import Engine, func
from sqlmodel import Session, col, select

from skyle.custos import TabelaPrecos
from skyle.insights_base import (
    JANELA_DIAS,
    NOME_AGENTE,
    Achado,
    Contexto,
    dolares,
    porcento,
    tokens_curto,
)
from skyle.insights_tempo import (
    regra_card_lento,
    regra_comparacao,
    regra_espera_aprovacao,
    regra_ferramenta_lenta,
    regra_raciocinio_dominante,
)
from skyle.models import (
    Card,
    Coluna,
    Config,
    Insight,
    InsightIgnorado,
    Projeto,
    UsoFerramenta,
    UsoMensagem,
    UsoSessao,
    agora,
)
from skyle.sessoes import AGENTES, agregar_sessoes, contexto, limpar_ferramentas_antigas
from skyle.uso import hash_curto, normalizar

CHAVE_LIMIARES = "insights_limiares"
SEVERIDADES = ("info", "atencao", "alerta")
# "Entendi" volta a mostrar o insight quando a medida cresce mais que isto.
PIORA_PARA_REABRIR = 1.2


@dataclass(frozen=True)
class Limiar:
    """Um limiar ajustável: valor padrão, unidade e o que ele controla."""

    padrao: float
    unidade: str
    descricao: str


LIMIARES: dict[str, Limiar] = {
    "contexto_medio": Limiar(
        200_000, "tokens", "Contexto médio por chamada acima do qual o projeto e agente alertam"
    ),
    "contexto_min_chamadas": Limiar(20, "chamadas", "Mínimo de chamadas na semana para avaliar"),
    "loop_sequencia": Limiar(20, "chamadas", "Chamadas seguidas com saída quase nula"),
    "loop_saida_maxima": Limiar(30, "tokens", "Saída de até este tamanho conta como quase nula"),
    "loop_repeticoes": Limiar(12, "vezes", "Mesma ferramenta no mesmo arquivo dentro da janela"),
    "loop_janela_min": Limiar(10, "min", "Janela das repetições de ferramenta"),
    "card_caro_multiplo": Limiar(3, "×", "Múltiplo da mediana dos cards concluídos do projeto"),
    "card_caro_min_cards": Limiar(5, "cards", "Mínimo de cards concluídos com uso para comparar"),
    "queda_cache_pontos": Limiar(15, "p.p.", "Queda do acerto de cache contra as 4 semanas antes"),
    "queda_cache_min_chamadas": Limiar(50, "chamadas", "Mínimo de chamadas por semana comparada"),
    "faixa_longa_contexto": Limiar(272_000, "tokens", "Início da faixa longa da OpenAI"),
    "faixa_longa_pct": Limiar(5, "%", "Parte das chamadas do Codex na faixa longa para avisar"),
    "faixa_longa_pct_atencao": Limiar(20, "%", "Parte na faixa longa que vira atenção"),
    "sem_card_pct": Limiar(30, "%", "Parte dos tokens do projeto sem card"),
    "sem_card_pct_atencao": Limiar(50, "%", "Parte sem card que vira atenção"),
    "sem_card_min_chamadas": Limiar(50, "chamadas", "Mínimo de chamadas no projeto na semana"),
    "fora_pct": Limiar(10, "%", "Parte dos tokens da semana numa pasta não cadastrada"),
    "fora_min_chamadas": Limiar(100, "chamadas", "Mínimo de chamadas da pasta na semana"),
    "sessao_horas": Limiar(4, "h", "Sessão com mais tempo ativo que isto (sem pausas de 30 min)"),
    "sessao_chamadas": Limiar(300, "chamadas", "Chamadas seguidas sem compactação"),
    # Tempo das tarefas (fase 15).
    "card_lento_multiplo": Limiar(
        3, "×", "Tempo ativo do card acima deste múltiplo da mediana do projeto"
    ),
    "card_lento_min_cards": Limiar(5, "cards", "Mínimo de cards com tempo para comparar"),
    "tempo_min_minutos": Limiar(
        10, "min", "Tempo ativo mínimo do card para as regras de proporção do tempo"
    ),
    "raciocinio_pct": Limiar(60, "%", "Parte do tempo ativo com o modelo pensando"),
    "espera_aprovacao_pct": Limiar(15, "%", "Parte do tempo ativo esperando sua aprovação"),
    "ferramenta_lenta_pct": Limiar(25, "%", "Parte do tempo ativo de um card num só executável"),
    "comparacao_multiplo": Limiar(
        2, "×", "Um agente mais lento que o outro no mesmo tipo de card"
    ),
    "comparacao_min_cards": Limiar(3, "cards", "Mínimo de cards de cada agente por tipo"),
}


def carregar_limiares(sessao: Session) -> dict[str, float]:
    """Padrões com os ajustes salvos por cima."""
    valores = {chave: limiar.padrao for chave, limiar in LIMIARES.items()}
    salvo = sessao.get(Config, CHAVE_LIMIARES)
    if salvo:
        try:
            ajustes = json.loads(salvo.valor)
        except ValueError:
            ajustes = {}
        for chave, valor in ajustes.items() if isinstance(ajustes, dict) else ():
            if chave in valores and isinstance(valor, (int, float)) and valor > 0:
                valores[chave] = float(valor)
    return valores


def salvar_limiares(sessao: Session, ajustes: dict[str, float]) -> dict[str, float]:
    """Guarda só o que difere do padrão; valor igual ao padrão volta a seguir o padrão."""
    diferentes = {
        chave: valor for chave, valor in ajustes.items() if valor != LIMIARES[chave].padrao
    }
    salvo = sessao.get(Config, CHAVE_LIMIARES) or Config(chave=CHAVE_LIMIARES, valor="{}")
    salvo.valor = json.dumps(diferentes)
    sessao.add(salvo)
    sessao.commit()
    return carregar_limiares(sessao)


def _tamanho():
    return (
        func.coalesce(UsoMensagem.entrada, 0)
        + func.coalesce(UsoMensagem.cache_lido, 0)
        + func.coalesce(UsoMensagem.cache_criado, 0)
    )


def _tokens():
    return _tamanho() + func.coalesce(UsoMensagem.saida, 0)


def _na_janela(ctx: Contexto, desde: datetime | None = None) -> list:
    return [
        UsoMensagem.em >= (desde or ctx.desde),
        UsoMensagem.em < ctx.agora,
        col(UsoMensagem.agente).in_(AGENTES),
        col(UsoMensagem.entrada).is_not(None),
    ]


# ---------- Regras ----------


def regra_contexto_alto(ctx: Contexto) -> list[Achado]:
    """1. Contexto médio por chamada alto num projeto e agente."""
    limite = ctx.limiares["contexto_medio"]
    linhas = ctx.sessao.exec(
        select(UsoMensagem.projeto_id, UsoMensagem.agente, func.count(), func.avg(_tamanho()))
        .where(*_na_janela(ctx), col(UsoMensagem.projeto_id).is_not(None))
        .group_by(UsoMensagem.projeto_id, UsoMensagem.agente)
    ).all()
    achados = []
    for projeto_id, agente, chamadas, media in linhas:
        if chamadas < ctx.limiares["contexto_min_chamadas"] or media <= limite:
            continue
        achados.append(
            Achado(
                chave=f"contexto_alto:{projeto_id}:{agente}",
                tipo="contexto_alto",
                severidade="alerta" if media > limite * 1.5 else "atencao",
                titulo=f"Contexto alto no {NOME_AGENTE[agente]}",
                valor=f"{tokens_curto(media)} por chamada",
                medida=float(media),
                explicacao=(
                    f"Nos últimos {JANELA_DIAS} dias, as {chamadas} chamadas do "
                    f"{NOME_AGENTE[agente]} neste projeto levaram em média {tokens_curto(media)} "
                    f"de contexto, acima do limite de {tokens_curto(limite)}. Cada chamada relê "
                    "todo esse contexto."
                ),
                acao="Abra uma conversa nova por assunto e arquive a anterior ao terminar.",
                link=ctx.link_estatisticas(projeto_id),
                projeto_id=projeto_id,
                agente=agente,
            )
        )
    return achados


def _maior_repeticao(instantes: list[datetime], janela: timedelta) -> int:
    """Maior número de instantes dentro de uma janela deslizante."""
    maior = inicio = 0
    for fim, instante in enumerate(instantes):
        while instante - instantes[inicio] > janela:
            inicio += 1
        maior = max(maior, fim - inicio + 1)
    return maior


def regra_loop(ctx: Contexto) -> list[Achado]:  # pylint: disable=too-many-locals
    """2. Possível loop: saída quase nula seguida, ou a mesma ferramenta no mesmo arquivo."""
    sequencia = ctx.limiares["loop_sequencia"]
    repeticoes = ctx.limiares["loop_repeticoes"]
    motivos: dict[str, list[tuple[float, str]]] = defaultdict(list)
    sessoes = {
        s.sessao_hash: s
        for s in ctx.sessao.exec(select(UsoSessao).where(UsoSessao.fim_em >= ctx.desde))
    }
    for resumo in sessoes.values():
        if resumo.maior_sequencia_saida_baixa >= sequencia:
            motivos[resumo.sessao_hash].append(
                (
                    resumo.maior_sequencia_saida_baixa / sequencia,
                    f"{resumo.maior_sequencia_saida_baixa} chamadas seguidas com saída de até "
                    f"{ctx.limiares['loop_saida_maxima']:.0f} tokens",
                )
            )
    passos: dict[tuple[str, str, str], list[datetime]] = defaultdict(list)
    projetos_passo: dict[str, int | None] = {}
    agentes_passo: dict[str, str] = {}
    for passo in ctx.sessao.exec(
        select(UsoFerramenta)
        .where(UsoFerramenta.em >= ctx.desde, col(UsoFerramenta.arquivo).is_not(None))
        .order_by(col(UsoFerramenta.em))
    ):
        passos[(passo.sessao_hash, passo.ferramenta, passo.arquivo)].append(passo.em)
        projetos_passo.setdefault(passo.sessao_hash, passo.projeto_id)
        agentes_passo.setdefault(passo.sessao_hash, passo.agente)
    janela = timedelta(minutes=ctx.limiares["loop_janela_min"])
    for (sessao_hash, ferramenta, arquivo), instantes in passos.items():
        vezes = _maior_repeticao(instantes, janela)
        if vezes >= repeticoes:
            motivos[sessao_hash].append(
                (
                    vezes / repeticoes,
                    f"{ferramenta} em {arquivo} {vezes} vezes em "
                    f"{ctx.limiares['loop_janela_min']:.0f} min",
                )
            )
    achados = []
    for sessao_hash, lista in motivos.items():
        lista.sort(reverse=True)
        resumo = sessoes.get(sessao_hash)
        agente = resumo.agente if resumo else agentes_passo.get(sessao_hash)
        projeto_id = resumo.projeto_id if resumo else projetos_passo.get(sessao_hash)
        achados.append(
            Achado(
                chave=f"loop:{sessao_hash}",
                tipo="loop",
                severidade="alerta",
                titulo="Possível loop numa sessão",
                valor=lista[0][1],
                medida=lista[0][0],
                explicacao=(
                    f"A sessão {sessao_hash[:8]} do {NOME_AGENTE.get(agente or '', 'agente')} "
                    f"teve {'; '.join(texto for _, texto in lista)}. Pode ser um agente preso "
                    "repetindo a mesma tentativa."
                ),
                acao="Abra a sessão e confira se o agente travou; se sim, interrompa e reformule.",
                link={"tipo": "sessao", "sessao": sessao_hash},
                projeto_id=projeto_id,
                card_id=resumo.card_id if resumo else None,
                sessao_hash=sessao_hash,
                agente=agente,
            )
        )
    return achados


def regra_card_caro(ctx: Contexto) -> list[Achado]:  # pylint: disable=too-many-locals
    """3. Card acima de N× a mediana dos cards concluídos do projeto (com uso recente)."""
    multiplo = ctx.limiares["card_caro_multiplo"]
    linhas = ctx.sessao.exec(
        select(
            Card.id, Card.projeto_id, Card.numero, Card.titulo, Card.coluna,
            func.sum(_tokens()), func.max(UsoMensagem.em),
        )
        .join(Card, col(Card.id) == UsoMensagem.card_id)
        .where(col(UsoMensagem.agente).in_(AGENTES), col(UsoMensagem.entrada).is_not(None))
        .group_by(Card.id)
    ).all()
    por_projeto = defaultdict(list)
    for linha in linhas:
        por_projeto[linha[1]].append(linha)
    achados = []
    for projeto_id, cards in por_projeto.items():
        concluidos = [linha[5] for linha in cards if linha[4] == Coluna.DONE]
        if len(concluidos) < ctx.limiares["card_caro_min_cards"]:
            continue
        mediana = median(concluidos)
        for card_id, _, numero, titulo, _, tokens, ultimo in cards:
            ultimo = ultimo.replace(tzinfo=ctx.agora.tzinfo) if ultimo.tzinfo is None else ultimo
            if not mediana or tokens <= mediana * multiplo or ultimo < ctx.desde:
                continue
            vezes = tokens / mediana
            vezes_texto = f"{vezes:.1f}".replace(".", ",")
            achados.append(
                Achado(
                    chave=f"card_caro:{card_id}",
                    tipo="card_caro",
                    severidade="alerta" if vezes > multiplo * 2 else "atencao",
                    titulo=f"Card #{numero} caro",
                    valor=f"{vezes_texto}× a mediana",
                    medida=vezes,
                    explicacao=(
                        f"O card #{numero} ({titulo[:60]}) já usou {tokens_curto(tokens)} tokens, "
                        f"{vezes_texto}× a mediana de {tokens_curto(mediana)} dos "
                        f"{len(concluidos)} cards concluídos do projeto."
                    ),
                    acao="Divida o card em partes menores ou confira se a conversa ficou longa.",
                    link={"tipo": "card", "projeto": ctx.slugs.get(projeto_id), "card": card_id},
                    projeto_id=projeto_id,
                    card_id=card_id,
                )
            )
    return achados


def _taxa(cache_lido: int, entrada_total: int) -> float | None:
    return 100 * cache_lido / entrada_total if entrada_total else None


def regra_queda_cache(ctx: Contexto) -> list[Achado]:  # pylint: disable=too-many-locals
    """4. Acerto de cache da semana abaixo da média das 4 semanas anteriores."""
    minimo = ctx.limiares["queda_cache_min_chamadas"]
    inicio = ctx.agora - timedelta(days=JANELA_DIAS * 5)
    semanas: dict[tuple[int, str], dict[int, list[int]]] = defaultdict(
        lambda: defaultdict(lambda: [0, 0, 0])
    )
    modelos: dict[tuple[int, str], dict[int, set[str]]] = defaultdict(lambda: defaultdict(set))
    for projeto_id, agente, em, entrada, cache_lido, cache_criado, modelo in ctx.sessao.exec(
        select(
            UsoMensagem.projeto_id, UsoMensagem.agente, UsoMensagem.em, UsoMensagem.entrada,
            UsoMensagem.cache_lido, UsoMensagem.cache_criado, UsoMensagem.modelo,
        ).where(*_na_janela(ctx, inicio), col(UsoMensagem.projeto_id).is_not(None))
    ):
        indice = int((ctx.agora - em).total_seconds() // (JANELA_DIAS * 86_400))
        soma = semanas[(projeto_id, agente)][indice]
        soma[0] += 1
        soma[1] += cache_lido or 0
        soma[2] += contexto(entrada, cache_lido, cache_criado)
        if modelo:
            modelos[(projeto_id, agente)][indice].add(modelo)
    achados = []
    for (projeto_id, agente), por_semana in semanas.items():
        atual = por_semana.get(0)
        if not atual or atual[0] < minimo:
            continue
        anteriores = [
            _taxa(s[1], s[2]) for i, s in por_semana.items() if 1 <= i <= 4 and s[0] >= minimo
        ]
        anteriores = [taxa for taxa in anteriores if taxa is not None]
        taxa_atual = _taxa(atual[1], atual[2])
        if len(anteriores) < 2 or taxa_atual is None:
            continue
        queda = mean(anteriores) - taxa_atual
        if queda < ctx.limiares["queda_cache_pontos"]:
            continue
        antes = set().union(*(modelos[(projeto_id, agente)][i] for i in range(1, 5)))
        novos = sorted(modelos[(projeto_id, agente)][0] - antes)
        causa = (
            f" Modelo novo nesta semana: {', '.join(novos)}." if novos
            else " O modelo é o mesmo: confira mudanças nas instruções ou nas ferramentas."
        )
        achados.append(
            Achado(
                chave=f"queda_cache:{projeto_id}:{agente}",
                tipo="queda_cache",
                severidade="atencao",
                titulo=f"Queda de cache no {NOME_AGENTE[agente]}",
                valor=f"−{queda:.0f} pontos",
                medida=queda,
                explicacao=(
                    f"O acerto de cache da semana foi {porcento(taxa_atual)}, contra a média de "
                    f"{porcento(mean(anteriores))} nas {len(anteriores)} semanas anteriores."
                    + causa
                ),
                acao=(
                    "Mudanças de modelo, de instruções (AGENTS.md, CLAUDE.md) ou de ferramentas "
                    "(MCP) invalidam o cache; evite trocá-las no meio da conversa."
                ),
                link=ctx.link_estatisticas(projeto_id) | {"dias": 30},
                projeto_id=projeto_id,
                agente=agente,
            )
        )
    return achados


def _custo_extra_faixa(tabela: TabelaPrecos, modelo: str | None, tokens: dict, tamanho: int):
    """Diferença entre o custo na faixa longa e no preço base; None sem preço."""
    faixas = tabela.faixas.get(modelo or "", [])
    faixa = next((f.acima_de for f in faixas if tamanho > f.acima_de), 0)
    if not faixa:
        return 0.0
    longo = tabela.custo(modelo, faixa, tokens)
    base = tabela.custo(modelo, 0, tokens)
    return None if longo is None or base is None else longo - base


def regra_faixa_longa(ctx: Contexto) -> list[Achado]:  # pylint: disable=too-many-locals
    """5. Parte das chamadas do Codex acima da faixa longa e o custo extra equivalente."""
    limite = ctx.limiares["faixa_longa_contexto"]
    tabela = TabelaPrecos.carregar(ctx.sessao)
    grupos: dict[int | None, list] = defaultdict(lambda: [0, 0, 0.0, False])
    for projeto_id, modelo, entrada, saida, cache_lido, cache_criado in ctx.sessao.exec(
        select(
            UsoMensagem.projeto_id, UsoMensagem.modelo, UsoMensagem.entrada,
            UsoMensagem.saida, UsoMensagem.cache_lido, UsoMensagem.cache_criado,
        ).where(*_na_janela(ctx), UsoMensagem.agente == "codex")
    ):
        grupo = grupos[projeto_id]
        grupo[0] += 1
        tamanho = contexto(entrada, cache_lido, cache_criado)
        if tamanho <= limite:
            continue
        grupo[1] += 1
        tokens = {
            "entrada": entrada or 0, "saida": saida or 0,
            "cache_lido": cache_lido or 0, "cache_criado": cache_criado or 0,
        }
        extra = _custo_extra_faixa(tabela, modelo, tokens, tamanho)
        if extra is None:
            grupo[3] = True
        else:
            grupo[2] += extra
    achados = []
    for projeto_id, (chamadas, longas, extra, sem_preco) in grupos.items():
        pct = 100 * longas / chamadas if chamadas else 0
        if not longas or pct < ctx.limiares["faixa_longa_pct"]:
            continue
        custo = f" e custaram {dolares(extra)} a mais em preço equivalente de API" if extra else ""
        aviso = " (há modelo sem preço, fora da conta)" if sem_preco else ""
        achados.append(
            Achado(
                chave=f"faixa_longa:{projeto_id}",
                tipo="faixa_longa",
                severidade=(
                    "atencao" if pct >= ctx.limiares["faixa_longa_pct_atencao"] else "info"
                ),
                titulo="Codex na faixa longa da OpenAI",
                valor=f"{porcento(pct)} das chamadas",
                medida=pct,
                explicacao=(
                    f"{longas} das {chamadas} chamadas do Codex na semana passaram de "
                    f"{tokens_curto(limite)} tokens de contexto, onde a OpenAI cobra mais caro"
                    f"{custo}{aviso}."
                ),
                acao=(
                    "Compacte ou abra uma conversa nova antes de o contexto chegar à faixa longa."
                ),
                link=ctx.link_estatisticas(projeto_id),
                projeto_id=projeto_id,
                agente="codex",
            )
        )
    return achados


def regra_sem_card(ctx: Contexto) -> list[Achado]:
    """6. Parte dos tokens do projeto sem card."""
    linhas = ctx.sessao.exec(
        select(
            UsoMensagem.projeto_id,
            func.count(),
            func.sum(_tokens()),
            func.sum(func.iif(col(UsoMensagem.card_id).is_(None), _tokens(), 0)),
        )
        .where(*_na_janela(ctx), col(UsoMensagem.projeto_id).is_not(None))
        .group_by(UsoMensagem.projeto_id)
    ).all()
    achados = []
    for projeto_id, chamadas, total, sem_card in linhas:
        if chamadas < ctx.limiares["sem_card_min_chamadas"] or not total:
            continue
        pct = 100 * sem_card / total
        if pct <= ctx.limiares["sem_card_pct"]:
            continue
        achados.append(
            Achado(
                chave=f"sem_card:{projeto_id}",
                tipo="sem_card",
                severidade="atencao" if pct > ctx.limiares["sem_card_pct_atencao"] else "info",
                titulo="Uso sem card",
                valor=f"{porcento(pct)} dos tokens",
                medida=pct,
                explicacao=(
                    f"{porcento(pct)} dos tokens do projeto na semana não ficaram ligados a "
                    "nenhum card: o agente trabalhou fora de um skyle_start ou de uma presença "
                    "com card."
                ),
                acao="Peça ao agente para chamar o skyle_start no começo de cada tarefa.",
                link=ctx.link_estatisticas(projeto_id),
                projeto_id=projeto_id,
            )
        )
    return achados


def nome_da_pasta(cwd: str) -> str:
    """Só o nome da última pasta, nunca o caminho completo."""
    return normalizar(cwd).rsplit("/", 1)[-1][:80] or "(raiz)"


def regra_fora_dos_projetos(ctx: Contexto) -> list[Achado]:
    """7. Pasta de trabalho não cadastrada com muito uso."""
    total = ctx.sessao.exec(select(func.sum(_tokens())).where(*_na_janela(ctx))).one() or 0
    if not total:
        return []
    pastas: dict[str, list] = defaultdict(lambda: [0, 0, ""])
    for cwd, chamadas, tokens in ctx.sessao.exec(
        select(UsoMensagem.cwd, func.count(), func.sum(_tokens()))
        .where(
            *_na_janela(ctx),
            col(UsoMensagem.projeto_id).is_(None),
            col(UsoMensagem.cwd).is_not(None),
        )
        .group_by(UsoMensagem.cwd)
    ):
        chave = normalizar(cwd)
        pastas[chave][0] += chamadas
        pastas[chave][1] += tokens or 0
        pastas[chave][2] = nome_da_pasta(cwd)
    achados = []
    for chave, (chamadas, tokens, nome) in pastas.items():
        pct = 100 * tokens / total
        if chamadas < ctx.limiares["fora_min_chamadas"] or pct < ctx.limiares["fora_pct"]:
            continue
        achados.append(
            Achado(
                chave=f"fora:{hash_curto(chave)[:32]}",
                tipo="fora_dos_projetos",
                severidade="info",
                titulo=f"Pasta “{nome}” fora dos projetos",
                valor=f"{porcento(pct)} dos tokens",
                medida=pct,
                explicacao=(
                    f"A pasta “{nome}” teve {chamadas} chamadas e {porcento(pct)} dos tokens da "
                    "semana, mas não é de nenhum projeto cadastrado: esse uso não aparece nas "
                    "estatísticas de projeto."
                ),
                acao="Cadastre a pasta como projeto para acompanhar o uso dela.",
                link={"tipo": "adicionar_projeto"},
            )
        )
    return achados


def regra_sessao_longa(ctx: Contexto) -> list[Achado]:
    """8. Sessão com muito tempo ativo ou com muitas chamadas sem compactação."""
    horas = ctx.limiares["sessao_horas"]
    chamadas = ctx.limiares["sessao_chamadas"]
    achados = []
    for resumo in ctx.sessao.exec(select(UsoSessao).where(UsoSessao.fim_em >= ctx.desde)):
        # Tempo ativo, sem as pausas: uma conversa retomada dias depois não "dura" dias.
        duracao = resumo.minutos_ativos / 60
        longa = duracao > horas
        sem_compactar = resumo.maior_trecho_sem_compactacao > chamadas
        if not (longa or sem_compactar):
            continue
        partes = []
        if longa:
            partes.append(f"{duracao:.1f} h de trabalho ativo".replace(".", ","))
        if sem_compactar:
            partes.append(
                f"{resumo.maior_trecho_sem_compactacao} chamadas seguidas sem compactação"
            )
        achados.append(
            Achado(
                chave=f"sessao_longa:{resumo.sessao_hash}",
                tipo="sessao_longa",
                severidade="atencao" if longa and sem_compactar else "info",
                titulo="Sessão muito longa",
                valor=(
                    f"{duracao:.1f} h".replace(".", ",") if longa
                    else f"{resumo.maior_trecho_sem_compactacao} chamadas"
                ),
                medida=max(duracao / horas, resumo.maior_trecho_sem_compactacao / chamadas),
                explicacao=(
                    f"A sessão {resumo.sessao_hash[:8]} do "
                    f"{NOME_AGENTE.get(resumo.agente, resumo.agente)} teve {' e '.join(partes)}. "
                    "Conversas longas acumulam contexto e cada chamada fica mais cara."
                ),
                acao="Abra uma conversa nova por assunto e arquive a anterior ao terminar.",
                link={"tipo": "sessao", "sessao": resumo.sessao_hash},
                projeto_id=resumo.projeto_id,
                card_id=resumo.card_id,
                sessao_hash=resumo.sessao_hash,
                agente=resumo.agente,
            )
        )
    return achados


REGRAS = (
    regra_contexto_alto,
    regra_loop,
    regra_card_caro,
    regra_queda_cache,
    regra_faixa_longa,
    regra_sem_card,
    regra_fora_dos_projetos,
    regra_sessao_longa,
    regra_card_lento,
    regra_raciocinio_dominante,
    regra_espera_aprovacao,
    regra_ferramenta_lenta,
    regra_comparacao,
)
TIPOS = (
    "contexto_alto",
    "loop",
    "card_caro",
    "queda_cache",
    "faixa_longa",
    "sem_card",
    "fora_dos_projetos",
    "sessao_longa",
    "card_lento",
    "raciocinio_dominante",
    "espera_aprovacao",
    "ferramenta_lenta",
    "comparacao",
)


# ---------- Gravação e visibilidade ----------


def ignorados(sessao: Session) -> set[tuple[int | None, str]]:
    """(projeto, tipo) que o usuário mandou ignorar."""
    return {(i.projeto_id, i.tipo) for i in sessao.exec(select(InsightIgnorado))}


def calcular(sessao: Session, instante: datetime | None = None) -> list[Achado]:
    """Roda as regras sobre os dados já agregados, sem gravar."""
    ctx = Contexto(
        sessao=sessao,
        limiares=carregar_limiares(sessao),
        agora=instante or agora(),
        slugs={p.id: p.slug for p in sessao.exec(select(Projeto))},
    )
    fora = ignorados(sessao)
    return [
        achado
        for regra in REGRAS
        for achado in regra(ctx)
        if (achado.projeto_id, achado.tipo) not in fora
    ]


def recalcular(
    sessao: Session, instante: datetime | None = None, tudo: bool = False
) -> list[Achado]:
    """Atualiza os resumos de sessão e grava os insights da rodada; os outros ficam inativos."""
    limiares = carregar_limiares(sessao)
    agregar_sessoes(sessao, int(limiares["loop_saida_maxima"]), tudo=tudo)
    limpar_ferramentas_antigas(sessao)
    achados = calcular(sessao, instante)
    momento = agora()
    existentes = {i.chave: i for i in sessao.exec(select(Insight))}
    vistos = set()
    for achado in achados:
        vistos.add(achado.chave)
        insight = existentes.get(achado.chave)
        if insight is None:
            insight = Insight(chave=achado.chave, explicacao="", acao="", detectado_em=momento)
        elif not insight.ativo:
            insight.detectado_em = momento
        for campo in (
            "tipo", "severidade", "titulo", "valor", "medida", "explicacao", "acao",
            "projeto_id", "card_id", "sessao_hash", "agente",
        ):
            setattr(insight, campo, getattr(achado, campo))
        insight.link = json.dumps(achado.link)
        insight.ativo = True
        insight.atualizado_em = momento
        sessao.add(insight)
    for chave, insight in existentes.items():
        if chave not in vistos and insight.ativo:
            insight.ativo = False
            insight.atualizado_em = momento
            sessao.add(insight)
    sessao.commit()
    return achados


def recalcular_no_banco(engine: Engine) -> int:
    """Rodada completa numa sessão própria (usada depois de cada coleta)."""
    with Session(engine) as sessao:
        return len(recalcular(sessao))


def visivel(insight: Insight) -> bool:
    """Ativo e não "entendido", ou entendido mas a condição piorou desde então."""
    if not insight.ativo:
        return False
    if insight.entendido_medida is None:
        return True
    piorou = insight.medida > insight.entendido_medida * PIORA_PARA_REABRIR
    subiu = SEVERIDADES.index(insight.severidade) > SEVERIDADES.index(
        insight.entendido_severidade or "info"
    )
    return piorou or subiu


def ordenar(insights: list[Insight]) -> list[Insight]:
    """Alerta, atenção e info; dentro de cada um, o mais recente primeiro."""
    return sorted(
        insights,
        key=lambda i: (-SEVERIDADES.index(i.severidade), -i.detectado_em.timestamp(), i.id or 0),
    )
