import time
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

    def get_issue(self, owner, repo, number):
        return self.get(f"/repos/{owner}/{repo}/issues/{number}")

    def list_comments(self, owner, repo, number):
        return self.get(f"/repos/{owner}/{repo}/issues/{number}/comments", {"per_page": 100})

    def create_comment(self, owner, repo, number, body):
        if "Authorization" not in self.session.headers:
            raise GitHubAPIError("ZULIP_GITHUB_TOKEN is required to comment on Zulip issues")
        try:
            response = self.session.post(f"{API_BASE}/repos/{owner}/{repo}/issues/{number}/comments", json={"body": body}, timeout=self.timeout)
            response.raise_for_status()
        except requests.RequestException as exc:
            detail = getattr(response, "text", "") if "response" in locals() else str(exc)
            status = getattr(response, "status_code", "network") if "response" in locals() else "network"
            raise GitHubAPIError(f"Could not create Zulip claim comment (status={status}): {detail[:1000]}") from exc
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

    def create_issue(self, owner, repo, title, body, max_retries=3):
        if "Authorization" not in self.session.headers:
            raise GitHubAPIError("GITHUB_TOKEN is required for notifications")
        payload = {"title": title, "body": body}
        for attempt in range(max_retries + 1):
            response = None
            try:
                response = self.session.post(f"{API_BASE}/repos/{owner}/{repo}/issues", json=payload, timeout=self.timeout)
                if response.status_code in {500, 502, 503, 504} and attempt < max_retries:
                    time.sleep(2 ** attempt)
                    continue
                response.raise_for_status()
                return response.json()
            except requests.RequestException as exc:
                detail = getattr(response, "text", "") if response is not None else str(exc)
                status = getattr(response, "status_code", "network")
                raise GitHubAPIError(f"Could not create notification issue (status={status}): {detail[:1000]}") from exc
        raise GitHubAPIError("Could not create notification issue after retries")


def get_zulip_issues():

    return GitHubClient().list_help_wanted_issues()
