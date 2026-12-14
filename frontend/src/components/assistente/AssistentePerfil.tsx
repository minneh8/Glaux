import { useEffect, useId, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { ArrowLeft, Check, ChevronDown, Copy, Plus, Trash2 } from 'lucide-react'
import type { AulaRotina, CandidataMateria, Perfil } from '../../data/mock'
import { assistenteStore, type PassoAssistente } from '../../hooks/useAssistente'
import { primeiraSyncPendente } from '../../lib/primeiraSync'
import { useModalValor } from '../../hooks/useModalStore'
import { MATERIA_CORES } from '../../lib/materiaColors'
import { useMotionPresets } from '../../lib/motion'
import { getCandidatasMaterias, getPerfil, getRotina, salvarPerfil, salvarRotina, textoDoErro } from '../../services/api'
import { CenterModal } from '../ui/CenterModal'
import { campoSelect, campoTexto, chip, rotuloCampo } from '../ui/campos'
import { botaoPrincipal, botaoSecundario, linkDiscreto } from '../ui/estilos'
import { SeletorHora } from '../ui/SeletorHora'
import { useToast } from '../Toast'

/** Fechar o assistente sem concluir: não abre sozinho de novo até recarregar a página. */
const CHAVE_ADIADO = 'glaux-assistente-adiado'

const TITULOS: Record<PassoAssistente, { titulo: string; texto: string }> = {
  1: { titulo: 'Seu curso', texto: 'O Glaux usa isso para calcular quanto falta para passar.' },
  2: { titulo: 'Suas matérias', texto: 'Escolha as matérias que você quer acompanhar neste semestre.' },
  3: { titulo: 'Horários de aula', texto: 'Opcional. Suas aulas aparecem no calendário toda semana.' },
}

/** Seg a Sáb (0 = domingo fica de fora: quase nunca tem aula). */
const DIAS = [
  { dia: 1, rotulo: 'Seg', nome: 'segunda' },
  { dia: 2, rotulo: 'Ter', nome: 'terça' },
  { dia: 3, rotulo: 'Qua', nome: 'quarta' },
  { dia: 4, rotulo: 'Qui', nome: 'quinta' },
  { dia: 5, rotulo: 'Sex', nome: 'sexta' },
  { dia: 6, rotulo: 'Sáb', nome: 'sábado' },
]

/** Uma linha do passo 3: a mesma aula (matéria, horário e local) em um ou mais dias da semana. */
interface LinhaAula extends Omit<AulaRotina, 'dia'> {
  chave: number
  dias: number[]
}

let proximaChave = 1
const novaLinha = (a: Partial<Omit<LinhaAula, 'chave'>> = {}): LinhaAula => ({
  chave: proximaChave++,
  materiaId: a.materiaId ?? '',
  dias: a.dias ?? [1],
  inicio: a.inicio ?? '19:00',
  fim: a.fim ?? '20:40',
  local: a.local ?? '',
})

/** Aulas salvas (uma por dia) → linhas: mesma matéria, horário e local viram uma linha com vários dias. */
function agruparAulas(rotina: AulaRotina[]): LinhaAula[] {
  const grupos = new Map<string, LinhaAula>()
  for (const a of rotina) {
    const chave = [a.materiaId, a.inicio, a.fim, (a.local ?? '').trim()].join('|')
    const linha = grupos.get(chave)
    if (linha) {
      if (!linha.dias.includes(a.dia)) linha.dias = [...linha.dias, a.dia].sort()
    } else {
      grupos.set(chave, novaLinha({ ...a, dias: [a.dia] }))
    }
  }
  return [...grupos.values()]
}

/** Linhas → aulas da API (uma por dia; dias repetidos da mesma matéria e horário não duplicam). */
function expandirAulas(linhas: LinhaAula[]): AulaRotina[] {
  const vistas = new Set<string>()
  const saida: AulaRotina[] = []
  for (const { materiaId, dias, inicio, fim, local } of linhas) {
    for (const dia of [...dias].sort()) {
      const chave = [materiaId, dia, inicio, fim].join('|')
      if (vistas.has(chave)) continue
      vistas.add(chave)
      saida.push({ materiaId, dia, inicio, fim, local: local?.trim() || null })
    }
  }
  return saida
}

/** "5,5" ou "5.5" → 5.5; null quando não é uma nota de 0 a 10. */
function lerMedia(texto: string): number | null {
  const n = Number(texto.replace(',', '.').trim())
  return texto.trim() !== '' && Number.isFinite(n) && n >= 0 && n <= 10 ? n : null
}

const fmtMedia = (n: number) => n.toFixed(1).replace('.', ',')

function erroDaAula(a: LinhaAula): string | null {
  if (!a.materiaId) return 'Escolha a matéria.'
  if (a.dias.length === 0) return 'Escolha pelo menos um dia.'
  if (!a.inicio || !a.fim) return 'Preencha início e fim.'
  if (a.fim <= a.inicio) return 'O fim precisa ser depois do início.'
  return null
}

/**
 * Assistente de primeira vez (3 passos): curso, semestre e média; matérias
 * acompanhadas; horários de aula. Abre sozinho enquanto o perfil não está
 * completo e, depois, pelas Configurações e pelo Calendário.
 */
export function AssistentePerfil() {
  const aberto = useModalValor(assistenteStore)
  const [passo, setPasso] = useState<PassoAssistente>(1)
  const [direcao, setDirecao] = useState(1)
  // Cada abertura começa no passo pedido.
  useEffect(() => {
    if (aberto) {
      setDirecao(1)
      setPasso(aberto.passo)
    }
  }, [aberto])
  const irPara = (p: PassoAssistente) => {
    setDirecao(p > passo ? 1 : -1)
    setPasso(p)
  }

  // Primeira vez: abre sozinho se o perfil não está completo.
  useEffect(() => {
    // Primeira sincronização em andamento: quem abre o assistente, no fim dela, é o Início.
    if (sessionStorage.getItem(CHAVE_ADIADO) || primeiraSyncPendente()) return
    let vivo = true
    getPerfil()
      .then((p) => {
        // Curso e semestre já vêm do cadastro: começa nas matérias.
        if (vivo && !p.perfilCompleto && p.canvasConectado && !assistenteStore.get())
          assistenteStore.abrir({ passo: p.curso && p.semestre ? 2 : 1, sozinho: true })
      })
      .catch(() => {})
    return () => {
      vivo = false
    }
  }, [])

  return (
    <CenterModal
      open={aberto !== null}
      onClose={() => {
        if (aberto?.sozinho) sessionStorage.setItem(CHAVE_ADIADO, '1')
        assistenteStore.fechar()
      }}
      label="Configurar o Glaux"
      tamanho="lg"
      header={<CabecalhoAssistente passo={passo} />}
    >
      {/* Montado só com o modal aberto: cada abertura recarrega os dados. */}
      {aberto && <ConteudoAssistente passo={passo} direcao={direcao} irPara={irPara} />}
    </CenterModal>
  )
}

function CabecalhoAssistente({ passo }: { passo: PassoAssistente }) {
  const t = TITULOS[passo]
  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-wider text-accent-700 dark:text-accent-300">Passo {passo} de 3</p>
      <div className="mt-2 flex gap-1.5" aria-hidden="true">
        {([1, 2, 3] as const).map((p) => (
          <span key={p} className="h-1 flex-1 overflow-hidden rounded-full bg-slate-900/10 dark:bg-white/10">
            <span
              className="block h-full origin-left rounded-full bg-accent-500 transition-transform duration-300 dark:bg-accent-400"
              style={{ transform: `scaleX(${p <= passo ? 1 : 0})` }}
            />
          </span>
        ))}
      </div>
      <h2 className="mt-4 text-xl font-semibold text-slate-900 dark:text-white">{t.titulo}</h2>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t.texto}</p>
    </div>
  )
}

