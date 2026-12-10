# Design reference 2026-12-10: a one-agent personal assistant iPhone app

Source: 17 iPhone screenshots (IMG_4218 to IMG_4234) taken by the owner. All UI text is Turkish.
Quoted strings are exact, with an English gloss in brackets.

## 1. What the app is

- A consumer personal-agent app built around one named agent with a mascot avatar. The agent
  is named "the agent" (user-chosen name; editable). The mascot is a soft, furry, beige plush
  creature with a hood, two dot eyes, pink cheeks and a small smile, rendered photo-realistically
  on a black circle.
- Brand: the only visible brand mark is the word "the reference app" plus a small logo in the menu bar of the
  agent's cloud desktop preview (IMG_4232). The app is very likely "the reference app". The mascot art, the
  name "the agent", "the reference app", its logo and its illustrations are its own: do not copy brand, logo,
  name, mascot or exact art. Copy only the interaction patterns and the level of simplicity.
- Not part of the app: the "T3" pill and spinner in the Dynamic Island, and the record dot in
  IMG_4218/4219, are other apps' live activities / screen recording.
- Phone UI is light mode; one sheet (IMG_4228) is dark.

## 2. Screens

### Shared chrome on the five main tabs (IMG_4218-4226)
- Top-left: circular button (~44pt, white fill, hairline border, soft shadow) with a two-line
  hamburger icon. Opens the side menu (IMG_4221).
- Top-centre: agent avatar (~80pt circle, black background behind the mascot) with a white
  pill label under it, overlapping the avatar bottom: "the agent". Tapping it opens the agent
  profile (IMG_4230). The avatar floats over content; content scrolls under it with a top blur/fade.
- Top-right: changes per tab. Chat: pill button "Davet Et" [Invite] (sometimes with a small blue
  dot badge at its top-right = something new). Feed: circular "sliders" icon button (feed
  settings). Ideas: nothing. Goals and Library: circular "..." button.
- Bottom: floating tab bar, a wide capsule (white, hairline border, soft shadow) with five
  outline icons, no labels: chat bubble (Ana sohbet), document-with-lines (Akış), light bulb
  (Fikirler), checked square (Hedefler), shapes grid: circle+triangle+circle+square (Kütüphane).
  The selected tab gets a light grey rounded-capsule highlight behind its icon. On the Feed tab the
  bar is translucent over content.
- On the chat tab the composer sits directly above the tab bar.

### IMG_4218 - Main chat, agent working
- Purpose: the single main conversation with the agent.
- Top: avatar overlay shows a working state: under the avatar, instead of just the name, a grey
  translucent rounded card reads "the agent" (bold) / "Bağlantı kontrol ediliyor" [Checking the
  connection] (regular, grey). This is the live status line: it names what the agent is doing now,
  in plain words, attached to the avatar, not in the transcript.
- Transcript, top to bottom:
  - User message bubble: black fill, white text, right-aligned, large radius (~28pt), wide (about
    80% of width). Content is a long pasted bulleted instruction list (Turkish, with tool names like
    receive_messages, team_activity, wait_for_messages(55), claim_task, ask_question, link_pr).
  - User link card: black bubble with a white rounded-square favicon tile and grey text
    "postoffice.gistsmith.com" (a pasted URL rendered as a compact link chip).
  - Agent message: light grey bubble (#EDEDED-ish), black text, left-aligned, ~28pt radius, text
    ~17pt. Inline code (`whoami`) is shown in a grey monospace font with no background box.
    Text: "Agent Postoffice bağlantısını hazırladım kral. Anahtarını güvenli alana yapıştır; anahtar
    bana görünmeden saklanacak, URL'ye de konmayacak. ..." [I prepared the connection; paste your
    key into the secure area; it will be stored without me seeing it ...].
  - Action card (agent-created, inside the transcript): grey rounded card; left a white rounded
    square tile with a green outline check circle; title "Güvenli kimlik bilgileri depolama"
    [Secure credential storage] (semibold), subtitle "Özel konektör ekle" [Add custom connector]
    (grey). Below a full-width pill button, light grey, text "Eklendi" [Added] in grey = disabled,
    done state. (Before completion this button is the call to action; it was tapped and
    became a disabled "done" label in place.)
  - Typing indicator: small grey pill with three dots (one darker = animating).
