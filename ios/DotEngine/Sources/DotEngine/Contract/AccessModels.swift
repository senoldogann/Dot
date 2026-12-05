import Foundation

// Access (items 2622 and 2623, `dotagent.phone.access`): what iOS lets Dot Next reach, told to the Mac at
// `PUT /api/phone/access`, and where every row of the page stands, read at `GET /api/access`.

/// What iOS lets Dot Next do with one of the phone's own things, read without asking anything. Not every case is every
/// thing's: write-only is the calendars', limited the contacts', approximate the location's.
public enum PhonePermission: String, Codable, Sendable, Equatable {
    case allowed
    case writeOnly = "write_only"
    case limited
    case approximate
    case notAsked = "not_asked"
    case denied
    case restricted
}

/// The body of `PUT /api/phone/access`: no phone and no time, the key names the one and the Mac takes the other.
public struct AccessReport: Codable, Sendable, Equatable {
    public let calendars: PhonePermission
    public let reminders: PhonePermission
    public let contacts: PhonePermission
    public let location: PhonePermission

    public init(calendars: PhonePermission, reminders: PhonePermission, contacts: PhonePermission, location: PhonePermission) {
        self.calendars = calendars
        self.reminders = reminders
        self.contacts = contacts
        self.location = location
    }
}

/// A row of Access, by the daemon's id.
public enum AccessRowId: String, Codable, Sendable, Equatable, CaseIterable {
    case plugins, memory, asks, mail, calendar, contacts, reminders, passwords, devices, browser, location
}

/// Where a row stands, a key each client words (roadmap item 2623's catalogue). A state this app does not know yet (a
/// newer Mac) is `other`, drawn as a dash: never mistaken for one it knows.
public enum AccessState: Equatable, Sendable, Decodable {
    case added, none, notes, mode, freeMode, accounts, onMac
    case connected, whileOpen, writeOnly, approximate, limited
    case connect, offInSettings, restricted, unknown, noPhone
    case items, ownChrome, yourChrome, browserOff
    case other(String)

    private static let known: [String: AccessState] = [
        "added": .added, "none": .none, "notes": .notes, "mode": .mode, "free_mode": .freeMode, "accounts": .accounts,
        "on_mac": .onMac, "connected": .connected, "while_open": .whileOpen, "write_only": .writeOnly,
        "approximate": .approximate, "limited": .limited, "connect": .connect, "off_in_settings": .offInSettings,
        "restricted": .restricted, "unknown": .unknown, "no_phone": .noPhone, "items": .items, "own_chrome": .ownChrome,
        "your_chrome": .yourChrome, "browser_off": .browserOff,
    ]

    public init(from decoder: any Decoder) throws {
        let raw: String = try decoder.singleValueContainer().decode(String.self)
        self = Self.known[raw] ?? .other(raw)
    }

    /// Whether the state is a step the owner can take (drawn in the accent colour), rather than how things stand.
    public var isStep: Bool {
        switch self {
        case .connect, .offInSettings, .unknown, .noPhone, .onMac: true
        default: false
        }
    }

    /// The state of what iOS lets Dot Next do with a thing, as `dotagent.phone.access.permission_state` says it:
    /// `allowed` is `given` (connected, or while open for the location).
    public static func of(_ permission: PhonePermission, given: AccessState) -> AccessState {
        switch permission {
        case .allowed: given
        case .writeOnly: .writeOnly
        case .limited: .limited
        case .approximate: .approximate
        case .notAsked: .connect
        case .denied: .offInSettings
        case .restricted: .restricted
        }
    }
}

/// One row: its state, the count its state words, and the approval mode for `.mode`.
public struct AccessRow: Decodable, Sendable, Equatable {
    public let id: String
    public let state: AccessState
    public let count: Int?
    public let mode: String?

    public init(id: String, state: AccessState, count: Int?, mode: String?) {
        self.id = id
        self.state = state
        self.count = count
        self.mode = mode
    }
}

/// Which phone's report the iPhone rows are, when it came (seconds since 1970), and whether it is too old to trust.
public struct PhoneToldView: Decodable, Sendable, Equatable {
    public let name: String
    public let at: Double
    public let stale: Bool
}

/// `GET /api/access`: the rows in the page's order, Memory's notes to check, and whose report the iPhone rows are.
public struct AccessView: Decodable, Sendable, Equatable {
    public let rows: [AccessRow]
    public let toCheck: Int
    public let phone: PhoneToldView?

    public init(rows: [AccessRow], toCheck: Int, phone: PhoneToldView?) {
        self.rows = rows
        self.toCheck = toCheck
        self.phone = phone
    }

    enum CodingKeys: String, CodingKey {
        case rows, phone
        case toCheck = "to_check"
    }

    /// The row of `id`, if the Mac sent it.
    public func row(_ id: AccessRowId) -> AccessRow? { rows.first { $0.id == id.rawValue } }
}
