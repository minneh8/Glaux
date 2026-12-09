import { useEffect, useId, useState, type ReactNode } from 'react'
import { AlertTriangle, Target } from 'lucide-react'
import type { EstruturaResumo, FonteResumo } from '../../data/mock'
import { Formula } from './Formula'

/** "**negrito**" e "`código`" dentro de um texto. */
export function comMarcacao(texto: string): ReactNode[] {
  return texto.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((parte, i) => {
    if (parte.startsWith('**') && parte.endsWith('**') && parte.length > 4) {
      return (
        <strong key={i} className="font-semibold text-slate-900 dark:text-white">
          {parte.slice(2, -2)}
        </strong>
      )
    }
    if (parte.startsWith('`') && parte.endsWith('`') && parte.length > 2) {
      return (
        <code key={i} className="rounded bg-slate-900/[0.06] px-1 py-px font-mono text-[0.9em] dark:bg-white/10">
          {parte.slice(1, -1)}
        </code>
      )
    }
    return parte
  })
}

const NUMEROS_SOBRESCRITOS = '⁰¹²³⁴⁵⁶⁷⁸⁹'
const sobrescrito = (n: number) => String(n).replace(/\d/g, (d) => NUMEROS_SOBRESCRITOS[Number(d)])
const pagina = (f: FonteResumo) => (f.pagina ? `p. ${f.pagina}` : '')

