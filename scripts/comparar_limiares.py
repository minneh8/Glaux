"""Compara trios de limiares das 4 classes, sem chamar o LLM.

Uso (a partir da raiz do projeto):
    python scripts/comparar_limiares.py [--trios 0.15,0.30,0.80 0.20,0.40,0.80 ...]
        [--datasets arq.json ...] [--rotulo holistico|holistico_2]
        [--juiz checkpoint.json ...] [--saida arquivo.md]
    python scripts/comparar_limiares.py --exportar-rotulagem planilha.csv
    python scripts/comparar_limiares.py --importar-rotulagem planilha.csv

Os trios só discordam nas respostas com nota em [0,15; 0,20) ou [0,30; 0,40).
Fora delas os três dão a mesma classe, então só essas respostas decidem a
comparação. O relatório lista cada uma e conta, para cada par de trios, quantas
vezes um acertou onde o outro errou; o teste do sinal (binomial exato) diz se a
diferença é maior que o acaso.

--juiz: usa os vereditos do juiz (campo crit_juiz do checkpoint gerado por
avaliar_correcao.py --checkpoint) no lugar dos humanos, para medir os limiares
como o sistema vai usá-los.

--exportar-rotulagem: planilha para um segundo rotulador, só com enunciado e
resposta (sem nota, critérios nem rótulo), em ordem embaralhada.
--importar-rotulagem: lê a planilha preenchida e grava rotulo.holistico_2.
"""

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import random
from itertools import combinations
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PASTA = RAIZ / "avaliacao"
DATASETS = [
    PASTA / "correcao_dataset_dev.json",
    PASTA / "correcao_dataset.json",
    PASTA / "correcao_dataset_limiares.json",
]
TRIOS = [(0.15, 0.30, 0.80), (0.20, 0.40, 0.80), (0.20, 0.35, 0.80)]

_spec = importlib.util.spec_from_file_location(
    "calibrar_limiares", RAIZ / "scripts" / "calibrar_limiares.py"
)
cal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cal)

CLASSES = cal.CLASSES
DEFINICOES = {
    "correta": "Responde o que foi pedido; pode faltar um detalhe secundário.",
    "parcialmente_correta": "A ideia central está certa, mas falta uma parte importante.",
    "parcialmente_incorreta": (
        "Acerta uma ideia importante, mas a ideia central falta ou está errada, "
        "ou afirma algo falso numa ideia importante."
    ),
    "incorreta": (
        "Nada do que foi pedido está certo (em branco, fora do tema, conceitos trocados), "
        "ou só acerta detalhes secundários."
    ),
}


def carregar(caminhos: list[Path], rotulo: str, juiz: dict[str, list[str]] | None) -> list[dict]:
    """Casos de todos os conjuntos. Sem o rótulo pedido ou sem veredito do juiz, fica de fora."""
    casos = []
    for caminho in caminhos:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        for q in dados["questoes"]:
            for r in q["respostas"]:
                alvo = r["rotulo"].get(rotulo)
                vereditos = juiz.get(r["id"]) if juiz is not None else r["rotulo"]["criterios"]
                if not alvo or not vereditos:
                    continue
                casos.append(
                    {
                        "id": r["id"],
                        "conjunto": caminho.stem,
                        "pesos": [c["peso"] for c in q["criterios"]],
                        "vereditos": vereditos,
                        "alvo": alvo,
                    }
                )
    return casos


def carregar_juiz(caminhos: list[Path]) -> dict[str, list[str]]:
    """id -> vereditos combinados do juiz, lidos de checkpoints de avaliar_correcao.py."""
    juiz = {}
    for caminho in caminhos:
        for linha in json.loads(caminho.read_text(encoding="utf-8"))["linhas"]:
            if linha.get("crit_juiz"):
                juiz[linha["id"]] = linha["crit_juiz"]
    return juiz


def classe(caso: dict, trio: tuple) -> str:
    return cal.classe(caso, trio, "atuais", cal.PORTA)


def teste_do_sinal(vitorias: int, derrotas: int) -> float:
    """p bilateral do teste do sinal: chance de um placar tão desigual se os trios empatam."""
    n = vitorias + derrotas
    if n == 0:
        return 1.0
    k = min(vitorias, derrotas)
    cauda = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * cauda)


