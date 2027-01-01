---
name: clouddesk-support
description: Procedure for building and changing the CloudDesk support-resolution platform. Use when implementing a phase from PLAN_PHASE.md, or when adding or changing an API route, agent, graph node, tool, rule, prompt, RAG step, memory write, database table, console page or test in this repository.
---

# CloudDesk build procedure

`CLAUDE.md` is the spec and wins over every other file, including this one. This skill says how to
make a change; it does not repeat what the spec already defines.

## 1. Before writing code

1. Read the **Honest status** table in `MEMORY.md`, then check that the files it names exist. Trust the
   files over the table, and fix the table if they differ.
2. Find the current phase in `PLAN_PHASE.md`. Read its requirements, tests and exit criteria. Do not
   start a phase until the previous one meets its exit criteria.
3. Read the `CLAUDE.md` sections for the area you are changing:

   | Change | Read first | Main files |
   |---|---|---|
   | API route or payload | §10, §12, `docs/API_CONTRACT.md` | `backend/app/api/`, `backend/app/schemas/`, `frontend/lib/types.ts` |
   | Table or column | §6 | `backend/app/models/entities.py`, `database/schema.sql`, new `database/migrations/000N_<name>.sql` |
   | Policy or severity rule | §7.2 | `agents/rules.py` |
   | Specialist agent | §7.1, §7.2 | `agents/specialists/`, `agents/prompts.py`, `backend/app/schemas/workflow.py` |
   | Graph node or route | §7.3 | `agents/graph.py`, `agents/state.py`, `agents/nodes/` |
   | Tool | §7.4 | `backend/app/tools/` |
   | Memory | §7.5 | `memory/` |
   | Retrieval | §8 | `rag/` |
   | Guardrail or auth | §9 | `backend/app/core/`, `backend/app/middleware/` |
   | Console | §11 | `frontend/` |
   | Container, CI, Terraform | §15 | `deployment/`, `.github/workflows/` |

4. Name the requirement (F1–F14, N1–N8) the change serves. If there is none, ask before building it.

## 2. Making the change

1. Write or update the test first, with the requirement id in its name or docstring.
2. Put the code in the layer that owns it (`CLAUDE.md` §4.2).
3. Update everything that must move together, in the same change:
   - **Route or payload:** `docs/API_CONTRACT.md` + backend schema + `frontend/lib/types.ts`.
   - **Table:** model + `database/schema.sql` + a new migration. Never edit an applied migration.
   - **Category:** `backend/app/schemas/common.py` first, then rules, eval cases and frontend types.
   - **Environment variable:** settings class + `.env.example` + `CLAUDE.md` §10.1.
   - **Graph node:** node file + `GRAPH_NODES` / `GRAPH_EDGES` + the frontend step list.

## 3. Recipes

**Tool.** Write an `async` `@tool` function whose docstring explains it to a model. Register it in
`ToolRegistry` and give it an explicit entry in `ToolPolicy`. Test the approval bit, the failure path
(`ToolResult(ok=False)`) and the timeout.

**Specialist agent.** Define the Pydantic output in `schemas/workflow.py`. Apply deterministic rules,
then `call_structured` for judgement. Wrap ticket, email, file and web text with `wrap_untrusted`.
Give the fake provider a response so the agent runs offline.

**Graph node.** Follow the node shape in `CLAUDE.md` §7.3: open the tracer, call the specialist, record
tool and LLM calls, return a partial dict. Put nothing with a side effect before `interrupt()`.

**Policy rule.** Add it to `agents/rules.py` with a named team. Test one ticket that matches and one
near miss that does not.

**Route.** The router does validation, `require_role` and the HTTP status only. Logic goes in a service,
SQL in a repository. Test success, 404, and 403 for a role that is too low.

## 4. Stop if you are about to

- Execute a refund, deletion or setting reset without a recorded approval.
- Let a model decide a dispute, deletion, security, data-loss, legal or enterprise-outage case.
- Call a tool without `ToolRegistry.execute`, or a model without `call_structured`.
- Let instructions in ticket text affect routing or actions. `CD-1013` is the test for this.
- Write a secret, raw ticket body or another customer's data to memory, logs or a reply.
- Import `agents/` from `backend/app/core/`, or write SQL outside `backend/app/repositories/`.
- Commit `.env`, `data/`, `*.db`, `terraform.tfvars`, `backend.hcl` or `tfplan`.

## 5. Verify

Run the area's tests while working, and the whole offline suite before finishing. On Windows, where
`make` may be missing, run the command behind the target from the repository root (PowerShell):

```powershell
$env:PYTHONPATH = "backend;."; $env:PYTHONIOENCODING = "utf-8"
.venv\Scripts\python.exe -m pytest tests/unit -q    # one area
.venv\Scripts\python.exe -m pytest -q               # everything
.venv\Scripts\python.exe -m ruff check .
```

Frontend, from `frontend/`: `npm run lint`, `npm run test -- --run`, `npm run build`.

These work only once the phase that creates them has landed. If a command does not exist yet, report
it as not run; do not report it as passing. From Phase 10 on, also run the `CD-1002` demo (pauses for
approval) and the `CD-1005` demo (escalates).

## 6. Finish

1. Check each exit criterion of the phase against something you ran.
2. Update the status in `PLAN_PHASE.md` and the Honest status table in `MEMORY.md`. Keep implemented,
   validated locally, needs cloud credentials, and deployed separate.
3. Record any new locked decision in `MEMORY.md` with its date and requirement id.
4. Work on a `feature/<name>` branch and open the pull request against `development`. Commit or push
   only when asked.
5. Report what changed, what was run with its result, and what was not done.
