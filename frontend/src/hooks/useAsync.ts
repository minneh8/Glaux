import { useEffect, useState, type DependencyList } from 'react'

/**
 * Carrega dados de uma função async (as chamadas de `services/api`).
 * `initial` (opcional) mostra dados já conhecidos enquanto a chamada atualiza.
 */
export function useAsync<T>(fn: () => Promise<T>, deps: DependencyList, initial?: T) {
  const [state, setState] = useState<{ data: T | undefined; loading: boolean }>({ data: initial, loading: true })

  useEffect(() => {
    let alive = true
    setState((s) => ({ data: s.data, loading: true }))
    fn().then((data) => alive && setState({ data, loading: false }))
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  return state
}
