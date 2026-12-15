import { memo, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent } from 'react'
import {
  DndContext,
  DragOverlay,
  MouseSensor,
  TouchSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
} from '@dnd-kit/core'
import { addDays, differenceInCalendarDays, format, isSameDay, isSameMonth, isToday, startOfMonth } from 'date-fns'
import { History } from 'lucide-react'
import type { StudyEvent } from '../../types'
import { EVENT_TYPES } from '../../lib/eventTypes'
import { capitalize, fmtPt, fmtTime, pluralAtividades, weekStart } from '../../lib/time'
import { podeArrastar } from '../../lib/reprogramacao'
import { DICA_REPROGRAMADO } from './GradeTempo'

const MAX_CHIPS = 3
/** Avaliações e prazos primeiro; depois por horário. */
const PRIORIDADE: Record<string, number> = { prova: 0, entrega: 1 }
const ordenar = (a: StudyEvent, b: StudyEvent) =>
  (PRIORIDADE[a.type] ?? 2) - (PRIORIDADE[b.type] ?? 2) || a.start.getTime() - b.start.getTime()

interface Props {
  anchor: Date
  events: StudyEvent[]
  onDia: (d: Date) => void
  onNovoDia: (d: Date) => void
  onSelect: (e: StudyEvent) => void
  onVerMais: (eventos: StudyEvent[], titulo: string) => void
  onMover: (e: StudyEvent, inicio: Date, fim: Date) => void
}

/** Mês em grade 7×6: hoje destacado, dias de outros meses esmaecidos. */
export const VisaoMes = memo(function VisaoMes({ anchor, events, onDia, onNovoDia, onSelect, onVerMais, onMover }: Props) {
  const dias = useMemo(() => {
    const ini = weekStart(startOfMonth(anchor))
    return Array.from({ length: 42 }, (_, i) => addDays(ini, i))
  }, [anchor])
  const porDia = useMemo(() => dias.map((d) => events.filter((e) => isSameDay(e.start, d)).sort(ordenar)), [dias, events])
  const [ativo, setAtivo] = useState<StudyEvent | null>(null)
  const sensores = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 5 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 300, tolerance: 8 } }),
  )

  function aoComecar(e: DragStartEvent) {
    setAtivo((e.active.data.current as { event: StudyEvent }).event)
  }
  function aoSoltar(e: DragEndEvent) {
    const ev = ativo
    setAtivo(null)
    if (!ev || !e.over) return
    const destino = new Date(`${String(e.over.id).slice(4)}T00:00:00`)
    const dias_ = differenceInCalendarDays(destino, ev.start)
    if (dias_ !== 0) onMover(ev, addDays(ev.start, dias_), addDays(ev.end, dias_))
  }

  return (
    <DndContext sensors={sensores} onDragStart={aoComecar} onDragEnd={aoSoltar} onDragCancel={() => setAtivo(null)}>
      <div className="flex h-full flex-col overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200 dark:bg-slate-800 dark:ring-slate-700">
        <div className="grid grid-cols-7 border-b border-slate-200 dark:border-slate-700">
          {dias.slice(0, 7).map((d) => (
            <div key={d.getDay()} className="py-2 text-center text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              {fmtPt(d, 'EEE').replace('.', '')}
            </div>
          ))}
        </div>
        <div className="grid min-h-0 flex-1 grid-cols-7 grid-rows-6">
          {dias.map((d, i) => (
            <CelulaDia
              key={d.toISOString()}
              dia={d}
              doMes={isSameMonth(d, anchor)}
              events={porDia[i]}
              arrastandoId={ativo?.id ?? null}
              onDia={onDia}
              onNovoDia={onNovoDia}
              onSelect={onSelect}
              onVerMais={onVerMais}
            />
          ))}
        </div>
      </div>
      <DragOverlay dropAnimation={null}>{ativo ? <Chip event={ativo} flutuante /> : null}</DragOverlay>
    </DndContext>
  )
})

interface CelulaProps {
  dia: Date
  doMes: boolean
  events: StudyEvent[]
  arrastandoId: string | null
  onDia: (d: Date) => void
  onNovoDia: (d: Date) => void
  onSelect: (e: StudyEvent) => void
  onVerMais: (eventos: StudyEvent[], titulo: string) => void
}

