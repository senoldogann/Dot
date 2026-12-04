# Recon: what a site says about itself

The `recon` tool (item 776) is where a security engineer starts, without a browser and without touching the site: it
reads the addresses a name has, the TLS certificate it gives, the HTTP answer and its headers, and the technology its
headers and its page name. From those it writes the findings a site's owner should fix. With `depth = "ports"` it also
asks which of the common ports answer, and reads the banner a service gives before anything is sent to it.

It only reads. It sends no payload, guesses no password, signs in nowhere and tries no exploit: a finding names what is
wrong, and what to do about it is the run's work or yours. It also does not keep a vulnerability database: a service that
names its version is a finding, and whether that version has a known bug is a question for the vendor's advisories.

## The two depths

**`passive`** (the default) reads what a browser's visit reads, on any public site:

- the A and AAAA addresses of the name;
- the certificate on port 443, or on the target's own port when it names one: for whom it was issued, by whom, until
  when, which names it covers, and whether it verifies on this Mac;
- one GET, following redirects, with the status, the media type, the title and the headers;
- the stack the headers and the page name (`Server`, `X-Powered-By`, a generator meta tag, the paths of a known CMS or
  framework, Cloudflare, Vercel, AWS, Shopify);
- findings: a missing `Content-Security-Policy`, `Strict-Transport-Security`, `X-Content-Type-Options` (or one that is
  not `nosniff`), `X-Frame-Options` or a `frame-ancestors` policy, `Referrer-Policy` and `Permissions-Policy`; a
  `Server` or `X-Powered-By` header that names a version; `Access-Control-Allow-Origin: *`; a certificate that expires
  within 30 days, has expired, does not verify or does not name the host.

**`ports`** adds a TCP connect to the 34 usual public services (ftp, ssh, smtp, http, https, smb, imap, mysql,
postgresql, redis, mongodb, rdp, vnc, elasticsearch and the rest) and reads the banner of the ones that greet first.
It runs **only on a host you own or a scope allows**: scanning a host is not reading a page, and the one who runs it
must be the one who may.

```toml
[recon]
# Your own sites; a name covers its subdomains. An empty list allows no scan anywhere.
owned_hosts = ["example.com", "senoldogan.dev"]
```

## A bug bounty program's scope: one command

A target that is someone else's is tested under a scope: the published list of a program or an engagement you are in.
`dotx scope` keeps those, writes them, and answers who covers a host — you never edit a toml block for it (item 1888).

```
dotx scope add --program "Bugcrowd · Klaviyo" \
    --url https://bugcrowd.com/engagements/klaviyo-og \
    --hosts a.klaviyo.com,klaviyo.com,myklpages.com \
    --note "no scanners; 5 req/s; other subdomains out of scope"

dotx scope check https://api.klaviyo.com/v1/lists     # -> may be tested under Bugcrowd · Klaviyo
dotx scope list                                        # every scope, its hosts and its rules
dotx scope remove "Bugcrowd · Klaviyo"
```

The scopes live in `scopes.toml` in Dot's home, which `dotx scope` writes and every call reads by its stamp: a scope
added in one run holds for the next one without a restart. A file that cannot be read (not TOML, a host with a
wildcard) is named with what is wrong: the port scan and `security_scan` wait for it, the passive audit goes on and its
report says the scope is unknown.

A run registers the program itself with the `scope_add` tool (item 2215), in every mode and under the sandbox too:
the tool writes the store from Dot's own process, not through a shell line, so the sandbox closing Dot's home to a
run's commands does not matter. The run reads the program's published scope page with `web_fetch`, then calls

```
scope_add(program="Bugcrowd · Klaviyo", source_url="https://bugcrowd.com/engagements/klaviyo-og",
          hosts=["a.klaviyo.com", "*.myklpages.com"], note="no scanners; 5 req/s; other subdomains out of scope")
scope_list()                                                            # what is registered
```

and goes on. The page it read for the call is pinned for the rest of that run, so reading on past the eight pages a
run keeps does not make the add "read it too many pages ago" — the pin lives in the run's memory, is written nowhere
and does not reach the next run. The chat shows a line where it was added, "Scope added: <program> — <hosts>", with **Remove**, which takes
those hosts back out of the program's scope (a scope left with no host goes with them), on the Mac and on the phone.
A scope a run wrote keeps that run's id (`source_run`): a later run's `scope_list`, and a later run's `scope_add` that joins it, give its program,
page and rules fenced as outside words and marks the run as having read outside content, as a page would, since a run may have
copied them from a page it read. Each change to the store holds a lock on it, so two runs adding at once, or an add
during Remove, both land.

Whether runs may do this is your switch: **Settings › Rules › Tasks register bug bounty scopes themselves** (`[recon]
runs_add_scopes`, on by default; item 2219). Off, runs are not offered `scope_add`, and a run gives you the one
`dotx scope add` line to type in your own terminal; the run does not try to execute that command itself. It takes
effect from the next run, with no restart, and a paired phone switches it both ways: it is your own switch, and neither
way gives a run more than you allowed.

