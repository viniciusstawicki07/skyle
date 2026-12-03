# SPDX-License-Identifier: AGPL-3.0-or-later
"""Operações de domínio usadas pela API e, na fase 3, pelo MCP.

Nenhuma função aqui faz commit: quem chama decide quando gravar.
"""

from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import update
from sqlmodel import Session, col, select

from skyle.models import (
    Ator,
    Bug,
    Card,
    Coluna,
    Evento,
    Marco,
    ModoProjeto,
    PassoCard,
    Projeto,
    Severidade,
    TipoCard,
    agora,
)
from skyle.regras import marco_atual as escolher_marco_atual

NOME_COLUNA = {
    Coluna.TODO: "A fazer",
    Coluna.DOING: "Em andamento",
    Coluna.TESTING: "Em testes",
    Coluna.DONE: "Concluído",
}

_MARCO_ATUAL = object()


class ErroDeRegra(Exception):
    """Ação que viola uma regra de negócio. A mensagem vai para quem chamou."""


class ConclusaoSoPeloUsuario(ErroDeRegra):
    """Só você conclui: agentes levam cards no máximo até "Em testes"."""


def exigir_ator_para_coluna(coluna: Coluna, ator: Ator) -> None:
    """Regra "só você conclui" (ESCOPO, princípios).

    Mover para "Concluído" é decisão humana. A API REST é a interface do
    usuário e passa sempre `Ator.VOCE`; o MCP (fase 3) passa o agente e,
    por esta regra, nunca consegue concluir um card.
    """
    if coluna == Coluna.DONE and ator != Ator.VOCE:
        raise ConclusaoSoPeloUsuario("só o usuário pode mover um card para Concluído")


def registrar_evento(
    sessao: Session,
    ator: Ator,
    tipo: str,
    texto: str,
    *,
    projeto: Projeto | None = None,
    card: Card | None = None,
) -> Evento:
    """Grava um evento e atualiza a última atividade do projeto."""
    evento = Evento(
        projeto_id=projeto.id if projeto else None,
        card_id=card.id if card else None,
        ator=ator,
        tipo=tipo,
        texto=texto,
    )
    if projeto is not None:
        projeto.ultima_atividade_em = evento.em
        sessao.add(projeto)
    sessao.add(evento)
    return evento


def proximo_numero_card(sessao: Session, projeto: Projeto) -> int:
    """Reserva o próximo número de card do projeto, de forma atômica.

    O UPDATE com RETURNING trava a escrita no SQLite, então dois cards
    criados ao mesmo tempo nunca recebem o mesmo número.
    """
    numero = sessao.exec(
        update(Projeto)
        .where(col(Projeto.id) == projeto.id)
        .values(ultimo_numero_card=col(Projeto.ultimo_numero_card) + 1)
        .returning(col(Projeto.ultimo_numero_card))
    ).scalar_one()
    sessao.expire(projeto, ["ultimo_numero_card"])
    return numero


def garantir_marco_atual(
    sessao: Session, projeto: Projeto, marco_id: int | None = None
) -> Marco | None:
    """Estabiliza o marco atual do projeto ou seleciona o id informado."""
    marcos = list(
        sessao.exec(
            select(Marco)
            .where(Marco.projeto_id == projeto.id)
            .order_by(col(Marco.ordem), col(Marco.id))
        )
    )
    if marco_id is not None:
        escolhido = next(
            (marco for marco in marcos if marco.id == marco_id and marco.concluido_em is None),
            None,
        )
        if escolhido is None:
            raise ErroDeRegra("o marco atual precisa estar aberto e pertencer ao projeto")
    else:
        escolhido = escolher_marco_atual(marcos)

    alterados = False
    for marco in marcos:
        if marco.atual and marco is not escolhido:
            marco.atual = False
            sessao.add(marco)
            alterados = True
    # Libera o índice único antes de marcar um novo atual, inclusive quando o id
    # novo é menor que o anterior e o ORM poderia atualizar os registros ao contrário.
    if alterados:
        sessao.flush()
    if escolhido is not None and not escolhido.atual:
        escolhido.atual = True
        sessao.add(escolhido)
        sessao.flush()
    return escolhido


