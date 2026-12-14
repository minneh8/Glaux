import type { EstruturaResumo, Materia, Resumo } from '../data/mock'

/** Texto sem marcação (negrito, código). */
export const semMarcacao = (t: string) => t.replace(/\*\*(.+?)\*\*/g, '$1').replace(/`([^`]+)`/g, '$1')

/** Prévia do card: o começo da visão geral (ou o primeiro parágrafo do markdown antigo). */
export function previaResumo(r: Resumo) {
  if (r.estrutura) return semMarcacao(r.estrutura.visao_geral)
  const linha = r.conteudo.split('\n').find((l) => l.trim() && !l.trim().startsWith('#')) ?? ''
  return semMarcacao(linha.replace(/^\s*-\s+/, '').replace(/\s*\[[^\]]+,\s*p\.[^\]]*\]/g, ''))
}

function textos(e: EstruturaResumo): string[] {
  return [
    e.visao_geral,
    ...e.conceitos.flatMap((c) => [c.termo, c.explicacao]),
    ...[...e.aplicacoes, ...e.pontos_atencao, ...e.cai_em_prova].map((i) => i.texto),
    ...e.formulas.map((f) => f.descricao),
  ]
}

/** Minutos de leitura (~200 palavras por minuto, mínimo 1). */
export function minutosLeitura(r: Resumo) {
  const corpo = r.estrutura ? textos(r.estrutura).join(' ') : r.conteudo
  return Math.max(1, Math.round(corpo.split(/\s+/).filter(Boolean).length / 200))
}

/** Markdown limpo para "Copiar": sem marcadores de citação nem negrito. */
export function markdownLimpo(r: Resumo, materia?: Materia) {
  const e = r.estrutura
  const cab = [`# ${r.titulo}`, ...(materia ? [materia.nome] : []), '']
  if (!e) {
    const corpo = r.conteudo.replace(/\s*\[[^\]]+,\s*p\.[^\]]*\]/g, '').replace(/\*\*/g, '')
    return [...cab, corpo].join('\n')
  }
  const l = [...cab, '## Visão geral', semMarcacao(e.visao_geral)]
  const lista = (titulo: string, itens: string[]) => {
    if (itens.length) l.push('', `## ${titulo}`, ...itens.map((t) => `- ${semMarcacao(t)}`))
  }
  lista('Conceitos-chave', e.conceitos.map((c) => (c.termo ? `${c.termo}: ${c.explicacao}` : c.explicacao)))
  lista('Aplicações', e.aplicacoes.map((i) => i.texto))
  lista('Fórmulas', e.formulas.map((f) => `$${f.latex}$${f.descricao ? ` — ${f.descricao}` : ''}`))
  lista('Pontos de atenção', e.pontos_atencao.map((i) => i.texto))
  lista('Cai em prova', e.cai_em_prova.map((i) => i.texto))
  lista('Fontes', e.fontes.map((f) => `${f.nome}${f.pagina ? `, p. ${f.pagina}` : ''}`))
  return l.join('\n')
}
