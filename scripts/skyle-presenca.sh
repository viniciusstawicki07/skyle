#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-or-later
# Hook POSIX: stdin é somente corpo HTTP, nunca código ou argumento de shell.
LC_ALL=C
export LC_ALL
case "${1-}" in claude|codex|antigravity) agente=$1 ;; *) exit 0 ;; esac
# O Antigravity lê a resposta do hook em stdout: o PreToolUse e o Stop pedem `decision`.
# "allow" devolve a decisão à política padrão; nada é aprovado nem bloqueado aqui.
# O evento vem da configuração (segundo argumento), nunca do stdin.
if [ "$agente" = antigravity ]; then
  case "${2-}" in
    PreToolUse|Stop) printf '%s
' '{"decision":"allow"}' ;;
    *) printf '%s
' '{}' ;;
  esac
fi
token=${SKYLE_TOKEN-}
case "$token" in ''|*[![:graph:]]*) exit 0 ;; esac
porta=${SKYLE_PRESENCA_PORTA-8420}
case "$porta" in ''|*[!0-9]*|??????*) exit 0 ;; esac
# Prefixo decimal evita tratar zeros à esquerda como octal.
while [ "${porta#0}" != "$porta" ]; do porta=${porta#0}; done
case "$porta" in '') exit 0 ;; esac
if [ "$porta" -lt 1 ] || [ "$porta" -gt 65535 ]; then exit 0; fi
# A configuração usa o descritor 3; stdin continua sendo exclusivamente o corpo.
# printf é builtin do shell: o token não entra nos argumentos de outro processo.
token_config=$(printf '%s' "$token" | sed 's/\\/\\\\/g; s/"/\\"/g' 2>/dev/null) || exit 0
unset SKYLE_TOKEN token
curl -q --config /dev/fd/3 --noproxy '*' --proxy '' --silent --output /dev/null \
  --connect-timeout 0.15 --max-time 0.8 \
  --header 'Content-Type: application/json' \
  --data-binary @- "http://127.0.0.1:$porta/api/presenca/$agente" 3<<EOF 2>/dev/null
header = "Authorization: Bearer $token_config"
EOF
exit 0
