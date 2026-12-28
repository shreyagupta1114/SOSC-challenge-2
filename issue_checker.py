"""Check whether a GitHub issue is free to work on.

Step 3: read all timeline pages and check linked pull requests.
Comments and the remaining verdict rules come in later steps.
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
NEXT_LINK_PATTERN = re.compile(r'<([^>]+)>\s*;\s*rel="next"')
LINK_EXAMPLE = "https://github.com/owner/repo/issues/42"

DONT_START_NEXT_STEP = "Find another open issue in an active public repository."
TAKEN_NEXT_STEP = (
    "Do not start work unless a maintainer says the issue is free. "
    "Look for another issue."
)
PUBLIC_ONLY_NEXT_STEP = "Use an issue in a public repository."
PR_NOT_SURE_NEXT_STEP = (
    "Read the pull request discussion, then ask a maintainer before starting. "
    "Also check the Development section on the issue page."
)
TIMELINE_ERROR_NEXT_STEP = (
    "Try again later, or check the issue page yourself and ask a maintainer "
    "before starting."
)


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
    """Make one GET request to a GitHub API path and return the JSON."""
    data, _ = github_get_page(API_ROOT + path)
    return data


def github_get_page(url):
    """Make one GET request to a full GitHub API URL and return data and headers."""
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "issue-free-checker",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=15) as response:
            return json.load(response), response.headers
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


def next_page_url(headers):
    """Return the URL of the next page from a GitHub Link header, if any."""
    link_header = headers.get("Link", "")
    match = NEXT_LINK_PATTERN.search(link_header)
    return match.group(1) if match else None


def fetch_all_pages(path):
    """Read every page of a paginated GitHub list endpoint."""
    url = API_ROOT + path
    items = []
    seen_urls = set()
    while url is not None:
        if not url.startswith(API_ROOT + "/"):
            raise GitHubError("GitHub sent an unexpected next-page link.")
        if url in seen_urls:
            raise GitHubError("GitHub sent the same page link twice.")
        seen_urls.add(url)

        page, headers = github_get_page(url)
        if not isinstance(page, list):
            raise GitHubError("GitHub sent a page that was not a list.")
        items.extend(page)
        url = next_page_url(headers)
    return items


def fetch_repo(owner, repo):
    """Fetch the repository so we can check its state."""
    path = f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
    repository = github_get(path)
    if not isinstance(repository, dict):
        raise GitHubError("GitHub sent an unexpected answer instead of a repository.")
    return repository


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


def fetch_timeline(owner, repo, number):
    """Read every timeline page for an issue."""
    path = (
        f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
        f"/issues/{number}/timeline?per_page=100"
    )
    events = fetch_all_pages(path)
    for event in events:
        if not isinstance(event, dict) or not isinstance(event.get("event"), str):
            raise GitHubError("GitHub sent a timeline entry the tool could not read.")
    return events


def assignee_names(issue):
    """Return assigned usernames, or None if the assignee data is unusable."""
    assignees = issue.get("assignees")
    if not isinstance(assignees, list):
        return None
    names = []
    for person in assignees:
        login = person.get("login") if isinstance(person, dict) else None
        names.append(login if isinstance(login, str) else "someone")
    return names


def closed_reason_text(issue):
    """Describe why an issue is closed, when GitHub gives a known reason."""
    reason = issue.get("state_reason")
    if reason == "completed":
        return "The issue is closed as completed."
    if reason == "not_planned":
        return "The issue is closed as not planned."
    if reason == "duplicate":
        return "The issue is closed as a duplicate."
    return "The issue is closed."


def basic_verdict(repository, issue):
    """Return (verdict, reasons, next_step), or None if more checks are needed."""
    if issue.get("state") == "closed":
        return ("Don't start", [closed_reason_text(issue)], DONT_START_NEXT_STEP)

    if repository.get("archived") is True:
        reason = "The repository is archived, so it is read-only and not accepting work."
        return ("Don't start", [reason], DONT_START_NEXT_STEP)

    if repository.get("private") is True:
        reason = "This repository is private. This tool is meant for public projects."
        return ("Not sure", [reason], PUBLIC_ONLY_NEXT_STEP)

    names = assignee_names(issue) or []
    if names:
        people = [f"@{name}" for name in names if name != "someone"]
        if people:
            reason = f"Assigned to {', '.join(people)}."
        else:
            reason = "Someone is assigned to this issue."
        return ("Taken", [reason], TAKEN_NEXT_STEP)

    return None


def basic_gaps(repository, issue):
    """List missing facts that stop us from saying these basic checks passed."""
    gaps = []
    if issue.get("state") not in ("open", "closed"):
        gaps.append("The issue state is missing or not recognised.")
    if not isinstance(repository.get("archived"), bool):
        gaps.append("The repository's archived status is missing or not recognised.")
    if not isinstance(repository.get("private"), bool):
        gaps.append("The repository's private status is missing or not recognised.")
    if assignee_names(issue) is None:
        gaps.append("The assignee list is missing or not recognised.")
    return gaps


def pull_request_from_event(event):
    """Return pull request details from a cross-referenced event, or None."""
    if event.get("event") != "cross-referenced":
        return None
    source = event.get("source")
    source_issue = source.get("issue") if isinstance(source, dict) else None
    if not isinstance(source_issue, dict) or "pull_request" not in source_issue:
        return None

    number = source_issue.get("number")
    url = source_issue.get("html_url")
    pr_data = source_issue.get("pull_request")
    state = source_issue.get("state")
    status = "unknown"
    if isinstance(pr_data, dict) and "merged_at" in pr_data:
        merged_at = pr_data.get("merged_at")
        if isinstance(merged_at, str) and merged_at:
            status = "merged"
        elif merged_at is None and state == "open":
            status = "open"
        elif merged_at is None and state == "closed":
            status = "closed"

    return {
        "number": number if isinstance(number, int) else None,
        "url": url if isinstance(url, str) else None,
        "state": status,
    }


def pull_request_signals(events):
    """Group unique referenced pull requests by state.

    Also return whether the timeline has a link event whose PR REST cannot identify.
    """
    signals = {"open": [], "merged": [], "closed": [], "unknown": []}
    seen = set()
    unknown_link = False

    for event in events:
        if event["event"] in ("connected", "disconnected"):
            unknown_link = True
            continue
        pull_request = pull_request_from_event(event)
        if pull_request is None:
            continue
        key = (pull_request["url"], pull_request["number"])
        if key != (None, None):
            if key in seen:
                continue
            seen.add(key)
        signals[pull_request["state"]].append(pull_request)

    return signals, unknown_link


def pull_request_label(pull_request):
    """Return a short name for a pull request."""
    number = pull_request["number"]
    if number is not None:
        return f"Pull request #{number}"
    return "A pull request"


def pull_request_reason(pull_request, kind):
    """Explain one pull request signal in plain English."""
    label = pull_request_label(pull_request)
    url = pull_request["url"]
    if kind == "open":
        text = f"{label} is open and references this issue"
    elif kind == "merged":
        text = f"{label} was merged and references this issue"
    elif kind == "closed":
        text = (
            f"{label} was closed without merging. "
            "Read why it was closed before starting"
        )
    else:
        text = f"{label} references this issue, but its state could not be read"
    return f"{text}: {url}" if url else f"{text}."


def pull_request_verdict(signals, unknown_link):
    """Return a verdict from PR signals, or None if there are no PR signals."""
    active = signals["open"] + signals["merged"]
    if active:
        reasons = []
        for pull_request in signals["open"]:
            reasons.append(pull_request_reason(pull_request, "open"))
        for pull_request in signals["merged"]:
            reasons.append(pull_request_reason(pull_request, "merged"))
        return ("Taken", reasons, TAKEN_NEXT_STEP)

    reasons = []
    for pull_request in signals["closed"]:
        reasons.append(pull_request_reason(pull_request, "closed"))
    for pull_request in signals["unknown"]:
        reasons.append(pull_request_reason(pull_request, "unknown"))
    if unknown_link:
        reasons.append(
            "GitHub shows that something was linked to this issue, but the REST "
            "timeline does not say which pull request it is or whether it is still open."
        )
    if reasons:
        return ("Not sure", reasons, PR_NOT_SURE_NEXT_STEP)
    return None


def show_issue(owner, repo, issue, repository):
    """Print the basic facts this step checks."""
    names = assignee_names(issue)
    if names is None:
        assignees_text = "unknown"
    elif names:
        assignees_text = ", ".join(names)
    else:
        assignees_text = "none"

    archived = repository.get("archived")
    if archived is True:
        archived_text = "yes"
    elif archived is False:
        archived_text = "no"
    else:
        archived_text = "unknown"

    print(f"Repository: {owner}/{repo}")
    print(f"Issue: #{issue.get('number', '?')} - {issue.get('title', '(no title)')}")
    print(f"State: {issue.get('state', 'unknown')}")
    print(f"Archived: {archived_text}")
    print(f"Assignees: {assignees_text}")
    print(f"Comments: {issue.get('comments', 'unknown')}")


def show_result(verdict, reasons, next_step):
    """Print a verdict with its reasons and next step."""
    print()
    print(f"Verdict: {verdict}")
    print("Reasons:")
    for reason in reasons:
        print(f"- {reason}")
    print(f"Next step: {next_step}")


def show_incomplete(gaps, events_checked=None):
    """Say clearly that the tool cannot give a final answer yet."""
    print()
    print("Verdict: Checks are incomplete")
    print("Reasons:")
    for gap in gaps:
        print(f"- {gap}")
    if events_checked is not None:
        print(f"- Timeline events checked: {events_checked}")
    print("- Comments have not been checked yet.")
    print(
        "Next step: Do not treat this issue as free yet. "
        "Wait for the remaining checks or check the issue page yourself."
    )


def main():
    if len(sys.argv) != 2:
        print("Usage: python issue_checker.py <github-issue-url>")
        return 2
    try:
        owner, repo, number = parse_issue_url(sys.argv[1])
        repository = fetch_repo(owner, repo)
        issue = fetch_issue(owner, repo, number)
    except (LinkError, GitHubError) as error:
        print(f"Error: {error}")
        return 1

    show_issue(owner, repo, issue, repository)

    result = basic_verdict(repository, issue)
    if result is not None:
        show_result(*result)
        return 0

    try:
        events = fetch_timeline(owner, repo, number)
    except GitHubError as error:
        reason = f"The linked pull request check could not be completed: {error}"
        show_result("Not sure", [reason], TIMELINE_ERROR_NEXT_STEP)
        return 0

    signals, unknown_link = pull_request_signals(events)
    result = pull_request_verdict(signals, unknown_link)
    if result is not None:
        show_result(*result)
    else:
        show_incomplete(basic_gaps(repository, issue), len(events))
    return 0


if __name__ == "__main__":
    sys.exit(main())
