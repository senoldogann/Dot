"""The two long chats of Dot's that ``e2e_chat_open.sh`` opens on the phone, made on its throwaway daemon.

Each chat, named "Long chat A" (B, C): a long streamed answer ("heavy:"), eight messages of twenty lines each, and a
last short message the test looks for ("last words of chat A"). Chat B ends with "helpers:", six helpers whose reports
are long; chat C with "waithelper:", a run that waits five minutes on a helper, so its Agents sheet is offered while the
test runs. Each message waits for the one before it to end, as a chat takes one at a time.

Usage: python3 e2e_chat_open_seed.py <daemon base URL>
"""

import json
import sys
import time
import urllib.request

TOKEN: str = "dotnext-e2e-token"
LINES: int = 20
LONG_MESSAGES: int = 8


def call(base: str, method: str, path: str, body: dict[str, str | bool] | None) -> dict[str, object]:
    """One call of the daemon's API with its main token; the JSON it answers."""
    data: bytes | None = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(base + path, data=data, method=method)
    request.add_header("Authorization", f"Bearer {TOKEN}")
    request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=30) as response:
        raw: bytes = response.read()
        answer: dict[str, object] = json.loads(raw) if raw else {}
        return answer


def send(base: str, goal: str, thread: str | None) -> str:
    """Starts a run of `goal` (in `thread`, or a new chat), waits for it to end, and returns its chat's id."""
    # No goal check: the throwaway home's review model is not reached, and a run it cannot check ends failed.
    body: dict[str, str | bool] = {"goal": goal, "goal_mode": False, "approvals": "yolo"}
    if thread is not None:
        body["thread_id"] = thread
    run: dict[str, object] = call(base, "POST", "/api/runs", body)
    run_id: str = str(run["id"])
    for _ in range(600):
        detail: dict[str, object] = call(base, "GET", f"/api/runs/{run_id}", None)
        if detail["active"] is False:
            return str(run["thread_id"])
        time.sleep(0.2)
    raise SystemExit(f"the run {run_id} of {goal[:40]!r} never ended")


def long_goal(chat: str, n: int) -> str:
    """A message of `LINES` lines, so the chat is long and its rows are of many heights."""
    return "\n".join(
        f"Message {n} of chat {chat}, line {line}: the notes of the week, kept in full." for line in range(LINES)
    )


def seed_chat(base: str, chat: str) -> str:
    """A long chat named "Long chat <chat>"; its thread's id."""
    thread: str = send(base, f"heavy: the report of chat {chat}", None)
    for n in range(LONG_MESSAGES):
        send(base, long_goal(chat, n), thread)
    send(base, f"last words of chat {chat}", thread)
    # A name the test finds in the Chats sheet, over the one the titler gives.
    call(base, "PATCH", f"/api/threads/{thread}", {"title": f"Long chat {chat}"})
    print(f"seeded chat {chat} thread={thread}")
    return thread


def main() -> None:
    base: str = sys.argv[1]
    seed_chat(base, "A")
    send(base, "helpers: the reports of chat B", seed_chat(base, "B"))
    # Chat C's newest run waits on a helper for five minutes, so its capsule offers the Agents sheet while the test
    # runs.
    third: str = seed_chat(base, "C")
    call(
        base,
        "POST",
        "/api/runs",
        {"goal": "waithelper: the helper of chat C", "goal_mode": False, "approvals": "yolo", "thread_id": third},
    )
    # The six helpers' reports stream for some seconds after their run ends.
    time.sleep(20)


if __name__ == "__main__":
    main()
