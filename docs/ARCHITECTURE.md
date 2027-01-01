# CloudDesk architecture

Diagrams and explanations for the support-resolution platform. [`CLAUDE.md`](../CLAUDE.md) is the spec
and wins if this file disagrees with it. Routes and payloads are in [`API_CONTRACT.md`](API_CONTRACT.md).

**This describes the target design.** What has been built so far is in the Honest status table in
[`MEMORY.md`](../MEMORY.md).

## 1. System context

Support agents use the console. Customers do not. Billing, email and workspace administration are mocks
in v1, so no real money or email moves.

```mermaid
flowchart LR
    viewer([Viewer])
    agent([Support agent])
    admin([Admin])
    subgraph platform[CloudDesk support platform]
        console[Agent console]
        api[Support API and workflow]
    end
    llm[LLM provider<br/>fake by default]
    mocks[Mock integrations<br/>billing, workspace admin, service status]
    smith[LangSmith<br/>optional]
    mcp[MCP clients<br/>read-only tools]

    viewer --> console
    agent --> console
    admin --> console
    console --> api
    api --> llm
    api --> mocks
    api -.-> smith
    mcp --> api
```

## 2. Containers and data stores

Each store has an offline substitute, so the same code runs with no API key and no Docker.

```mermaid
flowchart TB
    browser[Browser]
    web[Next.js 15 console<br/>port 3000]
    api[FastAPI backend<br/>port 8000]
    graph_[LangGraph workflow<br/>in-process background task]
    db[(PostgreSQL / Supabase<br/>demo: SQLite)]
    redis[(Redis<br/>demo: fakeredis)]
    qdrant[(Qdrant<br/>demo: in-memory)]
    ckpt[(Checkpoint store<br/>SQLite file or memory)]
    llm[LLM provider<br/>demo: fake]

    browser -->|HTTPS| web
    browser -->|REST /api/v1, Bearer JWT| api
    api --> graph_
    api --> db
    api --> redis
    graph_ --> db
    graph_ --> redis
    graph_ --> qdrant
    graph_ --> ckpt
    graph_ --> llm
```

| Store | Holds | Selected by |
|---|---|---|
| PostgreSQL / SQLite | All 16 tables, including workflow runs and events | `DATABASE_URL` |
| Redis / fakeredis | Short-term memory, retrieval cache, rate-limit counters | `REDIS_URL`, `USE_FAKE_REDIS` |
| Qdrant / in-memory | Knowledge chunks and embeddings | `VECTOR_STORE` |
| Checkpoint store | Paused graph state, keyed by `thread_id` | `CHECKPOINT_DB_PATH` |

The API client runs in the browser and holds its token in `localStorage`, so the browser calls the
backend directly. The browser never receives the Supabase service-role key.

## 3. Components and layers

Arrows show which layer calls which. The full responsibilities and prohibitions are in `CLAUDE.md` §4.2.

```mermaid
flowchart TB
    subgraph http[HTTP]
        mw[Middleware<br/>CORS, RequestId, RateLimit, Audit]
        routers[API routers<br/>validation, auth, RBAC]
    end
    services[Services<br/>workflow, approval, ticket, seed]
    subgraph workflow[Workflow]
        graph_[Graph and nodes]
        rules[Rules<br/>policy decisions]
        specialists[Six specialist agents]
    end
    subgraph capabilities[Capabilities]
        registry[ToolRegistry and ToolPolicy]
        rag[RAG retriever]
        memory[Memory service]
    end
    integrations[Integrations<br/>protocols and mocks]
    repos[Repositories<br/>all SQL]
    core[Core<br/>config, llm, security, guardrails, tracing]

    mw --> routers
    routers --> services
    services --> graph_
    services --> repos
    graph_ --> specialists
    graph_ --> registry
    graph_ --> memory
    specialists --> rules
    specialists --> registry
    registry --> integrations
    registry --> rag
    registry --> repos
    memory --> repos
    specialists --> core
    services --> core
```

Two boundaries matter most:

- **Tools.** Every side effect goes through `ToolRegistry.execute`, for automatic and approved actions alike.
- **Policy.** Approval and escalation are decided in `ToolPolicy` and `agents/rules.py`, not by the model.

## 4. Workflow graph

