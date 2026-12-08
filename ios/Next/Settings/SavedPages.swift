import DotEngine
import SwiftUI

// MARK: Saved (item 2870)

/// When a saved output or revision changed, in words (pure): "yesterday", "3 days ago".
func savedWhen(_ time: Double, locale: Locale) -> String {
    Date(timeIntervalSince1970: time).formatted(.relative(presentation: .named).locale(locale))
}

/// The line under a saved page's title in the list: its current revision and when it changed (pure).
func savedMeta(_ output: SavedOutput, locale: Locale) -> String {
    String(localized: "Revision \(output.revision), changed \(savedWhen(output.updatedAt, locale: locale))", comment: "Saved: the line under a saved page; the arguments are its current revision and when it changed")
}

/// The saved outputs for a search: the daemon keeps the order, the pinned ones first, then the latest changed (pure).
func savedQuery(_ text: String) -> String { text.trimmingCharacters(in: .whitespacesAndNewlines) }

// MARK: The list

/// Settings › Saved: the pages the owner saved from a chat, the pinned ones first, searched by title; a row opens the page.
/// As the web's Saved list.
struct SavedPage: View {
    @Environment(AppModel.self) private var model: AppModel
    @Environment(\.locale) private var locale: Locale
    @State private var state: Loadable<[SavedOutput]> = .loading
    @State private var search: String = ""
    @State private var removing: SavedOutput?
    @State private var problem: SettingsFailure?

    private var macPlace: String { String(localized: "Saved", comment: "Settings row and page: the pages the owner saved from a chat; also where on the Mac") }

    var body: some View {
        SettingsScroll(title: macPlace) {
            if let problem { FailureBanner(failure: problem, macPlace: macPlace, retry: nil) }
            LoadedPage(state: state, macPlace: macPlace, retry: { Task { await load() } }) { outputs in
                if outputs.isEmpty && savedQuery(search).isEmpty {
                    EmptyState(
                        title: String(localized: "No saved pages yet", comment: "Saved: empty"), systemImage: "bookmark",
                        detail: String(localized: "Save a page Dot shows in a chat, and it is kept here with its earlier revisions.", comment: "Saved: empty"), actionTitle: nil, action: {}
                    ).fillsScrollPage()
                } else if outputs.isEmpty {
                    SearchEmptyState(query: savedQuery(search)).fillsScrollPage()
                } else {
                    GroupedSection(header: nil, footer: String(localized: "When Dot shows a saved page again in its chat, the new page becomes a new revision. Open one to look at an earlier revision or to restore it.", comment: "Saved: what the list is")) {
                        ForEach(outputs) { output in row(output) }
                    }
                }
            }
        }
        .searchable(text: $search, prompt: String(localized: "Search saved pages", comment: "Saved: the search of the saved pages by title"))
        .task(id: savedQuery(search)) {
            // A pause after the last key, as the web's search.
            if !search.isEmpty { try? await Task.sleep(for: .milliseconds(250)) }
            if !Task.isCancelled { await load() }
        }
        .refreshable { await load() }
        .confirmationDialog(
            removing.map { String(localized: "Remove “\($0.title)” from Saved?", comment: "Saved: confirms removing a saved page; the argument is its title") } ?? "",
            isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }), titleVisibility: .visible
        ) {
            Button(String(localized: "Remove from Saved", comment: "Saved: removes the saved page and its revisions"), role: .destructive) {
                if let output = removing { Task { await remove(output) } }
            }
        } message: {
            Text(String(localized: "Its revisions are removed. The chat it came from stays.", comment: "Saved: what removing a saved page does"))
        }
    }

    private func row(_ output: SavedOutput) -> some View {
        NavigationLink(value: SettingsPage.savedOutput(output.id)) {
            HStack(spacing: Space.s) {
                VStack(alignment: .leading, spacing: Space.xxs) {
                    Text(verbatim: output.title).textRole(.body).foregroundStyle(Tone.text).multilineTextAlignment(.leading)
                    Text(verbatim: savedMeta(output, locale: locale)).textRole(.footnote).foregroundStyle(Tone.secondary).multilineTextAlignment(.leading)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                if output.pinned {
                    Image(systemName: "pin.fill").font(.footnote).foregroundStyle(Tone.secondary)
                        .accessibilityLabel(String(localized: "This page is pinned", comment: "Saved: VoiceOver on the pin of a pinned saved page"))
                }
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Tone.tertiary).accessibilityHidden(true)
            }
            .padding(.leading, Space.groupedGutter).padding(.trailing, Space.s).padding(.vertical, Space.s)
            .frame(minHeight: Metric.rowWithDescription)
            .contentShape(Rectangle())
        }
        .buttonStyle(RowPressStyle())
        .contextMenu {
            Button(output.pinned ? String(localized: "Unpin from the top", comment: "Saved: context action that takes the pin off a saved page") : String(localized: "Pin to the top", comment: "Saved: context action that keeps a saved page at the top"), systemImage: output.pinned ? "pin.slash" : "pin") {
                Task { await pin(output) }
            }
            Button(String(localized: "Remove from Saved", comment: "Saved: removes the saved page and its revisions"), systemImage: "trash", role: .destructive) { removing = output }
        }
    }

    private func load() async {
        let text: String = savedQuery(search)
        state = await model.read { api throws(DaemonRequestError) in try await api.savedOutputs(matching: text) }
    }

    private func pin(_ output: SavedOutput) async {
        switch await model.write({ api throws(DaemonRequestError) in try await api.pinSaved(output.id, pinned: !output.pinned) }) {
        case .success: problem = nil
        case .failure(let box): problem = box.failure
        }
        await load()
    }

    private func remove(_ output: SavedOutput) async {
        switch await model.write({ api throws(DaemonRequestError) in try await api.deleteSaved(output.id) }) {
        case .success: problem = nil
        case .failure(let box): problem = box.failure
        }
        removing = nil
        await load()
    }
}

// MARK: One saved page

/// A saved page: its current revision in the sandboxed viewer the chat's pages open in. (Its earlier revisions and Restore
/// are the next item's.)
struct SavedViewerPage: View {
    let id: String
    @Environment(AppModel.self) private var model: AppModel
    @State private var state: Loadable<SavedOutputDetail> = .loading

    private var macPlace: String { String(localized: "Saved", comment: "Settings row and page: the pages the owner saved from a chat; also where on the Mac") }

    var body: some View {
        Group {
            switch state {
            case .loading:
                LoadingState(message: String(localized: "Reading your Mac…", comment: "Settings: a page waits for its first read"))
            case .failed(let failure):
                ScrollView { FailureBanner(failure: failure, macPlace: macPlace, retry: { Task { await load() } }).padding(Space.gutter) }
            case .loaded(let detail):
                if let page = ShownPage(id: detail.output.pageId, title: detail.output.title), let host = model.pageHost {
                    PageSurface(url: page.url(on: host), fittedHeight: nil) { EmptyView() }
                }
            }
        }
        .background(Tone.ground)
        .navigationTitle(state.value?.output.title ?? macPlace)
        .navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    private func load() async {
        state = await model.read { api throws(DaemonRequestError) in try await api.savedDetail(id) }
    }
}
