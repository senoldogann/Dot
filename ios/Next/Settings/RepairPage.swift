import DotEngine
import SwiftUI

/// Settings › Problems: the book of what Dot found going wrong again and again, and when it looks at its record. Dot
/// only detects; the page changes nothing but the time it last looked.
struct RepairPage: View {
    @Environment(AppModel.self) private var model: AppModel
    @Environment(\.locale) private var locale: Locale
    @State private var state: Loadable<RepairView> = .loading
    @State private var problem: SettingsFailure?
    @State private var busy: Bool = false

    private var macPlace: String {
        String(localized: "Settings › Problems", comment: "Where on the Mac: the Problems page")
    }

    var body: some View {
        SettingsScroll(title: String(localized: "Problems", comment: "Settings: the problems Dot found going wrong again and again")) {
            if let problem { FailureBanner(failure: problem, macPlace: macPlace, retry: nil) }
            LoadedPage(state: state, macPlace: macPlace, retry: { Task { await load() } }) { repair in
                let stillOpen: [RepairProblem] = repair.problems.filter(\.open)
                let earlier: [RepairProblem] = repair.problems.filter { !$0.open }
                overview(repair, openCount: stillOpen.count)
                problemList(stillOpen, header: String(localized: "Open", comment: "Problems: the section of the problems still open"), showsEmpty: true)
                if !earlier.isEmpty {
                    problemList(earlier, header: String(localized: "Earlier", comment: "Problems: the section of the problems no longer open"), showsEmpty: false)
                }
            }
        }
        .task { await load() }
        .refreshable { await load() }
    }

    private func overview(_ repair: RepairView, openCount: Int) -> some View {
        GroupedSection(
            header: String(localized: "Overview", comment: "Problems: when Dot looks at its record and what it found"),
            footer: String(localized: "Dot lists a problem once it has gone wrong \(repair.leastSeen) times.", comment: "Problems: how often something must go wrong to be listed; the argument is the number of times")
        ) {
            ListRow(systemImage: "clock", title: whenWords(repair), description: nil, accessory: .none)
            ListRow(systemImage: "magnifyingglass", title: lastWords(repair), description: nil, accessory: .none)
            ListRow(systemImage: "exclamationmark.circle", title: String(localized: "\(openCount) open", comment: "Problems: how many problems are open"), description: nil, accessory: .none)
            Button { Task { await look() } } label: {
                ListRow(systemImage: "arrow.clockwise", title: String(localized: "Look now", comment: "Problems: looks at the record now"), description: nil, accessory: .none)
            }
            .buttonStyle(RowPressStyle()).disabled(busy)
        }
    }

    private func whenWords(_ repair: RepairView) -> String {
        if repair.time == "off" { return String(localized: "Off", comment: "Problems: Dot does not look at its record each night") }
        return String(localized: "Looks each night at \(repair.time)", comment: "Problems: when Dot looks at its record; the argument is the time")
    }

    private func lastWords(_ repair: RepairView) -> String {
        guard let looked = repair.lookedAt else { return String(localized: "Not looked yet", comment: "Problems: Dot has not looked at its record yet") }
        return String(localized: "Last looked \(ago(looked))", comment: "Problems: when Dot last looked at its record; the argument is how long ago")
    }

    private func problemList(_ problems: [RepairProblem], header: String, showsEmpty: Bool) -> some View {
        GroupedSection(header: header, footer: nil) {
            if showsEmpty && problems.isEmpty {
                ListRow(systemImage: "checkmark.circle", title: String(localized: "Nothing in line", comment: "Problems: no problem is open"),
                        description: String(localized: "Dot has found nothing going wrong again and again.", comment: "Problems: empty list"),
                        accessory: .none)
            }
            ForEach(problems) { problem in
                NavigationRow(systemImage: "exclamationmark.circle", title: problem.title, description: seen(problem), detail: nil) {
                    SettingsScroll(title: String(localized: "Details", comment: "Problems: details of a problem")) {
                        GroupedSection(header: problem.title, footer: nil) {
                            ListRow(systemImage: nil, title: seen(problem), description: problem.note.isEmpty ? nil : problem.note, accessory: .none)
                            ListRow(systemImage: nil, title: String(localized: "First seen \(ago(problem.firstAt))", comment: "Problems: when a problem was first seen; the argument is how long ago"),
                                    description: nil, accessory: .none)
                            ForEach(Array(problem.evidence.enumerated()), id: \.offset) { _, line in
                                Text(verbatim: line).textRole(.body).textSelection(.enabled).padding(Space.groupedGutter)
                            }
                        }
                    }
                }
            }
        }
    }

    private func seen(_ problem: RepairProblem) -> String {
        String(localized: "Seen \(problem.count) times · last \(ago(problem.lastAt))", comment: "Problems: how often a problem was seen and when last; the arguments are the count and how long ago")
    }

    private func ago(_ seconds: Double) -> String {
        Date(timeIntervalSince1970: seconds).formatted(.relative(presentation: .named).locale(locale))
    }

    private func load() async {
        let latest: Loadable<RepairView> = await model.read { api throws(DaemonRequestError) in try await api.repair() }
        switch latest {
        case .loaded:
            state = latest
            problem = nil
        case .failed(let failure):
            if state.value == nil { state = latest } else { problem = failure }
        case .loading: break
        }
    }

    private func look() async {
        guard !busy else { return }
        busy = true
        defer { busy = false }
        switch await model.write({ api throws(DaemonRequestError) in try await api.repairLook() }) {
        case .success(let latest):
            state = .loaded(latest)
            problem = nil
        case .failure(let box):
            problem = box.failure
        }
    }
}
