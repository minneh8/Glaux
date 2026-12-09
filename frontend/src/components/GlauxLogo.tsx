/** Logo do Glaux (coruja sobre o caderno). Troca para a versão de traço claro no tema escuro. */
export function GlauxLogo({ tamanho = 36, className = '' }: { tamanho?: number; className?: string }) {
  return (
    <span className={`relative inline-block shrink-0 ${className}`} style={{ width: tamanho, height: tamanho }} aria-hidden="true">
      <img src="/logo.png" alt="" width={tamanho} height={tamanho} className="h-full w-full object-contain dark:hidden" draggable={false} />
      <img src="/logo-escuro.png" alt="" width={tamanho} height={tamanho} className="hidden h-full w-full object-contain dark:block" draggable={false} />
    </span>
  )
}

/** Logo + nome "Glaux" (topo das páginas, login e cadastro). */
export function GlauxMarca({ tamanho = 36, className = '', nomeSempre = false }: { tamanho?: number; className?: string; nomeSempre?: boolean }) {
  return (
    <span className={`flex shrink-0 items-center gap-2 ${className}`}>
      <GlauxLogo tamanho={tamanho} />
      <span className={`${nomeSempre ? '' : 'hidden sm:inline'} text-lg font-semibold tracking-tight text-slate-900 dark:text-white`}>Glaux</span>
    </span>
  )
}
