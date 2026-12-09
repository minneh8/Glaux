import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { conta as servico, type Conta } from '../services/conta'
import { EVENTO_SESSAO_EXPIRADA, textoDoErro } from '../services/http'
import { definirUsuarioLocal } from '../lib/usuarioLocal'

interface EstadoConta {
  /** null = não entrou (ou a sessão acabou). */
  conta: Conta | null
  carregando: boolean
  /** Falha ao falar com o servidor (diferente de "não entrou"). */
  erro: string | null
  definirConta: (c: Conta | null) => void
  recarregar: () => Promise<void>
  sair: () => Promise<void>
}

const ContaContext = createContext<EstadoConta | null>(null)

/**
 * Vai para /entrar recarregando a página: some tudo o que estava em memória
 * (caches de matérias, novidades, assistente), então outro aluno que entrar
 * neste navegador começa do zero.
 */
export function irParaEntrar(expirou = false) {
  try {
    sessionStorage.clear()
  } catch {
    // segue
  }
  window.location.replace(expirou ? '/entrar?expirou=1' : '/entrar')
}

export function ContaProvider({ children }: { children: ReactNode }) {
  const [conta, setConta] = useState<Conta | null>(null)
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState<string | null>(null)
  definirUsuarioLocal(conta?.id)

  const recarregar = useCallback(async () => {
    try {
      setErro(null)
      setConta(await servico.eu())
    } catch (e) {
      setErro(textoDoErro(e).titulo)
    } finally {
      setCarregando(false)
    }
  }, [])

  useEffect(() => {
    void recarregar()
  }, [recarregar])

  // Qualquer 401 no meio do uso (sessão expirou, senha trocada em outro aparelho).
  useEffect(() => {
    const aoExpirar = () => {
      if (!['/entrar', '/cadastro'].includes(window.location.pathname)) irParaEntrar(true)
    }
    window.addEventListener(EVENTO_SESSAO_EXPIRADA, aoExpirar)
    return () => window.removeEventListener(EVENTO_SESSAO_EXPIRADA, aoExpirar)
  }, [])

  const sair = useCallback(async () => {
    try {
      await servico.sair()
    } finally {
      irParaEntrar()
    }
  }, [])

  return (
    <ContaContext.Provider value={{ conta, carregando, erro, definirConta: setConta, recarregar, sair }}>{children}</ContaContext.Provider>
  )
}

export function useConta(): EstadoConta {
  const ctx = useContext(ContaContext)
  if (!ctx) throw new Error('useConta precisa estar dentro de ContaProvider')
  return ctx
}
