"""Makes WuxianKit/Extensions/Codex/Secrets.lua, the list of what the 图鉴 (Codex) extension asks the game about each
character for wuxianwow.com's 解谜与彩蛋 (secrets): the site's data/secrets.json gives, in its track_ids, the quests
(q, done: C_QuestLog.IsQuestFlaggedCompleted) and the items (i, had: in the bags, the bank, worn, or learned as a toy, a
mount or a pet) its entries' progress reads. The site's docs/secrets.md (第二批, 进度) says the rest.

  python tools\\codex_secrets.py <wow-forever-codex\\data\\secrets.json> [--out <Secrets.lua>]

An entry added to the site after a WuxianKit release is not asked about until the next one: the site shows it as
「查不到」 for that character.
"""
import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "WuxianKit" / "Extensions" / "Codex" / "Secrets.lua"
PER_LINE = 10


def ids(track, kind):
    v = track.get(kind)
    if not isinstance(v, list) or not all(isinstance(x, int) and not isinstance(x, bool) and x > 0 for x in v):
        raise ValueError(f"track_ids.{kind} is a list of positive integers")
    return sorted(set(v))


def lua_list(values):
    if not values:
        return "{}"
    rows = [", ".join(str(x) for x in values[i:i + PER_LINE]) for i in range(0, len(values), PER_LINE)]
    if len(rows) == 1:
        return "{ " + rows[0] + " }"
    return "{\n" + "".join(f"\t\t{r},\n" for r in rows) + "\t}"


def render(data):
    """the text of Secrets.lua for the site's data/secrets.json (a dict)"""
    track = data.get("track_ids") if isinstance(data, dict) else None
    if not isinstance(track, dict):
        raise ValueError("no track_ids: this secrets.json is older than the site's 第二批 (进度)")
    stamp = data.get("build")
    if not isinstance(stamp, str) or not stamp:
        raise ValueError("no build")
    q, i = ids(track, "q"), ids(track, "i")
    return (
        "-- 生成，勿手改：python tools/codex_secrets.py <data/secrets.json>（无限图鉴的解谜与彩蛋，track_ids）\n"
        "-- 图鉴 (Codex): what the extension asks the game about each character, for the site's 解谜与彩蛋. stamp: the\n"
        "-- site's data build the list is from; q: quests done; i: items had (bags, bank, worn, or a toy, mount or pet).\n"
        "local codex = WuxianKit:Extension(\"codex\")\n"
        "codex.secrets = {\n"
        f"\tstamp = \"{stamp}\",\n"
        f"\tq = {lua_list(q)},\n"
        f"\ti = {lua_list(i)},\n"
        "}\n"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("secrets", type=Path, help="the site's data/secrets.json")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    try:
        data = json.loads(a.secrets.read_text(encoding="utf-8"))
        text = render(data)
    except (OSError, ValueError) as e:
        print(f"{a.secrets}: {e}", file=sys.stderr)
        return 1
    a.out.write_bytes(text.encode("utf-8"))
    track = data["track_ids"]
    print(f"wrote {a.out} ({data['build']}): {len(set(track['q']))} quests, {len(set(track['i']))} items")
    return 0


if __name__ == "__main__":
    sys.exit(main())
