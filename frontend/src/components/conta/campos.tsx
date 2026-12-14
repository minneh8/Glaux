import { useState, type InputHTMLAttributes, type ReactNode } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { campoTexto, rotuloCampo } from '../ui/campos'

const campoComErro = '!border-red-500 focus:!border-red-500 focus:!ring-red-500/30 dark:!border-red-400'

interface CampoProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'id'> {
  id: string
  rotulo: string
  /** Mensagem de erro (validação inline): borda vermelha e texto abaixo, ligado por aria-describedby. */
  erro?: string | null
  dica?: ReactNode
  /** Botão dentro do campo, à direita (ex.: mostrar senha). */
  acessorio?: ReactNode
}

/** Campo com rótulo visível, dica e erro acessíveis. */
export function Campo({ id, rotulo, erro, dica, acessorio, className = '', ...resto }: CampoProps) {
  const descricao = [dica ? `${id}-dica` : null, erro ? `${id}-erro` : null].filter(Boolean).join(' ') || undefined
  return (
    <div>
      <label htmlFor={id} className={rotuloCampo}>
        {rotulo}
      </label>
      <div className="relative">
        <input
          id={id}
          aria-invalid={erro ? true : undefined}
          aria-describedby={descricao}
          className={`${campoTexto} h-11 ${acessorio ? 'pr-11' : ''} ${erro ? campoComErro : ''} ${className}`}
          {...resto}
        />
        {acessorio && <div className="absolute inset-y-0 right-1 flex items-center">{acessorio}</div>}
      </div>
      {dica && !erro && (
        <div id={`${id}-dica`} className="mt-1.5 text-xs text-slate-600 dark:text-slate-400">
          {dica}
        </div>
      )}
      {erro && (
        <p id={`${id}-erro`} className="mt-1.5 text-xs font-medium text-red-700 dark:text-red-400">
          {erro}
        </p>
      )}
    </div>
  )
}

/** Campo de senha (ou de token) com botão de mostrar/ocultar. */
export function CampoSenha(props: Omit<CampoProps, 'type' | 'acessorio'> & { rotuloMostrar?: string }) {
  const [visivel, setVisivel] = useState(false)
  const { rotuloMostrar = 'senha', ...resto } = props
  const rotuloBotao = visivel ? `Ocultar ${rotuloMostrar}` : `Mostrar ${rotuloMostrar}`
  return (
    <Campo
      {...resto}
      type={visivel ? 'text' : 'password'}
      spellCheck={false}
      autoCapitalize="none"
      acessorio={
        <button
          type="button"
          onClick={() => setVisivel((v) => !v)}
          aria-label={rotuloBotao}
          aria-pressed={visivel}
          title={rotuloBotao}
          className="grid h-9 w-9 place-items-center rounded-lg text-slate-500 transition-colors hover:bg-slate-900/5 hover:text-slate-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-slate-400 dark:hover:bg-white/10 dark:hover:text-slate-100"
        >
          {visivel ? <EyeOff className="h-4 w-4" aria-hidden="true" /> : <Eye className="h-4 w-4" aria-hidden="true" />}
        </button>
      }
    />
  )
}

// --- força da senha ---------------------------------------------------------------

const NIVEIS = [
  { rotulo: 'Muito fraca', cor: 'bg-red-500' },
  { rotulo: 'Fraca', cor: 'bg-red-500' },
  { rotulo: 'Razoável', cor: 'bg-amber-500' },
  { rotulo: 'Boa', cor: 'bg-emerald-500' },
  { rotulo: 'Forte', cor: 'bg-emerald-600' },
]

/** 0 a 4: tamanho, letras maiúsculas e minúsculas, números e símbolos. */
export function forcaSenha(senha: string): number {
  if (!senha) return 0
  let pontos = 0
  if (senha.length >= 8) pontos++
  if (senha.length >= 12) pontos++
  if (/[a-z]/.test(senha) && /[A-Z]/.test(senha)) pontos++
  if (/\d/.test(senha)) pontos++
  if (/[^A-Za-z0-9]/.test(senha)) pontos++
  if (senha.length < 8) pontos = Math.min(pontos, 1)
  return Math.min(4, pontos)
}

export function IndicadorForca({ senha }: { senha: string }) {
  const nivel = forcaSenha(senha)
  const { rotulo, cor } = NIVEIS[nivel]
  return (
    <div className="flex items-center gap-3" aria-live="polite">
      <div className="flex flex-1 gap-1" aria-hidden="true">
        {[1, 2, 3, 4].map((i) => (
          <span key={i} className={`h-1.5 flex-1 rounded-full transition-colors duration-200 ${senha && i <= Math.max(nivel, 1) ? cor : 'bg-slate-900/10 dark:bg-white/10'}`} />
        ))}
      </div>
      <span className="w-32 whitespace-nowrap text-right text-xs text-slate-600 dark:text-slate-400">{senha ? `Força: ${rotulo.toLowerCase()}` : ''}</span>
    </div>
  )
}

export const RE_EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