Twelve nodes. Their ids are the steps shown in the console.

```mermaid
flowchart TB
    start([Run]) --> understand_ticket
    understand_ticket --> classify_severity
    classify_severity --> customer_context
    customer_context --> knowledge_retrieval
    knowledge_retrieval --> troubleshooting
    troubleshooting --> resolution_planning
    resolution_planning --> risk_check
    risk_check -->|escalation required| escalation
    risk_check -->|approval pending| human_approval
    risk_check -->|low risk| execute_resolution
    human_approval -->|approved| execute_resolution
    human_approval -->|rejected| escalation
    execute_resolution --> ticket_summary
    escalation --> ticket_summary
    ticket_summary --> memory_update
    memory_update --> done([End])
```

| Node | Owner | Result |
|---|---|---|
| `understand_ticket` | Supervisor | Category, one-line summary, injection flag |
| `classify_severity` | Supervisor | Severity and reason; rules can only raise it |
| `customer_context` | Customer Agent | Customer, subscription, workspace, history, up to 10 notes; no model call |
| `knowledge_retrieval` | Knowledge Agent | Cited evidence and similar resolved cases |
| `troubleshooting` | Troubleshooting Agent | Probable causes and numbered steps |
| `resolution_planning` | Resolution Agent | Summary, customer reply, internal notes, planned actions |
| `risk_check` | Escalation Agent | Risk level and route |
| `human_approval` | Graph | Pauses until a person decides |
| `execute_resolution` | Tool registry | Results of the planned actions |
| `escalation` | Escalation Agent | Escalation to a named team |
| `ticket_summary` | Supervisor | Final summary |
| `memory_update` | Memory service | Scrubbed, de-duplicated notes |

## 5. Run, pause and approve

This is the refund case, `CD-1002`.

```mermaid
sequenceDiagram
    actor A as Support agent
    participant UI as Console
    participant API as FastAPI
    participant G as Workflow graph
    participant DB as Database

    A->>UI: Run AI workflow
    UI->>API: POST /tickets/{id}/run
    API->>DB: create workflow_runs row
    API-->>UI: 202 workflow_id
    API->>G: start in background
    loop after every node
        G->>DB: save state and events
    end
    loop every 2 seconds
        UI->>API: GET /tickets/{id}/workflow
        API-->>UI: current state
    end
    G->>G: interrupt in human_approval
    API->>DB: create approval_requests, ticket waiting_on_approval
    A->>UI: Approve
    UI->>API: POST /approvals/{id}/approve
    API->>DB: record decision
    API->>G: resume with the decision
    G->>G: execute refund through ToolRegistry
    G->>DB: save result, summary and memory
    A->>UI: Send reply
    UI->>API: POST /tickets/{id}/reply
```

Code before `interrupt()` runs again on resume, so it must have no side effects. Starting a second run
while the ticket waits, or resuming a run that is not paused, returns 409.

## 6. Knowledge retrieval

```mermaid
flowchart LR
    subgraph ingest[Ingest]
        md[15 Markdown articles] --> chunk[Split on headings<br/>900 characters, 150 overlap]
        chunk --> embed[Embed]
        chunk --> bm25[(BM25 index)]
        embed --> vec[(Vector store)]
    end
    subgraph retrieve[Retrieve]
        q[Query] --> cache{Cached?}
        cache -->|yes| out[Cited evidence<br/>one hit per article]
        cache -->|no| sem[Semantic search]
        cache -->|no| key[Keyword search]
        sem --> rrf[Rank fusion, k = 60]
        key --> rrf
        rrf --> rerank[Rerank]
        rerank --> out
    end
    vec --> sem
    bm25 --> key
```

Changing the embedding model requires an admin reindex, because stored and query vectors would
otherwise come from different models.

## 7. Data model

Main relationships only. `database/schema.sql` is the authority for columns and constraints once written.

```mermaid
erDiagram
    customers ||--o{ subscriptions : has
    customers ||--o{ workspaces : owns
    customers ||--o{ tickets : raises
    customers ||--o{ customer_memory : "remembered by"
    tickets ||--o{ ticket_messages : contains
    tickets ||--o{ workflow_runs : "processed by"
    tickets ||--o{ escalations : "escalated as"
    workflow_runs ||--o{ workflow_events : emits
    workflow_runs ||--o{ resolution_actions : plans
    workflow_runs ||--o{ approval_requests : "pauses for"
```

