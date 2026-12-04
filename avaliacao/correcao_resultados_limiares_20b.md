# Avaliação da correção de dissertativas

Gerado por `scripts/avaliar_correcao.py` em 2026-12-03. Juiz `openai/gpt-oss-20b`, 2 rodada(s), temperatura 0.2, esforço `medium`. Conjunto: `avaliacao/correcao_dataset_limiares.json` (43 respostas corrigidas à mão).
Só ids, categorias e números: nenhum texto das respostas.

## Resumo

- Classificação igual à humana: 35/43 (81%); kappa de Cohen 0.74 (humano = regra de nota nos vereditos humanos)
- Classificação igual à holística: 30/43 (70%); kappa de Cohen 0.61
- Critérios com o mesmo veredito: 168/186 (90%); juiz mais brando em 5, mais rígido em 13
- Correções com erro (sem nota): 0
- Baixa confiança: 5/43 (12%); das 8 classificações diferentes da humana, 1 estavam marcadas com baixa confiança
- Chamadas ao Groq: 141; esperas por limite (429): 55
- Tempo por resposta: média 27.7 s

## Matriz (linhas: humano; colunas: juiz)

| humano \ juiz | correta | parcialmente_correta | parcialmente_incorreta | incorreta | erro |
|---|---|---|---|---|---|
| correta | 6 | 0 | 0 | 0 | 0 |
| parcialmente_correta | 1 | 13 | 3 | 4 | 0 |
| parcialmente_incorreta | 0 | 0 | 5 | 0 | 0 |
| incorreta | 0 | 0 | 0 | 11 | 0 |

## Por categoria

| categoria | respostas | iguais à humana |
|---|---|---|
| correta | 6 | 6 |
| parcial | 32 | 24 |
| plausivel_errada | 5 | 5 |

## Respostas

| id | categoria | humano | juiz | nota | critérios (humano → juiz) | baixa confiança |
|---|---|---|---|---|---|---|
| cidr_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| cidr_2 | parcial | parcialmente_correta | parcialmente_correta | 0.71 | AAXX → AAXX |  |
| cidr_3 | parcial | parcialmente_correta | incorreta ✗ | 0.14 | PXAX → XXAX |  |
| cidr_4 | parcial | parcialmente_incorreta | parcialmente_incorreta | 0.29 | XAXX → XAXX |  |
| cidr_5 | parcial | incorreta | incorreta | 0.14 | XXXA → XXXA |  |
| cidr_6 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| cidr_7 | parcial | parcialmente_correta | parcialmente_incorreta ✗ | 0.29 | XAXP → XAXX |  |
| dns_nat_1 | correta | correta | correta | 1.00 | AAAAA → AAAAA |  |
| dns_nat_2 | parcial | parcialmente_correta | parcialmente_correta | 0.57 | AAXXX → AAXXX |  |
| dns_nat_3 | parcial | parcialmente_correta | parcialmente_correta | 0.43 | AXXXA → AXXXA |  |
| dns_nat_4 | parcial | incorreta | incorreta | 0.14 | XXAXX → XXAXX |  |
| dns_nat_5 | parcial | parcialmente_correta | incorreta ✗ | 0.14 | PPXAX → XXXAX |  |
| dns_nat_6 | plausivel_errada | incorreta | incorreta | 0.00 | XXXXX → XXXXX | as rodadas do corretor discordaram em algum critério |
| dns_nat_7 | parcial | parcialmente_correta | parcialmente_correta | 0.43 | AXXPX → AXXAX |  |
| aloha_token_bus_1 | correta | correta | correta | 1.00 | AAAAA → AAAAA |  |
| aloha_token_bus_2 | parcial | parcialmente_correta | parcialmente_correta | 0.71 | AAAXX → AAAXX |  |
| aloha_token_bus_3 | parcial | parcialmente_correta | incorreta ✗ | 0.14 | XAXAX → XXXAX |  |
| aloha_token_bus_4 | parcial | parcialmente_incorreta | parcialmente_incorreta | 0.29 | XXAXX → XXAXX |  |
| aloha_token_bus_5 | parcial | incorreta | incorreta | 0.14 | AXXXX → AXXXX |  |
| aloha_token_bus_6 | plausivel_errada | incorreta | incorreta | 0.00 | XXXXX → XXXXX |  |
| aloha_token_bus_7 | parcial | parcialmente_correta | parcialmente_correta | 0.36 | XAXXP → XAXXP | as rodadas do corretor discordaram em algum critério |
| assinatura_assimetrica_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| assinatura_assimetrica_2 | parcial | parcialmente_correta | parcialmente_correta | 0.43 | AXXX → AXXX |  |
| assinatura_assimetrica_3 | parcial | parcialmente_correta | incorreta ✗ | 0.00 | XAAX → XXXX |  |
| assinatura_assimetrica_4 | parcial | incorreta | incorreta | 0.14 | XXXA → XXXA |  |
| assinatura_assimetrica_5 | parcial | parcialmente_correta | parcialmente_correta | 0.43 | AXXX → AXXX |  |
| assinatura_assimetrica_6 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| assinatura_assimetrica_7 | parcial | parcialmente_correta | parcialmente_correta | 0.57 | PXAX → AXAX |  |
| algoritmo_chave_publica_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| algoritmo_chave_publica_2 | parcial | parcialmente_correta | parcialmente_correta | 0.62 | AAXX → AAXX |  |
| algoritmo_chave_publica_3 | parcial | parcialmente_correta | parcialmente_incorreta ✗ | 0.25 | APPX → AXXX |  |
| algoritmo_chave_publica_4 | parcial | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| algoritmo_chave_publica_5 | parcial | incorreta | incorreta | 0.00 | PXXX → XXXX |  |
| algoritmo_chave_publica_6 | parcial | parcialmente_correta | parcialmente_correta | 0.38 | PXAA → XXAA |  |
| algoritmo_chave_publica_7 | parcial | parcialmente_correta | parcialmente_incorreta ✗ | 0.25 | AXXP → AXXX | as rodadas do corretor discordaram em algum critério |
| algoritmo_chave_publica_8 | parcial | parcialmente_incorreta | parcialmente_incorreta | 0.25 | XXPP → XXAX |  |
| algoritmo_chave_secreta_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| algoritmo_chave_secreta_2 | parcial | parcialmente_correta | correta ✗ | 0.86 | APAX → AAAX |  |
| algoritmo_chave_secreta_3 | parcial | parcialmente_incorreta | parcialmente_incorreta | 0.29 | XAXX → XAXX |  |
| algoritmo_chave_secreta_4 | parcial | parcialmente_incorreta | parcialmente_incorreta | 0.29 | XPXA → XPXA | as rodadas do corretor discordaram em algum critério |
| algoritmo_chave_secreta_5 | parcial | parcialmente_correta | parcialmente_correta | 0.43 | AXXX → AXXX |  |
| algoritmo_chave_secreta_6 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX | as rodadas do corretor discordaram em algum critério |
| algoritmo_chave_secreta_7 | parcial | parcialmente_correta | parcialmente_correta | 0.57 | PXAX → AXAX |  |

Critérios: A atendido, P parcial, X ausente.
