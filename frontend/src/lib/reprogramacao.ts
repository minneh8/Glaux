import type { StudyEvent } from '../types'

/** Do Canvas, ou revisão do Glaux: o aluno só muda o card de lugar no calendário; o prazo continua o mesmo. */
export const ehFixo = (e: StudyEvent) => e.fonte === 'canvas' || e.fonte === 'glaux'

/** Qualquer evento pode ser arrastado (só fica de fora o recém-criado, até o servidor devolver o id dele). */
export const podeArrastar = (e: StudyEvent) => !!e.editavel || ehFixo(e)

/**
 * O item do Canvas na data do Canvas: avisos usam sempre esta, nunca o horário reprogramado.
 * A revisão é sugestão do Glaux, não prazo: vale o horário que o aluno escolheu.
 */
export const naDataReal = (e: StudyEvent): StudyEvent =>
  e.fonte === 'canvas' && e.reprogramado && e.inicioReal && e.fimReal ? { ...e, start: e.inicioReal, end: e.fimReal } : e

/** O mesmo evento num novo horário, guardando o original (atualização otimista). */
export const reprogramadoPara = (e: StudyEvent, inicio: Date, fim: Date): StudyEvent => {
  const inicioReal = e.inicioReal ?? e.start
  const fimReal = e.fimReal ?? e.end
  const reprogramado = inicio.getTime() !== inicioReal.getTime() || fim.getTime() !== fimReal.getTime()
  return { ...e, start: inicio, end: fim, reprogramado, inicioReal, fimReal }
}
