import { useCallback, useMemo, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { BookOpen, ExternalLink, FileText, PencilLine, Presentation, Search, SearchX, X, type LucideIcon } from 'lucide-react'
import type { CategoriaMaterial, Material, Materia } from '../../../data/mock'
import { CATEGORIAS, contarCategoria, fmtDiaMes, normalizar } from '../../../lib/materias'
import { useMotionPresets } from '../../../lib/motion'
import { Modal } from '../../Modal'
import { Segmented, type SegmentedOption } from '../../ui/Segmented'
import { cardSolido, textoVazio } from './comum'

type Filtro = 'todos' | CategoriaMaterial

/** Acima disso, aparece a busca. */
const LIMITE_BUSCA = 15

const ICONE: Record<CategoriaMaterial, LucideIcon> = {
  slide: Presentation,
  lista: PencilLine,
  livro: BookOpen,
}

export function Materiais({ materia }: { materia: Materia }) {
  const [filtro, setFiltro] = useState<Filtro>('todos')
  const [busca, setBusca] = useState('')
  const [pdf, setPdf] = useState<Material | null>(null)
  const fecharPdf = useCallback(() => setPdf(null), [])
  const { staggerList } = useMotionPresets()

  const opcoes: SegmentedOption<Filtro>[] = [
    { id: 'todos', label: 'Todos', count: materia.materiais.length },
    ...(['slide', 'lista', 'livro'] as const).map((c) => ({ id: c, label: CATEGORIAS[c].titulo, count: contarCategoria(materia, c) })),
  ]

  const comBusca = materia.materiais.length > LIMITE_BUSCA
  const termo = normalizar(busca.trim())

  const visiveis = useMemo(
    () =>
      [...materia.materiais]
        .sort((a, b) => b.publicadoEm.localeCompare(a.publicadoEm))
        .filter((m) => (filtro === 'todos' || m.categoria === filtro) && (!termo || normalizar(m.nome).includes(termo))),
    [materia.materiais, filtro, termo],
  )

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <Segmented options={opcoes} value={filtro} onChange={setFiltro} ariaLabel="Filtrar materiais por tipo" layoutId="materiais-filtro" />
        {comBusca && (
          <label className="relative block min-w-[12rem] flex-1">
            <span className="sr-only">Buscar material pelo nome</span>
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500 dark:text-slate-400" aria-hidden="true" />
            <input
              type="search"
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
              placeholder="Buscar material"
              className="glass-subtle h-10 w-full rounded-xl pl-10 pr-9 text-sm text-slate-900 placeholder:text-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-slate-100 dark:placeholder:text-slate-400 [&::-webkit-search-cancel-button]:hidden"
            />
            {busca && (
              <button
                type="button"
                onClick={() => setBusca('')}
                aria-label="Limpar busca"
                className="absolute right-2 top-1/2 grid h-7 w-7 -translate-y-1/2 place-items-center rounded-lg text-slate-500 hover:bg-slate-900/5 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/10 dark:hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </label>
        )}
      </div>

      <div className={`${cardSolido} p-2`}>
        {visiveis.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-4 py-10 text-center">
            <SearchX className="h-5 w-5 text-slate-500 dark:text-slate-400" aria-hidden="true" />
            <p className={textoVazio}>{termo ? 'Nenhum material encontrado com esse nome.' : 'Nenhum material neste tipo ainda.'}</p>
          </div>
        ) : (
          <motion.ul variants={staggerList.container} initial="hidden" animate="show" className="relative">
            {/* popLayout: quem sai some no lugar; quem fica desliza para a nova posição. */}
            <AnimatePresence mode="popLayout">
              {visiveis.map((m) => (
                <motion.li key={m.id} layout variants={staggerList.item} exit="exit">
                  <MaterialLinha material={m} novo={m.publicadoEm > materia.ultimoAcesso} onAbrir={setPdf} />
                </motion.li>
              ))}
            </AnimatePresence>
          </motion.ul>
        )}
      </div>

      <Modal open={pdf !== null} title={pdf?.nome ?? ''} onClose={fecharPdf}>
        <div className="flex flex-col items-center gap-3 rounded-xl bg-slate-50 px-4 py-10 text-center dark:bg-slate-900/50">
          <FileText className="h-8 w-8 text-slate-500 dark:text-slate-400" aria-hidden="true" />
          <p className="text-sm font-medium text-slate-700 dark:text-slate-300">Visualização do PDF em breve</p>
        </div>
      </Modal>
    </div>
  )
}

function MaterialLinha({ material, novo, onAbrir }: { material: Material; novo: boolean; onAbrir: (m: Material) => void }) {
  const Icone = ICONE[material.categoria]
  return (
    <button
      type="button"
      onClick={() => onAbrir(material)}
      className="group flex w-full items-center gap-3 rounded-2xl px-3 py-3 text-left transition-colors duration-150 hover:bg-slate-900/[0.04] focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-accent-500 dark:hover:bg-white/[0.05]"
    >
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-slate-900/[0.05] text-slate-600 dark:bg-white/[0.06] dark:text-slate-300">
        <Icone className="h-4 w-4" aria-label={CATEGORIAS[material.categoria].singular} />
      </span>
      <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-900 dark:text-slate-100" title={material.nome}>
        {material.nome}
      </span>
      {novo && <span className="shrink-0 rounded-full bg-accent px-2 py-0.5 text-[11px] font-semibold text-accent-contrast">Novo</span>}
      <span className="w-14 shrink-0 text-right text-xs tabular-nums text-slate-600 dark:text-slate-400">{fmtDiaMes(material.publicadoEm)}</span>
      <ExternalLink
        className="h-4 w-4 shrink-0 text-slate-500 opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100 dark:text-slate-400"
        aria-hidden="true"
      />
    </button>
  )
}
