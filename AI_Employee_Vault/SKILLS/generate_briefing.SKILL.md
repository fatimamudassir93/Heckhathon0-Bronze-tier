---
skill_name: generate_briefing
trigger: "On demand or after batch processing completes"
input: "Done/, Logs/, Needs_Action/, Dashboard.md"
output: "Dashboard.md (updated), Logs/"
requires_hitl: false
---
# Skill: Generate Briefing

## Purpose
Compile a concise CEO briefing by scanning all vault folders, summarizing recent activity, flagging pending items, and updating `Dashboard.md` with a fresh snapshot.

## Steps

1. **Count pending tasks** in `Needs_Action/`.
2. **Count completed tasks** in `Done/` (total and last 24h).
3. **Scan `Logs/`** for the most recent 5 log entries:
   - Extract `task`, `action_taken`, `status`, `hitl_required`.
4. **Detect alerts**:
   - Any task with `status: failed` or `status: escalated`.
   - Any HITL request still awaiting approval.
   - Tasks sitting in `Needs_Action/` longer than 24h (stale).
5. **Build the briefing object**:
   ```yaml
   last_updated: <ISO-8601 now>
   pending: <count>
   recent_actions:
     - "<task>: <action_taken> (status)"
   mini_briefing: "<1-2 sentence summary>"
   ```
6. **Update `Dashboard.md`**:
   - Overwrite YAML frontmatter with new values.
   - Update the "Recent Actions" list (last 5).
   - Update the "Mini CEO Briefing" table with current metrics.
7. **Write a briefing log** to `Logs/YYYY-MM-DD_HH-MM-SS_briefing.json`.

## Briefing Log Format

```json
{
  "timestamp": "ISO-8601",
  "type": "briefing",
  "pending_count": 0,
  "completed_today": 0,
  "completed_total": 0,
  "alerts": [],
  "stale_tasks": [],
  "summary": "All clear — no pending tasks."
}
```

## Dashboard Table Output

| Metric            | Status       |
|-------------------|--------------|
| Tasks Processed   | <total>      |
| Pending           | <count>      |
| Completed (24h)   | <count>      |
| Alerts            | <count/None> |
| Stale Tasks       | <count/None> |

## Edge Cases
- If `Logs/` is empty, report "No activity yet."
- If `Done/` is empty, report 0 processed.
- Never fabricate metrics — only report what the files confirm.
