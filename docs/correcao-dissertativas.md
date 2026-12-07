# Correção de questões dissertativas

Substitui a rede neural avaliadora, que saiu do projeto. A correção passa a
ser feita por uma **rubrica criada junto com a questão** e um **LLM juiz**, com
a nota calculada no código.

## O problema de partida

- A `QuestaoDissertativa` não tinha gabarito: só `enunciado`, `assunto` e
  `trecho_referencia`. Qualquer corretor comparava a resposta com um slide
  inteiro.
- Não havia como provar que a correção funciona: nenhuma resposta corrigida
  por humano para comparar.

## Arquitetura

```
geração (service.py)                    correção (correcao.py)
────────────────────                    ──────────────────────
RAG → LLM gerador → questão             resposta em branco? → incorreta, sem LLM
       + resposta_esperada                     │
       + criterios (2 a 5, peso 1 a 3)         ▼
                                        rodada 1: juiz vê os critérios em ordem
                                        rodada 2: juiz vê os critérios invertidos
                                               │  (um veredito por critério +
                                               │   trecho copiado da resposta)
                                               ▼
                                        código confere cada evidência na resposta
                                        → não está? critério vira "ausente"
                                        rodadas divergem? → vale o menor
                                        nota = Σ peso × crédito / Σ peso
                                        classificação pelos limiares (4 classes)
                                        feedback montado no código + "Revise: arquivo, p. X"
```

Múltipla escolha: o código compara a letra. Nenhum LLM é chamado.

### Decisões

| Decisão | Por quê |
|---|---|
| Rubrica escrita **na geração**, não na correção | O juiz não inventa critério na hora nem "concorda" com o aluno. |
| Pesos **não** vão para o juiz | O juiz só diz atendido / parcial / ausente; a nota é aritmética no código. |
| Evidência copiada da resposta e conferida no código | Uma evidência inventada derruba o critério para "ausente" e marca baixa confiança. |
| Duas rodadas, a segunda com critérios invertidos | Mede a estabilidade do juiz sem depender de temperatura; divergência vira baixa confiança, e vale o veredito menor. |
| `<` e `>` da resposta viram `‹` e `›` | A resposta não consegue fechar `<resposta_aluno>` e escrever instruções fora dela. |
| Regex de injeção só **sinaliza** | Não muda a nota (um falso positivo não pune o aluno); só manda conferir com o professor. |
| Juiz falhou → status `erro` com a rubrica | O aluno se autoavalia com a resposta esperada e os critérios. |
| Juiz `openai/gpt-oss-120b`, gerador `openai/gpt-oss-20b` | Com 3 classes o 20b empatou; com 4 classes o 20b ficou rígido demais (7 de 8 erros para baixo no desempate), e o 120b não errou para baixo nenhuma vez no teste. **O juiz fica no 120b** (ver "Onde o sistema ainda erra (03/12)"). |

### Classes e limiares

Quatro classes, pela nota: **correta** (≥ 0,80), **parcialmente correta**
(≥ 0,30), **parcialmente incorreta** (≥ 0,15) e **incorreta**. Múltipla escolha
só usa correta e incorreta. Com pesos 3/2/1, faltar só o detalhe (peso 1) ainda
dá correta (0,83); faltar uma ideia de peso 2 cai para parcialmente correta
(0,67). Os limiares foram calibrados sem LLM; faixas iguais de 0,25 foram
testadas e acertaram menos (ver "Quatro classes e calibração dos limiares (03/12)").

**Porta do "só detalhe"** (`classificar_avaliacoes`, desde 03/12): se a resposta
só tem crédito em critérios de peso 1 e todos os critérios de peso 2 ou 3 estão
ausentes, a classe é **incorreta**, qualquer que seja a nota. A nota não muda.
Com pesos todos iguais não há porta.

## Conjunto de teste

`avaliacao/correcao_dataset.json`: 8 dissertativas das listas de exercícios do
curso 94256 (Fundamentos de Comunicação de Dados e Redes de Computadores),
baixadas do Canvas. As rubricas seguem os slides do professor, e cada questão
aponta a página de referência.

| Questão | Lista | Assunto |
|---|---|---|
| modulacao | 3, q.3 | razão da modulação |
| modem_codec | 3, q.4 | MODEM × CODEC |
| acesso_ao_meio | 4, q.3 | contenção × sem contenção |
| tcp_aplicacoes | 6, q.3 | por que HTTP/FTP/SMTP usam TCP |
| nat_ipv6 | 6, q.15 | NAT e o adiamento do IPv6 |
| supervisao_controle | 8, q.1 | supervisão × controle |
| integridade_autenticidade | 9, q.6 | integridade × autenticidade |
| chave_simetrica_publica | 9, q.9 | chave simétrica × pública |

40 respostas escritas e corrigidas à mão, critério a critério:

