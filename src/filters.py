from datetime import datetime, timezone

def _labels(issue): return {x["name"].lower() for x in issue.get("labels", [])}

def classify_issue(issue, now=None):
    labels = _labels(issue)
    # Categories are intentionally exclusive. Activity state takes precedence
    # over difficulty, then assignment state is considered.
    if "in progress" in labels: return "in progress"
    if "difficult" in labels: return "difficult"
    return "assigned" if issue.get("assignees") else "available"

def score_opportunity(issue, now=None):
    labels, status = _labels(issue), classify_issue(issue, now)
    if status != "available": return 0, f"not currently available ({status})"
    score, reasons = 50, ["unassigned", "help wanted"]
    if "good first issue" in labels: score += 25; reasons.append("good first issue")
    if "easy" in labels: score += 10; reasons.append("easy label")
    if "documentation" in labels: score += 5; reasons.append("documentation-oriented")
    if now and issue.get("updated_at"):
        age = (now - datetime.fromisoformat(issue["updated_at"].replace("Z", "+00:00"))).days
        if age <= 30: score += 10; reasons.append("recently active")
        elif age > 180: reasons.append("needs activity check")
    return score, ", ".join(reasons)

def analyze_issues(issues, now=None):
    now = now or datetime.now(timezone.utc)
    result = []
    for issue in issues:
        status = classify_issue(issue, now); score, reason = score_opportunity(issue, now)
        result.append({"issue": issue, "status": status, "score": score, "reason": reason})
    return sorted(result, key=lambda x: (-x["score"], x["issue"]["number"]))

def filter_issues(issues):
    return [x["issue"] for x in analyze_issues(issues) if x["status"] == "available"]
