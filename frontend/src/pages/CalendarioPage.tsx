import { useCallback, useEffect, useMemo, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import {
  addDays,
  addMinutes,
  addMonths,
  addWeeks,
  eachDayOfInterval,
  endOfMonth,
  format,
  isSameDay,
  isSameMonth,
  isToday,
  setHours,
  startOfDay,
  startOfHour,
  startOfMonth,
} from 'date-fns'
import { Clock } from 'lucide-react'
import type { StudyEvent, ViewId } from '../types'
import { getEventos, getMaterias, getPerfil, type DadosEvento } from '../services/api'
import { sameWeek, weekEnd, weekStart } from '../lib/time'
import { useMotionPresets } from '../lib/motion'
import { useNow } from '../hooks/useNow'
import { useAsync } from '../hooks/useAsync'
import { useDadosAlterados } from '../hooks/useDadosAlterados'
import { useCalendarioEdicao } from '../hooks/useCalendarioEdicao'
import { abrirAssistente } from '../hooks/useAssistente'
import { Header } from '../components/Header'
import { ColunaCalendario } from '../components/ColunaCalendario'
import { EventModal, useEventoModal } from '../components/EventModal'
import { GradeTempo } from '../components/calendario/GradeTempo'
import { VisaoMes } from '../components/calendario/VisaoMes'
import { ResumoDia } from '../components/calendario/ResumoDia'
import { FormEvento, abrirForm, formAberto } from '../components/calendario/FormEvento'
import { PerguntaEscopo } from '../components/calendario/PerguntaEscopo'
import { ErroCarregar } from '../components/ui/EstadoTela'
import { GlassPanel } from '../components/ui/GlassPanel'
import { botaoSecundario, linkDiscreto } from '../components/ui/estilos'

const NO_EVENTS: StudyEvent[] = []
const ATALHOS: Record<string, ViewId> = { d: 'dia', s: 'semana', m: 'mes' }

export function CalendarioPage() {
  const now = useNow()
  const location = useLocation()
  const navigate = useNavigate()
  const { trocaVisao } = useMotionPresets()
  const [view, setView] = useState<ViewId>('semana')
  const [anchor, setAnchor] = useState(() => new Date())
  // Estado do modal fora da página: abrir/fechar não re-renderiza o calendário.
  const modal = useEventoModal()
  const { abrirEvento, abrirLista, store } = modal

  // Período carregado: o mês visível com uma semana de folga (cobre Dia, Semana e Mês).
  const mesChave = format(anchor, 'yyyy-MM')
  const periodo = useMemo(
    () => ({ inicio: addDays(weekStart(startOfMonth(anchor)), -7), fim: addDays(weekEnd(endOfMonth(anchor)), 7) }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [mesChave],
  )
  const { data, error, recarregar } = useAsync(() => getEventos(periodo), [periodo])
  const perfilQ = useAsync(getPerfil, [])
  const materiasQ = useAsync(getMaterias, [])
  useDadosAlterados(() => {
    recarregar()
    perfilQ.recarregar()
  })
  const { eventos: events, mover, excluir, criar, editar } = useCalendarioEdicao(data ?? (error ? NO_EVENTS : undefined))

  const diasSemana = useMemo(
    () => eachDayOfInterval({ start: weekStart(anchor), end: weekEnd(anchor) }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [weekStart(anchor).getTime()],
  )
  const diaUnico = useMemo(() => [startOfDay(anchor)], [anchor])
  const weekEvents = useMemo(() => events.filter((e) => sameWeek(e.start, anchor)), [events, anchor])
  const diaEvents = useMemo(() => events.filter((e) => isSameDay(e.start, anchor)), [events, anchor])
  const contagem = view === 'dia' ? diaEvents.length : view === 'semana' ? weekEvents.length : events.filter((e) => isSameMonth(e.start, anchor)).length

  const abrir = useCallback((ev: StudyEvent) => abrirEvento(ev, false), [abrirEvento])

  // Vindo do detalhe de uma matéria: abre o evento clicado.
  const eventoId = (location.state as { eventoId?: string } | null)?.eventoId
  useEffect(() => {
    if (!eventoId || !data) return
    const ev = data.find((e) => e.id === eventoId)
    if (ev) {
      setAnchor(ev.start)
      setView('semana')
      abrirEvento(ev, false)
    }
    navigate('.', { replace: true, state: null })
  }, [eventoId, data, navigate, abrirEvento])

  const irParaHoje = useCallback(() => setAnchor(new Date()), [])
  const andar = useCallback(
    (passo: 1 | -1) => setAnchor((a) => (view === 'dia' ? addDays(a, passo) : view === 'semana' ? addWeeks(a, passo) : addMonths(a, passo))),
    [view],
  )
  const verDia = useCallback((d: Date) => {
    setAnchor(d)
    setView('dia')
  }, [])

  const novo = useCallback((inicio: Date, fim: Date) => abrirForm({ modo: 'novo', inicio, fim }), [])
  const novoNoDia = useCallback((d: Date) => {
    const inicio = setHours(startOfDay(d), 9)
    abrirForm({ modo: 'novo', inicio, fim: addMinutes(inicio, 60) })
  }, [])
  const novoDoCabecalho = useCallback(() => {
    // Hoje: a próxima hora cheia; outro dia: 9h daquele dia.
    const base = isToday(anchor) ? addMinutes(startOfHour(new Date()), 60) : setHours(startOfDay(anchor), 9)
    abrirForm({ modo: 'novo', inicio: base, fim: addMinutes(base, 60) })
  }, [anchor])

  const moverEvento = useCallback((ev: StudyEvent, inicio: Date, fim: Date, redimensionou = false) => mover(ev, inicio, fim, redimensionou), [mover])
  const editarDoModal = useCallback(
    (ev: StudyEvent) => {
      store.fechar()
      abrirForm({ modo: 'editar', evento: ev })
    },
    [store],
  )
  const salvarForm = useCallback(
    (dados: DadosEvento, ev?: StudyEvent) => (ev ? editar(ev, dados) : criar(dados)),
    [criar, editar],
  )

  // Atalhos: D/S/M trocam a visão, T volta para hoje, Delete exclui o evento selecionado.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return
      const alvo = e.target as HTMLElement | null
      if (alvo?.closest('input, textarea, select, [contenteditable="true"]')) return
      if (e.key === 'Delete') {
        const aberto = store.get()
        const id = aberto?.tipo === 'evento' ? aberto.evento.id : (document.activeElement as HTMLElement | null)?.closest<HTMLElement>('[data-evento-id]')?.dataset.eventoId
        const ev = events.find((x) => x.id === id)
        if (ev?.editavel && !formAberto()) {
          e.preventDefault()
          store.fechar()
          excluir(ev)
        }
        return
      }
      if (document.querySelector('[role="dialog"]')) return
      const k = e.key.toLowerCase()
      if (ATALHOS[k]) setView(ATALHOS[k])
      else if (k === 't') irParaHoje()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [events, excluir, irParaHoje, store])

  return (
    <>
      <Header
        anchor={anchor}
        contagem={contagem}
        view={view}
        onViewChange={setView}
        onToday={irParaHoje}
        onPrev={() => andar(-1)}
        onNext={() => andar(1)}
        onNovo={novoDoCabecalho}
      />
      <div className="flex min-h-0 flex-1 gap-6 px-6 pb-6">
        {view !== 'dia' && <ColunaCalendario anchor={anchor} events={events} weekEvents={weekEvents} onSelectDay={view === 'mes' ? verDia : setAnchor} />}
        <main className="flex min-w-0 flex-1 flex-col gap-3">
          {perfilQ.data && <AvisoRotina temRotina={perfilQ.data.temRotina} />}
          <div className="relative min-h-0 flex-1">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div key={view} variants={trocaVisao} initial="initial" animate="animate" exit="exit" className="h-full">
                {error && !data ? (
                  <ErroCarregar erro={error} onTentar={recarregar} />
                ) : view === 'semana' ? (
                  <GradeTempo dias={diasSemana} events={weekEvents} now={now} onSelect={abrir} onVerMais={abrirLista} onMover={moverEvento} onNovo={novo} />
                ) : view === 'dia' ? (
                  <div className="flex h-full flex-col gap-4 lg:flex-row">
                    <div className="min-h-[24rem] min-w-0 flex-1">
                      <GradeTempo dias={diaUnico} events={diaEvents} now={now} largo onSelect={abrir} onVerMais={abrirLista} onMover={moverEvento} onNovo={novo} />
                    </div>
                    <ResumoDia dia={anchor} events={diaEvents} now={now} onSelect={abrir} />
                  </div>
                ) : (
                  <VisaoMes anchor={anchor} events={events} onDia={verDia} onNovoDia={novoNoDia} onSelect={abrir} onVerMais={abrirLista} onMover={moverEvento} />
                )}
              </motion.div>
            </AnimatePresence>
          </div>
        </main>
      </div>
      <EventModal store={store} onEditar={editarDoModal} onExcluir={excluir} />
      <FormEvento materias={materiasQ.data ?? []} onSalvar={salvarForm} />
      <PerguntaEscopo />
    </>
  )
}

/** Sem horários cadastrados: convida a cadastrar. Com horários: só um link discreto para editar. */
function AvisoRotina({ temRotina }: { temRotina: boolean }) {
  if (temRotina) {
    return (
      <div className="flex justify-end">
        <button type="button" onClick={() => abrirAssistente(3)} className={linkDiscreto}>
          <Clock className="h-4 w-4" aria-hidden="true" />
          Editar horários de aula
        </button>
      </div>
    )
  }
  return (
    <GlassPanel className="flex flex-wrap items-center gap-3 px-4 py-3">
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-blue-100 text-blue-700 dark:bg-blue-500/20 dark:text-blue-200" aria-hidden="true">
        <Clock className="h-4 w-4" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">Cadastre seus horários de aula</p>
        <p className="text-sm text-slate-600 dark:text-slate-400">Assim suas aulas aparecem aqui toda semana, junto com as entregas e provas do Canvas.</p>
      </div>
      <button type="button" onClick={() => abrirAssistente(3)} className={botaoSecundario}>
        Cadastrar horários
      </button>
    </GlassPanel>
  )
}
