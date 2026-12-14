"""Interface web do Glaux (Streamlit).

Rodar a partir da raiz do projeto:

    streamlit run app/streamlit_app.py

A interface só conhece src/interface/acoes.py; os agentes (Canvas, Tutor,
Gerador) e o RAG ficam atrás dessa camada.
"""

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agente_canvas.service import CanvasAuthError, CanvasUnavailableError  # noqa: E402
from src.agente_gerador import historico  # noqa: E402
from src.agente_gerador.apresentacao import paginas  # noqa: E402
from src.interface import acoes  # noqa: E402

st.set_page_config(page_title="Glaux", page_icon="🦉", layout="wide")

NOMES_AGENTES = {"canvas": "Canvas", "tutor": "Tutor", "gerador": "Gerador"}


@st.cache_resource(show_spinner=False)
def carregar_modelo_embeddings():
    """Carrega o modelo E5 uma única vez (compartilhado entre as sessões)."""
    from src.rag.embeddings import carregar_modelo

    return carregar_modelo()


def garantir_modelo() -> None:
    """Garante o modelo carregado antes de qualquer busca no RAG."""
    with st.spinner("Carregando o modelo de embeddings (só na primeira vez)..."):
        carregar_modelo_embeddings()


def mensagem_erro(e: Exception) -> str:
    """Transforma exceções em mensagens amigáveis (sem stack trace)."""
    if isinstance(e, CanvasAuthError):
        return str(e)
    if isinstance(e, CanvasUnavailableError):
        return acoes.mensagem_canvas_off(e)
    return f"Não foi possível concluir: {e}"


def rodape_execucao(resultado: dict) -> None:
    """Rodapé com os agentes executados e o tempo de cada um."""
    partes = [
        f"{NOMES_AGENTES.get(a, a)} ({resultado['tempos'].get(a, 0):.1f}s)"
        for a in resultado["agentes"]
    ]
    if partes:
        st.caption(
            "Agentes executados: " + " → ".join(partes)
            + f" · total {resultado['tempo_total']:.1f}s"
        )


def barra_lateral() -> tuple[int | None, str | None]:
    st.sidebar.title("🦉 Glaux")

    if "nome_usuario" not in st.session_state:
        try:
            st.session_state.nome_usuario = acoes.autenticar()
        except Exception as e:
            st.session_state.nome_usuario = None
            st.session_state.erro_auth = mensagem_erro(e)
    if st.session_state.get("nome_usuario"):
        st.sidebar.success(f"Autenticado: {st.session_state.nome_usuario}")
    else:
        st.sidebar.error(st.session_state.get("erro_auth", "Não autenticado no Canvas."))

    st.sidebar.divider()

    if st.sidebar.button("Listar cursos do Canvas"):
        try:
            st.session_state.cursos_canvas = acoes.listar_cursos_canvas()
        except Exception as e:
            st.sidebar.error(mensagem_erro(e))

    nomes_canvas = {c["id"]: c["name"] for c in st.session_state.get("cursos_canvas", [])}
    ids = sorted(set(acoes.cursos_locais()) | set(nomes_canvas))

    if not ids:
        st.sidebar.info("Nenhum curso local. Use 'Listar cursos do Canvas' e sincronize.")
        return None, None

    def rotulo(cid: int) -> str:
        nome = nomes_canvas.get(cid)
        return f"{cid} — {nome}" if nome else f"{cid} — (disciplina local)"

    curso_id = st.sidebar.selectbox("Curso", ids, format_func=rotulo)
    curso_nome = nomes_canvas.get(curso_id)

    st.sidebar.divider()

    forcar = st.sidebar.checkbox(
        "Forçar varredura completa",
        help="Percorre todos os arquivos do Canvas, sem a parada antecipada.",
    )
    if st.sidebar.button("Sincronizar Canvas", type="primary"):
        with st.spinner("Sincronizando com o Canvas..."):
            st.session_state.ultima_sync = acoes.executar_acao(
                "SINCRONIZAR_CANVAS", curso_id, forcar=forcar, course_name=curso_nome
            )

    return curso_id, curso_nome


