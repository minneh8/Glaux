import { PESOS, type Avaliacao, type HorasDia, type ItemPlano, type Materia, type MediaPublicada } from '../data/mock'
import { diasAte } from '../lib/materias'
import { fmtPt } from '../lib/time'
import {
  calcularDesempenho,
  fmtNota,
  MEDIA_APROVACAO_PADRAO,
  mediaDe,
  type DadosDesempenho,
  type Desempenho,
  type Dificuldade,
  type Periodo,
  type PontoEvolucao,
  type Variacao,
} from './desempenho'

// Cálculos do dashboard "Todas as matérias" (visão panorâmica do semestre).

const DIAS_POR_PERIODO: Record<Periodo, number> = { '4s': 28, '3m': 84, semestre: 112 }
/** Janela das próximas avaliações, em dias. */
export const JANELA_AVALIACOES = 14
/** Abaixo disso (% de acertos nos tópicos), o preparo é considerado baixo. */
export const PREPARO_BAIXO = 60
/** Corte do Glaux no Mapa das matérias (60% de acertos = 6 na escala 0–10). Não muda com a média de aprovação. */
export const CORTE_GLAUX = PREPARO_BAIXO / 10

const media = (xs: number[]) => (xs.length ? xs.reduce((s, x) => s + x, 0) / xs.length : null)
const arred1 = (n: number) => Math.round(n * 10) / 10

// ---------------------------------------------------------------------------
// Quanto falta para passar
// ---------------------------------------------------------------------------

/**
 * - garantido / tranquilo / atencao / dificil: há nota e ainda falta avaliação.
 * - impossivel: precisaria de mais de 10 no que falta.
 * - publicada: o professor já lançou a média final (sem cálculo).
 * - sem-notas: nenhuma nota lançada ainda.
 * - so-media: tem nota, mas não falta nada com peso (mostra só a média atual).
 */
export type FaixaNecessaria = 'garantido' | 'tranquilo' | 'atencao' | 'dificil' | 'impossivel' | 'publicada' | 'sem-notas' | 'so-media'

export interface NotaNecessaria {
  /** Média atual (0–10): a publicada pelo professor ou a ponderada pelas notas lançadas. */
  mediaAtual: number | null
  /** Nota média necessária nas avaliações que faltam para fechar com a média de aprovação (null quando não se aplica). */
  necessaria: number | null
  faixa: FaixaNecessaria
  /** Peso que ainda falta (0–1). */
  pesoRestante: number
  /** Maior média final possível tirando 10 em tudo o que falta (0–10). */
  maximoPossivel: number | null
  /** Média final publicada pelo professor (faixa "publicada"). */
  publicada?: MediaPublicada
}

/** Peso real do Canvas; sem ele (mock), P1 e P2 têm o peso cheio e as listas dividem o delas. */
function pesoDoItem(item: ItemPlano, plano: ItemPlano[]) {
  if (item.peso !== undefined) return item.peso
  if (item.grupo !== 'listas') return PESOS[item.grupo]
  const listas = plano.filter((p) => p.materiaId === item.materiaId && p.grupo === 'listas').length
  return PESOS.listas / Math.max(1, listas)
}

/**
 * Média atual e nota necessária para fechar o semestre com a média de aprovação (meta, do perfil).
 * Média final = Σ(nota × peso), com notas em 0–10 e pesos somando 1. Já feito: Σ das
 * notas lançadas. Falta: meta − feito, dividido pelo peso que ainda não tem nota.
 */
