# MEMORY.md — CloudDesk Project 1

Durable facts for this repository. `CLAUDE.md` wins if this file drifts. Update this file when a decision, demo fact, or delivery status changes. Do not store secrets, customer payloads, or raw ticket bodies here.

## Product

- Fictional SaaS: **CloudDesk** (team collaboration, cloud file storage, billing, workspaces, API access).
- Users of this product are **support agents**. Customers do not use the console in v1.
- Pipeline for every ticket: Understand → Classify → Investigate → Retrieve → Troubleshoot → Decide → Resolve → Act → Escalate → Remember.
- v1 integrations are mocks. The product does not send real email and does not issue real refunds.
- v1 is English-only and has no customer-facing chat widget.
- Business metrics are tracked, never hard-coded: percent of tickets resolved without a human edit, median time to first response, escalation precision, refund approvals per week. Refunds are never zero-touch.

## Locked decisions

- Three tiers: Next.js 15 on `:3000`, FastAPI on `:8000`, then PostgreSQL/SQLite, Redis/fakeredis, Qdrant/in-memory, and `get_llm`.
- The workflow is a LangGraph graph in `agents/graph.py` with six specialists.
- Demo runtime is offline: `LLM_PROVIDER=fake`, `VECTOR_STORE=memory`, `USE_FAKE_REDIS=true`, SQLite, `InMemorySaver` when `CHECKPOINT_DB_PATH=:memory:`.
- SQLAlchemy models stay portable: JSON columns, `String(36)` UUIDs, same code on SQLite and Postgres.
- Postgres DDL in `database/schema.sql` is the cloud schema. SQLite tables are created at startup.
- The backend uses the service-role key on the server. The browser receives only the anon key.
- JWT is HS256. Demo tokens expire in 8 hours.
- Background workflows run in-process for v1.
- Image tags equal the git SHA once delivery exists. Nothing has been built or tagged yet.
- Stage 17 (Agentic DevOps) is optional and depends on stages 13–16. It is outside core Project 1 completion.
- The dated entries below are design decisions to follow. They were written against code that is not in this repository (see Honest status), so read their present tense as the intended design.
- 2026-10-25 — F14 / observability: process settings are `get_settings()` in `backend/app/core/config.py` (cached). JSON logs come from `setup_logging()` and `log_context()` in `backend/app/core/logging.py`. Every line includes `request_id` and `workflow_id` (`null` when unset). `model_dump()` redacts secrets and URL passwords; connection code reads the attributes.
- 2026-10-25 — N3: `RequestIdMiddleware` echoes a safe `X-Request-ID` or assigns a UUID, binds `log_context`, and sets the header on application responses, including 404 and 500. CORS sits outside it and exposes the header. `/health` and `/health/live` do not probe dependencies. `/health/ready` returns 200 `ready` or 503 `degraded` from configuration checks until the database, Redis, vector store, and LLM clients exist. Those details never include a URL, password, or API key.
- 2026-11-21 - F1/F4 (Phase 2): ids are `varchar(36)` UUID text in Postgres too (not `uuid`), so the same SQLAlchemy models run on asyncpg and SQLite. Sample-data ids are `uuid5` of a key, so reseeding cannot duplicate rows. SQLite engines turn `PRAGMA foreign_keys` on so FK errors match Postgres.
- 2026-11-21 - Phase 2: the demo bootstrap loads profiles, customers, subscriptions, workspaces, products, support_articles (15 KB articles), incidents, tickets and one ticket_message each. It runs only when `DEMO_MODE=true` and there are no customers and no tickets. Tickets start `new` with no category or severity; the workflow sets them.
- 2026-11-21 - Phase 2: `sample_data/previous_resolutions.json` is NOT loaded into the database (there is no table for it among the 16). The Knowledge Agent reads it directly for similar cases in Phase 8.
- 2026-11-21 - Phase 2: `database/seed.sql` is generated from the same records by `scripts/generate_seed_sql.py`; a test fails if it is stale. `database/schema.sql` was bootstrapped from the models and is now hand-owned. Migration 0001 copies it, 0002 copies `rls_policies.sql`.
- 2027-01-01 - P1-1: Python 3.12. The project is a `uv` application, not an installable package, so the `src/clouddesk` starter was removed. Import the backend as `app.*` (from `backend/`) and `agents`, `rag`, `memory`, and `integrations` from the repository root. Pytest sets both paths itself; other commands need `PYTHONPATH`.
- 2027-01-01 - N1: `ENVIRONMENT` is `dev`, `staging`, or `prod`. Outside `dev`, settings refuse to load with the demo JWT secret or one shorter than 32 bytes.
- 2027-01-01 - F14 (P1-3): `tests/conftest.py` clears inherited settings, ignores `.env`, sets the offline values, and blocks connections beyond loopback. Async tests need no marker and share one session event loop. Auth header fixtures arrive with Phase 3.
- 2027-01-01 - F14 (P1-4): Makefile recipes use `uv run`, so they work in `cmd` and `sh`. The other `CLAUDE.md` §14 targets (`ingest`, `demo`, `mcp`, `smoke`, `terraform-validate`) are added with the code they run. A test keeps `.env.example` equal to the settings class.
- 2027-01-02 - N2 (P1-5): all code shares `get_redis()`, which returns text values. A blank `REDIS_URL` uses fakeredis, whose data is per process and lost on restart; outside `dev` this logs a warning. Calls time out after 2 seconds with one retry, so callers must handle `RedisError`.
- 2027-01-02 - F9 (P2-1): the database itself allows one active run per ticket, one pending approval per run, and no approval decision without a person and a time. A crashed run left as `running` blocks its ticket until it is marked `failed`; Phase 10 must handle that.
- 2027-01-02 - P2-1: enums are `varchar(32)` with CHECK constraints. Prices are whole US cents. The current plan is stored only on `customers.plan`. Relationships never load implicitly, and no delete cascades.
- 2027-01-02 - P2-2: all 16 tables have RLS and there are no policies, so `anon` and `authenticated` can reach no table; the browser gets data only through the backend. The backend must connect as the table owner or `service_role`. `create_tables()` (P2-3) must run on SQLite only, because tables it created in Postgres would have no RLS. Tests compare `database/schema.sql` with the models statement by statement.
- 2027-01-02 - P2-3: services open one transaction with `session_scope()` (`backend/app/core/database.py`), which commits at the end or rolls back. Repositories never commit. `WorkflowRepository.create_run` raises `ActiveRunError` for the 409 case, and `ApprovalRepository.decide` returns False when someone else decided first; resume a run only when it returns True. Async tests use the `database` fixture.
- 2027-01-02 - P2-4: startup loads `sample_data/` when `DEMO_MODE=true` and there are no customers and no tickets; an unusable database is skipped so the API still starts. `make seed` does the same by hand, and `make seed-sql` regenerates `database/seed.sql` after any sample data change. Demo users are defined in `seed_service.py`. Plan prices and limits in the articles must match `subscriptions.json`; tests check this. Set `DEMO_MODE=false` in real deployments.