def marco_atual_id(sessao: Session, projeto: Projeto) -> int | None:
    """Marco atual persistido; estabiliza o primeiro aberto em dados legados."""
    marco = garantir_marco_atual(sessao, projeto)
    return marco.id if marco is not None else None


def _cards_da_coluna(sessao: Session, projeto_id: int, coluna: Coluna) -> list[Card]:
    return list(
        sessao.exec(
            select(Card)
            .where(Card.projeto_id == projeto_id, Card.coluna == coluna)
            .order_by(col(Card.posicao), col(Card.numero))
        )
    )


def _carimbar_entrada(card: Card, coluna: Coluna, momento: datetime) -> None:
    """Grava o horário de entrada na coluna (base das estatísticas da v2)."""
    if coluna == Coluna.DOING:
        card.iniciado_em = momento
    elif coluna == Coluna.TESTING:
        card.em_testes_em = momento
    elif coluna == Coluna.DONE:
        card.concluido_em = momento


def criar_card(
    sessao: Session,
    projeto: Projeto,
    titulo: str,
    tipo: TipoCard,
    ator: Ator,
    *,
    descricao: str = "",
    marco_id: int | None | object = _MARCO_ATUAL,
    coluna: Coluna = Coluna.TODO,
) -> Card:
    """Cria o card no fim da coluna, com o próximo número do projeto."""
    if projeto.modo == ModoProjeto.IDEIA:
        raise ErroDeRegra("projeto em modo ideia não tem kanban")
    exigir_ator_para_coluna(coluna, ator)
    if marco_id is _MARCO_ATUAL:
        marco_id = marco_atual_id(sessao, projeto)
    posicao = len(_cards_da_coluna(sessao, projeto.id, coluna))
    card = Card(
        projeto_id=projeto.id,
        numero=proximo_numero_card(sessao, projeto),
        marco_id=marco_id,
        tipo=tipo,
        titulo=titulo,
        descricao=descricao,
        coluna=coluna,
        posicao=posicao,
        autor=ator,
    )
    _carimbar_entrada(card, coluna, card.criado_em)
    sessao.add(card)
    sessao.flush()
    if tipo == TipoCard.BUG:
        sessao.add(Bug(card_id=card.id))
    registrar_evento(
        sessao,
        ator,
        "card_criado",
        f"#{card.numero} criado: {titulo}",
        projeto=projeto,
        card=card,
    )
    return card


def mover_card(
    sessao: Session,
    projeto: Projeto,
    card: Card,
    coluna: Coluna,
    ator: Ator,
    *,
    posicao: int | None = None,
    evento: bool = True,
) -> None:
    """Move o card para a coluna e posição pedidas, reordenando as colunas.

    Sem posição, vai para o fim da coluna (ou fica onde está, se a coluna
    não muda). Voltar de "Em testes" ou "Concluído" para "A fazer" ou
    "Em andamento" conta como reabertura. Com `evento=False`, quem chama
    registra o próprio evento (as ferramentas do MCP fazem isso).
    """
    exigir_ator_para_coluna(coluna, ator)
    origem = card.coluna
    if origem == coluna and posicao is None:
        return
    destino = [c for c in _cards_da_coluna(sessao, projeto.id, coluna) if c.id != card.id]
    if origem != coluna:
        restantes = [
            c for c in _cards_da_coluna(sessao, projeto.id, origem) if c.id != card.id
        ]
        for indice, outro in enumerate(restantes):
            outro.posicao = indice
    alvo = len(destino) if posicao is None else max(0, min(posicao, len(destino)))
    destino.insert(alvo, card)
    for indice, item in enumerate(destino):
        item.posicao = indice
    if origem == coluna:
        return

    card.coluna = coluna
    momento = agora()
    _carimbar_entrada(card, coluna, momento)
    if origem == Coluna.DONE:
        card.concluido_em = None
    if origem in (Coluna.TESTING, Coluna.DONE) and coluna in (Coluna.TODO, Coluna.DOING):
        card.reaberto_vezes += 1
    if evento:
        registrar_evento(
            sessao,
            ator,
            "card_movido",
            f"#{card.numero} movido para {NOME_COLUNA[coluna]}",
            projeto=projeto,
            card=card,
        )


