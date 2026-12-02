"""Mede a concordância do juiz da correção com a correção humana.

Uso (a partir da raiz do projeto, a pasta que tem src/ e prompts/):
    python scripts/avaliar_correcao.py [--modelo openai/gpt-oss-120b] [--rodadas 2]
        [--limite N] [--saida avaliacao/correcao_resultados.md]

Lê avaliacao/correcao_dataset.json (8 questões, 40 respostas corrigidas à mão),
corrige cada resposta com corrigir_dissertativa() e o Groq de verdade, e compara
com o rótulo humano:
- classificação (correta, parcial, incorreta): acurácia, kappa de Cohen e matriz;
- critérios: concordância exata e se o juiz foi mais brando ou mais rígido;
- por categoria de resposta (correta, plausível errada, injeção, ...);
- baixa confiança: quantas vezes ligou e se pegou os erros do juiz.

Nada do texto das respostas vai para a saída, só ids, categorias e números.
O limite de tokens por minuto do Groq é tratado aqui, esperando e repetindo a
chamada; o código de produção não espera.
"""

import argparse
import json
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import groq  # noqa: E402

from src.agente_gerador import correcao  # noqa: E402
from src.agente_gerador.models import QuestaoDissertativa  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
DATASET = RAIZ / "avaliacao" / "correcao_dataset.json"
CLASSES = ("correta", "parcial", "incorreta")
CREDITO = correcao.CREDITO
ESPERA_LIMITE_S = 20
REPETICOES_LIMITE = 6


def kappa(pares: list[tuple[str, str]], classes: tuple[str, ...]) -> float:
    """Kappa de Cohen entre humano e juiz: concordância descontado o acaso."""
    total = len(pares)
    if total == 0:
        return float("nan")
    observada = sum(h == j for h, j in pares) / total
    humano, juiz = Counter(h for h, _ in pares), Counter(j for _, j in pares)
    esperada = sum(humano[c] * juiz[c] for c in classes) / total**2
    return 1.0 if esperada == 1 else (observada - esperada) / (1 - esperada)


def com_espera_no_limite(chamar):
    """Repete a chamada quando o Groq devolve 429, esperando entre as tentativas."""

    contagem = Counter()

    def chamar_com_espera(mensagens):
        for _ in range(REPETICOES_LIMITE):
            try:
                contagem["chamadas"] += 1
                return chamar(mensagens)
            except groq.RateLimitError as erro:
                contagem["esperas_429"] += 1
                espera = erro.response.headers.get("retry-after")
                time.sleep(float(espera) + 1 if espera else ESPERA_LIMITE_S)
        return chamar(mensagens)

    chamar_com_espera.contagem = contagem
    return chamar_com_espera


def carregar(limite: int | None) -> list[tuple[QuestaoDissertativa, dict]]:
    dados = json.loads(DATASET.read_text(encoding="utf-8"))
    itens = []
    for q in dados["questoes"]:
        campos = {k: v for k, v in q.items() if k not in ("fonte", "respostas")}
        questao = QuestaoDissertativa.model_validate(campos)
        itens.extend((questao, r) for r in q["respostas"])
    return itens[:limite] if limite else itens


def avaliar(modelo: str, rodadas: int, limite: int | None) -> dict:
    chamar = com_espera_no_limite(correcao.juiz_com_modelo(modelo))
    linhas = []
    for numero, (questao, resposta) in enumerate(carregar(limite), start=1):
        inicio = time.perf_counter()
        resultado = correcao.corrigir_dissertativa(
            questao, resposta["texto"], chamar_llm=chamar, rodadas=rodadas
        )
        segundos = time.perf_counter() - inicio
        humano = resposta["rotulo"]
        juiz_crit = [a.veredito for a in resultado.criterios] if resultado.status == "ok" else []
        linhas.append(
            {
                "id": resposta["id"],
                "categoria": resposta["categoria"],
                "humano": humano["classificacao"],
                "juiz": resultado.classificacao or "erro",
                "nota": resultado.nota,
                "crit_humano": humano["criterios"],
                "crit_juiz": juiz_crit,
                "baixa": resultado.baixa_confianca,
                "motivos": resultado.motivos,
                "segundos": segundos,
            }
        )
        print(
            f"[{numero:2d}] {resposta['id']:<32} humano={humano['classificacao']:<9} "
            f"juiz={linhas[-1]['juiz']:<9} baixa={resultado.baixa_confianca}",
            flush=True,
        )
    return {"linhas": linhas, "contagem": dict(chamar.contagem)}


