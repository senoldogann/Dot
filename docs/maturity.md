# Maturity

Which of Dot's features were last proven to work on the owner's real Mac, when, and how (item 1857). Code that exists
and tests that pass are not proof here: a row is proven only by a real run of the owner's own Dot that used the feature
and succeeded, or by the owner trying it, or by a live check on the owner's Mac with a Dot of its own (a throwaway home)
fed something real, such as a file that changed, which its How says. A row with no such proof says **unproven**, with
what is known.

**Experimental (Deneysel).** Every feature whose row says unproven is experimental and labelled so in three places
(item 2492): its row here, the top of its page under `docs/`, and the screens that switch it on or offer it, on the web
(`experimental.js`, a badge beside the name) and in Dot Next (`ExperimentalBadge`, the same word in the same place).
A part with no switch or offer of its own (Dot Next's cards, its push alerts and Live Activities) is labelled on its
row and its page, and is covered by the badge on Dot Next's own offer, the pairing line of Settings › Phone. None is
removed or hidden. A row that is proven again drops the label in all three.

## What is proven

Proven by a real run on the owner's Mac, each with its date and evidence in the table below: chats and tasks from the
web UI, schedules and a schedule's or watcher's check, the watchers of mail and calendar, Dot's own initiative, helpers
and teams of agents, the pre-push review, runs on the Claude plan, OpenCode Go, the Anthropic API and Antigravity, shell
and files, terminal sessions, Dot's Chrome and its vault logins, web search, mail and calendar, memory, the Mac's
desktop, `code_run`, `watch_video`, notices over iMessage, paper trading, the morning brief, the evening check-in,
dollar estimates, and the iPhone's calendar read through Dot Next.

**Experimental (Deneysel):** Dot driving the iPhone (`phone_*` over WebDriverAgent), meetings in Google Meet, the iPhone
app Dot Next with its pages, chart cards and products row, and its push alerts and Live Activities. **Not built:**
meetings in Teams and Zoom. Proven but with gaps a row names: live trading, the watchers' GitHub kind and run action,
the iPhone's reminders and location.

**The limit is 30 days, checked every day, never in the gate.** `.github/workflows/maturity.yml` runs
`scripts/maturity_lapsed.py` each morning: a row whose date is more than 30 days old fails that job, so GitHub shows it,
and one issue titled "Maturity: proofs older than 30 days" lists the lapsed rows (opened the first time, its text
replaced while any lapse, closed once none does). The script exits 0 when no proof is stale, 1 when some are, and 2 when the table cannot be read: the workflow
fails on 2 without touching the issue, so a broken table is never taken for stale rows. The gate checks only the table's shape (`scripts/check_maturity.py`:
it reads, each feature once, each with how it was proven, its date a day and never after today): a date passes with the
calendar and no change of code, and a gate that failed on it would hold every merge until someone proved a feature
again. Why 30: in the 60 days to 2026-11-25 `main` took 1,739 commits, and in
the last 14 of them the code of the browser changed 44 times, the Claude plan's 29, the desktop's 15, the scheduler's
10 and the iMessage channel's 7. A proof older than a month is of a program that has since changed dozens of times
where it matters. A row that lapses is proven again (a real run, its date and how) or turned to **unproven** with the
date it was last proven: never moved forward without a new proof.

How the rows below were seeded (2026-11-25): from the owner's Dot store, read only, since its fresh start on
2026-10-30: the runs by source and by model and how they ended, the tools' successful calls on real runs, the
schedules' last firings, the meetings and the trading days; and from the records under `roadmap/`. No
content of a run is copied here, only counts and dates.

