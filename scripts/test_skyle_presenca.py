# SPDX-License-Identifier: AGPL-3.0-or-later
"""Testes reais dos hooks POSIX; execute em Linux, macOS ou WSL com Python 3."""

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PASTA = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("instalador", PASTA / "instalar_hooks_presenca.py")
INSTALADOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INSTALADOR)


class Receptor(BaseHTTPRequestHandler):
    """Receptor HTTP sem persistir token nem imprimir cabeçalhos."""

    entradas = []

    def do_POST(self):  # pylint: disable=invalid-name
        """Guarda somente as entradas sintéticas do teste."""
        corpo = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.entradas.append((self.path, self.headers.get("Authorization"), corpo))
        if getattr(self.server, "bloquear", False):
            self.server.liberar.wait(2)
            return
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_args):
        """Não escreve no console."""


@unittest.skipIf(os.name == "nt", "Execute com sh no Linux/macOS/WSL")
class HookTest(unittest.TestCase):
    """Transporte binário, rejeição de entradas e falhas silenciosas."""

    def setUp(self):
        """Servidor efêmero por cenário."""
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Receptor)
        Receptor.entradas = []
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.env = {
            **os.environ, "SKYLE_TOKEN": "token-sintetico",
            "SKYLE_PRESENCA_PORTA": str(self.server.server_port),
        }

    def tearDown(self):
        """Fecha conexões e libera a porta."""
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def executar(self, corpo=b"{}", agente="claude", env=None, script=None):
        """Exige saída silenciosa e duração limitada."""
        inicio = time.monotonic()
        proc = subprocess.run(  # nosec B603 B607
            ["sh", str(script or PASTA / "skyle-presenca.sh"), agente], input=corpo,
            env=env or self.env, capture_output=True, timeout=3, check=False,
        )
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, b"", b""))
        self.assertLess(time.monotonic() - inicio, 2)

    def test_bytes_intactos_e_stdin_nunca_executado(self):
        with tempfile.TemporaryDirectory(prefix="skyle com espaços á-") as pasta:
            marcador = Path(pasta) / "nao-criar"
            script = Path(pasta) / "skyle-presenca.sh"
            shutil.copyfile(PASTA / script.name, script)
            corpos = [
                json.dumps(
                    {"cwd": pasta, "hook_event_name": "PostToolUse"}, ensure_ascii=False,
                ).encode(),
                (f"$(touch '{marcador}')\n`touch '{marcador}'`\n; echo ataque").encode(),
                bytes(range(256)) + b"\x00\r\n\xff" * 8192,
                b"",
            ]
            for agente in ("claude", "codex"):
                for corpo in corpos:
                    with self.subTest(agente=agente, tamanho=len(corpo)):
                        self.executar(corpo, agente, script=script)
                        self.assertEqual(Receptor.entradas[-1], (
                            f"/api/presenca/{agente}", "Bearer token-sintetico", corpo,
                        ))
                        self.assertFalse(marcador.exists())

    def test_entradas_invalidas_nao_enviam(self):
        for agente in ("outro", "claude;echo ataque", "", "../codex"):
            self.executar(agente=agente)
        for token in ("", "com espaço", "injetar\r\nHeader: x", "acentuação", "\t"):
            self.executar(env={**self.env, "SKYLE_TOKEN": token})
        for porta in ("0", "65536", "-1", "abc", "8420;echo", "123456", ""):
            self.executar(env={**self.env, "SKYLE_PRESENCA_PORTA": porta})
        self.assertEqual(Receptor.entradas, [])

    def test_token_fora_dos_argumentos_e_do_ambiente_do_curl(self):
        """Descritor de configuração preserva aspas/barras e não disputa stdin."""
        curl = shutil.which("curl")
        self.assertIsNotNone(curl)
        token = 'sintetico-"\\!$();`{}'
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            registro = raiz / "argumentos.json"
            shim = raiz / "curl"
            shim.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                f"with open({str(registro)!r}, 'w', encoding='utf-8') as arquivo:\n"
                "    json.dump({'argv': sys.argv[1:], "
                "'token_no_ambiente': 'SKYLE_TOKEN' in os.environ}, arquivo)\n"
                f"os.execv({curl!r}, [{curl!r}] + sys.argv[1:])\n",
                encoding="utf-8",
            )
            shim.chmod(0o700)
            corpo = bytes(range(256)) + b"\x00\r\n\xff"
            self.executar(corpo, env={
                **self.env, "SKYLE_TOKEN": token,
                "PATH": pasta + os.pathsep + os.environ.get("PATH", ""),
            })
            dados = json.loads(registro.read_text(encoding="utf-8"))
            self.assertNotIn(token, json.dumps(dados))
            self.assertFalse(dados["token_no_ambiente"])
            indice = dados["argv"].index("--config")
            self.assertEqual(dados["argv"][indice + 1], "/dev/fd/3")
            self.assertFalse(any("Authorization" in arg for arg in dados["argv"]))
            self.assertEqual(Receptor.entradas[-1], (
                "/api/presenca/claude", "Bearer " + token, corpo,
            ))

    def test_servidor_indisponivel_e_curl_ausente(self):
        self.executar(env={**self.env, "SKYLE_PRESENCA_PORTA": "1"})
        with tempfile.TemporaryDirectory() as pasta:
            # sh é invocado por caminho absoluto para testar também PATH vazio.
            proc = subprocess.run(  # nosec B603 B607
                ["/bin/sh", str(PASTA / "skyle-presenca.sh"), "codex"], input=b"{}",
                env={**self.env, "PATH": pasta}, capture_output=True, timeout=3, check=False,
            )
            self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, b"", b""))

    def test_servidor_lento_e_configuracao_curl_ignorada(self):
        self.server.bloquear = True
        self.server.liberar = threading.Event()
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, ".curlrc").write_text("url = http://127.0.0.1:1\n", encoding="utf-8")
            try:
                self.executar(env={**self.env, "CURL_HOME": pasta})
                self.assertEqual(len(Receptor.entradas), 1)
            finally:
                self.server.liberar.set()


