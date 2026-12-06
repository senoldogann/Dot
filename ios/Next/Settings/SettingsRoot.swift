import DotEngine
import SwiftUI

/// The one settings sheet (PLAN §27), opened from the owner's initials on the home: grouped cards in the order of the
/// owner's reference, the native pages inside: every setting of the Mac's, shown read only where the daemon refuses a
/// phone's key (owner's decision 2026-11-29, items 2205-2214, which replaced §26). A search with synonyms finds any page.
struct SettingsSheet: View {
    @Environment(AppModel.self) private var model: AppModel
    @State private var path: [SettingsPage]
    @State private var query: String
    @State private var failsafe: Loadable<FailsafeState> = .loading
    @State private var stopProblem: SettingsFailure?
    @State private var releasing: Bool = false
    @State private var owner: String = ""
    /// Why the owner's name could not be read (the card then says "You").
    @State private var ownerProblem: SettingsFailure?
    @State private var connectApps: ConnectAppsOpening
    /// How many notes about the owner wait for them to say whether they are right (item 2297), shown on Memory's row;
    /// 0 until read, and while the read fails (the Memory page says why).
    @State private var toCheck: Int = 0

    let start: SettingsStart
    let close: () -> Void

    init(start: SettingsStart, close: @escaping () -> Void) {
        self.start = start
        self.close = close
        _path = State(initialValue: start.path)
        _query = State(initialValue: start.query)
        _connectApps = State(initialValue: start.connectApps)
    }

