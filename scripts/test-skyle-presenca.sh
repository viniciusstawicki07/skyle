#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-or-later
# Executar com sh, também em WSL; só usa pastas temporárias e um servidor loopback.
exec python3 "$(dirname "$0")/test_skyle_presenca.py" "$@"
