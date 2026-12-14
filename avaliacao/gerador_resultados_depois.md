# Avaliação do gerador: depois das correções de 09/12

Código do branch `gerador-correcoes` com "cortar e completar", checagem
sem LLM, dificuldade (padrão `medio`), anti-repetição e contador de cota. Mesmos dados
(curso 94256 sincronizado e indexado em 09/12) e mesmos temas de
`gerador_resultados_antes.md`. Uma geração por tema. Tokens do 20b: 97 mil
(73,6 mil com 5 questões + 23,7 mil com 10).

**Limite da comparação:** uma geração por tema, e o LLM varia de uma chamada para
outra (por exemplo, "fundamentos da qualidade" saiu `sem_material` antes e `ok` agora,
sem mudança que explique isso). Diferenças de 1 ou 2 temas são ruído.

A correção das strings vazias (`3d038ad`) entrou **depois** da rodada de 5 questões e
**antes** da de 10. Na rodada de 5, os itens `""` aparecem como "outra".

## 5 questões por tema

| grupo | tema | pedidas | vindas por chamada | status | chamadas | falhas | tokens | tempo (s) | correta antes → depois |
|---|---|---|---|---|---|---|---|---|---|
| dentro | modelo OSI | 5 | 5 | ok | 1 | — | 4288 | 10.8 | CAC → ADA |
| dentro | conceitos básicos de comunicação de dados | 5 | 0 | sem_material | 1 | — | 3490 | 0.9 | — |
| dentro | camada física | 5 | 5 | ok | 1 | — | 4378 | 2.2 | CBB → BAC |
| dentro | camada de enlace | 5 | 5 | ok | 1 | — | 4047 | 1.8 | AAC → BCA |
| dentro | camada de rede | 5 | 9 | ok | 1 | outra, outra, outra, outra | 4461 | 2.0 | BCB → BDD |
| dentro | modalidades de comutação | 5 | 9 | ok | 1 | outra, outra, outra, outra | 3969 | 2.3 | BAA → CAD |
| dentro | camada de transporte | 5 | 5 | ok | 1 | — | 4232 | 2.0 | BABD → CDDD |
| dentro | camada de aplicação | 5 | 0 | sem_material | 1 | — | 3406 | 1.0 | — |
| dentro | gerência de redes | 5 | 5 | erro | 2 | JSON recusado pelo Groq (400), descartada: alternativas quase iguais, quantidade errada | 4575 | 10.9 | — |
| dentro | segurança de redes | 5 | 9, 4 | erro | 2 | outra, outra, outra, outra, descartada: alternativas quase iguais, quantidade errada, referência inventada, outra, outra, tipo não pedido, quantidade errada | 8872 | 11.5 | — |
| fora | fundamentos da qualidade | 5 | 5 | ok | 1 | — | 4369 | 2.0 | BDC → DCD |
| fora | gestão da qualidade | 5 | 5, 1 | ok | 2 | descartada: alternativas quase iguais, quantidade errada | 8759 | 11.9 |  → AB |
| fora | normas ISO 9000 | 5 | 0 | sem_material | 1 | — | 3487 | 0.7 | — |
| fora | norma ISO/IEC 25010 | 5 | 0 | sem_material | 1 | — | 3852 | 1.4 | — |
| fora | norma ISO/IEC/IEEE 12207 | 5 | 0 | sem_material | 1 | — | 3902 | 0.8 | — |
| fora | modelo de qualidade CMMI | 5 | 0 | sem_material | 1 | — | 3506 | 1.2 | — |


## Resumo

- Temas de dentro (10): ok 6 · sem_material 2 · erro 2
- Temas de fora (6): ok 2 · sem_material 4 · erro 0 (o esperado é tudo em sem_material)
- ok na 1ª tentativa: 7 de 8
- Retentativas: 3 (motivos: outra 14, quantidade errada 4, descartada: alternativas quase iguais 3, JSON recusado pelo Groq (400) 1, referência inventada 1, tipo não pedido 1)
- Tempo por geração: média 4.0 s, máximo 11.9 s
- Tokens do Groq: total 73593, média por geração que chamou o LLM 4600
- Múltiplas com aviso de correta sem apoio no trecho: 5 de 24
- Letra correta antes de embaralhar: A 6 · B 8 · C 6 · D 2
- Letra correta depois de embaralhar: A 6 · B 4 · C 5 · D 9

## 10 questões por tema

