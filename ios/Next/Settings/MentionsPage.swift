import DotEngine
import SwiftUI

/// Settings › Your posts (item 2144), the phone's side of the web's Settings › Channels › Your posts: a post or comment
/// the owner writes on X or LinkedIn from their own account with the trigger becomes a task in a chat "From X" or
/// "From LinkedIn". The phone switches it, changes the trigger and how often Dot looks, and checks now; the accounts are
/// shown, never edited: they name whose posts run as the owner's words, so the Mac alone sets them (the daemon refuses a
/// phone's change).
struct MentionsPage: View {
    @Environment(AppModel.self) private var model: AppModel
    @State private var state: Loadable<MentionsView> = .loading
    @State private var trigger: String = ""
    @State private var minutes: Int = 5
    @State private var problem: SettingsFailure?
    @State private var told: String?
    @State private var busy: Bool = false

    private let macPlace: String = String(localized: "Settings › Channels", comment: "Where on the Mac: the Channels page")

    var body: some View {
        SettingsScroll(title: String(localized: "Your posts", comment: "Settings row: the owner's posts on X and LinkedIn as tasks")) {
            LoadedPage(state: state, macPlace: macPlace, retry: { Task { await load() } }) { view in
                content(view)
            }
        }
        .refreshable { await load() }
        .task { await load() }
    }

    @ViewBuilder private func content(_ view: MentionsView) -> some View {
        if let problem {
            FailureBanner(failure: problem, macPlace: macPlace, retry: nil)
        }
        if let told {
            Notice(tone: .info, message: told, dismiss: { self.told = nil })
        }
        GroupedSection(
            header: nil,
            footer: String(
                localized: "Every few minutes Dot reads your own profile in its browser on your Mac, where you are signed in, for posts of yours with the trigger. No model runs until one is new.",
                comment: "Your posts: how the looks work")
        ) {
            ToggleRow(
                systemImage: "text.bubble",
                title: String(localized: "Take my posts as tasks", comment: "Your posts: the switch"),
                description: nil,
                isOn: Binding(get: { view.settings.enabled }, set: { on in Task { await save(view, enabled: on) } }),
                experimental: true
            )
            .disabled(busy)
            .accessibilityIdentifier("mentions.switch")
        }
        GroupedSection(
            header: String(localized: "Your accounts", comment: "Your posts section: the owner's handles"),
            footer: String(localized: "Your accounts are set on your Mac: what they post with the trigger runs as your own words.", comment: "Your posts: why the handles are read-only here")
        ) {
            ListRow(systemImage: nil, title: "X", description: nil, accessory: .detail(view.settings.xHandle.isEmpty ? notSet : "@\(view.settings.xHandle)"))
            ListRow(systemImage: nil, title: "LinkedIn", description: nil, accessory: .detail(view.settings.linkedinHandle.isEmpty ? notSet : view.settings.linkedinHandle))
        }
        GroupedSection(
            header: String(localized: "Trigger", comment: "Your posts section: the word a post must hold"),
            footer: String(localized: "Only your own posts and comments with this word become tasks. What anyone else writes never does, even when it names Dot.", comment: "Your posts: what the trigger does")
        ) {
            TextField(String(localized: "Trigger", comment: "Your posts section: the word a post must hold"), text: $trigger)
                .textRole(.body).autocorrectionDisabled().textInputAutocapitalization(.never)
                .padding(.horizontal, Space.groupedGutter).frame(minHeight: Metric.row)
                .submitLabel(.done)
                .onSubmit { Task { await save(view, enabled: view.settings.enabled) } }
                .accessibilityIdentifier("mentions.trigger")
            Stepper(value: $minutes, in: 2...120, step: 1) {
                Text(String(localized: "Look every \(minutes) minutes", comment: "Your posts: how often Dot looks; the number is minutes"))
                    .textRole(.body).foregroundStyle(Tone.text)
            } onEditingChanged: { editing in
                if !editing { Task { await save(view, enabled: view.settings.enabled) } }
            }
            .padding(.horizontal, Space.groupedGutter).frame(minHeight: Metric.row)
        }
        GroupedSection(header: String(localized: "Looks", comment: "Your posts section: how each platform's looks go"), footer: nil) {
            ForEach(view.platforms) { platform in
                ListRow(systemImage: nil, title: platform.platform == "x" ? "X" : "LinkedIn", description: lookWords(platform), accessory: .none)
            }
            Button {
                Task { await check() }
            } label: {
                ListRow(systemImage: "arrow.clockwise", title: String(localized: "Check now", comment: "Your posts: looks at once"), description: nil, accessory: .none)
            }
            .buttonStyle(RowPressStyle())
            .disabled(busy || !view.settings.enabled)
            .accessibilityIdentifier("mentions.check")
        }
        if !view.picked.isEmpty {
            GroupedSection(header: String(localized: "Posts taken", comment: "Your posts section: the posts that became tasks"), footer: String(localized: "Each post is taken once.", comment: "Your posts: a post is never run twice")) {
                ForEach(view.picked.prefix(10)) { picked in
                    ListRow(
                        systemImage: picked.platform == "x" ? "x.square" : "person.crop.square",
                        title: picked.text,
                        description: picked.error ?? Date(timeIntervalSince1970: picked.at).formatted(date: .abbreviated, time: .shortened),
                        accessory: .none)
                }
            }
        }
    }