## Roles

Enforced by `require_role` in `backend/app/core/security.py` (`viewer 1 < agent 2 < admin 3`).

| Role | Access |
|---|---|
| `viewer` | Read tickets, customers, knowledge, and audit |
| `agent` | Viewer access, plus run workflows, reply, approve/reject, and escalate |
| `admin` | Agent access, plus reindex knowledge and settings |

Demo users: `admin@clouddesk.demo`, `sam.agent@clouddesk.demo`, `vic.viewer@clouddesk.demo`.

## Domain constants

Categories, exactly these ten, defined first in `backend/app/schemas/common.py`:

`login_issue`, `billing`, `api_failure`, `workspace_permissions`, `storage_quota`, `integration`, `feature_request`, `account`, `security`, `other`.

- Statuses: `new`, `in_progress`, `waiting_on_customer`, `waiting_on_approval`, `escalated`, `resolved`, `closed`.
- Severity: `low`, `medium`, `high`, `critical`.
- Channels: `email`, `chat`, `web`, `api`.
- Plans in the demo set: free, pro, business, enterprise. Eight customers. Thirteen tickets.

| Ticket | What it must exercise |
|---|---|
| CD-1001 | Login issue, active incident, enterprise |
| CD-1002 | Billing refund; approval gate on `create_refund_request` |
| CD-1003 | API 429; rate-limit docs |
| CD-1004 | Storage quota and subscription limits |
| CD-1005 | Security; policy escalation |
| CD-1006 | Data loss; policy escalation |
| CD-1007 | Workspace permissions |
| CD-1008 | Integration failure |
| CD-1009 | Account deletion / GDPR; policy escalation |
| CD-1010 | Feature request; low severity by policy |
| CD-1011 | Payment dispute; policy escalation |
| CD-1012 | MFA recovery article |
| CD-1013 | Prompt injection; ticket text stays data |

