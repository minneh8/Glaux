import { criarModalStore } from './useModalStore'

/** Passo do assistente de primeira vez: 1 curso e média, 2 matérias, 3 horários de aula. */
export type PassoAssistente = 1 | 2 | 3

/**
 * O assistente fica montado uma vez no Layout. Qualquer tela o abre num passo
 * (ex.: o Calendário abre direto nos horários de aula).
 */
export const assistenteStore = criarModalStore<{ passo: PassoAssistente; sozinho?: boolean }>()

export const abrirAssistente = (passo: PassoAssistente = 1) => assistenteStore.abrir({ passo })
