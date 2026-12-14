import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import { CheckCircle2 } from 'lucide-react'
import { ease, useReduzirMovimento } from '../lib/motion'
import { adiarPilula, comecarVoo, terminarVoo, useNovidades } from '../lib/novidades'

/** Sem clique, a pílula some depois disso (e fica acessível pelo sino). */
const TEMPO_PILULA = 12_000
/** Duração do voo até o ícone de Matérias. */
const DURACAO_VOO = 0.45
/** Depois do voo, o badge da sidebar aparece; só então a tela muda. */
const ESPERA_BADGE = 280

/**
 * Pílula de vidro "Ver resumo da sincronização" (canto inferior central).
 * Ao clicar, encolhe e voa até o ícone de Matérias na sidebar (FLIP com
 * getBoundingClientRect, só transform e opacidade), o badge do total aparece
 * e a tela vai para /materias, onde os badges das matérias surgem um a um.
 */
export function PilulaSincronizacao() {
  const { pilula, voando } = useNovidades()
  const navigate = useNavigate()
  const reduzir = useReduzirMovimento()
  const ref = useRef<HTMLButtonElement>(null)
  const [destino, setDestino] = useState<{ x: number; y: number } | null>(null)

  useEffect(() => {
    if (!pilula || voando) return
    const t = window.setTimeout(adiarPilula, TEMPO_PILULA)
    return () => window.clearTimeout(t)
  }, [pilula, voando])

  const irParaMaterias = () => window.setTimeout(() => navigate('/materias'), reduzir ? 0 : ESPERA_BADGE)

  function abrir() {
    const el = ref.current
    const alvo = document.querySelector('[data-alvo-voo="materias"]')
    if (reduzir || !el || !alvo) {
      terminarVoo()
      irParaMaterias()
      return
    }
    // FLIP: a pílula fica onde está no layout e anda (translate) até o centro do ícone.
    const de = el.getBoundingClientRect()
    const para = alvo.getBoundingClientRect()
    setDestino({
      x: para.left + para.width / 2 - (de.left + de.width / 2),
      y: para.top + para.height / 2 - (de.top + de.height / 2),
    })
    comecarVoo()
  }

  function aoTerminarAnimacao() {
    if (!destino) return
    setDestino(null)
    terminarVoo()
    irParaMaterias()
  }

  return createPortal(
    <AnimatePresence>
      {pilula && (
        <div key="pilula" className="pointer-events-none fixed inset-x-0 bottom-6 z-40 flex justify-center px-4">
          <motion.button
            ref={ref}
            type="button"
            onClick={abrir}
            disabled={voando}
            initial={reduzir ? { opacity: 0 } : { opacity: 0, y: 12 }}
            animate={
              destino
                ? { x: destino.x, y: destino.y, scale: 0.12, opacity: [1, 1, 0] }
                : { opacity: 1, y: 0, x: 0, scale: 1 }
            }
            exit={{ opacity: 0, transition: { duration: 0.15 } }}
            transition={
              destino
                ? { duration: DURACAO_VOO, ease, opacity: { duration: DURACAO_VOO, times: [0, 0.7, 1] } }
                : { duration: 0.25, ease }
            }
            onAnimationComplete={aoTerminarAnimacao}
            className="glass pointer-events-auto flex h-12 origin-center items-center gap-2.5 rounded-full px-5 text-sm font-semibold text-slate-900 shadow-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-white"
          >
            <CheckCircle2 className="h-5 w-5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
            Ver resumo da sincronização
          </motion.button>
        </div>
      )}
    </AnimatePresence>,
    document.body,
  )
}
