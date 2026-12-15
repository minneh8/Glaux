import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from 'react'
import { createPortal } from 'react-dom'
import { AnimatePresence, motion } from 'motion/react'

const MARGEM = 8

/**
 * Popover de vidro preso a um gatilho (campo de hora, de data…).
 *
 * Vai para o <body> com `fixed`: dentro de modais e listas com rolagem ele não é cortado.
 * Fecha ao clicar fora (o gatilho não conta: ele mesmo alterna), com Esc e com Tab
 * (o foco volta para o gatilho; Esc não fecha o modal que está por baixo).
 */
export function PopoverVidro({
  gatilho,
  aberto,
  onFechar,
  largura,
  rotulo,
  children,
}: {
  gatilho: RefObject<HTMLElement>
  aberto: boolean
  onFechar: () => void
  largura: number
  rotulo: string
  children: ReactNode
}) {
  const painel = useRef<HTMLDivElement>(null)
  const [pos, setPos] = useState<{ top: number; left: number; acima: boolean } | null>(null)

  const posicionar = useCallback(() => {
    const el = gatilho.current
    const p = painel.current
    if (!el) return
    const r = el.getBoundingClientRect()
    const altura = p?.offsetHeight ?? 280
    const cabeAbaixo = r.bottom + MARGEM + altura <= window.innerHeight
    const acima = !cabeAbaixo && r.top - MARGEM - altura >= 0
    const left = Math.min(Math.max(MARGEM, r.left), window.innerWidth - largura - MARGEM)
    setPos({ top: acima ? r.top - MARGEM - altura : r.bottom + MARGEM, left, acima })
  }, [gatilho, largura])

  useLayoutEffect(() => {
    if (aberto) posicionar()
  }, [aberto, posicionar])

  useEffect(() => {
    if (!aberto) return
    const fora = (e: PointerEvent) => {
      const alvo = e.target as Node
      if (painel.current?.contains(alvo) || gatilho.current?.contains(alvo)) return
      onFechar()
    }
    document.addEventListener('pointerdown', fora)
    window.addEventListener('resize', posicionar)
    window.addEventListener('scroll', posicionar, true)
    return () => {
      document.removeEventListener('pointerdown', fora)
      window.removeEventListener('resize', posicionar)
      window.removeEventListener('scroll', posicionar, true)
    }
  }, [aberto, onFechar, posicionar, gatilho])

  const fecharEVoltar = () => {
    onFechar()
    gatilho.current?.focus({ preventScroll: true })
  }

  return createPortal(
    <AnimatePresence>
      {aberto && (
        <motion.div
          ref={painel}
          role="dialog"
          aria-label={rotulo}
          initial={{ opacity: 0, y: pos?.acima ? 4 : -4, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, scale: 0.98, transition: { duration: 0.1 } }}
          transition={{ duration: 0.16, ease: 'easeOut' }}
          style={{ position: 'fixed', top: pos?.top ?? -9999, left: pos?.left ?? -9999, width: largura }}
          className="glass z-[70] rounded-2xl p-2 text-slate-900 dark:text-slate-100"
          onKeyDown={(e) => {
            if (e.key === 'Escape' || e.key === 'Tab') {
              // Não deixa o Esc chegar ao modal de baixo; Tab sai do popover de volta ao campo.
              e.preventDefault()
              e.stopPropagation()
              fecharEVoltar()
            }
          }}
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  )
}

/** Gatilho dos seletores: aparência de campo, em vidro leve. */
export const gatilhoCampo =
  'glass-subtle flex h-10 w-full items-center gap-2 rounded-xl px-3.5 text-left text-sm text-slate-900 transition-colors duration-200 hover:bg-white/80 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500/50 aria-[invalid=true]:ring-2 aria-[invalid=true]:ring-red-500/60 aria-expanded:ring-2 aria-expanded:ring-accent-500/40 dark:text-slate-100 dark:hover:bg-white/10'
