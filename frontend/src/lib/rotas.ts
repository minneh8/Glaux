// Links para os fluxos de Exercícios e Resumos, já com matéria e tópico preenchidos.

const consulta = (params: Record<string, string | string[] | undefined>) => {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (Array.isArray(v)) v.filter(Boolean).forEach((x) => q.append(k, x))
    else if (v) q.set(k, v)
  }
  const s = q.toString()
  return s ? `?${s}` : ''
}

/** Tela Exercícios com a matéria (e o tópico) escolhidos. */
export const rotaExercicios = (materiaId?: string, topico?: string) => `/exercicios${consulta({ materia: materiaId, topico })}`

/** Tela Resumos filtrada pela matéria; `gerar` já abre o modal "Gerar resumo" com o tema
 *  (ou os temas, um `tema=` por tema, para cada um virar uma busca separada). */
export const rotaResumos = (materiaId?: string, opcoes: { gerar?: boolean; tema?: string; temas?: string[] } = {}) =>
  `/resumos${consulta({ materia: materiaId, gerar: opcoes.gerar ? '1' : undefined, tema: opcoes.temas?.length ? opcoes.temas : opcoes.tema })}`
