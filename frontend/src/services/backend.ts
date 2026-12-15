import type { EscopoEvento, StudyEvent, TipoEditavel } from '../types'
import type { AulaRotina, AvisoProfessor, CandidataMateria, CategoriaAtividade, Materia, PedidoPerfil, Perfil } from '../data/mock'
import type { DadosPanorama } from '../utils/panorama'
import type {
  OpcoesTarefa,
  PedidoQuestoes,
  PedidoResposta,
  PedidoRevisao,
  RespostaQuestao,
  ResumoDaMateria,
  SessaoExercicios,
  TemaRevisao,
} from './tipos'

/** Dados do formulário de evento (criar ou editar). */
export interface DadosEvento {
  titulo: string
  tipo: TipoEditavel
  materiaId: string | null
  inicio: Date
  fim: Date
  descricao: string | null
  /** Repetir toda semana até esta data (YYYY-MM-DD); null = não repete. */
  repetirAte: string | null
}

/** Mudança parcial num evento (mover, redimensionar ou editar). */
export type AlteracaoEvento = Partial<DadosEvento> & { escopo: EscopoEvento }

/** "tudo": materiais, tarefas, notas e avisos. "avisos": só os avisos dos professores. */
export type EscopoSync = 'tudo' | 'avisos'

export interface ProgressoSync {
  materia: string
  indice: number
  total: number
}

/**
 * O que as telas precisam. Duas implementações com os mesmos tipos:
 * apiMock (dados fictícios, sem backend) e apiReal (fetch na API do Glaux).
 */
export interface Backend {
  getEventos(periodo?: { inicio: Date; fim: Date }): Promise<StudyEvent[]>
  /** Eventos editáveis: cada mudança devolve o token do "Desfazer". */
  criarEvento(dados: DadosEvento): Promise<{ id: string; desfazer: string }>
  alterarEvento(id: string, mudanca: AlteracaoEvento): Promise<{ desfazer: string }>
  excluirEvento(id: string, escopo: EscopoEvento): Promise<{ desfazer: string }>
  desfazerEvento(token: string): Promise<void>
  /** Item do Canvas (ou revisão): muda o card de lugar só no calendário; o Canvas não muda. */
  reprogramarEvento(id: string, inicio: Date, fim: Date): Promise<{ desfazer: string }>
  /** Volta o card reprogramado para a data original. */
  restaurarEvento(id: string): Promise<{ desfazer: string }>
  getMaterias(): Promise<Materia[]>
  getMateria(id: string): Promise<Materia | undefined>
  /** O aluno abriu a matéria: o badge de novidades dela some. */
  marcarMateriaVista(id: string): Promise<void>
  getAvisosProfessor(): Promise<AvisoProfessor[]>
  /** Anúncios do professor de uma matéria (mesmo formato de getAvisosProfessor). */
  getAvisosMateria(id: string): Promise<AvisoProfessor[]>
  /** Ids dos avisos que o aluno já abriu (salvos por conta). */
  getAvisosLidos(): Promise<string[]>
  marcarAvisosLidos(ids: string[]): Promise<void>
  /** Dados brutos do desempenho e do panorama (as contas ficam em utils/). */
  getDadosPanorama(): Promise<DadosPanorama>
  getPerfil(): Promise<Perfil>
  salvarPerfil(pedido: PedidoPerfil): Promise<Perfil>
  /** Todas as matérias do Canvas, com a sugestão de acompanhar ou não (assistente, passo 2). */
  getCandidatasMaterias(): Promise<CandidataMateria[]>
  getRotina(): Promise<AulaRotina[]>
  /** Substitui todos os horários de aula. */
  salvarRotina(aulas: AulaRotina[]): Promise<AulaRotina[]>
  /** escopo "avisos": só os avisos dos professores (rápido, sem PDFs nem índice). */
  sincronizarCanvas(onProgresso: (p: ProgressoSync) => void, escopo?: EscopoSync): Promise<{ novos: number }>
  sincronizarMateria(id: string): Promise<{ novos: number }>
  /** Corrige à mão a classificação de uma atividade do Canvas ("curso-assignment"). */
  corrigirCategoria(atividadeId: string, categoria: CategoriaAtividade): Promise<void>

  listarResumos(): Promise<ResumoDaMateria[]>
  gerarResumo(pedido: { materiaId: string; tema: string; temas?: string[] }, opcoes?: OpcoesTarefa): Promise<ResumoDaMateria>

  gerarQuestoes(pedido: PedidoQuestoes, opcoes?: OpcoesTarefa): Promise<SessaoExercicios>
  /** Até 3 temas de pior média (abaixo de 8) da matéria, para o simulado de revisão. */
  getRevisao(materiaId: string): Promise<TemaRevisao[]>
  /** Simulado com os temas fracos (a quantidade é dividida entre eles). */
  gerarRevisao(pedido: PedidoRevisao, opcoes?: OpcoesTarefa): Promise<SessaoExercicios>
  responderQuestao(questaoId: string, pedido: PedidoResposta, opcoes?: OpcoesTarefa): Promise<RespostaQuestao>
}
