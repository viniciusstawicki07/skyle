# SPDX-License-Identifier: AGPL-3.0-or-later
"""Estresse e volume do Skyle com dados sintéticos (fase 27).

Três comandos, todos fora da instalação de quem usa (pasta temporária e outra porta):

    # 1. Gera a pasta de dados: 50 projetos, 10 mil cards, 100 mil eventos, anexos e
    #    transcritos de uso do Claude Code somando os GB pedidos.
    python scripts/estresse.py gerar --dados <pasta> --anexos-gb 1.5 --transcritos-gb 1.5

    # 2. Mede as chamadas de cada tela num Skyle já rodando com essa pasta.
    python scripts/estresse.py medir --url http://127.0.0.1:<porta> --dados <pasta>

    # 3. Claude e Codex chamando o MCP ao mesmo tempo, centenas de vezes.
    python scripts/estresse.py mcp --url http://127.0.0.1:<porta> --dados <pasta> --ciclos 150

Rode com o Python do backend. Nenhum dado real entra: nomes, textos e imagens são gerados.
O token é lido da própria pasta de dados (tabela config) e nunca é impresso.
"""

# pylint: disable=too-many-locals,line-too-long,too-many-statements,consider-using-with,too-many-positional-arguments,too-many-arguments,redefined-outer-name

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import random
import sqlite3
import statistics
import sys
import threading
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

PROJETOS = 50
CARDS = 10_000
EVENTOS = 100_000
SEMENTE = 27
COLUNAS = ("todo", "doing", "testing", "done")
ATORES = ("voce", "claude", "codex")
TIPOS_EVENTO = ("card_criado", "card_movido", "card_em_testes", "card_concluido", "passo_concluido",
                "commit_ligado", "anexo_adicionado", "changelog_selo")
PALAVRAS = ("tela", "login", "carrinho", "pagamento", "relatório", "busca", "filtro", "exportar",
            "ilha", "marco", "agente", "cache", "fila", "notificação", "desempenho", "acessível")


def _frase(gerador: random.Random, palavras: int) -> str:
    return " ".join(gerador.choice(PALAVRAS) for _ in range(palavras)).capitalize()


# ---------- gerar ----------


def _iniciar_banco(dados: Path, fonte: Path) -> None:
    """Cria o banco pelas migrações do Skyle atual e aponta a fonte de uso do Claude."""
    from skyle.config import MODO_DESKTOP, Ambiente  # pylint: disable=import-outside-toplevel
    from skyle.config_desktop import PastasDesktop, gravar_pastas  # pylint: disable=import-outside-toplevel
    from skyle.db import criar_engine, migrar  # pylint: disable=import-outside-toplevel
    from skyle.seguranca import garantir_token  # pylint: disable=import-outside-toplevel
    from sqlmodel import Session  # pylint: disable=import-outside-toplevel

    dados.mkdir(parents=True, exist_ok=True)
    engine = criar_engine(Ambiente(data_dir=dados, static_dir=dados / "x", modo=MODO_DESKTOP))
    migrar(engine)
    with Session(engine) as sessao:
        garantir_token(sessao)
    engine.dispose()
    gravar_pastas(dados, PastasDesktop(fonte_claude=str(fonte)))


def _png_aleatorio(gerador: random.Random, lado: int) -> bytes:
    from PIL import Image  # pylint: disable=import-outside-toplevel

    bruto = gerador.randbytes(lado * lado * 3)
    saida = io.BytesIO()
    Image.frombytes("RGB", (lado, lado), bruto).save(saida, format="PNG", compress_level=1)
    return saida.getvalue()


