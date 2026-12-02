import { useRef } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import { ArrowLeft, FileQuestion } from 'lucide-react'
import type { Materia } from '../data/mock'
import { getMateria, peekMateria } from '../services/api'
import { useAsync } from '../hooks/useAsync'
import { MATERIA_CORES } from '../lib/materiaColors'
import { useMotionPresets } from '../lib/motion'
import { PageHeader } from '../components/PageHeader'
import { GlassPanel } from '../components/ui/GlassPanel'
import { Segmented } from '../components/ui/Segmented'
import { useAmbientColor } from '../components/ui/AmbientBackground'
import { MateriaHero } from '../components/materias/detalhe/MateriaHero'
import { FocoAgora } from '../components/materias/detalhe/FocoAgora'
import { VisaoGeral } from '../components/materias/detalhe/VisaoGeral'
import { Materiais } from '../components/materias/detalhe/Materiais'
import { Resumos } from '../components/materias/detalhe/Resumos'
import { botaoPrincipal } from '../components/materias/detalhe/comum'

type Aba = 'visao-geral' | 'materiais' | 'resumos'

const ABAS: { id: Aba; label: string }[] = [
  { id: 'visao-geral', label: 'Visão geral' },
  { id: 'materiais', label: 'Materiais' },
  { id: 'resumos', label: 'Resumos' },
]

const voltarLink =
  'inline-flex items-center gap-1.5 rounded-lg text-sm font-medium text-slate-600 transition-colors hover:text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-slate-300 dark:hover:text-white'

/**
 * Detalhe da matéria. Uma coluna, no máximo 3 blocos por vez:
 * hero (como estou) → foco de agora (o que fazer) → seções.
 */
export function MateriaDetalhePage() {
  const { id = '' } = useParams()
  const { data, loading } = useAsync(() => getMateria(id), [id], peekMateria(id))
  const materia = data?.id === id ? data : undefined

  useAmbientColor(materia ? MATERIA_CORES[materia.cor].hex : undefined)

  return (
    <>
      <PageHeader title="Matérias" />
      {/* layoutScroll: a sigla e o nome "voam" do card para o hero considerando a rolagem. */}
      <motion.div layoutScroll className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl px-4 pb-16 pt-3 sm:px-6">
          {materia ? <Conteudo materia={materia} /> : loading ? <Carregando /> : <NaoEncontrada />}
        </div>
      </motion.div>
    </>
  )
}

function Conteudo({ materia }: { materia: Materia }) {
  const [params, setParams] = useSearchParams()
  const { staggerList, slideTab } = useMotionPresets()

  const abaParam = params.get('aba')
  const aba: Aba = ABAS.some((a) => a.id === abaParam) ? (abaParam as Aba) : 'visao-geral'
  // Cada troca de aba entra no histórico, para o "voltar" do navegador funcionar.
  const mudarAba = (nova: Aba) => setParams(nova === 'visao-geral' ? {} : { aba: nova })

  // Direção da troca (1 = aba à direita, -1 = à esquerda): o conteúdo entra por esse lado.
  const indice = ABAS.findIndex((a) => a.id === aba)
  const anterior = useRef({ indice, dir: 1 })
  if (anterior.current.indice !== indice) {
    anterior.current = { indice, dir: indice > anterior.current.indice ? 1 : -1 }
  }
  const dir = anterior.current.dir

  return (
    <div className="space-y-8">
      <div className="space-y-4">
        <Link to="/materias" className={voltarLink}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Matérias
        </Link>
        <MateriaHero materia={materia} />
      </div>

      <motion.div variants={staggerList.container} initial="hidden" animate="show" className="space-y-8">
        <motion.div variants={staggerList.item}>
          <FocoAgora materia={materia} />
        </motion.div>

        <motion.div variants={staggerList.item} className="space-y-5">
          <Segmented
            options={ABAS}
            value={aba}
            onChange={mudarAba}
            ariaLabel="Seções da matéria"
            layoutId="materia-aba"
            idPrefix="materia"
          />
          <AnimatePresence mode="wait" custom={dir} initial={false}>
            <motion.div
              key={aba}
              role="tabpanel"
              id="materia-panel"
              aria-labelledby={`materia-tab-${aba}`}
              custom={dir}
              variants={slideTab}
              initial="enter"
              animate="center"
              exit="exit"
            >
              {aba === 'visao-geral' && <VisaoGeral materia={materia} />}
              {aba === 'materiais' && <Materiais materia={materia} />}
              {aba === 'resumos' && <Resumos materia={materia} />}
            </motion.div>
          </AnimatePresence>
        </motion.div>
      </motion.div>
    </div>
  )
}

/** Skeletons no formato do hero e de 3 linhas. */
function Carregando() {
  return (
    <div className="space-y-8" role="status" aria-label="Carregando matéria">
      <div className="space-y-4">
        <div className="skeleton h-5 w-24 rounded-full" />
        <div className="skeleton h-48 rounded-3xl" />
      </div>
      <div className="space-y-3">
        <div className="skeleton h-4 w-full rounded-full" />
        <div className="skeleton h-4 w-5/6 rounded-full" />
        <div className="skeleton h-4 w-2/3 rounded-full" />
      </div>
      <span className="sr-only">Carregando…</span>
    </div>
  )
}

function NaoEncontrada() {
  return (
    <div className="grid min-h-[60vh] place-items-center">
      <GlassPanel as="section" className="flex w-full max-w-md flex-col items-center gap-3 px-6 py-12 text-center">
        <span className="grid h-14 w-14 place-items-center rounded-full bg-slate-900/[0.05] text-slate-600 dark:bg-white/[0.08] dark:text-slate-300">
          <FileQuestion className="h-6 w-6" aria-hidden="true" />
        </span>
        <h1 className="text-lg font-semibold text-slate-900 dark:text-white">Matéria não encontrada</h1>
        <p className="text-sm text-slate-700 dark:text-slate-300">O endereço pode estar incorreto ou a matéria foi removida do Canvas.</p>
        <Link to="/materias" className={`${botaoPrincipal} mt-2`}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Voltar para Matérias
        </Link>
      </GlassPanel>
    </div>
  )
}
