import { useId, useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import { Info, Loader2 } from 'lucide-react'
import { TelaConta } from '../components/conta/TelaConta'
import { Campo, CampoSenha } from '../components/conta/campos'
import { botaoPrincipal, linkDiscreto } from '../components/ui/estilos'
import { useCadastroAberto } from '../hooks/useCadastroAberto'
import { useConta } from '../hooks/useConta'
import { conta as servico } from '../services/conta'
import { ErroApi, textoDoErro } from '../services/http'
import { useMotionPresets } from '../lib/motion'

export function EntrarPage() {
  const id = useId()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const { conta, definirConta } = useConta()
  const { collapse } = useMotionPresets()
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [esqueci, setEsqueci] = useState(false)
  const cadastroAberto = useCadastroAberto()

  if (conta) return <Navigate to="/" replace />

  async function entrar(e: FormEvent) {
    e.preventDefault()
    if (!email.trim() || !senha) {
      setErro('Preencha o e-mail e a senha.')
      return
    }
    setEnviando(true)
    setErro(null)
    try {
      definirConta(await servico.entrar(email.trim(), senha))
      navigate('/', { replace: true })
    } catch (err) {
      // 401: sempre a mesma mensagem (não diz se o e-mail existe). 429: limite de tentativas.
      if (err instanceof ErroApi && err.status === 401) setErro('E-mail ou senha incorretos')
      else {
        const { titulo, detalhe } = textoDoErro(err)
        setErro(detalhe ? `${titulo} ${detalhe}` : titulo)
      }
    } finally {
      setEnviando(false)
    }
  }

  return (
    <TelaConta>
      <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Entrar</h1>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">Use o e-mail e a senha da sua conta do Glaux.</p>

      {params.get('expirou') && !erro && (
        <p className="mt-5 flex items-start gap-2 rounded-xl bg-accent/10 px-3 py-2.5 text-sm text-slate-800 dark:text-slate-100" role="status">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent-700 dark:text-accent-300" aria-hidden="true" />
          Sua sessão terminou. Entre de novo para continuar.
        </p>
      )}

      <form onSubmit={entrar} className="mt-6 flex flex-col gap-4" noValidate>
        <Campo
          id={`${id}-email`}
          rotulo="E-mail"
          type="email"
          autoComplete="email"
          inputMode="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoFocus
        />
        <CampoSenha id={`${id}-senha`} rotulo="Senha" autoComplete="current-password" value={senha} onChange={(e) => setSenha(e.target.value)} />

        {erro && (
          <p className="rounded-xl bg-red-50 px-3 py-2.5 text-sm font-medium text-red-800 dark:bg-red-500/15 dark:text-red-200" role="alert">
            {erro}
          </p>
        )}

        <button type="submit" className={`${botaoPrincipal} w-full justify-center`} disabled={enviando}>
          {enviando && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
          {enviando ? 'Entrando…' : 'Entrar'}
        </button>
      </form>

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 text-sm">
        <button type="button" onClick={() => setEsqueci((v) => !v)} aria-expanded={esqueci} className={linkDiscreto}>
          Esqueci minha senha
        </button>
        {cadastroAberto && (
          <span className="text-slate-600 dark:text-slate-400">
            Não tem conta?{' '}
            <Link to="/cadastro" className={linkDiscreto}>
              Criar conta
            </Link>
          </span>
        )}
      </div>
      <AnimatePresence initial={false}>
        {esqueci && (
          <motion.p key="esqueci" variants={collapse} initial="closed" animate="open" exit="closed" className="overflow-hidden" role="status">
            <span className="mt-3 block rounded-xl bg-slate-900/[0.04] px-3 py-2.5 text-sm text-slate-700 dark:bg-white/[0.06] dark:text-slate-300">
              Fale com o administrador do Glaux.
            </span>
          </motion.p>
        )}
      </AnimatePresence>
    </TelaConta>
  )
}
