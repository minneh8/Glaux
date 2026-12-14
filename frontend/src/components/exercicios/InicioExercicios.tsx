import { useMemo, useState, type FormEvent } from 'react'
import { AlertCircle, ChevronDown, PencilLine, RotateCcw, Sparkles } from 'lucide-react'
import type { Materia } from '../../data/mock'
import type { Dificuldade, PedidoRevisao, TipoExercicio } from '../../services/tipos'
import { getRevisao, textoDoErro } from '../../services/api'
import { useAsync } from '../../hooks/useAsync'
import { topicosPorAcerto } from '../../lib/materias'
import { sugestoesDeTema } from '../../lib/sugestoes'
import { MATERIA_CORES } from '../../lib/materiaColors'
import { Segmented } from '../ui/Segmented'
import { botaoPrincipal, botaoSecundario, cardSolido } from '../ui/estilos'
import { campoSelect, campoTexto, chip, rotuloCampo } from '../ui/campos'

export interface PedidoSessao {
  materiaId: string
  topico: string
  quantidade: number
  tipo: TipoExercicio
  dificuldade: Dificuldade
}

const QUANTIDADES = [
  { id: '5' as const, label: '5 questões' },
  { id: '10' as const, label: '10 questões' },
]
const QTD_MIN = 1
const QTD_MAX = 10

const DIFICULDADES: { id: Dificuldade; label: string }[] = [
  { id: 'facil', label: 'Fácil' },
  { id: 'medio', label: 'Médio' },
  { id: 'dificil', label: 'Difícil' },
]

const TIPOS: { id: TipoExercicio; label: string }[] = [
  { id: 'multipla_escolha', label: 'Múltipla escolha' },
  { id: 'dissertativa', label: 'Dissertativa' },
  { id: 'misto', label: 'Misto' },
]

/** Escolher matéria → tópico (o pior vem sugerido) → quantidade → tipo → dificuldade.
 *  O simulado de revisão usa os mesmos campos, menos o tópico (os temas vêm do desempenho). */
