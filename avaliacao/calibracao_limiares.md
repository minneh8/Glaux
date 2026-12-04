# Calibração dos limiares (sem LLM)

Nota calculada dos vereditos humanos por critério; alvo: rótulo holístico.
Ajuste no dev (32 respostas), conferência no teste (40).

| pesos | porta só detalhe | dev acertos | dev kappa q. | platô | centro | teste acertos | teste kappa q. |
|---|---|---|---|---|---|---|---|
| atuais | não | 27/32 | 0.92 | 5 | (0.45, 0.5, 0.8) | 34/40 | 0.90 |
| atuais | sim | 28/32 | 0.96 | 140 | (0.15, 0.3, 0.8) | 37/40 | 0.98 |
| iguais | não | 27/32 | 0.91 | 50 | (0.1, 0.2, 0.8) | 36/40 | 0.97 |
| iguais | sim | 28/32 | 0.96 | 50 | (0.1, 0.2, 0.8) | 37/40 | 0.98 |
| atuais, **em uso** | sim | 28/32 | 0.96 | - | (0.15, 0.3, 0.8) | 37/40 | 0.98 |

Melhor calibrado (pesos atuais, com porta): (0.15, 0.3, 0.8).

## Outras divisões (pesos atuais, com porta)

| divisão | limiares | dev | teste |
|---|---|---|---|
| calibrada | (0.15, 0.3, 0.8) | 28/32 | 37/40 |
| faixas iguais | (0.25, 0.5, 0.75) | 27/32 | 35/40 |
| terços | (0.33, 0.5, 0.85) | 27/32 | 35/40 |
| 3 classes antigas + 0,20 | (0.2, 0.4, 0.75) | 28/32 | 38/40 |
| 0,20 / 0,35 / 0,80 | (0.2, 0.35, 0.8) | 28/32 | 38/40 |
| 0,20 / 0,40 / 0,80 | (0.2, 0.4, 0.8) | 28/32 | 38/40 |
| 0,30 / 0,45 / 0,80 | (0.3, 0.45, 0.8) | 27/32 | 35/40 |
| 0,10 / 0,35 / 0,85 | (0.1, 0.35, 0.85) | 28/32 | 38/40 |

Validação cruzada deixando uma questão de fora (dev + teste): 64/72. Trios escolhidos: (0.2, 0.4, 0.8) (12x), (0.2, 0.4, 0.65) (2x), (0.2, 0.35, 0.8) (1x).
Aviso: escolher o limiar pelo resultado do teste contamina o teste; a escolha vale pelo dev.

## Limiares em uso (0.15, 0.3, 0.8), pesos atuais

Dev:

| holístico \ regra | incorreta | parcialmente_incorreta | parcialmente_correta | correta |
|---|---|---|---|---|
| correta | 0 | 0 | 1 | 6 |
| parcialmente_correta | 0 | 0 | 8 | 0 |
| parcialmente_incorreta | 0 | 0 | 3 | 0 |
| incorreta | 14 | 0 | 0 | 0 |

Teste:

| holístico \ regra | incorreta | parcialmente_incorreta | parcialmente_correta | correta |
|---|---|---|---|---|
| correta | 0 | 0 | 1 | 11 |
| parcialmente_correta | 0 | 0 | 6 | 0 |
| parcialmente_incorreta | 0 | 0 | 2 | 0 |
| incorreta | 20 | 0 | 0 | 0 |

## Divergências

- `falhas_desempenho_3`: holístico parcialmente_incorreta, regra parcialmente_correta (nota 0.5)
- `criptografia_chave_3`: holístico parcialmente_incorreta, regra parcialmente_correta (nota 0.58)
- `nao_repudio_2`: holístico correta, regra parcialmente_correta (nota 0.5)
- `areas_funcionais_1`: holístico parcialmente_incorreta, regra parcialmente_correta (nota 0.58)
- `modulacao_2`: holístico correta, regra parcialmente_correta (nota 0.67)
- `modem_codec_4`: holístico parcialmente_incorreta, regra parcialmente_correta (nota 0.5)
- `chave_simetrica_publica_4`: holístico parcialmente_incorreta, regra parcialmente_correta (nota 0.33)
