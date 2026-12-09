import { useCallback, useRef, useState } from 'react'
import { Bell, Link2, LogOut, Moon, Settings, Sun } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import { useDismiss } from '../hooks/useDismiss'
import { useMotionPresets } from '../lib/motion'
import { useThemeContext } from '../hooks/ThemeContext'
import { Avatar } from './Avatar'
import { mostrarPilula, useNovidades } from '../lib/novidades'
import { useConta } from '../hooks/useConta'

export const iconBtn =
  'relative grid h-10 w-10 place-items-center rounded-xl text-slate-600 transition-colors duration-200 hover:bg-slate-900/5 hover:text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-slate-300 dark:hover:bg-white/10 dark:hover:text-white'

/** Tema, notificações e avatar: aparecem no topo de todas as páginas. */
export function HeaderActions() {
  const { theme, toggle } = useThemeContext()
  const { toast } = useMotionPresets()
  const { pendente } = useNovidades()
  const { conta, sair } = useConta()
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)
  const closeMenu = useCallback(() => setMenuOpen(false), [])
  useDismiss(menuRef, menuOpen, closeMenu)

  const themeLabel = theme === 'dark' ? 'Ativar modo claro' : 'Ativar modo noturno'

  return (
    <div className="ml-auto flex items-center gap-1">
      <button type="button" onClick={toggle} className={iconBtn} aria-label={themeLabel} title={themeLabel}>
        {theme === 'dark' ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
      </button>

      <button
        type="button"
        onClick={() => pendente && mostrarPilula()}
        className={iconBtn}
        aria-label={pendente ? 'Notificações: resumo da sincronização' : 'Notificações: nenhuma nova'}
        title={pendente ? 'Ver resumo da sincronização' : 'Nenhuma notificação nova'}
      >
        <Bell className="h-5 w-5" />
        {pendente && (
          <span className="absolute right-1.5 top-1.5 grid h-4 min-w-4 place-items-center rounded-full bg-accent px-1 text-[10px] font-bold leading-none text-white ring-2 ring-white/80 dark:ring-slate-900/80">
            1
          </span>
        )}
      </button>

      <div ref={menuRef} className="relative ml-1">
        <button
          type="button"
          onClick={() => setMenuOpen((v) => !v)}
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          aria-label="Abrir menu do perfil"
          title="Perfil"
          className="rounded-full focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-900"
        >
          <Avatar nome={conta?.canvasNome || conta?.nome || 'Aluno'} />
        </button>
        <AnimatePresence>
        {menuOpen && (
          <motion.div
            role="menu"
            variants={toast}
            initial="initial"
            animate="animate"
            exit="exit"
            // Dentro do header (que já tem backdrop-filter) o blur do popover não alcança a página,
            // então o fundo fica mais opaco para manter o contraste.
            className="glass absolute right-0 top-full z-40 mt-2 w-60 overflow-hidden rounded-2xl bg-white/90 p-1.5 dark:bg-slate-900/90"
          >
            {conta && (
              <div className="border-b border-slate-900/[0.06] px-3 pb-2.5 pt-1.5 dark:border-white/[0.08]">
                <p className="truncate text-sm font-semibold text-slate-900 dark:text-white">{conta.nome}</p>
                <p className="truncate text-xs text-slate-600 dark:text-slate-400">{conta.email}</p>
              </div>
            )}
            <div className="pt-1">
              {[
                { label: 'Configurações', icon: Settings, acao: () => navigate('/configuracoes') },
                {
                  label: conta?.canvasConectado ? 'Canvas conectado' : 'Conectar Canvas',
                  icon: Link2,
                  acao: () => navigate('/configuracoes#conta'),
                },
                { label: 'Sair', icon: LogOut, acao: () => void sair() },
              ].map(({ label, icon: Icon, acao }) => (
                <button
                  key={label}
                  role="menuitem"
                  type="button"
                  onClick={() => {
                    closeMenu()
                    acao()
                  }}
                  className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-sm text-slate-800 transition-colors hover:bg-slate-900/5 dark:text-slate-100 dark:hover:bg-white/10"
                >
                  <Icon className="h-4 w-4 text-slate-600 dark:text-slate-300" aria-hidden="true" />
                  {label}
                </button>
              ))}
            </div>
          </motion.div>
        )}
        </AnimatePresence>
      </div>
    </div>
  )
}