- Composer: full-width capsule (~56pt tall, white, hairline border), left "+" icon, placeholder
  "Mesaj Gönder" [Send message] in grey, right microphone icon. No send button visible when empty.
- Tab bar with chat selected.

### IMG_4219 - Main chat, keyboard open, result + scheduled task card
- Same chat, scrolled; the avatar shows only "the agent" (idle).
- Agent bubble after work finished: "Agent Postoffice bağlandı kral 🎉 `whoami` "muse2" döndürdü,
  t3'e ilk cevabı gönderdim ve her dakika `receive_messages` + `team_activity` kontrolü çalışıyor."
  then a blank line and a second paragraph "Bir uyarı: ..." [A warning: the Bearer key was in the
  team announcement text; renew it]. Bold for quoted values ("muse2"). Emoji inline.
- Object card: grey rounded card; left a 3D mailbox illustration (~48pt); title "Agent Postoffice
  dakikalık kontrol" [minute check] semibold; subtitle "Planlanmış görev · Her dakika" [Scheduled
  task · Every minute] grey; right chevron ">". Tap opens the scheduled task. This is how the agent
  shows something it created: a one-line card, not a log.
- Composer focused with cursor; iOS Turkish keyboard below. Tab bar hidden behind keyboard.

### IMG_4220 - Main chat, a long stream of short status messages
- User bubble (black): "Ben sana sürekli böyle izin veremem mi ..." [Can't I give you permission
  once and for all; don't ask again, just do it].
- Agent bubbles, each a short separate grey bubble, one fact each:
  "Haklısın kral, kaydettim. Bundan sonra Dot kodu çalıştırma iznini bir daha sormayacağım, doğrudan
  yapacağım." / "Task 20 teslim edildi kral: Item 3046, patch 17 `in_review`, handoff t3'te.
  Kontroller temiz." / "Task 20 merge edildi. ..." / "Task 21 de merge edildi kral (PR #2261), t3
  done işaretlemiş."
- Centered grey timestamp separator "00:50" (small, ~13pt) between groups of messages.
- Then "Task 22 (Item 3048) teslim edildi kral: ..." and "Task 22 de merge edildi kral (PR #2262)."
- Top: an earlier user bubble partially under the avatar: "Dot ko... ...rmasına izin veriyorum";
  agent "Onayı kaydettim kral, Task 20 devam ediyor." [Saved the approval, Task 20 continues].
- Pattern: the agent posts proactive progress as many tiny bubbles over time; no tool rows,
  no step lists, no spinners in the transcript.

### IMG_4221 - Side menu (drawer)
- Slides in from the left, covering ~80% of the width; the chat screen is pushed right and shown
  as a rounded card at the right edge.
- Top: large bold title "the agent" (~28pt).
- Section header "SEKMELER" [TABS]: small uppercase grey (~13pt, letter-spaced).
  Rows (icon + label, ~17pt, ~56pt tall, no chevrons): "Ana sohbet" [Main chat] (selected: grey
  rounded-rect highlight across the row), "Akış" [Feed], "Fikirler" [Ideas], "Hedefler" [Goals],
  "Kütüphane" [Library]. Same icons as the tab bar.
- Divider. Row "+ in a rounded square" "Alan oluştur" [Create a space].
- Helper text, grey, ~16pt: "Uygulamayı kendine göre uyarla. Yukarıdaki sekmeleri uzun basarak
  yeniden sırala veya önemsediğin herhangi bir şey için yeni bir alan" [Adapt the app to you. Long-press
  the tabs above to reorder, or create a new space for anything you care about] (text truncated).
- Divider. Header "KANALLAR" [CHANNELS]; row with WhatsApp logo "WhatsApp" (the chat is also
  reachable through WhatsApp).
- Divider. Header "YAN SOHBETLER" [SIDE CHATS]; empty state text "Başlatırsan burada görünecek"
  [If you start one it will show here].
- Bottom bar: circular gear button (Settings, opens IMG_4227), a capsule search field "Ara"
  [Search], circular compose (pencil-in-square) button (new side chat).
- Implication: tabs are user-reorderable and user-extendable ("spaces"); there is one main chat
  plus optional side chats.

### IMG_4222 - Feed tab ("Akış")
- Large left-aligned title "Akış" (~34pt, regular/medium weight, black).
- Below: a capsule text field showing the feed's instruction prompt, truncated:
  "İlgi alanlarımla ilgili bir akış oluştur. Tonun net ve doğr…" [Make a feed about my interests.
  Keep the tone clear and direct...]. Tapping opens IMG_4228.
- Feed items (full-width, separated by a hairline divider):
  - Left: a 3D illustrated emoji-like icon (~48pt; e.g. red ladybug/bug for a security story,
    blue speech bubble for a Threads story).
  - Right column: bold headline (~19pt semibold), e.g. "Linux açığı Claude Cowork sandbox'ından
    kaçışı sağladı"; body paragraph (~17pt regular) with inline blue links ("Cyera'nın zincirinde",
    "açıklamaya göre") that point to sources; a large image (rounded ~20pt, full column width).
  - Action row: outline heart (like), chat bubble + "Tartış" [Discuss] (opens a chat about it),
    right side grey relative time "1sa" [1h] and an outline (i) info icon (sources/why shown).
