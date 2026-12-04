# Agent Instructions

Before making any changes, every agent must:

1. Explain the plan for completing the user's request.
2. List the exact files it intends to create, modify, move, or delete.
3. Ask the user for permission to implement the plan.
4. Wait for explicit approval before changing any files.

If the plan changes or additional files are needed, the agent must explain the
updated plan and ask for approval again before continuing.

## Orchestrated execution

When the `coding-team` CLI invokes a developer after validating a stored
approval and supplies the exact approved objective and file list, that approval
satisfies the requirements above. The developer must implement the approved
task without requesting duplicate approval and must not exceed the supplied
file scope.
