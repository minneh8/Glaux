import { memo, type ReactNode } from 'react'
import { isToday } from 'date-fns'
import { CalendarClock, PencilLine, Upload } from 'lucide-react'
import type { StudyEvent } from '../../types'
import { EVENT_TYPES } from '../../lib/eventTypes'
import { capitalize, fmtPt, fmtRange, fmtTime, tempoAte } from '../../lib/time'
import { GlassPanel } from '../ui/GlassPanel'

interface Props {
  dia: Date
  events: StudyEvent[]
  now: Date
  onSelect: (e: StudyEvent) => void
}

/** Painel de vidro à direita da visão Dia: próximo evento, entregas e avaliações do dia. */
export const ResumoDia = memo(function ResumoDia({ dia, events, now, onSelect }: Props) {
  const hoje = isToday(dia)
  const ordenados = [...events].sort((a, b) => a.start.getTime() - b.start.getTime())
  const proximo = hoje ? ordenados.find((e) => e.end > now) : ordenados[0]
  const entregas = ordenados.filter((e) => e.type === 'entrega')
  const avaliacoes = ordenados.filter((e) => e.type === 'prova')

  return (
    <GlassPanel as="aside" aria-label="Resumo do dia" className="flex w-full flex-col gap-5 overflow-y-auto p-5 lg:w-80 lg:shrink-0">
      <div>
        <p className="rotulo">Resumo do dia</p>
        <h2 className="mt-1 text-lg font-semibold text-slate-900 dark:text-white">{capitalize(fmtPt(dia, "EEEE, d 'de' MMMM"))}</h2>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          {events.length === 0 ? 'Nada marcado' : `${events.length} ${events.length === 1 ? 'atividade' : 'atividades'}`}
        </p>
      </div>

      <Secao titulo={hoje ? 'Próximo evento' : 'Primeiro evento'} icone={CalendarClock}>
        {proximo ? (
          <Linha event={proximo} onSelect={onSelect} detalhe={hoje && proximo.start > now ? tempoAte(proximo.start, now) : hoje ? 'agora' : fmtRange(proximo.start, proximo.end)} />
        ) : (
          <Vazio texto={hoje ? 'Mais nada hoje.' : 'Nenhum evento neste dia.'} />
        )}
      </Secao>

      <Secao titulo="Entregas do dia" icone={Upload}>
        {entregas.length ? entregas.map((e) => <Linha key={e.id} event={e} onSelect={onSelect} detalhe={e.entregue ? 'entregue' : (prazoReal(e) ?? `até ${fmtTime(e.end)}`)} />) : <Vazio texto="Nenhuma entrega." />}
      </Secao>

      <Secao titulo="Avaliações" icone={PencilLine}>
        {avaliacoes.length ? avaliacoes.map((e) => <Linha key={e.id} event={e} onSelect={onSelect} detalhe={prazoReal(e) ?? fmtRange(e.start, e.end)} />) : <Vazio texto="Nenhuma avaliação." />}
      </Secao>
    </GlassPanel>
  )
})

/** Reprogramado: o resumo mostra o prazo que vale, não o horário do card. */
const prazoReal = (e: StudyEvent) => (e.reprogramado && e.prazoReal ? `prazo ${fmtPt(e.prazoReal, 'd/MM HH:mm')}` : null)

function Secao({ titulo, icone: Icone, children }: { titulo: string; icone: typeof Upload; children: ReactNode }) {
  return (
    <section>
      <h3 className="rotulo mb-1.5 flex items-center gap-1.5">
        <Icone className="h-3.5 w-3.5" aria-hidden="true" />
        {titulo}
      </h3>
      <div className="-mx-2 flex flex-col gap-0.5">{children}</div>
    </section>
  )
}

const Vazio = ({ texto }: { texto: string }) => <p className="px-2 text-sm text-slate-500 dark:text-slate-400">{texto}</p>

function Linha({ event, detalhe, onSelect }: { event: StudyEvent; detalhe: string; onSelect: (e: StudyEvent) => void }) {
  const cfg = EVENT_TYPES[event.type]
  return (
    <button
      type="button"
      onClick={() => onSelect(event)}
      className="flex w-full items-center gap-2.5 rounded-xl px-2 py-1.5 text-left transition-colors hover:bg-slate-900/5 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:hover:bg-white/5"
    >
      <span className={`h-2 w-2 shrink-0 rounded-full ${cfg.dot}`} aria-hidden="true" />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium text-slate-900 dark:text-slate-100">{event.title}</span>
        {event.subjectName && <span className="block truncate text-xs text-slate-500 dark:text-slate-400">{event.subjectName}</span>}
      </span>
      <span className="shrink-0 text-xs tabular-nums text-slate-500 dark:text-slate-400">{detalhe}</span>
    </button>
  )
}
