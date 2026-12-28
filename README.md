# GitHub Issue Free Checker

## The problem

When you are new to open source, it is hard to tell whether a GitHub issue is really free to work on. Someone may already be assigned, a pull request may already fix it, or another person may have asked to take it. Checking first saves time and avoids awkward duplicate work.

This is a small command-line tool that checks one public GitHub issue and gives one plain-English verdict, with reasons and a next step. It only reads data. It never posts comments, opens pull requests, or changes anything on GitHub.

## What the tool does

Give it a link to a public GitHub issue. It asks the GitHub REST API for:

- the repository, to see whether it is archived or private
- the issue, to see whether it is open or closed, who is assigned, and whether it is locked
- the issue timeline, to find linked pull requests (open, merged, or closed without merging), following every next-page link
- the issue comments, following every next-page link, to find clear work claims and later maintainer replies

Then it prints the basic facts, one verdict, the reasons, and a next step. For `Not sure`, it also prints a short polite comment you can post yourself.

The tool has no AI inside it. Claims and replies are found with keyword matching and GitHub's author role labels. It uses only the Python standard library, so there is nothing to install with pip.

## What you need

- Python 3.7 or newer. The code should need Python 3.7+, but it has only been tested on Python 3.14 on Windows. It has not been tested on older Python versions or on macOS/Linux.
- An internet connection and a public GitHub issue link like `https://github.com/owner/repo/issues/42`.
- Optional: a GitHub token for higher GitHub API limits.

Only `https://github.com/.../issues/<number>` links are accepted. Pull request links are rejected. An `/issues/<number>` link that GitHub says is really a pull request is rejected too.

## Download and run

1. Download or copy the project files into one folder. If the project is on GitHub, use the green **Code** button, choose **Download ZIP**, and extract it. For the tool and tests you need:
   - `issue_checker.py`
   - `test_issue_checker.py` (needed only for the tests)
   - `README.md` (this guide)
2. Open a terminal in that folder.
3. Run the tool with one issue link.

### Windows

Open **Command Prompt** or **PowerShell**, go to the folder, and run:

```cmd
cd C:\Users\YourName\Downloads\issue-checker
python issue_checker.py https://github.com/microsoft/vscode/issues/354510
```

Replace the example folder path with the folder where you extracted the files. In testing, `python issue_checker.py <link>` worked on Windows. If Windows says `python` is not recognized, install Python from [python.org](https://www.python.org/downloads/) and tick **Add python.exe to PATH** during setup, or try `py` instead of `python`.

### macOS or Linux

```sh
cd ~/Downloads/issue-checker
python3 issue_checker.py https://github.com/microsoft/vscode/issues/354510
```

If `python3` is not available, try `python`.

### Example run

This output was captured during testing on 28 December 2026:

```cmd
python issue_checker.py https://github.com/microsoft/vscode/issues/354510
```

```text
Repository: microsoft/vscode
Issue: #354510 - different tag file in multiple chats
State: open
Archived: no
Assignees: none
Comments: 0

Verdict: Looks free
Reasons:
- The issue is open, unassigned, not locked, and no pull requests or work claims were found.
- Every check completed with no missing data.
Next step: Check the Development section on the issue page and read recent comments yourself. Ask a maintainer if you can work on it before investing time; 'Looks free' means no blockers were found, not a guarantee.
```

Other test runs that day produced `Taken` for `https://github.com/microsoft/vscode/issues/85418` (an open pull request) and `Not sure` for `https://github.com/microsoft/vscode/issues/330979` (a pull request closed without merging), each with its reasons and a next step. Issue states can change, so run the tool on the link yourself for the current answer.

### If something is wrong with the link

- A wrong link or a pull request link prints `Error: ...` and no verdict.
- If GitHub returns 404 for the repository or issue (missing, deleted, or private), the tool prints a not-found explanation and no verdict.
- Running with no link prints usage.
- After printing a verdict, the tool exits with code `0`. A handled error before a verdict exits with code `1`. A missing argument exits with code `2`.

## Optional GitHub token

You can run the tool without a token. GitHub's unauthenticated API limit is small (60 requests per hour per IP address, according to GitHub's docs) and may be shared with others on the same network. If the limit is reached during the timeline or comment check, the tool explains the limit problem and gives `Not sure` (never `Looks free`). If it is reached before a verdict can be given, for example while fetching the repository or issue, the tool prints an error and no verdict.

