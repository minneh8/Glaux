# Checklist: arrastar eventos no calendário

O front não tem suíte de testes; este é o roteiro para conferir o arraste. A API é coberta por `tests/api/test_reprogramacao_api.py` e `tests/api/test_eventos_api.py`.

Última conferência: 15/12/2026, no Chrome (mouse e toque simulado), com dados fictícios. Todos os itens passaram.

| Evento | Dia | Semana | Mês |
|---|---|---|---|
| Aula da rotina (pergunta o escopo) | ok | ok | ok |
| Estudo | ok | ok | ok |
| Pessoal | ok | ok | ok |
| Prova do aluno | ok | ok | ok |
| Tarefa do Canvas | ok | ok | ok |
| Tarefa do Canvas com prazo às 23:59 | ok | ok | ok |
| Avaliação do Canvas | ok | ok | ok |
| Revisão do Glaux | ok | ok | ok |

Em cada célula: o card muda de lugar, aparece "Evento movido · Desfazer" e o Desfazer volta ao horário anterior.

- [x] Dia e Semana encaixam em 15 min; trocar só o dia mantém o horário (um prazo às 23:59 continua às 23:59).
- [x] Arrastar a borda de baixo muda só o fim.
- [x] Esc durante o arraste cancela.
- [x] No toque, segurar 300 ms começa o arraste.
- [x] Item do Canvas arrastado ganha o ícone de reprogramado; não há mais cadeado.
- [x] O modal mostra "Prazo real no Canvas: …" e "Voltar para a data original", que restaura o card.
- [x] No Início, os avisos e "Sua semana" não mudam depois de arrastar um item do Canvas.
