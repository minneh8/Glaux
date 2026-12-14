import { useState, type ReactNode } from 'react'
import { Check, Plus, X } from 'lucide-react'
import { chip, campoTexto } from './campos'

export const MAX_TEMAS = 4

/** ["A", "B", "C"] → "A, B e C". */
export const juntarTemas = (temas: string[]) => (temas.length <= 1 ? temas[0] ?? '' : `${temas.slice(0, -1).join(', ')} e ${temas[temas.length - 1]}`)

const limpar = (t: string) => t.replace(/\s+/g, ' ').trim()
const igual = (a: string, b: string) => a.toLocaleLowerCase('pt-BR') === b.toLocaleLowerCase('pt-BR')

interface Props {
  id: string
  value: string[]
  onChange: (temas: string[]) => void
  sugestoes: string[]
  placeholder: string
  /** Conteúdo extra dentro da pílula de uma sugestão (ex.: % de acertos do pior tópico). */
  extraSugestao?: (s: string) => ReactNode
  rotuloSugestoes: string
}

/**
 * Vários temas de uma vez (até 4): as sugestões marcam e desmarcam; o campo de texto
 * acrescenta um tema digitado (Enter ou "Adicionar").
 */
export function SeletorTemas({ id, value, onChange, sugestoes, placeholder, extraSugestao, rotuloSugestoes }: Props) {
  const [texto, setTexto] = useState('')
  const cheio = value.length >= MAX_TEMAS
  const tem = (t: string) => value.some((v) => igual(v, t))

  const alternar = (t: string) => {
    if (tem(t)) onChange(value.filter((v) => !igual(v, t)))
    else if (!cheio) onChange([...value, t])
  }
  const adicionar = () => {
    const t = limpar(texto)
    if (t.length < 2) return
    if (!tem(t) && !cheio) onChange([...value, t])
    setTexto('')
  }
  // Temas digitados (não estão nas sugestões) aparecem como pílulas removíveis.
  const digitados = value.filter((v) => !sugestoes.some((s) => igual(s, v)))

  return (
    <div>
      <div className="flex gap-2">
        <input
          id={id}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              adicionar()
            }
          }}
          onBlur={adicionar}
          placeholder={cheio ? `Máximo de ${MAX_TEMAS} temas` : placeholder}
          disabled={cheio}
          maxLength={200}
          autoComplete="off"
          aria-describedby={`${id}-ajuda`}
          className={`${campoTexto} disabled:opacity-60`}
        />
        <button
          type="button"
          onClick={adicionar}
          disabled={cheio || limpar(texto).length < 2}
          className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-xl border border-slate-300 bg-white/70 px-3 text-sm font-medium text-slate-800 transition-colors hover:bg-white focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 disabled:opacity-50 dark:border-white/15 dark:bg-white/5 dark:text-slate-100 dark:hover:bg-white/10"
        >
          <Plus className="h-4 w-4" aria-hidden="true" /> Adicionar
        </button>
      </div>
      <p id={`${id}-ajuda`} className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
        {value.length === 0
          ? `Escolha até ${MAX_TEMAS} temas nas sugestões ou digite e aperte Enter.`
          : `${value.length} de ${MAX_TEMAS}: ${juntarTemas(value)}`}
      </p>

      {digitados.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-2" aria-label="Temas digitados">
          {digitados.map((t) => (
            <li key={t}>
              <span className={chip(true)}>
                <span className="truncate">{t}</span>
                <button
                  type="button"
                  onClick={() => alternar(t)}
                  className="-mr-1 grid h-5 w-5 place-items-center rounded-full hover:bg-accent/20 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500"
                  aria-label={`Remover ${t}`}
                >
                  <X className="h-3 w-3" aria-hidden="true" />
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}

      {sugestoes.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label={rotuloSugestoes}>
          {sugestoes.map((s) => {
            const marcado = tem(s)
            return (
              <button
                key={s}
                type="button"
                aria-pressed={marcado}
                onClick={() => alternar(s)}
                disabled={!marcado && cheio}
                className={`${chip(marcado)} disabled:opacity-50`}
                title={s}
              >
                {marcado && <Check className="h-3 w-3 shrink-0" aria-hidden="true" />}
                <span className="truncate">{s}</span>
                {extraSugestao?.(s)}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
