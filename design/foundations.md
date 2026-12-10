# Foundations: one Dot on iPhone and Mac

**Status: proposed.** One set of semantic tokens and shared views; two native layouts. The chat is the main surface, and the optional work surface never takes focus by itself. Use Dot's own mascot and original art. The reference supplies interaction patterns, not artwork, branding, copy, or permission policy. See [the brief](brief.md) and [the reference](reference.md).

## Screens

These are layout contracts, not fixed pixel coordinates or new navigation destinations. [Chat](chat.md), [Navigation](navigation.md) and [Agent](agent.md) own their screen-specific decisions.

```text
iPhone · portrait · working
┌─────────────────────────────┐
│ ≡          (Dot)         ⋯  │ ← native toolbar and safe area
│         Takvime bakıyorum   │ ← one current status, not a message
│                             │
│       Haftamı planlayalım. ▪ │ ← owner: strong opaque bubble
│ ▫ İki boşluk buldum.         │ ← Dot: quiet opaque bubble
│ ┌─────────────────────────┐ │
│ │ Takvim   İki boş zaman › │ │ ← one result card, one action
│ └─────────────────────────┘ │
│ [ Çalışmayı gör ]           │ ← opens sheet only on request
│ [ +   Mesaj yaz        mic ] │ ← stays above keyboard
│          [ navigation ]     │ ← native, hidden if needed for typing
└─────────────────────────────┘
```

```text
Mac · wide window · same chat
┌───────────────────────────────────────────────────────────────────┐
│ ● ● ●  Sidebar       (Dot)                        [Ayarlar]       │
├──────────────┬──────────────────────────────────┬─────────────────┤
│ Sohbetler    │         Takvime bakıyorum        │ Çalışma    [×]  │
│ [Ara]        │                                  │ Takvim          │
│ Dot      ✓   │         Haftamı planlayalım. ▪    │ Boşluklara baktı│
│ Hafta planı  │ ▫ İki boşluk buldum.              │                 │
│              │ [Takvim · İki boş zaman     ›]    │ [Canlı izle]*   │
│              │ [Çalışmayı gör]                  │                 │
│              │ [ +   Mesaj yaz             mic ]│                 │
└──────────────┴──────────────────────────────────┴─────────────────┘
* Existing authorized viewer only. Panel and side list can close separately.
```