- Top-right sliders button = feed settings.

### IMG_4223 - Ideas tab ("Fikirler")
- Title "Fikirler". A list of agent-proposed things it could do, each with a 3D illustration on the
  left (building, alarm clock, the mascot), bold title as a first-person offer, grey body
  explaining the plan. Examples:
  - "Üç Dot draft PR'ı için güvenli merge sırası çıkarabilirim" [I can work out a safe merge order
    for three Dot draft PRs] + grey details.
  - "13.00'ten 05.00'e kademeli kalkış takvimi kurabilirim" [I can build a gradual wake-up schedule
    from 13:00 to 05:00].
  - "Aynı peluş maskotla yeni 45 saniyelik çocuk bölümü yapabilirim" [I can make a new 45 s kids
    episode with the same plush mascot].
- A second section with its own large title "Finans Yönetimi" [Finance management]:
  "Satın aldığın bir ürünün fiyatı düştüğünde para iadesi almanı sağlayabilirim." [price-drop
  refunds]; next item partly visible "Unuttuğun o rastgele abonelikleri bulup iptal ..." [find and
  cancel forgotten subscriptions].
- Items are separated by hairlines; no buttons visible on items: the whole row is the tap target
  (presumably tapping starts/accepts the idea). Sections = personal ideas first, then catalogue
  categories.

### IMG_4224 - Goals tab ("Hedefler"), top
- Title "Hedefler". Top-right "...".
- Group header: a pale green circle with a green dot, label "Takip" [Tracking] in green, semibold.
  Rows: square outline checkbox (~24pt, rounded 6pt) left; bold title; grey 2-3 line status
  summary written by the agent; right a vertical "⋮" menu.
  - "Rovaniemi Santa Park işi" / "9 days until the December 17 start; black Oxford 43 ordered,
    delivery to check on December 18." (status in English: language mixed)
  - "Agent Postoffice muse2 görevi" / "Görev 22 tamamlandı; PR #2262 merge edildi."
  - "H&M Oxford 43 teslimatı" / "Sipariş onaylandı; 3-6 iş günü içinde Knuutilankangas paket
    otomatına gelecek."
