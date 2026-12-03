# SPDX-License-Identifier: AGPL-3.0-or-later
"""Instala hooks POSIX sem dependências externas e preserva configurações alheias."""

import argparse
import copy
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import tempfile
from datetime import datetime, timezone

EVENTOS = {
    "claude": (
        "SessionStart", "UserPromptSubmit", "PostToolUse", "Notification", "Stop", "SessionEnd",
    ),
    "codex": ("SessionStart", "UserPromptSubmit", "PostToolUse", "Stop", "Interrupt", "SessionEnd"),
}


def do_skyle(hook: dict) -> bool:
    """Reconhece só o script de presença, inclusive instalações anteriores."""
    textos = [hook.get("command", ""), hook.get("commandWindows", ""), *hook.get("args", [])]
    return any(re.search(r"skyle-presenca\.(?:sh|ps1|cmd)(?:[\s\"']|$)", str(t)) for t in textos)


def mesclar(original: dict, agente: str, script: Path, remover: bool) -> dict:
    """Conserva grupos, matchers, opções e eventos de outros hooks."""
    dados = copy.deepcopy(original)
    hooks = dados.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("O campo hooks precisa ser um objeto JSON.")
    for evento, grupos in list(hooks.items()):
        if not isinstance(grupos, list):
            raise ValueError(f"Evento inválido: {evento}")
        novos = []
        for grupo in grupos:
            anteriores = grupo.get("hooks", [])
            restantes = [h for h in anteriores if not do_skyle(h)]
            if anteriores and not restantes:
                continue
            if restantes != anteriores:
                grupo["hooks"] = restantes
            novos.append(grupo)
        if novos:
            hooks[evento] = novos
        else:
            del hooks[evento]
    if not remover:
        comando = f"/bin/sh {shlex.quote(str(script))} {agente}"
        for evento in EVENTOS[agente]:
            hooks.setdefault(evento, []).append({"hooks": [
                {"type": "command", "command": comando, "timeout": 1},
            ]})
    if not hooks:
        dados.pop("hooks", None)
    return dados


def gravar(caminho: Path, dados: dict) -> None:
    """Backup antes da substituição atômica, com permissões restritas."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if caminho.exists():
        sufixo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        shutil.copy2(caminho, caminho.with_name(caminho.name + ".bak-" + sufixo))
    fd, temporario = tempfile.mkstemp(prefix=".skyle-hooks-", dir=caminho.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as arquivo:
            json.dump(dados, arquivo, indent=2, ensure_ascii=False)
            arquivo.write("\n")
        os.replace(temporario, caminho)
    finally:
        if os.path.exists(temporario):
            os.unlink(temporario)


def main() -> None:
    """Sem --apply, apenas apresenta a alteração, sem criar pastas ou backups."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", "-Apply", action="store_true", help="grava após criar backup")
    parser.add_argument("--remove", action="store_true", help="remove só os hooks do Skyle")
    parser.add_argument("--agent", choices=("ambos", "claude", "codex"), default="ambos")
    parser.add_argument("--home", type=Path, default=Path.home(), help="pasta global dos agentes")
    args = parser.parse_args()
    script = Path(__file__).resolve().with_name("skyle-presenca.sh")
    destinos = {
        "claude": args.home / ".claude/settings.json", "codex": args.home / ".codex/hooks.json",
    }
    preparados = []
    # Valida todos antes de gravar qualquer arquivo; JSON inválido nunca é substituído.
    for agente, caminho in destinos.items():
        if args.agent not in ("ambos", agente):
            continue
        original = json.loads(caminho.read_text(encoding="utf-8-sig")) if caminho.exists() else {}
        dados = mesclar(original, agente, script, args.remove)
        preparados.append((caminho, original, dados))
    for caminho, original, dados in preparados:
        mudou = dados != original
        if args.apply and mudou:
            gravar(caminho, dados)
        modo = "Aplicado" if args.apply else "Simulação"
        estado = "alterado" if mudou else "sem alterações"
        print(f"{modo}: {caminho} ({estado})")


if __name__ == "__main__":
    main()
