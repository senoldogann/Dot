import SwiftUI

extension Color {
    /// An sRGB colour from `0xRRGGBB`.
    init(hex: UInt32, opacity: Double = 1) {
        self.init(.sRGB, red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255, blue: Double(hex & 0xFF) / 255, opacity: opacity)
    }
}

/// The call screen's background (item 2767; the web's `.call-backdrop`): the theme's plain surface, pure black (an OLED
/// draws none), or one of five living backgrounds, soft and slow, never busy behind the face and the words. A living one
/// is a `MeshGradient` whose points drift (the GPU's work), a few faint lights over it, and, where the sky has them,
/// stars or snow-light drawn in one `Canvas`. It moves only while `moving`: under Reduce Motion, and while the screen is
/// not in view, it is a still frame, and its timeline is paused.
struct CallBackdrop: View {
    let background: TalkBackground
    let moving: Bool
    /// How much quicker than the screen's own slow pace it runs: the sheet's previews run it faster, to be seen.
    var speed: Double = 1
    var framesPerSecond: Double = 30

    var body: some View {
        switch background {
        case .plain: Tone.ground
        case .dark: Color.black
        case .aurora, .polarNight, .midnightSun, .nebula, .sea:
            if let look = background.look {
                LivingBackdrop(look: look, moving: moving, speed: speed, interval: 1 / framesPerSecond)
            }
        }
    }
}

private struct LivingBackdrop: View {
    let look: BackdropLook
    let moving: Bool
    let speed: Double
    let interval: Double
    /// The moment a still frame shows: a settled one, not the first.
    private static let stillTime: Double = 40

    var body: some View {
        TimelineView(.animation(minimumInterval: interval, paused: !moving)) { context in
            let time: Double = moving ? context.date.timeIntervalSinceReferenceDate * speed : Self.stillTime
            ZStack {
                MeshGradient(
                    width: 3, height: 3, points: look.points(at: time), colors: look.mesh.map { Color(hex: $0) },
                    background: Color(hex: look.base), smoothsColors: true)
                ForEach(look.glows.indices, id: \.self) { index in
                    GlowLayer(glow: look.glows[index], time: time)
                }
                if look.curtains { Curtains(time: time) }
                if look.patches { Patches(time: time) }
                if look.stars { Stars(time: time) }
                if look.snow { Snow(time: time) }
            }
        }
        .allowsHitTesting(false)
    }
}

/// A radial light that drifts a little and breathes.
private struct GlowLayer: View {
    let glow: BackdropGlow
    let time: Double

    var body: some View {
        GeometryReader { geometry in
            let size: CGSize = geometry.size
            let sway: Double = sin(time * glow.rate + glow.phase)
            let breath: Double = 1 + 0.06 * sin(time * glow.rate * 1.7 + glow.phase)
            let radius: CGFloat = max(size.width, size.height) * glow.radius * breath
            RadialGradient(
                colors: [Color(hex: glow.hex, opacity: glow.alpha), Color(hex: glow.hex, opacity: 0)],
                center: .center, startRadius: 0, endRadius: radius
            )
            .frame(width: radius * 2, height: radius * 2)
            .position(x: size.width * (glow.x + glow.drift * sway), y: size.height * glow.y)
        }
    }
}

/// Tall soft columns of green, teal and violet that sway: the northern lights' bands.
private struct Curtains: View {
    let time: Double
    private static let bands: [(hex: UInt32, x: Double, width: Double, rate: Double, phase: Double)] = [
        (0x2DD4A0, 0.22, 0.34, 0.050, 0.0), (0x14B8A6, 0.50, 0.30, 0.042, 1.7), (0x34D399, 0.76, 0.28, 0.057, 3.1),
        (0x8B5CF6, 0.62, 0.36, 0.036, 4.4), (0xA78BFA, 0.12, 0.26, 0.048, 5.2),
    ]

    var body: some View {
        Canvas { context, size in
            for band in Self.bands {
                let centre: CGFloat = size.width * (band.x + 0.08 * sin(time * band.rate + band.phase))
                let width: CGFloat = size.width * band.width
                let rect: CGRect = CGRect(x: centre - width / 2, y: -size.height * 0.1, width: width, height: size.height * 0.72)
                let violet: Bool = band.hex == 0x8B5CF6 || band.hex == 0xA78BFA
                let alpha: Double = (0.07 + 0.03 * sin(time * band.rate * 1.9 + band.phase)) * (violet ? 0.8 : 1.0)
                context.fill(
                    Path(ellipseIn: rect),
                    with: .radialGradient(
                        Gradient(colors: [Color(hex: band.hex, opacity: alpha), Color(hex: band.hex, opacity: 0)]),
                        center: CGPoint(x: rect.midX, y: rect.midY), startRadius: 0, endRadius: rect.height / 2))
            }
        }
    }
}

