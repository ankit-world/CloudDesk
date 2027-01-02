# CloudDesk API contract

Source of truth for routes and payloads. When a route changes, update this file, `backend/app/schemas/`
and `frontend/lib/types.ts` in the same change.

**Status: draft. Only the health routes (section 3) are implemented.** `CLAUDE.md` fixes the route groups, roles, enums, evidence
shape and main status codes. The remaining field names and query parameters were chosen here to
complete the contract. Confirm each group when its phase starts. Section 13 lists the choices that most
need a decision.

## 1. Conventions

- Base path is `/api/v1`. Health routes have no prefix.
- JSON bodies, `snake_case` fields, UTC ISO 8601 timestamps.
- Send `Authorization: Bearer <jwt>` on every `/api/v1` route except demo login.
- Every response carries `X-Request-ID`, except CORS preflight replies. A client value is echoed if it is
  1 to 128 letters, digits, `.`, `_` or `-`; otherwise a UUID is created.
- Ids are UUID strings. Ticket paths accept the UUID or the ticket number, such as `CD-1002`.
- Lists take `limit` (default 50, maximum 200) and `offset` (default 0), and return `Page<T>`.
- "Role" below is the minimum role: `viewer` < `agent` < `admin`.

Every error has the same body, with `detail` always a string:

```json
{ "detail": "Ticket is waiting on approval" }
```

FastAPI's default 422 body uses a list for `detail`, so the app needs a handler that turns it into a string.

| Status | Meaning |
|---|---|
| 401 | Token missing, invalid or expired |
| 403 | Role too low |
| 404 | Record not found |
| 409 | Conflicts with the current state |
| 422 | Invalid request, or a customer reply that failed output validation |
| 429 | Rate limit exceeded |

These can occur on any protected route. The sections below list only route-specific cases.

## 2. Shared types

```ts
type Role = "viewer" | "agent" | "admin";
type Category =
  | "login_issue" | "billing" | "api_failure" | "workspace_permissions" | "storage_quota"
  | "integration" | "feature_request" | "account" | "security" | "other";
type Severity = "low" | "medium" | "high" | "critical";
type Channel = "email" | "chat" | "web" | "api";
type Plan = "free" | "pro" | "business" | "enterprise";
type TicketStatus =
  | "new" | "in_progress" | "waiting_on_customer" | "waiting_on_approval"
  | "escalated" | "resolved" | "closed";
type RunStatus = "running" | "waiting_on_approval" | "completed" | "failed";
type ApprovalStatus = "pending" | "approved" | "rejected";

interface Page<T> { items: T[]; total: number; limit: number; offset: number }
```

## 3. Health

| Method | Path | Result |
|---|---|---|
| GET | `/health` | 200; no dependency checks |
| GET | `/health/live` | 200; no I/O, used by container probes |
| GET | `/health/ready` | 200 `ready` or 503 `degraded` |

```ts
interface Readiness {
  status: "ready" | "degraded";
  checks: Record<"database" | "redis" | "vector_store" | "llm", { ok: boolean; detail: string }>;
}
```

`/health/ready` queries the database and pings Redis. The other checks look at configuration only until their clients exist.
`detail` never contains a URL, password or key. These routes need no token.

## 4. Auth

| Method | Path | Role | Result |
|---|---|---|---|
| POST | `/auth/demo-login` | none | 200 `Session`; 404 when `DEMO_MODE=false` or the user is unknown |
| GET | `/auth/me` | viewer | 200 `User` |

```ts
interface DemoLoginRequest { email: string }   // one of the three demo users
interface User { id: string; email: string; full_name: string; role: Role }
interface Session { access_token: string; token_type: "bearer"; expires_in: number; user: User }  // 28800 s
```

## 5. Dashboard

| Method | Path | Role | Result |
|---|---|---|---|
| GET | `/dashboard/summary` | viewer | 200 `DashboardSummary` |

```ts
interface DashboardSummary {
  tickets_by_status: Record<TicketStatus, number>;
  tickets_by_severity: Record<Severity, number>;     // excludes tickets not yet assessed
  pending_approvals: number;
  open_escalations: number;
  resolved_without_edit_rate: number | null;         // 0 to 1
  median_first_response_seconds: number | null;
  escalation_precision: number | null;               // 0 to 1
  refund_approvals_this_week: number;
}
```

Metrics are calculated from stored data, and are `null` until there is enough to calculate them.

## 6. Tickets

