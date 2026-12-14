import { useCallback, useEffect, useSyncExternalStore } from 'react'
import { getAvisosLidos, marcarAvisosLidos } from '../services/api'

// Avisos que o aluno já abriu/expandiu, salvos na conta dele (GET/POST /api/avisos/lidos).
// Um store só para o app inteiro: Início, grade de Matérias e aba Avisos ficam iguais.

let lidos = new Set<string>()
let carregou = false
const ouvintes = new Set<() => void>()

const avisar = () => ouvintes.forEach((fn) => fn())

function assinar(fn: () => void) {
  ouvintes.add(fn)
  return () => ouvintes.delete(fn)
}

function carregar() {
  if (carregou) return
  carregou = true
  getAvisosLidos()
    .then((ids) => {
      lidos = new Set([...ids, ...lidos])
      avisar()
    })
    .catch(() => {
      carregou = false // tenta de novo na próxima tela
    })
}

export function useAvisosLidos() {
  const atual = useSyncExternalStore(assinar, () => lidos)
  useEffect(carregar, [])

  const marcarLido = useCallback((id: string) => {
    if (lidos.has(id)) return
    lidos = new Set(lidos).add(id)
    avisar()
    marcarAvisosLidos([id]).catch(() => {
      // Fica marcado nesta visita; o servidor recebe na próxima vez que o aluno abrir.
    })
  }, [])

  return { lidos: atual, marcarLido }
}
