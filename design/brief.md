# Dot design book: brief (item 3056)

The owner's decision, 2026-12-10: Dot gets one design for the iPhone and the Mac, built on the interaction patterns of
a one-agent assistant app he likes (described in [reference.md](reference.md); copy its patterns and level of
simplicity, never its name, logo, mascot or art). The desktop becomes a native SwiftUI Mac app that shares
`ios/DotEngine` with Dot Next; the web UI stays only until the Mac app does everything it does, then it goes.
The daemon, its tools (browser use, computer use, approvals, Stop, phone link, memory) stay as they are.

## What the owner asked for, in his words (translated)

- "Clean, smart, simple": the softness and clean look SwiftUI can give, on both phone and Mac.
- While the agent works I can keep sending messages one after another, and nothing breaks.
- The mascot sits at the top centre; while the agent works it switches into a working mode and moves.
- The agent has a `SOUL.md`, like the reference app: who it is, how it talks, what it cares about, editable.
- History, settings and connections out of the chat's way; the chat is always in front and work never interrupts it.

## Who writes what

Each part is one Markdown file in `design/` with the same shape: the screens (ASCII wireframes for iPhone and Mac),
every state (empty, loading, working, failed, offline), the SwiftUI building blocks used, the daemon calls each screen
needs (name the existing call in `docs/phone.md` "The iPhone app's calls", or say it is missing), and what is
dropped from today's Dot with the reason. Research the web where it helps (Apple Human Interface Guidelines, WWDC
sessions on SwiftUI, Liquid Glass and macOS 26, good agent apps) and cite each source by link.

| File | Owner | Part |
|---|---|---|
| `design/foundations.md` | dot | Tokens (colour, type, spacing, corner radii, motion springs), light and dark, Liquid Glass use and limits, the one row style, icons, empty states, Turkish copy tone. A SwiftUI component list both apps share. |
| `design/chat.md` | muse | Home chat: mascot at the top centre and its idle/working/waiting/failed states, messages queued while a run works, progress bubbles, created-thing cards with one action, approval cards, composer and attachments, Stop. |
| `design/navigation.md` | muse2 | The app's frame: iPhone tab bar and side drawer, Mac window (sidebar, toolbar, multiple windows, menu bar item, keyboard shortcuts), settings as one sheet, connections in one place, devices and pairing. |
| `design/agent.md` | muse3 | The agent's profile: `SOUL.md` (what it holds, how it is edited, how the daemon uses it), memory, activity (one row per run, failures as a red dot), approvals and lasting permissions, schedules, goals and tracking, the proactive feed and ideas. |
| `design/book.md` | t3 | Joins the parts into one book, removes overlaps and contradictions, red-team review, the Mac app's architecture and the build order. |

Read every other part on this branch before you finish yours, and keep to `design/foundations.md` once it exists.
