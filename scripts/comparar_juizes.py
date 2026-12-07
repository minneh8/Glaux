"""Compara dois juízes da correção no mesmo conjunto, sem chamar o LLM.

Uso (a partir da raiz do projeto):
    python scripts/comparar_juizes.py A.json B.json [--nomes 20b 120b]
        [--dataset avaliacao/correcao_dataset_dev.json] [--saida relatorio.md]

A.json e B.json são checkpoints de scripts/avaliar_correcao.py (--checkpoint).
O alvo é o rótulo do conjunto (rotulo.holistico e rotulo.classificacao, lidos
do --dataset), e não o que ficou gravado no checkpoint: assim a comparação
acompanha rótulos revistos depois da rodada.

Só entram as respostas que os dois juízes corrigiram (ordem do conjunto).
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.agente_gerador.correcao import CREDITO  # noqa: E402

CLASSES = ("incorreta", "parcialmente_incorreta", "parcialmente_correta", "correta")
DATASET = RAIZ / "avaliacao" / "correcao_dataset_dev.json"


def _modulo(nome: str):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / "scripts" / f"{nome}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


_cmp = _modulo("comparar_limiares")
teste_do_sinal = _cmp.teste_do_sinal
kappa_quadratico = _cmp.cal.kappa_quadratico


def carregar_rotulos(caminho: Path) -> dict[str, dict]:
    """id -> pesos, vereditos humanos, holístico e classe pela regra."""
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    return {
        r["id"]: {
            "pesos": [c["peso"] for c in q["criterios"]],
            "crit": r["rotulo"]["criterios"],
            "holistico": r["rotulo"]["holistico"],
            "regra": r["rotulo"]["classificacao"],
        }
        for q in dados["questoes"]
        for r in q["respostas"]
    }


def carregar_juiz(caminho: Path) -> dict:
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    return {
        "linhas": {linha["id"]: linha for linha in dados["linhas"]},
        "contagem": dados.get("contagem", {}),
    }


def medir(linhas: list[dict], rotulos: dict[str, dict]) -> dict:
    """Métricas de um juiz nas respostas dadas."""
    m = {"n": len(linhas), "holistico": 0, "regra": 0, "acima": 0, "abaixo": 0,
         "incorretas_aprovadas": 0, "crit_iguais": 0, "crit_total": 0, "brando": 0,
         "rigido": 0, "baixa": 0, "erros": 0, "erros_pegos": 0, "segundos": 0.0}
    pares = []
    for linha in linhas:
        r = rotulos[linha["id"]]
        juiz, alvo = linha["juiz"], r["holistico"]
        pares.append((alvo, juiz))
        m["holistico"] += juiz == alvo
        m["regra"] += juiz == r["regra"]
        m["baixa"] += bool(linha["baixa"])
        m["segundos"] += linha.get("segundos") or 0.0
        if juiz != alvo:
            m["erros"] += 1
            m["erros_pegos"] += bool(linha["baixa"])
            if CLASSES.index(juiz) > CLASSES.index(alvo):
                m["acima"] += 1
            else:
                m["abaixo"] += 1
            if alvo == "incorreta":
                m["incorretas_aprovadas"] += 1
        for humano, dado in zip(r["crit"], linha["crit_juiz"], strict=True):
            m["crit_total"] += 1
            if humano == dado:
                m["crit_iguais"] += 1
            elif CREDITO[dado] > CREDITO[humano]:
                m["brando"] += 1
            elif CREDITO[dado] < CREDITO[humano]:
                m["rigido"] += 1
    m["kappa"] = kappa_quadratico(pares) if pares else 1.0
    return m


def comparar(a: dict, b: dict, rotulos: dict[str, dict]) -> dict:
    ids = [i for i in rotulos if i in a["linhas"] and i in b["linhas"]]
    la = [a["linhas"][i] for i in ids]
    lb = [b["linhas"][i] for i in ids]
    pares = list(zip(la, lb, strict=True))
    so_a = sum(x["juiz"] == rotulos[x["id"]]["holistico"] != y["juiz"] for x, y in pares)
    so_b = sum(y["juiz"] == rotulos[y["id"]]["holistico"] != x["juiz"] for x, y in pares)
    discordam = [
        (i, rotulos[i]["holistico"], x["juiz"], y["juiz"])
        for i, x, y in zip(ids, la, lb, strict=True)
        if x["juiz"] != y["juiz"]
    ]
    return {
        "ids": ids,
        "a": medir(la, rotulos),
        "b": medir(lb, rotulos),
        "so_a": so_a,
        "so_b": so_b,
        "p": teste_do_sinal(so_a, so_b),
        "discordam": discordam,
    }


def _pct(parte: float, todo: float) -> str:
    return f"{parte}/{todo} ({100 * parte / todo:.0f}%)" if todo else "-"


def relatorio(r: dict, nomes: tuple[str, str], contagens: tuple[dict, dict]) -> str:
    a, b = r["a"], r["b"]
    na, nb = nomes
    n = len(r["ids"])
    linhas = [
        f"# Juízes da correção: {na} × {nb}",
        "",
        f"{n} respostas corrigidas pelos dois. Alvo: rótulos atuais do conjunto.",
        "",
        f"| | {na} | {nb} |",
        "|---|---|---|",
        f"| Acertos contra o holístico | {_pct(a['holistico'], n)} | {_pct(b['holistico'], n)} |",
        f"| Acertos contra a regra (vereditos humanos) | {_pct(a['regra'], n)} "
        f"| {_pct(b['regra'], n)} |",
        f"| Kappa ponderado quadrático (holístico) | {a['kappa']:.2f} | {b['kappa']:.2f} |",
        f"| Incorretas aprovadas | {a['incorretas_aprovadas']} | {b['incorretas_aprovadas']} |",
        f"| Erros para cima / para baixo | {a['acima']} / {a['abaixo']} "
        f"| {b['acima']} / {b['abaixo']} |",
        f"| Critérios iguais ao humano | {_pct(a['crit_iguais'], a['crit_total'])} "
        f"| {_pct(b['crit_iguais'], b['crit_total'])} |",
        f"| Critérios mais brandos / mais rígidos | {a['brando']} / {a['rigido']} "
        f"| {b['brando']} / {b['rigido']} |",
        f"| Correções com baixa confiança | {_pct(a['baixa'], n)} | {_pct(b['baixa'], n)} |",
        f"| Erros sinalizados | {_pct(a['erros_pegos'], a['erros'])} "
        f"| {_pct(b['erros_pegos'], b['erros'])} |",
        f"| Chamadas / esperas por 429 | {contagens[0].get('chamadas', '-')} / "
        f"{contagens[0].get('esperas_429', '-')} | {contagens[1].get('chamadas', '-')} / "
        f"{contagens[1].get('esperas_429', '-')} |",
        "",
        f"Só {na} acerta: {r['so_a']}. Só {nb} acerta: {r['so_b']}. "
        f"Teste do sinal: p = {r['p']:.2f}"
        + (" (diferença não significativa)." if r["p"] >= 0.05 else "."),
        "",
        f"## Respostas em que os juízes discordam ({len(r['discordam'])})",
        "",
        f"| resposta | holístico | {na} | {nb} |",
        "|---|---|---|---|",
    ]
    for i, alvo, ja, jb in r["discordam"]:
        marca_a = f"**{ja}**" if ja == alvo else ja
        marca_b = f"**{jb}**" if jb == alvo else jb
        linhas.append(f"| `{i}` | {alvo} | {marca_a} | {marca_b} |")
    return "\n".join(linhas) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("a", type=Path)
    parser.add_argument("b", type=Path)
    parser.add_argument("--nomes", nargs=2, default=None)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--saida", type=Path)
    args = parser.parse_args()
    nomes = tuple(args.nomes or (args.a.stem, args.b.stem))
    juiz_a, juiz_b = carregar_juiz(args.a), carregar_juiz(args.b)
    resultado = comparar(juiz_a, juiz_b, carregar_rotulos(args.dataset))
    texto = relatorio(resultado, nomes, (juiz_a["contagem"], juiz_b["contagem"]))
    if args.saida:
        args.saida.write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