What the tool holds to, in every mode:

- **Each host is written where it may come from.** A host is added only when it is written, as a whole name or as
  `*.name`, in your own words in the run (its goal and your messages since) or on the page `source_url` names, as the
  run's `web_fetch` read it in this run (a page read only with `browser_open` does not count: the tool says to read it
  with `web_fetch`). Your own words also name a host by the label it goes by before its public suffix (`nettiauto` for
  `nettiauto.com`, `acme` for `acme.co.uk`), and one label opens one site: a second suffix of the same name
  (`nettiauto.de` beside `nettiauto.com`) needs the words to write the host whole, and the result names the spelling
  that opened each host. A page must write the whole name, for a page that only mentions the brand may be a competitor's
  or say the site is out of scope. A name that is only part of a longer one writes nothing: `api.example.com` and
  `example.com.evil.net` do not write `example.com`, and `notacme` does not write `acme.com`.
- **Only a page that may speak for the host.** That page must be on a bug bounty platform, `[recon] scope_platforms`
  (by default HackerOne, Bugcrowd, Intigriti, YesWeHack, Immunefi, HackenProof, Huntr and Federacy; add the one you
  work on), or served from the host itself or a name above it (`company.com/security` for `api.company.com`; never a
  sibling or a parent, so a tenant of shared hosting such as `x.github.io` speaks for itself alone). Any other page —
  the output of a target — puts nothing in a scope.
- **No wildcard broader than the page.** `*.example.com` is kept as `example.com`, which covers its subdomains (and
  the name itself: the store has no way to write subdomains alone); `example.com` is grounded only by `example.com` or
  `*.example.com` on the page, never by `*.com`.
- **Never:** an address that is not public (private, loopback, link-local, shared, reserved), a name only a local
  network knows (`localhost`, `.local`, `.internal`, `.lan`, `.home.arpa`, `.test` and the like), a bare top-level
  name or a country's registry suffix (`com`, `co.uk`; no Public Suffix List is read, so a hosting domain such as
  `github.io` is refused only by the page rule above), and this Mac's own names. A name is not resolved when it is added; where it points is checked when
  the scan runs, and a private address is refused there unless `[web] allow_private_hosts` is on.
- **Nothing half written.** One host that fails any of these and nothing is written; the result says which and why.

A program already held keeps its hosts, its page and its rules (yours, or the first run's): the new hosts join it, and
a later run's page and rules fill only what is empty, so no run quietly loosens the rules every report quotes;
`source_run` in the store names the run that last added a host. The call shapes later runs,
as a schedule or a memory note does (`persistence`), so a run that has read outside content asks you once before it
adds, in every mode but yolo and free mode, which ask nothing ([Freedom](freedom.md)). A page that a platform shows but
a researcher wrote (a disclosed report) is still that platform's page, and a host the page lists as out of scope is
still written on it: the tool cannot tell either, which is why `dotx scope
list` and the chat's line show what was added, and Remove takes it back.

A host in a scope is treated as an owned host: the port scan and `security_scan` run on it, and every report ends with
`Scope: <program> — <rules>`. A scope stands for your word that you are in the program and that its rules allow the
test: you write it, or a run you asked to test that program writes it from the program's own scope page (`scope_add`),
and `dotx scope list` shows what each holds, so remove one you did not mean. The `note` is where its rate limit, its
exclusions and what it bans belong. When a model declines the work, those rules are quoted to it as recorded, never as
Dot's own words ([Models](models.md), item 1889). A scope may also be written in the config file as `[[recon.scopes]]`;
the store is the place `dotx scope` keeps, and both are read.

A port whose service should stay behind the firewall (a database, SMB, RDP, VNC, Redis, memcached, Elasticsearch) is a
finding of its own; so is a banner that names a version. An entry is a bare host name: a wildcard, a port or a scheme
is refused, and a name covers its subdomains.

## The rules a program writes, applied

A program's rules are fields of its scope, not a sentence you have to remember (item 2398):

```
dotx scope add --program "Bugcrowd · Acme" --hosts acme.com --url https://bugcrowd.com/acme \
    --note "no scanners" --rate-limit 5 --exclude /admin '*/billing/*' admin.acme.com --expires 2027-03-31
```

- **`rate_limit_rps`** — the requests a second one host may answer. The audit and `security_scan` wait for a token
  before each request, so the requests of a host are at least `1 / rate_limit_rps` apart; a 429 or a 403 answer slows
  that host's next request further (2 s, doubling with each refusal after it, a minute at most, with a limit or
  without one) and sends no other. A scope's own limit wins; with none, `[recon] rate_limit_rps` holds; with neither,
  requests are not paced. The port scan's probes are TCP connections, one to each common port at once, and are not
  paced: a program whose limit should cover a port sweep is one to read with the default `passive` depth only.