def gerar(dados: Path, anexos_gb: float, transcritos_gb: float) -> None:
    """Pasta de dados completa para o estresse; a fonte do Claude fica em `<dados>/fonte-claude`."""
    gerador = random.Random(SEMENTE)
    fonte = dados / "fonte-claude"
    inicio = time.perf_counter()
    _iniciar_banco(dados, fonte)
    agora = datetime.now(UTC).replace(tzinfo=None)
    conexao = sqlite3.connect(dados / "skyle.db")
    conexao.execute("PRAGMA foreign_keys=ON")
    # Cache grande: com o padrão (2 MB), o índice de busca derrama páginas no WAL o tempo todo.
    conexao.execute("PRAGMA cache_size=-400000")
    cursor = conexao.cursor()
    workspaces = []
    for indice, (nome, cor) in enumerate((("Trabalho", "#2BB7A8"), ("Pessoal", "#86CF6E"),
                                          ("Estudos", "#F2B33D"), ("Clientes", "#E0645A"),
                                          ("Laboratório", "#7C6CF2"))):
        cursor.execute("INSERT INTO workspace (nome, cor, ordem, criado_em) VALUES (?, ?, ?, ?)",
                       (nome, cor, indice, agora))
        workspaces.append(cursor.lastrowid)
    colunas_projeto = {linha[1] for linha in cursor.execute("PRAGMA table_info(projeto)")}
    projetos = []
    for indice in range(PROJETOS):
        slug = f"projeto-sintetico-{indice + 1:02d}"
        valores = {
            "workspace_id": workspaces[indice % len(workspaces)], "slug": slug,
            "nome": f"Projeto sintético {indice + 1:02d}", "descricao": _frase(gerador, 12),
            "tipo": ("web", "mobile", "desktop", "reverse", "infra", "jogo")[indice % 6],
            "modo": "pasta", "pasta_host": f"C:/ProjetosSinteticos/{slug}",
            "pasta_container": f"C:/ProjetosSinteticos/{slug}", "versao": f"0.{indice}.0",
            "limite_em_andamento": 3, "visiveis_concluido": 5, "criado_em": agora - timedelta(days=200),
            "ultimo_numero_card": 0,
        }
        valores = {chave: valor for chave, valor in valores.items() if chave in colunas_projeto}
        cursor.execute(
            f"INSERT INTO projeto ({', '.join(valores)}) VALUES ({', '.join('?' * len(valores))})",  # nosec B608
            list(valores.values()),
        )
        projetos.append(cursor.lastrowid)
        cursor.execute("INSERT INTO marco (projeto_id, nome, versao_alvo, versoes_componentes, ordem, atual) "
                       "VALUES (?, ?, ?, '{}', 0, 1)", (cursor.lastrowid, f"Versão 0.{indice + 1}.0", f"0.{indice + 1}.0"))
    marcos = dict(cursor.execute("SELECT projeto_id, id FROM marco").fetchall())
    numero_por_projeto = dict.fromkeys(projetos, 0)
    cards = []
    for indice in range(CARDS):
        projeto = projetos[indice % PROJETOS]
        numero_por_projeto[projeto] += 1
        coluna = gerador.choices(COLUNAS, weights=(3, 1, 1, 6))[0]
        criado = agora - timedelta(days=gerador.uniform(0, 180))
        tipo = gerador.choices(("feature", "bug", "tarefa"), weights=(4, 2, 4))[0]
        cursor.execute(
            "INSERT INTO card (projeto_id, numero, marco_id, tipo, titulo, descricao, coluna, posicao, "
            "autor, agente_atual, nota_agente, changelog_linha, changelog_confirmado, changelog_dispensado, "
            "criado_em, iniciado_em, em_testes_em, concluido_em, reaberto_vezes, testar) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, 0, ?)",
            (projeto, numero_por_projeto[projeto], marcos[projeto] if gerador.random() < 0.4 else None,
             tipo, _frase(gerador, 5), _frase(gerador, 60), coluna, indice, gerador.choice(ATORES),
             gerador.choice(("claude", "codex", None)), _frase(gerador, 10) if coluna in ("testing", "done") else None,
             f"- {_frase(gerador, 8)} (#{numero_por_projeto[projeto]})." if coluna != "todo" else None,
             criado, criado + timedelta(hours=1) if coluna != "todo" else None,
             criado + timedelta(hours=5) if coluna in ("testing", "done") else None,
             criado + timedelta(days=1) if coluna == "done" else None,
             json.dumps([_frase(gerador, 4)]) if coluna == "testing" else "[]"),
        )
        cards.append((cursor.lastrowid, projeto))
        if tipo == "bug":
            cursor.execute("INSERT INTO bug (card_id, severidade, passos, esperado, obtido) VALUES (?, ?, ?, ?, ?)",
                           (cursor.lastrowid, gerador.choice(("alta", "media", "baixa")), _frase(gerador, 10),
                            _frase(gerador, 5), _frase(gerador, 5)))
        if indice % 4 == 0:
            cursor.executemany("INSERT INTO passo_card (card_id, ordem, texto, concluido) VALUES (?, ?, ?, ?)",
                               [(cursor.lastrowid, ordem, _frase(gerador, 4), ordem < 2) for ordem in range(4)])
    cursor.executemany("UPDATE projeto SET ultimo_numero_card = ? WHERE id = ?",
                       [(numero, projeto) for projeto, numero in numero_por_projeto.items()])
    eventos = []
    for indice in range(EVENTOS):
        card, projeto = cards[indice % CARDS]
        eventos.append((projeto, card, gerador.choice(ATORES), gerador.choice(TIPOS_EVENTO),
                        f"#{indice % 200} {_frase(gerador, 6)}", agora - timedelta(minutes=gerador.uniform(0, 260_000))))
    cursor.executemany("INSERT INTO evento (projeto_id, card_id, ator, tipo, texto, em) VALUES (?, ?, ?, ?, ?, ?)", eventos)
    conexao.commit()

    # Anexos: imagens de ruído (não comprimem), até somar o tamanho pedido.
    pasta_anexos = dados / "anexos"
    pasta_anexos.mkdir(exist_ok=True)
    total = 0
    alvo = int(anexos_gb * 1024**3)
    while total < alvo:
        conteudo = _png_aleatorio(gerador, gerador.choice((256, 512, 768)))
        nome = f"{uuid.UUID(int=gerador.getrandbits(128)).hex}.png"
        (pasta_anexos / nome).write_bytes(conteudo)
        total += len(conteudo)
        card, _ = gerador.choice(cards)
        cursor.execute("INSERT INTO anexo (card_id, arquivo, mime, criado_em) VALUES (?, ?, 'image/png', ?)",
                       (card, nome, agora))
    conexao.commit()
    conexao.close()
    print(f"banco e anexos: {time.perf_counter() - inicio:.0f} s, anexos {total / 1024**3:.2f} GB")
    _transcritos(fonte, gerador, int(transcritos_gb * 1024**3), agora)
    print(f"tudo gerado em {time.perf_counter() - inicio:.0f} s")