    var body: some View {
        NavigationStack(path: $path) {
            Group {
                if query.trimmingCharacters(in: .whitespaces).isEmpty { root } else { results }
            }
            .navigationDestination(for: SettingsPage.self) { page in SettingsDestination(page: page, start: start) }
            .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: String(localized: "Search settings", comment: "Settings: the search field's placeholder"))
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(String(localized: "Close", comment: "Sheet toolbar: closes an inspector sheet"), systemImage: "xmark", role: .close, action: close)
                        .accessibilityIdentifier("settings.close")
                }
            }
        }
        .task { failsafe = await model.read { api throws(DaemonRequestError) in try await api.failsafe() } }
        .task { await readOwner() }
        .task { await readToCheck() }
        .onChange(of: path) { if path.isEmpty { Task { await readToCheck() } } }
        .sheet(isPresented: Binding(get: { connectApps != .closed }, set: { if !$0 { connectApps = .closed } })) {
            ConnectAppsSheet(opensDetail: connectApps.detail)
        }
    }

    private func readToCheck() async {
        if case .loaded(let page) = await model.read({ api throws(DaemonRequestError) in try await api.memories(limit: 1, offset: 0, order: .changed) }) {
            toCheck = page.toCheck ?? 0
        }
    }

    private func readOwner() async {
        switch await model.read({ api throws(DaemonRequestError) in try await api.assistant() }) {
        case .loaded(let assistant):
            owner = assistant.owner
            ownerProblem = nil
        case .failed(let failure): ownerProblem = failure
        case .loading: break
        }
    }

    // MARK: The root list

    /// The one settings sheet of the owner's initials (PLAN §27): the owner and what the work uses, Connect apps, the
    /// bot's own settings, the phone's preferences, the system, and a footnote that the rest is on the Mac.
    private var root: some View {
        SettingsScroll(title: String(localized: "Settings", comment: "Title of the settings tab")) {
            if let ownerProblem {
                FailureBanner(failure: ownerProblem, macPlace: String(localized: "Settings › General", comment: "Where on the Mac: the General page"), retry: { Task { await readOwner() } })
            }
            GroupedSection(header: nil, footer: nil) {
                PageRow(page: .profile, systemImage: "person.crop.circle", title: owner.isEmpty ? String(localized: "You", comment: "Settings: the owner's card before their name is read") : owner, description: model.macName, detail: nil)
                    .accessibilityIdentifier("settings.profile")
                // Access holds Permissions, Memory, the vault, the plugins, this Mac and the browser (item 2649): the
                // notes about the owner that wait for a look are counted here, as Memory's row did.
                PageRow(
                    page: .access, systemImage: "checkmark.shield", title: String(localized: "Access", comment: "Settings: the page of what Dot can reach (item 2623)"),
                    description: String(localized: "What Dot can reach on your Mac and iPhone", comment: "Access: the line under its title"),
                    detail: toCheck == 0 ? nil : String(localized: "\(toCheck) to check", comment: "Settings: notes about the owner saved from a page that wait for them (item 2297)"))
                    .accessibilityIdentifier("settings.access")
                PageRow(page: .usage, systemImage: "chart.bar", title: String(localized: "Usage", comment: "Settings row: the tokens of the last days"), description: nil, detail: nil)
                PageRow(page: .caps, systemImage: "gauge.with.dots.needle.33percent", title: String(localized: "Usage limits and caps", comment: "Settings row: the plan's windows and the caps of what tasks spend"), description: nil, detail: nil)
            }
            GroupedSection(header: nil, footer: nil) {
                Button { connectApps = .list } label: {
                    ListRow(
                        systemImage: "square.grid.2x2", title: String(localized: "Connect apps", comment: "Home: opens the sheet that connects apps"),
                        description: String(localized: "Search plugins", comment: "Settings: the line under Connect apps"), accessory: .chevron)
                }
                .buttonStyle(RowPressStyle())
            }
            GroupedSection(header: String(localized: "Bot", comment: "Settings section: how Dot and the bots work"), footer: nil) {
                PageRow(page: .schedules, systemImage: "clock", title: String(localized: "Scheduled tasks", comment: "Settings row"), description: nil, detail: nil)
                PageRow(page: .skills, systemImage: "book", title: String(localized: "Skills", comment: "Settings: learned skills"), description: nil, detail: nil)
                PageRow(page: .agents, systemImage: "person.2", title: String(localized: "Agents", comment: "Title of the agents list"), description: nil, detail: nil)
                PageRow(page: .mentions, systemImage: "text.bubble", title: String(localized: "Your posts", comment: "Settings row: the owner's posts on X and LinkedIn as tasks"), description: String(localized: "Tasks from X and LinkedIn", comment: "Settings: the line under Your posts"), detail: nil)
                PageRow(page: .channels, systemImage: "message", title: String(localized: "Channels", comment: "Settings row: the owner's messaging apps as ways to reach Dot"), description: String(localized: "iMessage and progress messages", comment: "Settings: the line under Channels"), detail: nil)
            }
            GroupedSection(header: nil, footer: nil) {
                PageRow(page: .models, systemImage: "cpu", title: String(localized: "Models", comment: "Settings row"), description: nil, detail: nil)
                PageRow(page: .keys, systemImage: "key", title: String(localized: "AI services", comment: "Settings row: the model providers and their API keys"), description: nil, detail: nil)
                PageRow(page: .webSearch, systemImage: "magnifyingglass", title: String(localized: "Web search", comment: "Settings row: the engines Dot searches the web with"), description: nil, detail: nil)
                PageRow(page: .notifications, systemImage: "bell", title: String(localized: "Notifications", comment: "Settings row"), description: nil, detail: nil)
                PageRow(page: .appearance, systemImage: "paintbrush", title: String(localized: "Appearance", comment: "Settings row"), description: nil, detail: nil)
                PageRow(page: .chat, systemImage: "bubble.left.and.bubble.right", title: String(localized: "Chat", comment: "Settings row: chat preferences"), description: nil, detail: nil)
                PageRow(page: .voice, systemImage: "waveform", title: String(localized: "Voice", comment: "Settings row: voice typing"), description: nil, detail: nil)
                PageRow(page: .general, systemImage: "gearshape", title: String(localized: "General", comment: "Settings row"), description: nil, detail: nil)
            }
            GroupedSection(header: String(localized: "System", comment: "Settings section: health, version"), footer: nil) {
                PageRow(page: .maintenance, systemImage: "arrow.triangle.2.circlepath", title: String(localized: "Maintenance", comment: "Settings row: updates and what happens after a restart"), description: nil, detail: nil)
                PageRow(page: .system, systemImage: "heart.text.square", title: String(localized: "Health and version", comment: "Settings row: the daemon's health, version, emergency stop"), description: nil, detail: nil)
            }
            stopBlock
            Text(String(localized: "More settings are on your Mac.", comment: "Settings: the quiet footnote at the end; what is set up at the computer is done on the Mac"))
                .textRole(.footnote).foregroundStyle(Tone.tertiary)
                .frame(maxWidth: .infinity, alignment: .center)
            #if DEBUG
                GroupedSection(header: String(localized: "Design", comment: "Settings section of debug builds"), footer: String(localized: "Debug builds only.", comment: "Footer of the debug-only design section")) {
                    NavigationRow(systemImage: "square.grid.2x2", title: String(localized: "Gallery", comment: "Settings row of debug builds: the component gallery"), description: nil, detail: nil) {
                        GalleryIndex()
                    }
                }
            #endif
        }
    }

    /// While the Mac's emergency stop holds, what holds and how to release it. The phone does not engage it (owner's
    /// decision 2026-11-25): the Mac's own failsafe does.
    @ViewBuilder private var stopBlock: some View {
        if failsafe.value?.engaged == true {
            VStack(alignment: .leading, spacing: Space.s) {
                Notice(tone: .warn, message: String(localized: "Everything is stopped: no task starts, and schedules wait until you start tasks again.", comment: "Settings: the emergency stop holds"), dismiss: nil)
                Button(String(localized: "Release the stop", comment: "Settings: lets Dot work again after the emergency stop"), systemImage: "play.circle") {
                    Task {
                        releasing = true
                        switch await model.write({ api throws(DaemonRequestError) in try await api.releaseFailsafe() }) {
                        case .success(let state): failsafe = .loaded(state)
                        case .failure(let box): stopProblem = box.failure
                        }
                        releasing = false
                    }
                }
                .buttonStyle(SecondaryButtonStyle())
                .disabled(releasing)
            }
        }
        if let stopProblem {
            FailureBanner(failure: stopProblem, macPlace: String(localized: "Settings › System", comment: "Where on the Mac: the System page"), retry: nil)
        }
    }

    /// The row that opens Connect apps (item 1862, PLAN §27, which overrides §26's cut of Connectors), until the settings
    /// sheet of PLAN §27 carries it.
    // MARK: Search

    private var results: some View {
        let index: [(SettingsEntry, SettingsPage)] = settingsIndex()
        let found: [SettingsEntry] = searchSettings(query, in: index.map(\.0))
        return Group {
            if found.isEmpty {
                SearchEmptyState(query: query).background(Tone.ground)
            } else {
                SettingsScroll(title: String(localized: "Settings", comment: "Title of the settings tab")) {
                    GroupedSection(header: nil, footer: nil) {
                        ForEach(found) { entry in
                            if index.first(where: { $0.0.id == entry.id })?.1 == .connectApps {
                                Button { connectApps = .list } label: {
                                    ListRow(systemImage: nil, title: entry.title, description: entry.path.isEmpty ? nil : entry.path, accessory: .chevron)
                                }
                                .buttonStyle(RowPressStyle())
                            } else if let page = index.first(where: { $0.0.id == entry.id })?.1 {
                                // A page Access holds opens over Access (item 2649), where its row stands.
                                Button { path = settingsTrail(page) } label: {
                                    ListRow(systemImage: nil, title: entry.title, description: entry.path.isEmpty ? nil : entry.path, accessory: .chevron)
                                }
                                .buttonStyle(RowPressStyle())
                            }
                        }
                    }
                }
            }
        }
    }

}

