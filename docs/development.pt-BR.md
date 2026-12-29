# Desenvolvimento

[EN](development.md) - [PT](development.pt-BR.md)

Testes, evals e git hooks.

## Testes

A suíte de testes Python vive na raiz do repo em `tests/`, dividida em
`tests/unit/` (funções puras, sem I/O) e `tests/integration/`
(com Postgres via [testcontainers](https://testcontainers.com/)).
A camada de integração sobe `postgres:16-alpine` automaticamente e o
derruba ao final da sessão — não há `TEST_DATABASE_URL` para exportar
nem nada para iniciar à mão.

O venv é criado diretamente a partir do `pyproject.toml` — o extra
`test` em `[project.optional-dependencies]` declara pytest,
testcontainers, psycopg2, anthropic e pyyaml, e o pacote
`nutrition-tools` do MCP é puxado via dependência por path local
declarada na raiz do projeto.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[test]"

pytest tests/unit/         # loop rápido, sem Docker
pytest tests/integration/  # sobe um Postgres efêmero em contêiner
pytest                     # suíte completa
pytest -m "not integration"  # atalho para apenas os unit
```

Se você não quiser ativar o venv, chame os binários diretamente:
`./.venv/bin/pytest`.

A camada de integração precisa de um socket Docker funcional. Se você
consegue rodar `docker compose`, já está pronto.

Se o `pytest` falhar na coleta com `ModuleNotFoundError: No module
named 'nutrition_tools.errors'` (ou outro submódulo similar faltando),
limpe um cache de build obsoleto de uma instalação anterior:

```bash
rm -rf mcp-server/build
pip install -e ./mcp-server  # reinstala o servidor MCP em modo editable
```

`.github/workflows/test.yml` roda a suíte em Python 3.11 e 3.13 com piso de
90% de cobertura, executa o lint e sobe os contêineres reais para rodar o
`nutrition-demo` contra eles, a cada push e pull request.

### Relevância da busca

`tests/integration/data/search_cases.yaml` lista consultas típicas de usuários e o
alimento da TACO que cada uma deve retornar. `test_search.py` as executa
contra a tabela completa e falha se um alimento relevante ficar fora do top 5
ou se a precisão no top 1 cair abaixo de 95%. Quando uma consulta de usuário
retornar o alimento errado, adicione-a ali primeiro e depois corrija o
`search.py`.

### Testes de raciocínio do agente

Um terceiro nível em `tests/agent/` exercita as decisões de chamadas de
ferramenta do agente de nutrição. É dividido em duas camadas:

- **Camada mock** (`tests/agent/mock/`) — dirige o loop do agente com
  `FakeAnthropicClient`, faz asserções sobre sequências exatas de
  chamadas de ferramenta e o estado resultante de `users` /
  `meal_logs`. Sem chave de API, sem custo de LLM real. Roda no
  `pytest` padrão, no hook pytest do pre-commit e em
  `.github/workflows/test.yml`.
- **Camada eval** (`tests/agent/eval/`) — dirige o mesmo harness
  contra a API real da Anthropic usando o system prompt e o modelo de
  produção. Os casos vivem em `tests/agent/eval/cases.yaml` (uma
  entrada YAML por cenário). O runner registra pass/fail por caso e
  faz a suíte falhar quando a taxa agregada de aprovação cai abaixo
  de `PASS_RATE_THRESHOLD = 0.85` (declarado no topo de
  `tests/agent/eval/test_runner.py`).

```bash
pytest tests/agent/mock/                          # camada mock (padrão)
ANTHROPIC_API_KEY=... pytest -m agent_eval -v     # camada eval (API real)
```

Sem `ANTHROPIC_API_KEY` a camada eval pula de forma limpa, então o
`pytest` padrão sempre funciona offline.

A camada eval também roda toda noite via `.github/workflows/eval.yml`
(`workflow_dispatch` + `cron: "0 6 * * *"`). Os resultados aparecem
na aba Actions; falhas notificam pelo caminho de e-mail padrão do
GitHub. O workflow precisa do secret de repositório `ANTHROPIC_API_KEY`
configurado para produzir uma execução verde.

Adicionando novos casos:

- **Mock**: adicione uma função no arquivo `tests/agent/mock/test_*.py`
  relevante seguindo o padrão existente (script `FakeAnthropicClient`,
  asserções sobre `result.tool_calls` e o estado do banco).
- **Eval**: adicione uma entrada YAML em `tests/agent/eval/cases.yaml`.
  Não é necessário alterar código. Ajuste `PASS_RATE_THRESHOLD` apenas
  como um PR explícito.

## Git hooks

O repositório usa [`pre-commit`](https://pre-commit.com/) para rodar
lint, formatação e a suíte de testes antes de cada commit, e para
validar que as mensagens de commit seguem
[Conventional Commits](https://www.conventionalcommits.org/). A
configuração vive em `.pre-commit-config.yaml`.

### Bootstrap (uma vez por clone)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[test,dev]"
pre-commit install
pre-commit install --hook-type commit-msg
```

### O que roda

Em `git commit` os hooks a seguir rodam em ordem, e qualquer falha
aborta o commit:

- Checks de higiene: trailing whitespace, newline no final do arquivo,
  sintaxe YAML / TOML / JSON, marcadores de merge, arquivos grandes.
- `ruff check --fix` e `ruff format` em arquivos Python staged.
- A suíte completa do `pytest`, incluindo o testcontainer do Postgres
  usado nos testes de integração (veja [Testes](#testes)).

Na mensagem do commit, o hook `conventional-pre-commit` valida o
formato e rejeita mensagens que não começam com um dos oito tipos
declarados em [`AGENTS.md`](../AGENTS.md#git-commits): `feat`, `fix`,
`docs`, `chore`, `refactor`, `test`, `ci`, `build`.

### Ative o venv antes de commitar

O hook do pytest chama `pytest` do `PATH` (`language: system` na
configuração), então **seu `.venv` precisa estar ativado** quando você
rodar `git commit`. Se o git não encontrar `pytest`, o hook falha com
`Executable pytest not found`. Rode `source .venv/bin/activate` antes
de commitar.

### Escapes

- `git commit --no-verify` — pula todos os hooks, incluindo o
  validador de mensagem de commit. Use com moderação para commits WIP
  que você pretende limpar depois.
- `SKIP=pytest git commit -m "..."` — roda lint, formatação e
  validação de mensagem de commit, mas pula apenas o hook lento de
  testes. Útil quando iterando em docs ou config e você sabe que os
  testes não foram afetados.

A CI roda a suíte completa do pytest em todo push
(`.github/workflows/test.yml`), então qualquer coisa pulada localmente
ainda é capturada antes do merge.
