# CloudDesk Support — Task tracker

> Concise checklist for GitHub-visible progress.
> Full plan: `PLAN.md` · Phase exit criteria: `PLAN_PHASE.md` · Spec: `CLAUDE.md`

**Branch convention:** `feature/<repo-name>` (one feature branch per sub-task; open the PR against `development`)
**Status:** `Pending ❌` · `Completed ✅`

Set a row to `Completed ✅` only after its tests pass and its pull request has merged, and update the progress summary in the same change.

Do not stack a branch on another feature branch. Merge the predecessors named under the phase first, then branch from an up-to-date `development`. Sub-tasks listed as parallel can be open at the same time.

`PLAN_PHASE.md` is still the exit-criteria spec. This file is the execution order, arranged so that a sub-task waits only for what it uses. Phase numbers differ between the two files from Phase 8 on; see the map near the end.

---

## Phase 1 — Runtime skeleton

> Depends on: nothing. Unblocks: every later phase.
> Merge order: P1-1 first. P1-2, P1-4, and P1-5 in parallel after it. P1-3 after P1-2.
> P1-1 also settles the Python version, the folder layout, the ruff rules, and the `.gitignore` entries for secrets and databases.

| Task | Branch | Status |
|------|--------|--------|
| P1-1 · Project layout, settings, and JSON logging | `feature/backend-config-logging` | Completed ✅ |
| P1-2 · Health routes and request-id middleware | `feature/backend-health-request-id` | Completed ✅ |
| P1-3 · Offline pytest harness | `feature/test-harness-offline` | Completed ✅ |
| P1-4 · Makefile and `.env.example` | `feature/makefile-env-example` | Completed ✅ |
| P1-5 · Redis client with fakeredis fallback | `feature/redis-client` | Completed ✅ |

---

## Phase 2 — Persistence and demo data

> Depends on: P1-1 and P1-3. Unblocks: Phases 3 to 9.
> Merge order: P2-1 first. P2-2 and P2-3 in parallel after it. P2-4 after both.
> P2-3 includes the async engine, sessions, `create_tables()` (SQLite only; Postgres uses the scripts in `database/`, which add RLS), and the database readiness check.
> P2-4 includes the 15 knowledge articles and the generated `database/seed.sql`.

| Task | Branch | Status |
|------|--------|--------|
| P2-1 · SQLAlchemy entities and category enum | `feature/sqlalchemy-entities` | Completed ✅ |
| P2-2 · Postgres schema, RLS, and migrations | `feature/postgres-schema-rls` | Completed ✅ |
| P2-3 · Repository layer | `feature/repository-layer` | Completed ✅ |
| P2-4 · Sample data and demo bootstrap | `feature/sample-data-bootstrap` | Pending ❌ |

---

## Phase 3 — Identity and request guards

> Depends on: P1-2, P1-5 (rate limit), P2-3 (audit), and P2-4 (demo users). Unblocks: every protected route.
> Merge order: P3-1 and P3-3 in parallel. P3-2 after P3-1. P3-4 last (it owns middleware order).

| Task | Branch | Status |
|------|--------|--------|
| P3-1 · JWT and `require_role` | `feature/jwt-rbac` | Pending ❌ |
| P3-2 · Demo auth routes and tokens | `feature/auth-demo-tokens` | Pending ❌ |
| P3-3 · Redis rate limit | `feature/rate-limit-redis` | Pending ❌ |
| P3-4 · Audit middleware and middleware order | `feature/audit-middleware` | Pending ❌ |

---

## Phase 4 — Support API

> Depends on: P2-1 for P4-1; P2-3 and P3-1 for the routes. Unblocks: Phase 12. Does not block Phases 5, 6, or 7.
> Merge order: P4-1 first, so every route shares a confirmed contract. P4-2, P4-3, and P4-4 in parallel after it.
> P4-1 confirms the draft in `docs/API_CONTRACT.md` and adds the matching Pydantic schemas.

| Task | Branch | Status |
|------|--------|--------|
| P4-1 · API contract and shared schemas | `feature/api-contract-docs` | Pending ❌ |
| P4-2 · Ticket API | `feature/api-tickets` | Pending ❌ |
| P4-3 · Customer API | `feature/api-customers` | Pending ❌ |
| P4-4 · Dashboard, escalations, audit, and settings API | `feature/api-operations` | Pending ❌ |

---

## Phase 5 — Knowledge pipeline

