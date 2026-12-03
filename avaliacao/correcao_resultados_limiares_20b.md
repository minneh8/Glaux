# Avaliação da correção de dissertativas

Gerado por `scripts/avaliar_correcao.py` em 2026-12-03. Juiz `openai/gpt-oss-20b`, 2 rodada(s), temperatura 0.2, esforço `medium`. Conjunto: `avaliacao/correcao_dataset_limiares.json` (1 respostas corrigidas à mão).
Só ids, categorias e números: nenhum texto das respostas.

## Resumo

- Classificação igual à humana: 1/1 (100%); kappa de Cohen 1.00 (humano = regra de nota nos vereditos humanos)
- Classificação igual à holística: 1/1 (100%); kappa de Cohen 1.00
- Critérios com o mesmo veredito: 4/4 (100%); juiz mais brando em 0, mais rígido em 0
- Correções com erro (sem nota): 0
- Baixa confiança: 0/1 (0%); das 0 classificações diferentes da humana, 0 estavam marcadas com baixa confiança
- Chamadas ao Groq: 2; esperas por limite (429): 0
- Tempo por resposta: média 3.2 s

## Matriz (linhas: humano; colunas: juiz)

| humano \ juiz | correta | parcialmente_correta | parcialmente_incorreta | incorreta | erro |
|---|---|---|---|---|---|
| correta | 1 | 0 | 0 | 0 | 0 |
| parcialmente_correta | 0 | 0 | 0 | 0 | 0 |
| parcialmente_incorreta | 0 | 0 | 0 | 0 | 0 |
| incorreta | 0 | 0 | 0 | 0 | 0 |

## Por categoria

| categoria | respostas | iguais à humana |
|---|---|---|
| correta | 1 | 1 |

## Respostas

| id | categoria | humano | juiz | nota | critérios (humano → juiz) | baixa confiança |
|---|---|---|---|---|---|---|
| cidr_1 | correta | correta | correta | 1.00 | AAAA → AAAA |  |

Critérios: A atendido, P parcial, X ausente.
