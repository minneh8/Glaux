"""Coleta de respostas reais de alunos e correção por dois corretores humanos.

Sem LLM. Tudo fica em avaliacao/coleta/, que está no .gitignore: são dados de
pessoas e só vão para o GitHub depois de revisados.

Fluxo (a partir da raiz do projeto):

1. Questionário para os alunos responderem (sem nome):
       python scripts/coleta_respostas.py --questionario avaliacao/coleta/questionario.csv
2. Juntar as respostas devolvidas (uma ou mais planilhas):
       python scripts/coleta_respostas.py --importar-respostas avaliacao/coleta/turma_a.csv
   Recusa a planilha se alguma resposta tiver e-mail, CPF, telefone ou RA.
3. Planilha cega para os corretores (a mesma para os dois):
       python scripts/coleta_respostas.py --planilha-correcao avaliacao/coleta/correcao.csv
4. Importar a correção de cada um:
       python scripts/coleta_respostas.py --importar-correcao corretor1.csv --corretor 1
       python scripts/coleta_respostas.py --importar-correcao corretor2.csv --corretor 2
5. Concordância entre os dois e as discordâncias para decidirem juntos:
       python scripts/coleta_respostas.py --concordancia
6. Rodar o juiz nas respostas reais (o corretor 1 é o rótulo):
       python scripts/avaliar_correcao.py --dataset avaliacao/coleta/correcao_dataset_reais.json
"""

import argparse
import csv
import hashlib
import importlib.util
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from src.agente_gerador.correcao import classificar_avaliacoes  # noqa: E402
from src.agente_gerador.models import AvaliacaoCriterio  # noqa: E402

COLETA = RAIZ / "avaliacao" / "coleta"
REAIS = COLETA / "correcao_dataset_reais.json"
FONTES = [
    RAIZ / "avaliacao" / "correcao_dataset_dev.json",
    RAIZ / "avaliacao" / "correcao_dataset.json",
    RAIZ / "avaliacao" / "correcao_dataset_limiares.json",
]
VEREDITOS = ("atendido", "parcial", "ausente", "errado")
SIGLAS = {"a": "atendido", "p": "parcial", "x": "ausente", "e": "errado"}
MAX_CRITERIOS = 5

_spec = importlib.util.spec_from_file_location(
    "comparar_limiares", RAIZ / "scripts" / "comparar_limiares.py"
)
_cmp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_cmp)
CLASSES = _cmp.CLASSES
DEFINICOES = _cmp.DEFINICOES
kappa_quadratico = _cmp.cal.kappa_quadratico

INSTRUCOES = (
    "# NÃO escreva seu nome, RA, e-mail ou telefone. Responda com suas palavras, sem consultar "
    "material. Pode deixar em branco o que não souber. Ao devolver esta planilha, você autoriza "
    "o uso anônimo das respostas para avaliar o corretor automático do projeto Glaux."
)
DADO_PESSOAL = {
    "e-mail": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
    "CPF": re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"),
    "telefone": re.compile(r"\(?\b\d{2}\)?\s?9?\d{4}-?\d{4}\b"),
    "RA": re.compile(r"\bRA\s*[:.]?\s*\d{5,}\b", re.IGNORECASE),
}


# --- arquivos ----------------------------------------------------------------------------


def ler_csv(caminho: Path) -> list[dict]:
    """Linhas da planilha. Aceita UTF-8 ou cp1252 (Excel em português), ; ou , e ignora #."""
    bruto = caminho.read_bytes()
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252")
    corpo = [linha for linha in texto.splitlines() if not linha.lstrip('"').startswith("#")]
    separador = ";" if ";" in (corpo[0] if corpo else ";") else ","
    return list(csv.DictReader(corpo, delimiter=separador))


def escrever_csv(destino: Path, cabecalho: list[str], linhas: list[dict], comentarios: list[str]):
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", encoding="utf-8-sig", newline="") as f:
        for comentario in comentarios:
            f.write(comentario + "\n")
        escritor = csv.DictWriter(f, fieldnames=cabecalho, delimiter=";")
        escritor.writeheader()
        escritor.writerows(linhas)


def carregar(caminho: Path) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


def gravar(caminho: Path, dados: dict) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def questoes_das_fontes(fontes: list[Path]) -> dict[str, dict]:
    """id -> questão (sem as respostas inventadas), na ordem das fontes."""
    questoes = {}
    for fonte in fontes:
        for q in carregar(fonte)["questoes"]:
            questoes.setdefault(q["id"], {k: v for k, v in q.items() if k != "respostas"})
    return questoes


