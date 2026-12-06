import XCTest

@testable import DotNext

/// Issue 1868: the typing meter's flush ends the separate frame meter the sample started, whichever way the sample ends.
/// The failing sequence is a flush before the first sampled display frame: it timed no key, so the early return used to
/// leave the display link and its probe running for good.
@MainActor
final class TypeMeterTests: XCTestCase {
    func testAFlushWithNoSampledFrameEndsTheFrameMeter() {
        TypeMeter.frames.start()
        XCTAssertTrue(TypeMeter.frames.isRunning, "the sample's frame meter runs")
        TypeMeter.shared.write()
        XCTAssertFalse(TypeMeter.frames.isRunning, "a flush with no sampled frame stops it, not only one with frames to write")
    }
}
