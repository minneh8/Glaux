"""Calibra os limiares das 4 classes da correção, sem chamar o LLM.

Uso (a partir da raiz do projeto):
    python scripts/calibrar_limiares.py [--passo 0.05] [--saida arquivo.md]

Por que não calibrar contra rotulo.classificacao: esse rótulo é calculado a
partir dos vereditos por critério com os próprios limiares, então ajustar os
limiares para bater com ele é circular. Aqui o alvo é rotulo.holistico: a
classe dada lendo a resposta inteira, sem calcular nota.

O que o script faz:
1. Calcula a nota de cada resposta a partir dos vereditos HUMANOS por critério
   (isola a regra de nota; os erros do juiz são medidos em avaliar_correcao.py).
2. Testa todos os trios de limiares numa grade (passo 0,05), no conjunto de
   desenvolvimento, para cada esquema de pesos (atuais e iguais) e com ou sem a
   "porta" do só detalhe (só critérios de peso 1 atendidos -> incorreta), que é a
   regra de produção desde 03/12 (PORTA = True).
3. Objetivo: acertos exatos; desempate pelo kappa ponderado quadrático. O
   limiar de "correta" fica em no máximo 0,90, senão faltar um detalhe já tira a
   resposta de "correta", o que contraria a definição da classe.
4. Escolhe o centro do platô (mediana de cada limiar entre os trios empatados no
   melhor resultado) e confere UMA vez no conjunto de teste.
"""

import argparse
import itertools
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.agente_gerador import correcao  # noqa: E402

# Os limiares que o código de produção usa hoje, para medir ao lado dos calibrados.
EM_USO = (
    correcao.LIMIAR_PARCIALMENTE_INCORRETA,
    correcao.LIMIAR_PARCIALMENTE_CORRETA,
    correcao.LIMIAR_CORRETA,
)
DEV = RAIZ / "avaliacao" / "correcao_dataset_dev.json"
TESTE = RAIZ / "avaliacao" / "correcao_dataset.json"

# Da pior para a melhor: a posição é a distância usada no kappa ponderado.
CLASSES = ("incorreta", "parcialmente_incorreta", "parcialmente_correta", "correta")
CREDITO = {"atendido": 1.0, "parcial": 0.5, "ausente": 0.0, "errado": 0.0}
TETO_CORRETA = 0.90
# A produção usa a porta (correcao.classificar_avaliacoes).
PORTA = True


def carregar_casos(caminho: Path) -> list[dict]:
    """Uma entrada por resposta: pesos, vereditos humanos e classe holística."""
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    return [
        {
            "id": r["id"],
            "pesos": [c["peso"] for c in q["criterios"]],
            "vereditos": r["rotulo"]["criterios"],
            "alvo": r["rotulo"]["holistico"],
        }
        for q in dados["questoes"]
        for r in q["respostas"]
    ]


def nota(pesos: list[int], vereditos: list[str], esquema: str = "atuais") -> float:
    """Mesma regra de correcao.calcular_nota; esquema "iguais" ignora os pesos."""
    usados = [1] * len(pesos) if esquema == "iguais" else pesos
    obtido = sum(p * CREDITO[v] for p, v in zip(usados, vereditos, strict=True))
    return round(obtido / sum(usados), 2)


def classe(caso: dict, limiares: tuple[float, float, float], esquema: str, porta: bool) -> str:
    """limiares: (parcialmente_incorreta, parcialmente_correta, correta), crescentes."""
    n = nota(caso["pesos"], caso["vereditos"], esquema)
    posicao = sum(n >= limiar for limiar in limiares)
    # mesmas regras de correcao.classificar_avaliacoes:
    # só detalhe (peso 1) com crédito -> incorreta; "errado" em peso >= 2 -> no máximo PI
    pares = list(zip(caso["pesos"], caso["vereditos"], strict=True))
    if porta and max(caso["pesos"]) > 1 and all(CREDITO[v] == 0 for p, v in pares if p > 1):
        posicao = 0
    elif porta and any(v == "errado" and p >= 2 for p, v in pares):
        posicao = min(posicao, 1)
    return CLASSES[posicao]


