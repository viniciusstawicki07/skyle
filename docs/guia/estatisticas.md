# Estatísticas gerais

Português (Brasil) · [English](en/estatisticas.md)

A página **Estatísticas**, na barra lateral, tem dois modos. **Resumo visual** abre por padrão; **Análise detalhada** reúne tabelas em quatro abas. O modo escolhido fica lembrado neste navegador. Os endereços terminam em `#resumo`, `#analise/tokens`, `#analise/tempo`, `#analise/entrega` ou `#analise/saude`, permitindo voltar direto a uma visão.

## Escopo e período

**Workspace** consulta somente os projetos do workspace selecionado. **Skyle inteiro** compara todos os workspaces e inclui o uso que não foi ligado a um projeto; esse uso não pertence a nenhum workspace.

Os filtros **7 dias**, **14 dias**, **30 dias** e **Personalizado** valem para os dois modos e são preservados ao alternar entre eles. A comparação usa o intervalo anterior de mesma duração. Sem cobertura comparável ou com valor anterior zero, aparece **sem base**. Setas indicam a direção; verde representa mais entregas, menos tempo/custo ou mais cache. Mais tempo ativo também pode acompanhar mais entregas: a cor não prova eficiência por si só.

## Resumo visual

**Em resumo** produz três frases por regras locais, sem IA: entregas dos agentes e diferença de tempo por card, distribuição do tempo e etapa mais longa do ciclo. A recomendação de testar esforço menor só aparece quando o modelo pensando ultrapassa 55% do tempo ativo. Sem amostra suficiente, a frase informa a ausência de base.

Os quatro indicadores mostram cards concluídos, tempo ativo, custo equivalente em API e acerto de cache, com variação e tendência diária. O custo não é uma fatura da assinatura; tokens sem preço ficam identificados e não entram no custo conhecido. Raciocínio já está incluído na saída. Cache é a proporção lida sobre entrada nova, cache lido e cache criado.

**Claude Code × Codex** usa medianas por card para tempo, custo e saída, além de cache e taxa de reabertura. Cards compartilhados contam para ambos os agentes. As medianas só aparecem com pelo menos cinco amostras válidas; o aviso de amostra pequena fica no cabeçalho de cada agente. Os modelos têm seu próprio aviso. Custo por card considera somente amostras integralmente precificadas. O papel de coordenação ou execução aparece como **não identificado** quando a coleta não o fornece, sem deduzi-lo do nome do modelo.

**Onde o tempo vai** divide o tempo ativo em modelo, ferramentas e espera por você. Pausas ficam fora do ativo e continuam acessíveis na análise. **Para onde foi o esforço** mostra a participação dos projetos no custo conhecido; cada linha abre suas estatísticas.

**Ritmo de entrega** mostra oito semanas de calendário até o fim do período selecionado. A última semana fica destacada e pode estar incompleta. A espera pelo teste ganha destaque quando supera as medianas das outras duas etapas, com amostra suficiente nas três.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../imagens/estatisticas-resumo-escuro.jpg">
  <img src="../imagens/estatisticas-resumo-claro.jpg" alt="Resumo visual com frases, quatro indicadores, agentes, tempo, modelos, projetos e oito semanas de entregas">
</picture>

## Análise detalhada

O filtro de texto encontra projetos, workspaces, agentes e modelos, conforme a tabela. Cada aba tem contador e endereço próprio. As setas esquerda/direita, Home e End também trocam de aba. Clique num cabeçalho para ordenar; clique novamente para inverter. Valores ausentes ficam no fim, e a linha de total permanece fixa. No celular, a rolagem horizontal pertence à tabela.

- **Tokens e custo:** composição dos tipos, valores e variações; tabela por projeto com total dos projetos visíveis; medianas por agente e modelo, com os esforços observados. **Outros indicadores do período** preserva custo total, tempo, entregas e bugs abertos. **Rankings, workspaces e benchmarks completos** preserva rankings, eficiência, projetos parados, contexto médio, volume, pausas, esforços e tendência semanal da página anterior. Tokens não são atribuídos a um esforço que a coleta não informa.
- **Tempo:** tabela por tipo de card e agente, com modelo, ferramentas e espera; executáveis mais lentos pela soma do tempo recortado ao período. Somente nomes são exibidos, sem comandos ou argumentos. O ranking de ferramentas é do escopo inteiro, independentemente do filtro textual.
- **Entrega:** ciclo por projeto, com a maior etapa destacada quando todas têm amostra; ritmo semanal e medianas agregadas continuam abaixo.
- **Saúde:** estado atual de CHANGELOG, insights, backup e uso fora dos projetos, com destinos para resolver cada situação. É um retrato de agora, não uma soma do período.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../imagens/estatisticas-analise-escuro.jpg">
  <img src="../imagens/estatisticas-analise-claro.jpg" alt="Análise detalhada com abas, composição de tokens e tabelas por projeto e modelo">
</picture>

## Como o ciclo é calculado

- **Em A fazer:** criação até o início, para cards iniciados no período.
- **Agente trabalhando / cycle time:** início até a entrada em testes, incluindo cards ainda em testes; considera entradas em testes no período.
- **Esperando seu teste:** interseção com o período do trecho em testes de cards atualmente em testes ou concluídos. Termina na conclusão ou no momento atual, limitado ao fim do período.
- **Do card à entrega / lead time:** criação até a conclusão observada no período, inclusive para cards depois reabertos quando há evento de conclusão.

As etapas usam amostras independentes; suas medianas não devem ser somadas para reconstruir a mediana total. Timestamps ausentes ou inválidos são excluídos. Usa-se o estado atual dos timestamps, sem reconstruir ciclos anteriores desconhecidos de reabertura.

## Exportação e demonstração

**Exportar CSV** baixa a seção da aba atual: projetos para Tokens e custo, benchmarks para Tempo, entrega ou saúde. O CSV cobre todos os registros do escopo e período selecionados; o filtro textual só afeta a tela. **Outras exportações (CSV e ZIP)** permite escolher qualquer seção ou baixar todas. Ferramentas lentas e ciclo por projeto também entram nos arquivos. São valores agregados, sem transcrições nem links de navegação.

Na tela do token, **Explorar demonstração** abre dados fictícios determinísticos para ambos os modos, sem token e sem gravar no banco. Inclui vários workspaces, amostras suficientes e pequenas, filtros, detalhes e exportação. Sair descarta as alterações da demonstração.