def codigo(id_resposta: str) -> str:
    """Código opaco para a planilha dos corretores (o id real revela a questão e a ordem)."""
    return "R" + hashlib.sha1(id_resposta.encode("utf-8")).hexdigest()[:8]


# --- 1 e 2: questionário e respostas --------------------------------------------------------


def questionario(destino: Path, fontes: list[Path] = FONTES, ids: list[str] | None = None) -> int:
    questoes = questoes_das_fontes(fontes)
    escolhidas = [q for qid, q in questoes.items() if not ids or qid in ids]
    linhas = [{"questao": q["id"], "enunciado": q["enunciado"], "resposta": ""} for q in escolhidas]
    escrever_csv(destino, ["questao", "enunciado", "resposta"], linhas, [INSTRUCOES])
    return len(linhas)


def dado_pessoal(texto: str) -> list[str]:
    return [nome for nome, padrao in DADO_PESSOAL.items() if padrao.search(texto)]


def importar_respostas(origens: list[Path], fontes: list[Path] = FONTES,
                       destino: Path = REAIS) -> int:
    """Junta as respostas não vazias no conjunto de respostas reais. Devolve quantas entraram."""
    questoes = questoes_das_fontes(fontes)
    novas, problemas = [], []
    for origem in origens:
        for numero, linha in enumerate(ler_csv(origem), start=2):
            texto = " ".join((linha.get("resposta") or "").split())
            qid = (linha.get("questao") or "").strip()
            if not texto:
                continue
            if qid not in questoes:
                problemas.append(f"{origem.name}, linha {numero}: questão desconhecida {qid!r}")
                continue
            achados = dado_pessoal(texto)
            if achados:
                problemas.append(
                    f"{origem.name}, linha {numero}: parece ter {', '.join(achados)}; "
                    "apague o dado e importe de novo"
                )
                continue
            novas.append((qid, texto))
    if problemas:
        raise ValueError("Nada foi importado:\n" + "\n".join(problemas))

    dados = carregar(destino) if destino.exists() else {
        "descricao": "Respostas REAIS de alunos (anônimas, com consentimento), corrigidas por "
                     "dois corretores humanos. Gerado por scripts/coleta_respostas.py.",
        "questoes": [],
    }
    por_id = {q["id"]: q for q in dados["questoes"]}
    entraram = 0
    for qid, texto in novas:
        if qid not in por_id:
            por_id[qid] = {**questoes[qid], "respostas": []}
            dados["questoes"].append(por_id[qid])
        respostas = por_id[qid]["respostas"]
        if any(" ".join(r["texto"].split()) == texto for r in respostas):
            continue  # a mesma resposta importada duas vezes
        respostas.append({"id": f"real_{qid}_{len(respostas) + 1}", "texto": texto,
                          "categoria": "real"})
        entraram += 1
    gravar(destino, dados)
    return entraram


# --- 3 e 4: correção pelos corretores ------------------------------------------------------


def planilha_correcao(destino: Path, caminho: Path = REAIS, semente: int = 7) -> int:
    linhas = []
    for q in carregar(caminho)["questoes"]:
        criterios = "\n".join(
            f"{n}) {c['descricao']}"
            + (f" (ex.: {', '.join(c['exemplos'])})" if c.get("exemplos") else "")
            for n, c in enumerate(q["criterios"], start=1)
        )
        for r in q["respostas"]:
            linha = {"id": codigo(r["id"]), "enunciado": q["enunciado"], "resposta": r["texto"],
                     "criterios": criterios, "classe": ""}
            linha.update({f"v{n}": "" for n in range(1, MAX_CRITERIOS + 1)})
            linhas.append(linha)
    random.Random(semente).shuffle(linhas)
    cabecalho = ["id", "enunciado", "resposta", "criterios",
                 *[f"v{n}" for n in range(1, MAX_CRITERIOS + 1)], "classe"]
    comentarios = [
        "# Em v1..vN, um veredito por critério: A atendido, P parcial, X ausente (não traz a "
        "ideia), E errado (afirma algo falso). Deixe vazio o que passar do número de critérios.",
        "# Em classe, leia a resposta inteira, sem calcular nota: "
        + " | ".join(f"{k}: {v}" for k, v in DEFINICOES.items()),
    ]
    escrever_csv(destino, cabecalho, linhas, comentarios)
    return len(linhas)


def _veredito(valor: str) -> str | None:
    valor = (valor or "").strip().lower()
    return SIGLAS.get(valor, valor if valor in VEREDITOS else None)


