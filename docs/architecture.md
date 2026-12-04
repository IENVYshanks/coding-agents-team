# Coding Agents Team Architecture

> **Implementation status:** Phase 2 includes an Orchestrator, Planner, staged
> command Developer, command Tester, policy Security reviewer, scope Reviewer,
> and Documentation reporter. SQLite stores task state and append-only
> transitions. Container isolation remains future work.

The default provider adapter is OpenCode with the local Ollama model
`qwen3:4b-instruct`. OpenCode supplies the editing loop while the orchestrator
retains approval, staging, scope enforcement, testing, and review authority.

## 1. Purpose

This architecture defines a production-oriented team of specialized coding
agents. It is designed to deliver software through explicit planning, human
approval, controlled implementation, independent review, and verifiable quality
gates.

The system is provider-neutral. Individual agents may use different AI models or
tools, but they communicate through stable task and result contracts controlled
by the orchestrator.

## 2. Architectural principles

1. **Human control** — no implementation starts until the user approves the plan
   and the exact files that may change.
2. **Separation of duties** — the agent that implements a change does not provide
   the only review or approval of that change.
3. **Least privilege** — each agent receives only the repository, tools, secrets,
   and network access required for its assigned task.
4. **Deterministic orchestration** — workflow state and transition rules live in
   code, not inside model prompts.
5. **Traceability** — every plan, approval, assignment, result, and state change
   has a task ID and an audit event.
6. **Fail closed** — missing approval, invalid output, failed checks, or ambiguous
   state stops the workflow.
7. **Replaceable adapters** — model providers, source control, CI, databases, and
   execution environments connect through interfaces rather than domain logic.

## 3. Team structure

| Agent | Responsibility | May change source code? |
|---|---|---:|
| Orchestrator | Own workflow state, routing, policy enforcement, and audit events | No |
| Planner | Convert a request into scope, acceptance criteria, tasks, and file list | No |
| Architect | Define boundaries, interfaces, dependencies, and design decisions | Architecture documents only |
| Developer | Implement an approved, bounded task | Yes, approved files only |
| Test Agent | Create and run tests against acceptance criteria | Tests, when approved |
| Reviewer | Review correctness, maintainability, performance, and unintended changes | No direct fixes |
| Security Agent | Review permissions, dependencies, secrets, and common vulnerabilities | No direct fixes |
| Documentation Agent | Update user and developer documentation | Documentation only |
| Release Agent | Prepare version and release evidence after all gates pass | Release metadata only |

The user is the approval authority. An agent cannot approve its own work or
expand the approved scope.

## 4. Workflow

```mermaid
flowchart TD
    U[User request] --> P[Planner creates plan and file list]
    P --> A{User approves?}
    A -->|No| P
    A -->|Yes| AR[Architect validates design]
    AR --> D[Developer implements]
    D --> T[Test Agent verifies]
    D --> S[Security Agent reviews]
    D --> R[Reviewer reviews]
    T --> G{All gates pass?}
    S --> G
    R --> G
    G -->|No| RP[Re-plan or fix proposal]
    RP --> A
    G -->|Yes| DOC[Documentation Agent updates docs]
    DOC --> RA[Release Agent prepares release evidence]
    RA --> C[Completed]
```

### 4.1 State machine

```text
RECEIVED
  -> PLANNING
  -> AWAITING_APPROVAL
  -> APPROVED
  -> IMPLEMENTING
  -> VERIFYING
  -> REVIEWING
  -> READY_FOR_RELEASE
  -> COMPLETED
```

Terminal or exceptional states are `REJECTED`, `CANCELLED`, `FAILED`, and
`BLOCKED`.

Only the orchestrator may transition workflow state. Every transition must record
the task ID, actor, timestamp, previous state, new state, and reason.

### 4.2 Approval contract

Before implementation, the plan must include:

- objective and acceptance criteria;
- ordered implementation steps;
- exact files to create, modify, move, or delete;
- assigned agent for each task;
- dependencies between tasks;
- validation commands and expected evidence.

