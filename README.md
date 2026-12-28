# GitHub Issue Free Checker

## The problem

New contributors often cannot tell whether a GitHub issue is already taken. Someone may be assigned, a pull request may already fix it, or another person may have claimed it. This tool checks one public issue and gives one plain-English verdict, with reasons and a next step. It only reads data and never posts or changes anything on GitHub.

## What the tool does

It uses the GitHub REST API to check:

- the repository (archived or private)
- the issue (open or closed, assignees, locked)
- the timeline for linked pull requests (open, merged, or closed without merging)
- all comment pages for clear work claims and later non-bot maintainer replies

It uses keyword matching and GitHub role labels, with no AI inside. `Not sure` explains why and suggests a polite comment you can post yourself.

## How to run it

You need Python 3.7 or newer. The code has only been tested on Python 3.14 on Windows.

```cmd
git clone https://github.com/shreyagupta1114/sosc-challenge-2.git
cd sosc-challenge-2
python issue_checker.py https://github.com/microsoft/vscode/issues/354510
```

On macOS or Linux, try `python3` if `python` is not available (not tested here).

## Verdicts

| Verdict | Meaning |
| --- | --- |
| **Don't start** | The issue is closed or the repository is archived. |
| **Taken** | The issue is assigned, or an open or merged pull request references it. |
| **Probably taken** | A clear work claim was posted within the last 14 days, or an older claim was followed by a non-bot maintainer comment. |
| **Not sure** | The tool found a reason to pause: an old unanswered claim, a closed-unmerged PR, a PR link REST cannot identify or whose state is unreadable, a locked issue, a private repo, a failed timeline or comment check, or missing data. It explains why and suggests a comment. A higher verdict still wins. |
| **Looks free** | Every check completed with no missing data and no blockers found. **This is not a guarantee:** check the **Development** section and recent comments, and ask a maintainer before starting. |

## Token and tests

You can run without a token. For higher GitHub limits, set `GITHUB_TOKEN` using your own token in place of `YOUR_TOKEN_HERE`, and never put a real token in the code. Windows Command Prompt: `set GITHUB_TOKEN=YOUR_TOKEN_HERE`. macOS/Linux: `export GITHUB_TOKEN=YOUR_TOKEN_HERE`. No real token was used in the recorded test runs.

Run the 15 offline tests (no network or token needed):

```cmd
python -m unittest -v test_issue_checker.py
```

## Important limitations

- Keyword matching only: unusual wording, negations, or jokes can be missed or misread.
- Giving up a claim later is not detected; the old claim still counts.
- Replies are not threaded or understood: any later non-bot `OWNER`, `MEMBER`, or `COLLABORATOR` comment counts; replies from others do not.
- Edited or deleted comments can be missed, or counted from the current text and original time.
- REST cannot identify manually linked pull requests (`connected` or `disconnected` events), so they give `Not sure`.
- A pull request that only mentions the issue still counts if it is open or merged.
- Work outside GitHub is invisible, so `Looks free` is not a guarantee.
- Locked issues give `Not sure` unless a higher verdict applies; the suggested comment may not be postable.
- Private repositories usually return 404 without a token; with access they give `Not sure` unless the issue is closed or the repo is archived.
- Rate limits or network errors during timeline or comment checks give `Not sure`; an initial failure prints an error and no verdict. Without a token, GitHub allows 60 requests per hour per IP address.

## Model

Built with help from **DeepSeek V4.1 Flash 1214 Free** (`deepseek-v4.1-flash-free`) in OpenCode: <https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214>

The tool itself contains no AI model.