def importar_correcao(origem: Path, corretor: int, caminho: Path = REAIS) -> int:
    """Grava rotulo (corretor 1) ou rotulo_2 (corretor 2). Recusa planilha incompleta."""
    if corretor not in (1, 2):
        raise ValueError("corretor deve ser 1 ou 2")
    planilha = {linha["id"]: linha for linha in ler_csv(origem)}
    dados = carregar(caminho)
    problemas, gravados = [], 0
    chave = "rotulo" if corretor == 1 else "rotulo_2"
    for q in dados["questoes"]:
        pesos = [c["peso"] for c in q["criterios"]]
        for r in q["respostas"]:
            linha = planilha.get(codigo(r["id"]))
            if linha is None:
                continue
            vereditos = [_veredito(linha.get(f"v{n}")) for n in range(1, len(pesos) + 1)]
            classe = (linha.get("classe") or "").strip().lower().replace(" ", "_")
            if None in vereditos or classe not in CLASSES:
                problemas.append(
                    f"{linha['id']}: vereditos {vereditos} ou classe {classe!r} inválidos"
                )
                continue
            avaliacoes = [
                AvaliacaoCriterio(numero=n, descricao=c["descricao"], peso=c["peso"], veredito=v,
                                  evidencia="")
                for n, (c, v) in enumerate(zip(q["criterios"], vereditos, strict=True), start=1)
            ]
            r[chave] = {"criterios": vereditos,
                        "classificacao": classificar_avaliacoes(avaliacoes),
                        "holistico": classe}
            gravados += 1
    if problemas:
        raise ValueError("Nada foi gravado:\n" + "\n".join(problemas))
    gravar(caminho, dados)
    return gravados


# --- 5: concordância ------------------------------------------------------------------------


def kappa_cohen(pares: list[tuple[str, str]]) -> float:
    total = len(pares)
    if not total:
        return 1.0
    observado = sum(a == b for a, b in pares) / total
    linha = Counter(a for a, _ in pares)
    coluna = Counter(b for _, b in pares)
    esperado = sum(linha[c] * coluna[c] for c in set(linha) | set(coluna)) / total**2
    return 1.0 if esperado == 1 else (observado - esperado) / (1 - esperado)


def concordancia(caminho: Path = REAIS) -> str:
    classes, criterios, discordam = [], [], []
    for q in carregar(caminho)["questoes"]:
        for r in q["respostas"]:
            a, b = r.get("rotulo"), r.get("rotulo_2")
            if not a or not b:
                continue
            classes.append((a["holistico"], b["holistico"]))
            criterios.extend(zip(a["criterios"], b["criterios"], strict=True))
            if a["holistico"] != b["holistico"] or a["criterios"] != b["criterios"]:
                discordam.append(f"- `{r['id']}` ({codigo(r['id'])}): {a['holistico']} × "
                                 f"{b['holistico']}; critérios {a['criterios']} × {b['criterios']}")
    if not classes:
        return "Nenhuma resposta corrigida pelos dois corretores."
    iguais = sum(x == y for x, y in classes)
    crit_iguais = sum(x == y for x, y in criterios)
    return "\n".join([
        f"Respostas corrigidas pelos dois: {len(classes)}",
        f"Classe igual: {iguais}/{len(classes)}; kappa ponderado quadrático "
        f"{kappa_quadratico(classes):.2f}",
        f"Critérios iguais: {crit_iguais}/{len(criterios)}; kappa de Cohen "
        f"{kappa_cohen(criterios):.2f}",
        "",
        f"Discordâncias para decidir juntos ({len(discordam)}):",
        *discordam,
    ])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--questionario", type=Path)
    parser.add_argument("--questoes", nargs="+", help="ids das questões do questionário")
    parser.add_argument("--importar-respostas", type=Path, nargs="+")
    parser.add_argument("--planilha-correcao", type=Path)
    parser.add_argument("--importar-correcao", type=Path)
    parser.add_argument("--corretor", type=int, choices=(1, 2))
    parser.add_argument("--concordancia", action="store_true")
    parser.add_argument("--dataset", type=Path, default=REAIS)
    args = parser.parse_args()
    if args.questionario:
        print(f"{questionario(args.questionario, ids=args.questoes)} questões no questionário")
    if args.importar_respostas:
        novas = importar_respostas(args.importar_respostas, destino=args.dataset)
        print(f"{novas} respostas novas")
    if args.planilha_correcao:
        print(f"{planilha_correcao(args.planilha_correcao, args.dataset)} respostas na planilha")
    if args.importar_correcao:
        if not args.corretor:
            parser.error("--importar-correcao exige --corretor 1 ou 2")
        print(f"{importar_correcao(args.importar_correcao, args.corretor, args.dataset)} gravadas")
    if args.concordancia:
        print(concordancia(args.dataset))


if __name__ == "__main__":
    main()
