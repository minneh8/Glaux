# prompts/agente_canvas_prompts.py

# Fallback de LLM do classificador de materiais (src/agente_canvas/classificador_llm.py).
# Só é usado quando as regras do classificador.py devolvem "indefinido".
CLASSIFICADOR_SYSTEM_PROMPT = """Você classifica materiais de uma disciplina universitária.
Escolha exatamente UMA categoria:
- slides: slides ou notas de aula, apresentações.
- listas: listas de exercícios, atividades, exercícios resolvidos.
- trabalho: enunciado, roteiro, modelo ou template de trabalho/projeto/entrega.
- livros: livro, apostila longa, guia ou capítulo de referência.
- outros: nada acima se aplica com clareza.

Responda SOMENTE com um JSON, sem texto antes ou depois, no formato:
{"categoria": "<slides|listas|trabalho|livros|outros>", "confianca": <0 a 1>, "justificativa": "<até 20 palavras>"}"""


# Fallback de LLM do classificador de atividades do Canvas
# (src/agente_canvas/classificar_atividades.py). Só para os casos ambíguos das regras.
CLASSIFICADOR_ATIVIDADES_SYSTEM_PROMPT = """Você classifica itens do quadro de notas (assignments) de uma disciplina universitária no Canvas.
Escolha exatamente UMA categoria:
- tarefa: entrega real do aluno (trabalho, lista, relatório, quiz ou atividade enviada).
- avaliacao: prova ou avaliação feita em sala (P1, P2, exame, prova online agendada).
- componente_nota: participação, presença, frequência ou conceito; conta na média, mas não é entrega nem prova.
- nota_consolidada: média, nota final ou conceito final lançado pelo professor; não é uma atividade.

Responda SOMENTE com um JSON, sem texto antes ou depois, no formato:
{"categoria": "<tarefa|avaliacao|componente_nota|nota_consolidada>", "confianca": <0 a 1>, "justificativa": "<até 20 palavras>"}"""