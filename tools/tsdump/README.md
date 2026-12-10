# tsdump

Dumps Frappe Cloud Troubleshoot chats to a Markdown file and prints it: the path first,
then the counts, then the chats, latest first. It reads through `frappectl`, read-only.

Install (no sudo; puts `tsdump` in `~/.local/bin` and that folder on PATH):

    curl -fsSL https://raw.githubusercontent.com/stazsh/pr-media/main/tools/tsdump/install.sh | bash

Use:

    tsdump              # the last 5 hours: questions, replies, tool calls with arguments
    tsdump 24           # the last 24 hours (0 for all)
    tsdump 5 --full     # also each tool call's result
    tsdump --team ID    # one team's chats
    tsdump --no-pager   # print instead of opening less

In a terminal the dump opens in `less`: arrows or j/k scroll, space/b page, /word searches,
n finds the next match, g/G go to the top/bottom, q quits. The path is printed after you quit.
Set `TSDUMP_PAGER` to use another pager.

Needs python3 3.9+ and a `frappectl` profile that can read Troubleshoot Conversation,
Troubleshoot Message and Team (`--profile`, default `cloud-prod`, or `TSDUMP_PROFILE`).
Files go to `~/troubleshoot-dumps` (`--out-dir` or `TSDUMP_DIR`). They hold customer data:
keep them on your machine.
