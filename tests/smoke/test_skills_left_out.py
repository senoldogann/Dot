"""A skill Dot could not offer to a task is on the page of skills (item 1405), in a scratch home on the scripted
model, served by a real server and seen in a real headless Chrome. The owner's folder and the plugin of the audit's
case each hold a skill whose frontmatter is not closed: ``GET
/api/skills/left-out`` lists each with its file, the catalog's reason and where Dot looked for it, and Settings ›
Skills says so at the foot of the tab each belongs on (Personal, System), a closed fold with the reason and the file
in it, readable on a phone 390 px wide and on a wide page."""

import json
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from test_composer_picks import _client, _daemon

from dotagent.config import AppConfig, load_default_config
from dotagent.evals.runner import eval_config, eval_environment, scratch_home
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio(loop_scope="module")

_REASON: str = "the frontmatter of SKILL.md is not closed by a --- line"
_GOOD: str = "---\nname: good-skill\ndescription: A skill that loads.\n---\nFollow the steps.\n"
_PLUGIN: str = "twilio-developer-kit"
_PHONE: dict[str, int] = {"width": 390, "height": 844}
_WIDE: dict[str, int] = {"width": 1280, "height": 900}


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


def _config() -> AppConfig:
    config: AppConfig = eval_config(load_default_config())
    return config.model_copy(update={"skills": config.skills.model_copy(update={"elsewhere": False})})


def _write(folder: Path, name: str, text: str) -> None:
    (folder / name).mkdir(parents=True)
    (folder / name / "SKILL.md").write_text(text, encoding="utf-8")


def _home_skills(home: Path) -> None:
    """A skill that loads and one whose frontmatter is not closed in the owner's folder; a plugin with one such skill
    (the audit's twilio-agent-connect opened with a title, which loads since item 1723) and one that loads."""
    _write(home / "skills", "good-skill", _GOOD)
    _write(home / "skills", "open-frontmatter", "---\nname: open-frontmatter\nSteps.\n")
    plugin: Path = home / "plugins" / _PLUGIN
    (plugin / ".claude-plugin").mkdir(parents=True)
    (plugin / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": _PLUGIN}), encoding="utf-8")
    _write(plugin / "skills", "twilio-agent-connect", "---\nname: twilio-agent-connect\ndescription: x\n")
    _write(plugin / "skills", "twilio-call", _GOOD.replace("good-skill", "twilio-call"))


async def test_the_route_lists_each_skill_left_out_with_its_file_its_reason_and_its_source(
    login_env: dict[str, str],
) -> None:
    with scratch_home() as home, eval_environment(home, {}):
        _home_skills(home)
        async with (
            _daemon(login_env, _config(), []) as (runtime, manager, _model),
            _client(runtime, manager) as client,
        ):
            answer: httpx.Response = await client.get("/api/skills/left-out")
    assert answer.status_code == 200, answer.text
    items: list[dict[str, object]] = answer.json()["items"]
    listed: dict[str, tuple[object, object, object]] = {
        str(Path(str(item["path"])).parent.name): (item["reason"], item["source"], item["shadowed"]) for item in items
    }
    assert listed == {
        "open-frontmatter": (_REASON, "home", False),
        "twilio-agent-connect": (_REASON, f"plugin {_PLUGIN}", False),
    }, items
    assert all(str(item["path"]).endswith("/SKILL.md") for item in items)