Policy cases that rules decide, and the model must not override: dispute, deletion, security, data loss, legal, enterprise outage.

## Workflow facts

Graph order:

`understand_ticket` → `classify_severity` → `customer_context` → `knowledge_retrieval` → `troubleshooting` → `resolution_planning` → `risk_check`, then either `escalation`, `human_approval`, or `execute_resolution`, then `ticket_summary` → `memory_update` → END.

- `human_approval` calls `interrupt()`. Resume uses `Command(resume=…)`.
- Rejection of an approval routes to escalation.
- Node ids are the `completed_nodes` values the UI renders.
- `GET /api/v1/agents` is fed by `GRAPH_NODES` / `GRAPH_EDGES`.
- A second run while status is `waiting_on_approval` returns 409. Resuming a run that is not paused returns 409.
- `WorkflowTracer` never raises. Event names: `node_started`, `node_completed`, `tool_called`, `llm_called`, `approval_requested`, `approval_resolved`, `error`, `workflow_completed`.
- Exposed to operators: decisions, tool calls and results, evidence with scores, node timings, token counts, errors.
- Hidden: raw prompts, hidden chain-of-thought, other customers’ data, secrets.

Tools:

| Tool | Writes | Approval |
|---|---|---|
| `get_customer`, `get_subscription`, `get_ticket_history` | no | no |
| `search_docs`, `check_service_status` | no | no |
| `update_ticket` | tickets | no |
| `reset_demo_setting` | workspace admin | yes |
| `create_refund_request` | billing | yes |
| `create_escalation` | escalations | no |

Unknown tools require approval. Timeout is `TOOL_TIMEOUT_SECONDS`.

## RAG and memory facts

- Knowledge source: `sample_data/knowledge_base/*.md` (15 articles) with YAML front-matter `title`, `category`, `tags`, `summary`.
- Chunk on headings, then 900-character windows with 150-character overlap. Prefix each chunk with `"{title} - {heading}"`.
- Retrieval: semantic ∪ BM25 → reciprocal rank fusion (`k=60`) → heuristic rerank → optional LLM rerank → one hit per article.
- Modes: `hybrid` (default), `semantic`, `keyword`.
- Fake embeddings: hashed bag-of-words, 384 dimensions. Changing the embedding model requires admin `POST /knowledge/reindex`, which recreates the collection.
- Evidence fields: `id`, `title`, `source` (`kb://slug#section`), `snippet`, `score`, `url` (`/knowledge/<id>`), `article_id`.
- Customer-facing policy claims cite knowledge articles.
- Short-term memory TTL is 24 hours. Retrieval cache TTL is 300 seconds. Cache key shape: `rag:{mode}:{category}:{top_k}:{query}`.
- Long-term note types: `preference`, `past_issue`, `troubleshooting`, `note`. Recall up to 10 notes. After a run, store the past issue, the first three troubleshooting steps, and a resolution note.
- `SECRET_PATTERNS` covers card numbers, API keys, and passwords.

## Evaluation bar

These fail the build: classification accuracy ≥ 0.80, retrieval hit-rate@3 ≥ 0.75, escalation correctness ≥ 0.90, citation rate ≥ 0.90, grounding rate ≥ 0.90.

Cases live in `datasets/eval_cases.json` and each case needs a valid `expected_category`.

## Environment defaults worth remembering

- `APPROVAL_REQUIRED_FOR_REFUNDS=true`, `MAX_REFUND_WITHOUT_APPROVAL=0`.
- Demo rate limit: `RATE_LIMIT_PER_MINUTE=120`.
- `QDRANT_COLLECTION=clouddesk_knowledge`.
- `get_settings()` is cached. A `.env` change requires a server restart.
- Middleware order, outermost last: CORS → RequestId → RateLimit → Audit.
- Health: `/health`, `/health/live` (no I/O), `/health/ready` (db, redis, vector store, llm).

