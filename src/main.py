import argparse, os
from src.github_api import GitHubClient, GitHubAPIError
from src.filters import analyze_issues
from src.state import load_state, save_state, issue_snapshot, compare_issues, unseen_events, notifiable_events, event_key, initialize_baseline


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--notify", action="store_true", help="reserved for notification mode")
    parser.add_argument("--state-file", default=os.getenv("WATCHER_STATE_FILE", ".watcher-state.json"))
    args = parser.parse_args()
    try:
        client = GitHubClient(os.getenv("GITHUB_TOKEN"))
        analyses = analyze_issues(client.list_help_wanted_issues())
        previous = load_state(args.state_file)
        current = {str(x["issue"]["number"]): issue_snapshot(x["issue"], x["status"]) for x in analyses}
        if not previous["initialized"]:
            previous = initialize_baseline(previous, current)
            save_state(args.state_file, previous)
            print("Initialized historical baseline; no notifications sent for existing issues.")
            return
        events = compare_issues(previous["issues"], current)
        pending = unseen_events(notifiable_events(events), previous["notified"])
        print(f"Meaningful changes since last run: {len(pending)}")
        counts = {s: sum(x["status"] == s for x in analyses) for s in ("available", "assigned", "in progress", "difficult")}
        print(f"Fetched {len(analyses)} open help wanted issues: " + ", ".join(f"{k}={v}" for k,v in counts.items()))
        print("\nPromising opportunities:")
        for item in [x for x in analyses if x["score"] > 0][:20]:
            issue = item["issue"]
            print(f"[{item['score']}] #{issue['number']} {issue['title']}\n  {issue['html_url']}\n  Why: {item['reason']}")
        if args.notify:
            repository = os.getenv("GITHUB_REPOSITORY", "")
            if "/" not in repository: raise SystemExit("GITHUB_REPOSITORY must be set as owner/repository for --notify")
            owner, repo = repository.split("/", 1)
            for event in pending:
                issue = event["issue"]
                marker = f"Zulip watcher change {event_key(event)}"
                body = f"Original issue: {issue['url']}\n\nTitle: {issue['title']}\nChange: {event['type']}\nLabels: {', '.join(issue['labels'])}\nAssignees: {', '.join(issue['assignees']) or 'none'}\n\nReview notification only; no Zulip issue was claimed, assigned, or commented on."
                client.create_issue(owner, repo, marker, body)
                previous["notified"].append(event_key(event))
                # Make successful notifications durable immediately. If a later
                # notification fails, this key will not be duplicated on retry.
                save_state(args.state_file, previous)
        previous["issues"] = current
        previous["initialized"] = True
        save_state(args.state_file, previous)
    except (GitHubAPIError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
