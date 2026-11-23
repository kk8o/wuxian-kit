"""Versions an addon needs (## X-Wuxian-Requires) and the gate on them: the field read by WuxianKit (Core/Kit.lua) and by
the packer (tools/package.py) with the same rules, passing the shared test vectors of 无限工坊's judge; an extension whose
folder requirement is not met is outdated (kit.extensions and the manifest say what it needs and what is not met), not
loaded at login nor when turned on (the window, an agent), shown in /wk and in the addon compartment's tooltip, never in
chat; one that loads by itself (no LoadOnDemand) is only reported. workshop items are not judged in the game, and a
folder that is not installed counts as met.

The floor, the other direction: WuxianKit's .toc says ## X-WuxianKit-Floor, the oldest WuxianKit an extension may have
been made for (its X-Wuxian-Requires item for WuxianKit, else LEGACY 0.7.0); one made for an older one is too old, held
back the same way (outdated wins when both apply)."""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

import kitmock
from kitmock import KIT_DIR, Session, click, lupa, py, texts

REPO = Path(__file__).resolve().parents[1]

# the shared vectors (I1 of the contract): the field's text -> what it asks for
PARSED = [
    ("workshop 0.10.0, WuxianKit 0.7.0", {"workshop": "0.10.0", "WuxianKit": "0.7.0"}),
    ("  WuxianKit   0.7 ", {"WuxianKit": "0.7.0"}),
    ("WuxianKit 0.7.1,EllesmereUI 1.2.3", {"WuxianKit": "0.7.1", "EllesmereUI": "1.2.3"}),
    ("WuxianKit", {}),                                                    # no version: ignored
    ("WuxianKit x.y, workshop 0.10", {"workshop": "0.10.0"}),
    ("", {}),
    ("wuxiankit 0.7.0", {"wuxiankit": "0.7.0"}),                          # the name as written
    # more of the same rules: 1 to 3 numbers and nothing else, one name and one version, empty items nothing
    ("WuxianKit 1..2, A 0.7.0.1, B 0.7.0-beta, C D 1.0, E 07.1", {"E": "7.1.0"}),
    (",, F 2 ,", {"F": "2.0.0"}),
]
# needs, has -> met
MET = [("0.7.0", "0.7.0", True), ("0.7.1", "0.7.0", False), ("0.7", "0.7.0", True), ("0.10.0", "0.9.13", False),
       ("0.7.0", "0.10.0.dev3", True), ("0.7.0", "?", True), ("0.7.0", None, True), ("1.2.1", "1.2.1-beta", True),
       ("0.7.0", "", True)]


