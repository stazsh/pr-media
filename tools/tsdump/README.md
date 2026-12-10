# tsdump

Dumps Frappe Cloud Troubleshoot chats to a Markdown file and prints it: the path first,
then the counts, then the chats, latest first. It reads through `frappectl`, read-only.

Install (no sudo; puts `tsdump` in `~/.local/bin` and that folder on PATH):

    curl -fsSL https://raw.githubusercontent.com/stazsh/pr-media/main/tools/tsdump/install.sh | bash

Use:

    tsdump                         # the last 5 hours: questions, replies, tool calls with arguments
    tsdump 90m                     # the last 90 minutes (also 6h, 2d, or plain hours; 0 for all)
    tsdump --from 09:00            # from 09:00 today until now
    tsdump --from "2026-12-09 18:00" --to "2026-12-10 02:00"
    tsdump --from 2026-12-09 --to 2026-12-10   # a day: midnight to midnight
    tsdump 5 --full                # also each tool call's result
    tsdump --team ID               # one team's chats
    tsdump --no-pager              # print instead of opening less

Times are your local time. A chat that was active at any point in the window is shown whole.

In a terminal the dump opens in `less`: arrows or j/k scroll, space/b page, /word searches,
n finds the next match, g/G go to the top/bottom, q quits. The path is printed after you quit.
Set `TSDUMP_PAGER` to use another pager.

Needs python3 3.9+ and a `frappectl` profile that can read Troubleshoot Conversation,
Troubleshoot Message and Team (`--profile`, default `cloud-prod`, or `TSDUMP_PROFILE`).
Files go to `~/Desktop`, or `~/troubleshoot-dumps` without one (`--out-dir` or `TSDUMP_DIR`).
Prod keeps times in IST; set `TSDUMP_SERVER_TZ` if that changes. They hold customer data:
keep them on your machine.