/// The page of a Settings row, wherever a stack opens it (the settings sheet, a bot's profile).
struct SettingsDestination: View {
    let page: SettingsPage
    let start: SettingsStart

    var body: some View {
        switch page {
        case .access: AccessPage()
        case .mac: MacPage()
        case .notifications: NotificationsPage()
        case .profile: ProfilePage()
        case .general: GeneralPage()
        case .appearance: AppearancePage()
        case .chat: ChatSettingsPage()
        case .voice: VoicePage()
        case .models: ModelsPage()
        case .caps: CapsPage(triesRaise: start.triesRaise)
        case .schedules: SchedulesPage(editsFirst: start.editsFirstSchedule, scope: .all)
        case .rules: RulesPage()
        case .memory: MemoryPage()
        case .memoryTrash: MemoryTrashPage()
        case .vault: VaultPage()
        case .agents: AgentsHome()
        case .system: SystemPage()
        case .usage: UsagePage()
        case .maintenance: MaintenancePage()
        case .keys: KeysPage()
        case .key(let name): KeyPage(name: name)
        case .mentions: MentionsPage()
        case .channels: ChannelsPage()
        case .webSearch: WebSearchPage()
        case .skills: LearnedSkillsPage()
        case .skillsElsewhere: SkillsElsewherePage()
        case .snapshots: SnapshotsPage()
        case .speed: SpeedPage()
        case .licences: LicencesPage()
        case .connectApps: EmptyView()
        case .plugins: InstalledPluginsPage()
        case .browser: BrowserSettingsPage()
        }
    }
}

