import { Link } from 'react-router-dom'
import { BookOpen, CheckCircle2, Clock, Megaphone, PencilLine, Presentation, type LucideIcon } from 'lucide-react'
import { motion } from 'motion/react'
import type { CategoriaMaterial, Materia } from '../../data/mock'
import { MATERIA_CORES } from '../../lib/materiaColors'
import { materiaLayoutId, useMotionPresets } from '../../lib/motion'
import {
  CATEGORIAS,
  DIAS_ATENCAO,
  DIAS_SEMANA,
  acertoGeral,
  calcularStatus,
  contarCategoria,
  diasAte,
  proximoPrazo,
  textoPrazo,
} from '../../lib/materias'
import { MateriaArt } from '../ui/MateriaArt'
import { StatusChip } from './StatusChip'
import { AcertoBar } from './AcertoBar'
import { BadgeNovidade } from '../ui/BadgeNovidade'
import { useNovidades } from '../../lib/novidades'

const CONTADORES: { categoria: CategoriaMaterial; icon: LucideIcon }[] = [
  { categoria: 'slide', icon: Presentation },
  { categoria: 'lista', icon: PencilLine },
  { categoria: 'livro', icon: BookOpen },
]

/** trasoBadge: segundos até o badge de novidades aparecer (um card depois do outro). */
export function MateriaCard({ materia, atrasoBadge = 0, avisosNaoLidos = 0 }: { materia: Materia; atrasoBadge?: number; avisosNaoLidos?: number }) {
  const { sharedLayout } = useMotionPresets()
  const novidades = useNovidades().contagens[materia.id] ?? materia.novidades ?? 0
  const status = calcularStatus(materia)
  const prazo = proximoPrazo(materia)
  const dias = prazo ? diasAte(prazo.data) : null
  const prazoNaSemana = prazo && dias !== null && dias < DIAS_SEMANA

  return (
    <Link
      to={`/materias/${materia.id}`}
      // Sem overflow-hidden: a sigla e o nome precisam "voar" para fora do card sem serem cortados.
      className="group relative isolate flex w-full flex-col rounded-2xl bg-white shadow-sm ring-1 ring-slate-200 transition-[box-shadow,transform,background-color] duration-200 hover:-translate-y-0.5 hover:shadow-md hover:ring-slate-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:bg-slate-800 dark:ring-slate-700 dark:hover:ring-slate-500"
    >
      <div className={`h-1.5 rounded-t-2xl ${MATERIA_CORES[materia.cor].strip}`} aria-hidden="true" />

      {/* Badge de novidades da sincronização, como notificação de app. */}
      <BadgeNovidade n={novidades} atraso={atrasoBadge} className="absolute -right-2 -top-2 z-10 h-6 min-w-6 text-xs" />

      {/* Ilustração no canto, atrás do conteúdo. O recorte fica num wrapper próprio (o card não pode ter overflow-hidden). */}
      <div className="pointer-events-none absolute inset-0 -z-10 overflow-hidden rounded-2xl" aria-hidden="true">
        <MateriaArt materia={materia} cor={MATERIA_CORES[materia.cor].hex} variante="card" className="absolute -bottom-2 right-0 h-28 w-44" />
      </div>

      <div className="flex flex-1 flex-col gap-4 p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3">
            <motion.span
              layoutId={materiaLayoutId.sigla(materia.id)}
              transition={sharedLayout}
              className={`grid h-10 w-10 shrink-0 place-items-center rounded-full text-xs font-bold tracking-wide ${MATERIA_CORES[materia.cor].solid}`}
              aria-hidden="true"
            >
              {materia.sigla}
            </motion.span>
            <div className="min-w-0">
              <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100" title={materia.nome}>
                {/* inline-block: a caixa abraça o texto, então ele escala sem distorcer no voo até o hero. */}
                <motion.span layoutId={materiaLayoutId.nome(materia.id)} transition={sharedLayout} className="inline-block max-w-full truncate align-top">
                  {materia.nome}
                </motion.span>
              </h2>
              <p className="truncate text-sm text-slate-600 dark:text-slate-400" title={materia.professor}>
                {materia.professor}
              </p>
            </div>
          </div>
          <StatusChip status={status} />
        </div>

        {prazoNaSemana ? (
          <p
            className={`flex items-center gap-2 text-sm font-medium ${
              dias! <= DIAS_ATENCAO ? 'text-amber-700 dark:text-amber-400' : 'text-slate-700 dark:text-slate-300'
            }`}
          >
            <Clock className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="truncate" title={`${prazo.titulo} · ${textoPrazo(prazo, dias!)}`}>
              {prazo.titulo} · {textoPrazo(prazo, dias!)}
            </span>
          </p>
        ) : (
          <p className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
            Sem prazos esta semana
          </p>
        )}

        <div className="mt-auto">
          <AcertoBar label="Acertos" pct={materia.topicos.length > 0 ? acertoGeral(materia) : null} />
        </div>
      </div>

      <div className="flex items-center gap-5 border-t border-slate-200 px-5 py-3 text-sm text-slate-600 dark:border-slate-700 dark:text-slate-400">
        {CONTADORES.map(({ categoria, icon: Icon }) => {
          const n = contarCategoria(materia, categoria)
          const nome = n === 1 ? CATEGORIAS[categoria].singular : CATEGORIAS[categoria].plural
          return (
            <span key={categoria} className="flex items-center gap-1.5" title={`${n} ${nome}`}>
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span className="tabular-nums">{n}</span>
              <span className="sr-only">{nome}</span>
            </span>
          )
        })}
        {avisosNaoLidos > 0 && (
          <span
            className="ml-auto flex items-center gap-1 font-semibold text-accent-700 dark:text-accent-300"
            title={` `}
          >
            <Megaphone className="h-4 w-4" aria-hidden="true" />
            <span className="tabular-nums">{avisosNaoLidos}</span>
            <span className="sr-only">{avisosNaoLidos === 1 ? 'aviso não lido' : 'avisos não lidos'}</span>
          </span>
        )}
      </div>
    </Link>
  )
}
