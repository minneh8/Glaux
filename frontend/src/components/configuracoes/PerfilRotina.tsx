import { useEffect, useId, useState } from 'react'
import { ChevronRight, Minus, Plus } from 'lucide-react'
import type { Perfil } from '../../data/mock'
import { abrirAssistente, type PassoAssistente } from '../../hooks/useAssistente'
import { useAsync } from '../../hooks/useAsync'
import { useDadosAlterados } from '../../hooks/useDadosAlterados'
import { getPerfil, getRotina, salvarPerfil, textoDoErro } from '../../services/api'
import { botaoSecundario } from '../ui/estilos'
import { useToast } from '../Toast'

const fmt = (n: number) => n.toFixed(1).replace('.', ',')

/** Configurações → Perfil e rotina: o que o assistente de primeira vez preencheu. */
export function PerfilRotina() {
  const [versao, setVersao] = useState(0)
  const perfilQ = useAsync(getPerfil, [versao])
  const rotinaQ = useAsync(getRotina, [versao])
  useDadosAlterados(() => setVersao((v) => v + 1))

  const p = perfilQ.data
  if (perfilQ.error && !p) {
    return <p className="py-4 text-sm text-red-700 dark:text-red-400">Não foi possível carregar o perfil: {textoDoErro(perfilQ.error).titulo}</p>
  }
  if (!p) return <div className="skeleton my-4 h-28 rounded-2xl" aria-busy="true" aria-label="Carregando perfil" />

  const aulas = rotinaQ.data?.length ?? 0
  const materias = p.materiasAcompanhadas

  return (
    <>
      <Linha
        rotulo="Curso e semestre"
        valor={p.curso && p.semestre ? `${p.curso} · ${p.semestre}º semestre` : 'Ainda não informado'}
        acao="Editar"
        passo={1}
      />
      <MediaAprovacao perfil={p} />
      <Linha
        rotulo="Matérias acompanhadas"
        valor={materias === null ? 'Todas as matérias do Canvas' : `${materias.length} ${materias.length === 1 ? 'matéria' : 'matérias'}`}
        acao="Escolher"
        passo={2}
      />
      <Linha
        rotulo="Horários de aula"
        valor={aulas === 0 ? 'Nenhum horário cadastrado' : `${aulas} ${aulas === 1 ? 'aula' : 'aulas'} por semana`}
        acao={aulas === 0 ? 'Cadastrar' : 'Editar'}
        passo={3}
      />
    </>
  )
}

function Linha({ rotulo, valor, acao, passo }: { rotulo: string; valor: string; acao: string; passo: PassoAssistente }) {
  return (
    <div className="flex items-center justify-between gap-4 py-4">
      <div className="min-w-0 flex-1">
        <p className="rotulo">{rotulo}</p>
        <p className="mt-0.5 truncate text-sm text-slate-600 dark:text-slate-400">{valor}</p>
      </div>
      <button type="button" onClick={() => abrirAssistente(passo)} className={`${botaoSecundario} shrink-0`} aria-label={`${acao}: ${rotulo.toLowerCase()}`}>
        {acao}
        <ChevronRight className="h-4 w-4" aria-hidden="true" />
      </button>
    </div>
  )
}

const PASSO = 0.5
const limitar = (n: number) => Math.min(10, Math.max(0, Math.round(n / PASSO) * PASSO))

/** Média de aprovação: número com − / + (passo 0,5, de 0 a 10). Digitar também vale (salva ao sair ou com Enter). */
function MediaAprovacao({ perfil }: { perfil: Perfil }) {
  const id = useId()
  const toast = useToast()
  const [texto, setTexto] = useState(fmt(perfil.mediaAprovacao))
  const [erro, setErro] = useState<string | null>(null)
  useEffect(() => setTexto(fmt(perfil.mediaAprovacao)), [perfil.mediaAprovacao])

  const atual = Number(texto.replace(',', '.').trim())
  const valido = texto.trim() !== '' && Number.isFinite(atual) && atual >= 0 && atual <= 10

  async function salvar(n: number) {
    setTexto(fmt(n))
    setErro(null)
    if (n === perfil.mediaAprovacao) return
    try {
      await salvarPerfil({ mediaAprovacao: n })
      toast(`Média de aprovação: ${fmt(n)}`)
    } catch (e) {
      setErro(textoDoErro(e).titulo)
    }
  }

  function aoSair() {
    if (!valido) return setErro('Use um número de 0 a 10, como 5,0.')
    salvar(limitar(atual))
  }

  const base = valido ? atual : perfil.mediaAprovacao
  const botao =
    'grid h-10 w-9 shrink-0 place-items-center text-slate-700 transition-colors hover:bg-slate-900/5 focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-accent-500 disabled:opacity-40 disabled:hover:bg-transparent dark:text-slate-200 dark:hover:bg-white/10'

  return (
    <div className="flex items-center justify-between gap-4 py-4">
      <div className="min-w-0 flex-1">
        <label htmlFor={id} className="rotulo">
          Média de aprovação
        </label>
        <p id={`${id}-desc`} className={`mt-0.5 text-sm ${erro ? 'text-red-700 dark:text-red-400' : 'text-slate-600 dark:text-slate-400'}`}>
          {erro ?? 'Usada em "Quanto falta para passar", nos gráficos e nos alertas.'}
        </p>
      </div>
      <div className="flex w-28 shrink-0 items-center overflow-hidden rounded-xl border border-slate-300 bg-white shadow-sm focus-within:border-accent-500 focus-within:ring-2 focus-within:ring-accent-500/30 dark:border-slate-600 dark:bg-slate-800">
        <button type="button" onClick={() => salvar(limitar(base - PASSO))} disabled={base <= 0} className={botao} aria-label="Diminuir média em 0,5">
          <Minus className="h-4 w-4" aria-hidden="true" />
        </button>
        <input
          id={id}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          onBlur={aoSair}
          onKeyDown={(e) => {
            if (e.key === 'Enter') e.currentTarget.blur()
            if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
              e.preventDefault()
              salvar(limitar(base + (e.key === 'ArrowUp' ? PASSO : -PASSO)))
            }
          }}
          inputMode="decimal"
          role="spinbutton"
          aria-valuemin={0}
          aria-valuemax={10}
          aria-valuenow={valido ? atual : undefined}
          aria-describedby={`${id}-desc`}
          aria-invalid={!!erro}
          className="h-10 w-full min-w-0 bg-transparent text-center text-sm font-semibold tabular-nums text-slate-900 focus:outline-none dark:text-slate-100"
        />
        <button type="button" onClick={() => salvar(limitar(base + PASSO))} disabled={base >= 10} className={botao} aria-label="Aumentar média em 0,5">
          <Plus className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    </div>
  )
}
