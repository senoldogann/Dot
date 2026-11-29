import SwiftUI
import UIKit

/// One colour of Dot's chart palette, named by its web token, in the light and the dark look.
struct ChartTone: Equatable, Sendable {
    let token: String
    let light: RGB
    let dark: RGB

    init(token: String, light: UInt32, dark: UInt32) {
        self.token = token
        self.light = RGB(hex: light)
        self.dark = RGB(hex: dark)
    }

    var color: Color {
        let light: RGB = light
        let dark: RGB = dark
        return Color(uiColor: UIColor { traits in UIColor(rgb: traits.userInterfaceStyle == .dark ? dark : light) })
    }
}

/// Dot's chart palette (item 2116): the web's `--chart-*` tokens, the same values, so a chart reads alike on the phone,
/// the web and in a shown page. The web's tokens in `themes.css` arrive with pull request #1318; until then these values
/// are held to item 2116's table, and `tests/unit/test_chart_palette_parity.py` holds them to `themes.css` once it
/// defines the tokens.
/// Eight series hues in a fixed order, a one-hue ramp for a magnitude (low to high), two poles and a grey middle for
/// values around a midpoint, and a gain's and a loss's colour.
enum ChartPalette {
    static let series: [ChartTone] = [
        ChartTone(token: "--chart-1", light: 0x2A78D6, dark: 0x5195E5),
        ChartTone(token: "--chart-2", light: 0xC4511F, dark: 0xE46C38),
        ChartTone(token: "--chart-3", light: 0x0F8C70, dark: 0x1DAC79),
        ChartTone(token: "--chart-4", light: 0xA86F00, dark: 0xC98500),
        ChartTone(token: "--chart-5", light: 0xC2457A, dark: 0xD96A9A),
        ChartTone(token: "--chart-6", light: 0x008300, dark: 0x22B022),
        ChartTone(token: "--chart-7", light: 0x6250D6, dark: 0x9085E9),
        ChartTone(token: "--chart-8", light: 0xD03B3B, dark: 0xE66767),
    ]

    static let sequential: [ChartTone] = [
        ChartTone(token: "--chart-seq-1", light: 0xCDE2FB, dark: 0x184F95),
        ChartTone(token: "--chart-seq-2", light: 0x86B6EF, dark: 0x256ABF),
        ChartTone(token: "--chart-seq-3", light: 0x3987E5, dark: 0x3987E5),
        ChartTone(token: "--chart-seq-4", light: 0x1C5CAB, dark: 0x86B6EF),
        ChartTone(token: "--chart-seq-5", light: 0x0D366B, dark: 0xCDE2FB),
    ]

    static let diverging: [ChartTone] = [
        ChartTone(token: "--chart-div-neg", light: 0xD03B3B, dark: 0xE66767),
        ChartTone(token: "--chart-div-mid", light: 0xE6E4DE, dark: 0x3A3936),
        ChartTone(token: "--chart-div-pos", light: 0x2A78D6, dark: 0x5195E5),
    ]

    static let gain: ChartTone = ChartTone(token: "--chart-pos", light: 0x1B7349, dark: 0x62CF98)
    static let loss: ChartTone = ChartTone(token: "--chart-neg", light: 0xB8322F, dark: 0xFF8F88)

    /// Every token, for the parity test's reading of this file and for the design tests.
    static let all: [ChartTone] = series + sequential + diverging + [gain, loss]

    /// The colour of the series at `index`, in the palette's order (a chart has at most six series, a pie up to sixty
    /// slices: the hues repeat in order past the eighth).
    static func color(_ index: Int) -> Color {
        series[index % series.count].color
    }
}
