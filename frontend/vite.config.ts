import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    // A API (FastAPI) roda na porta 8000: ver api/README.md.
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
  build: {
    rollupOptions: {
      output: {
        // Bibliotecas grandes em arquivos próprios: nenhum chunk passa de 500 kB
        // e o navegador guarda o código delas em cache entre versões do app.
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          // KaTeX só carrega quando um resumo tem fórmula (import dinâmico).
          if (/[\\/]katex[\\/]/.test(id)) return 'katex'
          if (/[\\/](recharts|d3-[^\\/]+|victory-vendor|decimal\.js-light)[\\/]/.test(id)) return 'graficos'
          if (/[\\/](motion|framer-motion|motion-dom|motion-utils)[\\/]/.test(id)) return 'animacao'
          // React fica junto do resto: separados, os dois chunks se importariam em ciclo.
          return 'vendor'
        },
      },
    },
  },
})