| Method | Path | Role | Result |
|---|---|---|---|
| GET | `/tickets` | viewer | 200 `Page<Ticket>`; filters `status`, `severity`, `category`, `customer_id`, `q` |
| POST | `/tickets` | agent | 201 `TicketDetail`; 404 unknown customer |
| GET | `/tickets/{id}` | viewer | 200 `TicketDetail` |
| POST | `/tickets/{id}/run` | agent | 202 `{ workflow_id }`; 409 if running or waiting on approval |
| GET | `/tickets/{id}/workflow` | viewer | 200 `WorkflowRun` (latest); 404 if never run |
| GET | `/tickets/{id}/events` | viewer | 200 `Page<WorkflowEvent>`, oldest first; filter `workflow_id` |
| POST | `/tickets/{id}/reply` | agent | 201 `TicketMessage`; 422 if output validation fails |
| POST | `/tickets/{id}/request-info` | agent | 201 `TicketMessage`; ticket becomes `waiting_on_customer` |
| POST | `/tickets/{id}/escalate` | agent | 201 `Escalation`; ticket becomes `escalated` |

```ts
interface CreateTicketRequest {
  customer_id: string; subject: string; body: string; channel: Channel;
}
interface Ticket {
  id: string; ticket_number: string;                 // "CD-1002"
  customer_id: string; customer_name: string;
  subject: string; channel: Channel; status: TicketStatus;
  category: Category | null; severity: Severity | null;   // null until the workflow sets them
  summary: string | null;
  created_at: string; updated_at: string;
}
interface TicketMessage {
  id: string; ticket_id: string;
  author_type: "customer" | "agent" | "system"; author_name: string;
  body: string; created_at: string;
}
interface TicketDetail extends Ticket { messages: TicketMessage[] }
interface MessageRequest { body: string }             // reply and request-info
interface EscalateRequest { team: string; reason: string }
```

Replies and information requests are stored on the ticket. No email is sent in v1.

### Workflow state

```ts
interface WorkflowRun {
  workflow_id: string; ticket_id: string; status: RunStatus;
  current_node: string | null;
  completed_nodes: string[];                         // node ids from CLAUDE.md section 7.3
  classification: { category: Category; summary: string; confidence: number } | null;
  severity: { severity: Severity; reason: string } | null;
  customer_context: CustomerContext | null;
  evidence: Evidence[];
  similar_cases: PreviousCase[];
  diagnosis: { probable_causes: string[]; steps: string[]; confidence: number } | null;
  resolution_plan: ResolutionPlan | null;
  risk_level: "low" | "high" | null;
  injection_detected: boolean;
  escalation: EscalationDecision | null;
  approval_id: string | null;
  approval_status: ApprovalStatus | null;            // null when no approval is needed
  ticket_summary: string | null;
  token_usage: { input_tokens: number; output_tokens: number; estimated_cost_usd: number };
  errors: string[];
  started_at: string; finished_at: string | null;
}
interface Evidence {
  id: string; title: string;
  source: string;                                    // "kb://slug#section"
  snippet: string; score: number;
  url: string;                                       // "/knowledge/<id>"
  article_id: string;
}
interface PreviousCase { id: string; title: string; resolution: string; similarity: number }
interface ResolutionPlan {
  summary: string; customer_reply: string; internal_notes: string;
  actions: PlannedAction[];
}
interface PlannedAction {
  id: string;
  tool: string;                                      // for example "create_refund_request"
  args: Record<string, unknown>;
  requires_approval: boolean;
  status: "planned" | "executed" | "failed" | "rejected";
  result: string | null;
}
interface EscalationDecision {
  escalation_required: boolean; team: string | null; reason: string;
  decided_by: "rule" | "model" | "human";
}
```

### Workflow events

```ts
type EventType =
  | "node_started" | "node_completed" | "tool_called" | "llm_called"
  | "approval_requested" | "approval_resolved" | "error" | "workflow_completed";

interface WorkflowEvent {
  id: string; workflow_id: string; event_type: EventType;
  node: string | null; duration_ms: number | null;
  input_tokens: number | null; output_tokens: number | null;
  estimated_cost_usd: number | null;                 // 0 with the fake provider
  payload: Record<string, unknown>;                  // never raw prompts or secrets
  created_at: string;
}
```

## 7. Approvals

| Method | Path | Role | Result |
|---|---|---|---|
| GET | `/approvals` | viewer | 200 `Page<Approval>`; filter `status` |
| POST | `/approvals/{id}/approve` | agent | 200 `Approval`; 409 if already decided or the run is not paused |
| POST | `/approvals/{id}/reject` | agent | 200 `Approval`; same 409 cases |