Approval is attached to a versioned plan ID and a SHA-256 hash of its canonical
content. Changing the plan or file list invalidates the approval and returns the
workflow to `AWAITING_APPROVAL`.

## 5. Orchestration model

The team executes a directed acyclic graph (DAG). Dependencies enforce order,
while independent tasks may run concurrently under a configured limit.

```text
Plan
 ├─> Architecture
 └─> Risk classification
          |
          v
     Implementation
       /    |     \
      v     v      v
    Tests  Review  Security
       \     |     /
        v    v    v
       Documentation
             |
             v
          Release
```

Each assignment uses a structured contract:

```json
{
  "task_id": "TASK-123",
  "plan_version": 2,
  "agent_role": "developer",
  "objective": "Implement the approved change",
  "allowed_files": ["src/example.py", "tests/test_example.py"],
  "acceptance_criteria": ["All tests pass"],
  "dependencies": ["TASK-122"],
  "permissions": ["repository:read", "approved-files:write"],
  "timeout_seconds": 900
}
```

Agent results must also be structured and include status, changed files,
evidence, warnings, and unresolved issues. Free-form text may supplement the
contract but cannot replace required fields.

## 6. Recommended technology stack

### Control plane: Python 3.12+

Python is recommended for the orchestrator because it provides mature AI and
automation libraries, strong asynchronous process support, readable workflow
code, type annotations, and broad deployment support.

Use:

- FastAPI for an optional HTTP control API;
- Pydantic for validated task and agent contracts;
- asyncio for bounded parallel execution;
- SQLAlchemy and PostgreSQL for production persistence;
- Alembic for database migrations;
- OpenTelemetry for traces, metrics, and correlation IDs;
- structlog or standard JSON logging for machine-readable logs.

For a local prototype, a CLI and SQLite may replace FastAPI and PostgreSQL while
preserving the same domain interfaces.

### Dashboard: TypeScript

Use TypeScript with React or Next.js only when a web dashboard is required. It is
well suited to typed API clients, approval interfaces, live task status, and
audit views. The dashboard must call the control API and must not contain workflow
or authorization rules.

### Configuration and contracts

- TOML or YAML for human-managed agent and policy configuration.
- JSON Schema for language-neutral request and result contracts.
- SQL for transactional workflow and audit persistence.
- Markdown for architecture decisions, operating procedures, and agent guidance.

Agent implementations may use any language as long as they satisfy the versioned
JSON contract.

## 7. Clean architecture boundaries

```text
Interfaces: CLI, HTTP API, approval dashboard
                    |
Application: orchestration use cases and state transitions
                    |
Domain: tasks, plans, approvals, policies, results
                    |
Ports: agent runner, audit store, repository, queue, secrets
                    |
Adapters: model providers, Git, PostgreSQL, containers, CI
```

Domain and application layers must not import model-provider SDKs, web
frameworks, database clients, or shell implementations. Those dependencies stay
in adapters so they can be tested and replaced independently.

## 8. Recommended repository structure

```text
coding-team/
├── AGENTS.md
├── README.md
├── pyproject.toml
├── .env.example
├── config/
│   ├── agents.yaml
│   └── policies.yaml
├── docs/
│   ├── architecture.md
│   ├── threat-model.md
│   ├── operations.md
│   └── adr/
├── src/coding_team/
│   ├── domain/
│   │   ├── models.py
│   │   ├── states.py
│   │   └── policies.py
│   ├── application/
│   │   ├── orchestrator.py
│   │   ├── approvals.py
│   │   └── scheduler.py
│   ├── ports/
│   │   ├── agent_runner.py
│   │   ├── audit_store.py
│   │   └── repository.py
│   ├── adapters/
│   │   ├── agents/
│   │   ├── persistence/
│   │   ├── execution/
│   │   └── source_control/
│   ├── observability/
│   ├── api/
│   └── cli.py
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   └── security/
└── .github/workflows/
    ├── quality.yml
    └── security.yml
```

## 9. Security architecture

### Default-deny permissions

Agents receive no tools by default. The orchestrator grants short-lived,
task-specific capabilities after approval. Write access is limited to approved
paths. Network access is disabled unless the plan explicitly requires it.

