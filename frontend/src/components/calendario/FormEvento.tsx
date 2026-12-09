import { useEffect, useId, useState, useSyncExternalStore, type FormEvent, type KeyboardEvent } from 'react'
import { addDays, format } from 'date-fns'
import { ChevronDown } from 'lucide-react'
import type { Materia } from '../../data/mock'
import type { StudyEvent, TipoEditavel } from '../../types'
import type { DadosEvento } from '../../services/api'
import { MATERIA_CORES } from '../../lib/materiaColors'
import { EVENT_TYPES } from '../../lib/eventTypes'
import { CenterModal } from '../ui/CenterModal'
import { campoSelect, campoTexto, chip, rotuloCampo } from '../ui/campos'
import { botaoPrincipal, botaoSecundario } from '../ui/estilos'

export type PedidoForm = { modo: 'novo'; inicio: Date; fim: Date } | { modo: 'editar'; evento: StudyEvent }

let atual: PedidoForm | null = null
const ouvintes = new Set<() => void>()
const definir = (p: PedidoForm | null) => {
  atual = p
  ouvintes.forEach((o) => o())
}
/** Abre o formulário (novo evento com horário sugerido, ou edição de um evento). */
export const abrirForm = (p: PedidoForm) => definir(p)
export const fecharForm = () => definir(null)
export const formAberto = () => atual !== null

const TIPOS: { id: TipoEditavel; rotulo: string }[] = [
  { id: 'estudo', rotulo: 'Estudo' },
  { id: 'aula', rotulo: 'Aula' },
  { id: 'pessoal', rotulo: 'Pessoal' },
  { id: 'prova', rotulo: 'Prova' },
]

interface Campos {
  titulo: string
  tipo: TipoEditavel
  materiaId: string
  data: string
  inicio: string
  fim: string
  repetir: boolean
  repetirAte: string
  descricao: string
}

const ymd = (d: Date) => format(d, 'yyyy-MM-dd')
const hm = (d: Date) => format(d, 'HH:mm')
const juntar = (data: string, hora: string) => new Date(`${data}T${hora}:00`)

function camposIniciais(p: PedidoForm): Campos {
  if (p.modo === 'novo') {
    return {
      titulo: '',
      tipo: 'estudo',
      materiaId: '',
      data: ymd(p.inicio),
      inicio: hm(p.inicio),
      fim: hm(p.fim),
      repetir: false,
      repetirAte: ymd(addDays(p.inicio, 28)),
      descricao: '',
    }
  }
  const e = p.evento
  return {
    titulo: e.title,
    tipo: (['estudo', 'aula', 'pessoal', 'prova'] as const).includes(e.type as TipoEditavel) ? (e.type as TipoEditavel) : 'estudo',
    materiaId: e.materiaId,
    data: ymd(e.start),
    inicio: hm(e.start),
    fim: hm(e.end),
    repetir: false,
    repetirAte: ymd(addDays(e.start, 28)),
    descricao: e.fonte === 'rotina' ? '' : e.description,
  }
}

interface Props {
  materias: Materia[]
  /** Devolve true quando salvou (o formulário fecha). */
  onSalvar: (dados: DadosEvento, evento?: StudyEvent) => Promise<boolean>
}

export function FormEvento({ materias, onSalvar }: Props) {
  const pedido = useSyncExternalStore(
    (o) => {
      ouvintes.add(o)
      return () => ouvintes.delete(o)
    },
    () => atual,
  )
  return (
    <CenterModal
      open={pedido !== null}
      onClose={fecharForm}
      label={pedido?.modo === 'editar' ? 'Editar evento' : 'Novo evento'}
      header={<h2 className="text-lg font-semibold text-slate-900 dark:text-white">{pedido?.modo === 'editar' ? 'Editar evento' : 'Novo evento'}</h2>}
    >
      {pedido && <Formulario key={pedido.modo === 'editar' ? pedido.evento.id : 'novo'} pedido={pedido} materias={materias} onSalvar={onSalvar} />}
    </CenterModal>
  )
}