def mostrar_sincronizacao() -> None:
    res = st.session_state.get("ultima_sync")
    if not res:
        return
    st.subheader("Resultado da sincronização")
    if res["erro"]:
        st.error(res["erro"])
        rodape_execucao(res)
        return

    resumos = (res["resultados"].get("canvas") or {}).get("resumos", [])
    for r in resumos:
        st.markdown(f"**{r['curso']}** (curso {r['course_id']})")
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Novos", r["novos"])
        c2.metric("Atualizados", r["atualizados"])
        c3.metric("Migrados", r["migrados"])
        c4.metric("Pulados", r["pulados"])
        c5.metric("Pendentes LLM", r["pendentes_llm"])
        col_a, col_b = st.columns(2)
        col_a.write(f"Requisições ao Canvas: **{r['requisicoes']}**")
        tempo = res.get("tempo_sincronizacao")
        col_b.write(f"Tempo da sincronização: **{tempo:.1f}s**" if tempo is not None else "")
        if r["categorias"]:
            st.write("Por categoria: " + ", ".join(
                f"{cat}: {qtd}" for cat, qtd in r["categorias"].items()))
        if r.get("parou_em"):
            st.caption(f"Parada antecipada em: {r['parou_em']}")
    rodape_execucao(res)
    st.divider()


def aba_materiais(curso_id: int) -> None:
    materiais = acoes.carregar_materiais(curso_id)
    if not materiais:
        st.info("Nenhum material catalogado. Sincronize o Canvas primeiro.")
        return
    for categoria, arquivos in materiais.items():
        st.subheader(f"{categoria} ({len(arquivos)})")
        st.table([
            {
                "Arquivo": a["nome"],
                "Páginas": a["paginas"] if a["paginas"] is not None else "—",
                "Classificação": a["classificado_por"],
                "Origem": a["origem"],
            }
            for a in arquivos
        ])


def aba_resumo(curso_id: int, curso_nome: str | None) -> None:
    tema = st.text_input("Tema do resumo", key="tema_resumo",
                         placeholder="ex.: hipótese nula")
    if st.button("Gerar resumo", key="btn_resumo"):
        if not tema.strip():
            st.warning("Escreva um tema para gerar o resumo.")
            return
        garantir_modelo()
        with st.spinner("O Tutor está gerando o resumo..."):
            res = acoes.executar_acao("GERAR_RESUMO", curso_id, tema=tema,
                                      course_name=curso_nome)
        if res["erro"]:
            st.error(res["erro"])
        else:
            summaries = (res["resultados"].get("tutor") or {}).get("summaries", [])
            if not summaries:
                st.warning("O Tutor não retornou resumo. Verifique o índice do curso.")
            for s in summaries:
                st.markdown(f"### {s.get('topic_title', '')}")
                st.markdown(s.get("summary_text", ""))
                fontes = s.get("sources_used", [])
                if fontes:
                    st.markdown("**Fontes:**")
                    for f in fontes:
                        st.markdown(
                            f"- `{f['arquivo']}`, p.{f['pagina']}-{f['pagina_fim']}")
        rodape_execucao(res)


CORES_CLASSIFICACAO = {
    "correta": st.success,
    "parcialmente_correta": st.info,
    "parcialmente_incorreta": st.warning,
    "incorreta": st.error,
}


def mostrar_correcao(correcao: dict) -> None:
    """Classificação, nota, feedback e aviso de baixa confiança de uma resposta."""
    if correcao["status"] != "ok":
        st.warning(correcao["feedback"])
        return
    rotulo = acoes.ROTULOS_CLASSIFICACAO[correcao["classificacao"]]
    mostrar = CORES_CLASSIFICACAO[correcao["classificacao"]]
    mostrar(f"**{rotulo}** · nota {correcao['nota'] * 10:.1f} de 10")
    st.markdown(correcao["feedback"].replace("\n", "  \n"))


def responder_questao(curso_id: int, i: int, q: dict) -> None:
    """Campo de resposta, botão de correção e resultado de uma questão."""
    chave = f"{curso_id}_{i}"
    if q.get("tipo") == "multipla_escolha":
        alternativas = q.get("alternativas", {})
        resposta = st.radio(
            "Sua resposta", list(alternativas), index=None, key=f"resp_{chave}",
            format_func=lambda letra: f"{letra}) {alternativas[letra]}")
    else:
        resposta = st.text_area("Sua resposta", key=f"resp_{chave}", height=120)
    if st.button("Corrigir", key=f"btn_corr_{chave}"):
        if q.get("tipo") == "multipla_escolha" and not resposta:
            st.warning(acoes.MSG_LETRA_INVALIDA)
        else:
            with st.spinner("Corrigindo..."):
                resultado = acoes.corrigir_resposta(q, resposta or "")
            st.session_state.correcoes[chave] = resultado
            simulado_id = st.session_state.simulado_id.get(curso_id)
            if simulado_id:
                historico.registrar_correcao(curso_id, simulado_id, chave, resposta or "", resultado)
    resultado = st.session_state.correcoes.get(chave)
    if resultado:
        if resultado["erro"]:
            st.error(resultado["erro"])
        else:
            mostrar_correcao(resultado["correcao"])


