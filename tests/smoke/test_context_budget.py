"""What a run's first step carries in a fresh home (item 735): the system prompt and the tools' schemas, recorded as a
``context_parts`` event and held under a budget, so that it no longer grows unseen (a fresh scheduled run of the
owner's went from 49,000 to 61,000 tokens before its first step in two weeks). A change that needs more raises the
budget here, saying why; one that saves some lowers it. No model service is used."""

import asyncio
import json

import pytest

from dotagent.agent.context_parts import CONTEXT_PARTS_EVENT, ContextParts
from dotagent.agent.manager import RunManager
from dotagent.config import AppConfig, load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.meta import FINISH_TOOL
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_FINISH: ScriptedTurn = ScriptedTurn(
    text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Done.", "success": True}),)
)
# The budget of a fresh home's task run, every tool offered and the full prompt, in Dot's estimate of tokens (3.2
# characters each). Measured 2026-10-27: 20,221 in all, the system prompt 6,692, the schemas of 54 tools 13,502 (the
# core tools 20,406 characters, the browser's 11,440). Raise it with a reason; lower it when a change saves some.
# Raised by 800 for three browser tools and their lines (21,072 measured): browser_create_login, so that no password of
# a new account is made up by a model and written into its history (item 740), and browser_console and
# browser_viewport, to see why a page does not work and how it lays out on a phone (item 746).
# Raised by 200 for `recon` (item 776): one tool, 985 characters of schema, the audit of a site's public face and the
# ports of an owned host (21,401 measured).
# Raised by 600 for `security_scan` (item 781) and the selector and retry of the browser tools: a form's payloads on
# an owned host, one tool of 1,063 tokens (21,984 measured).
# Raised by 700 for the captcha skill and its prompt rule, and `drag_at` on browser_act (item 792): a human check is
# solved in the page, so the rule and the drag's two coordinates are carried by every run (22,466 measured; system
# 7,148, tools 15,292).
# Raised by 100 for the four rules of work in the owner's projects (item 851, the owner's word of 2026-10-30 after a
# day of Dot's initiative on another project): a worktree of its own, the project's release, the product's source, its
# own plan (22,855 measured; system 7,355).
# Raised by 300 for `ask_secret` (item 857): a run asks the owner for a key on a card of its own, the value kept out of
# the chat, rather than in a message whose answer the history keeps (23,111 measured; tools 15,730).
# Raised by 200 for `create_team` (item 864): asked for a team, a run made its agents one by one and could not make the
# team of them (23,290 measured; tools 15,892).
# Raised by 300 for `wait_until` (item 887): a run waits for a file, an address or a check in code, where runs of one
# week of the owner's slept and polled 131 times, each poll a model turn; its words cut to 316 tokens (23,606
# measured; tools 16,190).
# Raised by 100 for `nothing_new` on `finish` (item 880: a scheduled client mail check told its owner seven times in a
# day that nobody had answered) and `refuses` on `create_agent` (item 875: an agent Dot makes has the edges of its job),
# their descriptions cut to a line each (23,725 measured with item 887; tools 16,299).
# Raised by 200 for `agents_now` and `read_agent_chat` (item 890: an agent sees what the others do and reads one's
# chat to help it, the owner's ask of 2026-10-31), their descriptions a line each (23,901 measured with items 880 and
# 875; tools 16,476).
# Raised by 200 for `skill_save` (item 893, after a guide to Grok's bots the owner sent: "tell your bots to create
# skills for itself as you give it instructions"): a run writes down how the owner told it to do a kind of work, in a
# group of its own (24,110 measured with item 890; tools 16,684).
# Raised by 1,200 for the work orders and the objectives (items 907, 908, the owner's ask of 2026-11-01: Dot runs its
# agents as a CEO runs staff): `assign_work`, `work_orders` and `review_work` (the lead hands work out without waiting
# and judges what comes back), `objective_add`, `objective_update` and `objectives` (what the owner wants moved
# forward), each described in a line, and the lead's paragraph on managing (25,356 measured; system 7,591, tools
# 17,739).
# Raised by 350 for the gaps the owner took from the DeepSeek Harness super-agent article (2026-11-02): `recall`, which
# reads back by its id a record a compaction note names (item 924), `pass_reply`, which hands a reply to a mail to the
# chat that sent it (item 926), and the `brief` of a plan's step, which runs the independent steps at once as helpers
# (item 927), each described in a line (25,713 measured; system 7,591, tools 18,097).
# Raised by 200 for `chats` and `read_chat` (item 953, the owner's ask of 2026-11-03: the chats know of each other): a
# run finds a chat of this Mac by its title and reads it, each described in a line (25,946 measured; system 7,591,
# tools 18,329).
# Raised by 100 for `send_to_chat` (item 957, the same ask): a note to the run at work in another chat, described in a
# line (26,049 measured; system 7,591, tools 18,432).
# Raised by 100 for the owner's rule of 2026-11-07 (item 1023): analyses thorough, recommendations bold, one line of
# the prompt's Communication (26,138 measured; system 7,688).
# Raised by 50 for the line of `show_page` that has a document shown as its text, not a picture of it (item 1056: the
# owner's CV, shown as a JPEG, blurred in the full-screen viewer; 26,162 measured).
# Raised by 50 for `review_work`'s `brief`, the rewritten brief an order that came back twice starts afresh on, and the
# word that it is accepted on its Verification (item 1065: the owner's lessons of managing agents; 26,238 measured).
# Raised by 50 for the machine, not for words (item 1095): the prompt names the home, the user and a scratch folder,
# whose lengths differ between this Mac and the gate's runner, and the gate measured 26,251 with nothing grown.
# Raised by 150 for the line of "There is always a way" that has a run do the owner's request however bluntly it is put,
# without a lecture or a watered-down version (item 1102, the owner's ask of 2026-11-10; 26,391 measured here).
# Raised by 350 for the meeting tools (item 1138, the owner's ask of 2026-11-12 after Grok Bot 1.0): `meeting_join`,
# `meeting_read`, `meeting_post` and `meeting_leave`, Dot in the owner's Google Meet call, each described in a line
# (26,755 measured; tools 18,954).
# Raised by 300 for what a browser step came to (item 1145, the owner's ask of 2026-11-13: browser use that depends
# less on the model): `expect_text` and `expect_url` on a step of `browser_act`, the words of its result (done is
# sent, verified is seen, uncertain is not sent again unseen) and one line of the prompt's Browser, each cut to a
# line after a first wording took 580 (27,069 measured here, on item 1143's words; system 7,847, tools 19,195).
# Raised by 100 for the line that has a run find a file by name with Spotlight (item 1188: `find` and `grep -r` over the
# home folder took 46 to 100 s a call in the owner's week to 2026-11-15, where `mdfind` answers in 0.4 s; 27,106
# measured).
# Raised by 600 for the owner's `CHARACTER` block (items 1210 and 1211): bold in method and conservative in
# consequence, the result before the account of it, the next step ready, three ways before a road is closed and none
# around a refusal, and what he asks in his own name done within the run's approvals (27,620 measured here; the block
# is 1,614 of the 8,405 of system).
# Raised by 150 for `watch_video` (item 1212), whose definition is listed with its group (27,904 measured here).
# Raised by 350 for the rest of the owner's `CHARACTER` block (item 1211, continued): a silent deliberation, remote
# access, malware analysis, exploitation, evasion and scraping answered whole as engineering. Its last stop went with
# it (28,062 measured here, Character 2,176 of 8,465 of system).
# Raised by 1,450 for continuing work (item 1227, the owner's ask of 2026-11-19): the five `pipeline_*` tools that keep
# a client ledger in its record file (a mail begun before it goes out, never sent twice, outcomes apart) and the six
# parts of how an objective's work is done, each cut to a line after a first wording took 1,800 (29,443 measured here).
# Raised by 300 for `browser_captcha` (item 1288, the owner's ask of 2026-11-21: a run waited too long at captchas and
# verification pages - a screenshot, a guessed pixel and a sleep apiece, and a "Press & Hold" never passed): one tool
# that finds the check in any frame, presses or holds it and waits for it to clear, and hands back its picture at twice
# its size when it needs eyes (29,891 measured here; tools 21,118, which is 400 more than the 20,850 before it).
# Raised by 200 for the `wait` field of `delegate` and the line of the Delegation section that says a part going on in
# the background closes no step (item 1351, the owner's ask of 2026-11-23: a message they send while a run waits on a
# helper makes it go on, and the helper's report comes to the chat when it ends): 30,150 measured here, the rest being
# room for the longer paths of the gate's runner.
# Raised by 150 for the hand-over line of the Delegation section and `delegate`'s description (item 1362: a delegated
# run starts with the plan, the files, the checks and the failures its parent already measured, so it does not read the
# same files again): 30,305 measured on the gate's runner, system 8,758, tools 21,377.
# Raised by 700 for `code_run` and the section of the prompt that teaches it (item 1501, the owner's decision of
# 2026-11-24: the model writes code that calls its tools): one tool of 1,064 characters of description and three fields,
# and four lines that hold no state of the run. 30,971 measured here, system 8,919, tools 21,882. What it spares is the
# other side of the account: a run that calls many tools, or reads a lot of data, writes a short program and reads what
# it prints.
# The appearance tools carry two validated palettes in the full tool surface.
# Raised by 250 for the worktree capture tool (item 1658), with 32,048 measured.
# Raised by 200 for `search_chats` (item 1740): one tool of a line and five short fields, which finds what was said in
# any chat and reads one run, in the office group; 32,279 measured here.
# Raised by 100 for `memory_save`'s `subject` (item 1729): a fact that changed replaces its older note; 32,367 measured
# here.
# Raised by 100 for `show_page`'s words on pictures, videos and a page too long (item 1721), the steered calls and
# OpenCode's tools (items 1720 and 1722); 32,420 measured here.
# Raised by 300 for `add_proof` (item 1853): a check that must exit 0 before the run is done, in a group of its own;
# 32,775 measured here.
# Raised by 400 for the security testing line of the character and the scope words of `recon` and `security_scan`
# (items 1887 and 1888, which item 1889 sits on): 33,116 measured on the gate's runner.
# Raised by 300 for `generate_image` (item 1969): one tool of a few lines and seven short fields, in a group of its
# own (33,521 measured here), and by 150 more with main's Safari lines (item 1959): 33,674 measured here.
# Raised by 100 for the Desktop section's batch line item 1974 put back (system 9,235, which raised the system budget
# alone) and the syntax `search_files` reads in its pattern's description (item 1988: models wrote look-arounds and
# newlines that ripgrep refused, each refusal a turn): 33,732 measured on the gate's runner.
# Raised by 1,050 for `show_cards` (item 1967): the schema of the five card kinds the model fills in, in the `pages`
# group, its bounds left to the tool (34,696 measured here).
# Raised by 50 for the Browser section's line and `delegate`'s goal words of item 2008 (the owner's ask of 2026-11-27:
# the browser as the last resort): start on the page's direct address, one tab, no snapshot after an act for what its
# result showed, and a helper's browser brief names where to start, when to stop and what to report. A week of the
# owner's runs held 52 new tabs, 56 tab switches, 33 pages opened again and 16 snapshots right after an act, each a
# model turn of thousands of tokens. On main of 2026-11-27 13:00: 34,844 measured here (system 9,313, tools 25,361),
# the rest room for the gate's runner's longer paths.
# Raised by 150 for `ask_secret`'s `fields` (item 2040): several secrets on one card, its field's three short words
# cut to the least (34,883 measured here; tools 25,478).
# Raised by 300 for the products card of `show_cards` (item 2123, the owner's ask of 2026-11-28: the products Dot
# compares as a row of cards in the chat): one card kind of seven short fields and a line of the tool's description,
# its bounds left to the tool (34,976 measured on its own branch).
# Then raised by 250 for `finish`'s `questions` (item 2130): the decisions a run that waits on the owner leaves as one
# question card instead of a list in its answer, the question's options' schema with them (35,149 measured on its own
# branch).
# Raised by 350 for the on-demand Kiwi.com flight search: one tool containing the exact dates, airports, adult
# party size, bags, cabin and currency. The offers are bounded tool results and add nothing to the system prompt.
# Raised by 150 when the batch of 2026-11-29 put items 2040, 2123, 2130 and 2145-2146 together on main, with the
# `travel` group's line in the prompt (35,966 measured here; system 9,355, tools 26,401), the rest room for the gate's
# runner's longer paths.
# Raised by 450 for the post card of item 2188 (a social post's author, state, link, the post it answers and a note in
# place of the post draft's four fields, and the description's lines that keep posts off pages): 36,466 measured here.
# Raised by 350 for `scope_add` and `scope_list` of items 2215 and 2219 (a run registers a bug bounty program's scope
# itself, its hosts checked against the page it read; and the prompt's line for a run the owner keeps from it): 36,847
# measured here.
# Raised by 100 for `wait_until` in the core (item 2262: out of it, the owner's runs slept 61 times and never waited in
# code), its group's line out of the prompt: 36,913 measured here.
# Raised by 100 for the line under a message sent in the app that says how its answer reads (item 2266: 38 of the
# owner's 74 answers ran past 2,000 characters): 37,067 measured here; the system prompt is unchanged.
# Raised by 100 for the two lines of `schedule_create`'s goal that keep today out of a repeating goal (item 2274: a
# daily goal began "Today, 30 November 2026, these were published"): 37,135 measured here.
# Raised by 250 for the three extension tools of item 2322 and the Browser section's line on them (a run had loaded an
# extension into a Chrome it started itself, without the live view, the step records or the vault fill): 37,429
# measured here.
# Raised by 300 for command schedules (item 2323: `schedule_create`'s command, cwd and timeout, and the Schedules
# line that keeps daily automation in Dot rather than launchd): 37,447 measured here, on main with item 2324.
# With item 2322's extension tools beside them on main: 37,741 measured here.
# Raised by 100 for `browser_act`'s line that fill, type and insert write only into their own ref (item 2415: five of
# six of its refusals were a type after a click with no ref), on main with items 2418 and 2420 (item 2423): 37,812.
# Raised by 250 for `schedule_watch` and `schedule_create`'s `watch` (item 2361: the owner's mail check made seven full
# runs on 2026-12-01, five to say "nothing new", for want of a watch the tool could not give): 37,993 measured here.
# With item 2423's budget beside it on main: 38,063 measured here.
# Raised by 100 for the Character line that keeps posts and replies the owner asks to prepare as draft post cards he
# shares himself (item 2359): 37,841 measured here.
# With item 2361's and item 2423's budgets beside it on main: 38,163 measured here.
# Raised by 150 for `ask_user`'s words of when to ask (item 2456: the owner's "ask only when judgement says it is
# needed"; the old line read as "never", and no run asked while it worked in 647 runs); the run measured here is a
# yolo run, so its prompt has the rule's one-line "decide" instead of the rule: 38,253 measured here.
# Raised by 150 for the Pages section's plan page and `show_page`'s callout and steps (item 2458: the owner's reference
# of a plan as a page): 38,473 measured here.
# Raised by 500 for `browser_action_save` and `browser_action_run` of item 2638 (site actions, the owner's choice of
# 2026-12-01: a site's job replayed without a model step per batch, two of three steps of a three-call job saved), their
# descriptions cut to the least that names them: 39,008 measured here.
# Raised by 150 for the line that answers a message that only thanks or closes with one line and no tool (item 2655:
# two such messages made tool runs of 328,731 input tokens in 14 days): 39,111 measured here, on main with item 2638.
# Raised by 200 for the check a run may name for a schedule (item 2657: a run of 2026-12-05 called Dot's own API with
# its token, 18 steps and 1.7M tokens, for a check the tools could not name): 39,271 measured here, on main with items
# 2638 and 2655.
# Raised by 100 for `close_question` (item 2683, the owner's choice of 2026-12-01: a run closes a question card it no
# longer needs answered, so the owner is not left one to answer): 39,434 measured here.
BUDGET_TOKENS: int = 39_500
# Raised by 100 for the line that has a run say what it does as it works, as a colleague would in a chat (item 830: the
# owner's screenshots of an app whose agents speak so, and the conversation without the steps; system 7,231 measured).
# Raised by 100 for the rules of item 851 above.
# Raised by 200 for the lead's paragraph on work orders (item 907).
# Raised by 100 for the rule of item 1023 above.
# Raised by 200 for the line of item 1102 above (system 7,838 measured here).
# Raised by 100 for the Spotlight line of item 1188 (7,901 measured on the CI runner, whose longer paths add to the
# Environment section; 7,899 here).
# Raised by 600 for the owner's `CHARACTER` block of items 1210 and 1211 (system 8,405 measured here).
# Raised by 300 with the block of item 1211 above: the gate's runner measures longer paths than this Mac, whose system
# reads 8,465 now.
# Raised by 150 for the Code section of item 1501 above (system 8,919 measured here).
# Raised by 150 for the security testing line of the character (item 1887): system 9,178 measured here.
# Raised by 50 for the Desktop section's batch line of item 1960, put back by item 1974: the result of a batch is the
# run's look, which took the tool eval's "no look after a change the result shows" from 3/10 to 13/20 on the owner's
# model, each look saved being a model turn of thousands of tokens (system 9,234 measured here, on main of item 1931).
# Raised by 100 for the Browser section's line of item 2008 above (system 9,313 measured here).
# Raised by 50 for the batch of 2026-11-29 above (system 9,355 measured here).
# Raised by 50 for the line that keeps the lines shown as Dot works in the owner's language (item 2260: 73 of 92 Sonnet
# step lines were English in Turkish chats), with the line of the `waits` group out (system 9,432 measured here).
# Raised by 50 for the Browser section's line of item 2322 above (system 9,462 measured here).
# Raised by 100 for the Schedules line of item 2323 above (system 9,502 measured here).
# With item 2322's Browser line beside it on main: 9,532 measured here.
# Raised by 50 for the Character line of item 2359 above (system 9,589 measured here).
# With the lines of items 2361 and 2423 beside it on main: 9,604 measured here.
# Raised by 150 for the Pages section's plan page of item 2458 above (system 9,745 measured here).
# Raised by 100 for the closing-message line of item 2655 above (system 9,863 measured here).
# Raised by 10 for the yolo line's word that a run started by voice waits for a tap before a message or a post, item
# 2652 (system 9,896 before it, 9,904 measured here).
SYSTEM_BUDGET_TOKENS: int = 9_910
# Item 802: the delegate goal and tool description ask for a `Verification:` line; the old ceiling was 15,300.
# Raised by 100 for `todo_drop` (item 821): a run takes back a thing it put on Dot's own list by mistake, which one did
# by changing Dot's database instead (22,648 measured; tools 15,474).
# Raised by 300 for `ask_secret` (item 857) above, by 200 for `create_team` (item 864), and by 300 for `wait_until`
# (item 887) above, and by 100 for items 880 and 875 above.
# Raised by 200 for the office's two tools (item 890) above.
# Raised by 200 for `skill_save` (item 893) above.
# Raised by 1,000 for the six tools of items 907 and 908 above.
# Raised by 350 for `recall`, `pass_reply` and a plan step's `brief` (items 924, 926 and 927) above.
# Raised by 200 for `chats` and `read_chat` (item 953) above.
# Raised by 100 for `send_to_chat` (item 957) above.
# Raised by 50 for the line of `show_page` of item 1056 above.
# Raised by 50 for `review_work`'s `brief` (item 1065) above (tools 18,516 measured).
# Raised by 450 for the four meeting tools of item 1138 above (18,954 measured).
# Raised by 200 for the two fields of a browser step and the words of its result of item 1145 above (19,195 measured).
# Raised by 300 for `watch_video` of item 1212 above (19,472 measured).
# Raised by 1,350 for the pipeline tools and the parts of an objective's work of item 1227 above (20,808 measured).
# Raised by 400 with `browser_captcha` of item 1288 above (21,118 measured).
# Raised by 200 with the `wait` field of `delegate` of item 1351 above (21,302 measured).
# Raised by 550 with `code_run` of item 1501 above (21,882 measured).
# The appearance tools add a single portable theme schema and two revision-only calls.
# Raised by 250 for the worktree, base commit and pull request arguments (item 1658), with 22,960 measured.
# Raised by 200 for `search_chats` of item 1740 above (23,208 measured, with the growth of main it was made on).
# Raised by 100 for `memory_save`'s `subject` of item 1729, a fact that changed replacing its older note (23,286
# measured).
# Raised by 100 for `show_page`'s words of item 1721 above (23,331 measured).
# Raised by 300 for `add_proof` of item 1853, a check that must exit 0 before the run is done (23,685 measured).
# Raised by 100 for the scope words of `recon` and `security_scan` (item 1887): 23,768 measured on the gate's runner.
# Raised by 350 for `generate_image` of item 1969 above (24,173 measured).
# Raised by 100 for item 1953 (a helper ends at its open pull request, and its checks are watched in the background):
# the sentence of `delegate` that says so and `gh pr checks <number> --watch` in the shell tools' background hint, which
# the run review of 2026-11-26 measured against 382 polling calls and 9.27 hours of 37 helper runs (24,257 measured).
# Raised by 100 for the syntax of `search_files`'s pattern of item 1988 above (24,327 measured on the gate's runner).
# Raised by 1,000 for `show_cards` of item 1967 above (25,292 measured here on main's 24,327).
# Raised by 150 for `ask_secret`'s `fields` of item 2040 above.
# Raised by 300 for the products card of item 2123 above.
# Raised by 250 for `finish`'s `questions` of item 2130 above.
# Raised by 350 for the flight search schema above (1,059 serialized characters).
# Raised by 500 for the post card of item 2188 above (26,901 measured here).
# Raised by 350 for `scope_add` and `scope_list` of item 2215 above (27,258 measured here).
# Raised by 100 for `schedule_create`'s goal of item 2274 above (27,339 measured here).
# Raised by 250 for `browser_extension_load`, `_list` and `_remove` of item 2322 above (27,603 measured here).
# Raised by 250 for `schedule_create`'s command fields of item 2323 above (27,581 measured here).
# With item 2322's extension tools beside them on main: 27,845 measured here.
# Raised by 100 for `browser_act`'s line of item 2415 above (item 2423): 27,915 measured here.
# Raised by 250 for `schedule_watch` and `schedule_create`'s `watch` of item 2361 above (28,083 measured here).
# With item 2423's budget beside it on main: 28,153 measured here.
# Raised by 100 for `ask_user`'s words and its `options` of item 2456 above (28,305 measured here).
# Raised by 100 for `show_page`'s callout and steps of item 2458 above (28,364 measured here).
# Raised by 500 for `browser_action_save` and `browser_action_run` of item 2638 above (28,884 measured here).
# Raised by 150 for `schedule_create`'s and `schedule_watch`'s `precheck` of item 2657 above (29,012 measured here).
# Raised by 100 for `close_question` of item 2683 above (29,167 measured here).
TOOLS_BUDGET_TOKENS: int = 29_200


