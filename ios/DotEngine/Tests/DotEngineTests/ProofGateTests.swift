import Foundation
import XCTest

@testable import DotEngine

/// The proof gate (item 2957): the phone's key goes out only to a host that first proved it holds the key, once per
/// connection until it fails, and a host that does not prove it is sent nothing and stops the call with `.unproven`.
final class ProofGateTests: XCTestCase {
    private static let key: String = "phone.0123456789ab." + String(repeating: "A", count: 43)

    override func setUp() {
        super.setUp()
        ProofStandIn.reset()
    }

    private func api(host: String) -> DaemonAPI {
        let configuration: URLSessionConfiguration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [ProofStandIn.self]
        let session: URLSession = URLSession(configuration: configuration)
        return DaemonAPI(host: DaemonHost(name: host, origin: URL(string: "https://\(host)")!), key: Self.key, session: session, streamSession: session)
    }

    func testTheKeyIsSentOnlyAfterTheHostProvesItHoldsIt() async throws {
        ProofStandIn.holds(Self.key, at: "one.test")
        _ = try await api(host: "one.test").status()
        let seen: [ProofStandIn.Seen] = ProofStandIn.seen
        XCTAssertEqual(seen.map(\.path), ["/api/proof", "/api/status"], "the proof is asked before the first request with the key")
        XCTAssertNil(seen.first?.authorization, "the proof itself carries no key")
        XCTAssertEqual(seen.first?.query["phone"], "0123456789ab", "a phone's key names its id, as the daemon's proof expects")
        XCTAssertEqual(seen.last?.authorization, "Bearer \(Self.key)")
    }

    func testTheProofIsKeptForTheConnection() async throws {
        ProofStandIn.holds(Self.key, at: "one.test")
        let daemon: DaemonAPI = api(host: "one.test")
        _ = try await daemon.status()
        _ = try await daemon.status()
        XCTAssertEqual(ProofStandIn.seen.filter { $0.path == "/api/proof" }.count, 1, "the second request pays nothing extra")
        XCTAssertEqual(ProofStandIn.seen.filter { $0.path == "/api/status" }.count, 2)
    }

    func testAHostThatDoesNotProveItIsSentNoKeyAndStopsTheCall() async {
        ProofStandIn.holds("phone.0123456789ab." + String(repeating: "B", count: 43), at: "moved.test")
        do {
            _ = try await api(host: "moved.test").status()
            XCTFail("an unproven host stops the call")
        } catch {
            XCTAssertEqual(error, .unproven(host: "moved.test"))
            XCTAssertFalse(error.isRetryable, "asking again will not make this address the owner's Dot")
        }
        XCTAssertEqual(ProofStandIn.seen.map(\.path), ["/api/proof"], "no request with the key was made")
        XCTAssertTrue(ProofStandIn.seen.allSatisfy { $0.authorization == nil }, "no request carried the key")
    }

    func testAPhoneRemovedOnTheMacIsUnprovenAndAskedToPairAgain() async {
        // The daemon answers a phone id it does not list with a proof under a random secret (`routes_system.py`).
        ProofStandIn.unlisted(at: "mac.test")
        do {
            _ = try await api(host: "mac.test").status()
            XCTFail("a removed phone's key is not proved")
        } catch {
            XCTAssertEqual(error, .unproven(host: "mac.test"))
            XCTAssertEqual(settingsFailure(error), .notYourDot)
            XCTAssertEqual(deliveryVerdict(error, failures: 1), .hold, "the outbox holds, never refuses, for it")
        }
        XCTAssertTrue(ProofStandIn.seen.allSatisfy { $0.authorization == nil }, "no request carried the key")
    }

