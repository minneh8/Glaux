import type { ReactNode } from 'react'
import { CircleUserRound, ClipboardCopy, ExternalLink, KeyRound, LogIn, PenLine, type LucideIcon } from 'lucide-react'

export const URL_CANVAS = 'https://puc-campinas.instructure.com'

const link =
  'inline-flex items-center gap-1 font-semibold text-accent-700 underline underline-offset-2 hover:text-accent-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-accent-300 dark:hover:text-accent-200'

/** Passo a passo para gerar o token de acesso no Canvas (Ajuda e cadastro). */
export const PASSOS_TOKEN: { icone: LucideIcon; texto: ReactNode }[] = [
  {
    icone: LogIn,
    texto: (
      <>
        Entre no{' '}
        <a href={URL_CANVAS} target="_blank" rel="noopener noreferrer" className={link}>
          Canvas da PUC-Campinas
          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="sr-only">(abre em nova aba)</span>
        </a>
        .
      </>
    ),
  },
  {
    icone: CircleUserRound,
    texto: (
      <>
        Clique na sua foto (<strong>Conta</strong>) e depois em <strong>Configurações</strong>.
      </>
    ),
  },
  {
    icone: KeyRound,
    texto: (
      <>
        Role até o final da página, em <strong>Integrações aprovadas</strong>, e clique em <strong>+ Novo token de acesso</strong>.
      </>
    ),
  },
  {
    icone: PenLine,
    texto: (
      <>
        Em &ldquo;Finalidade&rdquo;, escreva <strong>Glaux</strong>. Se quiser, escolha uma data de expiração.
      </>
    ),
  },
  {
    icone: ClipboardCopy,
    texto: (
      <>
        Clique em <strong>Gerar token</strong>, copie o token que aparecer (ele só é mostrado uma vez) e cole aqui.
      </>
    ),
  },
]

const ONDE_COLAR_AJUDA = (
  <>
    Clique em <strong>Gerar token</strong>, copie o token que aparecer (ele só é mostrado uma vez) e cole no Glaux (no cadastro ou em
    Configurações → Conta).
  </>
)

/** Lista numerada com ícones. Na Ajuda, o último passo diz onde colar (não há campo ao lado). */
export function PassosToken({ className = '', naAjuda = false }: { className?: string; naAjuda?: boolean }) {
  const passos = naAjuda ? PASSOS_TOKEN.map((p, i) => (i === PASSOS_TOKEN.length - 1 ? { ...p, texto: ONDE_COLAR_AJUDA } : p)) : PASSOS_TOKEN
  return (
    <ol className={`space-y-3 ${className}`}>
      {passos.map(({ icone: Icone, texto }, i) => (
        <li key={i} className="flex items-start gap-3">
          <span className="relative grid h-8 w-8 shrink-0 place-items-center rounded-full bg-accent-100 text-accent-700 dark:bg-accent-500/20 dark:text-accent-300">
            <Icone className="h-4 w-4" aria-hidden="true" />
            <span className="absolute -right-1 -top-1 grid h-4 w-4 place-items-center rounded-full bg-accent text-[10px] font-bold text-accent-contrast">{i + 1}</span>
          </span>
          <p className="pt-1 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
            <span className="sr-only">Passo {i + 1}: </span>
            {texto}
          </p>
        </li>
      ))}
    </ol>
  )
}
