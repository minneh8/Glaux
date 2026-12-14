import { ChevronLeft, ChevronRight, Plus } from 'lucide-react'
import type { ViewId } from '../types'
import { capitalize, fmtPt, pluralAtividades } from '../lib/time'
import { GlauxMarca } from './GlauxLogo'
import { HeaderActions, iconBtn } from './HeaderActions'
import { SegmentedControl } from './SegmentedControl'
import { GlassPanel } from './ui/GlassPanel'
import { botaoPrincipal } from './ui/estilos'

const VIEWS: { id: ViewId; label: string }[] = [
  { id: 'dia', label: 'Dia' },
  { id: 'semana', label: 'Semana' },
  { id: 'mes', label: 'Mês' },
]

const NAV: Record<ViewId, { antes: string; depois: string; periodo: string }> = {
  dia: { antes: 'Dia anterior', depois: 'Próximo dia', periodo: 'neste dia' },
  semana: { antes: 'Semana anterior', depois: 'Próxima semana', periodo: 'nesta semana' },
  mes: { antes: 'Mês anterior', depois: 'Próximo mês', periodo: 'neste mês' },
}

interface Props {
  anchor: Date
  /** Atividades do período visível. */
  contagem: number
  view: ViewId
  onViewChange: (v: ViewId) => void
  onToday: () => void
  onPrev: () => void
  onNext: () => void
  onNovo: () => void
}

/** Cabeçalho do calendário. Atalhos: D, S, M (visões) e T (hoje). */
export function Header({ anchor, contagem, view, onViewChange, onToday, onPrev, onNext, onNovo }: Props) {
  const nav = NAV[view]
  const titulo = view === 'dia' ? capitalize(fmtPt(anchor, "EEEE, d 'de' MMMM")) : capitalize(fmtPt(anchor, 'MMMM yyyy'))
  return (
    <GlassPanel as="header" className="relative z-30 mb-3 flex shrink-0 flex-wrap items-center gap-x-6 gap-y-3 px-5 py-3">
      <div className="flex min-w-0 items-center gap-3">
        <GlauxMarca />
        <span className="hidden h-8 w-px shrink-0 bg-slate-900/10 sm:block dark:bg-white/15" aria-hidden="true" />
        <div className="min-w-0">
          <h1 className="text-lg font-semibold leading-tight">Seu calendário</h1>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            {pluralAtividades(contagem)} {nav.periodo}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onToday}
          title="Hoje (T)"
          aria-keyshortcuts="T"
          className="h-10 rounded-xl border border-slate-300 bg-white px-4 text-sm font-medium text-slate-800 shadow-sm transition-colors duration-200 hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
        >
          Hoje
        </button>
        <button type="button" onClick={onPrev} className={iconBtn} aria-label={nav.antes} title={nav.antes}>
          <ChevronLeft className="h-5 w-5" />
        </button>
        <button type="button" onClick={onNext} className={iconBtn} aria-label={nav.depois} title={nav.depois}>
          <ChevronRight className="h-5 w-5" />
        </button>
        <span className="ml-1 min-w-[9rem] text-lg font-semibold" aria-live="polite">
          {titulo}
        </span>
      </div>

      <SegmentedControl options={VIEWS} value={view} onChange={onViewChange} ariaLabel="Visualização do calendário (atalhos D, S e M)" />

      <button type="button" onClick={onNovo} className={`${botaoPrincipal} h-10`}>
        <Plus className="h-4 w-4" aria-hidden="true" />
        Novo evento
      </button>

      <HeaderActions />
    </GlassPanel>
  )
}