    func testATransportFailureDropsTheProofSoAMovedNameIsProvedAgain() async throws {
        ProofStandIn.holds(Self.key, at: "mac.test")
        let daemon: DaemonAPI = api(host: "mac.test")
        _ = try await daemon.status()
        ProofStandIn.silent(at: "mac.test")
        do {
            _ = try await daemon.status()
            XCTFail("a silent host fails the call")
        } catch {
            guard case .transport = error else { return XCTFail("expected a transport failure, got \(error)") }
        }
        // The name now leads to another device, which holds another key.
        ProofStandIn.holds("phone.0123456789ab." + String(repeating: "B", count: 43), at: "mac.test")
        do {
            _ = try await daemon.status()
            XCTFail("the moved name is proved again and does not prove it")
        } catch {
            XCTAssertEqual(error, .unproven(host: "mac.test"))
        }
        let seen: [ProofStandIn.Seen] = ProofStandIn.seen
        XCTAssertEqual(seen.map(\.path), ["/api/proof", "/api/status", "/api/status", "/api/proof"])
        XCTAssertNil(seen.last?.authorization, "the moved name was sent no key")
    }

    func testABrokenStreamDropsTheProof() async throws {
        ProofStandIn.holds(Self.key, at: "mac.test")
        let daemon: DaemonAPI = api(host: "mac.test")
        _ = try await daemon.status()
        await daemon.connectionBroke()
        _ = try await daemon.status()
        XCTAssertEqual(ProofStandIn.seen.map(\.path), ["/api/proof", "/api/status", "/api/proof", "/api/status"])
    }

