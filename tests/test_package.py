"""tools/package.py: what stays out of the zip (by the parts of a file's path inside the addon, never by where the
checkout lies), and what a catalog entry asks for, from the addon's .toc only: needs (its X-Wuxian-Requires), min_app
(needs.workshop), min_kit (another addon's needs.WuxianKit), requires (its Dependencies) and, in WuxianKit's own, floor
(its X-WuxianKit-Floor). The field's own rules and vectors: test_requires.py."""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from kitmock import lupa

REPO = Path(__file__).resolve().parents[1]


def load_package():
    spec = importlib.util.spec_from_file_location("kit_package", REPO / "tools" / "package.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


package = load_package()


class Skip(unittest.TestCase):
    def test_by_the_parts_of_the_path(self):
        for rel in ("__pycache__/x.lua", "Core/__pycache__/kit.cpython-312.pyc", "Core/Kit.lua.bak", "Core/Kit.pyc",
                    "Old.bak/Kit.lua", "Core/KIT.LUA.BAK"):
            self.assertTrue(package.skipped(Path(rel)), rel)
        # a part that only holds the letters is not one of them
        for rel in ("Core/Kit.lua", "Core/my.bakery.lua", "Core/x.bak.lua", "Core/pycache/x.lua",
                    "Core/__pycache__.lua", "Core/a.pyc.md", "skills/kit-app.md"):
            self.assertFalse(package.skipped(Path(rel)), rel)

    def addon(self, root):
        """a small addon in root, with what is packed and what is not"""
        addon = root / "Tiny"
        for rel, text in (("Tiny.toc", "## Version: 0.1.0\r\n"), ("Tiny.lua", "local x = 1\r\n"),
                          ("Core/my.bakery.lua", "-- kept\n"), ("Core/Old.lua.bak", "-- out\n"),
                          ("Core/__pycache__/x.pyc", "out"), ("Saved.bak/Tiny.lua", "-- out\n")):
            p = addon / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode())
        return addon

    def test_where_the_checkout_lies_does_not_matter(self):
        """the same addon under a folder whose name holds .bak, .pyc and __pycache__ packs the same files (the old
        test on the whole path packed nothing there)"""
        with tempfile.TemporaryDirectory() as plain, tempfile.TemporaryDirectory(suffix=".bak") as bak:
            odd = Path(bak) / "__pycache__" / "work.pyc"
            odd.mkdir(parents=True)
            zips = []
            for root in (Path(plain), odd):
                addon = self.addon(root)
                self.assertEqual([p.relative_to(addon).as_posix() for p in package.files(addon)],
                                 ["Core/my.bakery.lua", "Tiny.lua", "Tiny.toc"])
                zips.append(package.pack(addon))
            self.assertEqual(zips[0], zips[1])                 # the same bytes, wherever it lies
            z = zipfile.ZipFile(io.BytesIO(zips[1]))
            self.assertEqual(z.namelist(), ["Tiny/Core/my.bakery.lua", "Tiny/Tiny.lua", "Tiny/Tiny.toc"])
            self.assertEqual(z.read("Tiny/Tiny.lua"), b"local x = 1\n")

    def test_the_kit_itself(self):
        rels = [p.relative_to(package.ADDON).as_posix() for p in package.files()]
        self.assertIn("WuxianKit.toc", rels)
        self.assertIn("skills/kit-app.md", rels)
        self.assertEqual([r for r in rels if "__pycache__" in r or r.endswith((".bak", ".pyc"))], [])