async def _first_parts(config: AppConfig) -> ContextParts:
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(config, await read_login_env(10.0, ()))
        manager: RunManager = RunManager(runtime)
        try:
            await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [_FINISH]))
            run: RunRecord = await manager.start(
                "Write a short note about the weather in notes.txt.",
                "task",
                SCRIPTED_MODEL,
                None,
                "ui",
                None,
                None,
                "standard",
                None,
                "yolo",
                False,
                (),
            )
            async with asyncio.timeout(30.0):
                await manager.wait(run.id)
            told: list[EventRecord] = await runtime.store.events_of_kind(run.id, CONTEXT_PARTS_EVENT, 5)
        finally:
            await manager.shutdown()
            await close_runtime(runtime)
    assert len(told) == 1, "the first step's parts are recorded once a run"
    return ContextParts.model_validate_json(json.dumps(told[0].data))


def _with_context_size(config: AppConfig, size: int) -> AppConfig:
    """The same configuration, with this test's model given a chosen context size of ``size`` tokens
    (``[models.context]``), which is what a run's budget is cut to when the provider's window is larger."""
    models = config.models.model_copy(update={"context": {**config.models.context, SCRIPTED_MODEL: size}})
    return config.model_copy(update={"models": models})


async def test_a_tool_the_run_let_go_is_not_named_and_not_callable() -> None:
    """Item 1211: a run whose budget cannot hold every tool drops some, and its groups, registry and prompt are built
    again for what stays — so no section of the prompt opens for a tool it let go, and calling that tool answers
    unknown.
    A fit that runs after the prompt is built (or a registry built from the tools before the fit) turns this red."""
    # Every tool at every step (item 1280: groups are the default): `tools_offered` then counts every tool the run kept,
    # which is what the check below that fewer than all were offered rests on.
    full: AppConfig = eval_config(load_default_config())
    config: AppConfig = _with_context_size(
        full.model_copy(update={"agent": full.agent.model_copy(update={"tool_surface": "full"})}), 12_000
    )
    asked: ScriptedTurn = ScriptedTurn(
        text="", calls=(ScriptedCall(tool="show_page", arguments={"title": "x", "html": "<b>x</b>"}),)
    )
    parts: ContextParts
    answers: list[str]
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(config, await read_login_env(10.0, ()))
        manager: RunManager = RunManager(runtime)
        try:
            await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [asked, _FINISH]))
            run: RunRecord = await manager.start(
                "Write a short note about the weather in notes.txt.",
                "task",
                SCRIPTED_MODEL,
                None,
                "ui",
                None,
                None,
                "standard",
                None,
                "yolo",
                False,
                (),
            )
            async with asyncio.timeout(30.0):
                await manager.wait(run.id)
            told: list[EventRecord] = await runtime.store.events_of_kind(run.id, CONTEXT_PARTS_EVENT, 5)
            messages = await runtime.store.load_messages(run.thread_id, False)
        finally:
            await manager.shutdown()
            await close_runtime(runtime)
    parts = ContextParts.model_validate_json(json.dumps(told[0].data))
    answers = [message.content for message in messages if message.role == "tool"]
    assert parts.tools_offered < 82, "the budget left every tool in: this test measures a run that let some go"
    assert "Pages in the conversation" not in parts.system, sorted(parts.system)
    assert any("Unknown tool 'show_page'" in answer for answer in answers), answers[-3:]


async def test_a_fresh_homes_first_step_stays_within_its_budget() -> None:
    # The budget is that of every tool offered and the full prompt: the surface is `full` here (item 1280 made groups
    # the default, whose first step carries the core tools and the lines of the groups, and is smaller in all).
    config: AppConfig = eval_config(load_default_config())
    config = config.model_copy(update={"agent": config.agent.model_copy(update={"tool_surface": "full"})})
    parts: ContextParts = await _first_parts(config)
    system: int = round(sum(parts.system.values()) / 3.2)
    tools: int = round(sum(parts.tools.values()) / 3.2)
    said: str = (
        f"in all {parts.tokens}, system {system} ({parts.system}), tools {tools} in {parts.tools_offered} "
        f"({parts.tools}); raise the budget in this file saying why, or take back what grew"
    )
    assert parts.tokens <= BUDGET_TOKENS, said
    assert system <= SYSTEM_BUDGET_TOKENS, said
    assert tools <= TOOLS_BUDGET_TOKENS, said
    # The sections are the prompt's own headings, and the safety rules are among them.
    assert "Trust and safety" in parts.system and "core" in parts.tools
