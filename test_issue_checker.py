"""Offline tests for issue_checker.py. No real network calls are made."""

import io
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from email.message import Message
from types import SimpleNamespace
from unittest.mock import patch

import issue_checker


NOW = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
URL = "https://github.com/owner/repo/issues/1"
REPOSITORY = {"archived": False, "private": False}
ISSUE = {
    "number": 1,
    "title": "Fake issue",
    "state": "open",
    "assignees": [],
    "locked": False,
    "comments": 0,
}


def make_comment(login, days_ago, body, role="NONE", user_type="User"):
    created = NOW - timedelta(days=days_ago)
    return {
        "user": {"login": login, "type": user_type},
        "author_association": role,
        "created_at": created.isoformat().replace("+00:00", "Z"),
        "body": body,
    }


def run_tool(repository, issue, timeline=None, comments=None):
    """Run main() with fake data. An Exception value means that request fails."""
    calls = {"timeline": 0, "comments": 0}

    def fake_timeline(owner, repo, number):
        calls["timeline"] += 1
        if isinstance(timeline, Exception):
            raise timeline
        return [] if timeline is None else timeline

    def fake_comments(owner, repo, number):
        calls["comments"] += 1
        if isinstance(comments, Exception):
            raise comments
        return [] if comments is None else comments

    output = io.StringIO()
    with patch.object(issue_checker.sys, "argv", ["issue_checker.py", URL]), \
            patch.object(issue_checker, "fetch_repo", return_value=repository), \
            patch.object(issue_checker, "fetch_issue", return_value=issue), \
            patch.object(issue_checker, "fetch_timeline", side_effect=fake_timeline), \
            patch.object(issue_checker, "fetch_comments", side_effect=fake_comments), \
            redirect_stdout(output):
        code = issue_checker.main()
    return code, output.getvalue(), calls


class CommentTests(unittest.TestCase):
    def test_recent_claim_is_probably_taken(self):
        comments = [make_comment("alice", 3, "I'd like to work on this.")]
        verdict, reasons, unanswered = issue_checker.evaluate_comments(comments, NOW)
        self.assertEqual(verdict, "Probably taken")
        self.assertTrue(any("@alice" in reason for reason in reasons))
        self.assertFalse(unanswered)

    def test_old_claim_without_later_maintainer_reply_is_not_sure(self):
        comments = [
            make_comment("owner", 40, "Thanks for reporting.", role="OWNER"),
            make_comment("alice", 30, "Can I take this?"),
        ]
        verdict, reasons, unanswered = issue_checker.evaluate_comments(comments, NOW)
        self.assertEqual(verdict, "Not sure")
        self.assertTrue(any("no maintainer" in reason for reason in reasons))
        self.assertTrue(unanswered)

    def test_old_claim_with_maintainer_reply_is_probably_taken(self):
        comments = [
            make_comment("alice", 30, "Please assign me."),
            make_comment("owner", 20, "Sure, go ahead.", role="OWNER"),
        ]
        verdict, reasons, unanswered = issue_checker.evaluate_comments(comments, NOW)
        self.assertEqual(verdict, "Probably taken")
        self.assertTrue(any("@owner" in reason for reason in reasons))
        self.assertFalse(unanswered)

    def test_bot_comments_are_ignored(self):
        comments = [
            make_comment("helper[bot]", 1, "I'd like to work on this."),
            make_comment("alice", 30, "I'm working on this."),
            make_comment("repo-bot", 10, "Assigned!", role="OWNER", user_type="Bot"),
        ]
        verdict, reasons, unanswered = issue_checker.evaluate_comments(comments, NOW)
        self.assertEqual(verdict, "Not sure")
        self.assertTrue(any("@alice" in reason for reason in reasons))
        self.assertTrue(unanswered)

    def test_soft_interest_is_not_a_claim(self):
        self.assertFalse(issue_checker.is_claim("This looks interesting!"))
        self.assertTrue(issue_checker.is_claim("I can handle this one."))

    def test_missing_comment_data_is_not_sure(self):
        comments = [{"body": "I'd like to work on this.", "created_at": "bad date"}]
        verdict, reasons, unanswered = issue_checker.evaluate_comments(comments, NOW)
        self.assertEqual(verdict, "Not sure")
        self.assertTrue(any("comment data" in reason for reason in reasons))
        self.assertFalse(unanswered)

    def test_failed_comment_page_is_an_error(self):
        calls = {"count": 0}

        def fake_get_page(url):
            calls["count"] += 1
            if calls["count"] == 1:
                return (
                    [{"id": 1}],
                    {"Link": '<https://api.github.com/page2>; rel="next"'},
                )
            raise issue_checker.GitHubError("GitHub request failed (HTTP 500).")

        with patch.object(issue_checker, "github_get_page", side_effect=fake_get_page):
            with self.assertRaises(issue_checker.GitHubError):
                issue_checker.fetch_all_pages("/fake/comments")

        self.assertEqual(calls["count"], 2)