def kappa_quadratico(pares: list[tuple[str, str]]) -> float:
    """Kappa ponderado quadrático: errar por duas classes pesa 4 vezes errar por uma."""
    k, total = len(CLASSES), len(pares)
    obs = Counter((CLASSES.index(a), CLASSES.index(b)) for a, b in pares)
    linha = Counter(CLASSES.index(a) for a, _ in pares)
    coluna = Counter(CLASSES.index(b) for _, b in pares)
    pares_ij = list(itertools.product(range(k), repeat=2))
    observado = sum((i - j) ** 2 * obs[i, j] for i, j in pares_ij)
    esperado = sum((i - j) ** 2 * linha[i] * coluna[j] / total for i, j in pares_ij)
    return 1.0 if esperado == 0 else 1 - observado / esperado


def medir(casos: list[dict], limiares, esquema: str, porta: bool) -> dict:
    pares = [(c["alvo"], classe(c, limiares, esquema, porta)) for c in casos]
    return {
        "acertos": sum(a == b for a, b in pares),
        "total": len(pares),
        "kappa": kappa_quadratico(pares),
        "pares": pares,
    }


def grade(passo: float) -> list[tuple[float, float, float]]:
    valores = [round(i * passo, 2) for i in range(1, round(1 / passo))]
    return [t for t in itertools.combinations(valores, 3) if t[2] <= TETO_CORRETA]


def calibrar(casos: list[dict], esquema: str, porta: bool, passo: float = 0.05) -> dict:
    """Melhor trio no conjunto dado, o tamanho do platô e o centro dele."""
    notas = {t: medir(casos, t, esquema, porta) for t in grade(passo)}
    chave = {t: (m["acertos"], round(m["kappa"], 3)) for t, m in notas.items()}
    melhor = max(chave.values())
    plato = [t for t, v in chave.items() if v == melhor]
    centro = tuple(
        round(round(statistics.median(t[i] for t in plato) / passo) * passo, 2) for i in range(3)
    )
    return {"melhor": melhor, "plato": plato, "centro": centro}


# Outras divisões testadas ao lado da calibrada (todas com os pesos atuais, com porta).
CANDIDATOS = {
    "faixas iguais": (0.25, 0.50, 0.75),
    "terços": (0.33, 0.50, 0.85),
    "3 classes antigas + 0,20": (0.20, 0.40, 0.75),
    "0,20 / 0,35 / 0,80": (0.20, 0.35, 0.80),
    "0,20 / 0,40 / 0,80": (0.20, 0.40, 0.80),
    "0,30 / 0,45 / 0,80": (0.30, 0.45, 0.80),
    "0,10 / 0,35 / 0,85": (0.10, 0.35, 0.85),
}


def questao_de(caso: dict) -> str:
    return caso["id"].rsplit("_", 1)[0]


def validacao_cruzada(casos: list[dict], passo: float = 0.05) -> dict:
    """Deixa uma questão de fora por vez: calibra nas outras e mede na que ficou fora.

    Estima quanto a calibração acerta em questões que ela não viu, e mostra se o
    trio escolhido muda conforme a questão retirada (instabilidade).
    """
    acertos, total, centros = 0, 0, Counter()
    for questao in sorted({questao_de(c) for c in casos}):
        treino = [c for c in casos if questao_de(c) != questao]
        fora = [c for c in casos if questao_de(c) == questao]
        centro = calibrar(treino, "atuais", False, passo)["centro"]
        centros[centro] += 1
        acertos += medir(fora, centro, "atuais", PORTA)["acertos"]
        total += len(fora)
    return {"acertos": acertos, "total": total, "centros": centros}


def matriz(pares: list[tuple[str, str]]) -> list[str]:
    contagem = Counter(pares)
    linhas = [
        "| holístico \\ regra | " + " | ".join(CLASSES) + " |",
        "|---|" + "---|" * len(CLASSES),
    ]
    for a in reversed(CLASSES):
        linhas.append(f"| {a} | " + " | ".join(str(contagem[a, b]) for b in CLASSES) + " |")
    return linhas


