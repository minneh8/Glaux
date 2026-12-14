import { useEffect } from 'react'

const SELETOR = '.truncate, [class*="line-clamp-"]'

/**
 * Texto cortado com "..." ganha tooltip com o texto completo, no app inteiro.
 * Um só ouvinte no documento: ao passar o mouse (ou focar), se o elemento
 * estiver de fato cortado e não tiver title, recebe o texto como title.
 */
export function useTooltipTruncado() {
  useEffect(() => {
    const aoEntrar = (e: Event) => {
      const el = (e.target as Element | null)?.closest?.(SELETOR) as HTMLElement | null
      if (!el || el.hasAttribute('title')) return
      const cortado = el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1
      const texto = el.textContent?.trim()
      if (cortado && texto) el.title = texto
    }
    document.addEventListener('pointerover', aoEntrar, { passive: true })
    document.addEventListener('focusin', aoEntrar)
    return () => {
      document.removeEventListener('pointerover', aoEntrar)
      document.removeEventListener('focusin', aoEntrar)
    }
  }, [])
}
