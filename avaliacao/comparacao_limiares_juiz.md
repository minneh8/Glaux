# Comparação de limiares (sem LLM)

Vereditos: do juiz (limiares_20b.json). Alvo: `rotulo.holistico`. 43 respostas.

| conjunto | respostas | 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 |
|---|---|---|---|---|
| todos | 43 | 30 (kq 0.86) | 30 (kq 0.86) | 30 (kq 0.86) |
| correcao_dataset_limiares | 43 | 30 (kq 0.86) | 30 (kq 0.86) | 30 (kq 0.86) |

## Respostas em que os trios discordam (2)

| resposta | nota | alvo | 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 |
|---|---|---|---|---|---|
| `aloha_token_bus_7` | 0.36 | parcialmente_incorreta | parcialmente_correta | **parcialmente_incorreta** | parcialmente_correta |
| `algoritmo_chave_publica_6` | 0.38 | parcialmente_correta | **parcialmente_correta** | parcialmente_incorreta | **parcialmente_correta** |

## Pares (só nas respostas em que discordam)

| trio A | trio B | A acerta e B erra | B acerta e A erra | p (sinal) |
|---|---|---|---|---|
| 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 1 | 1 | 1.00 |
| 0,15 / 0,30 / 0,80 | 0,20 / 0,35 / 0,80 | 0 | 0 | 1.00 |
| 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 | 1 | 1 | 1.00 |

p < 0,05: diferença maior que o acaso. Com poucas respostas divergentes, p alto quer dizer "não dá para separar", não "são iguais".
