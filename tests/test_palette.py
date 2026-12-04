"""The colour palette WuxianKit shares with WoWBridge (Core/UI/Palette.lua, the same file as 无限工坊's
addon/WoWBridge/Palette.lua): pinned by its sha256 (change it in both repositories together, see the file's head; with
WUXIAN_WORKSHOP set, compared with WoWBridge's byte for byte), loaded before Skin.lua, the newest version in force
(_G.WuxianPalette), and the core's colours as they were before the palette was shared: each name from the palette, its
own value when the palette has none, skySoft and amber the core's own."""
import hashlib
import os
import unittest
from pathlib import Path

from kitmock import KIT_DIR, Session, lupa, toc

PALETTE = KIT_DIR / "Core" / "UI" / "Palette.lua"
# the sha256 of the file with LF line endings: the same in 无限工坊's tests/addon/test_palette.py
SHA = "1b85a0e26c0c67163183b467ff02792b362af8209806c8d6a986c8d95643db77"
# the core's colours before the palette was shared (0.10.2): what it must still look like
LOOK = {"panel": "23242a", "panel2": "2b2f37", "line": "35363d", "fg": "e8e4d8", "muted": "9c9ea6", "gold": "d8a85a",
        "goldD": "8a6424", "goldSoft": "3a3120", "sky": "7fb3e0", "skySoft": "323b47", "ok": "6fcf97", "bad": "f28b82",
        "amber": "e89a3c", "ink": "1b1c21"}


def hexes(s):
    """the core's colours (ns.UI.Skin.C) as rrggbb"""
    out = {}
    for k, c in s.ns[b"UI"][b"Skin"][b"C"].items():
        out[k.decode()] = "".join("%02x" % round(c[i] * 255) for i in (1, 2, 3))
    return out


class TheFile(unittest.TestCase):
    def test_it_is_the_pinned_one(self):
        got = hashlib.sha256(PALETTE.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        self.assertEqual(got, SHA, "Core/UI/Palette.lua changed: raise its version, copy it to 无限工坊's "
                                   "addon/WoWBridge/Palette.lua and put its new sha256 in both repositories' test_palette.py")

    @unittest.skipUnless(os.environ.get("WUXIAN_WORKSHOP"), "WUXIAN_WORKSHOP (a checkout of 无限工坊) is not set")
    def test_it_is_wowbridges(self):
        theirs = Path(os.environ["WUXIAN_WORKSHOP"]) / "addon" / "WoWBridge" / "Palette.lua"
        self.assertTrue(theirs.is_file(), theirs)
        self.assertEqual(theirs.read_bytes().replace(b"\r\n", b"\n"), PALETTE.read_bytes().replace(b"\r\n", b"\n"))

    def test_the_toc_loads_it_before_the_skin(self):
        files = [p.relative_to(KIT_DIR).as_posix() for p in toc(KIT_DIR)[1]]
        self.assertLess(files.index("Core/UI/Palette.lua"), files.index("Core/UI/Skin.lua"))


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Look(unittest.TestCase):
    def session(self, before=None):
        return Session(self, saved={"WuxianPalette": before.encode()} if before else None)

    def test_the_look_is_as_it_was(self):
        s = self.session()
        self.assertEqual(hexes(s), LOOK)
        pal = s.g("WuxianPalette")
        self.assertEqual(pal[b"version"], 1)
        for k, v in pal[b"hex"].items():                         # every shared colour the core has is the same
            if k.decode() in LOOK:
                self.assertEqual(LOOK[k.decode()], v.decode(), k)

    def test_a_newer_palette_is_kept_and_read(self):
        s = self.session("{ version = 99, hex = { gold = 'ff0000', sky = 'nothex' } }")
        self.assertEqual(s.g("WuxianPalette")[b"version"], 99)    # not replaced by an older one
        got = hexes(s)
        self.assertEqual(got["gold"], "ff0000")
        self.assertEqual(got["sky"], LOOK["sky"])                # one that is no colour: the core's own
        self.assertEqual(got["panel"], LOOK["panel"])            # one it lacks: the core's own
        self.assertEqual((got["skySoft"], got["amber"]), (LOOK["skySoft"], LOOK["amber"]))

    def test_an_older_palette_is_replaced(self):
        s = self.session("{ version = 0, hex = { gold = 'ff0000' } }")
        self.assertEqual(s.g("WuxianPalette")[b"version"], 1)
        self.assertEqual(hexes(s), LOOK)


if __name__ == "__main__":
    unittest.main()
