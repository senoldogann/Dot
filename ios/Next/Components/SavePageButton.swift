import DotEngine
import SwiftUI

/// What the Save button knows of a shown page: not yet asked, saved or not, being saved.
enum SaveState: Equatable {
    case unknown
    case unsaved
    case saving
    case saved
}

/// Saves the page shown in the chat to Saved (item 2870): a bookmark that is filled once the page is saved. It asks the Mac
/// whether the page is saved when it appears, so the card of a page saved before shows it so. A page Dot shows again
/// under a saved title becomes that page's next revision without any tap.
struct SavePageButton: View {
    let page: ShownPage
    @Environment(AppModel.self) private var model: AppModel
    @State private var save: SaveState = .unknown
    @State private var problem: SettingsFailure?

    var body: some View {
        Button {
            Task { await saveIt() }
        } label: {
            Image(systemName: save == .saved ? "bookmark.fill" : "bookmark")
                .font(.body)
                .frame(width: Metric.hit, height: Metric.hit)
                .background(Tone.card, in: rounded(Radius.inner))
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .foregroundStyle(Tone.text)
        .disabled(save != .unsaved)
        .opacity(save == .unknown ? 0 : 1)
        .allowsHitTesting(save != .unknown)
        .accessibilityHidden(save == .unknown)
        .accessibilityLabel(save == .saved ? String(localized: "This page is saved", comment: "Shown page: VoiceOver on the filled bookmark of a page that is on the Saved list") : String(localized: "Save this page", comment: "Shown page: VoiceOver on the bookmark that puts the page on the Saved list"))
        .accessibilityHint(page.title)
        .accessibilityIdentifier("shownPage.save")
        .task { await check() }
        .alert(
            String(localized: "The page was not saved", comment: "Shown page: saving the page to Saved failed"),
            isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })
        ) {
            Button(String(localized: "OK", comment: "Button that dismisses an alert")) { problem = nil }
        } message: {
            Text(problem.map { failureWords($0, macPlace: String(localized: "Saved", comment: "Settings row and page: the pages the owner saved from a chat; also where on the Mac")) } ?? "")
        }
    }

    private func check() async {
        switch await model.read({ api throws(DaemonRequestError) in try await api.savedOutputs(ofPage: page.id) }) {
        case .loaded(let outputs): save = outputs.isEmpty ? .unsaved : .saved
        // Without an answer the button stays out of sight rather than offer what may not work.
        case .failed, .loading: save = .unknown
        }
    }

    private func saveIt() async {
        save = .saving
        switch await model.write({ api throws(DaemonRequestError) in try await api.savePage(page.id) }) {
        case .success: save = .saved
        case .failure(let box):
            save = .unsaved
            problem = box.failure
        }
    }
}
