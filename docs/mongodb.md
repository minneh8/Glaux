# Integração com MongoDB

Plano e progresso da persistência em MongoDB no Glaux (branch `feature/mongodb`).
Atualize este arquivo ao fim de cada etapa.

## Objetivo

Reunir num banco MongoDB o que hoje está espalhado em arquivos e no SQLite local, com os
dados separados por usuário:

- contas (cadastro e login), token do Canvas cifrado e estado da sincronização;
- tarefas, atividades e notas que o Canvas devolve só para o dono do token;
- avisos dos cursos;
- histórico de resumos do Tutor;
- sessões de exercícios, respostas e tentativas do Gerador;
- desempenho por matéria (Desempenho e Tutor).

Os PDFs (`data/raw`) e o índice vetorial do RAG (`data/chroma`) continuam fora do Mongo. O RAG não muda.

## Como ativar

No `.env`, `MONGODB_URI` (Atlas ou Mongo local) e `MONGODB_DB` (padrão `glaux`). Sem
`MONGODB_URI`, a API continua usando o SQLite (`data/glaux.db`). A URI nunca é impressa nem
registrada em log: erros de conexão mostram só o tipo do erro.

## Decisões

| Tema | Decisão | Motivo |
|---|---|---|
| Senha | argon2 (`argon2-cffi`), que já estava em uso | Primeira recomendação da OWASP; trocar por bcrypt não traria ganho. |
| Sessão | JWT em cookie httpOnly (`glaux_sessao`), 7 dias, com `versao_sessao` | Um script injetado na página não consegue ler o cookie; a checagem de origem já cobre o CSRF; "sair de todos" e troca de senha derrubam os JWT antigos. |
| Chaves | `JWT_SECRET` e `CANVAS_TOKEN_KEY`, com fallback para `APP_SECRET_KEY` e `FERNET_KEY` | Nomes novos sem quebrar os `.env` existentes (`api/seguranca.py`). |
| Token do Canvas | Cifrado com Fernet, guardado em `usuarios.canvas.token_cifrado` | Nunca é devolvido nem registrado em log. |
| Ids de usuário | Inteiros vindos de um contador atômico (`find_one_and_update` com `$inc` e `upsert`) | O JWT, as pastas e as rotas já usavam ids inteiros; ObjectId exigiria mexer em tudo isso. |
| Cliente | Um `MongoClient` único por processo (`src/db/conexao.py`) | Os jobs da API rodam em threads e compartilham o pool. Usamos pymongo, e não motor, porque as rotas são síncronas. |
| Fallback | SQLite quando `MONGODB_URI` não está definido | Nada quebra para quem não configurou o Mongo; os testes de `tests/api` rodam nos dois bancos. |
| Interface | `BancoMongo` tem a mesma interface de `api.db.Banco` | Rotas, auth e calendário não mudaram. |
| CLI e Streamlit | Continuam em arquivo, com o token do `.env` | Mais simples e sem risco para a esteira. Os agentes só usam o Mongo quando recebem um `armazem`. |
| Datas | Instantes viram BSON Date em UTC; dias de calendário (`YYYY-MM-DD`) e horários da rotina (`HH:MM`) continuam texto | Os instantes ordenam certo e permitem TTL; converter dias e horários para UTC trocaria o dia. A API devolve ISO 8601, e o frontend converte com `new Date`. |
| Relógio | `agora()` do `BancoMongo` é estritamente crescente, na resolução de milissegundo | O BSON Date guarda milissegundos (o SQLite guardava microssegundos). Sem isso, "matéria vista" e "sincronização" no mesmo milissegundo empatavam e o badge de novidades sumia. |
| Tentativas | Uma resposta por questão (`_id = questao_id`), com a última nos campos de cima e o histórico em `tentativas` (`$push` com `$slice: -20`) | Nenhuma métrica atual muda (acertos, nota média e Desempenho usam a última resposta), e o "Refazer as erradas" passa a deixar histórico. |
| Resumo estruturado | Guardado como subdocumento; volta como texto JSON na API | Consultável no banco, mantendo o contrato da API. |

### O que fica local, e por quê

| Dado | Motivo |
|---|---|
| PDFs (`data/raw/<curso>/...`) | São arquivos grandes, compartilhados entre os alunos do curso. |
| Índice do RAG (`data/chroma`) e `indice_manifest.json` | O manifesto descreve o índice desta máquina. |
| Catálogo `_arquivos.json` | Descreve os PDFs que estão no disco (o código confere se cada um existe). |
| `curso.json` | Metadado do curso que fica junto dos PDFs. |
| `tutor_output.json`, `questoes_output.json` e logs | São saída da CLI. |
| `token.json` e `credentials.json` do agente ABNT | São credenciais OAuth locais. |
| Jobs | Ficam em memória, porque são temporários. |
| No navegador: tema, avisos dispensados e as marcas da sessão | Preferências do aparelho. |

## Coleções e índices

Todo documento de dado do aluno leva `usuario_id`.