export function notaNecessaria(
  materia: Materia,
  plano: ItemPlano[],
  avaliacoes: Avaliacao[],
  meta = MEDIA_APROVACAO_PADRAO,
  medias: MediaPublicada[] = [],
): NotaNecessaria {
  const itens = plano.filter((p) => p.materiaId === materia.id)
  let feito = 0
  let pesoFeito = 0
  let pesoRestante = 0
  for (const item of itens) {
    const peso = pesoDoItem(item, plano)
    const nota = avaliacoes.find((a) => a.id === item.id)?.nota
    if (nota === undefined) pesoRestante += peso
    else {
      feito += nota * peso
      pesoFeito += peso
    }
  }
  const publicada = medias.find((m) => m.materiaId === materia.id)
  if (publicada) {
    return { mediaAtual: arred1(publicada.nota), necessaria: null, faixa: 'publicada', pesoRestante, maximoPossivel: null, publicada }
  }
  if (pesoFeito === 0) return { mediaAtual: null, necessaria: null, faixa: 'sem-notas', pesoRestante, maximoPossivel: null }

  const mediaAtual = arred1(feito / pesoFeito)
  const maximoPossivel = arred1(feito + 10 * pesoRestante)
  const falta = meta - feito
  if (falta <= 0) return { mediaAtual, necessaria: null, faixa: 'garantido', pesoRestante, maximoPossivel }
  if (pesoRestante <= 1e-6) return { mediaAtual, necessaria: null, faixa: 'so-media', pesoRestante: 0, maximoPossivel }
  const necessaria = arred1(falta / pesoRestante)
  if (necessaria > 10) return { mediaAtual, necessaria, faixa: 'impossivel', pesoRestante, maximoPossivel }
  const faixa: FaixaNecessaria = necessaria <= 5 ? 'tranquilo' : necessaria <= 8 ? 'atencao' : 'dificil'
  return { mediaAtual, necessaria, faixa, pesoRestante, maximoPossivel }
}

// ---------------------------------------------------------------------------
// Mapa das matérias
// ---------------------------------------------------------------------------

export type Quadrante = 'dominando' | 'treinar-dificeis' | 'praticar-glaux' | 'prioridade'

export const QUADRANTE_INFO: Record<Quadrante, string> = {
  dominando: 'Dominando',
  'treinar-dificeis': 'Treine com questões mais difíceis',
  'praticar-glaux': 'Pratique mais no Glaux',
  prioridade: 'Prioridade',
}

/** x = acertos no Glaux (0–10, corte em 6 = 60%), y = nota do professor (0–10, corte na média de aprovação). */
export function quadrante(x: number, y: number, meta = MEDIA_APROVACAO_PADRAO): Quadrante {
  if (x >= CORTE_GLAUX) return y >= meta ? 'dominando' : 'treinar-dificeis'
  return y >= meta ? 'praticar-glaux' : 'prioridade'
}

// ---------------------------------------------------------------------------
// Tempo de estudo
// ---------------------------------------------------------------------------

export interface FatiaTempo {
  materiaId: string
  horas: number
  /** 0–100 */
  pct: number
}

/** % das horas do período por matéria, da maior para a menor. */
export function distribuicaoTempo(horas: HorasDia[], diasPeriodo: string[]): FatiaTempo[] {
  const set = new Set(diasPeriodo)
  const porMateria = new Map<string, number>()
  for (const h of horas) if (set.has(h.dia)) porMateria.set(h.materiaId, (porMateria.get(h.materiaId) ?? 0) + h.horas)
  const total = [...porMateria.values()].reduce((s, x) => s + x, 0)
  return [...porMateria.entries()]
    .map(([materiaId, h]) => ({ materiaId, horas: Math.round(h * 10) / 10, pct: total ? Math.round((h / total) * 100) : 0 }))
    .sort((a, b) => b.horas - a.horas)
}

/** Horas totais por dia ("yyyy-MM-dd" → horas). */
export function horasPorDia(horas: HorasDia[]): Map<string, number> {
  const m = new Map<string, number>()
  for (const h of horas) m.set(h.dia, (m.get(h.dia) ?? 0) + h.horas)
  return m
}

/** Questões respondidas num dia e matéria (dado real, das respostas salvas no Glaux). */
export interface AtividadeDia {
  dia: string
  materiaId: string
  questoes: number
}

/** Dias seguidos com questões respondidas, terminando hoje (ou ontem, se hoje ainda não teve). */
export function sequenciaAtividade(atividade: AtividadeDia[], agora: Date): number {
  const dias = new Set(atividade.filter((a) => a.questoes > 0).map((a) => a.dia))
  const d = new Date(agora)
  d.setHours(12, 0, 0, 0)
  if (!dias.has(diaIso(d))) d.setDate(d.getDate() - 1) // hoje ainda pode ter estudo
  let seq = 0
  while (dias.has(diaIso(d))) {
    seq++
    d.setDate(d.getDate() - 1)
  }
  return seq
}

const NOMES_DIA = ['domingo', 'segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado']
const NOMES_DIA_PLURAL = ['domingos', 'segundas', 'terças', 'quartas', 'quintas', 'sextas', 'sábados']

