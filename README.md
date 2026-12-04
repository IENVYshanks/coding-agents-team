# Coding Agents Team

An approval-gated coding team that stages implementation in a temporary workspace,
executes validation commands, and requires independent review before completion.

The team separates planning, architecture, implementation, testing, security,
review, and documentation responsibilities. The orchestrator coordinates work,
but the user remains the final authority: agents must present their plan, name
the files they will change, and receive approval before implementation.

## Core principles

- Human approval before implementation.
- Clear ownership and separation of duties.
- Least-privilege access for every agent.
- Small, reviewable, and traceable changes.
- Automated quality and security gates.
- Provider-independent agent interfaces.
- Durable task history and structured audit events.

See [docs/architecture.md](docs/architecture.md) for the complete architecture,
recommended technology stack, workflow, repository structure, and production
standards.

## Current team

The current version contains five roles:

- **Orchestrator** controls state and blocks unapproved implementation.
- **Planner** turns an objective and file list into a bounded plan.
- **Developer** runs a configured coding command in a temporary workspace copy.
- **Tester** runs configured validation commands after implementation.
- **Reviewer** requires successful tests and verifies the approved file scope.

Task state and append-only transitions are stored in SQLite at
`.coding-team/state.db`. Approval is bound to a SHA-256 plan hash, so a changed
plan cannot reuse an earlier approval.

## Run it

Python 3.12 or newer is required.

```powershell
python -m pip install -e .
coding-team plan --objective "Add a health endpoint" --files src/health.py tests/test_health.py
coding-team approve <TASK_ID> --by "Project owner"
coding-team run <TASK_ID>
coding-team status <TASK_ID>
```

The `plan` command does not implement anything. Configure
`execution.developer_command` in `config/team.toml` before real execution. The
command receives JSON on standard input containing the objective and approved
files. It runs in a temporary workspace, and only approved changed files are
copied back after success.

To verify the workflow without executing a configured coding command:

```powershell
coding-team run <TASK_ID> --dry-run
```

Out-of-scope changes, deletions, timeouts, failed tests, and concurrent live-file
changes fail closed.

## Free local AI adapter

The default Developer uses OpenCode with Ollama and `qwen2.5-coder:7b`:

```powershell
npm.cmd install --global @opencode/cli
ollama pull qwen2.5-coder:7b
```

OpenCode runs non-interactively in the staged repository. The project
`opencode.jsonc` allows reads and edits there while denying shell commands, web
access, sub-agents, and external directories. The outer orchestrator copies back
only files explicitly approved in the plan.

On Windows, the adapter invokes `opencode.cmd` because PowerShell may block npm's
script shim. Change the model argument in `config/team.toml` to use another local
Ollama model.

## Verify it

```powershell
python -m unittest discover -s tests -v
```

The temporary workspace controls which changes are copied back, but it is not an
OS security sandbox. Production deployments should run the Developer in an
ephemeral container or microVM with filesystem and network access denied by
default. Security and Documentation agents are the next team additions.

