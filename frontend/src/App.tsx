import { useRef, type ReactNode } from 'react'
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AnimatePresence, MotionConfig, motion } from 'motion/react'
import { Link2, Loader2 } from 'lucide-react'
import type { PageId } from './types'
import { ThemeProvider, useThemeContext } from './hooks/ThemeContext'
import { useMotionPresets } from './lib/motion'
import { Sidebar, PAGE_LABELS } from './components/Sidebar'
import { ToastProvider } from './components/Toast'
import { PageHeader } from './components/PageHeader'
import { Placeholder } from './components/Placeholder'
import { AmbientProvider } from './components/ui/AmbientBackground'
import { AssistentePerfil } from './components/assistente/AssistentePerfil'
import { PilulaSincronizacao } from './components/PilulaSincronizacao'
import { InicioPage } from './pages/InicioPage'
import { CalendarioPage } from './pages/CalendarioPage'
import { MateriasPage } from './pages/MateriasPage'
import { MateriaDetalhePage } from './pages/MateriaDetalhePage'
import { DesempenhoPage } from './pages/DesempenhoPage'
import { ConfiguracoesPage } from './pages/ConfiguracoesPage'
import { ResumosPage } from './pages/ResumosPage'
import { ExerciciosPage } from './pages/ExerciciosPage'
import { AjudaPage } from './pages/AjudaPage'
import { useTooltipTruncado } from './hooks/useTooltipTruncado'
import { ContaProvider, useConta } from './hooks/useConta'
import { EntrarPage } from './pages/EntrarPage'
import { CadastroPage } from './pages/CadastroPage'
import { TelaConta } from './components/conta/TelaConta'
import { botaoPrincipal } from './components/ui/estilos'

const EM_CONSTRUCAO: PageId[] = []

function Layout() {
  const location = useLocation()
  const { conta } = useConta()
  const { pageTransition } = useMotionPresets()
  useTooltipTruncado()
  // Anima só quando muda a seção (1º segmento). Assim, de /materias para
  // /materias/:id a página não pisca: quem "voa" é a sigla e o nome da matéria.
  // Links de outras seções (ex.: ranking do Desempenho) pedem o mesmo com
  // `state.transicaoCompartilhada`: a chave anterior é mantida.
  const ultimaSecao = useRef('')
  const compartilhada = (location.state as { transicaoCompartilhada?: boolean } | null)?.transicaoCompartilhada
  const secao = compartilhada && ultimaSecao.current ? ultimaSecao.current : location.pathname.split('/')[1] || 'inicio'
  ultimaSecao.current = secao

  return (
    <AmbientProvider>
      <div className="relative isolate flex h-full gap-3 overflow-hidden p-3 text-slate-900 dark:text-slate-100">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col gap-3">
        {conta && !conta.canvasConectado && <AvisoConectarCanvas />}
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={secao}
            variants={pageTransition}
            initial="initial"
            animate="animate"
            exit="exit"
            className="flex min-h-0 min-w-0 flex-1 flex-col"
          >
            {/* `location` fixo: a página que está saindo continua mostrando a rota antiga. */}
            <Routes location={location}>
              <Route index element={<InicioPage />} />
              <Route path="inicio" element={<Navigate to="/" replace />} />
              <Route path="calendario" element={<CalendarioPage />} />
              <Route path="materias" element={<MateriasPage />} />
              <Route path="materias/:id" element={<MateriaDetalhePage />} />
              <Route path="resumos" element={<ResumosPage />} />
              <Route path="exercicios" element={<ExerciciosPage />} />
              <Route path="desempenho" element={<DesempenhoPage />} />
              <Route path="configuracoes" element={<ConfiguracoesPage />} />
              <Route path="ajuda" element={<AjudaPage />} />
              {EM_CONSTRUCAO.map((p) => (
                <Route key={p} path={p} element={<EmConstrucao page={p} />} />
              ))}
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </motion.div>
        </AnimatePresence>
        </div>
      </div>
      <AssistentePerfil />
      <PilulaSincronizacao />
    </AmbientProvider>
  )
}

/** Aviso persistente enquanto o aluno não conecta o Canvas (pulou no cadastro ou excluiu o token). */
function AvisoConectarCanvas() {
  return (
    <div
      role="status"
      className="flex flex-wrap items-center gap-3 rounded-2xl border border-amber-300 bg-amber-50/90 px-4 py-2.5 text-sm text-amber-950 dark:border-amber-400/30 dark:bg-amber-500/10 dark:text-amber-100"
    >
      <Link2 className="h-4 w-4 shrink-0 text-amber-700 dark:text-amber-300" aria-hidden="true" />
      <span className="min-w-0 flex-1 font-medium">Conecte o Canvas para ver suas matérias.</span>
      <Link
        to="/configuracoes#conta"
        className="rounded-lg font-semibold text-amber-800 underline underline-offset-2 hover:text-amber-950 focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-500 dark:text-amber-200 dark:hover:text-white"
      >
        Conectar agora
      </Link>
    </div>
  )
}

/** Só entra quem tem sessão; sem ela, vai para /entrar (e volta para onde estava depois). */
function RotaProtegida() {
  const { conta, carregando, erro, recarregar } = useConta()
  if (carregando) return <Carregando />
  if (erro && !conta) {
    return (
      <TelaConta>
        <p className="text-base font-semibold text-slate-900 dark:text-white" role="alert">
          {erro}
        </p>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">Confira se a API está rodando e tente de novo.</p>
        <button type="button" onClick={() => void recarregar()} className={`${botaoPrincipal} mt-5`}>
          Tentar de novo
        </button>
      </TelaConta>
    )
  }
  if (!conta) return <Navigate to="/entrar" replace />
  return <Layout />
}

/** Entrar e cadastro: esperam saber se já há sessão (para não piscar o formulário). */
function RotaPublica({ children }: { children: ReactNode }) {
  const { carregando } = useConta()
  return carregando ? <Carregando /> : <>{children}</>
}

function Carregando() {
  return (
    <div className="grid h-full place-items-center" role="status" aria-label="Carregando">
      <Loader2 className="h-6 w-6 animate-spin text-accent-600 dark:text-accent-400" aria-hidden="true" />
    </div>
  )
}

function EmConstrucao({ page }: { page: PageId }) {
  return (
    <>
      <PageHeader title={PAGE_LABELS[page]} />
      <div className="min-h-0 flex-1 px-6 pb-6">
        <Placeholder title="Em construção" />
      </div>
    </>
  )
}

/**
 * "user": respeita o "reduzir movimento" do sistema também nas animações de layout.
 * "always": o usuário ligou "Reduzir animações" nas Configurações.
 */
function Movimento({ children }: { children: ReactNode }) {
  const { reduzirAnimacoes } = useThemeContext()
  return <MotionConfig reducedMotion={reduzirAnimacoes ? 'always' : 'user'}>{children}</MotionConfig>
}

export default function App() {
  return (
    <ThemeProvider>
      <Movimento>
        <ToastProvider>
          <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
            <ContaProvider>
              <Routes>
                <Route path="entrar" element={<RotaPublica><EntrarPage /></RotaPublica>} />
                <Route path="cadastro" element={<RotaPublica><CadastroPage /></RotaPublica>} />
                <Route path="*" element={<RotaProtegida />} />
              </Routes>
            </ContaProvider>
          </BrowserRouter>
        </ToastProvider>
      </Movimento>
    </ThemeProvider>
  )
}
