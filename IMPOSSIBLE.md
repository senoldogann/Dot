# What Dot could not do

Each entry below is a task Dot was asked to do and could not, with the record that shows it failed: a commit, a
roadmap item, a pull request or a line of the docs. Nothing here is a guess; an entry without such a record does not
belong here. `dotx impossible check` runs each entry's check again and says, per entry, whether it is still
impossible, may be possible now, or cannot be checked without the owner
([Maturity](docs/maturity.md#what-dot-could-not-do)).

An entry is a `###` heading, its id, and six lines:

- **Asked:** what was asked.
- **Evidence:** where the failure is on record, cited exactly.
- **Why it failed:** what stopped it.
- **Would make it possible:** what would have to change.
- **Re-run:** `dotx impossible check --id <id>`.
- **Check:** what the command does, one of two forms:
  - `` `mcp-sign-in <address>` ``: Dot's own sign-in client (the MCP library's OAuth client, with the client metadata
    Dot registers with) opens the server as Dot does, with an `initialize` and no token, and follows the sign-in's
    metadata by GET up to the registration, which it does not send. Still impossible: the metadata stops it, or offers
    no registration. May be possible now: the registration would be the next request, or the server let it in.
  - `` `skip <reason>` ``: a check that needs a model, the owner or a sign-in in a browser, which the command does not
    do; it prints the reason.

An entry that a later change makes possible is taken out by that change.

## Entries

### mcp-slack

- **Asked:** connect Slack's own MCP server (`https://mcp.slack.com/mcp`) from Connect apps in one step, signed in
  with Dot's own client.
- **Evidence:** left out in `src/dotagent/mcp/catalogue.py`'s docstring since its check of 2026-10-15, "clients
  registered by hand" (item 279, commit `8aa45dd37`, PR #322); read again on 2026-12-02 and still left out, "no
  registration" (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** Slack's authorization server offers no dynamic client registration and takes only a client with
  a secret, so Dot cannot register itself as a client.
- **Would make it possible:** Slack offering dynamic client registration. Until then the owner's own Slack app can be
  given with the address (item 2111).
- **Re-run:** `dotx impossible check --id mcp-slack`
- **Check:** `mcp-sign-in https://mcp.slack.com/mcp`

### mcp-asana

- **Asked:** connect Asana's own MCP server (`https://mcp.asana.com/v2/mcp`) from Connect apps, signed in with Dot's
  own client.
- **Evidence:** left out in `src/dotagent/mcp/catalogue.py`'s docstring since 2026-10-15 (item 279, commit
  `8aa45dd37`) and again on 2026-10-22, "no registration" (item 535, commit `bb379fddd`, PR #530, `roadmap/535.md`);
  still left out on 2026-12-02 (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** Asana's authorization server (`https://app.asana.com`) offers no dynamic client registration.
- **Would make it possible:** Asana offering dynamic client registration, or the owner's own Asana app (item 2111).
- **Re-run:** `dotx impossible check --id mcp-asana`
- **Check:** `mcp-sign-in https://mcp.asana.com/v2/mcp`

### mcp-box

- **Asked:** connect Box's own MCP server (`https://mcp.box.com`) from Connect apps, signed in with Dot's own client.
- **Evidence:** left out in `src/dotagent/mcp/catalogue.py`'s docstring since 2026-10-15 (item 279, commit
  `8aa45dd37`) and on 2026-10-22, "no registration" (item 535, commit `bb379fddd`, `roadmap/535.md`); still left out
  on 2026-12-02 (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** Box's authorization server (`https://api.box.com`) offers no dynamic client registration. Read on
  2026-12-03, the MCP library stops Dot's sign-in before that: Box's resource metadata names the server with a
  trailing slash and the server names itself without one, as Semgrep's do.
- **Would make it possible:** Box offering dynamic client registration, or the owner's own Box app (item 2111).
- **Re-run:** `dotx impossible check --id mcp-box`
- **Check:** `mcp-sign-in https://mcp.box.com`

### mcp-hubspot

- **Asked:** connect HubSpot's own remote MCP server (`https://mcp.hubspot.com/`), signed in with Dot's own client.
- **Evidence:** left out in `src/dotagent/mcp/catalogue.py`'s docstring since 2026-10-19, "clients registered by
  hand" (item 413, commit `a89f5aae9`), and on 2026-10-22, "HubSpot's own server ... no registration" (item 535, commit
  `bb379fddd`, `roadmap/535.md`); still left out on 2026-12-02 (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** its authorization server offers no dynamic client registration. HubSpot comes in by its local
  server and the owner's token instead.
- **Would make it possible:** HubSpot offering dynamic client registration, or the owner's own HubSpot app (item 2111).
- **Re-run:** `dotx impossible check --id mcp-hubspot`
- **Check:** `mcp-sign-in https://mcp.hubspot.com/`

### mcp-render

- **Asked:** connect Render's MCP server (`https://mcp.render.com/mcp`), signed in with Dot's own client.
- **Evidence:** left out in `src/dotagent/mcp/catalogue.py`'s docstring since 2026-10-19, "clients registered by
  hand" (item 413, commit `a89f5aae9`), and on 2026-10-22, "no registration" (item 535, commit `bb379fddd`,
  `roadmap/535.md`); still left out on 2026-12-02 (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** Render's authorization server (`https://api.render.com`) offers no dynamic client registration.
- **Would make it possible:** Render offering dynamic client registration, or the owner's own Render client (item
  2111).
- **Re-run:** `dotx impossible check --id mcp-render`
- **Check:** `mcp-sign-in https://mcp.render.com/mcp`

### mcp-pagerduty

- **Asked:** connect PagerDuty's own MCP server (`https://mcp.pagerduty.com/mcp`), signed in with Dot's own client.
- **Evidence:** left out on 2026-10-22, "PagerDuty's [own server] ... no registration" (item 535, commit `bb379fddd`,
  `src/dotagent/mcp/catalogue.py`'s docstring, `roadmap/535.md`); still left out on 2026-12-02 (`roadmap/2461.md`,
  commit `e3376ff6f`, PR #1643).
- **Why it failed:** its authorization server offers no dynamic client registration. PagerDuty comes in by its local
  server and the owner's token instead.
- **Would make it possible:** PagerDuty offering dynamic client registration, or Dot publishing a client ID metadata
  document, which its authorization server says it takes.
- **Re-run:** `dotx impossible check --id mcp-pagerduty`
- **Check:** `mcp-sign-in https://mcp.pagerduty.com/mcp`

### mcp-elevenlabs

- **Asked:** connect ElevenLabs' MCP server (`https://api.elevenlabs.io/v1/mcp`), which the owner's reference agent
  connects, signed in with Dot's own client.
- **Evidence:** "ElevenLabs (it takes client ID metadata documents instead of registration, which Dot does not
  publish)", read on 2026-12-02 (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** its authorization server offers no dynamic client registration; it takes a client ID metadata
  document, a page at an HTTPS address that describes the client, and Dot publishes none.
- **Would make it possible:** Dot publishing a client ID metadata document at an HTTPS address of its own, or
  ElevenLabs offering dynamic client registration.
- **Re-run:** `dotx impossible check --id mcp-elevenlabs`
- **Check:** `mcp-sign-in https://api.elevenlabs.io/v1/mcp`

### mcp-semgrep

- **Asked:** connect Semgrep's MCP server (`https://mcp.semgrep.ai/mcp`), signed in with Dot's own client.
- **Evidence:** left out on 2026-10-19, "it refused the resource Dot asks for" (item 413, commit `a89f5aae9`), and on
  2026-10-22, "their authorization servers name themselves with a slash their address lacks, which the MCP library
  refuses" (item 535, commit `bb379fddd`, `src/dotagent/mcp/catalogue.py`'s docstring); still left out on 2026-12-02
  (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** its protected resource metadata names `https://login.semgrep.dev/`, and that server's own metadata
  names itself `https://login.semgrep.dev`; the MCP library compares the two as strings and stops the sign-in.
- **Would make it possible:** Semgrep naming its authorization server the same way in both places, or the MCP library
  taking a root issuer with and without its slash as one.
- **Re-run:** `dotx impossible check --id mcp-semgrep`
- **Check:** `mcp-sign-in https://mcp.semgrep.ai/mcp`

### mcp-replicate

- **Asked:** connect Replicate's MCP server (`https://mcp.replicate.com/mcp`), signed in with Dot's own client.
- **Evidence:** left out on 2026-10-22 for the issuer's slash (item 535, commit `bb379fddd`,
  `src/dotagent/mcp/catalogue.py`'s docstring, `roadmap/535.md`); still left out on 2026-12-02 (`roadmap/2461.md`,
  commit `e3376ff6f`, PR #1643).
- **Why it failed:** as Semgrep's: the authorization server its protected resource metadata names and the issuer its
  own metadata gives differ by a trailing slash, and the MCP library stops the sign-in.
- **Would make it possible:** Replicate naming its authorization server the same way in both places, or the MCP library
  taking the two as one.
- **Re-run:** `dotx impossible check --id mcp-replicate`
- **Check:** `mcp-sign-in https://mcp.replicate.com/mcp`

### mcp-railway

- **Asked:** connect Railway's MCP server (`https://mcp.railway.com/mcp`), signed in with Dot's own client.
- **Evidence:** left out on 2026-10-22, "Railway (registration turned off)" (item 535, commit `bb379fddd`,
  `src/dotagent/mcp/catalogue.py`'s docstring, `roadmap/535.md`).
- **Why it failed:** Railway's authorization server had registration turned off.
- **Would make it possible:** Railway turning registration on. Item 2461 (PR #1643) found it on and adds Railway to
  the catalogue; this entry goes when that merges.
- **Re-run:** `dotx impossible check --id mcp-railway`
- **Check:** `mcp-sign-in https://mcp.railway.com/mcp`

### mcp-otter

- **Asked:** connect Otter.ai's MCP server (`https://mcp.otter.ai/mcp`), signed in with Dot's own client.
- **Evidence:** left out on 2026-10-22 for the issuer's slash (item 535, commit `bb379fddd`,
  `src/dotagent/mcp/catalogue.py`'s docstring, `roadmap/535.md`).
- **Why it failed:** the authorization server its metadata named and the issuer that server gave differed by a
  trailing slash, which the MCP library refuses.
- **Would make it possible:** Otter naming its authorization server the same way in both places. Item 2461 (PR #1643)
  found the slash gone and adds Otter.ai to the catalogue; this entry goes when that merges.
- **Re-run:** `dotx impossible check --id mcp-otter`
- **Check:** `mcp-sign-in https://mcp.otter.ai/mcp`

### mcp-ahrefs

- **Asked:** connect Ahrefs' MCP server (`https://api.ahrefs.com/mcp/mcp`), signed in with Dot's own client.
- **Evidence:** left out on 2026-10-21, "Ahrefs (its metadata names no client without a secret)" (item 505, commit
  `20f85e522`, PR #497, `roadmap/505.md`).
- **Why it failed:** its metadata named no client without a secret, the kind of client Dot registers as.
- **Would make it possible:** a registration that gives Dot a client it can use. Item 2461 (PR #1643) saw Dot's client
  register and reach the sign-in page, and adds Ahrefs to the catalogue; this entry goes when that merges.
- **Re-run:** `dotx impossible check --id mcp-ahrefs`
- **Check:** `mcp-sign-in https://api.ahrefs.com/mcp/mcp`

### mcp-figma

- **Asked:** connect Figma's own MCP server (`https://mcp.figma.com/mcp`), signed in with Dot's own client.
- **Evidence:** left out on 2026-10-15, "approved clients only" (item 279, commit `8aa45dd37`), and on 2026-10-19,
  "it refused Dot's registration" (item 413, commit `a89f5aae9`, `src/dotagent/mcp/catalogue.py`'s docstring); still
  left out on 2026-12-02, "registration answers 403"
  (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** Figma's authorization server offers a registration endpoint but answers Dot's registration with
  403. Framelink's local server reads Figma with the owner's token instead.
- **Would make it possible:** Figma accepting Dot's registration, or approving Dot as a client.
- **Re-run:** `dotx impossible check --id mcp-figma`
- **Check:** `skip the refusal is the registration's own answer, and this command registers no client: try
  Sign in on Figma's address in Settings › Connectors`

### mcp-gamma

- **Asked:** connect Gamma's MCP server, signed in with Dot's own client.
- **Evidence:** left out on 2026-10-22, "Gamma (it refuses a callback on 127.0.0.1)" (item 535, commit `bb379fddd`,
  `src/dotagent/mcp/catalogue.py`'s docstring); on 2026-12-02, "Gamma (refuses both addresses)", this Mac's and the
  tailnet's (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** Gamma's authorization server refuses the address Dot's sign-in sends the browser back to.
- **Would make it possible:** Gamma taking a loopback or tailnet callback address.
- **Re-run:** `dotx impossible check --id mcp-gamma`
- **Check:** `skip the refusal comes at the registration and the sign-in page, which this command does not
  reach: try Sign in on Gamma's address in Settings › Connectors`

### mcp-heroku

- **Asked:** sign in to Heroku's MCP server (`https://mcp.heroku.com/mcp`), which is in the catalogue.
- **Evidence:** "Heroku's authorization server sends the browser straight back with an error ... from either address",
  found on 2026-12-02 (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** not known: the authorization server sends the browser back with an error before its sign-in
  page.
- **Would make it possible:** knowing the error Heroku sends back and changing what Dot asks for, or Heroku changing
  its server.
- **Re-run:** `dotx impossible check --id mcp-heroku`
- **Check:** `skip the failure comes after the registration, in the browser: try Sign in on Heroku in
  Settings › Connectors`

### mcp-clerk

- **Asked:** sign in to Clerk's MCP server (`https://mcp.clerk.com/mcp`), which is in the catalogue.
- **Evidence:** "Clerk's sign-in fails before its page, from either address", found on 2026-12-02
  (`roadmap/2461.md`, commit `e3376ff6f`, PR #1643).
- **Why it failed:** not known: the sign-in fails before Clerk shows its page.
- **Would make it possible:** knowing where Clerk's sign-in fails and changing what Dot sends, or Clerk changing its
  server.
- **Re-run:** `dotx impossible check --id mcp-clerk`
- **Check:** `skip the failure comes after the registration, in the browser: try Sign in on Clerk in
  Settings › Connectors`

### meet-join

- **Asked:** join the owner's Google Meet call, take notes and answer in it (items 1138 and 1150).
- **Evidence:** "Both real tries to join a Meet call (2026-11-12) failed with 'Dot could not turn the microphone off
  before joining' and none was made since" (`roadmap/1287.md`, commit `4eb901a4b`); `docs/maturity.md`, "Meetings
  (Google Meet) | unproven | Both tries, on 2026-11-12, failed before Dot was admitted" (item 1857, commit
  `d3a71f35c`).
- **Why it failed:** the microphone toggle was looked for by its exact label, and Meet ends the label with the
  keyboard shortcut. Item 1287 matches the label's start, which is the likely cause; no real call has been joined
  since to prove it.
- **Would make it possible:** a real call of the owner's that Dot joins with item 1287's selectors and is admitted to.
- **Re-run:** `dotx impossible check --id meet-join`
- **Check:** `skip needs the owner: a Google Meet call of theirs to admit Dot to, and a model to answer in it`

### iphone-drive

- **Asked:** use the owner's iPhone with the `phone_*` tools: see its screen, tap and type
  ([Phone control](docs/phone-control.md)).
- **Evidence:** `docs/maturity.md`, "The owner's iPhone (`phone_*` tools) | unproven | Only `phone_status` answered
  (2026-11-24); notices since say WebDriverAgent cannot be reached | No tap, type or screen of the phone on record"
  (item 1857, commit `d3a71f35c`).
- **Why it failed:** WebDriverAgent, which the tools drive the phone through, could not be reached on the owner's
  iPhone.
- **Would make it possible:** WebDriverAgent running on the owner's iPhone and reached by Dot, then a tap, a typed
  line and a screen on record.
- **Re-run:** `dotx impossible check --id iphone-drive`
- **Check:** `skip needs the owner: their iPhone, unlocked and joined to this Mac, with WebDriverAgent started`