/// Where Settings opens: its stack, its search, and (fixtures of debug builds) a sheet or a write made at once.
struct SettingsStart: Equatable, Sendable {
    let path: [SettingsPage]
    let query: String
    let editsFirstSchedule: Bool
    let triesRaise: Bool
    let connectApps: ConnectAppsOpening
}

/// Whether Settings opens with Connect apps shown, and on which service's detail.
enum ConnectAppsOpening: Equatable, Sendable {
    case closed
    case list
    case detail(String)

    var detail: String? {
        if case .detail(let id) = self { return id }
        return nil
    }
}

/// How the link to the Mac stands, in one word.
func transportWord(_ transport: Transport) -> String {
    switch transport {
    case .up: String(localized: "Connected", comment: "Settings: the Mac answers")
    case .connecting: String(localized: "Connecting…", comment: "Settings: the link to the Mac is being opened")
    case .reconnecting: String(localized: "Reconnecting…", comment: "Chat subtitle: the link to the Mac broke and is being opened again")
    case .offline: String(localized: "Offline", comment: "Chat subtitle: the phone has no link")
    case .keyRefused: String(localized: "Key refused", comment: "Settings: the Mac no longer takes this phone's key")
    case .daemonTooOld: String(localized: "Update Dot on your Mac", comment: "Chat subtitle: the Mac runs a Dot too old for this app")
    }
}