def comparar(casos: list[dict], trios: list[tuple]) -> dict:
    classes = {t: [classe(c, t) for c in casos] for t in trios}
    resumo = {
        t: {
            "acertos": sum(p == c["alvo"] for p, c in zip(classes[t], casos, strict=True)),
            "kappa": cal.kappa_quadratico(
                [(c["alvo"], p) for p, c in zip(classes[t], casos, strict=True)]
            )
            if casos
            else float("nan"),
        }
        for t in trios
    }
    divergentes = [
        {"caso": c, "classes": {t: classes[t][i] for t in trios}}
        for i, c in enumerate(casos)
        if len({classes[t][i] for t in trios}) > 1
    ]
    pares = {}
    for a, b in combinations(trios, 2):
        v = sum(d["classes"][a] == d["caso"]["alvo"] != d["classes"][b] for d in divergentes)
        d_ = sum(d["classes"][b] == d["caso"]["alvo"] != d["classes"][a] for d in divergentes)
        pares[a, b] = (v, d_, teste_do_sinal(v, d_))
    return {"total": len(casos), "resumo": resumo, "divergentes": divergentes, "pares": pares}


def _fmt(trio: tuple) -> str:
    return " / ".join(f"{x:.2f}".replace(".", ",") for x in trio)


def relatorio(casos: list[dict], trios: list[tuple], rotulo: str, fonte: str) -> str:
    saida = [
        "# Comparação de limiares (sem LLM)",
        "",
        f"Vereditos: {fonte}. Alvo: `rotulo.{rotulo}`. {len(casos)} respostas.",
        "",
        "| conjunto | respostas | " + " | ".join(_fmt(t) for t in trios) + " |",
        "|---|---|" + "---|" * len(trios),
    ]
    grupos = {"todos": casos} | {
        nome: [c for c in casos if c["conjunto"] == nome]
        for nome in sorted({c["conjunto"] for c in casos})
    }
    for nome, grupo in grupos.items():
        r = comparar(grupo, trios)["resumo"]
        saida.append(
            f"| {nome} | {len(grupo)} | "
            + " | ".join(f"{r[t]['acertos']} (kq {r[t]['kappa']:.2f})" for t in trios)
            + " |"
        )
    geral = comparar(casos, trios)
    saida += ["", f"## Respostas em que os trios discordam ({len(geral['divergentes'])})", ""]
    saida += ["| resposta | nota | alvo | " + " | ".join(_fmt(t) for t in trios) + " |"]
    saida += ["|---|---|---|" + "---|" * len(trios)]
    for d in geral["divergentes"]:
        c = d["caso"]
        nota = cal.nota(c["pesos"], c["vereditos"])
        marcas = [
            ("**" + d["classes"][t] + "**") if d["classes"][t] == c["alvo"] else d["classes"][t]
            for t in trios
        ]
        saida.append(f"| `{c['id']}` | {nota:.2f} | {c['alvo']} | " + " | ".join(marcas) + " |")
    saida += ["", "## Pares (só nas respostas em que discordam)", ""]
    saida += [
        "| trio A | trio B | A acerta e B erra | B acerta e A erra | p (sinal) |",
        "|---|---|---|---|---|",
    ]
    for (a, b), (v, d_, p) in geral["pares"].items():
        saida.append(f"| {_fmt(a)} | {_fmt(b)} | {v} | {d_} | {p:.2f} |")
    saida += [
        "",
        (
            "p < 0,05: diferença maior que o acaso. Com poucas respostas divergentes, p alto "
            'quer dizer "não dá para separar", não "são iguais".'
        ),
    ]
    return "\n".join(saida) + "\n"


def concordancia_rotuladores(caminhos: list[Path]) -> str | None:
    pares = []
    for caminho in caminhos:
        for q in json.loads(caminho.read_text(encoding="utf-8"))["questoes"]:
            for r in q["respostas"]:
                if r["rotulo"].get("holistico_2"):
                    pares.append((r["rotulo"]["holistico"], r["rotulo"]["holistico_2"]))
    if not pares:
        return None
    iguais = sum(a == b for a, b in pares)
    return (
        f"Concordância entre os rotuladores: {iguais}/{len(pares)}; "
        f"kappa ponderado quadrático {cal.kappa_quadratico(pares):.2f}."
    )