function CelulaDia({ dia, doMes, events, arrastandoId, onDia, onNovoDia, onSelect, onVerMais }: CelulaProps) {
  const { setNodeRef, isOver } = useDroppable({ id: `dia-${format(dia, 'yyyy-MM-dd')}` })
  const hoje = isToday(dia)
  const visiveis = events.slice(0, MAX_CHIPS)
  const resto = events.length - visiveis.length
  // Clique abre o dia; duplo clique cria um evento. O clique espera um instante para não brigar com o duplo.
  const timer = useRef<number>()
  const titulo = capitalize(fmtPt(dia, "EEEE, d 'de' MMMM"))

  return (
    <div
      ref={setNodeRef}
      onClick={(e) => {
        if (e.target !== e.currentTarget && !(e.target as HTMLElement).dataset.celula) return
        window.clearTimeout(timer.current)
        timer.current = window.setTimeout(() => onDia(dia), 220)
      }}
      onDoubleClick={(e) => {
        if (e.target !== e.currentTarget && !(e.target as HTMLElement).dataset.celula) return
        window.clearTimeout(timer.current)
        onNovoDia(dia)
      }}
      className={`flex min-h-0 cursor-pointer flex-col gap-1 overflow-hidden border-b border-l border-slate-200 p-1.5 transition-colors first:border-l-0 dark:border-slate-700 ${
        isOver ? 'bg-accent/10' : hoje ? 'bg-accent-50/70 dark:bg-accent-500/[0.08]' : 'hover:bg-slate-900/[0.02] dark:hover:bg-white/[0.03]'
      } ${doMes ? '' : 'opacity-45'}`}
      title={`${titulo}: clique para ver o dia, duplo clique para criar um evento`}
    >
      <button
        type="button"
        data-celula="1"
        onClick={(e) => {
          e.stopPropagation()
          onDia(dia)
        }}
        className={`grid h-7 w-7 shrink-0 place-items-center self-start rounded-full text-xs font-semibold tabular-nums focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 ${
          hoje ? 'bg-accent text-accent-contrast' : 'text-slate-700 hover:bg-slate-900/5 dark:text-slate-200 dark:hover:bg-white/10'
        }`}
        aria-label={`Ver ${titulo}`}
      >
        {dia.getDate()}
      </button>
      {visiveis.map((e) => (
        <ChipArrastavel key={e.id} event={e} escondido={e.id === arrastandoId} onSelect={onSelect} />
      ))}
      {resto > 0 && (
        <button
          type="button"
          onClick={(ev) => {
            ev.stopPropagation()
            onVerMais(events, `${pluralAtividades(events.length)} em ${titulo.toLowerCase()}`)
          }}
          className="self-start rounded-md px-1.5 text-[11px] font-semibold text-slate-600 hover:bg-slate-900/5 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-slate-300 dark:hover:bg-white/10"
        >
          +{resto}
        </button>
      )}
    </div>
  )
}

function ChipArrastavel({ event, escondido, onSelect }: { event: StudyEvent; escondido: boolean; onSelect: (e: StudyEvent) => void }) {
  const { setNodeRef, listeners, attributes } = useDraggable({ id: event.id, data: { event }, disabled: !podeArrastar(event) })
  return (
    <div ref={setNodeRef} className={escondido ? 'opacity-30' : ''}>
      <Chip
        event={event}
        botao={{
          ...listeners,
          ...attributes,
          role: 'button',
          tabIndex: 0,
          onClick: (e: ReactMouseEvent) => {
            e.stopPropagation()
            onSelect(event)
          },
        }}
      />
    </div>
  )
}

function Chip({ event, flutuante = false, botao }: { event: StudyEvent; flutuante?: boolean; botao?: Record<string, unknown> }) {
  const cfg = EVENT_TYPES[event.type]
  return (
    <button
      type="button"
      {...botao}
      data-evento-id={event.id}
      title={`${event.title} · ${fmtTime(event.start)}${event.reprogramado ? `\n${DICA_REPROGRAMADO}` : ''}`}
      aria-label={`${cfg.label}: ${event.title}, ${fmtTime(event.start)}${event.reprogramado ? ' (reprogramado)' : ''}`}
      className={`flex w-full min-w-0 items-center gap-1 truncate rounded-md border-l-[3px] px-1.5 py-0.5 text-left text-[11px] font-medium leading-tight focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 ${cfg.card} ${
        flutuante ? 'scale-[1.03] shadow-lg' : ''
      } ${podeArrastar(event) ? 'cursor-grab' : ''}`}
    >
      {event.reprogramado && <History className="h-2.5 w-2.5 shrink-0 opacity-80" aria-hidden="true" />}
      <span className="shrink-0 tabular-nums opacity-80">{fmtTime(event.start)}</span>
      <span className="min-w-0 truncate">{event.title}</span>
    </button>
  )
}