/** Dias da semana ordenados pela média de horas (0 = domingo). */
export function diasMaisProdutivos(porDia: Map<string, number>, dias: string[]) {
  const soma = Array(7).fill(0)
  const n = Array(7).fill(0)
  for (const d of dias) {
    const [a, m, dd] = d.split('-').map(Number)
    const dow = new Date(a, m - 1, dd).getDay()
    soma[dow] += porDia.get(d) ?? 0
    n[dow]++
  }
  return soma
    .map((s, dow) => ({ dow, media: n[dow] ? s / n[dow] : 0, nome: NOMES_DIA[dow], plural: NOMES_DIA_PLURAL[dow] }))
    .sort((a, b) => b.media - a.media)
}

// ---------------------------------------------------------------------------
// Resultado
// ---------------------------------------------------------------------------

export interface LinhaFalta {
  materia: Materia
  nota: NotaNecessaria
  proxima: { nome: string; data: string } | null
}

export interface PontoMapa {
  materia: Materia
  /** acertos no Glaux (0–10) */
  x: number
  /** média atual com o professor (0–10) */
  y: number
  glauxPct: number
  horas: number
  quadrante: Quadrante
}

export interface LinhaTempo extends FatiaTempo {
  materia: Materia
  dificuldade: Dificuldade
}

export interface MiniEvolucao {
  materia: Materia
  serie: PontoEvolucao[]
  tendencia: number | null
  glauxAtual: number | null
  professorAtual: number | null
}

export interface ProximaAvaliacao {
  id: string
  nome: string
  data: string
  dias: number
  materia: Materia
  /** Média de acertos no Glaux nos tópicos cobrados (0–100), null se não houver tópicos. */
  preparo: number | null
}

export interface DiaHeatmap {
  dia: string
  horas: number
  /** 0–4 */
  nivel: number
  futuro: boolean
}

export interface Panorama {
  /** Média de aprovação usada nos cálculos (do perfil). */
  mediaAprovacao: number
  situacao: {
    frase: string
    mediaGeral: number | null
    /** true quando alguma média entra só como estimativa (o professor ainda não publicou a final). */
    mediaGeralEstimada: boolean
    variacaoMedia: Variacao | null
    emRisco: number
    avaliacoesProximas: number
    /** Dias seguidos com questões respondidas (real). */
    sequencia: number
    /** Questões respondidas no período escolhido (real). */
    questoes: number
  }
  quantoFalta: LinhaFalta[]
  mapa: PontoMapa[]
  tempo: { linhas: LinhaTempo[]; insight: string | null }
  evolucao: MiniEvolucao[]
  evolucaoGeral: Pick<Desempenho, 'serieEvolucao' | 'subtitulo'>
  proximas: ProximaAvaliacao[]
  constancia: { semanas: DiaHeatmap[][]; diasFortes: string; diaMaisProdutivo: string; totalHoras: number }
}

export interface DadosPanorama extends DadosDesempenho {
  plano: ItemPlano[]
  horasDiarias: HorasDia[]
  /** Questões respondidas por dia (real). Sem ela, a sequência e a contagem ficam em zero. */
  atividadeDiaria?: AtividadeDia[]
  /** Médias finais publicadas pelo professor (notas consolidadas do Canvas). */
  mediasPublicadas?: MediaPublicada[]
  /** De onde vêm os pesos de cada matéria: grupos do Canvas ou pesos iguais. */
  pesosFonte?: Record<string, 'canvas' | 'igual'>
}

