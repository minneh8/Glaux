# Calibração dos limiares (sem LLM)

Nota calculada dos vereditos humanos por critério; alvo: rótulo holístico.
Ajuste no dev (32 respostas), conferência no teste (40).

| pesos | porta central | dev acertos | dev kappa q. | platô | centro | teste acertos | teste kappa q. |
|---|---|---|---|---|---|---|---|
| atuais | não | 28/32 | 0.96 | 140 | (0.15, 0.3, 0.8) | 37/40 | 0.98 |
| atuais | sim | 24/32 | 0.91 | 140 | (0.15, 0.3, 0.8) | 35/40 | 0.96 |
| iguais | não | 28/32 | 0.96 | 50 | (0.1, 0.2, 0.8) | 36/40 | 0.97 |
| iguais | sim | 24/32 | 0.91 | 50 | (0.1, 0.2, 0.8) | 34/40 | 0.96 |

## Pesos atuais, sem porta, limiares (0.15, 0.3, 0.8)

Dev:

| holístico \ regra | incorreta | parcialmente_incorreta | parcialmente_correta | correta |
|---|---|---|---|---|
| correta | 0 | 0 | 1 | 6 |
| parcialmente_correta | 0 | 0 | 9 | 0 |
| parcialmente_incorreta | 0 | 0 | 3 | 0 |
| incorreta | 13 | 0 | 0 | 0 |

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
