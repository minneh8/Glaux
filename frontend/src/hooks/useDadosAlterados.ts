import { useEffect, useRef } from 'react'
import { aoAlterarDados } from '../services/api'

/** Chama `recarregar` quando o aluno muda algo que esta tela mostra (ex.: categoria de uma atividade). */
export function useDadosAlterados(recarregar: () => void) {
  const ref = useRef(recarregar)
  ref.current = recarregar
  useEffect(() => aoAlterarDados(() => ref.current()), [])
}
