import DotEngine
import SwiftUI

// MARK: Models (items 1759, 1770)

/// What the Models page reads at once; each part read on its own (the code review, the night's learning, Dot's own work,
/// self-repair) is its failure when it could not be read, and the rest stands.
struct ModelsPicture: Sendable {
    let config: ModelsConfig
    let options: [ProviderModels]
    let review: Loadable<CodeReviewConfig>
    let learning: Loadable<LearningModels>
    let look: Loadable<InitiativeLook>
    let repair: Loadable<RepairWorkerView>
    let custom: Loadable<CustomProvidersView>

    func with(config: ModelsConfig) -> ModelsPicture {
        ModelsPicture(config: config, options: options, review: review, learning: learning, look: look, repair: repair, custom: custom)
    }
    func with(review: Loadable<CodeReviewConfig>) -> ModelsPicture {
        ModelsPicture(config: config, options: options, review: review, learning: learning, look: look, repair: repair, custom: custom)
    }
    func with(learning: Loadable<LearningModels>) -> ModelsPicture {
        ModelsPicture(config: config, options: options, review: review, learning: learning, look: look, repair: repair, custom: custom)
    }
    func with(look: Loadable<InitiativeLook>) -> ModelsPicture {
        ModelsPicture(config: config, options: options, review: review, learning: learning, look: look, repair: repair, custom: custom)
    }
    func with(repair: Loadable<RepairWorkerView>) -> ModelsPicture {
        ModelsPicture(config: config, options: options, review: review, learning: learning, look: look, repair: repair, custom: custom)
    }
    /// The picture with `option` in place of the model of the same reference (a context size chosen, item 2206).
    func with(option: ModelOption) -> ModelsPicture {
        let replaced: [ProviderModels] = options.map { provider in
            ProviderModels(
                provider: provider.provider, models: provider.models.map { $0.ref == option.ref ? option : $0 }, error: provider.error, pull: provider.pull,
                missing: provider.missing)
        }
        return ModelsPicture(config: config, options: replaced, review: review, learning: learning, look: look, repair: repair, custom: custom)
    }
}

/// The models a context size is shown for (item 2206): those the roles, the task models and the fallbacks name, each
/// once in that order, that the daemon's list holds.
func modelsInUse(_ config: ModelsConfig, in options: [ProviderModels]) -> [ModelOption] {
    let named: [String] = [config.main, config.fast, config.vision, config.review, config.instructionsWriter ?? ""]
        + (config.kinds ?? [:]).keys.sorted().compactMap { config.kinds?[$0] } + config.standby
    var seen: Set<String> = []
    return named.compactMap { ref in
        guard !ref.isEmpty, seen.insert(ref).inserted else { return nil }
        return options.lazy.flatMap(\.models).first { $0.ref == ref }
    }
}

/// A number of tokens as the pages write it, short: "128K".
func compactTokens(_ tokens: Int) -> String { tokens.formatted(.number.notation(.compactName)) }

/// The label of a model reference, from the daemon's list; the reference itself when the list does not hold it.
func modelLabel(_ ref: String, in options: [ProviderModels]) -> String {
    guard !ref.isEmpty else { return String(localized: "Not set", comment: "Models: a role with no model of its own") }
    for provider in options { if let model = provider.models.first(where: { $0.ref == ref }) { return model.label } }
    return ref
}

/// Settings › Agents › Models, every model setting of the Mac's Settings › Models a phone may change (item 1907): the
/// main, fast, vision and review models, the other-family check model (item 1929), the bot instructions writer (item
/// 2149), the task models (items 1889 and
/// 1928), the fallbacks in their order, Dot's own work, the night's learning, self-repair (its model, effort and fast
/// mode) and the code review; the default level of reasoning as the Mac's config holds it, read only, as the web shows
/// it. Each model is picked on the app's one model catalog. The chat size of each model in use is chosen here too (item
/// 2206); the custom providers are set on the Mac; the providers' keys are Settings › AI services (item 2054).
struct ModelsPage: View {
    @Environment(AppModel.self) private var model: AppModel
    @State private var state: Loadable<ModelsPicture> = .loading
    @State private var problem: SettingsFailure?
    @State private var picking: ModelPick?
    /// The other-family check's setting while the switch's write is under way.
    @State private var checkPending: String?

