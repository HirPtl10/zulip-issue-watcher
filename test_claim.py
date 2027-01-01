import unittest
from unittest.mock import Mock

from src.claim import CLAIM_BODY, claim_issue, confirmation_accepted, validate_claim
from src.github_api import GitHubAPIError

def issue(labels=("help wanted",), assignees=(), state="open"):
    return {"number": 42, "state": state, "labels": [{"name": x} for x in labels], "assignees": [{"login": x} for x in assignees], "html_url": "https://github.com/zulip/zulip/issues/42"}

class ClaimTests(unittest.TestCase):
    def test_confirmation_declined(self):
        self.assertFalse(confirmation_accepted("no"))

    def test_closed_issue_rejected(self):
        self.assertFalse(validate_claim(issue(state="closed"))[0])

    def test_missing_help_wanted_rejected(self):
        self.assertFalse(validate_claim(issue(labels=()))[0])

    def test_in_progress_rejected(self):
        self.assertFalse(validate_claim(issue(labels=("help wanted", "in progress")))[0])

    def test_assigned_issue_rejected(self):
        self.assertFalse(validate_claim(issue(assignees=("someone",)))[0])

    def test_successful_claim(self):
        client = Mock()
        client.get_issue.return_value = issue()
        client.list_comments.return_value = []
        client.create_comment.return_value = {"id": 1}
        result = claim_issue(client, 42)
        self.assertTrue(result["posted"])
        client.create_comment.assert_called_once_with("zulip", "zulip", 42, CLAIM_BODY)

    def test_api_failure_is_not_reported_as_success(self):
        client = Mock()
        client.get_issue.side_effect = GitHubAPIError("rate limited")
        with self.assertRaises(GitHubAPIError):
            claim_issue(client, 42)

    def test_comment_api_failure_is_not_reported_as_success(self):
        client = Mock()
        client.get_issue.return_value = issue()
        client.list_comments.return_value = []
        client.create_comment.side_effect = GitHubAPIError("permission denied")
        with self.assertRaises(GitHubAPIError):
            claim_issue(client, 42)

    def test_duplicate_claim_comment_is_not_posted(self):
        client = Mock()
        client.get_issue.return_value = issue()
        client.list_comments.return_value = [{"body": " @zulipbot claim\n"}]
        result = claim_issue(client, 42)
        self.assertFalse(result["posted"])
        self.assertTrue(result["duplicate"])
        client.create_comment.assert_not_called()

if __name__ == "__main__":
    unittest.main()
