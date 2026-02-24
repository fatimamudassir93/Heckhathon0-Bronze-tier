import time
import json
import re
import shutil
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from datetime import datetime, timezone

# ── Paths ────────────────────────────────────────────────────────────────────
VAULT = Path(__file__).parent
INBOX = VAULT / "Inbox"
NEEDS = VAULT / "Needs_Action"
DONE = VAULT / "Done"
LOGS = VAULT / "Logs"
DASHBOARD = VAULT / "Dashboard.md"
ENV_FILE = VAULT / ".env"

HITL_THRESHOLD = 10.0
PRIORITY_ORDER = {"urgent": 0, "invoice": 1, "normal": 2, "low": 3}


# ── Helpers ──────────────────────────────────────────────────────────────────

def load_env():
    """Load .env as a dict."""
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def is_dry_run():
    return load_env().get("DRY_RUN", "false").lower() == "true"


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def now_stamp():
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def parse_frontmatter(text):
    """Extract YAML-style frontmatter as a simple dict."""
    match = re.match(r"^---\s*\n(.*?)\n---", text, re.DOTALL)
    if not match:
        return {}
    fm = {}
    for line in match.group(1).splitlines():
        line = line.strip()
        if ":" in line and not line.startswith("-"):
            key, val = line.split(":", 1)
            val = val.strip().strip('"').strip("'")
            # Try to parse numbers
            try:
                val = float(val)
                if val == int(val):
                    val = int(val)
            except (ValueError, TypeError):
                pass
            fm[key.strip()] = val
    return fm


def write_log(task_name, task_type, action, status, hitl=False):
    """Write a JSON log entry to Logs/."""
    LOGS.mkdir(exist_ok=True)
    entry = {
        "timestamp": now_iso(),
        "task": task_name,
        "type": task_type,
        "action_taken": action,
        "status": status,
        "hitl_required": hitl,
    }
    log_path = LOGS / f"{now_stamp()}_{Path(task_name).stem}.json"
    log_path.write_text(json.dumps(entry, indent=2), encoding="utf-8")
    print(f"  [LOG] {log_path.name} -> {status}")
    return entry


def update_dashboard(recent_action=None):
    """Rewrite Dashboard.md with current metrics."""
    pending = list(NEEDS.glob("*.md"))
    done_files = list(DONE.glob("*.md"))
    log_files = sorted(LOGS.glob("*.json"), reverse=True)

    # Collect recent actions from last 5 logs
    recent_actions = []
    for lf in log_files[:5]:
        try:
            data = json.loads(lf.read_text(encoding="utf-8"))
            recent_actions.append(
                f"{data.get('task', '?')}: {data.get('action_taken', '?')} ({data.get('status', '?')})"
            )
        except (json.JSONDecodeError, KeyError):
            continue

    # Detect alerts
    alerts = []
    for lf in log_files[:20]:
        try:
            data = json.loads(lf.read_text(encoding="utf-8"))
            if data.get("status") in ("failed", "escalated"):
                alerts.append(data.get("task", "unknown"))
        except (json.JSONDecodeError, KeyError):
            continue

    alert_str = ", ".join(alerts[:3]) if alerts else "None"
    pending_count = len(pending)
    processed_count = len(done_files)

    # Build recent actions list
    if recent_actions:
        actions_md = "\n".join(f"- {a}" for a in recent_actions)
    else:
        actions_md = "- None yet."

    # Build mini briefing
    if pending_count == 0 and not alerts:
        briefing = "All clear — no pending tasks."
    elif alerts:
        briefing = f"{len(alerts)} alert(s) need attention."
    else:
        briefing = f"{pending_count} task(s) awaiting processing."

    # Frontmatter
    ra_json = json.dumps(recent_actions)

    content = f"""---
last_updated: {now_iso()}
pending: {pending_count}
recent_actions: {ra_json}
mini_briefing: "{briefing}"
---
# Dashboard

## Pending Tasks: [[Needs_Action]]

## Recent Actions
{actions_md}

## Mini CEO Briefing

| Metric          | Status |
|-----------------|--------|
| Tasks Processed | {processed_count} |
| Pending         | {pending_count} |
| Alerts          | {alert_str} |
"""
    DASHBOARD.write_text(content, encoding="utf-8")
    print(f"  [DASHBOARD] updated — pending={pending_count}, processed={processed_count}")


