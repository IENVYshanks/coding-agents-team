# Coding Agents Team

A minimum working foundation for coordinating specialized coding agents through
a controlled, reviewable software-delivery workflow.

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

## Minimum team

The first version contains four roles:

- **Orchestrator** controls state and blocks unapproved implementation.
- **Planner** turns an objective and file list into a bounded plan.
- **Developer** implements the approved plan. The included adapter is a safe dry
  run so the workflow can be proven before connecting a real coding agent.
- **Reviewer** verifies that the reported changes remain within the approved file
  scope.

Task state is stored as JSON under `.coding-team/tasks`. Approval is bound to a
SHA-256 hash of the plan, so a changed plan cannot reuse an earlier approval.

## Run it

Python 3.12 or newer is required.

```powershell
python -m pip install -e .
coding-team plan --objective "Add a health endpoint" --files src/health.py tests/test_health.py
coding-team approve <TASK_ID> --by "Project owner"
coding-team run <TASK_ID>
coding-team status <TASK_ID>
```

The `plan` command does not implement anything. The `run` command fails unless
the exact plan has been approved.

## Verify it

```powershell
python -m unittest discover -s tests -v
```

After this minimum workflow is validated, the next step is to replace the dry-run
developer with a sandboxed coding-agent adapter, then add the Test, Security,
Documentation, and Release roles described in the architecture.