def load_package():
    spec = importlib.util.spec_from_file_location("kit_package_requires", REPO / "tools" / "package.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Packer(unittest.TestCase):
    def test_the_vectors(self):
        package = load_package()
        for text, want in PARSED:
            self.assertEqual(package.parse_requires(text)[0], want, text)
        self.assertEqual(package.parse_requires("WuxianKit, workshop 0.10, WuxianKit x.y")[1],
                         ["WuxianKit", "WuxianKit x.y"])               # left out, with a warning
        self.assertEqual(package.parse_requires(None), ({}, []))
        self.assertEqual(package.parse_requires(",, F 2 ,")[1], [])     # empty items: nothing to warn of

    def test_what_an_entry_asks_for(self):
        package = load_package()
        guides = REPO / "WuxianKit_Guides"
        self.assertEqual(package.asks({"X-Wuxian-Requires": "workshop 0.10.0"}),
                         ({"needs": {"workshop": "0.10.0"}, "min_app": "0.10.0"}, []))
        self.assertEqual(package.asks({"X-Wuxian-Requires": "wuxiankit 0.6, Bad", "Dependencies": "WuxianKit, Ellesmere"},
                                      guides),
                         ({"needs": {"wuxiankit": "0.6.0"}, "min_kit": "0.6.0", "requires": ["WuxianKit", "Ellesmere"]},
                          ["Bad"]))
        self.assertEqual(package.asks({"X-Wuxian-Requires": "WuxianKit 0.7.0"}),     # WuxianKit's own: no min_kit
                         ({"needs": {"WuxianKit": "0.7.0"}}, []))
        self.assertEqual(package.asks({}), ({}, []))


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Reader(unittest.TestCase):
    def test_the_vectors(self):
        s = Session(self)
        for text, want in PARSED:
            self.assertEqual(py(s.ns[b"ParseRequires"](text.encode())), want, text)
        self.assertEqual(py(s.ns[b"ParseRequires"](None)), {})
        met = s.ns[b"VersionMet"]
        for needs, has, want in MET:
            self.assertEqual(met(needs.encode(), has.encode() if has is not None else None), want, (needs, has))


class Helpers:
    def session(self, requires, fixtures=("WxDemo",), locale="enUS", by_itself=False, floor=False, disabled=False):
        """WuxianKit with the fixtures installed, WxDemo's .toc saying ## X-Wuxian-Requires: <requires> (None: nothing);
        by_itself: the client loads WxDemo at start (no LoadOnDemand) right after WuxianKit; floor: WuxianKit's .toc
        says ## X-WuxianKit-Floor: <floor> (None: no such line; False: as in this repo); disabled: WxDemo is turned off
        in the game's addon list"""
        real = kitmock.toc

        def toc(folder):
            meta, files = real(folder)
            if folder == KIT_DIR and floor is not False:
                meta.pop("X-WuxianKit-Floor", None)
                if floor is not None:
                    meta["X-WuxianKit-Floor"] = floor
            return meta, files

        with mock.patch.object(kitmock, "toc", toc):
            s = Session(self, fixtures=fixtures, locale=locale)
        if requires is not None:
            s.lua.execute(b"for _, a in ipairs(__installed) do if a.name == 'WxDemo' then "
                          b"a.meta['X-Wuxian-Requires'] = " + repr(requires).encode() + b" end end")
        if disabled:
            s.lua.execute(b"C_AddOns.DisableAddOn('WxDemo')")
        s.fire("ADDON_LOADED", "WuxianKit")
        if by_itself:
            s.lua.execute(b"C_AddOns.LoadAddOn('WxDemo')")
        s.fire("PLAYER_LOGIN")
        s.fire("PLAYER_ENTERING_WORLD")
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def rows(self, s):
        return {e["id"]: e for e in py(s.lua.eval(b"WuxianKit:Call('kit.extensions', {})"))}

    def page(self, s, id):
        s.lua.execute(f"WuxianKit:Window({id!r})".encode())
        w = s.g("WuxianKitWindow")
        c = w[b"checks"]
        checks = {c[i][b"label"][b"text"].decode(): c[i] for i in range(1, len(c) + 1) if c[i][b"shown"]}
        return "\n".join(texts(w[b"body"])), checks

    def tooltip(self, s):
        """the addon compartment's tooltip as the client shows it: (addon name, the menu's button)"""
        s.lua.execute(b"__button = __button or CreateFrame('Button') WuxianKit_OnCompartmentEnter('WuxianKit', __button)")
        tip = s.g("GameTooltip")
        shown = s.lua.eval(b"GameTooltip.shown and GameTooltip.owner == __button")
        text = tip[b"text"].decode() if shown else None
        s.lua.execute(b"WuxianKit_OnCompartmentLeave('WuxianKit', __button)")
        self.assertFalse(tip[b"shown"])
        return text


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Gate(Helpers, unittest.TestCase):
    def test_outdated_not_loaded(self):
        """WxDemo needs a newer WuxianKit (and a 无限工坊 the game cannot judge): not loaded at login; its row and the
        manifest's entry say what it needs; turned on from the window or by an agent it is still not loaded; the
        window and the tooltip say why, the chat says nothing"""
        s = self.session("workshop 99.0, WuxianKit 9.0")
        self.assertEqual(s.loaded, ["WuxianKit"])
        demo = self.rows(s)["demo"]
        unmet = [{"name": "WuxianKit", "needs": "9.0.0", "has": "0.10.1"}]
        self.assertEqual((demo["state"], demo["gate"], demo["toc"], demo["needs"], demo["unmet"], demo["addon"]),
                         ("outdated", "outdated", "1.2.3", {"workshop": "99.0.0", "WuxianKit": "9.0.0"}, unmet, "WxDemo"))
        entry = next(e for e in py(s.lua.eval(b"WuxianKit:Manifest()"))["extensions"] if e["id"] == "demo")
        self.assertEqual((entry["state"], entry["gate"], entry["toc"], entry["needs"], entry["unmet"]),
                         ("outdated", "outdated", "1.2.3", demo["needs"], unmet))
        ok, why = s.ns[b"Switch"](b"demo", True)                           # the window's switch, or ns.Switch
        self.assertEqual((ok, why.decode()), (False, "needs WuxianKit 9.0.0 (has 0.10.1)"))
        self.assertEqual(s.loaded, ["WuxianKit"])
        self.assertTrue(s.ns[b"Switch"](b"demo", False))                   # off: remembered
        self.assertTrue(s.ns[b"db"][b"off"][b"demo"])
        ok, _ = s.ns[b"Switch"](b"demo", True)                             # refused: still off, no "on" stored
        self.assertFalse(ok)
        self.assertTrue(s.ns[b"db"][b"off"][b"demo"])
        self.assertEqual(self.rows(s)["demo"]["state"], "outdated")
        ok, err = s.lua.eval(b"pcall(WuxianKit.Call, WuxianKit, 'kit.extension.set', { extension = 'demo', value = true }, "
                             b"{ source = 'agent' })")
        self.assertFalse(ok)
        self.assertIn("demo is outdated and not loaded: needs WuxianKit 9.0.0 (has 0.10.1)", err.decode())
        self.assertEqual(s.loaded, ["WuxianKit"])
        body, checks = self.page(s, "demo")
        self.assertIn("Needs WuxianKit 9.0.0", body)
        self.assertIn("Available once WuxianKit is updated", body)          # not "Shown when enabled": it cannot be
        self.assertNotIn("Shown when enabled", body)
        self.assertNotIn("Enabled", checks)                                 # nothing to turn on
        self.assertEqual(self.tooltip(s), "Wuxian Workshop · WuxianKit\n"
                                          "|cffe89a3cExtensions that need a newer WuxianKit: 1|r")
        self.assertNotIn("9.0.0", s.chat())
        self.assertNotIn("WxDemo", s.chat())
        self.assertNotIn("Demo", s.chat())

    def test_in_chinese(self):
        s = self.session("WuxianKit 0.11", locale="zhCN")
        body, _ = self.page(s, "demo")
        self.assertIn("需要扩展框架 0.11.0", body)
        self.assertIn("更新扩展框架后可用", body)
        self.assertEqual(self.tooltip(s), "无限工坊 · 扩展框架\n|cffe89a3c1 个扩展需要更新扩展框架|r")
        self.assertNotIn("0.11.0", s.chat())

    def test_met_and_not_judged(self):
        """met: this WuxianKit or older, workshop at any version (not judged in the game), a folder that is not
        installed, an installed one at its version (any case); WuxianKit at a version that is not a row of numbers is
        not judged either"""
        s = self.session("WuxianKit 0.7.1, workshop 99.0, NotThere 5.0, myguildtools 1.0",
                         fixtures=("WxDemo", "MyGuildTools"))
        self.assertEqual(s.loaded, ["WuxianKit", "WxDemo", "MyGuildTools"])
        rows = self.rows(s)
        demo = rows["demo"]
        self.assertEqual((demo["state"], demo["needs"], demo.get("unmet")),
                         ("on", {"WuxianKit": "0.7.1", "workshop": "99.0.0", "NotThere": "5.0.0",
                                 "myguildtools": "1.0.0"}, None))
        self.assertEqual((rows["myguild"]["toc"], rows["myguild"].get("needs")), ("1.0.0", None))   # nothing asked
        self.assertEqual((rows["kit"].get("toc"), rows["kit"].get("needs"), rows["tune"].get("toc")),
                         (None, None, None))                                # the kit's own rows: no addon's fields
        self.assertIsNone(self.tooltip(s).partition("\n")[2] or None)       # the title only
        s.lua.execute(b"WuxianKit.VERSION = '0.8.0.dev2'")
        self.assertEqual(py(s.lua.eval(b"{ WuxianKit:Needs('WxDemo') }"))[1:], [])   # needs only: all met
        s.lua.execute(b"WuxianKit.VERSION = '?'")
        s.lua.execute(b"for _, a in ipairs(__installed) do if a.name == 'WxDemo' then "
                      b"a.meta['X-Wuxian-Requires'] = 'WuxianKit 9.0' end end")
        self.assertEqual(self.rows(s)["demo"]["state"], "on")

    def test_another_folder(self):
        """a folder at a version older than asked: outdated, under its name as written; the tooltip's line names
        addons"""
        s = self.session("MYGUILDTOOLS 2.0", fixtures=("WxDemo", "MyGuildTools"))
        self.assertEqual(s.loaded, ["WuxianKit", "MyGuildTools"])
        demo = self.rows(s)["demo"]
        self.assertEqual((demo["state"], demo["unmet"]),
                         ("outdated", [{"name": "MYGUILDTOOLS", "needs": "2.0.0", "has": "1.0.0"}]))
        body, _ = self.page(s, "demo")
        self.assertIn("Needs MYGUILDTOOLS 2.0.0", body)
        self.assertIn("Available once the addons it needs are updated", body)
        self.assertEqual(self.tooltip(s), "Wuxian Workshop · WuxianKit\n|cffe89a3cExtensions that need a newer addon: 1|r")

    def test_one_that_loads_by_itself(self):
        """an addon without LoadOnDemand the client loaded: the kit cannot stop it and only reports it outdated (gate);
        it runs and stays on (state, capabilities in the manifest), shown enabled with a note; its switch stays; the
        tooltip counts it"""
        s = self.session("WuxianKit 9.0", by_itself=True)
        self.assertEqual(s.loaded, ["WuxianKit", "WxDemo"])
        demo = self.rows(s)["demo"]
        self.assertEqual((demo["state"], demo["gate"], demo["unmet"][0]["needs"], demo.get("builtin")),
                         ("on", "outdated", "9.0.0", None))
        self.assertGreater(demo["capabilities"], 0)
        entry = next(e for e in py(s.lua.eval(b"WuxianKit:Manifest()"))["extensions"] if e["id"] == "demo")
        self.assertEqual((entry["state"], entry["gate"]), ("on", "outdated"))
        self.assertIn("demo.volume.get", [c["id"] for c in entry["capabilities"]])
        self.assertEqual(py(s.lua.eval(b"WuxianKit:Call('demo.volume.get', {})")), {"value": 3})
        body, checks = self.page(s, "demo")
        self.assertIn("Enabled", body)                                      # its state
        self.assertIn("Needs WuxianKit 9.0.0", body)                       # and the note under it
        self.assertNotIn("Shown when enabled", body)
        self.assertNotIn("Available once", body)
        self.assertTrue(checks["Enabled"][b"checked"])
        self.assertEqual(self.tooltip(s), "Wuxian Workshop · WuxianKit\n"
                                          "|cffe89a3cExtensions that need a newer WuxianKit: 1|r")
        click(checks["Enabled"])                                            # off, and on again: it is loaded
        self.assertFalse(s.lua.eval(b"WuxianKit:Capability('demo.volume.get')"))
        self.assertEqual((self.rows(s)["demo"]["state"], self.rows(s)["demo"]["gate"]), ("off", "outdated"))
        self.assertTrue(s.ns[b"Switch"](b"demo", True))
        self.assertTrue(s.lua.eval(b"WuxianKit:Capability('demo.volume.get')"))

    def test_disabled(self):
        """turned off in the game's addon list: stays disabled (gate and unmet still on the row), not counted in the
        tooltip; its page says so, with the note"""
        s = self.session("WuxianKit 9.0", disabled=True)
        self.assertEqual(s.loaded, ["WuxianKit"])
        demo = self.rows(s)["demo"]
        self.assertEqual((demo["state"], demo["gate"], demo["unmet"][0]["needs"]), ("disabled", "outdated", "9.0.0"))
        entry = next(e for e in py(s.lua.eval(b"WuxianKit:Manifest()"))["extensions"] if e["id"] == "demo")
        self.assertEqual((entry["state"], entry["gate"]), ("disabled", "outdated"))
        self.assertIsNone(self.tooltip(s).partition("\n")[2] or None)      # the title only
        body, checks = self.page(s, "demo")
        self.assertIn("Disabled in the addon list", body)
        self.assertIn("Needs WuxianKit 9.0.0", body)
        self.assertNotIn("Enabled", checks)

    def test_the_guide_adapters(self):
        """WuxianKit_Guides (the kit's own number) asks for WuxianKit 0.10.0: met"""
        s = Session(self, fixtures=("WuxianKit_Guides",))
        s.login()
        s.run(1)
        guides = {e["id"]: e for e in py(s.lua.eval(b"WuxianKit:Call('kit.extensions', {})"))}["guides"]
        self.assertEqual((guides["toc"], guides["needs"], guides.get("unmet"), guides["state"]),
                         ("0.10.1", {"WuxianKit": "0.10.0"}, None, "on"))
        self.assertEqual(s.errors(), [])


TOO_OLD = "demo was made for WuxianKit 0.5.0; this WuxianKit 0.10.1 runs extensions made for 0.6.0 or later: update demo"


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Floor(Helpers, unittest.TestCase):
    def test_the_floor_read(self):
        """Kit.FLOOR: this repo's .toc says 0.6.0; another as written there, normalized; none, or one that does not
        parse: nil, and nothing is too old (no built in the rows, no floor in the manifest)"""
        self.assertIn("## X-WuxianKit-Floor: 0.6.0", (KIT_DIR / "WuxianKit.toc").read_text(encoding="utf-8"))
        for floor, want in ((False, "0.6.0"), ("0.8", "0.8.0"), (None, None), ("0.6.x", None)):
            s = self.session("WuxianKit 0.1", floor=floor)
            got = s.lua.eval(b"WuxianKit.FLOOR")
            self.assertEqual(got.decode() if got else None, want, floor)
            self.assertEqual(py(s.lua.eval(b"WuxianKit:Manifest()")).get("floor"), want)
            demo = self.rows(s)["demo"]
            self.assertEqual((demo["state"], demo.get("built")), ("too_old", "0.1.0") if want else ("on", None))

    def test_too_old_not_loaded(self):
        """WxDemo was made for WuxianKit 0.5.0, below the floor 0.6.0: not loaded at login; its row and the manifest's
        entry say what it was made for and the floor; turned on from the window or by an agent it is still not
        loaded; the window and the tooltip say why, the chat says nothing"""
        s = self.session("WuxianKit 0.5")
        self.assertEqual(s.loaded, ["WuxianKit"])
        rows = self.rows(s)
        demo = rows["demo"]
        self.assertEqual((demo["state"], demo["gate"], demo["built"], demo["floor"], demo["needs"], demo.get("unmet")),
                         ("too_old", "too_old", "0.5.0", "0.6.0", {"WuxianKit": "0.5.0"}, None))
        self.assertEqual((rows["kit"].get("built"), rows["tune"].get("built"), rows["kit"].get("gate")),
                         (None, None, None))                                # never too old
        manifest = py(s.lua.eval(b"WuxianKit:Manifest()"))
        self.assertEqual((manifest["kit"], manifest["floor"]), ("0.10.1", "0.6.0"))
        entry = next(e for e in manifest["extensions"] if e["id"] == "demo")
        self.assertEqual((entry["state"], entry["gate"], entry["built"], entry["floor"]),
                         ("too_old", "too_old", "0.5.0", "0.6.0"))
        kit = next(e for e in manifest["extensions"] if e["id"] == "kit")
        self.assertEqual((kit.get("built"), kit.get("floor")), (None, None))
        ok, why = s.ns[b"Switch"](b"demo", True)                           # the window's switch, or ns.Switch
        self.assertEqual((ok, why.decode()), (False, TOO_OLD))
        self.assertEqual(s.loaded, ["WuxianKit"])
        ok, err = s.lua.eval(b"pcall(WuxianKit.Call, WuxianKit, 'kit.extension.set', { extension = 'demo', value = true }, "
                             b"{ source = 'agent' })")
        self.assertFalse(ok)
        self.assertIn(TOO_OLD, err.decode())
        self.assertEqual(s.loaded, ["WuxianKit"])
        body, checks = self.page(s, "demo")
        self.assertIn("Too old: update this extension", body)
        self.assertIn("Available once this extension is updated", body)
        self.assertNotIn("Shown when enabled", body)
        self.assertNotIn("Enabled", checks)                                 # nothing to turn on
        self.assertEqual(self.tooltip(s), "Wuxian Workshop · WuxianKit\n"
                                          "|cffe89a3cExtensions too old for this WuxianKit: 1|r")
        for word in ("0.5.0", "0.6.0", "WxDemo", "Demo", "Too old"):
            self.assertNotIn(word, s.chat())

    def test_disabled(self):
        """too old and turned off in the game's addon list: stays disabled, not counted"""
        s = self.session("WuxianKit 0.5", disabled=True)
        demo = self.rows(s)["demo"]
        self.assertEqual((demo["state"], demo["gate"], demo["built"], demo["floor"]),
                         ("disabled", "too_old", "0.5.0", "0.6.0"))
        self.assertIsNone(self.tooltip(s).partition("\n")[2] or None)

    def test_in_chinese(self):
        s = self.session("WuxianKit 0.5", locale="zhCN")
        body, _ = self.page(s, "demo")
        self.assertIn("扩展版本过旧，需更新", body)
        self.assertIn("更新该扩展后可用", body)
        self.assertEqual(self.tooltip(s), "无限工坊 · 扩展框架\n|cffe89a3c1 个扩展版本过旧，需更新|r")
        self.assertNotIn("0.5.0", s.chat())
        self.assertNotIn("过旧", s.chat())

    def test_undeclared(self):
        """an extension that names no WuxianKit was made for LEGACY 0.7.0: fine at the floor 0.6.0, too old at 0.10.0
        (a workshop item plays no part); one made for the floor exactly is fine, its WuxianKit named in any case"""
        self.assertEqual(self.session(None).ns[b"LEGACY"], b"0.7.0")
        s = self.session(None)
        self.assertEqual(s.loaded, ["WuxianKit", "WxDemo"])
        demo = self.rows(s)["demo"]
        self.assertEqual((demo["state"], demo["built"], demo.get("floor")), ("on", "0.7.0", None))
        s = self.session("workshop 0.10.0", floor="0.10.0")
        self.assertEqual(s.loaded, ["WuxianKit"])
        demo = self.rows(s)["demo"]
        self.assertEqual((demo["state"], demo["built"], demo["floor"]), ("too_old", "0.7.0", "0.10.0"))
        ok, why = s.ns[b"Switch"](b"demo", True)
        self.assertEqual((ok, why.decode()), (False, "demo was made for WuxianKit 0.7.0; this WuxianKit 0.10.1 runs "
                                                     "extensions made for 0.10.0 or later: update demo"))
        s = self.session("wuxiankit 0.6", floor="0.6.0")
        demo = self.rows(s)["demo"]
        self.assertEqual((demo["state"], demo["built"]), ("on", "0.6.0"))

    def test_outdated_wins(self):
        """made for 0.5.0 and needing a newer MyGuildTools: outdated (what it needs is said), with built and floor; the
        tooltip counts it once, as outdated; the too-old line comes after the outdated ones"""
        s = self.session("WuxianKit 0.5, MyGuildTools 2.0", fixtures=("WxDemo", "MyGuildTools"))
        self.assertEqual(s.loaded, ["WuxianKit", "MyGuildTools"])
        demo = self.rows(s)["demo"]
        self.assertEqual((demo["state"], demo["gate"], demo["unmet"], demo["built"], demo["floor"]),
                         ("outdated", "outdated", [{"name": "MyGuildTools", "needs": "2.0.0", "has": "1.0.0"}], "0.5.0",
                          "0.6.0"))
        ok, why = s.ns[b"Switch"](b"demo", True)
        self.assertEqual((ok, why.decode()), (False, "needs MyGuildTools 2.0.0 (has 1.0.0)"))
        body, _ = self.page(s, "demo")
        self.assertIn("Needs MyGuildTools 2.0.0", body)
        self.assertIn("Available once the addons it needs are updated", body)
        self.assertNotIn("Too old", body)
        self.assertEqual(self.tooltip(s), "Wuxian Workshop · WuxianKit\n|cffe89a3cExtensions that need a newer addon: 1|r")
        s = self.session("WuxianKit 9.0", fixtures=("WxDemo", "MyGuildTools"), floor="0.10")
        self.assertEqual(s.loaded, ["WuxianKit"])
        rows = self.rows(s)
        self.assertEqual((rows["demo"]["state"], rows["myguild"]["state"], rows["myguild"]["built"]),
                         ("outdated", "too_old", "0.7.0"))
        self.assertEqual(self.tooltip(s), "Wuxian Workshop · WuxianKit\n"
                                          "|cffe89a3cExtensions that need a newer WuxianKit: 1|r\n"
                                          "|cffe89a3cExtensions too old for this WuxianKit: 1|r")
        self.assertNotIn("0.10.0", s.chat())

    def test_one_that_loads_by_itself(self):
        """a too-old addon without LoadOnDemand the client loaded: only reported (gate); it runs and stays on, and its
        switch stays"""
        s = self.session("WuxianKit 0.5", by_itself=True)
        self.assertEqual(s.loaded, ["WuxianKit", "WxDemo"])
        demo = self.rows(s)["demo"]
        self.assertEqual((demo["state"], demo["gate"], demo["built"], demo["floor"]), ("on", "too_old", "0.5.0", "0.6.0"))
        entry = next(e for e in py(s.lua.eval(b"WuxianKit:Manifest()"))["extensions"] if e["id"] == "demo")
        self.assertEqual((entry["state"], entry["gate"]), ("on", "too_old"))
        self.assertIn("demo.volume.get", [c["id"] for c in entry["capabilities"]])
        self.assertEqual(py(s.lua.eval(b"WuxianKit:Call('demo.volume.get', {})")), {"value": 3})
        body, checks = self.page(s, "demo")
        self.assertIn("Too old: update this extension", body)            # the note under its state
        self.assertNotIn("Available once", body)
        self.assertTrue(checks["Enabled"][b"checked"])
        self.assertEqual(self.tooltip(s), "Wuxian Workshop · WuxianKit\n"
                                          "|cffe89a3cExtensions too old for this WuxianKit: 1|r")
        self.assertNotIn("0.5.0", s.chat())


if __name__ == "__main__":
    unittest.main()
