import { useCallback, useEffect, useRef, useState } from 'react'
import { Clock } from 'lucide-react'
import { PopoverVidro, gatilhoCampo } from './PopoverVidro'

const HORAS = Array.from({ length: 24 }, (_, h) => String(h).padStart(2, '0'))

interface Props {
  id?: string
  /** "HH:MM" (24 h). */
  value: string
  onChange: (valor: string) => void
  /** Intervalo dos minutos na lista (5 = 00, 05, 10…). */
  passo?: number
  className?: string
  'aria-label'?: string
  'aria-invalid'?: boolean
  'aria-describedby'?: string
}

/**
 * Campo de horário no estilo do Glaux (vidro), no lugar do <input type="time"> nativo.
 * Duas colunas: horas e minutos. Escolher o minuto fecha o seletor.
 */
export function SeletorHora({ id, value, onChange, passo = 5, className = '', ...aria }: Props) {
  const [aberto, setAberto] = useState(false)
  const gatilho = useRef<HTMLButtonElement>(null)
  const [hh = '00', mm = '00'] = (value || '').split(':')
  const minutos = Array.from({ length: Math.ceil(60 / passo) }, (_, i) => String(i * passo).padStart(2, '0'))
  // Um horário fora do passo (ex.: 19:07 vindo do Canvas) continua aparecendo na lista.
  if (!minutos.includes(mm)) minutos.push(mm)
  minutos.sort()
  const fechar = useCallback(() => setAberto(false), [])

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
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' && !aberto) {
            e.preventDefault()
            setAberto(true)
          }
        }}
        className={`${gatilhoCampo} ${className}`}
      >
        <Clock className="h-4 w-4 shrink-0 text-slate-500 dark:text-slate-400" aria-hidden="true" />
        <span className="tabular-nums">{value || '--:--'}</span>
      </button>
      <PopoverVidro gatilho={gatilho} aberto={aberto} onFechar={fechar} largura={168} rotulo="Escolher horário">
        <div className="grid grid-cols-2 gap-1">
          <Coluna titulo="Hora" itens={HORAS} atual={hh} aberto={aberto} onEscolher={(h) => onChange(`${h}:${mm}`)} />
          <Coluna
            titulo="Min"
            itens={minutos}
            atual={mm}
            aberto={aberto}
            onEscolher={(m) => {
              onChange(`${hh}:${m}`)
              setAberto(false)
              gatilho.current?.focus({ preventScroll: true })
            }}
          />
        </div>
      </PopoverVidro>
    </>
  )
}

function Coluna({ titulo, itens, atual, aberto, onEscolher }: { titulo: string; itens: string[]; atual: string; aberto: boolean; onEscolher: (v: string) => void }) {
  const lista = useRef<HTMLDivElement>(null)
  // Ao abrir, o item atual aparece no meio da coluna (e recebe o foco, na coluna das horas).
  useEffect(() => {
    if (!aberto) return
    const el = lista.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]')
    if (el && lista.current) lista.current.scrollTop = el.offsetTop - lista.current.clientHeight / 2 + el.offsetHeight / 2
    if (titulo === 'Hora') el?.focus({ preventScroll: true })
  }, [aberto, titulo])

  const mover = (e: React.KeyboardEvent, delta: number) => {
    e.preventDefault()
    const botoes = Array.from(lista.current?.querySelectorAll<HTMLButtonElement>('button') ?? [])
    const i = botoes.indexOf(document.activeElement as HTMLButtonElement)
    botoes[Math.min(botoes.length - 1, Math.max(0, i + delta))]?.focus()
  }

  return (
    <div>
      <p className="px-2 pb-1 pt-0.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">{titulo}</p>
      <div
        ref={lista}
        role="listbox"
        aria-label={titulo === 'Hora' ? 'Horas' : 'Minutos'}
        className="relative max-h-52 overflow-y-auto overscroll-contain pr-0.5 [scrollbar-width:thin]"
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') mover(e, 1)
          if (e.key === 'ArrowUp') mover(e, -1)
        }}
      >
        {itens.map((v) => {
          const sel = v === atual
          return (
            <button
              key={v}
              type="button"
              role="option"
              aria-selected={sel}
              onClick={() => onEscolher(v)}
              className={`block w-full rounded-lg px-2 py-1.5 text-center text-sm tabular-nums transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 ${
                sel ? 'bg-accent font-semibold text-accent-contrast' : 'text-slate-700 hover:bg-slate-900/5 dark:text-slate-200 dark:hover:bg-white/10'
              }`}
            >
              {v}
            </button>
          )
        })}
      </div>
    </div>
  )
}
