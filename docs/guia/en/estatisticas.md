# Statistics

English · [Português (Brasil)](../estatisticas.md)

## Scope and period

Open Statistics in the sidebar to view the selected workspace or All of Skyle. Choose 7, 14, 30 days or a custom date range. Comparisons use the preceding equivalent period. Lack of comparable history is shown explicitly; zero baselines do not produce misleading percentages.

The page has Visual summary and Detailed analysis modes, remembered in this browser and represented in the URL hash. Filters and period are shared. Use demo mode to explore fictional data without changing your records.

## Visual summary

The summary combines rule-based sentences, completed cards, active agent time, API-equivalent cost, cache hit rate and daily trends. No AI call is used to produce the narrative.

Claude Code × Codex compares medians per completed card. Lower time, output, cost and reopen rate are better; higher cache hit rate is better. Shared cards count for both agents. Small samples are labeled and do not produce a winner.

Time breakdown shows model, tools and waiting. Model panels use collected role/effort information only when identified. Project effort shows each project's share of priced cost. The eight-week delivery pace ends at the selected period; its last week may be incomplete.

## Detailed analysis

Tabs group Tokens and cost, Time, Delivery and Health. Sort and filter tables; click detail values to view related cards and sessions. Rows without observed combinations are omitted rather than presented as measured zeroes.

Token types have different prices, so there is no combined total. Reasoning is already included in output. Unpriced models are excluded from cost and explicitly counted. API-equivalent cost is a reference, not the price paid for a subscription.

Time medians include only measured samples. Benchmarks can be grouped by agent, card type, model and reasoning effort. Tool tables show executable names and accumulated execution time without arguments. Outside-project usage belongs to no workspace and is available in All of Skyle.

## Delivery cycle

Lead time runs from creation to completion; cycle time from agent start to testing; waiting in testing measures the person's validation delay. Each metric has its own sample size. The largest observed stage is highlighted only when all needed samples exist. Current bug/CHANGELOG/backup health is a snapshot, not the sum of the selected period.

## Export

Download CSV by section or a ZIP with every section for the selected scope and period. Exports contain all section records, not only rows matching a visual text filter. Field names and API/export formats remain stable regardless of interface language.

See [configuration](configuracao.md) for sources, official price records and insight thresholds; [privacy](privacidade.md) describes the data collected.