# ── Inbox Triage ─────────────────────────────────────────────────────────────

class InboxHandler(FileSystemEventHandler):
    """Watch Inbox/ — triage new files into Needs_Action/."""

    def on_created(self, event):
        if event.is_directory:
            return

        src = Path(event.src_path)
        # Small delay to let file writing finish
        time.sleep(0.3)

        if not src.exists():
            return

        # If it's already a .md with frontmatter, move directly
        if src.suffix == ".md":
            dest = NEEDS / src.name
            # Avoid name collisions
            if dest.exists():
                dest = NEEDS / f"{src.stem}_{now_stamp()}.md"
            shutil.move(str(src), str(dest))
            print(f"[INBOX] Triaged: {src.name} -> Needs_Action/{dest.name}")
        else:
            # Wrap non-md files into a task .md
            timestamp = now_stamp()
            task_name = f"FILE_{timestamp}.md"
            task_path = NEEDS / task_name

            content = f"""---
type: review
priority: normal
source: {src.name}
created: {now_iso()}
status: new
---
# Task: Review File

File detected in Inbox: **{src.name}**

Action required: Review and process.
"""
            task_path.write_text(content, encoding="utf-8")
            src.unlink()  # Remove original from Inbox
            print(f"[INBOX] Wrapped: {src.name} -> Needs_Action/{task_name}")

        write_log(src.name, "triage", f"Triaged from Inbox", "completed")
        update_dashboard()


# ── Needs_Action Processor ───────────────────────────────────────────────────

class NeedsActionHandler(FileSystemEventHandler):
    """Watch Needs_Action/ — process tasks per SKILL rules."""

    def on_created(self, event):
        if event.is_directory:
            return

        src = Path(event.src_path)
        if src.suffix != ".md":
            return

        time.sleep(0.5)  # Let file finish writing

        if not src.exists():
            return

        process_task(src)


def get_priority_key(fm):
    """Return sort key: lower = higher priority."""
    p = str(fm.get("priority", "normal")).lower()
    t = str(fm.get("type", "")).lower()
    # Urgent always first
    if p == "urgent":
        return 0
    # Invoices second
    if t == "invoice":
        return 1
    return PRIORITY_ORDER.get(p, 2)


def process_task(task_path):
    """Process a single task file from Needs_Action/."""
    dry = is_dry_run()
    prefix = "[DRY-RUN] " if dry else ""

    try:
        text = task_path.read_text(encoding="utf-8")
    except Exception as e:
        print(f"[ERROR] Cannot read {task_path.name}: {e}")
        error_dest = NEEDS / f"{task_path.stem}_ERROR.md"
        task_path.rename(error_dest)
        write_log(task_path.name, "unknown", f"Read error: {e}", "failed")
        update_dashboard()
        return

    fm = parse_frontmatter(text)
    task_type = str(fm.get("type", "general")).lower()
    priority = str(fm.get("priority", "normal")).lower()
    amount = fm.get("amount", 0)

    print(f"\n[PROCESS] {prefix}{task_path.name}")
    print(f"  type={task_type}  priority={priority}  amount={amount}")

    # ── HITL Gate ──
    if isinstance(amount, (int, float)) and amount > HITL_THRESHOLD:
        print(f"  [HITL] Amount ${amount} exceeds ${HITL_THRESHOLD} — requires human approval!")
        print(f"  >> Awaiting approval. Type 'approve {task_path.name}' or 'deny {task_path.name}'")
        write_log(task_path.name, task_type, f"HITL required: amount=${amount}", "escalated", hitl=True)
        update_dashboard()
        return  # Leave in Needs_Action for human review

    # ── Execute ──
    action = f"Processed {task_type} task"
    if task_type == "invoice":
        action = f"Processed invoice" + (f" for ${amount}" if amount else "")
    elif task_type == "email":
        action = "Drafted email response (awaiting send approval)"
    elif task_type == "reminder":
        action = "Reminder acknowledged and logged"
    elif task_type == "review":
        action = "File reviewed and archived"

    if dry:
        print(f"  {prefix}Would execute: {action}")
        write_log(task_path.name, task_type, f"[DRY-RUN] {action}", "completed")
        update_dashboard()
        return

    # ── Move to Done ──
    DONE.mkdir(exist_ok=True)
    done_dest = DONE / task_path.name
    if done_dest.exists():
        done_dest = DONE / f"{task_path.stem}_{now_stamp()}.md"
    shutil.move(str(task_path), str(done_dest))
    print(f"  [DONE] {task_path.name} -> Done/{done_dest.name}")

    write_log(task_path.name, task_type, action, "completed")
    update_dashboard()


