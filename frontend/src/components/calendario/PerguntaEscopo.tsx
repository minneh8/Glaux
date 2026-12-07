import { useSyncExternalStore } from 'react'
import type { EscopoEvento } from '../../types'
import { CenterModal } from '../ui/CenterModal'
import { botaoSecundario } from '../ui/estilos'

interface Pergunta {
  titulo: string
  texto?: string
  opcoes: { escopo: EscopoEvento; rotulo: string }[]
  responder: (e: EscopoEvento | null) => void
}

let atual: Pergunta | null = null
const ouvintes = new Set<() => void>()
const definir = (p: Pergunta | null) => {
  atual = p
  ouvintes.forEach((o) => o())
}

/** Pergunta até onde vai a mudança num evento repetido. null = o aluno desistiu. */
export function perguntarEscopo(p: Omit<Pergunta, 'responder'>): Promise<EscopoEvento | null> {
  return new Promise((resolve) => {
    atual?.responder(null)
    definir({
      ...p,
      responder: (e) => {
        definir(null)
        resolve(e)
      },
    })
  })
}

/** Opções conforme a ação e o tipo de série (aula da rotina ou evento repetido). */
export function opcoesEscopo(rotina: boolean, acao: 'mover' | 'editar' | 'excluir') {
  if (rotina && acao === 'mover') {
    return [
      { escopo: 'ocorrencia' as const, rotulo: 'Só esta aula' },
      { escopo: 'proximas' as const, rotulo: 'Esta e as próximas' },
    ]
  }
  return [
    { escopo: 'ocorrencia' as const, rotulo: rotina ? 'Só esta aula' : 'Só este' },
    { escopo: 'proximas' as const, rotulo: rotina ? 'Esta e as próximas' : 'Este e os próximos' },
    { escopo: 'todas' as const, rotulo: 'Todos' },
  ]
}

export function PerguntaEscopo() {
  const p = useSyncExternalStore(
    (o) => {
      ouvintes.add(o)
      return () => ouvintes.delete(o)
    },
    () => atual,
  )
  return (
    <CenterModal
      open={p !== null}
      onClose={() => p?.responder(null)}
      label={p?.titulo ?? 'Evento repetido'}
      header={
        <>
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white">{p?.titulo}</h2>
          {p?.texto && <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{p.texto}</p>}
        </>
      }
    >
      <div className="flex flex-col gap-2">
        {p?.opcoes.map((o, i) => (
          <button
            key={o.escopo}
            type="button"
            onClick={() => p.responder(o.escopo)}
            className={`${botaoSecundario} h-11 justify-center ${i === 0 ? 'border-accent-500/50' : ''}`}
          >
            {o.rotulo}
          </button>
        ))}
      </div>
    </CenterModal>
  )
}