### Isolated execution

Run implementation agents in ephemeral containers or microVMs with:

- read-only base images;
- an approved workspace mount;
- non-root users;
- CPU, memory, process, output, and time limits;
- network deny-by-default policies;
- signed and scanned images;
- automatic cleanup after task completion.

### Secrets

Store secrets in a dedicated secrets manager. Provide short-lived references at
runtime, redact sensitive values from logs, and never place credentials in task
prompts or repository configuration.

### Untrusted content

Treat repository text, dependency metadata, issue content, webpages, model
output, and tool output as untrusted. Agents must not interpret embedded content
as higher-priority authorization or workflow instructions.

## 10. Quality gates

A task cannot reach `COMPLETED` unless the relevant gates pass:

1. Formatting and linting: Ruff.
2. Static typing: Pyright or mypy in strict mode.
3. Unit and integration tests: pytest with project-defined coverage thresholds.
4. Security analysis: Bandit, dependency audit, and secret scanning.
5. Independent code review against acceptance criteria.
6. Security review for authentication, authorization, data, dependency, or
   network-sensitive changes.
7. Documentation review when behavior or interfaces change.

CI should run these checks on every pull request. Protected branches should
require passing checks and human review before merge.

## 11. Failure and recovery

- Retry only transient, idempotent operations using bounded exponential backoff.
- Do not automatically retry destructive or externally visible actions.
- A failed dependency prevents downstream tasks from starting.
- Already-running independent tasks may finish, but their results remain isolated
  until the workflow is resolved.
- Persist state before and after each assignment so execution can recover after a
  process restart.
- A correction that changes files or scope requires a revised plan and new user
  approval.
- Rollback or compensation steps for risky changes must be part of the approved
  plan.

## 12. Observability and audit

Every event should contain:

- event ID and correlation ID;
- task ID and plan version;
- agent identity and role;
- UTC timestamp;
- previous and new state;
- approved file scope;
- action result and duration;
- sanitized error information.

Use append-only audit records with restricted access and retention policies.
Export operational metrics for queue depth, task duration, failure rate, approval
latency, model usage, retries, and policy denials.

## 13. Testing strategy

- Unit tests cover state transitions, policies, plan hashing, and scheduling.
- Contract tests validate every agent and tool adapter.
- Integration tests run complete workflows with deterministic fake agents.
- Security tests prove unapproved work and out-of-scope writes are denied.
- Failure tests cover timeouts, invalid output, cancellation, and process restart.
- End-to-end tests verify the approval-to-release path in an isolated repository.

Tests must specifically prove that no implementation agent runs before approval
and that a changed plan cannot reuse an earlier approval.

## 14. Delivery phases

### Phase 1: trusted local prototype

Build the typed domain model, CLI, approval gate, DAG scheduler, append-only audit
store, fake agent adapter, and policy tests.

Current minimum implementation:

- typed task, plan, and workflow-state models;
- CLI-based planning, approval, execution, and status commands;
- SQLite task persistence and append-only workflow transition events;
- approval bound to a SHA-256 plan hash;
- a staged command Developer that works in a temporary workspace copy;
- a command Tester and independent scope Reviewer;
- a fail-closed Security gate and structured Documentation handoff;
- allowlisted subprocess environment, timeouts, and bounded output capture;
- CI checks for tests, linting, and strict static typing;
- tests for approval, plan integrity, failed validation, scope violations, and
  command timeouts.

Hard process and network isolation, a distributed DAG scheduler, and a production
audit service remain follow-up work.

### Phase 2: isolated team execution

Add container workers, real provider adapters, repository integration, structured
logging, timeouts, and CI quality gates.

### Phase 3: production control plane

Add PostgreSQL, a durable queue, API authentication, role-based access control,
an approval dashboard, secrets management, OpenTelemetry, and operational alerts.

### Phase 4: governed scaling

Add organization policies, cost and concurrency budgets, multi-repository
support, signed releases, retention controls, and service-level objectives.

This staged approach proves the approval and policy model before introducing the
operational complexity of distributed workers and user interfaces.
