"""Resumo do Tutor em formato estruturado (JSON validado com Pydantic).

Camadas, da melhor para a mais simples:
1. o LLM converte o texto do Tutor (com citações [arquivo, p.X-Y]) no JSON de `Estrutura`;
2. se o JSON vier inválido (ou o resumo for antigo), o markdown salvo é convertido aqui mesmo;
3. se nem isso der certo, o front mostra o markdown como antes (`estrutura` = None).
"""

from __future__ import annotations

import json
import re
import unicodedata

from pydantic import BaseModel, Field, ValidationError, field_validator


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------
class Fonte(BaseModel):
    id: int
    arquivo: str
    pagina: int | None = None
    nome: str = ""


class Conceito(BaseModel):
    # Vazio quando o material não destaca um termo: o front mostra só a explicação.
    termo: str = Field(default="", max_length=120)
    explicacao: str = Field(min_length=1)
    fontes: list[int] = []


class Item(BaseModel):
    texto: str = Field(min_length=1)
    fontes: list[int] = []


class Formula(BaseModel):
    latex: str = Field(min_length=1, max_length=500)
    descricao: str = ""


class Estrutura(BaseModel):
    titulo: str = Field(min_length=1, max_length=120)
    visao_geral: str = Field(min_length=1)
    conceitos: list[Conceito] = []
    aplicacoes: list[Item] = []
    pontos_atencao: list[Item] = []
    cai_em_prova: list[Item] = []
    formulas: list[Formula] = []
    fontes: list[Fonte] = []

    @field_validator("titulo", "visao_geral")
    @classmethod
    def _sem_espacos_sobrando(cls, v: str) -> str:
        return re.sub(r"\s+", " ", v).strip()


# ---------------------------------------------------------------------------
# Fontes e citações
# ---------------------------------------------------------------------------
_COLCHETE = re.compile(r"\s*\[([^\[\]]+)\]")
_PARTE_CITACAO = re.compile(r"^\s*(.+?),\s*p\.?\s*(\d+)(?:\s*[-–]\s*\d+)?\s*$")
_DATA = re.compile(r"\b\d{1,2}[-_/.]\d{1,2}[-_/.]\d{2,4}[a-z]?\b", re.IGNORECASE)
_EXTENSAO = re.compile(r"\.(pdf|pptx?|docx?|txt|md)$", re.IGNORECASE)


def nome_fonte(arquivo: str) -> str:
    """'PMR3100_2023_Aula21____Sensores_e_atuadores.pdf' → 'PMR3100 2023 Aula21 Sensores e atuadores'."""
    n = _EXTENSAO.sub("", arquivo or "")
    n = _DATA.sub("", n)
    n = re.sub(r"[_]+", " ", n)
    n = re.sub(r"-{2,}", " – ", n)
    n = re.sub(r"(?<=\w)-(?=\w)", " ", n)
    n = re.sub(r"\s+", " ", n).strip(" -–")
    return n or arquivo


class _Fontes:
    """Numera as fontes (1, 2, …) na ordem em que aparecem; mesma página = mesmo número."""

    def __init__(self, base: list[dict] | None = None) -> None:
        self.lista: list[Fonte] = []
        self._ids: dict[tuple[str, int | None], int] = {}
        for f in base or []:
            if f.get("arquivo"):
                self.id(f["arquivo"], f.get("pagina"))

    def id(self, arquivo: str, pagina: int | None) -> int:
        arquivo = arquivo.strip()
        chave = (arquivo, int(pagina) if pagina is not None else None)
        if chave not in self._ids:
            self._ids[chave] = len(self.lista) + 1
            self.lista.append(Fonte(id=self._ids[chave], arquivo=arquivo, pagina=chave[1], nome=nome_fonte(arquivo)))
        return self._ids[chave]

    def tirar_citacoes(self, texto: str) -> tuple[str, list[int]]:
        """Remove as citações [arquivo, p.X-Y] do texto e devolve os números das fontes citadas."""
        ids: list[int] = []

        def trocar(m: re.Match) -> str:
            partes = [_PARTE_CITACAO.match(p) for p in m.group(1).split(";")]
            if not all(partes):
                return m.group(0)  # colchete que não é citação: fica como está
            for p in partes:
                i = self.id(p.group(1), int(p.group(2)))
                if i not in ids:
                    ids.append(i)
            return ""

        limpo = _COLCHETE.sub(trocar, texto)
        limpo = re.sub(r"\s+([.,;:])", r"\1", limpo)
        return re.sub(r"\s+", " ", limpo).strip(), ids


# ---------------------------------------------------------------------------
# Títulos
# ---------------------------------------------------------------------------
_EMOJI = re.compile(r"[\U0001F000-\U0001FAFF☀-➿️]")


