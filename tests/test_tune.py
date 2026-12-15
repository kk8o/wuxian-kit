"""调校 (Tune) under Lua 5.1 in the mock client: key bindings, macros (made a moment later: the step waits for them, and
one that never shows fails and is put back), Edit Mode layouts, talent loadouts, gear, sorting the bags, addons on and
off, profiles (kept, captured, applied as one proposal, shared as text), and gate 2 in the mock: one proposal of a
setting, a layout and a key, and one undo that brings them all back."""
import unittest

from kitmock import Session, click, lupa, py, texts


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Tune(unittest.TestCase):
    def start(self, **kw):
        s = Session(self, **kw)
        s.lua.execute(b"__events = {} WuxianKit:On('*', function(topic, data) "
                      b"__events[#__events + 1] = { topic = topic, data = data } end)")
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def call(self, s, cap, args="{}", opts="nil"):
        s.lua.execute(f"__answer = WuxianKit:Call({cap!r}, {args}, {opts})".encode())
        return py(s.g("__answer"))

    def fails(self, s, code):
        ok, err = s.lua.eval(f"pcall(function() {code} end)".encode())
        self.assertFalse(ok, code)
        return err.decode()

    def proposals(self, s, state=None):
        return [e["data"] for e in py(s.g("__events")) or []
                if e["topic"] == "kit.proposal" and (state is None or e["data"]["state"] == state)]

    def run_it(self, s):
        if s.ns[b"UI"].Settling():                       # another proposal just showed: the window waits a second
            s.run(1.1)
        click(s.g("WuxianKitProposal")[b"run"])

    def undo(self, s, pid):
        self.call(s, "kit.undo", f"{{ id = {pid} }}")
        self.run_it(s)

    def done(self, s, pid):
        return any(p["id"] == pid for p in self.proposals(s, "done"))

    def test_key_bindings(self):
        s = self.start()
        got = self.call(s, "tune.binding.get", "{ key = '1' }")
        self.assertEqual((got["value"], got["title"], got["category"]), ("ACTIONBUTTON1", "Action Button 1", "Action Bar"))
        p = self.call(s, "tune.binding.set", "{ key = 'shift-ctrl-f12', value = 'toggleworldmap' }")
        self.assertEqual((p["steps"][0]["preview"], p["steps"][0]["scope"]),
                         (["CTRL-SHIFT-F12: (none) → Open World Map (TOGGLEWORLDMAP)"], "tune.bindings"))
        self.run_it(s)
        self.assertEqual((py(s.g("__bindings"))["CTRL-SHIFT-F12"], s.g("__bindingSaves")), ("TOGGLEWORLDMAP", 1))
        self.undo(s, p["id"])
        self.assertNotIn("CTRL-SHIFT-F12", py(s.g("__bindings")))
        unbind = self.call(s, "tune.binding.set", "{ key = 'M' }")            # no command: the key is unbound
        self.assertEqual(unbind["steps"][0]["preview"], ["M: Open World Map (TOGGLEWORLDMAP) → (none)"])
        self.run_it(s)
        self.assertNotIn("M", py(s.g("__bindings")))
        for args, why in (("{ key = 'HYPER-F', value = 'MOVEFORWARD' }", "HYPER is not a modifier"),
                          ("{ key = 'F', value = 'FLY' }", "no binding command FLY"),
                          ("{ key = 'F', value = 'MACRO Nope' }", "no macro Nope")):
            self.assertIn(why, self.fails(s, f"WuxianKit:Call('tune.binding.set', {args})"))
        spell = self.call(s, "tune.binding.set", "{ key = 'F', value = 'spell Flash Heal' }")
        self.assertEqual(spell["steps"][0]["preview"], ["F: (none) → SPELL Flash Heal"])
        found = self.call(s, "tune.binding.find", "{ text = 'map' }")
        self.assertEqual([(b["command"], b["keys"] or []) for b in found], [("TOGGLEWORLDMAP", [])])
        self.assertEqual([b["command"] for b in self.call(s, "tune.binding.find")], ["MOVEFORWARD", "ACTIONBUTTON1", "ACTIONBUTTON2"])

    def test_nothing_set_up_runs_proposals(self):
        """a key bound to Run (WUXIANKIT_YES), to a click on a frame of WuxianKit's or to a macro that runs proposals, and
        a macro that runs them (/wk yes in any case and spacing, WuxianKit_Yes, the slash command's function, a click on
        a frame of WuxianKit's) are refused, from any source and in a profile: only the player binds Run, in the game's
        key bindings; the binding that declines (WUXIANKIT_NO) and /wk no are no harm"""
        s = self.start()
        s.lua.execute(b"table.insert(__bindingList, { 'WUXIANKIT_YES', 'BINDING_HEADER_WUXIANKIT' }) "
                      b"table.insert(__bindingList, { 'WUXIANKIT_NO', 'BINDING_HEADER_WUXIANKIT' }) "
                      b"table.insert(__macros.account, { name = 'go', icon = 134400, body = '/wk  YES\\n' })")
        for value in ("WUXIANKIT_YES", "wuxiankit_yes", "CLICK WuxianKitProposal:LeftButton", "MACRO go"):
            why = self.fails(s, f"WuxianKit:Call('tune.binding.set', {{ key = 'W', value = {value!r} }}, "
                                "{ source = 'remote:Bob Smith' })")
            self.assertIn("only the player binds a key that runs proposals", why)
        self.assertEqual(self.call(s, "tune.binding.set", "{ key = 'F9', value = 'WUXIANKIT_NO' }")["state"], "pending")
        for body in ("/wk yes", "/WK   Yes 3", "#showtooltip\n/cast Heal\n/wk\tyes", "/run WuxianKit_Yes()",
                     "/script SlashCmdList.WUXIANKIT('yes')", "/run SlashCmdList['WUXIANKIT']('y'..'es')",
                     "/run RunMacroText('/wk yes')", "/click WuxianKitProposal", "/wuxiankit yes"):
            s.g("_G")[b"__body"] = body.encode()
            why = self.fails(s, "WuxianKit:Call('tune.macro.set', { name = 'm', value = __body })")
            self.assertIn("only the player writes a macro that runs proposals", why)
        for body in ("/wk no", "/wk", "/cast Flash Heal"):
            self.assertEqual(self.call(s, "tune.macro.set", f"{{ name = 'm', value = '{body}' }}")["state"], "pending")
        kept = self.call(s, "tune.profile.save", "{ name = 'keys', steps = { { cap = 'tune.binding.set', args = { "
                                                 "key = 'W', value = 'WUXIANKIT_YES' } }, { cap = 'tune.macro.set', "
                                                 "args = { name = 'm', value = '/run WuxianKit_Yes()' } }, { cap = "
                                                 "'tune.binding.set', args = { key = 'F8', value = 'TOGGLEWORLDMAP' } } } }")
        self.assertEqual(len(kept["warnings"]), 2)
        s.lua.execute(b"__text = WuxianKit:Call('tune.profile.export', { name = 'keys' }).text")
        # the player's own profile kept before: those two left out (the player is told), the rest applied as ever
        applied = self.call(s, "tune.profile.apply", "{ name = 'keys' }")
        self.assertEqual((applied["state"], [x["cap"] for x in applied["steps"]], applied["left_out"]),
                         ("pending", ["tune.binding.set"], 2))
        self.assertEqual(applied["steps"][0]["args"]["key"], "F8")
        self.assertIn("2 left out: set keys and macros that run proposals yourself", s.chat())
        self.call(s, "tune.profile.save", "{ name = 'only', steps = { { cap = 'tune.binding.set', args = { "
                                          "key = 'W', value = 'WUXIANKIT_YES' } } } }")
        self.assertIn("nothing else to apply", self.fails(s, "WuxianKit:Call('tune.profile.apply', { name = 'only' })"))
        # someone else's: refused whole
        self.assertEqual(len(self.call(s, "tune.profile.import", "{ text = __text, name = 'shared' }")["warnings"]), 2)
        self.assertIn("only the player binds", self.fails(s, "WuxianKit:Call('tune.profile.apply', { name = 'shared' })"))
        # the player's own key and macro for Run: capture leaves them out, a line says which; the profile applies
        s.lua.execute(b"__bindings.W = 'WUXIANKIT_YES'")
        mine = self.call(s, "tune.profile.capture", "{ name = 'mine', keys = { 'W', 'M' }, macros = { 'go' } }")
        self.assertEqual(len(mine["warnings"]), 1)
        self.assertIn("left out: key W, macro go", mine["warnings"][0])
        steps = self.call(s, "tune.profile.get", "{ name = 'mine' }")["steps"]
        self.assertEqual([(x["cap"], x["args"]["key"]) for x in steps], [("tune.binding.set", "M")])
        self.assertIn("nothing else to keep", self.fails(s, "WuxianKit:Call('tune.profile.capture', { name = 'x', "
                                                            "keys = { 'W' } })"))
        self.assertEqual(py(s.g("__bindings"))["W"], "WUXIANKIT_YES")

    def test_a_macro_from_another_player_or_a_shared_profile_runs_no_code(self):
        """another player's proposal (remote:) or a shared profile (import:) writes no macro holding a command that runs
        code (/run, /script, /dump, /tinspect, /console, /click: by every name the client gives them, its own language's
        too, an addon's alias of the same function, in any case, anywhere in the text); the refusal says why. The
        agent's proposals and the player's own profiles may; deleting a macro, /cast and the like are no code"""
        s = self.start()
        s.lua.execute("SlashCmdList.SCRIPT = function() end SLASH_SCRIPT1, SLASH_SCRIPT2, SLASH_SCRIPT3 = "
                      "'/script', '/run', '/脚本' SlashCmdList.LUA = SlashCmdList.SCRIPT SLASH_LUA1 = '/lua' "
                      "table.insert(__macros.account, { name = 'old', icon = 134400, body = '/cast Heal' })".encode())
        code = ("/run print(1)", "/SCRIPT x()", "#showtooltip\n  /dump GetTime()", "/tinspect _G",
                "/console scriptErrors 1", "/click ActionButton1", "/cast Heal\n|cff000000/run X()|r", "/脚本 x()",
                "/cast Heal\n/lua x()")
        for body in code:
            s.g("_G")[b"__body"] = body.encode("utf-8")
            for source in ("remote:Bob Smith", "import:shared"):
                why = self.fails(s, f"WuxianKit:Call('tune.macro.set', {{ name = 'm', value = __body }}, "
                                    f"{{ source = '{source}' }})")
                self.assertIn("a macro from another player or a shared profile cannot run code", why, (body, source))
            self.assertEqual(self.call(s, "tune.macro.set", "{ name = 'm', value = __body }", "{ source = 'agent' }")
                             ["state"], "pending", body)
        why = self.fails(s, "WuxianKit:Call('tune.macro.set', { name = 'm', value = '/cast X\\n/RUN y()' }, "
                            "{ source = 'remote:Bob Smith' })")
        self.assertIn("cannot run code (/RUN)", why)                          # the command, as written
        for body in ("/cast Flash Heal", "/use 13\\n/castsequence a, b", "/say /running late", "/cast [mod] Heal; Renew"):
            p = self.call(s, "tune.macro.set", f"{{ name = 'm', value = '{body}' }}", "{ source = 'remote:Bob Smith' }")
            self.assertEqual(p["state"], "pending", body)
        p = self.call(s, "tune.macro.set", "{ name = 'old' }", "{ source = 'remote:Bob Smith' }")   # deleting one
        self.assertEqual(p["state"], "pending")
        # profiles: the player's own applies; the same shared is warned of at import and refused whole
        self.call(s, "tune.profile.save", "{ name = 'mine', steps = { { cap = 'tune.macro.set', args = { name = 'm', "
                                          "value = '/run print(1)' } }, { cap = 'tune.cvar.set', args = { "
                                          "name = 'nameplateShowAll', value = 1 } } } }")
        mine = self.call(s, "tune.profile.apply", "{ name = 'mine' }", "{ source = 'agent' }")
        self.assertEqual((mine["state"], len(mine["steps"]), mine.get("left_out")), ("pending", 2, None))
        s.lua.execute(b"__text = WuxianKit:Call('tune.profile.export', { name = 'mine' }).text")
        kept = self.call(s, "tune.profile.import", "{ text = __text, name = 'shared' }")
        self.assertEqual(len(kept["warnings"]), 1)
        self.assertIn("step 1 (tune.macro.set): a macro from another player or a shared profile cannot run code (/run)",
                      kept["warnings"][0])
        why = self.fails(s, "WuxianKit:Call('tune.profile.apply', { name = 'shared' }, { source = 'agent' })")
        self.assertIn("tune.macro.set: a macro from another player or a shared profile cannot run code (/run)", why)

    def test_a_key_or_an_addon_from_another_player_runs_no_code(self):
        """from another player (remote:) or a shared profile (import:) a key is not bound to CLICK, nor to a macro whose
        text runs code, and no addon or extension is turned on (its code would run); a binding command, SPELL, ITEM, a
        macro with no code, an addon or an extension off are fine; the agent's proposals may do all of it"""
        s = self.start(fixtures=("WxDemo",))
        s.lua.execute(b"table.insert(__macros.account, { name = 'code', icon = 134400, body = '/cast Heal\\n/run X()' }) "
                      b"table.insert(__macros.account, { name = 'clean', icon = 134400, body = '/cast Heal' }) "
                      b"C_AddOns.DisableAddOn('WxDemo', UnitGUID('player'))")
        for source in ("remote:Bob Smith", "import:shared"):
            for value, why in (("CLICK ActionButton1:LeftButton", "cannot click a frame (CLICK)"),
                               ("click SomeButton", "cannot click a frame (CLICK)"),
                               ("MACRO code", "cannot run a macro that runs code (/run)")):
                self.assertIn(why, self.fails(s, f"WuxianKit:Call('tune.binding.set', {{ key = 'F7', value = '{value}' }}, "
                                                 f"{{ source = '{source}' }})"), (value, source))
            for value in ("TOGGLEWORLDMAP", "SPELL Heal", "ITEM Hearthstone", "MACRO clean"):
                p = self.call(s, "tune.binding.set", f"{{ key = 'F7', value = '{value}' }}", f"{{ source = '{source}' }}")
                self.assertEqual(p["state"], "pending", (value, source))
            self.assertIn("an addon cannot be turned on from another player or a shared profile",
                          self.fails(s, f"WuxianKit:Call('tune.addon.set', {{ name = 'WxDemo', value = true }}, "
                                        f"{{ source = '{source}' }})"))
            self.assertIn("an extension cannot be turned on from another player or a shared profile",
                          self.fails(s, f"WuxianKit:Call('kit.extension.set', {{ extension = 'chat', value = true }}, "
                                        f"{{ source = '{source}' }})"))
            p = self.call(s, "kit.extension.set", "{ extension = 'chat', value = false }", f"{{ source = '{source}' }}")
            self.assertEqual(p["state"], "pending")
        for value in ("CLICK ActionButton1:LeftButton", "MACRO code"):
            p = self.call(s, "tune.binding.set", f"{{ key = 'F7', value = '{value}' }}", "{ source = 'agent' }")
            self.assertEqual(p["state"], "pending", value)
        self.assertEqual(self.call(s, "tune.addon.set", "{ name = 'WxDemo', value = true }", "{ source = 'agent' }")
                         ["state"], "pending")

    def test_macros_wait_for_the_client(self):
        s = self.start()
        p = self.call(s, "tune.macro.set", "{ name = 'Heal', value = '#showtooltip\\n/cast Flash Heal' }")
        self.assertEqual((p["steps"][0]["preview"], p["steps"][0]["scope"]),
                         (["Heal: (none) → #showtooltip ... (2 lines)", "|cff9c9ea6#showtooltip|r", "|cff9c9ea6/cast Flash Heal|r"],
                          "tune.macros"))
        self.run_it(s)
        self.assertFalse(self.done(s, p["id"]))                             # a placeholder first: the step waits
        s.run(0.3)
        self.assertTrue(self.done(s, p["id"]))
        self.assertEqual([(m["name"], m["body"]) for m in py(s.g("__macros"))["account"]],
                         [("Heal", "#showtooltip\n/cast Flash Heal"), ("reload", "/reload\n")])
        self.undo(s, p["id"])
        self.assertEqual([m["name"] for m in py(s.g("__macros"))["account"]], ["reload"])
        edit = self.call(s, "tune.macro.set", "{ name = 'reload', value = '/reload ui' }")
        self.run_it(s)
        s.run(0.3)
        self.assertEqual(py(s.g("__macros"))["account"][0]["body"], "/reload ui")
        self.undo(s, edit["id"])
        s.run(0.3)
        self.assertEqual(py(s.g("__macros"))["account"][0]["body"], "/reload\n")
        s.lua.execute(b"__macros.account[1].icon = 999")
        gone = self.call(s, "tune.macro.set", "{ name = 'reload' }")        # no text: deleted
        self.run_it(s)
        self.assertEqual(py(s.g("__macros"))["account"], {})
        self.undo(s, gone["id"])                                            # back, with its icon
        s.run(0.3)
        self.assertEqual([(m["name"], m["icon"]) for m in py(s.g("__macros"))["account"]], [("reload", 999)])
        long = self.call(s, "tune.macro.set", "{ name = 'Long', value = '/s ' .. string.rep('x', 227) }")
        self.assertEqual(long["steps"][0]["args"]["value"], "/s " + "x" * 57 + "...(230 bytes)")   # a long text, shortened
        click(s.g("WuxianKitProposal")[b"decline"])
        for args, why in (("{ name = 'x', value = string.rep('a', 300) }", "300 bytes, more than 255"),
                          ("{ name = 'x', value = '  ' }", "the text is empty"),
                          ("{ name = string.rep('n', 20), value = '/say hi' }", "a macro's name is 1 to 16 bytes")):
            self.assertIn(why, self.fails(s, f"WuxianKit:Call('tune.macro.set', {args})"))
        s.lua.execute(b"CreateMacro = function() end")                      # the client never shows it
        ghost = self.call(s, "tune.macro.set", "{ name = 'Ghost', value = '/say boo' }")
        self.run_it(s)
        s.run(6)
        failed = self.proposals(s, "failed")[-1]
        self.assertEqual((failed["id"], failed["error"]), (ghost["id"], "step 1 (tune.macro.set): the game shows Ghost at (none)"))
        self.assertEqual([m["name"] for m in self.call(s, "tune.macro.list")], ["reload"])

    def test_layouts(self):
        s = self.start()
        self.assertEqual(self.call(s, "tune.layout.list"), [{"name": "Modern", "preset": True}, {"name": "Classic", "preset": True},
                                                            {"name": "Mine", "inUse": True}])
        p = self.call(s, "tune.layout.set", "{ value = 'Modern' }")
        self.assertEqual(p["steps"][0]["preview"], ["Active layout: Mine → Modern"])
        self.run_it(s)
        self.assertFalse(self.done(s, p["id"]))                             # the client shows it a moment later
        s.run(0.3)
        self.assertTrue(self.done(s, p["id"]))
        self.assertEqual(self.call(s, "tune.layout.get")["value"], "Modern")
        self.undo(s, p["id"])
        s.run(0.3)
        self.assertEqual(self.call(s, "tune.layout.get")["value"], "Mine")
        s.lua.execute(b"__text = WuxianKit:Call('tune.layout.export', { name = 'Mine' }).text")
        self.assertTrue(s.g("__text").startswith(b"EM1:"))
        imp = self.call(s, "tune.layout.import", "{ name = 'Healer', text = __text }")
        self.assertEqual(imp["steps"][0]["preview"], ['Import and use layout "Healer" (account-wide)'])
        self.run_it(s)
        s.run(0.3)
        self.assertTrue(self.done(s, imp["id"]))
        self.assertEqual([(x["name"], x.get("inUse")) for x in self.call(s, "tune.layout.list")][2:],
                         [("Mine", None), ("Healer", True)])
        solo = self.call(s, "tune.layout.import", "{ name = 'Solo', text = __text, character = true }")
        self.run_it(s)
        s.run(0.3)
        self.undo(s, solo["id"])
        self.undo(s, imp["id"])
        s.run(0.3)
        self.assertEqual(self.call(s, "tune.layout.list")[2:], [{"name": "Mine", "inUse": True}])
        for args, why in (("{ name = 'Mine', text = __text }", "there is a layout Mine already"),
                          ("{ name = 'New', text = 'garbage' }", "not a layout's share string")):
            self.assertIn(why, self.fails(s, f"WuxianKit:Call('tune.layout.import', {args})"))
        self.assertIn("no layout Nope", self.fails(s, "WuxianKit:Call('tune.layout.set', { value = 'Nope' })"))

    def test_talent_loadouts(self):
        s = self.start()
        self.assertEqual(self.call(s, "tune.talent.list"), [{"name": "Leveling", "id": 101, "inUse": True},
                                                            {"name": "Dungeons", "id": 102}])
        p = self.call(s, "tune.talent.set", "{ value = 'Dungeons' }")
        self.assertEqual(p["steps"][0]["preview"], ["Active loadout: Leveling → Dungeons"])
        self.run_it(s)
        s.run(0.3)
        self.assertFalse(self.done(s, p["id"]))                             # still loading
        s.run(0.5)
        self.assertTrue(self.done(s, p["id"]))
        self.undo(s, p["id"])
        s.run(1)
        self.assertEqual(s.lua.eval(b"__talents.selected"), 101)
        self.assertEqual(self.call(s, "tune.talent.export")["text"], "TALENTS101")
        self.assertIn("no loadout Raid", self.fails(s, "WuxianKit:Call('tune.talent.set', { value = 'Raid' })"))
        s.lua.execute(b"__loads = 0 local load = C_ClassTalents.LoadConfig "
                      b"C_ClassTalents.LoadConfig = function(...) __loads = __loads + 1 return load(...) end")
        again = self.call(s, "tune.talent.set", "{ value = 'Leveling' }")      # the one in use: loaded again, not skipped
        self.assertEqual(again["steps"][0]["preview"], ["Active loadout: Leveling → Leveling"])
        self.run_it(s)
        s.run(1)
        self.assertTrue(self.done(s, again["id"]))
        self.assertEqual(s.lua.eval(b"__loads"), 1)

    def test_a_loadout_the_game_does_not_commit(self):
        """the step waits for the game's commit (TRAIT_CONFIG_UPDATED), not for the one in use alone: a commit that
        fails (CONFIG_COMMIT_FAILED) fails the step at once and leaves the one before in use; loading the one in use again
        waits for its commit too"""
        s = self.start()
        s.lua.execute(b"__talents.fail = true")
        p = self.call(s, "tune.talent.set", "{ value = 'Dungeons' }")
        self.run_it(s)
        s.run(0.3)
        self.assertFalse(self.done(s, p["id"]))
        s.run(1.5)                                      # at once, not after the 10 s settleTime
        failed = self.proposals(s, "failed")
        self.assertEqual(failed[-1]["id"], p["id"])
        self.assertIn("the game did not change the talents to Dungeons", failed[-1]["error"])
        self.assertEqual((s.lua.eval(b"__talents.selected"), self.call(s, "tune.talent.get")["value"]), (101, "Leveling"))
        s.lua.execute(b"__talents.fail = nil local load = C_ClassTalents.LoadConfig "   # its unsaved edits: a load
                      b"C_ClassTalents.LoadConfig = function(id, ...) if id == __talents.selected then "
                      b"__talents.selected = -1 local r = load(id, ...) __talents.selected = id return r end "
                      b"return load(id, ...) end")
        again = self.call(s, "tune.talent.set", "{ value = 'Leveling' }")
        self.run_it(s)
        s.run(0.3)
        self.assertFalse(self.done(s, again["id"]))                         # the one in use already: still loading
        s.run(0.5)
        self.assertTrue(self.done(s, again["id"]))

    def test_a_macros_icon_and_its_place_on_the_bars(self):
        """a change of text leaves the icon the macro keeps (a question-mark one keeps following its spell), and undo
        puts back the text; deleting a macro on the action bars says undo cannot put it back there"""
        s = self.start()
        s.lua.execute(b"CreateMacro('Heal', 134400, '/cast Heal', false)")
        s.run(0.2)
        i = s.lua.eval(b"GetMacroIndexByName('Heal')")
        kept = lambda: (s.lua.eval(f"C_Macro.GetSelectedMacroIcon({i})".encode()), s.lua.eval(f"GetMacroBody({i})".encode()))
        p = self.call(s, "tune.macro.set", "{ name = 'Heal', value = '/cast Flash Heal' }")
        self.run_it(s)
        s.run(0.5)
        self.assertEqual(kept(), (134400, b"/cast Flash Heal"))
        self.undo(s, p["id"])
        s.run(0.5)
        self.assertEqual(kept(), (134400, b"/cast Heal"))
        s.lua.execute(f"__actions[1] = {{ 'macro', {i} }}".encode())
        d = self.call(s, "tune.macro.set", "{ name = 'Heal' }")
        self.assertIn("|cff9c9ea6This macro is on the action bars: deleting it clears those buttons, and undo cannot put "
                      "them back|r", d["steps"][0]["preview"])

    def test_loadouts_by_id_and_a_layout_gone(self):
        """two loadouts of one name are refused; undo loads the one before by its id, and fails when it is gone; a layout
        gone fails its undo too"""
        s = self.start()
        s.lua.execute(b"__talents.loadouts[103] = 'Raid' __talents.loadouts[104] = 'Raid'")
        self.assertIn("2 loadouts are named Raid", self.fails(s, "WuxianKit:Call('tune.talent.set', { value = 'Raid' })"))
        p = self.call(s, "tune.talent.set", "{ value = 'Dungeons' }")
        self.run_it(s)
        s.run(1)
        self.assertTrue(self.done(s, p["id"]))
        s.lua.execute(b"__talents.loadouts[101] = nil")
        self.undo(s, p["id"])
        s.run(1)
        self.assertIn("the loadout Leveling is gone", self.proposals(s, "failed")[-1]["error"])
        q = self.call(s, "tune.layout.set", "{ value = 'Modern' }")
        self.run_it(s)
        s.run(0.5)
        self.assertTrue(self.done(s, q["id"]))
        s.lua.execute(b"__editMode.layouts = {}")
        self.undo(s, q["id"])
        s.run(0.5)
        self.assertIn("the layout Mine is gone", self.proposals(s, "failed")[-1]["error"])

    def test_an_imported_profile_always_asks(self):
        """a profile someone shared waits for the click even when every step is pre-approved; one the player keeps does not"""
        s = self.start()
        s.g("SlashCmdList")[b"WUXIANKIT"](b"")
        w = s.g("WuxianKitWindow")
        items = w[b"items"]
        click(next(items[n] for n in range(1, len(items) + 1) if items[n][b"id"] == b"tune"))
        c = w[b"checks"]
        click(next(c[n] for n in range(1, len(c) + 1) if c[n][b"shown"] and c[n][b"label"][b"text"] == b"Game settings"))
        self.call(s, "tune.profile.save", "{ name = 'mine', steps = { { cap = 'tune.cvar.set', "
                                          "args = { name = 'nameplateShowAll', value = 1 } } } }")
        s.lua.execute(b"__text = WuxianKit:Call('tune.profile.export', { name = 'mine' }).text")
        self.call(s, "tune.profile.import", "{ text = __text, name = 'shared' }")
        shared = self.call(s, "tune.profile.apply", "{ name = 'shared' }")
        self.assertEqual((shared["state"], shared["source"], shared.get("auto")), ("pending", "import:shared", None))
        self.assertIn("From shared profile shared", "\n".join(texts(s.g("WuxianKitProposal"))))
        mine = self.call(s, "tune.profile.apply", "{ name = 'mine' }", "{ source = 'agent' }")
        self.assertEqual((mine["state"], mine["auto"]), ("done", True))

    def test_gear(self):
        s = self.start()
        self.assertEqual(self.call(s, "tune.gear.list"), [{"name": "Healing", "items": 2, "missing": 0}])
        worn = py(s.g("__worn"))
        p = self.call(s, "tune.gear.use", "{ name = 'Healing' }")
        self.assertEqual(p["steps"][0]["preview"], ['Equip "Healing"'])
        self.run_it(s)
        self.assertFalse(self.done(s, p["id"]))
        s.run(0.5)
        self.assertTrue(self.done(s, p["id"]))
        self.assertTrue(self.call(s, "tune.gear.list")[0]["worn"])
        self.undo(s, p["id"])
        s.run(0.5)
        self.assertEqual(py(s.g("__worn")), worn)
        save = self.call(s, "tune.gear.save", "{ name = 'Now' }")
        self.run_it(s)
        s.run(0.5)
        self.assertFalse(self.done(s, save["id"]))                          # made a moment later, counted once it stays
        s.run(1)
        self.assertTrue(self.done(s, save["id"]))
        self.assertEqual([g["name"] for g in self.call(s, "tune.gear.list")], ["Healing", "Now"])
        self.undo(s, save["id"])
        self.assertEqual([g["name"] for g in self.call(s, "tune.gear.list")], ["Healing"])
        self.assertIn("no equipment set PvP", self.fails(s, "WuxianKit:Call('tune.gear.use', { name = 'PvP' })"))
        s.lua.execute(b"__gearTakenBack = true")                          # the client adds it and takes it back
        self.call(s, "tune.gear.save", "{ name = 'Gone' }")
        self.run_it(s)
        s.run(6)
        self.assertEqual(self.proposals(s, "failed")[-1]["error"], "step 1 (tune.gear.save): the game did not keep the set")
        self.assertEqual([g["name"] for g in self.call(s, "tune.gear.list")], ["Healing"])

    def test_bags_and_addons(self):
        s = self.start(fixtures=("WxDemo",))
        p = self.call(s, "tune.bags.sort")
        self.assertEqual(p["steps"][0]["preview"], ["Sort bags", "|cff9c9ea6(cannot be undone)|r"])
        self.run_it(s)
        self.assertEqual(s.g("__sorts"), 1)
        self.assertNotIn("undoable", self.proposals(s, "done")[-1])
        a = self.call(s, "tune.addon.set", "{ name = 'WxDemo', value = false }")
        self.assertEqual(a["steps"][0]["preview"], ["WxDemo: Enabled → Disabled", "|cff9c9ea6(takes effect after a reload)|r"])
        self.run_it(s)
        self.assertIn("Some changes take effect after a reload: /reload", s.chat())
        self.assertFalse(self.call(s, "tune.addon.get", "{ name = 'WxDemo' }")["value"])
        self.undo(s, a["id"])
        self.assertTrue(self.call(s, "tune.addon.get", "{ name = 'WxDemo' }")["value"])
        self.assertIn("WuxianKit keeps itself on",
                      self.fails(s, "WuxianKit:Call('tune.addon.set', { name = 'WuxianKit', value = false })"))
        self.assertIn("no addon Nope", self.fails(s, "WuxianKit:Call('tune.addon.get', { name = 'Nope' })"))
        self.assertEqual([(x["name"], x["on"]) for x in self.call(s, "tune.addon.list")], [("WuxianKit", True), ("WxDemo", True)])

    def test_wuxiankit_and_wowbridge_stay_on(self):
        """the client finds an addon by its name in any case, or by its number: whichever way it is named, WuxianKit
        and WoWBridge (the agent's link) are not turned off; on, or another addon off, still goes"""
        s = self.start(fixtures=("WxDemo",))
        s.lua.execute(b"""
            __installed[#__installed + 1] = { name = "WoWBridge", title = "WoWBridge", meta = {}, loaded = true }
            -- as the client looks an addon up: a name in any case, a number (or a string of one) its place in the list
            local function find(which)
                local n = tonumber(which)
                if n then return __installed[n] end
                for _, a in ipairs(__installed) do
                    if a.name:lower() == which:lower() then return a end
                end
            end
            C_AddOns.DoesAddOnExist = function(which) return find(which) ~= nil end
            C_AddOns.GetAddOnInfo = function(which)
                local a = find(which)
                if a then return a.name, a.title, "", not a.disabled, "", "INSECURE" end
            end
            C_AddOns.GetAddOnEnableState = function(which) local a = find(which) return (a and not a.disabled) and 2 or 0 end
            C_AddOns.DisableAddOn = function(which) local a = find(which) if a then a.disabled = true end end
            C_AddOns.EnableAddOn = function(which) local a = find(which) if a then a.disabled = false end end
            __at = {}
            for i, a in ipairs(__installed) do __at[a.name] = i end
        """)
        at = py(s.g("__at"))
        for name in ("WuxianKit", "wuxiankit", "WUXIANKIT", str(at["WuxianKit"])):
            self.assertIn("WuxianKit keeps itself on",
                          self.fails(s, f"WuxianKit:Call('tune.addon.set', {{ name = '{name}', value = false }})"))
        for name in ("WoWBridge", "wowbridge", "WOWBRIDGE", str(at["WoWBridge"])):
            self.assertIn("WuxianKit keeps WoWBridge on",
                          self.fails(s, f"WuxianKit:Call('tune.addon.set', {{ name = '{name}', value = false }})"))
        self.assertEqual(self.proposals(s), [])
        self.assertFalse(any(a.get("disabled") for a in py(s.g("__installed"))))
        # on is no harm; another addon, by its name in another case or its number, still goes off
        self.call(s, "tune.addon.set", "{ name = 'wowbridge', value = true }")
        self.call(s, "tune.addon.set", "{ name = 'wxdemo', value = false }")
        self.call(s, "tune.addon.set", f"{{ name = '{at['WxDemo']}', value = false }}")
        self.assertEqual(len(self.proposals(s, "pending")), 3)

    def test_profiles(self):
        s = self.start()
        kept = self.call(s, "tune.profile.capture",
                         "{ name = 'base', cvars = { 'nameplateShowAll' }, keys = { '1', 'CTRL-F' }, layout = true }")
        self.assertEqual(kept, {"name": "base", "steps": 4})
        self.assertEqual(self.call(s, "tune.profile.get", "{ name = 'base' }")["steps"], [
            {"cap": "tune.cvar.set", "args": {"name": "nameplateShowAll", "value": "0"}},
            {"cap": "tune.binding.set", "args": {"key": "1", "value": "ACTIONBUTTON1"}},
            {"cap": "tune.binding.set", "args": {"key": "CTRL-F"}},
            {"cap": "tune.layout.set", "args": {"value": "Mine"}}])
        s.lua.execute(b"__cvars.nameplateShowAll.value = '1' __bindings['1'] = 'MOVEFORWARD' "
                      b"__bindings['CTRL-F'] = 'TOGGLEWORLDMAP' __editMode.activeLayout = 1")
        p = self.call(s, "tune.profile.apply", "{ name = 'base' }", "{ source = 'agent' }")
        self.assertEqual((p["title"], p["source"], len(p["steps"])), ('Apply profile "base"', "agent", 4))
        self.run_it(s)
        s.run(0.3)
        self.assertTrue(self.done(s, p["id"]))
        self.assertEqual((self.call(s, "tune.cvar.get", "{ name = 'nameplateShowAll' }")["value"],
                          py(s.g("__bindings")).get("1"), py(s.g("__bindings")).get("CTRL-F"),
                          self.call(s, "tune.layout.get")["value"]), ("0", "ACTIONBUTTON1", None, "Mine"))
        s.lua.execute(b"__text = WuxianKit:Call('tune.profile.export', { name = 'base' }).text")
        self.assertTrue(s.g("__text").startswith(b"WK1:"))
        self.assertEqual(self.call(s, "tune.profile.import", "{ text = __text, name = 'copy' }"),
                         {"name": "copy", "steps": 4, "imported": True})
        self.assertIn("there is a profile copy already",
                      self.fails(s, "WuxianKit:Call('tune.profile.import', { text = __text, name = 'copy' })"))
        self.assertEqual([x["name"] for x in self.call(s, "tune.profile.list")], ["base", "copy"])
        for steps, why in (("{ { cap = 'chat.send', args = { channel = 'guild', text = 'x' } } }", "a profile holds Do ones"),
                           ("{ { cap = 'tune.nope', args = {} } }", "no capability tune.nope"),
                           ("{ { cap = 'tune.cvar.set', args = { name = 'x' } } }", "value is missing"),
                           ("{ { cap = 'tune.cvar.set', args = { name = 'x', value = 1, extra = 2 } } }", "takes no argument extra")):
            self.assertIn(why, self.fails(s, f"WuxianKit:Call('tune.profile.save', {{ name = 'bad', steps = {steps} }})"))
        self.assertIn("damaged", self.fails(s, "WuxianKit:Call('tune.profile.import', { text = 'WK1:zz' })"))
        typo = self.call(s, "tune.profile.save", "{ name = 'typo', steps = { { cap = 'tune.cvar.set', args = { name = "
                                                 "'nameplateShowAl', value = 1 } } } }")   # kept, with a warning
        self.assertEqual((typo["steps"], typo["warnings"]),
                         (1, ["step 1 (tune.cvar.set): no setting nameplateShowAl (tune.cvar.find looks them up)"]))
        self.call(s, "tune.profile.delete", "{ name = 'typo' }")
        self.call(s, "tune.profile.delete", "{ name = 'copy' }")
        self.assertEqual([x["name"] for x in self.call(s, "tune.profile.list")], ["base"])

    def test_gate_two(self):
        """one proposal turns the UI into a healer's (a setting, a layout, a key): one click runs them in order, the
        layout waited for before the key; one undo brings back what was"""
        s = self.start()
        s.lua.execute(b"__p = WuxianKit:Propose({ { 'tune.cvar.set', { name = 'nameplateShowAll', value = 1 } }, "
                      b"{ 'tune.layout.set', { value = 'Modern' } }, "
                      b"{ 'tune.binding.set', { key = 'CTRL-F', value = 'TOGGLEWORLDMAP' } } }, "
                      b"{ source = 'agent', title = 'healer' })")
        p = py(s.g("__p"))
        self.assertEqual([st["preview"][0] for st in p["steps"]], [
            "nameplateShowAll: 0 → 1", "Active layout: Mine → Modern", "CTRL-F: (none) → Open World Map (TOGGLEWORLDMAP)"])
        self.run_it(s)
        self.assertNotIn("CTRL-F", py(s.g("__bindings")))                   # the key waits for the layout
        s.run(0.3)
        self.assertTrue(self.done(s, p["id"]))
        self.assertEqual((s.lua.eval(b"__cvars.nameplateShowAll.value"), s.lua.eval(b"__editMode.activeLayout"),
                          py(s.g("__bindings")).get("CTRL-F")), (b"1", 1, "TOGGLEWORLDMAP"))
        self.undo(s, p["id"])
        s.run(0.3)
        self.assertEqual((s.lua.eval(b"__cvars.nameplateShowAll.value"), s.lua.eval(b"__editMode.activeLayout"),
                          py(s.g("__bindings")).get("CTRL-F")), (b"0", 3, None))

    def test_the_docs_an_agent_reads(self):
        """a Setting's .get doc says what the value is, and only its .set doc what changing it involves (a macro read is
        no deletion); tune.profile.apply, which runs at once and answers with a proposal, says so in the manifest"""
        s = self.start()
        caps = {c["id"]: c for e in py(s.lua.eval(b"WuxianKit:Manifest()"))["extensions"] for c in e.get("capabilities") or []}
        for name, change in (("macro", "no text deletes it"), ("binding", "no value unbinds the key"),
                             ("layout", "a moment later"), ("talent", "a moment later"), ("addon", "after a reload")):
            self.assertNotIn(change, caps[f"tune.{name}.get"]["doc"], name)
            self.assertIn(change, caps[f"tune.{name}.set"]["doc"], name)
            self.assertTrue(caps[f"tune.{name}.set"]["doc"].endswith("so the change can be undone"), name)
        self.assertTrue(caps["tune.profile.apply"].get("proposes"))
        self.assertEqual([c for c, v in caps.items() if v.get("proposes")], ["tune.profile.apply"])
        self.assertNotIn("refused", caps["tune.cvar.get"]["doc"])                   # reading a read-only one works
        self.assertIn("read-only and locked settings are refused", caps["tune.cvar.set"]["doc"])

    def test_what_the_agent_gets_back(self):
        """no value is {none = true}, not an empty table (a list to the agent); a value that is already so previews as
        unchanged, its step leaves the game alone and keeps nothing to undo; kit.history leaves out the snapshots and
        shortens a long argument as kit.proposals does (the previews' plain text for the agent: test_agent)"""
        s = self.start()
        self.assertEqual(self.call(s, "tune.macro.get", "{ name = 'nonexistent' }"), {"none": True})
        s.lua.execute(b"__sets = 0 local set = C_CVar.SetCVar C_CVar.SetCVar = function(...) __sets = __sets + 1 "
                      b"return set(...) end")
        same = self.call(s, "tune.cvar.set", "{ name = 'nameplateShowAll', value = 0 }")
        self.assertEqual(same["steps"][0]["preview"][0], "nameplateShowAll: 0 (unchanged)")
        self.run_it(s)
        s.run(0.3)
        self.assertTrue(self.done(s, same["id"]))
        self.assertEqual(s.lua.eval(b"__sets"), 0)
        p = self.call(s, "tune.cvar.set", "{ name = 'nameplateShowAll', value = 1 }")
        self.assertEqual(p["steps"][0]["preview"],
                         ["nameplateShowAll: 0 → 1", "|cff9c9ea6If true, nameplates are shown all the time.|r"])
        self.run_it(s)
        s.run(0.3)
        self.assertEqual(s.lua.eval(b"__sets"), 1)
        text = "EM1:{ systems = {}, pad = \"" + "x" * 300 + "\" }"                     # a share string as the mock makes them
        s.lua.execute(b"__long = WuxianKit:Propose({ { 'tune.layout.import', { name = 'Long', text = '"
                      + text.encode() + b"' } } }, { source = 'agent' })")
        brief = self.call(s, "kit.proposals")
        self.assertIn(f"...({len(text)} bytes)", [x for x in brief if x["id"] == py(s.g("__long"))["id"]][0]["steps"][0]["args"]["text"])
        self.run_it(s)
        s.run(1)
        history = self.call(s, "kit.history")
        self.assertEqual([h["id"] for h in history], [same["id"], p["id"], py(s.g("__long"))["id"]])
        for h in history:
            self.assertEqual(set(h["steps"][0]), {"cap", "args", "preview"})
        self.assertEqual(history[1]["steps"][0]["args"], {"name": "nameplateShowAll", "value": 1})
        self.assertEqual([bool(h.get("undoable")) for h in history[:2]], [False, True])   # the unchanged one: nothing to undo
        self.assertIn(f"...({len(text)} bytes)", history[2]["steps"][0]["args"]["text"])

    def test_a_bit_field_setting(self):
        """a setting that keeps bytes (a bit field: the byte 2, then six bits a byte from "@") reads as the bits that are
        on and changes a bit at a time; undo puts them back; a plain value for it, or bits for a plain one, is refused"""
        s = self.start()
        got = self.call(s, "tune.cvar.get", "{ name = 'nameplateCastBarDisplay' }")
        self.assertEqual((got["value"], got["default"], got["bits"]), ("bits:1,2,4,5", "bits:1,2,4,5", True))
        self.assertNotIn("bits", self.call(s, "tune.cvar.get", "{ name = 'nameplateShowAll' }"))
        found = self.call(s, "tune.cvar.find", "{ text = 'closedinfo' }")
        self.assertEqual([(f["name"], f["value"]) for f in found], [("closedInfoFrames", "bits:21")])
        same = self.call(s, "tune.cvar.set", "{ name = 'nameplateCastBarDisplay', value = 'bits:5,4,2,1' }")
        self.assertEqual(same["steps"][0]["preview"][0], "nameplateCastBarDisplay: bits:1,2,4,5 (unchanged)")
        self.run_it(s)
        s.run(0.3)
        p = self.call(s, "tune.cvar.set", "{ name = 'nameplateCastBarDisplay', value = 'bits: 9, 1,2' }")
        self.assertEqual(p["steps"][0]["preview"][0], "nameplateCastBarDisplay: bits:1,2,4,5 → bits:1,2,9")
        self.run_it(s)
        s.run(0.3)
        self.assertTrue(self.done(s, p["id"]))
        self.assertEqual(s.lua.eval(b"__cvars.nameplateCastBarDisplay.value"), b"\x02CD")
        self.assertEqual(self.call(s, "tune.cvar.get", "{ name = 'nameplateCastBarDisplay' }")["value"], "bits:1,2,9")
        self.undo(s, p["id"])
        s.run(0.3)
        self.assertEqual(self.call(s, "tune.cvar.get", "{ name = 'nameplateCastBarDisplay' }")["value"], "bits:1,2,4,5")
        none = self.call(s, "tune.cvar.set", "{ name = 'closedInfoFrames', value = 'bits:' }")
        self.assertEqual(none["steps"][0]["preview"][0], "closedInfoFrames: bits:21 → bits:")
        raw = self.call(s, "tune.cvar.set", "{ name = 'nameplateCastBarDisplay', value = '\\2[' }")   # as a 0.4.0 profile kept it
        self.assertEqual(raw["steps"][0]["preview"][0], "nameplateCastBarDisplay: bits:1,2,4,5 (unchanged)")
        gone = self.call(s, "tune.cvar.set", "{ name = 'nameplateCastBarDisplay', value = 'bits:1' }")
        s.lua.execute(b"__cvars.nameplateCastBarDisplay.value = ''")        # no bit field when the step runs
        s.typed(f"/wk yes {gone['id']}")                                       # behind two others: to the front first
        s.run(1.1)
        s.typed(f"/wk yes {gone['id']}")
        s.run(0.3)
        self.assertIn(gone["id"], [x["id"] for x in self.proposals(s, "failed")])
        self.assertEqual(s.lua.eval(b"__cvars.nameplateCastBarDisplay.value"), b"")
        s.lua.execute(b"__cvars.nameplateCastBarDisplay.value = '\\2['")
        for code, why in (("WuxianKit:Call('tune.cvar.set', { name = 'nameplateCastBarDisplay', value = 3 })",
                           "nameplateCastBarDisplay is a bit-field setting: give the bits to have on, as bits:1,4"),
                          ("WuxianKit:Call('tune.cvar.set', { name = 'nameplateCastBarDisplay', value = 'bits:0,2' })",
                           "is a bit-field setting"),
                          ("WuxianKit:Call('tune.cvar.set', { name = 'nameplateShowAll', value = 'bits:1' })",
                           "nameplateShowAll is no bit-field setting")):
            self.assertIn(why, self.fails(s, code))

    def test_the_history_default_and_cap(self):
        """of 55 kept, kit.history gives the last 20 by default and at most 50"""
        s = self.start(saved={"WuxianKitDB": b"{ history = (function() local h = {} for i = 1, 55 do "
                                              b"h[i] = { id = i, title = 't' .. i, ran = 1000 + i, steps = {} } end return h end)() }"})
        self.assertEqual([h["id"] for h in self.call(s, "kit.history")], list(range(36, 56)))
        self.assertEqual([h["id"] for h in self.call(s, "kit.history", "{ limit = 50 }")], list(range(6, 56)))
        self.assertEqual(len(self.call(s, "kit.history", "{ limit = 500 }")), 50)

    def test_the_history_takes_a_limit(self):
        """kit.history gives the last `limit` that ran (20 when not given, at most the 50 kept), newest last"""
        s = self.start()
        ran = []
        for value in range(42, 46):
            p = self.call(s, "tune.cvar.set", f"{{ name = 'nameplateMaxDistance', value = {value} }}")
            self.run_it(s)
            s.run(0.3)
            ran.append(p["id"])
        self.assertEqual([h["id"] for h in self.call(s, "kit.history")], ran)
        self.assertEqual([h["id"] for h in self.call(s, "kit.history", "{ limit = 2 }")], ran[-2:])
        self.assertEqual([h["id"] for h in self.call(s, "kit.history", "{ limit = 0 }")], ran[-1:])
        self.assertEqual(len(self.call(s, "kit.history", "{ limit = 500 }")), 4)


if __name__ == "__main__":
    unittest.main()