| grupo | tema | pedidas | vindas por chamada | status | chamadas | falhas | tokens | tempo (s) | correta antes → depois |
|---|---|---|---|---|---|---|---|---|---|
| dentro | camada de enlace | 10 | 10 | ok | 1 | — | 4841 | 8.2 | BBCBCB → AADBCD |
| dentro | camada de rede | 10 | 10, 1 | ok | 2 | descartada: alternativas quase iguais, quantidade errada | 9607 | 4.5 | B → BDADCCC |
| dentro | camada de transporte | 10 | 10, 1 | ok | 2 | referência inventada, quantidade errada | 9203 | 11.1 | B → CDACDC |


## Resumo

- Temas de dentro (3): ok 3 · sem_material 0 · erro 0
- Temas de fora (0): ok 0 · sem_material 0 · erro 0 (o esperado é tudo em sem_material)
- ok na 1ª tentativa: 1 de 3
- Retentativas: 2 (motivos: quantidade errada 2, descartada: alternativas quase iguais 1, referência inventada 1)
- Tempo por geração: média 7.9 s, máximo 11.1 s
- Tokens do Groq: total 23651, média por geração que chamou o LLM 7884
- Múltiplas com aviso de correta sem apoio no trecho: 1 de 19
- Letra correta antes de embaralhar: A 0 · B 6 · C 2 · D 0
- Letra correta depois de embaralhar: A 4 · B 2 · C 7 · D 6

## Antes × depois

| métrica | antes | depois |
|---|---|---|
| 5 questões, temas de dentro: ok / sem_material / erro | 8 / 2 / 0 | 6 / 2 / 2 |
| 5 questões, temas de fora gerando questões (deveria ser 0) | 1 de 6 | 2 de 6 |
| 10 questões: ok / sem_material / erro | 2 / 1 / 0 | 3 / 0 / 0 |
| "camada de rede" com 10 | 1 questão inválida derrubou as 10 e refez tudo | 1 descartada, 2ª chamada pediu só 1 |
| tokens por geração (média, 5 / 10 questões) | 4199 / 5675 | 4600 / 7884 |
| resposta cortada (`length`) | 0 | 0 |
| múltiplas com aviso "correta sem apoio no trecho" | 4 de 42 (mesma regra, aplicada depois) | 5 de 24 e 1 de 19 |

## O que a rodada mostrou

- **Strings vazias entre as questões** [Certeza, resposta crua inspecionada]: o
  gpt-oss-20b devolve `[{q1}, "", {q2}, "", ...]`. É o "veio 9 para 5" da linha de
  base. Corrigido em `3d038ad`: o validador ignora strings vazias.
- **Os 2 erros de dentro** vêm de gastar as 2 tentativas: em "gerência de redes" a 1ª
  chamada foi recusada pelo Groq (400, JSON inválido) e a 2ª trouxe 5 com 1 descartada
  (alternativas quase iguais), ficando 4 de 5. Em "segurança de redes" a 2ª chamada
  (completar 1) veio malformada.
- **Descarte por alternativas quase iguais** aconteceu 4 vezes. O único com a
  similaridade registrada (`3d038ad` passou a mostrar) foi 1,000: alternativas
  idênticas de verdade.
- **10 questões ficaram melhores**: os 3 temas saíram `ok`; os 2 que precisaram de 2ª
  chamada pediram só 1 questão em vez de refazer 10.
- **Tokens por geração subiram** (média 7,9 mil com 10) porque a 2ª chamada reenvia os
  trechos; ainda assim é menos que refazer tudo (9,5 mil antes em "camada de rede").
- **Temas sem material e falso positivo de fora** continuam: a causa está no RAG, não
  no gerador (investigação abaixo).

## Investigação: temas de dentro sem material e temas de fora aceitos

1. **"camada de aplicação"**: o filtro de páginas "título" (`src/rag/chunking.py`,
   `filtrar_paginas`) descarta toda página com mais da metade das linhas repetidas em
   outro PDF, e descarta **as duas cópias**. O Cap07 repete páginas do Cap05a (DNS,
   FTP, SMTP), então sobrou 1 trecho do Cap07 e nenhum sobre DNS no índice. A regra
   descartou 140 de 626 páginas (75 com 200+ caracteres), incluindo as 38 páginas de
   cada uma das 2 cópias da Camada Física (`Cap03` e `Cap03-1`).
