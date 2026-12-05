"""Access (items 2622 and 2623): where each row of the page stands, from what the daemon holds and what Dot Next last
said iOS lets it reach; pure."""

from dotagent.phone.access import (
    STALE_S,
    AccessFacts,
    AccessReport,
    AccessView,
    KeptReport,
    KeptReports,
    access_view,
    newest_report,
)

_NOW: float = 1_800_000_000.0
_TOLD = AccessReport(calendars="write_only", reminders="allowed", contacts="limited", location="denied")


def _facts(phones: int, report: KeptReport | None) -> AccessFacts:
    return AccessFacts(
        plugins=25,
        notes=0,
        to_check=2,
        approvals="ask",
        free=False,
        accounts=0,
        logins=3,
        phones=phones,
        browser_enabled=True,
        browser_mode="attach",
        report=report,
        reported_by=None if report is None else "iPhone",
    )


def _states(view: AccessView) -> dict[str, tuple[str, int | None]]:
    return {row.id: (row.state, row.count) for row in view.rows}


def test_every_row_says_where_it_stands_in_the_pages_order() -> None:
    view: AccessView = access_view(_facts(1, KeptReport(report=_TOLD, at=_NOW - 60)), _NOW)
    assert [row.id for row in view.rows] == [
        "plugins",
        "memory",
        "asks",
        "mail",
        "calendar",
        "contacts",
        "reminders",
        "passwords",
        "devices",
        "browser",
        "location",
    ]
    assert _states(view) == {
        "plugins": ("added", 25),
        "memory": ("none", None),
        "asks": ("mode", None),
        "mail": ("on_mac", None),
        "calendar": ("write_only", None),
        "contacts": ("limited", None),
        "reminders": ("connected", None),
        "passwords": ("items", 3),
        "devices": ("added", 1),
        "browser": ("your_chrome", None),
        "location": ("off_in_settings", None),
    }
    assert view.rows[2].mode == "ask" and view.to_check == 2
    assert view.phone is not None and (view.phone.name, view.phone.stale) == ("iPhone", False)


def test_free_mode_and_a_location_given_while_open_read_as_such() -> None:
    told = AccessReport(calendars="allowed", reminders="not_asked", contacts="restricted", location="allowed")
    facts = _facts(1, KeptReport(report=told, at=_NOW)).model_copy(update={"free": True, "browser_enabled": False})
    states = _states(access_view(facts, _NOW))
    assert states["asks"] == ("free_mode", None) and states["browser"] == ("browser_off", None)
    assert (states["calendar"], states["reminders"], states["contacts"], states["location"]) == (
        ("connected", None),
        ("connect", None),
        ("restricted", None),
        ("while_open", None),
    )


def test_the_iphone_rows_with_no_phone_paired_none_told_or_a_report_too_old() -> None:
    iphone: tuple[str, ...] = ("calendar", "contacts", "reminders", "location")
    alone = _states(access_view(_facts(0, None), _NOW))
    assert {alone[row] for row in iphone} == {("no_phone", None)} and alone["devices"] == ("none", None)
    silent = _states(access_view(_facts(1, None), _NOW))
    assert {silent[row] for row in iphone} == {("unknown", None)}
    old: AccessView = access_view(_facts(1, KeptReport(report=_TOLD, at=_NOW - STALE_S - 1)), _NOW)
    assert {_states(old)[row] for row in iphone} == {("unknown", None)}
    assert old.phone is not None and old.phone.stale, "the web says how old what it shows is"


def test_the_newest_report_is_of_a_phone_still_paired() -> None:
    kept = KeptReports(
        phones={
            "aaaaaaaaaaaa": KeptReport(report=_TOLD, at=_NOW - 10),
            "bbbbbbbbbbbb": KeptReport(report=_TOLD, at=_NOW),
        }
    )
    assert newest_report(kept, {"aaaaaaaaaaaa": "Old", "bbbbbbbbbbbb": "New"}) == (kept.phones["bbbbbbbbbbbb"], "New")
    assert newest_report(kept, {"aaaaaaaaaaaa": "Old"}) == (kept.phones["aaaaaaaaaaaa"], "Old")
    assert newest_report(kept, {}) is None
