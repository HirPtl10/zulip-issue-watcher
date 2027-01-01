# Zulip Issue Watcher

A free Python watcher for open `help wanted` issues in `zulip/zulip`. It uses the GitHub REST API, prints ranked opportunities, detects meaningful changes, and can create review-only notification issues in the repository running the workflow.

It never claims, assigns, or comments on Zulip issues.

## Local setup

```sh
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python -m unittest -v
venv/bin/python -m src.main
```

Use `GITHUB_TOKEN` for authenticated API access. Use `--notify` only when `GITHUB_REPOSITORY=OWNER/REPOSITORY` and `GITHUB_TOKEN` can create issues there. The local snapshot defaults to `.watcher-state.json`; override it with `WATCHER_STATE_FILE` or `--state-file`.

## GitHub Actions

`.github/workflows/watcher.yml` runs every 15 minutes and can also be started manually. Enable Actions for the repository and ensure the workflow has permission to write repository contents and issues. The built-in `GITHUB_TOKEN` is used; no secret is needed for normal Actions execution.

State is stored as `.watcher-state.json` on a dedicated `watcher-state` branch. The workflow creates that branch on its first successful run, restores it before fetching, and pushes the updated snapshot after notifications succeed. Workflow concurrency is serialized so scheduled runs cannot race on state.

## Behavior and troubleshooting

The watcher uses the REST list endpoint with pagination, excludes pull requests, handles timeouts and rate limits, and refuses to save a snapshot when fetching fails. Notification keys include the event, issue number, transition, and GitHub `updated_at`; successful notifications are saved immediately so a later failure retries only unfinished events. A failed notification or state push fails the workflow visibly.

If the state branch is missing, the first run starts with an empty snapshot. If the token lacks permissions, the report still works without `--notify`, but notification creation or state persistence will fail clearly.