def limpar_titulo(titulo: str) -> str:
    """Títulos legíveis a partir de temas digitados ou nomes de arquivo.

    'Web-02-HTML01-Introducao ao HTML' → 'Introducao ao HTML'
    'Aula-5---sensor-25-04-2013b'     → 'Aula 5 – sensor'
    'Tema: montagem de sensor'         → 'Montagem de sensor'
    """
    t = _EMOJI.sub("", titulo or "").strip()
    t = re.sub(r"^(tema|resumo|visão geral|visao geral)\s*:\s*", "", t, flags=re.IGNORECASE)
    t = _EXTENSAO.sub("", t)
    t = _DATA.sub("", t)
    t = re.sub(r"-{2,}", " – ", t)
    t = re.sub(r"(?<=\w)[-_](?=\w)", " ", t).replace("_", " ")
    palavras = re.sub(r"\s+", " ", t).strip(" -–·").split(" ")

    # Prefixo de códigos ("Web 02 HTML01 …"): corta até o último código nas 4 primeiras palavras.
    tem_digito = [bool(re.search(r"\d", p)) for p in palavras]
    if len(palavras) > 2 and any(tem_digito[:4]):
        ultimo = max(i for i, d in enumerate(tem_digito[:4]) if d)
        resto = [p for p in palavras[ultimo + 1 :] if p not in ("–", "-")]
        if palavras[0].lower() == "aula" and ultimo == 1:
            palavras = ["Aula", palavras[1], "–", *resto] if resto else palavras[:2]
        elif resto:
            palavras = resto
    t = " ".join(palavras).strip(" -–·")
    t = re.sub(r"\s*–\s*$", "", t)
    return (t[:1].upper() + t[1:]) if t else (titulo or "Resumo").strip()


# ---------------------------------------------------------------------------
# Markdown salvo → Estrutura (resumos antigos e reserva)
# ---------------------------------------------------------------------------
def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _secao(titulo: str) -> str | None:
    t = _sem_acento(titulo.lower())
    if "visao geral" in t:
        return "visao_geral"
    if "conceito" in t:
        return "conceitos"
    if "aplica" in t:
        return "aplicacoes"
    if "aten" in t:
        return "pontos_atencao"
    if "prova" in t:
        return "cai_em_prova"
    if "formula" in t:
        return "formulas"
    if "fonte" in t:
        return "fontes"
    return None


_NEGRITO = re.compile(r"\*\*(.+?)\*\*")
_TERMO_DOIS_PONTOS = re.compile(r"^\*\*(.+?)\*\*\s*[:—–-]\s*(.+)$")


def de_markdown(markdown: str, titulo: str, fontes_base: list[dict] | None = None) -> Estrutura | None:
    fontes = _Fontes(fontes_base)
    partes: dict[str, list[str]] = {}
    atual: str | None = None
    for linha in (markdown or "").splitlines():
        s = linha.strip()
        if not s:
            continue
        if s.startswith("#"):
            atual = _secao(s.lstrip("#").strip())
            continue
        if atual and atual != "fontes":
            partes.setdefault(atual, []).append(re.sub(r"^[-*•]\s+", "", s))

    def itens(chave: str) -> list[Item]:
        out = []
        for texto in partes.get(chave, []):
            limpo, ids = fontes.tirar_citacoes(texto)
            if limpo and limpo != "O material não cobre este ponto.":
                out.append(Item(texto=limpo, fontes=ids))
        return out

    visao = itens("visao_geral")
    conceitos = []
    for texto in partes.get("conceitos", []):
        limpo, ids = fontes.tirar_citacoes(texto)
        m = _TERMO_DOIS_PONTOS.match(limpo)
        if m:
            termo, explicacao = m.group(1), m.group(2)
        else:
            b = _NEGRITO.search(limpo)
            termo, explicacao = (b.group(1), limpo) if b else ("", limpo)
        conceitos.append(Conceito(termo=termo.strip()[:120], explicacao=explicacao.strip(), fontes=ids))

    if not visao and not conceitos:
        return None
    try:
        return Estrutura(
            titulo=limpar_titulo(titulo),
            visao_geral=" ".join(i.texto for i in visao) or conceitos[0].explicacao,
            conceitos=conceitos,
            aplicacoes=itens("aplicacoes"),
            pontos_atencao=itens("pontos_atencao"),
            cai_em_prova=itens("cai_em_prova"),
            fontes=fontes.lista,
            # A visão geral junta várias frases: as fontes dela vão para a lista geral.
        )
    except ValidationError:
        return None


