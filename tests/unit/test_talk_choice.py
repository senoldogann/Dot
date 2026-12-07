"""What the call screen chose (item 2767): the voice and the pace ride on the Talk socket's ``voice`` value, only listed
names get through, a pace is told to the voice model as a line of its instruction, and a call may have a second socket
of its own chat for the moment a voice or pace change takes."""

from dotagent.voice.talk_choice import PACES, VOICES, TalkChoice, pace_instruction, parse_choice
from dotagent.voice.talk_session import cadence_factory
from dotagent.voice.talk_tickets import (
    EMPTY,
    MOST_SOCKETS,
    TicketState,
    digest_of,
    ended,
    issued,
    redeemed,
)
from dotagent.voice.talk_words import WORDS


async def _send(_: object) -> None:
    return None


async def _work(_: str, __: object) -> str:
    return ""


def test_a_voice_and_a_pace_come_out_of_the_sockets_value() -> None:
    assert parse_choice(None) == TalkChoice()
    assert parse_choice("Kore") == TalkChoice("Kore", "normal")
    assert parse_choice("Puck:veryfast") == TalkChoice("Puck", "veryfast")
    assert parse_choice(":slow") == TalkChoice(None, "slow")


def test_a_name_or_a_pace_that_is_not_listed_is_left_out() -> None:
    assert parse_choice("Kore:warp") == TalkChoice("Kore", "normal")
    assert parse_choice("../../etc:fast") == TalkChoice(None, "fast")
    assert parse_choice("kore") == TalkChoice(None, "normal")
    assert parse_choice("") == TalkChoice()


def test_the_page_lists_eight_voices_four_of_each_kind_and_four_paces() -> None:
    assert VOICES == ("Kore", "Aoede", "Leda", "Zephyr", "Charon", "Fenrir", "Puck", "Orus")
    assert PACES == ("slow", "normal", "fast", "veryfast")


def test_a_pace_is_a_line_for_the_model_in_the_calls_language_and_the_normal_pace_adds_none() -> None:
    for language in ("en", "tr"):
        assert pace_instruction(language, "normal") == ""
        lines: set[str] = {pace_instruction(language, pace) for pace in ("slow", "fast", "veryfast")}
        assert len(lines) == 3 and "" not in lines
    assert "slower" in pace_instruction("en", "slow")
    assert "yavaş" in pace_instruction("tr", "slow")


def test_the_session_is_set_up_in_the_chosen_voice_with_the_pace_in_its_instruction() -> None:
    words = WORDS["en"]
    plain = cadence_factory("en", words, "model", "key", None)(_send, _send, _work)
    chosen = cadence_factory("en", words, "model", "key", None, TalkChoice("Puck", "fast"))(_send, _send, _work)
    before = plain._setup()["setup"]  # type: ignore[attr-defined]
    after = chosen._setup()["setup"]  # type: ignore[attr-defined]
    assert "speechConfig" not in before["generationConfig"]
    assert after["generationConfig"]["speechConfig"]["voiceConfig"] == {"prebuiltVoiceConfig": {"voiceName": "Puck"}}
    said: str = after["systemInstruction"]["parts"][0]["text"]
    assert said.endswith(pace_instruction("en", "fast").strip())
    assert pace_instruction("en", "fast").strip() not in before["systemInstruction"]["parts"][0]["text"]


def _open(thread: str = "chat-1") -> TicketState:
    first: TicketState | None = issued(EMPTY, digest_of("one"), thread, 100.0)
    assert first is not None
    return redeemed(first, "one", 101.0).state


def test_a_call_gets_a_second_socket_of_its_own_chat_for_a_change_and_no_third() -> None:
    open_call: TicketState = _open()
    assert issued(open_call, digest_of("a"), "chat-1", 102.0) is None, "a second call in the chat is still refused"
    assert issued(open_call, digest_of("a"), "chat-2", 102.0, joining=True) is None, "another chat is refused"
    joining: TicketState | None = issued(open_call, digest_of("a"), "chat-1", 102.0, joining=True)
    assert joining is not None and joining.talking_in == "chat-1"
    second = redeemed(joining, "a", 103.0)
    assert (second.thread_id, second.refused, second.state.sockets) == ("chat-1", None, MOST_SOCKETS)
    assert issued(second.state, digest_of("b"), "chat-1", 104.0, joining=True) is None, "never a third"


def test_the_call_is_over_with_its_last_socket_and_a_plain_ticket_does_not_join() -> None:
    both: TicketState = redeemed(
        issued(_open(), digest_of("a"), "chat-1", 102.0, joining=True) or EMPTY, "a", 103.0
    ).state
    assert ended(both).talking_in == "chat-1" and ended(both).sockets == 1
    assert ended(ended(both)).talking_in is None and ended(ended(both)).sockets == 0
    # A plain ticket issued before the call opened is refused once a call is open, as before.
    plain: TicketState | None = issued(EMPTY, digest_of("p"), "chat-1", 100.0)
    assert plain is not None
    busy: TicketState = TicketState(ticket=plain.ticket, talking_in="chat-1", sockets=1)
    assert redeemed(busy, "p", 101.0).refused == "talking"