    func testADaemonWithNoProofRouteIsTooOldNotUnproven() async {
        ProofStandIn.proofStatus(404, body: #"{"detail":"Not Found"}"#, at: "old.test")
        do {
            _ = try await api(host: "old.test").status()
            XCTFail("a daemon with no proof is sent no key")
        } catch {
            XCTAssertEqual(error, .daemonTooOld(host: "old.test"))
            XCTAssertNil(error.statusCode, "never a 404 a caller would read as its own route's \"already gone\"")
            XCTAssertEqual(settingsFailure(error), .daemonTooOld, "Update Dot on your Mac")
            XCTAssertEqual(deliveryVerdict(error, failures: 1), .hold)
        }
        XCTAssertEqual(ProofStandIn.seen.map(\.path), ["/api/proof"])
    }

    func testAProofAnsweredAfterTheConnectionFailedIsNotKept() async throws {
        let gate: ProofGate = ProofGate()
        let asks: AskCount = AskCount()
        let (asked, askedTell): (AsyncStream<Void>, AsyncStream<Void>.Continuation) = AsyncStream.makeStream(of: Void.self)
        let (answer, answerTell): (AsyncStream<Void>, AsyncStream<Void>.Continuation) = AsyncStream.makeStream(of: Void.self)
        let ask: @Sendable () async throws(DaemonRequestError) -> Void = { () async throws(DaemonRequestError) -> Void in
            await asks.add()
            askedTell.yield()
            for await _ in answer { break }
        }
        let first: Task<Void, any Error> = Task { try await gate.prove(ask) }
        for await _ in asked { break }
        // The connection fails while the proof is on its way: the address may have moved meanwhile.
        await gate.forget()
        answerTell.yield()
        // The answer from before the failure is not kept: the same caller asks again before it sends the key.
        for await _ in asked { break }
        answerTell.yield()
        try await first.value
        try await gate.prove(ask)
        let count: Int = await asks.count
        XCTAssertEqual(count, 2, "the proof answered after the failure was asked again by its own caller, then kept")
    }

    func testADiagnoseProofThatDoesNotMatchDropsAProofKeptFromBefore() async throws {
        ProofStandIn.holds(Self.key, at: "mac.test")
        let daemon: DaemonAPI = api(host: "mac.test")
        _ = try await daemon.status()
        ProofStandIn.holds("phone.0123456789ab." + String(repeating: "B", count: 43), at: "mac.test")
        let outcome: ProofOutcome = await daemon.proveKey(nonce: "n1")
        XCTAssertEqual(outcome, .mismatch)
        do {
            _ = try await daemon.status()
            XCTFail("the address that failed to prove the key is sent nothing on the proof kept from before")
        } catch {
            XCTAssertEqual(error, .unproven(host: "mac.test"))
        }
        XCTAssertEqual(ProofStandIn.seen.filter { $0.path == "/api/status" }.count, 1, "no second request carried the key")
    }

    func testADiagnoseProofAnsweredAfterTheConnectionFailedIsNotKept() async throws {
        let gate: ProofGate = ProofGate()
        let before: Int = await gate.failureCount()
        await gate.forget()
        await gate.markProven(failuresBefore: before)
        let asks: AskCount = AskCount()
        try await gate.prove { () async throws(DaemonRequestError) -> Void in await asks.add() }
        let count: Int = await asks.count
        XCTAssertEqual(count, 1, "the late Diagnose answer did not stand for the connection, so the next request asked")
    }

    func testAnUnreadableOrRefusedProofStaysRetryableAndSendsNoKey() async throws {
        for (code, body) in [(200, "<html>a captive portal</html>"), (403, "forbidden by a proxy")] {
            ProofStandIn.reset()
            ProofStandIn.proofStatus(code, body: body, at: "odd.test")
            let daemon: DaemonAPI = api(host: "odd.test")
            do {
                _ = try await daemon.status()
                XCTFail("an unreadable proof stops the call")
            } catch {
                guard case .proofUnanswered(let host, _) = error else { return XCTFail("expected proofUnanswered for \(code), got \(error)") }
                XCTAssertEqual(host, "odd.test")
                XCTAssertTrue(error.isRetryable, "\(code) says nothing of whose address this is")
                XCTAssertNil(error.statusCode, "a proxy's 403 is not this phone's key refused")
            }
            XCTAssertTrue(ProofStandIn.seen.allSatisfy { $0.authorization == nil }, "no request carried the key")
            ProofStandIn.holds(Self.key, at: "odd.test")
            _ = try await daemon.status()
        }
    }

    func testReconnectingToAnotherAddressProvesAgain() async throws {
        ProofStandIn.holds(Self.key, at: "one.test")
        ProofStandIn.holds(Self.key, at: "two.test")
        _ = try await api(host: "one.test").status()
        _ = try await api(host: "two.test").status()
        let proofs: [ProofStandIn.Seen] = ProofStandIn.seen.filter { $0.path == "/api/proof" }
        XCTAssertEqual(proofs.map(\.host), ["one.test", "two.test"], "each connection proves its own host")
    }

    func testNoAnswerToTheProofIsATransportFailureNotAnUnprovenAddress() async {
        ProofStandIn.silent(at: "quiet.test")
        do {
            _ = try await api(host: "quiet.test").status()
            XCTFail("a silent host stops the call")
        } catch {
            guard case .transport = error else { return XCTFail("expected a transport failure, got \(error)") }
            XCTAssertTrue(error.isRetryable)
        }
        XCTAssertTrue(ProofStandIn.seen.allSatisfy { $0.authorization == nil }, "no request carried the key")
    }

    func testATransientProofStatusStaysRetryableAndSendsNoKey() async throws {
        ProofStandIn.proofStatus(502, at: "restarting.test")
        let daemon: DaemonAPI = api(host: "restarting.test")
        do {
            _ = try await daemon.status()
            XCTFail("a 502 on the proof stops the call")
        } catch {
            guard case .status(let path, let code, _) = error else {
                return XCTFail("expected a retryable status error, got \(error)")
            }
            XCTAssertEqual(path, "/api/proof")
            XCTAssertEqual(code, 502)
            XCTAssertTrue(error.isRetryable, "a restarting daemon or proxy 502 is retried, not halted as not your Dot")
        }
        XCTAssertEqual(ProofStandIn.seen.map(\.path), ["/api/proof"], "no request with the key was made")
        XCTAssertTrue(ProofStandIn.seen.allSatisfy { $0.authorization == nil }, "no request carried the key")
        // A failure is not cached: once the daemon answers with the right proof, the next request goes through.
        ProofStandIn.holds(Self.key, at: "restarting.test")
        _ = try await daemon.status()
        XCTAssertEqual(ProofStandIn.seen.map(\.path), ["/api/proof", "/api/proof", "/api/status"])
    }
}

private actor AskCount {
    private(set) var count: Int = 0
    func add() { count += 1 }
}

/// A host that answers `/api/proof` with the proof of the key it is told it holds, and `/api/status` plainly;
/// every request is kept with the key it carried, if any.
final class ProofStandIn: URLProtocol, @unchecked Sendable {
    struct Seen: Sendable {
        let host: String
        let path: String
        let query: [String: String]
        let authorization: String?
    }

