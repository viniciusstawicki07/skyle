# SPDX-License-Identifier: AGPL-3.0-or-later
"""Teste de longa duração (soak) do Skyle desktop, numa cópia de teste.

Abre o executável (ou `python -m skyle.desktop`) com uma pasta de dados temporária e uma
porta livre diferente da 8420, simula atividade (agentes pelo MCP, hooks de presença, telas
da interface pela API e transcritos novos para a coleta de uso) e grava, a cada minuto,
CPU, memória, handles e threads do processo e dos filhos (o WebView2). No fim, fecha só o
processo que abriu (pelo PID) e diz se há sinal de vazamento.

    python scripts/soak.py --horas 2
    python scripts/soak.py --horas 24 --exe dist/desktop/Skyle/Skyle.exe --dados <cópia>

Por padrão, os cards que os agentes simulados entregam são apagados a cada rodada, para os
dados não crescerem; com `--acumular`, ficam (útil para ver o efeito do volume crescendo).

Sem `--dados`, começa de uma pasta vazia. Com `--dados`, usa uma CÓPIA da pasta indicada
(nunca a original). O relatório e o CSV ficam em `--saida` (padrão: pasta temporária).
Nada aqui usa PowerShell; o processo é achado só pelo PID que este script abriu.
"""

# pylint: disable=too-many-locals,too-many-statements,line-too-long,consider-using-with

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import random
import shutil
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psutil

RAIZ = Path(__file__).resolve().parent.parent
EXE_PADRAO = RAIZ / "dist" / "desktop" / "Skyle" / ("Skyle.exe" if os.name == "nt" else "Skyle")
PORTA_INSTALADA = 8420
# Limites do veredito, medidos na segunda metade (depois do aquecimento).
LIMITE_MB_POR_HORA = 20.0
LIMITE_HANDLES_POR_HORA = 100.0
LIMITE_THREADS_POR_HORA = 10.0


def porta_livre() -> int:
    """Porta aleatória livre em 127.0.0.1, nunca a do Skyle instalado."""
    while True:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            porta = sock.getsockname()[1]
        if porta != PORTA_INSTALADA:
            return porta