# Operações dos agentes (ferramentas do MCP). O ator é sempre o agente, então
# `exigir_ator_para_coluna` impede qualquer uma delas de concluir um card.

PESO_SEVERIDADE = {Severidade.ALTA: 0, Severidade.MEDIA: 1, Severidade.BAIXA: 2}


def iniciar_card(
    sessao: Session,
    projeto: Projeto,
    card: Card,
    ator: Ator,
    passos: list[str] | None = None,
) -> None:
    """`skyle_start`: card em "Em andamento", com o horário e o agente."""
    normalizados = validar_passos(passos) if passos is not None else None
    mover_card(sessao, projeto, card, Coluna.DOING, ator, evento=False)
    if normalizados is not None:
        substituir_passos(sessao, card, normalizados)
    card.iniciado_em = agora()
    card.agente_atual = ator
    sessao.add(card)
    registrar_evento(
        sessao, ator, "skyle_start", f"#{card.numero} em andamento", projeto=projeto, card=card
    )


def validar_passos(passos: list[str]) -> list[str]:
    """Normaliza uma checklist curta antes de qualquer alteração no card."""
    if len(passos) > 7:
        raise ErroDeRegra("a checklist aceita no máximo 7 passos")
    normalizados = []
    for indice, texto in enumerate(passos, start=1):
        if not isinstance(texto, str):
            raise ErroDeRegra(f"passo {indice} deve ser texto")
        texto = texto.strip()
        if not texto:
            raise ErroDeRegra(f"passo {indice} vazio")
        if len(texto) > 120:
            raise ErroDeRegra(f"passo {indice} excede 120 caracteres")
        normalizados.append(texto)
    return normalizados


def substituir_passos(sessao: Session, card: Card, passos: list[str]) -> None:
    """Reinicia a checklist com textos já validados; `[]` remove todos."""
    card.passos.clear()
    sessao.flush()
    card.passos.extend(
        PassoCard(ordem=ordem, texto=texto, concluido=False)
        for ordem, texto in enumerate(passos, start=1)
    )


def concluir_passo(
    sessao: Session, projeto: Projeto, card: Card, ordem: int, ator: Ator
) -> str:
    """Conclui um passo uma única vez e devolve o progresso atual."""
    if ordem < 1:
        raise ErroDeRegra("n deve ser 1 ou maior")
    passo = sessao.exec(
        select(PassoCard).where(PassoCard.card_id == card.id, PassoCard.ordem == ordem)
    ).first()
    if passo is None:
        raise ErroDeRegra(f"passo {ordem} não existe no card #{card.numero}")
    if not passo.concluido:
        passo.concluido = True
        sessao.add(passo)
        registrar_evento(
            sessao,
            ator,
            "skyle_passo",
            f"#{card.numero} passo {ordem} concluído",
            projeto=projeto,
            card=card,
        )
    passos = card.passos
    concluidos = sum(item.concluido for item in passos)
    return f"ok #{card.numero} {concluidos}/{len(passos)}"


def entregar_card(
    sessao: Session,
    projeto: Projeto,
    card: Card,
    ator: Ator,
    *,
    resumo: str,
    proximo: str,
    changelog: str | None,
    testar: list[str] | None = None,
) -> None:
    """`skyle_done`: card em "Em testes", "Onde parei", a linha do CHANGELOG e "Como testar".

    Sem `testar`, o card fica sem passos de teste (os de uma entrega anterior não
    valem para esta) e a tela Revisar mostra só o resumo.
    """
    passos_teste = validar_testar(testar) if testar is not None else []
    mover_card(sessao, projeto, card, Coluna.TESTING, ator, evento=False)
    for passo in card.passos:
        passo.concluido = True
        sessao.add(passo)
    momento = agora()
    card.em_testes_em = momento
    card.nota_agente = resumo
    card.testar = json.dumps(passos_teste, ensure_ascii=False)
    card.motivo_reabertura = None
    if changelog:
        card.changelog_linha = changelog
        card.changelog_confirmado = False
    projeto.onde_parei_resumo = resumo
    projeto.onde_parei_proximo = proximo
    projeto.onde_parei_autor = ator
    projeto.onde_parei_em = momento
    sessao.add_all([card, projeto])
    registrar_evento(
        sessao,
        ator,
        "skyle_done",
        f"#{card.numero} em testes: {resumo} Próximo: {proximo}",
        projeto=projeto,
        card=card,
    )