| Coleção | Conteúdo | Índices |
|---|---|---|
| `usuarios` | `_id` inteiro, nome, e-mail, senha (argon2), perfil, `canvas: {token_cifrado, usuario_id, nome, avatar}`, `versao_sessao` | `email` único |
| `contadores` | `{_id: nome, valor}` para os ids inteiros | — |
| `kv` | Valores soltos (ex.: `ultima_sync`) | (`usuario_id`, `chave`) único |
| `cursos_usuario` | Matrícula, `sync {ultima, anterior, novos}`, `incremental {ultimo_updated_at, ultimo_file_id, sincronizado_em, canvas_id}` e `visto_em` | (`usuario_id`, `course_id`) único |
| `canvas_pessoal` | `tarefas`, `atividades` e `notas` do aluno por curso | (`usuario_id`, `course_id`) único |
| `avisos` | Avisos do curso (`_id = course_id`), compartilhados entre os alunos | `_id` |
| `resumos` | Histórico do Tutor | (`usuario_id`, `course_id`, `criado_em` desc) |
| `sessoes` | Sessão de exercícios com as `questoes` embutidas | (`usuario_id`, `course_id`), `questoes.id` |
| `respostas` | `_id = questao_id`, última resposta e `tentativas` (até 20) | (`usuario_id`, `course_id`, `respondido_em`), (`usuario_id`, `sessao_id`) |
| `desempenho` | Média e tópicos fracos dos simulados (era `student_performance.json`, global) | (`usuario_id`, `course_id`) único |
| `rotina`, `eventos` | Calendário do aluno | (`usuario_id`, `dia`, `inicio`), (`usuario_id`, `inicio`) |
| `eventos_excecoes` | Ocorrências alteradas ou excluídas | (`usuario_id`, `serie`, `data`) único |
| `eventos_desfazer` | Ações do "Desfazer" (as últimas 50 por aluno) | `usuario_id`; TTL de 1 dia em `criado_em` |
| `avisos_lidos` | Avisos abertos pelo aluno | (`usuario_id`, `aviso_id`) único |
| `classificacao_manual` | Categoria corrigida pelo aluno | (`usuario_id`, `course_id`, `assignment_id`) único |
| `classificacao_llm` | Cache da LLM por atividade, compartilhado | (`course_id`, `assignment_id`) único |
| `perfil_legado` | Perfil de antes do login (sem dono), até alguém assumir | — |

Os índices são criados na subida da API (`src/db/conexao.criar_indices`, idempotente).

## Módulos

- `src/db/conexao.py`: cliente único, `banco_padrao()` (ping e índices), `criar_indices`, `proximo_id`.
- `src/db/banco_mongo.py`: `BancoMongo` (mesma interface da `Banco` do SQLite).
- `src/db/armazem_mongo.py`: `ArmazemMongo`, com o que os agentes gravavam em JSON (estado incremental, tarefas, atividades, notas, avisos e desempenho), mais `importar_arquivos()`.
- `api/db.py`: `abrir_banco()` (Mongo se houver `MONGODB_URI`, senão SQLite) e `Banco.armazem()` (`None` no SQLite).
- Agentes: `CanvasService`, `EstadoAluno`, `performance_store`, Gerador e `TutorService` aceitam um `armazem` opcional. Sem ele, o comportamento é o de antes.

## Etapas

| Etapa | Situação | Commit |
|---|---|---|
| (a) Merge da `origin/main` (juiz 120b) | Concluída | `3d6039c` |
| (b) `src/db/` (conexão, índices, contador), `BancoMongo` e os testes de `tests/api` nos dois bancos | Concluída | `b53ff0c` |
| (c) Armazém opcional no Agente Canvas, `EstadoAluno` e `performance_store`; o Tutor recebe o desempenho do usuário | Concluída | `3374a66` |
| (d) Tutor: tarefas do usuário em vez da pasta compartilhada | Concluída | `92f9818` |
| (d) Tutor: avisos lidos de onde o Agente Canvas grava | Concluída | `c356535` |
| (e) `GET /api/sessoes` e `GET /api/progresso` (com `tentativas` e `acertouDePrimeira`) e histórico na tela de Exercícios | Próxima | — |
| (f) `scripts/migrar_mongo.py` (idempotente, `--dry-run`, por e-mail), reaproveitando `ArmazemMongo.importar_arquivos` e importando o SQLite (tentativas com 1 item a partir da resposta existente) | Pendente | — |
| (g) `docs/DECISOES.md` (seção MongoDB), README, `.env.example` e `scripts/gerar_chaves.py` com os nomes novos | Pendente | — |
| Teste manual com o Atlas: cadastro, login, token do Canvas, sincronizar, resumo, questões, histórico e progresso, com uma segunda conta para conferir o isolamento | Pendente | — |

Observação sobre a etapa (d): os problemas 2 e 3 estão no plano de estudo do Tutor
(`generate_study_plan`), que hoje é usado pela CLI e pelo Streamlit. A API só chama
`generate_summary_for_course`, que não lê tarefas, avisos nem desempenho. As correções deixam
o Tutor certo para qualquer uso com usuário.

## Pendências

- **Bug da média do Canvas no plano de estudo (fora do escopo):** `TutorService._carregar_desempenho` calcula a média a partir de `score` e `points_possible` dentro de `assignments.json`, mas esses campos ficam no `notas.json`. A média do Canvas no plano sempre sai vazia.
- **Atlas ainda não testado:** os testes usam mongomock. Falta o teste manual com o cluster M0.
- `scripts/gerar_chaves.py` ainda grava `APP_SECRET_KEY` e `FERNET_KEY`. Funciona por causa do fallback; a atualização está na etapa (g).

## Testes

`tests/api` roda em SQLite e em Mongo (mongomock). Os testes nunca usam o Atlas: o `conftest`
remove `MONGODB_URI`, `MONGODB_DB`, `JWT_SECRET` e `CANVAS_TOKEN_KEY` do ambiente.

Resultado ao fim da etapa (d), com **1024 testes passando**:

| Grupo | Resultado |
|---|---|
| api (SQLite e Mongo) | 227 passed |
| db (Mongo) | 34 passed |
| canvas | 19 passed |
| gerador | 625 passed |
| orquestrador | 8 passed |
| tutor | 12 passed |
| testes soltos em `tests/` (ações, busca, incremental, performance…) | 99 passed |

Para rodar: `.\.venv\Scripts\python.exe -m pytest tests -q`