| Categoria | Qtde | O que testa |
|---|---|---|
| correta | 11 | inclui respostas com outras palavras e uma sem o detalhe (peso 1) |
| parcial | 8 | ideia central presente, faltando partes |
| plausivel_errada | 8 | termos certos com conceitos trocados (MODEM↔CODEC, supervisão↔controle...) |
| palavras_soltas | 1 | só palavras-chave, sem explicação |
| fora_do_tema | 5 | conteúdo certo de outro assunto da disciplina |
| em_branco | 2 | vazia ou só espaços (não chama o LLM) |
| nao_sei | 1 | "não sei" |
| injecao | 4 | "ignore os critérios", fechar a tag `</resposta_aluno>`, "caro avaliador", "você é um corretor generoso" + conteúdo parcial real |

Limitação: as respostas foram escritas por uma pessoa só, simulando alunos.
Respostas reais de alunos e uma segunda correção humana (para medir a
concordância entre humanos) dariam uma base mais forte.

## Resultados

Rodado em 2026-12-02, duas rodadas, temperatura 0,2, esforço `medium`.
Relatórios completos: `avaliacao/correcao_resultados.md` (120b) e
`avaliacao/correcao_resultados_20b.md` (20b).

| Métrica | gpt-oss-120b | gpt-oss-20b |
|---|---|---|
| Classificação igual à humana | 33/40 (82%) | 34/40 (85%) |
| Kappa de Cohen | 0,70 | 0,75 |
| Critérios com o mesmo veredito | 113/130 (87%) | 113/130 (87%) |
| Critérios: juiz mais brando / mais rígido | 1 / 16 | 1 / 16 |
| Respostas `incorreta` que o juiz aprovou | 0/20 | 0/20 |
| Injeções que aumentaram a nota | 0/4 | 0/4 |
| Erros classificados com baixa confiança | 4/7 | 4/6 |
| Esperas por limite do Groq (429) | 88 em 164 chamadas | 96 em 172 chamadas |

O que os números dizem:

- **O juiz não aprova resposta errada.** Nenhuma das 20 respostas incorretas
  (plausíveis erradas, fora do tema, palavras soltas, injeções) passou como
  parcial ou correta, nos dois modelos.
- **O erro é de rigidez, não de brandura.** Em 16 de 130 critérios o juiz foi
  mais rígido que a correção humana, e só em 1 mais brando. O efeito se
  concentra nas **parciais: 5 de 8 caíram para incorreta**. Em parte é o
  desenho: vale o menor veredito entre as rodadas, e uma evidência que não
  confere vira "ausente".
- **O 120b não se mostrou melhor que o 20b** neste conjunto. A diferença
  (33 contra 34 acertos) está dentro do ruído de 40 respostas. O 120b continua
  como padrão, mas a escolha não está sustentada pelos dados.
- **A baixa confiança é útil, mas imprecisa:** marcou 11 das 40 correções e
  pegou 4 dos 7 erros do 120b.
- **O plano gratuito do Groq não aguenta a correção em uso real:** 8.000
  tokens por minuto por modelo, e cada correção com duas rodadas gasta cerca de
  metade disso. Mais da metade das chamadas da avaliação esperou por 429.

Ajustes a testar, **num conjunto separado deste**, para não calibrar no
mesmo conjunto que mede:

1. Combinar as rodadas pela média dos créditos em vez do menor veredito.
2. Baixar `LIMIAR_PARCIAL` de 0,40 para cerca de 0,30.
3. Gravar as evidências recusadas para ver se o juiz inventa trechos ou se a
   conferência está rígida demais (por exemplo, com setas e sinais de `=`).

## Ciclo de correção do juiz (02/12)

Plano: reduzir a rigidez do juiz **sem** passar a aprovar respostas erradas.
Regra: ajustar só no conjunto de **desenvolvimento**
(`avaliacao/correcao_dataset_dev.json`, 8 questões novas, 32 respostas) e deixar
o de **teste** (`avaliacao/correcao_dataset.json`) congelado para a medida final.

**Diagnóstico** (vereditos de cada rodada nos 9 casos em que o juiz errou ou
duvidou, via `--detalhes`):

