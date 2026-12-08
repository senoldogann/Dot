import DotEngine
import XCTest

@testable import DotNext

/// Item 2187: forgetting the key (Pair again, Forget the key) always ends on the pairing screen, with an engine running and
/// a push task that ignores cancellation (as ActivityKit's sequences do on a real phone), and with no engine at all; the
/// key and the address are gone after it.
@MainActor
final class ForgetTests: XCTestCase {
    /// A wait that only `release()` ends, whatever cancels the task it runs in.
    private final class Gate: @unchecked Sendable {
        private let lock: NSLock = NSLock()
        private var waiter: CheckedContinuation<Void, Never>?
        private var open: Bool = false

        func wait() async {
            await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
                lock.lock()
                if open {
                    lock.unlock()
                    continuation.resume()
                } else {
                    waiter = continuation
                    lock.unlock()
                }
            }
        }

        func release() {
            lock.lock()
            open = true
            let waiting: CheckedContinuation<Void, Never>? = waiter
            waiter = nil
            lock.unlock()
            waiting?.resume()
        }
    }

    func testForgettingARunningEngineEndsOnThePairingScreen() async throws {
        // A paired phone as the app keeps one: the key in the Keychain, the address in the group's defaults. Nobody
        // listens at the address: the engine starts and its requests fail, as against a Mac that refuses the key.
        XCTAssertNil(UserDefaults.standard.string(forKey: "DotNextHost"), "the debug host would start the engine instead")
        let host: DaemonHost = try XCTUnwrap(parseLoopbackDaemonHost("http://127.0.0.1:9"))
        HostStore().save(host)
        try PhoneKeyStore().save("a-key-the-mac-refuses")
        defer {
            HostStore().forget()
            do { try PhoneKeyStore().delete() } catch { XCTFail("the test's key could not be deleted: \(error)") }
        }
        let model: AppModel = AppModel()
        let push: PhonePush = PhonePush()
        model.bind(push: push)
        model.load()
        XCTAssertEqual(model.phase, .ready)
        XCTAssertNotNil(model.engine)
        XCTAssertNotNil(HostStore().load(loopbackAllowed: true))
        let gate: Gate = Gate()
        push.holdActivityWatch(Task { await gate.wait() })

        let done: XCTestExpectation = expectation(description: "forget() returns")
        Task {
            await model.forget()
            done.fulfill()
        }
        await fulfillment(of: [done], timeout: 5)
        gate.release()

        XCTAssertEqual(model.phase, .unpaired)
        XCTAssertNil(model.engine)
        XCTAssertNil(model.host)
        XCTAssertNil(HostStore().load(loopbackAllowed: true))
        XCTAssertNil(try PhoneKeyStore().read())
    }

    func testForgettingWithNoEngineStillEndsOnThePairingScreen() async {
        let model: AppModel = AppModel()
        model.showSettingsFixture(.keyRefused)
        XCTAssertEqual(model.phase, .ready)
        XCTAssertNil(model.engine)

        await model.forget()

        XCTAssertEqual(model.phase, .unpaired)
        XCTAssertNil(model.macName)
    }

    /// Item 2957: an address that did not prove it holds the key (a phone removed on the Mac gets a proof under another
    /// secret) has the refused key's way on: a pair link opens pairing at once, with the link's Mac and code.
    func testAPairLinkWhileTheAddressDidNotProveTheKeyOpensPairingAtOnce() async throws {
        let model: AppModel = AppModel()
        var unproven: EngineSnapshot = .empty
        unproven.transport = .notYourDot
        model.showFixture(unproven, mac: "MacBook Air")
        XCTAssertEqual(model.phase, .ready)

        model.open(url: try XCTUnwrap(URL(string: "dotnext://pair?host=https%3A%2F%2Fmac.tail0a1b2.ts.net&code=7KQ2M9XD")))

        XCTAssertTrue(model.forgetting, "no \"pair with another Mac?\" asked: the key is forgotten at once")
        for _ in 0..<100 where model.phase != .unpaired { try await Task.sleep(for: .milliseconds(20)) }
        XCTAssertEqual(model.phase, .unpaired)
        XCTAssertNotNil(model.pairingStartWaiting, "the pairing screen opens with the link's Mac and code")
    }
}
