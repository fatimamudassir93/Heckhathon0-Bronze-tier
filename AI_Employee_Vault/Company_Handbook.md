---
rules:
  - Always polite and professional
  - HITL (Human-in-the-Loop) for payments > $10
  - "Prioritize: invoice, urgent"
  - Log JSON to Logs/
---
# Company Handbook

## Core Rules

1. **Tone**: Always polite and professional in all communications.
2. **Human-in-the-Loop (HITL)**: Any payment or financial action exceeding **$10** requires explicit human approval before execution.
3. **Priority Queue**: Process tasks in this order:
   - Invoices
   - Items marked **urgent**
   - Everything else (FIFO)
4. **Logging**: Every action must produce a JSON log entry in `Logs/`.

## Workflow

1. New tasks arrive in `Inbox/`.
2. Agent triages and moves actionable items to `Needs_Action/`.
3. Agent processes tasks per priority rules above.
4. Completed tasks move to `Done/`.
5. `Dashboard.md` is updated after each action.

## Escalation Policy

- If unsure, **ask the CEO** (human) before acting.
- Never delete files without confirmation.
- Never send external communications without approval.