interface Dados {
  perfil: Perfil
  candidatas: CandidataMateria[]
  rotina: AulaRotina[]
}

function ConteudoAssistente({
  passo,
  direcao,
  irPara: mudarPasso,
}: {
  passo: PassoAssistente
  direcao: number
  irPara: (p: PassoAssistente) => void
}) {
  const toast = useToast()
  const { trocaPasso } = useMotionPresets()
  const [dados, setDados] = useState<Dados | null>(null)
  const [erroCarga, setErroCarga] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  // Formulário
  const [curso, setCurso] = useState('')
  const [semestre, setSemestre] = useState<number | null>(null)
  const [media, setMedia] = useState('5,0')
  const [marcadas, setMarcadas] = useState<Set<string>>(new Set())
  const [aulas, setAulas] = useState<LinhaAula[]>([])

  useEffect(() => {
    let vivo = true
    Promise.all([getPerfil(), getCandidatasMaterias(), getRotina()])
      .then(([perfil, candidatas, rotina]) => {
        if (!vivo) return
        setDados({ perfil, candidatas, rotina })
        setCurso(perfil.curso ?? perfil.sugestoes.curso ?? '')
        setSemestre(perfil.semestre ?? perfil.sugestoes.semestre ?? null)
        setMedia(fmtMedia(perfil.mediaAprovacao))
        setMarcadas(new Set(candidatas.filter((c) => c.acompanhada).map((c) => c.id)))
        setAulas(agruparAulas(rotina))
      })
      .catch((e) => vivo && setErroCarga(textoDoErro(e).titulo))
    return () => {
      vivo = false
    }
  }, [])

  const irPara = (p: PassoAssistente) => {
    setErro(null)
    mudarPasso(p)
  }

  const mediaNum = lerMedia(media)
  const passo1Ok = curso.trim() !== '' && semestre !== null && mediaNum !== null
  const errosAulas = aulas.map(erroDaAula)
  const passo3Ok = errosAulas.every((e) => e === null)

  async function salvar(acao: () => Promise<unknown>, depois: () => void) {
    setSalvando(true)
    setErro(null)
    try {
      await acao()
      depois()
    } catch (e) {
      setErro(textoDoErro(e).titulo)
    } finally {
      setSalvando(false)
    }
  }

  const avancar1 = () =>
    salvar(() => salvarPerfil({ curso: curso.trim(), semestre: semestre!, mediaAprovacao: mediaNum! }), () => irPara(2))

  const avancar2 = () => salvar(() => salvarPerfil({ materiasAcompanhadas: [...marcadas] }), () => irPara(3))

  const concluir = (comAulas: boolean) =>
    salvar(
      async () => {
        if (comAulas) {
          await salvarRotina(expandirAulas(aulas))
        }
        await salvarPerfil({ assistenteConcluido: true })
      },
      () => {
        sessionStorage.removeItem(CHAVE_ADIADO)
        assistenteStore.fechar()
        toast(comAulas && aulas.length ? 'Tudo pronto. Suas aulas já estão no calendário.' : 'Tudo pronto.')
      },
    )

  if (erroCarga) {
    return <p className="text-sm text-red-700 dark:text-red-400" role="alert">Não foi possível carregar seus dados: {erroCarga}</p>
  }
  if (!dados) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true" aria-label="Carregando">
        <div className="skeleton h-10 rounded-xl" />
        <div className="skeleton h-10 rounded-xl" />
        <div className="skeleton h-10 rounded-xl" />
      </div>
    )
  }

  const materiasMarcadas = dados.candidatas.filter((c) => marcadas.has(c.id))

  return (
    <div className="flex min-h-[18rem] flex-col">
      <div className="relative flex-1 overflow-x-hidden">
        <AnimatePresence mode="wait" custom={direcao} initial={false}>
          <motion.div key={passo} custom={direcao} variants={trocaPasso} initial="enter" animate="center" exit="exit">
            {passo === 1 && (
              <Passo1
                curso={curso}
                setCurso={setCurso}
                semestre={semestre}
                setSemestre={setSemestre}
                media={media}
                setMedia={setMedia}
                mediaValida={mediaNum !== null}
                sugestao={dados.perfil.sugestoes}
              />
            )}
            {passo === 2 && <Passo2 candidatas={dados.candidatas} marcadas={marcadas} setMarcadas={setMarcadas} />}
            {passo === 3 && <Passo3 aulas={aulas} setAulas={setAulas} materias={materiasMarcadas} erros={errosAulas} />}
          </motion.div>
        </AnimatePresence>
      </div>

      {erro && (
        <p className="mt-4 text-sm text-red-700 dark:text-red-400" role="alert">
          {erro}
        </p>
      )}

      {/* Rodapé dentro do conteúdo: os botões dependem do passo e do formulário. */}
      <div className="mt-6 flex flex-wrap items-center gap-3 border-t border-slate-900/[0.06] pt-5 dark:border-white/[0.08]">
        {passo > 1 && (
          <button type="button" onClick={() => irPara((passo - 1) as PassoAssistente)} className={botaoSecundario} disabled={salvando}>
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Voltar
          </button>
        )}
        <div className="ml-auto flex flex-wrap items-center gap-3">
          {passo === 3 && (
            <button type="button" onClick={() => concluir(false)} className={linkDiscreto} disabled={salvando}>
              Pular por agora
            </button>
          )}
          {passo === 1 && (
            <button type="button" onClick={avancar1} className={botaoPrincipal} disabled={!passo1Ok || salvando}>
              Continuar
            </button>
          )}
          {passo === 2 && (
            <button type="button" onClick={avancar2} className={botaoPrincipal} disabled={marcadas.size === 0 || salvando}>
              Continuar
            </button>
          )}
          {passo === 3 && (
            <button type="button" onClick={() => concluir(true)} className={botaoPrincipal} disabled={!passo3Ok || salvando}>
              <Check className="h-4 w-4" aria-hidden="true" />
              {salvando ? 'Salvando…' : 'Concluir'}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

// --- Passo 1: curso, semestre e média ------------------------------------------

function Passo1(props: {
  curso: string
  setCurso: (v: string) => void
  semestre: number | null
  setSemestre: (v: number) => void
  media: string
  setMedia: (v: string) => void
  mediaValida: boolean
  sugestao: Perfil['sugestoes']
}) {
  const id = useId()
  const { curso, setCurso, semestre, setSemestre, media, setMedia, mediaValida, sugestao } = props
  return (
    <div className="grid gap-5 sm:grid-cols-2">
      <div className="sm:col-span-2">
        <label htmlFor={`${id}-curso`} className={rotuloCampo}>
          Curso
        </label>
        <input
          id={`${id}-curso`}
          className={campoTexto}
          value={curso}
          onChange={(e) => setCurso(e.target.value)}
          placeholder="Ex.: Engenharia de Software"
          maxLength={120}
          autoComplete="off"
        />
        {sugestao.curso && curso.trim() === sugestao.curso && (
          <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">Sugerido pelos nomes das suas turmas no Canvas.</p>
        )}
      </div>
      <div>
        <label htmlFor={`${id}-semestre`} className={rotuloCampo}>
          Semestre
        </label>
        <div className="relative">
          <select
            id={`${id}-semestre`}
            className={campoSelect}
            value={semestre ?? ''}
            onChange={(e) => setSemestre(Number(e.target.value))}
          >
            <option value="" disabled>
              Escolha
            </option>
            {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
              <option key={n} value={n}>
                {n}º semestre
              </option>
            ))}
          </select>
          <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" aria-hidden="true" />
        </div>
      </div>
      <div>
        <label htmlFor={`${id}-media`} className={rotuloCampo}>
          Média de aprovação
        </label>
        <input
          id={`${id}-media`}
          className={`${campoTexto} tabular-nums`}
          value={media}
          onChange={(e) => setMedia(e.target.value)}
          inputMode="decimal"
          aria-invalid={!mediaValida}
          aria-describedby={`${id}-media-ajuda`}
        />
        <p id={`${id}-media-ajuda`} className={`mt-1.5 text-xs ${mediaValida ? 'text-slate-500 dark:text-slate-400' : 'text-red-700 dark:text-red-400'}`}>
          {mediaValida ? 'A nota mínima para passar na sua faculdade.' : 'Use um número de 0 a 10, como 5,0.'}
        </p>
      </div>
    </div>
  )
}

// --- Passo 2: matérias ------------------------------------------------------------

function Passo2({
  candidatas,
  marcadas,
  setMarcadas,
}: {
  candidatas: CandidataMateria[]
  marcadas: Set<string>
  setMarcadas: (s: Set<string>) => void
}) {
  if (candidatas.length === 0) {
    return <p className="text-sm text-slate-600 dark:text-slate-400">Nenhuma matéria encontrada. Sincronize o Canvas na tela Início e abra o assistente de novo.</p>
  }
  const alternar = (id: string) => {
    const s = new Set(marcadas)
    if (s.has(id)) s.delete(id)
    else s.add(id)
    setMarcadas(s)
  }
  return (
    <div>
      <p className="mb-3 text-sm text-slate-600 dark:text-slate-400">
        {marcadas.size} de {candidatas.length} marcadas
      </p>
      <ul className="flex flex-col gap-2">
        {candidatas.map((c) => {
          const ligada = marcadas.has(c.id)
          const nota = !ligada && c.motivo ? c.motivo : c.aviso
          return (
            <li key={c.id}>
              <label
                className={`flex cursor-pointer items-start gap-3 rounded-2xl border p-3 transition-colors focus-within:ring-2 focus-within:ring-accent-500 ${
                  ligada
                    ? 'border-accent-500/40 bg-accent/5'
                    : 'border-slate-900/10 bg-white/50 hover:bg-white/80 dark:border-white/10 dark:bg-white/[0.03] dark:hover:bg-white/[0.06]'
                }`}
              >
                <input type="checkbox" checked={ligada} onChange={() => alternar(c.id)} className="sr-only" />
                <span
                  className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-md border transition-colors ${
                    ligada ? 'border-accent-500 bg-accent text-accent-contrast' : 'border-slate-400 dark:border-slate-500'
                  }`}
                  aria-hidden="true"
                >
                  {ligada && <Check className="h-3.5 w-3.5" strokeWidth={3} />}
                </span>
                <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${MATERIA_CORES[c.cor].strip}`} aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">{c.nome}</span>
                    {c.etiqueta && (
                      <span className="rounded-full bg-slate-900/[0.06] px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-white/10 dark:text-slate-300">
                        {c.etiqueta}
                      </span>
                    )}
                  </span>
                  <span className="mt-0.5 block text-xs text-slate-500 dark:text-slate-400">
                    {c.sigla} · {c.materiais} {c.materiais === 1 ? 'material' : 'materiais'}
                    {nota && <> · {nota}</>}
                  </span>
                </span>
              </label>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

// --- Passo 3: horários de aula -------------------------------------------------

function Passo3({
  aulas,
  setAulas,
  materias,
  erros,
}: {
  aulas: LinhaAula[]
  setAulas: (a: LinhaAula[]) => void
  materias: CandidataMateria[]
  erros: (string | null)[]
}) {
  const id = useId()
  const mudar = (chave: number, campos: Partial<LinhaAula>) => setAulas(aulas.map((a) => (a.chave === chave ? { ...a, ...campos } : a)))
  const remover = (chave: number) => setAulas(aulas.filter((a) => a.chave !== chave))
  const adicionar = () => setAulas([...aulas, novaLinha({ materiaId: materias.length === 1 ? materias[0].id : '' })])
  const alternarDia = (a: LinhaAula, dia: number) =>
    mudar(a.chave, { dias: a.dias.includes(dia) ? a.dias.filter((d) => d !== dia) : [...a.dias, dia].sort() })
  /** Copia a linha (mesmos dias e horário), para trocar só a matéria. */
  const duplicar = (a: LinhaAula) => {
    const i = aulas.indexOf(a)
    setAulas([...aulas.slice(0, i + 1), novaLinha({ ...a, materiaId: '' }), ...aulas.slice(i + 1)])
  }

  return (
    <div>
      {aulas.length === 0 && (
        <p className="mb-4 text-sm text-slate-600 dark:text-slate-400">Nenhum horário ainda. Adicione suas aulas ou pule este passo.</p>
      )}
      <ul className="flex flex-col gap-3">
        {aulas.map((a, i) => {
          const pre = `${id}-${a.chave}`
          return (
            <li key={a.chave} className="rounded-2xl border border-slate-900/10 bg-white/50 p-4 dark:border-white/10 dark:bg-white/[0.03]">
              <div className="flex items-start gap-2">
                <div className="relative min-w-0 flex-1">
                  <label htmlFor={`${pre}-m`} className="sr-only">
                    Matéria
                  </label>
                  <select id={`${pre}-m`} className={campoSelect} value={a.materiaId} onChange={(e) => mudar(a.chave, { materiaId: e.target.value })}>
                    <option value="" disabled>
                      Escolha a matéria
                    </option>
                    {materias.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.sigla} · {m.nome}
                      </option>
                    ))}
                  </select>
                  <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" aria-hidden="true" />
                </div>
                <button
                  type="button"
                  onClick={() => remover(a.chave)}
                  className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-slate-500 transition-colors hover:bg-slate-900/5 hover:text-red-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:hover:bg-white/10 dark:hover:text-red-400"
                  aria-label={`Remover aula ${i + 1}`}
                  title="Remover"
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>

              <fieldset className="mt-3">
                <legend className="mb-1.5 text-xs text-slate-600 dark:text-slate-400">
                  Dias da semana <span className="text-slate-500 dark:text-slate-400">(marque todos em que essa aula acontece)</span>
                </legend>
                <div className="flex flex-wrap gap-1.5">
                  {DIAS.map((d) => {
                    const marcado = a.dias.includes(d.dia)
                    return (
                      <button
                        key={d.dia}
                        type="button"
                        aria-pressed={marcado}
                        aria-label={d.nome}
                        onClick={() => alternarDia(a, d.dia)}
                        className={chip(marcado)}
                      >
                        {marcado && <Check className="h-3 w-3" aria-hidden="true" />}
                        {d.rotulo}
                      </button>
                    )
                  })}
                </div>
              </fieldset>

              <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-[7rem_7rem_minmax(0,1fr)]">
                <div>
                  <label htmlFor={`${pre}-i`} className={rotuloCampo}>
                    Início
                  </label>
                  <SeletorHora id={`${pre}-i`} value={a.inicio} onChange={(v) => mudar(a.chave, { inicio: v })} />
                </div>
                <div>
                  <label htmlFor={`${pre}-f`} className={rotuloCampo}>
                    Fim
                  </label>
                  <SeletorHora id={`${pre}-f`} value={a.fim} onChange={(v) => mudar(a.chave, { fim: v })} aria-invalid={!!a.inicio && !!a.fim && a.fim <= a.inicio} />
                </div>
                <div className="col-span-2 sm:col-span-1">
                  <label htmlFor={`${pre}-l`} className={rotuloCampo}>
                    Local <span className="font-normal normal-case tracking-normal">(opcional)</span>
                  </label>
                  <input
                    id={`${pre}-l`}
                    className={campoTexto}
                    value={a.local ?? ''}
                    onChange={(e) => mudar(a.chave, { local: e.target.value })}
                    placeholder="Ex.: Sala H15"
                    maxLength={80}
                  />
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                {erros[i] ? (
                  <p className="text-xs text-red-700 dark:text-red-400" role="alert">
                    {erros[i]}
                  </p>
                ) : (
                  <span />
                )}
                <button type="button" onClick={() => duplicar(a)} className={linkDiscreto}>
                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  Copiar para outra matéria
                </button>
              </div>
            </li>
          )
        })}
      </ul>
      <button type="button" onClick={adicionar} className={`${botaoSecundario} mt-3`} disabled={materias.length === 0}>
        <Plus className="h-4 w-4" aria-hidden="true" />
        Adicionar aula
      </button>
    </div>
  )
}
