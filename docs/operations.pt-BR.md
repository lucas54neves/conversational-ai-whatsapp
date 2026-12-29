# Operação

[EN](operations.md) - [PT](operations.pt-BR.md)

Instalação, execução, verificação e reset da stack completa do WhatsApp.

## Pré-requisitos

Pacotes do sistema no host:

- Docker (com o plugin `docker compose`)
- Node.js 18+ **ou** Bun
- `tmux`, `git`, `gh`, `jq`, `yq`, `curl`, `unzip`

Dicas de instalação:

| Ferramenta | Debian/Ubuntu                             | macOS (Homebrew)              |
|------------|-------------------------------------------|-------------------------------|
| docker     | `sudo apt install -y docker.io`           | `brew install --cask docker`  |
| node       | `sudo apt install -y nodejs npm`          | `brew install node`           |
| bun        | `curl -fsSL https://bun.sh/install \| bash` | `brew install bun`         |
| tmux       | `sudo apt install -y tmux`                | `brew install tmux`           |
| gh         | veja https://cli.github.com               | `brew install gh`             |
| jq         | `sudo apt install -y jq`                  | `brew install jq`             |
| yq         | `sudo snap install yq`                    | `brew install yq`             |
| unzip      | `sudo apt install -y unzip`               | `brew install unzip`          |

Você também precisa de uma chave de API da Anthropic **ou** uma sessão
ativa de `claude login`. Se você definir `ANTHROPIC_API_KEY` no `.env`,
o Genie a utiliza ao iniciar.

## O que o `setup.sh` faz

`scripts/setup.sh` executa cada passo em ordem, abortando na primeira
falha. Cada passo é idempotente, então re-executar em uma máquina
parcialmente configurada é seguro.

1. `install-deps.sh` — verifica os pacotes do host.
2. `install-claude-code.sh` — instala a CLI do Claude Code globalmente
   se ausente.
3. `install-genie.sh` — executa o instalador oficial do Genie se
   `genie` não estiver no `PATH`.
4. `install-omni.sh` — executa o instalador oficial do Omni se `omni`
   não estiver no `PATH`.
5. `compose-up.sh` — `docker compose up -d --build`, depois aguarda a
   porta TCP do servidor MCP.
6. `register-agent.sh` — adiciona o agente de nutrição ao diretório do
   Genie, lendo `model` e `promptMode` de `agents/nutrition/agent.yaml`.
7. `configure-omni.sh` — cria a instância do WhatsApp, o provider do
   Genie, o agente e a rota que os conecta.

O pareamento é intencionalmente separado (`pair-whatsapp.sh`) porque
exige interação humana.

## Operação manual

Cada script também pode ser executado individualmente. Todos importam
`scripts/lib/common.sh`, que define `set -euo pipefail` e carrega o `.env`.

- `scripts/install-deps.sh` — verifica dependências do host e imprime
  dicas de instalação para as faltantes.
- `scripts/install-claude-code.sh` — instala a CLI do Claude Code.
  No-op se `claude` está no `PATH`.
- `scripts/install-genie.sh` — instala o Genie via instalador upstream.
  No-op se `genie` está no `PATH`.
- `scripts/install-omni.sh` — instala o Omni via instalador upstream.
  No-op se `omni` está no `PATH`.
- `scripts/compose-up.sh` — sobe Postgres, o seeder e o servidor MCP,
  depois aguarda até 60s pela porta TCP do MCP.
- `scripts/register-agent.sh` — registra o agente de nutrição no
  diretório do Genie. Detecta entrada existente pelo nome e pula.
- `scripts/configure-omni.sh` — cria os quatro recursos do Omni
  (instância, provider, agente, rota) de forma idempotente.
- `scripts/pair-whatsapp.sh` — interativo. Detecta pareamento existente
  via `omni instances whoami` e confirma antes de fazer logout e
  re-parear.
- `scripts/doctor.sh` — health check agregado; imprime
  "All systems go ✓" quando tudo passa.
- `scripts/teardown.sh` — reverte o estado do projeto após confirmação
  explícita.

## Health check

`scripts/doctor.sh` executa o seguinte em sequência:

- `genie doctor`, além de `genie serve` e sua ponte com o Omni no ar
- `omni status`
- `docker compose ps`
- Probe TCP em `localhost:8000`
- `GET /healthz` no servidor MCP, que falha se ele não conseguir
  consultar um banco populado
- Existência do provider do Omni que aponta para o Genie

Cada linha é rotulada como `ok:` ou `FAIL:`. O script sai com código 0
apenas quando todos os checks passam.

## Atualização

`docker compose up -d --build` aplica as migrações pendentes antes de o
servidor MCP iniciar. As versões aplicadas ficam em `schema_migrations`, e
bancos criados por versões anteriores são atualizados no lugar. A migração
`003` reescreve os telefones como `+<dígitos>` e une perfis que diferem só na
formatação, então faça backup antes se os dados importam:

```bash
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.sql
```

O Genie lê o prompt do agente em `agents/nutrition/`, então atualize prompt e
servidor juntos.

## Reset

`scripts/teardown.sh` confirma antes de fazer qualquer coisa, e então:

- Deleta a rota, agente, provider e instância do Omni para `nutrition`.
- Remove a entrada `nutrition` do diretório do Genie.
- Executa `docker compose down -v`, descartando o volume `pg_data`.

Ele **não** desinstala Claude Code, Genie ou Omni globalmente. Após o
teardown, `./scripts/setup.sh` reproduz o estado original.

## Solução de problemas

- **QR expirou antes de escanear.** Re-execute
  `./scripts/pair-whatsapp.sh`. O script confirma antes de fazer logout
  de um pareamento ativo.
- **`MCP server did not accept TCP on localhost:8000`.** Inspecione
  `docker compose logs mcp-server`. A causa mais comum é conflito de
  porta na 8000.
- **`omni providers test` falha.** Cheque `omni status` e
  `genie doctor`. O Postgres embutido do Genie escuta em
  `127.0.0.1:19642`; se outro processo segurar essa porta, defina
  `GENIE_PG_PORT` antes de rodar `setup.sh` e reinicie o Genie.
- **`db-seed` reporta "already populated".** Não é uma falha. O seeder
  encurta o caminho quando `taco_foods` já tem linhas.
- **`genie dir add` reclama de entrada existente.** Já tratado pelo
  check de idempotência de `register-agent.sh`; se você executou o
  comando à mão, rode `genie dir rm nutrition` primeiro.
- **Número de WhatsApp banido.** Fora do escopo deste setup. O Baileys
  usa um protocolo não oficial; o único remédio é rotacionar números.
