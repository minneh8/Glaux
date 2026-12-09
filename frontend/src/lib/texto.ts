// Formatação de nomes vindos do Canvas (o backend já formata; aqui é a garantia no front).

const PARTICULAS = new Set(['de', 'da', 'do', 'das', 'dos', 'e', 'di', 'du', 'del', 'van', 'von'])

const capitalizar = (p: string) =>
  p
    .toLocaleLowerCase('pt-BR')
    .split('-')
    .map((s) => s.charAt(0).toLocaleUpperCase('pt-BR') + s.slice(1))
    .join('-')

/**
 * "CAIO PECCINATO" → "Caio Peccinato"; "SÍLVIA CRISTINA DE MATOS SOARES" → "Sílvia Cristina de Matos Soares".
 * Nomes que já misturam maiúsculas e minúsculas ("Ana McDonald") ficam como estão.
 */
export function formatarNome(nome: string | null | undefined): string {
  const texto = (nome ?? '').trim().replace(/\s+/g, ' ')
  const letras = texto.replace(/[^\p{L}]/gu, '')
  const temMaiuscula = letras !== letras.toLocaleLowerCase('pt-BR')
  const temMinuscula = letras !== letras.toLocaleUpperCase('pt-BR')
  if (!letras || (temMaiuscula && temMinuscula)) return texto
  return texto
    .split(' ')
    .map((p, i) => (i > 0 && PARTICULAS.has(p.toLocaleLowerCase('pt-BR')) ? p.toLocaleLowerCase('pt-BR') : capitalizar(p)))
    .join(' ')
}

/** Iniciais para o avatar: primeira e última palavra que não seja partícula ("Caio Peccinato" → "CP"). */
export function iniciais(nome: string): string {
  const partes = formatarNome(nome)
    .split(' ')
    .filter((p) => p && !PARTICULAS.has(p.toLocaleLowerCase('pt-BR')))
  const primeira = partes[0]?.[0] ?? ''
  const ultima = partes.length > 1 ? partes[partes.length - 1][0] : ''
  return (primeira + ultima).toLocaleUpperCase('pt-BR')
}

/** A silhueta padrão do Canvas não é foto: o avatar mostra as iniciais. */
export const ehFotoReal = (url?: string | null): url is string =>
  !!url && !url.includes('/images/messages/avatar') && !url.includes('avatar-50.png')
