# Comparação de limiares (sem LLM)

Vereditos: humanos. Alvo: `rotulo.holistico`. 115 respostas.

| conjunto | respostas | 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 |
|---|---|---|---|---|
| todos | 115 | 96 (kq 0.94) | 101 (kq 0.96) | 97 (kq 0.95) |
| correcao_dataset | 40 | 37 (kq 0.98) | 38 (kq 0.99) | 38 (kq 0.99) |
| correcao_dataset_dev | 32 | 28 (kq 0.96) | 28 (kq 0.96) | 28 (kq 0.96) |
| correcao_dataset_limiares | 43 | 31 (kq 0.87) | 35 (kq 0.91) | 31 (kq 0.87) |

## Respostas em que os trios discordam (9)

| resposta | nota | alvo | 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 |
|---|---|---|---|---|---|
| `chave_simetrica_publica_4` | 0.33 | parcialmente_incorreta | parcialmente_correta | **parcialmente_incorreta** | **parcialmente_incorreta** |
| `cidr_3` | 0.36 | parcialmente_incorreta | parcialmente_correta | **parcialmente_incorreta** | parcialmente_correta |
| `cidr_7` | 0.36 | parcialmente_incorreta | parcialmente_correta | **parcialmente_incorreta** | parcialmente_correta |
| `dns_nat_7` | 0.36 | parcialmente_incorreta | parcialmente_correta | **parcialmente_incorreta** | parcialmente_correta |
| `aloha_token_bus_7` | 0.36 | parcialmente_incorreta | parcialmente_correta | **parcialmente_incorreta** | parcialmente_correta |
| `assinatura_assimetrica_7` | 0.36 | parcialmente_correta | **parcialmente_correta** | parcialmente_incorreta | **parcialmente_correta** |
| `algoritmo_chave_publica_7` | 0.31 | parcialmente_incorreta | parcialmente_correta | **parcialmente_incorreta** | **parcialmente_incorreta** |
| `algoritmo_chave_publica_8` | 0.19 | parcialmente_incorreta | **parcialmente_incorreta** | incorreta | incorreta |
| `algoritmo_chave_secreta_7` | 0.36 | parcialmente_incorreta | parcialmente_correta | **parcialmente_incorreta** | parcialmente_correta |

## Pares (só nas respostas em que discordam)

| trio A | trio B | A acerta e B erra | B acerta e A erra | p (sinal) |
|---|---|---|---|---|
| 0,15 / 0,30 / 0,80 | 0,20 / 0,40 / 0,80 | 2 | 7 | 0.18 |
| 0,15 / 0,30 / 0,80 | 0,20 / 0,35 / 0,80 | 1 | 2 | 1.00 |
| 0,20 / 0,40 / 0,80 | 0,20 / 0,35 / 0,80 | 5 | 1 | 0.22 |

p < 0,05: diferença maior que o acaso. Com poucas respostas divergentes, p alto quer dizer "não dá para separar", não "são iguais".
