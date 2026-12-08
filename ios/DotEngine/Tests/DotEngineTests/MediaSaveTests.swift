import Foundation
import XCTest

@testable import DotEngine

/// A copy of a video or a sound kept for Save to Files (item 2849): written to disk as it arrives, stopped at a real byte
/// ceiling, and gone from the disk when it fails, is too long or is cancelled.
final class MediaSaveTests: XCTestCase {
    private static let host: String = "media.test"

    override func setUp() {
        super.setUp()
        MediaStandIn.reset()
    }

    private func api() -> DaemonAPI {
        let configuration: URLSessionConfiguration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [MediaStandIn.self]
        let session: URLSession = URLSession(configuration: configuration)
        return DaemonAPI(host: DaemonHost(name: Self.host, origin: URL(string: "https://\(Self.host)")!), key: "k", session: session, streamSession: session)
    }

    private func destination() -> URL {
        URL.temporaryDirectory.appending(path: "MediaSaveTests/\(UUID().uuidString)/clip.mp4")
    }

    override func tearDown() {
        try? FileManager.default.removeItem(at: URL.temporaryDirectory.appending(path: "MediaSaveTests"))
        super.tearDown()
    }

    func testTheBytesAreWrittenWholeAndInOrderToTheFile() async throws {
        let body: Data = Data((0..<300_000).map { UInt8($0 % 251) })
        MediaStandIn.answer(.body(body, length: Int64(body.count)))
        let file: URL = destination()
        try await api().saveFileMedia(path: "~/clip.mp4", to: file, limit: 1_000_000)
        XCTAssertEqual(try Data(contentsOf: file), body)
        XCTAssertEqual(MediaStandIn.seen.count, 1, "one request")
        XCTAssertTrue(MediaStandIn.seen.last?.hasPrefix("GET /api/files/media?") == true)
    }

    func testABodyLongerThanTheCeilingIsStoppedWhateverItsHeaderSaid() async throws {
        // The Mac says nothing of the length (-1), and sends more than the phone takes.
        MediaStandIn.answer(.body(Data(repeating: 7, count: 200_000), length: -1))
        let file: URL = destination()
        do {
            try await api().saveFileMedia(path: "a.mp4", to: file, limit: 100_000)
            XCTFail("a body over the ceiling is refused")
        } catch {
            XCTAssertEqual(error, .tooLarge(limit: 100_000))
        }
        XCTAssertFalse(FileManager.default.fileExists(atPath: file.path), "no partial file is left")
    }

    func testALengthOverTheCeilingIsRefusedBeforeAnyByteIsWritten() async throws {
        MediaStandIn.answer(.body(Data(repeating: 1, count: 10), length: 5_000_000))
        let file: URL = destination()
        do {
            try await api().saveFileMedia(path: "a.mp4", to: file, limit: 1_000_000)
            XCTFail("a length over the ceiling is refused")
        } catch {
            XCTAssertEqual(error, .tooLarge(limit: 1_000_000))
        }
        XCTAssertFalse(FileManager.default.fileExists(atPath: file.path))
    }