def _arvore(pid: int) -> list[psutil.Process]:
    try:
        raiz = psutil.Process(pid)
        return [raiz, *raiz.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []


def amostra(pid: int, cpu_anterior: dict) -> dict:
    """CPU (% de um núcleo desde a última amostra), memória, handles e threads da árvore."""
    total = {"rss_mb": 0.0, "privada_mb": 0.0, "handles": 0, "threads": 0, "processos": 0, "cpu": 0.0}
    agora = time.monotonic()
    for processo in _arvore(pid):
        try:
            with processo.oneshot():
                memoria = processo.memory_info()
                total["rss_mb"] += memoria.rss / 1024**2
                total["privada_mb"] += getattr(memoria, "private", memoria.rss) / 1024**2
                total["handles"] += processo.num_handles() if os.name == "nt" else processo.num_fds()
                total["threads"] += processo.num_threads()
                tempos = processo.cpu_times()
                usado = tempos.user + tempos.system
                antes = cpu_anterior.get(processo.pid)
                if antes is not None:
                    total["cpu"] += (usado - antes[0]) / max(agora - antes[1], 1e-6) * 100
                cpu_anterior[processo.pid] = (usado, agora)
                total["processos"] += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return {chave: round(valor, 1) if isinstance(valor, float) else valor for chave, valor in total.items()}


def _token(dados: Path) -> str | None:
    try:
        conexao = sqlite3.connect(f"file:{(dados / 'skyle.db').as_posix()}?mode=ro", uri=True)
        try:
            linha = conexao.execute("SELECT valor FROM config WHERE chave = 'token'").fetchone()
        finally:
            conexao.close()
    except sqlite3.Error:
        return None
    return linha[0] if linha else None


def _pedir(url: str, token: str, metodo: str = "GET", corpo: dict | None = None) -> int:
    dados = json.dumps(corpo).encode() if corpo is not None else None
    pedido = urllib.request.Request(url, data=dados, method=metodo, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as resposta:  # nosec B310  # só 127.0.0.1
            resposta.read()
            return resposta.status
    except urllib.error.HTTPError as erro:
        return erro.code


class Atividade(threading.Thread):
    """Uso simulado: agentes, hooks, telas e transcritos, a cada poucos segundos."""

    def __init__(self, url: str, dados: Path, fonte: Path, parar: threading.Event,
                 acumular: bool = False, com_avisos: bool = False) -> None:
        super().__init__(daemon=True, name="soak-atividade")
        self.url, self.dados, self.fonte, self.parar = url, dados, fonte, parar
        # Sem acumular, os cards entregues são apagados: os dados ficam do mesmo tamanho e
        # o que crescer na memória é vazamento, não a lista de cards crescendo.
        self.acumular = acumular
        self.com_avisos = com_avisos
        self.contagem = {"mcp": 0, "telas": 0, "hooks": 0, "transcritos": 0, "erros": 0}
        self.gerador = random.Random(27)

    def run(self) -> None:
        token = None
        while token is None and not self.parar.is_set():
            token = _token(self.dados)
            time.sleep(1)
        if token is None:
            return
        self._preparar(token)
        laco = asyncio.new_event_loop()
        try:
            while not self.parar.is_set():
                try:
                    laco.run_until_complete(self._agentes(token))
                    self._telas(token)
                    self._hooks(token)
                    if not self.acumular:
                        self._limpar(token)
                    if self.gerador.random() < 0.2:
                        self._transcrito()
                except Exception as erro:  # pylint: disable=broad-exception-caught  # segue simulando
                    self.contagem["erros"] += 1
                    print(f"atividade: {type(erro).__name__}: {str(erro)[:120]}", flush=True)
                self.parar.wait(self.gerador.uniform(3, 8))
        finally:
            laco.close()

    def _preparar(self, token: str) -> None:
        if not self.com_avisos:
            # Sem avisos nativos: a cópia de teste não mostra toasts na tela de quem usa nem
            # registra o nome dos avisos no Windows, que é o mesmo do Skyle instalado.
            _pedir(f"{self.url}/api/avisos", token, "PUT", {"ligado": False})
        if _pedir(f"{self.url}/api/projetos/soak-exemplo", token) == 200:
            return
        espacos = json.loads(urllib.request.urlopen(urllib.request.Request(  # nosec B310
            f"{self.url}/api/workspaces", headers={"Authorization": f"Bearer {token}"}), timeout=60).read())
        if not espacos:
            _pedir(f"{self.url}/api/workspaces", token, "POST", {"nome": "Soak", "cor": "#2BB7A8"})
            espacos = json.loads(urllib.request.urlopen(urllib.request.Request(  # nosec B310
                f"{self.url}/api/workspaces", headers={"Authorization": f"Bearer {token}"}), timeout=60).read())
        _pedir(f"{self.url}/api/projetos", token, "POST", {
            "workspace_id": espacos[0]["id"], "slug": "soak-exemplo", "nome": "Soak exemplo",
            "pasta_host": "C:/ProjetosSinteticos/soak-exemplo"})

    async def _agentes(self, token: str) -> None:
        from mcp import Client  # pylint: disable=import-outside-toplevel
        from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client  # pylint: disable=import-outside-toplevel
        from mcp.types import Implementation  # pylint: disable=import-outside-toplevel

        nome = self.gerador.choice(("claude-code", "codex"))
        http = create_mcp_http_client(headers={"Authorization": f"Bearer {token}"})
        async with http, Client(streamable_http_client(f"{self.url}/mcp", http_client=http),
                                client_info=Implementation(name=nome, version="1.0")) as mcp:
            resultado = await mcp.call_tool("skyle_start", {"projeto": "soak-exemplo", "titulo": f"Soak {uuid.uuid4().hex[:6]}",
                                                            "passos": ["Ler", "Fazer"]})
            texto = "".join(getattr(bloco, "text", "") for bloco in resultado.content)
            if not texto.startswith("ok #"):
                self.contagem["erros"] += 1
                return
            numero = int(texto.split("#")[1].split()[0])
            await mcp.call_tool("skyle_passo", {"projeto": "soak-exemplo", "card": numero, "n": 1})
            await mcp.call_tool("skyle_card", {"projeto": "soak-exemplo", "card": numero})
            await mcp.call_tool("skyle_done", {"projeto": "soak-exemplo", "card": numero, "resumo": "Feito",
                                               "proximo": "Testar", "testar": ["Abrir"]})
            self.contagem["mcp"] += 4

    def _limpar(self, token: str) -> None:
        pedido = urllib.request.Request(f"{self.url}/api/projetos/soak-exemplo/cards",
                                        headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(pedido, timeout=60) as resposta:  # nosec B310  # só 127.0.0.1
            cards = json.loads(resposta.read())
        for card in cards:
            if card.get("coluna") == "testing":
                _pedir(f"{self.url}/api/cards/{card['id']}", token, "DELETE")

    def _telas(self, token: str) -> None:
        for caminho in ("/api/workspaces", "/api/projetos", "/api/projetos/soak-exemplo/cards",
                        "/api/atividade?semente_cursor=true", "/api/estatisticas-gerais?dias=30",
                        "/api/busca?q=soak&limite=8"):
            if _pedir(self.url + caminho, token) >= 500:
                self.contagem["erros"] += 1
            self.contagem["telas"] += 1

    def _hooks(self, token: str) -> None:
        sessao = "soak-" + self.gerador.choice(("a", "b", "c"))
        corpo = {"session_id": sessao, "hook_event_name": "PostToolUse", "tool_name": "Edit",
                 "cwd": "C:\\ProjetosSinteticos\\soak-exemplo", "tool_input": {"file_path": "app.py"}}
        agente = self.gerador.choice(("claude", "codex"))
        if _pedir(f"{self.url}/api/presenca/{agente}", token, "POST", corpo) >= 500:
            self.contagem["erros"] += 1
        self.contagem["hooks"] += 1

    def _transcrito(self) -> None:
        pasta = self.fonte / "C--ProjetosSinteticos-soak-exemplo"
        pasta.mkdir(parents=True, exist_ok=True)
        sessao = str(uuid.uuid4())
        agora = datetime.now(UTC)
        linhas = [json.dumps({"type": "assistant", "sessionId": sessao, "cwd": "C:\\ProjetosSinteticos\\soak-exemplo",
                              "timestamp": agora.isoformat().replace("+00:00", "Z"), "uuid": str(uuid.uuid4()),
                              "message": {"id": f"msg_{sessao[:8]}_{indice}", "model": "claude-sintetico-1", "role": "assistant",
                                          "content": [{"type": "text", "text": "x" * 200}],
                                          "usage": {"input_tokens": 10, "output_tokens": 20}}})
                  for indice in range(50)]
        (pasta / f"{sessao}.jsonl").write_text("\n".join(linhas) + "\n", encoding="utf-8")
        self.contagem["transcritos"] += 1


def _inclinacao(xs: list[float], ys: list[float]) -> float:
    """Inclinação da reta de mínimos quadrados (unidade de y por unidade de x)."""
    if len(xs) < 3:
        return 0.0
    media_x, media_y = statistics.fmean(xs), statistics.fmean(ys)
    variancia = sum((x - media_x) ** 2 for x in xs)
    return sum((x - media_x) * (y - media_y) for x, y in zip(xs, ys)) / variancia if variancia else 0.0


def veredito(linhas: list[dict]) -> dict:
    """Tendência na segunda metade da execução; o começo é aquecimento (caches, WebView2)."""
    metade = linhas[len(linhas) // 2:]
    horas = [linha["minuto"] / 60 for linha in metade]
    resultado = {
        "amostras": len(linhas),
        "memoria_mb_por_hora": round(_inclinacao(horas, [linha["privada_mb"] for linha in metade]), 2),
        "handles_por_hora": round(_inclinacao(horas, [linha["handles"] for linha in metade]), 1),
        "threads_por_hora": round(_inclinacao(horas, [linha["threads"] for linha in metade]), 2),
        "cpu_mediana": round(statistics.median(linha["cpu"] for linha in linhas[1:]), 1) if len(linhas) > 1 else 0,
        "memoria_inicio_mb": linhas[0]["privada_mb"] if linhas else 0,
        "memoria_fim_mb": linhas[-1]["privada_mb"] if linhas else 0,
        "handles_inicio": linhas[0]["handles"] if linhas else 0,
        "handles_fim": linhas[-1]["handles"] if linhas else 0,
    }
    resultado["vazamento"] = (
        resultado["memoria_mb_por_hora"] > LIMITE_MB_POR_HORA
        or resultado["handles_por_hora"] > LIMITE_HANDLES_POR_HORA
        or resultado["threads_por_hora"] > LIMITE_THREADS_POR_HORA
    )
    return resultado


def main() -> int:
    """Abre a cópia de teste, simula uso, mede e fecha pelo PID."""
    leitor = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    leitor.add_argument("--horas", type=float, default=2.0)
    leitor.add_argument("--exe", type=Path, default=EXE_PADRAO, help="executável; sem ele, python -m skyle.desktop")
    leitor.add_argument("--dados", type=Path, default=None, help="pasta de dados a COPIAR para o teste")
    leitor.add_argument("--saida", type=Path, default=None)
    leitor.add_argument("--minimizado", action="store_true", help="sem janela (só bandeja)")
    leitor.add_argument("--intervalo", type=float, default=60.0, help="segundos entre amostras")
    leitor.add_argument("--com-avisos", action="store_true",
                        help="deixa os avisos nativos ligados (mostram toasts na tela)")
    leitor.add_argument("--acumular", action="store_true",
                        help="não apaga os cards entregues (os dados crescem durante o teste)")
    args = leitor.parse_args()

    base = Path(tempfile.mkdtemp(prefix="skyle-soak-"))
    dados = base / "dados"
    fonte = base / "fonte-claude"
    if args.dados is not None:
        shutil.copytree(args.dados, dados, ignore=shutil.ignore_patterns("*.db-wal", "*.db-shm"))
    dados.mkdir(parents=True, exist_ok=True)
    fonte.mkdir(parents=True, exist_ok=True)
    desktop_json = dados / "desktop.json"
    configuracao = json.loads(desktop_json.read_text(encoding="utf-8")) if desktop_json.is_file() else {}
    configuracao["fonte_claude"] = str(fonte)
    desktop_json.write_text(json.dumps(configuracao, ensure_ascii=False, indent=2), encoding="utf-8")
    saida = args.saida or base
    saida.mkdir(parents=True, exist_ok=True)
    porta = porta_livre()
    url = f"http://127.0.0.1:{porta}"
    ambiente = os.environ | {"SKYLE_DATA_DIR": str(dados), "SKYLE_PORT": str(porta),
                             "SKYLE_VERIFICAR_ATUALIZACAO": "0", "SKYLE_INTERVALO_USO": "60"}
    ambiente.pop("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", None)
    comando = [str(args.exe)] if args.exe.is_file() else [sys.executable, "-m", "skyle.desktop"]
    if args.minimizado:
        comando.append("--minimizado")
    print(f"cópia de teste em {dados}, porta {porta}; relatório em {saida}", flush=True)
    processo = subprocess.Popen(comando, env=ambiente, cwd=base)  # pylint: disable=consider-using-with  # nosec B603
    pid = processo.pid
    parar = threading.Event()
    atividade = Atividade(url, dados, fonte, parar, args.acumular, args.com_avisos)
    linhas: list[dict] = []
    arquivo_csv = saida / "soak.csv"
    inicio = time.monotonic()
    fim = inicio + args.horas * 3600
    cpu_anterior: dict = {}
    try:
        limite = time.monotonic() + 120
        while time.monotonic() < limite:
            try:
                urllib.request.urlopen(f"{url}/health", timeout=2).read()  # nosec B310
                break
            except OSError as erro:
                if processo.poll() is not None:
                    raise SystemExit(f"o Skyle de teste fechou na partida (código {processo.returncode})") from erro
                time.sleep(1)
        atividade.start()
        amostra(pid, cpu_anterior)
        with arquivo_csv.open("w", newline="", encoding="utf-8") as saida_csv:
            escritor = None
            while time.monotonic() < fim and processo.poll() is None:
                time.sleep(min(args.intervalo, max(0.0, fim - time.monotonic())))
                linha = {"minuto": round((time.monotonic() - inicio) / 60, 1),
                         "em": datetime.now(UTC).isoformat(timespec="seconds"), **amostra(pid, cpu_anterior),
                         **{f"n_{chave}": valor for chave, valor in atividade.contagem.items()}}
                if escritor is None:
                    escritor = csv.DictWriter(saida_csv, fieldnames=list(linha))
                    escritor.writeheader()
                escritor.writerow(linha)
                saida_csv.flush()
                linhas.append(linha)
                print(f"{linha['minuto']:7.1f} min  cpu {linha['cpu']:5.1f}%  mem {linha['privada_mb']:7.1f} MB  "
                      f"handles {linha['handles']:5d}  threads {linha['threads']:4d}  proc {linha['processos']}", flush=True)
    finally:
        parar.set()
        if processo.poll() is None:
            # Só a árvore do PID que este script abriu.
            for filho in _arvore(pid)[1:]:
                try:
                    filho.kill()
                except psutil.NoSuchProcess:
                    pass
            processo.kill()
            processo.wait(timeout=60)
    resultado = veredito(linhas) | {"horas": args.horas, "atividade": atividade.contagem,
                                     "saiu_sozinho": processo.returncode not in (None, 1, -9) and bool(linhas) and linhas[-1]["minuto"] < args.horas * 60 - 1}
    (saida / "soak.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    print("VAZAMENTO PROVÁVEL" if resultado["vazamento"] else "Sem sinal de vazamento.")
    return 1 if resultado["vazamento"] else 0


if __name__ == "__main__":
    sys.exit(main())
