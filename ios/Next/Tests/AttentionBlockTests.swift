import DotEngine
import XCTest

@testable import DotNext

/// The attention block (item 2777): one surface made of every theme's own colours, and the run ends that stand as it.
final class AttentionBlockTests: XCTestCase {
    /// The surface is the card with 6 % of the warning tone: each channel lies between the card's and the warning's, a
    /// trace from the card, in every palette of every theme (no value of its own to go stale in a theme).
    func testTheSurfaceIsTheCardWithATraceOfTheWarningToneInEveryPalette() {
        for theme in AppTheme.allCases {
            for variant in PaletteVariant.allCases {
                let palette: Palette = Palette.of(theme, variant)
                let fill: RGB = palette.attentionFill
                for (card, warn, mixed) in [
                    (palette.card.red, palette.warn.red, fill.red), (palette.card.green, palette.warn.green, fill.green),
                    (palette.card.blue, palette.warn.blue, fill.blue),
                ] {
                    XCTAssertGreaterThanOrEqual(mixed, min(card, warn) - 1e-9, "\(theme) \(variant)")
                    XCTAssertLessThanOrEqual(mixed, max(card, warn) + 1e-9, "\(theme) \(variant)")
                    XCTAssertEqual(mixed, card + (warn - card) * 0.06, accuracy: 1e-9, "\(theme) \(variant)")
                }
                XCTAssertNotEqual(fill, palette.warnFill, "\(theme) \(variant): not the old amber fill")
            }
        }
    }

    /// The words, the title and the icon read on the surface at 4.5:1 in every palette; `ContrastAudit` holds the pairs.
    func testTheWordsTheTitleAndTheIconReadOnTheSurfaceInEveryPalette() {
        for theme in AppTheme.allCases {
            for variant in PaletteVariant.allCases {
                let pairs: [ContrastPair] = ContrastAudit.pairs(of: theme, variant).filter { $0.surface == "attentionFill" }
                XCTAssertEqual(Set(pairs.map(\.ink)), ["text", "secondary", "warn"], "\(theme) \(variant)")
                for pair in pairs {
                    XCTAssertGreaterThanOrEqual(pair.ratio, 4.5, "\(theme) \(variant) \(pair.ink)")
                }
            }
        }
    }

    func testMixingTwoColoursTakesTheShareOfTheSecond() {
        let black: RGB = RGB(hex: 0x000000)
        let white: RGB = RGB(hex: 0xFFFFFF)
        XCTAssertEqual(black.mixed(with: white, share: 0), black)
        XCTAssertEqual(black.mixed(with: white, share: 1), white)
        XCTAssertEqual(black.mixed(with: white, share: 0.25).red, 0.25, accuracy: 1e-9)
    }

    /// A run that waits on the owner, ended partly done or ended not verified stands as the block; a failure, a stop and
    /// a run a restart cut off stay the one plain line.
    func testOnlyAWaitingAPartialAndANotVerifiedEndStandAsTheBlock() {
        XCTAssertTrue(endStandsAsAttention(status: waitingEnd, partial: false, unverified: false, cutOff: false))
        XCTAssertTrue(endStandsAsAttention(status: "failed", partial: true, unverified: false, cutOff: false))
        XCTAssertTrue(endStandsAsAttention(status: "failed", partial: false, unverified: true, cutOff: false))
        XCTAssertFalse(endStandsAsAttention(status: "failed", partial: false, unverified: false, cutOff: false))
        XCTAssertFalse(endStandsAsAttention(status: "cancelled", partial: false, unverified: false, cutOff: false))
        XCTAssertFalse(endStandsAsAttention(status: waitingEnd, partial: false, unverified: false, cutOff: true))
    }
}
