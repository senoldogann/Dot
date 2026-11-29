import DotEngine
import SwiftUI

/// When the night's self-improvement runs (item 2213), the phone's side of the web's Self-improvement › When it runs:
/// a time of day or Off, kept on the Mac (where it wins over `[harness] step_time`). A row of Models' night's learning
/// section that reads its own route once; a daemon before it shows nothing.
struct NightScheduleRow: View {
    @Environment(AppModel.self) private var model: AppModel
    @State private var schedule: HarnessSchedule?
    @State private var problem: SettingsFailure?
    @State private var busy: Bool = false

    var body: some View {
        Group {
            if let schedule {
                Picker(selection: Binding(get: { schedule.stepTime }, set: { time in Task { await save(time) } })) {
                    Text(String(localized: "Off", comment: "A switch's off state")).tag("off")
                    ForEach(nightTimes(current: schedule.stepTime), id: \.self) { time in Text(verbatim: time).tag(time) }
                } label: {
                    Text(String(localized: "Runs at night", comment: "Models: when the night's self-improvement runs (item 2213)"))
                        .textRole(.body).foregroundStyle(Tone.text)
                }
                .pickerStyle(.menu)
                .padding(.horizontal, Space.groupedGutter).frame(minHeight: Metric.row)
                .disabled(busy)
                .accessibilityIdentifier("models.nightTime")
            }
            if let problem { FailureBanner(failure: problem, macPlace: String(localized: "Settings › Self-improvement", comment: "Where on the Mac: the Self-improvement page"), retry: nil) }
        }
        .task { await load() }
    }

    private func load() async {
        switch await model.read({ api throws(DaemonRequestError) in try await api.harnessSchedule() }) {
        case .loaded(let read): schedule = read
        case .failed(.daemonTooOld), .failed(.unreachable), .loading: schedule = nil
        case .failed(let failure): problem = failure
        }
    }

    private func save(_ time: String) async {
        busy = true
        switch await model.write({ api throws(DaemonRequestError) in try await api.setHarnessStepTime(time) }) {
        case .success(let saved):
            schedule = saved
            problem = nil
        case .failure(let box): problem = box.failure
        }
        busy = false
    }
}