class InstaladorTest(unittest.TestCase):
    """Mesclagem idempotente, backup, simulação e comandos com caminho especial."""

    def test_mescla_preserva_e_remove_so_skyle(self):
        original = {"outra": True, "hooks": {"Stop": [
            {"matcher": "*", "timeout": 7, "hooks": [
                {"command": "outra-ferramenta"}, {"command": "sh /antigo/skyle-presenca.sh codex"},
            ]},
        ], "OutroEvento": [{"hooks": [{"command": "outro"}]}]}}
        for agente in INSTALADOR.EVENTOS:
            dados = INSTALADOR.mesclar(original, agente, PASTA / "skyle-presenca.sh", False)
            self.assertEqual(
                dados, INSTALADOR.mesclar(dados, agente, PASTA / "skyle-presenca.sh", False),
            )
            self.assertEqual(dados["hooks"]["Stop"][0], {
                "matcher": "*", "timeout": 7, "hooks": [{"command": "outra-ferramenta"}],
            })
            removido = INSTALADOR.mesclar(dados, agente, PASTA / "skyle-presenca.sh", True)
            self.assertEqual(removido["hooks"]["OutroEvento"], original["hooks"]["OutroEvento"])
            self.assertTrue(removido["outra"])

    def test_simulacao_backup_idempotencia_e_json_invalido(self):
        import sys  # pylint: disable=import-outside-toplevel
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            cmd = [sys.executable, str(PASTA / "instalar_hooks_presenca.py"), "--home", pasta]
            def rodar(*args):
                return subprocess.run(  # nosec B603
                    cmd + list(args), capture_output=True, check=False,
                )
            self.assertEqual(rodar().returncode, 0)
            self.assertEqual(list(raiz.iterdir()), [])
            config = raiz / ".claude/settings.json"
            config.parent.mkdir()
            config.write_bytes(b'{"outra":true}\r\n')
            self.assertEqual(rodar("--apply").returncode, 0)
            self.assertEqual(
                next(config.parent.glob("*.bak-*")).read_bytes(), b'{"outra":true}\r\n',
            )
            self.assertEqual(rodar("--apply").returncode, 0)
            self.assertEqual(len(list(config.parent.glob("*.bak-*"))), 1)
            config.write_bytes(b"json invalido")
            codex = raiz / ".codex/hooks.json"
            antes = codex.read_bytes()
            self.assertNotEqual(rodar("--apply").returncode, 0)
            self.assertEqual(config.read_bytes(), b"json invalido")
            self.assertEqual(codex.read_bytes(), antes)

    @unittest.skipIf(os.name == "nt", "Shell POSIX")
    def test_caminho_com_aspas_nao_executa_shell(self):
        with tempfile.TemporaryDirectory(prefix="skyle espaço ' $-") as pasta:
            script = Path(pasta) / "skyle-presenca.sh"
            script.write_text("#!/bin/sh\nprintf '%s' \"$1\"\n", encoding="utf-8")
            dados = INSTALADOR.mesclar({}, "codex", script, False)
            comando = dados["hooks"]["Stop"][0]["hooks"][0]["command"]
            proc = subprocess.run(  # nosec B603 B607
                ["sh", "-c", comando], capture_output=True, check=True,
            )
            self.assertEqual(proc.stdout, b"codex")


if __name__ == "__main__":
    unittest.main()
