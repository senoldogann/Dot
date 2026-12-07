"""Post cards and profile links agree on shared web and Python rules."""

import json
import re
from pathlib import Path

from dotagent.tools.cards import _HANDLES, _POST_HOSTS

JS = Path(__file__).parents[2] / "src/dotagent/server/static/js"


def test_post_cards_allow_the_same_platform_hosts_in_python_and_the_web() -> None:
    posts = (JS / "posts.js").read_text(encoding="utf-8")
    rows = re.findall(r'^\s*(\w+): \{ name: "[^"]+", hosts: (\[[^\]]*\]) \},$', posts, re.MULTILINE)
    assert {platform: tuple(json.loads(hosts)) for platform, hosts in rows} == _POST_HOSTS


def test_shared_post_and_profile_handle_patterns_agree() -> None:
    # posts.js only displays stored handles; services.js validates profile handles on the web.
    services = (JS / "services.js").read_text(encoding="utf-8")
    rows = dict(re.findall(r"^\s*(\w+): /\^(.+)\$/,\s*$", services, re.MULTILINE))
    assert rows.keys() & _HANDLES.keys() == {"x", "linkedin", "instagram"}
    for platform, pattern in rows.items():
        if platform in _HANDLES:
            assert pattern == _HANDLES[platform].pattern, platform
