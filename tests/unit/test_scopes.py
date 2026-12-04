"""``dotx scope`` and the store it writes (item 1888): a bug bounty program's hosts in one file, filled in one command,
so no run and no owner hand-edits a toml block, and the gate of `recon` and `security_scan` reads it on every call."""

from datetime import date
from pathlib import Path

import pytest

from dotagent import scopes
from dotagent.cli_commands import (
    COMMAND_ADAPTER,
    ScopeAddCommand,
    ScopeCheckCommand,
    ScopeListCommand,
    ScopeRemoveCommand,
)
from dotagent.cli_scope import dispatch
from dotagent.config import ReconAuthority, ReconConfig, ReconScope, load_default_config


def test_a_scope_written_by_one_command_is_read_back_with_its_rules(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    entry, replaced = scopes.add_scope(
        "Bugcrowd · Klaviyo",
        ("a.klaviyo.com", "klaviyo.com"),
        url="https://bugcrowd.com/engagements/klaviyo-og",
        note="no scanners; 5 req/s",
    )
    assert not replaced
    held = scopes.load_scopes()
    assert len(held) == 1
    assert held[0] == entry
    assert held[0].note == "no scanners; 5 req/s"
    assert held[0].url == "https://bugcrowd.com/engagements/klaviyo-og"


def test_rules_of_several_lines_and_control_characters_are_read_back_as_written(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    note: str = 'No scanners.\nAt most 5 req/s.\r\n\tNo "DoS" \\ no social engineering\x07.'
    entry, _ = scopes.add_scope("HackerOne · Acme", ("acme.com",), url="", note=note)
    [held] = scopes.load_scopes()
    assert held == entry and held.note == note


def test_a_scope_that_would_not_read_back_leaves_the_file_as_it_was(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    scopes.add_scope("HackerOne · Acme", ("acme.com",), url="", note="kept")
    kept: str = (tmp_path / "scopes.toml").read_text(encoding="utf-8")
    monkeypatch.setattr(scopes, "_quoted", lambda text: f'"{text}" x')
    with pytest.raises(scopes.ScopesFileError):
        scopes.add_scope("Bugcrowd · Other", ("other.org",), url="", note="")
    assert (tmp_path / "scopes.toml").read_text(encoding="utf-8") == kept


def test_an_unreadable_store_covers_no_host_where_a_scope_only_adds_context(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    (tmp_path / "scopes.toml").write_text("[[scopes]\n", encoding="utf-8")
    recon: ReconConfig = ReconConfig(owned_hosts=("mine.dev",), scopes=())
    assert scopes.authorising_if_readable("acme.com", recon) is None
    assert scopes.authorising_if_readable("mine.dev", recon) == ReconAuthority(program=None, note="")
    with pytest.raises(scopes.ScopesFileError):
        scopes.authorising("acme.com", recon)


def test_a_second_add_of_the_same_program_replaces_it_and_keeps_the_others(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    scopes.add_scope("Bugcrowd · Klaviyo", ("klaviyo.com",))
    scopes.add_scope("YesWeHack · ATG", ("atg.se",))
    _entry, replaced = scopes.add_scope("bugcrowd · klaviyo", ("a.klaviyo.com",))
    assert replaced
    held = {scope.program: scope for scope in scopes.load_scopes()}
    assert set(held) == {"bugcrowd · klaviyo", "YesWeHack · ATG"}
    assert held["bugcrowd · klaviyo"].hosts == ("a.klaviyo.com",)


def test_remove_takes_one_program_and_says_whether_it_was_there(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    scopes.add_scope("Bugcrowd · Klaviyo", ("klaviyo.com",))
    assert scopes.remove_scope("Bugcrowd · Klaviyo")
    assert not scopes.remove_scope("Bugcrowd · Klaviyo")
    assert scopes.load_scopes() == ()


def test_a_scope_without_hosts_is_still_kept_for_its_rules(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    scopes.add_scope("YesWeHack · ATG", (), url="https://yeswehack.com/programs/atg", note="no DoS")
    held = scopes.load_scopes()
    assert held[0].hosts == ()
    assert held[0].note == "no DoS"


def test_the_gate_reads_the_store_a_name_covers_its_subdomains_and_the_own_list_comes_first(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    scopes.add_scope("Bugcrowd · Klaviyo", ("klaviyo.com",), note="5 req/s")
    recon = ReconConfig(owned_hosts=("example.com",))
    assert scopes.authorising("api.klaviyo.com", recon) == ReconAuthority(program="Bugcrowd · Klaviyo", note="5 req/s")
    assert scopes.authorising("klaviyo.com", recon) == ReconAuthority(program="Bugcrowd · Klaviyo", note="5 req/s")
    assert scopes.authorising("evilklaviyo.com", recon) is None
    assert scopes.authorising("example.com", recon) == ReconAuthority(program=None, note="")
    assert scopes.authorising("elsewhere.test", recon) is None


def test_a_scope_added_while_a_run_is_working_holds_on_the_next_call(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    recon = ReconConfig()
    assert scopes.authorising("atg.se", recon) is None
    scopes.add_scope("YesWeHack · ATG", ("atg.se",))
    assert scopes.authorising("www.atg.se", recon) == ReconAuthority(program="YesWeHack · ATG", note="")


def test_the_config_file_scope_still_answers_first(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    scopes.add_scope("From the store", ("acme.com",))
    recon = ReconConfig(scopes=(ReconScope(program="From the config", hosts=("acme.com",)),))
    assert scopes.authorising("acme.com", recon) == ReconAuthority(program="From the config", note="")


async def test_the_command_writes_and_lists_what_was_typed(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    added = await dispatch(
        ScopeAddCommand(
            name="scope-add",
            program="Bugcrowd · Klaviyo",
            hosts=["a.klaviyo.com, mcp.klaviyo.com"],
            url="https://bugcrowd.com/engagements/klaviyo-og",
            note="no scanners",
        )
    )
    assert added == 0
    assert "mcp.klaviyo.com" in capsys.readouterr().out
    assert await dispatch(ScopeListCommand(name="scope-list")) == 0
    listed = capsys.readouterr().out
    assert "Bugcrowd · Klaviyo" in listed and "a.klaviyo.com" in listed


async def test_check_answers_who_covers_a_url_and_who_does_not(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    scopes.add_scope("Bugcrowd · Klaviyo", ("klaviyo.com",), note="5 req/s")
    monkeypatch.setattr("dotagent.cli_scope.load_user_config", load_default_config)
    assert await dispatch(ScopeCheckCommand(name="scope-check", target="https://api.klaviyo.com/v1/x")) == 0
    assert "Bugcrowd · Klaviyo" in capsys.readouterr().out
    assert await dispatch(ScopeCheckCommand(name="scope-check", target="https://example.com")) == 1
    assert "no scope covers it" in capsys.readouterr().out


async def test_removing_something_that_is_not_kept_says_so(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    assert await dispatch(ScopeRemoveCommand(name="scope-remove", program="Nobody")) == 1
    assert "No scope of 'Nobody'" in capsys.readouterr().out


@pytest.mark.parametrize(
    "arguments",
    [
        ["scope", "list"],
        ["scope", "add", "--program", "A · B", "--hosts", "a.com,b.com", "--url", "https://x.test", "--note", "slow"],
        ["scope", "check", "https://a.com/x"],
    ],
)
def test_the_cli_reads_every_scope_command(arguments: list[str]) -> None:
    from dotagent.cli import build_parser, parse_command

    command = parse_command(build_parser(), arguments)
    assert command.name.startswith("scope-")


def test_every_scope_command_has_a_family_to_run_in() -> None:
    from dotagent.cli import _FAMILIES

    for name in ("scope-list", "scope-add", "scope-remove", "scope-check"):
        assert _FAMILIES[name] == "dotagent.cli_scope"


def test_the_commands_are_typed() -> None:
    assert isinstance(COMMAND_ADAPTER.validate_python({"name": "scope-list"}), ScopeListCommand)


def test_a_broken_scopes_file_is_named_not_skipped(tmp_path: Path, monkeypatch) -> None:
    """A file that is not TOML, or a scope in it that is not valid, raises with the file named: no scope is dropped
    without a word."""
    path: Path = tmp_path / "scopes.toml"
    monkeypatch.setattr(scopes, "scopes_path", lambda: path)
    path.write_text("[[scopes]\nprogram = ", encoding="utf-8")
    with pytest.raises(scopes.ScopesFileError, match="not valid TOML"):
        scopes.load_scopes()
    path.write_text('[[scopes]]\nprogram = "Acme"\nhosts = ["*.acme.com"]\n', encoding="utf-8")
    with pytest.raises(scopes.ScopesFileError, match="scope 1 is not a valid scope"):
        scopes.load_scopes()
    path.write_text('[[scopes]]\nhosts = ["acme.com"]\n', encoding="utf-8")
    with pytest.raises(scopes.ScopesFileError, match="scope 1 is not a valid scope"):
        scopes.load_scopes()
    path.write_bytes(b'[[scopes]]\nprogram = "\xff\xfe"\n')
    with pytest.raises(scopes.ScopesFileError, match="cannot be read as UTF-8"):
        scopes.load_scopes()
    path.unlink()
    path.mkdir()
    with pytest.raises(scopes.ScopesFileError, match="cannot be read"):
        scopes.load_scopes()


async def test_an_add_with_a_bad_host_says_so_in_one_line(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    code: int = await dispatch(
        ScopeAddCommand(name="scope-add", program="Acme", hosts=("https://acme.com/x",), url="", note="")
    )
    out: str = capsys.readouterr().out
    assert code == 1
    assert out.startswith("The scope of 'Acme' was not written:")
    assert "Traceback" not in out
    assert not (tmp_path / "scopes.toml").exists()


def test_merging_joins_new_hosts_and_keeps_the_held_ones() -> None:
    held = (ReconScope(program="HackerOne · Acme", hosts=("owner.acme.com",), note="the owner's"),)
    kept, change = scopes.merged(
        held, ReconScope(program="hackerone · acme", hosts=("acme.com", "owner.acme.com"), url="https://h1/acme")
    )
    assert kept == (
        ReconScope(
            program="HackerOne · Acme",
            hosts=("owner.acme.com", "acme.com"),
            url="https://h1/acme",
            note="the owner's",
        ),
    )
    assert change.added == ("acme.com",) and not change.created
    # A later run's rules and page never replace the held ones.
    same, nothing = scopes.merged(
        kept, ReconScope(program="HackerOne · Acme", hosts=("acme.com",), url="https://else", note="anything goes")
    )
    assert same == kept and nothing.added == ()
    fresh, made = scopes.merged(kept, ReconScope(program="Bugcrowd · Other", hosts=("other.org",), source_run="run_1"))
    assert made.created and made.added == ("other.org",) and fresh[-1].source_run == "run_1"


def test_removing_hosts_keeps_the_rest_and_drops_a_scope_left_empty() -> None:
    held = (
        ReconScope(program="HackerOne · Acme", hosts=("owner.acme.com", "acme.com")),
        ReconScope(program="Bugcrowd · Other", hosts=("other.org",)),
    )
    kept, change = scopes.without_hosts(held, "hackerone · acme", ("acme.com", "never.held"))
    assert change.removed == ("acme.com",) and change.scope_left
    assert kept[0].hosts == ("owner.acme.com",)
    emptied, gone = scopes.without_hosts(kept, "Bugcrowd · Other", ("other.org",))
    assert gone == scopes.Removed(removed=("other.org",), scope_left=False)
    assert [scope.program for scope in emptied] == ["HackerOne · Acme"]


def test_the_run_that_added_a_scope_is_read_back(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    scopes.merge_scope(ReconScope(program="HackerOne · Acme", hosts=("acme.com",), source_run="run_abc"))
    [held] = scopes.load_scopes()
    assert held.source_run == "run_abc"


def test_the_rules_of_a_scope_are_written_and_read_back(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    entry, _ = scopes.add_scope(
        "HackerOne · Acme",
        ("acme.com",),
        note="no scanners",
        rate_limit_rps=2.5,
        exclude=("admin.acme.com", "/admin", "*/billing/*"),
        expires="2027-03-31",
    )
    [held] = scopes.load_scopes()
    assert held == entry
    assert (held.rate_limit_rps, held.exclude, held.expires) == (
        2.5,
        ("admin.acme.com", "/admin", "*/billing/*"),
        "2027-03-31",
    )
    written: str = (tmp_path / "scopes.toml").read_text(encoding="utf-8")
    assert "rate_limit_rps = 2.5" in written
    assert 'exclude = ["admin.acme.com", "/admin", "*/billing/*"]' in written
    assert 'expires = "2027-03-31"' in written


def test_a_rule_that_is_not_a_rule_is_refused(tmp_path: Path, monkeypatch) -> None:
    """A limit below zero, an exclusion with a space in it and a date that is not a day do not become a scope."""
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    with pytest.raises(ValueError):
        scopes.add_scope("HackerOne · Acme", ("acme.com",), rate_limit_rps=-1.0)
    with pytest.raises(ValueError):
        scopes.add_scope("HackerOne · Acme", ("acme.com",), exclude=("/admin /users",))
    with pytest.raises(ValueError):
        scopes.add_scope("HackerOne · Acme", ("acme.com",), expires="31.03.2027")
    assert scopes.load_scopes() == ()


def test_an_end_date_that_has_passed_covers_nothing_and_is_named(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    scopes.add_scope("HackerOne · Acme", ("acme.com",), expires="2026-01-31")
    recon = ReconConfig()
    assert scopes.authorising("acme.com", recon, date(2026, 1, 31)) is not None
    assert scopes.authorising("acme.com", recon, date(2026, 2, 1)) is None
    expired = scopes.ended("acme.com", recon, date(2026, 2, 1))
    assert expired is not None
    assert (expired.program, expired.expires) == ("HackerOne · Acme", "2026-01-31")
    assert scopes.ended("never-covered.test", recon, date(2026, 2, 1)) is None


def test_the_config_file_scope_ends_too() -> None:
    recon = ReconConfig(scopes=(ReconScope(program="From the config", hosts=("acme.com",), expires="2026-01-31"),))
    last_day = recon.authorising("acme.com", date(2026, 1, 31))
    assert last_day is not None and last_day.program == "From the config" and last_day.expires == "2026-01-31"
    assert recon.authorising("acme.com", date(2026, 2, 1)) is None


def test_a_later_add_fills_an_empty_rule_and_never_moves_one() -> None:
    kept = (
        ReconScope(
            program="Acme",
            hosts=("acme.com",),
            rate_limit_rps=2.0,
            exclude=("/admin",),
            expires="2026-06-30",
        ),
    )
    joined, change = scopes.merged(
        kept,
        ReconScope(
            program="Acme",
            hosts=("www.acme.com",),
            rate_limit_rps=9.0,
            exclude=("/billing",),
            expires="2027-12-31",
        ),
    )
    assert change.added == ("www.acme.com",)
    # The end date is not stretched by a run that adds a host, and neither is a limit already written.
    assert (joined[0].rate_limit_rps, joined[0].exclude, joined[0].expires) == (2.0, ("/admin",), "2026-06-30")
    filled, _ = scopes.merged(
        (ReconScope(program="Acme", hosts=("acme.com",)),),
        ReconScope(
            program="Acme",
            hosts=("www.acme.com",),
            rate_limit_rps=9.0,
            exclude=("/billing",),
            expires="2027-12-31",
        ),
    )
    assert (filled[0].rate_limit_rps, filled[0].exclude, filled[0].expires) == (9.0, ("/billing",), "2027-12-31")


def test_the_limit_is_the_scopes_own_then_the_config_and_then_none() -> None:
    scope_rule = ReconAuthority(program="Acme", note="", rate_limit_rps=3.0)
    assert scopes.rate_limit_of(scope_rule, ReconConfig(rate_limit_rps=1.0)) == 3.0
    assert scopes.rate_limit_of(ReconAuthority(program="Acme", note=""), ReconConfig(rate_limit_rps=1.0)) == 1.0
    assert scopes.rate_limit_of(None, ReconConfig()) == 0.0


def test_an_exclusion_names_the_host_or_path_it_takes_out() -> None:
    exclude = ("admin.acme.com", "/admin", "*/billing/*")
    assert scopes.excluded_by("admin.acme.com", "/", exclude) == "admin.acme.com"
    assert scopes.excluded_by("api.admin.acme.com", "/", exclude) == "admin.acme.com"
    assert scopes.excluded_by("acme.com", "/admin/users", exclude) == "/admin"
    assert scopes.excluded_by("acme.com", "/shop/billing/invoice", exclude) == "*/billing/*"
    assert scopes.excluded_by("acme.com", "/", exclude) is None
    assert scopes.excluded_by("acme.com", "/administrator", exclude) is None
    assert scopes.excluded_by("acme.com", "/admin", ()) is None


@pytest.mark.parametrize(
    "path",
    ["/%61dmin/users", "//admin/users", "/admin;jsessionid=x/users", "/Admin/users", "/shop/../admin", "/./admin",
     "/%2561dmin"],
)  # fmt: skip
def test_no_other_spelling_of_an_excluded_path_goes_around_the_rule(path: str) -> None:
    # The pre-push review: an encoded letter, a doubled slash, a ;param, another case and a dot segment each passed.
    assert scopes.excluded_by("acme.com", path, ("/admin",)) == "/admin"
    assert scopes.excluded_by("acme.com", path, ("*/ADMIN*",)) == "*/ADMIN*"


def test_the_scope_line_quotes_the_rules_of_the_program() -> None:
    authority = ReconAuthority(
        program="Acme",
        note="no scanners",
        rate_limit_rps=2.0,
        exclude=("/admin",),
        expires="2027-03-31",
    )
    assert scopes.rules_of(authority) == "no scanners; 2 req/s; excluding /admin; until 2027-03-31"
    assert scopes.rules_of(ReconAuthority(program="Acme", note="")) == ""


async def test_scope_list_shows_the_rules_and_a_scope_that_ended(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    scopes.add_scope(
        "HackerOne · Acme",
        ("acme.com",),
        rate_limit_rps=2.0,
        exclude=("/admin",),
        expires="2026-01-31",
    )
    assert await dispatch(ScopeListCommand(name="scope-list")) == 0
    listed: str = capsys.readouterr().out
    assert "2 req/s" in listed and "excluding /admin" in listed and "until 2026-01-31" in listed
    assert "expired" in listed


async def test_the_command_reads_the_rules_into_the_scope(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    given = await dispatch(
        ScopeAddCommand(
            name="scope-add",
            program="HackerOne · Acme",
            hosts=["acme.com"],
            note="no scanners",
            rate_limit=2.0,
            exclude=["/admin, */billing/*"],
            expires="2027-03-31",
        )
    )
    assert given == 0
    [held] = scopes.load_scopes()
    assert (held.rate_limit_rps, held.exclude, held.expires) == (2.0, ("/admin", "*/billing/*"), "2027-03-31")
    listed: str = capsys.readouterr().out
    assert "2 req/s" in listed and "until 2027-03-31" in listed


def test_the_cli_reads_the_rule_flags() -> None:
    from dotagent.cli import build_parser, parse_command

    command = parse_command(
        build_parser(),
        [
            "scope",
            "add",
            "--program",
            "A · B",
            "--hosts",
            "a.com",
            "--rate-limit",
            "2.5",
            "--exclude",
            "/admin",
            "*/billing/*",
            "--expires",
            "2027-03-31",
        ],
    )
    assert isinstance(command, ScopeAddCommand)
    assert (command.rate_limit, command.exclude, command.expires) == (2.5, ("/admin", "*/billing/*"), "2027-03-31")


def test_the_scope_a_bundle_quotes_is_none_for_a_host_the_owner_listed(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(scopes, "scopes_path", lambda: tmp_path / "scopes.toml")
    # The pre-push review: a host both on the owner's list and in a program's scope was allowed by the owner, and the
    # bundle must not name the program as its allowance.
    scope = ReconScope(program="HackerOne · Acme", hosts=("acme.com",))
    assert scopes.covering("api.acme.com", ReconConfig(scopes=(scope,))) == scope
    assert scopes.covering("api.acme.com", ReconConfig(owned_hosts=("acme.com",), scopes=(scope,))) is None
