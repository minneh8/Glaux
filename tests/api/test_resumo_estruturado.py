"""Resumo do Tutor estruturado: JSON do LLM validado, conversão do markdown antigo e títulos limpos."""

import json

import pytest

from api import resumo_estruturado as re_
from tests.api.conftest import CURSO

MID = str(CURSO)
FONTES = [{"arquivo": "Aula 01 - SQL.pdf", "pagina": 3, "pagina_fim": 4}]
TEXTO = "A aula tratou de SQL [Aula 01 - SQL.pdf, p.3]. Relatórios [Aula 01 - SQL.pdf, p.4]."


def _resposta(**campos) -> str:
    base = {
        "titulo": "📌 Junções em SQL",
        "visao_geral": "A aula apresenta junções [Aula 01 - SQL.pdf, p.3].",
        "conceitos": [{"termo": "JOIN", "explicacao": "Combina linhas de duas tabelas.", "fontes": [1, 99]}],
        "aplicacoes": [{"texto": "Relatórios que cruzam tabelas.", "fontes": [2]}],
        "pontos_atencao": [],
        "cai_em_prova": [{"texto": "Diferença entre INNER e LEFT JOIN.", "fontes": [1]}],
        "formulas": [{"latex": "R \\bowtie S", "descricao": "junção natural"}],
    }
    base.update(campos)
    return "Aqui está:\n```json\n" + json.dumps(base, ensure_ascii=False) + "\n```"


def _job(cliente, tema="sql"):
    r = cliente.post("/api/resumos", json={"materia_id": MID, "tema": tema})
    assert r.status_code == 202, r.text
    return cliente.get(f"/api/jobs/{r.json()['job_id']}").json()


# --- validação do JSON -------------------------------------------------------
def test_json_valido_vira_estrutura_com_fontes_conferidas():
    e = re_.validar_json(_resposta(), TEXTO, FONTES, "sql")
    assert e is not None
    assert e.titulo == "Junções em SQL"  # sem emoji
    assert e.visao_geral == "A aula apresenta junções."  # citação removida
    assert e.conceitos[0].fontes == [1]  # a fonte 99 não existe
    assert [(f.id, f.pagina) for f in e.fontes] == [(1, 3), (2, 4)]
    assert e.fontes[0].nome == "Aula 01 - SQL"  # nome já legível fica como está
    assert e.formulas[0].latex == "R \\bowtie S"


@pytest.mark.parametrize("resposta", ["", "não é json", "[1, 2]", '{"titulo": "x"}',
                                      _resposta(visao_geral=""),
                                      _resposta(conceitos=[], aplicacoes=[], cai_em_prova=[])])
def test_json_invalido_ou_vazio_e_recusado(resposta):
    assert re_.validar_json(resposta, TEXTO, FONTES, "sql") is None


# --- markdown antigo -----------------------------------------------------------
MARKDOWN_ANTIGO = """## Visão Geral da Aula
- A oficina mostra sensores com Arduino. [HLUSP-Sensores2018.pdf, p.1-1]

## Conceitos-Chave
- O medidor ultrassônico serve para um **SONAR**. [aula-5---sensor-25-04-2013b.pdf, p.29-29]
- **Buzzer**: emite som. [HLUSP-Sensores2018.pdf, p.12-12; aula-5---sensor-25-04-2013b.pdf, p.29-29]
- Elas podem ser reutilizadas. [HLUSP-Sensores2018.pdf, p.2]

## Pontos de Atenção
- Use resistor [10 kΩ] no pino. [HLUSP-Sensores2018.pdf, p.3]

## Fontes
- HLUSP-Sensores2018.pdf, p. 1
"""


def test_markdown_antigo_vira_estrutura():
    e = re_.de_markdown(MARKDOWN_ANTIGO, "Aula-5---sensor-25-04-2013b")
    assert e is not None
    assert e.titulo == "Aula 5 – sensor"
    assert e.visao_geral == "A oficina mostra sensores com Arduino."
    assert [c.termo for c in e.conceitos] == ["SONAR", "Buzzer", ""]
    assert e.conceitos[1].explicacao == "emite som."
    assert e.conceitos[1].fontes == [3, 2]  # duas citações no mesmo colchete
    # Colchete que não é citação fica no texto.
    assert e.pontos_atencao[0].texto == "Use resistor [10 kΩ] no pino."
    assert [f.nome for f in e.fontes][:2] == ["HLUSP Sensores2018", "aula 5 – sensor"]


def test_markdown_sem_secoes_nao_vira_estrutura():
    assert re_.de_markdown("Só um parágrafo solto.", "x") is None


@pytest.mark.parametrize("bruto, limpo", [
    ("Web-02-HTML01-Introducao ao HTML", "Introducao ao HTML"),
    ("Web-08-Javascript02-Funcoes_Strings_Outros_Conceitos", "Funcoes Strings Outros Conceitos"),
    ("Aula-5---sensor-25-04-2013b", "Aula 5 – sensor"),
    ("Tema: listas encadeadas", "Listas encadeadas"),
    ("montagem de sensor ultrassônico", "Montagem de sensor ultrassônico"),
    ("sql", "Sql"),
])
def test_titulos_limpos(bruto, limpo):
    assert re_.limpar_titulo(bruto) == limpo


# --- rota --------------------------------------------------------------------------
def test_gerar_resumo_salva_a_estrutura_do_llm(cliente, servicos):
    servicos.resposta_estruturar = _resposta()
    job = _job(cliente)
    assert job["estado"] == "ok"
    r = job["resultado"]
    assert r["titulo"] == "Junções em SQL"
    assert r["estrutura"]["cai_em_prova"][0]["texto"] == "Diferença entre INNER e LEFT JOIN."
    assert "## Conceitos-Chave" in r["conteudo"]  # o markdown continua salvo
    lido = cliente.get(f"/api/materias/{MID}/resumos").json()[0]
    assert lido["estrutura"] == r["estrutura"] and lido["titulo"] == "Junções em SQL"
    assert cliente.get(f"/api/materias/{MID}").json()["resumos"][0]["estrutura"]["titulo"] == "Junções em SQL"


def test_llm_com_json_ruim_usa_o_markdown(cliente, servicos):
    servicos.resposta_estruturar = "desculpe, não consegui"
    r = _job(cliente)["resultado"]
    assert r["titulo"] == "Sql"
    assert r["estrutura"]["conceitos"][0]["explicacao"] == "JOIN combina tabelas."
    assert r["estrutura"]["fontes"][0]["arquivo"] == "Aula 01 - SQL.pdf"


def test_falha_do_llm_ao_estruturar_nao_derruba_o_resumo(cliente, servicos):
    servicos.resposta_estruturar = RuntimeError("fora do ar")
    job = _job(cliente)
    assert job["estado"] == "ok"
    assert job["resultado"]["estrutura"] is not None
