/// How many of the Mac's newest chats the chats list holds (item 2983): the Mac answers its newest hundred, and Show more at
/// the end of a chats list asks for a hundred more, up to the most the Mac answers. Pure.
public enum ChatListWindow {
    /// The window the list opens with: the Mac's own default.
    public static let first: Int = 100
    /// How many more chats one Show more asks for.
    public static let step: Int = 100
    /// The most chats the Mac's list answers (`GET /api/threads/view?limit=`).
    public static let most: Int = 500

    /// The window after a Show more.
    public static func next(after limit: Int) -> Int { min(limit + step, most) }

    /// Whether the Mac may hold chats beyond the `shown` ones: the list came back full at its `limit`, and the window can grow.
    public static func mayHaveMore(shown: Int, limit: Int) -> Bool { shown >= limit && limit < most }
}