class SafetyAndLinkTests(unittest.TestCase):
    def test_timeline_failure_blocks_looks_free(self):
        error = issue_checker.GitHubError(
            "GitHub rate limit reached. It resets at 2027-01-15 08:00 UTC. "
            "Wait, or set GITHUB_TOKEN for a higher limit."
        )
        code, output, calls = run_tool(REPOSITORY, ISSUE, timeline=error)

        self.assertEqual(code, 0)
        self.assertIn("Verdict: Not sure", output)
        self.assertIn("rate limit", output)
        self.assertIn("Suggested comment", output)
        self.assertNotIn("Looks free", output)
        self.assertEqual(calls["comments"], 0)

    def test_comment_failure_blocks_looks_free(self):
        error = issue_checker.GitHubError("GitHub request failed (HTTP 500).")
        code, output, calls = run_tool(REPOSITORY, ISSUE, comments=error)

        self.assertEqual(code, 0)
        self.assertIn("Verdict: Not sure", output)
        self.assertIn("comment check could not be completed", output)
        self.assertIn("Suggested comment", output)
        self.assertNotIn("Looks free", output)
        self.assertEqual(calls["comments"], 1)

    def test_missing_issue_data_blocks_looks_free(self):
        issue = dict(ISSUE)
        del issue["locked"]
        code, output, _ = run_tool(REPOSITORY, issue)

        self.assertEqual(code, 0)
        self.assertIn("Verdict: Not sure", output)
        self.assertIn("locked status is missing", output)
        self.assertNotIn("Looks free", output)

    def test_unreadable_comment_data_blocks_looks_free(self):
        comments = [{"body": "I'd like to work on this."}]
        code, output, _ = run_tool(REPOSITORY, ISSUE, comments=comments)

        self.assertEqual(code, 0)
        self.assertIn("Verdict: Not sure", output)
        self.assertIn("comment data was missing", output)
        self.assertNotIn("Looks free", output)

    def test_assignee_beats_recent_claim(self):
        issue = dict(ISSUE, assignees=[{"login": "alice"}])
        recent_claim = make_comment("bob", 1, "I'd like to work on this.")
        code, output, calls = run_tool(
            REPOSITORY, issue, comments=[recent_claim]
        )

        self.assertEqual(code, 0)
        self.assertIn("Verdict: Taken", output)
        self.assertIn("@alice", output)
        self.assertNotIn("Probably taken", output)
        self.assertEqual(calls["timeline"], 0)
        self.assertEqual(calls["comments"], 0)

    def test_bad_links_are_rejected(self):
        with self.assertRaises(issue_checker.LinkError):
            issue_checker.parse_issue_url("https://github.com/owner/repo/pull/12")
        with self.assertRaises(issue_checker.LinkError):
            issue_checker.parse_issue_url("not a github issue link")

    def test_primary_rate_limit_message_has_reset_time(self):
        headers = Message()
        headers["x-ratelimit-remaining"] = "0"
        headers["x-ratelimit-reset"] = "1800000000"
        error = SimpleNamespace(code=403, headers=headers)

        message = issue_checker.http_error_message(error)

        self.assertIn("GitHub rate limit reached", message)
        self.assertIn("2027-01-15 08:00 UTC", message)
        self.assertIn("GITHUB_TOKEN", message)

    def test_secondary_rate_limit_message_has_wait_time(self):
        headers = Message()
        headers["retry-after"] = "30"
        error = SimpleNamespace(code=429, headers=headers)

        message = issue_checker.http_error_message(error)

        self.assertEqual(
            message,
            "GitHub asked us to slow down. Try again in 30 seconds.",
        )


if __name__ == "__main__":
    unittest.main()
