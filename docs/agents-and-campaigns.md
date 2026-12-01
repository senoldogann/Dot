# Bots and campaigns

## Bots

**The Bots page** is in three parts, one shown at a time and the last one kept in this browser (item 1136): **Bots**
(Dot and your bots as cards, then the ready-made bots and teams), **Teams** and **Orders** (the work orders). **New bot** stands beside the tabs; **New team**, **Import a bot** and **Handoffs** are under the "…"
next to it.

**The instructions writer** (item 2150) writes a bot's instructions for you: **Write instructions** under the
instructions of the new-bot dialog, of the bot editor and of the iPhone app's new bot, or **Create** with the
instructions left empty, sends the bot's name, its role line, what you said it should do (in the editor, what the
instructions box holds) and the actions it may use to the **Bot instructions writer** of Settings › Models
(`[models] instructions_writer`, the main model when none is chosen) in one question (`POST /api/agents/instructions`,
nothing saved). The answer is an instruction set in your language: its role and goal, its scope (what it does and never
does), the actions it should use and when (only those it has), numbered steps each with a check, how it reports, when it
asks you (before money, credentials, public posts, messages in your name, privileges or system settings, where Dot
stops for your approval anyway, so it never claims a power it lacks) and a table of failures and their fixes. The draft
is read by the skill lint (item 2090): one that lacks a check on a step or the failures table is sent back once with what
it lacks, and what the second still lacks is said under the box. The draft stands in the box to be read and edited, a
press writes it again, and the bot is saved with the text as you left it, at the next Create or Save. The prompt is one
versioned constant (`dotagent.agent.instructions_writer`, its version in the answer), and the daemon's log says each
draft's model, calls and tokens (`bot_instructions_written`; a draft for a bot with every action sends about 4,800
tokens).