MAXIMO_TESTAR = 5
LIMITE_FRASE_TESTAR = 160


def validar_testar(passos: list[str]) -> list[str]:
    """Normaliza o "Como testar" do `skyle_done`: até 5 frases curtas, sem vazias."""
    if len(passos) > MAXIMO_TESTAR:
        raise ErroDeRegra(f"testar aceita no máximo {MAXIMO_TESTAR} passos")
    normalizados = []
    for indice, texto in enumerate(passos, start=1):
        if not isinstance(texto, str):
            raise ErroDeRegra(f"passo de teste {indice} deve ser texto")
        texto = " ".join(texto.split())
        if not texto:
            raise ErroDeRegra(f"passo de teste {indice} vazio")
        if len(texto) > LIMITE_FRASE_TESTAR:
            raise ErroDeRegra(
                f"passo de teste {indice} excede {LIMITE_FRASE_TESTAR} caracteres"
            )
        normalizados.append(texto)
    return normalizados


def passos_de_teste(card: Card) -> list[str]:
    """Lista gravada em `card.testar`; JSON inválido ou ausente vira lista vazia."""
    try:
        valor = json.loads(card.testar or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(valor, list):
        return []
    return [item for item in valor if isinstance(item, str) and item.strip()]


LIMITE_MOTIVO = 2000

# Motivos rápidos da tela Revisar, no texto que o agente lê no `skyle_start`.
MOTIVOS_RAPIDOS = {
    "nao_funciona": "Não funciona",
    "visual_quebrado": "Visual quebrado",
    "faltou_parte": "Faltou parte do pedido",
    "erro_console": "Erro no console",
}


def texto_da_reabertura(motivo: str, motivos: list[str] | tuple[str, ...] = ()) -> str:
    """Junta os motivos rápidos marcados (numa linha) e o texto livre, nessa ordem."""
    rotulos = []
    for codigo in motivos:
        if codigo not in MOTIVOS_RAPIDOS:
            raise ErroDeRegra(f"motivo rápido desconhecido: {codigo}")
        if MOTIVOS_RAPIDOS[codigo] not in rotulos:
            rotulos.append(MOTIVOS_RAPIDOS[codigo])
    partes = []
    if rotulos:
        partes.append("motivos: " + ", ".join(rotulos))
    if motivo.strip():
        partes.append(motivo.strip())
    return "\n".join(partes)


def reabrir_card(
    sessao: Session,
    projeto: Projeto,
    card: Card,
    motivo: str,
    *,
    ator: Ator = Ator.VOCE,
    motivos: list[str] | tuple[str, ...] = (),
) -> None:
    """Reabre um card em testes pela tela Revisar: volta para "A fazer" com o motivo.

    Os motivos rápidos marcados e o texto ficam no card até o próximo `skyle_done`;
    o agente lê os dois no `skyle_start`.
    """
    if len(motivo.strip()) > LIMITE_MOTIVO:
        raise ErroDeRegra(f"o motivo aceita no máximo {LIMITE_MOTIVO} caracteres")
    texto = texto_da_reabertura(motivo, motivos)
    if not texto:
        raise ErroDeRegra("informe o que não funcionou")
    if card.coluna != Coluna.TESTING:
        raise ErroDeRegra(f"o card #{card.numero} não está em testes")
    mover_card(sessao, projeto, card, Coluna.TODO, ator, evento=False)
    card.motivo_reabertura = texto
    sessao.add(card)
    registrar_evento(
        sessao,
        ator,
        "card_reaberto",
        f"#{card.numero} reaberto: {texto.replace(chr(10), '. ')[:300]}",
        projeto=projeto,
        card=card,
    )


def desfazer_revisao(sessao: Session, projeto: Projeto, ids: list[int]) -> list[Card]:
    """Desfazer da tela Revisar: devolve para "Em testes" os cards concluídos ou reabertos.

    Vale só para cards que saíram de "Em testes" pela própria revisão (o último evento do
    card é a conclusão ou a reabertura feita por você). O card volta com a data de
    entrada em testes de antes, sem motivo, sem contar a reabertura e sem os eventos da
    ação desfeita, como se ela não tivesse acontecido.
    """
    if not ids:
        return []
    cards = list(
        sessao.exec(
            select(Card).where(
                Card.projeto_id == projeto.id,
                col(Card.coluna).in_([Coluna.DONE, Coluna.TODO]),
                col(Card.id).in_(ids),
            ).order_by(col(Card.em_testes_em), col(Card.id))
        )
    )
    devolvidos = []
    for card in cards:
        ultimo = sessao.exec(
            select(Evento)
            .where(Evento.card_id == card.id)
            .order_by(col(Evento.em).desc(), col(Evento.id).desc())
            .limit(1)
        ).first()
        esperado = "card_movido" if card.coluna == Coluna.DONE else "card_reaberto"
        if (
            ultimo is None
            or ultimo.tipo != esperado
            or ultimo.ator != Ator.VOCE
            or card.em_testes_em is None
        ):
            continue
        entrada = card.em_testes_em
        reaberto = card.coluna == Coluna.TODO
        mover_card(sessao, projeto, card, Coluna.TESTING, Ator.VOCE, evento=False)
        card.em_testes_em = entrada
        card.motivo_reabertura = None
        if reaberto and card.reaberto_vezes > 0:
            card.reaberto_vezes -= 1
        sessao.delete(ultimo)
        sessao.add(card)
        devolvidos.append(card)
    return devolvidos


def concluir_em_testes(
    sessao: Session, projeto: Projeto, ids: list[int], ator: Ator = Ator.VOCE
) -> list[Card]:
    """Conclui de uma vez os cards indicados que ainda estão em testes no projeto.

    Recebe os ids que a tela mostrou na confirmação: um card que saiu de "Em testes"
    nesse meio-tempo fica de fora, e um card novo não entra sem ter sido mostrado.
    """
    if not ids:
        return []
    cards = list(
        sessao.exec(
            select(Card).where(
                Card.projeto_id == projeto.id,
                Card.coluna == Coluna.TESTING,
                col(Card.id).in_(ids),
            ).order_by(col(Card.em_testes_em), col(Card.id))
        )
    )
    for card in cards:
        mover_card(sessao, projeto, card, Coluna.DONE, ator)
        sessao.add(card)
    return cards


def pegar_proximo_bug(sessao: Session, projeto: Projeto, ator: Ator) -> tuple[Card, Bug] | None:
    """`next_bug`: bug em "A fazer" de maior severidade (empate: o mais antigo)."""
    pares = sessao.exec(
        select(Card, Bug)
        .join(Bug, col(Bug.card_id) == col(Card.id))
        .where(
            Card.projeto_id == projeto.id,
            Card.tipo == TipoCard.BUG,
            Card.coluna == Coluna.TODO,
        )
    ).all()
    if not pares:
        return None
    card, bug = min(
        pares,
        key=lambda par: (PESO_SEVERIDADE[par[1].severidade], par[0].criado_em, par[0].numero),
    )
    if card.marco_id is None:
        card.marco_id = marco_atual_id(sessao, projeto)
    mover_card(sessao, projeto, card, Coluna.DOING, ator, evento=False)
    card.iniciado_em = agora()
    card.agente_atual = ator
    sessao.add(card)
    registrar_evento(
        sessao, ator, "next_bug", f"#{card.numero} pego para correção", projeto=projeto, card=card
    )
    return card, bug
