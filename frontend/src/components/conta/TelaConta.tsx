import type { ReactNode } from 'react'
import { Moon, Sun } from 'lucide-react'
import { AmbientBackground } from '../ui/AmbientBackground'
import { GlauxMarca } from '../GlauxLogo'
import { useThemeContext } from '../../hooks/ThemeContext'
import { iconBtn } from '../HeaderActions'

/** Moldura do login e do cadastro: fundo ambiente, card de vidro central e logo no topo. */
export function TelaConta({ children, largura = 'md' }: { children: ReactNode; largura?: 'md' | 'lg' }) {
  const { theme, toggle } = useThemeContext()
  const rotuloTema = theme === 'dark' ? 'Ativar modo claro' : 'Ativar modo noturno'
  return (
    <div className="relative isolate flex min-h-full items-center justify-center overflow-y-auto px-4 py-10 text-slate-900 dark:text-slate-100">
      <AmbientBackground />
      {/* iconBtn já é `relative`: a posição fica num wrapper. */}
      <div className="absolute right-4 top-4">
        <button type="button" onClick={toggle} className={iconBtn} aria-label={rotuloTema} title={rotuloTema}>
          {theme === 'dark' ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
        </button>
      </div>
      <main className={`w-full ${largura === 'lg' ? 'max-w-4xl' : 'max-w-md'}`}>
        <div className="mb-6 flex justify-center">
          <GlauxMarca tamanho={44} nomeSempre />
        </div>
        <div className="glass overflow-hidden rounded-3xl bg-white/75 p-6 shadow-xl dark:bg-slate-900/70 sm:p-8">{children}</div>
      </main>
    </div>
  )
}
