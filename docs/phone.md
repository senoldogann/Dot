# Dot on the phone

Without Tailscale, Dot can also be reached from the phone's own Messages, in the conversation you have with yourself:
see [Channels](channels.md). By voice, where the phone's browser offers it (Safari does; an app added to the home
screen may not, and the page says when the browser refuses): the composer's microphone dictates a message, and Read
the answer aloud in an answer's sheet (hold the answer, item 1064) reads it with the browser's own voice, in the language chosen in Settings › General ›
Voice (item 574; see [the daemon page](daemon.md#the-daemon-the-web-ui-and-the-service)). Safari's own speech
recognition hears the first dictation of a page and at times none after it, so on an iPhone or an iPad the microphone
records your voice itself and your Mac writes it down, on the device, every time (item 626): the Mac needs macOS 26 or
later and Apple's developer tools (`xcode-select --install`), which the page asks it once as it starts. The first time a
language is used the Mac downloads its dictation model from Apple, so that first one takes longer; the voice goes to
your Mac and nowhere else ([Safety](safety.md)). A Mac that cannot leaves the microphone Safari's own, where a later
dictation Safari does not hear says so, names what the Mac lacks, and Reload brings the microphone back (item 616).
A message shows no buttons under it on the phone (item 1064), only the reactions that stand on it: hold a message (about
half a second) and a sheet rises from the foot of the screen, with when it was sent and how long its work took, the
seven reactions of Dot's messages, a thumb's size each, and what the message can do, a row each: copy it, select its
text (a hold no longer selects it; the words selected so take the phone's own Copy menu), read it aloud, show its
steps, edit from here (your own), open its task. Every message can be copied there: what Dot said between steps, and
your message while its run works, whose controls are kept back, have Copy the text (item 1226). A press
outside the sheet, a swipe down or Escape closes it. A reaction does on the phone what it does elsewhere: a 👎 on a run
at work reaches it, a ✋ holds it until you write, a 📌 keeps the message as a note (item 586; see
[Reactions](runs.md#reactions-on-dots-messages)).

The web UI is a progressive web app: open it on the phone, add it to the home screen, and it opens on the chat you
were in last (the home the first time, and when that chat is gone; items 286 and 810), with the sidebar's sections, the
chats and the run pages at a phone width. Back from the background, it follows the daemon again at once, and says it is reconnecting only when that takes
more than two seconds. Its colours follow the light or dark appearance
through CSS `light-dark()`, so it needs iOS 17.5 or later (Safari 17.5; Chrome 123 and Firefox 120 on a computer). It
needs to reach the Mac, and a push needs a secure address, so the way there is your own network:

Settings › Phone (items 271, 421 and 565) guides you there a step at a time. Its first card says whether the phone
reaches Dot, **Ready: your phone reaches Dot** with the name it reaches Dot by, or, while a step is left, how many
of the three steps on this Mac are done (*2 of 3 steps done on this Mac*, in words and in a track of three), and holds
those steps side by side, each saying where it stands and offering what does it; it reads Tailscale again every few
seconds while a step is left, so that it follows an install or a sign-in. A step done has a tick, and the one to do now
has its number marked (item 527).
**Tailscale on this Mac**: while it is not installed, **Get Tailscale** opens its
page in the Mac App Store, where a click installs it; while it is installed but not running signed in, **Open
Tailscale** opens its app, which shows its sign-in (`POST /api/phone/tailscale`); when Tailscale cannot be asked, its
app closed or a call that failed, the step says what it said. **Dot on your Tailscale network**: **Set up** has `tailscale serve
--bg <port>` present Dot over HTTPS and writes the Mac's name into `[server] reach` (`POST /api/phone/tailnet`, 422 with
why when Tailscale is missing or not signed in); when the tailnet has HTTPS off, Tailscale names the page that turns it
on, and the step offers it as **Turn on secure connections**, then Set up again. **Dot answers to the name**: the
daemon answers to it from its next start, and **Restart Dot** starts it again once you say yes, and says when runs
going on would stop with it (`GET /api/phone` reads the state). The card's switch **Keep this Mac awake while it
charges** (`[server] keep_awake`, `POST /api/phone/awake`) has the daemon hold macOS's `/usr/bin/caffeinate -s`, which
keeps the Mac from sleeping on power while the daemon runs; a closed lid still puts a MacBook to sleep. Under it, **Set
up a phone** has the phone's four steps (install Tailscale on it, open Dot in Safari, add it to the home screen, sign in
with a code) beside one QR code that a choice, **Tailscale app** or **Open Dot**, sets to Tailscale's download page for
the phone or, once Dot answers to its name, to its address (also there to type, or to **Copy**), both made by macOS's
own generator (`GET /api/phone/qr/tailscale` and `/dot`); the step marked is the one whose code is shown, and the last
once a pairing code is. **Sign-in code** keeps a row of dots in the code's place until **Show code** makes one (`POST
/api/phone/pairing`): good for ten minutes and for one use, it signs in the app on one phone's home screen, and **New
code** takes its place. Beside a shown code stands a QR code for the iPhone app Dot Next, of
`dotnext://pair?host=https://<Dot's name>&code=<the code>` (`GET /api/phone/pair-qr`: only the code that is good now,
never words of the caller's, and only for the Mac's own key, as a phone makes no code): the iPhone's camera opens Dot
Next with the address and the code filled, and one tap pairs it. Dot Next's Settings are to hold every setting of the
Mac's (the owner's decision of 2026-11-29, items 2205 on, which replaced "what you need away from the Mac"; the table of
every setting and where it stands is in [roadmap/2205.md](../roadmap/2205.md)); what the daemon refuses to a phone's key
is shown read only, with the place on the Mac where it is set. Until the last of them is there the Settings list ends
with "More settings are on your Mac"; its pages are native (item 1791). **Connect apps** (items 1861 and 1862) shows the Mac's Connectors catalogue. There a Mac application's step is started from the phone and answered
on the Mac, and a connected app, 1Password's token or an official sign-in is taken back with Disconnect; adding a
connected app, a sign-in or a key is done on the Mac. Its **Maintenance** shows Dot's version and
the provider programs' (Claude Code, OpenCode) against the versions Dot was measured on, and **Continue after restart**,
which is `[agent] resume` (item 1790; `PUT /api/agent/resume`). Under **Permissions**, read rules in the order Dot checks
them. Open a rule to see what it matches and how often it decided a step in the last 30 days. To add a rule, describe
the action and choose **Ask me first** or **Leave it to me**. Dot shows the draft and checks it against past steps before
you can save it. Add rules that let Dot proceed without asking and manage existing rules in the Mac's **Settings › Rules**.
Its **Safety** section (item 2205) switches on the sandbox of Dot's commands (`PUT /api/shell/sandbox`) and the extra
checker (`PUT /api/judge`, which needs the TypeSafe key); either stands greyed once on, as switching one off is done on
the Mac (the daemon refuses a phone's off, item 678). **Models** chooses the chat size of each model in use (item 2206,
`PUT /api/models/context`): a menu of the default and the sizes the Mac allows, or the size alone for a model whose own
program keeps its window. **Maintenance › Dot app on your Mac** (item 2207, `PUT /api/desktop-app`) switches whether
Dot.app opens at login and chooses the language of its menus.
**Channels** (item 2208, under Bot) shows the iMessage channel as it stands (on or off, the numbers and addresses
paired, what keeps it from working) with **Check now** (`POST /api/channels/imessage/poll`), switches **Progress
messages** (`POST /api/channels/progress`) and leads to Your posts; switching iMessage and pairing a number are ways into
Dot, which the Mac's own token alone opens (item 670), so the phone shows them read only. **This Mac** switches **Keep
the Mac awake while it charges** (item 2209, `POST /api/phone/awake`); making a pairing code, removing a phone and the
hooks stay on the Mac. **Web search** (item 2210) lists the engines web_search asks in their order and the ones that
are off; an engine's menu moves it, turns it on or off and tries one search, and a search API's key is saved or
removed, write-only as AI services' keys are.
**Memory** starts with **What Dot knows about you** (item 2211, `GET` and `PUT /api/memories/owner`): Dot's lines, which
the night rewrites, read only, and your own lines, added (**Tell Dot something about you**), changed or deleted here and
kept as you write them; then **Notes about you** (item 2297, as on the Mac): a note a task saved from a page asks
"Saved from a page Dot read — is it right?", and **Right** vouches for it in one tap, **Edit** opens its editor and
**Forget** sends it to the trash. Settings › Memory's row says how many wait ("1 to check").
**Skills › From other agents** (item 2212, `PUT /api/skills/elsewhere`) adds or takes back a skill of the Mac's other
agents; their connected apps are listed, and one is added on the Mac alone (Dot runs its command outside the sandbox,
item 678), though one added can be taken back here. **Models › The night's learning** chooses when the night's
self-improvement runs or turns it off (item 2213, `PUT /api/harness/schedule`), and **Maintenance › Snapshots** switches
the Mac's window captures and their capture and feedback settings (`POST /api/snapshots/settings`). **Maintenance ›
Speed** and **Open source licences** (item 2214) show the Mac's Speed table for the last day or week and the licences of
what Dot uses, read only.
**Health and version** shows the Mac's **Health checks** and offers **Restart Dot** when Dot runs as a Mac service. The app asks you to confirm and shows its connection status while Dot starts again.
**Maintenance › Self-repair** refreshes the states of repair pull requests, shows the problems Dot recorded, and lets you start or stop a repair and choose its model and speed.
In Settings, **Skills** lists learned skills and their
versions. Pin, rest, wake or share a skill from its page. Restoring creates a new version. Deleting permanently
removes the skill and its versions. **Installed plugins** shows the plugins Dot reads. It moves a removed plugin or
the version replaced by a revert to the Mac's Trash. Restore, Delete, Remove and Revert ask first.
**Maintenance › Diagnostics** shows Dot's processes, disk use,
pauses and the last 300 lines of a selected log with secrets masked on the Mac. Filter or copy the shown lines.
**Maintenance › Browser** chooses the Chrome and profile Dot uses, the window and page settings, and whether tasks can
use the browser. Sign in opens Chrome on the Mac. Clear and Delete ask before removing a profile's sign-ins and site data. A phone's key is not held back from these settings, as it is not from yolo (item 678).
Its **Agents** draws Dot and each bot with its face, as the home and the web's sidebar do, over its role, and under them
the **Group chats**, each a team's bots' faces, its name and its bots, opening the group chat's profile (item 2285, `GET /api/teams`; the one profile a bot has, item 2289).
Its **Campaigns** (item 1895, under Agents) lists each
campaign with its state, goal and last progress, and a campaign's page stops it (it asks first), resumes it or marks it
achieved, as the web's page does; deleting one is done on the Mac. Its **Vault** (item 2118, under Bot) is the web's
Settings › Vault on the phone: the logins, cards and contact details grouped by kind with their counts, a search that
finds an item by any of its words, **New item** (a login, a card or a contact), and a row that opens its form to change
it or to delete it, after a confirmation (`GET`, `POST`, `PUT` and `DELETE /api/vault/items`). A secret goes one way:
a password, a login's notes, a card's number, expiry, security code and name typed on the phone go to the Mac's
Keychain and are never read back (the eye of `POST /api/vault/items/<id>/reveal` answers the Mac's own page alone), so
a saved one's box stands empty and keeps it unless something is written in it; a card's number is checked as it is
typed, as the web's form checks it, and grouped in fours (an expiry takes its slash) as each key lands, however fast
they come (item 2279); VoiceOver hears the brand with the box's name ("Card number, Visa"). Importing a CSV export stays on the Mac.
Its **AI services** (item 2054, beside Models) lists each model provider with
the state of its key (connected with its last four characters, none, refused at its last check) and adds, replaces,
checks and removes a key, write-only: the key goes to the Mac and never comes back ([Models](models.md)). Dot Next's composer records your voice (item 1802): the
microphone turns it into a recorder (✕, a live waveform, a clock, ✓) and ✓ puts the words in the box; they are written
down on the iPhone (Apple's Speech, on the device: no audio leaves the phone) or, when you choose it in its Settings ›
Voice, on your Mac (`/api/voice/streams`, as the web page does). A pause while you speak loses nothing: Apple's
recognizer closes what was said before it and starts the next words from empty, and the composer keeps both, in
order (item 2048). Settings › Voice also orders the microphones voice input
takes (a wired or Bluetooth one is named the first time it is used). The same by hand:

1. The daemon stays on the loopback address. With Tailscale on the Mac and the phone, `tailscale serve --bg 8765`
   presents it as `https://<mac>.<tailnet>.ts.net`, with a certificate of its own, to your tailnet only.
2. Put that name in `[server] reach = ["<mac>.<tailnet>.ts.net"]` and restart the daemon: a request with that `Host`,
   and a page from `https://` that name, is served like a local one. `dotx url` then prints the signed-in address for
   the phone too (the token stays in the fragment). Settings › Phone lists the address (item 267).
3. On the phone, Settings › General › Notifications on (on an iPhone in Dot added to the Home Screen and opened from
   there, where alone iOS lets a page take notifications; its Safari tab says so, item 501): the browser subscribes to
   the daemon's web push, its subscription taken as the browser sends it (`expirationTime` is iOS's to send and Dot
   keeps nothing of it, item 548), and from then
   on the daemon tells the phone what the desktop notifications say, in the same words, page open or closed, and while
   you look at that run on the phone too: the rule that keeps a notification quiet while you look at its run holds for
   the notifications of a page, not for a push; a tap opens what it tells of (item 1070: Dot comes to the front and opens the chat that asks, or the page the
   notification is about, itself; with no window of Dot open, Dot opens there). The phone also hears what no page can, as
   it happens before a page is back: the daemon started again after it did not stop cleanly (it was killed, crashed or
   ended with an error; it leaves `<home>/daemon.running` while it runs), with how many runs that cut off. The daemon
   signs the pushes with a key pair it makes on first start (`<home>/vapid-key.pem`), naming the project's page as
   who sends them (Apple refuses an address it cannot reach, item 992; the signing library's own check, narrower
   than RFC 8292, is off so that it takes a page's address, item 1019), and logs what a push service that refuses one
   answers; subscriptions live in the store
   and go when their push service says they are gone; a service that is busy or failing (429, 5xx) is asked once
   more a second later. A subscription whose keys cannot encrypt a message is refused
   (422), and one stored before that check is dropped with a warning while the others still get theirs. A subscription
   is taken only at a push service of a browser's maker (item 1311): `[notify] push_hosts` lists them, by default
   Apple's (`web.push.apple.com`, `*.push.apple.com`), Google's (`fcm.googleapis.com` and `android.googleapis.com`, by name: a `*.googleapis.com` entry would take Cloud
   Storage buckets, which the caller names),
   Firefox's (`updates.push.services.mozilla.com`, `*.push.services.mozilla.com`) and Windows' (`*.notify.windows.com`);
   an address anywhere else is refused (422) with the host and this setting named, for a phone's key as for the Mac's
   token, because Dot posts each push, signed, to that address. A browser on a push service that is not listed is one
   more line in `[notify] push_hosts` (your list replaces the packaged one, so keep the defaults you still use). A
   subscription stored at a host that is not on the list (before this check, or a host taken off) is not sent to, and
   is kept, with a warning in the log. A subscription made with a phone's own key belongs to that phone and goes when
   the phone is removed, as its APNs device does; one made with the Mac's token belongs to none and stays. Settings ›
   General › Notifications off drops the subscription.

4. Dot's iPhone app (items 997 and 1353, `ios/`, installed from Xcode for now; what follows is the first app, `ios/Dot`.
   Its rewrite Dot Next, `ios/Next`, opens on the owner's bots instead (items 1881-1885): Dot large on top and one row
   per agent with its face and its latest line, "+" making a new agent that greets in its chat (from its name, what it
   should do and its instructions, which **Write instructions**, or Create with them left empty, has the Mac's bot
   instructions writer write to be read and edited before a second Create saves the bot, item 2150, or
   from a template, item 2061: `GET /api/agent-templates`, its questions answered and its suggested schedule added switched
   off, as the web's Agents page makes one; Dot's own first, then the catalogue's by category with a search, item 2286,
   `GET /api/agent-templates/catalogue`, a catalogue bot's page saying where it comes from and the actions it starts
   with; or from a profile pasted or the address of its file, item 2287, `POST /api/agent-templates/import`, which fills
   the form with its actions shown and **Give it every action** to lift them) or a group chat (a team of the owner's bots, or a ready team, item 2061:
   `POST /api/teams`, `/api/agent-teams/{id}/use`; the home lists the teams under "Group chats" above the bots, each with
   two of its bots' faces, read again as the home comes back and on its pull, so a team Dot made in a chat shows at
   once, item 2244. A chat a team leads is the team's, not Dot's, item 2277: the team's row says where it stands as a
   bot's does (Needs you, Working…, else the last line of its latest chat, else who is in it), with the time or the live
   mark and the unread dot, and opens its latest chat under the team's own header, the pill its bots' faces and its
   name; Dot's row and Dot's chats no longer carry it. The pill opens the group chat's profile, the one a bot has (below; its chats open
   in place); the switcher strip holds the team's other chats at work; New chat pushes
   the team's empty chat. A team with no chat yet, and one just made, opens as a
   new chat does, item 2225: the team's faces over the composer, with photos, files, the model chip and the chat's
   settings, its first message starting the chat with the team, `team_id`, on the same screen;
   a team is removed on the Mac), a bot's chat under its
   own header and menu, with a switcher strip under the header (item 2241) of the bot's other chats that work or wait on
   the owner, each a tap away in place, and, when a chat's newest run has two or more helpers (a team's bots, the parts Dot
   handed out, those that ended too), its main chat and each helper's chat with the bot's face and how it stands, the helper's sheet hopping
   between sister helpers in place, its profile (avatar, name and Edit for its name and avatar, Library, Computer with what it does on the Mac,
   Work (Work orders, Objectives, with those done or let go below the active ones, and Hand-offs with the two faces and "From → To", each to read, and
   laid out as the web's Agents page and Handoffs page are, item 2009: `GET /api/work-orders`, `/api/objectives` and `/api/team`; neither the web nor the phone
   writes them, and both scope them to the bot (the web on a bot's page since item 2035, by the same rules): an agent's page has the orders given to it,
   the objectives those serve and the messages to or from it; Dot's own has every order and objective and the messages it sent
   or was sent, not those between two other agents; all within the newest 60 orders and 60 objectives the daemon sends), a ⋯ menu with Pause bot and Resume bot for an agent (`POST /api/agents/{id}/pause|resume`, item 465), then
   Routines, Model, Activity, and a Notifications switch that is the phone's own count of its unread chats and what waits
   on the owner on the home: the Mac has no push setting per bot; a bot's profile and a group chat's are one layout,
   `ProfileLayout` in `ios/Next/App/Profile.swift`, item 2289: the header (the face, a group's overlapping faces, the
   name, one line, a bot's role or a group's purpose or "Group chat · N bots", and Edit), the notices, Library and
   Computer, Work, Configure, Notifications and Chats (New chat, the newest three, All chats), in that order, with the
   same rows, then what is one's alone (Dot's Mac, an agent's instructions); a group's Library is its latest chat's,
   its Computer follows its chats' runs (Dot's, leading the team, on the Mac), its Work is its bots' together (a
   message between two of its bots listed once), its Configure the group holds Bots (each opening its own profile),
   Routines (the schedules whose chat is one of the team's, by their `thread_id`; one is made by asking in a chat of
   it), Model (Dot's, opening Settings › Models) and Activity (the runs of its chats and what its bots did for them,
   by the rows' `thread_id` and `root_thread_id`), its Notifications switch counts by the team's id, its notice says
   when no bot is left, and its Edit renames it, says again what it is for and names its bots in their order, dragged,
   taken out or put in (`PUT /api/teams/{id}`); Pause, a model of its own, the manager review (of all the bots, made
   from one of them) and instructions are a bot's alone), and one settings sheet from an avatar button; a bot's unread mark counts the
   chats held with it, not Dot's own work (its schedules', its initiative's, what it sends the agents, the pre-push
   hook's code reviews), which marks it only while it waits on the owner, and a tap on a bot opens its latest such chat,
   item 1912, and holds it: a newer chat of the bot shows only in the list, Dot's own work in a section of its own at
   the end, item 1923; a new chat's half-written words are kept per bot, item 1914) is a native SwiftUI app over the
   item 1912; a new chat's half-written words are kept per bot, item 1914; each row, a bot's and a chat's, says where it
   stands, strongest first: Needs you in the accent while an approval, a question or a secret waits, Working… shimmering
   and a small live mark for its time while a run works, Waiting for N helpers while the run waits on them, Waiting ·
   what works in the background (a helper let go, a background command, its loop), else its last line, with the unread
   dot; Dot's face wears a ring while one of its chats works or waits on the owner, and a bot's face lives while a chat
   of it works, in its row, its profile, its chat's header and the live line, and every chat row of a chat list wears its
   face, Dot's, its bot's or a team's avatar, living while that chat works (item 2129) (a short bob, a glance to one side
   and back every few seconds, a blink, a flip about every 16 s, each face at its own moment; still at rest, waiting on
   the owner or failed; a slow glow instead under Reduce Motion; drawn only on screen and while the app is in front, all
   faces on one clock, at most 30 frames a second, which stops when no face moves); the home's search opens with chips over it (All, Messages, Bots, Files: the bots, and under their own heading
   the group chats found by their names, item 2277, the chats by their
   titles and what they say, and the files attached to them or written by their runs, three of each under All with See
   all), a message opening its chat at that message with Find in chat on its word; all from the list's rows, which carry
   `helpers` and `background` and are read again when a chat's revision moves, item 1920; chats selected together are deleted
   in one request and leave every screen at once, coming back if the Mac refuses, and the list refills with older chats
   after a deletion, item 1964-1965; Settings › General › Language chooses English or Türkçe whatever the iPhone's,
   item 1966; the owner card in Settings opens Profile, where you can edit your name and Dot’s name and see the paired Mac)
   is a native SwiftUI app over the
   daemon's own API: the chat list with the agents strip, a chat that opens from what the phone holds and catches up by the events
   after the last one, answers that stream in (a file an answer's words name is its name after its kind's symbol, in
   the words, and opens a preview sheet, an image zoomable, a PDF's pages, a text by its format (Markdown drawn as an
   answer is, its tables as grids and its source a tap away; JSON laid out; code coloured, numbered and never wrapped;
   plain text that wraps), a CSV or TSV file as a grid whose header stays in sight, or a file's facts, each drawn as it
   scrolls into sight so a file of 200 KB or 5,000 rows opens at once, its end scrolling clear of the floating Open on
   Mac, Share and Save to Files, item 2098; a link is its site's own icon before the words it was written with, a bare address
   shortened to its site or, for a GitHub pull request, `#1012` after the GitHub mark, or, for an account's page on X,
   GitHub, LinkedIn or Instagram, the handle after the service's mark, and opens in Safari's in-app
   view, the icons asked of a site only once the answer is whole; nothing is listed under the answer, items 1935 and 1961; a
   table's long cells wrap inside their rows, its columns fitting the screen, item 1961), the approvals and questions a run asks with Allow and Not now (one card that pages through a run's waiting steps and the questions, secrets' cards and kept steps a run left and went on without until they are answered, item 2223, the
   arrow beside Allow holding Allow once, Always allow in this chat and Allow all, as the web's, [The daemon](daemon.md)), one capsule
   over the composer (item 1390) whose segments are the run's status (waiting on you with its clock,
   waiting on N helpers; a run that simply works has no segment and the capsule no Stop, item 2105: the transcript's
   live line says it works and the composer's button, the field empty, is its Stop; or N helpers keep working in the background once a message of yours released the run from its wait, item 1351,
   or once the run ended done and left them at work: "5 helpers", the line under the chat's title "5 helpers working" instead of
   "Done · 1 min ago", and the chat's row in the list, item 1466; while the chat is open the app asks for the list of helpers
   every 8 seconds as long as one is live, and keeps the last count, dimmed, with no link),
   the chat's loops and the queue, each a button that opens its own sheet (the queue's has an up and a down arrow, Send now, which stops the run at work and starts the message in its place, item 2106, and Remove for each message,
   and Resume when a stop held it), never stacked and not drawn when there is nothing to say,
   a run inspector (no plan: the pill's Plan n/m opens it, item 1996; helpers with the ones at work first, each group newest first with its count, item 1467, the chat's schedules and loops with switches), the Schedules list and the models; the
   web UI stays as it is and opens full screen from Settings › Open web UI. The second slice (item 1361) adds a new chat
   (the pencil of the list: a message starts a chat of its own on the model and reasoning level picked, as the web's home
   does since item 1350, `POST /api/runs`; a model that cannot answer is refused by name with a button that sends the
   message on the default model) and an agent's first message from the strip when it has no chat; the model and level of
   a chat in the inspector's sheet (**Model for this chat**, kept by the daemon as the web's composer keeps them,
   `PATCH /api/threads/{id}`; a follow-up that names none of them starts on them, as the daemon gives a message each
   choice it leaves out from its chat, item 2071, and the Run section's **Model used** shows the model the newest run
   worked on); older messages
   (reaching the top of a chat reads a page of older runs, `GET /api/runs?before=`, and keeps the reader's place); a
   tap on a step's line opens its arguments and result (clipped, and it says how much was left out); a hold on a
   message offers Quote, Copy, Select text, the seven reactions on what Dot said, and Edit from here on your own message
   (`POST /api/runs/{id}/rewind`, the files kept as they are; not while a run works); a swipe to the right on any message (from away from the screen's edge, which is the back gesture's) quotes it: a chip with its first line stands above the text, and the message sent starts with the quote as `> lines`, which Dot reads and the chat shows as a quote (item 1972; the web's Quote button in a message's foot does the same); what is typed and not sent is kept
   for each chat, and for a new chat, across launches; the composer's microphone dictates on the iPhone (Apple's Speech
   framework, `requiresOnDeviceRecognition`: no audio leaves the phone; it asks for the speech and the microphone
   permissions when first pressed, and ends in a line, with a way to the app's page in Settings when a permission is
   off, whenever it cannot start; a pause while you speak loses nothing, item 2050); and the Live Activity, its rows
   and a notification's Open action open the chat of their run (`dotagent://run/<run id>`, or the alert's `#/runs/<id>`
   route). What it still leaves to the web UI is in `roadmap/1353.md`.

   **An empty Dot (item 2185)**: while Dot has no chat at all, Dot's new chat greets you as the web's home does (item
   2184): under Dot's face a message in Dot's voice ("Hi! I'm Dot. I work for you on your Mac, even while you're away.
   Let's get started — what would you like me to do?") streams in word by word once, then stands at once (and with
   Reduce Motion), with no model call. Over the composer stand its starters: today's email and today's calendar when
   Google is ready for Dot, otherwise **Connect Google**, which opens Connect apps (read again when that sheet closes);
   then tidy Downloads and what Dot can do, each filling the composer. Unlike the web it names no owner and offers no
   sign-ins or pairing, which are set up on the Mac.

   **On a bad link (items 1370, 1371 and 1391)** the app draws what it holds first and never makes the owner wait for the
   network. The list, the agents, each chat (its newest runs and their last 400 events, its queue, schedules and
   reactions), the models and the schedules are kept on the phone, one file each, written whole or not at all, in a
   layout with a version, within 24 MB (the chats read longest ago go first); a file that does not read is dropped and
   read from Dot again. A chat that was open before opens in its first frame. A chat opens with its newest twenty runs; a quiet *Load
   earlier activity* pill above its first message reads the thirty before them (`GET /api/runs?before=`), on a tap or
   once the owner's own scroll reaches it, the message that was first staying at the top; the pages read are held while
   the app runs and never kept on the phone, so a chat opens again with its newest (item 2115). What it asks Dot is asked together and
   tried again: a read gives up after 10 seconds, is tried three times with a growing wait and a little chance in it,
   and while the phone has no link at all it waits for the link rather than spending its tries; a second ask for what is
   already being read waits for that one, and leaving a chat cancels what it was reading. A chat that was away through
   a long run does not read the whole run: at 500 events or more it asks for the newest 400
   (`GET /api/runs/{id}/events?tail=400`; an older Dot answers with the run's first events and no
   `X-Dot-Events-Tail` header, and the app then reads the pages as before) and says that some steps are not shown. One
   quiet line in the chat capsule and chat list says *Mac asleep or unreachable since HH:MM* after five seconds
   without a link. The time is the last successful contact in the phone's time zone. Before the first contact,
   the line has no time. DotNext uses this line both for a lost phone network and a Mac that stops answering.
   **What is done with no link is kept and sent when it
   returns, once and in order**: a message shows at once under the chat as *Waiting to send* (with *Retry now* and
   *Edit*) and goes with the key Dot starts a message once by (`POST /api/threads/{id}/queue` sent again after an answer
   that was lost is the same message; a message that waited more than a day is left to the owner to send again, as
   Dot keeps a key for a day); an answer to an approval or a question goes when the link is back, and says so when the
   question had expired meanwhile or was answered on the Mac; a stop, a removal from the queue and a new order of it go
   the same way (a removal is sent as Remove is pressed, item 2134, and its message shows again if Dot refuses it).
   In the queue's sheet **Run separately**, under a message Dot says may run on its own, starts it now as a task of
   its own of the chat (item 2131). A photo of a message is kept beside it until it is sent. After the app leaves the screen it keeps its
   streams for 20 seconds (a call that ends, a quick look at another app) and then closes them, with no timer left
   running; back in front, they open at once from the last event they read, and the list is read again. The system may
   also give it a moment to refresh while it is out of sight (a background refresh, a push that says there is something
   new; iOS decides, and it may never). After the list is read, the chats that moved on are read ahead, six at most,
   three on a cellular link or a hotspot, and none with Low Data Mode on. A socket that died without a word (a path that died while the phone slept, a Wi-Fi that gave way to the cellular link) is not waited for: a connection that has answered nothing in 8 seconds, and an open stream that has said nothing for 35 seconds (Dot writes a keepalive every 15 seconds), are dropped and the stream goes on, from the last event read, on a new connection. It adds what a page on iOS cannot have: the runs at work on the lock screen and in the Dynamic Island (a Live Activity). Its look (items 1380 to 1382 and 1640 to 1644, `ios/README.md`
   › The design) is calm and adult: by default one neutral graphite family taken from the web app's Graphite theme, in two looks that follow
   the system (a card is never darker than its ground), no accent hue (the primary action is the ink itself, a link is told by
   its underline; colour is only amber for what waits on you and a muted red for what failed). Settings › Appearance › Theme
   offers the web's fifteen themes by the web's names, each a row with a swatch of its page, card and action and a checkmark
   on the chosen one (item 2282): a theme other than Graphite brings its page, cards, inks and its action's colour (the send
   button, the switches, the chosen chip), made from the web's own palettes by `ios/Next/scripts/theme_palettes.mjs`
   (`tests/js/phonethemes.test.js` fails when the web's palettes change and the phone's do not), every one held to the same
   contrast as Graphite's in light, dark and Increase Contrast; the choice takes at once, with no relaunch, and stays on this
   phone (the share sheet keeps Graphite). Flat cards with a hairline, one
   recipe for every sheet (the app's ground and one "Done"), text that follows Dynamic Type, and Liquid Glass on iOS 26 (a thin
   material before it) for the floating chrome only: the composer bar, the capsule over it, the agents' chips (Dot wears its own
   face and every other agent the bot, one neutral disc whatever its id, item 1462; a ring on each that turns, once in four
   seconds, while the agent works and is amber while it waits for you), the compose and settings buttons of the title bar; the
   Allow and Not now of an approval are flat buttons on the loudest card in a chat; message text, cards and lists are never glass. Its icons are the web app's own, Lucide's
   (item 1461: `scripts/export_ios_icons.py` writes them from the web app's `icons.js`, so an icon the web app changes
   reaches the phone; the licence reads in Settings › About › Licences; the Live Activity and the share extension, which are
   other targets, still draw the system's symbols). What it still leaves to the web UI is in
   `roadmap/1353.md`. The
   app's notifications are its own, through APNs: Settings in the app opens the
   iPhone's Settings › Dot, where they are switched (item 1005; the web push switches do nothing in the app). The
   app asks once for the tailnet address (`https://<mac>.<tailnet>.ts.net`; it loads nothing else) and is signed in with
   a code as a browser is: the code of Settings › Phone typed in the app, which trades it for the phone's own key
   (`POST /api/phone/pair`, no token needed) and keeps it in its Keychain (or the web UI's page hands the key over, one
   `dot.paired` message, taken from the daemon's own page alone). It registers what
   Apple gives it with the key: `POST /api/phone/apns` (the device token and the environment; the token that starts a
   Live Activity by push goes by `POST /api/phone/live-start-token` since item 1425, not here) and, for the Live Activity once opened, `POST /api/phone/apns/activity` (`DELETE` once it was swiped
   away, and when the app opens with none). Only a phone's own key registers
   (403 for the Mac's token). The daemon pushes through APNs with the key of `[apns]` (`key_path`, a `.p8` file outside
   Dot's home, never logged; `key_id`, `team_id`, `topic`), and pushes nothing through it while they are empty. An alert
   says the title Web Push says and a fixed line ("Open Dot to see it."), never the question, the draft or the result,
   since Apple reads what APNs carries, and sets the app's badge to how many things wait on you (item 1422, the `count`
   of `GET /api/needs-you`: a number, nothing of what they are); a message Dot wrote to you goes as "Dot has a message for you". An approval of a
   step of low or medium risk has Approve and Deny on the lock screen (item 1008), each after Face ID or the passcode,
   which the app sends as the app's page does (`POST /api/approvals/{id}/decision` with the phone's key, no note, no
   "don't ask again"); a step of high risk (money, a message or a post sent for you, a credential), a question, a
   secret and a handoff open Dot, where you see what is asked. An answer that does not reach the daemon is said in a
   notification of its own ("Dot did not get your answer"); one the daemon no longer waits for is let go. Another
   app's Share sheet has Dot (item 1009): a page's address, a text or up to four pictures (sent as JPEG, 2,048 px on the
   longer side at most) go to Dot as a new chat, with the words you add of what to do with it ("Look at this." when you
   add none), through `POST /api/attachments` and `POST /api/runs` with the phone's key; the share sheet reads the
   address the app was given (which a build with `DOT_HOST` held to that host) and its key, and sends nothing until you
   tap Send. A picture is made small without being opened whole (ImageIO), as a large photo opened whole took more than
   a share sheet may hold. Dot Next has its own share sheet (item 2143, "Send to Dot"): from X, LinkedIn, Safari or any
   app, a post's or a page's address, a text or up to four pictures go with the words you add, to a new chat with Dot
   or one of your agents, or into one of your eight most recent chats (the list Dot Next keeps, read again from the Mac
   when it answers). The message is kept first in Dot Next's app group (`v2/share-inbox/`), then sent at once with the
   phone's key (`POST /api/runs`, or `POST /api/threads/{id}/queue` for a chat, its pictures through the attachment
   upload) under a key of its own; when your Mac does not answer, the sheet says so and Dot Next sends it from its
   outbox once it reaches the Mac, as any message you type there, with the same key, so it starts once. A refusal
   (the key no longer taken, a message too long) is said in the sheet, and nothing is kept. The phone has one Live
   Activity (item 1093): on glass, "Dot" and how many
   runs are at work ("2 at work", "All done"), and a row for each run of yours (not a helper's, a schedule's, a
   watcher's or Dot's own), the runs at work first, then those that ended last, four at most: its chat's title (40
   characters at most), what it does now (item 1004: "Thinking", "Browsing the web", "Searching the web", "Running a
   command", "Reading files", "Writing files", "Using your Mac", "Using <app>" for a connected app, "Working with
   helpers", "Writing the answer"; never what the step was about: no address, file, command or words of the model) or,
   once it ended, the agent that worked on it, and its status in its colour (Working, Waiting, Done, Failed, Stopped).
   The Dynamic Island shows what the newest run at work does now, as the symbol of its tool (a globe browsing, a
   terminal running a command…), pulsing; an orange hand while a run waits for you, a check once none works (item
   1113). A row's status stays whole on its line; the title gives way. The app opens the activity itself when you
   start a run in it (a message, a
   queued message, a resume or a loop: the page posts `{type: "working"}`), unless one is up, and it comes without a
   notification (item 1096). A run started on the Mac, or by a schedule, opens no activity, but for a phone that gave
   its push-to-start token (items 1425 and 1445, iOS 17.2 and later, `POST /api/phone/live-start-token`, which the app sends as
   soon as iOS hands it over): the daemon starts the
   activity there by push, with the notification Apple requires of a start (a fixed title and line), when the phone shows
   none and the app is not in the foreground, at once for a command that ended in the background and for any other row
   of the activity (a run of yours, or the run that goes on in your chat when an agent's order came back or a run was
   resumed) once it has worked 30 seconds, and at most once in ten minutes for a phone (a schedule's run is no row of the
   activity, item 1096, so it starts none). You are notified when a
   run of yours ends or waits for you, as you allowed Dot's notifications in the iPhone's Settings. The daemon can keep
   the alert of a run's end from a phone whose app shows Dot (item 1420): the app says so with `POST /api/phone/activity`
   (in [the app's calls](#the-iphone-apps-calls) below), a lease that it renews every 25 seconds, and for as long as it
   holds the end of a run, of a schedule's run and of a campaign are not sent to that phone as alerts, while what asks
   something of you (an approval, a question, a secret, a hand-off), a draft, what Dot tells you and its own warnings
   are sent whatever it says, and so is every Live Activity update. The app sends the lease (item 1440), and agrees with it
   (item 1446): while it is active and shows a chat, an alert about that chat (a run of it or of its helpers, by the run
   its route names) is not drawn, whatever kind it is, since an approval or a question of that chat is its own card; an
   alert about another chat is a banner with its sound, and so is every alert while the app is inactive or shows the list. The app's pushes come in three kinds that each phone switches for itself (item 1421,
   `GET` and `PUT /api/phone/push-settings`): *needs you* (an approval, a question, a secret, a hand-off, the end of a run that is blocked or waits on you, and Dot's own
   failures you are to look at: a schedule that did not run or was switched off, learning that stopped, a restart after
   an unexpected stop), *ready* (a draft written for you to send, what Dot tells you on its own) and *done* (a run that
   succeeded or failed without waiting on you, or a schedule's run or campaign that ended). All three are on until the phone
   says otherwise. A kind that is off is not sent to that phone, and a schedule's own level of notices (Settings › Scheduled tasks) still decides whether the end
   of its run is told at all. Once the app sent
   the activity's token every change goes to it, and an activity whose token came before its run started waits a
   minute for it (one opened by a request that started no run, a message queued behind a held queue, ends then); a step goes at most every four seconds, the latest kept, with APNs's priority that spares the battery; a start,
   "Waiting" while an approval waits, and an end go at once. An ended run stays a row 15 minutes, and once no row is
   left the activity ends and goes; a run that ended where no event told of it (closed as the daemon started, its
   command's process gone) is read as ended within a minute (item 1108). One you swipe away is forgotten once the app has told so (at once while it runs,
   else when it next opens: until then the changes go to the one that is gone), and the next run you start in the app
   opens a new one; one older than the eight hours iOS keeps one is forgotten; a daemon that starts again goes on
   showing the runs still at work on the one it finds, and ends it when none is. One with no change for four hours is
   marked stale. A token APNs calls gone (410,
   `Unregistered`, `BadDeviceToken`, `DeviceTokenNotForTopic`) is forgotten, and so are a phone's tokens when it is
   removed.

On a phone Dot works as an iPhone app does (item 1079): a menu (a chat's "…", a row's "…") is a sheet from the foot
of the screen, its choices in groups and Cancel at the foot; a finger's hold of a chat's row in the sidebar opens the
same sheet, as a right-click does with a mouse; a swipe from the screen's left edge does what the button at the top
left does (back, or the list of chats), and in the iPhone app it is the only swipe back: WebKit's own went back in the
history at the same time, to the chat opened before (item 1272; it takes a new build of the app, and in a Safari tab
Safari's own swipe goes back in the history, which a page cannot turn off, so on a phone's touch screen a link of the sidebar, a notification tapped, the toast's Open and the home after the open chat was deleted take the place of the page left in the history instead of adding one: what it leaves behind is nothing to go back to, and the swipe is Dot's, item 1321; a page opened by a link of a page keeps its place, and Back leads to it); a row of a list and a chat's row darken while pressed, with no grey box of the
browser, and nothing stays tinted after a tap (item 1086: every style of a pointer resting on something applies only
where a pointer can rest, `@media (hover: hover)`, which `tests/unit/test_touch_hover.py` holds), and a sheet takes
the focus itself, so that its first choice is not drawn ringed; a queued message moves a place up or down from its own two 44 px arrows (item 1348: a drag on a row took the swipe
that scrolls the chat, and is gone). Settings ›
General › Notifications reads again what the iPhone's Settings allow when you come back to Dot: before, a switch
turned off by iOS stayed off until the page was loaded again, which a Home Screen app cannot be, and it said to reload.

On a phone the page holds still (item 275). Every page fits the screen's width: a long link, path or word breaks, and
code and tables scroll in their own frame. No page lets the phone zoom into the field that gets the focus: on an iPhone
and an iPad the viewport allows no scale past the first, so a field has the size it has on the Mac (item 311), and on
another touch screen no text field is under 16 px. A double tap does not zoom, and the page does not stretch past its
ends. The app added to the home screen runs to the screen's edges, and
the bar, the sidebar, the composer and the side panel keep out of the rounded corners, the notch and the home
indicator. The bar stays at the top of what is seen, also while the keyboard is up, and the composer, the drawers and
the dialogs stand on what is seen too: iOS 26 can leave the page panned once the keyboard has gone, which left a band
under the composer and the tops of the drawers under the status bar (item 293). On a touch screen a page leaves the
caret for a tap as it opens, so the keyboard comes only when you ask for it, and a message sent by touch puts it away
again, so the answer has the screen; the iPhone app does the same (item 2133).

A phone that comes back to Dot finds it as it left it (item 328). Back from the background, the page makes its
connections again without a word for 8 seconds, as long as a phone's network (a VPN such as Tailscale) takes to wake,
counted from the return even for a connection that broke while the page was away (item 709);
only a connection still not there then shows the bar's pill and, on a chat's page, the capsule over the composer says so
(item 2104), with no note over the conversation, so that nothing read moves as it comes and goes. What changed meanwhile is read again, and only
what changed is drawn again: the sidebar and the helpers keep the rows that did not. Opened again after iOS let it go,
Dot does not wait for the network either: the service worker answers from its copy (below), and while the page waits
for the daemon a curtain shows the chat it opens on, its bar and its composer with the draft, where the chat's page has
them. The curtain lifts once the chat is there, and says that Dot connects only after those 8 seconds. The browser's bar
(the status bar of an app on the home screen, Safari's tab bar) takes the colour of the page's ground, in the theme and
the scheme on screen.

On a phone Dot reads at a phone's size and takes a finger (item 329). On a touch screen of a phone's width (720 px and
under, or under 500 px high on its side) the body is 16 px, as iOS's own text, a hint 15 px, and only the times, badges
and the like are 13 px; Settings › Appearance's Interface size still scales them all, and code keeps the size chosen
for it. A phone's buttons and fields are 36 px tall and the small ones 32 (an icon button answers a finger's 44 px around it, and a button keeps its words, item 787), the heads of the steps and the rows of a
delegated run keep 40, and what sits in a line (a chip, a way to a page) 32; a link inside a line of text is no target
of its own. A switch's 32 by 18 px track (the same as on a Mac, item 1325) sits in a 48 px box (item 337); a tap anywhere on a setting's row turns its
switch, and a step's duration shows without a hover. An iPad and a Mac keep their
sizes. Where a page names a setting of the config file, it says what it is in words, the key after it in faint type.

Every screen was looked at on a phone, shot a screen at a time at 390 by 844 (item 606): what is tapped without being a
button is 32 px or more (the buttons of the details' head, the name of a file a run changed, the star of a model, a licence's
notice); a toast stands under the bar, across the page, and never over the composer, its send button or the stop button
of a run at work; a sentence with a button beside it (the token this browser keeps, Appearance's two choices that follow
the theme) gives the button a line of its own; a note the owner decides on (a forgotten one) has its buttons under its
words; the buttons of a version in Self-improvement wrap rather than reach past the edge of a phone 320 px wide; the
file's panel keeps the room for the file's name, and Open on the Mac is its icon; a file open over the whole screen
keeps its head (its name, Close and its views) under the status bar and the Dynamic Island (item 1006); Add and Cancel in a service's key form
have space between them; a ready team the owner has already says so under its words, which have the card's width; and
the name of a plugin is not cut by an ellipsis while there is room for it, which WebKit did to every name of two words.

On a phone the settings open on one sheet (item 995, the owner's ask of 2026-11-05 for one plain sheet; before, a list
of seven sections, items 330 and 845), which Settings at the foot of the sidebar leads to (item 1328; before, your initials at the top of the home): General,
Appearance, Rules, Memory, Vault and Snapshots, then the groups Agents (Agents, Models, Browser, Web search, Scheduled tasks,
Campaigns, Self-improvement; the sidebar has no Schedules icon, so its page is a row here), Connections (Connectors, Plugins,
Skills, AI services, Phone, Channels, Hooks), Maintenance (System, Self-repair, Diagnostics, Speed) and About (Open source licences), and under them the first
steps while one is left (item 996: over the rows they came late and pushed a row from under a finger).
A row is one tab, its name over a line that says what it holds, with what it holds at its right (the theme on screen,
how many notes there are, how many items the vault holds; Models no model's name, item 852). A row opens its tab on its
own, the bar naming the tab, with no row of the section's tabs over it, and a card's name stands over the
card, as a section's title does on the redrawn tabs (item 576); a card that folds keeps its name on its ground. In a
Mac's window the sidebar is the settings' nav while they are open, the same rows by their names (items 562 and 999); see
[the daemon, the web UI and the service](daemon.md#the-daemon-the-web-ui-and-the-service). On a phone
Appearance draws the colour schemes as phones and puts the themes two a row, and its Interface size starts at a phone's 16 px
(item 331). A service's page of Settings › Connectors and an agent's editor name their cards the same way, a row of the
home's Today strip keeps its facts to one line that fades where it runs out of room, and Handoffs' empty page says what
brings messages there (item 332).

At a phone's width (720 px and under) Dot is laid out like a phone app (items 294 to 298). The sidebar is the
list of chats over the whole screen, the phone's home (item 991), and the same component as a Mac's, a finger's room
larger (item 1328, after the reference app's): the search at the top with three small buttons at its right (the agents'
menu, a new agent (item 1259: its face, its name, what it should do and its instructions, item 2150, then its
conversation) and a message to Dot), the chats as rows of three
lines (the agent's badge and name, the title, the last line; item 1327), the dock of **Working** and **Settled** under them
and, at the foot under the thumb, four small buttons: Settings, Connect apps (item 492), Watch the Mac and Models. The agents
are the menu behind the first button, not rows of faces (until item 1328, the agents you worked with last stood as rows of
44 px faces, item 1265): each its badge, its name and how many chats it has, to its conversation (its page while it has
none), then All agents, New agent and Campaigns. A conversation with an agent is a row among the days like any chat
(until item 1328 the agents' conversations left the days), and a search finds it there. A chat's bar is the Mac's (item 1329): 52 px, on the page's own ground, sticky, with a hairline under it only once the
conversation has scrolled; at its left the way back (items 338, 1079 and 1321: the rules of Back and the edge swipe are
unchanged), then the breadcrumb, the agent's badge and name, a slash and the chat's title (the model is in the panel's
Details); at its right the panel's switch, Dot's computer once the run has had a page and the helpers with their count. The
conversation begins under the bar, which no longer floats over it as three panes of glass (item 1119). A new chat and an
agent's page wear the same bar (item 1123). An agent's page
is its conversation (item 1272): it loads as a chat does, Dot's three dots in the middle, its face, name and box stand
in the middle of the room under the bar, and its way back is the list of chats, or the agents' page it was opened from.
Over the composer there is one row and nothing stacked (item 1383, which ended the bar of item 401, the line that waited
on the helpers, the queue, the loops and the commands at work, five panes one upon the other at different widths): a
capsule of glass (a blurred translucent surface with a solid one where the browser draws no blur), its segments divided
by hairlines and each at least 44 px tall, in the middle of the dock, with the way down a round button beside it and
never a layer over it. Its segments are the run's status while it is more than work (**Waiting for you**,
**Waiting for 2 helpers** while the run has stopped for them, or **Chat updates interrupted** if only the chat stream
drops; a run that simply works has none, and the capsule no Stop, item 2105: the composer's send is the Stop), its
plan, **2 helpers**, the chat's tasks (**2 tasks**, item 2013), the loops (**every 10 min**, **2 loops**), **1 queued**
and **1 running**, each there only while it has something to say, and with none the capsule is not drawn at all. A
daemon outage appears in the shared line under the bar. A row too narrow says
fewer words (the counts alone for the secondary segments, then the same closer together) and at 320 px, with
everything to say, takes a second line that keeps the status in words, never a scroll or a cut. A tap on a segment opens its detail as a sheet from the foot of the screen, one
at a time, which closes by a tap outside, by Escape, by its handle or by a swipe down: the queue's rows with their
arrows, the loops with when next and **Stop repeating**, the commands with their words wrapped and **Stop**, the helpers
with **Details** and **Stop**, the chat's tasks with how each stands, **Stop** and **Open**, the plan. What Dot asks, and the Continue of a task that was cut off, are cards of their
own directly over the capsule, never folded into it.
It respects reduced motion and its segments have focus rings, names and `aria-expanded`. A window wider than 720 px
keeps the bar of item 401 and the panes over the composer.
A list row (Campaigns, Scheduled tasks, agents, notes) is its face or switch, its title and its buttons on one line, and
what else it says (chips, text, times) under them across the row's whole width; a card's head with a line beside its
name puts the line under the name (item 436). The conversation keeps a chat's rhythm (item 401):
a turn after a turn keeps 8 px and the rows of what a run did 4, what you wrote sits in a box that holds its words in 8 px above and
below and 12 at the sides and is rounded 10 px, one of a line and a longer one alike, as on a Mac (items 1101, 1205 and
1324; what Dot says stands in a quiet bubble of its own, item 2122, which item 1335 had taken away; on the phone Settings › Appearance › Dot's messages › Plain draws it with no bubble at the column's full width, item 2283), a step's head is 32 px tall with a call's row 34 px from the next and no empty line under it (item 438), so a
phone shows more of what the run did without shrinking the prose. A chat is one screen (item 352): the bar
and the composer stay where they are and only the conversation scrolls, so a scroll, its bounce at either end and the
keyboard move nothing else. The conversation is that one scroller and it is as wide as the screen (item 1349): the page's
12 px at its sides and its 16 px under the bar, which scroll nothing, are the conversation's own padding now, so the
system's scroll bar stands at the screen's edge and a swipe that begins at the edge scrolls; the dock lets a touch through
where nothing of it is drawn, so the gaps beside the capsule scroll the conversation too (item 1383), and the way down,
a round button beside the capsule, covers nothing of the dock while it shows. While a run writes, the conversation
follows its new words only while the reader is at its end (item 2110, `js/followrules.js`, DotNext's `followsAfterScroll`):
their own move up (a wheel, a finger, a key) stops it at once, even a few pixels from the end (a scroll bar dragged stops it past 140 pixels), and the
next word no longer pulls them down; only the end itself (within 8 px) or the way down starts it again. The window never scrolls and does not stretch past its ends;
on the pages that scroll (the chats, Settings, Models, Memory) the window alone scrolls, with no box of the page beside it
(`tests/smoke/test_chat_one_scroller.py`). The composer stands at the conversation's foot on the page's own surface, a rounded box with a hairline edge (item 1330: the
pane of glass of items 374 and 401 and the quiet resting box of item 1120 are gone), with no band of the page's colour
behind it, and the conversation scrolls under the dock, its last line kept clear of the bar however tall the composer grows.
The words always take their whole line, and the line under them holds the "+", the model, the context meter, the microphone
and the send, each 36 px, from the start: nothing waits for a touch and no touch elsewhere puts the line away. The model's
pill stands for every choice of the run (item 1121): after the name it says the mode when one is named and the
reasoning level in small words, not the approvals, which the owner read as a part of the model's name (item 1163); a
long name gives way to an ellipsis and the level stays whole. A tap on it opens the chat's settings (item 1202), a
sheet from the foot of the screen with Close, the title and Done at its head: the default's row with Change, the
favourites, then a section per provider that opens and folds (the chosen model's open, the others saying how many
models they hold), each model with a tick and a star; under them the Options as one card in the iPhone app's order and
words: Reasoning (the model's own levels in full words, opening in place), Fast mode as a switch only for a model that
has it, Approvals, and Plan first as a switch; then Mode, and How Dot works with its switches; the search of the models stays at the
sheet's foot. A pick keeps the sheet open; Done, Close, a tap on the dim above it or a drag of its head down puts it
away. In DotNext the composer's model chip opens the same choices (item 2204): **How Dot works** on top, with **Mode**
as a menu of Auto, Task, Chat and Research, each with what it does, then **Goal mode** ("Keep working until the goal is
reached") and **Plan first**, which a chat has neither of; then the recent models and the Options: Reasoning, **This
message only** (Ultrathink or Ultracode, when the model has their level; the word ultrathink or ultracode in the message
arms it too, as on the web), Fast mode and Approvals. Done keeps the mode, model, level, speed, approvals and goal
mode for the chat's next follow-up, and the chip names the mode when one is chosen. A chat with none kept starts
from what its own last run ran on, in a helper's own chat the helper's run (item 2290). In Chat mode the list also offers
models without tools, marked "Chat only, no actions". The conversation scrolls up and down only
(item 360): a table or a block of code wider than the screen scrolls sideways in its own box, and a step's command or
tool name stays on its row's one line, cut by an ellipsis (items 512 and 513). A helper's row, in the card of the group it belongs to, is two lines at this width, as on a wide window (items
1281 and 1331; item 401 made it one, which left the name the line and the goal three letters): its face, the job as its
title, then what it does now, each cut by an ellipsis rather than wrapped, with the word of its state over its time at the
right and the chevron; the way to its own page shows on the row once it is open, not as a second icon on every closed one. The
group's own head is one line. The details rise from the foot
as a sheet with a grabber, and a drag of its head down closes it, one card of sections as on a wide window (item 2173); its Lineage (item 1332: the
task and its helpers, each with how long it has worked and a dot for how it stands) and says of each agent its state,
its model and what it does now, or did last for one that ended (on a wide window too). Dot's computer stands in it
once a run opened a page or took a screenshot. In DotNext, This chat's **Show in This chat** lists its sections: a tap
shows or hides one, a row's handle moves it, Reset to default brings them all back (item 2174). Dot's computer opens over the whole screen, with the page's address and who has control (Take
over), and goes back to the side panel when it closes. **Zoom** beside the address, or a tap on the page while it is
only watched (in a Mac's window too), opens the view in the full-screen viewer, live (item 1071): two fingers, a double tap or − and + zoom it,
to read a page's small print; the frames come at JPEG quality 80 (50 before), so the print holds when zoomed.
**Watch** in the sidebar's head shows the Mac's whole screen live, at any moment, with no task needed
([Watch](browser-and-computer-use.md#watch-the-macs-screen-live), item 1264); turn the phone sideways for a
larger picture.
**Use it here** holds the run and uses its page from the phone
(item 475): a tap clicks, a drag scrolls the page, a finger held still and then dragged drags on it, two fingers zoom
the picture, and **Keyboard** types into the page; the card of a browser step handed to you offers it too, and **Return
control** gives the run back and closes the view (item 491). A tab a tap opens is not the one the picture shows.

The button at the top left is the one way back (item 338): a chevron on the page's own ground, no circle around it
(item 373), in a 36 px box. On a chat's page, wherever it was opened from, it opens the list of chats in place, as the
sidebar comes over the page: the address stays the run's, and no page of chats stands between them (item 401). On a
delegated run's page it says Back and leads to the run that started it. On any other page opened by a link of another
page (a service from Connectors, a tab from the settings' list) it says Back and returns to that page; on a page opened
directly that has one above it (a settings tab, a service's page, a team's or a campaign's page, Handoffs) it
leads there; an agent's page is its conversation and opens the list of chats, as a chat's does (item 1272); on a page opened from the sidebar it is the way back to the list of chats. The browser's own Back and
Forward and a reload keep it as it was, and it is reckoned again when the phone turns. A chat that goes on at another of
its runs (a follow-up, the queue's next message, Continue, an answer, a rewind) stays the same page: it keeps its way to
the chats, and the browser's Back skips the run it went on from (item 345). The pages' own links back show in a wider
window only.

An app added to the home screen keeps storage of its own, apart from Safari's (iOS does so), so it has none of the token
that the signed-in address gave Safari, and its sign-in screen asks for a sign-in code instead (item 267; the same
screen opened on the Mac itself, at a loopback address, says to open the Dot app or to sign in from Terminal, and that
the code is for pairing a phone, which it takes too): Settings ›
Phone, on the Mac or in Safari where Dot is open with the Mac's own key, shows one with **Show code**, eight characters
in two groups (Crockford's base32, typed in any case, with or without the dash), good for ten minutes and for one use; a
new code takes the place of the one before, and five wrong tries use a code up. The app trades it for a key of the
phone's own (`POST /api/phone/pair`, one of the routes that take no token, beside the health check, the proof and a signed
call to a [hook](hooks.md); the Host and Origin checks hold for it as for any other; item 670): `phone.<id>.<secret>`, which the daemon keeps nowhere: it
keeps the key's SHA-256, the phone's name (iPhone, iPad, Android phone, read from its browser), and when it was paired
and last used, in `<home>/phones.json`, readable by you only. The phone proves the daemon with its key as with any token
(the proof is keyed with the key's hash, the one thing the daemon holds of it). The daemon is not proven before a code
goes, so the screen sends nothing that cannot be a code: a token pasted into the code's field stays on the phone. A
code is as good as a key while it lasts: whoever reads it and reaches the port first is let in, so it is asked for when
the phone is at hand, and a phone that the code then refuses means that someone else used it. `POST /api/phone/pairing`
gives a code, `GET /api/phone` the addresses. Neither the code nor a key is logged. Twenty phones at most hold a key;
the twenty-first pairing is refused until one is removed, and its code stays good. A `phones.json` the daemon cannot
read keeps it from starting, and says so: a fault is never taken for no phones, which would pass for a removal; deleting
the file unpairs every phone. The phone reaches Dot while the Mac is on and awake.

Until it is removed, a phone's key is as strong as the Mac's own key, but for the ways into Dot: it cannot make a
sign-in code, nor see or remove the paired phones, nor switch the iMessage channel or pair or remove a number of it,
nor set or change the X or LinkedIn account whose posts Dot takes as yours (item 2144) (403), so a phone that is taken
cannot open another way in, nor close yours. Nor can it widen for good what runs do
without asking, which would outlast its removal (item 678, 403): add a connected app (a server Dot starts runs its
command at each start of the daemon), or one another agent of the Mac set up, switch Dot's safe box for commands or its
extra checker (the typed judge) off, add or switch on a rule that lets steps through
(allow, pre-approved), delete or
switch off a rule that asks, delete or switch off an allow rule that a pre-approved rule after it would stand in for
(an allow rule asks of a run that read outside content where a pre-approved one does not; item 981), or move any rule; what narrows (a rule that asks, the safe box on) it still does. Free mode (item 922) is yours to switch
on from the phone, as you asked (item 2125): the daemon takes the switch from a phone's key only with `confirmed`
(403 without it), which the phone's app sends once you said yes to what free mode means: Dot Next's Settings ›
Permissions opens a sheet that says it (no task asks you anything, a payment, a mail or message sent for you, a post or
a release included, in every chat and every mode until you switch it off) and asks Face ID or the passcode (item
2126), and the web UI on a phone shows the same words in a dialog. The Mac shows a notification
naming the phone before free mode is on (one `osascript` cannot show leaves free mode off; a banner macOS keeps back,
under a Focus or with notifications off, Dot cannot know of), and the daemon log keeps every switch with who made it
(`free_mode_set`). Switches are taken one at a time, so the last one asked holds, and a phone removed meanwhile
switches nothing. The daemon cannot check how the phone confirmed: a key taken from the phone can send the
confirmation too, so the notification is what tells you; off is one tap from anywhere. What is
shown or connected on the Mac alone (the eye of the vault, 1Password, a sign-in of Google or Microsoft, the microphone's
pane of System Settings) answers the installation's token alone, never a phone's key, whatever address a phone's request
names. A phone's key may save, replace, check and remove the API keys of the AI services (item 2054), never read one: a phone
that is taken could put a key of someone else's account in place of yours, so every such change is told to you on the
Mac and your other ways at once, naming the provider and the phone, and is limited to 5 in 10 minutes; remove the phone
(the tell names it by its id, as Settings › Phone lists it) and put your own key back. The tell reaches the Mac as a
desktop notification while Dot's window is open, your Messages channel if it is on, and the Mac's list of tells; the
push goes to the phones too, the one that made the change among them. The keys of the web search services (Settings ›
Web search) are not among these: a phone saves them untold, as before. `yolo`, which asks nothing but a payment (items 2069 and 2140), is
yours to use from the phone as from the Mac: a phone's key can start a run, a chat
or a campaign in `yolo`, make a schedule, a loop of a chat (`/loop`) or an agent kept in `yolo`, switch one on or let
one go on, and what such a run does is not held by these limits (it may do whatever your account may). Removing a phone
does not undo what it did: a phone that may have been used against you is removed, the installation's key made new as
well (below), and what it may have changed looked over (schedules, campaigns, agents, Settings). On a phone, Settings
› Phone says so and has no Show code, and Settings › Channels says where to pair a number. The paired phones' file is one of Dot's own files, which a run's commands and file
tools can neither read nor change in every mode but `yolo` ([Safety](safety.md)).

A phone that is lost, or that should no longer reach Dot: **Settings › Phone › Paired phones** lists each phone that
signed in with a code, with when it was paired and last used, and **Remove** signs it out at once (`DELETE
/api/phone/phones/{id}`): its key is refused from its next request, the streams it has open end, and it is back at the
sign-in screen, where a new code is needed. Its APNs device and the web push subscriptions it registered are deleted
with it (item 1311). A phone paired before item 670 holds the installation's own token, which
does not expire, and is not in the list. Take such a phone off your tailnet in Tailscale's admin console, which cuts it
off at once. To make the token it holds worthless too, delete `<home>/api-token` and run `dotx service restart`: the
daemon makes a new token, every browser and phone signs in or pairs again (`dotx open` opens the web UI signed in), and
the desktop app reads the new one from the file. `tailscale serve reset` stops presenting Dot on the tailnet, and taking
the name out of `[server] reach`, then restarting the daemon, stops it answering to that name.

In Dot Next, every banner that says the Mac refused the phone's key (the home, Settings, Settings › Mac) has **Pair
again**, which forgets the key, the address and the saved chats and opens the pairing screen at once, whether or not the
Mac answers. A pairing QR code scanned while the key is refused opens the pairing screen with its code, with no question
first; with a key that works, Dot Next asks before it forgets it (item 2187).

Added to the home screen, the app carries its manifest: `id` `/`, so that a phone that adds it again keeps one app and
not two, and the light scheme's own ground, `#f8f7f4`, as its `theme_color` and `background_color` (the bar and the
screen between the tap and the first frame, the colour the page gives the browser in the light scheme), so that no white
flash or strip of amber shows while it opens. Beside the plain icons it carries a 512 px `maskable` one, its artwork at
four fifths of the square on that ground, which a launcher that rounds or crops an icon draws whole; a long press on it
offers **Chat** (`/#/runs`, which read New chat before item 1279) and **Settings** (`/#/settings`). Since iOS 26, which opens what is added to the Home
Screen as a web app, iOS takes the added app's icon from the manifest, which therefore names only PNGs of a size each,
the 180 px touch icon among them (item 661): an SVG of any size there outranked every picture and is not drawn, so an
iPhone added Dot with the letter D. Before, iOS drew it with one of the page's `apple-touch-icon` files (items 410 and
550), which the page still names: 180, 167, 152 and 120 px under the icons folder (`/icons/touch-icon-180.png` and its
siblings), which the page names at absolute paths, so that a path or a cache of an older icon cannot leave it with the
letter iOS draws for an address that has none. A web clip added before an icon changed keeps the icon it first drew
until it is removed and added again; iOS keeps that drawing of the app itself. The 180 px files at the root
(`/apple-touch-icon.png`, its `-precomposed` twin and the `180x180` names) stay for the names iOS tries by itself when a
page names none. A phone's own process fetches the icon outside the page, so those files, the manifest, the favicon and
the icons folder are served with a resource policy that lets another origin read them, and a name of `[server] reach`
written with HTTPS's own port (`:443`) names this server too. A request the daemon turns away is logged
(`request_refused`, with its path, status, reason, Host and Origin, never the token), so that an icon that does not come
says why in `dotx.log`.

The daemon answers with gzip what a browser asks it for that way (item 381): the pages' scripts and sheets and the API's
answers, past 1 KiB; the event streams go as they are written, and the fonts and the images, compressed already, as they
are. The page names the modules its entry script imports statically (`modulepreload`), so a phone asks for them at once
instead of one import after another; a page that is not the chat or the home loads its script when it is first asked
for, and the browser fetches those scripts once it is idle, so that the first one asked for opens at once (item 388).

The service worker (`sw.js`) keeps the shell files as a fallback for when the Mac is out of reach and caches nothing
under `/api`. It keeps them by the build of the pages they are of, which the daemon names in the `X-Dot-Pages` header of
every file, one build at a time (item 328): a page opened while the network has not answered within 200 ms is answered
from that copy, every file of it from the same copy. When the network's answer, once it comes, names another build, the
next opening waits up to 5 seconds for the network, and keeps that build whole (item 359), so that a phone whose network
is always slower than 200 ms takes an update all the same; the copy answers until then, and when the network fails or
does not answer within those 5 seconds. A page of another build than the daemon's loads again before it shows anything,
so that it never meets an API it does not know. A page loaded from them while the daemon is out of reach says so and
tries again by itself (item 200): after 2 seconds, then twice as long each time up to 30, and at once when the browser
is back on the network or the page back in view, until the daemon answers. A page opened when the network fails and no
copy was kept of it (the first opening from the home screen after the app is added, say) is answered with
`offline.html`, which the service worker keeps as it installs: it says that the Mac cannot be reached, and to check that
it is on and that Dot runs on it, then to try again. A script or a font that cannot be had is still an error. Without
Tailscale, the same works on the Mac itself (`localhost` counts as secure) and on nothing else.

**On a bad link: the web app (items 1520 to 1524).** The web app on the Home Screen does what the iPhone app does on a bad
link (above, items 1370, 1371 and 1391), with the same numbers and the same rules; its layout of files is its own. The
service worker caches the shell. The page keeps chat copies and the outbox on touch screens. Desktop and phone
browsers both show the outage line when they lose contact with the Mac. A desktop browser can still reach Dot
on the same Mac when the browser reports that the network is down.

- **What it keeps (item 1520).** The list of chats, the agents, the status and the other lists the shell draws, and for
  each chat it opened the record of every run before the one it was opened at, the last 400 events of that run and of the
  newest 11 before it, and its queue, in IndexedDB (`dot-cache`, with a version
  in its layout). A chat is one record written in one transaction with the index of what is kept, so it is whole or not
  there; the cache holds 24 MB at most (the chats read longest ago go first, the chat on screen never), one chat never
  takes more than 2 MB (its oldest events go first), and a record that does not read, of another layout or cut short, is
  dropped and read from Dot again. Everything is dropped when the phone's key is forgotten and when the key or the
  address is not the one it was kept for, and no part of the key is kept (only a fingerprint of it, to tell whose cache
  it is). A page that cannot use IndexedDB (a private window, a store that is full) goes on as it was, reading from Dot, and so
  does one whose IndexedDB does not answer: what the page waits for from it (a copy of a chat or a list, the claim of
  the cache, the outbox it sends by) is a copy that is not there after two seconds, so that a chat opens and a message
  goes on a browser whose database hangs.
- **What it draws first.** A chat read before is drawn from its copy at once, before Dot is asked anything, with its
  queue; the page then asks only for what changed: the stream goes on after the last event the copy holds, and the run's
  record, its questions and its lessons are read again. The lists answer from their copy while Dot cannot be reached, so
  a phone with no link opens on its chats instead of on "Dot cannot be reached"; with a link, Dot is asked at once and
  the copy is looked for beside it, so that the cache is never on the way of an answer. A refusal of the daemon's (a key
  it does not accept, a run it no longer has) is never answered from a copy, and a run Dot no longer has is dropped from
  the cache. A copy is dated by when Dot last said that this is how the chat stands: one that was only drawn again never
  looks fresher than it is. What the page needs to open is Dot's status; the agents' looks, the owner's themes and Dot's
  name are read beside it, and one of them that cannot be reached, with no copy to answer it, leaves the page with its
  defaults, not without its chats (any other failure, a key that is refused or an error of Dot's, fails the opening as it
  always did). A chat whose events were cut to the newest (400 at most, fewer when it passes the 2 MB a chat may take)
  says *Some steps are not shown* when it is drawn from that copy, as one that was away through a long run does.
- **Reads that try again (item 1521).** On a phone's touch screen, once Dot has answered the page, one wrapper makes the
  reads (`js/api.js`, the rules in `js/retryrules.js`): a try gives up after 10 seconds, a read is tried three times
  with a wait that grows from 0.4 s to 3 s and has chance in it (half fixed, half random), within 20 seconds in all; a
  refusal (a 4xx but 408 and 429), an answer that cannot be read and a read that was cancelled are never asked again;
  while the phone has no link at all (`navigator.onLine`) or the page is out of view, a read waits for the link and the
  view instead of spending its tries; the same read asked while it is on its way is one request, each caller having an
  answer of its own to change; and a read ends when its page leaves (the chat's reads end when the chat is left). A
  list the phone holds a copy of is answered from it at once when there is no link, and after three seconds when Dot is
  slow to answer, Dot's own answer replacing it when it comes. A chat drawn from a copy that was at work when it was
  kept, and that missed 500 events or more of its run, reads the newest 400 (`GET /api/runs/{id}/events?tail=400`,
  header `X-Dot-Events-Tail`, item 1370; a daemon without it is ignored and the stream replays what was missed), says
  *Some steps are not shown*, and its stream goes on after the last event it read. Before Dot has answered the page once,
  a phone's reads, and the proof Dot gives before the first of them, are tried once and give up after the same 10 seconds,
  so that a link that carries nothing as Dot opens ends in the screen of a Dot out of reach, which tries again by itself,
  instead of waiting for the browser's own timeout (a list the phone holds a copy of is drawn from it after three seconds,
  as above).
- **A stream that is never silent without being noticed (item 1522).** The page reads its streams with `fetch` and a
  stream reader, not with `EventSource`, which cannot see the comment lines that are Dot's `: open` and its `: keepalive`
  every 15 seconds, and so could tell a quiet stream from a dead socket by nothing. A small parser (`js/sseframes.js`)
  reads them: chunks cut anywhere, `\n`, `\r\n` and `\r` line ends, comments, `data` over several lines, ids, a frame cut by
  a drop (it is no event) and a frame whose data is not JSON (told of and skipped). A connection that has answered
  nothing in 8 seconds, and a stream that has said nothing, a keepalive included, for 35 seconds (it was 45), are dropped
  and made again; a drop is not shown as a failure, the note and the pill come after their usual quiet time. The stream
  goes on after the last event read, in the address (`after`) and in the standard header `Last-Event-ID`, so that no
  history is read again; it is made again at once when the page comes back into view and when the phone is back on the
  network, and otherwise after 0.5, 1, 2, 4, 8 and then every 15 seconds. A chat's stored steps, read once when it
  opens, keep the 45 seconds they had.
- **What is done with no link is kept and sent once (item 1523).** A message, an answer to an approval or a question, a
  Stop and a change of a chat's queue (a message edited, taken out, moved, the queue resumed) made while the phone has no
  link, or Dot cannot be reached, go into the outbox, in IndexedDB (the store `outbox` of `dot-cache`), with their key and
  their place in the order, before anything is asked of the network; they survive the page being killed, and the cache
  being dropped with a key that is forgotten does not take them. A message shows under the chat as *Waiting to send*
  with **Retry now** and **Edit** (Edit takes it back into the composer), once it is written, so that the row is never
  shown before its entry is safe and the box that made it is cleared in the same turn: an Edit pressed on the row cannot
  be answered by a box that is cleared after it; an answer, a Stop and a change of the queue are a line that says they
  wait. They are sent when the phone is online and the page in view (`online`, the page coming
  back, the stream coming back, and a wait that grows from 0.5 to 15 seconds while Dot cannot be reached), one chat's
  things in the order they were made, the one that waits holding the ones behind it; these writes give up after 30
  seconds, and any other write (a voice, a file, a side answer) takes as long as it takes.
  A message goes with the key Dot starts a message once by (`POST /api/threads/{id}/queue`, `POST /api/runs/{id}/steer`
  and `POST /api/runs`, item 189: the daemon keeps a key for a day, answers a repeat with what the first made, and refuses
  a second send with 409 while the first is under way, which is waited out), so an answer that was lost after Dot took the
  message, a page killed while it sent and a link that came back twice send it once; the daemon is not changed. A failure
  never waits unseen (item 2108): 507 (the Mac's disk below the floor Dot keeps free) and 413 make the message *Not sent*
  with Dot's words at once, another 5xx, 408 or 429 does after three tries, and no answer while the browser is online after
  five; each with **Send again**. A message
  that waited more than a day is *Not sent*: Dot has forgotten its key, so it is the owner's to **Send again** (under a
  new key), **Edit** or **Discard**; a message Dot refuses stays with Dot's words and does not hold the next (a 409 on a
  message is waited out only when it says that the message is being sent already, the first sending still under way,
  `server/sending.py`; any other, a run that has ended or a chat with a run at work, is Dot's refusal). An answer to a
  question that had expired when it arrived says so (*That question had expired when your answer reached Dot, so it was
  not used.*), and so does one answered already, on the Mac, on another screen or by its own first send whose reply was
  lost; a Stop or a queue change that finds nothing to do is done, and an answer, a Stop or a change that Dot refuses is
  told and let go, since no row holds it. An answer made with no link is kept under the chat it was made in (its thread,
  not its run), so that it goes in order with what else was done there. A new chat started with no link is not kept (a chat that does not exist has nowhere to be shown): it says it
  could not reach Dot and the words stay in the box.
- **The connection line (item 1524).** A lasting daemon outage shows *Mac asleep or unreachable since HH:MM*,
  using the last successful contact in the browser's time zone. Before the first contact the line has no time.
  It floats under the bar without moving the conversation. A phone without a network link shows *Offline* with
  the number of waiting messages or the age of the saved chats. A refused key shows **Pair again** beside its
  message on the sign-in screen.

Dot keeping a link to the phone from the Mac is another thing: see [Dot and your iPhone](phone-control.md).

## Attachments on Dot Next and the web

In a new or existing Dot Next chat, tap **+** to open the photo library for photos and videos, take a photo or record a
video with Camera, or choose a document with Files. The phone re-encodes video for a target size, not a preset
(item 1933): H.264 at 1.8 Mbps with 80 kbps AAC sound, its longest side at most 1280 pixels, at most 30 frames a
second, so a minute is about 14 MB and a quarter of an hour fits the limit. It shows the video's thumbnail, duration and
upload size. A video or a sound goes to the daemon as the raw body of `PUT /api/attachments/stream` with the phone's
key, read from a file as it is sent and written to the Mac's disk as it arrives, up to 200 MiB; a photo or a document
goes as base64 in JSON (`POST /api/attachments`), up to 20 MiB. Only a video over 200 MiB (about 15 minutes) gets
**Trim video** on its chip, to choose a shorter part. Files show their name, type and size. Up to 10 attachments go
with a message.

In the composer a photo or a video stands as a tile: the picture (a video's first frame), its length at the foot, a play
glyph over a video and a × at the corner; while a video is re-encoded its tile is already there with a ring that fills
(item 1992). In the chat the owner's message shows what it carried above its words: a photo as its picture, a video as a
tile with its length that plays full screen on a tap, a sound or any other file as a chip with its name and size. The
files come from the run's `attachments` event (the first message) and the `steer` event (a message sent into a run),
and a video is played from `GET /api/attachments/{id}/media`, which serves it in ranges so that it starts at once and
can be moved through. The chat of a run older than the newest the phone holds shows no tiles until it is opened. The
web page shows the same tiles in its box and over a sent message ([Runs](runs.md#tools)). The model button in the
composer wears the provider's mark; a model of OpenCode or OpenCode Go always wears OpenCode's mark, and a DeepSeek,
Kimi, GLM, Qwen or MiniMax model that OpenRouter or Ollama hosts wears a neutral symbol instead of the gateway's.

After Send, the message's photos and videos stand in its bubble at once, from the phone's own previews, each with a quiet
ring of its share sent while it uploads (item 2109); under the bubble *Pending* and **Cancel upload** (no line of its own
says "uploading"), and the message goes the moment its last file is on the Mac. The web does the same for a message that
starts the chat's next run: Send no longer waits for its files, they leave the box for the bubble, and the message goes when
they are there; **Cancel upload** beside *Pending* stops it and puts the words and the files back in the box, as a file
that failed does, its chip saying why. A message the Mac
refuses or does not answer is never left *Pending* (item 2108): 507 (the Mac's disk is below the floor Dot keeps free,
`[store] min_free_gb`) and 413 make it *Not sent* at once, with the reason and **Try again**; another 5xx, 408 or 429 after
three tries, no answer while the link is up after five. If the link drops, the outbox resumes when it returns.
The outbox keeps a video as a file of its own beside its record, so a message waiting for the link does not hold it in memory. After cancellation, tap **Try again** to retry the message; a transfer that was cut leaves no part of the file on the Mac. On the Mac, choose **+ › Add files** in the web composer
or drop the video onto it. Dot keeps uploaded videos in the run's workspace, where `watch_video` can open them.

## DotNext push and Live Activities

DotNext registers APNs and Live Activity tokens using its paired key and the existing phone routes. Its lock-screen
card shows running tasks, each task's live line and its elapsed time. Tapping it opens the task's chat. The daemon
updates the card and ends it when the last run ends. A long task on the Mac can start a card by push, with the silent
announcement Apple requires for remote starts.

DotNext shows task alerts for a question or approval, a stored successful or failed end, and an end the goal check
found blocked. The app opens the chat so the owner can read an ask before answering. The phone's language selects the
English or Turkish task notice. The web uses Settings › General's language for the same task notices. The alert
contains fixed copy and the chat's route. Task content stays in the chat. A stopped task stays quiet.

The web and older app still carry routine warnings and ends, campaign ends, drafts, the morning brief and watcher
notices. DotNext's notification switches cover questions and approvals and the three task outcomes above. The other
notices stay on their existing surfaces, including the web and the channels that already deliver them.

The daemon's `[apns].topic` selects one application. It defaults to `dev.dotagent.phone.next` for DotNext
(item 2307). To keep using the older app, set `topic = "dev.dotagent.phone"` under `[apns]` in the Mac's
`config.toml`. Restart the daemon after changing the topic, then open the selected app to register its tokens again.
A phone already paired with the Mac keeps its pairing. The apps can install side by side. Remove unused phone
registrations in Settings › Phone when switching topics.

On a paired iPhone, DotNext asks iOS for notification permission and registers with APNs when it comes to the
foreground. Allow notifications in iOS Settings › Notifications › Dot Next. DotNext's own Settings › Notifications
controls which task alerts the Mac sends to this phone. A task that ends waiting on you or blocked uses
**Dot needs you**, and a regular success or failure uses **Done, failed or blocked**. The Mac keeps task end alerts
quiet while DotNext reports it is in the foreground. An alert naming the current chat's latest run shows only its
badge while that chat is open. A bot profile's Notifications switch controls counts on the phone's home.

If the daemon logs `400 DeviceTokenNotForTopic`, check that `[apns].topic` matches the selected app's bundle ID.
APNs refused the push for that topic, so Dot drops the rejected token. Open the paired app after correcting the
topic so it can register again.

DotNext signs for team `79DZ4AA4DW` and embeds `dev.dotagent.phone.next.liveactivity`. If signing reports that the
profile lacks `aps-environment`, enable **Push Notifications** on App ID `dev.dotagent.phone.next` in Apple Developer
› Certificates, Identifiers & Profiles and refresh or regenerate the app's provisioning profile. Automatic signing
also needs an App ID and profile for the widget extension. A topic-restricted APNs key must allow
`dev.dotagent.phone.next`. The build's `APS_ENVIRONMENT` must match its signing profile. Use `development`
for a development profile (including a cable install built in Release) and `production` for a distribution profile.

## The iPhone app's calls

What the native iPhone app asks of the daemon, as a contract the app can be written to (`ios/`). Every path is under
`/api` of the tailnet address the app was given (`https://<mac>.<tailnet>.ts.net`); bodies and answers are JSON.

**Auth.** `Authorization: Bearer phone.<id>.<secret>`: the phone's own key, from pairing with the code of Settings › Phone
(`POST /api/phone/pair`). A call that belongs to one phone (its lease, its switches, its tokens) answers **403** to the
Mac's own token, which belongs to none; `GET /api/needs-you`, `GET /api/away` and `GET` and `POST /api/away/read` are
read with either. With no valid token every call is a **401** (`a valid bearer token is required`), also with the key of a
phone that was removed. A request from another origin is a 403 and one to a host that is not Dot's a 421, before that.

**Errors.** Every error is `{"message": "...", "context": {...}}`. A body with a key that is not named, a value of another
shape or a query that is not valid is a **422** whose `context.errors` names each field (`type`, `loc`, `msg`; never the
value refused), and nothing was changed. A phone removed while its call was on its way is a **404** (`that phone is not
paired`) and nothing is kept for it.

**The calls at a glance** (the sections below have the bodies, the replies and what each changes):

| Call | Auth | Item | Answer |
| ---- | ---- | ---- | ------ |
| `POST /api/phone/activity` | the phone's key | 1420 | 200, the lease |
| `GET /api/phone/push-settings` | the phone's key | 1421 | 200, the three switches |
| `PUT /api/phone/push-settings` | the phone's key | 1421 | 200, the switches kept |
| `GET /api/needs-you` | any token | 1422, 1423 | 200, `{count, items}` |
| `POST /api/phone/live-start-token` | the phone's key | 1425 | 204 |
| `DELETE /api/phone/live-start-token` | the phone's key | 1425 | 204 |
| `GET /api/away?since=<seconds>` | any token | 1424 | 200, what Dot did on its own |
| `GET /api/away/read` | any token | 1356 | 200, `{read_at}` |
| `POST /api/away/read` | any token | 1356 | 200, `{read_at}` |
| `GET /api/drafts?limit=` | any token | 1825 | 200, the drafts that wait for you, newest first |
| `GET /api/threads/view?limit=` | any token | 1686 | 200, the chats with their revisions |
| `GET /api/threads/stream` | any token | 1686 | the list's event stream |
| `GET /api/threads/{id}/view?tail=&before=` | any token | 1686 | 200, the chat at its revision |
| `GET /api/threads/{id}/stream?cursors=` | any token | 1686 | the chat's event stream |
| `GET /api/screen/live?quality=hd\|light` | any token | 1264, 1837 | the Mac's screen, H.264 frames |
| `GET /api/runs/{id}/screencast` | any token | 1838 | the run's browser tab, JPEG frames |
| `POST /api/runs/{id}/takeover/screen` | any token | 470, 1840 | 202, the run held for this screen |
| `POST /api/runs/{id}/input` | any token | 470, 1840 | 200, what the page took |
| `POST /api/runs/{id}/handback` | any token | 1840 | 202, the run goes on |
| `GET /api/threads/search?q=&limit=` | any token | 1882 | 200, finds in what the chats say |
| `GET /api/threads/search/files?q=&limit=` | any token | 2032 | 200, the files of the chats, by their names |
| `POST /api/phone/metrics` | the phone's key | 1926 | 204, the phone's performance record kept |
| `GET /api/phone/metrics` | the phone's key | 1926 | 200, its summary of the last seven days |

What changed in calls and replies that were there before: **every alert push carries `aps.badge`**, how many things
wait on you (item 1422; [below](#what-the-daemon-pushes-to-the-app)); `GET /api/away` lists more runs and says each run's
`source` (item 1424); and removing a phone (`DELETE /api/phone/phones/{id}`, the Mac's token alone) also drops its lease,
its switches and its push-to-start token. The registrations the app made before are as they were: `POST
/api/phone/apns` (`{"device_token", "start_token", "environment"}`: the device token in lowercase hex; `start_token`,
a key that must be there, `null` (a token in it is kept and never read: the token that starts a Live Activity goes by
`POST /api/phone/live-start-token`); and `"sandbox"` or `"production"`), `POST /api/phone/apns/activity` (`{"run_id":
"fleet", "token"}`) and `DELETE /api/phone/apns/activity` (with `?token=` to forget one activity's token), each 204.

### POST /api/phone/activity

The app says it is in the foreground, which chat it shows, or that it left (item 1420). The daemon keeps a *lease* for
the phone in memory: while it holds, the alerts of a run's end are not sent to the phone as APNs alerts (a good agent
app's phone keeps its ordinary alerts quiet in the foreground the same way); the app says it again every 25 seconds, and a lease it does not
renew (the phone lost its network, iOS suspended the app) ends by itself, which is the safe side: the alerts go.

Body:

```json
{"state": "foreground", "chat": "thr_mf3k2x1a_9c04d1", "ttl_s": 45}
```

- `state`: `foreground` or `background`. `background` ends the lease at once.
- `chat` (optional): the thread id on screen, 1 to 64 characters; `null` or left out when the app shows no chat (the
  list, Settings). The daemon only records it with the lease and says it back: while the lease holds the end of a run is
  not sent to the phone for this chat or for another, so it changes nothing yet; the app sends it so that a rule for the
  chat on screen can come without a new contract.
- `ttl_s` (optional): how many seconds the lease holds, more than 0; 45 when left out, and values over 90 are taken as 90.

Reply, 200:

```json
{"state": "foreground", "chat": "thr_mf3k2x1a_9c04d1", "ttl_s": 45.0, "expires_at": 1764000045.0}
```

`ttl_s` is the time as the daemon took it (capped), `expires_at` is when it ends, in seconds since the epoch. After
`background` the reply is `{"state": "background", "chat": null, "ttl_s": 0.0, "expires_at": null}`.

While a lease holds, the older app shows successful, failed and blocked task ends and the ends of scheduled runs
and campaigns in the app. The daemon keeps those alerts quiet for every chat. Everything else is sent whatever the lease says: an approval, a question (also one a run left), a secret and a
hand-off, a draft written for you, what Dot tells you on its own and its own warnings (a schedule that did not run or was
switched off, learning that stopped, a restart). The Live Activity is not touched by the lease, nor are the other phones,
nor the web push of a browser. A phone that is removed loses its lease.

The iPhone app makes the lease (item 1440): it says `foreground` as its scene becomes active and again every 25 seconds while
the scene stays so, `foreground` with the new `chat` (the thread id) at once when the chat on its screen changes (`null`
on the list and in Settings), and `background` at once when the scene goes inactive (a system sheet, the app switcher) or
to the background, once. A report is one try with an 8-second wait and does not wait for a link, and one is on its way at
a time with only the newest behind it, so a poor link never piles requests up and `background` is never overtaken by an
older `foreground`. A report that does not get through is only logged, never shown: the lease ends by itself within 45
seconds, which is the safe side (the alerts go). An app that is not paired says nothing.

The same moment decides what the app draws (item 1446): while the app is active and shows a chat, an alert about that chat,
the run its `route` names being one of that chat's runs or its helpers', is handed to iOS with no banner and no sound and
is not added to the list of alerts (`willPresent` answers none); an alert about another chat is a banner with its sound
and its place in the list as before, an alert that names no run (a campaign, a schedule, Dot's own message) is drawn too,
and so is every alert while the app is inactive (a system sheet, the app switcher) or shows the list or Settings. What the
daemon holds back (the `done` kind's three events) and what the app does not draw (an alert about the chat in front of
the owner) are one quiet.

Errors: 403 for the Mac's token; 422 for a `state` that is neither `foreground` nor `background`, a `chat` that is empty
or over 64 characters, a `ttl_s` that is not a number above 0, or any other key (the lease is as it was); 404 for a phone
removed while the call was on its way.

### GET /api/phone/push-settings and PUT /api/phone/push-settings

Which of the three kinds of push the phone is told (item 1421). The switches are kept for the phone whose key asks
(a phone has its own; a removed phone loses them) and the daemon reads them for every alert it sends to that phone's
app through APNs; the Live Activity is not a kind of push and goes as before. A phone that never set them is told all
three.

- `needs_you`: something waits for your answer: an approval, a question (also one a run left), a secret, a hand-off,
  the end of a run that is blocked or waits on you; and Dot's own failures that you are to look at (a schedule that did not run or was switched off, learning that
  stopped, a restart after an unexpected stop), so that switching the ends of tasks off does not silence them.
- `ready`: something is ready for you to look over: a draft written for you to send, and what Dot tells you on its own
  (the morning brief, what a watcher found).
- `done`: a run's successful or failed end that does not wait on you, or the notice of a schedule's run or a campaign.
  A schedule's level of notices decides, as before, whether its run's end is told; this switch decides whether the
  phone hears what was told.

`GET` answers 200 with the switches as they stand:

```json
{"needs_you": true, "ready": true, "done": true}
```

`PUT` takes all three switches together (a missing one, one that is not `true` or `false`, or any other key is a 422)
and answers 200 with what it kept:

```json
{"needs_you": true, "ready": false, "done": false}
```

Errors: 403 for the Mac's token; 422 for a `PUT` that is not the three booleans (the switches are as they were); 404 for a
phone removed while its `PUT` was on its way. Web push to a browser has its own switch (Settings › General ›
Notifications) and is not changed by these.

The iPhone app has these switches in Settings, under **Notifications** (item 1441), each with one line of what it means
("Needs you": Dot waits on your answer, or something it does on its own needs a look; "Ready": a draft is ready to send, or
Dot has news for you; "Done": a task, a schedule or a campaign has finished, or failed). It reads them with a `GET` when
Settings opens and again when the phone's link comes back, and writes all three with a `PUT` when one is flipped: the
switch moves at once, a second flip while a write is on its way waits and goes after it with the latest of all three, and
a write the daemon does not keep (a refusal, or no answer) puts the switches back to what the daemon held and says so in a
plain line. With no answer to the read the phone shows the switches as it last knew them (kept in `awareness.json` of the
cache folder), dimmed, and they do not move: a switch that cannot be kept is no switch.

### POST /api/phone/metrics and GET /api/phone/metrics

The phone's own performance record (item 1926), which Dot Next shows in Settings › System › Maintenance under **This
phone's performance**. The app sends what iOS's MetricKit measured of it (about once a day: CPU and GPU time, the time on
screen and in the background, hang time, the median launch, the memory's peak, disk writes, cellular and Wi-Fi data, the
scroll hitches; and with a diagnostics delivery the count of its crash, hang, CPU and disk-write reports, never their
contents) and its own counters of each time it was open (the seconds, the bytes it read from and sent to the Mac, its
requests, the streams it opened and those that broke, how often it redrew a chat). Only numbers come: no chat's words,
no path, no stack. The reports wait on the phone and go when the app is open; nothing is sent from the background, and
nothing goes anywhere but the paired Mac.

`POST` takes `{"reports": [...]}`, 1 to 50 reports, each with `source` (`metrickit` or `app`), `begins_at` and `ends_at`
(Unix seconds), `app_version` and `os_version` (at most 40 characters each) and the measures it has, each optional and
not below zero: `foreground_s`, `background_s`, `cpu_s`, `gpu_s`, `hang_s`, `launch_ms`, `peak_memory_mb`,
`disk_writes_mb`, `cellular_mb`, `wifi_mb`, `scroll_hitch_ms_per_s`, `crashes`, `hang_reports`, `cpu_exceptions`,
`disk_write_exceptions`, `open_s`, `bytes_in`, `bytes_out`, `requests`, `stream_opens`, `stream_breaks`, `redraws`. The
daemon keeps the newest 300 reports of the last 30 days for the phone whose key sent them and answers 204. Any other key,
a value of another type or a report too many is a 422 and nothing of the request is kept.

`GET` answers the last seven days summed: `days`, `reports`, `last_at`, `app_version` (the newest report's), from
MetricKit's `foreground_min`, `cpu_s`, `hang_s`, `launch_ms` (the newest), `peak_memory_mb` (the highest),
`disk_writes_mb`, `cellular_mb`, `wifi_mb`, `crashes`, `hang_reports`, `cpu_exceptions`, `disk_write_exceptions`, and from
the app's own `open_min`, `dot_in_mb`, `dot_out_mb`, `requests`, `reconnects` (the streams that broke) and
`redraws_per_min`. Before the first report `reports` is 0.

Errors: 403 for the Mac's token (a record is a phone's own; one phone never reads another's); 404 for a phone removed
while its `POST` was on its way. Removing a phone drops its record.

### Dot's asks to the phone (item 2051)

A run reads the calendars of the owner's iPhone, adds an event or a reminder there, and asks where the phone is, with
four tools in the group `phone_app`: `phone_calendar_events`, `phone_calendar_add`, `phone_reminder_add` and
`phone_location`. Dot Next does them on the phone, through EventKit and Core Location (when in use). A run has these tools
only when Dot Next is open on a paired phone as it starts, its request waiting on the link below (item 2127): a run
started while the phone is away is not offered tools that could only say it cannot be reached. The group is off at a
run's first step, as every group but core, and is turned on with `use_tools`.

For the owner's events a run reads one source, the first it has (item 2127, the run's instructions under Calendars):
`phone_calendar_events`, which holds every calendar the iPhone syncs (iCloud, Google, Exchange and the rest), then
`calendar_events` for the accounts signed in to Dot, then the Mac's Calendar through `apple_script`; a calendar's
website in the browser comes last.

The daemon cannot open a connection to the phone, so the phone holds one open to the daemon: while Dot Next is on the
screen it calls `GET /api/phone/asks/next`, which answers the next ask meant for that phone (200) or nothing after 20
seconds (204), and calls again at once. The answer of an ask goes to `POST /api/phone/asks/{id}` as `{"answer": ...}`
(204). Only a paired phone's own key reaches either (403 for the Mac's token); an ask is the phone's that took it (404
for another phone's, or one whose run stopped waiting), and an answer that cannot be read is a 422 (below). iOS lets the
app's requests go only while it is in front: when it goes to the background the request ends, and a run that asks then
is told at once that the iPhone cannot be reached and why (Dot Next answers only while it is open). An ask the phone
does not take within 6 seconds, or does not answer within 75 (the first time, the owner answers iOS's permission
question first), fails with words that say so; for an add, that whether it was done is not known. The asks live in the
daemon's memory (`dotagent.phone.asks.PhoneLink`): a restart drops them, and the runs that waited are told.

The asks, each with an `id` and a `kind`; a moment is ISO 8601 with its offset (the Mac's time zone, as a run gives it),
a day is `yyyy-MM-dd`:

- `calendar_events`: `start`, `end` (moments), `query` (words of the title, place or notes; empty for every event),
  `limit` (1 to 100).
- `calendar_add`: `title`, `start`, `end`, `all_day` (with days, `end` the day after the last), `location`, `notes`,
  `calendar` (a calendar's name; empty for the phone's default for new events).
- `reminder_add`: `title`, `due` (a moment, a day or `null`), `notes`, `list` (empty for the default list). A due moment
  also sets an alert at it.
- `location`: nothing more.

The answers, by `kind`:

- `events`: `events`, each with `id`, `title`, `start`, `end`, `all_day`, `location`, `notes`, `calendar`,
  `organizer`, and `more` (the time holds more than were listed). The run reads them fenced as content others wrote, as
  the calendars of the signed-in accounts, so it is tainted by them.
- `created`: `id` (the event's or the reminder's on the phone) and `calendar` (the calendar or list it went to). The run
  reads the name fenced, and is tainted by it: a shared or subscribed calendar is named by someone else.
- `location`: `latitude`, `longitude`, `accuracy_m`, `at` (a moment).
- `refused`: `reason` (`denied`: the owner said no, or took it back in iOS Settings › Apps › Dot Next; `restricted`:
  the phone's restrictions forbid it; `failed`: it tried and could not, such as no calendar of that name) and
  `message`. A permission refused or restricted is said to the run in Dot's own words, with where the owner gives it
  back; a failure's `message` reaches it fenced, and taints it, since it may list calendars' names.

A time the run could not read (an all-day event whose `start` or `end` is not a day, a moment with no offset, an event
that ends before it starts, a location's `at` that is not a moment), or an answer of another kind than the ask, makes
the answer a 422 and ends the run's wait at once: it reads, in Dot's own words, that the answer could not be read and
that Dot Next and Dot may be of different versions.

Each permission is asked by iOS the first time an ask needs it, never when the app starts: full access to the calendars
(reading needs it, so an add asks for it too), full access to Reminders, and the location while the app is in use. The
words iOS shows are in Info.plist in English and in `tr.lproj/InfoPlist.strings` in Turkish.

To the policy a read (`phone_calendar_events`, `phone_location`) is a `read` and an add (`phone_calendar_add`,
`phone_reminder_add`) is an `app_control` of medium risk, with no flag: it goes through the run's approval mode as any
other change in one of the owner's apps (cautious and Supervised ask, balanced and aggressive do it, yolo and free mode
ask nothing), and a research run is offered no add. The web and the phone name each call in the same words in a chat's
work log (*iPhone calendar*, *Add to iPhone calendar*, *Add iPhone reminder*, *iPhone location*).

### GET /api/needs-you

Everything that waits on you, in one list, for the app's list and badge (item 1422): the approvals a run waits for, its
questions (`ask_user`), its requests for a secret (`ask_secret`) and its hand-offs, newest first, and what a run left for
you to answer later (a question it went on without, a step it kept for you). Any token reads it, a phone's key too. It
reads what the web UI's Activity lists as "waiting" and answers with it in the app's own shape; **the decision routes
are the same as before** (`POST /api/approvals/{id}/decision`, `POST /api/approvals/{id}/secret`).

Reply, 200:

```json
{
  "count": 4,
  "items": [
    {"id": "apr_mf3k2x1a_1c04d1", "kind": "secret", "run_id": "run_mf3k2w9z_a1b2c3", "thread_id": "thr_mf3k2w00_9d8e7f",
     "agent": "Dot", "title": "Dot asks for a secret", "since": 1764000400.0,
     "route": "dotagent://run/run_mf3k2w9z_a1b2c3"},
    {"id": "apr_mf3k2x11_7e8f9a", "kind": "handoff", "run_id": "run_mf3k2w9z_a1b2c3", "thread_id": "thr_mf3k2w00_9d8e7f",
     "agent": "Dot", "title": "Dot needs you on bank.example", "since": 1764000300.0,
     "route": "dotagent://run/run_mf3k2w9z_a1b2c3"},
    {"id": "apr_mf3k2x00_4e5f6a", "kind": "question", "run_id": "run_mf3k2w9z_a1b2c3", "thread_id": "thr_mf3k2w00_9d8e7f",
     "agent": "Scout", "title": "Which day should it ship?", "since": 1764000200.0,
     "route": "dotagent://run/run_mf3k2w9z_a1b2c3", "choices": ["Friday", "Monday"], "recommended": "Friday"},
    {"id": "apr_mf3k2wzz_7b8c9d", "kind": "approval", "run_id": "run_mf3k2w9z_a1b2c3", "thread_id": "thr_mf3k2w00_9d8e7f",
     "agent": "Dot", "title": "Run a command: make deploy", "since": 1764000100.0,
     "route": "dotagent://run/run_mf3k2w9z_a1b2c3"}
  ]
}
```

- `count`: how many things wait (the length of `items`): the number the app puts on its badge. Every alert the daemon
  sends sets the badge to it (`aps.badge`, a number); the app sets it again from `count` whenever it reads the list,
  since an answer given on the Mac sends no alert that would lower it.
- `id`: the approval's id, which the decision routes take. `run_id`: the run that asks, and `thread_id`: the chat to open
  (for a helper's run the chat of the run at the top). `agent`: who asks, the owner's agent that works on the run or
  `Dot`. `since`: when it was asked, in seconds since the epoch. `route`: the link that opens the run in the app
  (`dotagent://run/<run id>`; an alert's own route is `#/runs/<run id>`, as before).
- `kind`: `approval` (a step a run asks leave for), `question` (`ask_user`), `secret` (`ask_secret`) or `handoff` (a
  step only you can do, which the run waits for or kept for you: see Hand-offs below).
- `title`: what is asked, on one line of at most 120 characters (code points: the cut is made on those, with no mark that it was
  made), with secrets masked; for a `secret` a fixed line, never
  the card's words, and the list carries **no secret's value** (a request for one has none: it is told by its id and who
  asks); for a `handoff` a fixed line with the host of the page alone (below).
- `choices` (a `question` that offers options only): the options' labels, in the order the run gave them. `recommended`:
  the label of the option the run marked as its recommendation; both keys are left out when there is none. A question
  that takes several options (`multiple`) and the options' descriptions are on its card in the run's page.

A card of a run that no longer works here is not listed (the leftover of a daemon that stopped), one whose run is gone is
skipped, and a step kept for you whose time is over has lapsed and is no longer listed.

**Answering what the list holds** (the decision routes, which this item did not change; `id` is the item's `id`):

| `kind` | Answer |
| ------ | ------ |
| `approval` | `POST /api/approvals/{id}/decision` with `{"approve": true}` or `{"approve": false}`; `"note"` (text, optional), `"remember": true` (with a yes: do not ask again in this chat), `"by": "ui"` or `"cli"` are the other keys. 200, the approval as it is stored; 409 when it was answered already. |
| `question` | The same route; `"note"` carries the answer: the label of the option chosen (several joined with `"; "` when the question takes several), then what was written on a line of its own. `{"approve": false}` skips it. |
| `secret` | `POST /api/approvals/{id}/secret` with `{"value": "<the secret>"}` (1 to 8192 characters) for a card of one field, or `{"answers": [{"name": "<NAME>", "value": "…"}]}` with every field of a card of several (item 2040; a file's field takes a key in PEM, up to 16384 characters; `{"value"}` on such a card is a 422 that says to update the app), which the daemon holds for the chat's commands for 24 hours and writes nowhere else; `{"approve": false}` on the decision route skips it (a yes there is a 422). |
| `handoff` | The decision route: `{"approve": true}` says you did it and the run goes on, `{"approve": false}` skips it. |

**Hand-offs** (item 1423). A step only you can do is a hand-off: the policy hands a credential (a password or a code the
run was not given, a login) and a payment to you in every mode that asks, and the run parks at it: it waits for your
answer and, unanswered in time, the step is refused or, with `[policy] unanswered = "park"`, kept for you while the run
goes on without it (`GET /api/needs-you` lists it either way). It is one of the
cards above, so it is **told as `needs_you` and pushed as such** ("Dot needs your help", the run's route and the fixed
line, nothing more), and it closes with the card: when you say you did it or skip it, when the run's wait ends, when the
step's time kept for you is over, or when the run ends. What the list says of it is the host of the page the step is on
and a fixed line, `Dot needs you on <host>` (`Dot needs your help` when the step names no web page), never the step's
own words, the address's user, path, query or fragment, what was typed, or anything the page showed; and **one hand-off
for a chat**: the newest (the ones kept before it wait behind it, and show once it is answered), counted once in `count`.
Answer it as before with `POST /api/approvals/{id}/decision`. What is **not** a hand-off here: a human check (a CAPTCHA,
"Press & Hold", Turnstile), which Dot passes itself as a standing instruction ([Captcha](captcha.md)), and a login page
that Dot meets without a step the policy hands over (it asks you with `ask_user`, a `question`, or with `ask_secret`, a
`secret`): the browser tools give the daemon no sure sign that a page is one only you can pass, so none is recorded.

**The iPhone app's inbox** (item 1442). The app reads this list when it starts, when it comes to the front or the link is
back, when the chat list is pulled down, when an alert arrives or a push wakes it, and when a notice of its stream says a
card was asked or answered, a question was left or a run ended; it draws the list from the last read at once (`awareness.json`
in the cache folder) and puts `count` on the app's icon after every read (`UNUserNotificationCenter.setBadgeCount`). While
anything waits, the chat list has one card at its top (the count on a badge, and what the newest asks) that opens the
inbox, newest first. Each row says who asks and in which chat, and what: an approval says what Dot wants to do (the line
taken apart as the chat's card takes it) with **Allow once** and **Deny**; a question shows its options as buttons, the
recommended one marked, or a field for words when it offers none; both answer through the outbox and the decision route
above, as the chat's card does. **Allow once is not offered for an approval whose line is 120 code points long**: the
daemon cuts a title there (it counts code points, so a line of combining marks or an emoji sequence is cut at 120 of them
and reads as fewer characters) and says nothing of it, so that line may be the start of a longer one, and the row says to
read all of it in the chat (Deny stays). **A secret is never answered on the phone**: its row says "Dot needs a secret: enter it
on your Mac" and has no field or button that takes a value. A hand-off and a kind the app does not know are answered in
the chat, which each row opens (`dotagent://run/<run id>`).

**The hand-off card** (item 1444). A chat whose run waits for a step only the owner can do in the browser (a `handoff` row of
this list) shows one calm card in its transcript: "Dot is waiting for you in the browser on `<host>`", a line that Dot
cannot go on until the step is done, and a button, **Open in Safari**, that opens the run's page of the web UI on the
address the app already holds (`https://<mac>/#/runs/<run id>`) in the system's browser, where **Take over** lets the
owner do the step from the phone ([Daemon](daemon.md)); the chat stays one tap away by the deep link
(`dotagent://run/<run id>`), and the inbox's row says the same words with the same button. The card says what the daemon's
fixed line says and nothing else: the host is shown only when it is plainly a host (letters, digits, `-`, `.`, `_`, `:`; no
space, path, `@` or query), so no credential, address part, page text or typed word can come to it through the line, and
without a host it says only that Dot is waiting. The step is not answered with a tap on the phone: the run goes on when
the owner hands the browser back or answers in the web UI.

### POST /api/phone/live-start-token and DELETE /api/phone/live-start-token

The token that starts the phone's Live Activity by push (item 1425; `Activity<DotFleetAttributes>.pushToStartTokenUpdates`,
iOS 17.2 and later). The app sends it as iOS gives it, and again whenever it changes, with the phone's own key; it need
not have registered its device (`POST /api/phone/apns`) first, and registering the device never erases it. The Mac's
token is refused (403).

Body of the `POST`, the token in lowercase hex (64 to 512 characters; any other key or shape is a 422):

```json
{"token": "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718"}
```

Reply, 204, with no body. `DELETE` (204, no body) forgets the phone's token: the app says it has none (Live Activities
switched off). A token APNs calls gone, and a removed phone, are forgotten too. Errors: 403 for the Mac's token; 422 for
a token that is not lowercase hex of 64 to 512 characters or a body with another key; 404 for a phone removed while the
call was on its way (nothing is kept).

The iPhone app sends the token (item 1445) as `Activity<DotFleetAttributes>.pushToStartTokenUpdates` gives it, the one it
holds when it starts and each change after, once each (a token the daemon already has is not sent again, and one that is
not 64 to 512 characters of lowercase hex is not sent at all); it needs iOS 18, which is above the 17.2 it asks. The
device's registration still carries `start_token: null`. The app sends the `DELETE` when the phone's key is forgotten
(Settings › Forget this phone's key, or a changed address), with the key it held, and when Live Activities are switched off
for Dot in the iPhone's settings (switched on again, the token goes again); a `DELETE` that does not get through (no link)
leaves the token with the daemon until the phone is removed there, which forgets it too. The activity's own token, which
ActivityKit gives once the activity started, goes as it did (`POST /api/phone/apns/activity`).

What the daemon does with it: when a row of the Live Activity is at work (a command that ended in the background at once,
any other row after 30 seconds of work: a run of the owner's, or the run that goes on in their chat when an agent's order
came back or a run was resumed), the phone has no activity registered (`POST
/api/phone/apns/activity`), its lease (`POST /api/phone/activity`) is not foreground, and no start was sent to it in the
last ten minutes for the runs at work, it posts this to APNs, to the phone's token, with `apns-push-type: liveactivity`,
`apns-topic: <bundle id>.push-type.liveactivity` and `apns-priority: 10`:

```json
{
  "aps": {
    "timestamp": 1764000000,
    "event": "start",
    "content-state": {"active": 1, "rows": [{"runId": "run_mf3k2w9z_a1b2c3", "title": "Deploy the site", "agent": "Dot",
      "status": "working", "kind": "thinking", "line": "Thinking", "startedAt": 1763999970.0}]},
    "attributes-type": "DotFleetAttributes",
    "attributes": {"fleetId": "fleet"},
    "input-push-token": 1,
    "alert": {"title": "Dot is working", "body": "Open Dot to see it."},
    "stale-date": 1764014400
  }
}
```

`content-state` and `attributes` are `DotFleetAttributes.ContentState` and `DotFleetAttributes` of `ios/Shared`, exactly as
the updates of an open activity carry them; the alert is the lock-screen text of the start and is fixed: no run's
title, command, address or answer goes in it (the chat's short title is in the first row, as in every update). The app
that gets it starts the activity, is woken, and sends the activity's own token (`POST /api/phone/apns/activity`), after
which every change goes to that token as before. This follows Apple's "Starting and updating Live Activities with
ActivityKit push notifications": the push-to-start token comes from `pushToStartTokenUpdates` and goes to the server; a
start is `event: start` with `attributes-type`, `attributes`, `content-state`, `timestamp` and an `alert`, which is
required, and, for iOS 18 and later, `input-push-token: 1` "to start a Live Activity and receive a new push token" (the
daemon needs the started activity's own token, which the app sends it; iOS 17.2 does not read the key; not tried on a
phone); the headers are `apns-push-type: liveactivity`, `apns-topic: <bundle id>.push-type.liveactivity` and
`apns-priority` 5 or 10, 10 counting toward the hourly budget, so a start, rare by its rate, goes at 10. A phone whose
token APNs refuses as gone loses the token and not its device; the app gives a new one when iOS changes it.

### GET /api/away, GET /api/away/read and POST /api/away/read

What Dot did on its own while you were away (item 1424), and the moment you last looked, which Dot keeps for every device
(item 1356: the iPhone, the Mac and a browser agree on what is news). Any token reads and moves them, a phone's key too.

`GET /api/away?since=<seconds since the epoch>`. `since` is required and a number of 0 or more (a missing or negative one
is a 422); the daemon takes it within the last seven days and never after now. Reply, 200 (`until` is now):

```json
{
  "since": 1764000000.0, "until": 1764003600.0,
  "done": 3, "failed": 1, "cancelled": 0, "working": 1, "campaign_sessions": 0,
  "runs": [
    {"run_id": "run_mf3k2x1a_1c04d1", "title": "Deploy the site", "source": "background", "campaign": false,
     "agent_id": null, "status": "done", "steps": 4, "created_at": 1764000100.0, "finished_at": 1764000160.0,
     "answer": "The deploy finished."}
  ],
  "decisions": {"reviewer_approved": 0, "reviewer_denied": 0, "yolo_approved": 2, "yolo_denied": 0},
  "decision_runs": [{"run_id": "run_mf3k2x1a_1c04d1", "title": "Deploy the site", "reviewer": 0, "yolo": 2, "denied": 0}],
  "drafts": 1
}
```

- The runs are those of every source Dot starts by itself and nobody watches (a schedule or a campaign, a watcher's run,
  Dot's own initiative, a reply to a mail), an agent's work (`team`: a run sent it, so it has a parent; not one with a run
  of the owner's above it, which they wait for with the work in it) and a command that ended in the background
  (`background`), and what ran in an agent's own chat under a source that is not the owner's (`ui`, `cli`, a review, an
  eval, an agent's welcome and a run resumed after one the owner started are theirs: they wait for them, and are not
  listed). Dot keeps no record of who was looking while a run worked, so a run the owner started and walked away from is
  not listed either; the chat's unread dot says it ended.
- `title` is the name of the campaign or the schedule, else of the chat (for a reply, an agent's work or a command in the
  background), else the first line of the goal; `source` says what started the run; `status` is `done`, `failed`,
  `cancelled`, or a state of a run that works (`queued`, `running`, `blocked`, `ending`); `answer` is the first line of its
  answer with its secrets masked (200 characters at most). The counts are of every such run since the moment, `runs` is
  the newest fifty, and the view carries no summary and no arguments of an approval.
- `decisions` and `decision_runs` count the approvals the review model and `yolo` answered for you in those runs and
  their helpers (the ten runs with the most); `drafts` is how many drafts they wrote that still wait for you.

`GET /api/away/read` answers 200 `{"read_at": 1764003000.0}` (`null` before any device marked it). `POST
/api/away/read` takes `{"until": 1764003600.0}` (the `until` of the card that was shown: a number of 0 or more, no other
key, or a 422) and answers 200 with the same shape, where the mark stands now: it never moves back and never past now. The
first visit from any device marks it and shows nothing, so the card never pours out history.

**The iPhone app's card** (item 1443). The app reads the mark when it starts, comes to the front or the link is back, and
when the chat list is pulled down. No device has set it yet: the app marks the moment (`POST` with the phone's now) and
shows nothing, so the card never pours out history. Otherwise it reads `GET /api/away?since=` against the mark and, when
Dot did anything in that time, shows one flat card at the top of the chat list: how many things Dot did on its own and how
they ended, the three newest (each a row that opens its chat) and how many more there are, and, when it did, how many
approvals Dot answered for you. Putting the card away marks the `until` of the card that was shown (`POST
/api/away/read`), so that the Mac and every phone agree on what is news; the card goes at once, and a mark that does not
get through (no link, no answer) is kept in `awareness.json` and sent first by the next read, so a card put away stays away.
The card is drawn from the last read, kept in the same file, before the network answers.

### The Activity tab of Dot Next (item 1826)

The iPhone app's Activity tab shows what the owner needs away from the Mac to watch, answer or direct Dot's own work;
the setup of it (the brief's time, a watcher's choices, the model that looks for work) stays on the Mac. The tab shows all of Dot's, and so does Dot's profile › Activity. An agent's profile › Activity opens the screen
limited to that agent (`ActivityScreen(agent:)`, item 2022): it then lists that agent's runs and rows alone (by the
row's `actor_id` and the run's `agent_id`), leaves out what belongs to Dot as a whole and Mark as read, never marks the
moment, and counts that agent's runs among the fifty newest the daemon lists, so in a busy week the counts can be lower
than what it did. Each part is
read from its own route, so one that fails leaves the others on screen with one notice over the page; the tab reads
again every 30 seconds while it is on screen and when it is pulled down.

- **While you were away**: the card of `GET /api/away` against the moment of `GET /api/away/read` (the first visit from
  any device marks it and shows nothing), its two newest runs and the two runs with the most decisions until Show more,
  each opening its chat; Mark as read posts the card's `until`.
- **Ready**: the drafts that wait (`GET /api/drafts`, a failed send among them, in red with the application's words). A
  draft opens as its card: to whom, the subject and the words, which may be changed; Send (with Mail or Messages) and
  Discard each ask first (`POST /api/drafts/{id}/send` and `/discard`); one answered on another screen (409) leaves the
  list.
- **Dot's proposals**: the versions of Self-improvement that wait (`GET /api/harness`, state `candidate` or `probed`),
  each with its habits and tips; Use puts one in use (asking first when a line may come from content others can write;
  one the checks refuse offers no Use) and Set aside keeps it for the record (`POST /api/harness/{id}/adopt` and
  `/retire`).
- **Skills and plugins** (item 2062): the merges and rewrites of learned skills that wait (`GET /api/skills/proposals`),
  each with why, the skill it would write (its description, when it fits, its steps) and, for a merge, that Use puts the
  other skills to rest; Use writes it (asking first when a step may come from content others can write; none offered for
  one that cannot be applied now) and Drop drops it (`POST /api/skills/proposals/{id}/accept`, `DELETE
  /api/skills/proposals/{id}`); and the plugins the scout proposes (`GET /api/plugin-scout`), each with what it
  does, why it fits, what it needs, its publisher and its review's risk; Install (asking first when its review rates it
  medium or high risk) and Skip (`POST /api/plugin-scout/{id}/install|skip?kind=`). Settings › Skills and
  Installed plugins (item 2082) list the learned skills with their versions and the installed plugins, and pin, rest, wake,
  share, restore, delete, revert or remove from the phone.
- **Needs you, Working, Later today, Earlier today, Learned today**: the sections of `GET /api/activity`; a row of a run
  opens its chat (a delegated run the chat at the top of its chain), where an ask is answered with its whole card.
- **Dot comes to you**: the morning brief and the evening check-in with their switches (`PUT /api/brief`, `PUT
  /api/checkin` with their time and days as they are), the brief's Write one now (`POST /api/schedules/{id}/run`) and
  the last one's chat; **On its own** (`/api/initiative`: the switch, the list with Remove and Again, a thing added);
  **Watchers** (`GET /api/watchers`, each with how its looks go and its switch, sent whole with `PATCH
  /api/watchers/{id}`).

### A chat kept in sync: views, revisions and streams (item 1686)

Four calls keep a client's picture of the chats the same as the daemon's, after any break, on any link. They are new
beside the old calls, which stay as they were. Their shapes are frozen in
[`docs/schemas/thread-sync.schema.json`](schemas/thread-sync.schema.json) (JSON Schema, made from the daemon's models by
`scripts/thread_sync_schema.py`; a test fails when the two differ, and the app's tests read the same file).

**The revision.** Each chat has a `revision`, an integer that grows whenever something its view shows changes: its name,
pin, seen mark or choices; a run of it or of one of its helpers starts, ends or is rewound; its queue, the queue's hold
or claim; a reaction; a schedule whose runs go on in it; its campaign; a meeting it holds; an ask or a draft of its runs
or their helpers; a helper let go to the background or its report handed; its terminal sessions. A step of a run (its tokens, its events, the words being written) moves
nothing: that comes on the stream. SQLite triggers on those tables move it, in the transaction of the write, whichever
process writes (a `dotx` command too), and the terminal sessions, which live in the daemon, move it with the same
statement. Revisions come from one counter for every chat: a chat's revision only grows, not by one, so a client
compares it for equality, never counts gaps. `tests/unit/test_thread_revision.py` lists every table that names a chat or
a run and fails for one that neither has the triggers nor says why it is not a chat's state.

**`GET /api/threads/{id}/view`** answers the chat's small state (`ThreadView`): `revision` (read first, so a change made
while the rest is read moves the chat past it and is told), `thread`, `summary` (the list's row, `null` for a helper's
chat), `runs` (its newest `tail` runs, 20 by default and 50 at most, oldest first; `older` says more are left, read with
`before=<run id>`), `newest` (the newest run's page, as `GET /api/runs/{id}`, its `account` among it, item 1746: a step moves no revision,
so a view kept by revision holds the account of its last move until the run ends; `null` with no events for a page read
with `before`) and
`newest_events` (the tail of its
events, 200 at most, `newest_events_cut` when older ones were left out), `shown_events` (the page references
and the `cards_shown` events that hold a chart, products or a social post (item 2188), of the returned runs, with their original event ids for placement in
the transcript), `queue` (as `GET /api/threads/{id}/queue`),
`asks` (the approvals and questions waiting, its helpers' among them, and the questions, secrets' cards and kept steps a run left and went on without, item 2223), `helpers` (the runs its runs started in chats of
their own, newest first, the newest 50 at most (`background` is drawn from them), each with `run_id`, `thread_id` (the helper's own chat, which a row opens), `title` (the first
sentence of its goal with no ids in it, 80 characters at most), `status`, `started_at`, `finished_at`, `provider`,
`model`, `effort`, `step` while it works (`tool`, a short `target` from its arguments, the plain `line` such as "Running
a command", and `at`), `blocking` (whether the run that started it still waits for it, false once let go to the
background) and `stop`, the path to `POST` to stop it), `background` (what works for the chat with no run of it waiting:
`kind` `helper` (let go to the background), `command` (a terminal session's background command) or `loop` (its
switched-on loop), with `id`, `title` and `started_at`), `schedules` (as the chat's Automations), `reactions`, `drafts`
(those that wait and those whose send failed, which still take Send or Discard; its helpers' among them) and `terminals`. The stream keeps the helpers live: their events come on it, and
each change of their status moves the chat's revision. 404 for no chat. A cold
open is this one call, made beside the stream's.

**`GET /api/threads/view`** answers the chats as the list shows them (`ThreadsView`): `revision`, the shared counter every
chat's revision is taken from (it moves on a deleted chat too, so it may be above every chat's), and for each chat its `summary`, `revision` and `asks` (how many wait in it, those a run left among them, a helper's counted in its
parent's chat).

**`GET /api/threads/{id}/stream?cursors=<run id>:<event id>,...`** is the chat's event stream. `cursors` names, for
each run the client shows, the newest event id it holds of that run (take it from `newest_events` for the newest run);
a run named that is neither the chat's nor one of its helpers is a 404, a malformed list a 422. The stream sends each
named run's stored events after its cursor, then the events of the chat's runs and helpers at work from their start,
then `synchronized` (`{revision, runs: {run id: newest event id sent}}`), and goes on live: a run that starts later in
the chat (its `run_queued` first) and every helper a followed run starts come on the same stream, which no run's end
closes. Each frame is an event as `/api/runs/{id}/stream` sends it (`id:` for a stored one, `event:` its kind, `data:`
the event); the words being written (`delta`) have id 0 and only add to the step being written, which a client that
connected mid-step shows as being written until the step's stored event comes. The words go out at most about twelve
times a second (item 1926): the tokens a model writes within 80 ms of each other, of the same run, step and kind, come
joined in one `delta`, so a phone wakes for a few tokens at a time, not one; any other event sends the words held first. `thread_changed` (`{thread_id,
revision, deleted}`, id 0) says the chat's revision moved: read the view again. `deleted: true` ends the stream.
Cursors are per run because event ids are one order for all runs but not told in that order: a run of a `dotx` command
reaches the daemon half a second late, and two runs stored at once may be told the other way round. A stream that falls
behind, and a stream opened again from the cursors, read each run a little behind its cursor (64 ids), so an event may
come again: keep one per id. Nothing stored is lost.

**`GET /api/threads/stream`** is the list's: the kinds of `/api/stream` (a run queued, started or ended, an approval
asked or decided, a queue changed...) and `thread_changed` of every chat, a deleted one with `deleted: true`; never a
run's own steps; `resync` when it fell behind (read the list again).

**Freshness.** Both streams write a keepalive (`: keepalive`) every 5 s, so a client may take one silent for 12 s as
broken (the older streams keep 15 s). A client is live once it read the view after its stream opened and the stream said
`synchronized`; any break, a `resync` or a `revision` other than the one it holds means reading the view again. The
daemon tells a moved revision within half a second of the write (it reads the moved revisions every 0.5 s, as it relays
`dotx` runs). A daemon from before these calls answers them 404: the app says to update Dot on the Mac.

### Watching from the phone (items 1837-1840)

Dot Next shows the Mac's screen and a run's browser live, and lets the owner take a run's page over, with the routes the
web uses:

- **Watch the Mac** (Activity, and the Computer row of a bot's profile, which opens a run's live picture with Take over when one of its chats follows one): `GET /api/screen/live?quality=` read as long as the viewer is open, in the format of
  `dotagent/desktop/live.py`, decoded by the phone's own H.264 decoder. `hd` is the page's (1920 pixels on the longest
  side, 60 frames a second, a key frame every 4 s); `light` (item 1837) is a capture of its own at 1280 pixels, 30
  frames a second, a fifth of the bit rate and a key frame every 2 s, for a weak link. The viewer's Automatic quality
  reads `light` on a link iOS calls expensive or constrained (cellular, Low Data Mode) and after twelve frames in a row
  came more than a second behind the Mac in `hd`; HD and Low data are the owner's to choose. Nothing is read while the
  viewer is closed or the app is away; a stream that breaks is read again after 1, 2, 4, then every 8 s; a refusal (no
  Screen Recording on the Mac) is said in the daemon's words with Try again.
- **Following a run** (a chat): while the chat's run uses its browser (`browser_*` tools) or the desktop (`desktop_*`),
  a mini player floats at the top of the chat with the picture (`GET /api/runs/{id}/screencast` for the browser, the
  Mac's screen for the desktop) and what the run does now, read from the run's newest unanswered call with the mark and
  the words of that call's row in the chat's work log (item 1996: a page's call wears the globe and reads "Browsed
  example.com", as in the chat); while the run makes another call (a command, a file), that call's row the same way;
  between calls, Thinking or Writing. A tap opens it full screen (zoom with two fingers or a double tap, landscape), and the header's Watch live does
  too. A helper of the chat that drives its browser or the desktop (a part Dot handed out, a team's bot) is followed the
  same way (item 2288): the chat's own run first, else its newest helper at work, and the full screen's menu switches
  between every run of the chat that can be followed now, the title naming the helper. Only the chat on screen is
  followed: another chat, the app away or the player folded reads nothing. Folded into a Live pill, nothing is read. No click point is drawn: a step names its element by a ref, whose place
  on the picture the phone does not know.
- **Taking over** (full screen, a run's browser): Take over is `POST /takeover/screen` (nothing comes to the front of
  the Mac); the owner's taps click (a second tap within 0.35 s is a double click), a one-finger drag scrolls the page on
  its own scale, a press held drags, two fingers move the picture, and the keyboard button types on the page (Return is
  Enter, ⌫ Backspace), sent as `POST /input` batches as the web's `control.js` does. Hand back is `POST /handback`. A
  409 is said as the daemon means it: `remote_input` off (with where to switch it on), a step still going ("Dot is
  finishing a step; try again in a moment."), or a hold that ended elsewhere (the controls go back to Take over). A
  run held from the Mac or the web shows Hand back on the phone too.

### GET /api/threads/search

The home's search of the iPhone app (item 1882) looks in what the chats say: `q` (1 to 200 characters) and `limit` (1 to
50, 20 when left out). The answer is a list, best first, of `{"thread_id", "seq", "kind", "ref", "snippet", "run_id"}`
(`run_id` the run whose work the message is of, which the web opens the chat on; `null` for a chat with no run, a
find the web leaves out): `kind`
`m` is a message of the chat's history (`ref` the role that said it, `seq` its place), `r` the answer of a run (`ref`
the run's id, `seq` -1); `snippet` holds the words around the match with the matched words in `[...]`, and a secret
Dot holds is masked in it where the snippet holds it whole (a match inside a value, or a snippet cut through one, can
leave a part unmasked, as the chat's own view shows the words unmasked to the same key). Words are folded as the index folds them (case, accents, the Turkish dotted and dotless i);
words that fold to nothing find nothing, and an empty `q` is a 422. A tool's output is not in the index.

### GET /api/threads/search/files

The Files chip of the search on the phone and the web finds the files of the chats by their names: `q` and `limit` as
above. The answer is a list, newest first, of `{"thread_id", "run_id", "kind", "name", "path", "attachment_id", "at"}`,
each file once per chat: `kind` `attachment` is a file the owner attached to a message (`attachment_id` its upload,
`path` its name), `made` one a run wrote or edited with `write_file` or `edit_file` in a call that did its job (`path`
as the call named it, `~/` for the home folder; a path the call gave relative to its folder stays relative). A helper's
file stands under the chat and the run that started its line, the chat the owner sees (`run_id`, the page the web
opens). Every word of `q`, folded, must be in the file's name (an attachment) or its path (a file made). The search
reads the newest 50,000 calls and the newest 5,000 messages of each kind that carry attachments, no further back, so it
answers in about a tenth of a second whatever the store's size (item 2039); a file older than that is not found.

**Which daemon.** A client keeps its copies with the daemon they came from: `GET /api/status` says `version` and
`store_id`, the id the daemon's database was given the first time it was asked, which a restart and an update keep and
a reset of Dot (a new, empty home) changes. Revisions are the database's, so a reset one starts them again below what a
kept copy holds: a client that hears another `store_id` drops its copies, and what it had not sent yet for the old
chats can reach nothing. DotNext then keeps the unsent messages for the owner, drops its outbox's doings for those chats
(their photos too), keeps a new chat's first message to send to the new daemon, puts the unsent words (and the old
chats' drafts) into the new chat's draft, and says once, on the chat list, "Your Mac's Dot was reset; the old chats are
gone from this phone.", with where the words wait and whether photos were let go. Its outbox sends nothing before it has
heard the daemon's status in the session, whatever starts the sending; a reset while the app runs is found at the next
connection, and what was sent to the new daemon meanwhile is refused there, its words kept the same way.

### What the daemon pushes to the app

Pushes go through APNs to every phone that registered a device (`POST /api/phone/apns`), signed with the key of `[apns]`,
as `POST https://api.push.apple.com/3/device/<device token>` (`api.sandbox.push.apple.com` for a phone that said
`"sandbox"`); nothing is pushed while `[apns]` is empty. Headers: `apns-topic: <bundle id>` and `apns-push-type: alert` for
an alert, `apns-topic: <bundle id>.push-type.liveactivity` and `apns-push-type: liveactivity` for the Live Activity, and
`apns-priority: 10`, or `5` for a step of a run at work.

**What a payload may carry.** Apple reads what APNs carries, so a push holds a title that is one of Dot's fixed lines, the
fixed line "Open Dot to see it.", a route, an id and a number, and nothing a person did or was asked: **never a command, an
address, page text, a file name, a credential, a question or an answer.** What a thing asks is read in the app, over the
phone's own key, after Face ID (`GET /api/needs-you`, the run's page). The Live Activity alone holds the chat's title (40
characters at most), the agent's name and a fixed word for what the run does now ("Thinking", "Browsing the web").

An **alert** (`alert_payload`):

```json
{
  "aps": {"alert": {"title": "A task is done", "body": "Open Dot to see it."}, "sound": "default", "badge": 2},
  "route": "#/runs/run_mf3k2w9z_a1b2c3"
}
```

- `aps.badge` (item 1422) is how many things wait on you at that moment, the `count` of `GET /api/needs-you`: a number,
  nothing of what they are. It is left out when the daemon cannot count: an alert is not held back for its badge. Set the
  badge again from `count` whenever the app reads the list, since an answer given on the Mac sends no alert that would
  lower it.
- `title` is one of: "Dot asks for approval", "Dot has a question", "Dot needs your help" (a hand-off, item 1423), "A task
  is done", "A task failed", "A task is blocked", "Dot is waiting for you" (a run that ended waiting on you, item 2070, or failed having said what it needs), "A campaign is achieved", "A campaign stopped", "Dot drafted an email",
  "Dot drafted a message", "A schedule did not run", "A schedule was switched off", "Dot's learning has stopped", "Dot
  restarted after an unexpected stop" and, for a message Dot wrote to you, "Dot has a message for you" (never its own
  words). Schedule notices can also say that a scheduled task stopped or ended. The tap follows `route` to one of
  Dot's pages, always starting `#/`: `#/runs/<run id>`, `#/campaigns/<id>`, `#/settings/schedules`,
  `#/settings/memory` or `#/runs`. DotNext task alerts use `title-loc-key` and `loc-key` so iOS resolves the
  title and body in the app's language.
- An **approval** of a step of low or medium risk adds `"category": "DOT_APPROVAL"` to `aps` and `"approval_id":
  "<approval id>"` next to `route`: the app's notification offers Approve and Deny, each after Face ID, and answers with
  `POST /api/approvals/{id}/decision`. A step of high risk, a question, a secret and a hand-off are alerts without the
  category: they open the app.

The **Live Activity** (`DotFleetAttributes` of `ios/Shared`) is told with `live_update_payload` (`"event": "update"`,
`content-state`, `stale-date`), ended with `live_end_payload` (`"event": "end"`, the last `content-state`,
`dismissal-date`), and started, on a phone that gave its push-to-start token, with the payload under `POST
/api/phone/live-start-token` above (`"event": "start"`, `attributes-type`, `attributes`, `input-push-token`, an `alert` of
the fixed title "Dot is working" and the fixed line). A change goes at most every four seconds, the latest kept, at
priority 5; a start, a wait and an end go at once at priority 10.

**Which pushes a phone is told.** Each event is one of three kinds, switched by `PUT /api/phone/push-settings`: `needs_you`
(`approval_requested`, `question_left`, the end of a run that is blocked or waits on you, a schedule that did not run or was switched off, learning that stopped, a restart
after an unexpected stop), `ready` (a draft written for you, what Dot tells you on its own) and `done` (a run's
successful or failed end that does not wait on you, a schedule's run at its notice level, or a campaign's end). A kind that is off is not sent to that phone. While
the phone's lease (`POST /api/phone/activity`) holds, the `done` kind's three events are not sent to it as alerts; nothing
else is held back by it. A phone that is removed is sent nothing.