/** Marcadores ¹ ² de citação; o hover (ou foco) mostra arquivo e página. */
function Citacoes({ ids, fontes, prefixo }: { ids: number[]; fontes: FonteResumo[]; prefixo: string }) {
  const validas = ids.map((id) => fontes.find((f) => f.id === id)).filter((f): f is FonteResumo => !!f)
  if (!validas.length) return null
  return (
    <span className="whitespace-nowrap">
      {validas.map((f) => (
        <a
          key={f.id}
          href={`#${prefixo}-fonte-${f.id}`}
          onClick={(e) => {
            e.preventDefault()
            document.getElementById(`${prefixo}-fonte-${f.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
          }}
          aria-label={`Fonte ${f.id}: ${f.nome}${f.pagina ? `, página ${f.pagina}` : ''}`}
          className="group relative ml-0.5 rounded px-px align-super text-[0.7em] font-semibold text-accent-700 no-underline hover:text-accent-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-accent-300"
        >
          {sobrescrito(f.id)}
          <span
            role="tooltip"
            className="pointer-events-none absolute bottom-full left-1/2 z-20 mb-1.5 w-max max-w-[16rem] -translate-x-1/2 rounded-lg bg-slate-900 px-2.5 py-1.5 text-left align-baseline text-xs font-medium leading-snug text-white opacity-0 shadow-lg transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100 dark:bg-white dark:text-slate-900"
          >
            {f.nome}
            {f.pagina ? <span className="block text-[11px] opacity-75">{pagina(f)}</span> : null}
          </span>
        </a>
      ))}
    </span>
  )
}

interface Secao {
  id: string
  titulo: string
}

/**
 * Leitura do resumo estruturado: coluna de texto (≤ 68ch, 16px, entrelinha 1,7)
 * e índice lateral fixo que acompanha a rolagem.
 */
export function LeituraResumo({ e }: { e: EstruturaResumo }) {
  const prefixo = useId().replace(/:/g, '')
  const sid = (s: string) => `${prefixo}-${s}`
  const secoes: Secao[] = [
    { id: sid('visao'), titulo: 'Visão geral' },
    ...(e.conceitos.length ? [{ id: sid('conceitos'), titulo: 'Conceitos-chave' }] : []),
    ...(e.aplicacoes.length ? [{ id: sid('aplicacoes'), titulo: 'Aplicações' }] : []),
    ...(e.formulas.length ? [{ id: sid('formulas'), titulo: 'Fórmulas' }] : []),
    ...(e.pontos_atencao.length ? [{ id: sid('atencao'), titulo: 'Pontos de atenção' }] : []),
    ...(e.cai_em_prova.length ? [{ id: sid('prova'), titulo: 'Cai em prova' }] : []),
    ...(e.fontes.length ? [{ id: sid('fontes'), titulo: 'Fontes' }] : []),
  ]
  const ativa = useScrollspy(secoes.map((s) => s.id))
  const cit = (ids: number[]) => <Citacoes ids={ids} fontes={e.fontes} prefixo={prefixo} />

  return (
    <div className="grid gap-8 lg:grid-cols-[10.5rem_minmax(0,1fr)]">
      <nav aria-label="Índice do resumo" className="hidden lg:block">
        <ol className="sticky top-0 space-y-0.5 border-l border-slate-900/10 dark:border-white/10">
          {secoes.map((s) => (
            <li key={s.id}>
              <a
                href={`#${s.id}`}
                onClick={(ev) => {
                  ev.preventDefault()
                  document.getElementById(s.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                }}
                aria-current={ativa === s.id ? 'location' : undefined}
                className={`-ml-px block border-l-2 py-1 pl-3 text-sm transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 ${
                  ativa === s.id
                    ? 'border-accent-500 font-semibold text-slate-900 dark:text-white'
                    : 'border-transparent text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'
                }`}
              >
                {s.titulo}
              </a>
            </li>
          ))}
        </ol>
      </nav>

      <article className="max-w-[68ch] text-base leading-[1.7] text-slate-800 dark:text-slate-200">
        <section id={sid('visao')} className="scroll-mt-2">
          <h3 className="sr-only">Visão geral</h3>
          <p className="text-lg leading-[1.65] text-slate-900 dark:text-slate-100">{comMarcacao(e.visao_geral)}</p>
        </section>

        {e.conceitos.length > 0 && (
          <Bloco id={sid('conceitos')} titulo="Conceitos-chave">
            <dl className="space-y-4">
              {e.conceitos.map((c, i) => (
                <div key={i}>
                  {c.termo && <dt className="font-semibold text-slate-900 dark:text-white">{c.termo}</dt>}
                  <dd className={c.termo ? 'mt-0.5 text-slate-700 dark:text-slate-300' : ''}>
                    {comMarcacao(c.explicacao)}
                    {cit(c.fontes)}
                  </dd>
                </div>
              ))}
            </dl>
          </Bloco>
        )}

        {e.aplicacoes.length > 0 && (
          <Bloco id={sid('aplicacoes')} titulo="Aplicações">
            <ul className="list-disc space-y-2 pl-5 marker:text-slate-400 dark:marker:text-slate-500">
              {e.aplicacoes.map((a, i) => (
                <li key={i}>
                  {comMarcacao(a.texto)}
                  {cit(a.fontes)}
                </li>
              ))}
            </ul>
          </Bloco>
        )}

        {e.formulas.length > 0 && (
          <Bloco id={sid('formulas')} titulo="Fórmulas">
            <div className="space-y-3">
              {e.formulas.map((f, i) => (
                <figure key={i} className="rounded-xl bg-slate-900/[0.03] px-4 py-2 ring-1 ring-slate-900/[0.06] dark:bg-white/[0.04] dark:ring-white/[0.08]">
                  <Formula latex={f.latex} />
                  {f.descricao && <figcaption className="pb-1 text-sm text-slate-600 dark:text-slate-400">{f.descricao}</figcaption>}
                </figure>
              ))}
            </div>
          </Bloco>
        )}

        {e.pontos_atencao.length > 0 && (
          <Bloco id={sid('atencao')} titulo="Pontos de atenção" oculto>
            <Callout tom="ambar" titulo="Pontos de atenção" icone={<AlertTriangle className="h-4 w-4" aria-hidden="true" />}>
              {e.pontos_atencao.map((p, i) => (
                <li key={i}>
                  {comMarcacao(p.texto)}
                  {cit(p.fontes)}
                </li>
              ))}
            </Callout>
          </Bloco>
        )}

        {e.cai_em_prova.length > 0 && (
          <Bloco id={sid('prova')} titulo="Cai em prova" oculto>
            <Callout tom="vermelho" titulo="Cai em prova" icone={<Target className="h-4 w-4" aria-hidden="true" />}>
              {e.cai_em_prova.map((p, i) => (
                <li key={i}>
                  {comMarcacao(p.texto)}
                  {cit(p.fontes)}
                </li>
              ))}
            </Callout>
          </Bloco>
        )}

        {e.fontes.length > 0 && (
          <Bloco id={sid('fontes')} titulo="Fontes">
            <ol className="space-y-1.5 text-sm text-slate-600 dark:text-slate-400">
              {e.fontes.map((f) => (
                <li key={f.id} id={`${prefixo}-fonte-${f.id}`} className="flex scroll-mt-4 gap-2" title={f.arquivo}>
                  <span className="w-5 shrink-0 text-right font-semibold tabular-nums text-accent-700 dark:text-accent-300">{f.id}</span>
                  <span>
                    {f.nome}
                    {f.pagina ? <span className="text-slate-500 dark:text-slate-500"> · {pagina(f)}</span> : null}
                  </span>
                </li>
              ))}
            </ol>
          </Bloco>
        )}
      </article>
    </div>
  )
}

function Bloco({ id, titulo, oculto = false, children }: { id: string; titulo: string; oculto?: boolean; children: ReactNode }) {
  return (
    <section id={id} className="mt-9 scroll-mt-2">
      <h3 className={oculto ? 'sr-only' : 'mb-3 text-sm font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400'}>{titulo}</h3>
      {children}
    </section>
  )
}

const TONS = {
  ambar: 'border-amber-400/70 bg-amber-50/80 text-amber-950 dark:border-amber-400/40 dark:bg-amber-400/10 dark:text-amber-100',
  vermelho: 'border-red-400/70 bg-red-50/80 text-red-950 dark:border-red-400/40 dark:bg-red-400/10 dark:text-red-100',
}
const TONS_TITULO = { ambar: 'text-amber-800 dark:text-amber-300', vermelho: 'text-red-800 dark:text-red-300' }

function Callout({ tom, titulo, icone, children }: { tom: keyof typeof TONS; titulo: string; icone: ReactNode; children: ReactNode }) {
  return (
    <div className={`rounded-2xl border-l-4 px-5 py-4 ${TONS[tom]}`}>
      <p className={`mb-2 flex items-center gap-2 text-sm font-semibold ${TONS_TITULO[tom]}`} aria-hidden="true">
        {icone}
        {titulo}
      </p>
      <ul className="list-disc space-y-1.5 pl-5 marker:opacity-50">{children}</ul>
    </div>
  )
}

/** Seção visível na rolagem do modal (a mais alta que já passou do topo). */
function useScrollspy(ids: string[]) {
  const [ativa, setAtiva] = useState(ids[0])
  const chave = ids.join('|')
  useEffect(() => {
    const primeiro = document.getElementById(ids[0])
    const raiz = primeiro?.closest<HTMLElement>('.overflow-y-auto') ?? null
    if (!primeiro || !raiz) return
    const atualizar = () => {
      const topo = raiz.getBoundingClientRect().top
      let atual = ids[0]
      for (const id of ids) {
        const el = document.getElementById(id)
        if (el && el.getBoundingClientRect().top - topo <= 96) atual = id
      }
      // No fim da rolagem, a última seção fica ativa mesmo sendo curta.
      if (raiz.scrollTop + raiz.clientHeight >= raiz.scrollHeight - 4) atual = ids[ids.length - 1]
      setAtiva(atual)
    }
    atualizar()
    raiz.addEventListener('scroll', atualizar, { passive: true })
    return () => raiz.removeEventListener('scroll', atualizar)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chave])
  return ativa
}