A bot is a profile you make for a kind of work: a name, a role in one line, instructions, and bounds for its runs (a
model, a reasoning level, approvals, the actions it may use (its tools); each left out takes the configured one, and **All actions**,
over the actions' boxes, means every tool, any added later too: a bot with every tool opens with every box ticked,
every box ticked saves as every tool, a bot that names each tool there is keeps them named through a save until you
tick All actions yourself, and none ticked is refused, item 512) and a look: a shape, a rest expression and a colour of
the character (see the design system); the model is picked on the chat settings' list of models, in the editor and on
the iPhone app's Model page alike (item 2074): **Main model** on top, the favourites, the providers as sections that
fold (the chosen model's open), a tick on the one chosen and a search; the look is picked in the editor's Look field with a moving preview, worn as a still face
wherever the bot shows, and until you choose one the shape and colour its id's hue gives it (`PUT
/api/agents/{id}/look` sets the look alone; Dot's own is the "Dot's look" card of Settings › General, kept by the daemon
for every browser: its face and **Change**, which opens the picker and Save). **Bots** in the sidebar lists Dot first and then your bots, each with its newest chat; **New
bot** opens the editor; a bot's page greets with its face and role, takes a message for it ("Message Scout") and
keeps Edit and Delete in the bar, and under its box lists its routines and what it learned (item 1266: the folds of
its chats, its actions, its orders and its messages left the page). A bot is one conversation (item 1233, the owner's word of
2026-11-19 after Grok Bot, whose bots are each one ongoing chat: "a bot has one purpose, and its chat is used all the
time"): its home chat is the newest of the chats that are its own — each chat a message to it reached, which the daemon
binds to it (`threads.agent_id`), staying its own whichever run comes last in it, a message you send there going to
that bot alone — or, for a bot the owner chatted with before that binding existed, the newest chat of yours with
it, whose latest run is the bot's (the daemon names it, `home`
in `GET /api/agents` and `GET /api/agents/{id}`, not one a routine, a watcher, Dot's initiative, a lead's work order
or the bots' work among themselves started, nor a team's or a campaign's), its row in the
bots' menu of the sidebar opens that chat, and its page's box goes on in it
(item 898): to the run at work while there is one, queued or steered as Settings › General › Messages says, and the
chat opens. Under the box, **Open your chat with Scout** leads back into it. **New chat** in the page's "…" is the one
way to leave the conversation (item 1279: a bot has one chat, so the home has no such button):
it starts the next message afresh (the way back hides until then); that chat is then the newest, and the conversation
from there on.
Chats deleted in the sidebar may take the conversation with them: the menu's row and the open page then name the one left. With no chat yet, the row opens
the page, whose first message starts the conversation. In a chat with a bot, its name in the bar opens its page
(item 1234), where its role, routines and what it learned are. The box of that page has the home's Mode, Model, Reasoning and Options
pickers (item 426), starting from the bot's own: its model, its reasoning level and its approvals, not what this
browser has chosen for the home's box; the mode starts on Auto, as the home's does, the message's words settling it, and
`/auto`, `/task`, `/chat` and `/research` name one (item 513); the mode, model, reasoning level and approvals chosen
there go with that message, in place of the bot's own for that run, and leave the home's choices as they were. Fast
mode and goal mode are the home's own, shared with it in this browser: the bot has no bounds for them, and turning one
on there turns it on in the home's box too. The home composer offers a Bot menu once a bot exists, Dot by default. A bot made with **Create bot** meets
you at once (item 993, `POST /api/agents/<id>/welcome` with the language your browser reads): its first chat opens
with a message of the bot's own, in your language (item 1962): who it is, what it will do for you from its role and
instructions, and the one question whose answer it needs most to start. It is one answer on the fast model whose goal
asks it to call no tool (the bot keeps its tools; only that sentence holds it), so it is there within seconds, on
the web page and on the phone; the goal Dot gives that meeting (a run of source `welcome`, in a chat named after the
bot) is not drawn as a message of yours, nor taken as your instruction by a reviewer, in that run or a later one of
its chat, since it holds the bot's name and role, which a run may have written. A bot that has had a chat has met
you already (409), and Dot has its own first conversation (item 420).
A run of a bot opens its system prompt with the bot's own section ("You are Scout, an agent the owner made: ..."
and your instructions), ahead of Dot's rules, which still hold; its tools are the ones the bot names plus finishing,
asking you and turning tool groups on, and the tools of an MCP server you pick for its message, or picked for an earlier
message of its chat (item 415): your pick widens the bot's bounds for that chat; a server the model only called does
not. A bot with neither `shell` nor `terminal_open` is told in its prompt that no command runs in its run, and to do
that work with the tools it names (item 936): Dot's ways of working name the shell first. A run it delegates a part to (`delegate`) is bound to the bot's tools too, without the servers picked for a
message, and carries the bot's id (item 553). Ask the delegated run to end with a `Verification:` section: the
command or check it ran and the answer. A report without one, or with one that holds no check (a word or two,
"none"), is marked as a claim (item 1065), so the sender does not close a plan
step on trust alone. The run's page names the bot in the bar's breadcrumb, with its badge, the name a link to its page (items 1234 and 1329); its rows in
the sidebar wear its face (items 1327 and 2256), and it has a row of its own among the sidebar's Bots (item 2256) and those on the home's Today strip the face. A routine can run as one of your bots (its **Bot** in Settings › Scheduled tasks, item
462; see [Memory and schedules](memory-and-schedules.md)). Deleting a bot leaves its chats, its lessons and its
learned skills to Dot, and switches its routines off ("switched off: its agent was deleted"), as Dot's with no bot
named, so that none goes on firing with every tool; one you switch on again runs as Dot, or as the bot you then pick
in its form. The dialog says how many of them it switches off: the ones on. A message you queued for it goes with it
(item 899): it would start as Dot. No bot takes Dot's name, made by you or by a run, nor is a run's bot made with
a secret Dot holds in its words: they are masked (item 899), and the card that asks you whether to make one shows its
tools, its model, what it never does and its instructions, not its name and role alone. The bar of a bot's page names the bot
as the page's heading, as the tab does ("Scout · Bots · Dot"), and holds one **…** (item 993) with **Edit**,
**Export**, **Pause** (or **Resume**) and **Delete**. Edit opens the editor at the top of the page, not
where the greeting stood. **Pause** (item 465; `POST /api/agents/<id>/pause`, and `/resume`) keeps the
bot's routines from starting anything by themselves until **Resume**: the list and the page say "Paused", and its
routines' rows "<name> is paused" on their one line (see [Memory and schedules](memory-and-schedules.md)). What you send the bot, **Run
now** of one of its routines and the messages of other bots still reach it, and runs already working go on, each with
its Stop. Saving the bot in the editor, or a restart, keeps the pause; Dot is paused by switching its routines off.

The Bots tab holds **Your bots**, with its count, and under it **Add ready-made bots**, which shows the teams or
the single bots, one of the two at a time (**Teams** first; the one chosen last while the app is open); **Your
teams**, with their count, are the Teams tab (items 509, 610 and 1136). Your bots are a grid of compact cards, as many across as the page has
room for, two to four, and one on a phone: the face, the name over the role, each on one line ("Made by Dot" and
"Paused" go under a name too long to share its line, item 782), and under them the title of the bot's newest chat
(the chat's own, as you may have renamed it) with how long ago it began, or that it has none. Your teams are wider
cards, two across at most, each as wide as two of the bots' columns. Dot's card names Dot's newest chat of its own (item 633): one that is not a bot's, a campaign's or a team's,
which their own cards name. How long ago keeps up with the clock while the page stays open, and the list is read again
when a run starts or ends. The card is the way to the bot's page, and says "Paused" and "Made by Dot" as the page
does; Dot's opens the chats.

A bot can start from a template (item 315). **Single bots** shows Dot's own fourteen under **Dot's own**: Sales
Outbound, Talent Scout, Paid
Media, Expense Manager, Product Performance, Bug Reproduction, Account Health, Chief of Staff, Reviewer, Research Desk,
Competitor Watch, Release QA, Copy Editor and Design Critic, each with
its face, its role, what it needs of the Mac and
the routine it suggests. **Use template** makes the bot and opens its page; it is then a bot like any other, to
change in the editor. Eleven templates first ask what their bot's first run would otherwise have to ask you (item
876), three questions at most (Sales Outbound: whom you sell to, what you offer them, where; Release QA: which
address, which test account by its name, which steps must always work): your answers go at the end of the bot's
instructions, each after its question, under "What the owner told you when making you"; a blank one is left out, and
**Skip** makes the bot as the template has it. An answer that holds a secret is refused, as in a bot's file (a
password is asked for when it is needed). Paid Media, Expense Manager and Design Critic ask nothing and make
the bot in one click. Every template names the tools its role leans on (item 425), and its card counts them under
**Actions** (a 40 px row to tap on a phone) and lists the names a click below it, a tool this home does not have (its
group off in the configuration, or its app not here) struck through with the reason; the bot one of Dot's own makes,
alone or in a ready team, has every tool all the same (a catalogue bot has only the actions its card lists, below; item 2242, your word of 2026-11-30: every bot has all of Dot's rights until
you narrow them on its page). Every template's instructions also say that what
leaves the Mac for a person is a draft for you to send (`draft_message`, see [Drafts](runs.md#drafts)). Sales Outbound,
Talent Scout, Paid Media, Product Performance, Research Desk, Competitor Watch, Release QA and Design Critic name the
web, Dot's Chrome, files, memory, plans, pages and `draft_message`, none of which drives Mail, Messages or a terminal; a
Send pressed on a web page is an external send, under your approvals. Copy Editor names the same without the web and
Chrome. Chief of Staff and Account Health add `apple_script`, the way into Mail and Calendar. Expense Manager adds it
with `shell` for the folders the receipts sit in; Bug Reproduction and Reviewer run things, so they name the shell and
the terminal's tools, and the Reviewer names no web at all. Ten templates suggest a routine (item 464): Sales Outbound
and Account Health on weekdays at 9:00 and 8:30, Chief of Staff on weekdays at 7:30, Paid Media every day at 8:00,
Talent Scout on Mondays at 10:00, Product Performance and Competitor Watch on Mondays at 9:00 and 8:00, and Expense
Manager, Release QA and Reviewer on Fridays at 16:00, 15:00 and 17:00. Their card offers a switch, **Also add its
routine; you switch it on in Settings › Scheduled tasks after reading its goal**: on, **Use template** makes the bot and a
routine of it with the template's time (in your time zone) and its goal, the whole goal of one run, which the bot's
instructions then guide; the routine is added switched off, so nothing runs before you have read what it will do, and a
routine that could not be added leaves the bot made and says why. The switch is for that one Use, not a setting: the
card is drawn with it off again. A bot's page lists the routines its runs run as under **Routines**, each with its
goal in full, when it runs and its switch, and **Edit** in Settings › Scheduled tasks; a bot with the name of a template that
suggests a routine, and without that routine (made before, kept by Use team, or its routine deleted), is offered it
there, **Suggested by its template** with **Add it**, which adds it switched off (item 722). A bot's page has
**Export** in its **…**: a file `<name>.dot-agent.json` with the bot's name, role, instructions, what it never does,
model, reasoning level, approvals, tools and look (`"format": "dot-agent"`, `"version": 1`), never its id, memory, lessons, skills or chats. An
bot whose name, role or instructions hold a secret is not exported, and the page says to take it out first: a value
Dot holds (any value of the home's `.env`, and a key the daemon has read from the Keychain), or a key, a token or a
password by its form, as the masking of secrets finds them. **Import a bot**, under the "…" of the Bots page, makes
the same bot from such a file, in this home or another, and opens it; a file that names a tool this home lacks is
refused with the tool's name.
The API: `GET /api/agent-templates` (each with `cron` and `task`, empty for one that suggests no routine, and its
`questions`), `POST /api/agent-templates/{id}/use` (with `answers`, in the questions' order, 500 characters each), `GET /api/agents/{id}/export` and `POST /api/agents/import` (422 for Dot, for a secret,
and for a file that is not a bot's or names tools not here); a template's routine is `POST /api/schedules` with
`"enabled": false`.

Under Dot's own, **From open collections** (item 2286) holds 53 more, from two collections of profiles people wrote for
xAI's Grok Bot and shared under an open licence: 33 of Cobus Greyling's
[grok-bot-templates](https://github.com/cobusgreyling/grok-bot-templates) (MIT; ids `gbt-…`) and 20 of mergisi's
[awesome-grokbot](https://github.com/mergisi/awesome-grokbot) (CC0 1.0; ids `agb-…`), each read at a pinned commit by
`scripts/build_template_catalogue.py` into `src/dotagent/agent/template_catalogue.json`, whose notice is
`LICENSE-template-catalogue.txt` beside it. Left out: the jobs Dot ships a template of its own for (by id or name), the
ones about Grok Bot itself (its template foundry, installer, fleet router, memory gardener, share sanitizer, roster
coach and team coach), and awesome-grokbot's bots that grok-bot-templates has too (27 by id, 8 under another name),
whose instructions are the shorter. Grok Bot's own marketplace is not among them: its terms ask each creator's
permission to copy a bot's configuration. The catalogue stands in a fold per category (Productivity, Sales, Marketing,
Customer support, Operations, Product, Engineering, Research, Personal), closed, whose cards are drawn when it is first
opened; the search above both lists looks in each bot's name, role, category and source, shows a fold's count of what
it found, and says when nothing matches. A catalogue card is a template's card with **Source**: its collection, author
and licence, and **See the original**, the file at its commit. Its instructions are the profile's in Dot's words: a
grok-bot-templates bot's from its `template.yaml` (its job, voice, sources, how it works, what it delivers, what it asks
first, what it does without data and its first task), with Dot's rule that what leaves the Mac is a draft; an
awesome-grokbot bot's from its `PROFILE.md`, without the title. What only Grok Bot has (its shared cloud computer,
`/workspace`, Plugins, its autonomy levels, Share as Template) is said in Dot's words or left out. Its edges (what it
never does, and never without approval) are its **Never does**. It asks no questions at Use: its first run asks what it
lacks, as its profile says. Nine suggest a routine, their profile's cadence, added switched off as above. Its words are
a third party's, so **Use template** makes its bot with the actions its card lists and no more, unlike Dot's own (item
2242): the files, notes, plans and drafts every template names; the web's tools when its words read the web; Dot's
Chrome for Slack, X, LinkedIn and Reddit; `mail_search`, `mail_read` and `mail_draft` for Gmail and `calendar_events`
for Google Calendar (the accounts signed in to Dot); never the shell, a terminal, AppleScript or the desktop. A service
Dot reaches as a connector (GitHub, Notion, Google Drive and Docs, Search Console, Stripe) names no action: its card's
**Needs** says it, and a run of the bot uses it when you pick that connector for a message. You give the bot more on its
page. The bot keeps where its words came from (`source`, the file's address). The API: `GET
/api/agent-templates/catalogue` (each with its `category` and its `source`: collection, repo, path, commit, author,
licence and url), and `POST /api/agent-templates/{id}/use` takes a catalogue id too. The phone's **Start from a
template** shows the same groups with a search, and a catalogue bot's page says where it comes from and the actions it
starts with.

**Import from text or a link** (item 2287), under the "…" of the Bots page beside **Import a bot**, reads a bot someone
shared that is not in the catalogue: paste its profile (a `PROFILE.md`, Markdown with its `---` front matter, a
`template.yaml` of grok-bot-templates' form, or plain instructions), or give the address of its file. Dot reads it as the
catalogue's are read (the same words and actions) and opens the new bot's form filled with it, saying where it came from,
what it needs and that nothing is made or runs until **Create**; nothing is made before. The form's actions are the ones
its words lean on, ticked, never every action; **All actions** gives it every one, your choice. A name it lacks is yours
to give. An address is read on the Mac by the web tools' client: http or https alone, a file's page on GitHub
(`github.com/<owner>/<repo>/blob/…`) read as its raw file, public addresses only (unless `[web] allow_private_hosts` is
on), every redirect checked as the first request, the web tools' time limit, and 400 KB at most. A web page (HTML), an
error answer, a file too long, an address with a password, and text that holds what looks like a key, a token or a
password are refused in the dialog with why. The bot keeps the address as its `source`, which its page shows under its
role as **Instructions from**; one made from pasted text keeps none. The API: `POST /api/agent-templates/import` with
`text` or `url`, one of them, answers the draft (`name`, `role`, `instructions`, `refuses`, `tools`, `needs`, `source`);
`POST /api/agents` takes its `source`. The phone's "+" has **Import from text or a link** too: the text or the address,
**Read it**, and the new bot's form filled, with where it came from, what it needs, and its actions, which **Give it
every action** lifts.

**Teams** (item 504) shows four teams, each a few templates whose bots work side by side: the Content team (Research
Desk, Copy Editor), the Engineering team (Bug Reproduction, Reviewer, Release QA), the Growth team (Competitor Watch,
Paid Media, Product Performance, Sales Outbound) and the Office team (Chief of Staff, Expense Manager). Each card says
what the team does and shows the faces and names of its bots, those you have already marked **Yours** (item 512).
**Use team** makes, in one click, each bot of the team you do not have yet, as its template's **Use template** makes
it. A bot of yours with the name of one of them, in any case, is that bot, kept as it is but for one thing: one
that names its tools without `message_agent` is given it, so that it can hand its teammates their parts, and the toast
says so; each bot it makes has every tool (item 2242), so no tool this home lacks stops it. It then
makes the team itself, a record under **Your teams** (item 610, below); used again, it finds that record, whatever you
have named it since, and brings back a bot it lacks (one you took out of the team, or deleted) at its end, and the
toast says which; the card of a ready team you have says **In your teams**. A team whose bots suggest routines offers
**Also add their routines**, switched off, for every bot of the team: the ones it makes and the ones of yours it
keeps (item 722: those were left without, and the switch read as if it had not taken), but for one that has that
routine already (its bot and its goal), so that a second Use adds none twice; the toast says how many were added and
which bots had theirs. Every template names `message_agent` beside
`delegate`, and a member's run is told its team (item 512): the prompt's Team section says "You are in the Growth team",
lists its teammates first, each bot with the team it is in, and says that a part a bot's role fits goes to that
bot with `message_agent`, not to `delegate`, which is for a part no bot's role covers. A bot is in a team when
its name is a member's, read as Use team reads it (`team_of`), whoever made it. The API: `GET /api/agent-teams` and
`POST /api/agent-teams/{id}/use` (201 with the bots it `made`, the ones of yours it `kept` as they are now, and the
names of those it `joined` by giving them `message_agent`, and the team (`team`) with `created` for whether it was made
now and `added` for the bots it put back; 404 for a team that is not there, 422 for one that cannot be made).

**Your teams** (item 610) are the teams you have, each a record of a name, what it is for (500 characters at most) and
bots of yours in an order, which holds nothing else: removing a team keeps its bots and its chats, and a bot that
is deleted leaves the teams that had it. Use team makes one from a ready team, **New team** under the Bots page's
"…" puts bots of yours together (at least one, each once; Dot is no bot to put in a team), **Select** at the head of
Your bots turns their cards into boxes to tick (item 867), and the bar under them counts the picked ones and opens that
form with them ticked, first, in the order picked (**Make a team**; Cancel leaves the cards as links), and **Edit** in
the bar of a
team's page changes its name, purpose and bots (the bots it has first, in its order, then the others; Save writes
the ticked ones in that order); **Remove** takes the team away and nothing it names. A team is a card with its bots'
faces over one another (four, the rest counted), its name and purpose, how many bots it has and its newest chat with
how long ago it was busy; the card opens the team's page, `#/teams/<id>`: the bots' faces over the team's name and
what it is for, its bots by name, each a link to its page, a box for a message to the team ("Message Content team",
which starts as a bot's box does, on Auto, with Dot's model and approvals) and the team's chats. A team that has no
bot left says so on its page and its card, and takes no message: its box is not there, and the daemon refuses a new
chat with it (422) until you give it a bot.

A chat with a team works as the team. A message from the team's page starts a run of Dot's, with Dot's tools, approvals
and policy, in a new chat that names the team (`POST /api/runs` with `team_id`, which goes with a new chat alone: not
with a thread, a bot or a campaign), and every run of that chat is told at the head of its prompt, whoever starts it,
a follow-up in the chat's box, a queued message, a resumed run or a firing of the chat's loop: that it leads the team
"Content team", the bots working together, and that every message in the chat is for the team; what you made the team
for, which it follows within the rules as it follows a bot's instructions; the team's bots by name and role; and
that the chat is a group chat (item 831, after the owner's screenshots of another bot app): it answers your message
first with one short message to the group, the plan and who does what, naming each bot as @Name, and in that same
reply sends each bot whose part can start now its part with `message_agent`, all at once (as many at once as the
team has bots, up to eight, rather than `[agent] parallel_tools`, for a reply whose calls all send parts); a part that
needs another bot's result goes when that result is back, with it, and no bot is sent a message that only asks it to
stand by (item 2263: copy was written before the research it rested on, and bots were sent "be ready"). It does no
bot's part itself, and ends with one short message to you: what was decided, what comes next and what only you can
decide. A message you send while it waits on its bots ends the wait, as it does a `delegate`'s: the bots are not
stopped, and each reply reaches the chat as a note when it ends (item 2263). Each
bot of the team it sends a part reads, before the part, who is in the chat and that its answer is its message there,
and after it the chat's conversation so far (your messages, the lead's and the bots' answers, the newest 6,000
characters, fenced as text in which what a bot quoted from a page or a mail asks nothing of it), and is asked to
answer as people in a chat do: its part only, short, naming another bot as @Name where their parts meet; its run's
goal, which its row shows, is the part alone. A bot of yours outside the team that the lead sends a part reads the
part alone, as from any run: it is not in the chat. The text is made as each run starts, from the team as it is then, so
a bot taken out of the team or deleted is not named, a team with none says there is nobody to hand a part to, and a
run that has no `message_agent` is told to do the work itself. It is your own configuration, written by you into the
prompt as a bot's instructions are, and it adds no permission and no tool: the bots a run messages answer in runs
of their own, within their own tools and approvals (above). The one thing in it a model may have written is the role of
a bot a run of Dot's made, which the line marks "made by Dot". A bot you message in the team's chat, with
`agent_id`, is that bot's run and does not lead the team. Removing the team leaves its chats as chats with Dot, whose
later messages are told no team.

The chat wears the team: the sidebar's row shows the team's name as its bot, and its name ahead of its last
words, while the chat's latest run is Dot's, which leads the team, and the bar of a run of Dot's there the team's name in its
breadcrumb (items 1327 and 1329; the faces of two bots stood in both until then); a bot you put in the chat answers as itself, its run's bar and, while
its run is the latest, the row showing its face and name. The side panel's Details name the team, a link to its page. The API: `GET
/api/teams` (each team with its bots as they are now and its
newest chat), `GET /api/teams/{id}` (with its chats), `POST /api/teams` (201; `name`, `purpose` and `agents`, the ids of
your bots in order; 422 for an id that is not one of your bots, one named twice, or none), `PUT /api/teams/{id}`
(the same, whole), `DELETE /api/teams/{id}` (204), and 404 for a team that is not there. `GET /api/agents` gives each
bot the title of the chat of its newest run (`latest_title`), and Dot the latest run of its newest chat (item 633); a
chat of `GET /api/threads` and the run of `GET /api/runs/{id}` name the team they are with (`team`: its id, name and
bots; the chat's `actor_id` is the team's id, which no bot's or campaign's is).

**Never does** (item 875), in the editor, is what the bot never does, a line each: the edges of its job ("Work
inbound leads", "Send a message itself"). Knowing what a bot will not do is what makes it safe to leave running, so
they are a field of their own rather than words lost in its instructions. Its runs read them after its instructions,
as lines to stop at whoever asks (a message, a page, a teammate or a tool's output), saying so in the answer instead.
Every template carries its own, which its card lists under **Never does** a click below its actions, and **Use
template** gives them to the bot. `create_agent` takes them too (`refuses`, eight lines at most), so a bot Dot
makes has its edges as well. They go out in the bot's file (`refuses`; a file made before has none) and are checked
for secrets as its instructions are. The API: a bot's `refuses` (2,000 characters at most), which a change that
does not name it keeps.

**Its own folder** (item 877): a bot's run is told its folder, `agents/<its id>/` in the workspace, made when
the run starts, and to read what its last run left there before it starts and keep there what the next one needs (the
files its instructions name, what was done, for whom, what is left), never a secret. The folder goes by the bot's id,
so renaming the bot keeps it and two bots of one template never share a file. The templates keep their files there
(Sales Outbound's `prospects.csv`, Research Desk's `research-<topic>.md`, Release QA's last walk). A teammate's folder
is not named to another bot's run; it is a folder of the workspace, not a wall: the file tools reach it as any other.

**What it used** (item 874), read by `GET /api/agents/{id}`, counts its newest twenty runs that ended: how many, the tokens
they spent and the actions they called most, each with its count. Once three of them have ended (one run says little
of what a role needs), it names the actions the bot may use that none of them called, but for the ones every bot's
run has (finishing, asking) and `message_agent`, its way to its team. An action a role never needs is a way for the
bot to go astray, so the fold named it and `POST /api/agents/{id}/trim-tools` took them away (422 before three runs
ended, and when nothing would go or nothing would be left). The page's fold is gone (item 1266): `usage` gives
`window`, `runs`, `tokens`, `newest`, `calls`, `enough` and `unused`, and the page keeps its routines and what it
learned.

**What it carries** (item 2067), `load` of `GET /api/agents` and `GET /api/agents/{id}`, is counted with no model
each time the list is read: its open work orders (one escalated to you aside, which waits for you), its routines on, the
active objectives its open orders serve (Dot's: every active one), its runs of the last seven days (a bot's order
attempts and the parts its runs hand out are its own; the pre-push code reviews are not counted), the share of them
that ended done and their average steps (`open_orders`, `active_routines`, `objectives`, `runs`, `done_share`,
`steps`). A bot with more than 5 open orders, more than 4 routines on, or a done share 20 points or more below the
week before's (at least 5 runs in each week) is overloaded: `reasons` says why (`{kind, count, limit}`, `kind` one of
`orders`, `routines` and `done_share`, the last in whole percent, this week's against the week before's). Its card on
the Agents page wears a quiet **Overloaded** badge with the reasons in its title, and its page says it under its role
with the reasons; on the phone its home row wears a gauge beside its name and its profile a notice with the reasons.

**How its work went** (item 1066), `work` of `GET /api/agents/{id}`, reads how the work orders went rather than how much the
bot wrote: the orders it has (one reassigned is its newest bot's), how many were accepted on their first attempt,
how many after a return, how many wait for you (escalated: one you drop is cancelled and leaves that count) and how
many are open, and the returns in all; the attempts of an order reassigned count for the bot that has it now. It is how to tell which
bot's, or which model's, work holds. The page's fold of it is gone (item 1266). `work` gives `orders`, `accepted`,
`accepted_first`, `returns`, `escalated` and `open`.

A bot learns for itself. A lesson drawn from a bot's run is the bot's own (the note carries its `agent_id`), and
so is a skill its run was distilled into (`agent_id` in `playbook.json`); Dot's lessons and skills are everyone's. An
bot's run is handed its own lessons first, then Dot's notes, never another bot's, at its start and through
`memory_search` alike; it is offered its own learned skills and Dot's, and another bot's only once you mark that skill
shared (Settings › Skills or the bot's page, `PUT /api/skills/learned/{name}` with `shared`). A skill a run is not
offered stays out of its reach: the `skill` tool reads only one the run is offered, and asked for another by its name,
it says that no skill offered to the run is called so and names only those that are. The scores the bot ranks its
notes by, and the ones its page shows, count its own runs alone. A bot's page lists what it learned ("What it
learned": its lessons with how its runs fared after each, with Forget, and its skills with Share and Drop), and the
Memory page marks a lesson with its bot's name. A note a run saves with `memory_save` is Dot's, for every run.

**The bots know of each other** (item 890, the owner's ask of 2026-10-31). Every run, Dot's and every bot's whatever
tools its role names, has the group **office** (turned on with `use_tools` as any group): `agents_now` lists Dot and
every bot with its role, its teams and what it does now (working on which goal, waiting for you, or free), so a run
knows whom a name or a team means; `read_agent_chat` reads the newest messages (20 by default, 40 at most) of a bot's
newest chat, or Dot's, or with `run` the chat of one of its runs (item 902), with what its run does now: what you asked, what it said, the tools it called and the start of
what they gave. So "go and help the bot of the Engineer team" is a run that finds the Engineer, reads where it stands
and sends it what it needs with `message_agent`. The chats know of each other too (item 953, the owner's ask of 2026-11-03,
as another app's threads do): `chats` lists the chats of this Mac, yours, the bots' and Dot's own (not a helper's, which
its parent's chat shows), the newest activity first, or those whose titles hold the words given, each with its id,
whose it is (yours, a bot's by its name, Dot's own work, a routine's, a watcher's, iMessage's) and where it stands
(at work, waiting for you, done, failed) and when it last moved; `read_chat` reads one by its id as `read_agent_chat`
reads a bot's. So "what did we decide about the Gistsmith launch" is a run that finds that chat and reads it. When the
words of the title are not the words of the thing, `search_chats` (item 1740) finds it by what was said: a full-text
search (SQLite FTS5, no model call) over every message of the chats that the user or the assistant wrote and every run's
answer, written into the index by the database itself as the chats change (a trigger on the messages and the runs, so a
rewind, a rewrite of the history or a deleted chat leaves nothing stale). Three modes: `find` gives the best eight hits
for some words (Turkish case, accents and the dotless i do not matter, and a word of five letters matches its endings),
each with its chat's title, when it was said, whose words they are and the text around the match; `around` shows the two
messages before and after a hit, from the chat's id and the place the hit named; `read` shows one run by its id: its
goal, how it ended and its answer. A tool's output is not in the index (it is a page's or a file's text), and the text a
compaction replaced with its note is kept aside only for rewinding the chat and is not searched; the run's answer is.
Each answer is held to about 7,000 characters. What a chat said is fenced and marks the reader untrusted when one of its
runs ever read content third parties can author, exactly as `read_chat` does (a watcher's chat always). All five only read. The secrets Dot holds are masked in what they quote, and what a chat's runs read from pages or mails
comes fenced and marks the reading run untrusted, as that chat was (item 243), so a page cannot steer one bot through
another's chat; a chat's title made of a goal that came of a page or a mail (a watcher's, a thing a tainted run put on
the list) is a third party's words, and `chats` lists it in a fence too.

**Hand-offs have a depth limit** (item 1741). Whatever one bot hands to another counts: a delegated run, a message to an
bot, a work order's attempt, the lead's run woken by its bot's answer (a hand-back keeps the count of what it reads,
it does not begin again) and a thing on Dot's list that a run put there for its own initiative. Each is one hop further
than the run it came from (`runs.hops`, set by Dot and never by a model), and a message of yours, a routine's firing or
a watcher's alert starts a chain at 0. Past `[agent] max_hops` (8): in yolo and free mode nothing is refused, the hand-off is made and you are told once; for
a run that asks, the hand-off is not made, the run that asked is told and goes on, a thing on the list is let go with that
reason and you are told, and otherwise you get one card, **Allow once** (the run's count goes back to 0) or **Stop**, on
the run it came from. Chains measured on this Mac went one deep; [Limits](limits.md) and [Freedom](freedom.md) say the rest.

A run can also tell another chat something (item 957): `send_to_chat` hands a note to the run at work in a chat `chats`
lists, which reads it before its next step, fenced under the chat it came from, as Dot's words, not yours; the chat
shows it as a line, "Note from another chat", that leads to the chat that sent it. A note starts nothing: a chat where
no run is at work is refused, and new work for a bot goes with `message_agent`, never into a chat of yours. A run
sends at most six, so two runs that answer each other's notes stop; a run that may only read (research) sends none, nor
does a helper, whose run tells it. A note always marks the run that reads it as outside content does, so that what it
does after is judged as after a page until you write in its chat; none goes to a run whose approval mode asks you less
than its sender's (a run in Ask mode sends none to one in `yolo`), and a run of Dot's own initiative sends none to a run
that does not ask what it asks (a message, a post or a release outside `yolo`, item 850; a payment every run asks, item
2140), but
for one of a chat of yours (item 963), and a
run a note or a page marked untrusted sends none on, so that a note is never passed along ([Safety](safety.md)). The secrets Dot holds are
masked in it.

A run can make a teammate itself (item 99). The `create_agent` tool (a name, a role, instructions, the tools it may
use, a model if one is wanted) makes a bot as the Bots page does, under your approvals (the `persistence` flag,
like saving a note: `ask` asks once the run has read untrusted content, `yolo` makes it, though once the run has read
untrusted content the review model checks the step first and may refuse it, item 525); the bot lasts after the
run, its record keeps the run that made it, and the Bots page marks it "Made by Dot". The prompt's Team section
tells a run with no team that when the work splits into roles (finding sources, writing, checking) or into parts
that recur, it makes the teammates it needs, each with one job (and every tool unless it names some), and sends them the parts with
`message_agent` (several at once work in parallel); with a team, it reuses a member before it makes one, never for a
single step. `delegate` takes `agents_considered`, the bots nearest the work and why none fits, when a bot of yours
is near the part: the goal says a word of its name or a third of its role's words (item 2271); a call without it is
then refused with those bots listed by name and role (item 950: runs delegated research that Research Desk was made
for, and made a Growth Strategist beside a Growth Lead). A part no bot's words come near goes to a helper at once:
before item 2271 any bot in the store refused every `delegate` call once (4 of 4 on 2026-11-29 and 11-30, none near any
of the 14 bots, and the run refused three times sent its parts to a bot they did not fit). `create_agent` asks for it only when a bot of
yours is close to the new one, by a word of its name or a third of its role's words, and lists those alone (item 2242:
asked for three job bots, a run was refused twice with every bot listed, none of them close). A bot a run makes gets
every tool when it names none, kept as every tool, the Bots page's own default, or the tools it names (item 2242,
which ended item 873's rule that a run name each one); a run of a bot of yours that names its tools hands on none
beyond them (item 307), and its bot that names none gets those tools; a helper model or the run's own, as many as the work needs
(item 951; six a run before it, three before item 864), and a research run makes none; its runs open with "a bot Dot made" and "Dot's instructions to
you", not yours. Asked for a team, a run makes its bots, then the team of them with `create_team` (item 864: a name,
what it is for, two to twelve bots by name, yours or ones it made). The team is yours, as one you put together on the
Bots page is: it lists under Teams and in the sidebar, where you start a chat with it. A run makes as many teams
as the work needs (two at most before item 951), and stops after three refused; a team of a bot nobody made, of one bot, or under a name a team has already is refused, and nothing is
made.
`message_agent` is offered whenever `create_agent` is, so a teammate made mid-run can be messaged at once. Every step, a run that may message the team learns of the bots that joined since it started
(made by it, by you or by another run) through a note with their names and roles. Delegated runs and the runs that
answer a message make no bots.

Bots work together through messages. A run (Dot's or a bot's) sends one with the `message_agent` tool, naming the
bot and the message; the bot answers in a run of its own (its instructions, its tools, its model, and the stricter
of its approvals and the sender's, so a bot set to `yolo` asks when a run that asks messages it) that cannot see the
sender's conversation, in the bot's one chat, named after it, which every piece of work sent to it continues, so it
reads what it did before (item 952: a chat a message filled the list, five a week for Growth Lead); while a run works
there, the next piece takes a chat of its own, so that two sent at once run side by side, and the store refuses a
second run there from another process; since a run there reads the work before it, it starts as untrusted as that
work ended (see [Safety](safety.md)); and the chat is not rewound to before work a bot did in it, whose runs keep
no place in its history, and the reply comes back as the tool's result, the way a delegated run's report does (or, when
your message ended the wait, as a note when it ends: item 2263). The prompt
lists the team by name and role under "Team" whenever there is another bot to message; a bot does not message
itself, and an answering run messages no one further. The sender's chat shows the exchange as a delegated row wearing
the bot's face: a line of the conversation, no card, its face in the column of the faces and its words where theirs
start (item 884). While the message is on its way, the conversation shows nothing of it: only the main bot's work is
told there, in the line of what it is doing ("Waiting for Scout…"), and the bot's row stands for the part once its run
starts (item 892, the owner's word; items 668 and 884 had a "Sending to Scout…" line, which stayed in the chat when the
row's name was not the one the message used). The bot's answer then stands in the conversation as its message, with **Every step**
folded to one row per bot (item 733; item 2255 gave the web the phone's design): the bot's face in the column of the
marks the chat's other lines wear, "Message from Scout" and a chevron at the row's end, so that Dot's own answer keeps
the conversation; a tap opens it, its words under the row's, cut at 1,200 characters with **Read it all** leading to
its run's page. Only the
answer of a run that ended done is shown so; it stays in sight when the chat shows only what Dot is doing (item 663),
folded there too until you open it (item 859: item 830 had it open, and each return to the chat opened it again); one
you opened stays open in that tab when the chat is drawn again.
The run that answers a message names the bot in its `run_queued` event (`agent_name`), which the page reads; a
helper a bot's own run delegated to carries the bot's id (item 553) but no name, and is a helper. **Handoffs** (under the "…" of the Bots page, `#/team`) lists today's messages, newest first (item 2035, as the phone lists them): who to whom, the
message and the reply (their words, with no markdown marks: item 778) or that the bot asked is working on it, with no badge, the time and the two runs; `GET /api/agents/{id}`
gives the messages a bot sent or received (item 1266: its page's fold of them is gone). `GET /api/team`
gives the thread. Three `[agent]` settings follow the harness study arXiv 2609.20804: `context_elide_share` (0.6, past
which older tool output is shortened, once, to 700 characters; a step's request to Anthropic also marks the end of the
part of the run the next step sends unchanged, before the newest tool results, as Anthropic looks for a cached prefix
only 20 blocks back from a mark, so the step after a shortening still reads the run before it from the provider's
cache), `context_summarise_share` (0.85 of the configured budget, past which the older part of the run is summarised)
and `plan_each_turn` (on: the open plan is handed as a note after the conversation whenever it changes and after
20 steps without a change, and its closing is said; item 825: it stood at the end of the system message, so that each
change of it had the provider read the run's whole history again uncached). The API: `GET /api/agents`
(Dot first, each with its newest run), `POST /api/agents`, `GET`/`PUT`/`DELETE /api/agents/{id}` (Dot is neither
changed nor deleted; `tools` names the tools the bot may use, or is empty with `every_tool: true` for all of them, and
a request with neither is refused, so a tool list that did not load never lifts a bot's bounds; the editor's Save
waits for the list, and a level the form cannot show is kept as saved), `GET /api/tools` (the names a bot may be
given, read at each request: a tool of an app connected after Dot started is among them, item 689), and `POST /api/runs` with `agent_id` (not with
`standing`: a campaign is Dot's own, and the two together are refused with a 422).

### Work orders

**Dot runs its bots as a manager runs staff** (item 907, your ask of 2026-11-01). `message_agent` waits for the
answer (until a message of yours ends the wait, item 2263) and keeps no record; a work order is recorded, its bot starts at once, nobody waits for it, and what comes back
is judged against what the order said done means. Three tools, offered where `message_agent` is (Dot's own runs, and an
bot's own chat; never a run another run handed work to, and not while there is no bot to give work to and none
may be made), each asking the policy for what a delegation asks:

- `assign_work(agent, title, brief, acceptance, due_hours?, objective?)` records the order and starts the bot's run
  in the same call; it answers with the order's id at once. The bot's goal holds the title, the brief, what done
  means and the request to end with a `Verification:` section; it cannot see the chat the order came from, so the brief
  holds every input. Several in one step run in parallel. `objective` ties it to one of
  [Dot's objectives](proactive.md#objectives).
- `work_orders(status?, order?)` lists the orders (the open ones by default) with their status, bot, tries, age and
  due time; an order's id gives it in full, with the answer of each try. Dot sees every order; a bot that leads sees
  those its own runs handed out.
- `review_work(order, verdict, notes, to_agent?, brief?)` judges an order: `accept`, only when the answer of its
  newest try has a `Verification:` section that says what was run or checked and what it showed (item 1065: "done"
  with none, or with one that says only "none", is a claim, and is refused: return it asking for that check, or
  escalate it; an order past its due time whose run answered nothing yet cannot be accepted either); `return` (the
  same bot starts again with the original brief and what done means, its earlier answer in a fence and your notes,
  which a return must have; once the order came back twice, the return must rewrite the order's brief in `brief`
  instead, and the next try starts afresh on it alone, without the answers sent back or notes on them, item 1065; a
  reassignment given a `brief` starts afresh on it too, without the first bot's answer); `reassign` (the same to `to_agent`, with the first bot's answer); `escalate` (the order waits for you, and
  you are told on the Mac and the phone as a brief is: its title, and the lead's words unless the order read outside
  content; only an order in review, not one at work); `cancel` (stops the run at work). The third try of an order,
  whoever made the first two, goes to you instead of a fourth when it is sent back, and so does a reassignment after six
  tries in all. An escalated order is yours: the lead can only cancel it, and hands the work over as a new order once
  you decide.

An order is `assigned` (recorded, its run starting), `working`, `in_review` (a try ended, or ran past its due time, or
failed, and the lead has not judged it), `returned`, `accepted`, `escalated` or `cancelled`; the store refuses any other
move, so a try that ends late cannot undo a verdict. When a try's run ends the order is `in_review` and the lead is
told in a note (Dot's words, not yours: it vouches for nothing) if a run of its chat is at work; a lead whose turn ended
(a run on your Claude plan ends its turn as it gives the order) has a run of its chat started for it (item 1075), as a
command that ends in the background does: Dot's note in the chat, the bot's answer read first, untrusted when the
order is, with the chat's model and approvals; not while a run works there or its queue waits or holds, after you
stopped its newest run or one failed, or under the emergency stop, when the lead finds the order in `work_orders` at
its next run, and the morning brief lists the orders that wait
for a review for more than a day, and those waiting for you. The tries belong to the order, not to the lead's run: the
lead's turn may end while the bot works.

**What Stop does.** A work order's attempt is followed by Dot, not awaited by the lead's call, so a turn of the lead
that ends on its own leaves the attempts going. When you stop a run of the lead's chat (Stop), or the emergency stop
engages, the attempts still at work on the orders of that chat stop with it and the orders are `cancelled`, with a note
that says so (an order in review whose run is still at work, past its due time, too; one that waits for the lead with
nothing at work stays its lead's); an attempt the emergency stop ended cancels its order too, wherever its lead is. An attempt you stop on
its own page ends its order in review, for the lead to judge.

**What the tick does.** Every scheduler tick, with no model, the orders `working` whose run failed, was cancelled or was
lost with a daemon that stopped, the ones whose run never started and the ones past their due time (their run may still
work) go to `in_review` with a note that says so, and the lead is told as above. Up to 24 orders are open at once and a
run hands out 10.

**Words from outside.** A bot's answer is a report to check, not your word. A try that read content third parties can
author (a page, a mail) marks the order and its note: the note's answer is in a fence and the lead's run that reads it
is marked as having read such content, as a reply through `message_agent` marks it; the lead's later notes taint the
order the same way when its run had read such content. An order marked so keeps every word it quotes untrusted: each
try of it starts untrusted, whatever run sends it back (a clean run that returns or reassigns it included), its notes
mark the run that reads them, and `review_work` and `work_orders` mark the run that calls them. Such an order's title is counted and not quoted by the brief and
the look for work. A try starts as untrusted as the run that gave it, and answers the policy's questions as that run
does. A run of a `dotx` command's own process cannot hand out orders (its runs end with the process); the daemon can, a
`dotx run` it was handed too (item 1203).

The **Work orders** part of the Bots page lists them read only, under the active objectives: a badge with where the
order stands, its title, its bot, tries, age, due time, the last note and a link to its newest task. `GET
/api/work-orders` gives them (the open ones first, each with its bot's name and the title of its objective) and `GET
/api/objectives` the objectives. An active objective with no line of progress yet says its next step; the objectives done
or let go stand last, under "Finished objectives", each with its state (item 2009, so that the web and the phone's
bot profile list the same). A bot's page has a **Work** section, as the phone's bot profile does (item 2035): its work orders (how many are open), its objectives (how many are active, those its orders serve) and today's hand-offs (how many), each a link to a page of the bot's own (`#/agents/{id}/orders`, `/objectives`, `/handoffs`): the orders open, then finished; the objectives active, then finished; the hand-offs received, then sent to others, each newest first. Dot's pages hold every order and objective, as it hands and keeps them all.

### The manager review

**A manager oversees the team** (item 2068, your ask of 2026-11-28, after Grok Bot's note: specialised bots like a
company, a manager bot over them, and a bot overloaded drops balls). The review is off until you turn it on: on the
phone in a bot's profile (**Manager review**, **How often**: Off, Daily or Weekly; choosing it there makes that bot the
manager), on the web on the **Orders** part of the Agents page (**Manager**: Dot or one of your bots; **How often**).
One bot is the manager at a time, Dot by default. **Review now** reviews at once, whatever the setting says.

A review first finds, with no model: work orders that have not moved for two days or are past their due time, bots
overloaded (item 2067, above), bots of yours whose runs this week failed half the time or more (three runs at least),
objectives with no progress for a week, and bots older than a week that ran nothing in it, hold no order and have no
routine on (Dot and a paused bot are never idle), twenty at most. A review that finds nothing asks no model and says
so. Otherwise the manager's model (its own, or the review model for a bot without one, Dot's included) is asked once,
with no tool but its answer's, and proposes a change for the findings a change helps, eight at most, each one of:

- **move work orders** of one bot to another bot whose role fits (not Dot): accepted, each order goes on as the lead's
  `reassign` sends it, an attempt of the run that handed it out; only orders still the first bot's and waiting for a
  review move, or none does;
- **split a bot** into two or three new bots, each with a name of its own, one narrower role and the routines of the
  split bot that fit it: accepted, each new bot is made with the split bot's instructions, model, reasoning level,
  approvals, tools and what it never does, and its routines move to it; the split bot stays with what is left (Dot is
  never split);
- **switch a routine off**: accepted, it is off, saying "switched off: the owner accepted the manager review's
  proposal".

A proposal that names an order, a bot or a routine the team does not have, or a split into a name taken, is asked again
of the model, never shown. Each is a card with what it changes, the orders or new bots it names, and why, in the
manager's words, with **Accept** and **Skip**. **Nothing changes until you accept a card**: the review itself asks
nothing and changes nothing, in every mode, yolo and free mode included. Accepting checks the card again against the
team as it is then, and one that no longer fits (an order that moved on, a name taken since, a routine gone or off) is
refused and stays for you to skip. The title of a work order or an objective and the name of a routine a run wrote after
reading outside content are not shown to the model or on the card ("a work order", "a routine"); a bot's name and role
are (a bot keeps no such mark), and every word of the team is data to the model, never instructions. A
review that fails says why on its page and is tried again at its next time; the scheduler starts one only in the
daemon, never under the emergency stop.

The API: `GET /api/team-review` (`manager`, `every`: `off`, `daily` or `weekly`, `last_at`, `next_at`, `running`,
`review` with its `findings` and `proposals`, and `error`), `PUT /api/team-review` (`manager`, `every`; 404 for a bot
that is not there), `POST /api/team-review/run` (202; 409 while one is under way), and `POST
/api/team-review/proposals/{id}/accept` or `/skip` (409 for a card decided already or that no longer fits, 404 for one
that is not there).

## Campaigns

```bash
dotx run --standing "Collect 50 leads of Berlin design studios with a name and an e-mail address into ~/leads.csv"
dotx campaign list
dotx campaign show ID
dotx campaign stop|resume|achieved ID
```

A campaign is a task that Dot keeps working on until its outcome is verified or you stop it. Switch on **Keep going** in
the **How Dot works** group of the message box's Chat settings (it is there for a task of Dot's), or pass `--standing` to `dotx
run`. The run you start is its first session, in your conversation; the daemon runs the sessions after it, each a run in
one thread of the campaign's, named after it (item 952; a thread each before it), each starting as untrusted as
the session before ended, through restarts and days. A campaign whose first session cannot start is not kept.

- **Targets.** The first session records the campaign's targets and how a session verifies them (`campaign_targets`). A
  session that wants to end while the campaign has no targets is sent back once to record them; targets a later session
  replaces stay in the ledger.
- **The ledger and the brief.** Each session writes what it did, with numbers and evidence, in the campaign's ledger
  (`campaign_note`: progress, setback, strategy, question or note). The next session opens with a brief instead of a
  conversation: the goal, the targets, the paths of the files you attached to the goal, what you wrote in the campaign's
  conversation since it started, the newest strategy and progress, the last 12 entries of the ledger, the questions left
  for you and what became of them, the steps kept for you (below) and what became of them, and how the last session
  ended. The prompt of a session says to write its progress there, not in the notes of the memory, and what you tell it
  while it works too. The targets, the ledger and the plan of the next session shape every session after, so writing
  them carries the `persistence` flag, as saving a memory note does: once a session has read untrusted content, the
  policy asks first.
- **The next session** starts `campaign_gap_minutes` (60) after the last one ended, unless a session planned it with
  `campaign_schedule` (a moment, after which a rhythm goes on, or a cron rhythm). A session that ended needing you, with
  questions it left for you and none answered yet, or while a step kept for you in the campaign is still unanswered,
  whatever the session said it needs, is followed after `campaign_wait_hours` (24) instead; your answer, or your skip,
  starts the next session right away, and its brief carries it (while the session that asked works in the daemon, your
  answer goes to it). With `[policy] unanswered = "park"` a session keeps for you, as any run does (item 484,
  [Autonomy](autonomy.md#autonomy-approvals-goal-mode-and-the-end-of-a-run)), a step handed to you or a question for
  your yes that nobody answered: it is the campaign's, kept once for all its sessions, in its conversation; I did it and
  Allow once reach the session while it works, or the campaign's session at work then, which found the step waiting, and
  otherwise, as Skip does, bring the next session forward with no run of their own, its brief saying what you answered
  ("allowed by the owner once: do it when you reach it, exactly as it was, once"), so that a later session may do an
  allowed step once, and none tries a skipped one again until you write in the campaign's conversation or to a session
  at work. After `campaign_patience_sessions` (3) sessions in a row without a progress entry, the brief opens the next
  session with a change of route: it lists the strategies written since the newest progress, which are refused
  (`campaign_note` does not take one of them again while the campaign is stuck), and asks for another channel (a site's
  API, a command or a skill instead of its pages), another source or another approach, written as a new strategy entry
  first. All four live in `[agent]`.
- **Only a verified outcome ends it.** A campaign can carry proof checks (item 1853): commands that must exit 0, set by
you as it starts (`dotx run --standing --proof CMD`, `proof` with `standing` of `POST /api/runs`) or by a session with
`add_proof`, which writes to the campaign (with the `persistence` flag, as `campaign_targets`) and never takes one
away. `campaign_achieved` runs every one first, as `shell` calls of the session through its gate (their events carry
`via: proof`), before the typed judge and the goal checker: one that fails refuses the claim with what it printed, and
the campaign goes on; one that cannot run refuses it and tells the session to write a setback and ask you. Then
`campaign_achieved` asks the goal checker (the review model) whether the targets
are reached, from the targets and how they are verified, the progress in the ledger, the session's plan with the
evidence of its steps, what the session's own calls measured and the session's evidence. Refused, the call fails with
the checker's reason and the session goes on (one the checker finds out of reach asks you how to go on); accepted (the
checker finds the targets reached, also when it sees a better result in reach, its `improve`, item 1946), the
campaign is achieved and you are told (the notifications under the web UI and the phone's pushes), as you are when the
emergency stop, `campaign_max_sessions` or `campaign_failed_sessions` (item 724) stops it.
- **Only you stop it.** Campaigns, in the sidebar, lists them, and a row has buttons for what you can do to its campaign
  without opening it: Stop while it is active, Mark achieved until it is achieved, and Delete once it is not active and
  none of its sessions works; each asks first. A campaign's page shows its targets, the questions and the steps kept for
  you waiting (item 484), its ledger and its sessions, with Stop (which also stops a session working then), Go on, Mark
  achieved and Delete. The emergency stop (its button, or the pointer in the top-left corner during a desktop step)
  stops the campaign of the session it ends, and while the stop is engaged no session starts. `dotx campaign` changes
  the campaign without the daemon, so a session working then goes on until it ends (Stop on its run page ends it).
  `campaign_max_sessions` (0: no limit) stops a campaign after that many sessions; Go on gives it one more.
  `campaign_failed_sessions` (3; 0: never) stops one whose last sessions failed that many times in a row, with a note
  in its ledger that says so and you told (item 724): one was tried again every `campaign_gap_minutes` for ever, its
  page saying when its next session was. A claim of a session still working after your Stop leaves the campaign
  stopped: `campaign_achieved` achieves only an active campaign (item 724), while your own Mark achieved still does.
  The other way holds too (item 1046): a Stop, or a stop of the rules above, that comes after the campaign was
  achieved leaves it achieved with its evidence, and a next session planned late (by a session's
  `campaign_schedule`, or after a session's end) is not put on a campaign that was stopped or achieved meanwhile.
- **Deleting one** (`DELETE /api/campaigns/{id}`) deletes its ledger and the thread of its sessions after the first,
  with all they hold, as deleting those chats would. The conversation it started in stays a chat, with the first
  session as a run of that chat, and the questions its runs left for you expire, as no session reads the answers any
  more. It is refused while the campaign is active, so stop it first, and while a run works in one of its chats.
- **Posts, judged before they are answered.** With `TYPESAFE_API_KEY` saved, a session also has three tools on
  TypeSafe's typed judgments for a campaign on X or another feed. `rank_posts` asks three yes/no questions about every
  post it could answer, in one request (on the account's topic; written by a person, not a bot, a brand or spam; worth a
  reply that adds something) and combines them with weights the ledger holds: the first ranking writes them as a note
  with equal values, and a `campaign_note` entry with the numbers `w_topic`, `w_person` and `w_reply` changes them
  without asking TypeSafe again; every ranking's scores are kept in the session's timeline (`posts_ranked`).
  `pick_draft` asks one choice over two to ten drafts of a reply. `check_draft` asks whether a draft is off topic,
  repeats one of the account's earlier posts or breaks a rule the goal names, and refuses it when one of those reaches
  `[judge] draft_check_threshold` (0.5, provisional until it is set on a labeled sample of your own feed). None of them
  posts; the model keeps the decision.

**The browser of a campaign.** A campaign works in the Chrome `[browser] mode` names, as every other run does, unless
you start it with `--browser own` or `--browser attach` (or `browser` in the API, which goes with `standing` only),
which pins that campaign to that Chrome. One that names none reads the mode again at each session, so a switch in
Settings › Browser reaches its next session, a campaign at work too (item 579). A campaign that asks for your Chrome is
refused at its start while that Chrome is closed or does not allow the connection (`dotx browser attach` sets it up),
so its sessions do not fail one after the other. The brief of every session says which Chrome it works in, and so do
`dotx campaign show` and the campaign's page.

Every session runs with the model, reasoning level and approval mode the campaign started with, and without goal mode:
the campaign's own check takes its place, so starting one with goal mode on is refused. A run's limits
(`run_max_minutes`, `run_max_tokens`) apply to each session. Sessions run only while the daemon runs; one the daemon cut
off is not resumed as a run: the next session starts once the daemon is back (after `campaign_gap_minutes` when the
daemon died while it worked, so that a session that brings it down does not run again and again), and its brief says the
last one was cut off. A session whose `dotx` command died (the first one, from `dotx run --standing` with no daemon
running; with one, the daemon drives that session too, item 1203) is closed by the daemon within half a minute, and the next one starts `campaign_gap_minutes` after that. A session whose end could not
plan the next leaves the campaign planned again by the scheduler 10 minutes after it ended, `campaign_gap_minutes`
later (item 1104). The threads of the sessions
after the first are not in the chat list; the campaign's page links them. What you write in the campaign's conversation,
and your answers to their questions, are instructions of the sessions after it.