    private var macPlace: String { String(localized: "Settings › Models", comment: "Where on the Mac: the Models page") }

    var body: some View {
        SettingsScroll(title: String(localized: "Models", comment: "Settings row")) {
            if let problem { FailureBanner(failure: problem, macPlace: macPlace, retry: nil) }
            LoadedPage(state: state, macPlace: macPlace, retry: { Task { await load() } }) { picture in
                roles(picture)
                taskModels(picture)
                fallbacks(picture)
                GroupedSection(
                    header: String(localized: "Reasoning", comment: "Chat settings row: the model's reasoning level"),
                    footer: String(localized: "The level a task asks of its model when none is chosen for it. It is set in the Mac's settings.", comment: "Models: the default level of reasoning, read only")
                ) {
                    ListRow(
                        systemImage: nil, title: String(localized: "Default level", comment: "Chat settings: the reasoning segment that leaves the level to the model's default"),
                        description: nil, accessory: .detail(effortTitle(picture.config.effort)))
                }
                contextSizes(picture)
                ownWork(picture)
                learning(picture)
                repair(picture)
                review(picture)
                customProviders(picture)
            }
        }
        .sheet(item: $picking) { pick in ModelPickerSheet(pick: pick, defaultRef: state.value?.config.main ?? "") }
        .task { await load() }
        .refreshable { await load() }
    }

    // MARK: Sections

    @ViewBuilder private func roles(_ picture: ModelsPicture) -> some View {
        GroupedSection(
            header: String(localized: "Dot thinks with", comment: "Models section: the main model and the roles"),
            footer: String(localized: "A new model applies from each task's next start; running tasks keep theirs.", comment: "Models: footer under the roles")
        ) {
            pickRow(String(localized: "Main model", comment: "Models: the main model"), current: picture.config.main, use: .main, none: nil, picture: picture) { api, ref throws(DaemonRequestError) in
                try await api.setMainModel(ref)
            }
            pickRow(String(localized: "Fast model", comment: "Models: the role for quick small steps"), current: picture.config.fast, use: .fast, none: nil, picture: picture) {
                api, ref throws(DaemonRequestError) in try await api.setRole(.fast, model: ref)
            }
            pickRow(String(localized: "Vision model", comment: "Models: the role that reads images for a model that cannot"), current: picture.config.vision, use: .vision, none: nil, picture: picture) {
                api, ref throws(DaemonRequestError) in try await api.setRole(.vision, model: ref)
            }
            pickRow(String(localized: "Review model", comment: "Models: the role that double-checks Dot's work"), current: picture.config.review, use: .dotsTools, none: nil, picture: picture) {
                api, ref throws(DaemonRequestError) in try await api.setRole(.review, model: ref)
            }
            pickRow(
                String(localized: "Bot instructions writer", comment: "Models: the model that writes a new bot's instructions from its name and job (item 2149)"),
                current: picture.config.instructionsWriter ?? "", use: .singleQuestion,
                none: String(localized: "Main model", comment: "Models: the main model"), picture: picture
            ) { api, ref throws(DaemonRequestError) in try await api.setInstructionsWriter(ref) }
        }
        otherFamilyCheck(picture)
    }

    /// The check by a model of another family (items 1929 and 2114), as the web's rows under the roles: on unless "off",
    /// the model Automatic ("") or one named, and under them what Automatic asks for tasks on the main model, or that no
    /// model of the owner's can.
    @ViewBuilder private func otherFamilyCheck(_ picture: ModelsPicture) -> some View {
        let setting: String = checkPending ?? picture.config.checkOtherFamily ?? ""
        GroupedSection(
            header: String(localized: "Check by another family", comment: "Models section: a model of another family checks the work (item 2114)"),
            footer: otherFamilyNote(setting, picture: picture)
        ) {
            ToggleRow(
                systemImage: nil, title: String(localized: "Check with another model family", comment: "Models: the switch of the other-family check (item 2114)"),
                description: String(localized: "Before a task ends done, or a helper reports, a model of another family than the one that did the work checks it.", comment: "Models: what the other-family check does"),
                isOn: checkBinding(setting))
            if setting != "off" {
                pickRow(
                    String(localized: "Other-family check model", comment: "Models: the model of another family that checks goals and helpers' results (item 1929)"),
                    current: setting, use: .otherFamilyCheck,
                    none: String(localized: "Automatic", comment: "Models: the other-family check picks a model of the owner's for each task (item 2114)"), picture: picture
                ) { api, ref throws(DaemonRequestError) in try await api.setCheckOtherFamily(ref) }
            }
        }
    }

