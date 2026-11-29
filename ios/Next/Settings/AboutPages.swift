import DotEngine
import SwiftUI

/// The words of a stage of Dot's work, as the web's Speed page names them.
func speedStageWords(_ stage: String) -> String {
    switch stage {
    case "start": String(localized: "Start of a task", comment: "Speed: the stage from a message to the first step")
    case "start_read": String(localized: "Reads at the start", comment: "Speed: what a task reads before its first step")
    case "gap": String(localized: "Between steps", comment: "Speed: the time between two steps")
    case "gap_daemon": String(localized: "Dot's own work between steps", comment: "Speed: the daemon's share of the time between steps")
    case "model": String(localized: "Model answers", comment: "Speed: the model's answer to a step")
    case "first_token": String(localized: "First word of an answer", comment: "Speed: the time to a model's first token")
    case "tool": String(localized: "Actions", comment: "Speed: the tools a step ran")
    default: stage
    }
}

/// Settings › Maintenance › Speed (item 2214), the phone's side of the web's Settings › Speed: how long each stage of
/// Dot's work took over the last day or week, read from the run history (median, 95th percentile, and how many took
/// over three seconds). Read only; read when the page opens, on pull to refresh and when the window changes.
struct SpeedPage: View {
    @Environment(AppModel.self) private var model: AppModel
    @State private var window: String = "24h"
    @State private var state: Loadable<SpeedTable> = .loading

    private let macPlace: String = String(localized: "Settings › Speed", comment: "Where on the Mac: the Speed page")

    var body: some View {
        SettingsScroll(title: String(localized: "Speed", comment: "Settings: how long Dot's work takes (item 2214)")) {
            Picker(String(localized: "Window", comment: "Speed: the time window"), selection: $window) {
                Text(String(localized: "Last day", comment: "Speed: the last 24 hours")).tag("24h")
                Text(String(localized: "Last week", comment: "Speed: the last 7 days")).tag("7d")
            }
            .pickerStyle(.segmented)
            .accessibilityIdentifier("speed.window")
            LoadedPage(state: state, macPlace: macPlace, retry: { Task { await load() } }) { table in
                let stages: [String] = table.rows.reduce(into: [String]()) { if !$0.contains($1.stage) { $0.append($1.stage) } }
                if table.rows.isEmpty {
                    ListRow(
                        systemImage: "clock", title: String(localized: "Nothing measured", comment: "Speed: no runs in the window"),
                        description: String(localized: "No task ran in this window.", comment: "Speed: why the table is empty"), accessory: .none)
                }
                ForEach(stages, id: \.self) { stage in
                    GroupedSection(header: speedStageWords(stage), footer: nil) {
                        ForEach(table.rows.filter { $0.stage == stage }) { row in
                            ListRow(systemImage: nil, title: row.name.isEmpty ? speedStageWords(stage) : row.name, description: speedWords(row), accessory: .detail(seconds(row.p50)))
                        }
                    }
                }
                Text(String(localized: "From \(table.runs) tasks. The figure on the right is the median.", comment: "Speed: footnote; the argument is how many tasks were read"))
                    .textRole(.footnote).foregroundStyle(Tone.tertiary)
            }
        }
        .task(id: window) { await load() }
        .refreshable { await load() }
    }

    private func seconds(_ value: Double) -> String { "\(value.formatted(.number.precision(.fractionLength(1)))) s" }

    private func speedWords(_ row: SpeedRow) -> String {
        String(
            localized: "\(row.n) times · nearly all within \(seconds(row.p95)) · \(row.over3s) over 3 s",
            comment: "Speed: a row's figures; the arguments are the count, the 95th percentile and how many took over 3 seconds")
    }

    private func load() async {
        let asked: String = window
        state = await model.read { api throws(DaemonRequestError) in try await api.speed(window: asked) }
    }
}

/// Settings › Maintenance › Open source licences (item 2214), the phone's side of the web's page: the tools Dot uses on
/// the Mac and the Python packages beside the daemon, each with its licence; a row opens its page. Read only, read once.
struct LicencesPage: View {
    @Environment(AppModel.self) private var model: AppModel
    @Environment(\.openURL) private var openURL: OpenURLAction
    @State private var state: Loadable<LicencesView> = .loading

    private let macPlace: String = String(localized: "Settings › Open source licences", comment: "Where on the Mac: the licences page")

    var body: some View {
        SettingsScroll(title: String(localized: "Open source licences", comment: "Settings: the licences of what Dot uses (item 2214)")) {
            LoadedPage(state: state, macPlace: macPlace, retry: { Task { await load() } }) { view in
                GroupedSection(header: String(localized: "Tools", comment: "Licences section: the programs Dot uses"), footer: nil) {
                    ForEach(view.tools) { tool in row(tool.name, detail: tool.licence, description: tool.does, url: tool.url) }
                }
                GroupedSection(header: String(localized: "Python packages", comment: "Licences section: the daemon's packages"), footer: nil) {
                    ForEach(view.packages) { package in row("\(package.name) \(package.version)", detail: package.licence, description: nil, url: package.url) }
                }
            }
        }
        .task { await load() }
        .refreshable { await load() }
    }

    @ViewBuilder private func row(_ title: String, detail: String, description: String?, url: String) -> some View {
        if let link = URL(string: url), link.scheme == "https" {
            Button { openURL(link) } label: {
                ListRow(systemImage: nil, title: title, description: description, accessory: .detailAndChevron(detail))
            }
            .buttonStyle(RowPressStyle())
        } else {
            ListRow(systemImage: nil, title: title, description: description, accessory: .detail(detail))
        }
    }

    private func load() async {
        state = await model.read { api throws(DaemonRequestError) in try await api.licences() }
    }
}