> Depends on: P2-4, P1-5 (retrieval cache, P5-3), and P3-1 (admin reindex, P5-4). Parallel with: Phases 4, 6, 7, and 12.
> Merge order: P5-1, then P5-2, then P5-3, then P5-4. This phase is a pipeline; the surrounding phases are not.

| Task | Branch | Status |
|------|--------|--------|
| P5-1 · Article loading and chunking | `feature/rag-chunking` | Pending ❌ |
| P5-2 · Vector store and fake embeddings | `feature/rag-vector-store` | Pending ❌ |
| P5-3 · Hybrid retriever | `feature/rag-hybrid-retriever` | Pending ❌ |
| P5-4 · Ingest command and knowledge API | `feature/rag-ingest-api` | Pending ❌ |

---

## Phase 6 — Tools and mocks

> Depends on: P2-3, P5-3 (P6-5 only), and P3-1 (P6-6 only). Parallel with: Phases 4, 5, 7, and 12.
> Merge order: P6-1 and P6-4 in parallel. P6-2 and P6-3 in parallel after both. P6-5 after P6-1 and P5-3. P6-6 after P6-2 and P6-5.
> P6-3 covers `update_ticket` and `create_escalation` (no approval), and `create_refund_request` and `reset_demo_setting` (approval required).

| Task | Branch | Status |
|------|--------|--------|
| P6-1 · Tool registry and policy | `feature/tool-registry-policy` | Pending ❌ |
| P6-2 · Customer and service-status read tools | `feature/tools-read-only` | Pending ❌ |
| P6-3 · Write tools and approval gates | `feature/tools-approval-gated` | Pending ❌ |
| P6-4 · Mock integrations | `feature/integrations-mock` | Pending ❌ |
| P6-5 · Knowledge search tool | `feature/tool-search-docs` | Pending ❌ |
| P6-6 · Read-only MCP server and tools route | `feature/mcp-server` | Pending ❌ |

---

## Phase 7 — Rules and guardrails

> Depends on: P2-1 for P7-1; only Phase 1 for the others. Parallel with: Phases 3, 4, 5, 6, and 12.
> Merge order: all four branches can be open together. Keep each in its own module so they do not conflict.

| Task | Branch | Status |
|------|--------|--------|
| P7-1 · Category, severity, and escalation rules | `feature/policy-rules` | Pending ❌ |
| P7-2 · Injection wrapping and security preamble | `feature/guardrail-injection` | Pending ❌ |
| P7-3 · Customer output validation | `feature/guardrail-output-validation` | Pending ❌ |
| P7-4 · Secret scrub | `feature/guardrail-secret-scrub` | Pending ❌ |

---

## Phase 8 — Memory

> Depends on: P1-5 for P8-1; P2-3 and P7-4 for P8-2. Parallel with: Phases 4, 5, 6, and 12. Does not wait for the graph.
> Merge order: P8-1 and P8-2 in parallel. P8-3 after both.

| Task | Branch | Status |
|------|--------|--------|
| P8-1 · Short-term Redis facade | `feature/memory-short-term` | Pending ❌ |
| P8-2 · Long-term customer memory | `feature/memory-long-term` | Pending ❌ |
| P8-3 · Recall and record service | `feature/memory-service` | Pending ❌ |

---

## Phase 9 — Specialist agents

> Depends on: P2-1 for P9-1 and P2-4 for P9-8, so both can start early. Each agent waits for P9-1 plus:
> P9-2: P7-1, P7-2 · P9-3: P6-2, P8-3 · P9-4: P6-5 · P9-5: P6-2, P7-2 · P9-6: P6-3, P7-2, P7-3 · P9-7: P6-3, P7-1, P7-2.
> Merge order: P9-1 first. P9-2 through P9-7 in parallel after it. P9-8 at any time. Each agent branch carries its own test.

| Task | Branch | Status |
|------|--------|--------|
| P9-1 · Workflow schemas, `call_structured`, and fake LLM | `feature/workflow-schemas-fake-llm` | Pending ❌ |
| P9-2 · Supervisor agent | `feature/agent-supervisor` | Pending ❌ |
| P9-3 · Customer agent | `feature/agent-customer` | Pending ❌ |
| P9-4 · Knowledge agent | `feature/agent-knowledge` | Pending ❌ |
| P9-5 · Troubleshooting agent | `feature/agent-troubleshooting` | Pending ❌ |
| P9-6 · Resolution agent | `feature/agent-resolution` | Pending ❌ |
| P9-7 · Escalation agent | `feature/agent-escalation` | Pending ❌ |
| P9-8 · Eval case dataset | `feature/agent-eval-cases` | Pending ❌ |