    private var notSet: String { String(localized: "Not set", comment: "Your posts: no handle given for a platform") }

    private func lookWords(_ platform: MentionPlatform) -> String {
        if platform.handle.isEmpty { return String(localized: "No account given: not looked at.", comment: "Your posts: a platform with no handle") }
        if let error = platform.error { return error }
        guard let looked = platform.lookedAt else { return String(localized: "Not looked at yet.", comment: "Your posts: a platform not looked at yet") }
        let time: String = Date(timeIntervalSince1970: looked).formatted(date: .omitted, time: .shortened)
        return String(localized: "Looked at \(time): \(platform.last)", comment: "Your posts: when a platform was looked at and what it came to (the daemon's words)")
    }

    private func load() async {
        let read: Loadable<MentionsView> = await model.read { api throws(DaemonRequestError) in try await api.mentions() }
        if case .loaded(let view) = read { fill(view) }
        state = read
    }

    private func fill(_ view: MentionsView) {
        trigger = view.settings.trigger
        minutes = view.settings.minutes
    }

    /// Writes the switch, the trigger and the minutes; the accounts are sent as the Mac keeps them.
    private func save(_ view: MentionsView, enabled: Bool) async {
        busy = true
        problem = nil
        let wanted: MentionSettings = MentionSettings(
            enabled: enabled, xHandle: view.settings.xHandle, linkedinHandle: view.settings.linkedinHandle, trigger: trigger, minutes: minutes)
        switch await model.write({ api throws(DaemonRequestError) in try await api.setMentions(wanted) }) {
        case .success(let next):
            fill(next)
            state = .loaded(next)
        case .failure(let box):
            problem = box.failure
            fill(view)
        }
        busy = false
    }

    private func check() async {
        busy = true
        problem = nil
        switch await model.write({ api throws(DaemonRequestError) in try await api.checkMentions() }) {
        case .success(let result):
            state = .loaded(result.view)
            let posted: Int = result.outcomes.reduce(0) { $0 + $1.posted }
            told =
                result.outcomes.first(where: { $0.error != nil })?.error
                ?? (posted == 0
                    ? String(localized: "Nothing new with the trigger.", comment: "Your posts: Check now found nothing new")
                    : String(localized: "\(posted) new posts became tasks.", comment: "Your posts: Check now posted tasks; the number is how many"))
        case .failure(let box):
            problem = box.failure
        }
        busy = false
    }
}
