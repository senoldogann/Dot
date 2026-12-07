import DotEngine
import SwiftUI

/// "Mac at a glance" (item 2834), the last section of This chat: the paired Mac's processor load, memory and disk as
/// three quiet rows, each a label, a thin rounded bar and its value at the right (the web panel's own, owner's ask of
/// 2026-12-07). The bar's fill is the text ink at reduced opacity over a faint track, so every theme has it.
///
/// The numbers are read from `GET /api/system/stats` every five seconds, and only while someone can see them: the rows
/// exist only while the section is open and the sheet is up, and the reading runs in a task of the rows' own, which the
/// view's disappearing (the section folded, the sheet closed, a helper's chat pushed over it) and the app leaving the
/// foreground both end. No read is made in the background and none for a section that is folded.
@MainActor @Observable
final class MacStatsWatcher {
    /// The last reading, kept while a later one fails (the rows say so under them).
    private(set) var stats: MacStats?
    private(set) var failed: Bool = false

    /// How long the rows wait between two reads.
    static let interval: Duration = .seconds(5)

    /// Read now, then every `interval`, until the task that runs this is cancelled.
    func poll(read: @MainActor () async -> Loadable<MacStats>) async {
        while !Task.isCancelled {
            switch await read() {
            case .loaded(let reading):
                stats = reading
                failed = false
            case .failed:
                failed = true
            case .loading:
                break
            }
            do {
                try await Task.sleep(for: Self.interval)
            } catch {
                return
            }
        }
    }
}

/// The three rows, on the three columns of one grid so that the bars start and end in line.
struct MacStatsRows: View {
    @Environment(AppModel.self) private var model: AppModel
    @Environment(\.locale) private var locale: Locale
    @Environment(\.scenePhase) private var scenePhase: ScenePhase
    @State private var watcher: MacStatsWatcher = MacStatsWatcher()

    /// The words of a value, each key written once: "42% in use", "67.7 GB free", "16.0 GB in all".
    private static func inUse(_ figure: String) -> String {
        String(localized: "\(figure) in use", comment: "Mac at a glance: how much of the processor or the memory is in use; the argument is a percent or a size")
    }

    private static func free(_ size: String) -> String {
        String(localized: "\(size) free", comment: "Mac at a glance: the free space of the disk; the argument is a size")
    }

    private static func inAll(_ size: String) -> String {
        String(localized: "\(size) in all", comment: "Mac at a glance, VoiceOver: the whole memory or disk after what is in use or free; the argument is a size")
    }

    var body: some View {
        let rows: MacStatFigures? = watcher.stats.map { MacStatFigures($0, locale: locale) }
        VStack(alignment: .leading, spacing: 0) {
            Grid(alignment: .leading, horizontalSpacing: Space.s, verticalSpacing: 0) {
                MacStatRow(
                    name: String(localized: "CPU", comment: "Mac at a glance: the Mac's processor load"),
                    ratio: rows?.cpuRatio, value: rows?.cpuPercent,
                    spoken: rows.map { Self.inUse($0.cpuPercent) })
                MacStatRow(
                    name: String(localized: "macStats.memory", defaultValue: "Memory", comment: "Mac at a glance: the Mac's memory in use"),
                    ratio: rows?.memoryRatio,
                    value: rows.map { "\($0.memoryUsed) / \($0.memoryTotal)" },
                    spoken: rows.map { "\(Self.inUse($0.memoryUsed)), \(Self.inAll($0.memoryTotal))" })
                MacStatRow(
                    name: String(localized: "macStats.disk", defaultValue: "Disk", comment: "Mac at a glance: the disk Dot's home is on"),
                    ratio: rows?.diskRatio,
                    value: rows.map { Self.free($0.diskFree) },
                    spoken: rows.map { "\(Self.free($0.diskFree)), \(Self.inAll($0.diskTotal))" })
            }
            if watcher.failed {
                Text(String(localized: "The Mac's load could not be read.", comment: "Mac at a glance: a read failed"))
                    .textRole(.footnote).foregroundStyle(Tone.tertiary).padding(.bottom, Space.xs)
            }
        }
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("inspector.macStats")
        // The task ends when the rows go (folded, closed) and starts again when they come back; leaving the
        // foreground changes its id, which ends the reading and starts one that does nothing until the app is back.
        .task(id: scenePhase == .active) {
            guard scenePhase == .active else { return }
            await watcher.poll { await model.macStats() }
        }
    }
}

/// One row of the grid: the label, the bar and the value. VoiceOver reads the row once, on its value: the name as its
/// label and the sentence as its value ("Memory, 10.3 GB in use, 16.0 GB in all"); the label and the bar stay silent.
private struct MacStatRow: View {
    let name: String
    /// How much of the bar is filled, from 0 to 1; nil before the first reading.
    let ratio: Double?
    let value: String?
    let spoken: String?

    var body: some View {
        GridRow {
            Text(name).textRole(.body).foregroundStyle(Tone.secondary)
                .frame(minHeight: Metric.hit, alignment: .leading)
                .accessibilityHidden(true)
            MacStatBar(ratio: ratio ?? 0)
            Text(value ?? "–").textRole(.body).foregroundStyle(Tone.text).tabularNumbers()
                .lineLimit(1).minimumScaleFactor(0.8)
                .gridColumnAlignment(.trailing)
                .accessibilityLabel(name)
                .accessibilityValue(spoken ?? String(localized: "Not read yet", comment: "Mac at a glance, VoiceOver: no reading has come yet"))
        }
    }
}

/// A thin rounded bar: a faint track and the fill over it, both the text ink at an opacity.
private struct MacStatBar: View {
    let ratio: Double
    @Environment(\.accessibilityReduceMotion) private var reduceMotion: Bool

    var body: some View {
        Capsule().fill(Tone.text.opacity(0.10))
            .frame(height: 4)
            .overlay(alignment: .leading) {
                GeometryReader { proxy in
                    Capsule().fill(Tone.text.opacity(0.55))
                        .frame(width: proxy.size.width * min(max(ratio, 0), 1))
                }
            }
            .animation(reduceMotion ? nil : .snappy(duration: 0.25), value: ratio)
            .accessibilityHidden(true)
    }
}
