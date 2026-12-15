import { memo, useCallback, useRef, useState } from 'react'
import { AbrirNoCanvas } from './ui/AbrirNoCanvas'
import { BookOpenText, CalendarClock, CheckCircle2, Circle, History, MapPin, Pencil, PencilLine, Sparkles, Tag, Trash2 } from 'lucide-react'
import type { StudyEvent } from '../types'
import type { CategoriaAtividade } from '../data/mock'
import { corrigirCategoria, desfazerEvento, restaurarEvento, textoDoErro } from '../services/api'
import { useToast } from './Toast'
import { EVENT_TYPES } from '../lib/eventTypes'
import { MATERIA_CORES } from '../lib/materiaColors'
import { eventoLayoutId } from '../lib/motion'
import { capitalize, fmtPt, fmtRange } from '../lib/time'
import { useModalStore, useModalValor, type ModalStore } from '../hooks/useModalStore'
import { CenterModal } from './ui/CenterModal'
import { useNavigate } from 'react-router-dom'
import { rotaExercicios, rotaResumos } from '../lib/rotas'

export type EventoModalEstado =
  | { tipo: 'evento'; evento: StudyEvent; /** Aberto a partir do card do evento (expande dele). */ comOrigem: boolean }
  | { tipo: 'lista'; titulo: string; eventos: StudyEvent[] }

/**
 * Store do modal de evento + funções estáveis para abrir.
 * A página não assina o store: abrir/fechar não re-renderiza o calendário.
 */
export function useEventoModal() {
  const store = useModalStore<EventoModalEstado>()
  const abrirEvento = useCallback((evento: StudyEvent, comOrigem = true) => store.abrir({ tipo: 'evento', evento, comOrigem }), [store])
  const abrirLista = useCallback((eventos: StudyEvent[], titulo: string) => store.abrir({ tipo: 'lista', eventos, titulo }), [store])
  return { store, abrirEvento, abrirLista }
}

/** Modal central do evento (calendário semanal e "Hoje" do Início). */
interface PropsModal {
  store: ModalStore<EventoModalEstado>
  /** No calendário: eventos editáveis ganham "Editar" e "Excluir". */
  onEditar?: (e: StudyEvent) => void
  onExcluir?: (e: StudyEvent) => void
}