DIFICULDADES = {"facil": "Fácil", "medio": "Médio", "dificil": "Difícil"}


def trocar_simulado(curso_id: int, questoes_novas: list[dict], tema: str,
                    dificuldade: str, revisao: bool = False) -> None:
    """Põe um simulado novo na tela e no histórico (se vier alguma questão)."""
    st.session_state.questoes[curso_id] = questoes_novas
    limpar_simulado_da_tela(curso_id)
    st.session_state.simulado_id.pop(curso_id, None)
    if questoes_novas:
        simulado = historico.novo_simulado(
            curso_id, tema, questoes_novas, dificuldade=dificuldade, revisao=revisao)
        st.session_state.simulado_id[curso_id] = simulado["id"]


def simulado_de_revisao(curso_id: int, curso_nome: str | None, quantidade: int,
                        dificuldade: str) -> None:
    """Botão que gera questões dos até 3 temas fracos de pior média."""
    if not st.button("Simulado de revisão", key="btn_revisao",
                     help="Questões dos temas em que sua média está abaixo de 8, "
                          "com foco nos assuntos que você errou."):
        return
    garantir_modelo()
    with st.spinner("O Gerador está montando a revisão..."):
        res = acoes.gerar_simulado_revisao(curso_id, quantidade, dificuldade,
                                           course_name=curso_nome)
    if res["erro"]:
        st.warning(res["erro"])
        return
    for falha in res["falhas"]:
        st.warning(f"Não consegui gerar questões de \"{falha['tema']}\": {falha['mensagem']}")
    if not res["questoes"]:
        return
    st.info("Revisão de: " + ", ".join(res["temas"]))
    trocar_simulado(curso_id, res["questoes"], "revisão: " + ", ".join(res["temas"]),
                    dificuldade, revisao=True)


def mostrar_cota() -> None:
    """Saldo de hoje da cota do Groq por modelo (estimativa deste computador)."""
    partes = [
        f"{modelo.split('/')[-1]}: {c['saldo'] // 1000} mil de {c['limite'] // 1000} mil tokens"
        for modelo, c in acoes.saldo_cota_groq().items()
    ]
    st.caption("Cota de hoje no Groq (estimativa deste computador; gerador 20b, "
               "corretor 120b com o 20b de reserva): " + " · ".join(partes))


def limpar_simulado_da_tela(curso_id: int) -> None:
    """Tira da sessão as correções e respostas do simulado anterior deste curso."""
    for chave in [c for c in st.session_state.correcoes if c.startswith(f"{curso_id}_")]:
        del st.session_state.correcoes[chave]
    for chave in [c for c in st.session_state if str(c).startswith(f"resp_{curso_id}_")]:
        del st.session_state[chave]
    st.session_state.desempenho_salvo.discard(curso_id)


def carregar_simulado_salvo(curso_id: int) -> None:
    """Põe na sessão o último simulado do curso, como estava (respostas e correções)."""
    simulado = historico.ultimo(curso_id)
    st.session_state.questoes[curso_id] = simulado["questoes"] if simulado else []
    if not simulado:
        return
    st.session_state.simulado_id[curso_id] = simulado["id"]
    st.session_state.correcoes.update(simulado.get("correcoes", {}))
    for chave, resposta in simulado.get("respostas", {}).items():
        st.session_state[f"resp_{chave}"] = resposta
    if simulado.get("salvo_para_tutor"):
        st.session_state.desempenho_salvo.add(curso_id)


