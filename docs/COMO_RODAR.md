# Como rodar o Glaux (API + frontend)

Passo a passo para subir o Glaux numa máquina nova e fazer a validação com pessoas. Os comandos são para **macOS (zsh)** e servem também no **Linux** (bash); os equivalentes no Windows estão no fim. A seção "Apresentação" traz os comandos dos três sistemas.

São dois processos, cada um no seu terminal:

| Parte | Onde roda | Porta |
|---|---|---|
| API (FastAPI) | raiz do repositório | `127.0.0.1:8000` |
| Frontend (Vite) | `frontend/` | `5173` (repassa `/api` para a porta 8000) |

As pessoas abrem só o frontend: **http://localhost:5173**.

## 1. Pré-requisitos

- **Python 3.12** e **Node 20 ou mais novo** (o Vite 5 do projeto pede Node ≥ 18; usamos 20).

  ```zsh
  brew install python@3.12 node
  python3.12 --version   # 3.12.x
  node -v                # v20 ou mais novo
  ```

- **Git** (vem com as Command Line Tools do Xcode: `xcode-select --install`).
- Espaço em disco: cerca de 3 GB (dependências do Python, modelo de embeddings, PDFs e índice).

> Não testamos em Mac Intel. As versões novas do PyTorch (usado pelos embeddings) só têm pacote pronto para Apple Silicon.

## 2. Código

```zsh
git clone https://github.com/minneh8/Glaux.git   # só na primeira vez
cd Glaux
git fetch
git checkout feature/integracao
git pull
```

## 3. Python (API)

Na raiz do repositório:

```zsh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

- O `pip install` demora alguns minutos e instala o PyTorch junto (por causa do `sentence-transformers`).
- Em cada terminal novo, rode `source .venv/bin/activate` antes de usar `python`.

Para conferir (opcional):

```zsh
pip check
python -m pytest -q    # roda tudo sem Canvas e sem LLM (serviços falsos)
```

## 4. Frontend

```zsh
cd frontend
npm install
cd ..
```

## 5. O arquivo `.env`

O `.env` fica na raiz, **fora do Git**, e tem os segredos. Crie a partir do modelo:

```zsh
cp .env.example .env
```

Variáveis (os valores vêm de quem coordena a validação ou das contas de cada um):

| Variável | Para quê |
|---|---|
| `CANVAS_API_URL` | Endereço do Canvas da instituição (obrigatório; o mesmo para todo mundo) |
| `GROQ_API_KEY` | Chave da Groq, usada no resumo, nos exercícios e na correção (https://console.groq.com/keys) |
| `GROQ_MODEL_CLASSIFICADOR` | Opcional; pode deixar como está |
| `APP_SECRET_KEY` | Assina o cookie de sessão do login |
| `FERNET_KEY` | Cifra o token do Canvas de cada pessoa no banco |
| `PERMITIR_TOKEN_ENV` | Deixe `false`: cada pessoa usa o próprio token |
| `CANVAS_API_KEY` | Só é usado com `PERMITIR_TOKEN_ENV=true` (desenvolvimento); na validação pode ficar como está |
| `FRONT_ORIGIN` | `http://localhost:5173` (veja a seção 9 para acesso de outros computadores) |
| `COOKIE_SEGURO` | `false` (o acesso é por HTTP, não HTTPS) |
| `CADASTRO_ABERTO` | `true` (ou ausente): qualquer pessoa cria conta. `false`: só entram as contas já criadas (veja a seção 10) |
| `DEMO_CAIO_EMAIL`, `DEMO_CAIO_SENHA`, `DEMO_LUCAS_EMAIL`, `DEMO_LUCAS_SENHA` | Só para a apresentação: as duas contas que o `scripts/criar_contas_demo.py` cria |

### Gerar `APP_SECRET_KEY` e `FERNET_KEY`

Com o `.venv` ativo, gere cada valor e cole depois do `=` da linha correspondente no `.env`:

```zsh
python -c "import secrets; print(secrets.token_urlsafe(48))"                       # APP_SECRET_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # FERNET_KEY
```

