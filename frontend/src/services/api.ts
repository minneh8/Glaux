import type { EscopoEvento, StudyEvent } from '../types'
import { calcularDesempenho, type Desempenho, type Periodo } from '../utils/desempenho'
import { calcularPanorama, type Panorama } from '../utils/panorama'
import type { AulaRotina, AvisoProfessor, CandidataMateria, CategoriaAtividade, Materia, PedidoPerfil, Perfil } from '../data/mock'
import type { AlteracaoEvento, Backend, DadosEvento, EscopoSync, ProgressoSync } from './backend'
import { apiMock } from './apiMock'
import { apiReal } from './apiReal'
import { receberNovidades, zerarNovidades } from '../lib/novidades'
import type { OpcoesTarefa, PedidoQuestoes, PedidoResposta, PedidoRevisao, RespostaQuestao, ResumoDaMateria, SessaoExercicios, TemaRevisao } from './tipos'

// Camada de acesso a dados das telas. VITE_USE_MOCK=true usa os dados fictícios;
// senão, a API do Glaux (proxy /api → http://localhost:8000). Os tipos são os mesmos.

export type { AlteracaoEvento, DadosEvento, EscopoSync, ProgressoSync } from './backend'
export { ehCancelamento, textoDoErro, ErroApi } from './http'

export const USANDO_MOCK = import.meta.env.VITE_USE_MOCK === 'true'

const backend: Backend = USANDO_MOCK ? apiMock : apiReal

// Último resultado de cada leitura de matéria. Permite abrir a tela já com
// dados (sem skeleton) e é o que deixa a transição compartilhada entre o card
// da grade e o hero do detalhe acontecer no mesmo quadro.
let cacheLista: Materia[] | undefined
const cacheMateria = new Map<string, Materia>()

const guardar = (materias: Materia[]) => materias.forEach((m) => cacheMateria.set(m.id, m))

export function getEventos(periodo?: { inicio: Date; fim: Date }): Promise<StudyEvent[]> {
  return backend.getEventos(periodo)
}

// --- Eventos editáveis do calendário ---------------------------------------------
// Cada mudança devolve o token do "Desfazer" e avisa as telas abertas (o Início também mostra eventos).

export async function criarEvento(dados: DadosEvento) {
  const r = await backend.criarEvento(dados)
  avisarAlteracao()
  return r
}

export async function alterarEvento(id: string, mudanca: AlteracaoEvento) {
  const r = await backend.alterarEvento(id, mudanca)
  avisarAlteracao()
  return r
}

export async function excluirEvento(id: string, escopo: EscopoEvento) {
  const r = await backend.excluirEvento(id, escopo)
  avisarAlteracao()
  return r
}

export async function reprogramarEvento(id: string, inicio: Date, fim: Date) {
  const r = await backend.reprogramarEvento(id, inicio, fim)
  avisarAlteracao()
  return r
}

export async function restaurarEvento(id: string) {
  const r = await backend.restaurarEvento(id)
  avisarAlteracao()
  return r
}

export async function desfazerEvento(token: string) {
  await backend.desfazerEvento(token)
  avisarAlteracao()
}

export async function getMaterias(): Promise<Materia[]> {
  const lista = await backend.getMaterias()
  cacheLista = lista
  guardar(lista)
  receberNovidades(lista)
  return lista
}

export async function getMateria(id: string): Promise<Materia | undefined> {
  const m = await backend.getMateria(id)
  if (m) cacheMateria.set(id, m)
  return m
}

/** O aluno abriu a matéria: o badge some na hora (e no backend, sem bloquear a tela). */
export function marcarMateriaVista(id: string): void {
  zerarNovidades(id)
  const m = cacheMateria.get(id)
  if (m) m.novidades = 0
  backend.marcarMateriaVista(id).catch(() => {})
}

/** Leitura síncrona do cache (undefined se ainda não carregou). */
export const peekMaterias = () => cacheLista
export const peekMateria = (id: string) => cacheMateria.get(id)

export function getAvisosProfessor(): Promise<AvisoProfessor[]> {
  return backend.getAvisosProfessor()
}

export const getAvisosLidos = () => backend.getAvisosLidos()
export const marcarAvisosLidos = (ids: string[]) => backend.marcarAvisosLidos(ids)

export function getAvisosMateria(id: string): Promise<AvisoProfessor[]> {
  return backend.getAvisosMateria(id)
}

