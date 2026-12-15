"""What the manifest says of the kit's rules (I2 of the plan of 12-05; ARCHITECTURE section 7): limits (flat dotted keys,
the values the checks really use: Kit.lua's ns.LIMITS is where they read them), quiet (the core's topics that need not
ring), official on 无限工坊's own extensions, quiet on events declared with a forward. The revision: made of parts
kept until what they are made of changes, so only a change to the manifest makes kit.changed (not a report, an option,
the local list) and only the changed part is made again. An extension turned off has its game events unregistered."""
import re
import unittest

from kitmock import Session, lupa, py
from test_apps import AppCase

NEEDED = ("app.id", "app.reserved", "app.hear.max", "app.see.max", "app.label.bytes", "option.max",
          "option.choices.max", "option.step.positive", "report.key.bytes", "report.step", "report.text.bytes",
          "report.count.nonneg", "local.max")


class Limits(AppCase):
    def manifest(self, s):
        return self.lua(s, "WuxianKit:Manifest()")

    def test_the_keys_and_their_values(self):
        s = self.start()
        lim = self.manifest(s)["limits"]
        for key in NEEDED:
            self.assertIn(key, lim)
        self.assertEqual((lim["app.id"], lim["app.id.bytes"], lim["app.hear.max"], lim["app.see.max"],
                          lim["app.label.bytes"]), ("[a-z][a-z0-9_]*", 24, 16, 8, 24))
        self.assertEqual((lim["option.max"], lim["option.choices.max"], lim["option.step.positive"]), (16, 12, True))
        self.assertEqual((lim["report.key.bytes"], lim["report.step"], lim["report.step.bytes"],
                          lim["report.text.bytes"], lim["report.count.nonneg"]), (64, "[a-z0-9_]+", 24, 200, True))
        self.assertEqual(lim["local.max"], 32)
        self.assertEqual(lim["app.reserved"], sorted(lim["app.reserved"]))
        for word in ("yes", "no", "lang", "help"):                       # /wk's own words
            self.assertIn(word, lim["app.reserved"])

    def test_the_patterns_mean_the_same_in_python(self):
        s = self.start()
        lim = self.manifest(s)["limits"]
        texts = ["a", "ab_1", "1a", "_a", "A", "a-b", "a b", "", "a\n", "abc_", "x" * 30, "voice-2", "0", "a.b"]
        for key, p in lim.items():
            if not isinstance(p, str):
                continue
            for t in texts:
                lua = s.lua.eval(f"__ns.Fits({key!r}, {t!r})".encode())
                self.assertEqual(bool(lua), re.fullmatch(p, t) is not None, (key, t))

    def test_a_pattern_outside_the_subset_is_refused(self):
        s = self.start()
        for bad in ("a.b", "a{2}", "(a)", "a|b", "^a$", "a%d", "a\\\\d", "[a-]b-", "*a", "a**", "[]"):
            s.lua.execute(f"__ns.LIMITS['zz.bad'] = {bad!r}".encode())
            ok, err = s.lua.eval(b"pcall(__ns.Whole, 'zz.bad')")
            self.assertFalse(ok, bad)
            self.assertIn(b"subset", err)
        for good in ("[a-z][a-z0-9_]*", "[a-z0-9_-]+", "ab?c", "[^a]"):
            s.lua.execute(f"__ns.LIMITS['zz.good.{len(good)}'] = {good!r}".encode())
            self.assertTrue(s.lua.eval(f"pcall(__ns.Whole, 'zz.good.{len(good)}')".encode())[0], good)

    def test_the_checks_hold_to_them(self):
        s = self.start()
        err = self.fails(s, "kit.app.declare", "{ app = '" + "a" * 25 + "' }")
        self.assertIn("at most 24 bytes", err)
        self.assertIn("/wk lang", self.fails(s, "kit.app.declare", "{ app = 'lang' }"))
        self.agent(s, "kit.app.declare", "{ app = '" + "a" * 24 + "' }")
        hear = ", ".join(f"'bus:demo.x{i}'" for i in range(17))
        self.assertIn("at most 16", self.fails(s, "kit.app.declare", "{ app = 'big', hear = { " + hear + " } }"))

        def option(o):                                                   # a local extension's options, as kept
            self.call(s, "kit.local.set", "{ extensions = { { id = 'voice', options = { " + o + " } } } }")
            return self.lua(s, "__ns.LocalEntry('voice').options")
        self.assertIsNone(option("{ name = 'n', kind = 'number', value = 1, step = 0 }"))      # step: positive
        self.assertEqual(len(option(", ".join(f"{{ name = 'o{i}', kind = 'boolean', value = true }}"
                                              for i in range(20)))), 16)                        # option.max

    def test_quiet_and_official(self):
        s = self.start()
        m = self.manifest(s)
        self.assertEqual(m["quiet"], ["kit.dropped", "kit.extension", "kit.local"])
        for never in ("kit.ready", "kit.changed", "kit.proposal", "kit.app", "kit.option", "kit.local.option"):
            self.assertNotIn(never, m["quiet"])
        rows = {e["id"]: e for e in m["extensions"]}
        for eid in ("kit", "chat", "tune", "guide", "codex", "route"):
            self.assertIs(rows[eid].get("official"), True, eid)
        events = {v["topic"]: v for e in m["extensions"] for v in e.get("events") or []}
        self.assertIs(events["guide.change"].get("quiet"), True)          # declared with a forward
        self.assertNotIn("quiet", events["kit.proposal"])


