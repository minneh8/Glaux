// Depois do cadastro com o Canvas conectado: o Início sincroniza tudo e, ao terminar,
// abre o assistente direto no passo das matérias (curso e semestre vieram do cadastro).

const CHAVE = 'glaux-primeira-sync'

export function marcarPrimeiraSync() {
  try {
    sessionStorage.setItem(CHAVE, '1')
  } catch {
    // sem sessionStorage, o aluno sincroniza pelo botão
  }
}

export function primeiraSyncPendente(): boolean {
  try {
    return sessionStorage.getItem(CHAVE) === '1'
  } catch {
    return false
  }
}

/** true uma vez só (quem consome é o Início). */
export function consumirPrimeiraSync(): boolean {
  const pendente = primeiraSyncPendente()
  if (pendente) sessionStorage.removeItem(CHAVE)
  return pendente
}
