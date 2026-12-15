import { useCallback, useEffect, useRef, useState } from 'react'
import { addMonths, eachDayOfInterval, endOfMonth, endOfWeek, format, isSameMonth, isToday, parseISO, startOfMonth, startOfWeek, subMonths } from 'date-fns'
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react'
import { capitalize, fmtPt } from '../../lib/time'
import { botaoIcone } from './estilos'
import { PopoverVidro, gatilhoCampo } from './PopoverVidro'

const SEMANA = ['D', 'S', 'T', 'Q', 'Q', 'S', 'S']
const ISO = 'yyyy-MM-dd'
const DIAS_CURTOS = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb']

/** "Seg, 14/12" (com o ano quando não é o atual: "Seg, 14/12/2027"). Cabe num campo estreito. */
const rotuloCurto = (d: Date) =>
  `${DIAS_CURTOS[d.getDay()]}, ${format(d, d.getFullYear() === new Date().getFullYear() ? 'dd/MM' : 'dd/MM/yyyy')}`

interface Props {
  id?: string
  /** "AAAA-MM-DD". */
  value: string
  onChange: (valor: string) => void
  /** Primeiro dia que pode ser escolhido ("AAAA-MM-DD"). */
  min?: string
  className?: string
  'aria-label'?: string
  'aria-invalid'?: boolean
  'aria-describedby'?: string
}

/** Campo de data no estilo do Glaux (vidro), no lugar do <input type="date"> nativo. */
export function SeletorData({ id, value, onChange, min, className = '', ...aria }: Props) {
  const [aberto, setAberto] = useState(false)
  const gatilho = useRef<HTMLButtonElement>(null)
  const data = value ? parseISO(value) : new Date()
  const [mes, setMes] = useState(() => startOfMonth(data))
  const grade = useRef<HTMLDivElement>(null)
  const fechar = useCallback(() => setAberto(false), [])

  useEffect(() => {
    if (!aberto) return
    setMes(startOfMonth(value ? parseISO(value) : new Date()))
    // Foco no dia escolhido, para dar para navegar com as setas.
    requestAnimationFrame(() => grade.current?.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus({ preventScroll: true }))
  }, [aberto, value])

  const dias = eachDayOfInterval({ start: startOfWeek(startOfMonth(mes)), end: endOfWeek(endOfMonth(mes)) })
  const escolher = (d: Date) => {
    onChange(format(d, ISO))
    setAberto(false)
    gatilho.current?.focus({ preventScroll: true })
  }

  const mover = (e: React.KeyboardEvent, delta: number) => {
    e.preventDefault()
    const botoes = Array.from(grade.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)') ?? [])
    const i = botoes.indexOf(document.activeElement as HTMLButtonElement)
    botoes[Math.min(botoes.length - 1, Math.max(0, i + delta))]?.focus()
  }

  return (
    <>
      <button
        ref={gatilho}
        id={id}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={aberto}
        aria-label={aria['aria-label']}
        aria-invalid={aria['aria-invalid']}
        aria-describedby={aria['aria-describedby']}
        onClick={() => setAberto((a) => !a)}
        className={`${gatilhoCampo} ${className}`}
      >
        <CalendarDays className="h-4 w-4 shrink-0 text-slate-500 dark:text-slate-400" aria-hidden="true" />
        <span className="truncate tabular-nums">{value ? rotuloCurto(data) : 'Escolher data'}</span>
      </button>
      <PopoverVidro gatilho={gatilho} aberto={aberto} onFechar={fechar} largura={272} rotulo="Escolher data">
        <div className="flex items-center justify-between px-1 pb-1">
          <button type="button" className={botaoIcone} onClick={() => setMes((m) => subMonths(m, 1))} aria-label="Mês anterior">
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
          </button>
          <p className="text-sm font-semibold" aria-live="polite">
            {capitalize(fmtPt(mes, "MMMM 'de' yyyy"))}
          </p>
          <button type="button" className={botaoIcone} onClick={() => setMes((m) => addMonths(m, 1))} aria-label="Próximo mês">
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
        <div className="grid grid-cols-7 text-center text-[11px] font-semibold text-slate-500 dark:text-slate-400" aria-hidden="true">
          {SEMANA.map((d, i) => (
            <span key={i} className="py-1">
              {d}
            </span>
          ))}
        </div>
        <div
          ref={grade}
          className="grid grid-cols-7 gap-0.5"
          onKeyDown={(e) => {
            if (e.key === 'ArrowRight') mover(e, 1)
            if (e.key === 'ArrowLeft') mover(e, -1)
            if (e.key === 'ArrowDown') mover(e, 7)
            if (e.key === 'ArrowUp') mover(e, -7)
          }}
        >
          {dias.map((d) => {
            const iso = format(d, ISO)
            const sel = iso === value
            const bloqueado = !!min && iso < min
            const fora = !isSameMonth(d, mes)
            return (
              <button
                key={iso}
                type="button"
                disabled={bloqueado}
                aria-pressed={sel}
                aria-label={capitalize(fmtPt(d, "EEEE, d 'de' MMMM 'de' yyyy"))}
                onClick={() => escolher(d)}
                className={`grid h-8 place-items-center rounded-lg text-sm tabular-nums transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 disabled:cursor-not-allowed disabled:opacity-30 ${
                  sel
                    ? 'bg-accent font-semibold text-accent-contrast'
                    : `${fora ? 'text-slate-400 dark:text-slate-500' : 'text-slate-800 dark:text-slate-100'} hover:bg-slate-900/5 dark:hover:bg-white/10 ${
                        isToday(d) ? 'font-semibold ring-1 ring-inset ring-accent-500/50' : ''
                      }`
                }`}
              >
                {format(d, 'd')}
              </button>
            )
          })}
        </div>
      </PopoverVidro>
    </>
  )
}
