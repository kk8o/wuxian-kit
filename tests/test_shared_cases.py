"""The test cases WuxianKit shares with 无限工坊 (tests/fixtures/shared/cases.json, the same file in both repositories:
see its `about` for how to change it), run through the core (ns.Fits and the limits, ns.apps.CheckId, ns.ParseRequires,
kit.local.set's options, kit.app.report) and the packer (tools/package.py: parse_requires, skills_from). 无限工坊 runs
the same file through its own checks (its tests/test_shared_cases.py). With WUXIAN_WORKSHOP set (a checkout of 无限工坊)
the two files are compared byte for byte too."""
import hashlib
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

from kitmock import lupa, py
from test_app_reconcile import Case
from test_apps_driver import DRIVEN

REPO = Path(__file__).resolve().parents[1]
CASES = REPO / "tests" / "fixtures" / "shared" / "cases.json"
# the sha256 of the file with LF line endings: the same in both repositories' tests
SHA = "7693cc6ffcbb9d0417e10208c524ab5c445ef39c17f7b6b195c801bdeb4c2e35"


def expand(v):
    """the file's values with {"$text": [[piece, times], ...]} as the text they make"""
    if isinstance(v, dict):
        if set(v) == {"$text"}:
            return "".join(piece * times for piece, times in v["$text"])
        return {k: expand(x) for k, x in v.items()}
    if isinstance(v, list):
        return [expand(x) for x in v]
    return v


def load():
    return expand(json.loads(CASES.read_text(encoding="utf-8")))


def package():
    spec = importlib.util.spec_from_file_location("kit_package_shared", REPO / "tools" / "package.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def lua_of(lua, v):
    """a JSON value as a Lua value (texts as bytes, null as nil)"""
    if isinstance(v, dict):
        t = lua.table()
        for k, x in v.items():
            t[k.encode()] = lua_of(lua, x)
        return t
    if isinstance(v, list):
        t = lua.table()
        for i, x in enumerate(v, 1):
            t[i] = lua_of(lua, x)
        return t
    return v.encode() if isinstance(v, str) else v


class TheFile(unittest.TestCase):
    def test_it_is_the_pinned_one(self):
        got = hashlib.sha256(CASES.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        self.assertEqual(got, SHA, "tests/fixtures/shared/cases.json changed: copy it to 无限工坊's tests/fixtures/"
                                   "shared/ too and put its new sha256 in both repositories' test_shared_cases.py")

    @unittest.skipUnless(os.environ.get("WUXIAN_WORKSHOP"), "WUXIAN_WORKSHOP (a checkout of 无限工坊) is not set")
    def test_it_is_the_workshops(self):
        theirs = Path(os.environ["WUXIAN_WORKSHOP"]) / "tests" / "fixtures" / "shared" / "cases.json"
        self.assertTrue(theirs.is_file(), theirs)
        self.assertEqual(theirs.read_bytes().replace(b"\r\n", b"\n"), CASES.read_bytes().replace(b"\r\n", b"\n"))


class Packer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases, cls.pkg = load(), package()

    def test_requires(self):
        for case in self.cases["requires"]:
            got = {k.lower(): v for k, v in self.pkg.parse_requires(case["text"])[0].items()}
            self.assertEqual(got, case["needs"], repr(case["text"]))

    def test_skills(self):
        for case in self.cases["skills"]:
            with tempfile.TemporaryDirectory() as d:
                for name, text in case["files"].items():
                    (Path(d) / name).write_bytes(text.encode("utf-8"))
                got, _ = self.pkg.skills_from(d)
            got = [dict(name=s["name"], title=s["title"]["en"], description=s["description"]["en"]) for s in got]
            self.assertEqual(got, case["skills"], case["why"])

    def test_the_kits_own_skills_are_all_taken(self):
        self.assertTrue(self.pkg.skills())                                    # (none left out: else SystemExit)


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Core(Case):
    @classmethod
    def setUpClass(cls):
        cls.cases = load()

    def test_ids(self):
        s = self.start()
        limits = self.lua(s, "__ns.Limits()")
        check = s.lua.eval(b"function(f, ...) return (pcall(f, ...)) end")
        for group in self.cases["ids"]:
            rule = group["rule"]
            most = limits.get(f"{rule}.bytes")
            reserved = limits.get(rule.rsplit(".", 1)[0] + ".reserved") or []
            for text, want in [(t, True) for t in group["ok"]] + [(t, False) for t in group["no"]]:
                v = lua_of(s.lua, text)
                got = bool(s.ns.Fits(rule.encode(), v)) and (most is None or len(v) <= most) and text not in reserved
                self.assertEqual(got, want, (rule, text))
                if rule == "app.id":                                       # the check the declarations go through
                    self.assertEqual(bool(check(s.ns.apps.CheckId, v)), want, text)

    def test_requires(self):
        s = self.start()
        for case in self.cases["requires"]:
            got = py(s.ns.ParseRequires(case["text"].encode())) or {}
            self.assertEqual({k.lower(): v for k, v in got.items()}, case["needs"], repr(case["text"]))

    def test_options(self):
        s = self.start()
        for case in self.cases["options"]:
            ext = lua_of(s.lua, {"id": "voice", "options": case["options"]})
            s.lua.eval(b"function(list) return WuxianKit:Call('kit.local.set', { extensions = { list } }) end")(ext)
            kept = self.lua(s, "__ns.LocalEntry('voice').options") or []
            whole = len(kept) == len(case["options"]) and all(
                len(k.get("choices") or []) == len(o.get("choices") or []) for k, o in zip(kept, case["options"]))
            self.assertEqual(whole, case["ok"], case["why"])

    def test_reports(self):
        s = self.start()
        self.agent(s, "kit.app.declare", DRIVEN)
        report = s.lua.eval(b"function(a) return (pcall(__fns['kit.app.report'], a)) end")
        for case in self.cases["reports"]:
            self.assertEqual(bool(report(lua_of(s.lua, case["report"]))), case["ok"], case["why"])


if __name__ == "__main__":
    unittest.main()
