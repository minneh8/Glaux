// Chaves do localStorage separadas por conta: dois alunos no mesmo navegador não
// misturam o que fica salvo só no aparelho (ex.: avisos dispensados hoje).

let atual = 'anonimo'

/** Chamado pelo ContaProvider quando a conta muda. */
export function definirUsuarioLocal(id: number | null | undefined) {
  atual = id ? `u${id}` : 'anonimo'
}

export const chaveLocal = (base: string) => `${base}:${atual}`