---

## Phase 10 — Workflow graph and trace

> Depends on: P9-1 and P2-3 for P10-1 and P10-2; the matching Phase 9 agents for the nodes; P6-3 and P8-3 for P10-6; P4-2 for P10-7. Unblocks: Phase 11.
> Merge order: P10-1 and P10-2 in parallel. P10-3, P10-4, P10-5, and P10-6 in parallel after both, because every node uses the state and the tracer. P10-7 last (it wires the nodes).
> This phase delivers the low-risk and policy-escalation routes. Until P11-1 merges, a plan that needs approval must stop without executing anything.

| Task | Branch | Status |
|------|--------|--------|
| P10-1 · Support state and checkpointer | `feature/graph-state-checkpointer` | Pending ❌ |
| P10-2 · Workflow tracer | `feature/workflow-tracer-events` | Pending ❌ |
| P10-3 · Understand, severity, and summary nodes | `feature/graph-nodes-supervisor` | Pending ❌ |
| P10-4 · Customer, knowledge, and troubleshooting nodes | `feature/graph-nodes-investigate` | Pending ❌ |
| P10-5 · Resolution planning and risk nodes | `feature/graph-nodes-resolution` | Pending ❌ |
| P10-6 · Execute, escalation, and memory nodes | `feature/graph-nodes-outcome` | Pending ❌ |
| P10-7 · Graph wiring and run, workflow, events, and agents API | `feature/graph-run-api` | Pending ❌ |

---

## Phase 11 — Approval and ticket actions

> Depends on: P10-7. P11-3 needs only P4-2, P6-3, and P7-3, so it can start early. Unblocks: the ticket action screen and `make demo`.
> Merge order: P11-1 and P11-3 in parallel. P11-2 after P11-1. P11-4 last.

| Task | Branch | Status |
|------|--------|--------|
| P11-1 · Human approval interrupt | `feature/workflow-human-approval` | Pending ❌ |
| P11-2 · Approval decide and resume API | `feature/api-approvals-resume` | Pending ❌ |
| P11-3 · Reply, request-info, and escalate API | `feature/api-ticket-actions` | Pending ❌ |
| P11-4 · Demo script for CD-1002 and CD-1005 | `feature/demo-approval-escalation` | Pending ❌ |

---

## Phase 12 — Console shell

> Depends on: nothing for P12-1; P4-1 for P12-2; P3-2 for P12-3; P4-2 and P4-3 for P12-4; P4-4 for P12-5. Parallel with: Phases 5 through 11.
> Merge order: P12-1 and P12-2 in parallel, with P12-1 creating the Next.js project in its first commit and merging first. P12-3 after both. P12-4 and P12-5 in parallel after P12-3.

| Task | Branch | Status |
|------|--------|--------|
| P12-1 · Next.js app shell, UI kit, and navigation | `feature/frontend-app-shell` | Pending ❌ |
| P12-2 · Typed API client | `feature/frontend-api-client` | Pending ❌ |
| P12-3 · Login and role-aware layout | `feature/frontend-auth-layout` | Pending ❌ |
| P12-4 · Ticket and customer pages | `feature/frontend-read-pages` | Pending ❌ |
| P12-5 · Dashboard, escalations, audit, and settings pages | `feature/frontend-operations-pages` | Pending ❌ |

---

## Phase 13 — Ticket workflow screen

> Depends on: P12-4 for P13-1; P10-7 for P13-2; P11-2 and P11-3 for P13-3; P12-3, P5-4, and P10-7 for P13-4.
> Merge order: P13-1 first. P13-2 and P13-3 in parallel after it. P13-4 at any time once its predecessors merge. P13-5 last.
> Each UI branch carries its own unit tests. P13-5 fills the gaps and covers the agent and viewer browser pass.

| Task | Branch | Status |
|------|--------|--------|
| P13-1 · Ticket detail layout | `feature/frontend-ticket-layout` | Pending ❌ |
| P13-2 · Workflow steps and polling | `feature/frontend-workflow-panel` | Pending ❌ |
| P13-3 · Approve, reject, reply, request-info, and escalate actions | `feature/frontend-ticket-actions` | Pending ❌ |
| P13-4 · Knowledge and agents pages | `feature/frontend-knowledge-agents` | Pending ❌ |
| P13-5 · Frontend unit tests and browser pass | `feature/frontend-unit-tests` | Pending ❌ |

