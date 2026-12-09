import { useEffect, useId, useState } from 'react'
import { ChevronRight } from 'lucide-react'
import type { Perfil } from '../../data/mock'
import { abrirAssistente, type PassoAssistente } from '../../hooks/useAssistente'
import { useAsync } from '../../hooks/useAsync'
import { useDadosAlterados } from '../../hooks/useDadosAlterados'
import { getPerfil, getRotina, salvarPerfil, textoDoErro } from '../../services/api'
import { campoTexto } from '../ui/campos'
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
      <div className="min-w-0">
        <p className="text-sm font-medium text-slate-900 dark:text-slate-100">{rotulo}</p>
        <p className="mt-0.5 truncate text-sm text-slate-600 dark:text-slate-400">{valor}</p>
      </div>
      <button type="button" onClick={() => abrirAssistente(passo)} className={botaoSecundario} aria-label={`${acao}: ${rotulo.toLowerCase()}`}>
        {acao}
        <ChevronRight className="h-4 w-4" aria-hidden="true" />
      </button>
    </div>
  )
}

/** Média de aprovação editável aqui mesmo (salva ao sair do campo ou com Enter). */
function MediaAprovacao({ perfil }: { perfil: Perfil }) {
  const id = useId()
  const toast = useToast()
  const [texto, setTexto] = useState(fmt(perfil.mediaAprovacao))
  const [erro, setErro] = useState<string | null>(null)
  useEffect(() => setTexto(fmt(perfil.mediaAprovacao)), [perfil.mediaAprovacao])

  async function salvar() {
    const n = Number(texto.replace(',', '.').trim())
    if (texto.trim() === '' || !Number.isFinite(n) || n < 0 || n > 10) {
      setErro('Use um número de 0 a 10, como 5,0.')
      return
    }
    setErro(null)
    if (n === perfil.mediaAprovacao) return
    try {
      await salvarPerfil({ mediaAprovacao: n })
      toast(`Média de aprovação: ${fmt(n)}`)
    } catch (e) {
      setErro(textoDoErro(e).titulo)
    }
  }

  return (
    <div className="flex items-center justify-between gap-4 py-4">
      <div className="min-w-0">
        <label htmlFor={id} className="text-sm font-medium text-slate-900 dark:text-slate-100">
          Média de aprovação
        </label>
        <p id={`${id}-desc`} className={`mt-0.5 text-sm ${erro ? 'text-red-700 dark:text-red-400' : 'text-slate-600 dark:text-slate-400'}`}>
          {erro ?? 'Usada em "Quanto falta para passar", nos gráficos e nos alertas.'}
        </p>
      </div>
      <input
        id={id}
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        onBlur={salvar}
        onKeyDown={(e) => e.key === 'Enter' && (e.currentTarget as HTMLInputElement).blur()}
        inputMode="decimal"
        aria-describedby={`${id}-desc`}
        aria-invalid={!!erro}
        className={`${campoTexto} w-20 shrink-0 text-center tabular-nums`}
      />
    </div>
  )
}