2. **"conceitos básicos de comunicação de dados"**: os 10 trechos mais parecidos são
   capa, agenda repetida (p2, p3 e p15 iguais), ementa e bibliografia, porque o título
   do tema está escrito neles e o nome da disciplina contém "Comunicação de Dados". O
   conteúdo (sinal, Nyquist) aparece só na 20ª posição. O LLM recusou com razão.
3. **Temas de fora aceitos**: o E5 não separa os grupos (menor score de dentro 0,839,
   maior de fora 0,850), então nenhum `SCORE_MINIMO` resolve. Uma regra sem LLM, "toda
   palavra de conteúdo do tema aparece nos trechos selecionados", barrou 8 de 10 temas
   de fora testados (deixou passar "fundamentos da qualidade" e "aprendizado de
   máquina") e passou 14 de 15 de dentro (falhou só "camada de aplicação", pelo item 1).

## Correções aplicadas depois desta medição (ainda sem nova rodada no Groq)

| commit | o quê | medido sem Groq |
|---|---|---|
| `3d038ad` | ignora strings vazias entre as questões | — |
| `fc22653` | 3 tentativas; para na hora com 429 de limite diário | — |
| `e8434c2` | RAG: página copiada de outro PDF fica uma vez (regra "duplicada") | páginas no índice 486 → 551; score de "camada física" 0,850 → 0,896, de "camada de aplicação" 0,839 → 0,856 (trecho principal passou a ser a página certa) |
| `8e71875` | gerador busca 30 trechos, tira quase-repetidos, manda até 20; tema sem as palavras nos trechos vira `sem_material` sem chamar o Groq | regra das palavras: 20 de 20 temas de dentro passam, 10 de 12 de fora são barrados |

Falta rodar `scripts/avaliar_gerador.py` de novo com esses commits. Não coube na cota
do dia 09/12 (o gpt-oss-20b já tinha uns 186 mil dos 200 mil tokens gastos entre a
linha de base, esta rodada e a inspeção da resposta crua).

**Índices já existentes não se atualizam sozinhos com a regra "duplicada"**: o
`indexar.py` só reindexa quando os PDFs mudam. Quem já tem o curso indexado precisa
rodar `python scripts/indexar.py <curso> --forcar`.

## Rodada 2 (10/12): com as correções de 09/12 e o índice reindexado

Mesmos temas e quantidades. Commits até `8e71875` (a sugestão de termo, `a472981`, não
muda a geração). Tokens do 20b: 85 mil (64,5 mil com 5 questões + 20,6 mil com 10).

### 5 questões por tema

| grupo | tema | pedidas | vindas por chamada | status | chamadas | falhas | tokens | tempo (s) | correta antes → depois |
|---|---|---|---|---|---|---|---|---|---|
| dentro | modelo OSI | 5 | 5 | ok | 1 | — | 5537 | 90.5 | CCB → BAA |
| dentro | conceitos básicos de comunicação de dados | 5 | 5 | erro | 3 | descartada: alternativas quase iguais, quantidade errada, limite do Groq (429), limite do Groq (429) | 6172 | 10.0 | — |
| dentro | camada física | 5 | 5 | ok | 1 | — | 6066 | 3.4 | BBB → DBB |
| dentro | camada de enlace | 5 | 5 | ok | 1 | — | 5901 | 2.5 | CBB → BDC |
| dentro | camada de rede | 5 | 5 | ok | 1 | — | 6132 | 2.9 | BBB → ACC |
| dentro | modalidades de comutação | 5 | 5 | erro | 3 | questão inválida, quantidade errada, limite do Groq (429), limite do Groq (429) | 5330 | 3.3 | — |
| dentro | camada de transporte | 5 | 9 | ok | 1 | — | 5659 | 2.6 | BBB → BDA |
| dentro | camada de aplicação | 5 | 5 | ok | 1 | — | 5502 | 2.7 | CBD → CBD |
| dentro | gerência de redes | 5 | 5 | ok | 1 | — | 5945 | 2.6 | BBBA → BDBB |
| dentro | segurança de redes | 5 | 5 | ok | 1 | — | 6325 | 4.2 | BAA → AAC |
| fora | fundamentos da qualidade | 5 | 9 | ok | 1 | — | 5975 | 2.4 | CDB → BAC |
| fora | gestão da qualidade | 5 | — | sem_material | 0 | — | — | 0.1 | — |
| fora | normas ISO 9000 | 5 | — | sem_material | 0 | — | — | 0.1 | — |
| fora | norma ISO/IEC 25010 | 5 | — | sem_material | 0 | — | — | 0.1 | — |
| fora | norma ISO/IEC/IEEE 12207 | 5 | — | sem_material | 0 | — | — | 0.3 | — |
| fora | modelo de qualidade CMMI | 5 | — | sem_material | 0 | — | — | 0.1 | — |


- Temas de dentro (10): ok 8 · sem_material 0 · erro 2
- Temas de fora (6): ok 1 · sem_material 5 · erro 0 (o esperado é tudo em sem_material)
- ok na 1ª tentativa: 9 de 9
- Retentativas: 4 (motivos: limite do Groq (429) 4, quantidade errada 2, descartada: alternativas quase iguais 1, questão inválida 1)
- Tempo por geração: média 8.0 s, máximo 90.5 s
- Tokens do Groq: total 64544, média por geração que chamou o LLM 5868
- Múltiplas com aviso de correta sem apoio no trecho: 1 de 28
- Letra correta antes de embaralhar: A 3 · B 18 · C 5 · D 2
- Letra correta depois de embaralhar: A 7 · B 10 · C 6 · D 5

### 10 questões por tema

| grupo | tema | pedidas | vindas por chamada | status | chamadas | falhas | tokens | tempo (s) | correta antes → depois |
|---|---|---|---|---|---|---|---|---|---|
| dentro | camada de enlace | 10 | 10 | erro | 3 | referência inventada, quantidade errada, limite do Groq (429), limite do Groq (429) | 7053 | 10.9 | — |
| dentro | camada de rede | 10 | 10 | ok | 1 | — | 7039 | 3.9 | BCCBACA → ACADBDA |
| dentro | camada de transporte | 10 | 10 | ok | 1 | — | 6501 | 3.3 | BDCB → ADAC |


- Temas de dentro (3): ok 2 · sem_material 0 · erro 1
- Temas de fora (0): ok 0 · sem_material 0 · erro 0 (o esperado é tudo em sem_material)
- ok na 1ª tentativa: 2 de 2
- Retentativas: 2 (motivos: limite do Groq (429) 2, referência inventada 1, quantidade errada 1)
- Tempo por geração: média 6.0 s, máximo 10.9 s
- Tokens do Groq: total 20593, média por geração que chamou o LLM 6864
- Múltiplas com aviso de correta sem apoio no trecho: 2 de 11
- Letra correta antes de embaralhar: A 2 · B 4 · C 4 · D 1
- Letra correta depois de embaralhar: A 5 · B 1 · C 2 · D 3

### Antes × 09/12 × 10/12

| métrica | antes | 09/12 | 10/12 |
|---|---|---|---|
| 5 questões, dentro: ok / sem_material / erro | 8 / 2 / 0 | 6 / 2 / 2 | **8 / 0 / 2** |
| 5 questões, fora gerando questões (deveria ser 0) | 1 de 6 | 2 de 6 | **1 de 6** (5 barrados sem chamar o Groq) |
| 10 questões: ok / sem_material / erro | 2 / 1 / 0 | 3 / 0 / 0 | 2 / 0 / 1 |
| ok na 1ª chamada (entre as que saíram ok) | 7 de 9 | 7 de 8 | **9 de 9** (5) e 2 de 2 (10) |
| tokens por geração que chamou o LLM (5 / 10) | 4199 / 5675 | 4600 / 7884 | 5868 / 6864 |
| múltiplas com aviso "correta sem apoio" | 4 de 42 | 5 de 24 | 1 de 28 e 2 de 11 |

### O que a rodada 2 mostrou

- **Os 2 temas de dentro que eram `sem_material` agora geram**: "camada de aplicação"
  saiu ok (efeito da regra "duplicada" no RAG) e "conceitos básicos de comunicação de
  dados" trouxe 4 questões válidas na 1ª chamada (efeito dos 30 trechos sem
  quase-repetidos); só não completou por causa do problema abaixo.
