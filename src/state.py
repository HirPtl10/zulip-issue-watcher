"""Persistent snapshots and meaningful change detection."""
import json
from pathlib import Path

STATE_VERSION = 1

def issue_snapshot(issue, status=None):
    labels = sorted(x["name"].lower() for x in issue.get("labels", []))
    assignees = sorted(x["login"] for x in issue.get("assignees", []))
    return {"number": issue["number"], "title": issue.get("title", ""), "url": issue.get("html_url", ""), "updated_at": issue.get("updated_at", ""), "labels": labels, "assignees": assignees, "status": status}

def load_state(path):
    path = Path(path)
    if not path.exists(): return {"version": STATE_VERSION, "initialized": False, "issues": {}, "notified": []}
    try:
        data = json.loads(path.read_text())
        issues = data.get("issues", {})
        return {"version": STATE_VERSION, "initialized": data.get("initialized", bool(issues)), "issues": issues, "notified": data.get("notified", [])}
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Could not read state file {path}: {exc}") from exc

def save_state(path, state):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)

def initialize_baseline(state, current):
    state = dict(state)
    state.update({"initialized": True, "issues": current})
    return state

def compare_issues(previous, current):
    """Return meaningful events. Current issue values must be snapshots."""
    events = []
    for number, new in current.items():
        old = previous.get(str(number)) or previous.get(number)
        if old is None:
            events.append({"type": "new_issue", "number": number, "issue": new})
            continue
        old_labels, new_labels = set(old.get("labels", [])), set(new.get("labels", []))
        old_assignees, new_assignees = set(old.get("assignees", [])), set(new.get("assignees", []))
        if "help wanted" not in old_labels and "help wanted" in new_labels:
            events.append({"type": "newly_labelled_help_wanted", "number": number, "issue": new})
        if "in progress" in old_labels and "in progress" not in new_labels:
            events.append({"type": "in_progress_removed", "number": number, "issue": new})
        if old_assignees and not new_assignees:
            events.append({"type": "assignee_removed", "number": number, "issue": new})
        if old.get("status") != new.get("status"):
            events.append({"type": "status_changed", "number": number, "issue": new, "from": old.get("status"), "to": new.get("status")})
        if old_labels != new_labels:
            events.append({"type": "labels_changed", "number": number, "issue": new})
        if old.get("status") != "available" and new.get("status") == "available":
            events.append({"type": "became_available", "number": number, "issue": new})
    return events

def event_key(event):
    issue = event.get("issue", {})
    transition = f":{event.get('from', '')}->{event.get('to', '')}" if event.get("type") == "status_changed" else ""
    # updated_at distinguishes a later repeat of the same transition.
    return f"{event['type']}:{event['number']}{transition}:{issue.get('updated_at', '')}"

def unseen_events(events, notified):
    return [event for event in events if event_key(event) not in set(notified)]

def notifiable_events(events):
    """Only emit changes that identify a currently actionable issue."""
    useful = {"new_issue", "newly_labelled_help_wanted", "in_progress_removed", "assignee_removed", "became_available", "status_changed", "labels_changed"}
    return [event for event in events if event["type"] in useful and event["issue"].get("status") == "available"]