The other five tables are `profiles` (console users and roles), `products`, `support_articles`,
`incidents` and `audit_logs`.

## 8. Trust boundaries

```mermaid
flowchart LR
    ticket[Ticket text<br/>untrusted] --> scan[Scan for injection]
    scan --> wrap[Wrap as untrusted data]
    wrap --> model[Model call<br/>structured output]
    model --> rules[Rules override<br/>policy cases]
    rules --> policy{Approval needed?}
    policy -->|yes| human[Human decision]
    policy -->|no| tool[ToolRegistry]
    human -->|approved| tool
    model --> validate[Validate customer reply]
    validate --> review[Agent reviews and sends]
```

| Threat | Control |
|---|---|
| Instructions hidden in a ticket (`CD-1013`) | Injection scan, wrapping, deterministic actions |
| Refund or account change without consent | `ToolPolicy` and recorded approval |
| Secret or another customer's data in a reply | `validate_customer_output`; failure sets risk to `high` |
| Secret kept in long-term memory | `scrub()` on every note |
| User acting above their role | `require_role` on the server; disabled buttons are only a convenience |
| Change with no trace | `audit_logs` for every non-GET request |

## 9. Local infrastructure

`docker compose` runs four services. Each waits for its dependencies to be healthy.

```mermaid
flowchart LR
    user[Browser] -->|3000| frontend
    user -->|8000| backend
    subgraph compose[Docker Compose]
        frontend[frontend<br/>node 22 alpine] -->|depends on| backend[backend<br/>python 3.12 slim]
        backend -->|6379| redis[(redis)]
        backend -->|6333| qdrant[(qdrant)]
    end
```

Both application images run as non-root with a `HEALTHCHECK`: `/health/live` for the backend and
`/api/health` for the frontend.

## 10. Cloud infrastructure

AWS is shown. Supabase, Qdrant Cloud and the LLM API are external on every cloud.

```mermaid
flowchart TB
    user[Browser] -->|HTTPS| alb
    subgraph aws[AWS account, one environment]
        alb[Application Load Balancer]
        subgraph ecs[ECS Fargate]
            web[Frontend task]
            api[Backend task]
        end
        redis[(Redis)]
        ecr[ECR images<br/>tag = git SHA]
        secrets[Secrets Manager]
        logs[CloudWatch]
        alb --> web
        alb --> api
        api --> redis
        ecr -.-> ecs
        secrets -.-> api
        web -.-> logs
        api -.-> logs
    end
    api --> supabase[(Supabase PostgreSQL)]
    api --> qdrant[(Qdrant Cloud)]
    api --> llm[LLM API]
```

| Concern | AWS | Azure | GCP |
|---|---|---|---|
| Images | ECR | ACR | Artifact Registry |
| Compute | ECS Fargate | Container Apps | Cloud Run |
| Secrets | Secrets Manager | Key Vault | Secret Manager |
| Logs | CloudWatch | Log Analytics | Cloud Logging |

**Scaling limit.** v1 runs workflows inside the API process and checkpoints to SQLite. Before running
more than one backend replica, move workflows to a worker and checkpoints to shared storage. Otherwise
a paused run can be resumed only by the replica that holds its checkpoint, and a restart without a
persistent volume loses it.

## 11. Delivery pipeline

```mermaid
flowchart LR
    pr[Pull request] --> checks[Lint, tests, evaluation, security scans]
    checks --> build[Build and push<br/>git SHA tag]
    build --> plan[Terraform plan]
    plan --> gate{Reviewer approval<br/>for prod}
    gate -->|approved| apply[Apply]
    apply --> smoke[Smoke test]
    smoke -->|fails| rollback[Roll back to previous SHA]
```

## 12. Observability

Every request has an `X-Request-ID`, and every log line carries `request_id` and `workflow_id`.
`WorkflowTracer` writes node, tool, model and approval events to `workflow_events`, which the console
reads through `GET /tickets/{id}/events`. A tracing failure never fails a run. Raw prompts, hidden
reasoning, secrets and other customers' data are never exposed.
