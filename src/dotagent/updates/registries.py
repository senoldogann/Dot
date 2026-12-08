"""The newest published versions, as npm's registry, crates.io and PyPI give them (item 2488).

Each answer is validated into a model where it comes in; a registry that fails is asked again with backoff
(:data:`REGISTRY_RETRY`), and its last error is raised as :class:`~dotagent.core.errors.UpdateError` with the address,
the status and the start of the body. The request carries a generic name for Dot and nothing of the owner's."""

from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from dotagent.core.errors import UpdateError
from dotagent.core.retry import RetryPolicy, retry_async

NPM_REGISTRY: str = "https://registry.npmjs.org"
CRATES_REGISTRY: str = "https://crates.io/api/v1/crates"
PYPI_REGISTRY: str = "https://pypi.org/pypi"
# crates.io refuses a request without a name for its client.
USER_AGENT: str = "dotagent-updates"
REGISTRY_RETRY: RetryPolicy = RetryPolicy(attempts=3, base_delay_s=2.0, max_delay_s=20.0)
_BODY_KEPT: int = 300
# npm's dist-tags: a tag's name and the version it names.
_TAGS: TypeAdapter[dict[str, str]] = TypeAdapter(dict[str, str])


class _Lenient(BaseModel):
    """An answer of a registry: the fields Dot reads, whatever else it says."""

    model_config = ConfigDict(extra="ignore", frozen=True)


class _NpmVersion(_Lenient):
    scripts: dict[str, str] = Field(default_factory=dict)


class _Crate(_Lenient):
    max_stable_version: str = Field(min_length=1)


class _CrateAnswer(_Lenient):
    crate: _Crate


class _PypiInfo(_Lenient):
    version: str = Field(min_length=1)


class _PypiAnswer(_Lenient):
    info: _PypiInfo


class _RegistryRefused(Exception):
    """A registry's answer worth asking again: a 429 or a 5xx."""

    def __init__(self, response: httpx.Response) -> None:
        super().__init__(f"{response.status_code} from {response.request.url}")
        self.response: httpx.Response = response


def _retryable(error: Exception) -> bool:
    return isinstance(error, httpx.TransportError | _RegistryRefused)


def _no_hint(_error: Exception) -> float | None:
    return None


async def _get_json(client: httpx.AsyncClient, url: str) -> bytes:
    """The body of ``url``'s answer, asked again on a dropped connection, a 429 or a 5xx; raises
    :class:`UpdateError` with the address, the status and the start of the body when it fails."""

    async def once() -> httpx.Response:
        response: httpx.Response = await client.get(url, headers={"User-Agent": USER_AGENT})
        if response.status_code == 429 or response.status_code >= 500:
            raise _RegistryRefused(response)
        return response

    try:
        response: httpx.Response = await retry_async(once, _retryable, _no_hint, REGISTRY_RETRY, f"registry {url}")
    except _RegistryRefused as error:
        raise UpdateError(
            "a registry did not answer",
            {"url": url, "status": error.response.status_code, "body": error.response.text[:_BODY_KEPT]},
        ) from error
    except httpx.HTTPError as error:
        raise UpdateError("a registry could not be reached", {"url": url, "error": repr(error)}) from error
    if response.status_code != 200:
        raise UpdateError(
            "a registry refused the request",
            {"url": url, "status": response.status_code, "body": response.text[:_BODY_KEPT]},
        )
    return response.content


def _invalid(url: str, body: bytes, error: Exception) -> UpdateError:
    return UpdateError(
        "a registry answered in a shape Dot does not read",
        {"url": url, "error": str(error)[:_BODY_KEPT], "body": body[:_BODY_KEPT].decode("utf-8", errors="replace")},
    )


async def npm_tag(client: httpx.AsyncClient, package: str, tag: str) -> str:
    """The version npm's dist-tag ``tag`` of ``package`` names (``stable``, ``latest``). Raises :class:`UpdateError`
    when the registry fails or has no such tag."""
    url: str = f"{NPM_REGISTRY}/-/package/{quote(package, safe='@/')}/dist-tags"
    body: bytes = await _get_json(client, url)
    try:
        tags: dict[str, str] = _TAGS.validate_json(body)
    except ValidationError as error:
        raise _invalid(url, body, error) from error
    version: str | None = tags.get(tag)
    if version is None:
        raise UpdateError(
            "npm has no such tag for the package", {"url": url, "tag": tag, "tags": ", ".join(sorted(tags))}
        )
    return version


async def npm_scripts(client: httpx.AsyncClient, package: str, version: str) -> frozenset[str]:
    """The script names declared by a specific release in the npm registry."""
    url: str = f"{NPM_REGISTRY}/{quote(package, safe='@')}/{quote(version, safe='')}"
    body: bytes = await _get_json(client, url)
    try:
        return frozenset(_NpmVersion.model_validate_json(body).scripts)
    except ValidationError as error:
        raise _invalid(url, body, error) from error


async def crate_newest(client: httpx.AsyncClient, crate: str) -> str:
    """The newest stable version of ``crate`` on crates.io. Raises :class:`UpdateError` when the registry fails."""
    url: str = f"{CRATES_REGISTRY}/{quote(crate, safe='')}"
    body: bytes = await _get_json(client, url)
    try:
        return _CrateAnswer.model_validate_json(body).crate.max_stable_version
    except ValidationError as error:
        raise _invalid(url, body, error) from error


async def pypi_newest(client: httpx.AsyncClient, package: str) -> str:
    """The newest release of ``package`` on PyPI. Raises :class:`UpdateError` when the registry fails."""
    url: str = f"{PYPI_REGISTRY}/{quote(package, safe='')}/json"
    body: bytes = await _get_json(client, url)
    try:
        return _PypiAnswer.model_validate_json(body).info.version
    except ValidationError as error:
        raise _invalid(url, body, error) from error


def registry_client() -> httpx.AsyncClient:
    """The client the checks ask the registries with."""
    return httpx.AsyncClient(timeout=httpx.Timeout(30.0), follow_redirects=True)
