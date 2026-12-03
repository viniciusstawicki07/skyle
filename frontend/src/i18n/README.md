# Mensagens da interface

`pt-BR.json` é o catálogo de referência; os demais idiomas devem ter as mesmas chaves e parâmetros. Use chaves semânticas por tela, como `estatisticas.tempoAtivo.titulo`, estáveis mesmo quando a redação mudar. Use `t(chave, parametros)` para frases inteiras, inclusive títulos, avisos e descrições acessíveis. Não monte frases com sufixos, nomes no singular/plural ou concatenação de traduções.

As mensagens aceitam parâmetros simples (`Olá, {nome}`) e ICU MessageFormat. Para quantidades, passe o número bruto: `{count, plural, =0 {# cards} one {# card} other {# cards}}`. O `intl-messageformat` usa `Intl.PluralRules` do idioma; `=0` permite explicitar o plural de zero em português. Para partes opcionais, use `select`, sempre com `other`. Aspas simples têm as regras de escape do ICU. Para preservar elementos React, use `<Mensagem chave="barra.tempo" parametros={{ destaque: <strong>{valor}</strong> }} />`. O texto nunca vira HTML.

A migração original é reproduzível com `node scripts/migrar-chaves-i18n.mjs --apply`: o manifesto versionado `migracao-chaves.json` guarda os destinos históricos das chaves antigas, inclusive de mensagens posteriormente aposentadas, sem regenerá-los após mudanças de redação. O comando sem `--apply` apenas simula. O teste confere preservação literal das traduções, referências e idempotência em uma migração de exemplo. Não use hashes em mensagens novas. `consolidar-frases-i18n.mjs` auxilia a revisão de JSX legado; revise os parâmetros e plurais antes de aplicar seu resultado.

Remova uma mensagem de todos os catálogos quando sua última referência sair do código de produção. `npm run verificar:mensagens` reprova chaves sem uso e referências ausentes, além de conferir paridade, parâmetros e textos fixos. A análise sintática reconhece chamadas `t()`, propriedades `chave` de `Mensagem` e referências literais em mapas como `NOMES_IDIOMAS`, usados por `t(chave)`. Comentários, testes, tipos e o manifesto histórico não mantêm mensagens ativas. Ao usar mapas dinâmicos, mantenha seus destinos explícitos como strings; não construa chaves por concatenação.

Os textos são renderizados pelo React, sem HTML interpretado. Não traduza dados do usuário, nomes de projetos ou identificadores de API, MCP, eventos de hooks, CSS e armazenamento. `literais-tecnicos.json` enumera esses literais existentes para o teste sintático distinguir contratos de mensagens; não acrescente texto de interface nessa lista. Os exemplos de comandos preservam os nomes exigidos pelas ferramentas.

Constantes com rótulos fora de componentes usam `mensagensDinamicas` para acompanhar mudanças de idioma. A preferência `skyle.idioma` acompanha o navegador enquanto estiver em `sistema`; idiomas não suportados usam português. Formatadores `Intl` recebem `idiomaAtual()`.

Para acrescentar um idioma:

1. Copie `pt-BR.json` para um arquivo com o código BCP 47, como `es.json`, e traduza todos os valores preservando chaves, parâmetros e opções ICU. Revise zero, um e muitos; não traduza contratos de API/MCP ou nomes de idiomas.
2. Importe o catálogo em `idioma.ts`, registre-o em `CATALOGOS` e adicione seu nome nativo em `NOMES_IDIOMAS` com uma chave presente em todos os catálogos. A detecção do navegador e a lista de escolhas usam esse registro.
3. Execute `npm run verificar:mensagens`, `npm test -- src/i18n`, `npm run lint` e `npx tsc -b`. O verificador procura todos os arquivos de idioma, falha em chaves sem uso, chaves ou parâmetros ausentes, ICU inválido, hashes e novos textos fixos fora dos catálogos.
4. Confira a interface no idioma novo, nos dois temas, em desktop e celular. Verifique frases longas, leitura por tecnologia assistiva e formatos `Intl`.

Referência da sintaxe: [FormatJS / IntlMessageFormat](https://formatjs.github.io/docs/intl-messageformat/).
