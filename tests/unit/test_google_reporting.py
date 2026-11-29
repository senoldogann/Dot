import json
from datetime import date
from pathlib import Path

import httpx
import pytest
import yaml

from dotagent.connections.directory import PLUGINS, plugin_view
from dotagent.core.errors import AccountApiError, ConfigError
from dotagent.mcp.catalogue import MCP_SERVICES, on_this_install, package_of
from dotagent.mcp.hub import open_hub
from dotagent.mcp.search_console import _read_token, query_search_analytics, search_request
from dotagent.server.routes_mcp import secret_entries, service_config, service_of

_START = date(2026, 10, 1)
_END = date(2026, 10, 7)
_TODAY = date(2026, 10, 20)
_SITE = "https://example.com/shop/"


def test_google_reporting_catalogue_asks_for_scoped_adc_and_keeps_writes_off() -> None:
    services = {service.id: service for service in MCP_SERVICES}
    listings = {listing.id: listing for listing in PLUGINS}
    for name, scope in (
        ("google-ads", "adwords"),
        ("google-analytics", "analytics.readonly"),
        ("google-search-console", "webmasters.readonly"),
    ):
        service = services[name]
        config = service_config(service)
        assert config.env["GOOGLE_APPLICATION_CREDENTIALS"].endswith("_ADC_FILE}")
        assert service.setup is not None and f"/auth/{scope}\n" in service.setup
        assert service.setup in plugin_view(listings[name]).ways[0].how
        assert not config.oauth

    ads = services["google-ads"]
    ads_package = package_of(ads)
    assert ads_package is not None and ads_package.version == "0.0.6"
    assert service_config(ads).allow == ["list_accessible_customers", "search", "get_resource_metadata"]
    with Path(ads.env["GOOGLE_ADS_MCP_TOOLS_CONFIG"]).open() as policy:
        assert yaml.safe_load(policy) == {
            "namespaces": {"customers": "", "search": "", "metadata": "", "labels": False, "assets": False}
        }

    analytics = services["google-analytics"]
    analytics_package = package_of(analytics)
    assert analytics_package is not None and analytics_package.version == "1.1.0"
    assert service_config(analytics).env["ANALYTICS_MCP_ALLOW_WRITE"] == "false"
    assert {"run_report", "list_google_ads_links"} <= set(service_config(analytics).allow)
    assert not {"create_property_annotation", "create_custom_dimension", "create_key_event"} & set(analytics.allow)


def test_the_connect_dialog_accepts_only_an_existing_absolute_adc_path(tmp_path: Path) -> None:
    service = next(item for item in MCP_SERVICES if item.id == "google-analytics")
    adc = tmp_path / "adc.json"
    with pytest.raises(ConfigError, match="absolute path"):
        secret_entries(service, {"ADC_FILE": str(adc)})
    adc.write_text("{}", encoding="utf-8")
    assert secret_entries(service, {"ADC_FILE": str(adc)}) == {"MCP_GOOGLE_ANALYTICS_ADC_FILE": str(adc)}


@pytest.mark.asyncio
async def test_search_console_sends_final_web_query_and_returns_its_provenance() -> None:
    query = search_request(_SITE, _START, _END, "query", 10, _TODAY)

    def google(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.host == "www.googleapis.com"
        assert request.url.raw_path == b"/webmasters/v3/sites/https%3A%2F%2Fexample.com%2Fshop%2F/searchAnalytics/query"
        assert request.headers["Authorization"] == "Bearer fixture-token"
        assert json.loads(request.content) == {
            "startDate": "2026-10-01",
            "endDate": "2026-10-07",
            "dimensions": ["query"],
            "rowLimit": 10,
            "type": "web",
            "dataState": "final",
        }
        return httpx.Response(
            200,
            json={
                "responseAggregationType": "byProperty",
                "rows": [{"keys": ["example shop"], "clicks": 12, "impressions": 50, "ctr": 0.24, "position": 1.4}],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(google)) as client:
        report = await query_search_analytics(client, _SITE, query, "fixture-token")
    assert report.property == _SITE
    assert report.method == "searchAnalytics.query"
    assert report.request == query
    assert report.rows[0].keys == ("example shop",)
    assert report.rows[0].clicks == 12


@pytest.mark.asyncio
async def test_search_console_does_not_turn_a_refusal_or_missing_rows_into_zeros() -> None:
    site = "sc-domain:example.com"
    query = search_request(site, _START, _END, "total", 1, _TODAY)
    assert query.dimensions == ()
    responses = iter(
        [
            httpx.Response(403, json={"error": {"message": "Property permission is required"}}),
            httpx.Response(200, json={}),
        ]
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: next(responses))) as client:
        with pytest.raises(AccountApiError, match="Property permission is required"):
            await query_search_analytics(client, site, query, "fixture-token")
        report = await query_search_analytics(client, site, query, "fixture-token")
    assert report.rows == ()
    with pytest.raises(ValueError, match="inclusive date range"):
        search_request(site, _END, _START, "page", 10, _TODAY)


@pytest.mark.asyncio
async def test_the_native_search_console_server_offers_only_a_read_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    adc = tmp_path / "adc.json"
    adc.write_text("{}", encoding="utf-8")
    fake_gcloud = tmp_path / "gcloud"
    fake_gcloud.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
    fake_gcloud.chmod(0o700)
    service = next(item for item in MCP_SERVICES if item.id == "google-search-console")
    config = service_config(service).model_copy(update={"cwd": str(tmp_path)})
    monkeypatch.setenv("MCP_GOOGLE_SEARCH_CONSOLE_ADC_FILE", str(adc))
    hub = await open_hub([config], {"PATH": str(tmp_path)})
    try:
        assert hub.failures == ()
        (tool,) = hub.tools
        assert tool.remote_name == "search_analytics"
        assert tool.hints.read_only is True
        assert tool.hints.destructive is False
    finally:
        await hub.close()


def test_a_saved_connector_starts_on_this_installs_python_and_read_only_file() -> None:
    """A connector saved by another install (an update, a rebuilt environment) names a Python and a tools file that
    are gone: each start reads them from this install, and the saved server is still its service's."""
    by_id = {item.id: item for item in MCP_SERVICES}
    console = service_config(by_id["google-search-console"]).model_copy(update={"command": "/gone/bin/python3.13"})
    started = on_this_install(console)
    assert started.command == by_id["google-search-console"].command
    assert service_of(console) == "google-search-console"
    ads = service_config(by_id["google-ads"])
    moved = ads.model_copy(
        update={"env": {**ads.env, "GOOGLE_ADS_MCP_TOOLS_CONFIG": "/gone/google_ads_read_only.yaml"}}
    )
    assert on_this_install(moved).env == ads.env
    assert on_this_install(ads) is ads, "a config of this install is left as it is"
    other = ads.model_copy(update={"env": {"GOOGLE_ADS_MCP_TOOLS_CONFIG": "/owner/own.yaml"}})
    assert on_this_install(other) is other, "a tools file of the owner's own is theirs"


def _fake_gcloud(folder: Path, body: str) -> None:
    gcloud = folder / "gcloud"
    gcloud.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    gcloud.chmod(0o700)


def test_search_console_reads_a_token_from_gcloud_and_refuses_a_failed_or_blank_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    _fake_gcloud(tmp_path, 'echo "ya29.fixture-token"')
    assert _read_token() == "ya29.fixture-token"
    for body in ("echo denied >&2; exit 1", "echo", 'echo "two words"'):
        _fake_gcloud(tmp_path, body)
        with pytest.raises(AccountApiError, match="could not obtain an access token"):
            _read_token()
