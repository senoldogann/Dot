import Foundation

// The web links and the files an answer's words name (backlog LF1, made inline 2026-11-26): a link shows inline as its
// site's mark and a short form, a file as its kind's symbol and its name. The files are found by the web's own rules
// (`static/js/prose.js`, items 195, 1077, 1088): a path or a name in a code span, and a document's name in the words.

/// The longest path taken for a file (the web's `FILE_PATH_CHARS`).
let filePathCharacters: Int = 400

/// The site of `url` without a leading `www.`, lowercased; nil for an address with no host (pure).
public func bareSite(_ url: URL) -> String? {
    guard let host: String = url.host(percentEncoded: false)?.lowercased(), !host.isEmpty else { return nil }
    return host.hasPrefix("www.") ? String(host.dropFirst(4)) : host
}

/// How a link shows inline in an answer's words: a GitHub pull request or issue as its number (`#1012`) with the
/// GitHub mark, a GitHub repository as `owner/repo`, an account's page on a known service as its handle with the
/// service's mark (`ServiceRules.swift`), any other page as its bare site with the site's own icon.
public struct InlineLinkLabel: Sendable, Equatable {
    public enum Mark: Sendable, Equatable {
        case github
        case site(String)
        /// An account's page on a service Dot knows (the owner's look of 2026-11-28): the service's own mark.
        case service(KnownService)
    }

    public let text: String
    public let mark: Mark

    public init(text: String, mark: Mark) {
        self.text = text
        self.mark = mark
    }
}

/// The short form of `url` for an inline link, nil for an address with no host (pure).
public func inlineLinkLabel(_ url: URL) -> InlineLinkLabel? {
    guard let site: String = bareSite(url) else { return nil }
    if let profile: ServiceProfile = serviceProfile(url) { return InlineLinkLabel(text: profile.handle, mark: .service(profile.service)) }
    let parts: [String] = url.pathComponents.filter { $0 != "/" }
    if site == "github.com" {
        if parts.count >= 4, ["pull", "issues"].contains(parts[2]), Int(parts[3]) != nil { return InlineLinkLabel(text: "#" + parts[3], mark: .github) }
        if parts.count == 2 { return InlineLinkLabel(text: parts[0] + "/" + parts[1], mark: .github) }
        return InlineLinkLabel(text: site, mark: .github)
    }
    return InlineLinkLabel(text: site, mark: .site(site))
}

/// Whether a code span names a file the way the web shows one (`~/Desktop/report.pdf`, `notes/plan.md`) (pure).
public func codeNamesFile(_ span: String) -> Bool {
    span.count <= filePathCharacters && (wholeMatch(homeFilePath, span) || wholeMatch(namedFile, span) || wholeMatch(spacedFile, span))
}

/// Where the words `text` name a document (`summary.docx`, `~/Desktop/brief.md`), by the web's rule for words (pure).
public func fileWordRanges(_ text: String) -> [Range<String.Index>] {
    ranges(of: fileWord, in: text, group: 1).filter { text[$0].count <= filePathCharacters }
}

/// Where `text` tags a file with `#` (`#notes/plan.kt`, the owner's `#` picker): the path after the `#`, of any suffix,
/// for a tag with a folder in it or of a suffix files have (`#v1.2` and `#node.js` are no files) (pure).
public func taggedFileRanges(_ text: String) -> [Range<String.Index>] {
    ranges(of: taggedFile, in: text, group: 1).filter { range in
        let path: String = String(text[range])
        return path.count <= filePathCharacters && (path.contains("/") || wholeMatch(namedFile, path))
    }
}

/// Where `text` names a file in the owner's own words: a document, picture, video or sound by its name or path, or a file
/// tagged with `#`, in order, a word the tag also holds counted once (pure).
public func fileMentionRanges(_ text: String) -> [Range<String.Index>] {
    let tagged: [Range<String.Index>] = taggedFileRanges(text)
    let words: [Range<String.Index>] = fileWordRanges(text).filter { word in !tagged.contains { $0.overlaps(word) } }
    return (tagged + words).sorted { $0.lowerBound < $1.lowerBound }
}

/// Whether `path` is what a file reference of an answer or of the owner's words may name: a code span's file, a document
/// word or a `#` tag (pure).
public func namesFileReference(_ path: String) -> Bool {
    if codeNamesFile(path) || fileWordRanges(path).first == path.startIndex..<path.endIndex { return true }
    let tagged: String = "#" + path
    return taggedFileRanges(tagged).first == tagged.index(after: tagged.startIndex)..<tagged.endIndex
}

