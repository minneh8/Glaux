import { memo, useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type RefObject } from 'react'
import {
  DndContext,
  DragOverlay,
  MouseSensor,
  TouchSensor,
  useDndMonitor,
  useDraggable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
  type Modifier,
} from '@dnd-kit/core'
import { motion } from 'motion/react'
import { addDays, addMinutes, isSameDay, isToday, startOfDay } from 'date-fns'
import { CalendarCheck2, History } from 'lucide-react'
import type { StudyEvent } from '../../types'
import { EVENT_TYPES } from '../../lib/eventTypes'
import { layoutDay, type Cluster } from '../../lib/layout'
import { MATERIA_CORES } from '../../lib/materiaColors'
import { podeArrastar } from '../../lib/reprogramacao'
import { END_HOUR, HOUR_HEIGHT, START_HOUR, capitalize, fmtPt, fmtRange, fmtTime, pluralAtividades, timeToPx } from '../../lib/time'
import { HourLabels } from '../WeekView'

const GRID_HEIGHT = (END_HOUR - START_HOUR) * HOUR_HEIGHT
const HOURS = Array.from({ length: END_HOUR - START_HOUR }, (_, i) => START_HOUR + i)
/** Encaixe de 15 em 15 minutos. */
const PASSO_MIN = 15
const PASSO_PX = (HOUR_HEIGHT * PASSO_MIN) / 60
const CHIP_HEIGHT = 24
const SUFIXO_FIM = '::fim'
export const DICA_REPROGRAMADO = 'Reprogramado por você (a data original não mudou)'

interface Props {
  dias: Date[]
  events: StudyEvent[]
  now: Date
  /** Visão Dia: coluna única, larga, com até 3 raias. */
  largo?: boolean
  onSelect: (e: StudyEvent) => void
  onVerMais: (eventos: StudyEvent[], titulo: string) => void
  onMover: (e: StudyEvent, inicio: Date, fim: Date, redimensionou: boolean) => void
  onNovo: (inicio: Date, fim: Date) => void
}

type Arraste = { event: StudyEvent; modo: 'mover' | 'fim'; diaIndice: number }

/**
 * Minutos que `base` anda com o arraste, parando nos quartos de hora mesmo que o evento comece
 * fora deles (prazos do Canvas às 23:59). Sem movimento vertical, o horário fica como está.
 */
const minutosDoPx = (px: number, base: number) => {
  const passos = Math.round(px / PASSO_PX)
  return passos === 0 ? 0 : (Math.round(base / PASSO_MIN + passos) * PASSO_MIN) - base
}
const rotuloDia = (d: Date) => capitalize(fmtPt(d, 'EEE').replace('.', ''))

/** Converte o deslocamento do arraste (px) em dias e minutos, já encaixados e dentro da grade. */
function encaixar(a: Arraste, dx: number, dy: number, larguraColuna: number, totalDias: number) {
  const { event, modo, diaIndice } = a
  const dias = modo === 'mover' && totalDias > 1 && larguraColuna > 0 ? Math.round(dx / larguraColuna) : 0
  const diasOk = Math.max(-diaIndice, Math.min(totalDias - 1 - diaIndice, dias))
  const topoMin = (event.start.getHours() - START_HOUR) * 60 + event.start.getMinutes()
  const fimMin = (event.end.getHours() - START_HOUR) * 60 + event.end.getMinutes()
  const limite = (END_HOUR - START_HOUR) * 60
  if (modo === 'mover') {
    // O que já está fora da grade (prazo às 23:59) não é empurrado para dentro ao trocar só o dia.
    const minutos = Math.max(Math.min(0, -topoMin), Math.min(Math.max(0, limite - fimMin), minutosDoPx(dy, topoMin)))
    return { dias: diasOk, minutos, inicio: addMinutes(addDays(event.start, diasOk), minutos), fim: addMinutes(addDays(event.end, diasOk), minutos) }
  }
  // Redimensionar: só o fim anda, com no mínimo 15 min de duração.
  const duracao = fimMin - topoMin
  const minutos = Math.max(Math.min(0, PASSO_MIN - duracao), Math.min(Math.max(0, limite - fimMin), minutosDoPx(dy, fimMin)))
  return { dias: 0, minutos, inicio: event.start, fim: addMinutes(event.end, minutos) }
}