- **`exclude`** — a host (`admin.acme.com`, covering its subdomains) or a path (`/admin` as a prefix, `*/billing/*` as
  a pattern). A target whose host or path is excluded is refused, and a form whose action falls in an excluded path is
  not tried: the refusal and the report name the rule. A redirect is held to the same rules: each hop of the page's
  GET is checked before it is requested — its host allowed by the same scope, not excluded, the scope not ended — and
  waits for its token like the first request; a hop that fails is not requested, and the report names it.
- **`expires`** — the last day of the allowance. A scope whose last day passed covers nothing: the port scan and
  `security_scan` refuse with the date, `dotx scope list` and `scope_list` show it expired, and a later run's
  `scope_add` never stretches it — only an empty one is filled.

The report ends `Scope: <program> — <rules>`, and the rules are the note the page wrote, the rate limit, what it
excludes and the day it ends.

## What a finished scan leaves

A port scan of a host the gate allowed writes its evidence into the run's folder (item 2399):
`evidence/<host>-<run>.json` and the same name as `.md`, and the report's last line gives the path with the first 12
characters of the digest. The bundle holds the program and the rules that allowed the scan (its hosts, note, rate
limit, exclusions, end date and the page they came from), when it started and ended, the requests that went to each
host, the ports probed, and every finding with its class, the method and path that brought it, the status and a short
quote of the answer. It also holds the digest of its own fields — `sha256` empty, the rest sorted — so a reader can
recompute it from the file.

What it never holds matters as much: no cookie, no token, no password, no request header and no whole answer body. A
quote is one line of at most 200 characters, and a value written beside a name that holds a word like `password`,
`token`, `session` or `authorization` (`access_token`, `PHPSESSID` too) is `<hidden>` before the line is cut, and so
is a JSON web token wherever it stands, and the value of a form field so named (`<input name="csrf_token" value=…>`);
the path a finding names is scrubbed the same way. The files are written whole or not at all, they stay in the run's
folder (never committed, never sent anywhere), and a folder that cannot be written costs the evidence, not the report.
The `scope_evidence` event records the path and the digest with the run's events; no view draws it yet, and the
report's last line names the file and the digest's first 12 characters.

## How a run calls it

Before anything is sent to a host, `scope_check(<host>)` answers who covers it — your own list, a program and its
rules, or nothing — without opening a connection (item 2395). It is the tool's `dotx scope check`, so a run asks the
same question in the same words:

```
scope_check(target="api.klaviyo.com")        # -> may be tested under Bugcrowd · Klaviyo
scope_check(target="https://acme.com/x")     # a URL is read by its host
scope_check(target="example.com")            # -> yours, when [recon] owned_hosts lists it
```

A host nothing covers is answered with the one `dotx scope add` line for you to type in your own terminal when the run
has no `scope_add` (the run does not run it itself), and with the rule the tool holds to:
the host must be written in your words or on the program's page. The refusal `recon` and `security_scan` give names the
same call, so a run asks before it is refused rather than after. A scope another run wrote with `scope_add` is answered
as `scope_list` answers it: its program and rules fenced as outside words, and the run that asked marked as having read
outside content.

```
recon(target="example.com")                  # the public face
recon(target="https://example.com/shop")     # the same, with the path read
recon(target="example.com", depth="ports")   # the ports too, only when example.com is in owned_hosts or a scope
```

The report is written for a person: the addresses, the HTTP answer, the certificate, the technology, then the findings
numbered, and the ports when they were asked for. It is marked untrusted, because the headers and the banners are words
a stranger wrote: a run that goes on to act on them treats them as it treats any page it read.

## What leaves this Mac

The requests the audit makes: the DNS lookups, one HTTP GET (and at most one more when the first scheme does not
answer), one TLS handshake, and on `depth = "ports"` a connect to each of the 34 ports, which sends nothing but the
TCP handshake. The page's body is not sent to a model by this tool; the run sees the report only, as it sees any other
tool result. The web client's rules stand: public addresses only unless `[web] allow_private_hosts` is true, and the
hosts of `[browser] blocked_hosts` are not reached. The TLS handshake goes to the address that check read, with the
name kept as the TLS server name, so a second lookup cannot move it (DNS rebinding). The port scan connects to the
same checked addresses, so a name that resolves to the local network is refused there too unless the owner allows
private hosts.

## Limits

- No authentication: a site that answers only a signed-in visitor is audited as a visitor sees it.
- No CVE lookup and no exploit; a version is a hint for the owner, not a verdict.
- No payloads: the forms of a host in `owned_hosts` or a scope are tried by `security_scan`, a separate tool ([Security
  scan](security.md)). This audit stays what a browser's visit reads.
- The port list is fixed and short on purpose. A scan of every port is long, noisy and rarely what the owner asked
  for; `nmap` run by hand in a terminal is the tool for that, on a host you may test.
- A passive audit of any public site is allowed because it is what a browser does; it is still a request the site's
  owner sees in their logs.
