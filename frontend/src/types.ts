import type { CorMateria } from './data/mock'

export type EventType = 'aula' | 'estudo' | 'revisao' | 'prova' | 'entrega' | 'pessoal'

/** Tipos que o aluno cria e edita no calendário. */
export type TipoEditavel = 'estudo' | 'aula' | 'pessoal' | 'prova'

/** Até onde vai uma mudança num evento repetido. */
export type EscopoEvento = 'ocorrencia' | 'proximas' | 'todas'

export interface StudyEvent {
  id: string
  title: string
  /** Sigla da matéria, ex.: "BD" */
  subject: string
  subjectName: string
  /** '' quando o evento não é de uma matéria (ex.: evento pessoal). */
  materiaId: string
  cor: CorMateria | null
  type: EventType
  start: Date
  end: Date
  description: string
  /** Id da atividade no Canvas ("curso-assignment"), quando o evento vem de uma. */
  atividadeId?: string
  /** Link da atividade no Canvas. */
  canvasUrl?: string | null
  /** Sala da aula (horário cadastrado pelo aluno). */
  local?: string | null
  /** Entregas: o aluno já enviou. */
  entregue?: boolean
  /** De onde veio: Canvas, horário de aulas do aluno ou planejado pelo Glaux. */
  fonte?: 'canvas' | 'rotina' | 'glaux' | 'aluno' | 'tutor' | 'mock'
  /** Aulas da rotina, blocos de estudo e eventos do aluno: dá para mover, editar e excluir. */
  editavel?: boolean
  /** Ocorrência de uma série semanal (pergunta o escopo ao mudar). */
  recorrente?: boolean
  /** Chave da série ("r-3", "u-ab12"). */
  serie?: string
  /** Arrastado pelo aluno só no calendário: `start`/`end` são o novo horário (lib/reprogramacao.ts). */
  reprogramado?: boolean
  /** Horário original do card reprogramado. */
  inicioReal?: Date
  fimReal?: Date
  /** Prazo no Canvas do item reprogramado: é o que vale para avisos, semana e desempenho. */
  prazoReal?: Date
}

export type PageId =
  | 'inicio'
  | 'calendario'
  | 'materias'
  | 'resumos'
  | 'exercicios'
  | 'desempenho'
  | 'configuracoes'
  | 'ajuda'

export type ViewId = 'dia' | 'semana' | 'mes'