def _transcritos(fonte: Path, gerador: random.Random, alvo: int, agora: datetime) -> None:
    """Transcritos no formato do Claude Code: uma pasta por projeto, um .jsonl por sessão."""
    total = 0
    sessoes = 0
    enchimento = "x" * 600  # o texto da conversa: o Skyle nunca guarda, só pula
    while total < alvo:
        indice = sessoes % PROJETOS
        slug = f"projeto-sintetico-{indice + 1:02d}"
        pasta = fonte / f"C--ProjetosSinteticos-{slug}"
        pasta.mkdir(parents=True, exist_ok=True)
        sessao = str(uuid.UUID(int=gerador.getrandbits(128)))
        instante = agora - timedelta(days=gerador.uniform(0, 120))
        linhas = []
        for mensagem in range(gerador.randint(800, 2400)):
            instante += timedelta(seconds=gerador.uniform(2, 90))
            base = {"sessionId": sessao, "cwd": f"C:\\ProjetosSinteticos\\{slug}",
                    "timestamp": instante.isoformat() + "Z", "uuid": str(uuid.UUID(int=gerador.getrandbits(128)))}
            if mensagem % 3 == 0:
                linhas.append(base | {"type": "user", "message": {"role": "user", "content": enchimento}})
                continue
            linhas.append(base | {"type": "assistant", "message": {
                "id": f"msg_{sessao[:8]}_{mensagem}", "model": gerador.choice(("claude-sintetico-1", "claude-sintetico-2")),
                "role": "assistant", "content": [{"type": "text", "text": enchimento}],
                "usage": {"input_tokens": gerador.randint(1, 900), "cache_creation_input_tokens": gerador.randint(0, 3000),
                          "cache_read_input_tokens": gerador.randint(0, 90_000), "output_tokens": gerador.randint(1, 2000)}}})
        texto = "\n".join(json.dumps(linha, ensure_ascii=False) for linha in linhas) + "\n"
        (pasta / f"{sessao}.jsonl").write_text(texto, encoding="utf-8")
        total += len(texto.encode("utf-8"))
        sessoes += 1
    print(f"transcritos: {sessoes} sessões, {total / 1024**3:.2f} GB")


# ---------- medir ----------


def _token(dados: Path) -> str:
    conexao = sqlite3.connect(f"file:{(dados / 'skyle.db').as_posix()}?mode=ro", uri=True)
    try:
        return conexao.execute("SELECT valor FROM config WHERE chave = 'token'").fetchone()[0]
    finally:
        conexao.close()


def _get(url: str, token: str) -> tuple[float, int, int]:
    pedido = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    inicio = time.perf_counter()
    with urllib.request.urlopen(pedido, timeout=120) as resposta:  # nosec B310  # só 127.0.0.1
        corpo = resposta.read()
        return time.perf_counter() - inicio, resposta.status, len(corpo)


