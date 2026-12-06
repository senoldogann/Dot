import Foundation
import XCTest

@testable import DotEngine

/// Describe what you need (item 2688, the phone's half of item 2684): the fast model's answer to a sentence, the picks
/// over the gallery already loaded, and what the one-job bot fills the new bot's form with.
final class TemplateMatchTests: XCTestCase {
    private func template(_ id: String, _ name: String, role: String = "Does one job", category: String? = nil) -> BotTemplate {
        BotTemplate(
            id: id, name: name, role: role, look: AgentLook(shape: "pebble", expression: "happy", colour: "teal"), needs: "", schedule: "",
            cron: "", task: "", questions: [], tools: [], category: category, source: nil)
    }

    private func match(_ picks: [TemplatePick], name: String = "Inbox triager", questions: [String] = []) -> TemplateMatch {
        TemplateMatch(picks: picks, name: name, questions: questions, model: "ollama:gpt-oss:20b-cloud", promptVersion: 1)
    }

    /// `POST /api/agent-templates/match` as the daemon writes it (`template_match.TemplateMatch`): the picks with their
    /// why, a proposed name, at most three questions, the model that answered and its prompt's version.
    func testTheMatchesAnswerDecodesAsTheDaemonWritesIt() throws {
        let json: String = """
            {"picks": [{"id": "copy-editor", "why": "It tightens the draft you describe."},
                       {"id": "research-desk", "why": "It reads the sources and sums them up."}],
             "name": "Inbox triager", "questions": ["Which inbox?", "How often?"],
             "model": "ollama:gpt-oss:20b-cloud", "prompt_version": 1}
            """
        let answer: TemplateMatch = try JSONDecoder().decode(TemplateMatch.self, from: Data(json.utf8))
        XCTAssertEqual(answer.picks.map(\.id), ["copy-editor", "research-desk"], "best first, as the model gave them")
        XCTAssertEqual(answer.picks.first?.why, "It tightens the draft you describe.")
        XCTAssertEqual(answer.name, "Inbox triager")
        XCTAssertEqual(answer.questions, ["Which inbox?", "How often?"])
        XCTAssertEqual(answer.model, "ollama:gpt-oss:20b-cloud")
        XCTAssertEqual(answer.promptVersion, 1)
        // No ready-made bot fits: the one-job bot is still proposed, with no question or the sentence alone enough.
        let none: TemplateMatch = try JSONDecoder().decode(
            TemplateMatch.self,
            from: Data(#"{"picks": [], "name": "Dispute letter", "questions": [], "model": "m", "prompt_version": 2}"#.utf8))
        XCTAssertEqual(none.picks, [])
        XCTAssertEqual(none.questions, [])
        XCTAssertEqual(none.name, "Dispute letter")
    }

    /// The answer's picks over the gallery already loaded: the shelf's own row (with its face and role) and the line on
    /// why, in the model's order; an id the shelf no longer holds is left out, as the web leaves it out.
    func testThePicksAreTheShelfsRowsAndAnIdItLacksIsLeftOut() {
        let shelf: TemplateShelf = TemplateShelf(
            own: [template("copy-editor", "Copy editor", role: "Polishes a draft")],
            catalogue: [template("agb-researcher", "Researcher", role: "Reads sources", category: "research")])
        let picks: [PickedTemplate] = pickedTemplates(
            match([
                TemplatePick(id: "agb-researcher", why: "It reads the sources you named."),
                TemplatePick(id: "gone", why: "It is not there any more."),
                TemplatePick(id: "copy-editor", why: "It polishes the words."),
            ]), shelf: shelf)
        XCTAssertEqual(picks.map(\.id), ["agb-researcher", "copy-editor"], "the shelf's rows, in the model's order")
        XCTAssertEqual(picks.first?.template.role, "Reads sources", "the row the gallery already holds")
        XCTAssertEqual(picks.first?.why, "It reads the sources you named.")
        XCTAssertEqual(pickedTemplates(match([]), shelf: shelf), [], "no pick is an answer")
    }

    /// What the one-job bot's form opens with (the web's `oneJobBrief`): the sentence, then each answered question over
    /// its answer, the empties left out; with no question answered the sentence alone is the brief.
    func testTheOneJobBriefIsTheSentenceThenEachAnsweredQuestionOverItsAnswer() {
        XCTAssertEqual(
            oneJobBrief(
                need: " Every morning, tell me which emails need a reply ",
                questions: ["Which inbox?", "How often?", "Which tone?"], answers: ["Work", "  ", "Short"]),
            "Every morning, tell me which emails need a reply\n\nWhich inbox?\nWork\n\nWhich tone?\nShort",
            "the sentence trimmed, a blank answer left out, the questions in their order")
        XCTAssertEqual(oneJobBrief(need: "Draft the replies", questions: [], answers: []), "Draft the replies")
        XCTAssertEqual(
            oneJobBrief(need: "Draft the replies", questions: ["Which tone?"], answers: []), "Draft the replies",
            "an answer never given is left out, not asked for")
    }
}
