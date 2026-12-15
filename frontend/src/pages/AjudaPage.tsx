import { useId, useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { ChevronDown } from 'lucide-react'
import type { CorMateria } from '../data/mock'
import { PageHeader } from '../components/PageHeader'
import { PassosToken } from '../components/canvas/PassosToken'
import { cardSolido } from '../components/ui/estilos'
import { MATERIA_CORES } from '../lib/materiaColors'
import { useMotionPresets } from '../lib/motion'
import { iniciais } from '../lib/texto'

/** Nesta ordem e com estes nomes. A cor de cada um vem da paleta das matérias. */
const EQUIPE: { nome: string; cor: CorMateria }[] = [
  { nome: 'Caio Peccinato', cor: 'azul' },
  { nome: 'Lucas Minneh', cor: 'teal' },
  { nome: 'Guilherme Leal da Silva', cor: 'violeta' },
  { nome: 'Douglas Barbosa', cor: 'coral' },
  { nome: 'João Antônio', cor: 'ambar' },
  { nome: 'Thiago Cosmo', cor: 'rosa' },
]

const PERGUNTAS: { pergunta: string; resposta: ReactNode }[] = [
  {
    pergunta: 'Como gero o token do Canvas?',
    resposta: (
      <>
        <PassosToken naAjuda />
        <p className="mt-3">
          O token dá acesso à sua conta do Canvas como se fosse você: não compartilhe com ninguém. Você pode revogá-lo a qualquer momento
          no próprio Canvas (Configurações → Integrações aprovadas) ou excluí-lo em Configurações do Glaux.
        </p>
      </>
    ),
  },
  {
    pergunta: 'Como sincronizo o Canvas?',
    resposta: (
      <p>
        No Início, clique em <strong>Sincronizar Canvas</strong> para buscar tudo, ou no ícone de atualizar ao lado de uma matéria (card
        Matérias) para buscar só ela. O Glaux traz materiais, tarefas, notas e avisos novos; as matérias com novidades ganham um número na
        grade e no menu.
      </p>
    ),
  },
  {
    pergunta: 'O que cada agente faz?',
    resposta: (
      <ul className="list-disc space-y-1.5 pl-5">
        <li>
          <strong>Canvas</strong>: lê suas matérias, materiais, tarefas, notas e avisos do Canvas e organiza prazos e provas no calendário.
        </li>
        <li>
          <strong>Tutor</strong>: gera resumos a partir dos materiais das aulas, com os conceitos principais e exemplos.
        </li>
        <li>
          <strong>Gerador</strong>: cria questões de múltipla escolha e dissertativas sobre um tópico e corrige suas respostas, mostrando o
          que revisar.
        </li>
      </ul>
    ),
  },
  {
    pergunta: 'O que acontece quando arrasto um prazo do Canvas?',
    resposta: (
      <p>
        Só o card muda de lugar no seu calendário, com um ícone de reprogramado: nada é alterado no Canvas. Os avisos, o card &ldquo;Sua
        semana&rdquo; e o Desempenho continuam usando o prazo do professor. Clique no card para ver o prazo real e voltar para a data
        original. Aulas do seu horário, blocos de estudo, eventos pessoais e provas que você mesmo cadastrou também podem ser editados e
        excluídos.
      </p>
    ),
  },
  {
    pergunta: 'Como mudo a média de aprovação?',
    resposta: (
      <p>
        Em <strong>Configurações → Perfil e rotina → Média de aprovação</strong>, use os botões − e + (de 0,5 em 0,5) ou digite o valor.
        Ela é usada em &ldquo;Quanto falta para passar&rdquo;, nos gráficos e nos alertas do Desempenho.
      </p>
    ),
  },
]

export function AjudaPage() {
  const { staggerList } = useMotionPresets()
  return (
    <>
      <PageHeader title="Ajuda" subtitle="Quem fez o Glaux e perguntas frequentes" />
      <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-6 sm:px-6">
        <div className="mx-auto flex max-w-3xl flex-col gap-6">
          <section aria-labelledby="equipe-titulo" className={`${cardSolido} p-5 sm:p-6`}>
            <h2 id="equipe-titulo" className="text-base font-semibold text-slate-900 dark:text-white">
              Quem fez o Glaux
            </h2>
            <motion.ul
              variants={staggerList.container}
              initial="hidden"
              animate="show"
              className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3"
            >
              {EQUIPE.map((p) => (
                <motion.li
                  key={p.nome}
                  variants={staggerList.item}
                  className="flex items-center gap-3 rounded-2xl bg-slate-900/[0.03] p-3 ring-1 ring-slate-900/5 dark:bg-white/[0.04] dark:ring-white/10"
                >
                  <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-full text-sm font-bold ${MATERIA_CORES[p.cor].solid}`} aria-hidden="true">
                    {iniciais(p.nome)}
                  </span>
                  <span className="min-w-0 text-sm font-semibold leading-snug text-slate-900 dark:text-slate-100">{p.nome}</span>
                </motion.li>
              ))}
            </motion.ul>
            <p className="mt-4 text-sm text-slate-600 dark:text-slate-400">
              Projeto do Challenge 2 — Agente Inteligente (Bem-Estar) · Residência em IA · PUC-Campinas
            </p>
          </section>

          <section aria-labelledby="faq-titulo" className={`${cardSolido} px-5 pt-4 sm:px-6`}>
            <h2 id="faq-titulo" className="text-base font-semibold text-slate-900 dark:text-white">
              Perguntas frequentes
            </h2>
            <div className="divide-y divide-slate-900/[0.06] pb-2 dark:divide-white/[0.08]">
              {PERGUNTAS.map((p) => (
                <Pergunta key={p.pergunta} pergunta={p.pergunta}>
                  {p.resposta}
                </Pergunta>
              ))}
            </div>
          </section>
        </div>
      </div>
    </>
  )
}

function Pergunta({ pergunta, children }: { pergunta: string; children: ReactNode }) {
  const [aberta, setAberta] = useState(false)
  const { collapse } = useMotionPresets()
  const id = useId()
  return (
    <div className="py-1">
      <h3>
        <button
          type="button"
          onClick={() => setAberta((v) => !v)}
          aria-expanded={aberta}
          aria-controls={`${id}-resp`}
          className="flex w-full items-center justify-between gap-4 rounded-xl py-3 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-500"
        >
          <span className="rotulo">{pergunta}</span>
          <ChevronDown
            className={`h-4 w-4 shrink-0 text-slate-500 transition-transform duration-200 dark:text-slate-400 ${aberta ? 'rotate-180' : ''}`}
            aria-hidden="true"
          />
        </button>
      </h3>
      <AnimatePresence initial={false}>
        {aberta && (
          <motion.div key="resp" id={`${id}-resp`} variants={collapse} initial="closed" animate="open" exit="closed" className="overflow-hidden">
            <div className="pb-4 text-sm leading-relaxed text-slate-700 dark:text-slate-300">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