To get a higher limit, set an environment variable named `GITHUB_TOKEN` before running the tool. Use your own token in place of `YOUR_TOKEN_HERE`. Never put a real token in `issue_checker.py`, in this README, or in a screenshot.

Windows Command Prompt (current window only):

```cmd
set GITHUB_TOKEN=YOUR_TOKEN_HERE
python issue_checker.py https://github.com/microsoft/vscode/issues/354510
```

Windows PowerShell (current window only):

```powershell
$env:GITHUB_TOKEN = "YOUR_TOKEN_HERE"
python issue_checker.py https://github.com/microsoft/vscode/issues/354510
```

macOS or Linux:

```sh
export GITHUB_TOKEN=YOUR_TOKEN_HERE
python3 issue_checker.py https://github.com/microsoft/vscode/issues/354510
```

The tool reads the token from the environment only. It never prints the token. If GitHub rejects the token, the tool prints a 401 message that tells you to check `GITHUB_TOKEN` without showing its value. The tool makes only read-only `GET` requests. No real token was used in the test runs recorded for this guide.

## Run the tests

From the folder that contains both `issue_checker.py` and `test_issue_checker.py`, run:

```cmd
python -m unittest -v test_issue_checker.py
```

On macOS or Linux, use `python3` instead of `python` if needed (not tested here).

There are 15 offline tests. They use made-up data and fake API calls, so they do not contact GitHub and do not need a token. These tests were run on Python 3.14 on Windows only.

Comment tests (7):

- a recent work claim gives `Probably taken`
- an old claim with no later maintainer reply gives `Not sure`
- an old claim with a later maintainer reply gives `Probably taken`
- bot comments are ignored for claims and maintainer replies
- soft interest such as “This looks interesting” is not a claim
- missing comment data gives `Not sure`
- a failed second page during paginated reading stops the check with an error

Safety and link tests (8):

- a failed timeline request gives `Not sure` with a suggested comment and never `Looks free`
- a failed comment request does the same
- missing issue data (for example, no `locked` field) blocks `Looks free`
- unreadable comment data blocks `Looks free`
- an assignee gives `Taken` before a recent claim is considered; the timeline and comments are not read
- a wrong link or a pull request link is rejected
- a rate limit error with a reset time prints that time and mentions `GITHUB_TOKEN`
- a rate limit error with a `Retry-After` time prints how many seconds to wait

You should see `Ran 15 tests` and `OK`.

The tests still do not cover every branch. For example, token handling, successful multi-page reading, and some HTTP errors such as 404 and 401 are not covered by this test file yet. Live runs with real links are separate from this test file.

## Verdicts

| Verdict | What it means in this tool |
| --- | --- |
| **Don't start** | The issue is closed or the repository is archived. |
| **Taken** | The issue is assigned to someone, or an open or merged pull request references it. |
| **Probably taken** | A clear work claim was posted within the last 14 days, or an older claim was followed by a comment from a non-bot maintainer. |
| **Not sure** | The tool found a reason to pause: an old claim with no later maintainer comment, only a closed-unmerged pull request, a linked pull request whose state could not be read, a pull request link REST cannot identify, a locked issue, a private repository, a failed timeline or comment check, or missing/unreadable data. The output explains why and suggests a polite comment. A higher-priority verdict still wins if one applies. |
| **Looks free** | Every check finished, no data was missing, and no blockers above were found. This means “no blockers found”, not a guarantee. Always check the **Development** section on the issue page, read recent comments, and ask a maintainer before starting. |

The checks run in this order, and the first matching verdict wins:

1. A closed issue or archived repository gives **Don't start**.
2. A private repository gives **Not sure**, with the message that the tool is meant for public projects. This is checked before assignees.
3. An assignee gives **Taken**.
4. The timeline is read for pull requests. A failed timeline request gives **Not sure** and stops. An open or merged PR gives **Taken** without reading comments.
5. Comments are read. A failed comment request gives **Not sure** and stops.
6. A recent claim, or an old claim with a later non-bot maintainer comment, gives **Probably taken**. This wins over lower-priority gaps.
7. Otherwise, closed-unmerged PRs, PRs with an unreadable state, unclear PR links, locked issues, old unanswered claims, timeline gaps, and missing/unreadable basic or comment data give **Not sure**.
8. **Looks free** only when nothing above applies and every check completed with no missing data.

