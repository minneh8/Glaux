import { ehFotoReal, formatarNome, iniciais } from '../lib/texto'

interface Props {
  nome: string
  url?: string
  size?: 'sm' | 'lg'
}

/** Avatar redondo: foto, se houver, ou as iniciais na cor de destaque do tema. */
export function Avatar({ nome, url, size = 'sm' }: Props) {
  const dims = size === 'lg' ? 'h-16 w-16 text-xl' : 'h-10 w-10 text-sm'
  return ehFotoReal(url) ? (
    <img src={url} alt="" className={`${dims} shrink-0 rounded-full object-cover ring-2 ring-white dark:ring-slate-700`} />
  ) : (
    <span
      aria-hidden="true"
      title={formatarNome(nome)}
      className={`${dims} grid shrink-0 place-items-center rounded-full bg-accent font-semibold text-accent-contrast shadow-sm ring-2 ring-white dark:ring-slate-700`}
    >
      {iniciais(nome)}
    </span>
  )
}