On narrow Mac windows, use a sheet or collapsing detail column rather than crushing the transcript. On iPad the same adaptive rule applies. A stable header inset keeps the first and last message clear of chrome. Open and close details without relocating the chat, draft, or selection. On Mac, use native window controls, keyboard focus rings and menus, not web imitations. [Apple: NavigationSplitView](https://developer.apple.com/documentation/swiftui/navigationsplitview), [native window behavior](https://developer.apple.com/documentation/swiftui/customizing-window-styles-and-state-restoration-behavior-in-macos).

## Semantic tokens

Map through the existing design primitives where possible; names are roles, not competing hard-coded palettes. Below is the default light/dark pair to prototype (sRGB). User-selected themes and existing accessibility preferences are not reset. No hue alone signals a selection or outcome.

| `Tone` role | Light | Dark | Use |
| --- | --- | --- | --- |
| `canvas` | `#FAFAFA` | `#151517` | Conversation and ordinary lists |
| `surface` | `#FFFFFF` | `#1E1E21` | Opaque cards and sheet groups |
| `raised` | `#F0F0F2` | `#2A2A2E` | Selected row or quiet control fill, with a non-color selection cue |
| `text` | `#161619` | `#F4F4F6` | Titles, text, controls |
| `secondary` | `#5C5C65` | `#B7B7C0` | Supporting text, timestamps, empty states |
| `line` | `#DEDEE4` | `#39393F` | Decorative hairline only, never sole control boundary or focus |
| `ownerBubble` / `onOwner` | `#1B1B1E` / `#FFFFFF` | `#EDEDF0` / `#161619` | The owner's message: right aligned, strong contrast |
| `assistantBubble` | `#EEEEF0` | `#28282C` | Dot's message: left aligned, uses `text` |
| `link` | `#1F58AD` | `#9BC0FF` | Link or marked public source; underline inline links as well |
| `success` | `#22643E` | `#91D5AC` | Check and status label |
| `warning` | `#795000` | `#FFD27B` | Waiting/action needed, never interpreted as an approval |
| `danger` | `#9A2938` | `#FFA6AF` | Failed, destructive or unavailable action, with words |

Inline links inside an owner bubble use `onOwner` and underline, not link blue. State text on both card and canvas must reach 4.5:1; control focus and essential boundaries target 3:1 against their adjacent background. Increase Contrast must not depend on a subtle hairline. Keep a selection mark and an outline around keyboard focus. The proposed opaque text pairs above compute to at least 5.71:1 in light and 7.18:1 in dark across the listed surfaces; this is a token check, not a native accessibility audit. Test rendered Glass separately over alternating bright and dark content; a palette swatch alone does not establish contrast. [Apple HIG: accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility).

| Role | iPhone baseline | Mac starting point | SwiftUI rule |
| --- | ---: | ---: | --- |
| `DotType.pageTitle` | 34 | 28 | `.largeTitle`, semibold where needed |
| `sectionTitle` | 20 | 17 | `.title3`, semibold |
| `rowTitle` | 17 | 14 | `.headline`, semibold |
| `body` | 17 | 14 | `.body`, regular |
| `meta` | 13 | 12 | `.footnote`, regular; never used for primary actions |
| `code` | 15 | 13 | Scaled system monospace, only when content actually is code |

Numbers are optical starting points, not fixed frames or custom fonts. Use semantic system styles, the system's user text-size preferences where supported, and Dot's existing overall text-size choice where it already applies. Use wrapping, a stacked row and native accessibility layout at larger sizes; never shrink text to keep a 56 pt row. Keep 44 × 44 pt hit targets on iPhone; on Mac use full row targets and generous controls (28 × 28 pt minimum for custom compact pointer targets as a Dot design target, not a claim about a system minimum).

- `Space.xs/s/m/l/xl` = 4/8/12/16/24 pt. Use 8 between bubbles, 16 side gutter on phone and 24 at wide Mac content edges, 24 between content groups. Cap the Mac reading column near 680 pt at default text size; allow it to grow when text enlarges.
- `Radius.small/media/card/sheet` = 8/20/24/32 pt, continuous corners. Capsule for circular controls, not for long text. Use system window and sheet shapes where the platform owns them; 32 is for custom inset surfaces only.
- Basic row minimum 56 pt on phone, 44 pt on Mac; taller by content. Leading tile 44/36 pt, ordinary outline glyph 20/18 pt, one hairline aligned to the text column. Illustration only for content where it helps recognition, never required for meaning.

### Motion and materials

| Token | Starting behavior | Reduce Motion |
| --- | --- | --- |
| `Motion.press` | Spring duration 0.18 s, bounce 0, subtle highlight, no row movement | Highlight only |
| `Motion.reveal` | Spring 0.32 s, bounce 0.10 for our optional panel; native sheet uses its system transition | No custom travel; short fade, or immediate if distracting |
| `Motion.settle` | Spring 0.24 s, bounce 0 for status change; no text reflow during stream | Immediate state update |

Animate the existing Dot mascot only while visible, foregrounded and working; one restrained pose cycle, no perpetual animation in idle or hidden views and no automatic media in a row. Loading can use native `ProgressView`; working shows a readable status even when motion is disabled. Neither streaming tokens nor new background events should move the scroll position while the reader is up-thread. Verify new content indication without repeated accessibility announcements. [Apple: spring animation](https://developer.apple.com/documentation/swiftui/animation/spring(duration:bounce:blendduration:)), [Reduce Motion environment](https://developer.apple.com/documentation/swiftui/environmentvalues/accessibilityreducemotion).

On system versions that provide it, use **regular native Liquid Glass only for navigation and a few controls**: tab bar, toolbar and floating nav action where necessary. Prefer the system styling. Do not mix multiple glasses in a custom bar or put glass behind transcript, source media, settings row contents, approvals, or progress. Older systems use opaque `surface` with a quiet outline. Honor Reduce Transparency and Increase Contrast; custom fallback is opaque, not a second homemade blur. Explicitly test the darkest and lightest backgrounds with keyboard open and scroll edge visible. [Apple: adopting Liquid Glass](https://developer.apple.com/documentation/technologyoverviews/adopting-liquid-glass), [WWDC: Meet Liquid Glass](https://developer.apple.com/videos/play/wwdc2025/219/).

## One row, empty states and language

`DotRow` = leading icon or original illustration, title, optional supporting line and optional meta, then one trailing accessory. The whole row is one named `Button` or `NavigationLink` if it opens something. A contextual menu is a separate sibling hit area, never a button inside a button. A toggle is a real `Toggle` with a label; don't decorate it with a chevron. No cards around every row: one section surface at most. Use SF Symbols with one weight and named VoiceOver actions; hide decorative art from the accessibility tree. Name “Failed” even if there is also a red dot. [Apple HIG: SF Symbols](https://developer.apple.com/design/human-interface-guidelines/sf-symbols), [VoiceOver](https://developer.apple.com/design/human-interface-guidelines/voiceover).

Default empty state: one sentence, one action only if it resolves the emptiness. No crossed-out components, tutorial art, or offer that assumes an unconnected app. Choose respectful informal Turkish for UI. Use verbs and nouns people use: “Mesaj yaz”, “Ara”, “Çalışmayı gör”, “Yeniden dene”, “Senden bekliyor”. No “run”, “lane”, “harness”, or raw status identifiers in chat. Don't say “Tamamlandı” until the daemon confirms it. Keep literal user content, provider names and exact permission scope intact. Use a String Catalog and locale-aware dates/numbers; do not build Turkish messages by concatenating action names or guessed suffixes. [Apple: String Catalog localization](https://developer.apple.com/documentation/xcode/localizing-and-varying-text-with-a-string-catalog).

| State | Shared treatment | Example (TR) |
| --- | --- | --- |
| Empty, confirmed | Normal ground; line and available next step. Never flash this while loading. | “Henüz sohbet yok.” / “Yeni sohbet” |
| Loading, no cache | Stable page heading and brief inline loading; keep navigation available. | “Sohbetler yükleniyor…” |
| Working | Mascot status + one short meaningful line; preserve composer, user draft and Stop according to existing rules. | “Takvime bakıyorum.” |
| Needs you | Show the actual question or scoped confirmation once; a label and icon, not color alone. | “Hangi günü seçelim?” |
| Ready | Content or one result card. Show completion only when verified. | “İki boş zaman buldum.” |
| Failed | Clear row state with human-readable detail; retry only where the existing action is safe to retry. | “Takvimi açamadım.” / “Yeniden dene” |
| Offline, cache present | Keep known content and its position, mark it as saved; show queued vs sent distinctly. Do not show fresh-looking status on stale data. | “Mac’e bağlanılamıyor. Kayıtlı sohbeti gösteriyorum.” |
| Offline, no cache | Say what is unavailable; reconnect or open pairing only when relevant. | “Sohbeti açmak için Mac’e bağlan.” |
| Access revoked or locked | No auto-grant, no optimistic approval. Use the existing recovery path. | “Bu cihazın bağlantısı kaldırıldı.” |

## Shared SwiftUI boundary

Proposed presentation target shared by both clients, on top of `DotEngine`, not a second engine: `DotRow`, `StatusLabel`, `EmptyStateView`, `DotIconButton`, `DotActionButton`, `DotMascotHeader`, `MessageBubble`, `ProgressLine`, `ResultCard`, `ApprovalCard`, `ComposerBar`, `DotSheet`. Pass typed state and actions into views; no network calls, disk I/O, parsing or key access in `body`. Reuse existing view primitives before adding wrappers. `NavigationStack`/native toolbar on phone, `NavigationSplitView`/native toolbar and inspector where appropriate on Mac, plus platform sheet/keyboard services at the edge. System-driven live text uses stable identifiers; re-render only the current status/progress view.

### Daemon calls and gaps

Use [the existing iPhone contract](../docs/phone.md#the-iphone-apps-calls). These components do not create API routes or broaden auth:

| Surface | Existing contract and ownership |
| --- | --- |
| Chat list and transcript | `GET /api/threads/view`, `GET /api/threads/stream`, `GET /api/threads/{id}/view`, `GET /api/threads/{id}/stream`; derive loading/stale states from connection and cache, not a presentation API. |
| Working line and explicit Watch | Consume existing chat events; card opening is local presentation. Watch uses the existing permitted `GET /api/runs/{id}/screencast` or `GET /api/screen/live` only via the current viewer and its current rules. Opening a visual card neither starts a new capture nor takes over a device. |
| Activity and permissions | Summary from existing activity data (`GET /api/away` where applicable). Render explicit approval scope from existing APIs; `POST /api/approvals/{id}/decision` keeps existing confirmation, key and payment rules. UI labels aren't authorization; the daemon remains authoritative. |
| Connection identity | Reuse existing paired-phone proof and key handling. New Mac shell binding and feature parity belong to the book's architecture; **not** a new pairing or token route here. |
| Styling and copy | **No daemon call**: theme, spacing, motion, component layout and localization are presentation. Missing server fields for a safe summary remain a gap for the relevant chapter; show a generic safe status rather than interpreting raw tool text as UI copy. |

## What leaves, and acceptance

Leave behind duplicate visual navigation, raw commands in chat, full-width walls of settings switches, bespoke glass blur, cryptic status names, and repeated empty-state onboarding. Keep approvals, current YoLo, payment safeguards, Stop, recovery, accessible themes, debug details when needed, and both chat and work history. Don't remove web screens until the Mac replacement proves parity; this note adds no product code and changes no defaults.

Acceptance: iPhone and Mac screenshots of all states in light/dark, Turkish long labels, largest supported text, high contrast, Reduce Transparency and Reduce Motion. Use VoiceOver and keyboard-only Mac to open/dismiss a row, sheet, and menu with focus restored. Reopen offline from cache, resume without a draft or scroll jump, and confirm the same pending approval and Stop behavior. Measure native scroll/rendering with a long chat and three working rows; require no idle animation or duplicate fetches from presentation. Begin with the shared opaque row, status and empty states, then wire those into native shells; add selective glass only after content, contrast and focus are right.