/**
 * Grade de horários (Dia e Semana) com edição por arraste:
 * - arrastar o card muda dia e horário (encaixe de 15 min); a borda de baixo muda a duração;
 * - Esc cancela; no toque, segurar 300 ms para começar;
 * - clicar num horário vazio cria um evento ali; arrastar no vazio seleciona o intervalo.
 * Durante o arraste só a cópia flutuante (transform) e a prévia mudam; salva ao soltar.
 */
export const GradeTempo = memo(function GradeTempo({ dias, events, now, largo = false, onSelect, onVerMais, onMover, onNovo }: Props) {
  const porDia = useMemo(() => dias.map((d) => events.filter((e) => isSameDay(e.start, d))), [dias, events])
  const scrollRef = useRef<HTMLDivElement>(null)
  const colunaRef = useRef<HTMLDivElement>(null)
  const larguraColuna = useRef(0)
  const [ativo, setAtivo] = useState<Arraste | null>(null)
  const ativoRef = useRef<Arraste | null>(null)
  /** Um clique logo depois de soltar não abre o modal. */
  const soltouAgora = useRef(false)

  const sensores = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 5 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 300, tolerance: 8 } }),
  )

  // Ao abrir, rola até perto da hora atual (se a semana/dia contém hoje).
  const temHoje = dias.some((d) => isToday(d))
  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTop = temHoje ? Math.max(0, timeToPx(now) - 2 * HOUR_HEIGHT) : 0
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [temHoje, dias[0].getTime()])

  const encaixe = useCallback<Modifier>(({ transform }) => {
    const a = ativoRef.current
    if (!a) return transform
    const { dias: dd, minutos } = encaixar(a, transform.x, transform.y, larguraColuna.current, dias.length)
    return { ...transform, x: dd * larguraColuna.current, y: (minutos / PASSO_MIN) * PASSO_PX }
  }, [dias.length])

  function aoComecar(e: DragStartEvent) {
    const d = e.active.data.current as { event: StudyEvent; modo: 'mover' | 'fim' }
    larguraColuna.current = colunaRef.current?.offsetWidth ?? 0
    const a = { ...d, diaIndice: dias.findIndex((x) => isSameDay(x, d.event.start)) }
    ativoRef.current = a
    setAtivo(a)
  }

  function aoSoltar(e: DragEndEvent) {
    const a = ativoRef.current
    ativoRef.current = null
    setAtivo(null)
    soltouAgora.current = true
    window.setTimeout(() => (soltouAgora.current = false), 0)
    if (!a) return
    const r = encaixar(a, e.delta.x, e.delta.y, larguraColuna.current, dias.length)
    if (r.dias !== 0 || r.minutos !== 0) onMover(a.event, r.inicio, r.fim, a.modo === 'fim')
  }

  function aoCancelar() {
    ativoRef.current = null
    setAtivo(null)
  }

  const selecionar = useCallback((ev: StudyEvent) => {
    if (!soltouAgora.current) onSelect(ev)
  }, [onSelect])

  const cols = largo ? 'grid-cols-[3.5rem_minmax(0,1fr)]' : 'grid-cols-[3.5rem_repeat(7,minmax(0,1fr))]'

  return (
    <DndContext sensors={sensores} onDragStart={aoComecar} onDragEnd={aoSoltar} onDragCancel={aoCancelar} autoScroll={{ threshold: { x: 0, y: 0.15 } }}>
      <div className="flex h-full flex-col overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-slate-200 transition-colors duration-200 dark:bg-slate-800 dark:ring-slate-700">
        <div ref={scrollRef} className="min-h-0 flex-1 overflow-auto">
          <div className={largo ? '' : 'min-w-[760px]'}>
            <div className={`grid ${cols} sticky top-0 z-30 border-b border-slate-200 bg-white transition-colors duration-200 dark:border-slate-700 dark:bg-slate-800`}>
              <div className="flex items-end justify-center pb-2 text-[11px] font-medium text-slate-500 dark:text-slate-400">GMT-3</div>
              {dias.map((dia) => {
                const hoje = isToday(dia)
                return (
                  <div
                    key={dia.toISOString()}
                    className={`border-l border-slate-200 py-3 text-center dark:border-slate-700 ${hoje ? 'bg-accent-50 dark:bg-accent-500/15' : ''}`}
                    title={capitalize(fmtPt(dia, "EEEE, d 'de' MMMM"))}
                  >
                    <div className={`text-[11px] font-semibold uppercase tracking-wider ${hoje ? 'text-accent-700 dark:text-accent-300' : 'text-slate-500 dark:text-slate-400'}`}>
                      {fmtPt(dia, largo ? 'EEEE' : 'EEE').replace('.', '')}
                    </div>
                    <div className={`mt-0.5 text-2xl font-semibold ${hoje ? 'text-accent-700 dark:text-accent-300' : ''}`}>{dia.getDate()}</div>
                  </div>
                )
              })}
            </div>

            <div className={`grid ${cols}`}>
              <HourLabels />
              {dias.map((dia, i) => (
                <ColunaDia
                  key={dia.toISOString()}
                  medida={i === 0 ? colunaRef : undefined}
                  dia={dia}
                  events={porDia[i]}
                  now={now}
                  maxRaias={largo ? 3 : 2}
                  ativoId={ativo?.event.id ?? null}
                  modoAtivo={ativo?.modo ?? null}
                  onSelect={selecionar}
                  onVerMais={onVerMais}
                  onNovo={onNovo}
                />
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Cópia que segue o ponteiro (só transform). Sem animação de volta: ao soltar, o card já está no lugar novo. */}
      <DragOverlay dropAnimation={null} modifiers={[encaixe]}>
        {ativo?.modo === 'mover' ? <CartaoFlutuante event={ativo.event} largura={larguraColuna.current} totalDias={dias.length} diaIndice={ativo.diaIndice} /> : null}
      </DragOverlay>
    </DndContext>
  )
})