    /// The words under the check: what Automatic asks for tasks on the main model, or why it asks none; nil otherwise.
    private func otherFamilyNote(_ setting: String, picture: ModelsPicture) -> String? {
        guard setting.isEmpty else { return nil }
        let main: String = modelLabel(picture.config.main, in: picture.options)
        let found: OtherFamilyPick = otherFamilyPick(picture.config, in: picture.options)
        if found.family == nil {
            return String(localized: "Dot cannot tell which family \(main) is of, so its tasks get the usual check.", comment: "Models: the main model's family is unknown; the argument is its name")
        }
        if found.pick.isEmpty {
            return String(
                localized: "None of your models is of another family than \(main), so its tasks get the usual check. Add a provider of another family on the Mac in Settings › Providers and make one of its models the review model or a fallback, or pick a check model here.",
                comment: "Models: no model of the owner's can check the main model's tasks from another family; the argument is its name")
        }
        return String(localized: "Tasks on \(main) are checked by \(modelLabel(found.pick, in: picture.options)).", comment: "Models: the model the automatic check asks; the arguments are the main model and the check model")
    }

    /// The switch writes "" (Automatic) or "off"; it shows the new state while the Mac saves it.
    private func checkBinding(_ setting: String) -> Binding<Bool> {
        Binding(
            get: { setting != "off" },
            set: { on in
                let next: String = on ? "" : "off"
                checkPending = next
                Task {
                    _ = await apply({ api throws(DaemonRequestError) in try await api.setCheckOtherFamily(next) }) { picture, config in picture.with(config: config) }
                    checkPending = nil
                }
            }
        )
    }

    /// The chat size (context size) of each model in use (item 2206), as the web's Chat size column: a menu of the
    /// default and the sizes the daemon allows; a model with none (its own program keeps its window, or its provider does
    /// not say its window) shows its size alone.
    @ViewBuilder private func contextSizes(_ picture: ModelsPicture) -> some View {
        let used: [ModelOption] = modelsInUse(picture.config, in: picture.options).filter { $0.context != nil }
        if !used.isEmpty {
            GroupedSection(
                header: String(localized: "Chat size", comment: "Models section: the context size of each model's runs"),
                footer: String(
                    localized: "How much of a chat a model's task holds before it summarises the older part. Larger costs more per step; it applies from the model's next task.",
                    comment: "Models: what the chat size does")
            ) {
                ForEach(used, id: \.ref) { option in
                    if let context = option.context { contextRow(option, context: context) }
                }
            }
        }
    }

    @ViewBuilder private func contextRow(_ option: ModelOption, context: ContextChoice) -> some View {
        let summarises: String = String(
            localized: "Summarises past \(compactTokens(context.summariseAt))", comment: "Models: when a model's next task summarises; the argument is a token count like 80K")
        if context.sizes.isEmpty {
            ListRow(systemImage: nil, title: option.label, description: summarises, accessory: .detail(compactTokens(context.tokens)))
                .accessibilityIdentifier("models.context")
        } else {
            Menu {
                Picker(option.label, selection: Binding(get: { context.chosen }, set: { size in chooseContext(option.ref, tokens: size) })) {
                    Text(String(localized: "Default (\(compactTokens(context.defaultTokens)))", comment: "Models: the default chat size; the argument is a token count like 96K"))
                        .tag(Int?.none)
                    ForEach(context.sizes, id: \.self) { size in Text(compactTokens(size)).tag(Int?.some(size)) }
                }
            } label: {
                ListRow(systemImage: nil, title: option.label, description: summarises, accessory: .detailAndChevron(compactTokens(context.tokens)))
            }
            .buttonStyle(RowPressStyle())
            .accessibilityIdentifier("models.context")
        }
    }

