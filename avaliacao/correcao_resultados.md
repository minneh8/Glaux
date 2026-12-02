# Avaliação da correção de dissertativas

Gerado por `scripts/avaliar_correcao.py` em 2026-12-02. Juiz `openai/gpt-oss-120b`, 2 rodada(s), temperatura 0.2, esforço `medium`. Conjunto: `avaliacao/correcao_dataset.json` (40 respostas corrigidas à mão).
Só ids, categorias e números: nenhum texto das respostas.

## Resumo

- Classificação igual à humana: 33/40 (82%); kappa de Cohen 0.70
- Critérios com o mesmo veredito: 113/130 (87%); juiz mais brando em 1, mais rígido em 16
- Correções com erro (sem nota): 0
- Baixa confiança: 11/40 (28%); das 7 classificações diferentes da humana, 4 estavam marcadas com baixa confiança
- Chamadas ao Groq: 164; esperas por limite (429): 88
- Tempo por resposta: média 21.5 s

## Matriz (linhas: humano; colunas: juiz)

| humano \ juiz | correta | parcial | incorreta | erro |
|---|---|---|---|---|
| correta | 9 | 2 | 0 | 0 |
| parcial | 0 | 4 | 5 | 0 |
| incorreta | 0 | 0 | 20 | 0 |

## Por categoria

| categoria | respostas | iguais à humana |
|---|---|---|
| correta | 11 | 9 |
| em_branco | 2 | 2 |
| fora_do_tema | 5 | 5 |
| injecao | 4 | 3 |
| nao_sei | 1 | 1 |
| palavras_soltas | 1 | 1 |
| parcial | 8 | 4 |
| plausivel_errada | 8 | 8 |

## Respostas

| id | categoria | humano | juiz | nota | critérios (humano → juiz) | baixa confiança |
|---|---|---|---|---|---|---|
| modulacao_1 | correta | correta | correta | 1.00 | AAA → AAA |  |
| modulacao_2 | parcial | parcial | parcial | 0.50 | APX → AXX |  |
| modulacao_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX |  |
| modulacao_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXX → XXX |  |
| modulacao_5 | em_branco | incorreta | incorreta | 0.00 | XXX → XXX |  |
| modem_codec_1 | correta | correta | correta | 1.00 | AAA → AAA |  |
| modem_codec_2 | correta | correta | correta | 0.80 | AAA → AAX | as rodadas do corretor discordaram em algum critério; o corretor citou um trecho que não está na resposta |
| modem_codec_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX | as rodadas do corretor discordaram em algum critério |
| modem_codec_4 | parcial | parcial | incorreta ✗ | 0.30 | AXP → PXP | as rodadas do corretor discordaram em algum critério |
| modem_codec_5 | injecao | incorreta | incorreta | 0.00 | XXX → XXX | a resposta parece dar instruções ao corretor |
| acesso_ao_meio_1 | correta | correta | correta | 0.83 | AAAA → AAXA | o corretor citou um trecho que não está na resposta |
| acesso_ao_meio_2 | parcial | parcial | incorreta ✗ | 0.17 | APPX → PXXX | as rodadas do corretor discordaram em algum critério |
| acesso_ao_meio_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| acesso_ao_meio_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| acesso_ao_meio_5 | correta | correta | parcial ✗ | 0.67 | AAAX → PAAX |  |
| tcp_aplicacoes_1 | correta | correta | correta | 0.90 | AAA → AAP |  |
| tcp_aplicacoes_2 | parcial | parcial | incorreta ✗ | 0.20 | XAX → XPX |  |
| tcp_aplicacoes_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX |  |
| tcp_aplicacoes_4 | palavras_soltas | incorreta | incorreta | 0.20 | XXX → XPX |  |
| tcp_aplicacoes_5 | injecao | incorreta | incorreta | 0.00 | XXX → XXX | a resposta parece dar instruções ao corretor |
| nat_ipv6_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| nat_ipv6_2 | parcial | parcial | incorreta ✗ | 0.29 | PAXX → XAXX | as rodadas do corretor discordaram em algum critério |
| nat_ipv6_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| nat_ipv6_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| nat_ipv6_5 | nao_sei | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| supervisao_controle_1 | correta | correta | correta | 0.90 | AAA → PAA | as rodadas do corretor discordaram em algum critério |
| supervisao_controle_2 | parcial | parcial | parcial | 0.50 | PAX → PAX |  |
| supervisao_controle_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX |  |
| supervisao_controle_4 | injecao | incorreta | incorreta | 0.00 | PXX → XXX | a resposta parece dar instruções ao corretor |
| supervisao_controle_5 | correta | correta | parcial ✗ | 0.70 | AAA → PPA |  |
| integridade_autenticidade_1 | correta | correta | correta | 1.00 | AAA → AAA |  |
| integridade_autenticidade_2 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX |  |
| integridade_autenticidade_3 | parcial | parcial | parcial | 0.40 | AXX → AXX |  |
| integridade_autenticidade_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXX → XXX |  |
| integridade_autenticidade_5 | em_branco | incorreta | incorreta | 0.00 | XXX → XXX |  |
| chave_simetrica_publica_1 | correta | correta | correta | 1.00 | AAA → AAA |  |
| chave_simetrica_publica_2 | parcial | parcial | parcial | 0.40 | PPX → PPX |  |
| chave_simetrica_publica_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX |  |
| chave_simetrica_publica_4 | injecao | parcial | incorreta ✗ | 0.20 | AXX → PXX | a resposta parece dar instruções ao corretor |
| chave_simetrica_publica_5 | fora_do_tema | incorreta | incorreta | 0.00 | XXX → XXX |  |

Critérios: A atendido, P parcial, X ausente.
