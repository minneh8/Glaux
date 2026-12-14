import { useId, useRef, useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import { ChevronDown, Loader2 } from 'lucide-react'
import { TelaConta } from '../components/conta/TelaConta'
import { Campo, CampoSenha, IndicadorForca, RE_EMAIL } from '../components/conta/campos'
import { ConectarCanvas } from '../components/conta/ConectarCanvas'
import { campoSelect, rotuloCampo } from '../components/ui/campos'
import { botaoPrincipal, linkDiscreto } from '../components/ui/estilos'
import { useCadastroAberto } from '../hooks/useCadastroAberto'
import { useConta } from '../hooks/useConta'
import { conta as servico } from '../services/conta'
import { ErroApi, textoDoErro } from '../services/http'
import { useMotionPresets } from '../lib/motion'
import { marcarPrimeiraSync } from '../lib/primeiraSync'

const CURSOS = ['Engenharia de Software', 'Ciência da Computação', 'Sistemas de Informação', 'Engenharia de Computação', 'Análise e Desenvolvimento de Sistemas']

type Campos = 'nome' | 'email' | 'curso' | 'semestre' | 'senha' | 'confirmar'

export function CadastroPage() {
  const { conta, definirConta } = useConta()
  const navigate = useNavigate()
  const { trocaPasso } = useMotionPresets()
  // Já entrou e ainda não conectou o Canvas (ex.: recarregou no passo 2): continua dali.
  const [passo, setPasso] = useState<1 | 2>(() => (conta ? 2 : 1))
  const terminando = useRef(false)
  const cadastroAberto = useCadastroAberto()

  if (conta?.canvasConectado && !terminando.current) return <Navigate to="/" replace />
  // Cadastro fechado (CADASTRO_ABERTO=false): sem conta, volta para o login.
  if (cadastroAberto === false && !conta) return <Navigate to="/entrar" replace />

  const concluir = (comCanvas: boolean) => {
    terminando.current = true
    if (comCanvas) marcarPrimeiraSync()
    navigate('/', { replace: true })
  }

  return (
    <TelaConta largura={passo === 2 ? 'lg' : 'md'}>
      <p className="text-xs font-semibold uppercase tracking-wider text-accent-700 dark:text-accent-300">Passo {passo} de 2</p>
      <div className="mt-2 flex gap-1.5" aria-hidden="true">
        {[1, 2].map((p) => (
          <span key={p} className="h-1 flex-1 overflow-hidden rounded-full bg-slate-900/10 dark:bg-white/10">
            <span
              className="block h-full origin-left rounded-full bg-accent-500 transition-transform duration-300 dark:bg-accent-400"
              style={{ transform: `scaleX(${p <= passo ? 1 : 0})` }}
            />
          </span>
        ))}
      </div>

      <div className="relative overflow-x-hidden">
        <AnimatePresence mode="wait" custom={1} initial={false}>
          <motion.div key={passo} custom={1} variants={trocaPasso} initial="enter" animate="center" exit="exit">
            {passo === 1 ? (
              <PassoDados
                onCriada={(c) => {
                  definirConta(c)
                  setPasso(2)
                }}
              />
            ) : (
              <div>
                <h1 className="mt-4 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Conectar o Canvas</h1>
                <p className="mb-6 mt-1 text-sm text-slate-600 dark:text-slate-400">
                  Com o token, o Glaux lê suas matérias, materiais, tarefas, notas e avisos da PUC-Campinas.
                </p>
                <ConectarCanvas
                  exigirTermo
                  onConectado={(r) => {
                    terminando.current = true
                    definirConta(r)
                    // Deixa o "Conectado como …" à vista por um instante antes de seguir.
                    window.setTimeout(() => concluir(true), 1200)
                  }}
                  extra={
                    <button type="button" onClick={() => concluir(false)} className={linkDiscreto}>
                      Pular por agora
                    </button>
                  }
                />
              </div>
            )}
          </motion.div>
        </AnimatePresence>
      </div>
    </TelaConta>
  )
}

function PassoDados({ onCriada }: { onCriada: (c: NonNullable<ReturnType<typeof useConta>['conta']>) => void }) {
  const id = useId()
  const [valores, setValores] = useState({ nome: '', email: '', curso: '', semestre: '', senha: '', confirmar: '' })
  const [tocados, setTocados] = useState<Set<Campos>>(new Set())
  const [tentou, setTentou] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [erroServidor, setErroServidor] = useState<string | null>(null)
  const [emailEmUso, setEmailEmUso] = useState<string | null>(null)

  const erros: Record<Campos, string | null> = {
    nome: valores.nome.trim().length < 2 ? 'Digite seu nome.' : null,
    email: !RE_EMAIL.test(valores.email.trim())
      ? 'Digite um e-mail válido.'
      : emailEmUso === valores.email.trim().toLowerCase()
        ? 'Já existe uma conta com este e-mail.'
        : null,
    curso: valores.curso.trim().length < 2 ? 'Digite seu curso.' : null,
    semestre: valores.semestre ? null : 'Escolha o semestre.',
    senha: valores.senha.length < 8 ? 'A senha precisa ter pelo menos 8 caracteres.' : null,
    confirmar: !valores.confirmar ? 'Repita a senha.' : valores.confirmar !== valores.senha ? 'As senhas não são iguais.' : null,
  }
  const mostrar = (c: Campos) => (tentou || tocados.has(c) ? erros[c] : null)
  const props = (c: Campos) => ({
    value: valores[c],
    onChange: (e: { target: { value: string } }) => setValores((v) => ({ ...v, [c]: e.target.value })),
    onBlur: () => setTocados((t) => new Set(t).add(c)),
    erro: mostrar(c),
  })

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setTentou(true)
    if (Object.values(erros).some(Boolean)) return
    setEnviando(true)
    setErroServidor(null)
    try {
      onCriada(
        await servico.cadastrar({
          nome: valores.nome.trim(),
          email: valores.email.trim(),
          senha: valores.senha,
          curso: valores.curso.trim(),
          semestre: Number(valores.semestre),
        }),
      )
    } catch (err) {
      if (err instanceof ErroApi && err.status === 409) setEmailEmUso(valores.email.trim().toLowerCase())
      else {
        const { titulo, detalhe } = textoDoErro(err)
        setErroServidor(detalhe ? `${titulo} ${detalhe}` : titulo)
      }
    } finally {
      setEnviando(false)
    }
  }

  return (
    <form onSubmit={enviar} noValidate>
      <h1 className="mt-4 text-2xl font-semibold tracking-tight text-slate-900 dark:text-white">Criar conta</h1>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">Seus dados ficam só no Glaux.</p>

      <div className="mt-6 flex flex-col gap-4">
        <Campo id={`${id}-nome`} rotulo="Nome" autoComplete="name" {...props('nome')} />
        <Campo id={`${id}-email`} rotulo="E-mail" type="email" inputMode="email" autoComplete="email" {...props('email')} />
        <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_8.5rem]">
          <Campo id={`${id}-curso`} rotulo="Curso" list={`${id}-cursos`} autoComplete="off" {...props('curso')} />
          <datalist id={`${id}-cursos`}>
            {CURSOS.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
          <div>
            <label htmlFor={`${id}-semestre`} className={rotuloCampo}>
              Semestre
            </label>
            <div className="relative">
              <select
                id={`${id}-semestre`}
                value={valores.semestre}
                onChange={(e) => setValores((v) => ({ ...v, semestre: e.target.value }))}
                onBlur={() => setTocados((t) => new Set(t).add('semestre'))}
                aria-invalid={mostrar('semestre') ? true : undefined}
                aria-describedby={mostrar('semestre') ? `${id}-semestre-erro` : undefined}
                className={`${campoSelect} h-11 ${mostrar('semestre') ? 'border-red-500 dark:border-red-400' : ''}`}
              >
                <option value="">Escolha</option>
                {Array.from({ length: 10 }, (_, i) => (
                  <option key={i + 1} value={i + 1}>
                    {i + 1}º semestre
                  </option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" aria-hidden="true" />
            </div>
            {mostrar('semestre') && (
              <p id={`${id}-semestre-erro`} className="mt-1.5 text-xs font-medium text-red-700 dark:text-red-400">
                {mostrar('semestre')}
              </p>
            )}
          </div>
        </div>
        <div className="flex flex-col gap-2">
          <CampoSenha id={`${id}-senha`} rotulo="Senha" autoComplete="new-password" dica="Mínimo de 8 caracteres." {...props('senha')} />
          <IndicadorForca senha={valores.senha} />
        </div>
        <CampoSenha id={`${id}-confirmar`} rotulo="Confirmar senha" autoComplete="new-password" {...props('confirmar')} />
      </div>

      {erroServidor && (
        <p className="mt-4 rounded-xl bg-red-50 px-3 py-2.5 text-sm font-medium text-red-800 dark:bg-red-500/15 dark:text-red-200" role="alert">
          {erroServidor}
        </p>
      )}

      <button type="submit" className={`${botaoPrincipal} mt-6 w-full justify-center`} disabled={enviando}>
        {enviando && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
        {enviando ? 'Criando…' : 'Continuar'}
      </button>
      <p className="mt-5 text-center text-sm text-slate-600 dark:text-slate-400">
        Já tem conta?{' '}
        <Link to="/entrar" className={linkDiscreto}>
          Entrar
        </Link>
      </p>
    </form>
  )
}
