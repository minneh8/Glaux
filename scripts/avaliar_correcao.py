"""Mede a concordância do juiz da correção com a correção humana.

Uso (a partir da raiz do projeto, a pasta que tem src/ e prompts/):
    python scripts/avaliar_correcao.py [--modelo openai/gpt-oss-120b] [--rodadas 2]
        [--limite N] [--saida avaliacao/correcao_resultados.md]

Lê um conjunto de respostas corrigidas à mão (padrão: avaliacao/correcao_dataset.json,
o conjunto de teste; --dataset troca pelo de desenvolvimento),
corrige cada resposta com corrigir_dissertativa() e o Groq de verdade, e compara
com o rótulo humano:
- classificação (4 classes): acurácia e kappa contra a classe que a regra de nota dá
  aos vereditos humanos (mede o juiz) e contra o rótulo holístico (mede juiz + regra);
  matriz contra a regra;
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
CLASSES = ("correta", "parcialmente_correta", "parcialmente_incorreta", "incorreta")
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


def carregar(
    dataset: Path, limite: int | None = None, ids: set[str] | None = None
) -> list[tuple[QuestaoDissertativa, dict]]:
    """Questões e respostas do conjunto; ids filtra respostas pelo id."""
    dados = json.loads(dataset.read_text(encoding="utf-8"))
    itens = []
    for q in dados["questoes"]:
        campos = {k: v for k, v in q.items() if k not in ("fonte", "respostas")}
        questao = QuestaoDissertativa.model_validate(campos)
        itens.extend((questao, r) for r in q["respostas"] if not ids or r["id"] in ids)
    return itens[:limite] if limite else itens


def detalhe(resposta: dict, resultado) -> dict:
    """O que o juiz decidiu em cada rodada, para diagnóstico. Inclui o texto da resposta."""
    return {
        "id": resposta["id"],
        "categoria": resposta["categoria"],
        "texto": resposta["texto"],
        "rotulo": resposta["rotulo"],
        "classificacao": resultado.classificacao,
        "motivos": resultado.motivos,
        "rodadas": [
            [
                {
                    "veredito": a.veredito,
                    "evidencia": a.evidencia,
                    "evidencia_recusada": a.evidencia_recusada,
                    "justificativa": a.justificativa,
                }
                for a in rodada
            ]
            for rodada in resultado.rodadas
        ],
    }


def carregar_checkpoint(caminho: Path | None) -> dict:
    """Estado salvo de uma rodada interrompida, ou um estado vazio."""
    vazio = {"linhas": [], "detalhes": [], "contagem": {}}
    if caminho is None or not caminho.exists():
        return vazio
    return {**vazio, **json.loads(caminho.read_text(encoding="utf-8"))}


def gravar_checkpoint(caminho: Path | None, estado: dict) -> None:
    """Grava o estado inteiro de forma atômica: uma interrupção não deixa meio arquivo."""
    if caminho is None:
        return
    temporario = caminho.with_suffix(caminho.suffix + ".tmp")
    temporario.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
    temporario.replace(caminho)


def avaliar(
    modelo: str,
    rodadas: int,
    dataset: Path = DATASET,
    limite: int | None = None,
    ids: set[str] | None = None,
    checkpoint: Path | None = None,
    chamar=None,
) -> dict:
    """Corrige as respostas do conjunto e devolve linhas, detalhes e contagem de chamadas.

    Com checkpoint, grava o estado a cada resposta e, ao recomeçar, pula as que
    já estão salvas. A cota diária do Groq pode interromper a rodada: nada se perde.
    chamar: chamada ao juiz (os testes passam uma falsa); None usa o Groq com espera em 429.
    """
    chamar = chamar or com_espera_no_limite(correcao.juiz_com_modelo(modelo))
    estado = carregar_checkpoint(checkpoint)
    linhas, detalhes = estado["linhas"], estado["detalhes"]
    feitas = {x["id"] for x in linhas}
    anterior = Counter(estado["contagem"])
    if feitas:
        print(f"Retomando: {len(feitas)} respostas já corrigidas em {checkpoint}", flush=True)
    for numero, (questao, resposta) in enumerate(carregar(dataset, limite, ids), start=1):
        if resposta["id"] in feitas:
            continue
        inicio = time.perf_counter()
        resultado = correcao.corrigir_dissertativa(
            questao, resposta["texto"], chamar_llm=chamar, rodadas=rodadas
        )
        segundos = time.perf_counter() - inicio
        detalhes.append(detalhe(resposta, resultado))
        humano = resposta["rotulo"]
        juiz_crit = [a.veredito for a in resultado.criterios] if resultado.status == "ok" else []
        linhas.append(
            {
                "id": resposta["id"],
                "categoria": resposta["categoria"],
                "humano": humano["classificacao"],
                "holistico": humano.get("holistico"),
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
            f"[{numero:2d}] {resposta['id']:<32} humano={humano['classificacao']:<22} "
            f"juiz={linhas[-1]['juiz']:<22} baixa={resultado.baixa_confianca}",
            flush=True,
        )
        contagem = anterior + getattr(chamar, "contagem", Counter())
        gravar_checkpoint(
            checkpoint, {"linhas": linhas, "detalhes": detalhes, "contagem": dict(contagem)}
        )
    contagem = anterior + getattr(chamar, "contagem", Counter())
    return {"linhas": linhas, "contagem": dict(contagem), "detalhes": detalhes}


def _relativo(caminho: Path) -> str:
    caminho = caminho.resolve()
    return str(caminho.relative_to(RAIZ)) if caminho.is_relative_to(RAIZ) else str(caminho)


def relatorio(modelo: str, rodadas: int, resultado: dict, dataset: Path = DATASET) -> str:
    linhas = resultado["linhas"]
    ok = [x for x in linhas if x["juiz"] != "erro"]
    pares = [(x["humano"], x["juiz"]) for x in ok]
    acertos = sum(h == j for h, j in pares)
    pares_hol = [(x["holistico"], x["juiz"]) for x in ok if x.get("holistico")]
    acertos_hol = sum(h == j for h, j in pares_hol)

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
        f"esforço `{correcao.ESFORCO_JUIZ}`. Conjunto: `{_relativo(dataset)}` "
        f"({len(linhas)} respostas corrigidas à mão).",
        "Só ids, categorias e números: nenhum texto das respostas.",
        "",
        "## Resumo",
        "",
        f"- Classificação igual à humana: {pct(acertos, len(ok))}; "
        f"kappa de Cohen {kappa(pares, CLASSES):.2f} (humano = regra de nota nos vereditos humanos)",
        (
            f"- Classificação igual à holística: {pct(acertos_hol, len(pares_hol))}; "
            f"kappa de Cohen {kappa(pares_hol, CLASSES):.2f}"
        ),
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
    sigla = {"atendido": "A", "parcial": "P", "ausente": "X", "errado": "E"}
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
    saida += ["", "Critérios: A atendido, P parcial, X ausente, E errado.", ""]
    return "\n".join(saida)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--modelo", default=correcao.MODELO_JUIZ)
    parser.add_argument("--rodadas", type=int, default=correcao.RODADAS, choices=(1, 2))
    parser.add_argument("--limite", type=int, default=None, help="só as N primeiras respostas")
    parser.add_argument("--saida", default="avaliacao/correcao_resultados.md")
    parser.add_argument("--dataset", type=Path, default=DATASET, help="conjunto de respostas")
    parser.add_argument("--ids", nargs="+", default=None, help="só estas respostas")
    parser.add_argument(
        "--detalhes", type=Path, default=None, help="JSON com os vereditos de cada rodada"
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=None,
        help="JSON gravado a cada resposta; ao rodar de novo com o mesmo arquivo, retoma",
    )
    args = parser.parse_args()

    ids = set(args.ids) if args.ids else None
    resultado = avaliar(args.modelo, args.rodadas, args.dataset, args.limite, ids, args.checkpoint)
    texto = relatorio(args.modelo, args.rodadas, resultado, args.dataset)
    Path(args.saida).write_text(texto, encoding="utf-8")
    print(f"\nRelatório gravado em {args.saida}")
    if args.detalhes:
        conteudo = json.dumps(resultado["detalhes"], ensure_ascii=False, indent=2)
        args.detalhes.write_text(conteudo, encoding="utf-8")
        print(f"Detalhes gravados em {args.detalhes}")


if __name__ == "__main__":
    main()
