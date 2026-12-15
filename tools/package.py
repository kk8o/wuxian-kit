r"""Packs WuxianKit for 无限工坊's extension catalog (wuxianwow.com/workshop/data/extensions.json, which the app's 扩展 page
reads): WuxianKit-<version>.zip, the WuxianKit folder as the AddOns folder holds it, and its catalog entry. The entry is
made from what the addon itself says: the .toc (version, titles, notes) and the manifest it gives in the test client, in
Chinese and in English (the extensions it holds with their titles, how many tools and events each has), plus the skills
in their folders. Both go into --out (dist\ in this repo by default; for a release, the folder the website serves as
/workshop/data): the zip beside extensions.json, the entry replacing the one of the same id there. A version
that is already in the catalog with another file is refused: a published file never changes (the site caches it for
good), so a change needs a new version. Packed again with the same file, its entry keeps its release date and the
notes of a language not given (--notes-zh, --notes-en).

--addon packs another addon of this repo the same way (WuxianKit_Guides: the guide adapters, released on their own):
its zip, and its entry with the extensions it brings (read in the test client with it loaded beside WuxianKit).

What an entry asks for comes from the addon's .toc only (one declaration, on the package itself):
  needs     its "## X-Wuxian-Requires: workshop 0.10.0, WuxianKit 0.7.0" as {name: version}: minimum versions of
            无限工坊 (workshop) and of addon folders, judged when the named thing is there (无限工坊 0.10.1 and later
            read it). An item without a version, or one that does not parse, is left out with a warning.
  min_app   needs.workshop, for 无限工坊 0.10.0 (none when the .toc names no workshop).
  min_kit   needs.WuxianKit in another addon's entry, for the website (none in WuxianKit's own).
  requires  the folders of its "## Dependencies" (无限工坊 does not install it while one is missing).
  floor     WuxianKit's own only: its "## X-WuxianKit-Floor: 0.6.0", the oldest WuxianKit an extension may have been
            made for and still run on it (none when the .toc has none; one that does not parse is left out with a
            warning).
To change what it needs, change the .toc: there are no flags for it (--min-app and --min-kit are gone).

  python tools\package.py [--addon WuxianKit_Guides] [--out <folder>] [--notes-zh "..."] [--notes-en "..."] [--replace]
"""
import argparse
import datetime
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ADDON = REPO / "WuxianKit"
OUT = REPO / "dist"
SKIP_NAMES = ("__pycache__",)              # a folder or file of this name, anywhere in the addon
SKIP_ENDS = (".bak", ".pyc")               # a folder or file whose name ends so

sys.path.insert(0, str(REPO / "tests"))