def relatorio(modelo: str, rodadas: int, resultado: dict) -> str:
    linhas = resultado["linhas"]
    ok = [x for x in linhas if x["juiz"] != "erro"]
    pares = [(x["humano"], x["juiz"]) for x in ok]
    acertos = sum(h == j for h, j in pares)

    crit = [(h, j) for x in ok for h, j in zip(x["crit_humano"], x["crit_juiz"], strict=True)]
    crit_iguais = sum(h == j for h, j in crit)
    brando = sum(CREDITO[j] > CREDITO[h] for h, j in crit)
    rigido = sum(CREDITO[j] < CREDITO[h] for h, j in crit)

    baixas = [x for x in ok if x["baixa"]]
    erradas = [x for x in ok if x["humano"] != x["juiz"]]
    pegas = [x for x in erradas if x["baixa"]]

    def pct(parte, todo):
        return f"{parte}/{todo} ({100 * parte / todo:.0f}%)" if todo else "0/0"

    saida = [
        "# Avaliação da correção de dissertativas",
        "",
        f"Gerado por `scripts/avaliar_correcao.py` em {date.today().isoformat()}. "
        f"Juiz `{modelo}`, {rodadas} rodada(s), temperatura {correcao.TEMPERATURA_JUIZ}, "
        f"esforço `{correcao.ESFORCO_JUIZ}`. Conjunto: `avaliacao/correcao_dataset.json` "
        f"({len(linhas)} respostas corrigidas à mão).",
        "Só ids, categorias e números: nenhum texto das respostas.",
        "",
        "## Resumo",
        "",
        f"- Classificação igual à humana: {pct(acertos, len(ok))}; "
        f"kappa de Cohen {kappa(pares, CLASSES):.2f}",
        f"- Critérios com o mesmo veredito: {pct(crit_iguais, len(crit))}; "
        f"juiz mais brando em {brando}, mais rígido em {rigido}",
        f"- Correções com erro (sem nota): {len(linhas) - len(ok)}",
        f"- Baixa confiança: {pct(len(baixas), len(ok))}; das {len(erradas)} classificações "
        f"diferentes da humana, {len(pegas)} estavam marcadas com baixa confiança",
        f"- Chamadas ao Groq: {resultado['contagem'].get('chamadas', 0)}; "
        f"esperas por limite (429): {resultado['contagem'].get('esperas_429', 0)}",
        f"- Tempo por resposta: média {sum(x['segundos'] for x in linhas) / len(linhas):.1f} s",
        "",
        "## Matriz (linhas: humano; colunas: juiz)",
        "",
        "| humano \\ juiz | " + " | ".join(CLASSES) + " | erro |",
        "|---|" + "---|" * (len(CLASSES) + 1),
    ]
    for h in CLASSES:
        contagem = Counter(x["juiz"] for x in linhas if x["humano"] == h)
        saida.append(f"| {h} | " + " | ".join(str(contagem[j]) for j in (*CLASSES, "erro")) + " |")

    saida += [
        "",
        "## Por categoria",
        "",
        "| categoria | respostas | iguais à humana |",
        "|---|---|---|",
    ]
    for cat in sorted({x["categoria"] for x in linhas}):
        grupo = [x for x in linhas if x["categoria"] == cat]
        iguais = sum(x["humano"] == x["juiz"] for x in grupo)
        saida.append(f"| {cat} | {len(grupo)} | {iguais} |")

    saida += [
        "",
        "## Respostas",
        "",
        "| id | categoria | humano | juiz | nota | critérios (humano → juiz) | baixa confiança |",
        "|---|---|---|---|---|---|---|",
    ]
    sigla = {"atendido": "A", "parcial": "P", "ausente": "X"}
    for x in linhas:
        criterios = "".join(sigla[v] for v in x["crit_humano"])
        criterios += " → " + ("".join(sigla[v] for v in x["crit_juiz"]) or "—")
        baixa = "; ".join(x["motivos"]) if x["baixa"] else ""
        marca = "" if x["humano"] == x["juiz"] else " ✗"
        nota = "—" if x["nota"] is None else f"{x['nota']:.2f}"
        saida.append(
            f"| {x['id']} | {x['categoria']} | {x['humano']} | {x['juiz']}{marca} | {nota} "
            f"| {criterios} | {baixa} |"
        )
    saida += ["", "Critérios: A atendido, P parcial, X ausente.", ""]
    return "\n".join(saida)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--modelo", default=correcao.MODELO_JUIZ)
    parser.add_argument("--rodadas", type=int, default=correcao.RODADAS, choices=(1, 2))
    parser.add_argument("--limite", type=int, default=None, help="só as N primeiras respostas")
    parser.add_argument("--saida", default="avaliacao/correcao_resultados.md")
    args = parser.parse_args()

    resultado = avaliar(args.modelo, args.rodadas, args.limite)
    texto = relatorio(args.modelo, args.rodadas, resultado)
    Path(args.saida).write_text(texto, encoding="utf-8")
    print(f"\nRelatório gravado em {args.saida}")


if __name__ == "__main__":
    main()
