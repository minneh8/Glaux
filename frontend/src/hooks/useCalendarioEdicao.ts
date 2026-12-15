import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { EscopoEvento, StudyEvent } from '../types'
import { alterarEvento, criarEvento, desfazerEvento, excluirEvento, reprogramarEvento, textoDoErro, type DadosEvento } from '../services/api'
import { ehFixo, reprogramadoPara } from '../lib/reprogramacao'
import { opcoesEscopo, perguntarEscopo } from '../components/calendario/PerguntaEscopo'
import { useToast } from '../components/Toast'

/**
 * Edição dos eventos do calendário com atualização otimista: a tela muda na hora
 * e, se a API falhar, volta ao que era com um toast de erro. Cada ação bem-sucedida
 * mostra um toast com "Desfazer" (6 s). Depois de salvar, a página recarrega os
 * eventos (as telas abertas recebem o aviso de dados alterados).
 */
export function useCalendarioEdicao(servidor: StudyEvent[] | undefined) {
  const toast = useToast()
  const [otimista, setOtimista] = useState<StudyEvent[] | null>(null)
  // Chegou a lista nova do servidor: ela passa a valer.
  useEffect(() => setOtimista(null), [servidor])
  const eventos = useMemo(() => otimista ?? servidor ?? [], [otimista, servidor])
  const atual = useRef(eventos)
  atual.current = eventos

  const aplicar = useCallback((fn: (l: StudyEvent[]) => StudyEvent[]) => setOtimista(fn(atual.current)), [])
  const voltar = useCallback(() => setOtimista(null), [])

  const falhou = useCallback(
    (e: unknown) => {
      setOtimista(null)
      toast(`Não foi possível salvar. ${textoDoErro(e).titulo}`)
    },
    [toast],
  )

  const avisar = useCallback(
    (msg: string, token: string) =>
      toast(msg, { acao: { rotulo: 'Desfazer', fn: () => desfazerEvento(token).catch(falhou) } }),
    [toast, falhou],
  )

  const escopoDe = useCallback(async (ev: StudyEvent, acao: 'mover' | 'editar' | 'excluir'): Promise<EscopoEvento | null> => {
    if (!ev.recorrente) return 'ocorrencia'
    const rotina = ev.fonte === 'rotina'
    const titulos = {
      mover: rotina ? 'Mover esta aula' : 'Mover evento repetido',
      editar: rotina ? 'Alterar esta aula' : 'Alterar evento repetido',
      excluir: rotina ? 'Excluir esta aula' : 'Excluir evento repetido',
    }
    return perguntarEscopo({ titulo: titulos[acao], opcoes: opcoesEscopo(rotina, acao) })
  }, [])

  /** Mover (dia e horário) ou redimensionar (só o fim). */
  const mover = useCallback(
    async (ev: StudyEvent, inicio: Date, fim: Date, redimensionou = false) => {
      if (inicio.getTime() === ev.start.getTime() && fim.getTime() === ev.end.getTime()) return
      const fixo = ehFixo(ev)
      aplicar((l) => l.map((e) => (e.id !== ev.id ? e : fixo ? reprogramadoPara(e, inicio, fim) : { ...e, start: inicio, end: fim })))
      const escopo = await escopoDe(ev, 'mover')
      if (!escopo) return voltar()
      try {
        const { desfazer } = fixo
          ? await reprogramarEvento(ev.id, inicio, fim)
          : await alterarEvento(ev.id, redimensionou ? { escopo, fim } : { escopo, inicio, fim })
        avisar(redimensionou ? 'Duração alterada' : 'Evento movido', desfazer)
      } catch (e) {
        falhou(e)
      }
    },
    [aplicar, voltar, escopoDe, avisar, falhou],
  )

  const excluir = useCallback(
    async (ev: StudyEvent) => {
      const escopo = await escopoDe(ev, 'excluir')
      if (!escopo) return
      aplicar((l) =>
        l.filter((e) => {
          if (e.id === ev.id) return false
          if (!ev.serie || e.serie !== ev.serie) return true
          return escopo === 'ocorrencia' ? true : escopo === 'proximas' ? e.start < ev.start : false
        }),
      )
      try {
        const { desfazer } = await excluirEvento(ev.id, escopo)
        avisar('Evento excluído', desfazer)
      } catch (e) {
        falhou(e)
      }
    },
    [aplicar, escopoDe, avisar, falhou],
  )

  const criar = useCallback(
    async (dados: DadosEvento) => {
      const temp: StudyEvent = {
        id: `novo-${Date.now()}`,
        title: dados.titulo,
        subject: '',
        subjectName: '',
        materiaId: dados.materiaId ?? '',
        cor: null,
        type: dados.tipo,
        start: dados.inicio,
        end: dados.fim,
        description: dados.descricao ?? '',
        fonte: 'aluno',
        editavel: false, // até o servidor devolver o id de verdade
      }
      aplicar((l) => [...l, temp])
      try {
        const { desfazer } = await criarEvento(dados)
        avisar('Evento criado', desfazer)
        return true
      } catch (e) {
        falhou(e)
        return false
      }
    },
    [aplicar, avisar, falhou],
  )

  const editar = useCallback(
    async (ev: StudyEvent, dados: DadosEvento) => {
      const escopo = await escopoDe(ev, 'editar')
      if (!escopo) return false
      aplicar((l) =>
        l.map((e) => (e.id === ev.id ? { ...e, title: dados.titulo, type: dados.tipo, start: dados.inicio, end: dados.fim, description: dados.descricao ?? '' } : e)),
      )
      try {
        // Aula da rotina: o título vem da matéria e não há repetição própria para mudar.
        const mudanca =
          ev.fonte === 'rotina'
            ? { escopo, inicio: dados.inicio, fim: dados.fim, materiaId: dados.materiaId }
            : { escopo, ...dados, ...(ev.recorrente && escopo === 'ocorrencia' ? { repetirAte: undefined, materiaId: undefined, tipo: undefined } : {}) }
        const { desfazer } = await alterarEvento(ev.id, mudanca)
        avisar('Evento atualizado', desfazer)
        return true
      } catch (e) {
        falhou(e)
        return false
      }
    },
    [aplicar, escopoDe, avisar, falhou],
  )

  return { eventos, mover, excluir, criar, editar }
}
