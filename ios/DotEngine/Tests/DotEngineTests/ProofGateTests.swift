import Foundation
import XCTest

@testable import DotEngine

/// The proof gate (item 2950): the phone's key goes out only to a host that first proved it holds the key, once per
/// connection, and a host that does not prove it is sent nothing and stops the call with `.unproven`.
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
    nonisolated(unsafe) private static var log: [Seen] = []

    static func reset() {
        lock.withLock {
            held = [:]
            quiet = []
            log = []
        }
    }

    static func holds(_ key: String, at host: String) { lock.withLock { held[host] = key } }
    static func silent(at host: String) { lock.withLock { quiet.insert(host) } }
    static var seen: [Seen] { lock.withLock { log } }

    override class func canInit(with request: URLRequest) -> Bool { request.url?.host?.hasSuffix(".test") == true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    override func startLoading() {
        guard let url: URL = request.url, let host: String = url.host() else { return }
        var query: [String: String] = [:]
        for item in URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? [] { query[item.name] = item.value ?? "" }
        let (key, isQuiet): (String?, Bool) = Self.lock.withLock {
            Self.log.append(
                Seen(host: host, path: url.path, query: query, authorization: request.value(forHTTPHeaderField: "Authorization")))
            return (Self.held[host], Self.quiet.contains(host))
        }
        if isQuiet {
            client?.urlProtocol(self, didFailWithError: URLError(.cannotConnectToHost))
            return
        }
        let body: Data
        if url.path == "/api/proof" {
            let proof: String = expectedProof(key: key ?? "a key this phone does not hold", nonce: query["nonce"] ?? "")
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
