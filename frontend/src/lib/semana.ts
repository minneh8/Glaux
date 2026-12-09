import { differenceInCalendarDays, endOfWeek, startOfWeek } from 'date-fns'
import type { Materia, Prazo } from '../data/mock'
import { fmtPt, fmtTime } from './time'

/** Quantas entregas o card lista. */
export const MAX_ENTREGAS = 4

/** A semana do card "Sua semana" vai de segunda a domingo. */
const SEG_A_DOM = { weekStartsOn: 1 as const }

export interface LinhaSemana {
  prazo: Prazo
  materia: Materia
  /** Sempre false no card (atrasadas não aparecem); mantido para quem reutiliza a linha. */
  atrasada: boolean
  /** "hoje 23:59", "amanhã 18:00", "qui 18:00", "seg, 3 dez 10:00" */
  quando: string
}

export interface ResumoSemana {
  /** Tarefas com prazo nesta semana, de segunda a domingo, feitas ou não ("1 de 3 entregas feitas"). */
  total: number
  feitas: number
  /** Entregas pendentes de agora até domingo, da mais próxima à mais distante (até MAX_ENTREGAS). */
  entregas: LinhaSemana[]
  /** Quantas entregas pendentes ficaram de fora da lista. */
  restantes: number
  /** Avaliações de agora até domingo. */
  avaliacoes: LinhaSemana[]
}

const ehAvaliacao = (p: Prazo) => p.categoria === 'avaliacao' || (!p.categoria && p.tipo === 'prova')

export function quando(data: Date, agora: Date): string {
  const dias = differenceInCalendarDays(data, agora)
  const hora = fmtTime(data)
  if (dias === 0) return `hoje ${hora}`
  if (dias === 1) return `amanhã ${hora}`
  if (dias === -1) return `ontem ${hora}`
  if (dias > 1 && dias < 7) return `${fmtPt(data, 'EEE').replace('.', '')} ${hora}`
  return `${fmtPt(data, 'EEE, d MMM').replace(/\./g, '')} ${hora}`
}

/** Visão da semana do aluno: progresso das entregas, próximas (até domingo) e avaliações. */
export function resumoSemana(materias: Materia[], agora: Date): ResumoSemana {
  const inicio = startOfWeek(agora, SEG_A_DOM)
  const fim = endOfWeek(agora, SEG_A_DOM)
  const nestaSemana = (d: Date) => d >= inicio && d <= fim

  const tarefas: LinhaSemana[] = []
  const avaliacoes: LinhaSemana[] = []
  for (const m of materias) {
    for (const p of m.prazos) {
      const data = new Date(p.data)
      if (!nestaSemana(data)) continue
      const linha = { prazo: p, materia: m, atrasada: false, quando: quando(data, agora) }
      if (ehAvaliacao(p)) {
        if (data >= agora) avaliacoes.push(linha)
      } else {
        tarefas.push(linha)
      }
    }
  }
  const porData = (a: LinhaSemana, b: LinhaSemana) => new Date(a.prazo.data).getTime() - new Date(b.prazo.data).getTime()
  // Só o que ainda dá para entregar: pendentes com prazo de agora até domingo (nada atrasado).
  const pendentes = tarefas.filter((l) => !l.prazo.entregue && new Date(l.prazo.data) >= agora).sort(porData)
  return {
    total: tarefas.length,
    feitas: tarefas.filter((l) => l.prazo.entregue).length,
    entregas: pendentes.slice(0, MAX_ENTREGAS),
    restantes: Math.max(0, pendentes.length - MAX_ENTREGAS),
    avaliacoes: avaliacoes.sort(porData),
  }
}
