import Foundation

/// A products card a run showed in the conversation (`show_cards`, kind `products`, item 2123): the items the daemon's
/// `Products` model checked (`src/dotagent/tools/cards.py`), read again here so that a malformed item is left out and a
/// card with none left is not drawn.
public struct ShownProducts: Sendable, Equatable {
    public struct Item: Sendable, Equatable, Identifiable {
        /// Its place in the card, which the sheet swipes by.
        public let id: Int
        public let title: String
        public let price: Double
        public let currency: String
        public let store: String
        /// The product's page: an https address of a named host with no user or password in it.
        public let url: URL
        /// The photo the daemon stored (`GET /api/images/{name}`), if the run gave one.
        public let image: String?
        public let storeIcon: String?
        public let note: String?
    }

    public let title: String
    public let items: [Item]

    static let maxItems: Int = 12

    /// The products cards of a `cards_shown` event, in their order; every other card is left out.
    public static func cards(of event: EventRecord) -> [ShownProducts] {
        guard event.kind == "cards_shown", let cards: [JSONValue] = event.data["cards"]?.array else { return [] }
        return cards.compactMap(ShownProducts.init(card:))
    }

    init?(card: JSONValue) {
        guard card["kind"]?.string == "products",
            let title: String = card["title"]?.string, !title.isEmpty,
            let listed: [JSONValue] = card["items"]?.array, (1...Self.maxItems).contains(listed.count)
        else { return nil }
        let items: [Item] = listed.enumerated().compactMap { index, entry in Self.item(entry, at: index) }
        guard !items.isEmpty else { return nil }
        self.title = title
        // Renumbered after a malformed item was left out, so that a place is an index of `items`.
        self.items = items.enumerated().map { index, item in
            Item(
                id: index, title: item.title, price: item.price, currency: item.currency, store: item.store, url: item.url,
                image: item.image, storeIcon: item.storeIcon, note: item.note)
        }
    }

    private static func item(_ entry: JSONValue, at index: Int) -> Item? {
        guard let title: String = entry["title"]?.string, !title.isEmpty,
            let price: Double = entry["price"]?.double, price.isFinite, price >= 0,
            let currency: String = entry["currency"]?.string, currency.wholeMatch(of: /[A-Z]{3}/) != nil,
            let store: String = entry["store"]?.string, !store.isEmpty,
            let address: String = entry["url"]?.string, let url: URL = productLink(address)
        else { return nil }
        return Item(
            id: index, title: title, price: price, currency: currency, store: store, url: url,
            image: storedName(entry["image"]?.string), storeIcon: storedName(entry["store_icon"]?.string),
            note: entry["note"]?.string.flatMap { $0.isEmpty ? nil : $0 })
    }
}

/// `address` as a product's page the phone may open: https, a named host, no user or password, no spaces (pure).
public func productLink(_ address: String) -> URL? {
    guard !address.contains(where: { $0.isWhitespace || $0.asciiValue.map { $0 < 0x20 } == true }),
        let parts: URLComponents = URLComponents(string: address),
        parts.scheme?.lowercased() == "https", let host: String = parts.host, !host.isEmpty,
        parts.user == nil, parts.password == nil
    else { return nil }
    return parts.url
}

/// A name the daemon gives a stored image (24 hex digits and a raster's extension), or `nil` for anything else (pure).
func storedName(_ name: String?) -> String? {
    guard let name, name.wholeMatch(of: /[0-9a-f]{24}\.(png|jpg|webp|gif)/) != nil else { return nil }
    return name
}

/// The price in `locale` and the product's currency, a whole price with no cents ("€2,709", "€3,599.99"), as the web
/// draws it (`products.js`'s `productPrice`) (pure).
public func productPrice(_ price: Double, currency: String, locale: Locale) -> String {
    let digits: Int = price.rounded() == price ? 0 : 2
    return price.formatted(.currency(code: currency).locale(locale).precision(.fractionLength(digits)))
}

/// The quote a question about the product carries (the composer's "> quote", item 1972): its title; its price, store,
/// note and site on one line, as the web writes it (`productQuote`). The sheet shows these words over its box before
/// the owner sends, so nothing the run wrote rides on the owner's message unseen: the site is the link's host alone,
/// never its whole address (pure).
public func productQuote(_ item: ShownProducts.Item, locale: Locale) -> String {
    let facts: String = [
        productPrice(item.price, currency: item.currency, locale: locale), item.store, item.note ?? "", item.url.host(percentEncoded: false) ?? "",
    ]
    .filter { !$0.isEmpty }.joined(separator: " · ")
    return [item.title, facts]
        .map { "> " + $0.split(whereSeparator: \.isWhitespace).joined(separator: " ") }
        .joined(separator: "\n")
}

/// The quote's words as the sheet shows them over its box: its lines without their "> " (pure).
public func productQuoteShown(_ item: ShownProducts.Item, locale: Locale) -> String {
    productQuote(item, locale: locale).split(separator: "\n").map { String($0.dropFirst(2)) }.joined(separator: "\n")
}

/// The message the sheet's box sends: the product's quote, a blank line, then the owner's words (pure).
public func productQuestion(_ item: ShownProducts.Item, words: String, locale: Locale) -> String {
    productQuote(item, locale: locale) + "\n\n" + words.trimmingCharacters(in: .whitespacesAndNewlines)
}
