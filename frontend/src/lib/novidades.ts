import { useSyncExternalStore } from 'react'

/**
 * Novidades da última sincronização ainda não vistas, por matéria (badges).
 *
 * - `contagens` vem da API a cada leitura das matérias (campo `novidades`).
 * - `pilula`: a pílula "Ver resumo da sincronização" está na tela.
 * - `pendente`: a pílula sumiu sozinha sem clique; o sino a traz de volta.
 * - `voando`: o badge da sidebar espera a pílula "chegar" para aparecer.
 */
interface Estado {
  contagens: Record<string, number>
  pilula: boolean
  pendente: boolean
  voando: boolean
}

let estado: Estado = { contagens: {}, pilula: false, pendente: false, voando: false }
const ouvintes = new Set<() => void>()

function definir(parcial: Partial<Estado>) {
  estado = { ...estado, ...parcial }
  ouvintes.forEach((o) => o())
}

const assinar = (o: () => void) => {
  ouvintes.add(o)
  return () => {
    ouvintes.delete(o)
  }
}

export function useNovidades(): Estado {
  return useSyncExternalStore(assinar, () => estado, () => estado)
}

export const totalNovidades = (e: Estado) => Object.values(e.contagens).reduce((s, n) => s + n, 0)

/** Atualiza as contagens a partir de uma lista de matérias vinda da API. */
export function receberNovidades(materias: { id: string; novidades?: number }[], completa = true) {
  const contagens = completa ? {} : { ...estado.contagens }
  for (const m of materias) contagens[m.id] = m.novidades ?? 0
  const mudou = JSON.stringify(contagens) !== JSON.stringify(estado.contagens)
  if (mudou) definir({ contagens })
}

export function zerarNovidades(materiaId: string) {
  if (!estado.contagens[materiaId]) return
  definir({ contagens: { ...estado.contagens, [materiaId]: 0 } })
}

export const mostrarPilula = () => definir({ pilula: true, pendente: false })
/** A pílula sumiu sem clique: fica acessível pelo sino. */
export const adiarPilula = () => definir({ pilula: false, pendente: true })
export const comecarVoo = () => definir({ voando: true })
export const terminarVoo = () => definir({ pilula: false, pendente: false, voando: false })
