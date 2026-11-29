import Foundation

/// What each of a message's `count` files shows in its bubble while the message goes (item 2109, pure): `nil` for a file
/// the Mac has (or for every file once the message left the outbox, `item` `nil`, or while it waits for the link or was
/// refused), else the share of it sent, 0 to 1: the file on its way by its progress, the ones after it at 0.
public func uploadShares(of item: OutboxItem?, count: Int, online: Bool) -> [Double?] {
    guard let item, item.phase != .failed, item.phase == .sending || online else { return Array(repeating: nil, count: count) }
    let done: Int = item.uploadedCount
    return (0..<count).map { index in
        if index < done { return nil }
        if index == done, let progress = item.attachmentUpload, progress.number == index + 1 { return Double(progress.percent) / 100 }
        return 0
    }
}
