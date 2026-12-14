// Conta do Glaux: cadastro, login, token do Canvas, senha e exclusão (api/auth.py).
// No modo mock (VITE_USE_MOCK=true) tudo fica no localStorage, sem servidor.

import { del, ErroApi, get, post, put } from './http'

export interface Conta {
  id: number
  nome: string
  email: string
  curso: string | null
  semestre: number | null
  canvasConectado: boolean
  canvasNome: string | null
  /** Há dados de antes do login sem dono conhecido nesta máquina (Configurações → Conta). */
  podeImportarDados: boolean
}

export interface PedidoCadastro {
  nome: string
  email: string
  senha: string
  curso?: string
  semestre?: number
}

/** O que a API conta antes do login (GET /auth/config). */
export interface ConfigPublica {
  /** false: o cadastro está fechado (CADASTRO_ABERTO=false no .env); só entram contas já criadas. */
  cadastroAberto: boolean
}

export interface RespostaToken extends Conta {
  /** Os dados de antes do login eram deste mesmo usuário Canvas e vieram para a conta. */
  dadosMigrados: boolean
}

interface ServicoConta {
  config(): Promise<ConfigPublica>
  eu(): Promise<Conta | null>
  entrar(email: string, senha: string): Promise<Conta>
  cadastrar(pedido: PedidoCadastro): Promise<Conta>
  sair(): Promise<void>
  sairDeTodos(): Promise<void>
  conectarCanvas(token: string): Promise<RespostaToken>
  desconectarCanvas(): Promise<Conta & { lembrete: string }>
  importarDados(): Promise<Conta>
  trocarSenha(atual: string, nova: string): Promise<void>
  excluirConta(email: string): Promise<{ lembrete: string }>
}

const real: ServicoConta = {
  config: () => get<ConfigPublica>('/auth/config'),
  async eu() {
    try {
      return await get<Conta>('/auth/eu')
    } catch (e) {
      if (e instanceof ErroApi && e.status === 401) return null
      throw e
    }
  },
  entrar: (email, senha) => post<Conta>('/auth/entrar', { email, senha }),
  cadastrar: (pedido) => post<Conta>('/auth/cadastro', pedido),
  sair: () => post<void>('/auth/sair'),
  sairDeTodos: () => post<void>('/auth/sair-de-todos'),
  conectarCanvas: (token) => put<RespostaToken>('/auth/canvas-token', { token }),
  desconectarCanvas: () => del<Conta & { lembrete: string }>('/auth/canvas-token'),
  importarDados: () => post<Conta>('/auth/importar-dados'),
  trocarSenha: (atual, nova) => put<void>('/auth/senha', { atual, nova }),
  excluirConta: (email) => del<{ lembrete: string }>('/auth/conta', { email }),
}

// --- mock ------------------------------------------------------------------------
const CHAVE_MOCK = 'glaux-mock-conta'
const LEMBRETE = 'Revogue também o token no Canvas: clique na sua foto (Conta) → Configurações → Integrações aprovadas → Glaux → excluir.'

type ContaMock = Conta & { senha: string; logado: boolean }

function lerMock(): ContaMock | null {
  try {
    return JSON.parse(localStorage.getItem(CHAVE_MOCK) ?? 'null') as ContaMock | null
  } catch {
    return null
  }
}

function gravarMock(c: ContaMock | null) {
  if (c) localStorage.setItem(CHAVE_MOCK, JSON.stringify(c))
  else localStorage.removeItem(CHAVE_MOCK)
}

const publica = ({ senha: _s, logado: _l, ...conta }: ContaMock): Conta => conta
const espera = () => new Promise((r) => setTimeout(r, 300))

function logada(): ContaMock {
  const c = lerMock()
  if (!c?.logado) throw new ErroApi('Faça login para continuar.', undefined, 401)
  return c
}

const mock: ServicoConta = {
  async config() {
    return { cadastroAberto: true }
  },
  async eu() {
    const c = lerMock()
    return c?.logado ? publica(c) : null
  },
  async entrar(email, senha) {
    await espera()
    const c = lerMock()
    if (!c || c.email !== email.trim().toLowerCase() || c.senha !== senha) throw new ErroApi('E-mail ou senha incorretos', undefined, 401)
    gravarMock({ ...c, logado: true })
    return publica(c)
  },
  async cadastrar(p) {
    await espera()
    const c: ContaMock = {
      id: 1,
      nome: p.nome.trim(),
      email: p.email.trim().toLowerCase(),
      curso: p.curso ?? null,
      semestre: p.semestre ?? null,
      canvasConectado: false,
      canvasNome: null,
      podeImportarDados: false,
      senha: p.senha,
      logado: true,
    }
    gravarMock(c)
    return publica(c)
  },
  async sair() {
    const c = lerMock()
    if (c) gravarMock({ ...c, logado: false })
  },
  async sairDeTodos() {
    await mock.sair()
  },
  async conectarCanvas(token) {
    await espera()
    const c = logada()
    if (token.trim().length < 20) throw new ErroApi('Token inválido ou expirado. Gere um novo e tente de novo.', undefined, 422)
    const nova = { ...c, canvasConectado: true, canvasNome: 'Caio Peccinato' }
    gravarMock(nova)
    return { ...publica(nova), dadosMigrados: false }
  },
  async desconectarCanvas() {
    const nova = { ...logada(), canvasConectado: false }
    gravarMock(nova)
    return { ...publica(nova), lembrete: LEMBRETE }
  },
  async importarDados() {
    return publica(logada())
  },
  async trocarSenha(atual, nova) {
    await espera()
    const c = logada()
    if (c.senha !== atual) throw new ErroApi('Senha atual incorreta.', undefined, 422)
    gravarMock({ ...c, senha: nova })
  },
  async excluirConta(email) {
    await espera()
    const c = logada()
    if (c.email !== email.trim().toLowerCase()) throw new ErroApi('O e-mail não confere.', 'Digite o e-mail da sua conta para confirmar.', 422)
    gravarMock(null)
    return { lembrete: LEMBRETE }
  },
}

export const conta: ServicoConta = import.meta.env.VITE_USE_MOCK === 'true' ? mock : real
