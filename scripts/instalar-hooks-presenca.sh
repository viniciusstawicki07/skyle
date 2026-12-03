#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-or-later
# Simulação por padrão; somente --apply grava as configurações globais.
exec python3 "$(dirname "$0")/instalar_hooks_presenca.py" "$@"