def toc_fields(path):
    out = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        m = re.match(r"##\s*([^:]+?)\s*:\s*(.*?)\s*$", line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def skipped(rel):
    """whether a file stays out of the zip. rel is its path inside the addon: each of its parts is looked at by itself
    (a name, or how a name ends), and nothing above the addon folder is, so where the checkout lies never matters"""
    return any(part in SKIP_NAMES or part.lower().endswith(SKIP_ENDS) for part in Path(rel).parts)


def files(addon=ADDON):
    for p in sorted(addon.rglob("*")):
        if p.is_file() and not skipped(p.relative_to(addon)):
            yield p


TEXT = (".lua", ".toc", ".xml", ".md", ".txt", ".json")


def contents(p):
    """a file as it goes in the zip: a text file with LF line ends, whatever the checkout made of them"""
    data = p.read_bytes()
    return data.replace(b"\r\n", b"\n") if p.suffix.lower() in TEXT else data


def pack(addon=ADDON):
    """the zip's bytes: WuxianKit/... with fixed times and LF text, so the same files make the same zip on any checkout
    (the compression is the Python's zlib: check a release against the catalog, not by rebuilding it elsewhere)"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files(addon):
            info = zipfile.ZipInfo(addon.name + "/" + p.relative_to(addon).as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, contents(p))
    return buf.getvalue()


class Checks:
    def assertIsNone(self, value, msg=None):
        if value is not None:
            raise SystemExit(f"the addon does not load in the test client: {msg or value}")


def manifest(locale, addon=ADDON):
    from kitmock import Session, py
    s = Session(Checks(), locale=locale, fixtures=() if addon == ADDON else (addon.name,))
    s.login()
    s.run(1)
    return py(s.lua.eval(b"WuxianKit:Manifest()"))


# a skill as 无限工坊 reads one (ARCHITECTURE section 7): its name lowercase letters, digits and -, a letter or digit
# first, at most 48; at most SKILLS_MOST files a folder, by file name; the shared cases (tests/fixtures/shared) hold both
SKILL_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}\Z")
SKILLS_MOST = 20


def front_matter(text):
    """the key: value lines between the --- lines at the top of a skill (LF or CRLF), keys lowercase"""
    m = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.S)
    meta = {}
    for line in (m.group(1).splitlines() if m else []):
        k, sep, v = line.partition(":")
        if sep and k.strip():
            meta[k.strip().lower()] = v.strip()
    return meta


def skills_from(folder):
    """the skills of a skills folder as 无限工坊 takes them: ([{name, title, description}] with title and description
    {zh, en}, [the files it leaves out: a name that is none, one past SKILLS_MOST])"""
    files = sorted(Path(folder).glob("*.md")) if Path(folder).is_dir() else []
    out, left = [], [p.name for p in files[SKILLS_MOST:]]
    for p in files[:SKILLS_MOST]:
        text = p.read_bytes().decode("utf-8", "replace")      # (bytes as 无限工坊 reads them: a lone CR ends no line)
        meta = front_matter(text.replace("\r\n", "\n"))
        name = (meta.get("name") or p.stem).strip().lower()
        if not SKILL_NAME.match(name):
            left.append(p.name)
            continue
        out.append({"name": name,
                    "title": {"zh": meta.get("title-zh") or name, "en": meta.get("title") or name},
                    "description": {"zh": meta.get("description-zh") or meta.get("description", ""),
                                    "en": meta.get("description", "")}})
    return out, left


def skills(addon=ADDON):
    if addon != ADDON:
        return []                                  # (another addon's: none yet)
    out = []
    # the core's first, then the extensions' (the kit brings no app, so no app's skills)
    folders = [(ADDON / "skills", "kit")] + [(d, d.parent.name.lower())
                                             for d in sorted(ADDON.glob("Extensions/*/skills")) if d.is_dir()]
    for folder, holder in folders:
        got, left = skills_from(folder)
        if left:
            raise SystemExit(f"{folder}: 无限工坊 leaves out {', '.join(left)} (a skill's name is lowercase letters, "
                             f"digits and -, at most 48; at most {SKILLS_MOST} skills a folder)")
        out += [{"name": s["name"], "extension": holder, "title": s["title"], "description": s["description"]}
                for s in got]
    return out


# ## X-Wuxian-Requires: comma separated items "<name> <version>"; name: workshop or an addon folder; version: 1 to 3
# dot-separated numbers (missing parts are 0). The same rules as WuxianKit's own reader (Core/Kit.lua) and 无限工坊's judge
ITEM = re.compile(r"^\s*(\S+)\s+(\S+)\s*$", re.ASCII)
VERSION = re.compile(r"^\d{1,6}(?:\.\d{1,6}){0,2}\Z", re.ASCII)
FOLDER = re.compile(r"^[A-Za-z0-9_!][A-Za-z0-9_!.-]{0,63}\Z")     # a name an item may give


def parse_requires(text):
    """the field's text -> ({name: "0.7.0"} with the names as first written, [the items left out]). An empty item
    (",,") is nothing to warn of; a name given twice, in any case: the higher version (both must be met)"""
    needs, bad = {}, []
    for item in (text or "").split(","):
        if not item.strip():
            continue
        m = ITEM.match(item)
        if not (m and version(m.group(2)) and FOLDER.match(m.group(1))):
            bad.append(item.strip())
            continue
        name, v = m.group(1), version(m.group(2))
        key = next((k for k in needs if k.lower() == name.lower()), name)
        if key not in needs or newer(v, needs[key]):
            needs[key] = v
    return needs, bad


def newer(a, b):
    """whether version a ("0.7.1") is newer than b"""
    return tuple(map(int, a.split("."))) > tuple(map(int, b.split(".")))


def version(text):
    """a version as WuxianKit reads one: "0.6" -> "0.6.0"; None unless 1 to 3 dot-separated numbers of 1 to 6 digits"""
    if not VERSION.match(text or ""):
        return None
    parts = [int(x) for x in text.split(".")] + [0, 0]
    return "%d.%d.%d" % tuple(parts[:3])


def floor(toc, addon=ADDON):
    """WuxianKit's floor from its .toc's X-WuxianKit-Floor: (the version or None, the text left out or None). Another
    addon has none"""
    text = toc.get("X-WuxianKit-Floor")
    if addon != ADDON or not text:
        return None, None
    v = version(text)
    return v, None if v else text


def dependencies(toc):
    """the folders of the .toc's ## Dependencies, as written"""
    return [f.strip() for f in toc.get("Dependencies", "").split(",") if f.strip()]


def asks(toc, addon=ADDON):
    """what an entry asks for, from the .toc: {needs?, min_app?, min_kit?, requires?, floor?}, and the items of
    X-Wuxian-Requires left out"""
    needs, bad = parse_requires(toc.get("X-Wuxian-Requires"))
    kit = next((v for k, v in needs.items() if k.lower() == "wuxiankit"), None)
    out = {}
    if needs:
        out["needs"] = needs
    if "workshop" in needs:
        out["min_app"] = needs["workshop"]
    if kit and addon != ADDON:
        out["min_kit"] = kit
    if dependencies(toc):
        out["requires"] = dependencies(toc)
    if floor(toc, addon)[0]:
        out["floor"] = floor(toc, addon)[0]
    return out, bad


def entry(toc, data, name, notes, addon=ADDON):
    zh, en = manifest("zhCN", addon), manifest("enUS", addon)
    titles = {e["id"]: e["title"] for e in zh["extensions"]}
    exts = []
    for e in en["extensions"]:
        if addon == ADDON and (e["id"] == "kit" or not e.get("builtin")):
            continue
        if addon != ADDON and e.get("addon") != addon.name:
            continue
        exts.append({"id": e["id"], "title": {"zh": titles.get(e["id"], e["title"]), "en": e["title"]},
                     "tools": len([c for c in e.get("capabilities") or [] if c["id"] not in ("kit.manifest", "kit.revision")]),
                     "events": len(e.get("events") or [])})
    plain = lambda t: re.sub(r"\s*\(WuxianKit\)$", "", t)
    wants, _ = asks(toc, addon)
    return {
        "id": toc.get("X-Wuxian-ID", addon.name.lower()), "folder": addon.name, "version": toc["Version"],
        "title": {"zh": plain(toc.get("Title-zhCN", "")), "en": plain(toc.get("Title", ""))},
        "summary": {"zh": toc.get("Notes-zhCN", ""), "en": toc.get("Notes", "")},
        "file": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        **wants, "protocol": en.get("protocol"),
        "extensions": exts, "skills": skills(addon),
        "notes": notes, "released": datetime.date.today().isoformat(),
        "homepage": toc.get("X-Website", "https://wuxianwow.com/workshop/extensions"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--addon", default="WuxianKit", help="the addon folder in this repo (WuxianKit_Guides)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--notes-zh", help="the release notes (default: the catalog's for this version, else none)")
    ap.add_argument("--notes-en")
    ap.add_argument("--min-app", help=argparse.SUPPRESS)            # gone: the .toc's X-Wuxian-Requires says it
    ap.add_argument("--min-kit", help=argparse.SUPPRESS)
    ap.add_argument("--replace", action="store_true", help="replace the same version (only one not uploaded yet)")
    a = ap.parse_args()
    for flag, value in (("--min-app", a.min_app), ("--min-kit", a.min_kit)):
        if value is not None:
            raise SystemExit(f"{flag} is gone: what an addon needs is its .toc's \"## X-Wuxian-Requires\" "
                             "(workshop 0.10.0, WuxianKit 0.7.0); change it there")
    addon = REPO / a.addon
    if not (addon / f"{a.addon}.toc").exists():
        raise SystemExit(f"no addon {a.addon} in {REPO}")
    toc = toc_fields(addon / f"{a.addon}.toc")
    for item in asks(toc, addon)[1]:
        print(f"warning: {a.addon}.toc: X-Wuxian-Requires item {item!r} left out (an item is \"<name> <version>\", "
              "the version 1 to 3 numbers: WuxianKit 0.7.0)", file=sys.stderr)
    if floor(toc, addon)[1]:
        print(f"warning: {a.addon}.toc: X-WuxianKit-Floor {floor(toc, addon)[1]!r} left out (1 to 3 numbers: 0.6.0)",
              file=sys.stderr)
    data = pack(addon)
    name = f"{a.addon}-{toc['Version']}.zip"
    a.out.mkdir(parents=True, exist_ok=True)
    catalog_path = a.out / "extensions.json"
    try:
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        catalog = {"format": 1, "addons": []}
    new = entry(toc, data, name, {"zh": a.notes_zh or "", "en": a.notes_en or ""}, addon)
    old = next((e for e in catalog.get("addons", []) if e.get("id") == new["id"]), None)
    same = old is not None and old.get("version") == new["version"]
    if same and old.get("sha256") != new["sha256"] and not a.replace:
        raise SystemExit(f"{name} is in the catalog with other contents: give {a.addon} a new version")
    if same:
        # the same version again (to check its hash, or with new notes): its notes stay but for a language given, and
        # its release date stays while its contents do
        was = old.get("notes") if isinstance(old.get("notes"), dict) else {}
        for lang, given in (("zh", a.notes_zh), ("en", a.notes_en)):
            if given is None:
                new["notes"][lang] = was.get(lang, "")
        if old.get("sha256") == new["sha256"] and old.get("released"):
            new["released"] = old["released"]
    there = a.out / name
    if there.exists() and there.read_bytes() != data and not a.replace:
        raise SystemExit(f"{there} is there with other contents: give {a.addon} a new version (or --replace one never "
                         "uploaded)")
    there.write_bytes(data)
    addons = [e for e in catalog.get("addons", []) if e.get("id") != new["id"]] + [new]
    catalog["addons"] = sorted(addons, key=lambda e: e.get("id") != "wuxiankit")   # the framework first, the rest as they were
    catalog["format"], catalog["updated"] = 1, datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    needs = ", ".join(f"{'无限工坊' if k == 'workshop' else k} {v}" for k, v in (new.get("needs") or {}).items()) \
        or "nothing"
    print(f"{name}: {len(data)} bytes, sha256 {new['sha256'][:12]}..., {len(new['extensions'])} extensions, "
          f"{len(new['skills'])} skills, needs {needs} -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