    private static let lock: NSLock = NSLock()
    nonisolated(unsafe) private static var held: [String: String] = [:]
    nonisolated(unsafe) private static var quiet: Set<String> = []
    nonisolated(unsafe) private static var statusOverride: [String: (code: Int, body: String)] = [:]
    nonisolated(unsafe) private static var unlistedHosts: Set<String> = []
    nonisolated(unsafe) private static var log: [Seen] = []

    static func reset() {
        lock.withLock {
            held = [:]
            quiet = []
            statusOverride = [:]
            unlistedHosts = []
            log = []
        }
    }

    static func holds(_ key: String, at host: String) {
        lock.withLock {
            statusOverride.removeValue(forKey: host)
            quiet.remove(host)
            unlistedHosts.remove(host)
            held[host] = key
        }
    }
    static func silent(at host: String) { lock.withLock { _ = quiet.insert(host) } }
    static func proofStatus(_ code: Int, at host: String) { proofStatus(code, body: "bad gateway", at: host) }
    static func proofStatus(_ code: Int, body: String, at host: String) { lock.withLock { statusOverride[host] = (code, body) } }
    /// A daemon that does not list this phone: it answers with a proof under a secret of its own making.
    static func unlisted(at host: String) { lock.withLock { _ = unlistedHosts.insert(host) } }
    static var seen: [Seen] { lock.withLock { log } }

    override class func canInit(with request: URLRequest) -> Bool { request.url?.host?.hasSuffix(".test") == true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    override func startLoading() {
        guard let url: URL = request.url, let host: String = url.host() else { return }
        var query: [String: String] = [:]
        for item in URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? [] { query[item.name] = item.value ?? "" }
        let (key, isQuiet, override, isUnlisted): (String?, Bool, (code: Int, body: String)?, Bool) = Self.lock.withLock {
            Self.log.append(
                Seen(host: host, path: url.path, query: query, authorization: request.value(forHTTPHeaderField: "Authorization")))
            return (Self.held[host], Self.quiet.contains(host), Self.statusOverride[host], Self.unlistedHosts.contains(host))
        }
        if isQuiet {
            client?.urlProtocol(self, didFailWithError: URLError(.cannotConnectToHost))
            return
        }
        if url.path == "/api/proof", let override {
            client?.urlProtocol(
                self, didReceive: HTTPURLResponse(url: url, statusCode: override.code, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": "text/plain"])!,
                cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: Data(override.body.utf8))
            client?.urlProtocolDidFinishLoading(self)
            return
        }
        let body: Data
        if url.path == "/api/proof" {
            let secret: String = isUnlisted ? "phone.0123456789ab.\(UUID().uuidString)" : key ?? "a key this phone does not hold"
            let proof: String = expectedProof(key: secret, nonce: query["nonce"] ?? "")
            body = Data("{\"proof\":\"\(proof)\"}".utf8)
        } else {
            body = Data("{\"version\":\"0.1.0\",\"store_id\":\"store_1\"}".utf8)
        }
        client?.urlProtocol(
            self, didReceive: HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": "application/json"])!,
            cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: body)
        client?.urlProtocolDidFinishLoading(self)
    }
}