/// Soft patches of light that wander on slow loops: what light does under water.
private struct Patches: View {
    let time: Double
    private static let patches: [(x: Double, y: Double, size: Double, rate: Double, phase: Double)] = [
        (0.20, 0.12, 0.34, 0.040, 0.0), (0.55, 0.08, 0.40, 0.034, 1.2), (0.84, 0.18, 0.30, 0.046, 2.3), (0.35, 0.34, 0.36, 0.037, 3.1),
        (0.70, 0.40, 0.32, 0.042, 4.0), (0.12, 0.52, 0.30, 0.039, 5.0), (0.50, 0.58, 0.38, 0.033, 5.9),
    ]

    var body: some View {
        Canvas { context, size in
            for patch in Self.patches {
                let diameter: CGFloat = size.width * patch.size
                let x: CGFloat = size.width * (patch.x + 0.05 * sin(time * patch.rate + patch.phase))
                let y: CGFloat = size.height * (patch.y + 0.03 * cos(time * patch.rate * 1.3 + patch.phase))
                let rect: CGRect = CGRect(x: x - diameter / 2, y: y - diameter / 2, width: diameter, height: diameter)
                context.fill(
                    Path(ellipseIn: rect),
                    with: .radialGradient(
                        Gradient(colors: [Color(hex: 0x7DD3FC, opacity: 0.06), Color(hex: 0x7DD3FC, opacity: 0)]),
                        center: CGPoint(x: rect.midX, y: rect.midY), startRadius: 0, endRadius: diameter / 2))
            }
        }
    }
}

/// The fractional part of `value`: a low-discrepancy scatter (the golden ratio's family) from a counter.
private func fraction(_ value: Double) -> Double { value.truncatingRemainder(dividingBy: 1) }

/// Faint stars in the upper sky that twinkle slowly.
private struct Stars: View {
    let time: Double
    /// Where the stars are: a fixed scatter, so that every frame and every launch draws the same sky.
    private static let field: [(x: Double, y: Double, radius: Double, alpha: Double, rate: Double, phase: Double)] = (0..<44).map { index in
        let step: Double = Double(index) + 1
        let sizeShare: Double = fraction(step * 0.618_034)
        let shine: Double = fraction(step * 0.381_966)
        let rate: Double = fraction(step * 0.414_214)
        return (x: fraction(step * 0.754_877_666), y: fraction(step * 0.569_840_291), radius: 0.6 + sizeShare * 0.9, alpha: 0.35 + shine * 0.4, rate: 0.25 + rate * 0.5, phase: step * 1.7)
    }

    var body: some View {
        Canvas { context, size in
            for star in Self.field {
                let twinkle: Double = 0.65 + 0.35 * sin(time * star.rate + star.phase)
                let rect: CGRect = CGRect(
                    x: star.x * size.width - star.radius, y: star.y * size.height * 0.7 - star.radius, width: star.radius * 2, height: star.radius * 2)
                context.fill(Path(ellipseIn: rect), with: .color(.white.opacity(star.alpha * twinkle)))
            }
        }
    }
}

/// Snow-light falling slowly, a little sideways: a few dozen specks, nearer ones quicker and larger.
private struct Snow: View {
    let time: Double
    private static let field: [(x: Double, y: Double, radius: Double, alpha: Double, fall: Double, sway: Double, phase: Double)] = (0..<40).map { index in
        let step: Double = Double(index) + 1
        let near: Double = fraction(step * 0.618_034)
        let sway: Double = fraction(step * 0.414_214)
        return (x: fraction(step * 0.754_877_666), y: fraction(step * 0.569_840_291), radius: 0.9 + near * 1.6, alpha: 0.25 + near * 0.3, fall: 0.006 + near * 0.007, sway: 0.2 + sway * 0.3, phase: step * 2.3)
    }

    var body: some View {
        Canvas { context, size in
            for speck in Self.field {
                let fell: Double = (speck.y + time * speck.fall).truncatingRemainder(dividingBy: 1)
                let x: CGFloat = (speck.x + 0.02 * sin(time * speck.sway + speck.phase)) * size.width
                let y: CGFloat = fell * (size.height + 20) - 10
                let rect: CGRect = CGRect(x: x - speck.radius, y: y - speck.radius, width: speck.radius * 2, height: speck.radius * 2)
                context.fill(Path(ellipseIn: rect), with: .color(Color(hex: 0xDBE7FF, opacity: speck.alpha)))
            }
        }
    }
}