class Official(unittest.TestCase):
    @unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
    def test_an_addon_of_ns_official_and_another(self):
        s = Session(self, fixtures=("WuxianKit_Guides", "WxDemo"))
        s.login()
        s.run(1)
        rows = {e["id"]: e for e in py(s.lua.eval(b"WuxianKit:Manifest()"))["extensions"]}
        self.assertIs(rows["guides"].get("official"), True)
        self.assertNotIn("official", rows["demo"])


class Revision(AppCase):
    def told(self, s):
        return [e["revision"] for e in self.events(s, "kit.changed")]

    def test_only_the_manifest_tells_kit_changed(self):
        s = self.start()
        rev = self.lua(s, "__ns.Revision()")
        for what in ("report", "local", "option", "scope", "nothing"):
            s.lua.execute(f"__ns.Changed({what!r}, WuxianKit:Extension('chat'))".encode())
        s.run(1)
        self.assertEqual(self.told(s), [])
        self.call(s, "kit.local.set", "{ extensions = { { id = 'voice', title = 'Voice' } } }")
        s.run(1)
        self.assertEqual(self.told(s), [])
        self.assertEqual(self.lua(s, "__ns.Revision()"), rev)
        self.agent(s, "kit.app.declare", "{ app = 'notes', title = 'Notes' }")
        s.run(1)
        self.assertEqual(len(self.told(s)), 1)
        self.assertNotEqual(self.told(s)[0], rev)

    def test_the_parts_kept_are_the_parts_made(self):
        s = self.start()
        made = lambda: self.lua(s, "WuxianKit:Manifest().revision")
        kept = lambda: self.lua(s, "__ns.Revision()")
        self.assertEqual(kept(), made())
        s.lua.execute(b"WuxianKit:Extension('chat'):See('zz', { doc = 'more', run = function() end })")
        self.assertEqual(kept(), made())
        s.lua.execute(b"__ns.Switch('route', false)")
        self.assertEqual(kept(), made())
        off = kept()
        s.lua.execute(b"__ns.SetLanguage('zhCN')")                       # every part made again, in Chinese
        zh = kept()
        self.assertNotEqual(zh, off)
        self.assertEqual(zh, made())
        s.lua.execute(b"__ns.SetLanguage('enUS')")
        self.assertEqual(kept(), off)
        s.lua.execute(b"__ns.Switch('route', true)")
        self.assertEqual(kept(), made())

    def test_a_change_makes_only_its_part_again(self):
        s = self.start()
        self.lua(s, "__ns.Revision()")
        s.lua.execute(b"__installed = 0 local get = __ns.Installed "
                      b"__ns.Installed = function(...) __installed = __installed + 1 return get(...) end")
        s.lua.execute(b"WuxianKit:Extension('chat'):See('zz', { doc = 'more', run = function() end })")
        self.lua(s, "__ns.Revision()")
        self.assertEqual(self.lua(s, "__installed"), 0)                    # not the installed addons, not all of it


class GameEvents(AppCase):
    def test_an_extension_off_has_its_game_events_unregistered(self):
        s = self.start()
        s.lua.execute(b"""
			local Region = getmetatable(CreateFrame('Frame')).__index
			__reg = {}
			local reg, unreg = Region.RegisterEvent, Region.UnregisterEvent
			Region.RegisterEvent = function(f, e) if e == 'ZZ_EVENT' then __reg[#__reg + 1] = 'on' end return reg(f, e) end
			Region.UnregisterEvent = function(f, e) if e == 'ZZ_EVENT' then __reg[#__reg + 1] = 'off' end return unreg(f, e) end
			__got = 0
			__events_known.ZZ_EVENT = true                    -- (the test's own event: the client has it)
			local x = WuxianKit:Extension('zz', {})
			x:On('ZZ_EVENT', function() __got = __got + 1 end)
		""")
        s.run(0.1)                                                         # (another addon's: on a moment later)
        s.fire("ZZ_EVENT")
        self.assertEqual(self.lua(s, "__got"), 1)
        s.lua.execute(b"__ns.Switch('zz', false)")
        s.fire("ZZ_EVENT")
        s.lua.execute(b"__ns.Switch('zz', true)")
        s.fire("ZZ_EVENT")
        self.assertEqual(self.lua(s, "__got"), 2)
        self.assertEqual(list(self.lua(s, "__reg")), ["on", "off", "on"])


if __name__ == "__main__":
    unittest.main()
