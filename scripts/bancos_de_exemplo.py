# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bancos de exemplo no formato de cada versão do Skyle (1.0.0 a 1.5.0), com dados sintéticos.

Para cada tag, extrai o backend daquela versão com `git archive` numa pasta temporária e
roda o próprio código dela (migrações, API e MCP) para criar um workspace, projetos, cards
em todas as colunas, bug, marco, checklist, anexo e chamadas de agente. Nada vem de dados
reais: nomes e textos são fictícios.

    python scripts/bancos_de_exemplo.py --saida /tmp/bancos            # todas as versões
    python scripts/bancos_de_exemplo.py --saida /tmp/bancos v1.2.0     # só uma

Rode com o Python do backend (as dependências das versões 1.x são as mesmas).
Cada banco fica em `<saida>/<versão>/skyle.db`, com a pasta `anexos/` ao lado.
"""

from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

RAIZ = Path(__file__).resolve().parent.parent
VERSOES = ("v1.0.0", "v1.1.0", "v1.2.0", "v1.3.0", "v1.3.1", "v1.4.0", "v1.5.0")

# Roda dentro do backend da versão antiga (PYTHONPATH aponta para ele).
POPULAR = r'''
import asyncio, io, json, sys
from pathlib import Path
from fastapi.testclient import TestClient
from PIL import Image
from mcp import Client
from mcp.types import Implementation
from skyle.app import criar_app
from skyle.config import Ambiente

dados = Path(sys.argv[1])
ambiente = Ambiente(data_dir=dados, static_dir=dados / "sem-interface", intervalo_git=0)
avisos = []

def conferir(resposta, rotulo):
    if resposta.status_code >= 300:
        avisos.append(f"{rotulo}: {resposta.status_code}")
    return resposta

def png():
    saida = io.BytesIO()
    Image.new("RGB", (6, 6), (43, 183, 168)).save(saida, format="PNG")
    return saida.getvalue()

with TestClient(criar_app(ambiente), base_url="http://127.0.0.1:8420") as cliente:
    cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
    espaco = conferir(cliente.post("/api/workspaces", json={"nome": "Exemplo", "cor": "#2BB7A8"}), "workspace").json()
    for indice, slug in enumerate(("loja-exemplo", "app-exemplo", "ideia-exemplo")):
        corpo = {"workspace_id": espaco["id"], "slug": slug, "nome": slug.replace("-", " ").title(),
                 "descricao": "Projeto fictício para testar migrações."}
        if slug == "ideia-exemplo":
            corpo["modo"] = "ideia"
        conferir(cliente.post("/api/projetos", json=corpo), f"projeto {slug}")
    marco = conferir(cliente.post("/api/projetos/loja-exemplo/marcos", json={"nome": "Versão 0.2.0", "versao_alvo": "0.2.0"}), "marco").json()
    ids = []
    for numero, (titulo, coluna) in enumerate([("Tela de login", "todo"), ("Carrinho", "doing"),
                                               ("Pagamento", "testing"), ("Cadastro", "done")], 1):
        card = conferir(cliente.post("/api/projetos/loja-exemplo/cards", json={
            "titulo": titulo, "descricao": f"Descrição fictícia {numero} — com acentuação e emoji 🚀.",
            "passos": ["Primeiro passo", "Segundo passo"]}), f"card {titulo}").json()
        ids.append(card["id"])
        if coluna != "todo":
            conferir(cliente.patch(f"/api/cards/{card['id']}", json={"coluna": coluna}), f"mover {titulo}")
    conferir(cliente.post("/api/projetos/loja-exemplo/bugs", json={
        "titulo": "Botão não responde", "severidade": "alta", "passos": "Abrir a tela\nClicar",
        "esperado": "Salvar", "obtido": "Nada"}), "bug")
    conferir(cliente.post(f"/api/cards/{ids[0]}/anexos", files={"arquivo": ("print.png", png(), "image/png")}), "anexo")

    async def agentes():
        for nome in ("claude-code", "codex"):
            async with Client(cliente.app.state.servidor_mcp,
                              client_info=Implementation(name=nome, version="1.0")) as mcp:
                inicio = await mcp.call_tool("skyle_start", {"projeto": "app-exemplo", "titulo": f"Tarefa do {nome}"})
                texto = "".join(getattr(bloco, "text", "") for bloco in inicio.content)
                if texto.startswith("ok #"):
                    numero = int(texto.split("#")[1].split()[0])
                    await mcp.call_tool("skyle_done", {"projeto": "app-exemplo", "card": numero,
                                                      "resumo": "Feito", "proximo": "Testar",
                                                      "changelog": "- Exemplo (#1)."})
                else:
                    avisos.append(f"mcp {nome}: {texto[:80]}")

    cliente.portal.call(agentes)
print(json.dumps({"avisos": avisos}, ensure_ascii=False))
'''


def extrair(tag: str, destino: Path) -> Path:
    """Backend da tag numa pasta, sem tocar no checkout atual."""
    bruto = subprocess.run(
        ["git", "archive", "--format=tar", tag, "backend/skyle"],
        cwd=RAIZ, check=True, capture_output=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(bruto)) as pacote:
        pacote.extractall(destino, filter="data")
    return destino / "backend"


def gerar(tag: str, saida: Path) -> list[str]:
    """Gera o banco da versão e devolve os avisos (chamadas que aquela versão recusou)."""
    pasta = saida / tag.removeprefix("v")
    if pasta.exists():
        raise SystemExit(f"{pasta} já existe; use uma pasta de saída vazia")
    with tempfile.TemporaryDirectory(prefix=f"skyle-{tag}-") as temporaria:
        backend = extrair(tag, Path(temporaria))
        ambiente = os.environ | {"PYTHONPATH": str(backend), "PYTHONIOENCODING": "utf-8"}
        for variavel in ("SKYLE_DATA_DIR", "SKYLE_PORT", "SKYLE_TOKEN"):
            ambiente.pop(variavel, None)
        feito = subprocess.run(
            [sys.executable, "-c", POPULAR, str(pasta)],
            cwd=temporaria, env=ambiente, capture_output=True, text=True, encoding="utf-8",
            check=False, timeout=600,
        )
    if feito.returncode != 0:
        raise SystemExit(f"{tag}: falhou\n{feito.stderr[-2000:]}")
    ultima = feito.stdout.strip().splitlines()[-1]
    return json.loads(ultima)["avisos"]


def main() -> int:
    """Gera os bancos pedidos (ou todos)."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--saida", type=Path, required=True)
    parser.add_argument("versoes", nargs="*", default=list(VERSOES))
    args = parser.parse_args()
    args.saida.mkdir(parents=True, exist_ok=True)
    for tag in args.versoes:
        avisos = gerar(tag, args.saida)
        print(f"{tag}: {args.saida / tag.removeprefix('v') / 'skyle.db'}"
              + (f" (recusou: {'; '.join(avisos)})" if avisos else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
