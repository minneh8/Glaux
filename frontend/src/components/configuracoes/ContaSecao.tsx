import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { CheckCircle2, Download, KeyRound, Link2, Loader2, LogOut, Trash2, Unlink } from 'lucide-react'
import { CenterModal } from '../ui/CenterModal'
import { botaoPrincipal, botaoSecundario } from '../ui/estilos'
import { Campo, CampoSenha, IndicadorForca } from '../conta/campos'
import { ConectarCanvas } from '../conta/ConectarCanvas'
import { irParaEntrar, useConta } from '../../hooks/useConta'
import { conta as servico } from '../../services/conta'
import { textoDoErro } from '../../services/http'
import { useMotionPresets } from '../../lib/motion'
import { useToast } from '../Toast'

const botaoPerigo =
  'inline-flex h-10 items-center gap-2 rounded-xl border border-red-300 bg-white/70 px-4 text-sm font-medium text-red-700 transition-colors duration-200 hover:bg-red-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500 disabled:opacity-60 dark:border-red-400/40 dark:bg-white/5 dark:text-red-300 dark:hover:bg-red-500/10'

const textoErro = 'text-sm font-medium text-red-700 dark:text-red-400'

function Linha({ titulo, descricao, children }: { titulo: string; descricao?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3 py-4">
      <div className="min-w-0 flex-1">
        <p className="rotulo">{titulo}</p>
        {descricao && <div className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">{descricao}</div>}
      </div>
      {children && <div className="flex shrink-0 flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}

/** Configurações → Conta. */
export function ContaSecao() {
  const { conta, definirConta } = useConta()
  const toast = useToast()
  const [conectarAberto, setConectarAberto] = useState(false)
  const [excluirAberto, setExcluirAberto] = useState(false)
  const [ocupado, setOcupado] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [lembrete, setLembrete] = useState<string | null>(null)

  if (!conta) return null

  async function rodar(nome: string, acao: () => Promise<void>) {
    setOcupado(nome)
    setErro(null)
    try {
      await acao()
    } catch (e) {
      setErro(textoDoErro(e).titulo)
    } finally {
      setOcupado(null)
    }
  }

  return (
    <>
      <Linha titulo={conta.nome} descricao={conta.email} />

      <Linha
        titulo="Canvas"
        descricao={
          conta.canvasConectado ? (
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
              Conectado{conta.canvasNome ? ` como ${conta.canvasNome}` : ''}
            </span>
          ) : (
            'Não conectado: sem o token, o Glaux não vê suas matérias.'
          )
        }
      >
        <button type="button" onClick={() => setConectarAberto(true)} className={conta.canvasConectado ? botaoSecundario : botaoPrincipal}>
          <Link2 className="h-4 w-4" aria-hidden="true" />
          {conta.canvasConectado ? 'Reconectar' : 'Conectar'}
        </button>
        {conta.canvasConectado && (
          <button
            type="button"
            className={botaoPerigo}
            disabled={ocupado === 'token'}
            onClick={() =>
              rodar('token', async () => {
                const r = await servico.desconectarCanvas()
                definirConta(r)
                setLembrete(r.lembrete)
              })
            }
          >
            <Unlink className="h-4 w-4" aria-hidden="true" />
            Excluir token
          </button>
        )}
      </Linha>
      {lembrete && (
        <p className="-mt-2 pb-4 text-sm text-amber-800 dark:text-amber-200" role="status">
          {lembrete}
        </p>
      )}

      {conta.podeImportarDados && (
        <Linha
          titulo="Dados anteriores desta máquina"
          descricao="Há resumos, exercícios e configurações de antes do login sem dono. Se são seus, traga para a sua conta."
        >
          <button
            type="button"
            className={botaoSecundario}
            disabled={ocupado === 'importar'}
            onClick={() =>
              rodar('importar', async () => {
                definirConta(await servico.importarDados())
                toast('Dados anteriores importados para a sua conta.')
              })
            }
          >
            {ocupado === 'importar' ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Download className="h-4 w-4" aria-hidden="true" />}
            Importar dados anteriores desta máquina
          </button>
        </Linha>
      )}

      <TrocarSenha />

      <Linha titulo="Sessões" descricao="Encerra o Glaux em todos os navegadores e aparelhos, inclusive neste.">
        <button
          type="button"
          className={botaoSecundario}
          disabled={ocupado === 'sessoes'}
          onClick={() =>
            rodar('sessoes', async () => {
              await servico.sairDeTodos()
              irParaEntrar()
            })
          }
        >
          <LogOut className="h-4 w-4" aria-hidden="true" />
          Sair de todos os dispositivos
        </button>
      </Linha>

      <Linha titulo="Excluir minha conta" descricao="Apaga seus dados do Glaux (perfil, resumos, exercícios e eventos). Não dá para desfazer.">
        <button type="button" className={botaoPerigo} onClick={() => setExcluirAberto(true)}>
          <Trash2 className="h-4 w-4" aria-hidden="true" />
          Excluir minha conta
        </button>
      </Linha>

      {erro && (
        <p className={`pb-4 ${textoErro}`} role="alert">
          {erro}
        </p>
      )}

      <CenterModal
        open={conectarAberto}
        onClose={() => setConectarAberto(false)}
        label="Conectar o Canvas"
        tamanho="lg"
        header={<h2 className="text-xl font-semibold text-slate-900 dark:text-white">{conta.canvasConectado ? 'Reconectar o Canvas' : 'Conectar o Canvas'}</h2>}
      >
        <ConectarCanvas
          layout="pilha"
          onConectado={(r) => {
            definirConta(r)
            setLembrete(null)
            toast(r.dadosMigrados ? 'Canvas conectado. Seus dados anteriores vieram junto.' : 'Canvas conectado.')
            window.setTimeout(() => setConectarAberto(false), 900)
          }}
        />
      </CenterModal>

      <ExcluirConta open={excluirAberto} onClose={() => setExcluirAberto(false)} email={conta.email} />
    </>
  )
}

function TrocarSenha() {
  const id = useId()
  const toast = useToast()
  const { collapse } = useMotionPresets()
  const [aberto, setAberto] = useState(false)
  const [atual, setAtual] = useState('')
  const [nova, setNova] = useState('')
  const [confirmar, setConfirmar] = useState('')
  const [tentou, setTentou] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  const erroNova = nova.length < 8 ? 'A senha precisa ter pelo menos 8 caracteres.' : null
  const erroConfirmar = confirmar !== nova ? 'As senhas não são iguais.' : null

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setTentou(true)
    if (!atual || erroNova || erroConfirmar) return
    setEnviando(true)
    setErro(null)
    try {
      await servico.trocarSenha(atual, nova)
      setAberto(false)
      setAtual('')
      setNova('')
      setConfirmar('')
      setTentou(false)
      toast('Senha trocada. Os outros aparelhos precisam entrar de novo.')
    } catch (err) {
      setErro(textoDoErro(err).titulo)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div>
      <Linha titulo="Senha" descricao="Trocar a senha encerra a sessão nos outros aparelhos.">
        <button type="button" className={botaoSecundario} onClick={() => setAberto((v) => !v)} aria-expanded={aberto} aria-controls={`${id}-form`}>
          <KeyRound className="h-4 w-4" aria-hidden="true" />
          Trocar senha
        </button>
      </Linha>
      <AnimatePresence initial={false}>
        {aberto && (
          <motion.form key="form" id={`${id}-form`} variants={collapse} initial="closed" animate="open" exit="closed" onSubmit={enviar} className="overflow-hidden" noValidate>
            <div className="flex max-w-md flex-col gap-4 pb-5">
              <CampoSenha id={`${id}-atual`} rotulo="Senha atual" autoComplete="current-password" value={atual} onChange={(e) => setAtual(e.target.value)} erro={tentou && !atual ? 'Digite a senha atual.' : null} />
              <div className="flex flex-col gap-2">
                <CampoSenha id={`${id}-nova`} rotulo="Nova senha" autoComplete="new-password" value={nova} onChange={(e) => setNova(e.target.value)} erro={tentou ? erroNova : null} />
                <IndicadorForca senha={nova} />
              </div>
              <CampoSenha id={`${id}-confirmar`} rotulo="Confirmar nova senha" autoComplete="new-password" value={confirmar} onChange={(e) => setConfirmar(e.target.value)} erro={tentou ? erroConfirmar : null} />
              {erro && (
                <p className={textoErro} role="alert">
                  {erro}
                </p>
              )}
              <div>
                <button type="submit" className={botaoPrincipal} disabled={enviando}>
                  {enviando && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                  Salvar nova senha
                </button>
              </div>
            </div>
          </motion.form>
        )}
      </AnimatePresence>
    </div>
  )
}

function ExcluirConta({ open, onClose, email }: { open: boolean; onClose: () => void; email: string }) {
  const id = useId()
  const [digitado, setDigitado] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [lembrete, setLembrete] = useState<string | null>(null)
  const confere = digitado.trim().toLowerCase() === email

  async function excluir(e: FormEvent) {
    e.preventDefault()
    if (!confere) return
    setEnviando(true)
    setErro(null)
    try {
      setLembrete((await servico.excluirConta(digitado.trim())).lembrete)
    } catch (err) {
      setErro(textoDoErro(err).titulo)
    } finally {
      setEnviando(false)
    }
  }

  // Conta já excluída: o modal só mostra o lembrete e leva para o login.
  const fechar = lembrete ? () => irParaEntrar() : onClose

  return (
    <CenterModal
      open={open}
      onClose={fechar}
      label="Excluir minha conta"
      header={<h2 className="text-xl font-semibold text-slate-900 dark:text-white">{lembrete ? 'Conta excluída' : 'Excluir minha conta'}</h2>}
    >
      {lembrete ? (
        <div className="flex flex-col gap-4">
          <p className="text-sm text-slate-700 dark:text-slate-300">Seus dados foram apagados do Glaux.</p>
          <p className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-400/30 dark:bg-amber-500/10 dark:text-amber-100" role="status">
            {lembrete}
          </p>
          <button type="button" className={`${botaoPrincipal} justify-center`} onClick={() => irParaEntrar()}>
            Ok
          </button>
        </div>
      ) : (
        <form onSubmit={excluir} className="flex flex-col gap-4" noValidate>
          <p className="text-sm text-slate-700 dark:text-slate-300">
            Isso apaga seu perfil, resumos, exercícios, eventos e o token do Canvas guardado no Glaux. Para confirmar, digite o e-mail da sua conta:{' '}
            <strong className="font-semibold text-slate-900 dark:text-white">{email}</strong>
          </p>
          <Campo id={`${id}-email`} rotulo="E-mail da conta" type="email" autoComplete="off" value={digitado} onChange={(e) => setDigitado(e.target.value)} erro={erro} />
          <div className="flex flex-wrap justify-end gap-2">
            <button type="button" className={botaoSecundario} onClick={onClose}>
              Cancelar
            </button>
            <button type="submit" className={`${botaoPerigo} border-red-600 bg-red-600 text-white hover:bg-red-700 dark:bg-red-600 dark:text-white`} disabled={!confere || enviando}>
              {enviando ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Trash2 className="h-4 w-4" aria-hidden="true" />}
              Excluir definitivamente
            </button>
          </div>
        </form>
      )}
    </CenterModal>
  )
}
