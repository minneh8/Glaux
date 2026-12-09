import { useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { Copy, PencilLine } from 'lucide-react'
import type { Materia, Resumo } from '../../data/mock'
import { capitalize, fmtPt } from '../../lib/time'
import { MATERIA_CORES } from '../../lib/materiaColors'
import { rotaExercicios } from '../../lib/rotas'
import { markdownLimpo, minutosLeitura } from '../../lib/resumo'
import { useToast } from '../Toast'
import { CenterModal } from '../ui/CenterModal'
import { botaoPrincipal, botaoSecundario } from '../ui/estilos'
import { LeituraResumo } from './LeituraResumo'
import { TextoResumo } from './TextoResumo'

export const resumoLayoutId = (id: string) => `resumo-${id}`

/**
 * Leitura do resumo no modal grande, com "Praticar este tema" e "Copiar".
 * `resumo` null fecha o modal (o último fica visível durante a saída).
 */
export function ModalResumo({
  resumo,
  materia,
  onClose,
  comOrigem = true,
}: {
  resumo: Resumo | null
  materia: Materia | undefined
  onClose: () => void
  /** Expande a partir do card (layoutId). false: entra com scale (ex.: recém-gerado). */
  comOrigem?: boolean
}) {
  const navigate = useNavigate()
  const toast = useToast()
  const ultimo = useRef<{ resumo: Resumo; materia?: Materia } | null>(null)
  if (resumo) ultimo.current = { resumo, materia }
  const exibido = ultimo.current

  const copiar = async () => {
    if (!exibido) return
    try {
      await navigator.clipboard.writeText(markdownLimpo(exibido.resumo, exibido.materia))
      toast('Resumo copiado')
    } catch {
      toast('Não foi possível copiar. Selecione o texto e copie manualmente.')
    }
  }

  const praticar = () => {
    if (!exibido) return
    onClose()
    navigate(rotaExercicios(exibido.materia?.id, exibido.resumo.titulo))
  }

  const m = exibido?.materia
  const r = exibido?.resumo

  return (
    <CenterModal
      open={resumo !== null}
      onClose={onClose}
      tamanho={r?.estrutura ? 'xl' : 'lg'}
      label={r ? `Resumo: ${r.titulo}` : 'Resumo'}
      layoutId={r && comOrigem ? resumoLayoutId(r.id) : undefined}
      contentKey={r?.id}
      art={m ? { nome: m.nome, sigla: m.sigla, cor: MATERIA_CORES[m.cor].hex } : undefined}
      header={
        r && (
          <>
            {m && (
              <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-bold tracking-wide ${MATERIA_CORES[m.cor].badge}`} title={m.nome}>
                {m.sigla}
              </span>
            )}
            <h2 className="mt-2 max-w-[40ch] text-2xl font-semibold leading-tight text-slate-900 dark:text-white">{r.titulo}</h2>
            <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-300">
              {capitalize(fmtPt(new Date(r.criadoEm), "d 'de' MMMM"))} · {minutosLeitura(r)} min de leitura
            </p>
          </>
        )
      }
      footer={
        <div className="flex flex-col gap-2 sm:flex-row sm:justify-end">
          <button type="button" onClick={copiar} className={`${botaoSecundario} justify-center`}>
            <Copy className="h-4 w-4" aria-hidden="true" /> Copiar
          </button>
          <button type="button" onClick={praticar} className={`${botaoPrincipal} justify-center`}>
            <PencilLine className="h-4 w-4" aria-hidden="true" /> Praticar este tema
          </button>
        </div>
      }
    >
      {r && (r.estrutura ? <LeituraResumo e={r.estrutura} /> : <TextoResumo conteudo={r.conteudo} />)}
    </CenterModal>
  )
}
