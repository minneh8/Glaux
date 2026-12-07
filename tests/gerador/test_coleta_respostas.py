"""Testes de scripts/coleta_respostas.py (sem rede, sem LLM), com CSVs falsos."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "coleta_respostas.py"


@pytest.fixture(scope="module")
def cr():
    spec = importlib.util.spec_from_file_location("coleta_respostas", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


QUESTAO = {
    "id": "tcp", "tipo": "dissertativa", "assunto": "TCP",
    "enunciado": "Por que o TCP é confiável?",
    "resposta_esperada": "Confirma com ACK e retransmite o que se perde.",
    "criterios": [{"descricao": "Diz que confirma com ACK", "peso": 2, "exemplos": []},
                  {"descricao": "Diz que retransmite", "peso": 1, "exemplos": ["reenvia"]}],
    "trecho_referencia": {"arquivo": "a.pdf", "pagina": 1, "pagina_fim": 1, "texto": "t"},
    "respostas": [{"id": "inventada_1", "texto": "x", "categoria": "correta"}],
}


@pytest.fixture
def fonte(tmp_path):
    caminho = tmp_path / "fonte.json"
    caminho.write_text(json.dumps({"questoes": [QUESTAO]}), encoding="utf-8")
    return caminho


def preencher(cr, caminho, coluna, valores):
    linhas = cr.ler_csv(caminho)
    for linha, valor in zip(linhas, valores, strict=False):
        linha.update(valor if isinstance(valor, dict) else {coluna: valor})
    cr.escrever_csv(caminho, list(linhas[0]), linhas, [])


def test_fluxo_completo(cr, tmp_path, fonte):
    questionario = tmp_path / "q.csv"
    assert cr.questionario(questionario, [fonte]) == 1
    texto = questionario.read_text(encoding="utf-8-sig")
    assert texto.startswith("# NÃO escreva seu nome") and "inventada" not in texto

    respostas = []
    for texto_aluno in ("Usa ACK e reenvia o que perde.", "Porque é rápido.", ""):
        arq = tmp_path / f"r{len(respostas)}.csv"
        cr.questionario(arq, [fonte])
        preencher(cr, arq, "resposta", [texto_aluno])
        respostas.append(arq)
    reais = tmp_path / "reais.json"
    assert cr.importar_respostas(respostas, [fonte], reais) == 2  # a vazia não entra
    assert cr.importar_respostas(respostas[:1], [fonte], reais) == 0  # repetida não duplica
    dados = json.loads(reais.read_text())
    assert [r["id"] for r in dados["questoes"][0]["respostas"]] == ["real_tcp_1", "real_tcp_2"]

    planilha = tmp_path / "c.csv"
    assert cr.planilha_correcao(planilha, reais) == 2
    assert "real_tcp" not in planilha.read_text(encoding="utf-8-sig")  # cega

    por_codigo = {cr.codigo("real_tcp_1"): ("A", "a", "correta"),
                  cr.codigo("real_tcp_2"): ("E", "x", "incorreta")}
    for corretor, ajuste in ((1, {}), (2, {"classe": "parcialmente correta"})):
        arq = tmp_path / f"corretor{corretor}.csv"
        linhas = cr.ler_csv(planilha)
        for linha in linhas:
            v1, v2, classe = por_codigo[linha["id"]]
            linha.update({"v1": v1, "v2": v2, "classe": classe})
            if linha["id"] == cr.codigo("real_tcp_2"):
                linha.update(ajuste)
        cr.escrever_csv(arq, list(linhas[0]), linhas, [])
        assert cr.importar_correcao(arq, corretor, reais) == 2

    resposta = json.loads(reais.read_text())["questoes"][0]["respostas"][1]
    assert resposta["rotulo"]["criterios"] == ["errado", "ausente"]
    assert resposta["rotulo"]["classificacao"] == "incorreta"
    assert resposta["rotulo_2"]["holistico"] == "parcialmente_correta"
    relatorio = cr.concordancia(reais)
    assert "Classe igual: 1/2" in relatorio and "Critérios iguais: 4/4" in relatorio


@pytest.mark.parametrize("texto", ["meu email é a.b@puc.edu.br", "CPF 123.456.789-09",
                                   "liga (19) 99876-5432", "RA: 2302012"])
def test_recusa_dado_pessoal(cr, tmp_path, fonte, texto):
    arq = tmp_path / "r.csv"
    cr.questionario(arq, [fonte])
    preencher(cr, arq, "resposta", [texto])
    with pytest.raises(ValueError, match="Nada foi importado"):
        cr.importar_respostas([arq], [fonte], tmp_path / "reais.json")
    assert not (tmp_path / "reais.json").exists()


@pytest.mark.parametrize("texto", ["O IP 192.168.0.1 usa a porta 443.", "IPv6 tem 128 bits."])
def test_texto_tecnico_nao_e_dado_pessoal(cr, texto):
    assert cr.dado_pessoal(texto) == []


def test_correcao_incompleta_nao_grava_nada(cr, tmp_path, fonte):
    arq = tmp_path / "r.csv"
    cr.questionario(arq, [fonte])
    preencher(cr, arq, "resposta", ["ACK"])
    reais = tmp_path / "reais.json"
    cr.importar_respostas([arq], [fonte], reais)
    planilha = tmp_path / "c.csv"
    cr.planilha_correcao(planilha, reais)
    preencher(cr, planilha, "v1", [{"v1": "A", "v2": "", "classe": "correta"}])
    with pytest.raises(ValueError, match="Nada foi gravado"):
        cr.importar_correcao(planilha, 1, reais)


def test_kappa_cohen(cr):
    assert cr.kappa_cohen([("a", "a"), ("b", "b")]) == 1.0
    assert cr.kappa_cohen([("a", "b"), ("b", "a")]) == -1.0


def test_questionario_com_as_fontes_reais(cr, tmp_path):
    assert cr.questionario(tmp_path / "q.csv") >= 20
