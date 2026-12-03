"""A sign-out the Keychain cuts short after the item that names the slot is gone (item 2506): signing out again removes
every piece left, past the gap the first try made, and the copy parked for Google's revoke stays until it is taken.
``security`` is an in-memory stand-in here: no test starts a process or touches a keychain."""

import asyncio
from pathlib import Path

import httpx
import pytest

from dotagent.core.errors import TokenPiecesLeftError
from dotagent.oauth.accounts import Accounts
from dotagent.oauth.keychain import Keychain
from dotagent.oauth.tokens import Tokens
from dotagent.store.db import Store

_NOT_FOUND: int = 44


class _Security:
    """The items ``security`` would keep, by account, and the one item whose removal fails while ``broken`` names it."""

    def __init__(self) -> None:
        self.items: dict[str, str] = {}
        self.broken: str | None = None

    def _one(self, words: list[str]) -> tuple[int, str, str]:
        account: str = words[words.index("-a") + 1]
        if words[0] == "add-generic-password":
            self.items[account] = words[words.index("-w") + 1]
            return 0, "", ""
        if words[0] == "find-generic-password":
            if account not in self.items:
                return _NOT_FOUND, "", "The specified item could not be found in the keychain."
            return 0, self.items[account] + "\n", ""
        if words[0] == "delete-generic-password":
            if account == self.broken:
                return 1, "", "the keychain did not answer"
            if self.items.pop(account, None) is None:
                return _NOT_FOUND, "", "The specified item could not be found in the keychain."
            return 0, "", ""
        raise AssertionError(f"an unexpected security command: {words[0]}")

    async def run(self, arguments: tuple[str, ...], given: bytes | None) -> tuple[int, str, str]:
        if arguments != ("-i",):
            return self._one(list(arguments))
        assert given is not None
        out: list[str] = []
        for line in given.decode("utf-8").splitlines():
            returncode, said, err = self._one(line.split(" "))
            if returncode != 0:
                return returncode, "".join(out), err
            out.append(said)
        return 0, "".join(out), ""


@pytest.fixture
def security(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Keychain, _Security]:
    async def start(*arguments: object, **options: object) -> object:
        raise AssertionError(f"a process was started: {arguments}")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", start)
    file: Path = tmp_path / "accounts.keychain-db"
    file.write_bytes(b"")
    keychain: Keychain = Keychain(str(file))
    stand_in: _Security = _Security()
    monkeypatch.setattr(keychain, "_run", stand_in.run)
    return keychain, stand_in


async def test_a_sign_out_cut_short_is_finished_by_the_next_and_keeps_the_revoke(
    tmp_path: Path, security: tuple[Keychain, _Security]
) -> None:
    keychain, stand_in = security
    tokens: Tokens = Tokens(access_token="a" * 5000, refresh_token="rt-1", expires_at=1.0, scope="mail")
    await keychain.save("google", "ada@example.com", tokens)
    assert {"google:ada@example.com#a0", "google:ada@example.com#a1", "google:ada@example.com#a2"} < set(stand_in.items)

    def refused(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"the provider was asked: {request.url}")

    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "shots")
    try:
        accounts: Accounts = Accounts(store, keychain, httpx.MockTransport(refused))
        stand_in.broken = "google:ada@example.com#a1"
        with pytest.raises(TokenPiecesLeftError):
            await accounts.forget("google", "ada@example.com")
        assert "google:ada@example.com" not in stand_in.items
        assert "google:ada@example.com#a1" in stand_in.items

        stand_in.broken = None
        assert await accounts.forget("google", "ada@example.com") is False
        assert not [item for item in stand_in.items if item.startswith("google:ada@example.com")]
        (pending,) = await accounts._pending()
        assert await keychain.read("google", f"pending-revoke-{pending.id}") == tokens
    finally:
        await store.close()
