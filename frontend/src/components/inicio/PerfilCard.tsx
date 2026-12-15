import { motion } from 'motion/react'
import { CheckCircle2, Megaphone, PencilLine, RefreshCw } from 'lucide-react'
import type { Materia, Perfil } from '../../data/mock'
import type { StudyEvent } from '../../types'
import type { EstadoGeral } from '../../hooks/useSincronizacao'
import type { EscopoSync } from '../../services/api'
import { MATERIA_CORES } from '../../lib/materiaColors'
import { useMotionPresets } from '../../lib/motion'
import { resumoSemana, type LinhaSemana } from '../../lib/semana'
import { textoProva } from '../../lib/materias'
import { TONES } from '../../lib/tones'
import { tempoRelativo } from '../../lib/time'
import { Avatar } from '../Avatar'
import { formatarNome } from '../../lib/texto'
import { GlassPanel } from '../ui/GlassPanel'
import { useToast } from '../Toast'
import { linkDiscreto } from '../ui/estilos'
import { abrirAssistente } from '../../hooks/useAssistente'

const HORAS_DESATUALIZADO = 24

interface Props {
  perfil: Perfil
  materias: Materia[]
  eventos: StudyEvent[]
  agora: Date
  geral: EstadoGeral
  bloqueado: boolean
  onSincronizar: (escopo?: EscopoSync) => void
  /** Abre o modal do evento (entrega ou avaliação). */
  onAbrirEvento: (evento: StudyEvent) => void
}

/** Evento do calendário de um prazo; sem ele (fora do período carregado), um evento montado na hora. */
function eventoDoPrazo(l: LinhaSemana, eventos: StudyEvent[]): StudyEvent {
  const achado = eventos.find((e) => (e.atividadeId === l.prazo.id || e.id === l.prazo.id) && (e.type === 'entrega' || e.type === 'prova'))
  if (achado) return achado
  const fim = new Date(l.prazo.data)
  const prova = l.prazo.tipo === 'prova'
  return {
    id: `prazo-${l.prazo.id}`,
    title: l.prazo.titulo,
    subject: l.materia.sigla,
    subjectName: l.materia.nome,
    materiaId: l.materia.id,
    cor: l.materia.cor,
    type: prova ? 'prova' : 'entrega',
    start: new Date(fim.getTime() - (prova ? 2 * 3_600_000 : 30 * 60_000)),
    end: fim,
    description: l.prazo.fonte === 'aluno' ? `Prova de ${l.materia.nome}, criada por você.` : `${prova ? 'Avaliação' : 'Entrega'} de ${l.materia.nome}, conforme o Canvas.`,
    atividadeId: l.prazo.fonte === 'aluno' ? undefined : l.prazo.id,
    canvasUrl: l.prazo.canvasUrl,
    entregue: l.prazo.entregue,
    fonte: l.prazo.fonte === 'aluno' ? 'aluno' : 'canvas',
    editavel: false,
  }
}