def _telas(url: str, token: str) -> dict[str, list[str]]:
    """As chamadas que cada tela faz ao abrir (como a interface, em paralelo)."""
    espaco = json.loads(urllib.request.urlopen(urllib.request.Request(  # nosec B310
        f"{url}/api/workspaces", headers={"Authorization": f"Bearer {token}"}), timeout=60).read())[0]["id"]
    slug = "projeto-sintetico-01"
    return {
        "Início": ["/api/workspaces", f"/api/projetos?workspace_id={espaco}", f"/api/workspaces/{espaco}/aguardando",
                   f"/api/workspaces/{espaco}/uso-semana", f"/api/workspaces/{espaco}/versoes-recentes?dias=7",
                   f"/api/workspaces/{espaco}/presencas", f"/api/workspaces/{espaco}/eventos?limite=20"],
        "Kanban": [f"/api/projetos/{slug}", f"/api/projetos/{slug}/cards"],
        "Revisar": [f"/api/workspaces/{espaco}/aguardando"],
        "Atividade": ["/api/atividade?semente_cursor=true", f"/api/atividade?workspace_id={espaco}&limite=50"],
        "Estatísticas (30 dias)": [f"/api/estatisticas-gerais?workspace_id={espaco}&dias=30"],
        "Estatísticas (desde o início)": [f"/api/estatisticas-gerais?workspace_id={espaco}&todo=true"],
        "Estatísticas do projeto": [f"/api/projetos/{slug}/estatisticas?dias=30"],
        "Busca": ["/api/busca?q=pagamento&limite=20"],
        "Ctrl+K": ["/api/busca?q=pag&limite=8", "/api/busca?q=paga&limite=8", "/api/busca?q=pagam&limite=8"],
    }


def medir(url: str, dados: Path, vezes: int) -> dict:
    """Mediana e p95 de cada tela: tempo de todas as chamadas dela em paralelo."""
    token = _token(dados)
    resultado = {}
    for tela, caminhos in _telas(url, token).items():
        tempos = []
        status = set()
        tamanho = 0
        with ThreadPoolExecutor(max_workers=len(caminhos)) as executor:
            for _ in range(vezes):
                inicio = time.perf_counter()
                respostas = list(executor.map(lambda caminho: _get(url + caminho, token), caminhos))
                tempos.append(time.perf_counter() - inicio)
                status |= {codigo for _, codigo, _ in respostas}
                tamanho = sum(bytes_ for _, _, bytes_ in respostas)
        tempos.sort()
        resultado[tela] = {"mediana_ms": round(statistics.median(tempos) * 1000),
                           "p95_ms": round(tempos[max(0, int(len(tempos) * 0.95) - 1)] * 1000),
                           "status": sorted(status), "kb": round(tamanho / 1024)}
        print(f"{tela:32} mediana {resultado[tela]['mediana_ms']:5d} ms  p95 {resultado[tela]['p95_ms']:5d} ms  "
              f"{resultado[tela]['kb']:6d} KB  {resultado[tela]['status']}")
    return resultado


# ---------- mcp ----------


async def _agente(url: str, token: str, cliente: str, ciclos: int, paralelos: int, erros: list, criados: list, rodada: str) -> None:
    from mcp import Client  # pylint: disable=import-outside-toplevel
    from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client  # pylint: disable=import-outside-toplevel
    from mcp.types import Implementation  # pylint: disable=import-outside-toplevel

    fila = asyncio.Queue()
    for indice in range(ciclos):
        fila.put_nowait(indice)

    async def trabalhador() -> None:
        http = create_mcp_http_client(headers={"Authorization": f"Bearer {token}"})
        async with http, Client(streamable_http_client(f"{url}/mcp", http_client=http),
                                client_info=Implementation(name=cliente, version="1.0")) as mcp:
            while not fila.empty():
                indice = fila.get_nowait()

                async def chamar(nome: str, **argumentos) -> str:
                    resultado = await mcp.call_tool(nome, argumentos)
                    texto = "".join(getattr(bloco, "text", "") for bloco in resultado.content)
                    if resultado.is_error:
                        erros.append(f"{cliente} {nome}: {texto[:160]}")
                    return texto

                slug = f"projeto-sintetico-{indice % PROJETOS + 1:02d}"
                texto = await chamar("skyle_start", projeto=slug, titulo=f"{cliente} ciclo {rodada} {indice}",
                                     passos=["Ler", "Fazer", "Testar"])
                if not texto.startswith("ok #"):
                    continue
                numero = int(texto.split("#")[1].split()[0])
                criados.append((slug, numero, cliente))
                for passo in (1, 2, 3):
                    await chamar("skyle_passo", projeto=slug, card=numero, n=passo)
                await chamar("skyle_done", projeto=slug, card=numero, resumo="Feito no estresse",
                             proximo="Conferir", changelog="", testar=["Abrir", "Conferir"])

    await asyncio.gather(*(trabalhador() for _ in range(paralelos)))