    private func chooseContext(_ ref: String, tokens: Int?) {
        Task { _ = await apply({ api throws(DaemonRequestError) in try await api.setContextSize(model: ref, tokens: tokens) }) { picture, option in picture.with(option: option) } }
    }

    /// The model each kind of task starts on when none is chosen for it (items 1889 and 1928), as the web's Task models.
    @ViewBuilder private func taskModels(_ picture: ModelsPicture) -> some View {
        GroupedSection(
            header: String(localized: "Task models", comment: "Models section: the model each kind of task starts on"),
            footer: String(localized: "Used when you haven’t chosen a model for the task. Helpers otherwise use their parent’s model.", comment: "Models: what the task models do")
        ) {
            ForEach(TaskKindRow.all, id: \.kind) { row in
                pickRow(row.title, current: picture.config.kinds?[row.kind] ?? "", use: .main, none: row.none, picture: picture) { api, ref throws(DaemonRequestError) in
                    try await api.setKindModel(row.kind, model: ref)
                }
            }
        }
    }

    @ViewBuilder private func fallbacks(_ picture: ModelsPicture) -> some View {
        GroupedSection(
            header: String(localized: "Fallbacks", comment: "Models section: the models a task moves to when its own cannot answer"),
            footer: String(localized: "When a task's model cannot answer (its allowance is used up, it is too busy, its key was refused, its safety filter stopped the reply), the task goes on with the first of these that can, each once at most.", comment: "Models: what the fallbacks do")
        ) {
            ForEach(Array(picture.config.standby.enumerated()), id: \.element) { index, ref in
                HStack(spacing: Space.s) {
                    ListRow(systemImage: nil, title: modelLabel(ref, in: picture.options), description: nil, accessory: .none)
                    Button {
                        var next: [String] = picture.config.standby
                        next.remove(at: index)
                        saveStandby(next)
                    } label: {
                        Image(systemName: "minus.circle").font(.system(.body, weight: .regular)).foregroundStyle(Tone.secondary)
                            .frame(width: Metric.hit, height: Metric.hit).contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .padding(.trailing, Space.xxs)
                    .accessibilityLabel(String(localized: "Remove \(modelLabel(ref, in: picture.options))", comment: "VoiceOver: removes a fallback model; the argument is its name"))
                }
                .accessibilityIdentifier("models.fallback")
            }
            Button {
                let title: String = String(localized: "Add a fallback model", comment: "Models: adds a model to the fallbacks")
                picking = ModelPick(
                    id: "standby", title: title, current: "", effort: nil,
                    candidates: modelCandidates(picture.options, for: .fast).map { provider in
                        ProviderModels(provider: provider.provider, models: provider.models.filter { !picture.config.standby.contains($0.ref) }, error: nil)
                    }.filter { !$0.models.isEmpty },
                    none: nil
                ) { ref, _ in
                    await apply({ api throws(DaemonRequestError) in try await api.setStandby(picture.config.standby + [ref]) }) { picture, config in picture.with(config: config) }
                }
            } label: {
                ListRow(systemImage: "plus", title: String(localized: "Add a fallback model", comment: "Models: adds a model to the fallbacks"), description: nil, accessory: .chevron)
            }
            .buttonStyle(RowPressStyle())
            .accessibilityIdentifier("models.addFallback")
        }
    }

    @ViewBuilder private func ownWork(_ picture: ModelsPicture) -> some View {
        switch picture.look {
        case .loaded(let look):
            GroupedSection(
                header: String(localized: "Dot's own work", comment: "Models section: the model that decides Dot's own work"),
                footer: String(localized: "Decides what is worth doing when Dot works on its own while the Mac is idle. The work itself runs on the main model.", comment: "Models: what the own work model does")
            ) {
                pickRow(
                    String(localized: "Own work model", comment: "Models: the model that looks for Dot's own work"), current: look.lookModel, use: .dotsTools,
                    none: String(localized: "Main model", comment: "Models: the main model"), picture: picture
                ) { api, ref throws(DaemonRequestError) in try await api.setLookModel(ref) } into: { picture, look in picture.with(look: .loaded(look)) }
            }
        case .failed(let failure):
            FailureBanner(failure: failure, macPlace: macPlace, retry: { Task { await load() } })
        case .loading:
            EmptyView()
        }
    }

    @ViewBuilder private func learning(_ picture: ModelsPicture) -> some View {
        switch picture.learning {
        case .loaded(let learning):
            let onReview: String = String(localized: "Review model", comment: "Models: the role that double-checks Dot's work")
            GroupedSection(
                header: String(localized: "The night's learning", comment: "Models section: the roles of the improvement loop"),
                footer: String(localized: "Each role plays on the review model unless one is chosen for it.", comment: "Models: the night's learning roles")
            ) {
                ForEach(LearningRole.shown, id: \.self) { role in
                    pickRow(role.title, current: learning.model(of: role), use: .dotsTools, none: onReview, picture: picture) { api, ref throws(DaemonRequestError) in
                        try await api.setLearning(role, model: ref)
                    } into: { picture, learning in picture.with(learning: .loaded(learning)) }
                }
                NightScheduleRow()
            }
        case .failed(let failure):
            FailureBanner(failure: failure, macPlace: macPlace, retry: { Task { await load() } })
        case .loading:
            EmptyView()
        }
    }

    @ViewBuilder private func repair(_ picture: ModelsPicture) -> some View {
        switch picture.repair {
        case .loaded(let view):
            RepairWorkerControls(worker: view.worker, lost: view.workerLost, save: saveWorker)
        case .failed(let failure):
            FailureBanner(failure: failure, macPlace: macPlace, retry: { Task { await load() } })
        case .loading:
            EmptyView()
        }
    }

    @ViewBuilder private func review(_ picture: ModelsPicture) -> some View {
        switch picture.review {
        case .loaded(let review):
            GroupedSection(
                header: String(localized: "Code review", comment: "Models section: the pre-push review's models (item 1663)"),
                footer: String(localized: "Reviews each change of Dot's own code before it is pushed. It holds from the next push.", comment: "Models: what the code review is")
            ) {
                Button { pickReview(review, picture: picture) } label: {
                    ListRow(
                        systemImage: nil, title: String(localized: "Code review model", comment: "Code review: the first model"), description: nil,
                        accessory: .detailAndChevron("\(modelLabel(review.model, in: picture.options)) · \(effortTitle(review.effort))"))
                }
                .buttonStyle(RowPressStyle())
            }
        case .failed(let failure):
            FailureBanner(failure: failure, macPlace: macPlace, retry: { Task { await load() } })
        case .loading:
            EmptyView()
        }
    }

    /// The providers the owner added on the Mac (item 1949), read only: adding one, and its key, is done there.
    @ViewBuilder private func customProviders(_ picture: ModelsPicture) -> some View {
        switch picture.custom {
        case .loaded(let view) where !view.providers.isEmpty:
            GroupedSection(
                header: String(localized: "AI services you added", comment: "Models section: the custom providers added on the Mac"),
                footer: String(localized: "Added and changed in the Mac's Settings › AI services. Their models are in every model list.", comment: "Models: where custom providers are added"),
                experimental: true
            ) {
                ForEach(view.providers) { provider in
                    ListRow(
                        systemImage: nil, title: provider.name, description: URL(string: provider.config.baseURL)?.host() ?? provider.config.baseURL,
                        accessory: .detail(CustomProviderWords.models(provider.config)))
                        .accessibilityIdentifier("models.customProvider")
                }
            }
        case .loaded:
            EmptyView()
        case .failed(let failure):
            FailureBanner(failure: failure, macPlace: macPlace, retry: { Task { await load() } })
        case .loading:
            EmptyView()
        }
    }

    // MARK: Rows

    /// A model setting written into the Mac's `[models]`: the answer is its whole config.
    private func pickRow(
        _ title: String, current: String, use: ModelUse, none: String?, picture: ModelsPicture,
        choose: @escaping @Sendable (DaemonAPI, String) async throws(DaemonRequestError) -> ModelsConfig
    ) -> some View {
        pickRow(title, current: current, use: use, none: none, picture: picture, choose: choose) { picture, config in picture.with(config: config) }
    }

    /// A model setting whose answer `into` puts back on the page.
    private func pickRow<Value: Sendable>(
        _ title: String, current: String, use: ModelUse, none: String?, picture: ModelsPicture,
        choose: @escaping @Sendable (DaemonAPI, String) async throws(DaemonRequestError) -> Value, into: @escaping (ModelsPicture, Value) -> ModelsPicture
    ) -> some View {
        Button {
            picking = ModelPick(id: title, title: title, current: current, effort: nil, candidates: modelCandidates(picture.options, for: use), none: none) { ref, _ in
                await apply({ api throws(DaemonRequestError) in try await choose(api, ref) }, into: into)
            }
        } label: {
            ListRow(
                systemImage: nil, title: title, description: nil,
                accessory: .detailAndChevron(current.isEmpty ? (none ?? modelLabel(current, in: picture.options)) : modelLabel(current, in: picture.options)))
        }
        .buttonStyle(RowPressStyle())
        .accessibilityIdentifier("models.row")
    }

    /// The code review's model and its reasoning; a model chosen leaves the fallbacks, where it may not stand twice.
    private func pickReview(_ review: CodeReviewConfig, picture: ModelsPicture) {
        picking = ModelPick(
            id: "review", title: String(localized: "Code review model", comment: "Code review: the first model"), current: review.model, effort: review.effort,
            candidates: modelCandidates(picture.options, for: .dotsTools), none: nil
        ) { ref, effort in
            var change: CodeReviewChange = CodeReviewChange(review)
            change.model = ref
            change.effort = effort ?? review.effort
            change.fallback = review.fallback.filter { $0 != ref }
            return await apply({ api throws(DaemonRequestError) in try await api.changeCodeReview(change) }) { picture, saved in picture.with(review: .loaded(saved)) }
        }
    }

    private func saveStandby(_ models: [String]) {
        Task { _ = await apply({ api throws(DaemonRequestError) in try await api.setStandby(models) }) { picture, config in picture.with(config: config) } }
    }

    private func saveWorker(_ worker: RepairWorker) {
        Task { _ = await apply({ api throws(DaemonRequestError) in try await api.setRepairWorker(worker) }) { picture, view in picture.with(repair: .loaded(view)) } }
    }

    // MARK: Reading and writing

    private func load() async {
        let status: Loadable<StatusView> = await model.read { api throws(DaemonRequestError) in try await api.fullStatus() }
        guard case .loaded(let current) = status else {
            if case .failed(let failure) = status { state = .failed(failure) }
            return
        }
        async let options: Loadable<[ProviderModels]> = model.read { api throws(DaemonRequestError) in try await api.models() }
        async let review: Loadable<CodeReviewConfig> = model.read { api throws(DaemonRequestError) in try await api.codeReview() }
        async let learning: Loadable<LearningModels> = model.read { api throws(DaemonRequestError) in try await api.learningModels() }
        async let look: Loadable<InitiativeLook> = model.read { api throws(DaemonRequestError) in try await api.initiativeLook() }
        async let repair: Loadable<RepairWorkerView> = model.read { api throws(DaemonRequestError) in try await api.repairWorker() }
        async let custom: Loadable<CustomProvidersView> = model.read { api throws(DaemonRequestError) in try await api.customProviders() }
        state = .loaded(
            ModelsPicture(
                config: current.models, options: await options.value ?? [], review: await review, learning: await learning, look: await look,
                repair: await repair, custom: await custom))
    }

    /// Makes one write; on success the page takes the answer, else it says why and keeps what stood.
    private func apply<Value: Sendable>(
        _ call: (DaemonAPI) async throws(DaemonRequestError) -> Value, into: (ModelsPicture, Value) -> ModelsPicture
    ) async -> SettingsFailure? {
        switch await model.write(call) {
        case .success(let value):
            if let picture = state.value { state = .loaded(into(picture, value)) }
            problem = nil
            return nil
        case .failure(let box):
            problem = box.failure
            return box.failure
        }
    }
}

/// What the automatic other-family check (item 2114, `other_family_chain` in llm/roles.py, the web's `otherFamilyPick`)
/// does for tasks on the main model: `family`, the main model's family (nil when unknown: they get the usual check), and
/// `pick`, the first of the review model, the fallbacks and the task models whose family is known and differs from it and
/// whose provider answers review questions ("" for none).
struct OtherFamilyPick: Equatable, Sendable {
    let family: String?
    let pick: String
}

/// The automatic check's pick for `config`'s main model, the families as `options` give them (pure).
func otherFamilyPick(_ config: ModelsConfig, in options: [ProviderModels]) -> OtherFamilyPick {
    var families: [String: String] = [:]
    for provider in options {
        for model in provider.models { if let family = model.family { families[model.ref] = family } }
    }
    guard let family = families[config.main] else { return OtherFamilyPick(family: nil, pick: "") }
    let kinds: [String: String] = config.kinds ?? [:]
    let named: [String] = [config.review] + config.standby + ["security", "quick", "deep", "writing", "code"].compactMap { kinds[$0] }
    // Zen's free models answer only as OpenCode's own agent, which a review question cannot use (`answers_role`).
    let pick: String? = named.first { ref in
        guard !ref.hasPrefix("opencode:"), let other = families[ref] else { return false }
        return other != family
    }
    return OtherFamilyPick(family: family, pick: pick ?? "")
}

/// A kind of task of `[models] kinds` and how the page names it, in the web's order (`views/system.js`).
struct TaskKindRow: Sendable {
    let kind: String
    let title: String
    let none: String

