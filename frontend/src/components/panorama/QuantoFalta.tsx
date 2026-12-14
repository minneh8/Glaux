import { motion } from 'motion/react'
import { AlertTriangle, BadgeCheck, Check, Info } from 'lucide-react'
import { MATERIA_CORES } from '../../lib/materiaColors'
import { useMotionPresets } from '../../lib/motion'
import { TONES } from '../../lib/tones'
import { fmtNota } from '../../utils/desempenho'
import { fmtProxima, type FaixaNecessaria, type LinhaFalta, type NotaNecessaria } from '../../utils/panorama'
import { cardSolido } from '../ui/estilos'

type FaixaComCalculo = Extract<FaixaNecessaria, 'tranquilo' | 'atencao' | 'dificil'>

const FAIXA: Record<FaixaComCalculo, { tone: 'verde' | 'ambar' | 'vermelho'; rotulo: string }> = {
  tranquilo: { tone: 'verde', rotulo: 'Tranquilo' },
  atencao: { tone: 'ambar', rotulo: 'Atenção' },
  dificil: { tone: 'vermelho', rotulo: 'Difícil' },
}

const cinza = 'text-sm font-medium text-slate-500 dark:text-slate-400'

/** O bloco mais importante: quanto cada matéria ainda precisa para fechar com a média de aprovação. */
export function QuantoFalta({ linhas, media }: { linhas: LinhaFalta[]; media: number }) {
  return (
    <section aria-labelledby="falta-titulo" className={`${cardSolido} p-5 sm:p-6`}>
      <div className="flex items-center gap-2">
        <h2 id="falta-titulo" className="text-base font-semibold text-slate-900 dark:text-white">
          Quanto falta para passar
        </h2>
        <span className="group relative inline-flex">
          <button
            type="button"
            aria-describedby="falta-explicacao"
            className="grid h-6 w-6 place-items-center rounded-full text-slate-500 transition-colors hover:text-slate-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500 dark:text-slate-400 dark:hover:text-slate-100"
          >
            <Info className="h-4 w-4" aria-hidden="true" />
            <span className="sr-only">Como é calculado</span>
          </button>
          <span
            id="falta-explicacao"
            role="tooltip"
            className="pointer-events-none absolute left-0 top-full z-20 mt-2 hidden w-64 max-w-[70vw] rounded-xl bg-slate-900 px-3 py-2 text-xs font-medium text-white shadow-lg group-focus-within:block group-hover:block dark:bg-slate-100 dark:text-slate-900"
          >
            Usa os pesos dos grupos de tarefas do Canvas quando o professor configurou; senão, todas as atividades valem o mesmo. Notas em 0 a 10.
            Mostra a média que você precisa no que falta para fechar com {fmtNota(media)} (média de aprovação, editável em Configurações). A média fica em aberto até o professor lançar a média final; antes disso, o número menor é só uma estimativa feita com as notas do Canvas, não a média oficial.
          </span>
        </span>
      </div>
      <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">Da matéria que mais precisa para a que menos precisa</p>
      <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400 md:hidden">
        Para fechar com {fmtNota(media)}: com base nas atividades lançadas no Canvas até agora
      </p>

      {/* Cabeçalho das colunas (desktop) */}
      <div
        className="mt-4 hidden grid-cols-[minmax(0,1.5fr)_5rem_minmax(0,1fr)_12.5rem_minmax(0,0.9fr)] gap-4 px-2 text-xs font-medium text-slate-500 dark:text-slate-400 md:grid"
        aria-hidden="true"
      >
        <span>Matéria</span>
        <span>Média</span>
        <span>Próxima avaliação</span>
        <span>
          Para fechar com {fmtNota(media)}
          <span className="block font-normal text-slate-500 dark:text-slate-400">Com base nas atividades lançadas no Canvas até agora</span>
        </span>
        <span>Até 10</span>
      </div>

      <ul className="mt-2 divide-y divide-slate-900/[0.06] dark:divide-white/[0.08]">
        {linhas.map((l, i) => (
          <li key={l.materia.id}>
            <Linha linha={l} index={i} media={media} />
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Célula "Para fechar com {média}", conforme a situação da matéria. */
function ParaFechar({ nota, id, media }: { nota: NotaNecessaria; id: string; media: number }) {
  switch (nota.faixa) {
    case 'garantido':
      return (
        <span className={`inline-flex items-center gap-1.5 text-sm font-semibold ${TONES.verde.text}`}>
          <Check className="h-4 w-4" aria-hidden="true" /> Já garantido
        </span>
      )
    case 'publicada': {
      const aprovado = (nota.mediaAtual ?? 0) >= media
      return (
        <span className={`inline-flex items-center gap-1.5 text-sm font-semibold ${TONES[aprovado ? 'verde' : 'vermelho'].text}`}>
          <BadgeCheck className="h-4 w-4" aria-hidden="true" /> Média final publicada
        </span>
      )
    }
    case 'sem-notas':
      return <span className={cinza}>Sem notas ainda</span>
    case 'so-media':
      return <span className={cinza}>Nada mais a avaliar</span>
    case 'impossivel':
      return (
        <span className="group relative inline-flex">
          <button
            type="button"
            aria-describedby={`impossivel-${id}`}
            className={`inline-flex items-center gap-1.5 rounded-md text-sm font-semibold ${TONES.vermelho.text} focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500`}
          >
            <AlertTriangle className="h-4 w-4" aria-hidden="true" /> Acima de 10 nas restantes
          </button>
          <span
            id={`impossivel-${id}`}
            role="tooltip"
            className="pointer-events-none absolute right-0 top-full z-20 mt-2 hidden w-64 max-w-[70vw] rounded-xl bg-slate-900 px-3 py-2 text-xs font-medium text-white shadow-lg group-focus-within:block group-hover:block dark:bg-slate-100 dark:text-slate-900"
          >
            Mesmo tirando 10 em tudo o que falta, a média final não chega a {fmtNota(media)}
            {nota.maximoPossivel !== null ? ` (máximo possível: ${fmtNota(nota.maximoPossivel)})` : ''}. Converse com o professor sobre
            recuperação.
          </span>
        </span>
      )
    default: {
      const faixa = FAIXA[nota.faixa]
      const tone = TONES[faixa.tone]
      return (
        <>
          <span className="whitespace-nowrap text-sm text-slate-700 dark:text-slate-300">
            Precisa de <strong className={`text-lg font-bold tabular-nums ${tone.text}`}>{nota.necessaria === null ? '—' : fmtNota(nota.necessaria)}</strong>
          </span>
          <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${tone.chip}`}>{faixa.rotulo}</span>
        </>
      )
    }
  }
}

function Linha({ linha, index, media: meta }: { linha: LinhaFalta; index: number; media: number }) {
  const { growBar } = useMotionPresets()
  const { materia, nota, proxima } = linha
  const media = nota.mediaAtual
  const toneMedia = media === null ? null : TONES[media >= meta + 1 ? 'verde' : media >= meta ? 'ambar' : 'vermelho']

  return (
    <div className="grid grid-cols-2 items-center gap-x-4 gap-y-2 px-2 py-3.5 md:grid-cols-[minmax(0,1.5fr)_5rem_minmax(0,1fr)_12.5rem_minmax(0,0.9fr)]">
      <div className="col-span-2 flex min-w-0 items-center gap-2.5 md:col-span-1">
        <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${MATERIA_CORES[materia.cor].strip}`} aria-hidden="true" />
        <span className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">{materia.nome}</span>
      </div>

      <p className="text-sm text-slate-700 dark:text-slate-300">
        <span className="text-xs text-slate-500 dark:text-slate-400 md:hidden">Média </span>
        {nota.publicada ? (
          <>
            <span className="font-semibold tabular-nums text-slate-900 dark:text-white">{fmtNota(nota.publicada.nota)}</span>
            <span className="block text-[11px] leading-tight text-slate-500 dark:text-slate-400">publicada pelo professor</span>
          </>
        ) : (
          <>
            <span className="font-semibold text-slate-500 dark:text-slate-400">Em aberto</span>
            {media !== null && (
              <span
                className="block text-[11px] leading-tight text-slate-500 dark:text-slate-400"
                title="Calculada pelo Glaux com as notas lançadas no Canvas. Não é a média oficial: ela só vale quando o professor publicar."
              >
                estimativa {fmtNota(media)} · não oficial
              </span>
            )}
          </>
        )}
      </p>

      <p className="truncate text-sm text-slate-700 dark:text-slate-300">
        {proxima ? fmtProxima(proxima) : <span className="text-slate-500 dark:text-slate-400">Nada agendado</span>}
      </p>

      <div className="col-span-2 flex items-center gap-2 md:col-span-1">
        <ParaFechar nota={nota} id={materia.id} media={meta} />
      </div>

      {/* Média atual até 10, com um marcador na média de aprovação */}
      <div className="col-span-2 md:col-span-1">
        <div
          className="relative h-2 rounded-full bg-slate-900/[0.07] dark:bg-white/10"
          role="img"
          aria-label={media === null ? 'Sem notas ainda' : `${nota.publicada ? 'Média publicada' : 'Estimativa não oficial'} ${fmtNota(media)} de 10; a linha marca ${fmtNota(meta)}`}
        >
          {media !== null && toneMedia && (
            <motion.div
              className={`h-full rounded-full ${toneMedia.bar} ${nota.publicada ? '' : 'opacity-50'}`}
              initial={{ width: 0 }}
              animate={{ width: `${media * 10}%` }}
              transition={growBar(index)}
            />
          )}
          <span className="absolute -top-1 bottom-[-4px] w-0.5 rounded-full bg-slate-700 dark:bg-slate-200" style={{ left: `${meta * 10}%` }} aria-hidden="true" />
        </div>
      </div>
    </div>
  )
}