---

## Phase 14 — Evaluation and delivery

> Depends on: P9-8 and P10-7 for P14-1; P1-2 and P12-1 for P14-2; P1-3 for P14-7, which is worth starting early. The Terraform files do not import the app.
> Merge order: P14-1, P14-2, P14-4, and P14-7 in parallel. P14-3 after P14-2. P14-5 after P14-4. P14-6 after P14-2 and P14-5. P14-8 last.
> Completing these rows means the files exist and pass local checks. It does not mean anything has been deployed.

| Task | Branch | Status |
|------|--------|--------|
| P14-1 · Evaluation thresholds | `feature/eval-thresholds` | Pending ❌ |
| P14-2 · Backend and frontend Dockerfiles | `feature/docker-images` | Pending ❌ |
| P14-3 · Compose stack | `feature/docker-compose` | Pending ❌ |
| P14-4 · Terraform shared modules and AWS root | `feature/terraform-aws` | Pending ❌ |
| P14-5 · Terraform Azure and GCP roots | `feature/terraform-azure-gcp` | Pending ❌ |
| P14-6 · Deploy scripts and Kubernetes manifests | `feature/deploy-scripts-kubernetes` | Pending ❌ |
| P14-7 · GitHub Actions workflows | `feature/ci-workflows` | Pending ❌ |
| P14-8 · Deployment hygiene and smoke tests | `feature/deployment-hygiene-tests` | Pending ❌ |

---

## Dependency overview

Main path only. The notes under each phase name the exact sub-tasks.

```text
P1 Runtime
  └─► P2 Data
        ├─► P3 Identity ─► P4 Support API ─► P12 Console shell ──────┐
        │                                                            │
        ├─► P5 Knowledge ─► P6 Tools ─┐                              │
        │                             ├─► P9 Specialists             │
        └─► P7 Guardrails ─► P8 Memory┘      └─► P10 Graph           │
                                                   └─► P11 Approval  │
                                                         └─► P13 Ticket UI ◄┘
                                                               └─► P14 Delivery complete
```

- After Phase 2, Phases 3, 5, 6, and 7 can start together. Only P6-5 and P6-6 wait for Phase 5.
- Phase 4 routes start once P3-1 merges.
- Phase 12 needs the API contract and does not wait for the agents.
- Phase 13 joins the console shell to the approval workflow.
- P14-2, P14-4, and P14-7 can start long before Phase 13 ends.

---

## Map to `PLAN_PHASE.md`

| This file | Spec phase in `PLAN_PHASE.md` |
|-----------|-------------------------------|
| Phase 1 | Phase 1 Runtime skeleton |
| Phase 2 | Phase 2 Persistence and demo data |
| Phase 3 | Phase 3 Identity and request guards |
| Phase 4 | Phase 4 Support API |
| Phase 5 | Phase 5 Knowledge pipeline |
| Phase 6 | Phase 6 Tools and policy |
| Phase 7 | Phase 7 Rules and guardrails |
| Phase 8 | Phase 11 Memory (pulled forward of the graph) |
| Phase 9 | Phase 8 Specialist agents |
| Phase 10 | Phase 9 Workflow graph and trace, plus escalation routing from Phase 10 |
| Phase 11 | Phase 10 Approval and escalation |
| Phases 12 and 13 | Phase 12 Agent console |
| Phase 14 | Phase 13 Evaluation and delivery |

---

## Progress summary

| Phase | Name | Tasks | Completed |
|-------|------|-------|-----------|
| 1 | Runtime skeleton | 5 | 5 |
| 2 | Persistence and demo data | 4 | 3 |
| 3 | Identity and request guards | 4 | 0 |
| 4 | Support API | 4 | 0 |
| 5 | Knowledge pipeline | 4 | 0 |
| 6 | Tools and mocks | 6 | 0 |
| 7 | Rules and guardrails | 4 | 0 |
| 8 | Memory | 3 | 0 |
| 9 | Specialist agents | 8 | 0 |
| 10 | Workflow graph and trace | 7 | 0 |
| 11 | Approval and ticket actions | 4 | 0 |
| 12 | Console shell | 5 | 0 |
| 13 | Ticket workflow screen | 5 | 0 |
| 14 | Evaluation and delivery | 8 | 0 |
| **Total** | | **71** | **8** |