# ---------------------------------------------------------------------------
# LLM: texto do Tutor → JSON
# ---------------------------------------------------------------------------
PROMPT_ESTRUTURAR = """\
Você converte um resumo de estudo em JSON. Use SOMENTE o conteúdo do RESUMO abaixo:
não acrescente fatos, exemplos ou fórmulas que não estejam nele.

As citações do resumo aparecem como [arquivo, p.X-Y]. Troque cada citação pelo número
da fonte correspondente na lista FONTES e coloque esses números no campo "fontes" do item.

Responda APENAS com um objeto JSON, sem texto antes ou depois, neste formato:
{
  "titulo": "título curto e claro do assunto (até 60 caracteres, sem emoji)",
  "visao_geral": "um parágrafo de 2 a 4 frases, sem citações",
  "conceitos": [{"termo": "...", "explicacao": "...", "fontes": [1]}],
  "aplicacoes": [{"texto": "...", "fontes": [2]}],
  "pontos_atencao": [{"texto": "...", "fontes": [1]}],
  "cai_em_prova": [{"texto": "...", "fontes": [1]}],
  "formulas": [{"latex": "...", "descricao": "..."}]
}

Regras:
- "cai_em_prova": escolha, entre os pontos do resumo, os que mais tendem a ser cobrados
  (definições, comparações, fórmulas, passos de procedimentos). Pode ficar vazio.
- "formulas": só fórmulas que aparecem no resumo, escritas em LaTeX (sem $). Pode ficar vazio.
- Listas sem conteúdo no resumo ficam vazias ([]). Textos sem markdown e sem citações.
"""


def mensagem_estruturar(texto: str, fontes_base: list[dict]) -> str:
    fontes = _Fontes(fontes_base)
    # As citações do texto também entram na numeração.
    fontes.tirar_citacoes(texto)
    lista = "\n".join(f"{f.id}. [{f.arquivo}, p.{f.pagina}]" for f in fontes.lista)
    return f"FONTES:\n{lista}\n\nRESUMO:\n{texto}"


_OBJETO = re.compile(r"\{.*\}", re.DOTALL)


_PALAVRA = re.compile(r"[a-zà-ÿ0-9]+")
_VAZIAS = frozenset("""a o as os de da do das dos e em no na nos nas um uma uns umas ao aos à às por para
com sem que se como entre sobre seu sua seus suas ou é são pelo pela pelos pelas""".split())


def explica_algo(termo: str, explicacao: str) -> bool:
    """False quando a explicação só repete o termo ("LAN sem fio: LAN sem fio.").

    O Tutor às vezes lista um termo do slide sem dizer nada sobre ele; o conceito sai.
    """
    do_termo = set(_PALAVRA.findall(termo.lower()))
    novas = [w for w in _PALAVRA.findall(explicacao.lower())
             if w not in do_termo and w not in _VAZIAS and len(w) > 2]
    return len(novas) >= 3


def validar_json(resposta: str, texto: str, fontes_base: list[dict], tema: str) -> Estrutura | None:
    """JSON do LLM → Estrutura validada (fontes conferidas). None se não der para confiar."""
    m = _OBJETO.search(resposta or "")
    if not m:
        return None
    try:
        bruto = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(bruto, dict):
        return None
    fontes = _Fontes(fontes_base)
    fontes.tirar_citacoes(texto)
    validos = {f.id for f in fontes.lista}
    bruto["fontes"] = [f.model_dump() for f in fontes.lista]
    bruto["titulo"] = limpar_titulo(str(bruto.get("titulo") or tema))
    try:
        e = Estrutura.model_validate(bruto)
    except ValidationError:
        return None
    # Números de fonte que não existem são descartados; textos ficam sem citações perdidas.
    for lista in (e.conceitos, e.aplicacoes, e.pontos_atencao, e.cai_em_prova):
        for item in lista:
            item.fontes = [i for i in dict.fromkeys(item.fontes) if i in validos]
            if isinstance(item, Conceito):
                item.explicacao = fontes.tirar_citacoes(item.explicacao)[0]
            else:
                item.texto = fontes.tirar_citacoes(item.texto)[0]
    e.visao_geral = fontes.tirar_citacoes(e.visao_geral)[0]
    e.conceitos = [c for c in e.conceitos if explica_algo(c.termo, c.explicacao)]
    if not e.conceitos and not e.aplicacoes and not e.pontos_atencao and not e.cai_em_prova:
        return None
    return e


# ---------------------------------------------------------------------------
# Resposta da API
# ---------------------------------------------------------------------------
def resumo_json(r: dict, com_materia: bool = False) -> dict:
    """Linha do banco → JSON do front, com título limpo e a estrutura (salva ou convertida)."""
    estrutura = None
    if r.get("estrutura"):
        try:
            estrutura = Estrutura.model_validate_json(r["estrutura"])
        except ValidationError:
            estrutura = None
    if estrutura is None:
        estrutura = de_markdown(r["conteudo"], r.get("tema") or r["titulo"])
    saida = {
        "id": r["id"],
        "titulo": estrutura.titulo if estrutura else limpar_titulo(r["titulo"]),
        "criadoEm": r["criadoEm"],
        "conteudo": r["conteudo"],
        "estrutura": estrutura.model_dump() if estrutura else None,
    }
    if com_materia:
        saida["materiaId"] = str(r["course_id"])
    return saida