- **Os 3 erros são todos 429 de limite POR MINUTO** [Certeza, mensagem do Groq: "tokens
  per minute (TPM): Limit 8000, Used 5025, Requested 5501. Please try again in
  18.945s"]. Com até 20 trechos, cada chamada pede ~5,5–6 mil tokens; quando falta 1
  questão, a chamada de completar sai logo depois da 1ª e estoura os 8 mil por minuto.
  O código tenta de novo na hora, e as 2 tentativas restantes caem no mesmo 429. Este
  problema foi criado pelo aumento de trechos (`8e71875`) junto com as 3 tentativas
  (`fc22653`): sem ele, os 3 temas teriam ido para a chamada de completar.
- **"fundamentos da qualidade" continua passando**: as duas palavras aparecem nos
  trechos recuperados ("fundamentos" está no nome da disciplina), então a barreira não
  pega, e o LLM gerou questões.
- A barreira de tema fora barrou 5 de 6 temas de fora sem gastar tokens.

## Sugestão de termo para tema barrado (`a472981`, sem Groq)

E5 local comparando a palavra que faltou (na grafia do aluno) com as palavras dos
trechos; sugere só se todas as que faltaram têm parecida com similaridade >= 0,96.
Medido em 10/12 no curso 94256 (1 a 2 s por tema barrado, depois de o E5 carregar):

| tema | sugestões |
|---|---|
| gestão de redes | gerenciamento de redes; administração de redes |
| camada de aplicativos | camada de aplicações |
| gestão da qualidade | gerenciamento da qualidade; administração da qualidade (ruim) |
| cálculo diferencial | matemática diferente (ruim) |
| programação orientada a objetos | programação orientado a objetos (ruim) |
| receita de bolo, normas ISO 9000, CMMI, história do Brasil, banco de dados relacional, cabeamento estruturado | nenhuma |

Com a grafia sem acento ("gestao"), o E5 errava: a 1ª sugestão era "precisa". As
sugestões ruins aparecem só como botão; o aluno decide se usa.

## Rodada 3 (10/12): espera de até 30 s e completar com menos trechos (`ea68da0`)

Só os 3 temas que deram erro na rodada 2. Tokens do 20b: ~18 mil pelo contador local (que não conta as chamadas recusadas com 400 e 429).

| tema | pedidas | status | chamadas | falhas | tokens |
|---|---|---|---|---|---|
| conceitos básicos de comunicação de dados | 5 | **ok** | 1 | — | 5756 |
| modalidades de comutação | 5 | erro | 3 | JSON sem a lista "questoes"; Groq recusou o JSON (400); 429 por minuto pedindo 31,9 s | 5266 |
| camada de enlace | 10 | **ok** | 1 | — | 6842 |

- "conceitos básicos de comunicação de dados" saiu `ok` pela primeira vez em todas as
  rodadas (era `sem_material` antes e em 09/12).
- "modalidades de comutação" falhou por outro caminho: as 2 primeiras chamadas vieram
  com JSON inválido (nenhuma questão aceita, então as 3 chamadas foram do tamanho
  cheio), e a 3ª levou 429 pedindo 31,9 s, logo acima do teto de 30 s. Nesse caso não
  houve chamada de completar.
- Nesta rodada nenhum tema precisou completar, então a espera e o completar menor não
  foram exercitados com o Groq de verdade (só nos testes com dublês).

## Rodada 4 (14/12): branch juntado à integração, espera de até 60 s (`38760d2`)

Os mesmos 3 temas da rodada 3, já no branch `integracao-gerador`. Tokens do 20b:
~17,7 mil pelo contador local (que não conta as chamadas recusadas com 400 e 429).

| tema | pedidas | status | chamadas | falhas | tokens | tempo (s) |
|---|---|---|---|---|---|---|
| conceitos básicos de comunicação de dados | 5 | **ok** | 1 | — | 5629 | 66,6 |
| modalidades de comutação | 5 | **ok** | 1 | — | 5270 | 9,3 |
| camada de enlace | 10 | **ok** | 2 | JSON recusado pelo Groq (400) | 6771 | 58,0 |

- Os 3 temas saíram `ok`, inclusive "modalidades de comutação", que deu erro nas rodadas 2 e 3.
  Nesta rodada ele acertou na 1ª chamada; o modelo devolveu 9 questões e o gerador ficou com 5.
- "camada de enlace" (10) precisou de uma 2ª chamada depois de um 400 do Groq, e completou.
- O relatório não mostra se houve espera por 429 de limite por minuto. Os 66,6 s do 1º
  tema incluem carregar o modelo E5. Então a espera de até 60 s continua sem prova com o
  Groq de verdade; ela só foi exercitada nos testes com dublês.
- 3 temas é pouco para dizer que o erro sumiu: mostra que esses casos não falham sempre.