def relatorio(
    dev: list[dict], teste: list[dict], passo: float, em_uso: tuple = EM_USO
) -> str:
    saida = [
        "# Calibração dos limiares (sem LLM)",
        "",
        "Nota calculada dos vereditos humanos por critério; alvo: rótulo holístico.",
        f"Ajuste no dev ({len(dev)} respostas), conferência no teste ({len(teste)}).",
        "",
        (
            "| pesos | porta só detalhe | dev acertos | dev kappa q. | platô | centro "
            "| teste acertos | teste kappa q. |"
        ),
        "|---|---|---|---|---|---|---|---|",
    ]
    escolhido = None
    for esquema, porta in itertools.product(("atuais", "iguais"), (False, True)):
        cal = calibrar(dev, esquema, porta, passo)
        m_dev = medir(dev, cal["centro"], esquema, porta)
        m_teste = medir(teste, cal["centro"], esquema, porta)
        saida.append(
            f"| {esquema} | {'sim' if porta else 'não'} | {m_dev['acertos']}/{m_dev['total']} "
            f"| {m_dev['kappa']:.2f} | {len(cal['plato'])} | {cal['centro']} "
            f"| {m_teste['acertos']}/{m_teste['total']} | {m_teste['kappa']:.2f} |"
        )
        if (esquema, porta) == ("atuais", PORTA):
            escolhido = cal["centro"]
    m_dev = medir(dev, em_uso, "atuais", PORTA)
    m_teste = medir(teste, em_uso, "atuais", PORTA)
    saida.append(
        f"| atuais, **em uso** | sim | {m_dev['acertos']}/{m_dev['total']} "
        f"| {m_dev['kappa']:.2f} | - | {em_uso} "
        f"| {m_teste['acertos']}/{m_teste['total']} | {m_teste['kappa']:.2f} |"
    )
    saida += ["", f"Melhor calibrado (pesos atuais, com porta): {escolhido}."]
    saida += [
        "",
        "## Outras divisões (pesos atuais, com porta)",
        "",
        "| divisão | limiares | dev | teste |",
        "|---|---|---|---|",
    ]
    for nome, limiares in {"calibrada": escolhido, **CANDIDATOS}.items():
        d, t = medir(dev, limiares, "atuais", PORTA), medir(teste, limiares, "atuais", PORTA)
        saida.append(
            f"| {nome} | {limiares} | {d['acertos']}/{d['total']} | {t['acertos']}/{t['total']} |"
        )
    cv = validacao_cruzada(dev + teste, passo)
    mais_comuns = ", ".join(f"{t} ({n}x)" for t, n in cv["centros"].most_common(3))
    saida += [
        "",
        f"Validação cruzada deixando uma questão de fora (dev + teste): "
        f"{cv['acertos']}/{cv['total']}. Trios escolhidos: {mais_comuns}.",
        "Aviso: escolher o limiar pelo resultado do teste contamina o teste; a escolha "
        "vale pelo dev.",
    ]
    saida += ["", f"## Limiares em uso {em_uso}, pesos atuais", "", "Dev:", ""]
    saida += matriz(m_dev["pares"])
    saida += ["", "Teste:", ""]
    saida += matriz(m_teste["pares"])
    erros = [
        f"- `{c['id']}`: holístico {a}, regra {b} (nota {nota(c['pesos'], c['vereditos'])})"
        for c, (a, b) in zip(dev + teste, m_dev["pares"] + m_teste["pares"], strict=True)
        if a != b
    ]
    saida += ["", "## Divergências", "", *erros]
    return "\n".join(saida) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--passo", type=float, default=0.05)
    parser.add_argument("--saida", type=Path, help="grava o relatório em Markdown")
    args = parser.parse_args()
    texto = relatorio(carregar_casos(DEV), carregar_casos(TESTE), args.passo)
    if args.saida:
        args.saida.write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