def mcp(url: str, dados: Path, ciclos: int, paralelos: int) -> dict:
    """Claude e Codex ao mesmo tempo; confere locks, perdas e duplicações no banco."""
    token = _token(dados)
    erros: list[str] = []
    criados: list[tuple[str, int, str]] = []
    rodada = uuid.uuid4().hex[:6]
    filtro = f"% ciclo {rodada} %"
    inicio = time.perf_counter()

    async def tudo():
        await asyncio.gather(_agente(url, token, "claude-code", ciclos, paralelos, erros, criados, rodada),
                             _agente(url, token, "codex", ciclos, paralelos, erros, criados, rodada))

    asyncio.run(tudo())
    duracao = time.perf_counter() - inicio
    conexao = sqlite3.connect(f"file:{(dados / 'skyle.db').as_posix()}?mode=ro", uri=True)
    try:
        duplicados = conexao.execute(
            "SELECT COUNT(*) FROM (SELECT projeto_id, numero FROM card GROUP BY 1, 2 HAVING COUNT(*) > 1)").fetchone()[0]
        estado = conexao.execute(
            "SELECT COUNT(*), SUM(coluna = 'testing') FROM card WHERE titulo LIKE ?", (filtro,)).fetchone()
        passos = conexao.execute(
            "SELECT COUNT(*), SUM(p.concluido) FROM passo_card p JOIN card c ON c.id = p.card_id "
            "WHERE c.titulo LIKE ?", (filtro,)).fetchone()
        eventos = dict(conexao.execute(
            "SELECT e.tipo, COUNT(*) FROM evento e JOIN card c ON c.id = e.card_id "
            "WHERE c.titulo LIKE ? GROUP BY e.tipo", (filtro,)).fetchall())
    finally:
        conexao.close()
    chamadas = len(criados) * 5
    resultado = {
        "ciclos_por_agente": ciclos, "paralelos_por_agente": paralelos, "chamadas": chamadas,
        "duracao_s": round(duracao, 1), "chamadas_por_s": round(chamadas / duracao, 1),
        "erros": len(erros), "locked": sum("locked" in erro for erro in erros),
        "cards_criados": estado[0], "em_testes": estado[1], "duplicados": duplicados,
        "passos": passos[0], "passos_concluidos": passos[1], "eventos": eventos,
        # Cada ciclo grava exatamente um evento de cada: nada perdido, nada duplicado.
        "eventos_conferem": eventos == {"card_criado": len(criados), "skyle_start": len(criados),
                                        "skyle_passo": 3 * len(criados), "skyle_done": len(criados)},
    }
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    for erro in erros[:10]:
        print("erro:", erro)
    return resultado


def main() -> int:
    """Escolhe o comando."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="comando", required=True)
    p_gerar = sub.add_parser("gerar")
    p_gerar.add_argument("--dados", type=Path, required=True)
    p_gerar.add_argument("--anexos-gb", type=float, default=1.5)
    p_gerar.add_argument("--transcritos-gb", type=float, default=1.5)
    p_medir = sub.add_parser("medir")
    p_medir.add_argument("--url", required=True)
    p_medir.add_argument("--dados", type=Path, required=True)
    p_medir.add_argument("--vezes", type=int, default=10)
    p_mcp = sub.add_parser("mcp")
    p_mcp.add_argument("--url", required=True)
    p_mcp.add_argument("--dados", type=Path, required=True)
    p_mcp.add_argument("--ciclos", type=int, default=150)
    p_mcp.add_argument("--paralelos", type=int, default=4)
    args = parser.parse_args()
    url = getattr(args, "url", None)
    if url is not None and not url.startswith(("http://127.0.0.1:", "http://localhost:")):
        raise SystemExit("use um Skyle local (127.0.0.1) numa porta de teste")
    if args.comando == "gerar":
        if (args.dados / "skyle.db").exists():
            raise SystemExit(f"{args.dados} já tem um banco; use uma pasta vazia")
        gerar(args.dados, args.anexos_gb, args.transcritos_gb)
    elif args.comando == "medir":
        medir(args.url, args.dados, args.vezes)
    else:
        mcp(args.url, args.dados, args.ciclos, args.paralelos)
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    threading.stack_size(4 * 1024 * 1024)
    sys.exit(main())