class Needs(unittest.TestCase):
    def test_the_tocs_say_it(self):
        """WuxianKit needs the workshop its skills are written for (0.7 opens the local apps and relays their reports);
        the guide adapters need a WuxianKit, and the game's Dependencies say it must be there"""
        kit = package.toc_fields(package.ADDON / "WuxianKit.toc")
        self.assertEqual(package.asks(kit),
                         ({"needs": {"workshop": "0.10.0"}, "min_app": "0.10.0", "floor": "0.6.0"}, []))
        skill = (package.ADDON / "skills" / "kit-app.md").read_text(encoding="utf-8")
        self.assertIn("wuxian listen", skill)
        guides = REPO / "WuxianKit_Guides"
        toc = package.toc_fields(guides / "WuxianKit_Guides.toc")
        self.assertNotIn("X-Wuxian-Kit", toc)                                       # replaced by X-Wuxian-Requires
        self.assertEqual(package.asks(toc, guides),
                         ({"needs": {"WuxianKit": "0.10.0"}, "min_kit": "0.10.0", "requires": ["WuxianKit"]}, []))
        self.assertNotIn("MIN_APP", vars(package))


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Catalog(unittest.TestCase):
    def run_main(self, out, *args):
        text = io.StringIO()
        with mock.patch.object(sys, "argv", ["package.py", "--out", str(out), *args]), \
                contextlib.redirect_stdout(text):
            self.assertEqual(package.main(), 0)
        catalog = json.loads((Path(out) / "extensions.json").read_text(encoding="utf-8"))
        return {e["id"]: e for e in catalog["addons"]}, text.getvalue()

    def test_the_entries(self):
        with tempfile.TemporaryDirectory() as out:
            entries, said = self.run_main(out)
            kit = entries["wuxiankit"]
            self.assertEqual((kit["needs"], kit["min_app"]), ({"workshop": "0.10.0"}, "0.10.0"))
            self.assertNotIn("min_kit", kit)
            self.assertNotIn("requires", kit)                          # no Dependencies
            self.assertEqual(kit["floor"], "0.6.0")                    # its .toc's X-WuxianKit-Floor
            self.assertEqual(kit["version"], "0.10.5")
            self.assertIn("needs 无限工坊 0.10.0 ->", said)
            self.assertTrue((Path(out) / kit["file"]).exists())

            entries, said = self.run_main(out, "--addon", "WuxianKit_Guides")
            guides = next(e for e in entries.values() if e["folder"] == "WuxianKit_Guides")
            self.assertEqual((guides["needs"], guides["min_kit"], guides["requires"]),
                             ({"WuxianKit": "0.10.0"}, "0.10.0", ["WuxianKit"]))
            self.assertEqual(guides["version"], kit["version"])        # the kit's number, its WuxianKit item 0.10.0
            self.assertNotIn("min_app", guides)                       # it names no workshop: an App of any version
            self.assertNotIn("floor", guides)                         # a floor is WuxianKit's own
            self.assertIn("needs WuxianKit 0.10.0 ->", said)
            self.assertEqual(list(entries)[0], "wuxiankit")            # the kit's entry stays beside it, first

    def test_the_same_version_again(self):
        """packed again with the same file: the notes of a language not given and the release date stay (only notes
        given change); a version not in the catalog yet takes today's date and the notes given"""
        with tempfile.TemporaryDirectory() as out:
            self.run_main(out, "--notes-zh", "修了一些问题", "--notes-en", "Some fixes")
            catalog = Path(out) / "extensions.json"
            data = json.loads(catalog.read_text(encoding="utf-8"))
            data["addons"][0]["released"] = "2026-01-02"                 # (packed on another day)
            catalog.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            kit = self.run_main(out)[0]["wuxiankit"]
            self.assertEqual((kit["notes"], kit["released"]), ({"zh": "修了一些问题", "en": "Some fixes"}, "2026-01-02"))
            kit = self.run_main(out, "--notes-en", "Fixes")[0]["wuxiankit"]
            self.assertEqual((kit["notes"], kit["released"]), ({"zh": "修了一些问题", "en": "Fixes"}, "2026-01-02"))
            data = json.loads(catalog.read_text(encoding="utf-8"))
            data["addons"][0]["version"] = "0.0.1"                       # the catalog's is another version
            catalog.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            kit = self.run_main(out)[0]["wuxiankit"]
            self.assertEqual(kit["notes"], {"zh": "", "en": ""})
            self.assertNotEqual(kit["released"], "2026-01-02")

    def test_the_flags_are_gone(self):
        """what an addon needs is said in its .toc, nowhere else"""
        with tempfile.TemporaryDirectory() as out:
            for flag in ("--min-app", "--min-kit"):
                with self.assertRaises(SystemExit) as stop:
                    self.run_main(out, flag, "0.6.0")
                self.assertIn(f"{flag} is gone", str(stop.exception))
                self.assertIn("X-Wuxian-Requires", str(stop.exception))
            self.assertFalse((Path(out) / "extensions.json").exists())

    def test_a_bad_item_is_warned_of(self):
        """an item that does not parse is left out of needs, and said on stderr"""
        toc = package.toc_fields(package.ADDON / "WuxianKit.toc")
        toc["X-Wuxian-Requires"] = "workshop 0.10.0, EllesmereUI x.y"
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as out, mock.patch.object(package, "toc_fields", return_value=toc), \
                contextlib.redirect_stderr(err):
            entries, _ = self.run_main(out)
        self.assertEqual(entries["wuxiankit"]["needs"], {"workshop": "0.10.0"})
        self.assertIn("'EllesmereUI x.y' left out", err.getvalue())

    def test_the_floor(self):
        """WuxianKit's entry carries its .toc's X-WuxianKit-Floor (normalized), none when the .toc has none; one that
        does not parse is left out and said on stderr"""
        toc = package.toc_fields(package.ADDON / "WuxianKit.toc")
        self.assertEqual(toc["X-WuxianKit-Floor"], "0.6.0")
        for text, want in (("0.8", "0.8.0"), (None, None), ("0.6.x", None)):
            changed = dict(toc)
            changed.pop("X-WuxianKit-Floor")
            if text is not None:
                changed["X-WuxianKit-Floor"] = text
            err = io.StringIO()
            with tempfile.TemporaryDirectory() as out,                     mock.patch.object(package, "toc_fields", return_value=changed), contextlib.redirect_stderr(err):
                entries, _ = self.run_main(out)
            self.assertEqual(entries["wuxiankit"].get("floor"), want, text)
            self.assertEqual("X-WuxianKit-Floor '0.6.x' left out" in err.getvalue(), text == "0.6.x")
        self.assertEqual(package.asks({"X-WuxianKit-Floor": "0.6.0"}, REPO / "WuxianKit_Guides"), ({}, []))


if __name__ == "__main__":
    unittest.main()
