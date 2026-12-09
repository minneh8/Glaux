import { AnimatePresence, motion } from 'motion/react'
import { useReduzirMovimento } from '../../lib/motion'

interface Props {
  n: number
  /** Atraso da entrada, em segundos (badges que aparecem um por um). */
  atraso?: number
  className?: string
  /** Texto para leitores de tela; o número sozinho não diz o que é. */
  rotulo?: string
}

/**
 * Badge de novidades, como notificação de app: círculo na cor de destaque com
 * número branco. Entra com escala 0 → 1 (mola amortecida, sem overshoot visível)
 * e troca o número com fade. Com "Reduzir animações", só fade.
 */
export function BadgeNovidade({ n, atraso = 0, className = '', rotulo }: Props) {
  const reduzir = useReduzirMovimento()
  return (
    <AnimatePresence>
      {n > 0 && (
        <motion.span
          key="badge"
          initial={reduzir ? { opacity: 0 } : { opacity: 0, scale: 0 }}
          animate={reduzir ? { opacity: 1 } : { opacity: 1, scale: 1 }}
          exit={reduzir ? { opacity: 0 } : { opacity: 0, scale: 0.6 }}
          transition={
            reduzir
              ? { duration: 0.2, delay: atraso }
              : { type: 'spring', stiffness: 380, damping: 30, delay: atraso, opacity: { duration: 0.15, delay: atraso } }
          }
          className={`pointer-events-none grid h-5 min-w-5 place-items-center rounded-full bg-accent px-1.5 text-[11px] font-bold leading-none text-white shadow-sm ring-2 ring-white dark:ring-slate-900 ${className}`}
          role="status"
          aria-label={rotulo ?? `${n} ${n === 1 ? 'novidade' : 'novidades'}`}
        >
          <AnimatePresence mode="popLayout" initial={false}>
            <motion.span
              key={n}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.18 }}
              aria-hidden="true"
            >
              {n > 99 ? '99+' : n}
            </motion.span>
          </AnimatePresence>
        </motion.span>
      )}
    </AnimatePresence>
  )
}