/** Card "Sua semana": perfil, progresso das entregas, próximas entregas e avaliações. */
export function PerfilCard({ perfil, materias, eventos, agora, geral, bloqueado, onSincronizar, onAbrirEvento }: Props) {
  const toast = useToast()
  const { growBar } = useMotionPresets()
  const semana = resumoSemana(materias, agora)
  const pct = semana.total ? (semana.feitas / semana.total) * 100 : 0
  const horasDesdeSync = perfil.ultimaSincronizacao
    ? (agora.getTime() - new Date(perfil.ultimaSincronizacao).getTime()) / 3_600_000
    : null

  return (
    <GlassPanel as="section" aria-labelledby="semana-titulo" className="p-5">
      <div className="flex items-center gap-4">
        <Avatar nome={perfil.nome} url={perfil.avatarUrl || undefined} size="lg" />
        <div className="min-w-0">
          <p className="truncate text-xl font-semibold text-slate-900 dark:text-slate-100" title={formatarNome(perfil.nome)}>
            {formatarNome(perfil.nome)}
          </p>
          {perfil.curso && perfil.semestre ? (
            <p className="text-sm text-slate-600 dark:text-slate-300">
              {perfil.curso} · {perfil.semestre}º semestre
            </p>
          ) : (
            <button type="button" onClick={() => abrirAssistente(1)} className={linkDiscreto}>
              Informe seu curso e semestre
            </button>
          )}
        </div>
      </div>

      <h2 id="semana-titulo" className="rotulo mt-5 block">
        Sua semana
      </h2>

      {semana.total > 0 && (
        <div className="mt-2">
          <p className="text-sm text-slate-700 dark:text-slate-300">
            <span className="font-semibold tabular-nums text-slate-900 dark:text-white">
              {semana.feitas} de {semana.total}
            </span>{' '}
            {semana.total === 1 ? 'entrega feita' : 'entregas feitas'}
          </p>
          <div
            className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-900/10 dark:bg-white/10"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={semana.total}
            aria-valuenow={semana.feitas}
            aria-label="Entregas feitas nesta semana"
          >
            <motion.div
              className="h-full origin-left rounded-full bg-emerald-500"
              initial={{ scaleX: 0 }}
              animate={{ scaleX: pct / 100 }}
              transition={growBar()}
            />
          </div>
        </div>
      )}

      {semana.entregas.length === 0 ? (
        <p className="mt-3 text-sm text-slate-600 dark:text-slate-400">
          {semana.total > 0 && semana.feitas === semana.total ? 'Tudo entregue nesta semana.' : semana.total > 0 ? 'Nenhuma entrega pendente até domingo.' : 'Nenhuma entrega esta semana.'}
        </p>
      ) : (
        <>
        <p id="entregas-titulo" className="rotulo mt-3">Próximas entregas</p>
        <ul className="-mx-2 mt-1 space-y-0.5" aria-labelledby="entregas-titulo">
          {semana.entregas.map((l) => (
            <li key={l.prazo.id}>
              <LinhaPrazo linha={l} onClick={() => onAbrirEvento(eventoDoPrazo(l, eventos))} />
            </li>
          ))}
          {semana.restantes > 0 && (
            <li className="px-2 pt-1 text-xs text-slate-500 dark:text-slate-400">
              e mais {semana.restantes} {semana.restantes === 1 ? 'entrega' : 'entregas'}
            </li>
          )}
        </ul>
        </>
      )}

      {semana.avaliacoes.length > 0 && (
        <div className="mt-3 border-t border-slate-900/[0.06] pt-3 dark:border-white/[0.08]">
          <p className="rotulo mb-1">Avaliações da semana</p>
          <ul className="-mx-2 space-y-0.5">
            {semana.avaliacoes.map((l) => (
              <li key={l.prazo.id}>
                <LinhaPrazo linha={l} prova onClick={() => onAbrirEvento(eventoDoPrazo(l, eventos))} />
              </li>
            ))}
          </ul>
        </div>
      )}

      <p className="mt-5 flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
        {!perfil.canvasConectado ? (
          <>
            <Bolinha cor="bg-red-500" />
            Canvas desconectado
            <button
              type="button"
              onClick={() => toast('Em breve: conexão com o Canvas')}
              className="rounded font-semibold text-accent-700 hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-accent-300"
            >
              Conectar
            </button>
          </>
        ) : horasDesdeSync === null ? (
          <>
            <Bolinha cor="bg-amber-500" />
            Canvas conectado · nunca sincronizado
          </>
        ) : horasDesdeSync > HORAS_DESATUALIZADO ? (
          <>
            <Bolinha cor="bg-amber-500" />
            Última sincronização há mais de 24 h
          </>
        ) : (
          <>
            <Bolinha cor="bg-emerald-500" />
            Canvas conectado · sincronizado {tempoRelativo(perfil.ultimaSincronizacao!, agora)}
          </>
        )}
      </p>

      <BotaoSincronizar geral={geral} bloqueado={bloqueado || !perfil.canvasConectado} onClick={onSincronizar} />
    </GlassPanel>
  )
}

