from typing import Any
import requests

API_BASE = "https://api.github.com"


class GitHubAPIError(RuntimeError):
    pass


class GitHubClient:
    def __init__(self, token=None, timeout=30, session=None):
        self.session = session or requests.Session()
        self.timeout = timeout
        self.session.headers.update({"Accept": "application/vnd.github+json", "User-Agent": "zulip-issue-watcher"})
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"

    def get(self, path, params=None):
        try:
            response = self.session.get(f"{API_BASE}{path}", params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise GitHubAPIError(f"GitHub request failed: {exc}") from exc
        if response.status_code == 403 and response.headers.get("X-RateLimit-Remaining") == "0":
            raise GitHubAPIError("GitHub API rate limit exceeded")
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise GitHubAPIError(f"GitHub API returned {response.status_code}: {response.text[:300]}") from exc
        return response.json()

    def list_help_wanted_issues(self, owner="zulip", repo="zulip"):
        issues = {}
        page = 1
        while True:
            batch = self.get(f"/repos/{owner}/{repo}/issues", {"state": "open", "labels": "help wanted", "per_page": 100, "page": page})
            if not batch:
                break
            for issue in batch:
                if "pull_request" not in issue:
                    issues[issue["number"]] = issue
            if len(batch) < 100:
                break
            page += 1
        return list(issues.values())

    def list_repository_issues(self, owner, repo):
        return self.get(f"/repos/{owner}/{repo}/issues", {"state": "open", "per_page": 100})

    def create_issue(self, owner, repo, title, body):
        if "Authorization" not in self.session.headers:
            raise GitHubAPIError("GITHUB_TOKEN is required for notifications")
        try:
            response = self.session.post(f"{API_BASE}/repos/{owner}/{repo}/issues", json={"title": title, "body": body}, timeout=self.timeout)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise GitHubAPIError(f"Could not create notification issue: {exc}") from exc
        return response.json()


def get_zulip_issues():

    return GitHubClient().list_help_wanted_issues()