```ts
interface ApproveRequest { note?: string }
interface RejectRequest { reason: string }
interface Approval {
  id: string; ticket_id: string; ticket_number: string; workflow_id: string;
  status: ApprovalStatus; actions: PlannedAction[]; reason: string;
  decided_by: string | null; decision_note: string | null; decided_at: string | null;
  created_at: string;
}
```

The response confirms that the decision was recorded. The graph resumes in the background, so poll
`/tickets/{id}/workflow` for the outcome. Approval runs the planned actions; rejection escalates.

## 8. Customers

| Method | Path | Role | Result |
|---|---|---|---|
| GET | `/customers` | viewer | 200 `Page<Customer>`; filters `plan`, `q` |
| GET | `/customers/{id}` | viewer | 200 `CustomerContext` |

```ts
interface Customer { id: string; name: string; email: string; company: string; plan: Plan }
interface CustomerContext {
  customer: Customer;
  subscription: {
    plan: Plan; status: string; seats_purchased: number; seats_used: number;
    storage_limit_gb: number; renews_at: string | null;
  } | null;
  workspaces: { id: string; name: string; storage_used_gb: number; member_count: number }[];
  previous_tickets: Ticket[];
  memory_notes: {
    id: string; note_type: "preference" | "past_issue" | "troubleshooting" | "note";
    content: string; created_at: string;
  }[];                                               // at most 10
}
```

## 9. Knowledge

| Method | Path | Role | Result |
|---|---|---|---|
| GET | `/knowledge` | viewer | 200 `Page<ArticleSummary>`; filter `category` |
| GET | `/knowledge/search` | viewer | 200 `{ mode, results: Evidence[] }` |
| GET | `/knowledge/{id}` | viewer | 200 `Article` |
| POST | `/knowledge/reindex` | admin | 200 `{ articles: number, chunks: number }` |

Search takes `q` (required), `mode` (`hybrid` by default, `semantic` or `keyword`), `category` and `top_k`
(default 5, maximum 20). Declare `/knowledge/search` before `/knowledge/{id}` so it is not read as an id.
Reindex recreates the collection.

```ts
interface ArticleSummary { id: string; slug: string; title: string; category: Category; tags: string[]; summary: string }
interface Article extends ArticleSummary { body_markdown: string; updated_at: string }
```

## 10. Escalations, agents and audit

| Method | Path | Role | Result |
|---|---|---|---|
| GET | `/escalations` | viewer | 200 `Page<Escalation>`; filters `team`, `status` |
| GET | `/agents` | viewer | 200 `AgentGraph` |
| GET | `/audit` | viewer | 200 `Page<AuditEntry>`, newest first; filters `actor`, `path` |

```ts
interface Escalation {
  id: string; ticket_id: string; ticket_number: string;
  team: string; reason: string; severity: Severity | null;
  decided_by: "rule" | "model" | "human"; status: "open" | "closed"; created_at: string;
}
interface AgentGraph {
  agents: { name: string; description: string; nodes: string[]; tools: string[] }[];
  nodes: { id: string; label: string }[];            // GRAPH_NODES
  edges: { source: string; target: string; condition: string | null }[];   // GRAPH_EDGES
}
interface AuditEntry {
  id: string; actor: string | null; method: string; path: string;
  status_code: number; request_id: string; created_at: string;
}
```

Audit entries do not include request bodies, which may contain customer data.

## 11. Settings

| Method | Path | Role | Result |
|---|---|---|---|
| GET | `/settings` | admin | 200 `PublicSettings` |

```ts
interface PublicSettings {
  demo_mode: boolean; environment: string;
  llm_provider: string; llm_model: string; embedding_provider: string; vector_store: string;
  approval_required_for_refunds: boolean; max_refund_without_approval: number;
  rate_limit_per_minute: number;
}
```

Keys, secrets and connection strings are never returned.

## 12. MCP tools

| Method | Path | Role | Result |
|---|---|---|---|
| GET | `/mcp/tools` | viewer | 200 `{ tools: McpTool[] }` |

```ts
interface McpTool { name: string; description: string; input_schema: Record<string, unknown> }
```

Lists only the read-only tools that the MCP server exposes.

## 13. Decisions to confirm

| Question | Drafted here | Decide by |
|---|---|---|
| How do demo users sign in? No demo password is specified. | Email only, and only when `DEMO_MODE=true` | Phase 3 |
| Can admins change settings through the API? `PLAN.md` says they can, but settings come from cached environment variables. | Read-only | Phase 4 |
| How do external email, chat and API sources create tickets? | They use an `agent` token | Phase 4 |
| What are the escalation team names? | Any string | Phase 7 |
