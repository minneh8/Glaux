import DOMPurify from 'dompurify'

// HTML que vem do Canvas (anúncios dos professores). Fica só o que serve para ler:
// parágrafos, quebras, negrito/itálico, listas, links e títulos simples. Nada de
// script, estilo, iframe, imagem ou atributo de evento.
const TAGS = ['p', 'br', 'strong', 'b', 'em', 'i', 'u', 's', 'ul', 'ol', 'li', 'a', 'h1', 'h2', 'h3', 'h4', 'blockquote', 'span', 'div', 'hr']
const ATRIBUTOS = ['href', 'title', 'target', 'rel']

let configurado = false
function configurar() {
  if (configurado) return
  configurado = true
  // Links sempre abrem em outra aba, sem dar acesso à janela do Glaux.
  DOMPurify.addHook('afterSanitizeAttributes', (no) => {
    if (no.tagName === 'A') {
      no.setAttribute('target', '_blank')
      no.setAttribute('rel', 'noopener noreferrer')
    }
  })
}

/** HTML do Canvas pronto para `dangerouslySetInnerHTML` (links só http, https e mailto). */
export function sanitizarHtml(html: string): string {
  configurar()
  return DOMPurify.sanitize(html, {
    ALLOWED_TAGS: TAGS,
    ALLOWED_ATTR: ATRIBUTOS,
    ALLOWED_URI_REGEXP: /^(?:https?:|mailto:)/i,
  })
}
