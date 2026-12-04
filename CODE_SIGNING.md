# Code signing policy

English · [Português (Brasil)](#política-de-assinatura-de-código)

Windows releases of Skyle use free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org). The application is under review; until it is approved, releases are not signed, and the release notes say when a release is.

## What is signed

- `Skyle.exe`, the desktop executable, and the Windows installer `Skyle-<version>-windows-x64-setup.exe`.
- Only binaries built from this repository by GitHub Actions ([`desktop.yml`](.github/workflows/desktop.yml)) from a version tag. Nothing built on a personal machine is signed.
- Third-party libraries bundled with the installer (for example, the Python runtime and the Microsoft WebView2 SDK) keep their own signatures, if any, and are not signed by this project.

## Team roles

| Role | Who |
| --- | --- |
| Committers and reviewers | The project maintainer, owner of the [official repository](https://github.com/viniciusstawicki07/skyle) |
| Approvers (each signing request) | The project maintainer |

Every signing request is approved manually for each release. Accounts with access to the repository and to SignPath use multi-factor authentication.

## Privacy

Skyle runs on the user's machine and does not send data to the project or to third parties. It connects to the internet only to check for new versions on GitHub Releases (on by default; it can be turned off in Settings › Updates) and for the optional GitHub and GitLab integrations. See the [privacy guide](docs/guia/en/privacidade.md).

## For maintainers

Signing turns on when the repository has:

- the secret `SIGNPATH_API_TOKEN` (a SignPath CI user token);
- the variables `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG` and `SIGNPATH_SIGNING_POLICY_SLUG`;
- the variable `SIGNPATH_ATIVO` set to `true`;
- in SignPath, the artifact configurations `executavel` (a ZIP with `Skyle.exe`) and `instalador` (a ZIP with the setup `.exe`), matching what the workflow uploads.

---

## Política de assinatura de código

As versões do Skyle para Windows usam a assinatura de código gratuita fornecida pela [SignPath.io](https://signpath.io), com certificado da [SignPath Foundation](https://signpath.org). O pedido está em análise; até a aprovação, as releases não são assinadas, e as notas de cada release dizem quando ela é.

- **O que é assinado:** o `Skyle.exe` e o instalador do Windows, só quando gerados pelo GitHub Actions a partir de uma tag de versão deste repositório. As bibliotecas de terceiros que vão no instalador mantêm as assinaturas delas, se houver.
- **Papéis:** quem faz commit, revisa e aprova cada pedido de assinatura é o mantenedor do projeto, dono do [repositório oficial](https://github.com/viniciusstawicki07/skyle). Cada release é aprovada manualmente, e as contas usam autenticação em dois fatores.
- **Privacidade:** o Skyle roda na máquina de quem usa e não envia dados ao projeto nem a terceiros. Ele só acessa a internet para verificar versões novas nas Releases do GitHub (ligado por padrão; dá para desligar em Configurações › Atualizações) e nas integrações opcionais com GitHub e GitLab. Veja o [guia de privacidade](docs/guia/privacidade.md).
- **Para mantenedores:** a assinatura liga com o segredo `SIGNPATH_API_TOKEN`, as variáveis `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG`, `SIGNPATH_SIGNING_POLICY_SLUG` e `SIGNPATH_ATIVO = true`, e as configurações de artefato `executavel` e `instalador` na SignPath.