def process_all_pending():
    """Process all existing files in Needs_Action/ on startup, sorted by priority."""
    tasks = list(NEEDS.glob("*.md"))
    if not tasks:
        print("[STARTUP] Needs_Action/ is empty.")
        return

    # Sort by priority
    task_data = []
    for t in tasks:
        try:
            text = t.read_text(encoding="utf-8")
            fm = parse_frontmatter(text)
            task_data.append((get_priority_key(fm), t))
        except Exception:
            task_data.append((99, t))

    task_data.sort(key=lambda x: x[0])

    print(f"[STARTUP] Processing {len(task_data)} pending task(s)...")
    for _, task_path in task_data:
        process_task(task_path)


# ── HITL Approval (interactive) ──────────────────────────────────────────────

def handle_hitl_command(cmd):
    """Handle 'approve <file>' or 'deny <file>' commands."""
    parts = cmd.strip().split(maxsplit=1)
    if len(parts) != 2:
        return False

    action, filename = parts
    action = action.lower()
    task_path = NEEDS / filename

    if not task_path.exists():
        print(f"  [HITL] File not found: {filename}")
        return True

    if action == "approve":
        print(f"  [HITL] Approved: {filename}")
        text = task_path.read_text(encoding="utf-8")
        fm = parse_frontmatter(text)
        task_type = str(fm.get("type", "general")).lower()
        amount = fm.get("amount", 0)

        done_dest = DONE / task_path.name
        if done_dest.exists():
            done_dest = DONE / f"{task_path.stem}_{now_stamp()}.md"
        shutil.move(str(task_path), str(done_dest))

        write_log(filename, task_type, f"HITL approved — processed ${amount}", "completed", hitl=True)
        update_dashboard()
        return True

    elif action == "deny":
        print(f"  [HITL] Denied: {filename}")
        text = task_path.read_text(encoding="utf-8")
        fm = parse_frontmatter(text)
        task_type = str(fm.get("type", "general")).lower()

        done_dest = DONE / f"{task_path.stem}_DENIED.md"
        shutil.move(str(task_path), str(done_dest))

        write_log(filename, task_type, "HITL denied by human", "failed", hitl=True)
        update_dashboard()
        return True

    return False


# ── Main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Ensure directories exist
    for d in [INBOX, NEEDS, DONE, LOGS]:
        d.mkdir(exist_ok=True)

    print("=" * 50)
    print("  AI Employee — File Watcher")
    print(f"  Vault: {VAULT}")
    print(f"  DRY_RUN: {is_dry_run()}")
    print("=" * 50)

    # Process any tasks already sitting in Needs_Action/
    process_all_pending()
    update_dashboard()

    # Start watchers
    inbox_handler = InboxHandler()
    needs_handler = NeedsActionHandler()

    observer = Observer()
    observer.schedule(inbox_handler, str(INBOX), recursive=False)
    observer.schedule(needs_handler, str(NEEDS), recursive=False)
    observer.start()

    print("\n[WATCHING] Inbox/ and Needs_Action/")
    print("[COMMANDS] Type 'approve <file>' or 'deny <file>' for HITL tasks")
    print("[COMMANDS] Type 'status' for a quick summary, 'quit' to exit\n")

    try:
        while True:
            cmd = input("> ").strip()
            if not cmd:
                continue
            if cmd.lower() == "quit":
                break
            if cmd.lower() == "status":
                pending = len(list(NEEDS.glob("*.md")))
                done = len(list(DONE.glob("*.md")))
                print(f"  Pending: {pending} | Done: {done} | DRY_RUN: {is_dry_run()}")
                continue
            if cmd.lower() == "refresh":
                process_all_pending()
                update_dashboard()
                continue
            if not handle_hitl_command(cmd):
                print("  Unknown command. Try: approve <file>, deny <file>, status, refresh, quit")
    except KeyboardInterrupt:
        pass

    observer.stop()
    observer.join()
    print("\n[STOPPED] File watcher shut down.")
