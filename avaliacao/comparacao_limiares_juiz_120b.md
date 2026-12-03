# Comparação de limiares (sem LLM)

Vereditos: do juiz (teste_120b_4classes.json). Alvo: `rotulo.holistico`. 40 respostas.

| conjunto | respostas | 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 |
|---|---|---|---|---|
| todos | 40 | 36 (kq 0.95) | 37 (kq 0.96) | 37 (kq 0.96) |
| correcao_dataset | 40 | 36 (kq 0.95) | 37 (kq 0.96) | 37 (kq 0.96) |

## Respostas em que os trios discordam (1)

| resposta | nota | alvo | 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 |
|---|---|---|---|---|---|
| `chave_simetrica_publica_4` | 0.33 | parcialmente_incorreta | parcialmente_correta | **parcialmente_incorreta** | **parcialmente_incorreta** |

## Pares (só nas respostas em que discordam)

| trio A | trio B | A acerta e B erra | B acerta e A erra | p (sinal) |
|---|---|---|---|---|
| 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 0 | 1 | 1.00 |
| 0,15 / 0,30 / 0,80 | 0,20 / 0,35 / 0,80 | 0 | 1 | 1.00 |
| 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 | 0 | 0 | 1.00 |

p < 0,05: diferença maior que o acaso. Com poucas respostas divergentes, p alto quer dizer "não dá para separar", não "são iguais".
