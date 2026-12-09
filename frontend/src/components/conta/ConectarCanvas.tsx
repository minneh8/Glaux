import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { CheckCircle2, Loader2, Lock } from 'lucide-react'
import { PassosToken } from '../canvas/PassosToken'
import { conta as servico, type RespostaToken } from '../../services/conta'
import { textoDoErro } from '../../services/http'
import { useMotionPresets } from '../../lib/motion'
import { botaoPrincipal, linkDiscreto } from '../ui/estilos'
import { CampoSenha } from './campos'
import { TermoUso } from './TermoUso'

/** Callout âmbar com cadeado: o que o token permite e como revogar. */
export function AvisoToken() {
  return (
    <div className="flex gap-3 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm leading-relaxed text-amber-950 dark:border-amber-400/30 dark:bg-amber-500/10 dark:text-amber-100" role="note">
      <Lock className="mt-0.5 h-5 w-5 shrink-0 text-amber-700 dark:text-amber-300" aria-hidden="true" />
      <div className="space-y-2">
        <p>
          Este token dá acesso à sua conta do Canvas como se fosse você. <strong>Não compartilhe com ninguém</strong>: nem com colegas, nem em
          grupos, nem em prints.
        </p>
        <p>
          O Glaux usa o token apenas para <strong>ler</strong> suas matérias, materiais, tarefas, notas e avisos. Ele não envia trabalhos, não
          altera nada e não publica em seu nome.
        </p>
        <p>Você pode revogar o token a qualquer momento no próprio Canvas (Configurações → Integrações aprovadas) ou excluí-lo em Configurações do Glaux.</p>
      </div>
    </div>
  )
}

interface Props {
  /** Chamado depois de conectar (já mostrando "Conectado como …"). */
  onConectado: (r: RespostaToken) => void
  /** Cadastro: exige aceitar o termo de uso de dados. */
  exigirTermo?: boolean
  /** Ações extras ao lado do botão (ex.: "Pular por agora"). */
  extra?: ReactNode
  /** Passo a passo ao lado (telas largas) ou só acima. */
  layout?: 'lado' | 'pilha'
}

/** Colar o token, verificar no Canvas e guardar (cifrado no servidor). */
export function ConectarCanvas({ onConectado, exigirTermo = false, extra, layout = 'lado' }: Props) {
  const id = useId()
  const { fadeIn } = useMotionPresets()
  const [token, setToken] = useState('')
  const [aceito, setAceito] = useState(false)
  const [termoAberto, setTermoAberto] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [conectadoComo, setConectadoComo] = useState<string | null>(null)

  const podeEnviar = token.trim().length >= 10 && (!exigirTermo || aceito) && !enviando

  async function verificar(e: FormEvent) {
    e.preventDefault()
    if (!podeEnviar) return
    setEnviando(true)
    setErro(null)
    try {
      const r = await servico.conectarCanvas(token.trim())
      setToken('')
      setConectadoComo(r.canvasNome ?? 'sua conta')
      onConectado(r)
    } catch (err) {
      const { titulo, detalhe } = textoDoErro(err)
      setErro(detalhe ? `${titulo} ${detalhe}` : titulo)
    } finally {
      setEnviando(false)
    }
  }

  const formulario = (
    <form onSubmit={verificar} className="flex flex-col gap-4" noValidate>
      <CampoSenha
        id={`${id}-token`}
        rotulo="Token de acesso do Canvas"
        rotuloMostrar="token"
        value={token}
        onChange={(e) => {
          setToken(e.target.value)
          setErro(null)
        }}
        autoComplete="off"
        placeholder="Cole aqui o token gerado no Canvas"
        erro={erro}
      />
      <AvisoToken />
      {exigirTermo && (
        <div className="flex items-start gap-3">
          <input
            id={`${id}-termo`}
            type="checkbox"
            checked={aceito}
            onChange={(e) => setAceito(e.target.checked)}
            className="mt-0.5 h-4 w-4 shrink-0 rounded border-slate-400 text-accent-600 focus:ring-accent-500"
            required
          />
          <label htmlFor={`${id}-termo`} className="text-sm text-slate-700 dark:text-slate-300">
            Li e aceito o{' '}
            <button type="button" onClick={() => setTermoAberto(true)} className={`${linkDiscreto} underline underline-offset-2`}>
              termo de uso de dados
            </button>
          </label>
        </div>
      )}

      <AnimatePresence initial={false}>
        {conectadoComo && (
          <motion.p
            key="ok"
            variants={fadeIn}
            initial="initial"
            animate="animate"
            exit="exit"
            className="flex items-center gap-2 rounded-xl bg-emerald-50 px-3 py-2.5 text-sm font-medium text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-200"
            role="status"
          >
            <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
            Conectado como {conectadoComo}
          </motion.p>
        )}
      </AnimatePresence>

      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={`${botaoPrincipal} disabled:cursor-not-allowed disabled:opacity-50`} disabled={!podeEnviar}>
          {enviando && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
          {enviando ? 'Verificando…' : 'Verificar e conectar'}
        </button>
        {extra}
      </div>
      <TermoUso open={termoAberto} onClose={() => setTermoAberto(false)} />
    </form>
  )

  const passos = (
    <div>
      <h3 className="rotulo mb-3">Como gerar o token</h3>
      <PassosToken />
    </div>
  )

  return layout === 'lado' ? (
    // No celular o passo a passo vem antes; em telas largas, ao lado.
    <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] md:gap-8">
      <div className="md:order-2">{passos}</div>
      <div className="md:order-1">{formulario}</div>
    </div>
  ) : (
    <div className="flex flex-col gap-5">
      {passos}
      {formulario}
    </div>
  )
}