function Formulario({ pedido, materias, onSalvar }: { pedido: PedidoForm } & Props) {
  const id = useId()
  const [c, setC] = useState<Campos>(() => camposIniciais(pedido))
  const [tentou, setTentou] = useState(false)
  const [salvando, setSalvando] = useState(false)
  const evento = pedido.modo === 'editar' ? pedido.evento : undefined
  const rotina = evento?.fonte === 'rotina'
  const repetidoExistente = !!evento?.recorrente
  const mudar = (campos: Partial<Campos>) => setC((x) => ({ ...x, ...campos }))

  // Ao mudar o início, o fim acompanha (mantém a duração).
  const [duracao, setDuracao] = useState(() => juntar(c.data, c.fim).getTime() - juntar(c.data, c.inicio).getTime())
  useEffect(() => {
    const d = juntar(c.data, c.fim).getTime() - juntar(c.data, c.inicio).getTime()
    if (d > 0) setDuracao(d)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [c.fim])
  const mudarInicio = (inicio: string) => {
    const novoFim = new Date(juntar(c.data, inicio).getTime() + duracao)
    mudar({ inicio, fim: ymd(novoFim) === c.data ? hm(novoFim) : c.fim })
  }

  const erros = {
    titulo: !rotina && c.titulo.trim() === '' ? 'Dê um título ao evento.' : null,
    fim: !c.inicio || !c.fim || c.fim <= c.inicio ? 'O fim precisa ser depois do início.' : null,
    repetir: c.repetir && c.repetirAte < c.data ? 'A repetição termina antes do evento.' : null,
  }
  const valido = !erros.titulo && !erros.fim && !erros.repetir

  async function salvar(e?: FormEvent) {
    e?.preventDefault()
    setTentou(true)
    if (!valido || salvando) return
    setSalvando(true)
    const dados: DadosEvento = {
      titulo: rotina ? evento!.title : c.titulo.trim(),
      tipo: rotina ? 'aula' : c.tipo,
      materiaId: c.materiaId || null,
      inicio: juntar(c.data, c.inicio),
      fim: juntar(c.data, c.fim),
      descricao: c.descricao.trim() || null,
      repetirAte: c.repetir ? c.repetirAte : null,
    }
    const ok = await onSalvar(dados, evento)
    setSalvando(false)
    if (ok) fecharForm()
  }

  // Enter salva; na descrição, Ctrl/Cmd + Enter (Enter sozinho quebra a linha).
  const atalhoDescricao = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) salvar()
  }

  const materiaSel = materias.find((m) => m.id === c.materiaId)
  const erro = (texto: string | null, campoId: string) =>
    tentou && texto ? (
      <p id={campoId} className="mt-1.5 text-xs text-red-700 dark:text-red-400" role="alert">
        {texto}
      </p>
    ) : null

  return (
    <form onSubmit={salvar} className="grid gap-4 sm:grid-cols-2" noValidate>
      <div className="sm:col-span-2">
        <label htmlFor={`${id}-t`} className={rotuloCampo}>
          Título
        </label>
        <input
          id={`${id}-t`}
          className={campoTexto}
          value={rotina ? evento!.title : c.titulo}
          disabled={rotina}
          onChange={(e) => mudar({ titulo: e.target.value })}
          placeholder="Ex.: Revisar listas de SQL"
          maxLength={120}
          autoFocus={!rotina}
          aria-invalid={tentou && !!erros.titulo}
          aria-describedby={`${id}-te`}
        />
        {rotina && <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">Aula do seu horário: o nome vem da matéria.</p>}
        {erro(erros.titulo, `${id}-te`)}
      </div>

      {!rotina && (
        <div className="sm:col-span-2">
          <span className={rotuloCampo} id={`${id}-tipo`}>
            Tipo
          </span>
          <div className="flex flex-wrap gap-2" role="radiogroup" aria-labelledby={`${id}-tipo`}>
            {TIPOS.map((t) => {
              const ativo = c.tipo === t.id
              // Prova: vermelho e com o ícone das avaliações do Canvas (sem o cadeado).
              const Icone = t.id === 'prova' ? EVENT_TYPES.prova.icon : null
              const classe =
                t.id === 'prova' && ativo
                  ? 'inline-flex h-8 max-w-full items-center gap-1.5 rounded-full border border-red-400 bg-red-50 px-3 text-xs font-medium text-red-800 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:border-red-400/60 dark:bg-red-500/20 dark:text-red-200'
                  : chip(ativo)
              return (
                <button key={t.id} type="button" role="radio" aria-checked={ativo} onClick={() => mudar({ tipo: t.id })} className={classe}>
                  {Icone && <Icone className={`h-3.5 w-3.5 ${ativo ? '' : 'text-red-600 dark:text-red-400'}`} aria-hidden="true" />}
                  {t.rotulo}
                </button>
              )
            })}
          </div>
        </div>
      )}

      <div className="sm:col-span-2">
        <label htmlFor={`${id}-m`} className={rotuloCampo}>
          Matéria {!rotina && <span className="font-normal normal-case tracking-normal">(opcional)</span>}
        </label>
        <div className="relative">
          {materiaSel && (
            <span className={`pointer-events-none absolute left-3.5 top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full ${MATERIA_CORES[materiaSel.cor].strip}`} aria-hidden="true" />
          )}
          <select id={`${id}-m`} className={`${campoSelect} ${materiaSel ? 'pl-8' : ''}`} value={c.materiaId} onChange={(e) => mudar({ materiaId: e.target.value })}>
            {!rotina && <option value="">Sem matéria</option>}
            {materias.map((m) => (
              <option key={m.id} value={m.id}>
                {m.sigla} · {m.nome}
              </option>
            ))}
          </select>
          <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" aria-hidden="true" />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:col-span-2 sm:grid-cols-3">
        <div className="col-span-2 sm:col-span-1">
          <label htmlFor={`${id}-d`} className={rotuloCampo}>
            Data
          </label>
          <input id={`${id}-d`} type="date" className={campoTexto} value={c.data} onChange={(e) => e.target.value && mudar({ data: e.target.value })} />
        </div>
        <div>
          <label htmlFor={`${id}-i`} className={rotuloCampo}>
            Início
          </label>
          <input id={`${id}-i`} type="time" step={900} className={`${campoTexto} tabular-nums`} value={c.inicio} onChange={(e) => mudarInicio(e.target.value)} />
        </div>
        <div>
          <label htmlFor={`${id}-f`} className={rotuloCampo}>
            Fim
          </label>
          <input
            id={`${id}-f`}
            type="time"
            step={900}
            className={`${campoTexto} tabular-nums`}
            value={c.fim}
            onChange={(e) => mudar({ fim: e.target.value })}
            aria-invalid={tentou && !!erros.fim}
            aria-describedby={`${id}-fe`}
          />
        </div>
        <div className="col-span-2 sm:col-span-3">{erro(erros.fim, `${id}-fe`)}</div>
      </div>

      {!rotina && !repetidoExistente && (
        <div className="sm:col-span-2">
          <span className={rotuloCampo} id={`${id}-rep`}>
            Repetir
          </span>
          <div className="flex flex-wrap items-center gap-2" role="radiogroup" aria-labelledby={`${id}-rep`}>
            <button type="button" role="radio" aria-checked={!c.repetir} onClick={() => mudar({ repetir: false })} className={chip(!c.repetir)}>
              Não
            </button>
            <button type="button" role="radio" aria-checked={c.repetir} onClick={() => mudar({ repetir: true })} className={chip(c.repetir)}>
              Toda semana até
            </button>
            {c.repetir && (
              <input
                type="date"
                aria-label="Repetir até"
                className={`${campoTexto} h-8 w-auto`}
                value={c.repetirAte}
                min={c.data}
                onChange={(e) => e.target.value && mudar({ repetirAte: e.target.value })}
              />
            )}
          </div>
          {erro(erros.repetir, `${id}-re`)}
        </div>
      )}

      {!rotina && (
        <div className="sm:col-span-2">
          <label htmlFor={`${id}-desc`} className={rotuloCampo}>
            Descrição <span className="font-normal normal-case tracking-normal">(opcional)</span>
          </label>
          <textarea
            id={`${id}-desc`}
            rows={3}
            className={`${campoTexto} h-auto resize-y py-2.5`}
            value={c.descricao}
            onChange={(e) => mudar({ descricao: e.target.value })}
            onKeyDown={atalhoDescricao}
            maxLength={2000}
          />
        </div>
      )}

      <div className="flex justify-end gap-3 border-t border-slate-900/[0.06] pt-4 sm:col-span-2 dark:border-white/[0.08]">
        <button type="button" onClick={fecharForm} className={botaoSecundario}>
          Cancelar
        </button>
        <button type="submit" className={botaoPrincipal} disabled={salvando}>
          {salvando ? 'Salvando…' : 'Salvar'}
        </button>
      </div>
    </form>
  )
}
