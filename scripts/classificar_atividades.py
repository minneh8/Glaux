"""Classifica os assignments do Canvas (tarefa | avaliacao | nota_consolidada) e mostra a tabela.

Uso (a partir da raiz do repositório):
    python scripts/classificar_atividades.py [--curso ID] [--atualizar] [--sem-llm] [--json SAIDA]

--atualizar  baixa de novo do Canvas só os metadados (curso, notas, anúncios e
             atividades.json com tipos de submissão e pesos dos grupos); não baixa PDFs.
--sem-llm    não pergunta à LLM pelos casos ambíguos (mostra o palpite das regras).

Usa o mesmo SQLite da API (data/glaux.db): o cache da LLM e os ajustes manuais valem
para os dois.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402

from api import config, dados  # noqa: E402
from api.db import abrir_banco  # noqa: E402

ROTULO = {"tarefa": "tarefa", "avaliacao": "avaliação", "componente_nota": "componente da nota",
          "nota_consolidada": "nota consolidada"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--curso", type=int)
    parser.add_argument("--atualizar", action="store_true")
    parser.add_argument("--sem-llm", action="store_true")
    parser.add_argument("--json", type=Path, help="grava a tabela também em JSON")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    load_dotenv(config.RAIZ_REPO / ".env")

    raw = config.dir_raw()
    banco = abrir_banco(config.caminho_db())
    ids = [c for c in dados.cursos(raw) if args.curso in (None, c)]

    if args.atualizar:
        from src.agente_canvas.service import CanvasService

        svc = CanvasService(raw_dir=str(raw), state_dir=str(config.dir_dados() / "canvas_state"))
        for cid in ids:
            print(f"Atualizando metadados do curso {cid}...", flush=True)
            print("   ", svc.salvar_extras_curso(cid), flush=True)

    if not args.sem_llm:
        from src.agente_canvas.classificar_atividades import classificar_llm

        for cid in ids:
            n = dados.resolver_ambiguas(cid, raw, banco, classificar_llm)
            if n:
                print(f"Curso {cid}: {n} ambíguo(s) enviados à LLM.", flush=True)

    linhas = []
    for cid in ids:
        materia = dados.nome_exibido(cid, raw)
        for a in dados.atividades(cid, raw, banco):
            envio = a.get("envio") or {}
            linhas.append({
                "course_id": cid, "materia": materia, "id": a.get("id"), "nome": a.get("nome"),
                "grupo": a.get("grupo"), "tipos": a.get("submission_types"), "pontos": a.get("points_possible"),
                "due_at": a.get("due_at"), "nota": envio.get("nota"), "categoria": a["categoria"],
                "confianca": a["confianca"], "motivo": a["motivo"], "origem": a["origem"],
                "ambigua": a["ambigua"],
            })

    print("\n| Matéria | Atividade | Categoria | Confiança | Origem | Motivo |")
    print("|---|---|---|---|---|---|")
    for l in linhas:
        nome = (l["nome"] or "").replace("|", "/").strip()
        print(f"| {l['materia']} | {nome} | {ROTULO[l['categoria']]} | {l['confianca']:.2f} | "
              f"{l['origem']}{' (ambígua)' if l['ambigua'] else ''} | {l['motivo'].replace('|', '/')} |")
    if args.json:
        args.json.write_text(json.dumps(linhas, ensure_ascii=False, indent=2), encoding="utf-8")
    banco.fechar()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
