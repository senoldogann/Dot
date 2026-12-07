import SwiftUI

/// Liquid Glass for floating chrome only (plan §3): the composer, the working capsule and its circle, toasts. Under
/// Reduce Transparency the glass becomes the opaque `glassFallback` fill; pages and cards never use this.
struct FloatingGlass<S: Shape>: ViewModifier {
    let shape: S
    let glass: Glass
    @Environment(\.accessibilityReduceTransparency) private var reduceTransparency: Bool

    func body(content: Content) -> some View {
        if reduceTransparency {
            content.background(Tone.glassFallback, in: shape)
        } else {
            content.glassEffect(glass, in: shape)
        }
    }
}

/// How opaque the composer's fill under its glass is (item 2756): enough that the transcript's text under it no longer
/// reads, little enough that the glass still tints with what scrolls under it.
let composerFill: Double = 0.88

extension View {
    /// Glass that only shows (a toast, a status).
    func floatingGlass<S: Shape>(in shape: S) -> some View {
        modifier(FloatingGlass(shape: shape, glass: .regular))
    }

    /// Glass that answers a touch (the composer, a capsule segment, the scroll-to-bottom circle).
    func interactiveGlass<S: Shape>(in shape: S) -> some View {
        modifier(FloatingGlass(shape: shape, glass: .regular.interactive()))
    }

    /// The composer's glass (item 2756): the interactive glass over the floating chrome's fill at `composerFill`, so that
    /// its own words (the field, its placeholder) read over the transcript scrolling under it. Clear glass let the
    /// transcript's text show through ("Message the team" over a message, the owner's report of 2026-12-07); the edge
    /// and the touch stay the glass's.
    func composerGlass<S: Shape>(in shape: S) -> some View {
        background(Tone.glassFallback.opacity(composerFill), in: shape).interactiveGlass(in: shape)
    }
}
