"""performance_store no modo arquivo (CLI, Streamlit e API com SQLite): student_performance.json."""

import json

from src.performance_store import registrar_desempenho_simulado


def _arquivo(tmp_path) -> dict:
    return json.loads((tmp_path / "student_performance.json").read_text(encoding="utf-8"))


def test_um_simulado_media_igual_a_nota(tmp_path):
    r = registrar_desempenho_simulado(101, 7.5, ["JOIN"], processed_dir=str(tmp_path))
    assert r["quiz_count"] == 1 and r["generator_quiz_avg"] == 7.5 and r["weak_topics"] == ["JOIN"]
    assert _arquivo(tmp_path)["101"] == r


def test_dois_simulados_contam_dois_e_fazem_a_media(tmp_path):
    registrar_desempenho_simulado(101, 6.0, ["JOIN"], processed_dir=str(tmp_path))
    r = registrar_desempenho_simulado(101, 9.0, ["Índices", "JOIN"], processed_dir=str(tmp_path))
    assert r["quiz_count"] == 2 and r["generator_quiz_avg"] == 7.5
    assert r["weak_topics"] == ["Índices", "JOIN"]  # o mais recente na frente, sem repetir
    assert _arquivo(tmp_path)["101"]["quiz_count"] == 2


def test_cursos_separados_no_arquivo(tmp_path):
    registrar_desempenho_simulado(101, 4.0, processed_dir=str(tmp_path))
    registrar_desempenho_simulado(202, 10.0, processed_dir=str(tmp_path))
    dados = _arquivo(tmp_path)
    assert (dados["101"]["generator_quiz_avg"], dados["202"]["generator_quiz_avg"]) == (4.0, 10.0)