export function InicioExercicios({
  materias,
  inicial,
  erro,
  onComecar,
  onRevisao,
}: {
  materias: Materia[]
  inicial: Partial<PedidoSessao>
  /** Erro da última tentativa de gerar (mostrado no topo do formulário). */
  erro: unknown
  onComecar: (p: PedidoSessao) => void
  onRevisao: (p: PedidoRevisao) => void
}) {
  const [materiaId, setMateriaId] = useState(() =>
    inicial.materiaId && materias.some((m) => m.id === inicial.materiaId) ? inicial.materiaId : materias[0]?.id ?? '',
  )
  const materia = materias.find((m) => m.id === materiaId)
  const pior = materia ? topicosPorAcerto(materia)[0] : undefined
  /** Vazio = todos os temas da matéria (o gerador sorteia trechos de todas as aulas). */
  const [topico, setTopico] = useState(() => inicial.topico ?? '')
  /** Texto do campo: os atalhos 5 e 10 ou um número digitado de 1 a 10. */
  const [quantidade, setQuantidade] = useState(String(inicial.quantidade ?? 5))
  const qtd = Number(quantidade)
  const qtdValida = Number.isInteger(qtd) && qtd >= QTD_MIN && qtd <= QTD_MAX
  const [tipo, setTipo] = useState<TipoExercicio>(inicial.tipo ?? 'multipla_escolha')
  const [dificuldade, setDificuldade] = useState<Dificuldade>(inicial.dificuldade ?? 'medio')
  /** Temas fracos da matéria (até 3, média abaixo de 8): o que a revisão vai cobrir. */
  const revisao = useAsync(() => (materiaId ? getRevisao(materiaId) : Promise.resolve([])), [materiaId])
  const temasRevisao = revisao.data ?? []

  const escolherTopico = (t: string) => setTopico(t)

  const opcoes = useMemo(() => sugestoesDeTema(materia), [materia])
  const tamanhoTopico = topico.trim().length
  /** Em branco (todos os temas) ou pelo menos 2 caracteres. */
  const topicoValido = tamanhoTopico === 0 || tamanhoTopico >= 2
  const valido = !!materia && topicoValido && qtdValida
  const textoErro = erro ? textoDoErro(erro) : null

  const enviar = (e: FormEvent) => {
    e.preventDefault()
    if (!valido) return
    onComecar({ materiaId, topico: topico.trim(), quantidade: qtd, tipo, dificuldade })
  }

  const revisar = () => {
    if (!materia || !qtdValida || temasRevisao.length === 0) return
    onRevisao({ materiaId, quantidade: qtd, tipo, dificuldade })
  }

  return (
    <form onSubmit={enviar} className={`${cardSolido} mx-auto w-full max-w-2xl p-6 sm:p-8`}>
      <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-accent-700 dark:text-accent-300">
        <Sparkles className="h-3.5 w-3.5" aria-hidden="true" /> Agente Gerador
      </p>
      <h2 className="mt-2 text-xl font-semibold text-slate-900 dark:text-white">Nova rodada de questões</h2>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">As questões saem do material da matéria. Cada resposta atualiza seu desempenho.</p>

      {textoErro && (
        <div role="alert" className="mt-5 flex gap-3 rounded-2xl bg-rose-500/10 p-4 text-sm text-rose-800 dark:text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">{textoErro.titulo}</p>
            {textoErro.detalhe && <p className="mt-0.5">{textoErro.detalhe}</p>}
          </div>
        </div>
      )}

      <div className="mt-6 space-y-6">
        <div>
          <label htmlFor="ex-materia" className={rotuloCampo}>
            1. Matéria
          </label>
          <div className="relative">
            {materia && (
              <span className={`pointer-events-none absolute left-3.5 top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full ${MATERIA_CORES[materia.cor].strip}`} aria-hidden="true" />
            )}
            <select id="ex-materia" value={materiaId} onChange={(e) => setMateriaId(e.target.value)} className={`${campoSelect} pl-8`}>
              {materias.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.nome}
                </option>
              ))}
            </select>
            <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" aria-hidden="true" />
          </div>
        </div>

        <div>
          <label htmlFor="ex-topico" className={rotuloCampo}>
            2. Tópico
          </label>
          <input
            id="ex-topico"
            value={topico}
            onChange={(e) => escolherTopico(e.target.value)}
            placeholder="Em branco = todos os temas"
            aria-describedby="ex-topico-dica"
            maxLength={200}
            autoComplete="off"
            className={campoTexto}
          />
          <p id="ex-topico-dica" className={`mt-1.5 text-xs ${topicoValido ? 'text-slate-500 dark:text-slate-400' : 'text-rose-700 dark:text-rose-300'}`}>
            {topicoValido
              ? 'Deixe em branco para questões de todas as aulas, ou escolha uma aula abaixo.'
              : 'Digite pelo menos 2 letras ou deixe em branco para todos os temas.'}
          </p>
          {materia && (
            <div className="mt-3 flex flex-wrap gap-2" aria-label="Sugestões de tópico">
              <button type="button" onClick={() => escolherTopico('')} className={chip(tamanhoTopico === 0)} aria-pressed={tamanhoTopico === 0}>
                <span className="truncate">Todos os temas</span>
              </button>
              {opcoes.map((s) => (
                <button key={s} type="button" onClick={() => escolherTopico(s)} className={chip(topico === s)} title={s}>
                  <span className="truncate">{s}</span>
                  {pior && s === pior.nome && (
                    <span className="shrink-0 rounded-full bg-rose-500/15 px-1.5 text-[10px] font-semibold uppercase text-rose-700 dark:text-rose-300">{pior.acertos}%</span>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>

        <div>
          <span id="ex-qtd" className={rotuloCampo}>
            3. Quantidade
          </span>
          <div className="flex flex-wrap items-center gap-3">
            <Segmented
              options={QUANTIDADES}
              value={quantidade as '5' | '10'}
              onChange={setQuantidade}
              ariaLabel="Quantidade de questões"
              layoutId="ex-qtd-indicador"
            />
            <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
              ou
              <input
                type="number"
                inputMode="numeric"
                min={QTD_MIN}
                max={QTD_MAX}
                step={1}
                value={quantidade}
                onChange={(e) => setQuantidade(e.target.value)}
                aria-label={`Quantidade de questões (${QTD_MIN} a ${QTD_MAX})`}
                aria-invalid={!qtdValida}
                className={`${campoTexto} !w-20 text-center`}
              />
              questões
            </label>
          </div>
          {!qtdValida && (
            <p role="alert" className="mt-2 text-xs text-rose-700 dark:text-rose-300">
              Digite um número inteiro de {QTD_MIN} a {QTD_MAX}.
            </p>
          )}
        </div>

        <div className="grid grid-cols-1 gap-6 sm:grid-cols-12">
          <div className="sm:col-span-7">
            <span id="ex-tipo" className={rotuloCampo}>
              4. Tipo
            </span>
            <Segmented options={TIPOS} value={tipo} onChange={setTipo} ariaLabel="Tipo de questão" layoutId="ex-tipo-indicador" />
          </div>
          <div className="sm:col-span-5">
            <span id="ex-dificuldade" className={rotuloCampo}>
              5. Dificuldade
            </span>
            <Segmented options={DIFICULDADES} value={dificuldade} onChange={setDificuldade} ariaLabel="Dificuldade das questões" layoutId="ex-dificuldade-indicador" />
          </div>
        </div>
      </div>

      <button type="submit" disabled={!valido} className={`${botaoPrincipal} mt-8 w-full justify-center disabled:opacity-50`}>
        <PencilLine className="h-4 w-4" aria-hidden="true" /> Começar
      </button>

      <div className="mt-6 border-t border-slate-900/[0.06] pt-5 dark:border-white/10">
        <button
          type="button"
          onClick={revisar}
          disabled={temasRevisao.length === 0 || !qtdValida}
          aria-describedby="ex-revisao-temas"
          className={`${botaoSecundario} w-full justify-center disabled:cursor-not-allowed disabled:opacity-50`}
        >
          <RotateCcw className="h-4 w-4" aria-hidden="true" /> Simulado de revisão
        </button>
        <p id="ex-revisao-temas" className="mt-2 text-center text-xs text-slate-600 dark:text-slate-400">
          {revisao.loading && temasRevisao.length === 0
            ? 'Procurando seus temas fracos…'
            : temasRevisao.length > 0
              ? `Revisar: ${temasRevisao.map((t) => t.tema).join(', ')}. Usa a quantidade, o tipo e a dificuldade acima.`
              : 'Faça um simulado e erre algum tema para liberar a revisão.'}
        </p>
      </div>
    </form>
  )
}