For example, an open or merged PR still gives **Taken** even if some lower-priority data is missing. An old unanswered claim does not give **Not sure** if a recent claim or an old claim with a later maintainer reply already gave **Probably taken**.

**Not sure** always explains why and prints a short polite comment you can post yourself. The tool never posts it.

### What counts as a claim or a maintainer reply

A **claim** is a clear comment asking to work on the issue or saying the person is already working on it. Examples include “I'd like to work on this”, “Can I take this?”, “Please assign me”, and “I'm working on this”. Comments like “This looks interesting” are not claims.

A **maintainer** is a comment author whose GitHub association is `OWNER`, `MEMBER`, or `COLLABORATOR`. Any later non-bot maintainer comment counts as a reply. Bot comments are ignored when looking for both claims and maintainer replies.

## Limitations

- **Keyword matching only.** The tool does not understand language. It can miss unusual or indirect requests (for example, “I can help with this”), and it can misread negations or jokes. Soft interest is ignored.
- **Giving up a claim is not detected.** If someone later says “Never mind”, the old claim still counts. The tool will not guess from text and make a taken issue look free. Read later comments yourself.
- **Maintainer replies are not understood.** A maintainer saying “no”, “please don't”, or “go ahead” is not interpreted. Any later maintainer comment counts as a reply. Issue comments are not threaded, so a maintainer comment may not be about the claim.
- **Non-maintainer replies do not count as a reply.** A recent claim still gives **Probably taken**. An old claim with only non-maintainer replies still counts as unanswered, so it gives **Not sure** unless a higher-priority verdict applies.
- **Work outside GitHub is invisible.** If work is discussed elsewhere or someone is working silently, the tool may say **Looks free**. That is why **Looks free** means “no blockers found”, not a guarantee.
- **Mentioned pull requests still count.** A PR that only says “Related to #42” is treated as referencing the issue. An open or merged one gives **Taken** even if it does not fix the issue. Read the PR before starting.
- **Stale assignees and open PRs still count.** If an assignee is inactive or an open PR is abandoned, the tool still says **Taken**. Ask a maintainer.
- **REST only.** The tool uses GitHub's REST API. When a PR is linked manually through the GitHub page (a `connected` or `disconnected` event in the timeline), REST does not say which PR it is or whether it is open. The tool says **Not sure** and cannot show that PR link; check the **Development** section on the issue page.
- **Edited or deleted comments.** The tool sees only the comment text GitHub returns now. If a claim was edited away or deleted, it may be missed. If a comment was edited to add a claim, the original comment creation time is used.
- **Role labels are best effort.** Only `OWNER`, `MEMBER`, and `COLLABORATOR` are treated as maintainers. A maintainer with another label may not be recognised.
- **Bots are skipped.** Comments from accounts with GitHub type `Bot` or a login ending in `[bot]` are ignored. A bot with another account type may not be recognised.
- **Difficulty is not checked.** The tool checks for signs that an issue is taken. It does not judge whether the issue is easy, well explained, or suitable for a beginner.
- **Locked issues.** A locked issue adds **Not sure** when no higher-priority verdict applies, because new comments are turned off there. If an assignee, open or merged PR, or recent or answered claim already gives **Taken** or **Probably taken**, that verdict wins. The suggested comment may not be postable on a locked issue.
- **Private repositories.** The tool is meant for public projects. A private repository gives **Not sure** (unless the issue is closed or the repository is archived, which gives **Don't start**) if the API returns its data. Without a token, GitHub usually returns a 404 error for private repositories, so the tool cannot see them and prints an error instead.
- **Rate limits and network failures.** Without a token, GitHub's request limit is per IP address and may be shared with others on your network. If the timeline or comment check fails, the tool gives **Not sure**, never **Looks free**. If the initial repository or issue request fails, it prints an error and no verdict.

## AI model used to build it

The code, tests, and README were written with help from **DeepSeek V4.1 Flash 1214 Free** (model ID `deepseek-v4.1-flash-free`) in OpenCode.

The tool itself does not use an AI model or any AI service. It only calls the public GitHub REST API.