function LinhaPrazo({ linha, prova = false, onClick }: { linha: LinhaSemana; prova?: boolean; onClick: () => void }) {
  const { prazo, materia, atrasada, quando } = linha
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex w-full items-center gap-2.5 rounded-xl px-2 py-1.5 text-left transition-colors hover:bg-slate-900/5 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:hover:bg-white/5"
    >
      {prova ? (
        <PencilLine className="h-4 w-4 shrink-0 text-red-600 dark:text-red-400" aria-hidden="true" />
      ) : null}
      <span className={`shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-bold ${MATERIA_CORES[materia.cor].badge}`} title={materia.nome}>
        {materia.sigla}
      </span>
      <span className="min-w-0 flex-1 truncate text-sm text-slate-800 dark:text-slate-100" title={prazo.titulo}>
        {prazo.titulo}
      </span>
      <span className={`shrink-0 text-xs tabular-nums ${atrasada ? `font-semibold ${TONES.vermelho.text}` : 'text-slate-500 dark:text-slate-400'}`}>
        {prova ? textoProva(prazo.data) : atrasada ? `atrasada · ${quando}` : quando}
      </span>
    </button>
  )
}
const Bolinha = ({ cor }: { cor: string }) => <span className={`h-2 w-2 shrink-0 rounded-full ${cor}`} aria-hidden="true" />

function BotaoSincronizar({ geral, bloqueado, onClick }: { geral: EstadoGeral; bloqueado: boolean; onClick: (escopo: EscopoSync) => void }) {
  const rodando = geral.fase === 'sincronizando'
  const base =
    'flex h-11 items-center justify-center gap-2 rounded-xl text-sm font-semibold shadow-sm transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-800 disabled:cursor-not-allowed'

  if (geral.fase === 'sucesso') {
    const n = geral.novos
    return (
      <div role="status" className={`${base} mt-4 w-full ${TONES.verde.box}`}>
        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
        {geral.escopo === 'avisos'
          ? 'Avisos atualizados'
          : `Tudo atualizado · ${n === 0 ? 'nenhum material novo' : `${n} ${n === 1 ? 'novo material' : 'novos materiais'}`}`}
      </div>
    )
  }

  const progresso = geral.fase === 'sincronizando' ? geral.progresso : null
  const soAvisos = geral.fase === 'sincronizando' && geral.escopo === 'avisos'
  const desabilitado = rodando || bloqueado

  return (
    <div>
      {geral.fase === 'erro' && (
        <p role="alert" className={`mt-4 text-sm ${TONES.vermelho.text}`} title={geral.mensagem}>
          Não foi possível sincronizar.
        </p>
      )}
      <div className={`${geral.fase === 'erro' ? 'mt-2' : 'mt-4'} flex gap-2`} role="group" aria-label="Sincronizar com o Canvas">
        <button
          type="button"
          onClick={() => onClick('tudo')}
          disabled={desabilitado}
          title="Materiais, tarefas, notas e avisos de todas as matérias"
          className={`${base} flex-1 bg-accent px-3 text-accent-contrast hover:bg-accent-hover disabled:opacity-60 disabled:hover:bg-accent`}
        >
          <RefreshCw className={`h-4 w-4 ${rodando && !soAvisos ? 'animate-spin' : ''}`} aria-hidden="true" />
          {rodando && !soAvisos ? 'Sincronizando…' : geral.fase === 'erro' ? 'Tentar de novo' : 'Sincronizar tudo'}
        </button>
        <button
          type="button"
          onClick={() => onClick('avisos')}
          disabled={desabilitado}
          title="Só os avisos dos professores: mais rápido, sem baixar materiais"
          className={`${base} shrink-0 border border-accent/30 bg-white/70 px-3 text-accent-700 hover:bg-white disabled:opacity-60 dark:bg-white/5 dark:text-accent-300 dark:hover:bg-white/10`}
        >
          <Megaphone className={`h-4 w-4 ${soAvisos ? 'animate-pulse' : ''}`} aria-hidden="true" />
          {soAvisos ? 'Atualizando…' : 'Só avisos'}
        </button>
      </div>
      {rodando && (
        <div className="mt-2" aria-live="polite">
          <div className="h-1 overflow-hidden rounded-full bg-slate-900/10 dark:bg-white/10">
            <div
              className="h-full rounded-full bg-accent-500 transition-all duration-500 dark:bg-accent-400"
              style={{ width: progresso ? `${(progresso.indice / progresso.total) * 100}%` : '4%' }}
            />
          </div>
          <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-300">
            {progresso
              ? `${soAvisos ? 'Avisos de ' : ''}${progresso.materia} (${progresso.indice} de ${progresso.total})`
              : 'Conectando ao Canvas…'}
          </p>
        </div>
      )}
    </div>
  )
}
