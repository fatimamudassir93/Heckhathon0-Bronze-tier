---
skill_name: process_needs_action
trigger: "When files appear in Needs_Action/"
input: "Needs_Action/*.md"
output: "Done/, Logs/, Dashboard.md"
requires_hitl: conditional
---
# Skill: Process Needs Action

## Purpose
Scan `Needs_Action/` for task files, execute them according to Company Handbook rules, move completed tasks to `Done/`, log results, and update the Dashboard.

## Steps

1. **Scan** `Needs_Action/` for `.md` files.
2. **Parse** each file's YAML frontmatter for:
   - `type` (invoice, email, reminder, etc.)
   - `priority` (urgent, normal, low)
   - `amount` (if financial)
3. **Sort** by priority: urgent first, then invoices, then FIFO.
4. **For each task**:
   - If `amount > 10`: **STOP** and request human approval (HITL).
   - Otherwise: execute the described action.
5. **On completion**:
   - Move the task file from `Needs_Action/` to `Done/`.
   - Write a JSON log entry to `Logs/YYYY-MM-DD_HH-MM-SS_<task>.json`.
   - Update `Dashboard.md` frontmatter (`pending`, `recent_actions`, `last_updated`).

## Log Format

```json
{
  "timestamp": "ISO-8601",
  "task": "filename",
  "type": "invoice|email|reminder",
  "action_taken": "description",
  "status": "completed|escalated|failed",
  "hitl_required": false
}
```

## Error Handling
- If a task file is malformed, move it to `Needs_Action/` with a `_ERROR` suffix and log the issue.
- Never silently fail — always log.
