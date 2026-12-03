# Vídeo de lançamento do Skyle

Vídeo de 58 s em motion design, feito com [Remotion](https://www.remotion.dev/) num projeto separado: as dependências ficam só em `video/package.json`, e nada daqui entra no build, no instalador nem na imagem Docker do Skyle.

A estrela é a interface real: o próprio `App` do frontend roda dentro do vídeo no **modo demonstração** (dados fictícios, só em memória). As telas aparecem numa janela em perspectiva 3D sobre o céu noturno do Skyle, e a câmera mergulha nelas. A coreografia (`src/app/coreografia.ts`) faz os elementos reais entrarem em sequência, os números contarem e as barras crescerem, quadro a quadro.

## Renderizar

Requer Node 20 ou mais novo. Na primeira renderização, o Remotion baixa o Chrome Headless Shell.

```bash
cd video
npm install
npm run audio           # gera os efeitos e a trilha provisória em audio/gerado/
npm run studio          # pré-visualização no navegador
npm run render:teste    # teste de 10 s (gancho e mergulho no mapa)
npm run render:tudo     # vídeo completo: PT e EN, horizontal e vertical, e os GIFs
```

| Comando | Saída |
| --- | --- |
| `npm run render:pt` | `out/skyle-pt.mp4`, 1920x1080, 60 fps |
| `npm run render:en` | `out/skyle-en.mp4`, 1920x1080, 60 fps |
| `npm run render:pt-vertical` | `out/skyle-pt-vertical.mp4`, 1080x1920, 60 fps |
| `npm run render:en-vertical` | `out/skyle-en-vertical.mp4`, 1080x1920, 60 fps |
| `npm run render:gif-pt` | `out/ilhas-pt.gif`, 690x388, 15 fps, trecho das ilhas (7 s) |
| `npm run render:gif-en` | `out/ilhas-en.gif`, 690x388, 15 fps, trecho das ilhas (7 s) |

A versão vertical é recomposta, não cortada: a janela fica alta, a interface aparece em tamanho legível, e textos, terminal e efeitos mudam de lugar.

Cada `render:*` termina normalizando o volume para cerca de -14 LUFS, com pico real abaixo de -1,5 dBTP (`scripts/normalizar.mjs`, com o ffmpeg que vem com o Remotion). A pasta `out/` e o áudio gerado ficam fora do git.

## Endereço do repositório

A última cena mostra o endereço do repositório oficial, definido em `src/config.ts`. Num fork, troque o valor ali ou defina `REMOTION_SKYLE_REPOSITORIO` no terminal ou num arquivo `video/.env` (fora do git):

```bash
REMOTION_SKYLE_REPOSITORIO=github.com/sua-conta/skyle
```

## Som

- **Efeitos:** gerados por síntese em `scripts/gerar-audio.mjs` (cliques, toques, whoosh, pop, digitação, sino, alerta, riser e impacto), sem amostras de terceiros. Cada cena lista os seus, em batidas, e a música abaixa um pouco quando entra um efeito importante (`src/Video.tsx`).
- **Música:** a trilha do vídeo (`audio/gerado/trilha-provisoria.wav`, 120 BPM, com subida e drop) também é gerada por síntese, então não depende de licença nem de crédito de terceiros. Para trocar por outra faixa, coloque o arquivo em `video/audio/`, aponte `arquivo` em `src/trilha.ts` e ajuste `bpm` e `primeiraBatida`. Os cortes ficam em `CORTES`, contados em batidas.

### Crédito da música

Trilha original gerada por síntese para este projeto (`scripts/gerar-audio.mjs`), sob a mesma licença do Skyle. Se trocar por uma faixa CC BY, credite assim: `"Título" por Autor (link da faixa), licença CC BY 4.0`.

## Roteiro (120 BPM, 58 s)

1. Gancho: o terminal digita `skyle_done(#42)`, um rastro laranja corta a tela e explode na logo.
2. O que é: as duas frases entram por máscara e a janela do app sobe das nuvens girando para a frente.
3. Início: mergulho no mapa de ilhas; as ilhas acendem uma a uma, com rótulos e "aguardando você".
4. Agente: terminal e Kanban lado a lado; a cada chamada do MCP, um rastro leva o card de coluna em coluna e marca a checklist.
5. Revisar: a fila desliza, "Como testar" é marcado, o cursor clica em Concluir e a ilha cresce até virar cidade.
6. Bug: o farol acende com pulso e tremor; o Codex corrige e o farol apaga.
7. Números: "Tokens. Tempo. Custo." ocupam a tela; contadores, barras e o duelo Claude × Codex.
8. Desktop: o app vai para a bandeja, chega o aviso, "100% local" e o backup girando.
9. Fim: os agentes viram luz, se juntam na logo, e aparecem a licença, o repositório e stawix.dev.

O relógio do app fica parado durante o vídeo (`src/relogio.ts`): sem isso, os tempos relativos ("há 1 s", "MCP há 3 min") mudavam entre quadros renderizados em abas diferentes e piscavam.

## Licenças

O código deste vídeo segue a licença do Skyle (AGPL-3.0-or-later). O Remotion tem licença própria: é gratuito para pessoas físicas e empresas pequenas; confira https://www.remotion.dev/license antes de renderizar em nome de uma empresa. As fontes usam a licença OFL.
