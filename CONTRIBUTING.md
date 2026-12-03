# Contributing to Skyle

English · [Português (Brasil)](#contribuindo-com-o-skyle)

Thank you for your interest in Skyle. Issues and pull requests are welcome, from bug reports and test reports to documentation, translations and code.

## Issues

- **Bug:** use the *Bug report* template. Include your operating system, how you run Skyle (desktop app, Docker or source), the version (Settings › About) and the steps to reproduce. Remove tokens, personal paths and private project names from logs and screenshots.
- **Idea:** use the *Feature request* template and describe the problem first, then the solution you have in mind.
- **Agent test report:** if you connected Skyle to an MCP agent other than Claude Code or Codex, use the *Agent test report* template. Reports that something works are as useful as reports that something fails.
- **Security:** do not open a public issue; follow [SECURITY.md](SECURITY.md).

## Pull requests

1. For larger changes, open an issue first so the approach can be agreed before you invest time.
2. Fork the repository and create a branch from `main`.
3. Follow the [development guide](docs/guia/en/desenvolvimento.md) to run the backend and the frontend.
4. Keep the change focused. Add or update tests for any behavior change.
5. Add a line to `CHANGELOG.md` under `[Unreleased]`, in the [Keep a Changelog](https://keepachangelog.com/) format.
6. Run the checks before opening the pull request:

   ```sh
   cd backend && pytest && pylint skyle tests
   cd frontend && npm test && npm run lint && npm run typecheck && npm run build
   python scripts/verificar_spdx.py
   ```

7. Fill in the pull request template. Screenshots help for interface changes; use demo mode, which has only fictional data.

## Guidelines

- **Made for anyone.** No user-specific paths, names, organizations or projects in code, tests, documentation or examples; those belong in configuration.
- **Two languages.** The interface and the guides are in Brazilian Portuguese and English. Add every new message to both catalogs in `frontend/src/i18n/`.
- **Brand and accessibility.** Use the tokens in `docs/marca/`, keep AA contrast and respect `prefers-reduced-motion`.
- **Compatibility.** Do not change API schemas or MCP tool names and responses without discussing it in an issue first.
- **Licenses.** New code files start with `SPDX-License-Identifier: AGPL-3.0-or-later`. New dependencies must be compatible with the AGPL; see the development guide.
- **AI agents.** Contributions made with AI assistance are welcome. Review them as your own work. Agents working in this repository follow [AGENTS.md](AGENTS.md).

By contributing, you agree that your contribution is licensed under the project's license, [AGPL-3.0-or-later](LICENSE).

---

## Contribuindo com o Skyle

Obrigado pelo interesse no Skyle. Issues e pull requests são bem-vindos, de relatos de bug e de teste a documentação, traduções e código.

### Issues

- **Bug:** use o modelo *Bug report*. Informe o sistema operacional, como você roda o Skyle (app desktop, Docker ou código), a versão (Configurações › Sobre) e os passos para reproduzir. Tire tokens, caminhos pessoais e nomes de projetos privados de logs e capturas.
- **Ideia:** use o modelo *Feature request* e descreva primeiro o problema, depois a solução que você imagina.
- **Relato de teste com agente:** se você conectou o Skyle a um agente MCP que não seja o Claude Code nem o Codex, use o modelo *Agent test report*. Relatar que algo funciona ajuda tanto quanto relatar que algo falha.
- **Segurança:** não abra issue pública; siga o [SECURITY.md](SECURITY.md).

### Pull requests

1. Para mudanças maiores, abra uma issue antes, para combinar a abordagem.
2. Faça um fork e crie um branch a partir do `main`.
3. Siga o [guia de desenvolvimento](docs/guia/desenvolvimento.md) para rodar o backend e a interface.
4. Mantenha a mudança focada e acompanhe toda mudança de comportamento com testes.
5. Acrescente uma linha no `CHANGELOG.md`, em `[Unreleased]`, no formato [Keep a Changelog](https://keepachangelog.com/pt-BR/).
6. Rode as verificações listadas acima antes de abrir o pull request.
7. Preencha o modelo de pull request. Para mudanças na interface, capturas ajudam; use o modo demonstração, que só tem dados fictícios.

As diretrizes da seção em inglês valem igualmente: nada de dados de um usuário específico no código, interface e guias nos dois idiomas, tokens da marca, contraste AA, `prefers-reduced-motion`, compatibilidade da API e do MCP, cabeçalho SPDX e dependências compatíveis com a AGPL.

Ao contribuir, você concorda que a sua contribuição fica sob a licença do projeto, [AGPL-3.0-or-later](LICENSE).