def codigo(id_resposta: str) -> str:
    """Código opaco da resposta na planilha: o id real (ex.: "_1" = a correta) daria pista."""
    return "R" + hashlib.sha1(id_resposta.encode("utf-8")).hexdigest()[:8]


def exportar_rotulagem(caminhos: list[Path], destino: Path, semente: int = 7) -> int:
    linhas = []
    for caminho in caminhos:
        for q in json.loads(caminho.read_text(encoding="utf-8"))["questoes"]:
            for r in q["respostas"]:
                linhas.append(
                    {
                        "id": codigo(r["id"]),
                        "enunciado": q["enunciado"],
                        "resposta": r["texto"],
                        "classe": "",
                    }
                )
    random.Random(semente).shuffle(linhas)
    with destino.open("w", encoding="utf-8-sig", newline="") as f:
        f.write("# Classes: " + " | ".join(f"{k}: {v}" for k, v in DEFINICOES.items()) + "\n")
        escritor = csv.DictWriter(
            f, fieldnames=["id", "enunciado", "resposta", "classe"], delimiter=";"
        )
        escritor.writeheader()
        escritor.writerows(linhas)
    return len(linhas)


def importar_rotulagem(origem: Path, caminhos: list[Path]) -> int:
    bruto = origem.read_bytes()
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:  # o Excel em português costuma salvar em cp1252
        texto = bruto.decode("cp1252")
    corpo = [linha for linha in texto.splitlines() if not linha.lstrip('"').startswith("#")]
    separador = ";" if ";" in (corpo[0] if corpo else ";") else ","
    classes = {}
    for linha in csv.DictReader(corpo, delimiter=separador):
        valor = (linha.get("classe") or "").strip().lower().replace(" ", "_")
        if not valor:
            continue
        if valor not in CLASSES:
            raise ValueError(f"{linha['id']}: classe desconhecida {valor!r}")
        classes[linha["id"]] = valor
    gravados = 0
    for caminho in caminhos:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        for q in dados["questoes"]:
            for r in q["respostas"]:
                if codigo(r["id"]) in classes:
                    r["rotulo"]["holistico_2"] = classes[codigo(r["id"])]
                    gravados += 1
        caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return gravados


def _trio(texto: str) -> tuple[float, float, float]:
    trio = (
        tuple(float(x.replace(",", ".")) for x in texto.split("/") if x)
        if "/" in texto
        else tuple(float(x) for x in texto.split(","))
    )
    if len(trio) != 3 or not trio[0] < trio[1] < trio[2]:
        raise argparse.ArgumentTypeError(f"trio inválido: {texto}")
    return trio


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trios", nargs="+", type=_trio, default=TRIOS, help="ex.: 0.15,0.30,0.80")
    parser.add_argument("--datasets", nargs="+", type=Path, default=DATASETS)
    parser.add_argument("--rotulo", default="holistico", choices=("holistico", "holistico_2"))
    parser.add_argument("--juiz", nargs="+", type=Path, help="checkpoints de avaliar_correcao.py")
    parser.add_argument("--saida", type=Path)
    parser.add_argument("--exportar-rotulagem", type=Path)
    parser.add_argument("--importar-rotulagem", type=Path)
    args = parser.parse_args()
    if args.exportar_rotulagem:
        print(f"{exportar_rotulagem(args.datasets, args.exportar_rotulagem)} respostas exportadas")
        return
    if args.importar_rotulagem:
        print(f"{importar_rotulagem(args.importar_rotulagem, args.datasets)} rótulos gravados")
        return
    juiz = carregar_juiz(args.juiz) if args.juiz else None
    fonte = "do juiz (" + ", ".join(p.name for p in args.juiz) + ")" if args.juiz else "humanos"
    texto = relatorio(carregar(args.datasets, args.rotulo, juiz), args.trios, args.rotulo, fonte)
    extra = concordancia_rotuladores(args.datasets)
    if extra:
        texto += "\n" + extra + "\n"
    if args.saida:
        args.saida.write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
