import CryptoKit
import Foundation
import Security

struct PreviewEnrollment: Codable, Equatable, Sendable {
    let phone: String
    let key: Data
}

enum PrivateTaskOutcome: String, Decodable, Sendable {
    case done, image, failed, waiting, blocked, partial, unverified

    var words: String {
        switch self {
        case .done: String(localized: "Task finished.", comment: "Private notification: a task completed")
        case .image: String(localized: "Made an image.", comment: "Private notification: a task produced an image")
        case .failed: String(localized: "The task failed.", comment: "Private notification: a task failed")
        case .waiting: String(localized: "Waiting for you", comment: "Live Activity: task needs the owner")
        case .blocked: String(localized: "The task could not continue.", comment: "Private notification: a task was blocked")
        case .partial: String(localized: "Part of the task is done.", comment: "Private notification: a task was partially completed")
        case .unverified: String(localized: "The result could not be verified.", comment: "Private notification: a task outcome was not verified")
        }
    }
}

struct PrivateTaskPreview: Decodable, Sendable {
    let bot: String
    let outcome: PrivateTaskOutcome
}

struct PrivatePreviewEnvelope: Sendable {
    let version: Int
    let issued: Int
    let box: String

    private static let info = "dot/phone/alert/v1"

    func opened(enrollment: PreviewEnrollment, route: String, now: Int) -> PrivateTaskPreview? {
        guard version == 1, issued > now - 300, issued <= now + 10, route.hasPrefix("#/runs/"),
            route.utf8.count <= 80, enrollment.key.count == 32, box.utf8.count <= 1_024,
            let data = Data(base64Encoded: box),
            let sealed = try? AES.GCM.SealedBox(combined: data)
        else { return nil }
        let key = HKDF<SHA256>.deriveKey(
            inputKeyMaterial: SymmetricKey(data: enrollment.key), info: Data(Self.info.utf8), outputByteCount: 32)
        let fields = [Self.info, enrollment.phone, route, String(issued)]
        let aad: Data = fields.reduce(into: Data()) { bytes, field in
            var length = UInt32(field.utf8.count).bigEndian
            bytes.append(withUnsafeBytes(of: &length) { Data($0) })
            bytes.append(contentsOf: field.utf8)
        }
        guard let clear = try? AES.GCM.open(sealed, using: key, authenticating: aad),
            let preview = try? JSONDecoder().decode(PrivateTaskPreview.self, from: clear),
            !preview.bot.isEmpty, preview.bot.utf8.count <= 160
        else { return nil }
        return preview
    }
}

/// A separate group from the pairing bearer; the preview key is available only while unlocked.
enum PreviewKeyStore {
    static let setting = "privateTaskNotificationPreviews"
    static let revocationPending = "privateTaskNotificationRevocationPending"

    // A preference is not proof the old key is gone. Keep the switch on and stop renewing its enrollment if deletion fails.
    static func changePreference(
        _ enabled: Bool, defaults: UserDefaults = .standard, revoke: () -> Bool = PreviewKeyStore.revoke
    ) {
        if enabled {
            guard !defaults.bool(forKey: revocationPending) else { return }
            defaults.set(true, forKey: setting)
        } else {
            let removed = revoke()
            defaults.set(!removed, forKey: revocationPending)
            if removed { defaults.set(false, forKey: setting) }
        }
    }

    static var wantsEnrollment: Bool {
        let defaults = UserDefaults.standard
        return defaults.bool(forKey: setting) && !defaults.bool(forKey: revocationPending)
    }
    private static let service = "dev.dotagent.phone.previews"

    private static func query(_ service: String, _ account: String? = nil) -> [CFString: Any]? {
        guard let group = Bundle.main.object(forInfoDictionaryKey: "DotPreviewAccessGroup") as? String else { return nil }
        var values: [CFString: Any] = [
            kSecClass: kSecClassGenericPassword, kSecAttrAccessGroup: group,
            kSecAttrService: service, kSecUseDataProtectionKeychain: true,
        ]
        if let account { values[kSecAttrAccount] = account }
        return values
    }

    static func read() -> PreviewEnrollment? {
        guard var values = query(service, "key") else { return nil }
        values[kSecReturnData] = true
        values[kSecMatchLimit] = kSecMatchLimitOne
        var item: CFTypeRef?
        guard SecItemCopyMatching(values as CFDictionary, &item) == errSecSuccess, let bytes = item as? Data else {
            return nil
        }
        return try? JSONDecoder().decode(PreviewEnrollment.self, from: bytes)
    }

    static func enroll(_ phone: String) -> PreviewEnrollment? {
        if let existing = read(), existing.phone == phone { return existing }
        guard var values = query(service, "key") else { return nil }
        let key = SymmetricKey(size: .bits256)
        let enrolled = PreviewEnrollment(phone: phone, key: key.withUnsafeBytes { Data($0) })
        guard let bytes = try? JSONEncoder().encode(enrolled) else { return nil }
        guard revoke() else { return nil }
        values[kSecValueData] = bytes
        values[kSecAttrAccessible] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        return SecItemAdd(values as CFDictionary, nil) == errSecSuccess ? enrolled : nil
    }

    static func revoke() -> Bool {
        guard let values = query(service, "key") else { return false }
        let status = SecItemDelete(values as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else { return false }
        // Old replay marks are harmless once the key is gone. The extension also prunes them as they expire.
        if let seen = query(service + ".seen") { SecItemDelete(seen as CFDictionary) }
        return true
    }

    /// The insert is atomic across invocations. Forget expired entries; when full, show the generic alert.
    static func accept(_ envelope: PrivatePreviewEnvelope, now: Int) -> Bool {
        let service = service + ".seen"
        guard let base = query(service), let box = Data(base64Encoded: envelope.box) else { return false }
        let digest = SHA256.hash(data: box).map { String(format: "%02x", $0) }.joined()
        var scan = base
        scan[kSecReturnAttributes] = true
        scan[kSecMatchLimit] = kSecMatchLimitAll
        var found: CFTypeRef?
        let status = SecItemCopyMatching(scan as CFDictionary, &found)
        guard status == errSecSuccess || status == errSecItemNotFound else { return false }
        let entries = found as? [[String: Any]] ?? []
        let before = Date(timeIntervalSince1970: TimeInterval(now - 320))
        var recent = 0
        for item in entries {
            if let date = item[kSecAttrCreationDate as String] as? Date, date < before,
                let account = item[kSecAttrAccount as String] as? String, let expired = query(service, account) {
                SecItemDelete(expired as CFDictionary)
            } else {
                recent += 1
            }
        }
        guard recent < 512, var mark = query(service, digest) else { return false }
        mark[kSecAttrAccessible] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        mark[kSecValueData] = Data()
        return SecItemAdd(mark as CFDictionary, nil) == errSecSuccess
    }
}
