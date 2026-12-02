"""Dot's browser and the web tools never reach WebDriverAgent on the owner's iPhone (item 2343, the independent security
review of item 2339): its ports 8100 and 9100, and the port of each address of ``[phone] wda_urls``, on any host, for a
page, a resource a page loads and a fetch alike."""

import pytest

from dotagent.browser.safety import check_browser_url, request_verdict
from dotagent.config import AppConfig, load_default_config
from dotagent.core.errors import ToolInputError
from dotagent.phone.ports import DEFAULT_PHONE_PORTS, phone_ports
from dotagent.tools.browser import checked_url
from dotagent.web.client import PrivateHostRefused, checked_addresses

CONFIG: AppConfig = load_default_config()
_WDA: tuple[str, ...] = (
    "http://100.101.102.103:8100/source",
    "http://192.168.1.20:8100/status",
    "http://iphone.local:9100/",
    "http://owners-iphone.tail1234.ts.net:8100/session",
    "http://[fd7a:115c:a1e0::1]:8100/status",
)


def test_the_ports_are_wdas_own_and_those_of_the_configured_addresses() -> None:
    assert phone_ports(()) == DEFAULT_PHONE_PORTS == (8100, 9100)
    # An address that names no port adds none: 443 refused would refuse the whole web.
    assert phone_ports(("http://100.64.0.9:8200", "https://phone.example")) == (8100, 8200, 9100)
    # Nor one that writes the web's own port out (item 2365): the whole web stays open.
    assert phone_ports(("https://phone.example:443", "http://phone.example:80", "http://x:443")) == (8100, 9100)


@pytest.mark.parametrize("url", _WDA)
def test_no_page_resource_or_fetch_of_the_browser_reaches_wda(url: str) -> None:
    ports: tuple[int, ...] = DEFAULT_PHONE_PORTS
    assert not check_browser_url(url, (), (), CONFIG.server, ports).allowed
    for navigation in (True, False):
        verdict = request_verdict(url, navigation, (), (), CONFIG.server, ports)
        assert not verdict.allowed and "WebDriverAgent" in verdict.reason, (url, navigation)


def test_a_configured_port_is_refused_and_other_sites_are_not() -> None:
    custom: tuple[int, ...] = phone_ports(("http://100.64.0.9:8200",))
    assert not request_verdict("http://100.64.0.9:8200/source", False, (), (), CONFIG.server, custom).allowed
    assert not request_verdict("http://anything.example:8200/", True, (), (), CONFIG.server, custom).allowed
    assert request_verdict("https://example.com/", True, (), (), CONFIG.server, custom).allowed
    assert request_verdict("http://example.com:8080/", False, (), (), CONFIG.server, custom).allowed


def test_browser_open_refuses_wda_with_the_configured_addresses() -> None:
    config: AppConfig = CONFIG.model_copy(
        update={"phone": CONFIG.phone.model_copy(update={"wda_urls": ["http://100.64.0.9:8200"]})}
    )
    for url in ("http://100.64.0.9:8200/", "http://192.168.1.20:8100/status"):
        with pytest.raises(ToolInputError, match="WebDriverAgent"):
            checked_url(url, config)
    assert checked_url("https://example.com/", config) == "https://example.com/"


async def test_the_web_tools_refuse_wdas_ports_even_where_private_hosts_are_allowed() -> None:
    for host in ("100.101.102.103", "192.168.1.20", "iphone.local"):
        with pytest.raises(PrivateHostRefused, match="WebDriverAgent"):
            await checked_addresses(host, 8100, allow_private_hosts=True, phone_ports=DEFAULT_PHONE_PORTS)
