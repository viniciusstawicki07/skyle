// SPDX-License-Identifier: AGPL-3.0-or-later
// Configuração do Remotion para o vídeo de apresentação. A pasta pública é video/audio/,
// onde fica a faixa escolhida (ver src/trilha.ts).
import path from 'node:path'
import { Config } from '@remotion/cli/config'

Config.setPublicDir('./audio')
Config.setVideoImageFormat('jpeg')
Config.setJpegQuality(92)
Config.setOverwriteOutput(true)

// O vídeo importa Island.tsx do app (frontend/src). Os imports de "react" vindos de lá
// precisam usar a mesma cópia do React deste projeto, senão os hooks quebram.
Config.overrideWebpackConfig((atual) => ({
  ...atual,
  resolve: {
    ...atual.resolve,
    // Pacotes importados pelo código do app (frontend/src) vêm deste projeto, nunca de
    // frontend/node_modules: as dependências do vídeo ficam só em video/package.json.
    modules: [path.resolve(process.cwd(), 'node_modules'), 'node_modules'],
    alias: {
      ...(atual.resolve?.alias ?? {}),
      react: path.resolve(process.cwd(), 'node_modules/react'),
      'react-dom': path.resolve(process.cwd(), 'node_modules/react-dom'),
    },
  },
}))