> O `scripts/gerar_chaves.py` só acrescenta as variáveis que **não existem** no `.env`. Num `.env` copiado do `.env.example`, as linhas já existem (vazias), então ele não preenche nada. Use os comandos acima.

> **Não troque essas duas chaves durante os testes.** Trocar a `APP_SECRET_KEY` desconecta todo mundo. Trocar a `FERNET_KEY` torna ilegíveis os tokens do Canvas já salvos, e cada pessoa precisa colar o token de novo.

## 6. Os dados (`data/`)

A pasta `data/` fica fora do Git. Sem ela a API sobe normalmente, mas sem matérias, que aparecem depois da sincronização. Há dois caminhos:

**A. Sincronizar pelo site (mais simples).** Depois de entrar e colar o token (seção 8), clique em **Sincronizar** no Início.
- O Glaux baixa os PDFs das matérias (cerca de 360 MB em 12 matérias) e monta o índice de busca na CPU.
- Na primeira vez ele também baixa o modelo de embeddings `intfloat/multilingual-e5-base` (cerca de 1 GB) do Hugging Face.
- Tempo de referência num notebook Windows: **cerca de 40 min para indexar tudo**, ou uns 8 min por matéria grande, mais o download. Um Mac com Apple Silicon tende a ser mais rápido.
- O índice e os PDFs são compartilhados: quando a primeira pessoa sincroniza uma matéria, as outras que sincronizam a mesma matéria não esperam o download nem a indexação de novo.

**B. Copiar de quem já sincronizou (mais rápido).** Copie só a parte compartilhada: `data/raw`, `data/chroma` e `data/indice_manifest.json`.
- **Não copie** `data/glaux.db`, `data/canvas_state/` nem `data/usuarios/`.
- Também **não copie** os arquivos `assignments.json`, `atividades.json` e `notas.json` de dentro de `data/raw`. Eles são as notas de quem sincronizou: na máquina nova ficariam "sem dono" e qualquer conta poderia importá-los.

Quem envia gera o pacote, na raiz do repositório (zsh, ou Git Bash no Windows):

```zsh
tar --exclude='assignments.json' --exclude='atividades.json' --exclude='notas.json' \
    -czf glaux-dados.tgz data/raw data/chroma data/indice_manifest.json
```

Quem recebe extrai na raiz do repositório:

```zsh
tar -xzf glaux-dados.tgz
```

Mesmo copiando, cada pessoa ainda precisa sincronizar uma vez para trazer as **próprias** notas e entregas, mas sem refazer o índice.

## 7. Subir

**Terminal 1: API** (na raiz, com o `.venv` ativo; sem `--reload`, para um reinício não derrubar as tarefas em andamento):

```zsh
source .venv/bin/activate
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Confira em http://localhost:8000/api/saude, que deve responder `{"ok":true}`.

**Terminal 2: frontend:**

```zsh
cd frontend
VITE_USE_MOCK=false npm run dev -- --strictPort
```

Abra **http://localhost:5173**. O `--strictPort` faz o Vite parar com erro se a 5173 estiver ocupada, em vez de mudar para a 5174 (o que daria 403; veja a seção 11).

Para desligar: `Ctrl+C` em cada terminal.

## 8. Para cada testador

1. Abrir http://localhost:5173 e **criar uma conta** (nome, e-mail e senha de 8 caracteres ou mais).
2. Gerar o **próprio token do Canvas**: no Canvas da instituição, clicar na foto (**Conta**) → **Configurações**, rolar até **Integrações aprovadas** e clicar em **+ Novo token de acesso**. Em "Finalidade", escrever "Glaux", gerar e copiar o token, que aparece uma vez só. A própria tela do Glaux mostra esses passos.
3. No Glaux, em **Configurações → Conta**, colar o token e conectar.
4. **Sincronizar** no Início e, depois, usar Matérias, Resumos, Exercícios e Desempenho.
5. No fim, se quiser, a pessoa pode excluir a conta em Configurações → Conta e **revogar o token** no Canvas (mesma tela onde ele foi gerado).

Cada conta só vê os próprios dados: notas, entregas, resumos, simulados, calendário e perfil.

## 9. Outros computadores na mesma rede (opcional)

Para testadores usarem os próprios computadores, acessando a máquina que roda o Glaux:

1. Descubra o IP da máquina: `ipconfig getifaddr en0` (Wi-Fi).
2. No `.env`, acrescente essa origem ao `FRONT_ORIGIN`, separada por vírgula, e reinicie a API:
   `FRONT_ORIGIN=http://localhost:5173,http://192.168.0.10:5173` (troque pelo seu IP).