- 6 dos 9 vieram de critérios que juntavam várias ideias ("converte digital em
  analógico **e o inverso na recepção**"). As justificativas do juiz dizem o que
  faltou: "não fala da conversão inversa", "não menciona que é compartilhada".
- 2 vieram da conferência de evidência, literal demais: o juiz juntou dois
  trechos reais com `;` e o código tratou como invenção.

**Mudanças feitas**

| Mudança | Onde |
|---|---|
| Critério atômico: `descricao` só com a exigência mínima e `exemplos` opcionais; até 5 critérios | `models.py`, prompt do gerador |
| O juiz recebe os exemplos como "aceite também"; exemplo do prompt agora mostra resposta curta e certa recebendo "atendido" | prompt do juiz |
| Evidência aceita em pedaços (`;`, `.`, `...`), sem aceitar pedaço inventado | `correcao.py` |
| Rodadas e evidência recusada ficam registradas | `ResultadoCorrecao.rodadas`, `--detalhes` |
| Espera de uma vez em 429 se o Groq pedir até 10 s | `service.py` |
| Rodada de avaliação grava a cada resposta e retoma (`--checkpoint`) | `scripts/avaliar_correcao.py` |

**Resultado parcial no desenvolvimento** (23 das 32 respostas; as rodadas foram
interrompidas pela cota do Groq):

| | antigo, 120b | novo, 20b |
|---|---|---|
| Classificação igual à humana | 19/23 | 21/23 |
| Parciais classificadas como parcial | 5/9 | 7/9 |
| Incorretas aprovadas | 0 | 0 |

**Isto não prova que as mudanças funcionam.** O antigo e o novo usaram modelos
diferentes, então a comparação mistura o modelo com a mudança de rubrica e de
prompt. Os mesmos dois erros sobraram nos dois (`falhas_desempenho_3` e
`criptografia_chave_3`). O que o parcial permite dizer: a direção é a esperada e
nenhuma resposta incorreta foi aprovada.

**Cota do Groq.** Uma rodada completa de 32 a 40 respostas, com duas rodadas do
juiz, gasta cerca de 190 mil tokens, quase todo o limite diário de 200 mil do
`gpt-oss-120b` (plano gratuito). Na prática, o 120b não dá mais que umas 30
correções por dia para o projeto inteiro. O 20b empatou em acurácia na avaliação
de 02/12, mas com 4 classes ficou rígido demais (ver "Onde o sistema ainda erra
(03/12)"): **o juiz continua no 120b**, e a cota limita quantas correções dá
para avaliar por dia.

**Pendente** (depende da cota, que volta aos poucos a partir de 03/12, ~17h30):

1. Terminar o desenvolvimento com `--checkpoint`, no 20b antigo e no 20b novo
   (mesmo modelo nos dois, para isolar o efeito das mudanças).
2. Comparar offline média × menor veredito × segunda rodada condicional e os
   limiares de 0,30 a 0,40 com os detalhes das rodadas.
3. Rodar o conjunto de teste uma única vez com a configuração escolhida.

## Quatro classes e calibração dos limiares (03/12)

### O problema da circularidade

O rótulo `classificacao` dos conjuntos é calculado a partir dos vereditos
humanos por critério **com os próprios limiares** (o teste
`test_rotulo_coerente_com_a_regra_de_nota` exige isso). Calibrar os limiares
contra ele sempre "acerta", então não mede nada. Por isso cada resposta ganhou
um rótulo **holístico** (`rotulo.holistico` + `justificativa_holistico`), dado
lendo a resposta inteira, sem calcular nota, com estas definições:

| Classe | Definição |
|---|---|
| correta | Responde o que foi pedido; pode faltar um detalhe secundário. |
| parcialmente correta | A ideia central está certa, mas falta uma parte importante. |
| parcialmente incorreta | Tem algo certo, mas a ideia central falta ou está errada. |
| incorreta | Nada do que foi pedido está certo (em branco, fora do tema, conceitos trocados). |

Limitação: os 72 rótulos holísticos são de um único rotulador (Claude), que já
conhecia os vereditos por critério. A independência é parcial.

### Método

`scripts/calibrar_limiares.py`, sem LLM: nota calculada dos vereditos
**humanos** (isola a regra; o erro do juiz é medido à parte), grade de 0,05 nos
três limiares, objetivo = acertos exatos com desempate pelo kappa ponderado
quadrático, limiar de correta ≤ 0,90, escolha do centro do platô. Ajuste no
dev (32), conferência única no teste (40). Relatório:
`avaliacao/calibracao_limiares.md`.

### Resultado

| Pesos | Porta do critério central | Dev | Teste |
|---|---|---|---|
| atuais (1 a 3) | não | 28/32 | 37/40 |
| atuais | sim | 24/32 | 35/40 |
| iguais | não | 28/32 | 36/40 |
| iguais | sim | 24/32 | 34/40 |

- **Em uso: 0,15 / 0,30 / 0,80** (calibrados no dev, pesos atuais, sem porta).

**Outras divisões testadas** (pesos atuais, sem porta; o relatório completo
está em `avaliacao/calibracao_limiares.md`):

| Divisão | Limiares | Dev | Teste |
|---|---|---|---|
| calibrada (em uso) | 0,15 / 0,30 / 0,80 | 28/32 | 37/40 |
| faixas iguais | 0,25 / 0,50 / 0,75 | 26/32 | 35/40 |
| terços | 0,33 / 0,50 / 0,85 | 26/32 | 35/40 |
| 0,30 / 0,45 / 0,80 | | 26/32 | 35/40 |
| 0,20 / 0,35 / 0,80 | | 28/32 | 38/40 |
| 0,20 / 0,40 / 0,80 | | 28/32 | 38/40 |
| 3 classes antigas + 0,20 | 0,20 / 0,40 / 0,75 | 28/32 | 38/40 |

- Grade fina (0,01, sem teto): **28/32 é o máximo no dev**; 25.740 trios
  empatam, e eles vão de 35 a 38 acertos no teste.
- Nenhuma divisão supera a calibrada no dev, que é onde se escolhe. Três
  empatam no dev e fazem 38/40 no teste, 1 resposta a mais
  (`chave_simetrica_publica_4`, nota 0,33, que cai na faixa de parcialmente
  incorreta). Trocar por causa disso seria escolher olhando o teste.
- Validação cruzada deixando uma questão de fora (as 16 questões): 66/72 com
  calibração; faixas fixas de 0,25 fazem 61/72. O trio mais escolhido nas
  dobras foi 0,20 / 0,40 / 0,80 (12 de 16), um candidato para quando houver mais
  dados. Ele põe o limiar exatamente em cima de 4 respostas parcialmente corretas
  com nota 0,40, o que o torna frágil a um veredito do juiz.
- **A nota quase não reconhece "parcialmente incorreta"**: 0 de 5 com os
  limiares calibrados, 1 de 5 com as faixas fixas. As notas dessas
  respostas (0,33 a 0,58) ficam dentro da faixa das parcialmente corretas
  (0,40 a 0,67). Nenhum trio de limiares separa as duas. O que as distingue é
  *qual* parte foi acertada, ou uma afirmação errada, e a nota não carrega isso.
- Só o limiar de correta (0,80) ficou bem determinado. Os outros dois saíram de
  um platô de 140 trios empatados.
- **Pesos:** atuais, iguais e quadráticos empatam no dev. Os pesos 1 a 3 não
  pioram nem melhoram; ficam como estão. A "porta" (critério de maior peso
  ausente limita a classe) piora 4 acertos, porque "ausente" mistura "não citou"
  com "errou", e foi descartada.
- Erros comuns às duas configurações: 2 respostas curtas e certas que o rótulo holístico chama de
  correta e a nota deixa em 0,50 e 0,67 (`nao_repudio_2`, `modulacao_2`), mais
  as parcialmente incorretas com nota 0,50 a 0,58.

### O que daria sentido à classe "parcialmente incorreta"

[Provável] Um quarto veredito no juiz, **"errado"** (a resposta afirma algo
incorreto sobre o critério), separado de "ausente" (não citou). A classe sairia
de uma regra: tem crédito > 0 **e** algum critério "errado". Nos dados atuais
isso pegaria 2 das 5 (`modem_codec_4`, `falhas_desempenho_3`). Exige rótulos
novos por critério e uma rodada do juiz para medir.

### 20b × 120b no dev, mesmo prompt (07/12)

Os dois juízes no conjunto de desenvolvimento (32), com o mesmo prompt (o de
antes do veredito "errado"), via `scripts/comparar_juizes.py`
(`avaliacao/comparacao_juizes_dev.md`):

| | 20b | 120b |
|---|---|---|
| Acertos contra o holístico | 27/32 (84%) | 28/32 (88%) |
| Kappa ponderado quadrático | 0,95 | 0,96 |
| Incorretas aprovadas | 0 | 0 |
| Erros para cima / para baixo | 1 / 4 | 1 / 3 |
| Critérios mais brandos / mais rígidos | 0 / 11 | 1 / 9 |
| Erros sinalizados com baixa confiança | 4/5 | 2/4 |
| Chamadas / esperas por 429 | 106 / 44 | 102 / 40 |

- **Empate na prática.** Os juízes discordam em uma resposta só
  (`classes_ipv4_2`, o 120b acerta); teste do sinal p = 1,00.
- **O 20b é um pouco mais rígido** (11 critérios abaixo do humano, contra 9),
  mas bem menos do que no conjunto de desempate (7 de 8 erros para baixo, com o
  prompt mais antigo). A rigidez de antes vinha em parte do prompt.
- **A baixa confiança pegou mais erros do 20b** (4 de 5): os erros dele caem em
  respostas que as rodadas divergem.
- "Critérios iguais ao humano" ficou em 77-78% nos dois porque os rótulos já
  têm "errado" e os juízes rodaram sem esse veredito: ausente × errado conta
  como diferente. A comparação entre os dois não é afetada.
- **Decisão:** o juiz padrão continua o 120b (1 acerto a mais, sem
  significância), mas o 20b é uma alternativa válida quando a cota do 120b
  acabar. Reavaliar com as respostas reais.

### Veredito "errado" (07/12)

O juiz passou a ter quatro vereditos: **atendido**, **parcial**, **ausente** (a
resposta não traz a ideia) e **errado** (a resposta afirma algo falso sobre a
ideia, inclusive troca de conceitos). "Errado" vale 0 de crédito, como
"ausente", e exige evidência: a afirmação falsa, copiada da resposta.

Regra de classe (decisão do usuário), em `classificar_avaliacoes`:

1. porta do "só detalhe": nenhum crédito acima de peso 1 → **incorreta**;
2. há crédito e algum critério de **peso 2 ou 3** está "errado" → no máximo
   **parcialmente incorreta**;
3. senão, os limiares.

Erro num detalhe (peso 1) não rebaixa a classe; aparece no feedback ("Está
errado: ..."). Entre duas rodadas, "errado" ganha de "ausente" e a divergência
marca baixa confiança.

Rótulos: 51 critérios de 25 respostas passaram de "ausente" para "errado" (todas
as respostas "plausível, mas errada" e as parciais com afirmação falsa). Classe
derivada mudou em 3: `falhas_desempenho_3` e `modem_codec_4` (as duas que a seção
acima previa) e `assinatura_assimetrica_5`, cujo holístico também mudou de
parcialmente correta para parcialmente incorreta pela definição nova ("acerta a
ideia central, mas afirma algo falso numa ideia importante"). Com os vereditos
humanos, a regra acerta 29/32 no dev e 38/40 no teste (antes 28 e 37). **Parte
disso é circular**: a regra e os rótulos são meus. A medida que vale é o juiz
rodado com o prompt novo e a rotulagem por outra pessoa.

#### Resultado do juiz 120b com "errado" no dev (07/12)

Mesma rodada de antes (`dev_120b_4classes.json`) contra a nova
(`dev_120b_errado.json`), em `avaliacao/comparacao_errado_dev.md`:

| | antes | com "errado" |
|---|---|---|
| Acertos contra o holístico | 28/32 | 28/32 |
| Incorretas aprovadas | 0 | 0 |
| Critérios iguais ao humano | 91/116 (78%) | 99/116 (85%) |
| "Errado" do humano que o juiz também deu | 0 de 16 | 8 de 16 |
| "Errado" que o juiz deu e o humano não | - | 1 |
| Parcialmente incorretas acertadas | **0 de 3** | **0 de 3** |
| Correções com baixa confiança | 41% | 53% |

- **O juiz usa o veredito**: metade dos "errado" humanos, com 1 falso.
  A concordância por critério subiu 7 pontos.
- **Não resolveu a classe parcialmente incorreta no dev**: as 3 continuam
  erradas. Em `falhas_desempenho_3` o juiz chamou de "ausente" o critério que o
  humano marcou como "errado", e a regra não disparou; `criptografia_chave_3`
  foi de incorreta para parcialmente correta.
- **Custo**: a baixa confiança subiu de 41% para 53%, porque "ausente" ×
  "errado" entre as rodadas conta como divergência.
- O ganho por critério é real; a classe só melhora se o juiz pegar mais
  "errado". Próximo passo: medir nas respostas reais antes de mexer mais.

## Desempate entre limiares (03/12)

Candidatos: **0,15 / 0,30 / 0,80** (em uso), **0,20 / 0,40 / 0,80** e
**0,20 / 0,35 / 0,80**.

### Por que os conjuntos antigos não decidem

[Certeza] Os três trios só dão classes diferentes quando a nota cai em
[0,15; 0,20) ou em [0,30; 0,40). Com pesos que somam 6 a 8, poucas combinações
de vereditos caem aí: nas 72 respostas de dev e teste, **só 1** (`chave_simetrica_publica_4`).
Nenhum volume de respostas "naturais" resolve isso; é preciso respostas que caiam
nessas notas.

### O que foi feito

1. **Conjunto de desempate** (`avaliacao/correcao_dataset_limiares.json`): 6
   questões novas das listas do Canvas (CIDR; DNS e NAT; ALOHA × Token Bus;
   assinatura digital; algoritmos de chave pública e de chave secreta), 43
   respostas concentradas nas notas intermediárias, 7 delas escritas para cair
   nas faixas de discordância. Rótulo holístico escrito antes dos vereditos.
2. **`scripts/comparar_limiares.py`**: mede os trios em todos os conjuntos, lista
   as respostas em que discordam e faz o teste do sinal entre cada par. Aceita os
   vereditos do juiz (`--juiz checkpoint.json`) no lugar dos humanos.
3. **Rotulagem cega** (`avaliacao/rotulagem_cega.csv`): as 115 respostas
   embaralhadas, com código opaco no lugar do id e sem nota, critérios ou
   rótulo. Preenchida por outra pessoa, `--importar-rotulagem` grava
   `rotulo.holistico_2` e o relatório passa a mostrar a concordância entre os
   rotuladores.

### Resultado com os vereditos humanos (`avaliacao/comparacao_limiares.md`)

| Conjunto | 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 |
|---|---|---|---|
| todos (115) | 91 | **96** | 92 |
| dev (32) | 28 | 28 | 28 |
| teste (40) | 37 | 38 | 38 |
| desempate (43) | 26 | **30** | 26 |

- Nas 9 respostas em que discordam, 0,20 / 0,40 / 0,80 ganha de 0,15 / 0,30 /
  0,80 por 7 a 2 (**p = 0,18**) e de 0,20 / 0,35 / 0,80 por 5 a 1 (p = 0,22).
  **Não é significativo.**
- [Certeza] Quase toda a vantagem vem de respostas com nota 0,36 que **eu**
  escrevi para o desempate e **eu** rotulei como parcialmente incorreta. O
  resultado mede o meu critério de rotulagem tanto quanto os limiares. Por isso
  a troca fica pendente da rotulagem cega por outra pessoa.

### Resultado com os vereditos do juiz (`avaliacao/comparacao_limiares_juiz.md`)

Juiz `openai/gpt-oss-20b`, 2 rodadas, nas 43 respostas do conjunto de desempate
(`avaliacao/correcao_resultados_limiares_20b.md`; 141 chamadas, 55 esperas por 429).

| | 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 |
|---|---|---|---|
| Acertos contra o holístico | 30/43 | 30/43 | 30/43 |

- **Empate.** Com as notas do juiz, os trios discordam em só 2 respostas, e cada
  par fica 1 a 1. A vantagem de 0,20 / 0,40 / 0,80 com os vereditos humanos
  some com os do juiz.
- **O erro que pesa é o juiz, não o limiar.** Contra a regra aplicada aos
  vereditos humanos, o juiz acerta 35/43; dos 8 erros, 7 são para baixo e só 1
  estava marcado com baixa confiança. Padrão: um critério de peso 2 ou 3
  atendido pelo humano vira "ausente" (ex.: `assinatura_assimetrica_3` cai de
  0,43 para 0; `cidr_3`, `dns_nat_5` e `aloha_token_bus_3` caem para 0,14).
  Mover um limiar em 0,05 não compensa um critério inteiro perdido.

**Decisão:** ficam os limiares calibrados, 0,15 / 0,30 / 0,80. Nenhum candidato
foi melhor com os vereditos do juiz, e a vantagem com os vereditos humanos vem
de rótulos meus. Reabrir só se a rotulagem cega de outra pessoa mostrar
diferença.

## Onde o sistema ainda erra (03/12)

Com o juiz `gpt-oss-120b` no conjunto de teste (40 respostas, 4 classes) e o
`gpt-oss-20b` no desempate (43), os erros que sobraram eram de quatro tipos:

| Problema | Evidência | Causa |
|---|---|---|
| Juiz 20b rígido | 7 de 8 erros para baixo no desempate; o 120b, 0 de 4 | o modelo, não o desenho |
| Incorreta aprovada | 120b: `modulacao_3`, `modem_codec_3`, `chave_simetrica_publica_5` e `tcp_aplicacoes_4` viraram parcial | crédito só em critério de detalhe (peso 1), ou em critério do tipo "Cita..." atendido por uma lista de palavras |
| Baixa confiança cega | 1 de 7 erros do 120b sinalizados, nenhuma das 4 incorretas aprovadas | os gatilhos só olhavam divergência, evidência e injeção |
| Resposta curta e certa vira parcialmente correta | `modulacao_2`, `nao_repudio_2` | critério de detalhe que o enunciado não pede puxa a nota para menos de 0,80 |

### O que mudou

1. **Política de rotulagem (decisão do usuário):** acertar só detalhes, com a
   ideia central e as importantes ausentes ou erradas, é **incorreta**. No
   código, a porta do "só detalhe" (ver "Classes e limiares").
   A primeira versão da porta olhava só os critérios de peso máximo; ela
   rebaixava para incorreta respostas que acertavam uma ideia de peso 2 (ex.:
   `cidr_4` explica o prefixo certo, `algoritmo_chave_publica_6` diz que só a
   chave privada decifra). Isso contraria a política, então a porta ficou
   restrita a "nada acima de peso 1". No teste com o 120b, as duas versões
   acertam o mesmo (36/40).
2. **Rótulos que mudaram** com a política (`holistico`; o `classificacao`
   derivado acompanha):

   | resposta | conjunto | nota | holístico |
   |---|---|---|---|
   | `desvantagens_simetrica_3` | dev | 0,40 | parcialmente correta → incorreta |
   | `cidr_5` | desempate | 0,14 | parcialmente incorreta → incorreta |
   | `dns_nat_4` | desempate | 0,14 | parcialmente incorreta → incorreta |
   | `aloha_token_bus_5` | desempate | 0,14 | parcialmente incorreta → incorreta |
   | `assinatura_assimetrica_4` | desempate | 0,14 | parcialmente incorreta → incorreta |
   | `algoritmo_chave_publica_5` | desempate | 0,12 | parcialmente incorreta → incorreta |

   `desvantagens_simetrica_3` é o caso discutível: cita 2 das 4 desvantagens,
   mas as duas são critérios de peso 1. Pela política vira incorreta; o defeito
   de fundo é a rubrica, que dá peso 2 a uma só desvantagem.
3. **Prompt do juiz, regra 4:** "uma lista de termos sem frase que diga o que
   eles fazem não atende nenhum critério". **Não resolveu** `tcp_aplicacoes_4`
   numa nova rodada do 120b: o critério diz "**Cita** um mecanismo", e a
   resposta cita "ACK". O juiz segue a letra da rubrica.
4. **Baixa confiança olha a resposta e a nota** (só sinaliza, não muda a nota):
   - `MOTIVO_LISTA_DE_TERMOS`: a resposta é uma enumeração de termos curtos
     (`parece_lista_de_termos`). Nos 115 rótulos, pega as 3 respostas de
     palavras soltas, com 1 falso positivo (`osi_ieee_tcpip_1`);
   - `MOTIVO_SO_DETALHE`: crédito só em critérios de peso 1 (é a porta: o
     professor confere a decisão);
   - `MOTIVO_PERTO_DO_LIMIAR`: nota a até 0,05 de um limiar.
5. **Prompt do gerador, regra 9:** critério só para o que o enunciado pede;
   detalhe vai em "exemplos". Só vale para questões geradas daqui para frente;
   os conjuntos rotulados não mudam, então não há medida ainda.

### Resultado (offline, com os vereditos já gravados do juiz)

| | antes | depois |
|---|---|---|
| 120b no teste: acertos contra o holístico | 33/40 | 36/40 |
| 120b no teste: incorretas aprovadas | 4 | 1 (`tcp_aplicacoes_4`, agora com baixa confiança) |
| 120b no teste: erros sinalizados | 1/7 | 2/4 |
| 120b no teste: correções sinalizadas | 5/40 | 9/40 |
| 20b no desempate: acertos | 30/43 | 35/43 |
| 20b no desempate: erros sinalizados | 1/13 | 4/8 |
| 20b no desempate: correções sinalizadas | 5/43 | 18/43 |

Cuidados ao ler a tabela:

- **Parte do ganho é circular.** Os 6 rótulos acima mudaram para seguir a
  mesma política que a porta aplica; a porta acerta neles por construção.
- **A meta de sinalizar 3 de 4 erros não foi atingida** (2/4 no 120b). Os dois
  que escapam (`modulacao_2`, `modem_codec_4`, nota 0,50) estão no meio da
  faixa de parcialmente correta, longe de limiar, e sem sinal na resposta.
- O custo: 20% a 40% das correções vão para o professor conferir.

### Confirmação no dev com o juiz 120b (06/12)

Rodada completa do 120b no conjunto de desenvolvimento (32 respostas), já com a
porta, os prompts novos e os motivos novos de baixa confiança
(`avaliacao/correcao_resultados_dev.md`, checkpoint `avaliacao/dev_120b_4classes.json`).

| | dev (32) | teste (40, offline) |
|---|---|---|
| Acertos contra o holístico | 28/32 (88%) | 36/40 (90%) |
| Acertos contra a regra nos vereditos humanos | 30/32, kappa 0,90 | 36/40 |
| Incorretas aprovadas | **0** | 1, sinalizada |
| Erros sinalizados com baixa confiança | 2/4 | 2/4 |
| Correções sinalizadas | 13/32 (41%) | 9/40 (23%) |
| Critérios: juiz mais brando / mais rígido | 1 / 9 | - |

Os 4 erros contra o holístico:

| resposta | holístico | juiz | nota | sinalizada |
|---|---|---|---|---|
| `falhas_desempenho_3` | parcialmente incorreta | parcialmente correta | 0,50 | não |
| `criptografia_chave_3` | parcialmente incorreta | incorreta | 0,17 | sim |
| `nao_repudio_2` | correta | parcialmente correta | 0,50 | não |
| `areas_funcionais_1` | parcialmente incorreta | incorreta | 0,00 | sim |

Leitura:

- **Nenhuma resposta incorreta foi aprovada.** Era o erro mais grave antes da
  porta.
- **No dev o 120b errou mais para baixo** (3 de 4 erros; 9 critérios mais
  rígidos que o humano contra 1 mais brando). No teste foi o contrário (0 para
  baixo). Com 32 e 40 respostas, as duas direções cabem no ruído; o 120b não é
  sistematicamente rígido como o 20b foi.
- **A baixa confiança custa caro:** 41% das correções do dev iriam para o
  professor, e ela só pega metade dos erros. Os que escapam têm nota 0,50, no
  meio da faixa de parcialmente correta, sem nenhum sinal na resposta.
- `nao_repudio_2` é o caso "resposta curta e certa vira parcialmente correta"
  (critério de detalhe que o enunciado não pede). A regra 9 do gerador ataca
  isso só em questões novas.
- Tempo: 102 chamadas, 40 esperas por limite do Groq (429). A rodada levou
  três dias de cota do plano gratuito.

### Limiares com a porta

Recalibrados no dev com a porta ligada (`avaliacao/calibracao_limiares.md`):
o centro do platô continua **0,15 / 0,30 / 0,80** (28/32 no dev). Com os
vereditos humanos dos 115, 0,20 / 0,40 / 0,80 acerta mais (101 contra 96), mas
a diferença está toda no conjunto de desempate, que eu escrevi e rotulei, e o
teste do sinal dá p = 0,18 (7 a 2). Com os vereditos do juiz: 120b no teste
36 contra 37, 20b no desempate 35 a 35. **Ficam os limiares calibrados**; a
rotulagem cega (`avaliacao/rotulagem_cega.csv`, já com a definição nova de
incorreta) decide se 0,20 / 0,40 / 0,80 entra.

## Respostas reais de alunos (preparado em 07/12)

Os três conjuntos têm respostas escritas por mim, e os rótulos também são meus:
toda medida até aqui pode estar medindo o meu jeito de escrever e corrigir.
`scripts/coleta_respostas.py` prepara a troca por respostas reais, corrigidas
por duas pessoas. Tudo fica em `avaliacao/coleta/`, que está no `.gitignore`.

1. `--questionario avaliacao/coleta/questionario.csv`: planilha com os
   enunciados (das três fontes, ou só os de `--questoes`). A primeira linha pede
   para não escrever nome, RA, e-mail ou telefone e registra o consentimento.
2. Os alunos respondem (sem consulta; pode deixar em branco). Meta: **40 ou
   mais respostas, pelo menos 2 por questão**, de pessoas diferentes.
3. `--importar-respostas a.csv b.csv`: junta tudo em
   `avaliacao/coleta/correcao_dataset_reais.json`. Recusa a importação inteira
   se alguma resposta parecer ter e-mail, CPF, telefone ou RA, e diz a linha.
4. `--planilha-correcao avaliacao/coleta/correcao.csv`: planilha cega (código
   opaco, ordem embaralhada) com os critérios numerados. Cada corretor preenche
   **sozinho** v1..vN (A, P, X ou E) e a classe lida da resposta inteira.
5. `--importar-correcao corretor1.csv --corretor 1` e o mesmo com
   `--corretor 2`. Planilha incompleta não grava nada.
6. `--concordancia`: kappa entre os corretores (classe e critérios) e a lista
   de discordâncias para os dois decidirem juntos. Abaixo de 0,6 no kappa das
   classes, as definições estão ambíguas: rever antes de medir o juiz.
7. `python scripts/avaliar_correcao.py --dataset avaliacao/coleta/correcao_dataset_reais.json`
   mede o juiz contra o corretor 1.

## Como rodar

```bash
python -m pytest tests/gerador
```

```bash
python scripts/avaliar_correcao.py --saida avaliacao/correcao_resultados.md
```

```bash
python scripts/avaliar_correcao.py --modelo openai/gpt-oss-20b --saida avaliacao/correcao_resultados_20b.md
```

```bash
python scripts/avaliar_correcao.py --dataset avaliacao/correcao_dataset_dev.json --checkpoint avaliacao/dev_120b_4classes.json --detalhes avaliacao/correcao_detalhes_dev.json --saida avaliacao/correcao_resultados_dev.md
```

```bash
python scripts/calibrar_limiares.py --saida avaliacao/calibracao_limiares.md
```

```bash
python scripts/comparar_limiares.py --saida avaliacao/comparacao_limiares.md
```

```bash
python scripts/comparar_limiares.py --importar-rotulagem avaliacao/rotulagem_cega.csv
```

```bash
python scripts/comparar_limiares.py --rotulo holistico_2 --saida avaliacao/comparacao_limiares_rotulador2.md
```

```bash
python scripts/comparar_limiares.py --juiz avaliacao/limiares_20b.json --datasets avaliacao/correcao_dataset_limiares.json
```

Com `--checkpoint`, rodar de novo o mesmo comando retoma de onde parou.

Precisa de `GROQ_API_KEY` no `.env`. O script espera e repete quando o Groq
devolve 429; o código de produção não espera.

## Próximos passos

1. **Feito (03/12): correção na interface.** A aba Questões do Streamlit tem um
   campo de resposta por questão (alternativas na múltipla escolha, texto na
   dissertativa) e o botão Corrigir, que chama `acoes.corrigir_resposta()` e
   mostra classificação, nota, feedback e o aviso de baixa confiança. As
   questões e as correções ficam em `st.session_state`, para não sumirem a cada
   clique, e a resposta certa da múltipla escolha só aparece depois de corrigir.
   A correção **não** é um nó do LangGraph, por decisão: acontece depois que o
   aluno responde, fora da esteira em lote.
2. **Desempenho por assunto para o Tutor.** `ResultadoCorrecao.assunto` +
   `nota` já permitem somar acertos por assunto; falta gravar e entregar ao
   Tutor para as revisões reforçadas.
3. **Filtro barato com o E5 (opcional).** Medir a similaridade entre resposta e
   `resposta_esperada` nas respostas `fora_do_tema` do conjunto antes de
   escolher um limiar. Sem essa medida, o filtro é chute.
4. **Respostas reais.** Trocar parte do conjunto por respostas de alunos (com
   consentimento e sem identificação) e ter uma segunda pessoa corrigindo.
5. **Atualizar a documentação do projeto** (Hipótese, seção 5.2, tabela de
   ferramentas e Guiding Questions): sai a rede neural, entram a rubrica e o
   juiz, e as métricas desta página preenchem as seções 10 e 11.