export const EventModal = memo(function EventModal({ store, onEditar, onExcluir }: PropsModal) {
  const estado = useModalValor(store)
  const [feitos, setFeitos] = useState<Set<string>>(() => new Set())
  const navigate = useNavigate()
  const ir = (rota: string) => {
    store.fechar()
    navigate(rota)
  }

  // Mantém o conteúdo enquanto o modal faz a animação de saída.
  const ultimo = useRef<EventoModalEstado | null>(null)
  if (estado) ultimo.current = estado
  const exibido = ultimo.current

  const alternarFeito = useCallback((id: string) => {
    setFeitos((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }, [])

  if (!exibido) return null

  const abrirDaLista = (evento: StudyEvent) => store.abrir({ tipo: 'evento', evento, comOrigem: false })

  if (exibido.tipo === 'lista') {
    return (
      <CenterModal
        open={estado !== null}
        onClose={store.fechar}
        label={exibido.titulo}
        contentKey="lista"
        header={
          <>
            <p className="rotulo">Atividades</p>
            <h2 className="mt-2 text-lg font-semibold leading-snug text-slate-900 dark:text-white">{exibido.titulo}</h2>
          </>
        }
      >
        <ul className="-mx-2 space-y-1">
          {exibido.eventos.map((event) => {
            const cfg = EVENT_TYPES[event.type]
            const Icon = cfg.icon
            return (
              <li key={event.id}>
                <button
                  type="button"
                  onClick={() => abrirDaLista(event)}
                  className="flex w-full items-start gap-3 rounded-xl px-2 py-2.5 text-left transition-colors hover:bg-slate-900/[0.05] focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:hover:bg-white/[0.08]"
                >
                  <span className={`mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg ${cfg.badge}`}>
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold leading-snug text-slate-900 dark:text-slate-100">{event.title}</span>
                    <span className="block text-xs text-slate-600 dark:text-slate-400">
                      {event.subjectName} · {fmtRange(event.start, event.end)}
                    </span>
                  </span>
                </button>
              </li>
            )
          })}
        </ul>
      </CenterModal>
    )
  }

  const { evento, comOrigem } = exibido
  const cfg = EVENT_TYPES[evento.type]
  const Icon = cfg.icon
  const feito = feitos.has(evento.id)
  const podeEditar = !!evento.editavel && evento.fonte !== 'canvas' && !!(onEditar || onExcluir)
  const local = localUtil(evento.local)
  // O local tem linha própria: sai da descrição (e nunca aparece vazio ou genérico).
  const descricao = evento.description.replace(/\s*Local:[^.]*\.?\s*$/, '').trim()

  return (
    <CenterModal
      open={estado !== null}
      onClose={store.fechar}
      label={`${cfg.label}: ${evento.title}`}
      layoutId={comOrigem ? eventoLayoutId(evento.id) : undefined}
      contentKey={`evento-${evento.id}`}
      art={evento.cor ? { nome: evento.subjectName, sigla: evento.subject, cor: MATERIA_CORES[evento.cor].hex } : undefined}
      header={
        <>
          <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${cfg.badge}`}>
            <Icon className="h-3.5 w-3.5" aria-hidden="true" />
            {cfg.label}
          </span>
          <h2 className="mt-3 text-xl font-semibold leading-snug text-slate-900 dark:text-white">{evento.title}</h2>
          {evento.subjectName && (
            <p className="mt-1 text-sm font-medium text-slate-700 dark:text-slate-200">
              {evento.subjectName} <span className="text-slate-500 dark:text-slate-400">· {evento.subject}</span>
            </p>
          )}
        </>
      }
      footer={
        podeEditar || evento.materiaId ? (
          <div className="grid grid-cols-2 gap-2">
            {/* Linha 1: Editar e Excluir (só eventos do aluno; os do Canvas só mudam de lugar, arrastando). */}
            {podeEditar && (
              <>
                <button type="button" onClick={() => onEditar?.(evento)} className={botaoAcao}>
                  <Pencil className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Editar</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    store.fechar()
                    onExcluir?.(evento)
                  }}
                  aria-keyshortcuts="Delete"
                  className={botaoPerigo}
                >
                  <Trash2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Excluir</span>
                </button>
              </>
            )}
            {evento.materiaId && (
              <>
                {/* Linha 2: ação principal. */}
                <button
                  type="button"
                  onClick={() => ir(rotaResumos(evento.materiaId))}
                  className="col-span-2 flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-accent text-sm font-semibold text-accent-contrast shadow-sm transition-colors hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 focus-visible:ring-offset-2 focus-visible:ring-offset-white dark:focus-visible:ring-offset-slate-900"
                >
                  <BookOpenText className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Ver resumo</span>
                </button>
                {/* Linha 3: praticar e concluir. */}
                <button type="button" onClick={() => ir(rotaExercicios(evento.materiaId))} className={botaoAcao}>
                  <PencilLine className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Praticar questões</span>
                </button>
                <button
                  type="button"
                  onClick={() => alternarFeito(evento.id)}
                  aria-pressed={feito}
                  className={
                    feito
                      ? `${botaoBase} border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300`
                      : botaoAcao
                  }
                >
                  {feito ? <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" /> : <Circle className="h-4 w-4 shrink-0" aria-hidden="true" />}
                  <span className="truncate">{feito ? 'Concluída' : 'Marcar como concluída'}</span>
                </button>
              </>
            )}
          </div>
        ) : undefined
      }
    >
      <div className="space-y-5">
        {evento.reprogramado && <AvisoReprogramado key={evento.id} evento={evento} onRestaurado={store.fechar} />}

        <dl className="space-y-4 text-sm">
          <div className="flex gap-3">
            <CalendarClock className="mt-0.5 h-4 w-4 shrink-0 text-slate-500 dark:text-slate-400" aria-hidden="true" />
            <div>
              <dt className="rotulo">Data</dt>
              <dd className="text-slate-800 dark:text-slate-200">{capitalize(fmtPt(evento.start, "EEEE, d 'de' MMMM"))}</dd>
              <dd className="text-slate-600 dark:text-slate-400">{fmtRange(evento.start, evento.end)}</dd>
            </div>
          </div>
          {local && (
            <div className="flex gap-3">
              <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-slate-500 dark:text-slate-400" aria-hidden="true" />
              <div>
                <dt className="rotulo">Local</dt>
                <dd className="text-slate-700 dark:text-slate-300">{local}</dd>
              </div>
            </div>
          )}
          <div className="flex gap-3">
            <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-slate-500 dark:text-slate-400" aria-hidden="true" />
            <div>
              <dt className="rotulo">Origem</dt>
              <dd className="text-slate-700 dark:text-slate-300">{origemDe(evento, cfg.origin)}</dd>
            </div>
          </div>
        </dl>

        {descricao && (
          <div>
            <h3 className="rotulo mb-1">Descrição</h3>
            <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300">{descricao}</p>
          </div>
        )}

        {evento.fonte === 'canvas' && (
          <div className="flex justify-end">
            <AbrirNoCanvas url={evento.canvasUrl} alvo={`a atividade ${evento.title}`} variante="botao" />
          </div>
        )}

        {evento.atividadeId && (
          <CorrigirCategoria
            key={evento.atividadeId}
            atividadeId={evento.atividadeId}
            atual={evento.type === 'prova' ? 'avaliacao' : 'tarefa'}
            onSalvo={store.fechar}
          />
        )}
      </div>
    </CenterModal>
  )
})

const botaoBase =
  'flex h-11 min-w-0 items-center justify-center gap-2 whitespace-nowrap rounded-xl border px-3 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500'
const botaoAcao = `${botaoBase} border-slate-300 bg-white/60 text-slate-800 hover:bg-white dark:border-white/15 dark:bg-white/5 dark:text-slate-100 dark:hover:bg-white/10`
const botaoPerigo = `${botaoBase} border-red-200 bg-white/60 text-red-700 hover:border-red-300 hover:bg-red-50 dark:border-red-500/30 dark:bg-white/5 dark:text-red-400 dark:hover:bg-red-500/15`

/** Card arrastado pelo aluno: o prazo que vale, em destaque, e o caminho de volta. */
function AvisoReprogramado({ evento, onRestaurado }: { evento: StudyEvent; onRestaurado: () => void }) {
  const [salvando, setSalvando] = useState(false)
  const toast = useToast()
  const real = evento.prazoReal ?? evento.inicioReal
  const falhou = (e: unknown) => toast(`Não foi possível salvar. ${textoDoErro(e).titulo}`)

  const restaurar = async () => {
    setSalvando(true)
    try {
      const { desfazer } = await restaurarEvento(evento.id)
      toast('Evento de volta à data original', { acao: { rotulo: 'Desfazer', fn: () => desfazerEvento(desfazer).catch(falhou) } })
      onRestaurado()
    } catch (e) {
      falhou(e)
      setSalvando(false)
    }
  }

  return (
    <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-400/30 dark:bg-amber-500/10">
      {real && (
        <p className="text-sm font-semibold text-amber-950 dark:text-amber-100">
          {evento.fonte === 'canvas' ? 'Prazo real no Canvas' : 'Data original'}: {fmtPt(real, "EEEE, d 'de' MMMM 'às' HH:mm")}
        </p>
      )}
      <p className="mt-1 text-xs text-amber-900 dark:text-amber-200/90">Você mudou este card só no seu calendário.</p>
      <button type="button" onClick={restaurar} disabled={salvando} className={`${botaoAcao} mt-3 disabled:opacity-60`}>
        <History className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>Voltar para a data original</span>
      </button>
    </div>
  )
}

const LOCAIS_GENERICOS = new Set(['', '-', '—', '?', 'sala', 'local', 'a definir', 'indefinido', 'n/a', 'na', 'nenhum', 'sem local'])
/** Local da aula, ou null quando vazio ou genérico ("sala", "a definir"). */
const localUtil = (l?: string | null) => {
  const t = (l ?? '').trim()
  return LOCAIS_GENERICOS.has(t.toLowerCase().replace(/\.$/, '')) ? null : t
}

/** De onde veio o evento, mais preciso que o padrão do tipo. */
function origemDe(e: StudyEvent, padrao: string) {
  if (e.fonte === 'rotina') return e.recorrente ? 'Do seu horário de aulas (toda semana)' : 'Do seu horário de aulas'
  if (e.fonte === 'aluno') return e.recorrente ? 'Criado por você (toda semana)' : 'Criado por você'
  if (e.fonte === 'tutor') return 'Planejado pelo Tutor'
  return padrao
}

const OPCOES_CATEGORIA: { id: CategoriaAtividade; rotulo: string; detalhe: string }[] = [
  { id: 'tarefa', rotulo: 'Tarefa', detalhe: 'Entrega minha' },
  { id: 'avaliacao', rotulo: 'Avaliação', detalhe: 'Prova em sala' },
  { id: 'componente_nota', rotulo: 'Componente da nota', detalhe: 'Participação, presença' },
  { id: 'nota_consolidada', rotulo: 'Média ou nota final', detalhe: 'Não é atividade' },
]

/** Opção discreta para corrigir a classificação de uma atividade do Canvas. */
function CorrigirCategoria({ atividadeId, atual, onSalvo }: { atividadeId: string; atual: CategoriaAtividade; onSalvo: () => void }) {
  const [aberto, setAberto] = useState(false)
  const [salvando, setSalvando] = useState<CategoriaAtividade | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const toast = useToast()

  const escolher = async (categoria: CategoriaAtividade) => {
    if (categoria === atual) return setAberto(false)
    setSalvando(categoria)
    setErro(null)
    try {
      await corrigirCategoria(atividadeId, categoria)
      toast(
        categoria === 'nota_consolidada'
          ? 'Salvo: aparece só no Desempenho, como média publicada.'
          : categoria === 'componente_nota'
            ? 'Salvo: conta na média, mas sai do calendário.'
            : 'Classificação salva.',
      )
      onSalvo()
    } catch (e) {
      setErro(textoDoErro(e).titulo)
    } finally {
      setSalvando(null)
    }
  }

  if (!aberto) {
    return (
      <button
        type="button"
        onClick={() => setAberto(true)}
        className="inline-flex items-center gap-1.5 rounded-md text-xs font-medium text-slate-500 underline-offset-2 transition-colors hover:text-slate-800 hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-slate-400 dark:hover:text-slate-200"
      >
        <Tag className="h-3.5 w-3.5" aria-hidden="true" />
        {atual === 'avaliacao' ? 'Isto não é uma avaliação' : 'Isto não é uma tarefa'}
      </button>
    )
  }

  return (
    <fieldset className="rounded-xl border border-slate-900/[0.08] p-3 dark:border-white/10">
      <legend className="px-1 text-xs font-semibold text-slate-600 dark:text-slate-300">O que é isto no Canvas?</legend>
      <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
        {OPCOES_CATEGORIA.map((o) => (
          <button
            key={o.id}
            type="button"
            disabled={salvando !== null}
            aria-pressed={o.id === atual}
            onClick={() => escolher(o.id)}
            className={`rounded-lg px-2.5 py-2 text-left transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 disabled:opacity-60 ${
              o.id === atual
                ? 'bg-slate-900/[0.06] dark:bg-white/10'
                : 'hover:bg-slate-900/[0.05] dark:hover:bg-white/[0.08]'
            }`}
          >
            <span className="block text-sm font-medium text-slate-900 dark:text-slate-100">
              {salvando === o.id ? 'Salvando…' : o.rotulo}
            </span>
            <span className="block text-xs text-slate-500 dark:text-slate-400">{o.id === atual ? 'Atual' : o.detalhe}</span>
          </button>
        ))}
      </div>
      {erro && (
        <p role="alert" className="mt-2 text-xs font-medium text-red-700 dark:text-red-400">
          {erro}
        </p>
      )}
    </fieldset>
  )
}
