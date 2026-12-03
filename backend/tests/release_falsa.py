# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release falsa do GitHub num servidor local, para testar o atualizador sem rede.

Usada pelos testes e também à mão, contra o executável (com SKYLE_ATUALIZACAO_TESTE):

    python tests/release_falsa.py --porta 8765 --versao 9.9.9 --instalador caminho/do/setup.exe

Responde como a API pública: `/repos/<dono>/<nome>/releases/latest` (com ETag e 304),
`/repos/<dono>/<nome>/releases` e os arquivos em `/download/<nome>`. Dá para simular
repositório privado (404), limite (403), SHA-256 errado e redirecionamento para fora.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


@dataclass
class Release:  # pylint: disable=too-many-instance-attributes
    """O que o servidor publica; os testes mudam os campos entre um pedido e outro."""

    versao: str = "9.9.9"
    prerelease: bool = False
    arquivos: dict[str, bytes] = field(default_factory=dict)
    corpo: str = "### Added\n\n- Novidade de teste."
    status: int = 200
    sha_errado: bool = False
    redirecionar_para: str | None = None
    pedidos: list[str] = field(default_factory=list)
    etag: str = '"etag-1"'

    def somas(self) -> bytes:
        """SHA256SUMS no formato do sha256sum."""
        linhas = []
        for nome, dados in sorted(self.arquivos.items()):
            soma = hashlib.sha256(dados).hexdigest()
            if self.sha_errado:
                soma = "0" * 64
            linhas.append(f"{soma}  {nome}")
        return ("\n".join(linhas) + "\n").encode()


class ServidorRelease:
    """Servidor HTTP numa thread em 127.0.0.1, porta livre (ou a escolhida)."""

    def __init__(self, release: Release, porta: int = 0) -> None:
        self.release = release
        servidor = self

        class Manipulador(BaseHTTPRequestHandler):
            """Entrega cada GET ao servidor da release."""

            def log_message(self, *_args) -> None:  # silencioso
                return

            def do_GET(self) -> None:  # noqa: N802  # pylint: disable=invalid-name
                """Registra o caminho e responde."""
                servidor.release.pedidos.append(self.path)
                servidor.responder(self)

        self._http = ThreadingHTTPServer(("127.0.0.1", porta), Manipulador)
        self.porta = self._http.server_address[1]
        self.base = f"http://127.0.0.1:{self.porta}"
        self._thread = threading.Thread(target=self._http.serve_forever, daemon=True)

    def __enter__(self) -> ServidorRelease:
        self._thread.start()
        return self

    def __exit__(self, *_erro) -> None:
        self._http.shutdown()
        self._http.server_close()

    def _dados_release(self) -> dict:
        release = self.release
        nomes = [*release.arquivos, "SHA256SUMS"]
        return {
            "tag_name": f"v{release.versao}",
            "name": f"v{release.versao}",
            "html_url": f"{self.base}/release/v{release.versao}",
            "body": release.corpo,
            "draft": False,
            "prerelease": release.prerelease,
            "published_at": "2026-11-18T12:00:00Z",
            "assets": [
                {"name": nome, "browser_download_url": f"{self.base}/download/{nome}"}
                for nome in nomes
            ],
        }

    def responder(  # pylint: disable=too-many-return-statements
        self, pedido: BaseHTTPRequestHandler
    ) -> None:
        """Rotas da API falsa e dos downloads."""
        release = self.release
        caminho = pedido.path.split("?", 1)[0]
        if caminho.startswith("/repos/"):
            if release.status == 403:
                limite = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "4102444800"}
                self._enviar(pedido, 403, b"{}", limite)
                return
            if release.status != 200:
                self._enviar(pedido, release.status, b'{"message": "Not Found"}')
                return
            if pedido.headers.get("If-None-Match") == release.etag:
                self._enviar(pedido, 304, b"")
                return
            dados = self._dados_release()
            corpo = [dados] if caminho.endswith("/releases") else dados
            self._enviar(pedido, 200, json.dumps(corpo).encode(), {"ETag": release.etag})
            return
        if caminho.startswith("/download/"):
            nome = caminho.removeprefix("/download/")
            if release.redirecionar_para:
                self._enviar(pedido, 302, b"", {"Location": release.redirecionar_para})
                return
            if nome == "SHA256SUMS":
                self._enviar(pedido, 200, release.somas())
                return
            if nome in release.arquivos:
                self._enviar(pedido, 200, release.arquivos[nome])
                return
        self._enviar(pedido, 404, b"")

    @staticmethod
    def _enviar(pedido, codigo: int, corpo: bytes, cabecalhos: dict | None = None) -> None:
        pedido.send_response(codigo)
        for chave, valor in (cabecalhos or {}).items():
            pedido.send_header(chave, valor)
        pedido.send_header("Content-Length", str(len(corpo)))
        pedido.end_headers()
        if corpo:
            pedido.wfile.write(corpo)


def main() -> None:
    """Servidor à mão, para testar o executável."""
    leitor = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    leitor.add_argument("--porta", type=int, default=8765)
    leitor.add_argument("--versao", default="9.9.9")
    leitor.add_argument("--instalador", type=Path, action="append", default=[])
    leitor.add_argument("--sha-errado", action="store_true")
    opcoes = leitor.parse_args()
    arquivos = {
        caminho.name.replace("VERSAO", opcoes.versao): caminho.read_bytes()
        for caminho in opcoes.instalador
    }
    release = Release(versao=opcoes.versao, arquivos=arquivos, sha_errado=opcoes.sha_errado)
    with ServidorRelease(release, opcoes.porta) as servidor:
        print(f"release falsa em {servidor.base} (Ctrl+C para sair)", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
