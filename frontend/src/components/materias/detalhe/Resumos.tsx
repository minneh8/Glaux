import { memo, useCallback, useRef, useState, type ReactNode } from 'react'
import { motion } from 'motion/react'
import { NotebookPen, Sparkles } from 'lucide-react'
import type { Materia, Resumo } from '../../../data/mock'
import { capitalize, fmtPt } from '../../../lib/time'
import { fmtDiaMes } from '../../../lib/materias'
import { MATERIA_CORES } from '../../../lib/materiaColors'
import { modalSpring, useMotionPresets } from '../../../lib/motion'
import { useToast } from '../../Toast'
import { CenterModal } from '../../ui/CenterModal'
import { botaoSecundario, cardSolido, textoVazio } from './comum'

/** Primeiro parágrafo do resumo (pula títulos e itens de lista). */
function previa(conteudo: string) {
  return conteudo.split('\n').find((l) => l.trim() && !l.startsWith('#') && !l.startsWith('-')) ?? ''
}

export function Resumos({ materia }: { materia: Materia }) {
  const toast = useToast()
  const { staggerList } = useMotionPresets()
  const [aberto, setAberto] = useState<Resumo | null>(null)
  const fechar = useCallback(() => setAberto(null), [])
  // Mantém o conteúdo visível enquanto o painel faz a animação de saída.
  const ultimo = useRef<Resumo | null>(null)
  if (aberto) ultimo.current = aberto
  const exibido = ultimo.current

  const resumos = [...materia.resumos].sort((a, b) => b.criadoEm.localeCompare(a.criadoEm))

  if (resumos.length === 0) {
    return (
      <div className={`${cardSolido} flex flex-col items-center gap-3 px-6 py-12 text-center`}>
        <span className="grid h-14 w-14 place-items-center rounded-full bg-slate-900/[0.05] text-slate-600 dark:bg-white/[0.06] dark:text-slate-300">
          <NotebookPen className="h-6 w-6" aria-hidden="true" />
        </span>
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">Nenhum resumo ainda</h2>
        <p className={`max-w-sm ${textoVazio}`}>O Agente Tutor pode montar um resumo das aulas desta matéria para você revisar com calma.</p>
        <button type="button" onClick={() => toast('Em breve: Agente Tutor')} className={`${botaoSecundario} mt-1`}>
          <Sparkles className="h-4 w-4" aria-hidden="true" /> Gerar o primeiro resumo
        </button>
      </div>
    )
  }

  return (
    <>
      <motion.ul variants={staggerList.container} initial="hidden" animate="show" className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {resumos.map((r) => (
          <motion.li key={r.id} variants={staggerList.item}>
            <ResumoCard resumo={r} onAbrir={setAberto} />
          </motion.li>
        ))}
      </motion.ul>

      <CenterModal
        open={aberto !== null}
        onClose={fechar}
        tamanho="lg"
        label={exibido ? `Resumo: ${exibido.titulo}` : 'Resumo'}
        layoutId={exibido ? resumoLayoutId(exibido.id) : undefined}
        contentKey={exibido?.id}
        art={{ nome: materia.nome, sigla: materia.sigla, cor: MATERIA_CORES[materia.cor].hex }}
        header={
          exibido && (
            <>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                Resumo · {capitalize(fmtPt(new Date(exibido.criadoEm), "d 'de' MMMM"))}
              </p>
              <h2 className="mt-2 text-xl font-semibold leading-snug text-slate-900 dark:text-white">{exibido.titulo}</h2>
              <p className="mt-1 text-sm text-slate-700 dark:text-slate-200">{materia.nome}</p>
            </>
          )
        }
      >
        {exibido && <TextoResumo conteudo={exibido.conteudo} />}
      </CenterModal>
    </>
  )
}

const resumoLayoutId = (id: string) => `resumo-${id}`

/** Card do resumo. Memo + `layoutId`: o modal sai deste card e volta para ele. */
const ResumoCard = memo(function ResumoCard({ resumo, onAbrir }: { resumo: Resumo; onAbrir: (r: Resumo) => void }) {
  const { hoverLift } = useMotionPresets()
  return (
    <motion.button
      type="button"
      layoutId={resumoLayoutId(resumo.id)}
      onClick={() => onAbrir(resumo)}
      aria-haspopup="dialog"
      {...hoverLift}
      // O hover usa a transição curta; a expansão para o modal usa a spring.
      transition={{ ...hoverLift.transition, layout: modalSpring }}
      style={{ borderRadius: 24 }}
      className={`${cardSolido} flex h-full w-full flex-col p-5 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500`}
    >
      <span className="flex items-start justify-between gap-3">
        <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">{resumo.titulo}</span>
        <span className="shrink-0 text-xs text-slate-600 dark:text-slate-400">{fmtDiaMes(resumo.criadoEm)}</span>
      </span>
      <span className="mt-2 line-clamp-3 text-sm leading-relaxed text-slate-700 dark:text-slate-300">{previa(resumo.conteudo)}</span>
    </motion.button>
  )
})

/** Formata a marcação simples do resumo: "## Título", "- item" e parágrafos. */
function TextoResumo({ conteudo }: { conteudo: string }) {
  const blocos: ReactNode[] = []
  let itens: string[] = []

  const fecharLista = () => {
    if (itens.length === 0) return
    blocos.push(
      <ul key={`ul-${blocos.length}`} className="mt-2 list-disc space-y-1.5 pl-5 marker:text-slate-400 dark:marker:text-slate-500">
        {itens.map((t, i) => (
          <li key={i}>{t}</li>
        ))}
      </ul>,
    )
    itens = []
  }

  for (const linha of conteudo.split('\n')) {
    const t = linha.trim()
    if (t.startsWith('- ')) {
      itens.push(t.slice(2))
      continue
    }
    fecharLista()
    if (t.startsWith('#')) {
      blocos.push(
        <h3 key={`h-${blocos.length}`} className="mt-7 text-sm font-semibold text-slate-900 first:mt-0 dark:text-white">
          {t.replace(/^#+\s*/, '')}
        </h3>,
      )
    } else if (t) {
      blocos.push(
        <p key={`p-${blocos.length}`} className="mt-2">
          {t}
        </p>,
      )
    }
  }
  fecharLista()

  return <div className="text-sm leading-relaxed text-slate-800 dark:text-slate-200">{blocos}</div>
}