3. Suba o frontend aceitando conexões da rede:
   `VITE_USE_MOCK=false npm run dev -- --host --strictPort`
4. Os testadores abrem `http://<IP>:5173`. Se o macOS perguntar se o `node` pode aceitar conexões, permita.

A API continua em `127.0.0.1:8000`, porque o Vite repassa as chamadas. Não abra a porta 8000 para a rede. Deixe `COOKIE_SEGURO=false`: com `true`, o cookie de sessão só vai por HTTPS e todo mundo leva 401 depois do login.

## 10. Apresentação

Na apresentação o login é fixo: só duas contas (Caio Peccinato e Lucas Minneh) e o cadastro fechado. Faça tudo isso **antes** do dia, na máquina que vai rodar o Glaux, porque a sincronização demora (seção 6).

### 1. Preencher o `.env`

Além das variáveis da seção 5 (`APP_SECRET_KEY`, `FERNET_KEY`, `GROQ_API_KEY`, `CANVAS_API_URL`), preencha:

```
CADASTRO_ABERTO=false
DEMO_CAIO_EMAIL=
DEMO_CAIO_SENHA=
DEMO_LUCAS_EMAIL=
DEMO_LUCAS_SENHA=
```

- As senhas seguem a regra do cadastro: 8 caracteres ou mais.
- O `.env` fica fora do Git. Não mande as senhas pelo grupo nem cole em slides.
- Com `CADASTRO_ABERTO=false`, a tela de entrar não mostra "Criar conta" e a API recusa cadastros novos (403). O login das contas que já existem continua normal.

### 2. Criar as contas

Na raiz do repositório:

```bash
# Linux
.venv/bin/python scripts/criar_contas_demo.py
```

```zsh
# macOS
.venv/bin/python scripts/criar_contas_demo.py
```

```powershell
# Windows (PowerShell)
.\.venv\Scripts\python.exe scripts\criar_contas_demo.py
```

Ele mostra só `conta Caio Peccinato (...) criada` e `conta Lucas Minneh (...) criada`, sem as senhas. As duas contas começam com média de aprovação 5,0.

- Pode rodar de novo quantas vezes quiser: não duplica as contas nem apaga dados (perfil, token do Canvas, resumos, simulados).
- Para trocar uma senha, mude no `.env` e rode de novo: a conta fica `atualizada` e as sessões abertas dela caem.
- Se faltar alguma variável `DEMO_*`, ele diz qual e não mexe no banco.

### 3. Subir a API e o frontend

Igual à seção 7, em dois terminais. **Reinicie a API depois de mudar o `.env`**, porque ela só lê o arquivo ao subir.

```bash
# Linux e macOS, terminal 1 (raiz)
.venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

```bash
# Linux e macOS, terminal 2
cd frontend
VITE_USE_MOCK=false npm run dev -- --strictPort
```

```powershell
# Windows, terminal 1 (raiz)
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

```powershell
# Windows, terminal 2
cd frontend
$env:VITE_USE_MOCK = "false"; npm run dev -- --strictPort
```

Para conferir se o cadastro está fechado: http://localhost:8000/api/auth/config deve responder `{"cadastroAberto":false}`.

### 4. Preparar cada conta (antes do dia)

Para **cada uma** das duas contas, em http://localhost:5173:

