import XCTest

@testable import DotNext

/// The call screen's own settings (item 2767): what is kept for the viewer, the value the Talk socket carries, and the
/// living backgrounds' contrast under the call's own inks.
@MainActor
final class TalkSettingsTests: XCTestCase {
    private func freshDefaults() throws -> UserDefaults {
        let name: String = "TalkSettingsTests.\(UUID().uuidString)"
        let defaults: UserDefaults = try XCTUnwrap(UserDefaults(suiteName: name))
        addTeardownBlock { defaults.removePersistentDomain(forName: name) }
        return defaults
    }

    func testNothingKeptIsTheDefaults() throws {
        let settings: TalkSettings = TalkSettings(defaults: try freshDefaults())
        XCTAssertEqual(settings.choices, TalkChoices(voice: .kore, pace: .normal, background: .plain))
        XCTAssertEqual(settings.choices.socketVoice, "Kore:normal")
    }

    func testAChoiceIsKeptForTheNextCall() throws {
        let defaults: UserDefaults = try freshDefaults()
        let settings: TalkSettings = TalkSettings(defaults: defaults)
        settings.choose(voice: .puck)
        settings.choose(pace: .veryFast)
        settings.choose(background: .midnightSun)
        XCTAssertEqual(settings.choices.socketVoice, "Puck:veryfast")
        let next: TalkSettings = TalkSettings(defaults: defaults)
        XCTAssertEqual(next.choices, TalkChoices(voice: .puck, pace: .veryFast, background: .midnightSun))
    }

    func testAValueThatIsNotListedIsTheDefaultFieldByField() throws {
        let defaults: UserDefaults = try freshDefaults()
        defaults.set("Nobody", forKey: TalkSettings.voiceKey)
        defaults.set("fast", forKey: TalkSettings.paceKey)
        defaults.set("rainbow", forKey: TalkSettings.backgroundKey)
        XCTAssertEqual(TalkSettings.kept(in: defaults), TalkChoices(voice: .kore, pace: .fast, background: .plain))
    }

    /// The names are the web's and the daemon's (`talk_choice.py`): four women's voices and four men's, four speeds, seven
    /// backgrounds, Plain first.
    func testTheListsAreTheWebs() {
        XCTAssertEqual(TalkVoice.allCases.map(\.rawValue), ["Kore", "Aoede", "Leda", "Zephyr", "Charon", "Fenrir", "Puck", "Orus"])
        XCTAssertEqual(TalkVoice.allCases.filter(\.isFemale).count, 4)
        XCTAssertEqual(TalkPace.allCases.map(\.rawValue), ["slow", "normal", "fast", "veryfast"])
        XCTAssertEqual(
            TalkBackground.allCases.map(\.rawValue), ["plain", "aurora", "polarNight", "midnightSun", "nebula", "sea", "dark"])
    }

    func testOnlyPlainFollowsTheSystemAndOnlyFiveMove() {
        XCTAssertFalse(TalkBackground.plain.isDark)
        XCTAssertTrue(TalkBackground.allCases.filter { $0 != .plain }.allSatisfy(\.isDark))
        XCTAssertEqual(TalkBackground.allCases.filter(\.isLiving).count, 5)
        XCTAssertNil(TalkBackground.plain.look)
        XCTAssertNil(TalkBackground.dark.look)
    }

    /// Over a living background the call's own light inks (the voice's words, the clock, a button's word) keep 4.5 to 1
    /// over the brightest spot of it, whatever the theme.
    func testTheWordsKeepTheirContrastOverEveryLivingBackground() {
        for background in TalkBackground.allCases {
            guard let look = background.look else { continue }
            for (name, ink) in [("text", CallInk.text), ("secondary", CallInk.secondary), ("tertiary", CallInk.tertiary)] {
                XCTAssertGreaterThanOrEqual(
                    Contrast.ratio(RGB(hex: ink), look.brightest), ContrastAudit.textMinimum, "\(background) \(name)")
            }
        }
    }

    func testEveryLookHasNineMeshPointsThatStayInsideTheScreen() {
        for background in TalkBackground.allCases {
            guard let look = background.look else { continue }
            XCTAssertEqual(look.mesh.count, 9, "\(background)")
            for time in stride(from: 0.0, through: 600.0, by: 7.5) {
                for point in look.points(at: time) {
                    XCTAssertTrue((-0.01...1.01).contains(point.x) && (-0.01...1.01).contains(point.y), "\(background) \(time)")
                }
            }
        }
    }
}