- Full-width hairline divider.
- Group header: pale blue circle + blue dot, "Hedefler" [Goals] in blue.
  - "Sabah 5'te kalkıp spora gitmek" [Wake at 5 and go to the gym] / "Waiting for Şenol's reply on
    when he woke today and how he feels; the 5 a.m. routine isn't established yet."
  - "senold.dev ile iş getiren kitle" [An audience that brings work via senold.dev] / "İlk carousel
    hazır; günlük çalışma 10 Aralık sabahı başlıyor".
- Divider, then "Bir hedef oluştur" [Create a goal] (semibold) and category rows (continued in
  IMG_4225).
- Pattern: two kinds of tracked items (short-lived "tracking" items vs long goals), each with an
  agent-maintained one-line status; the user only ticks or opens.

### IMG_4225 - Goals tab, scrolled to "create"
- Under "Bir hedef oluştur", rows with outline icon left, label, "+" right (grey thin):
  heart "Sağlık" [Health], two people "İlişkiler" [Relationships], "$" "Finans" [Finance], office
  building "Kariyer" [Career], palette "İlgi alanları" [Interests], laptop "Verimlilik"
  [Productivity], concentric circle "Başka bir şey" [Something else].
- Tap "+" presumably starts a goal-setting conversation in that category.

### IMG_4226 - Library tab ("Kütüphane")
- No large title; under the header a two-segment control (capsule, white, hairline border; selected
  segment has light grey fill): "Dosyalar" [Files] (selected), "Medya" [Media].
- One row: grey document icon with "MD" label; filename "Dot-repo-derin-inceleme.md"; grey type
  "MD"; right "⋮" menu. Rest of the screen empty white (no empty-state illustration needed when
  there is content).
- Top-right "...".

### IMG_4227 - Settings sheet ("Ayarlar")
- A full-height sheet sliding up over the app (rounded top corners ~38pt; the screen behind is
  dimmed grey). Header: centered title "Ayarlar" [Settings] (semibold ~17pt), right circular "X"
  close button. Background light grey (#F2F2F7-ish); grouped white cards (radius ~26pt).
- Rows: outline icon (~26pt, black stroke) + label (~17pt) + right chevron; hairline separators
  inset from the label. Exact sections and order:
  1. "Konektörler" [Connectors], "Cihazlar" [Devices], "Cüzdan" [Wallet], "Güvenli kimlik
     bilgileri depolama" [Secure credential storage], "İzinler" [Permissions], "Mesajlaşma
     kanalları" [Messaging channels].
  2. "Bildirimler" [Notifications], "Görünüm" [Appearance], "Tarayıcı" [Browser], "Uygulama kilidi"
     [App lock], "Alarmlar" [Alarms].
  3. "Davet kodunu kullan" [Use invite code].
  4. "Veri kontrolleri" [Data controls] (more may follow below the fold).
- Icons: plug, phone+glasses, wallet, key in circle, raised hand, chat bubble, bell, paintbrush,
  globe, face-scan frame, clock, gift, padlock.
- A blurred "Yüksel..." (likely "Yükselt" [Upgrade]) item is visible above the first card under the
  header, i.e. an upgrade row/card scrolled under the header.
- No toggles on the top level: every row drills in.

### IMG_4228 - Feed instructions sheet (dark)
- A dark (#1C1C1E) rounded card (~32pt radius) at the top of the screen; the feed screen behind
  is pushed down and dimmed.
- Title "Akış talimatları" [Feed instructions] (white, semibold ~20pt). Grey description: "Akışın
  aşağıdaki talimatlarla desteklenir. Bu istemde yaptığın tüm düzenlemeler, akıştaki gelecekteki
  gönderiler için geçerli olacaktır." [Your feed is driven by the instructions below. Any edits to
  this prompt apply to future posts.]
- Divider, then an editable multi-line text area (white text ~17pt): "İlgi alanlarımla ilgili bir
  akış oluştur. Tonun net ve doğrudan olmasını sağla. Hızlıca göz atılabilmesine dikkat et.
  Tıklama tuzaklarından kaçınmaya çalış." [Make a feed about my interests. Clear and direct tone.
  Easy to skim. Avoid clickbait.]