def aba_questoes(curso_id: int, curso_nome: str | None) -> None:
    # As questões e as correções ficam em session_state: o Streamlit roda o script
    # de novo a cada clique, e sem isso elas sumiriam ao responder. Também ficam no
    # histórico (data/processed/simulados/), para sobreviver a recarregar a página.
    st.session_state.setdefault("questoes", {})
    st.session_state.setdefault("correcoes", {})
    st.session_state.setdefault("simulado_id", {})
    # Cursos cujo simulado atual já foi salvo para o Tutor (um registro por simulado).
    st.session_state.setdefault("desempenho_salvo", set())
    if curso_id not in st.session_state.questoes:
        carregar_simulado_salvo(curso_id)
    mostrar_cota()
    tema = st.text_input("Tema das questões", key="tema_quest",
                         placeholder="ex.: hipótese nula")
    quantidade = st.number_input("Quantidade", min_value=1, max_value=10, value=3, step=1)
    dificuldade = st.selectbox(
        "Dificuldade", list(DIFICULDADES), index=1, key="dificuldade_quest",
        format_func=DIFICULDADES.get,
        help="Fácil: lembrar o conceito. Médio: aplicar. Difícil: analisar e comparar.")
    if st.button("Gerar questões", key="btn_quest"):
        if not tema.strip():
            st.warning("Escreva um tema para gerar as questões.")
            return
        garantir_modelo()
        with st.spinner("O Gerador está montando as questões (se o Groq pedir espera, "
                        "pode levar alguns minutos)..."):
            res = acoes.executar_acao("GERAR_QUESTOES", curso_id, tema=tema,
                                      quantidade=int(quantidade), course_name=curso_nome,
                                      dificuldade=dificuldade)
        if res["erro"]:
            st.error(res["erro"])
            return
        gerador = res["resultados"].get("gerador") or {}
        if gerador.get("status") != "ok":
            st.warning(gerador.get("mensagem") or "Não foi possível gerar as questões.")
            for n, sugestao in enumerate(gerador.get("sugestoes") or [], start=1):
                # on_click roda antes do próximo desenho: só assim dá para trocar o
                # valor do campo do tema (depois do widget criado, o Streamlit recusa).
                st.button(f"Usar: {sugestao}", key=f"btn_sugestao_{n}",
                          on_click=st.session_state.update, kwargs={"tema_quest": sugestao})
        elif gerador.get("mensagem"):
            st.warning(gerador["mensagem"])  # vieram menos questões que o pedido
        trocar_simulado(curso_id, gerador.get("questoes", []), tema.strip(), dificuldade)
        rodape_execucao(res)

    simulado_de_revisao(curso_id, curso_nome, int(quantidade), dificuldade)

    questoes = st.session_state.questoes.get(curso_id, [])
    for i, q in enumerate(questoes, start=1):
        st.markdown(f"**Questão {i} ({q.get('assunto', '')})**")
        st.markdown(q.get("enunciado", ""))
        if q.get("aviso"):
            st.warning(q["aviso"])
        responder_questao(curso_id, i, q)
        ref = q.get("trecho_referencia", {})
        if ref:
            inicio = ref.get("pagina")
            st.caption(f"Fonte: {ref.get('arquivo')}, "
                       f"{paginas(inicio, ref.get('pagina_fim') or inicio)}")
        st.divider()

    if questoes:
        salvar_desempenho(curso_id, questoes)


MSG_DESEMPENHO_JA_SALVO = (
    "O desempenho deste simulado já foi salvo. Gere novas questões para outro simulado."
)


def salvar_desempenho(curso_id: int, questoes: list[dict]) -> None:
    """Manda ao Tutor as questões já corrigidas (nota de 0 a 10 e tópicos a revisar).

    Cada simulado é salvo uma vez só: cada gravação conta como um simulado novo na
    média do Tutor, e um segundo clique contaria o mesmo simulado de novo.
    """
    if not st.button("Salvar desempenho para o Tutor", key=f"btn_corrigir_{curso_id}",
                     type="primary"):
        return
    if curso_id in st.session_state.desempenho_salvo:
        st.warning(MSG_DESEMPENHO_JA_SALVO)
        return
    respostas = acoes.respostas_para_o_tutor(
        curso_id, questoes, st.session_state.correcoes, st.session_state)
    if not respostas:
        st.warning("Corrija pelo menos uma questão antes de salvar.")
        return
    resultado = acoes.corrigir_simulado(curso_id, questoes, respostas)
    if resultado["nota"] is None:
        return
    st.session_state.desempenho_salvo.add(curso_id)
    simulado_id = st.session_state.simulado_id.get(curso_id)
    if simulado_id:
        historico.atualizar(curso_id, simulado_id, salvo_para_tutor=True)
    st.success(
        f"Nota obtida: **{resultado['nota']:.1f} / 10.0** "
        f"({resultado['acertos']:g} de {resultado['total']} pontos; dissertativa parcial "
        "vale parte do ponto). "
        "Desempenho salvo para o Agente Tutor!")
    if resultado["topicos_errados"]:
        st.warning("Tópicos priorizados para revisão: "
                   + ", ".join(resultado["topicos_errados"]))

