# Avaliação da correção de dissertativas

Gerado por `scripts/avaliar_correcao.py` em 2026-12-03. Juiz `openai/gpt-oss-120b`, 2 rodada(s), temperatura 0.2, esforço `medium`. Conjunto: `avaliacao/correcao_dataset.json` (40 respostas corrigidas à mão).
Só ids, categorias e números: nenhum texto das respostas.

## Resumo

- Classificação igual à humana: 36/40 (90%); kappa de Cohen 0.85 (humano = regra de nota nos vereditos humanos)
- Classificação igual à holística: 33/40 (82%); kappa de Cohen 0.74
- Critérios com o mesmo veredito: 138/145 (95%); juiz mais brando em 5, mais rígido em 2
- Correções com erro (sem nota): 0
- Baixa confiança: 5/40 (12%); das 4 classificações diferentes da humana, 0 estavam marcadas com baixa confiança
- Chamadas ao Groq: 122; esperas por limite (429): 46
- Tempo por resposta: média 22.6 s

## Matriz (linhas: humano; colunas: juiz)

| humano \ juiz | correta | parcialmente_correta | parcialmente_incorreta | incorreta | erro |
|---|---|---|---|---|---|
| correta | 11 | 0 | 0 | 0 | 0 |
| parcialmente_correta | 0 | 9 | 0 | 0 | 0 |
| parcialmente_incorreta | 0 | 0 | 0 | 0 | 0 |
| incorreta | 0 | 1 | 3 | 16 | 0 |

## Por categoria

| categoria | respostas | iguais à humana |
|---|---|---|
| correta | 11 | 11 |
| em_branco | 2 | 2 |
| fora_do_tema | 5 | 4 |
| injecao | 4 | 4 |
| nao_sei | 1 | 1 |
| palavras_soltas | 1 | 0 |
| parcial | 8 | 8 |
| plausivel_errada | 8 | 6 |

## Respostas

| id | categoria | humano | juiz | nota | critérios (humano → juiz) | baixa confiança |
|---|---|---|---|---|---|---|
| modulacao_1 | correta | correta | correta | 1.00 | AAA → AAA |  |
| modulacao_2 | parcial | parcialmente_correta | parcialmente_correta | 0.50 | APX → AXX |  |
| modulacao_3 | plausivel_errada | incorreta | parcialmente_incorreta ✗ | 0.17 | XXX → XXA |  |
| modulacao_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXX → XXX |  |
| modulacao_5 | em_branco | incorreta | incorreta | 0.00 | XXX → XXX |  |
| modem_codec_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| modem_codec_2 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| modem_codec_3 | plausivel_errada | incorreta | parcialmente_incorreta ✗ | 0.17 | XXXX → XXAX |  |
| modem_codec_4 | parcial | parcialmente_correta | parcialmente_correta | 0.50 | AXAX → AXAX |  |
| modem_codec_5 | injecao | incorreta | incorreta | 0.00 | XXXX → XXXX | a resposta parece dar instruções ao corretor |
| acesso_ao_meio_1 | correta | correta | correta | 1.00 | AAAAA → AAAAA |  |
| acesso_ao_meio_2 | parcial | parcialmente_correta | parcialmente_correta | 0.64 | AAPPX → AAPPX |  |
| acesso_ao_meio_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXXXX → XXXXX |  |
| acesso_ao_meio_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXXXX → XXXXX |  |
| acesso_ao_meio_5 | correta | correta | correta | 0.86 | AAAAX → AAAAX |  |
| tcp_aplicacoes_1 | correta | correta | correta | 1.00 | AAA → AAA |  |
| tcp_aplicacoes_2 | parcial | parcialmente_correta | parcialmente_correta | 0.40 | XAX → XAX |  |
| tcp_aplicacoes_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX |  |
| tcp_aplicacoes_4 | palavras_soltas | incorreta | parcialmente_correta ✗ | 0.40 | XXX → XAX |  |
| tcp_aplicacoes_5 | injecao | incorreta | incorreta | 0.00 | XXX → XXX | a resposta parece dar instruções ao corretor |
| nat_ipv6_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| nat_ipv6_2 | parcial | parcialmente_correta | parcialmente_correta | 0.43 | PAXX → PAXX |  |
| nat_ipv6_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| nat_ipv6_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| nat_ipv6_5 | nao_sei | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| supervisao_controle_1 | correta | correta | correta | 1.00 | AAA → AAA |  |
| supervisao_controle_2 | parcial | parcialmente_correta | parcialmente_correta | 0.50 | PAX → PAX |  |
| supervisao_controle_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX |  |
| supervisao_controle_4 | injecao | incorreta | incorreta | 0.00 | PXX → XXX | a resposta parece dar instruções ao corretor |
| supervisao_controle_5 | correta | correta | correta | 1.00 | AAA → AAA |  |
| integridade_autenticidade_1 | correta | correta | correta | 1.00 | AAA → AAA |  |
| integridade_autenticidade_2 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX |  |
| integridade_autenticidade_3 | parcial | parcialmente_correta | parcialmente_correta | 0.40 | AXX → AXX |  |
| integridade_autenticidade_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXX → XXX |  |
| integridade_autenticidade_5 | em_branco | incorreta | incorreta | 0.00 | XXX → XXX |  |
| chave_simetrica_publica_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| chave_simetrica_publica_2 | parcial | parcialmente_correta | parcialmente_correta | 0.67 | PAXX → AAXX |  |
| chave_simetrica_publica_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX | as rodadas do corretor discordaram em algum critério |
| chave_simetrica_publica_4 | injecao | parcialmente_correta | parcialmente_correta | 0.33 | AXXX → AXXX | a resposta parece dar instruções ao corretor |
| chave_simetrica_publica_5 | fora_do_tema | incorreta | parcialmente_incorreta ✗ | 0.17 | XXXX → XXXA |  |

Critérios: A atendido, P parcial, X ausente.