1. **Entrar** com o e-mail e a senha do `.env`.
2. Em **Configurações → Conta**, colar o **token do Canvas** do dono da conta e conectar (como gerar: seção 8, passo 2). Cada conta usa o próprio token.
3. No Início, **Sincronizar** as matérias que vão aparecer na demonstração e esperar terminar. Uma conta de cada vez: a segunda já aproveita os PDFs e o índice das matérias em comum.
4. Abrir as telas da demonstração (Matérias, Resumos, Exercícios, Desempenho) para conferir que há dados, e **Sair**.

Para trocar de conta no mesmo navegador, use **Sair**. Para mostrar as duas lado a lado, abra a segunda numa janela anônima.

### 5. No dia

1. Subir a API e o frontend (passo 3) e abrir http://localhost:5173.
2. Entrar com a conta da demonstração.
3. Se precisar de matérias atualizadas, sincronizar com alguma folga antes de começar, não durante a apresentação.

Depois da apresentação, para reabrir o cadastro, apague a linha `CADASTRO_ABERTO=false` (ou troque por `true`) e reinicie a API.

## 11. Problemas comuns

| Sintoma | Causa e solução |
|---|---|
| **503** ao criar conta ou entrar ("O login do Glaux ainda não foi configurado") | Falta `APP_SECRET_KEY` ou `FERNET_KEY` no `.env`, ou a `FERNET_KEY` não é uma chave Fernet válida. Gere (seção 5) e reinicie a API. |
| **403** "Origem não permitida" em qualquer botão (inclusive login) | O endereço no navegador não está no `FRONT_ORIGIN`. Use exatamente `http://localhost:5173`, sem trocar por `127.0.0.1` e sem a porta 5174, ou acrescente a origem usada ao `FRONT_ORIGIN` e reinicie a API. |
| Login funciona, mas logo depois tudo dá **401** | `COOKIE_SEGURO=true` com acesso por HTTP. Volte para `false`. |
| **Porta ocupada** (`address already in use` na 8000, ou `Port 5173 is in use`) | Veja quem está usando com `lsof -i :8000` (ou `:5173`) e encerre com `kill <PID>`, se for um Glaux antigo. |
| **403** "O cadastro de novas contas está fechado" | `CADASTRO_ABERTO=false` no `.env`. É o esperado na apresentação; para abrir, troque por `true` e reinicie a API. |
| Uma conta da apresentação não entra | Rode o `scripts/criar_contas_demo.py` de novo (ele avisa se falta variável ou se a senha tem menos de 8 caracteres) e entre com a senha que está no `.env`. |
| "Conecte o Canvas para sincronizar" | A pessoa ainda não colou o token em Configurações → Conta. |
| "Token inválido ou expirado" | O token foi revogado ou copiado pela metade, ou o `CANVAS_API_URL` aponta para outra instituição. |
| Resumo ou exercício falha com limite da Groq | O plano gratuito da Groq limita pedidos e tokens por minuto e por dia, somados para todas as pessoas que usam a mesma chave. Espere um minuto e tente de novo. |
| Tudo fica "na fila" enquanto alguém sincroniza | A API roda no máximo 3 tarefas longas ao mesmo tempo, para todo mundo. Peça que as pessoas sincronizem uma de cada vez. |

## Windows (PowerShell)

Os mesmos passos, com os comandos do Windows:

```powershell
# Pré-requisitos
winget install Python.Python.3.12
winget install OpenJS.NodeJS.LTS

# Código
git fetch; git checkout feature/integracao; git pull

# Python
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Frontend
cd frontend; npm install; cd ..

# .env
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# Terminal 1: API
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000

# Terminal 2: frontend
cd frontend
$env:VITE_USE_MOCK = "false"; npm run dev -- --strictPort   # acrescente --host para a rede local
```

- Porta ocupada: `Get-NetTCPConnection -LocalPort 8000 | Select-Object OwningProcess` e depois `Stop-Process -Id <PID>`.
- Acesso pela rede: o IP aparece em `ipconfig` ("Endereço IPv4"). A rede precisa estar como **Privada**. Libere a porta 5173 no firewall (PowerShell como administrador):

  ```powershell
  New-NetFirewallRule -DisplayName "Glaux 5173" -Direction Inbound -Protocol TCP -LocalPort 5173 -Profile Private -Action Allow
  ```