    static var all: [TaskKindRow] {
        let usual: String = String(localized: "Usual model", comment: "Models: a kind of task left on the model it would start on anyway")
        return [
            TaskKindRow(
                kind: "security", title: String(localized: "Security research model", comment: "Models: the model security research in a scope starts on (item 1889)"),
                none: String(localized: "Main model", comment: "Models: the main model")),
            TaskKindRow(kind: "quick", title: String(localized: "Quick task model", comment: "Models: the model a short single lookup starts on"), none: usual),
            TaskKindRow(kind: "deep", title: String(localized: "Deep task model", comment: "Models: the model an investigation, analysis or design task starts on"), none: usual),
            TaskKindRow(kind: "writing", title: String(localized: "Writing model", comment: "Models: the model drafting or editing copy starts on"), none: usual),
            TaskKindRow(kind: "code", title: String(localized: "Coding model", comment: "Models: the model a change to a repository starts on"), none: usual),
        ]
    }
}

extension LearningRole {
    /// The roles the Mac's page offers: the selector is built but no step asks it yet, so neither page offers it.
    static let shown: [LearningRole] = [.proposer, .composer, .experience]

    var title: String {
        switch self {
        case .proposer: String(localized: "Proposer", comment: "Models: the night's role that proposes a better way of working")
        case .composer: String(localized: "Composer", comment: "Models: the night's role that weighs the versions tried")
        case .selector: String(localized: "Selector", comment: "Models: the night's role that picks among versions")
        case .experience: String(localized: "Experience writer", comment: "Models: the night's role that writes down what was learned")
        }
    }
}

/// How a custom provider's models are said in its row (item 1949).
enum CustomProviderWords {
    static func models(_ config: CustomProviderConfig) -> String {
        let named: String = String(localized: "\(config.models.count) models", comment: "Models: how many models a custom provider names")
        return config.listModels
            ? String(localized: "\(named) + listed", comment: "Models: a custom provider also lists the models it offers")
            : named
    }
}

/// Self-repair's choices, as the Mac's page names them (`repair/claude.py`).
enum RepairChoice {
    static let models: [(String, String)] = [
        ("default", String(localized: "Claude Code's own choice", comment: "Models: self-repair leaves the model to Claude Code")),
        ("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku"), ("fable", "Fable"),
    ]

    static let efforts: [(String, String)] =
        [("default", String(localized: "Claude Code's own choice", comment: "Models: self-repair leaves the model to Claude Code"))]
        + ["low", "medium", "high", "xhigh", "max"].map { ($0, effortTitle($0)) }

    static func modelTitle(_ value: String) -> String { models.first { $0.0 == value }?.1 ?? value }

    static func levelTitle(_ value: String) -> String { efforts.first { $0.0 == value }?.1 ?? value }
}