- Below the card: two equal dark capsule buttons side by side: "İptal" [Cancel] (white text),
  "Kaydet" [Save] (grey text = disabled until the text changes).
- Pattern: feature configuration = a plain-language prompt the user edits.

### IMG_4229 - Composer "+" attachment sheet
- A bottom sheet (white, ~40pt radius, inset from screen edges with a margin, floating) over a
  dimmed chat.
- Header row: "Kütüphane" [Library] grey left, "Tümünü gör" [See all] blue right.
- Horizontal strip of square thumbnails (~150pt, rounded ~20pt): first tile is a camera icon on
  light grey (take photo), then recent photos/screenshots.
- White grouped card with two rows: paperclip "Dosya ekle" [Add file]; play-circle "Video ekle"
  [Add video].
- Background chat shows agent bubbles with blue PR links (#2163, #2164, #2171, #2208, #2226,
  #2228, #2220), a ✅ and a sunrise emoji, and centered date-time separators "9.12. 13:26",
  "9.12. 14:00". The agent sends a morning check-in on its own: "Günaydın kral 🌅 Bugün kaçta
  kalktın, kendini nasıl hissediyorsun? ..." [Good morning; when did you wake, how do you feel?].

### IMG_4230 - Agent profile, tab 1: activity (list icon)
- Full-screen page (presented modally). Top-left circular "X" (close), top-right circular share
  icon (box with up arrow).
- Centered large avatar (~110pt) with a small circular white pencil badge at bottom-right (edit
  avatar). Name "the agent" (bold ~24pt). Status: green circle with white lightning bolt + "Bağlandı"
  [Connected].
- Icon-only segmented control (capsule, five segments, selected one has a grey fill): list
  (activity), shield-check (approvals), monitor (computer), dashed clock (schedules), fingerprint
  (identity).
- Section header "Dün" [Yesterday] (semibold ~17pt).
- Activity rows: left a ~48pt grey-purple circle with a white "connected nodes" glyph (same glyph
  for every row = a task/run); bold title = what the task was; grey line = outcome; grey time.
  - "Dot kodu çalıştırma izni kaydetme" / "Dot kodu çalıştırma izni kalıcı olarak kaydedildi" / "11:26pm"
  - "Dot kodu çalıştırma onayı" / "Dot kodu çalıştırma onayı kaydedildi" / "11:25pm"
  - "Dot kodunu çalıştırmaya izin ver" / "Onay kaydedildi, dot kodu çalıştırılmak üzere kuyruğa
    alındı" / "10:48pm"
  - "Postoffice mesajlarını tara" / "Postoffice mesajları tarandı, anahtar sızmadı" / "10:21pm"
  - "Agent Postoffice bağlantısını hazırlama" / "Agent Postoffice bağlantısı için hazırlık
    tamamlandı" / "10:19pm"
  - "Postoffice mailini işle" / "Postoffice setup interrupted before mail processing" / "10:19pm",
    with a small red dot at the right = failed/needs attention.
  - "Postoffice e-postasını işle" / "Güncelledi: Şenol'un @senold.dev notu" / "10:17pm"
  - "Sade görsel tasarımı kaydet" / "Sadeleştirilmiş tasarımı standart olarak kaydetti" (cut off)
- Pattern: every background run is one row: title + one-line result + time. A red dot is the only
  error signal. Step-level detail is not shown here.

### IMG_4231 - Agent profile, tab 2: approvals (shield)
- Header "Onay geçmişi" [Approval history].
- Rows: left a white rounded tile with the service icon (GitHub octocat, or a 2x2 grid glyph for a
  website); bold title = the kind of action; grey description = the specific action; light grey
  meta = decision · relative time.
  - "Bilgileri gistsmith.com ile paylaş" [Share info with gistsmith.com] / "Agent Postoffice gelen
    kutusuna erişim ve yeni postaları okuma" / "Siteye her zaman izin verilir · 3s önce" [Site
    always allowed · 3h ago]
  - "GitHub hesabında bu eylemi gerçekleştirme" [Perform this action on the GitHub account] /
    "GitHub pull request başlığı ve gövdesinin güncellenmesi" / "İzin verildi · 1g önce" [Allowed ·
    1d ago]
  - same title / "GitHub Dot deposunda Item 2963 dosyalarını push et ve PR başlığını güncelle" /
    "İzin verildi · 1g önce"
  - "Bilgileri nodesource.com ile paylaş" / "PR #2171 başlığını ve dosyaları Item 2963 olarak
    güncelleme ve gönderme" / "Siteye her zaman izin verilir · 1g önce"
  - two more GitHub rows ("Dot deposundaki #2171 PR'ını Item 2963 içeriğiyle güncelle", "Dot
    deposundaki daldaki eski item kayıtlarını silmek ve PR başlığını güncell…").
- Decision vocabulary seen: "İzin verildi" [Allowed] (once), "Siteye her zaman izin verilir" [Site
  always allowed] (standing grant).

### IMG_4232 - Agent profile, tab 3: computer (monitor)
- A single rounded card (~16pt radius, light blue desktop wallpaper, thin border) showing a live
  thumbnail of the agent's cloud computer: a menu bar with the brand mark ("the reference app"), a browser
  window with traffic-light dots, the mascot and an empty search bar.
- Bottom-right of the card: a translucent light-blue capsule button "Tarayıcıyı aç" [Open browser]
  with an expand (diagonal arrows) icon. Opens the live browser full screen (to watch or take
  over).
- Rest of the page empty.

### IMG_4233 - Agent profile, tab 4: schedules (dashed clock)
- Rows: icon left (a 3D wall clock for a frequent job, a 3D calendar with a yellow clock badge for
  others), bold title, next run time, grey recurrence.
  - "Agent Postoffice dakikalık kontrol" / "1:52am" / "Her dakika" [Every minute]
  - "Temsilci özelliklerini tanıtma turu" [Agent features tour] / "10:16am" / "Her gün 10:16am"
    [Every day 10:16am]
  - "senold.dev günlük hesap geliştirme" / "10:25am" / "Her gün 10:25am"
  - "H&M Oxford teslimat kontrolü" / "18 Ara Cum, 12:04pm" [Fri 18 Dec] (one-off: no recurrence line)
- No toggles or edit buttons on rows; tap to open.

### IMG_4234 - Agent profile, tab 5: identity (fingerprint)
- Header "the agent" (semibold ~24pt). Full-width light grey capsule button with pencil icon
  "Düzenle" [Edit].
- Two side-by-side cards (~1:0.75 aspect, ~28pt radius), textured gradient backgrounds (mauve
  grain; olive/yellow grain with an abstract curve):
  - "RUH" [SOUL] (bold white ~28pt), subtitle in spaced monospace caps "DİKKATLİ ERİŞİM SAĞLA",
    bottom-left date "12.10.26" (monospace), bottom-right a white heart glyph.
  - "HAFIZA" [MEMORY], subtitle "DİKKATLE ERİŞ", date "12.09.26", white speech-bubble glyph.
- These are the agent's persona/instructions ("soul") and its memory, presented as two
  collectible-looking cards instead of settings forms. Tap opens each.

## 3. Design system

### Colour
- App background: near-white #FAFAFA / #FBFBFB (not cream). Settings sheet background: iOS grouped
  grey (#F2F2F7) with white cards.
- Text: primary black (#000 / #111); secondary grey (~#8A8A8E); tertiary light grey (~#B0B0B5) for
  meta like times and decisions.
- User bubble: solid black with white text. Agent bubble: light grey (~#ECECEC) with black text.
- Accents used sparingly and only semantically: link blue (~#2F6FD6) for links and "Tümünü gör";
  green (~#3BA55C) for "Takip", "Bağlandı" bolt and success checks; blue (~#3B73D9) for "Hedefler"
  group; red dot (~#E5484D) for a failed run; yellow badge on calendar icons.
- Controls: white fill, 1px hairline border (~#E5E5EA), soft wide low-opacity shadow.
- Only dark surface: the instruction editor sheet (#1C1C1E card, #2A2A2C buttons).

### Typography (SF Pro, iOS default; px values are @3x screenshot / 3)
- Page title (Akış, Fikirler, Hedefler): ~34pt, medium/regular, left-aligned.
- Side menu title "the agent": ~28pt bold. Profile name: ~24pt bold.
- Item titles: ~19pt semibold. Body / bubbles / rows: ~17pt regular. Secondary lines: ~16-17pt
  grey. Meta (times, "İzin verildi · 1g önce"): ~16pt light grey. Section headers in menu: ~13pt
  uppercase grey, tracked. Timestamp separators: ~13pt grey centered.
- Inline code: grey monospace, no box. Only the identity cards use monospace as decoration.
- Weights: regular and semibold only (bold for names/titles); no italics.

### Shape and spacing
- Radii: bubbles and cards ~26-28pt; settings group cards ~26pt; sheets ~38-40pt top corners;
  images ~20pt; thumbnails ~20pt; checkboxes ~6pt; circular buttons and capsule controls fully round.
- Side gutter 16-18pt. List rows 56-60pt (single line) and ~100-120pt (title + 2 lines + meta).
  Vertical gap between bubbles ~8pt; between groups ~24pt. Generous whitespace; one column.
- Hairline dividers between list items and between groups; inset separators inside settings cards.

### Icons and illustrations
- UI icons: outline, ~1.75pt stroke, rounded caps, black, ~24-28pt (SF-Symbols-like).
- Content icons (feed, ideas, schedules, cards in chat): soft 3D clay/plastic illustrations
  (ladybug, speech bubble, building, alarm clock, mailbox, price tag, calendar). These give
  warmth; UI chrome itself stays monochrome.
- Third-party marks (WhatsApp, GitHub) shown in their own colours/shape inside white tiles.

### Buttons
- Circular icon buttons (~44pt) for header actions: menu, close, share, settings, compose, more.
- Text capsule buttons: "Davet Et" (white with border), "Düzenle" (full-width light grey), "Eklendi"
  (full-width light grey, disabled grey text), "Tarayıcıyı aç" (translucent tinted, with icon),
  "İptal"/"Kaydet" pair (equal width, dark).
- Disabled = same shape, grey text. No filled brand-colour primary buttons anywhere.

### Lists
- Pattern everywhere: [icon/illustration 48pt] [bold title / grey 1-3 lines / light grey meta]
  [optional ⋮ or chevron or +]. No cards around list items (except chat-embedded cards and settings
  groups); hairline separators.

### Sheets and navigation
- Navigation model: 5-icon floating tab bar (primary), plus a left drawer that mirrors the tabs and
  adds spaces, channels, side chats, settings, search, new chat. The tabs are user-configurable
  ("Alan oluştur", long-press reorder).
- The agent avatar at the top centre is a persistent entry to the agent profile (a modal page with
  its own five-icon segmented control: activity, approvals, computer, schedules, identity).
- Settings = a full-height sheet with close X, grouped drill-down rows.
- Small choices = bottom sheets floating with margins (attachments) or top cards (instructions
  editor) over a dimmed background.

### Composer
- Single capsule: "+" (opens attachment sheet: recent photos strip with camera tile, "Dosya ekle",
  "Video ekle"), placeholder "Mesaj Gönder", mic icon on the right. Sits above the tab bar; when
  typing, the keyboard covers the tab bar.

### How agent work is shown
- Live: a status line under the avatar at the top ("the agent / Bağlantı kontrol ediliyor"), plus a
  three-dot typing pill at the end of the transcript. No tool-call rows, no step lists, no logs
  in the chat.
- Results: plain short agent bubbles, one fact per bubble, sent proactively over time (progress
  reports, morning check-in), separated by time stamps.
- Things the agent creates or needs (a connector to add, a scheduled task) appear as one compact
  card in the chat: illustration/icon, title, subtitle, and either a chevron (open) or one
  full-width button that turns into a disabled done label ("Eklendi").
- History lives outside the chat: profile > activity (one row per run: title, result, time, red
  dot on failure), approvals (what was allowed, where, standing or once), schedules (next run,
  recurrence), computer (live thumbnail + "Tarayıcıyı aç").
- Approvals are given conversationally ("don't ask again") and recorded as standing grants
  ("Siteye her zaman izin verilir").

### Settings structure (exact order, IMG_4227)
1. Konektörler, Cihazlar, Cüzdan, Güvenli kimlik bilgileri depolama, İzinler, Mesajlaşma kanalları
2. Bildirimler, Görünüm, Tarayıcı, Uygulama kilidi, Alarmlar
3. Davet kodunu kullan
4. Veri kontrolleri (list continues below the fold)
Above group 1: a partly hidden upgrade row ("Yüksel...").
Agent persona, memory, schedules, approvals and the computer are NOT in settings; they live in the
agent profile.

## 4. Patterns that make it feel simple and smart

1. One agent with a face and a name at the top of every main screen; tapping the face reaches
   everything about the agent (activity, approvals, computer, schedules, soul/memory).
2. One main chat; side chats are hidden in the drawer with an empty state until used.
3. The chat contains only human-readable sentences. Tool calls, steps and logs are never shown;
   the current action is one short line under the avatar.
4. Progress is pushed as many tiny bubbles, one fact each, with time separators, so the user can
   skim.
5. Created objects (schedules, connectors) appear as one-line cards with a chevron; actions are a
   single full-width button that becomes a grey done label in place.
6. Every list uses the same row: illustration + bold title + grey summary + light meta. Summaries
   are written by the agent in plain language ("9 days until...", "Sipariş onaylandı...").
7. Agent-maintained status replaces forms: goals and tracking items show a status line the agent
   keeps current; the user only ticks a checkbox or opens a "⋮".
8. Configuration is a plain-language prompt (feed instructions) with Cancel/Save, not a set of
   toggles.
9. Proactive surfaces: Feed (curated news with sources, like, "Tartış"), Ideas (first-person offers
   "...yapabilirim" [I can ...]), Goals with category "+" starters. The agent proposes; the user
   picks.
10. Icon-only tab bar and icon-only profile segments: five items each, labels only in the drawer.
11. Settings top level has no toggles: 13 drill-in rows in 4 groups; agent-specific things live on
    the agent, not in settings.
12. Very little text per screen: one title, a handful of rows, generous whitespace; empty states are
    a single grey sentence.
13. Monochrome chrome; colour appears only as meaning (green ok/tracking, blue link/goal, red dot
    failure) and in the 3D illustrations.
14. Standing permissions: one conversational "don't ask again" becomes a recorded grant; the
    approvals tab shows every decision with "İzin verildi" / "Siteye her zaman izin verilir" and time.
15. Errors are quiet: a red dot on the failed run row plus the result line explaining it; no modal
    alerts.
16. User-shapeable app: tabs reorderable by long-press and new "spaces" can be added; external
    channels (WhatsApp) listed as entry points to the same agent.
17. Attachments: one "+" opens recent photos, camera, file, video in a single sheet.