/// The path a link's address names when it is a file, not a web address: `[the report](~/Desktop/report.pdf)`, its angle
/// brackets and a `file://` taken off and its percent escapes read; nil for any other address (pure).
public func fileLinkTarget(_ destination: String) -> String? {
    var path: String = destination.trimmingCharacters(in: .whitespacesAndNewlines)
    if path.count >= 2, path.hasPrefix("<"), path.hasSuffix(">") { path = String(path.dropFirst().dropLast()) }
    let lowered: String = path.lowercased()
    if lowered.hasPrefix("http://") || lowered.hasPrefix("https://") { return nil }
    if lowered.hasPrefix("file://") { path = String(path.dropFirst("file://".count)) }
    path = path.removingPercentEncoding ?? path
    return codeNamesFile(path) ? path : nil
}

/// The files a finished tool call names, for chips under its row (item 2781): the path a tool that writes or reads one
/// file was given, then the files the lines of a result that say it made one name (`saved`, `exported`, `downloaded`),
/// each once, at most `most`. A listing's or a file's own lines say no such thing, so their files are not the step's (pure).
public func stepFilePaths(given: String?, result: String, most: Int) -> [String] {
    var paths: [String] = []
    if let given {
        let path: String = given.trimmingCharacters(in: .whitespacesAndNewlines)
        if !path.isEmpty, path.count <= filePathCharacters { paths.append(path) }
    }
    for line in result.split(whereSeparator: \.isNewline) {
        let words: String = String(line)
        guard wholeMatch(madeLine, words) else { continue }
        for range in fileMentionRanges(words) {
            let path: String = String(words[range])
            if !paths.contains(path) { paths.append(path) }
        }
    }
    return Array(paths.prefix(most))
}

/// The tools that write or read one file, by the path they are given (OpenCode's twins of them too).
private let fileTools: Set<String> = ["write_file", "edit_file", "read_file", "opencode_write", "opencode_edit", "opencode_patch", "opencode_multiedit", "opencode_read"]

/// The files a finished tool call names, at most `most` (`stepFilePaths`): a file tool's own path, and for any other tool
/// the files its result says it made. What a file tool says back is the file's text or a word of thanks, so it is not read
/// (pure).
public func stepFiles(_ entry: ToolEntry, most: Int = 4) -> [String] {
    guard entry.state == .done else { return [] }
    // A long output says what it made at its end; a row is drawn often, so only that end is read.
    guard fileTools.contains(entry.tool) else { return stepFilePaths(given: nil, result: String(entry.output.suffix(20_000)), most: most) }
    // The row's target is that path, cut in the middle when it is long (`helperStep`): the argument it came from is whole.
    var given: String? = entry.target.contains("…") ? nil : entry.target
    if given == nil {
        for line in entry.args.split(whereSeparator: \.isNewline) {
            for key in ["path: ", "file: ", "filePath: "] where line.hasPrefix(key) {
                let value: String = String(line.dropFirst(key.count))
                if middleCut(value.split(whereSeparator: \.isWhitespace).joined(separator: " "), 80) == entry.target { given = value }
            }
        }
    }
    return stepFilePaths(given: given, result: "", most: most)
}

/// Where the words `text` hold a bare web address, without the punctuation of the sentence it ends (pure).
public func webAddressRanges(_ text: String) -> [Range<String.Index>] {
    ranges(of: webAddress, in: text, group: 0).map { range in
        let written: String = String(text[range])
        let trimmed: String = trimmedAddress(written)
        return range.lowerBound..<text.index(range.lowerBound, offsetBy: trimmed.count)
    }
}

/// What kind of file a name is, by its suffix, for its icon (pure).
public enum AnswerFileKind: Sendable, Equatable {
    case image
    case video
    case audio
    case pdf
    case code
    case text
    case table
    case document
    case slides
    case page
    case other
}

public func answerFileKind(_ name: String) -> AnswerFileKind {
    let suffix: String = (name as NSString).pathExtension.lowercased()
    switch suffix {
    case "png", "jpg", "jpeg", "gif", "webp", "heic", "svg", "bmp", "tiff": return .image
    case "mp4", "mov", "m4v", "webm", "mkv": return .video
    case "mp3", "m4a", "wav", "aiff", "flac", "ogg", "aac": return .audio
    case "pdf": return .pdf
    case "py", "js", "mjs", "ts", "tsx", "jsx", "css", "sh", "rs", "go", "swift", "json", "yaml", "yml", "toml": return .code
    case "md", "markdown", "txt", "log": return .text
    case "csv", "tsv", "xls", "xlsx": return .table
    case "doc", "docx": return .document
    case "ppt", "pptx": return .slides
    case "html", "htm": return .page
    default: return .other
    }
}