// ---------------------------------------------------------------------------
// Coluna de um dia
// ---------------------------------------------------------------------------
interface ColunaProps {
  dia: Date
  events: StudyEvent[]
  now: Date
  maxRaias: number
  ativoId: string | null
  modoAtivo: 'mover' | 'fim' | null
  onSelect: (e: StudyEvent) => void
  onVerMais: (eventos: StudyEvent[], titulo: string) => void
  onNovo: (inicio: Date, fim: Date) => void
  /** A primeira coluna informa a largura (para converter o arraste horizontal em dias). */
  medida?: RefObject<HTMLDivElement>
}

const ColunaDia = memo(function ColunaDia({ dia, events, now, maxRaias, ativoId, modoAtivo, onSelect, onVerMais, onNovo, medida }: ColunaProps) {
  const hoje = isToday(dia)
  const clusters = useMemo(() => layoutDay(events), [events])
  const nowTop = timeToPx(now)
  const [selecao, setSelecao] = useState<{ a: number; b: number } | null>(null)
  const inicioPx = useRef(0)

  // Clique ou arraste no espaço vazio: novo evento naquele horário/intervalo.
  const horaDoPx = (px: number, arredondar: (x: number) => number) => {
    const min = arredondar(px / PASSO_PX) * PASSO_MIN
    return addMinutes(startOfDay(dia), START_HOUR * 60 + Math.max(0, Math.min((END_HOUR - START_HOUR) * 60, min)))
  }
  function aoApertar(e: ReactPointerEvent<HTMLDivElement>) {
    if (e.button !== 0 || e.target !== e.currentTarget) return
    const y = e.clientY - e.currentTarget.getBoundingClientRect().top
    inicioPx.current = y
    setSelecao({ a: y, b: y })
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  function aoMover(e: ReactPointerEvent<HTMLDivElement>) {
    if (!selecao) return
    const y = e.clientY - e.currentTarget.getBoundingClientRect().top
    setSelecao({ a: inicioPx.current, b: Math.max(0, Math.min(GRID_HEIGHT, y)) })
  }
  function aoSoltar() {
    if (!selecao) return
    const { a, b } = selecao
    setSelecao(null)
    if (Math.abs(b - a) < 6) {
      const inicio = horaDoPx(a, Math.floor)
      onNovo(inicio, addMinutes(inicio, 60))
      return
    }
    const inicio = horaDoPx(Math.min(a, b), Math.floor)
    const fim = horaDoPx(Math.max(a, b), Math.ceil)
    onNovo(inicio, fim > inicio ? fim : addMinutes(inicio, PASSO_MIN))
  }

  const selTopo = selecao ? (Math.floor(Math.min(selecao.a, selecao.b) / PASSO_PX) * PASSO_PX) : 0
  const selFim = selecao ? Math.max(selTopo + PASSO_PX, Math.ceil(Math.max(selecao.a, selecao.b) / PASSO_PX) * PASSO_PX) : 0

  return (
    <div
      ref={medida}
      className={`hatch relative cursor-cell touch-pan-y select-none border-l border-slate-200 dark:border-slate-700 ${hoje ? 'bg-accent-50/70 dark:bg-accent-500/[0.08]' : ''}`}
      style={{ height: GRID_HEIGHT }}
      onPointerDown={aoApertar}
      onPointerMove={aoMover}
      onPointerUp={aoSoltar}
      onPointerCancel={() => setSelecao(null)}
      aria-label={`${capitalize(fmtPt(dia, "EEEE, d 'de' MMMM"))}: clique num horário vazio para criar um evento`}
    >
      {HOURS.slice(1).map((h) => (
        <div key={h} className="pointer-events-none absolute inset-x-0 border-t border-slate-200/80 dark:border-slate-700/70" style={{ top: (h - START_HOUR) * HOUR_HEIGHT }} aria-hidden="true" />
      ))}

      {events.length === 0 && !selecao && (
        <div className="pointer-events-none absolute inset-x-2 top-6 flex flex-col items-center gap-1.5 rounded-xl bg-white/90 px-2 py-3 text-center text-xs text-slate-600 shadow-sm ring-1 ring-slate-200 dark:bg-slate-800/90 dark:text-slate-400 dark:ring-slate-700">
          <CalendarCheck2 className="h-4 w-4" aria-hidden="true" />
          Nenhuma atividade neste dia
        </div>
      )}

      {clusters.map((c, ci) => (
        <Grupo key={ci} cluster={c} maxRaias={maxRaias} ativoId={ativoId} modoAtivo={modoAtivo} onSelect={onSelect} onVerMais={onVerMais} />
      ))}

      {selecao && (
        <div
          className="pointer-events-none absolute inset-x-1 z-20 rounded-xl border-2 border-dashed border-accent-500 bg-accent/10 px-2 py-1 text-[11px] font-semibold text-accent-800 dark:text-accent-200"
          style={{ top: selTopo, height: selFim - selTopo }}
        >
          {fmtRange(horaDoPx(selTopo, Math.round), horaDoPx(selFim, Math.round))}
        </div>
      )}

      {hoje && nowTop >= 0 && nowTop <= GRID_HEIGHT && (
        <div className="pointer-events-none absolute inset-x-0 z-20 flex items-center" style={{ top: nowTop - 1 }} aria-label={`Agora: ${fmtTime(now)}`} role="img">
          <span className="-ml-1.5 h-3 w-3 rounded-full bg-red-500 ring-2 ring-white dark:ring-slate-800" />
          <span className="h-0.5 flex-1 bg-red-500" />
        </div>
      )}
    </div>
  )
})

function Grupo({
  cluster,
  maxRaias,
  ativoId,
  modoAtivo,
  onSelect,
  onVerMais,
}: {
  cluster: Cluster
  maxRaias: number
  ativoId: string | null
  modoAtivo: 'mover' | 'fim' | null
  onSelect: (e: StudyEvent) => void
  onVerMais: (eventos: StudyEvent[], titulo: string) => void
}) {
  const raias = Math.min(cluster.laneCount, maxRaias)
  const visiveis = cluster.items.filter((i) => i.lane < maxRaias)
  const ocultos = cluster.items.length - visiveis.length
  return (
    <>
      {visiveis.map(({ event, lane }) => {
        const top = timeToPx(event.start)
        return (
          <Cartao
            key={event.id}
            event={event}
            top={top}
            height={timeToPx(event.end) - top}
            lane={lane}
            lanes={raias}
            modo={event.id === ativoId ? modoAtivo : null}
            onSelect={onSelect}
          />
        )
      })}
      {ocultos > 0 && (
        <div className="absolute right-1 z-20" style={{ top: timeToPx(cluster.end) - CHIP_HEIGHT - 4 }}>
          <button
            type="button"
            onClick={() =>
              onVerMais(cluster.items.map((i) => i.event), `${pluralAtividades(cluster.items.length)} entre ${fmtRange(cluster.start, cluster.end).replace(' – ', ' e ')}`)
            }
            aria-haspopup="dialog"
            className="h-6 whitespace-nowrap rounded-full bg-slate-900 px-2.5 text-[11px] font-semibold text-white shadow-md transition-colors hover:bg-slate-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
          >
            +{pluralAtividades(ocultos)}
          </button>
        </div>
      )}
    </>
  )
}

// ---------------------------------------------------------------------------
// Card arrastável
// ---------------------------------------------------------------------------
interface CartaoProps {
  event: StudyEvent
  top: number
  height: number
  lane: number
  lanes: number
  /** Este card está sendo arrastado (mover) ou redimensionado (fim). */
  modo: 'mover' | 'fim' | null
  onSelect: (e: StudyEvent) => void
}

function Cartao({ event, top, height, lane, lanes, modo, onSelect }: CartaoProps) {
  const editavel = podeArrastar(event)
  const mover = useDraggable({ id: event.id, data: { event, modo: 'mover' }, disabled: !editavel })
  const fim = useDraggable({ id: event.id + SUFIXO_FIM, data: { event, modo: 'fim' }, disabled: !editavel })
  const estilo = {
    top: top + 1,
    height: height - 2,
    left: `calc(${(lane * 100) / lanes}% + 3px)`,
    width: `calc(${100 / lanes}% - 6px)`,
  }

  return (
    <div ref={mover.setNodeRef} className="absolute z-10 hover:z-[15] focus-within:z-[15]" style={estilo} onPointerDown={(e) => e.stopPropagation()}>
      {modo === 'mover' ? (
        // Lugar de origem durante o arraste: sombra tracejada.
        <div className="h-full w-full rounded-xl border-2 border-dashed border-slate-400/70 bg-slate-900/[0.03] dark:border-slate-500/70 dark:bg-white/[0.03]" aria-hidden="true" />
      ) : (
        <VisualCartao event={event} height={height} editavel={editavel} onClick={() => onSelect(event)} ouvintes={mover.listeners} atributos={mover.attributes} />
      )}
      {modo === 'fim' && <PreviaDuracao event={event} height={height} />}
      {editavel && modo !== 'mover' && (
        <div
          ref={fim.setNodeRef}
          {...fim.listeners}
          {...fim.attributes}
          role="separator"
          aria-label={`Mudar a duração de ${event.title}`}
          tabIndex={-1}
          className="absolute inset-x-2 -bottom-0.5 h-2.5 cursor-ns-resize rounded-full opacity-0 transition-opacity hover:bg-slate-900/20 hover:opacity-100 dark:hover:bg-white/30"
        />
      )}
    </div>
  )
}

const VisualCartao = memo(function VisualCartao({
  event,
  height,
  editavel,
  onClick,
  ouvintes,
  atributos,
}: {
  event: StudyEvent
  height: number
  editavel: boolean
  onClick: () => void
  ouvintes?: ReturnType<typeof useDraggable>['listeners']
  atributos: ReturnType<typeof useDraggable>['attributes']
}) {
  const cfg = EVENT_TYPES[event.type]
  const Icon = cfg.icon
  const range = fmtRange(event.start, event.end)
  const compacto = height < 72
  return (
    <button
      type="button"
      {...ouvintes}
      {...atributos}
      // Os atributos do dnd-kit trazem role/tabIndex de "arrastável"; aqui o card continua sendo um botão.
      role="button"
      tabIndex={0}
      aria-roledescription={editavel ? 'evento arrastável' : undefined}
      data-evento-id={event.id}
      onClick={onClick}
      title={`${event.title}${event.subjectName ? `\n${event.subjectName}` : ''}\n${range}${event.reprogramado ? `\n${DICA_REPROGRAMADO}` : ''}`}
      aria-label={`${cfg.label}: ${event.title}${event.subjectName ? `, ${event.subjectName}` : ''}, ${range}${event.reprogramado ? ' (reprogramado)' : ''}`}
      aria-haspopup="dialog"
      className={`flex h-full w-full flex-col overflow-hidden rounded-xl border border-l-4 px-2 py-1.5 text-left shadow-sm transition-[box-shadow,background-color,border-color,color] duration-200 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 ${cfg.card} ${
        editavel ? 'cursor-grab active:cursor-grabbing' : ''
      } ${event.type === 'entrega' && event.entregue ? 'opacity-60' : ''}`}
    >
      <div className="flex w-full items-start justify-between gap-1">
        <Icon className="mt-px h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        {compacto && <p className="min-w-0 flex-1 truncate text-xs font-semibold leading-tight">{event.title}</p>}
        <span className="flex shrink-0 items-center gap-1">
          {event.reprogramado && <History className="h-3 w-3 opacity-80" aria-hidden="true" />}
          {event.cor && (
            <span className={`rounded-md px-1.5 py-px text-[10px] font-bold leading-tight tracking-wide ${MATERIA_CORES[event.cor].badge}`}>{event.subject}</span>
          )}
        </span>
      </div>
      {!compacto && <p className="mt-1 line-clamp-2 text-xs font-semibold leading-snug">{event.title}</p>}
      <p className={`mt-0.5 truncate text-[11px] font-medium tabular-nums ${cfg.muted}`}>{range}</p>
    </button>
  )
})

/** Cópia flutuante do card durante o arraste: levemente elevada, com o novo horário ao vivo. */
function CartaoFlutuante({ event, largura, totalDias, diaIndice }: { event: StudyEvent; largura: number; totalDias: number; diaIndice: number }) {
  const [delta, setDelta] = useState({ x: 0, y: 0 })
  useDndMonitor({ onDragMove: (e) => setDelta(e.delta) })
  const r = encaixar({ event, modo: 'mover', diaIndice }, delta.x, delta.y, largura, totalDias)
  const cfg = EVENT_TYPES[event.type]
  const Icon = cfg.icon
  const rotulo = `${totalDias > 1 ? `${rotuloDia(r.inicio)} ` : ''}${fmtRange(r.inicio, r.fim)}`
  return (
    <motion.div
      initial={{ scale: 1 }}
      animate={{ scale: 1.02 }}
      transition={{ duration: 0.12 }}
      className={`flex h-full w-full cursor-grabbing flex-col overflow-hidden rounded-xl border border-l-4 px-2 py-1.5 text-left shadow-xl ring-2 ring-accent-500/40 ${cfg.card}`}
    >
      <div className="flex items-center gap-1">
        <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <p className="min-w-0 flex-1 truncate text-xs font-semibold">{event.title}</p>
      </div>
      <p className="mt-0.5 text-[11px] font-bold tabular-nums" aria-live="polite">
        {rotulo}
      </p>
    </motion.div>
  )
}

/** Prévia ao arrastar a borda de baixo: retângulo que estica com scaleY (só transform) e o novo fim. */
function PreviaDuracao({ event, height }: { event: StudyEvent; height: number }) {
  const [dy, setDy] = useState(0)
  useDndMonitor({ onDragMove: (e) => setDy(e.delta.y) })
  const r = encaixar({ event, modo: 'fim', diaIndice: 0 }, 0, dy, 0, 1)
  const novaAltura = Math.max(PASSO_PX, height + (r.minutos / PASSO_MIN) * PASSO_PX)
  return (
    <>
      <div
        className="pointer-events-none absolute inset-x-0 top-0 z-20 origin-top rounded-xl bg-accent/20 ring-2 ring-inset ring-accent-500"
        style={{ height, transform: `scaleY(${novaAltura / height})` }}
        aria-hidden="true"
      />
      <span
        className="pointer-events-none absolute left-1 z-30 rounded-md bg-slate-900 px-1.5 py-0.5 text-[11px] font-bold tabular-nums text-white shadow dark:bg-white dark:text-slate-900"
        style={{ top: 0, transform: `translateY(${novaAltura + 2}px)` }}
        aria-live="polite"
      >
        {fmtRange(r.inicio, r.fim)}
      </span>
    </>
  )
}
