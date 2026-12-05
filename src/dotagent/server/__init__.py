"""The local HTTP interface: a JSON API, live event streams and the browser UI, reachable from this Mac only."""

# The ``source`` of the threads and runs that the UI starts.
UI_SOURCE: str = "ui"
# The ``source`` of the runs that ``dotx run`` starts.
CLI_SOURCE: str = "cli"
# The ``source`` of the runs that ``dotx run --review`` starts: the code reviews of the pre-push hook, whose chats no
# list shows (item 2464; ``dotagent.store.provenance.UNLISTED_CHAT_SOURCES``).
REVIEW_SOURCE: str = "review"
# The ``source`` of the runs a request spoken to Dot starts, in a Talk session (item 2652): the owner's message, whose
# messages, posts, releases and deletions wait for their tap on the screen in every mode.
VOICE_SOURCE: str = "voice"
# The sources of a message the owner sends in the app, typed or spoken (item 2652): every list of the owner's own
# sources that names the app's names both (``tests/unit/test_owner_sources.py``).
APP_MESSAGE_SOURCES: frozenset[str] = frozenset({UI_SOURCE, VOICE_SOURCE})
