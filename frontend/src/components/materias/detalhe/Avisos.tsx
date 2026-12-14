import { useNavigate } from 'react-router-dom'
import { motion } from 'motion/react'
import { Megaphone } from 'lucide-react'
import type { Materia } from '../../../data/mock'
import type { AcaoAviso, Aviso } from '../../../lib/avisos'
import { useMotionPresets } from '../../../lib/motion'
import { Balao } from '../../inicio/AvisosCard'
import { useToast } from '../../Toast'
import { cardSolido, textoVazio } from './comum'

interface Props {
  materia: Materia
  /** Já na ordem: Glaux primeiro, depois professor do mais recente ao mais antigo (lib/avisos). */
  avisos: Aviso[] | undefined
  lidos: Set<string>
  marcarLido: (id: string) => void
}

/** Aba Avisos do detalhe: anúncios do professor e avisos do Glaux sobre a matéria, no estilo do Início. */
export function Avisos({ materia, avisos, lidos, marcarLido }: Props) {
  const navigate = useNavigate()
  const toast = useToast()
  const { staggerList } = useMotionPresets()

  if (!avisos) {
    return (
      <div className="space-y-3" role="status" aria-label="Carregando avisos">
        {Array.from({ length: 3 }, (_, i) => (
          <div key={i} className="skeleton h-20 rounded-2xl" />
        ))}
      </div>
    )
  }

  if (avisos.length === 0) {
    return (
      <div className={`${cardSolido} flex flex-col items-center gap-3 px-6 py-12 text-center`}>
        <span className="grid h-12 w-12 place-items-center rounded-full bg-slate-900/[0.05] text-slate-600 dark:bg-white/[0.08] dark:text-slate-300">
          <Megaphone className="h-5 w-5" aria-hidden="true" />
        </span>
        <p className={textoVazio}>Nenhum aviso nesta matéria</p>
      </div>
    )
  }

  const executar = (aviso: Aviso, acao: AcaoAviso) => {
    marcarLido(aviso.id)
    if ('to' in acao) navigate(acao.to)
    else toast(acao.toast)
  }

  return (
    <motion.ul variants={staggerList.container} initial="hidden" animate="show" aria-label={`Avisos de ${materia.nome}`} className="max-w-3xl">
      {avisos.map((a) => (
        <motion.li key={a.id} variants={staggerList.item} className="pb-1.5 pr-1 pt-1">
          <Balao
            aviso={a}
            materia={materia}
            mostrarMateria={false}
            lido={a.lido || lidos.has(a.id)}
            onLer={() => marcarLido(a.id)}
            onAcao={(acao) => executar(a, acao)}
          />
        </motion.li>
      ))}
    </motion.ul>
  )
}
