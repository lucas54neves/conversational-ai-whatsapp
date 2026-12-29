# Agente Conversacional de Nutrição no WhatsApp

[EN](README.md) - [PT](README.pt-BR.md)

[![tests](https://github.com/lucas54neves/conversational-ai-whatsapp/actions/workflows/test.yml/badge.svg)](https://github.com/lucas54neves/conversational-ai-whatsapp/actions/workflows/test.yml)

Conte o que você comeu como contaria a um amigo. Ele encontra os alimentos,
faz as contas e acompanha o seu dia, sem sair do WhatsApp.

![Conversa à esquerda e, à direita, as chamadas de ferramenta por trás dela](docs/assets/demo.png)

*Conversa ilustrativa. Os números são os que as ferramentas retornam para
esses alimentos.*

- **Sem app e sem formulário.** As refeições são registradas em português
  comum, com erros de digitação e tudo.
- **Os números vêm de um banco de dados, não do modelo.** Calorias e macros são
  calculados a partir da TACO, a tabela brasileira de composição de alimentos
  (593 alimentos incluídos).
- **Errar é fácil de corrigir.** Diga "na verdade foram 200g" ou "apaga
  o último" e o registro é atualizado.
- **Os dados são do usuário.** Ficam no seu Postgres, e uma mensagem apaga tudo.

## Teste em um minuto

Você só precisa do Docker. Sem número de WhatsApp nem chave de API:

```bash
git clone https://github.com/lucas54neves/conversational-ai-whatsapp.git
cd conversational-ai-whatsapp
cp .env.example .env
docker compose up -d --build --wait mcp-server
docker compose exec mcp-server nutrition-demo
```

A demo se conecta ao servidor como um cliente MCP real e executa as chamadas de
ferramenta de uma conversa típica: onboarding, busca, registro, correção,
resumo, uma entrada rejeitada e a exclusão dos dados.

## Como funciona

```mermaid
flowchart LR
    user([Usuário no WhatsApp]) <--> omni
    subgraph host [Host]
        omni[Omni<br/>ponte de canal] <--> genie[Genie + Claude Code<br/>agente]
    end
    subgraph docker [Docker Compose]
        mcp[Servidor MCP<br/>Python] <--> db[(Postgres<br/>TACO + refeições)]
        seed[Migrações + seed] --> db
    end
    genie <-->|MCP via SSE| mcp
```

O modelo decide *o que fazer*; o servidor decide *o que é verdade*. O agente
interpreta a mensagem e escolhe a ferramenta, enquanto validação, aritmética,
ranking e acesso a dados ficam em Python e SQL testados.

| Ferramenta | O que faz |
|------------|-----------|
| `search_food` | Encontra alimentos da TACO e informa a qualidade da correspondência |
| `save_user_profile`, `get_user_profile` | Perfil e metas diárias (Mifflin-St Jeor) |
| `save_meals` | Registra vários alimentos em uma transação, da TACO ou do rótulo |
| `list_meals`, `update_meal`, `delete_meal` | Corrige o que foi registrado |
| `get_daily_summary`, `get_weekly_history` | Progresso em relação às metas |
| `delete_user_data` | Apaga o perfil e todas as refeições |

## Destaques de engenharia

**Busca feita para o jeito que as pessoas digitam.** A TACO diz "Arroz, tipo 1,
cozido"; as pessoas dizem "arroz branco". A busca ignora acentos, mapeia nomes
do dia a dia, corrige erros de digitação e coloca o que as pessoas comem acima
de variantes cruas ou processadas. No
[conjunto de relevância com 70 consultas](tests/integration/data/search_cases.yaml),
executado contra a tabela completa:

| | Full-text search simples em português | Busca atual |
|---|---|---|
| Alimento certo em primeiro | 40% | 100% |
| Alimento certo no top 5 | 59% | 100% |

Este é um conjunto de regressão usado para ajustar o ranking, não um benchmark
imparcial: espere precisão menor em consultas inéditas. O CI falha se houver
regressão.

**A entrada do modelo nunca é confiável.** Quantidades, datas, telefones e
macros digitados são validados no servidor e de novo por constraints do banco.
Os erros têm códigos estáveis, como `validation_error` ou `profile_not_found`,
para o agente saber se deve perguntar, tentar de novo ou se desculpar.

**Detalhes que importam no uso real.** Um jantar às 22h conta para hoje, não
para amanhã em UTC. Um déficit nunca leva a meta abaixo de 1.200 kcal
(mulheres) ou 1.500 kcal (homens). O mesmo número com ou sem a formatação `+55`
é o mesmo usuário.

**Testado em quatro níveis:** funções puras, ferramentas contra um Postgres
real, o servidor MCP via SSE real e o loop do agente com um modelo roteirizado.
Uma suíte de evals opcional roda
[20 conversas](tests/agent/eval/cases.yaml) contra a API real do Claude. O CI
também constrói os contêineres e roda a demo contra eles.

## Setup completo com WhatsApp

Você precisa dos [pré-requisitos do host](docs/operations.pt-BR.md#pré-requisitos)
e de uma chave de API da Anthropic ou uma sessão ativa de `claude login`.

```bash
cp .env.example .env && "${EDITOR:-nano}" .env  # defina ao menos POSTGRES_PASSWORD
./scripts/setup.sh                              # instala ferramentas, sobe a stack, registra o agente
./scripts/pair-whatsapp.sh                      # escaneie o QR code com o app do WhatsApp
```

Depois, envie uma mensagem para o número pareado. `./scripts/doctor.sh`
verifica todos os componentes.

## Documentação

- [Operação](docs/operations.pt-BR.md): pré-requisitos, scripts, health checks, atualização, solução de problemas
- [Desenvolvimento](docs/development.pt-BR.md): testes, evals e git hooks
- [Especificações de design](docs/specs/) (em inglês): o raciocínio por trás de cada decisão importante

## Limitações

- O acesso ao WhatsApp usa o Baileys, um protocolo não oficial. Números podem
  ser banidos; use um dedicado. Um produto comercial deveria usar a API oficial
  do WhatsApp Business.
- O agente passa o telefone do usuário para as ferramentas. O prompt proíbe
  usar o número de outra pessoa, mas o servidor não consegue verificar o
  remetente.
- O extrato da TACO incluído tem lacunas (não há leite de vaca líquido nem
  macarrão cozido, por exemplo). Nesses casos, o agente pede os valores do rótulo.
- As metas supõem uma rotina sedentária e são estimativas, não orientação médica.

## Layout do projeto

```
.
├── agents/nutrition/     # prompt e modelo do agente
├── mcp-server/           # servidor MCP em Python: busca, refeições, perfis, resumos
├── db/                   # migrações SQL, dados da TACO e seeder
├── scripts/              # setup, pareamento, health check, teardown
├── tests/                # unit, integration e agent (mock + eval)
├── docs/                 # operação, desenvolvimento, especificações de design
└── docker-compose.yml
```

## Adaptando para outro domínio

A orquestração é agnóstica de domínio. Para construir outro agente:

1. Substitua `agents/nutrition/` pelo seu agente e atualize `agent.yaml`
   (`model`, `promptMode`).
2. Substitua `mcp-server/` pelas suas ferramentas, mantendo o endpoint SSE em
   `http://localhost:8000/sse` (ou atualize `.mcp.json`).
3. Substitua `db/migrations/` e `db/seed/` pelo seu schema e dados.
4. Para renomear o agente, troque `nutrition` em `register-agent.sh`,
   `configure-omni.sh`, `pair-whatsapp.sh` e `teardown.sh`.
