import DotEngine
import SwiftUI

/// Settings › Skills › From other agents (item 2212), the phone's side of the web's Skills › Found elsewhere: the skills
/// and connected apps of the Mac's other agents (Claude Code, Codex and the like). A skill is added here (Dot copies it
/// into its own skills folder) or taken back; a connected app is added on the Mac alone, as Dot starts it with its
/// command outside the sandbox (the daemon refuses a phone's add, item 678), so the phone lists them and takes back one
/// added. Read once when the page opens and on pull to refresh.
struct SkillsElsewherePage: View {
    @Environment(AppModel.self) private var model: AppModel
    @State private var state: Loadable<FoundElsewhere> = .loading
    @State private var problem: SettingsFailure?
    @State private var busy: Bool = false

    private let macPlace: String = String(localized: "Settings › Skills", comment: "Where on the Mac: learned skills")

    var body: some View {
        SettingsScroll(title: String(localized: "From other AI apps", comment: "Skills: the skills and connected apps of the Mac's other agents (item 2212)")) {
            if let problem { FailureBanner(failure: problem, macPlace: macPlace, retry: nil) }
            LoadedPage(state: state, macPlace: macPlace, retry: { Task { await load() } }) { found in
                GroupedSection(
                    header: String(localized: "Skills", comment: "Settings: learned skills"),
                    footer: found.skills.isEmpty
                        ? String(localized: "No other AI app on your Mac has a skill Dot does not.", comment: "Skills elsewhere: none found")
                        : String(localized: "An added skill is copied into Dot's skills and offered to its tasks from their next look.", comment: "Skills elsewhere: what adding a skill does")
                ) {
                    ForEach(found.skills) { skill in
                        ToggleRow(
                            systemImage: nil, title: skill.name, description: skillWords(skill),
                            isOn: Binding(get: { skill.added || skill.used }, set: { on in Task { await change(skill, added: on) } })
                        )
                        .disabled(busy || skill.used || (!skill.added && skill.refusal != nil))
                        .accessibilityIdentifier("elsewhere.skill")
                    }
                }
                if !found.servers.isEmpty {
                    GroupedSection(
                        header: String(localized: "Connected apps", comment: "Skills elsewhere: the MCP servers of other agents"),
                        footer: String(
                            localized: "A connected app is added on your Mac, as Dot runs its command outside the safe box. One you added can be taken back here.",
                            comment: "Skills elsewhere: why a server is added on the Mac alone")
                    ) {
                        ForEach(found.servers) { server in
                            if server.added {
                                ToggleRow(
                                    systemImage: nil, title: server.name, description: "\(server.agent) · \(server.reaches)",
                                    isOn: Binding(get: { true }, set: { on in if !on { Task { await takeBack(server) } } })
                                )
                                .disabled(busy)
                            } else {
                                ListRow(
                                    systemImage: nil, title: server.name, description: server.refusal ?? "\(server.agent) · \(server.reaches)",
                                    accessory: .detail(server.used ? String(localized: "In Dot", comment: "Skills elsewhere: Dot has it already") : String(localized: "On your Mac", comment: "Skills elsewhere: added on the Mac alone")))
                            }
                        }
                    }
                }
            }
        }
        .task { await load() }
        .refreshable { if !busy { await load() } }
    }

    private func skillWords(_ skill: FoundSkill) -> String {
        if skill.used { return String(localized: "\(skill.agent) · Dot reads it already", comment: "Skills elsewhere: a skill whose folder Dot reads; the argument is the agent") }
        if let refusal = skill.refusal, !skill.added { return refusal }
        return skill.description.isEmpty ? skill.agent : "\(skill.agent) · \(skill.description)"
    }

    private func load() async {
        state = await model.read { api throws(DaemonRequestError) in try await api.skillsElsewhere() }
    }

    private func change(_ skill: FoundSkill, added: Bool) async {
        await write { api throws(DaemonRequestError) in try await api.setSkillElsewhere(agent: skill.agent, name: skill.name, added: added) }
    }

    private func takeBack(_ server: FoundServer) async {
        await write { api throws(DaemonRequestError) in try await api.removeServerElsewhere(agent: server.agent, name: server.name) }
    }

    private func write(_ call: (DaemonAPI) async throws(DaemonRequestError) -> FoundElsewhere) async {
        busy = true
        switch await model.write(call) {
        case .success(let found):
            state = .loaded(found)
            problem = nil
        case .failure(let box): problem = box.failure
        }
        busy = false
    }
}