// MARK: The rules

private let codeSuffixes: String =
    "md|markdown|html?|pdf|txt|csv|tsv|docx?|xlsx?|pptx?|json|ya?ml|toml|png|jpe?g|gif|webp|heic|svg|py|js|mjs|ts|tsx|jsx|css|sh|rs|go|swift|log|kt|java|cpp|sql|rb|xml|ini|plist|mp4|mov|m4v|webm|mkv|mp3|m4a|wav|aiff?|flac|ogg|aac"
private let wordSuffixes: String = "md|markdown|html?|pdf|txt|csv|docx|xlsx|pptx|png|jpe?g|gif|webp|heic|mp4|mov|m4v|webm|mkv|mp3|m4a|wav|aiff?|flac|ogg|aac"
/// A folder of a path from the home folder may have words of capitals after spaces, as the Mac's own do
/// (`Application Support`).
private let spacedFolder: String = #"[\w-][\w.-]*(?: [A-Z][\w.-]*)*/"#

private let webAddress: NSRegularExpression = regex(#"https?://[^\s<>()\[\]{}"'`|]+"#, caseless: true)
private let homeFilePath: NSRegularExpression = regex(#"^(~|/Users/[^/\s]+)/[^\n*?\[\]{}$<>|]*[^/\s*?\[\]{}$<>|]\.[A-Za-z0-9]{1,8}$"#, caseless: false)
private let namedFile: NSRegularExpression = regex(#"^(?:[\w-][\w.-]*/)*[\w-][\w.-]*\.(?:"# + codeSuffixes + ")$", caseless: true)
/// A name with spaces in it in a code span (`Q3 report.pdf`): a folder before it says it is a path, else its first word is a
/// capital or a digit, as a title's is, so that a command (`python main.py`) stays code.
private let spacedFile: NSRegularExpression = regex(
    #"^(?:(?:[\w-][\w.-]*/)+[\w-][\w.-]*|[A-Z0-9][\w.-]*)(?: [\w.-]+)+\.(?:"# + codeSuffixes + "|" + codeSuffixes.uppercased() + ")$", caseless: false)
/// A file tagged with `#` (the owner's picker): any suffix, the folder part as a document word's.
private let taggedFile: NSRegularExpression = regex(
    #"(?<![\w/&])#((?:~?/(?:"# + spacedFolder + #")*|(?:[\w-][\w.-]*/)*)[\w-][\w.-]*\.[A-Za-z][A-Za-z0-9]{0,7})(?![\w/-])"#, caseless: false)
/// A line of a tool's result that says it made a file.
private let madeLine: NSRegularExpression = regex(
    #"\b(?:saved|wrote|written|created|exported|downloaded|recorded|generated|rendered|stored|converted|output|path)\b"#, caseless: true)
private let fileWord: NSRegularExpression = regex(
    #"(?<![\w./~@:-])((?:~?/(?:"# + spacedFolder + #")*|(?:[\w-][\w.-]*/)*)[\w-][\w.-]*\.(?:"# + wordSuffixes + "|"
        + wordSuffixes.uppercased() + #"))(?![\w/-])"#,
    caseless: false)

private func regex(_ pattern: String, caseless: Bool) -> NSRegularExpression {
    do {
        return try NSRegularExpression(pattern: pattern, options: caseless ? [.caseInsensitive] : [])
    } catch {
        preconditionFailure("an answer rule's pattern does not compile: \(pattern): \(error)")
    }
}

private func ranges(of pattern: NSRegularExpression, in text: String, group: Int) -> [Range<String.Index>] {
    pattern.matches(in: text, range: NSRange(text.startIndex..., in: text)).compactMap { Range($0.range(at: group), in: text) }
}

/// Whether `pattern` matches in `text` (the patterns that must take the whole text are anchored).
private func wholeMatch(_ pattern: NSRegularExpression, _ text: String) -> Bool {
    pattern.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) != nil
}

/// An address as written, without the punctuation of the sentence it ends (`https://a.com.` → `https://a.com`).
private func trimmedAddress(_ written: String) -> String {
    var address: Substring = Substring(written)
    while let last: Character = address.last, ".,;:!?*_".contains(last) { address = address.dropLast() }
    return String(address)
}