function diaIso(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function calcularPanorama(dados: DadosPanorama, periodo: Periodo, agora: Date = new Date()): Panorama {
  const { materias, plano, avaliacoes } = dados
  const medias = dados.mediasPublicadas ?? []
  const meta = mediaDe(dados)
  const porId = new Map(materias.map((m) => [m.id, m]))

  // Desempenho de cada matéria no período (Glaux, tendência, série semanal).
  const porMateria = new Map(materias.map((m) => [m.id, calcularDesempenho(dados, { materiaId: m.id, periodo }, agora)]))
  const geral = calcularDesempenho(dados, { periodo }, agora)

  // --- Quanto falta ----------------------------------------------------------
  const quantoFalta: LinhaFalta[] = materias
    .map((m) => {
      const prox = plano
        .filter((p): p is ItemPlano & { data: string } => p.materiaId === m.id && p.data !== null && new Date(p.data) > agora)
        .sort((a, b) => a.data.localeCompare(b.data))[0]
      return {
        materia: m,
        nota: notaNecessaria(m, plano, avaliacoes, meta, medias),
        proxima: prox ? { nome: prox.nome, data: prox.data } : null,
      }
    })
    // Maior necessidade primeiro; "sem notas" e "já garantido" por último.
    .sort((a, b) => (b.nota.necessaria ?? -1) - (a.nota.necessaria ?? -1))

  // Média geral: média das médias atuais. Variação: contra as notas lançadas até o início do período.
  const inicioPeriodo = new Date(agora.getTime() - DIAS_POR_PERIODO[periodo] * 86_400_000)
  const mediaGeralDe = (avs: Avaliacao[], meds: MediaPublicada[]) =>
    media(materias.map((m) => notaNecessaria(m, plano, avs, meta, meds).mediaAtual).filter((x): x is number => x !== null))
  const mediaGeral = mediaGeralDe(avaliacoes, medias)
  const mediaGeralEstimada = materias.some((m) => {
    const n = notaNecessaria(m, plano, avaliacoes, meta, medias)
    return n.mediaAtual !== null && !n.publicada
  })
  const mediaAntes = mediaGeralDe(
    avaliacoes.filter((a) => new Date(a.data) < inicioPeriodo),
    medias.filter((m) => new Date(m.data) < inicioPeriodo),
  )
  const variacaoMedia: Variacao | null =
    mediaGeral === null || mediaAntes === null ? null : { valor: arred1(mediaGeral - mediaAntes), texto: fmtNota(Math.abs(arred1(mediaGeral - mediaAntes))) }

  const acima = quantoFalta.filter((l) => (l.nota.mediaAtual ?? 0) >= meta).length
  const emRisco = quantoFalta.filter(
    (l) => l.nota.faixa === 'dificil' || l.nota.faixa === 'impossivel' || (l.nota.mediaAtual !== null && l.nota.mediaAtual < meta),
  ).length

  // --- Horas ------------------------------------------------------------------
  const hoje = diaIso(agora)
  const atividade = dados.atividadeDiaria ?? []
  const todosDias = [...new Set(dados.horasDiarias.map((h) => h.dia))].filter((d) => d <= hoje).sort()
  const diasPeriodo = todosDias.slice(-DIAS_POR_PERIODO[periodo])
  const fatias = distribuicaoTempo(dados.horasDiarias, diasPeriodo)
  const horasDe = (id: string) => fatias.find((f) => f.materiaId === id)?.horas ?? 0

  // --- Mapa -------------------------------------------------------------------
  const mapa: PontoMapa[] = quantoFalta
    .filter((l) => l.nota.mediaAtual !== null && porMateria.get(l.materia.id)?.resumo.acertosGlaux.valor != null)
    .map((l) => {
      const glauxPct = porMateria.get(l.materia.id)!.resumo.acertosGlaux.valor!
      const x = arred1(glauxPct / 10)
      const y = l.nota.mediaAtual!
      return { materia: l.materia, x, y, glauxPct, horas: horasDe(l.materia.id), quadrante: quadrante(x, y, meta) }
    })

  // --- Tempo ------------------------------------------------------------------
  const dificuldadeDe = (id: string): Dificuldade => {
    const r = porMateria.get(id)?.rankingMaterias[0]
    return r ? r.dificuldade : 'atencao'
  }
  const linhasTempo: LinhaTempo[] = fatias
    .filter((f) => porId.has(f.materiaId))
    .map((f) => ({ ...f, materia: porId.get(f.materiaId)!, dificuldade: dificuldadeDe(f.materiaId) }))
  const maior = linhasTempo[0]
  const negligenciada = [...linhasTempo].reverse().find((l) => l.dificuldade === 'dificil' && l.pct < 15)
  const insightTempo =
    maior && negligenciada && maior.dificuldade === 'tranquila' && maior.materia.id !== negligenciada.materia.id
      ? `Você dedica ${maior.pct}% do tempo a ${maior.materia.nome}, que já está tranquila, e ${negligenciada.pct}% a ${negligenciada.materia.nome}, que está em risco.`
      : null

  // --- Evolução por matéria ----------------------------------------------------
  const evolucao: MiniEvolucao[] = materias.map((m) => {
    const d = porMateria.get(m.id)!
    const r = d.rankingMaterias[0]
    return { materia: m, serie: d.serieEvolucao, tendencia: r?.tendencia ?? null, glauxAtual: r?.glaux ?? null, professorAtual: r?.professor ?? null }
  })

  // --- Próximas avaliações -----------------------------------------------------
  const naJanela = (iso: string) => {
    const t = new Date(iso).getTime()
    return t > agora.getTime() && t <= agora.getTime() + JANELA_AVALIACOES * 86_400_000
  }
  const doPlano: ProximaAvaliacao[] = plano
    .filter((p): p is ItemPlano & { data: string } => p.data !== null && naJanela(p.data))
    .flatMap((p) => {
      const m = porId.get(p.materiaId)
      if (!m) return []
      const acertos = p.topicos.map((t) => m.topicos.find((x) => x.nome === t)?.acertos).filter((x): x is number => x !== undefined)
      const preparo = media(acertos)
      return [{ id: p.id, nome: p.nome, data: p.data, dias: diasAte(p.data, agora), materia: m, preparo: preparo === null ? null : Math.round(preparo) }]
    })
  // Provas que o aluno marcou no calendário (não têm peso no Canvas, então não estão no plano).
  // Preparo: os 3 tópicos mais fracos da matéria, como o backend faz com as provas do Canvas.
  const doAluno: ProximaAvaliacao[] = materias.flatMap((m) =>
    m.prazos
      .filter((p) => p.fonte === 'aluno' && naJanela(p.data))
      .map((p) => {
        const preparo = media([...m.topicos].sort((a, b) => a.acertos - b.acertos).slice(0, 3).map((t) => t.acertos))
        return { id: p.id, nome: p.titulo, data: p.data, dias: diasAte(p.data, agora), materia: m, preparo: preparo === null ? null : Math.round(preparo) }
      }),
  )
  const proximas = [...doPlano, ...doAluno].sort((a, b) => a.data.localeCompare(b.data))

  // --- Constância (12 semanas, colunas = semanas de domingo a sábado) -----------
  const porDia = horasPorDia(dados.horasDiarias)
  const ultimos84 = todosDias.slice(-84)
  const maxHoras = Math.max(0.1, ...ultimos84.map((d) => porDia.get(d) ?? 0))
  const inicio = new Date(agora)
  inicio.setHours(0, 0, 0, 0)
  inicio.setDate(inicio.getDate() - inicio.getDay() - 11 * 7) // domingo de 11 semanas atrás
  const semanas: DiaHeatmap[][] = Array.from({ length: 12 }, (_, s) =>
    Array.from({ length: 7 }, (_, d) => {
      const data = new Date(inicio)
      data.setDate(inicio.getDate() + s * 7 + d)
      const dia = diaIso(data)
      const horas = Math.round((porDia.get(dia) ?? 0) * 10) / 10
      const futuro = dia > hoje
      const nivel = futuro || horas === 0 ? 0 : Math.min(4, Math.max(1, Math.ceil((horas / maxHoras) * 4)))
      return { dia, horas, nivel, futuro }
    }),
  )
  const ranking = diasMaisProdutivos(porDia, ultimos84)

  return {
    mediaAprovacao: meta,
    situacao: {
      frase: `Você está acima da média em ${acima} de ${materias.length} ${materias.length === 1 ? 'matéria' : 'matérias'}`,
      mediaGeral: mediaGeral === null ? null : arred1(mediaGeral),
      mediaGeralEstimada,
      variacaoMedia,
      emRisco,
      avaliacoesProximas: proximas.length,
      sequencia: sequenciaAtividade(atividade, agora),
      questoes: atividade.filter((a) => a.dia >= diaIso(inicioPeriodo) && a.dia <= hoje).reduce((s, a) => s + a.questoes, 0),
    },
    quantoFalta,
    mapa,
    tempo: { linhas: linhasTempo, insight: insightTempo },
    evolucao,
    evolucaoGeral: { serieEvolucao: geral.serieEvolucao, subtitulo: geral.subtitulo },
    proximas,
    constancia: {
      semanas,
      diasFortes: `Você estuda mais às ${ranking[0].plural} e ${ranking[1].plural}`,
      diaMaisProdutivo: `Dia mais produtivo: ${ranking[0].nome}`,
      totalHoras: Math.round(ultimos84.reduce((s, d) => s + (porDia.get(d) ?? 0), 0)),
    },
  }
}

/** "P2 · 10/12" */
export const fmtProxima = (p: { nome: string; data: string }) => `${p.nome} · ${fmtPt(new Date(p.data), 'dd/MM')}`
