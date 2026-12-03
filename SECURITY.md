# Security policy

English · [Português (Brasil)](#política-de-segurança)

## Supported versions

Security fixes are released for the latest minor version. Please update to the newest release before reporting.

## Reporting a vulnerability

Do not open a public issue. Report it privately through [GitHub security advisories](https://github.com/viniciusstawicki07/skyle/security/advisories/new) and include:

- the affected version and how you run Skyle (desktop app, Docker or source);
- the steps to reproduce and the impact you observed;
- any proof of concept, without real tokens or personal data.

You will receive an acknowledgment as soon as possible. Once a fix is released, the advisory is published with credit to the reporter, unless you prefer to stay anonymous.

## Scope

Skyle is designed to run only on `127.0.0.1`, with a token for the API, MCP and hooks. Relevant reports include, for example, ways to reach the server from another machine or origin, to bypass the token, to read files outside the configured folders, or to execute code through project data, backups or attachments.

---

## Política de segurança

As correções de segurança saem na versão minor mais recente; atualize antes de relatar.

**Não abra issue pública.** Relate em particular pelos [avisos de segurança do GitHub](https://github.com/viniciusstawicki07/skyle/security/advisories/new), com a versão afetada, como você roda o Skyle, os passos para reproduzir, o impacto e uma prova de conceito sem tokens reais nem dados pessoais. Depois da correção, o aviso é publicado com crédito a quem relatou, salvo se preferir ficar anônimo.

O Skyle foi feito para rodar só em `127.0.0.1`, com token na API, no MCP e nos hooks. Interessam, por exemplo, formas de alcançar o servidor de outra máquina ou origem, contornar o token, ler arquivos fora das pastas configuradas ou executar código por meio de dados de projeto, backups ou anexos.
