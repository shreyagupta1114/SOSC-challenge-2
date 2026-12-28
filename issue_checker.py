"""Check whether a GitHub issue is free to work on.

Step 1: validate the link and fetch the issue from GitHub.
Verdict rules are added in later steps.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen


API_ROOT = "https://api.github.com"
OWNER_PATTERN = re.compile(r"[A-Za-z0-9-]+")
REPO_PATTERN = re.compile(r"[A-Za-z0-9._-]+")
NUMBER_PATTERN = re.compile(r"[0-9]+")
LINK_EXAMPLE = "https://github.com/owner/repo/issues/42"


class LinkError(Exception):
    """The text entered is not a link to a GitHub issue."""


class GitHubError(Exception):
    """GitHub could not be reached or did not return usable data."""


def parse_issue_url(url):
    """Return (owner, repo, issue_number) for a github.com issue link."""
    parts = urlsplit(url.strip())
    segments = [part for part in parts.path.split("/") if part]
    if parts.scheme != "https" or parts.netloc.lower() != "github.com":
        raise LinkError(f"Please use a link like {LINK_EXAMPLE}")
    if len(segments) >= 3 and segments[2] == "pull":
        raise LinkError(
            "That is a pull request link, not an issue link. "
            "Open the issue it is meant to fix and use that link."
        )
    if (
        len(segments) != 4
        or segments[2] != "issues"
        or NUMBER_PATTERN.fullmatch(segments[3]) is None
        or int(segments[3]) < 1
        or OWNER_PATTERN.fullmatch(segments[0]) is None
        or REPO_PATTERN.fullmatch(segments[1]) is None
    ):
        raise LinkError(f"Please use a link like {LINK_EXAMPLE}")
    return segments[0], segments[1], int(segments[3])


def github_get(path):
    """Make one GET request to GitHub and return the decoded JSON."""
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "issue-free-checker",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = Request(API_ROOT + path, headers=headers)
    try:
        with urlopen(request, timeout=15) as response:
            return json.load(response)
    except HTTPError as error:
        raise GitHubError(http_error_message(error)) from None
    except URLError as error:
        raise GitHubError(f"Could not reach GitHub: {error.reason}") from None
    except TimeoutError:
        raise GitHubError("GitHub took too long to answer. Try again.") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise GitHubError("GitHub sent a response the tool could not read.") from None


def http_error_message(error):
    """Turn GitHub's HTTP error into a short, safe explanation."""
    code = error.code
    if code == 404:
        return (
            "GitHub says not found (404). The repository or issue may be "
            "private, deleted, or the link may be wrong."
        )
    if code == 401:
        return "GitHub rejected the token (401). Check GITHUB_TOKEN and try again."
    if code in (403, 429):
        return rate_limit_message(error)
    return f"GitHub request failed (HTTP {code})."


def rate_limit_message(error):
    """Explain a rate-limit response using GitHub's response headers."""
    headers = error.headers
    reset = headers.get("x-ratelimit-reset", "")
    if headers.get("x-ratelimit-remaining") == "0" and reset.isdigit():
        reset_time = datetime.fromtimestamp(int(reset), timezone.utc)
        when = reset_time.strftime("%Y-%m-%d %H:%M UTC")
        return (
            f"GitHub rate limit reached. It resets at {when}. "
            "Wait, or set GITHUB_TOKEN for a higher limit."
        )
    retry_after = headers.get("retry-after", "")
    if retry_after.isdigit():
        return f"GitHub asked us to slow down. Try again in {retry_after} seconds."
    return (
        f"GitHub refused the request (HTTP {error.code}). "
        "It may be a rate limit or an access restriction."
    )


def fetch_issue(owner, repo, number):
    """Fetch one issue. A pull request is rejected because it is not an issue."""
    path = f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}/issues/{number}"
    issue = github_get(path)
    if not isinstance(issue, dict):
        raise GitHubError("GitHub sent an unexpected answer instead of an issue.")
    if "pull_request" in issue:
        raise LinkError(
            "That number belongs to a pull request, not an issue. "
            "Please use the link of the issue it is meant to fix."
        )
    return issue


def show_issue(owner, repo, issue):
    """Print the basic facts fetched in step 1. No verdict yet."""
    assignees = issue.get("assignees") or []
    names = [person.get("login", "unknown") for person in assignees]
    print(f"Repository: {owner}/{repo}")
    print(f"Issue: #{issue.get('number', '?')} - {issue.get('title', '(no title)')}")
    print(f"State: {issue.get('state', 'unknown')}")
    print(f"Assignees: {', '.join(names) if names else 'none'}")
    print(f"Comments: {issue.get('comments', 'unknown')}")
    print("Verdict: not added yet (step 1 only)")


def main():
    if len(sys.argv) != 2:
        print("Usage: python issue_checker.py <github-issue-url>")
        return 2
    try:
        owner, repo, number = parse_issue_url(sys.argv[1])
        issue = fetch_issue(owner, repo, number)
    except (LinkError, GitHubError) as error:
        print(f"Error: {error}")
        return 1
    show_issue(owner, repo, issue)
    return 0


if __name__ == "__main__":
    sys.exit(main())
