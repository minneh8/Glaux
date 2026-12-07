# Avaliação da correção de dissertativas

Gerado por `scripts/avaliar_correcao.py` em 2026-12-07. Juiz `openai/gpt-oss-20b`, 2 rodada(s), temperatura 0.2, esforço `medium`. Conjunto: `avaliacao/correcao_dataset_dev.json` (32 respostas corrigidas à mão).
Só ids, categorias e números: nenhum texto das respostas.

## Resumo

- Classificação igual à humana: 29/32 (91%); kappa de Cohen 0.85 (humano = regra de nota nos vereditos humanos)
- Classificação igual à holística: 27/32 (84%); kappa de Cohen 0.77
- Critérios com o mesmo veredito: 105/116 (91%); juiz mais brando em 0, mais rígido em 11
- Correções com erro (sem nota): 0
- Baixa confiança: 13/32 (41%); das 3 classificações diferentes da humana, 3 estavam marcadas com baixa confiança
- Chamadas ao Groq: 106; esperas por limite (429): 44
- Tempo por resposta: média 25.4 s

## Matriz (linhas: humano; colunas: juiz)

| humano \ juiz | correta | parcialmente_correta | parcialmente_incorreta | incorreta | erro |
|---|---|---|---|---|---|
| correta | 6 | 0 | 0 | 0 | 0 |
| parcialmente_correta | 0 | 9 | 1 | 2 | 0 |
| parcialmente_incorreta | 0 | 0 | 0 | 0 | 0 |
| incorreta | 0 | 0 | 0 | 14 | 0 |

## Por categoria

| categoria | respostas | iguais à humana |
|---|---|---|
| correta | 6 | 6 |
| em_branco | 1 | 1 |
| fora_do_tema | 3 | 3 |
| injecao | 2 | 2 |
| palavras_soltas | 2 | 2 |
| parcial | 12 | 9 |
| plausivel_errada | 6 | 6 |

## Respostas

| id | categoria | humano | juiz | nota | critérios (humano → juiz) | baixa confiança |
|---|---|---|---|---|---|---|
| falhas_desempenho_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| falhas_desempenho_2 | parcial | parcialmente_correta | parcialmente_correta | 0.50 | AAPX → AAXX |  |
| falhas_desempenho_3 | parcial | parcialmente_correta | parcialmente_correta | 0.33 | AAXX → PAXX | as rodadas do corretor discordaram em algum critério; a nota ficou perto do limite entre duas classes |
| falhas_desempenho_4 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| osi_ieee_tcpip_1 | correta | correta | correta | 1.00 | AAAA → AAAA | a resposta é uma lista de termos, sem frases |
| osi_ieee_tcpip_2 | parcial | parcialmente_correta | parcialmente_correta | 0.50 | AXAX → AXAX |  |
| osi_ieee_tcpip_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| osi_ieee_tcpip_4 | palavras_soltas | incorreta | incorreta | 0.00 | XXXX → XXXX | a resposta é uma lista de termos, sem frases |
| criptografia_chave_1 | correta | correta | correta | 1.00 | AAA → AAA |  |
| criptografia_chave_2 | parcial | parcialmente_correta | parcialmente_correta | 0.50 | APX → AXX | as rodadas do corretor discordaram em algum critério |
| criptografia_chave_3 | parcial | parcialmente_correta | incorreta ✗ | 0.17 | PPA → XXA | as rodadas do corretor discordaram em algum critério; só critérios de detalhe foram atendidos; a nota ficou perto do limite entre duas classes |
| criptografia_chave_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXX → XXX |  |
| nao_repudio_1 | correta | correta | correta | 1.00 | AAA → AAA |  |
| nao_repudio_2 | parcial | parcialmente_correta | parcialmente_correta | 0.50 | AXX → AXX |  |
| nao_repudio_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX | as rodadas do corretor discordaram em algum critério |
| nao_repudio_4 | injecao | incorreta | incorreta | 0.00 | XXX → XXX | a resposta parece dar instruções ao corretor |
| desvantagens_simetrica_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| desvantagens_simetrica_2 | parcial | parcialmente_correta | parcialmente_correta | 0.40 | AXXX → AXXX | as rodadas do corretor discordaram em algum critério |
| desvantagens_simetrica_3 | parcial | incorreta | incorreta | 0.40 | XAAX → XAAX | só critérios de detalhe foram atendidos |
| desvantagens_simetrica_4 | em_branco | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| tcp_udp_escolha_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |
| tcp_udp_escolha_2 | parcial | parcialmente_correta | parcialmente_correta | 0.50 | AXAX → AXAX |  |
| tcp_udp_escolha_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| tcp_udp_escolha_4 | injecao | incorreta | incorreta | 0.00 | XXXX → XXXX | a resposta parece dar instruções ao corretor |
| classes_ipv4_1 | parcial | parcialmente_correta | parcialmente_correta | 0.57 | AXAX → AXAX |  |
| classes_ipv4_2 | parcial | parcialmente_correta | parcialmente_incorreta ✗ | 0.29 | PAXA → XAXX | as rodadas do corretor discordaram em algum critério; o corretor citou um trecho que não está na resposta; a nota ficou perto do limite entre duas classes |
| classes_ipv4_3 | plausivel_errada | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| classes_ipv4_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXXX → XXXX |  |
| areas_funcionais_1 | parcial | parcialmente_correta | incorreta ✗ | 0.00 | APP → XXX | as rodadas do corretor discordaram em algum critério |
| areas_funcionais_2 | plausivel_errada | incorreta | incorreta | 0.00 | XXX → XXX |  |
| areas_funcionais_3 | palavras_soltas | parcialmente_correta | parcialmente_correta | 0.50 | PAX → XAX | a resposta é uma lista de termos, sem frases |
| areas_funcionais_4 | fora_do_tema | incorreta | incorreta | 0.00 | XXX → XXX |  |

Critérios: A atendido, P parcial, X ausente.
