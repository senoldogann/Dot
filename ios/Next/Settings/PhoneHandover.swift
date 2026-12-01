import DotEngine
import LocalAuthentication
import SwiftUI

// MARK: Handing this iPhone over to a task (item 2334)

/// Face ID alone, with no passcode to fall back on: WebDriverAgent, which drives this phone for a task, can tap a
/// passcode's keys but can never give a face. Allow and a rule that hands the phone over unasked both wait for it.
@MainActor
func confirmWithFace(reason: String) async throws {
    let context: LAContext = LAContext()
    context.localizedFallbackTitle = ""
    _ = try await context.evaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, localizedReason: reason)
}

/// The question of a task that asks for this phone: which chat, how long, whether it read outside content, and Allow
/// after Face ID or Deny. The daemon takes the answer only from this phone's own key.
struct PhoneTakeSheet: View {
    let asked: PhoneAsked
    let answered: () -> Void
    @Environment(AppModel.self) private var model: AppModel
    @State private var problem: SettingsFailure?
    @State private var faceProblem: String?
    @State private var busy: Bool = false

    var body: some View {
        NavigationStack {
            SettingsScroll(title: String(localized: "Let Dot use this iPhone?", comment: "Handover sheet: its title")) {
                if let problem { FailureBanner(failure: problem, macPlace: "", retry: nil) }
                GroupedSection(
                    header: String(localized: "A task asks for this iPhone", comment: "Handover sheet: what asks"),
                    footer: String(
                        localized: "Dot taps, types and opens apps for the task. It never opens your password managers, Wallet, Dot Next, Shortcuts or Settings, and every payment still waits for your yes. Lock the phone or switch apps to take it back.",
                        comment: "Handover sheet: what Dot does with the phone and how to take it back")
                ) {
                    ListRow(systemImage: "bubble.left", title: asked.chat, description: nil, accessory: .none)
                    ListRow(
                        systemImage: "timer", title: String(localized: "For about \(asked.minutes) minutes", comment: "Handover sheet: how long the task holds the phone"),
                        description: nil, accessory: .none)
                    if asked.tainted {
                        ListRow(
                            systemImage: "exclamationmark.triangle",
                            title: String(localized: "This task read web pages or messages others wrote", comment: "Handover sheet: the task read outside content"),
                            description: String(localized: "Allow only if you expected it to use your phone.", comment: "Handover sheet: advice when the task read outside content"),
                            accessory: .none)
                    }
                }
                if let faceProblem { Text(faceProblem).font(.footnote).foregroundStyle(Tone.secondary) }
                Button(String(localized: "Allow", comment: "Handover sheet: hands the phone over after Face ID")) { Task { await answer(true) } }
                    .buttonStyle(PrimaryButtonStyle())
                    .disabled(busy)
                    .accessibilityHint(String(localized: "Asks for Face ID first.", comment: "Handover sheet: Allow asks Face ID"))
                    .accessibilityIdentifier("phoneTake.allow")
                Button(String(localized: "Deny", comment: "Handover sheet: keeps the phone")) { Task { await answer(false) } }
                    .disabled(busy)
                    .accessibilityIdentifier("phoneTake.deny")
            }
        }
    }

    private func answer(_ allow: Bool) async {
        busy = true
        defer { busy = false }
        if allow {
            do {
                try await confirmWithFace(reason: String(localized: "Let Dot use this iPhone for a task.", comment: "Face ID prompt: why the handover asks"))
            } catch {
                if !faceIDCancelled(error) {
                    faceProblem = String(localized: "Face ID is needed to allow it; the passcode is not taken here.", comment: "Handover sheet: Face ID failed or is off")
                }
                return
            }
        }
        switch await model.write({ api throws(DaemonRequestError) in try await api.answerPhoneLease(asked.askId, allow: allow) }) {
        case .success(let lease):
            model.phoneLease = lease
            answered()
        case .failure(let box):
            problem = box.failure
        }
    }
}

/// This Mac's page: how a task comes to hold this iPhone, which task holds it now, and Take back.
struct PhoneHandoverSection: View {
    @Environment(AppModel.self) private var model: AppModel
    @State private var problem: SettingsFailure?
    @State private var busy: Bool = false

    var body: some View {
        if let lease = model.phoneLease, lease.enabled, let take = lease.take {
            GroupedSection(
                header: String(localized: "Dot on this iPhone", comment: "This Mac section: the phone's handover"),
                footer: String(
                    localized: "A task reads or drives this iPhone only once you hand it over, and gives it back when it ends or when you lock the phone or switch apps.",
                    comment: "This Mac: footer under the handover")
            ) {
                Picker(
                    String(localized: "Hand it over", comment: "This Mac: how a task comes to hold the phone"),
                    selection: Binding(get: { take }, set: { rule in Task { await set(rule) } })
                ) {
                    Text(String(localized: "Ask me each time", comment: "Handover rule: ask")).tag(PhoneTakeRule.ask)
                    Text(String(localized: "Allow while charging and idle", comment: "Handover rule: idle_then_ask")).tag(PhoneTakeRule.idleThenAsk)
                    Text(String(localized: "Only while charging and idle, never ask", comment: "Handover rule: idle_only")).tag(PhoneTakeRule.idleOnly)
                }
                .disabled(busy)
                .accessibilityIdentifier("phoneTake.rule")
                if let held = lease.held {
                    Button { Task { await takeBack() } } label: {
                        ListRow(
                            systemImage: "hand.raised", title: String(localized: "Take back", comment: "This Mac: ends the task's hold of the phone"),
                            description: String(localized: "A task holds this iPhone for \(max(1, held.leftS / 60)) more minutes.", comment: "This Mac: how long the task still holds the phone"),
                            accessory: .none)
                    }
                    .buttonStyle(RowPressStyle())
                    .disabled(busy)
                }
            }
            if let problem { FailureBanner(failure: problem, macPlace: "", retry: nil) }
        }
    }

    private func set(_ rule: PhoneTakeRule) async {
        busy = true
        defer { busy = false }
        if rule != .ask {
            do {
                try await confirmWithFace(reason: String(localized: "Let tasks take this iPhone unasked while it charges and nobody uses it.", comment: "Face ID prompt: why changing the handover rule asks"))
            } catch {
                return
            }
        }
        switch await model.write({ api throws(DaemonRequestError) in try await api.setPhoneTake(rule) }) {
        case .success(let lease): model.phoneLease = lease
        case .failure(let box): problem = box.failure
        }
    }

    private func takeBack() async {
        busy = true
        defer { busy = false }
        switch await model.write({ api throws(DaemonRequestError) in try await api.takePhoneBack() }) {
        case .success(let lease): model.phoneLease = lease
        case .failure(let box): problem = box.failure
        }
    }
}
