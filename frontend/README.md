# Glaux · frontend

Protótipo da interface do Glaux, o assistente de estudos: Início, Calendário, Matérias, Desempenho e Configurações.
React 18 + Vite 5 + TypeScript + Tailwind 3, com `motion` para animações, `recharts` para gráficos, `date-fns` para datas e `lucide-react` para ícones.

## Como rodar

1. **Node 20 ou mais novo.** No Windows:

   ```powershell
   winget install OpenJS.NodeJS.LTS --scope user
   ```

   Feche e abra o terminal depois de instalar e confira com `node -v`.

2. Instale as dependências (dentro de `frontend/`):

   ```bash
   npm install
   ```

3. Suba o servidor de desenvolvimento:

   ```bash
   npm run dev
   ```

   Abra o endereço que aparecer (por padrão http://localhost:5173).

Outros comandos:

- `npm run build`: checa os tipos (`tsc -b`) e gera a versão final em `dist/`.
- `npm run preview`: serve o `dist/` para conferir o build.

> Mudou o `tailwind.config.js`? Reinicie o `npm run dev`: o Vite nem sempre recarrega a configuração do Tailwind sozinho.

## Estrutura de pastas

```
frontend/
├── index.html              # aplica modo/tema salvos antes do React (evita piscar o tema errado)
├── tailwind.config.js      # inclui a cor `accent`, que vem do tema atual
└── src/
    ├── App.tsx             # rotas e transição entre telas
    ├── pages/              # uma tela por arquivo (Início, Calendário, Matérias, Detalhe, Desempenho, Configurações)
    ├── components/
    │   ├── ui/             # base visual: GlassPanel, Segmented, SidePanel, Toggle, BalaoAgente, AmbientBackground…
    │   ├── inicio/         # cards do Início (avisos, hoje, perfil, matérias)
    │   ├── materias/       # grade de matérias e detalhe (detalhe/)
    │   ├── desempenho/     # dashboard de uma matéria
    │   ├── panorama/       # dashboard "Todas as matérias"
    │   └── configuracoes/  # cards de tema
    ├── hooks/              # useAsync, useTema (modo, tema, conforto), useContagem, ThemeContext…
    ├── lib/                # utilitários de domínio: datas, cores, presets de motion (motion.ts), temas (temas.ts)
    ├── utils/              # cálculos dos dashboards: desempenho.ts e panorama.ts
    ├── services/api.ts     # "API" do protótipo: lê o mock com um pequeno atraso
    ├── data/mock.ts        # todos os dados fictícios (datas sempre relativas a hoje)
    └── styles/             # glass.css (vidro) e temas.css (variáveis de cada tema)
```

### Convenções

- **Movimento:** só os presets de `src/lib/motion.ts`, via `useMotionPresets()`. Eles já respeitam o "reduzir movimento" do sistema e o toggle das Configurações.
- **Cores fixas:** Glaux (azul claro), Professor (amarelo), os status (verde/âmbar/vermelho) e a cor de cada matéria não mudam com o tema. Tudo o que é destaque de interface usa `accent-*` (veja `src/styles/temas.css`).
- **Vidro:** `.glass` / `.glass-subtle` só na sidebar, no header, nos controles, nos painéis e no card principal de cada tela. Listas e textos longos ficam em cards sólidos.

## O que ainda é mock ou placeholder

- **Todos os dados** vêm de `src/data/mock.ts` via `src/services/api.ts`: matérias, eventos do calendário, avisos, notas, acertos no Glaux, horas de estudo e o plano de avaliações. Não há backend conectado.
- **Sincronizar com o Canvas** é simulado (atraso e falha aleatória).
- **Ações dos agentes** ("Praticar", "Revisar", "Gerar resumo", "Planejar estudo") mostram um toast de "Em breve".
- **Telas "Resumos", "Exercícios" e "Ajuda"** mostram "Em construção".
- **Abrir um material** abre um modal com "Visualização do PDF em breve".
- **Preferências** (modo, tema, transparência, animações) e avisos lidos ficam só no `localStorage` do navegador.
