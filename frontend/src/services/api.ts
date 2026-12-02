import type { StudyEvent } from '../types'
import { calcularDesempenho, type Desempenho, type Periodo } from '../utils/desempenho'
import { calcularPanorama, type Panorama } from '../utils/panorama'
import {
  AVALIACOES,
  AVISOS_PROFESSOR,
  HORAS_DIARIAS,
  HORAS_ESTUDO,
  PLANO_AVALIACOES,
  MATERIAS,
  PERFIL,
  PONTOS_SEMANAIS,
  SEMANAS,
  buildEventos,
  type AvisoProfessor,
  type Materia,
  type Perfil,
} from '../data/mock'

// Camada de acesso a dados. Por enquanto devolve o mock; depois é só trocar
// o corpo destas funções por chamadas ao backend.

const delay = (ms = 150) => new Promise((r) => setTimeout(r, ms))

/** ~10% das sincronizações falham, para testar o estado de erro. */
const sorteiaFalha = () => Math.random() < 0.1

/** Quantos materiais novos o Canvas "trouxe" para uma matéria (0 a 2). */
const sorteiaNovos = () => (Math.random() < 0.4 ? 1 + Math.floor(Math.random() * 2) : 0)

export async function getEventos(): Promise<StudyEvent[]> {
  await delay()
  return buildEventos()
}

// Último resultado de cada leitura de matéria. Permite abrir a tela já com
// dados (sem skeleton) e é o que deixa a transição compartilhada entre o card
// da grade e o hero do detalhe acontecer no mesmo quadro.
let cacheLista: Materia[] | undefined
const cacheMateria = new Map<string, Materia>()

export async function getMaterias(): Promise<Materia[]> {
  await delay()
  const lista = MATERIAS.map((m) => ({ ...m }))
  cacheLista = lista
  lista.forEach((m) => cacheMateria.set(m.id, m))
  return lista
}

export async function getMateria(id: string): Promise<Materia | undefined> {
  await delay()
  const m = MATERIAS.find((x) => x.id === id)
  const copia = m && { ...m }
  if (copia) cacheMateria.set(id, copia)
  return copia
}

/** Leitura síncrona do cache (undefined se ainda não carregou). */
export const peekMaterias = () => cacheLista
export const peekMateria = (id: string) => cacheMateria.get(id)

export async function getAvisosProfessor(): Promise<AvisoProfessor[]> {
  await delay()
  return AVISOS_PROFESSOR.map((a) => ({ ...a }))
}

/** Desempenho já agregado (os cálculos ficam em utils/desempenho.ts). */
export async function getDesempenho(filtro: { materiaId?: string; periodo: Periodo }): Promise<Desempenho> {
  await delay()
  const materias = MATERIAS.map((m) => ({ ...m }))
  // Alimenta o cache: o clique numa matéria do ranking abre o detalhe já preenchido.
  materias.forEach((m) => cacheMateria.set(m.id, m))
  return calcularDesempenho(
    { materias, semanas: SEMANAS, pontos: PONTOS_SEMANAIS, avaliacoes: AVALIACOES, horas: HORAS_ESTUDO },
    filtro,
  )
}

/** Visão panorâmica do semestre ("Todas as matérias"), já agregada (utils/panorama.ts). */
export async function getPanorama({ periodo }: { periodo: Periodo }): Promise<Panorama> {
  await delay()
  const materias = MATERIAS.map((m) => ({ ...m }))
  materias.forEach((m) => cacheMateria.set(m.id, m))
  return calcularPanorama(
    {
      materias,
      semanas: SEMANAS,
      pontos: PONTOS_SEMANAIS,
      avaliacoes: AVALIACOES,
      horas: HORAS_ESTUDO,
      plano: PLANO_AVALIACOES,
      horasDiarias: HORAS_DIARIAS,
    },
    periodo,
  )
}

export async function getPerfil(): Promise<Perfil> {
  await delay()
  return { ...PERFIL }
}

export interface ProgressoSync {
  materia: string
  indice: number
  total: number
}

export async function sincronizarCanvas(onProgresso: (p: ProgressoSync) => void): Promise<{ novos: number }> {
  // TODO: trocar pelo endpoint do backend (scripts/sincronizar.py)
  const total = MATERIAS.length
  const falharEm = sorteiaFalha() ? Math.floor(Math.random() * total) : -1
  let novos = 0

  for (let i = 0; i < total; i++) {
    const m = MATERIAS[i]
    onProgresso({ materia: m.nome, indice: i + 1, total })
    await delay(600)
    if (i === falharEm) throw new Error(`O Canvas não respondeu ao sincronizar ${m.nome}.`)
    const n = sorteiaNovos()
    m.novosMateriais += n
    m.ultimaSincronizacao = new Date().toISOString()
    novos += n
  }

  PERFIL.ultimaSincronizacao = new Date().toISOString()
  return { novos }
}

export async function sincronizarMateria(id: string): Promise<{ novos: number }> {
  // TODO: trocar pelo endpoint do backend (scripts/sincronizar.py)
  await delay(1500)
  const m = MATERIAS.find((x) => x.id === id)
  if (!m) throw new Error('Matéria não encontrada.')
  if (sorteiaFalha()) throw new Error(`Não foi possível sincronizar ${m.nome}. Tente de novo.`)
  const n = sorteiaNovos()
  m.novosMateriais += n
  m.ultimaSincronizacao = new Date().toISOString()
  return { novos: n }
}