/// Every place the search finds, with the page it opens: the native pages, each with synonyms in English (whatever the
/// app's language, as the web's words) and in the app's language.
func settingsIndex() -> [(SettingsEntry, SettingsPage)] {
    // Each entry's path is the group it stands in on the sheet; the unheaded groups have none.
    let agents: String = String(localized: "Bot", comment: "Settings section: how Dot and the bots work")
    // The pages Access holds are found there (item 2649).
    let access: String = String(localized: "Access", comment: "Settings: the page of what Dot can reach (item 2623)")
    let system: String = String(localized: "System", comment: "Settings section: health, version")
    func entry(_ id: String, _ title: String, _ path: String, _ english: String, _ local: String, _ page: SettingsPage) -> (SettingsEntry, SettingsPage) {
        (SettingsEntry(id: id, title: title, path: path, synonyms: [english, local]), page)
    }
    var all: [(SettingsEntry, SettingsPage)] = [
        entry(
            "mac", String(localized: "Dot's computer", comment: "Settings row: the paired Mac Dot works on"), access, "this mac connection tailscale address key pair diagnose network status proof",
            String(localized: "connection tailscale address key pair diagnose network", comment: "Settings search synonyms of This Mac (space separated)"), .mac),
        entry(
            "notifications", String(localized: "Notifications", comment: "Settings row"), "", "push alerts banner needs you done ready",
            String(localized: "push alerts banner", comment: "Settings search synonyms of Notifications (space separated)"), .notifications),
        entry(
            "profile", String(localized: "Profile", comment: "Settings: the owner’s profile page"), "", "name owner assistant paired mac",
            String(localized: "name owner assistant paired mac", comment: "Settings search synonyms of Profile (space separated)"), .profile),
        entry(
            "general", String(localized: "General", comment: "Settings row"), "", "language timestamps clock follow-up queue steer confirmations voice dictation",
            String(localized: "language timestamps clock queue steer confirmations voice dictation", comment: "Settings search synonyms of General (space separated)"), .general),
        entry(
            "appearance", String(localized: "Appearance", comment: "Settings row"), "", "theme dark light mode text size font tool calls zen streaming reading width color palette bubble plain messages",
            String(localized: "theme dark light mode text size font steps zen streaming", comment: "Settings search synonyms of Appearance (space separated)"), .appearance),
        entry(
            "chat", String(localized: "Chat", comment: "Settings row: chat preferences"), "", "haptics vibration reactions follow ups",
            String(localized: "haptics vibration reactions", comment: "Settings search synonyms of Chat (space separated)"), .chat),
        entry(
            "voice", String(localized: "Voice", comment: "Settings row: voice typing"), "", "voice dictation microphone transcribe speech bluetooth airpods carplay",
            String(localized: "voice dictation microphone transcribe speech", comment: "Settings search synonyms of Voice (space separated)"), .voice),
        entry(
            "models", String(localized: "Models", comment: "Settings row"), "", "model llm main review vision fast code review fallback provider context chat size window tokens night learning self-improvement harness",
            String(localized: "model main review vision code review chat size chat space night learning", comment: "Settings search synonyms of Models (space separated)"), .models),
        entry(
            "caps", String(localized: "Usage limits and caps", comment: "Settings row: the plan's windows and the caps of what tasks spend"), "",
            "budget cost spend tokens limit cap plan window", String(localized: "budget cost spend word pieces tokens limit", comment: "Settings search synonyms of the caps (space separated)"), .caps),
        entry(
            "schedules", String(localized: "Scheduled tasks", comment: "Settings row"), agents, "schedules cron repeat morning brief loops automations",
            String(localized: "schedules repeat morning brief", comment: "Settings search synonyms of Scheduled tasks (space separated)"), .schedules),
        entry(
            "rules", String(localized: "Permissions", comment: "Settings row: the approval mode and the rules"), access, "rules permissions approvals policy ask safety allow deny sandbox checker judge typesafe free mode",
            String(localized: "permissions approvals policy ask safety safe box checker free mode", comment: "Settings search synonyms of Rules (space separated)"), .rules),
        entry(
            "memory", String(localized: "Memory", comment: "Settings row"), access, "notes remember lessons search proposals pin trash restore forget about me owner facts",
            String(localized: "notes remember lessons proposals pin trash restore forget about me", comment: "Settings search synonyms of Memory (space separated)"), .memory),
        entry(
            "vault", String(localized: "Vault", comment: "Settings row: Dot's logins, cards and contact details"), access,
            "vault passwords logins cards credit card contacts address keychain sign in",
            String(localized: "passwords logins cards contacts address keychain", comment: "Settings search synonyms of Vault (space separated)"), .vault),
        entry(
            "agents", String(localized: "Agents", comment: "Title of the agents list"), agents, "agent agents helpers chat",
            String(localized: "agent agents bots bots helpers chat", comment: "Settings search synonyms of Agents (space separated)"), .agents),
        entry(
            "system", String(localized: "Health and version", comment: "Settings row: the daemon's health, version, emergency stop"), system,
            "daemon health emergency stop version uptime failsafe", String(localized: "health emergency stop version", comment: "Settings search synonyms of System (space separated)"), .system),
        entry(
            "usage", String(localized: "Usage", comment: "Settings row: the tokens of the last days"), "", "usage tokens days stats",
            String(localized: "usage word pieces tokens days", comment: "Settings search synonyms of Usage (space separated)"), .usage),
        entry(
            "maintenance", String(localized: "Maintenance", comment: "Settings row: updates and what happens after a restart"), system,
            "updates versions resume restart continue claude opencode cli performance battery hangs crashes data desktop app login menu language",
            String(localized: "updates versions resume restart continue performance battery hangs crashes desktop app login language", comment: "Settings search synonyms of Maintenance (space separated)"), .maintenance),
        entry(
            "mentions", String(localized: "Your posts", comment: "Settings row: the owner's posts on X and LinkedIn as tasks"), agents,
            "x twitter linkedin posts mentions trigger social tasks",
            String(localized: "x twitter linkedin posts mentions trigger", comment: "Settings search synonyms of Your posts (space separated)"), .mentions),
        entry(
            "channels", String(localized: "Channels", comment: "Settings row: the owner's messaging apps as ways to reach Dot"), agents,
            "channels imessage messages sms progress check now paired number",
            String(localized: "channels imessage messages progress", comment: "Settings search synonyms of Channels (space separated)"), .channels),
        entry(
            "web-search", String(localized: "Web search", comment: "Settings row: the engines Dot searches the web with"), "",
            "web search engine google duckduckgo brave tavily exa serper searxng order key",
            String(localized: "web search engine order key", comment: "Settings search synonyms of Web search (space separated)"), .webSearch),
        entry(
            "skills", String(localized: "Skills", comment: "Settings: learned skills"), agents, "skills learned versions playbooks how to",
            String(localized: "skills learned versions", comment: "Settings search synonyms of Skills (space separated)"), .skills),
        entry(
            "skills-elsewhere", String(localized: "From other AI apps", comment: "Skills: the skills and connected apps of the Mac's other agents (item 2212)"), agents,
            "skills other agents claude code codex import found elsewhere",
            String(localized: "skills other ai apps import", comment: "Settings search synonyms of From other agents (space separated)"), .skillsElsewhere),
        entry(
            "snapshots", String(localized: "Snapshots", comment: "Settings: capturing a Mac window for a message (item 2213)"), system,
            "snapshots capture screenshot window command double tap shortcut",
            String(localized: "snapshots capture screenshot window shortcut", comment: "Settings search synonyms of Snapshots (space separated)"), .snapshots),
        entry(
            "speed", String(localized: "Speed", comment: "Settings: how long Dot's work takes (item 2214)"), system, "speed slow latency seconds performance stages",
            String(localized: "speed slow seconds", comment: "Settings search synonyms of Speed (space separated)"), .speed),
        entry(
            "licences", String(localized: "Open source licences", comment: "Settings: the licences of what Dot uses (item 2214)"), system,
            "licences licenses open source packages about", String(localized: "licences open source packages", comment: "Settings search synonyms of Open source licences (space separated)"), .licences),
        entry(
            "plugins", String(localized: "Plugins", comment: "Access row: the plugins Dot reads"), access, "plugins installed versions revert remove trash extensions",
            String(localized: "plugins installed versions revert", comment: "Settings search synonyms of Plugins (space separated)"), .plugins),
        entry(
            "browser", String(localized: "Browser", comment: "Access row: the Chrome Dot works in"), access, "browser chrome profile sign in headless window pages site data",
            String(localized: "browser chrome profile sign in", comment: "Settings search synonyms of Browser (space separated)"), .browser),
        entry(
            "connect-apps", String(localized: "Connect apps", comment: "Title of the Connect apps sheet"), "", "connectors connect apps services mcp accounts google github slack notion plugins",
            String(localized: "connectors apps services accounts", comment: "Settings search synonyms of Connect apps (space separated)"), .connectApps),
        // Access is an overview of the other pages (item 2623): listed last, so a word such as "passwords" finds
        // the page that holds them first, and Access after it.
        entry(
            "access", String(localized: "Access", comment: "Settings: the page of what Dot can reach (item 2623)"), "",
            "access permissions connect contacts calendar reminders location mail passwords devices browser plugins",
            String(localized: "permissions connect contacts calendar reminders location", comment: "Settings search synonyms of Access (space separated)"), .access),
    ]
    all.append(keysIndexEntry())
    return all
}
