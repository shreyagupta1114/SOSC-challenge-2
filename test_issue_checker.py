"""Offline tests for comment handling in issue_checker.py."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import issue_checker


NOW = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)


def make_comment(login, days_ago, body, role="NONE", user_type="User"):
    created = NOW - timedelta(days=days_ago)
    return {
        "user": {"login": login, "type": user_type},
        "author_association": role,
        "created_at": created.isoformat().replace("+00:00", "Z"),
        "body": body,
    }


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


if __name__ == "__main__":
    unittest.main()
