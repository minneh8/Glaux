import { useEffect, useState } from 'react'
import { conta } from '../services/conta'

// Uma leitura por carregamento da página: a configuração só muda reiniciando a API.
let pedido: Promise<boolean> | null = null

function lerCadastroAberto(): Promise<boolean> {
  // Sem resposta da API, mantém o comportamento antigo (aberto); a API recusa com 403 se estiver fechado.
  pedido ??= conta.config().then((c) => c.cadastroAberto !== false, () => true)
  return pedido
}

/** null enquanto carrega; false quando o cadastro está fechado no .env (CADASTRO_ABERTO=false). */
export function useCadastroAberto(): boolean | null {
  const [aberto, setAberto] = useState<boolean | null>(null)
  useEffect(() => {
    let vivo = true
    lerCadastroAberto().then((v) => vivo && setAberto(v))
    return () => {
      vivo = false
    }
  }, [])
  return aberto
}
