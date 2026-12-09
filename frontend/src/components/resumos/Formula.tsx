import { useEffect, useState } from 'react'

type Katex = typeof import('katex').default
let carregando: Promise<Katex> | null = null

/** KaTeX (e o CSS dele) só é baixado quando um resumo tem fórmula. */
function carregarKatex() {
  carregando ??= Promise.all([import('katex'), import('katex/dist/katex.min.css')]).then(([m]) => m.default)
  return carregando
}

/** Fórmula em LaTeX renderizada com KaTeX; enquanto carrega (ou se o LaTeX for inválido), mostra o texto. */
export function Formula({ latex }: { latex: string }) {
  const [html, setHtml] = useState<string | null>(null)
  useEffect(() => {
    let vivo = true
    carregarKatex()
      .then((k) => {
        if (vivo) setHtml(k.renderToString(latex, { displayMode: true, throwOnError: false, output: 'htmlAndMathml' }))
      })
      .catch(() => vivo && setHtml(null))
    return () => {
      vivo = false
    }
  }, [latex])

  if (!html) {
    return <code className="block overflow-x-auto py-2 font-mono text-sm text-slate-800 dark:text-slate-200">{latex}</code>
  }
  // HTML gerado pelo KaTeX a partir do LaTeX (sem trust: comandos de link/HTML ficam desligados).
  return <div className="overflow-x-auto py-1 text-slate-900 dark:text-white" dangerouslySetInnerHTML={{ __html: html }} />
}
