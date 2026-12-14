import { ExternalLink } from 'lucide-react'
import { botaoIcone, botaoSecundario } from './estilos'

interface Props {
  url?: string | null
  /** O que abre (para o leitor de tela e a dica): "a tarefa Lista 1", "a matéria". */
  alvo: string
  /** "icone": só o ícone (linhas de lista). "botao": botão com texto. */
  variante?: 'icone' | 'botao'
  className?: string
}

/** Abre a tarefa ou a matéria no Canvas, numa aba nova. Sem URL (Canvas não configurado), não aparece. */
export function AbrirNoCanvas({ url, alvo, variante = 'icone', className = '' }: Props) {
  if (!url) return null
  const rotulo = `Abrir ${alvo} no Canvas`
  if (variante === 'botao') {
    return (
      <a href={url} target="_blank" rel="noopener noreferrer" className={`${botaoSecundario} ${className}`} title={rotulo}>
        <ExternalLink className="h-4 w-4 shrink-0" aria-hidden="true" />
        Abrir no Canvas
        <span className="sr-only"> ({alvo}, abre em nova aba)</span>
      </a>
    )
  }
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className={`${botaoIcone} ${className}`}
      title={rotulo}
      aria-label={`${rotulo} (abre em nova aba)`}
      onClick={(e) => e.stopPropagation()}
    >
      <ExternalLink className="h-4 w-4" aria-hidden="true" />
    </a>
  )
}