<!-- maturity:start -->
| Feature | Last proven | How | Known gaps |
| --- | --- | --- | --- |
| Chats and tasks from the web UI | 2026-11-25 | 95 of 118 runs from the web UI ended done since 2026-10-30 | |
| Schedules | 2026-11-25 | 83 of 92 firings' runs ended done; 12 schedules fired on 2026-11-24 or 25 | Several of the owner's schedules end failed on their own tasks |
| Helpers (delegate) | 2026-11-25 | 60 of 76 delegated runs ended done | |
| Teams of agents | 2026-11-24 | 16 of 16 team runs ended done | |
| The pre-push code review through Dot | 2026-11-25 | 282 of 315 review runs ended done | |
| Runs on the Claude plan (`claude_code`) | 2026-11-25 | 360 of 415 runs ended done | |
| Runs on OpenCode Go | 2026-11-25 | 181 of 210 runs ended done | |
| Runs on the Anthropic API | 2026-11-24 | 1 of 1 run ended done | One run is thin proof |
| Runs on Antigravity | 2026-11-22 | 2 of 3 runs ended done | |
| Shell and files | 2026-11-25 | Thousands of successful `shell`, `read_file`, `edit_file` and `write_file` calls | |
| Terminal sessions | 2026-11-24 | 98 successful `terminal_open` calls | |
| Dot's Chrome (browser tools) | 2026-11-25 | 973 successful `browser_act` calls, `browser_open`, `browser_eval`, `browser_upload` | |
| Logins from Dot's vault into the browser | 2026-11-25 | 19 successful `browser_fill_login` calls | |
| Web search, fetch and crawl | 2026-11-25 | 158 successful `web_search`, 286 `web_fetch`, 30 `web_crawl` calls | |
| Mail and calendar | 2026-11-25 | 29 successful `mail_search` and 12 `calendar_events` calls | |
| Memory | 2026-11-24 | 39 successful `memory_save` and 12 `memory_search` calls | |
| The Mac's desktop and AppleScript | 2026-11-23 | 7 successful `desktop_screenshot` and 13 `apple_script` calls | Few calls |
| Python with Dot's tools (`code_run`) | 2026-11-25 | 1 successful call | One call is thin proof |
| Videos (`watch_video`) | 2026-11-23 | 1 successful call | One call is thin proof |
| Notices to the owner over iMessage | 2026-11-25 | 20 notices sent, the newest on 2026-11-25 | Messages the owner sends to Dot over iMessage are not in this record |
| Trading (paper) | 2026-11-21 | Paper trading days recorded daily to 2026-11-21 | Live trading is unproven |
| Morning brief | 2026-11-09 | Its schedule's last firing ended done | Switched off by the owner since |
| Evening check-in | 2026-11-08 | Its schedule's last firing ended done | Switched off by the owner since |
| The owner's iPhone (`phone_*` tools) | unproven | Only `phone_status` answered (2026-11-24); notices since say WebDriverAgent cannot be reached | **Experimental.** No tap, type or screen of the phone on record |
| Watchers | 2026-12-03 | 4 tells by the owner's 2 mail and 2 calendar watchers, 2026-12-01 to 03 (notice runs `run_mx4r1c2c_bfd2af`, `run_mx61ja2k_195431`, `run_mx62jx6v_62c38e`, `run_mx76qvqe_4a77b4`); the calendar's came 15 minutes before its event | The GitHub kind and the run action are not on record |
| Dot's own initiative | 2026-12-03 | 11 initiative runs, 2026-12-01 to 03: 9 finished their work (`run_mx43rgxd_8f740b` the first, `run_mx774b5k_132e02` the newest search for work) and 2 ended waiting for the owner's word (`run_mx50rrqm_e52e2f`, `run_mx78as9z_495cec`); none failed | |
| Meetings (Google Meet) | unproven | Both tries, on 2026-11-12, failed before Dot was admitted; none since | **Experimental.** Meet never worked live |
| Meetings (Teams, Zoom) | unproven | Not built | |
| The iPhone app (DotNext) | unproven | Being rewritten; not yet passed its parity list on the real phone, though paired and used daily | **Experimental** |
| Pages and chart cards shown in a DotNext chat | unproven | Fixture coverage for the inline card, the full-screen viewer and the chart cards; a simulator measure of the scroll | **Experimental**, as Dot Next is. The owner has yet to see them on the real iPhone |
| Products row, product sheet and Dot's bubble in a DotNext chat (items 2122 to 2124) | unproven | New: a fixture UI test of the row, the sheet and a question sent from it; the web's measured in a browser | **Experimental**, as Dot Next is. The owner has yet to see them on the real iPhone |
| The iPhone's calendars, reminders and location (`phone_calendar_*`, `phone_reminder_add`, `phone_location`, item 2051) | 2026-12-03 | 1 successful `phone_calendar_events` call on the owner's iPhone (`run_mx7b078t_6c81e3`, done) | One call is thin proof; adding an event or a reminder and the location are not on record |
| DotNext APNs and lock-screen Live Activity | unproven | The owner's phone is registered, and Apple accepted 17 Live Activity starts on 2026-12-03 (`apns_live_started` in the owner's log) | **Experimental.** That the lock screen shows them, their progress and end, and the Turkish alerts are not on record |
| A schedule's or watcher's check (item 1855) | 2026-12-03 | On the owner's Mac with a throwaway Dot: a check watcher told of a real file change twice, the second by its own look; a schedule's check kept one firing quiet and woke the next after the file changed, which started its run | Not yet used in the owner's own Dot |
| Dollar estimates (item 1856) | 2026-12-03 | The owner's Dot priced 7 days of its runs from the price list it fetched on 2026-12-02 (`GET /api/usage`: about $40 on 2026-11-30), the plan's models named as on a plan | Not compared with a provider's bill |
| Proof checks (`add_proof`, item 1853) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Spend caps (`[budget]`, item 1731) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Custom providers (`[providers.*]`, item 1949) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Flight search (`search_flights`, items 2146 and 2171) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Google Ads connector (item 2147) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Google Analytics 4 connector (item 2147) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Google Search Console connector (item 2147) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Canva connector (item 2461) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Higgsfield connector (item 2461) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Datadog connector (item 2461) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Plaid Dashboard connector (item 2461) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Railway connector (item 2461) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Otter.ai connector (item 2461) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Ahrefs connector (item 2461) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| MCP resource reads (`mcp_resource`, item 2029) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Loading a browser extension (`browser_extension_load`, item 2322) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Safari read and act (item 1959) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| An appearance described in chat (item 1656) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Objectives (`objective_*`, item 2068) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Continuing-work ledger (`pipeline_*`, item 2163) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Cua background driver (items 2007 and 2489) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Weekly harness trial (items 2550 and 2551) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Post mentions as tasks (item 2144) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Command schedules (item 2323) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Webhook routines (`POST /api/hooks/<id>`, item 1970) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Charts and product cards (`show_cards`, items 1967 and 2123) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
| Post-card Share (items 2356 to 2359) | unproven | No real run has used it (inventory of 2026-12-04) | **Experimental** |
<!-- maturity:end -->

## What Dot could not do

The rows above say what was proven to work; [IMPOSSIBLE.md](https://github.com/senoldogann/Dot/blob/main/IMPOSSIBLE.md) at the root of the repository lists the
tasks Dot was asked to do and could not (item 2484), each with the commit, roadmap item or line of these docs that
records the failure, why it failed and what would make it possible. Only a failure on record goes in it.

`dotx impossible check` runs each entry's check again, or one entry's with `--id <id>`, and prints a line per entry:
**still impossible**, **may be possible now**, **skipped** with its reason, or **failed** when its server could not be
reached (each request is tried three times; the command then exits 1). An MCP server's entry is checked without a
model and without writing anything to the service: Dot's own sign-in client opens the server with an `initialize` and
no token, follows the sign-in's metadata by GET through the MCP library's own discovery and checks, and stops before
the registration. "May be possible now" is a lead, not a proof: only a Sign in in Settings › Connectors proves it, and
the change that adds the service takes its entry out. An entry that needs the owner, a model or a sign-in in a browser
(a Meet call, the iPhone) is skipped and says what it needs. `tests/smoke/test_impossible_reachable.py` (marked
`internet`) runs the check of every server against the real services.
