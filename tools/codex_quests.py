"""Makes WuxianKit/Extensions/Codex/Quests.lua, the list of instance quests the 图鉴 (Codex) extension asks the game about
for wuxianwow.com's instance pages (接任务): the site's data/inst_quests.json gives, in its track_ids.q, every instance quest
and the quests of their chains before them (done: C_QuestLog.IsQuestFlaggedCompleted). The site's docs/inst-quests.md
(角色码, 扩展框架) says the rest.

  python tools\\codex_quests.py <wow-forever-codex\\data\\inst_quests.json> [--out <Quests.lua>]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from codex_secrets import ids, lua_list  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "WuxianKit" / "Extensions" / "Codex" / "Quests.lua"


def render(data):
    """the text of Quests.lua for the site's data/inst_quests.json (a dict)"""
    track = data.get("track_ids") if isinstance(data, dict) else None
    if not isinstance(track, dict):
        raise ValueError("no track_ids")
    stamp = data.get("build")
    if not isinstance(stamp, str) or not stamp:
        raise ValueError("no build")
    q = ids(track, "q")
    return (
        "-- 生成，勿手改：python tools/codex_quests.py <data/inst_quests.json>（无限图鉴的副本任务，track_ids）\n"
        "-- 图鉴 (Codex): the instance quests (and the quests of their chains) the extension asks the game about each\n"
        "-- character, for the site's instance pages. stamp: the site's data build the list is from; q: quests done.\n"
        "local codex = WuxianKit:Extension(\"codex\")\n"
        "codex.quests = {\n"
        f"\tstamp = \"{stamp}\",\n"
        f"\tq = {lua_list(q)},\n"
        "}\n"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inst_quests", type=Path, help="the site's data/inst_quests.json")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    try:
        data = json.loads(a.inst_quests.read_text(encoding="utf-8"))
        text = render(data)
    except (OSError, ValueError) as e:
        print(f"{a.inst_quests}: {e}", file=sys.stderr)
        return 1
    a.out.write_bytes(text.encode("utf-8"))
    print(f"wrote {a.out} ({data['build']}): {len(set(data['track_ids']['q']))} quests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