def aba_prazos(curso_id: int) -> None:
    prazos = acoes.carregar_prazos(curso_id)
    if not prazos:
        st.info("Nenhuma tarefa em assignments.json. Sincronize o Canvas primeiro.")
        return
    proximos = [p for p in prazos if p["proximo"]]
    if proximos:
        st.success(f"{len(proximos)} tarefa(s) nos próximos 7 dias.")
    for p in prazos:
        dias = p["days_remaining"]
        if p["proximo"]:
            rotulo_dias = f"⚠️ faltam {dias} dia(s)"
        elif dias is None:
            rotulo_dias = "sem data"
        elif dias < 0:
            rotulo_dias = f"vencida há {abs(dias)} dia(s)"
        else:
            rotulo_dias = f"faltam {dias} dia(s)"
        entregue = " · entregue" if p["submitted"] else ""
        data = p["due_at"] or "—"
        linha = f"**{p['nome']}** — {data} ({rotulo_dias}{entregue})"
        if p["proximo"]:
            st.warning(linha)
        else:
            st.markdown(linha)


def aba_plano_estudo(curso_id: int, curso_nome: str | None) -> None:
    st.markdown(
        "Informe quanto tempo você tem disponível hoje. O **Agente Tutor** cruzará "
        "suas notas no Canvas, os simulados do Agente Gerador e as datas de provas/tarefas "
        "para recomendar o que estudar primeiro."
    )
    col1, col2 = st.columns([2, 2])
    with col1:
        minutos = st.number_input(
            "Tempo disponível hoje (em minutos)",
            min_value=30,
            max_value=480,
            value=120,
            step=15,
            key="minutos_estudo",
        )
    with col2:
        escopo = st.radio(
            "Escopo do planejamento",
            ["Todas as disciplinas", "Apenas o curso selecionado"],
            horizontal=True,
            key="escopo_plano",
        )

    if st.button("Gerar Plano de Estudo", key="btn_plano_estudo", type="primary"):
        garantir_modelo()
        alvo = curso_id if escopo == "Apenas o curso selecionado" else None
        with st.spinner("Calculando prioridades e montando seu roteiro cronometrado..."):
            res = acoes.executar_acao(
                "PLANEJAR_ESTUDO",
                alvo,
                course_name=curso_nome if alvo else None,
                available_minutes=int(minutos),
            )
        if res["erro"]:
            st.error(res["erro"])
        else:
            tutor_out = res["resultados"].get("tutor") or {}
            plano = tutor_out.get("study_plan")
            if not plano or not plano.get("blocks"):
                st.warning("Não foi possível montar blocos de estudo. Verifique os dados locais.")
            else:
                st.info(f"**Estratégia ({plano['total_available_minutes']} min):** {plano['general_advice']}")
                for bloco in plano["blocks"]:
                    with st.container(border=True):
                        c_tit, c_tempo = st.columns([3, 1])
                        c_tit.markdown(f"### {bloco['course_name']}")
                        c_tempo.metric(
                            "Tempo Alocado",
                            f"{bloco['allocated_minutes']} min",
                            f"Score {bloco['priority_score']}",
                        )
                        st.markdown(f"**Motivo da prioridade:** {bloco['reason']}")
                        if bloco.get("topics_to_focus"):
                            st.markdown("**Tópicos prioritários:** " + ", ".join(bloco["topics_to_focus"]))
                        st.markdown("**Roteiro recomendado:**")
                        st.markdown(bloco.get("study_action", ""))
                        fontes = bloco.get("sources_used", [])
                        if fontes:
                            st.caption(
                                "Fontes: "
                                + ", ".join(
                                    f"{f['arquivo']} (p.{f['pagina']}-{f['pagina_fim']})" for f in fontes
                                )
                            )
        rodape_execucao(res)


def main() -> None:
    curso_id, curso_nome = barra_lateral()
    st.title("Glaux — assistente de estudos")

    if curso_id is None:
        st.info("Selecione um curso na barra lateral para começar.")
        return

    mostrar_sincronizacao()

    aba_mat, aba_res, aba_quest, aba_praz, aba_plano = st.tabs(
        ["Materiais", "Resumo", "Questões", "Prazos", "Plano de Estudo"]
    )
    with aba_mat:
        aba_materiais(curso_id)
    with aba_res:
        aba_resumo(curso_id, curso_nome)
    with aba_quest:
        aba_questoes(curso_id, curso_nome)
    with aba_praz:
        aba_prazos(curso_id)
    with aba_plano:
        aba_plano_estudo(curso_id, curso_nome)


if __name__ == "__main__":
    main()