/** Desempenho já agregado (os cálculos ficam em utils/desempenho.ts). */
export async function getDesempenho(filtro: { materiaId?: string; periodo: Periodo }): Promise<Desempenho> {
  const dados = await backend.getDadosPanorama()
  // Alimenta o cache: o clique numa matéria do ranking abre o detalhe já preenchido.
  guardar(dados.materias)
  return calcularDesempenho(dados, filtro)
}

/** Visão panorâmica do semestre ("Todas as matérias"), já agregada (utils/panorama.ts). */
export async function getPanorama({ periodo }: { periodo: Periodo }): Promise<Panorama> {
  const dados = await backend.getDadosPanorama()
  guardar(dados.materias)
  return calcularPanorama(dados, periodo)
}

export function getPerfil(): Promise<Perfil> {
  return backend.getPerfil()
}

export function sincronizarCanvas(onProgresso: (p: ProgressoSync) => void, escopo: EscopoSync = 'tudo'): Promise<{ novos: number }> {
  return backend.sincronizarCanvas(onProgresso, escopo)
}

export function sincronizarMateria(id: string): Promise<{ novos: number }> {
  return backend.sincronizarMateria(id)
}

// --- Dados alterados pelo aluno -----------------------------------------------
// Quando uma ação muda o que várias telas mostram (ex.: corrigir a categoria de
// uma atividade), as telas abertas recarregam (hooks/useDadosAlterados).

const ouvintes = new Set<() => void>()

export function aoAlterarDados(fn: () => void): () => void {
  ouvintes.add(fn)
  return () => {
    ouvintes.delete(fn)
  }
}

function avisarAlteracao() {
  ouvintes.forEach((fn) => fn())
}

export async function corrigirCategoria(atividadeId: string, categoria: CategoriaAtividade): Promise<void> {
  await backend.corrigirCategoria(atividadeId, categoria)
  avisarAlteracao()
}

// --- Perfil do aluno e rotina de aulas ------------------------------------------

/** Salva curso, semestre, média ou matérias; as telas abertas recarregam. */
export async function salvarPerfil(pedido: PedidoPerfil): Promise<Perfil> {
  const p = await backend.salvarPerfil(pedido)
  // A lista de matérias pode ter mudado: o cache antigo não vale mais.
  if (pedido.materiasAcompanhadas) cacheLista = undefined
  avisarAlteracao()
  return p
}

export function getCandidatasMaterias(): Promise<CandidataMateria[]> {
  return backend.getCandidatasMaterias()
}

export function getRotina(): Promise<AulaRotina[]> {
  return backend.getRotina()
}

export async function salvarRotina(aulas: AulaRotina[]): Promise<AulaRotina[]> {
  const r = await backend.salvarRotina(aulas)
  avisarAlteracao()
  return r
}

// --- Resumos (Agente Tutor) --------------------------------------------------

export function listarResumos(): Promise<ResumoDaMateria[]> {
  return backend.listarResumos()
}

export async function gerarResumo(pedido: { materiaId: string; tema: string; temas?: string[] }, opcoes?: OpcoesTarefa): Promise<ResumoDaMateria> {
  const r = await backend.gerarResumo(pedido, opcoes)
  // A matéria em cache passa a ter o resumo novo (aba Resumos do detalhe).
  const m = cacheMateria.get(pedido.materiaId)
  if (m && !m.resumos.some((x) => x.id === r.id)) m.resumos = [r, ...m.resumos]
  return r
}

// --- Exercícios (Agente Gerador) ---------------------------------------------

export function gerarQuestoes(pedido: PedidoQuestoes, opcoes?: OpcoesTarefa): Promise<SessaoExercicios> {
  return backend.gerarQuestoes(pedido, opcoes)
}

export function getRevisao(materiaId: string): Promise<TemaRevisao[]> {
  return backend.getRevisao(materiaId)
}

export function gerarRevisao(pedido: PedidoRevisao, opcoes?: OpcoesTarefa): Promise<SessaoExercicios> {
  return backend.gerarRevisao(pedido, opcoes)
}

export function responderQuestao(questaoId: string, pedido: PedidoResposta, opcoes?: OpcoesTarefa): Promise<RespostaQuestao> {
  return backend.responderQuestao(questaoId, pedido, opcoes)
}
