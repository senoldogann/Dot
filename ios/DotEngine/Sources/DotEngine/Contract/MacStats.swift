import Foundation

/// `GET /api/system/stats` (`server.macstats.MacStats`, item 2834): the Mac's processor load as a percent of all its
/// cores, the memory in use and in all, and the free and the whole space of the volume Dot's home is on, named (the
/// name, never a path). Read only; the daemon keeps one reading for two seconds.
public struct MacStats: Codable, Sendable, Hashable {
    public let cpuPercent: Double
    public let memoryUsedBytes: Int64
    public let memoryTotalBytes: Int64
    public let diskFreeBytes: Int64
    public let diskTotalBytes: Int64
    public let volume: String

    public init(cpuPercent: Double, memoryUsedBytes: Int64, memoryTotalBytes: Int64, diskFreeBytes: Int64, diskTotalBytes: Int64, volume: String) {
        self.cpuPercent = cpuPercent
        self.memoryUsedBytes = memoryUsedBytes
        self.memoryTotalBytes = memoryTotalBytes
        self.diskFreeBytes = diskFreeBytes
        self.diskTotalBytes = diskTotalBytes
        self.volume = volume
    }

    enum CodingKeys: String, CodingKey {
        case volume
        case cpuPercent = "cpu_percent"
        case memoryUsedBytes = "memory_used_bytes"
        case memoryTotalBytes = "memory_total_bytes"
        case diskFreeBytes = "disk_free_bytes"
        case diskTotalBytes = "disk_total_bytes"
    }
}

/// The three rows of "Mac at a glance" as the sheet shows them (the web's `macstatswords.js`, item 2834): each its
/// bar's fill (0 to 1) and the figures its words are made of, written as `locale` writes them. Memory counts in 1024s,
/// as the Mac's memory is named (a "16 GB" Mac); the disk in 1000s, as Finder and About This Mac count it.
public struct MacStatFigures: Equatable, Sendable {
    public let cpuRatio: Double
    /// "42%" ("%42" in Turkish).
    public let cpuPercent: String
    public let memoryRatio: Double
    public let memoryUsed: String
    public let memoryTotal: String
    /// The share of the disk in use; its words say what is free.
    public let diskRatio: Double
    public let diskFree: String
    public let diskTotal: String
    public let volume: String

    public init(_ stats: MacStats, locale: Locale) {
        let cpu: Double = min(max(stats.cpuPercent, 0), 100)
        cpuRatio = cpu / 100
        cpuPercent = (cpu / 100).formatted(.percent.precision(.fractionLength(0)).locale(locale))
        memoryRatio = Self.fraction(stats.memoryUsedBytes, of: stats.memoryTotalBytes)
        memoryUsed = Self.size(stats.memoryUsedBytes, base: 1024, locale: locale)
        memoryTotal = Self.size(stats.memoryTotalBytes, base: 1024, locale: locale)
        diskRatio = 1 - Self.fraction(stats.diskFreeBytes, of: stats.diskTotalBytes)
        diskFree = Self.size(stats.diskFreeBytes, base: 1000, locale: locale)
        diskTotal = Self.size(stats.diskTotalBytes, base: 1000, locale: locale)
        volume = stats.volume
    }

    /// `part` of `whole` from 0 to 1; 0 when there is no whole.
    public static func fraction(_ part: Int64, of whole: Int64) -> Double {
        whole > 0 ? min(max(Double(part) / Double(whole), 0), 1) : 0
    }

    /// A size in the unit that reads best, one decimal: "10.3 GB", "1.0 TB"; under a gigabyte, megabytes ("512.0 MB").
    /// The number is written as `locale` writes it ("10,3 GB" in Turkish).
    public static func size(_ bytes: Int64, base: Double, locale: Locale) -> String {
        let units: [String] = ["MB", "GB", "TB"]
        let value: Double = Double(max(bytes, 0))
        // MB, GB and TB are the second, third and fourth powers of the base.
        let index: Int = value < pow(base, 3) ? 0 : value >= pow(base, 4) ? 2 : 1
        let figure: Double = value / pow(base, Double(index + 2))
        return "\(figure.formatted(.number.precision(.fractionLength(1)).locale(locale))) \(units[index])"
    }
}
