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
       + criterios (2 a 4, peso 1 a 3)         ▼
                                        rodada 1: juiz vê os critérios em ordem
                                        rodada 2: juiz vê os critérios invertidos
                                               │  (um veredito por critério +
                                               │   trecho copiado da resposta)
                                               ▼
                                        código confere cada evidência na resposta
                                        → não está? critério vira "ausente"
                                        rodadas divergem? → vale o menor
                                        nota = Σ peso × crédito / Σ peso
                                        classificação pelos limiares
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
| Juiz `openai/gpt-oss-120b`, gerador `openai/gpt-oss-20b` | Hipótese de que corrigir pede um modelo maior. **Não confirmada**: o 20b empatou (ver Resultados). |

### Limiares

`LIMIAR_CORRETA = 0.75` e `LIMIAR_PARCIAL = 0.40`. Com pesos 3/2/1, faltar só
o detalhe (peso 1) ainda dá **correta** (0,83); faltar uma ideia de peso 2 cai
para **parcial** (0,67). As 40 classificações humanas do conjunto de teste
batem com esses limiares (`tests/gerador/test_correcao_dataset.py`).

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

Precisa de `GROQ_API_KEY` no `.env`. O script espera e repete quando o Groq
devolve 429; o código de produção não espera.

## Próximos passos

1. **Ligar a correção na esteira e na interface.** Hoje `corrigir()` é uma
   função pronta e testada, mas nenhum nó do LangGraph nem tela do Streamlit a
   chama. Falta: campo de resposta por questão, chamar `corrigir()` e mostrar
   classificação, feedback e o aviso de baixa confiança.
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
