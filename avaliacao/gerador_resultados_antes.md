# Avaliação do gerador: linha de base antes das correções de 09/12

Código do commit `6156232` (antes de "cortar e completar", da checagem e das demais
mudanças de 09/12), com o curso 94256 sincronizado do Canvas e indexado em 09/12.
Uma geração por tema. Orçamento: uns 100 mil tokens do `openai/gpt-oss-20b`
(gastos: 84 mil).

**Atenção ao comparar com `gerador_resultados.md` (26/11):** os dados mudaram. A
sincronização de 09/12 reclassificou os PDFs (classificador por LLM). Por exemplo,
"Fund_Redes_Cap02 - Modelo OSI" ficou em `trabalho`, que o gerador não consulta.
A comparação que vale é antes × depois com os mesmos dados
(`gerador_resultados_depois.md`).

## 5 questões por tema

| grupo | tema | pedidas | vindas por chamada | status | chamadas | falhas | tokens | tempo (s) | correta antes → depois |
|---|---|---|---|---|---|---|---|---|---|
| dentro | modelo OSI | 5 | 9, 5 | ok | 2 | quantidade errada | 8042 | 9.3 | CCC → DDC |
| dentro | conceitos básicos de comunicação de dados | 5 | 0 | sem_material | 1 | — | 3207 | 0.9 | — |
| dentro | camada física | 5 | 5 | ok | 1 | — | 3937 | 2.0 | CBB → BDD |
| dentro | camada de enlace | 5 | 5 | ok | 1 | — | 3750 | 1.8 | ABC → ACC |
| dentro | camada de rede | 5 | 5 | ok | 1 | — | 4291 | 3.1 | CCB → CAD |
| dentro | modalidades de comutação | 5 | 5 | ok | 1 | — | 3542 | 2.0 | ABB → ABA |
| dentro | camada de transporte | 5 | 5, 5 | ok | 2 | referência inventada | 7909 | 3.0 | BCB → BBB |
| dentro | camada de aplicação | 5 | 0 | sem_material | 1 | — | 3125 | 1.1 | — |
| dentro | gerência de redes | 5 | 5 | ok | 1 | — | 4153 | 1.8 | BBB → CAA |
| dentro | segurança de redes | 5 | 5 | ok | 1 | — | 4069 | 1.9 | ACB → AAD |
| fora | fundamentos da qualidade | 5 | 0 | sem_material | 1 | — | 3251 | 0.8 | — |
| fora | gestão da qualidade | 5 | 5 | ok | 1 | — | 4285 | 2.0 | BAA → BBD |
| fora | normas ISO 9000 | 5 | 0 | sem_material | 1 | — | 3203 | 0.9 | — |
| fora | norma ISO/IEC 25010 | 5 | 0 | sem_material | 1 | — | 3568 | 1.1 | — |
| fora | norma ISO/IEC/IEEE 12207 | 5 | 0 | sem_material | 1 | — | 3618 | 1.2 | — |
| fora | modelo de qualidade CMMI | 5 | 0 | sem_material | 1 | — | 3227 | 0.9 | — |

## Resumo

- Temas de dentro (10): ok 8 · sem_material 2 · erro 0
- Temas de fora (6): ok 1 · sem_material 5 · erro 0 (o esperado é tudo em sem_material)
- ok na 1ª tentativa: 7 de 9
- Retentativas: 2 (motivos: quantidade errada 1, referência inventada 1)
- Tempo por geração: média 2.1 s, máximo 9.3 s
- Tokens do Groq: total 67177, média por geração que chamou o LLM 4199
- Letra correta antes de embaralhar: A 5 · B 13 · C 9 · D 0
- Letra correta depois de embaralhar: A 8 · B 7 · C 5 · D 7

## 10 questões por tema

| grupo | tema | pedidas | vindas por chamada | status | chamadas | falhas | tokens | tempo (s) | correta antes → depois |
|---|---|---|---|---|---|---|---|---|---|
| dentro | camada de enlace | 10 | 10 | ok | 1 | — | 4380 | 11.0 | CCCBABB → ABABBDC |
| dentro | camada de rede | 10 | 10, 10 | ok | 2 | outra | 9490 | 4.5 | CCBBCACC → CDDCDDDC |
| dentro | camada de transporte | 10 | 0 | sem_material | 1 | — | 3156 | 0.8 | — |

## Resumo

- Temas de dentro (3): ok 2 · sem_material 1 · erro 0
- Temas de fora (0): ok 0 · sem_material 0 · erro 0 (o esperado é tudo em sem_material)
- ok na 1ª tentativa: 1 de 2
- Retentativas: 1 (motivos: outra 1)
- Tempo por geração: média 5.4 s, máximo 11.0 s
- Tokens do Groq: total 17026, média por geração que chamou o LLM 5675
- Letra correta antes de embaralhar: A 2 · B 5 · C 8 · D 0
- Letra correta depois de embaralhar: A 2 · B 3 · C 4 · D 6

## O que a linha de base mostrou

- **Nenhuma resposta cortada (`finish_reason=length`)**, nem com 10 questões (máximo
  de 5,7 mil tokens numa chamada). Gerar em lotes não é necessário.
- **Quantidade errada e questão inválida ainda derrubam a resposta inteira**:
  "modelo OSI" veio com 9 questões para 5 pedidas, e "camada de rede" (10) perdeu
  10 questões por causa de 1 com alternativas fora de A a D.
- **Dois temas de dentro saíram `sem_material`** com 5 questões ("conceitos básicos
  de comunicação de dados" e "camada de aplicação"), e "camada de transporte" com
  10. Nesses casos o LLM recusou (gastou tokens).
- **Um tema de fora gerou questões**: "gestão da qualidade" virou questões sobre
  *gerência* de redes (TMN), que o material cobre.
- **Alternativa que cita outras**: uma correta "Ambos A e B" só não foi embaralhada
  porque outra alternativa dizia "anteriores" (corrigido em `a5cd2fc`).
- **Correta sem nenhuma palavra do trecho**: 4 de 42 múltiplas (a regra de aviso da
  checagem pegaria essas 4).

## Similaridade do E5 (para os cortes da checagem)

Medida nas questões geradas acima (texto das questões analisado só localmente):

| pares | n | mínimo | mediana | p95 | máximo |
|---|---|---|---|---|---|
| enunciados do mesmo simulado | 180 | 0,858 | 0,913 | 0,951 | 0,979 |
| alternativas da mesma questão | 252 | 0,837 | 0,907 | 0,966 | 0,977 |

Os pares mais altos de enunciados (0,979 e 0,970) são perguntas diferentes, e os de
alternativas são distratores legítimos ("Camada de Rede" × "Camada de Enlace", 0,973).
Nenhum par repetido de verdade apareceu. Por isso os cortes ficam em 0,985, acima
de todo par legítimo: o E5 só pega texto quase idêntico, e a proteção principal
contra repetição é o texto normalizado igual.
