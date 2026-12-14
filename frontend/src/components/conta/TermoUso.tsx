import type { ReactNode } from 'react'
import { CenterModal } from '../ui/CenterModal'
import { botaoPrincipal } from '../ui/estilos'

const SECOES: { titulo: string; texto: ReactNode }[] = [
  {
    titulo: 'Quais dados',
    texto:
      'Os dados do seu cadastro (nome, e-mail, curso e semestre); suas matérias, materiais, tarefas, notas e avisos do Canvas; e as respostas que você der nos exercícios.',
  },
  {
    titulo: 'Para quê',
    texto: 'Para organizar seus estudos, gerar resumos e questões e mostrar indicadores do seu desempenho.',
  },
  {
    titulo: 'Processamento por IA',
    texto:
      'Trechos dos materiais das aulas e as suas respostas são enviados à API da Groq, que gera os resumos, as questões e as correções. Nada além disso sai do Glaux.',
  },
  {
    titulo: 'Armazenamento',
    texto:
      'Tudo fica no servidor do Glaux. O token do Canvas é guardado criptografado, e a senha é guardada só como hash (não dá para ler a sua senha a partir dele).',
  },
  {
    titulo: 'Compartilhamento',
    texto: 'Seus dados não são vendidos nem compartilhados para nenhum outro fim.',
  },
  {
    titulo: 'Seus direitos (LGPD)',
    texto:
      'Você pode acessar, corrigir e excluir seus dados, e revogar o token do Canvas a qualquer momento: em Configurações → Conta ou no próprio Canvas (Configurações → Integrações aprovadas).',
  },
  {
    titulo: 'Contato',
    texto: 'Os integrantes do projeto, listados na tela de Ajuda do Glaux.',
  },
  {
    titulo: 'Aviso',
    texto: 'O Glaux é um projeto acadêmico, sem vínculo oficial com a PUC-Campinas nem com a Instructure (empresa do Canvas).',
  },
]

export function TermoUso({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <CenterModal
      open={open}
      onClose={onClose}
      label="Termo de uso de dados"
      tamanho="lg"
      header={
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-accent-700 dark:text-accent-300">Glaux</p>
          <h2 className="mt-1 text-xl font-semibold text-slate-900 dark:text-white">Termo de uso de dados</h2>
        </div>
      }
      footer={
        <button type="button" onClick={onClose} className={`${botaoPrincipal} w-full justify-center`}>
          Entendi
        </button>
      }
    >
      <div className="space-y-4 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
        {SECOES.map((s) => (
          <p key={s.titulo}>
            <strong className="font-semibold text-slate-900 dark:text-white">{s.titulo}:</strong> {s.texto}
          </p>
        ))}
      </div>
    </CenterModal>
  )
}
