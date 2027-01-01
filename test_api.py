
import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock
from src.filters import classify_issue, analyze_issues
from src.github_api import GitHubClient
from src.state import compare_issues, unseen_events, event_key, issue_snapshot, load_state, save_state, initialize_baseline, notifiable_events

def issue(number, labels=(), assignees=()):
    return {"number": number, "title": f"Issue {number}", "labels": [{"name": x} for x in labels], "assignees": [{"login": x} for x in assignees], "updated_at": "2025-01-01T00:00:00Z", "html_url": "https://example.test"}

class WatcherTests(unittest.TestCase):
    def test_unassigned_without_in_progress_is_available(self):
        self.assertEqual(classify_issue(issue(1, ("help wanted",))), "available")

    def test_assigned_without_in_progress_is_assigned(self):
        self.assertEqual(classify_issue(issue(2, ("help wanted",), ("dev",))), "assigned")

    def test_unassigned_with_in_progress_is_in_progress(self):
        self.assertEqual(classify_issue(issue(3, ("help wanted", "in progress"))), "in progress")

    def test_difficult_is_difficult(self):
        self.assertEqual(classify_issue(issue(4, ("help wanted", "difficult"))), "difficult")

    def test_multiple_non_state_labels_do_not_change_category(self):
        self.assertEqual(classify_issue(issue(5, ("help wanted", "bug", "area: api"))), "available")

    def test_in_progress_precedes_difficult(self):
        self.assertEqual(classify_issue(issue(6, ("in progress", "difficult"))), "in progress")

    def test_ranking(self):
        result = analyze_issues([issue(1), issue(2, ("good first issue",))])
        self.assertEqual(result[0]["issue"]["number"], 2)

    def test_deduplicates_and_excludes_pull_requests(self):
        client = GitHubClient(session=Mock())
        client.get = Mock(return_value=[issue(1), {**issue(2), "pull_request": {}}, issue(1)])
        self.assertEqual([x["number"] for x in client.list_help_wanted_issues()], [1])

    def test_state_detects_meaningful_changes(self):
        old = {"1": {"labels": ["help wanted", "in progress"], "assignees": ["dev"], "status": "in progress"}}
        new_issue = issue(1, ("help wanted",), ())
        new = {"1": issue_snapshot(new_issue, "available")}
        events = compare_issues(old, new)
        self.assertEqual({x["type"] for x in events}, {"in_progress_removed", "assignee_removed", "status_changed", "labels_changed", "became_available"})

    def test_state_detects_new_issue_and_new_help_wanted_label(self):
        new = {"2": issue_snapshot(issue(2, ("help wanted",)), "available")}
        self.assertEqual(compare_issues({}, new)[0]["type"], "new_issue")
        old = {"2": issue_snapshot(issue(2, ("bug",)), "available")}
        self.assertEqual(compare_issues(old, new)[0]["type"], "newly_labelled_help_wanted")

    def test_notification_deduplication(self):
        events = [{"type": "became_available", "number": 7}, {"type": "labels_changed", "number": 7}]
        self.assertEqual(len(unseen_events(events, [event_key(events[0])])), 1)

    def test_repeated_transition_gets_new_key_when_updated(self):
        first = {"type": "status_changed", "number": 8, "from": "assigned", "to": "available", "issue": {"updated_at": "2025-01-01T00:00:00Z"}}
        second = {"type": "status_changed", "number": 8, "from": "assigned", "to": "available", "issue": {"updated_at": "2025-02-01T00:00:00Z"}}
        self.assertNotEqual(event_key(first), event_key(second))

    def test_missing_state_initializes_and_round_trips(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            self.assertEqual(load_state(path)["issues"], {})
            save_state(path, {"version": 1, "issues": {"1": {"status": "available"}}, "notified": ["x"]})
            self.assertEqual(load_state(path)["notified"], ["x"])

    def test_first_run_baseline_does_not_create_events_for_existing_issues(self):
        current = {str(n): issue_snapshot(issue(n, ("help wanted", "in progress")), "in progress") for n in range(1, 54)}
        baseline = initialize_baseline(load_state(Path("/path/that/does/not/exist")), current)
        self.assertTrue(baseline["initialized"])
        self.assertEqual(len(notifiable_events(compare_issues(baseline["issues"], current))), 0)

    def test_transient_500_retries_and_succeeds(self):
        session = Mock(); session.headers = {}
        client = GitHubClient(token="token", session=session)
        failed = Mock(status_code=500, text="temporary GitHub failure")
        failed.raise_for_status.side_effect = __import__("requests").HTTPError(response=failed)
        success = Mock(status_code=201)
        success.json.return_value = {"number": 1}
        client.session.post.side_effect = [failed, success]
        import src.github_api as api
        original_sleep = api.time.sleep
        api.time.sleep = lambda _: None
        try:
            self.assertEqual(client.create_issue("owner", "repo", "title", "body")["number"], 1)
        finally:
            api.time.sleep = original_sleep
        self.assertEqual(client.session.post.call_count, 2)

    def test_permanent_http_error_is_not_retried(self):
        session = Mock(); session.headers = {}
        client = GitHubClient(token="token", session=session)
        failed = Mock(status_code=403, text="permission denied")
        failed.raise_for_status.side_effect = __import__("requests").HTTPError(response=failed)
        client.session.post.return_value = failed
        with self.assertRaisesRegex(Exception, "status=403"):
            client.create_issue("owner", "repo", "title", "body")
        self.assertEqual(client.session.post.call_count, 1)

if __name__ == "__main__": unittest.main()
