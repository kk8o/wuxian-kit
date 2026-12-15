"""The proposal window (Core/UI/Proposal.lua) under Lua 5.1 in the mock client: every line of every step can be seen
before Run (steps that need more room than the window has scroll with the wheel, never past a line not drawn yet, and Run
and /wk yes stay off until the last one has been in the window), for an agent's proposal and another player's (gate, 20
steps at most); the wait after another proposal shows (Run, /wk yes) holds also when the window hid in between;
nothing the agent writes (the guide's highlights, notes, tours) nor /wk's window shows over it, while the guide shows
over the game's menus; and it never stays over the game's own dialogs (StaticPopup)."""
import re
import unittest

from kitmock import Session, click, lupa, py, texts

PAGE = re.compile(r"^Lines (\d+)-(\d+) of (\d+)")


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class ProposalWindow(unittest.TestCase):
    def start(self):
        s = Session(self)
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def cvar(self, s, name):
        return s.g("__cvars")[name.encode()][b"value"].decode()

    def window(self, s):
        return s.g("WuxianKitProposal")

    def yes(self, s):
        s.typed("/wk yes")

    def wheel(self, s, delta):
        w = self.window(s)
        w[b"scripts"][b"OnMouseWheel"](w, delta)

    def lines(self, s, pid):
        """the lines of a proposal's steps as the window draws them: each step's [kind] title, then its preview"""
        p = py(s.lua.eval(f"WuxianKit:Proposal({pid})".encode()))
        out = []
        for step in p["steps"]:
            out.append(None)                                               # its title line: "[...] ..."
            out.extend(step["preview"])
        return out

    def page(self, s):
        """(first, last, total, the steps' lines drawn, the line under them) of the window as it shows"""
        t = texts(self.window(s))
        hint = next(i for i, x in enumerate(t) if PAGE.match(x))
        a, b, n = map(int, PAGE.match(t[hint]).groups())
        return a, b, n, t[hint - (b - a + 1):hint], t[hint]

    def twenty(self, last="{ 'tune.cvar.set', { name = 'graphicsQuality', value = 1 } }"):
        steps = ["{ 'tune.cvar.set', { name = 'nameplateShowAll', value = %d } }" % (i % 2) for i in range(19)]
        return "{ " + ", ".join(steps + [last]) + " }"

    def read_through(self, s, pid):
        """the wheel down page by page: each page's lines are the proposal's next ones, none skipped; Run off until the
        last page; the lines seen in order"""
        want = self.lines(s, pid)
        seen, top = [], 1
        for _ in range(len(want)):
            a, b, n, drawn, hint = self.page(s)
            self.assertEqual((a, n), (top, len(want)))
            for line, exp in zip(drawn, want[a - 1:b]):
                if exp is None:
                    self.assertRegex(line, r"^\[.+\] ")
                else:
                    self.assertEqual(line, exp)
            seen.extend(range(a, b + 1))
            if b == n:
                break
            self.assertIn("Run after viewing every step", hint)
            self.assertFalse(self.window(s)[b"run"][b"enabled"])
            self.assertTrue(s.ns[b"UI"].Settling())
            self.wheel(s, -1)
            top = self.page(s)[0]
            self.assertLessEqual(top, b + 1)                                # never past a line not drawn yet
        self.assertEqual(sorted(set(seen)), list(range(1, len(want) + 1)))
        return seen

    def test_twenty_steps_all_seen_before_run(self):
        """an agent's 20 steps (over 60 lines): the first page, then the wheel through all of them; Run and /wk yes take
        it only once the last line was in the window, the 20th step included"""
        s = self.start()
        s.lua.execute(f"__p = WuxianKit:Propose({self.twenty()}, {{ source = 'agent', title = 'tidy' }})".encode())
        pid = s.lua.eval(b"__p.id")
        w = self.window(s)
        a, b, n, _, hint = self.page(s)
        self.assertEqual((a, n), (1, len(self.lines(s, pid))))
        self.assertLess(b, n)
        self.assertNotIn("graphicsQuality", "\n".join(texts(w)))
        click(w[b"run"])                                                   # not all of it seen: nothing
        self.yes(s)
        s.run(1.1)
        self.assertEqual((self.cvar(s, "graphicsQuality"), py(s.lua.eval(f"WuxianKit:Proposal({pid}).state".encode()))),
                         ("3", "pending"))
        self.read_through(s, pid)
        last = texts(w)
        self.assertIn("graphicsQuality: 3 → 1", last)
        self.assertEqual(sum(1 for t in last if t.startswith("Lines ")), 1)
        self.assertNotIn("Run after viewing every step", "\n".join(last))
        s.run(1.1)
        self.assertTrue(w[b"run"][b"enabled"])
        for _ in range(30):
            self.wheel(s, 1)                                               # back to the top: Run stays on
        self.assertEqual(self.page(s)[0], 1)
        self.assertTrue(w[b"run"][b"enabled"])
        self.wheel(s, 1)                                                   # (at the top already: stays)
        self.assertEqual(self.page(s)[0], 1)
        self.yes(s)
        self.assertEqual((self.cvar(s, "graphicsQuality"), self.cvar(s, "nameplateShowAll")), ("1", "0"))

    def test_another_players_twenty_steps(self):
        """a proposal from another player (gate, 20 steps at most), a macro rewrite last: every step's title and
        preview shows before Run, the macro's text included"""
        s = self.start()
        last = "{ 'tune.macro.set', { name = 'Heal', value = '/cast Flash Heal' } }"
        msg = b"\4" + s.lua.eval(f"WuxianKit.Comm.Serialize({{ k = 'p', id = 9, title = 'nameplates', "
                                 f"steps = {self.twenty(last)} }})".encode())
        s.g("__fire")(b"CHAT_MSG_ADDON", b"WKGATE", msg, b"WHISPER", b"Wuxian Forever")
        p = py(s.lua.eval(b"WuxianKit:Proposals()"))[-1]
        self.assertEqual((p["source"], p["state"], len(p["steps"])), ("remote:Wuxian Forever", "pending", 20))
        w = self.window(s)
        self.assertIn("From Wuxian Forever (remote)", "\n".join(texts(w)))
        self.assertFalse(w[b"run"][b"enabled"])
        self.read_through(s, p["id"])
        shown = "\n".join(texts(w))
        self.assertIn("Heal", shown)
        self.assertIn("/cast Flash Heal", shown)
        s.run(1.1)
        self.assertTrue(w[b"run"][b"enabled"])

    def test_what_fits_needs_no_wheel(self):
        """a proposal that fits: every line, no line about more, Run after the wait (the first proposal shown waits too)"""
        s = self.start()
        s.lua.execute(b"WuxianKit:Propose({ { 'tune.cvar.set', { name = 'graphicsQuality', value = 1 } }, "
                      b"{ 'tune.cvar.set', { name = 'nameplateShowAll', value = 1 } } }, { source = 'agent' })")
        w = self.window(s)
        t = texts(w)
        self.assertIn("graphicsQuality: 3 → 1", t)
        self.assertIn("nameplateShowAll: 0 → 1", t)
        self.assertFalse(any(PAGE.match(x) for x in t))
        self.assertFalse(w[b"run"][b"enabled"])                            # the first of the session waits too
        s.run(1.1)
        self.assertTrue(w[b"run"][b"enabled"])
        t = texts(w)
        self.wheel(s, -1)                                                  # nothing to scroll
        self.assertEqual(texts(w), t)

    def gap(self, s, end_a):
        """A shows; end_a ends it so that the window hides; a frame later B comes"""
        s.lua.execute(b"__a = WuxianKit:Call('tune.cvar.set', { name = 'nameplateShowAll', value = 1 }, "
                      b"{ source = 'agent', ttl = 10 })")
        w = self.window(s)
        s.run(1.1)
        self.assertTrue(w[b"run"][b"enabled"])
        end_a()
        self.assertFalse(w[b"shown"])
        s.run(0.05)
        s.lua.execute(b"__b = WuxianKit:Call('tune.cvar.set', { name = 'graphicsQuality', value = 1 }, { source = 'agent' })")
        self.assertTrue(w[b"shown"])
        return w

    def assert_waits(self, s, w):
        """Run and /wk yes take B only after the wait"""
        self.assertFalse(w[b"run"][b"enabled"])
        self.assertTrue(s.ns[b"UI"].Settling())
        click(w[b"run"])
        self.yes(s)
        self.assertEqual(self.cvar(s, "graphicsQuality"), "3")
        s.run(1.1)
        self.assertTrue(w[b"run"][b"enabled"])
        self.yes(s)
        self.assertEqual(self.cvar(s, "graphicsQuality"), "1")

    def test_the_wait_after_the_window_hid_expired(self):
        """A expires, the window hides, B comes a frame later and pops up in the same place: Run and /wk yes wait"""
        s = self.start()

        def expire():
            while py(s.lua.eval(b"WuxianKit:Proposal(__a.id).state")) == "pending":
                s.run(0.05)
        w = self.gap(s, expire)
        self.assertEqual(py(s.lua.eval(b"WuxianKit:Proposal(__a.id).state")), "expired")
        self.assert_waits(s, w)

    def test_the_wait_after_the_window_hid_declined(self):
        """A declined another way than the window's button (/wk no from a macro), then B: the same wait"""
        s = self.start()
        w = self.gap(s, lambda: s.g("SlashCmdList")[b"WUXIANKIT"](b"no"))
        self.assertEqual(py(s.lua.eval(b"WuxianKit:Proposal(__a.id).state")), "declined")
        self.assert_waits(s, w)

    def test_the_wait_after_run_and_a_later_one(self):
        """A run from the window; B a while later: it waits too; the same one drawn again (the countdown) does not"""
        s = self.start()
        w = self.gap(s, lambda: click(self.window(s)[b"run"]))
        self.assertEqual(self.cvar(s, "nameplateShowAll"), "1")
        self.assert_waits(s, w)
        s.lua.execute(b"__c = WuxianKit:Call('tune.cvar.set', { name = 'nameplateShowAll', value = 0 }, { source = 'agent' })")
        s.run(1.1)
        self.assertTrue(w[b"run"][b"enabled"])
        s.run(3)                                                           # drawn again every second: still on
        self.assertTrue(w[b"run"][b"enabled"])

    def test_next_needs_no_wait(self):
        """the player's own Next: no wait for the one it shows"""
        s = self.start()
        for v in (1, 2):
            s.lua.execute(f"WuxianKit:Call('tune.cvar.set', {{ name = 'graphicsQuality', value = {v} }}, "
                          f"{{ source = 'agent' }})".encode())
        w = self.window(s)
        s.run(1.1)
        self.assertTrue(w[b"run"][b"enabled"])
        click(w[b"next"])
        self.assertIn("graphicsQuality: 3 → 2", texts(w))
        self.assertTrue(w[b"run"][b"enabled"])
        self.assertFalse(s.ns[b"UI"].Settling())

    def state(self, s, pid):
        return py(s.lua.eval(f"WuxianKit:Proposal({pid}).state".encode()))

    def slash(self, s, line):
        """/wk <line>: typed in the chat box (as only /wk yes counts)"""
        s.typed("/wk " + line)

    def test_yes_with_a_number_reads_through_first(self):
        """/wk yes <n> of the one in front: not before every line was in the window, and it says why"""
        s = self.start()
        s.lua.execute(f"__p = WuxianKit:Propose({self.twenty()}, {{ source = 'agent' }})".encode())
        pid = s.lua.eval(b"__p.id")
        s.run(1.1)
        self.slash(s, f"yes {pid}")
        self.assertEqual((self.state(s, pid), self.cvar(s, "graphicsQuality")), ("pending", "3"))
        self.assertIn(f"Proposal #{pid}: view every step in the proposal window first", s.chat())
        s.g("WuxianKit_Yes")()                                             # the key binding: the same
        self.assertEqual(self.state(s, pid), "pending")
        self.read_through(s, pid)
        s.run(1.1)
        self.slash(s, f"yes {pid}")
        self.assertEqual((self.state(s, pid), self.cvar(s, "graphicsQuality")), ("done", "1"))

    def test_yes_with_a_number_waits_too(self):
        """another one takes the place of the one shown: /wk yes <n>, /wk yes and the key binding wait SETTLE, and
        say so"""
        s = self.start()
        w = self.gap(s, lambda: s.g("SlashCmdList")[b"WUXIANKIT"](b"no"))
        pid = s.lua.eval(b"__b.id")
        s.bind_run("CTRL-F9")
        for run in (lambda: self.slash(s, f"yes {pid}"), lambda: self.slash(s, "yes"), lambda: s.press("CTRL-F9")):
            n = len(s.chat())
            run()
            self.assertEqual((self.state(s, pid), self.cvar(s, "graphicsQuality")), ("pending", "3"))
            self.assertTrue(s.chat()[n:].endswith(f"Proposal #{pid}: wait a second, then run it"))
        s.run(1.1)
        self.assertTrue(w[b"run"][b"enabled"])
        self.slash(s, f"yes {pid}")
        self.assertEqual(self.cvar(s, "graphicsQuality"), "1")

    def test_yes_with_the_number_of_one_behind(self):
        """/wk yes <n> of one waiting behind the one in front: it comes to the front (the wait with it), nothing runs;
        a second later the same command runs it"""
        s = self.start()
        for v in (1, 2):
            s.lua.execute(f"WuxianKit:Call('tune.cvar.set', {{ name = 'graphicsQuality', value = {v} }}, "
                          f"{{ source = 'agent' }})".encode())
        first, second = (p["id"] for p in py(s.lua.eval(b"WuxianKit:Proposals()")))
        w = self.window(s)
        self.assertIn("graphicsQuality: 3 → 1", texts(w))
        self.slash(s, f"yes {second}")
        self.assertEqual((self.state(s, first), self.state(s, second)), ("pending", "pending"))
        self.assertIn("graphicsQuality: 3 → 2", texts(w))                 # in front now
        self.assertIn(f"Proposal #{second}: wait a second, then run it", s.chat())
        self.assertFalse(w[b"run"][b"enabled"])
        s.run(1.1)
        self.slash(s, f"yes {second}")
        self.assertEqual((self.state(s, first), self.state(s, second), self.cvar(s, "graphicsQuality")),
                         ("pending", "done", "2"))

    def test_yes_while_the_interface_is_hidden(self):
        """the game's interface hidden (Alt+Z): nothing runs by /wk yes; shown again, the wait starts again"""
        s = self.start()
        s.lua.execute(b"__a = WuxianKit:Call('tune.cvar.set', { name = 'graphicsQuality', value = 1 }, { source = 'agent' })")
        pid = s.lua.eval(b"__a.id")
        s.run(1.1)
        s.lua.execute(b"UIParent:Hide()")
        s.run(2)
        self.slash(s, "yes")
        self.assertEqual(self.state(s, pid), "pending")
        self.assertIn(f"Proposal #{pid}: the interface is hidden; view the proposal first", s.chat())
        s.lua.execute(b"UIParent:Show()")
        self.slash(s, "yes")
        self.assertEqual(self.state(s, pid), "pending")
        self.assertIn(f"Proposal #{pid}: wait a second, then run it", s.chat())
        self.assertFalse(self.window(s)[b"run"][b"enabled"])
        s.run(1.1)
        self.assertTrue(self.window(s)[b"run"][b"enabled"])
        self.slash(s, "yes")
        self.assertEqual(self.cvar(s, "graphicsQuality"), "1")

    def over(self, s):
        """what shows and is not under the proposal window (its own parts aside): each 'name strata level'"""
        return py(s.lua.eval(b"""(function()
            local p, out = WuxianKitProposal, {}
            local function Walk(f)
                for _, k in ipairs(f.__kids or {}) do
                    if k ~= p and k:IsVisible() then
                        if not __above(p, k) then
                            out[#out + 1] = ('%s %s %d'):format(k:GetName() or k.kind, k:GetFrameStrata(), k:GetFrameLevel())
                        end
                        Walk(k)
                    end
                end
            end
            Walk(UIParent)
            return out
        end)()""")) or []

    def test_nothing_the_agent_writes_covers_it(self):
        """the guide's highlights, notes and tours (they show at once, with the agent's text), /wk's window and another
        frame raised in the tooltip strata are all under the proposal window: nothing shows over what the player reads
        in it, whenever it draws a proposal"""
        s = self.start()
        s.lua.execute(b"__a = WuxianKit:Call('tune.cvar.set', { name = 'graphicsQuality', value = 1 }, { source = 'agent' })")
        self.assertTrue(self.window(s)[b"shown"])
        s.lua.execute(b"WuxianKit:Call('guide.highlight', { frame = 'WuxianKitProposal', text = 'Master volume 100% -> 80%' }) "
                      b"WuxianKit:Call('guide.highlight', { rect = { 300, 200, 300, 10 }, text = 'Sound: on' }) "
                      b"WuxianKit:Call('guide.note', { frame = 'WuxianKitProposal', text = 'Nothing else changes' })")
        self.assertEqual(self.over(s), [])
        s.lua.execute(b"WuxianKit:Call('guide.tour', { steps = { { text = 'Safe', frame = 'WuxianKitProposal' } } })")
        self.assertEqual(self.over(s), [])
        self.slash(s, "")                                                 # /wk's window, in front of the others
        self.assertTrue(s.g("WuxianKitWindow")[b"shown"])
        s.lua.execute(b"__b = WuxianKit:Call('tune.cvar.set', { name = 'nameplateShowAll', value = 1 }, { source = 'agent' })")
        self.slash(s, f"no {s.lua.eval(b'__a.id')}")                     # the next one comes in front
        self.assertEqual(texts(self.window(s))[0].split(" \u00b7 ")[-1].split()[0:2], ["Proposal", f"#{s.lua.eval(b'__b.id')}"])
        self.assertEqual(self.over(s), [])
        s.lua.execute(b"__x = CreateFrame('Frame', 'Cover', UIParent) __x:SetFrameStrata('TOOLTIP') __x:Raise()")
        self.assertEqual(self.over(s), ["Cover TOOLTIP %d" % s.lua.eval(b"__x:GetFrameLevel()")])
        s.run(1.1)                                                        # its next draw: in front again
        self.assertEqual(self.over(s), [])

    def test_run_by_the_players_hand_only(self):
        """Run counts only from the player's own hand: a mouse click on the button, /wk yes typed in a chat box and sent
        with Enter, the key bound to Run held down. A click from Lua (/click, :Click()), /wk's function called from Lua
        or a macro (its hidden edit box), a chat box's line sent from Lua, WuxianKit_Yes called or bound to another key
        (another binding's modifiers held) are refused with a line in the chat box; the proposal stays pending"""
        s = self.start()
        s.lua.execute(b"__a = WuxianKit:Call('tune.cvar.set', { name = 'graphicsQuality', value = 1 }, { source = 'remote:Bob Smith' })")
        pid = s.lua.eval(b"__a.id")
        s.run(1.1)
        w = self.window(s)
        self.assertTrue(w[b"run"][b"enabled"])
        tries = [
            b"WuxianKitProposal.run:Click()",                                      # /click, :Click() from a macro
            b"WuxianKitProposal.run:GetScript('OnClick')(WuxianKitProposal.run)",
            b"SlashCmdList.WUXIANKIT('yes')",                                      # /run, no edit box
            b"__keys.ENTER = true SlashCmdList.WUXIANKIT('yes', CreateFrame('EditBox')) __keys = {}",   # a macro's box
            b"__keys.ENTER = true SlashCmdList.WUXIANKIT('yes', ChatFrame1EditBox) __keys = {}",  # ChatEdit_SendText
            b"ChatFrame1EditBox:SetText('/wk yes') ChatFrame1EditBox:GetScript('OnEnterPressed')(ChatFrame1EditBox)",
            b"WuxianKit_Yes()",                                                    # not by its key
            b"__bindings.F9 = 'WUXIANKIT_YES' __bindings['SHIFT-F9'] = 'MACRO x' "  # another key's macro, F9 held
            b"__keys.F9, __keys.SHIFT = true, true WuxianKit_Yes() __keys = {}",
            b"__bindings['CTRL-F8'] = 'WUXIANKIT_YES' __keys.F8 = true WuxianKit_Yes() __keys = {}",  # without CTRL
        ]
        for code in tries:
            n = len(s.chat())
            s.lua.execute(code)
            s.run(0.05)
            self.assertEqual((self.state(s, pid), self.cvar(s, "graphicsQuality")), ("pending", "3"), code)
            self.assertIn("Not run: click Run in the proposal window, type /wk yes in the chat box", s.chat()[n:], code)
        s.lua.execute(b"SLASH_TESTRUN1 = '/run' SlashCmdList.TESTRUN = function(msg) loadstring(msg)() end")
        n = len(s.chat())                                    # a /run the player typed and sent, that sends /wk yes from
        s.typed("/run ChatFrame1EditBox.text = '/wk yes' "   # the same box during that Enter (ChatEdit_SendText; the
                "SlashCmdList.WUXIANKIT('yes', ChatFrame1EditBox)")  # client tells the box's change only later)
        s.run(0.05)
        self.assertEqual((self.state(s, pid), self.cvar(s, "graphicsQuality")), ("pending", "3"))
        self.assertIn("Not run: click Run in the proposal window, type /wk yes in the chat box", s.chat()[n:])
        s.run(1.1)                                                                 # (nothing moved: no wait left)
        s.typed("/wk yes")                                                         # typed: it runs
        self.assertEqual((self.state(s, pid), self.cvar(s, "graphicsQuality")), ("done", "1"))
        s.lua.execute(b"__b = WuxianKit:Call('tune.cvar.set', { name = 'nameplateShowAll', value = 1 }, { source = 'agent' })")
        s.run(1.1)
        s.bind_run("F9")                                                           # bound by the player, in the game's
        s.press("F9")                                                              # key bindings, held
        self.assertEqual(self.state(s, s.lua.eval(b"__b.id")), "done")
        s.lua.execute(b"__c = WuxianKit:Call('tune.cvar.set', { name = 'nameplateShowAll', value = 0 }, { source = 'agent' })")
        s.run(1.1)
        click(w[b"run"])                                                           # the mouse on Run
        self.assertEqual(self.state(s, s.lua.eval(b"__c.id")), "done")
        s.lua.execute(b"__d = WuxianKit:Call('tune.cvar.set', { name = 'nameplateShowAll', value = 1 }, { source = 'agent' })")
        s.lua.execute(b"SlashCmdList.WUXIANKIT('no')")                             # no needs no hand: it runs nothing
        self.assertEqual(self.state(s, s.lua.eval(b"__d.id")), "declined")

    def test_the_guide_shows_over_the_games_menus(self):
        """the guide's highlights and notes point at a menu's items too: they show over the game's menus (the fullscreen
        dialog strata, at levels from 9500), and the proposal window over them"""
        s = self.start()
        s.lua.execute(b"__menu = CreateFrame('Frame', 'Menu', UIParent) __menu:SetFrameStrata('FULLSCREEN_DIALOG') "
                      b"__menu:SetFrameLevel(9500)")
        s.lua.execute(b"WuxianKit:Call('guide.highlight', { rect = { 300, 200, 120, 20 }, text = 'This one' }) "
                      b"WuxianKit:Call('guide.note', { text = 'Pick it' })")
        under = py(s.lua.eval(b"""(function()
            local out, n = {}, 0
            local function Walk(f, mine)
                for _, k in ipairs(f.__kids or {}) do
                    local m = mine or k.edges ~= nil or k:GetName() == 'WuxianKitGuideNote'
                    if m and k:IsVisible() then
                        n = n + 1
                        if not __above(k, __menu) then out[#out + 1] = k:GetFrameStrata() .. ' ' .. k:GetFrameLevel() end
                    end
                    Walk(k, m)
                end
            end
            Walk(UIParent)
            return { n = n, out = out }
        end)()"""))
        self.assertGreater(under["n"], 2)
        self.assertEqual(under.get("out") or [], [])
        s.lua.execute(b"__a = WuxianKit:Call('tune.cvar.set', { name = 'graphicsQuality', value = 1 }, { source = 'agent' })")
        self.assertEqual(self.over(s), [])

    def test_the_comparison_tooltips_over_it(self):
        """a link hovered in the window with Shift: the item comparison beside the tooltip (ShoppingTooltip1/2) shows
        over the window too, as the tooltip does, after each draw"""
        s = self.start()
        s.lua.execute(b"GameTooltip:SetFrameStrata('TOOLTIP') "
                      b"for i = 1, 2 do local t = CreateFrame('Frame', 'ShoppingTooltip' .. i, UIParent) "
                      b"t:SetFrameStrata('TOOLTIP') end "
                      b"GameTooltip.shoppingTooltips = { ShoppingTooltip1, ShoppingTooltip2 } ShoppingTooltip2:Hide()")
        s.lua.execute(b"WuxianKit:Call('tune.cvar.set', { name = 'graphicsQuality', value = 1 }, { source = 'agent' })")
        s.lua.execute(b"GameTooltip:SetOwner(WuxianKitProposal) GameTooltip:Show()")
        s.run(1.1)
        self.assertEqual([s.lua.eval(f"__above({t}, WuxianKitProposal)".encode())
                          for t in ("GameTooltip", "ShoppingTooltip1")], [True, True])
        s.lua.execute(b"GameTooltip:SetOwner(UIParent)")                   # another's tooltip: the window over it
        s.run(1.1)
        self.assertFalse(s.lua.eval(b"__above(ShoppingTooltip1, WuxianKitProposal)"))

    def place(self, s):
        """(left, top) of the window: its TOPLEFT on UIParent's BOTTOMLEFT"""
        point = py(s.lua.eval(b"{ WuxianKitProposal.point[1], WuxianKitProposal.point[3], WuxianKitProposal.point[4], "
                              b"WuxianKitProposal.point[5] }"))
        self.assertEqual(point[:2], ["TOPLEFT", "BOTTOMLEFT"])
        return point[2], point[3]

    def popup(self, s, left, top, w=320, h=110, name="StaticPopup1"):
        s.lua.execute(f"local d = _G[{name!r}] or CreateFrame('Frame', {name!r}, UIParent) d:SetFrameStrata('DIALOG') "
                      f"d.__rect = {{ {left}, {top - h}, {w}, {h} }} d:Show()".encode())

    def covers(self, s, rect):
        l, t = self.place(s)
        h = self.window(s)[b"h"]
        x = min(l + 400, rect[0] + rect[2]) - max(l, rect[0])
        y = min(t, rect[1] + rect[3]) - max(t - h, rect[1])
        return x > 0 and y > 0

    def test_clear_of_the_games_dialogs(self):
        """the game's dialogs (StaticPopup: resurrect, summon, invites, a blocked action) are a column in the top middle of
        the screen, up to 420 wide: the window's place is right of it; dragged over it by the player, it stays where the
        player put it until a dialog shows there, then it moves aside at once (the dialogs' hook) and comes back when
        they go; each move is the wait again, so a click meant for the dialog never runs it"""
        s = self.start()
        s.lua.execute(b"UIParent:SetWidth(1365) UIParent:SetHeight(768) "
                      b"function StaticPopup_SetUpPosition() end")
        s.lua.execute(b"__a = WuxianKit:Call('tune.cvar.set', { name = 'graphicsQuality', value = 1 }, { source = 'agent' })")
        l, t = self.place(s)
        self.assertGreaterEqual(l, 1365 / 2 + 210)                         # right of the column
        self.assertLessEqual(l + 400, 1365)
        self.assertLessEqual(t, 768 - 230)                                 # under the minimap
        w = self.window(s)
        w[b"left"], w[b"top"] = 482, 633                                    # the player drags it over the column
        w[b"scripts"][b"OnDragStart"](w)
        w[b"scripts"][b"OnDragStop"](w)
        s.run(1.1)
        self.assertEqual(self.place(s), (482, 633))
        self.assertTrue(w[b"run"][b"enabled"])
        self.popup(s, 522.5, 633)                                          # a dialog shows: aside at once
        s.lua.execute(b"StaticPopup_SetUpPosition(StaticPopup1)")
        s.run(0.05)
        self.assertNotEqual(self.place(s), (482, 633))
        self.assertFalse(self.covers(s, (522.5, 523, 320, 110)))
        self.assertFalse(w[b"run"][b"enabled"])                            # moved: the wait again
        self.slash(s, "yes")
        self.assertEqual(self.state(s, s.lua.eval(b"__a.id")), "pending")
        self.popup(s, 522.5, 523, name="StaticPopup2")                     # a second one under it
        s.run(1.1)
        self.assertFalse(self.covers(s, (522.5, 413, 320, 110)))
        self.assertTrue(w[b"run"][b"enabled"])
        s.lua.execute(b"StaticPopup1:Hide() StaticPopup2:Hide()")
        s.run(1.1)
        self.assertEqual(self.place(s), (482, 633))                         # back where the player put it
        self.assertFalse(w[b"run"][b"enabled"])
        s.run(1.1)
        click(w[b"run"])
        self.assertEqual(self.cvar(s, "graphicsQuality"), "1")

    def test_clear_of_the_games_dialogs_on_a_narrow_screen(self):
        """4:3 (1024 wide): no room beside the column for the window: under the dialog, where it covers nothing"""
        s = self.start()
        s.lua.execute(b"UIParent:SetWidth(1024) UIParent:SetHeight(768)")
        s.lua.execute(b"WuxianKit:Call('tune.cvar.set', { name = 'graphicsQuality', value = 1 }, { source = 'agent' })")
        self.popup(s, 352, 633)
        s.run(1.1)
        self.assertFalse(self.covers(s, (352, 523, 320, 110)))
        self.assertLessEqual(self.place(s)[1], 523)

    LONG = b"""
    local x = WuxianKit:Extension('lt', { title = 'LT' })
    x:Do('long', { title = 'long', args = { n = 'number', size = 'number' }, apply = function() __long = true end,
        preview = function(_, a)
            local out = {}
            for i = 1, a.n do out[i] = ('%d '):format(i) .. ('word '):rep(a.size / 5) end
            return out
        end })
    """

    def wrapping(self, s, height):
        """texts wrap at their width (a line of 14 for each width's worth) on a screen `height` high"""
        s.lua.execute(b"__wrap = true UIParent:SetHeight(%d)" % height)
        s.lua.execute(self.LONG)
        s.run(0.1)

    def test_long_lines_wrap_and_every_page_fits(self):
        """lines that wrap to several (a real screen's height: the page is about half of it): each page takes as many
        as its room holds, the window stays on the screen, none is skipped, Run once the last has been in the window"""
        s = self.start()
        self.wrapping(s, 800)
        s.lua.execute(b"__p = WuxianKit:Propose({ { 'lt.long', { n = 12, size = 300 } } }, { source = 'agent' })")
        pid = s.lua.eval(b"__p.id")
        pages = 0
        while True:
            a, b, n, drawn, _ = self.page(s)
            pages += 1
            self.assertLessEqual(self.window(s)[b"h"], 800)
            for line, exp in zip(drawn, self.lines(s, pid)[a - 1:b]):
                if exp is None:
                    self.assertRegex(line, r"^\[.+\] ")
                else:
                    self.assertEqual(line, exp)
            if b == n:
                break
            self.assertFalse(self.window(s)[b"run"][b"enabled"])
            self.wheel(s, -1)
        self.assertGreater(pages, 2)
        s.run(1.1)
        self.assertTrue(self.window(s)[b"run"][b"enabled"])
        click(self.window(s)[b"run"])
        self.assertTrue(s.g("__long"))

    def test_a_line_taller_than_the_screen(self):
        """a line too long for the screen (the window would go past its edge, the line's end with it) is never seen
        whole: Run stays off, /wk yes says why, the player can only decline"""
        s = self.start()
        self.wrapping(s, 400)
        s.lua.execute(b"__p = WuxianKit:Propose({ { 'lt.long', { n = 2, size = 2000 } } }, { source = 'agent' })")
        pid = s.lua.eval(b"__p.id")
        for _ in range(3):
            self.wheel(s, -1)
        s.run(1.1)
        self.assertFalse(self.window(s)[b"run"][b"enabled"])
        self.assertIn("A line is too long for the screen", "\n".join(texts(self.window(s))))
        self.assertNotIn("Run after viewing every step", self.page(s)[4])   # (it never can)
        self.yes(s)
        self.assertIn(f"Proposal #{pid}: a line is too long for the screen", s.chat())
        self.assertEqual((self.state(s, pid), s.g("__long")), ("pending", None))
        self.slash(s, f"no {pid}")
        self.assertEqual(self.state(s, pid), "declined")
        self.assertIn("step too tall", py(s.lua.eval(f"WuxianKit:Proposal({pid}).error".encode())))  # the agent learns why


    # what a script changes to pass for the player's hand (a macro a remote proposal wrote, an addon's /run): the core
    # keeps what it asks of the client at load, and checks what it drew
    def remote(self, s, name="graphicsQuality", value=1):
        s.lua.execute(f"__p = WuxianKit:Call('tune.cvar.set', {{ name = '{name}', value = {value} }}, "
                      f"{{ source = 'remote:Bob Smith' }})".encode())
        s.run(1.1)
        return s.lua.eval(b"__p.id")

    def test_a_forged_hand_is_refused(self):
        """the client's functions replaced after load (GetMouseFoci, IsKeyDown) or shadowed on Run (IsMouseOver), a line
        put in the chat box by a script for the player's next Enter: refused, the proposal stays pending"""
        s = self.start()
        s.bind_run("F9")                                                   # the player's own key
        pid = self.remote(s)
        forged = [
            b"local b = WuxianKitProposal.run b.IsMouseOver = function() return true end "
            b"GetMouseFoci = function() return { b } end b:Click()",
            b"IsKeyDown = function() return true end WuxianKit_Yes()",
            b"IsKeyDown = function() return true end ChatFrame1EditBox:SetText('/wk yes') "
            b"ChatFrame1EditBox:GetScript('OnEnterPressed')(ChatFrame1EditBox)",
            b"ChatFrame1EditBox:SetText('/wk yes') __keys.ENTER = true "                    # the player's Enter on it
            b"ChatFrame1EditBox:GetScript('OnEnterPressed')(ChatFrame1EditBox) __keys = {}",
        ]
        for code in forged:
            n = len(s.chat())
            s.lua.execute(code)
            s.run(0.05)
            self.assertEqual((self.state(s, pid), self.cvar(s, "graphicsQuality")), ("pending", "3"), code)
            self.assertIn("Not run: click Run in the proposal window", s.chat()[n:], code)
        s.lua.execute(b"__keys = {}")
        s.press("F9")                                                      # the player's key, held: it runs
        self.assertEqual(self.state(s, pid), "done")

    def test_a_run_key_a_script_bound_is_not_taken(self):
        """a key bound to Run outside the game's key bindings (a macro's SetBinding, even saved and reloaded) is not
        taken: the chat box says so, pressing it says so again, the window marks it; one the player binds is"""
        s = self.start()
        s.bind_run("F9")
        n = len(s.chat())
        s.lua.execute(b"SetBinding('SPACE', 'WUXIANKIT_YES') SaveBindings(1)")
        s.fire("UPDATE_BINDINGS")
        self.assertIn("Run key SPACE not taken", s.chat()[n:])
        pid = self.remote(s)
        self.assertIn("Run key: F9, SPACE (not taken)", texts(self.window(s)))
        n = len(s.chat())
        s.press("SPACE")
        self.assertEqual(self.state(s, pid), "pending")
        self.assertIn("Run key SPACE not taken", s.chat()[n:])
        s2 = s.reload()                                                    # saved and reloaded: still not taken
        s2.lua.execute(b"__bindings.F9, __bindings.SPACE = 'WUXIANKIT_YES', 'WUXIANKIT_YES'")
        s2.login()
        s2.run(1)
        pid = self.remote(s2)
        s2.press("SPACE")
        self.assertEqual(self.state(s2, pid), "pending")
        s2.press("F9")
        self.assertEqual(self.state(s2, pid), "done")
        s2.bind_run("-")                                                   # the minus key alone, bound by the player
        pid = self.remote(s2, "nameplateShowAll", 1)
        s2.press("-")
        self.assertEqual(self.state(s2, pid), "done")

    def test_the_window_as_drawn_or_no_run(self):
        """a script that moved the window or Run (under the cursor), made them see-through, scaled or resized them, or
        widened Run's click area: the click with the mouse does not run; they are put back, with the wait again"""
        s = self.start()
        changes = [
            b"local f = WuxianKitProposal f:ClearAllPoints() f:SetPoint('CENTER', UIParent, 'CENTER', 0, 0)",
            b"local r = WuxianKitProposal.run r:ClearAllPoints() r:SetPoint('CENTER', UIParent, 'CENTER', 0, 0)",
            b"WuxianKitProposal.run:SetParent(UIParent)",
            b"WuxianKitProposal:SetAlpha(0)",
            b"WuxianKitProposal.run:SetAlpha(0.1)",
            b"WuxianKitProposal.run:SetScale(4)",
            b"WuxianKitProposal:SetScale(0.5)",
            b"WuxianKitProposal.run:SetSize(800, 600)",
            b"WuxianKitProposal:SetHeight(2000)",
            b"WuxianKitProposal.run:SetHitRectInsets(-500, -500, -500, -500)",
            b"WuxianKitProposal:SetFrameStrata('BACKGROUND') "
            b"WuxianKitProposal.GetFrameStrata = function() return 'TOOLTIP' end",
        ]
        for i, code in enumerate(changes):
            pid = self.remote(s, "graphicsQuality", 1 + i % 2 * 4)
            w = self.window(s)
            before = self.cvar(s, "graphicsQuality")
            s.lua.execute(code)
            n = len(s.chat())
            click(w[b"run"])
            self.assertEqual((self.state(s, pid), self.cvar(s, "graphicsQuality")), ("pending", before), code)
            self.assertIn("Not run: the proposal window was moved or resized", s.chat()[n:], code)
            put = py(s.lua.eval(b"(function() local f, r = WuxianKitProposal, WuxianKitProposal.run "
                                b"return { f:GetNumPoints(), (f:GetPoint(1)), r:GetNumPoints(), (r:GetPoint(1)), "
                                b"r:GetParent() == f, f:GetAlpha(), r:GetAlpha(), f:GetScale(), r:GetScale(), "
                                b"r:GetWidth(), f:GetWidth(), (r:GetHitRectInsets()) } end)()"))
            self.assertEqual(put, [1, "TOPLEFT", 1, "BOTTOMRIGHT", True, 1, 1, 1, 1, 86, 400, 0], code)
            self.assertFalse(w[b"run"][b"enabled"])                         # the wait again
            s.run(1.1)
            click(w[b"run"])
            self.assertEqual(self.state(s, pid), "done", code)


if __name__ == "__main__":
    unittest.main()
