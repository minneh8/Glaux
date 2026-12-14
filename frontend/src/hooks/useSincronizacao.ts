import { useCallback, useEffect, useRef, useState } from 'react'
import { sincronizarCanvas, sincronizarMateria, type EscopoSync, type ProgressoSync } from '../services/api'
import { mostrarPilula } from '../lib/novidades'

export type EstadoGeral =
  | { fase: 'normal' }
  | { fase: 'sincronizando'; progresso: ProgressoSync | null; escopo: EscopoSync }
  | { fase: 'sucesso'; novos: number; escopo: EscopoSync }
  | { fase: 'erro'; mensagem: string }

export type EstadoLinha = { fase: 'sincronizando' } | { fase: 'sucesso' } | { fase: 'erro'; mensagem: string }

const TEMPO_SUCESSO_GERAL = 4000
const TEMPO_SUCESSO_LINHA = 3000

/**
 * Controla a sincronização geral do Canvas e a de cada matéria.
 * Enquanto a geral roda, as individuais ficam bloqueadas, e vice-versa.
 * `aoTerminar` recarrega os dados da tela depois de cada sincronização.
 */
export function useSincronizacao(aoTerminar: () => void) {
  const [geral, setGeral] = useState<EstadoGeral>({ fase: 'normal' })
  const [linhas, setLinhas] = useState<Record<string, EstadoLinha>>({})
  const timers = useRef<number[]>([])

  useEffect(() => () => timers.current.forEach((t) => window.clearTimeout(t)), [])
  const depois = (ms: number, fn: () => void) => timers.current.push(window.setTimeout(fn, ms))

  const geralRodando = geral.fase === 'sincronizando'
  const algumaLinhaRodando = Object.values(linhas).some((l) => l.fase === 'sincronizando')

  /** escopo "avisos": só os avisos dos professores; "tudo" (padrão): materiais, tarefas, notas e avisos. */
  const sincronizarTudo = useCallback(async (escopo: EscopoSync = 'tudo') => {
    setGeral({ fase: 'sincronizando', progresso: null, escopo })
    try {
      const { novos } = await sincronizarCanvas((progresso) => setGeral({ fase: 'sincronizando', progresso, escopo }), escopo)
      setGeral({ fase: 'sucesso', novos, escopo })
      if (novos > 0) mostrarPilula()
      depois(TEMPO_SUCESSO_GERAL, () => setGeral((g) => (g.fase === 'sucesso' ? { fase: 'normal' } : g)))
    } catch (e) {
      setGeral({ fase: 'erro', mensagem: e instanceof Error ? e.message : 'Erro desconhecido.' })
    } finally {
      aoTerminar()
    }
  }, [aoTerminar])

  const sincronizarUma = useCallback(
    async (id: string) => {
      setLinhas((l) => ({ ...l, [id]: { fase: 'sincronizando' } }))
      try {
        const { novos } = await sincronizarMateria(id)
        if (novos > 0) mostrarPilula()
        setLinhas((l) => ({ ...l, [id]: { fase: 'sucesso' } }))
        depois(TEMPO_SUCESSO_LINHA, () =>
          setLinhas((l) => {
            if (l[id]?.fase !== 'sucesso') return l
            const { [id]: _feito, ...resto } = l
            return resto
          }),
        )
      } catch (e) {
        const mensagem = e instanceof Error ? e.message : 'Erro desconhecido.'
        setLinhas((l) => ({ ...l, [id]: { fase: 'erro', mensagem } }))
      } finally {
        aoTerminar()
      }
    },
    [aoTerminar],
  )

  return { geral, linhas, geralRodando, algumaLinhaRodando, sincronizarTudo, sincronizarUma }
}
