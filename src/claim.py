"""Explicit, manually-triggered Zulip issue claiming."""
import argparse
import os

from src.github_api import GitHubAPIError, GitHubClient

OWNER = "zulip"
REPO = "zulip"
CLAIM_BODY = "@zulipbot claim"

def confirmation_accepted(value):
    return value == "yes"

def _label_names(issue):
    return {label["name"].lower() for label in issue.get("labels", [])}

def validate_claim(issue):
    if "pull_request" in issue:
        return False, "the target is a pull request, not an issue"
    if issue.get("state") != "open":
        return False, "the issue is not open"
    labels = _label_names(issue)
    if "help wanted" not in labels:
        return False, "the issue does not have the help wanted label"
    if "in progress" in labels:
        return False, "the issue already has the in progress label"
    if issue.get("assignees"):
        return False, "the issue is already assigned"
    return True, "eligible under Zulipbot claim rules"

def claim_issue(client, issue_number):
    issue = client.get_issue(OWNER, REPO, issue_number)
    eligible, reason = validate_claim(issue)
    url = issue.get("html_url", f"https://github.com/{OWNER}/{REPO}/issues/{issue_number}")
    if not eligible:
        return {"posted": False, "duplicate": False, "url": url, "message": reason}
    comments = client.list_comments(OWNER, REPO, issue_number)
    if any(comment.get("body", "").strip() == CLAIM_BODY for comment in comments):
        return {"posted": False, "duplicate": True, "url": url, "message": "an identical claim comment already exists"}
    client.create_comment(OWNER, REPO, issue_number, CLAIM_BODY)
    return {"posted": True, "duplicate": False, "url": url, "message": "claim comment posted successfully"}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--issue-number", required=True, type=int)
    parser.add_argument("--confirm-claim", required=True, choices=("yes", "no"))
    args = parser.parse_args()
    if not confirmation_accepted(args.confirm_claim):
        print("Claim declined; no comment was posted.")
        return
    try:
        result = claim_issue(GitHubClient(os.getenv("ZULIP_GITHUB_TOKEN")), args.issue_number)
        print(f"Issue URL: {result['url']}")
        print(f"Claim comment posted: {'yes' if result['posted'] else 'no'} ({result['message']})")
    except GitHubAPIError as exc:
        raise SystemExit(str(exc)) from exc

if __name__ == "__main__":
    main()