    func testARefusedRequestWritesNothing() async throws {
        MediaStandIn.answer(.status(404, #"{"detail":"Not on the Mac"}"#))
        let file: URL = destination()
        do {
            try await api().saveFileMedia(path: "gone.mp4", to: file, limit: 1_000_000)
            XCTFail("a 404 is refused")
        } catch {
            guard case .request(let request) = error else { return XCTFail("\(error)") }
            XCTAssertEqual(request.statusCode, 404)
        }
        XCTAssertFalse(FileManager.default.fileExists(atPath: file.path))
    }

    func testAStreamThatBreaksOffLeavesNoPartialFile() async throws {
        MediaStandIn.answer(.breaksAfter(Data(repeating: 3, count: 150_000)))
        let file: URL = destination()
        do {
            try await api().saveFileMedia(path: "a.mp4", to: file, limit: 1_000_000)
            XCTFail("a broken stream is a failure")
        } catch {
            guard case .request(.transport) = error else { return XCTFail("\(error)") }
        }
        XCTAssertFalse(FileManager.default.fileExists(atPath: file.path), "the 150,000 bytes that came are not kept")
    }

    func testCancellingStopsTheTransferAndRemovesTheFile() async throws {
        MediaStandIn.answer(.stalls(after: Data(repeating: 9, count: 200_000)))
        let file: URL = destination()
        let client: DaemonAPI = api()
        let save: Task<Result<Void, MediaSaveFailure>, Never> = Task {
            do throws(MediaSaveFailure) {
                try await client.saveFileMedia(path: "a.mp4", to: file, limit: 10_000_000)
                return .success(())
            } catch {
                return .failure(error)
            }
        }
        // Wait until the file holds what came, then close the sheet.
        for _ in 0..<200 where !(FileManager.default.fileExists(atPath: file.path)) { try await Task.sleep(for: .milliseconds(25)) }
        XCTAssertTrue(FileManager.default.fileExists(atPath: file.path), "the copy is under way")
        save.cancel()
        let result: Result<Void, MediaSaveFailure> = await save.value
        guard case .failure(.cancelled) = result else { return XCTFail("a closed sheet cancels the copy, got \(result)") }
        XCTAssertFalse(FileManager.default.fileExists(atPath: file.path), "a cancelled copy leaves nothing")
    }
}

/// A daemon that answers the media route as a test says: a body, a status, a stream that breaks off or one that stalls.
final class MediaStandIn: URLProtocol, @unchecked Sendable {
    enum Answer: Sendable {
        case body(Data, length: Int64)
        case status(Int, String)
        case breaksAfter(Data)
        case stalls(after: Data)
    }

    private static let lock: NSLock = NSLock()
    nonisolated(unsafe) private static var next: Answer = .status(404, "")
    nonisolated(unsafe) private static var log: [String] = []

    static func reset() { lock.withLock { next = .status(404, ""); log = [] } }
    static func answer(_ answer: Answer) { lock.withLock { next = answer } }
    static var seen: [String] { lock.withLock { log } }

    override class func canInit(with request: URLRequest) -> Bool { request.url?.host == "media.test" }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    override func startLoading() {
        guard let url: URL = request.url else { return }
        // The proof gate's ask (item 2950), answered and not counted among the media requests.
        if url.path == "/api/proof" {
            let nonce: String = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first { $0.name == "nonce" }?.value ?? ""
            client?.urlProtocol(self, didReceive: HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": "application/json"])!, cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: Data("{\"proof\":\"\(expectedProof(key: "k", nonce: nonce))\"}".utf8))
            client?.urlProtocolDidFinishLoading(self)
            return
        }
        let answer: Answer = Self.lock.withLock {
            Self.log.append("\(request.httpMethod ?? "GET") \(url.path)?\(url.query ?? "")")
            return Self.next
        }
        func respond(_ code: Int, length: Int64?) {
            var headers: [String: String] = ["Content-Type": "video/mp4"]
            if let length, length >= 0 { headers["Content-Length"] = String(length) }
            client?.urlProtocol(self, didReceive: HTTPURLResponse(url: url, statusCode: code, httpVersion: "HTTP/1.1", headerFields: headers)!, cacheStoragePolicy: .notAllowed)
        }
        switch answer {
        case .body(let data, let length):
            respond(200, length: length)
            client?.urlProtocol(self, didLoad: data)
            client?.urlProtocolDidFinishLoading(self)
        case .status(let code, let text):
            respond(code, length: nil)
            client?.urlProtocol(self, didLoad: Data(text.utf8))
            client?.urlProtocolDidFinishLoading(self)
        case .breaksAfter(let data):
            respond(200, length: nil)
            client?.urlProtocol(self, didLoad: data)
            client?.urlProtocol(self, didFailWithError: URLError(.networkConnectionLost))
        case .stalls(let data):
            respond(200, length: nil)
            client?.urlProtocol(self, didLoad: data)
        }
    }
}