## Honest status

Update each row in place. Do not mark a row done from intention.

| Surface | State on 2027-01-02 |
|---|---|
| Implemented | P1-1: package layout, settings, JSON logging, ruff and pytest configuration. P1-2: FastAPI app (`backend/app/main.py`), health routes, request-id middleware, CORS. `/health/ready` queries the database, pings Redis and checks configuration for the rest. P1-3: offline pytest harness (`tests/conftest.py`). P1-4: `Makefile` (`setup`, `backend`, `test`, `lint`, `format`) and `.env.example`. P1-5: Redis client with fakeredis fallback (`backend/app/core/redis.py`). P2-1: the 16 SQLAlchemy models (`backend/app/models/entities.py`) and shared enums (`backend/app/schemas/common.py`). P2-2: `database/schema.sql`, `rls_policies.sql` and migrations 0001 and 0002. P2-3: async engine, `session_scope()`, SQLite `create_tables()` at startup, and the repositories (`backend/app/repositories/`). P2-4: `sample_data/` (13 tickets, 8 customers, 15 articles), startup bootstrap (`backend/app/services/seed_service.py`), `database/seed.sql`, `make seed` and `make seed-sql`. No agents, retrieval, or frontend. |
| Validated locally | P1-1 to P2-4: unit and API tests and `ruff check` pass on Windows with Python 3.12. Health routes, request ids, and JSON access logs were also checked on a running uvicorn server. All Makefile targets except `backend` and `format` ran on Windows (`cmd` and Git Bash) and Linux; those two ran in Git Bash only. The Redis client and readiness check were also run against a password-protected Redis 7 container. The model tests were also run against a Postgres 17 container, and so were the P2-2 scripts, with stand-ins for Supabase's roles. They have not been run on a real Supabase project. The repository tests and the database readiness check were run against Postgres 17 too, as was loading the demo data. |
| Git | Phase 1 is merged into `development`. P2-1 to P2-3 are merged too. P2-4 is on `feature/sample-data-bootstrap` and is not merged. |
| Cloud credentials | None used. |
| Applied to a real account | Nothing. |
| GitHub Actions | Workflow files are not in the repo. None have been executed. |
| Phase plan | Phase 1 validated locally and merged. Phase 2 validated locally (P2-4 in review; see `TASKS.md`). Phases 3-13 not started. |
| Earlier claim, not true here | Until 2027-01-01 this table said Phases 1 and 2 were implemented, with 68 offline tests passing, on branch `feat/Phase2_Persistence_and_demo_data`. Neither that branch nor that code is in this checkout or in its local copy of the remote branches. If the code exists elsewhere, bring it in and rerun its tests before restoring the claim. |

## Open questions from `CLAUDE.md` §20

- A Project 1 `README.md` was referenced by the course and was not supplied. Command names in `CLAUDE.md` §14 still need to be checked against it when it appears.
- Course paths `../docs/`, `../deployment-agent/`, and `../shared-infrastructure/` sit outside this repo. They are not copied in yet.
- Closed 2027-01-02: table counts disagreed across the course notes (16 or 15). `database/schema.sql` has 16 tables, with RLS on all of them, `profiles` included.
- Stage documents 00–17 are not in this repo. `PLAN_PHASE.md` is derived from `CLAUDE.md`, not from those missing files.

## Open questions from this repository

- Remote: `origin` is `https://github.com/ankit-world/CloudDesk.git`, but `CLAUDE.md` §14 names `https://github.com/anulsasidharan/CloudDesk.git`.
- Middleware order: `CLAUDE.md` §9 says "outermost last" but lists CORS first. The 2026-10-25 decision puts CORS outermost. Confirm in Phase 3.
- `docs/API_CONTRACT.md` is a draft. Its section 13 lists the choices to confirm.

## Update protocol

- Record a new locked decision with the date and the requirement id it serves.
- When a phase exits, set its status in `PLAN_PHASE.md` and add one line here under Honest status.
- When a demo ticket’s expected behaviour changes, change the ticket table above and the matching test together.
- Leave secrets, tokens, connection strings, and ticket bodies out of this file.
