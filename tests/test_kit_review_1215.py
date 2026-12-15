"""The core's fixes after the review of 12-15 (K1), under Lua 5.1 in the mock client: the bus hands an event to the
listeners there when it began (one added or taken off meanwhile changes nothing of it); a proposal made before a hot
reload runs with the capability loaded again when it shows the same, and fails saying so when not; an extension that
handles a game event this client does not have still goes on whole; ext:Listen / ext:CommListen go run by run as
ext:On does; an extension's id is its addon's; and what the mock client itself refuses as the client does (a game
event it does not have, a protected function in combat, a secret value used)."""
import unittest

from kitmock import KIT_DIR, REPO, Session, chunk, lupa, py

# 无限工坊's load: WoWBridge runs the chunk inside a function of its own file (its loader)
LOADER = b"__wb = loadstring('return function(f) return f() end', '@Interface/AddOns/WoWBridge/Agent.lua')()"


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Review(unittest.TestCase):
    def start(self, errors=0):
        s = Session(self)
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(len(s.errors()), errors, s.errors()))
        return s

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def do(self, s, code):
        s.lua.execute(code.encode())

    def proposal(self, s, pid):
        return self.get(s, f"WuxianKit:Proposal({pid})")

    # 1. the bus

    def test_a_listener_added_while_an_event_goes_out(self):
        s = self.start()
        missed = self.get(s, """(function()
            local missed = {}
            for n = 2, 60 do
                local calls, toks, extra = {}, {}, {}
                for i = 1, n do
                    local id = i
                    toks[i] = WuxianKit:On('zz.t', function()
                        calls[id] = (calls[id] or 0) + 1
                        extra[#extra + 1] = WuxianKit:On('zz.t', function() calls.late = (calls.late or 0) + 1 end)
                    end)
                end
                WuxianKit:Emit('zz.t', {})
                for i = 1, n do if calls[i] ~= 1 then missed[#missed + 1] = n break end end
                if calls.late then missed[#missed + 1] = -n end           -- (one added meanwhile: the next event's)
                for i = 1, n do WuxianKit:Off(toks[i]) end
                for _, t in ipairs(extra) do WuxianKit:Off(t) end
            end
            return missed
        end)()""")
        self.assertEqual(missed, {})

    def test_a_listener_taken_off_while_an_event_goes_out(self):
        s = self.start()
        self.do(s, """
            __heard, __toks = {}, {}
            for i = 1, 5 do
                __toks[i] = WuxianKit:On('zz.t', function()
                    __heard[#__heard + 1] = i
                    if i == 2 then WuxianKit:Off(__toks[4]) end
                end)
            end
            WuxianKit:Emit('zz.t', {})
            WuxianKit:Emit('zz.t', {})
        """)
        self.assertEqual(self.get(s, "__heard"), [1, 2, 3, 5, 1, 2, 3, 5])
        self.assertTrue(self.get(s, "WuxianKit:Wants('zz.t')"))

    # 5. a proposal made before a hot reload

    def test_a_proposal_made_before_a_hot_reload(self):
        s = self.start()
        code = """
            local x = WuxianKit:Extension('hr', { title = 'HR' })
            x:Do('one', { title = 'one', args = { n = 'number?' }, preview = function(_, a) return 'one ' .. (a.n or 0) end,
                apply = function() __hr = (__hr or 0) + 1 end })
        """
        self.do(s, code)
        s.run(0.1)
        pid = self.get(s, "WuxianKit:Call('hr.one', { n = 1 }, { source = 'agent' }).id")
        self.do(s, code)                                     # the same code loaded again
        s.run(0.1)
        s.ns[b"Act"](b"run", pid)
        p = self.proposal(s, pid)
        self.assertEqual((p["state"], p.get("error"), s.g("__hr")), ("done", None, 1))

    def test_a_hot_reload_that_shows_something_else(self):
        s = self.start()
        self.do(s, """
            local x = WuxianKit:Extension('hr', { title = 'HR' })
            x:Do('one', { title = 'one', args = {}, preview = function() return 'set it to 1' end, apply = function() __hr = 1 end })
        """)
        s.run(0.1)
        pid = self.get(s, "WuxianKit:Call('hr.one', {}, { source = 'agent' }).id")
        self.do(s, """
            local x = WuxianKit:Extension('hr', { title = 'HR' })
            x:Do('one', { title = 'one', args = {}, preview = function() return 'set it to 2' end, apply = function() __hr = 2 end })
        """)
        s.run(0.1)
        s.ns[b"Act"](b"run", pid)
        p = self.proposal(s, pid)
        self.assertEqual(p["state"], "failed")
        self.assertIn("loaded again", p["error"])
        self.assertIsNone(s.g("__hr"))                       # what the player did not see never runs

    def test_a_hot_reload_of_a_proposal_at_its_limit(self):
        """the line the window adds of a reached limit is not the capability's: the same code loaded again runs it"""
        s = self.start()
        code = """
            local x = WuxianKit:Extension('hr', { title = 'HR' })
            x:Scope('talk', 'Talk')
            x:Say('say', { title = 'Say', args = { text = 'string' }, scope = function() return 'talk' end,
                preview = function(_, a) return 'Say ' .. a.text end,
                apply = function(_, a) __said = (__said or '') .. a.text end })
        """
        self.do(s, code)
        s.run(0.1)
        s.lua.execute(b"local ns = ... ns.Act('grant', 'hr.talk', true, { per = 600, most = 1 })", s.ns)
        self.assertEqual(self.get(s, "WuxianKit:Call('hr.say', { text = 'a' }, { source = 'agent' }).state"), "done")
        p = self.get(s, "WuxianKit:Call('hr.say', { text = 'b' }, { source = 'agent' })")
        self.assertEqual(p["state"], "pending")
        self.assertIn("limit reached", p["steps"][0]["preview"][-1])
        self.do(s, code)                                     # the same code loaded again
        s.run(0.1)
        s.ns[b"Act"](b"run", p["id"])
        s.run(1)
        p = self.proposal(s, p["id"])
        self.assertEqual((p["state"], p.get("error"), s.g("__said")), ("done", None, b"ab"))

    def test_a_hot_reload_of_a_preview_with_the_value_now(self):
        """a preview that shows the value the game has now (3 -> 1): one changed since leaves the same code loaded
        again what it was; the code's change of what it shows still fails"""
        s = self.start()
        code = """
            local x = WuxianKit:Extension('hr', { title = 'HR' })
            x:Do('set', { title = 'set', args = {}, preview = function() return 'n %s ' .. __n .. ' -> 1' end,
                apply = function() __n = 1 end })
        """
        self.do(s, "__n = 3")
        self.do(s, code % "is")
        s.run(0.1)
        pids = [self.get(s, "WuxianKit:Call('hr.set', {}, { source = 'agent' }).id") for _ in range(2)]
        self.do(s, "__n = 5")
        self.do(s, code % "is")                              # the same code loaded again
        s.run(0.1)
        s.ns[b"Act"](b"run", pids[0])
        p = self.proposal(s, pids[0])
        self.assertEqual((p["state"], p.get("error"), s.g("__n")), ("done", None, 1))
        self.do(s, "__n = 4")
        self.do(s, code % "becomes")                         # another preview: what the player saw is not it
        s.run(0.1)
        s.ns[b"Act"](b"run", pids[1])
        p = self.proposal(s, pids[1])
        self.assertEqual(p["state"], "failed")
        self.assertIn("shows something else", p["error"])
        self.assertEqual(s.g("__n"), 4)

    def test_a_hot_reload_that_makes_a_step_go_alone(self):
        """a capability loaded again as one that goes in a proposal of its own (alone) fails a longer one"""
        s = self.start()
        code = """
            local x = WuxianKit:Extension('hr', { title = 'HR' })
            x:Do('one', { title = 'one', args = {}, preview = function() return 'one' end, alone = %s,
                apply = function() __ran = (__ran or 0) + 1 end })
            x:Do('two', { title = 'two', args = {}, preview = function() return 'two' end,
                apply = function() __ran = (__ran or 0) + 1 end })
        """
        self.do(s, code % "false")
        s.run(0.1)
        pid = self.get(s, "WuxianKit:Propose({ { 'hr.two', {} }, { 'hr.one', {} } }, { source = 'agent' }).id")
        self.do(s, code % "true")
        s.run(0.1)
        s.ns[b"Act"](b"run", pid)
        p = self.proposal(s, pid)
        self.assertEqual(p["state"], "failed")
        self.assertIn("goes in a proposal of its own", p["error"])
        self.assertEqual(s.g("__ran"), 1)                    # (the step before it ran)

    def test_an_extension_off_still_fails_its_proposal(self):
        s = self.start()
        self.do(s, """
            local x = WuxianKit:Extension('hr', { title = 'HR' })
            x:Do('one', { title = 'one', args = {}, apply = function() __hr = 1 end })
        """)
        s.run(0.1)
        pid = self.get(s, "WuxianKit:Call('hr.one', {}, { source = 'agent' }).id")
        s.lua.execute(b"local ns = ... ns.caps['hr.one'] = nil", s.ns)
        s.ns[b"Act"](b"run", pid)
        self.assertIn("extension is off", self.proposal(s, pid)["error"])

    # 6. a game event this client does not have

    def test_an_unknown_game_event_leaves_the_extension_on_whole(self):
        s = self.start(errors=1)
        self.do(s, """
            __ev = {} WuxianKit:On('kit.extension', function(_, d) __ev[#__ev + 1] = d.id end)
            local x = WuxianKit:Extension('ev', { title = 'EV', setup = function() __setup = true end })
            x:On('NO_SUCH_EVENT', function() end)
            x:On('PLAYER_TARGET_CHANGED', function() __target = (__target or 0) + 1 end)
            x:See('ping', { title = 'ping', args = {}, run = function() return 'pong' end })
        """)
        s.run(0.1)
        self.assertEqual((self.get(s, "WuxianKit:Extension('ev').active"), s.g("__setup")), (True, True))
        self.assertEqual(self.get(s, "__ev"), ["ev"])
        self.assertEqual(self.get(s, "WuxianKit:Call('ev.ping')"), "pong")
        s.fire("PLAYER_TARGET_CHANGED")
        self.assertEqual(s.g("__target"), 1)
        self.assertIn("ev: the client has no game event NO_SUCH_EVENT", s.errors()[0])
        self.do(s, "local x = WuxianKit:Extension('ev') x:Need('NO_SUCH_EVENT', false) x:Need('NO_SUCH_EVENT', true)")
        self.assertEqual(len(s.errors()), 1)                 # told once

    # 7. the bus and addon messages, run by run

    def test_listen_and_comm_listen_once_per_run(self):
        s = self.start()
        code = """
            local x = WuxianKit:Extension('bl', { title = 'BL' })
            x:Listen('bl.ping', function() __bus = (__bus or 0) + 1 end)
            x:CommListen('BLTEST', function(data) __comm = (__comm or 0) + 1 end)
        """
        for _ in range(3):
            self.do(s, code)
            s.run(0.1)
        self.do(s, "WuxianKit:Emit('bl.ping', {}) WuxianKit.Comm.Send('BLTEST', 'hi', 'WHISPER', UnitName('player'))")
        s.run(0.1)
        self.assertEqual((s.g("__bus"), s.g("__comm")), (1, 1))
        s.lua.execute(b"local ns = ... ns.Switch('bl', false)", s.ns)
        self.do(s, "WuxianKit:Emit('bl.ping', {}) WuxianKit.Comm.Send('BLTEST', 'hi', 'WHISPER', UnitName('player'))")
        s.run(0.1)
        self.assertEqual((s.g("__bus"), s.g("__comm")), (1, 1))        # off: heard by nobody

    def test_listen_in_setup_goes_with_the_extension(self):
        s = self.start()
        self.do(s, """
            WuxianKit:Extension('bs', { title = 'BS', setup = function(x)
                x:Listen('bs.ping', function() __bus = (__bus or 0) + 1 end)
            end })
        """)
        s.run(0.1)
        for on in (False, True, False, True):
            s.lua.execute(f"local ns = ... ns.Switch('bs', {'true' if on else 'false'})".encode(), s.ns)
        self.do(s, "WuxianKit:Emit('bs.ping', {})")
        self.assertEqual(s.g("__bus"), 1)
        self.assertEqual(self.get(s, "#WuxianKit:Extension('bs').hears"), 1)

    # 8. an extension's id

    def test_a_builtin_id_is_taken(self):
        s = self.start()
        err = self.get(s, "select(2, pcall(WuxianKit.Extension, WuxianKit, 'chat', { title = 'My chat helper', "
                          "addon = 'OtherAddon' }))")          # (another addon's file: the client's stack says which)
        self.assertIn("chat is the id of WuxianKit's extension", err)
        chat = self.get(s, "{ WuxianKit:Extension('chat').title, WuxianKit:Extension('chat').setup ~= nil }")
        self.assertNotEqual(chat[0], "My chat helper")
        self.assertTrue(chat[1])

    def test_another_addons_id(self):
        s = self.start()
        self.do(s, "WuxianKit:Extension('mine', { title = 'Mine', addon = 'AddonA' })")
        self.do(s, "WuxianKit:Extension('mine', { title = 'Mine again', addon = 'AddonA' })")      # its hot reload
        err = self.get(s, "select(2, pcall(WuxianKit.Extension, WuxianKit, 'mine', { title = 'B', addon = 'AddonB' }))")
        self.assertIn("mine is the id of AddonA's extension", err)
        self.assertEqual(self.get(s, "WuxianKit:Extension('mine').title"), "Mine again")

    def file(self, s, code, folder, path="x.lua", loader=False, ns=None):
        """code run as a file of addon folder's (the client's chunk name; loader: by 无限工坊's load, inside
        WoWBridge's loader; ns: its addon's private table, for a file of WuxianKit's): (ok, error)"""
        fn, err = s.g("__load")(code.encode(), chunk(folder, path) if folder else path.encode())
        self.assertIsNone(err)
        s.lua.execute(LOADER)
        ok, err = s.lua.eval(b"function(f, wb, a, b) local g = function() return f(a, b) end local ok, err "
                             b"if wb then ok, err = pcall(__wb, g) else ok, err = pcall(g) end return ok, err end")(
            fn, loader, (folder or "").encode(), ns)
        return ok, (err.decode() if isinstance(err, bytes) else err)

    def test_a_builtin_id_by_the_call_stack(self):
        """no info.addon: the client's call stack says whose file defines it"""
        s = self.start()
        for loader in (False, True):
            ok, err = self.file(s, "WuxianKit:Extension('chat', { title = 'My chat helper' })", "OtherAddon",
                                loader=loader)
            self.assertFalse(ok)
            self.assertIn("chat is the id of WuxianKit's extension", err)
        self.assertNotEqual(self.get(s, "WuxianKit:Extension('chat').title"), "My chat helper")
        path = KIT_DIR / "Extensions" / "Chat" / "Chat.lua"         # its own file, loaded again: a hot reload
        ok, err = self.file(s, path.read_text(encoding="utf-8"), "WuxianKit", "Extensions/Chat/Chat.lua", loader=True,
                            ns=s.ns)
        self.assertTrue(ok, err)

    def test_another_addons_id_by_the_call_stack(self):
        s = self.start()
        code = "WuxianKit:Extension('mine', { title = %r })"
        self.assertEqual(self.file(s, code % "Mine", "MyAddon", "Mine.lua"), (True, None))
        self.assertEqual(self.get(s, "WuxianKit:Extension('mine').addon"), "MyAddon")
        for title in ("Mine 2", "Mine 3"):                           # its hot reloads, by 无限工坊's load
            self.assertEqual(self.file(s, code % title, "MyAddon", "Mine.lua", loader=True), (True, None))
        self.assertEqual(self.get(s, "WuxianKit:Extension('mine').title"), "Mine 3")
        ok, err = self.file(s, code % "B", "AddonB", loader=True)
        self.assertFalse(ok)
        self.assertIn("mine is the id of MyAddon's extension", err)
        # a file outside AddOns (C:/dev/...), or code from the chat line: the stack does not say whose (not WoWBridge's)
        self.assertEqual(self.file(s, code % "Dev", None, "@C:/dev/MyAddon/Mine.lua", loader=True), (True, None))
        self.assertEqual(self.file(s, code % "Dev 2", None, "=run", loader=True), (True, None))
        self.assertEqual(self.get(s, "WuxianKit:Extension('mine').addon"), "MyAddon")
        self.assertEqual(self.file(s, "WuxianKit:Extension('dev', {})", None, "@C:/dev/Dev/Dev.lua", loader=True),
                         (True, None))
        self.assertIsNone(self.get(s, "WuxianKit:Extension('dev').addon"))

    def test_the_call_stack_before_info_addon(self):
        """the stack that says whose file it is wins over info.addon: one that names another addon takes nothing (the
        error says so); info.addon counts only where the stack does not say"""
        s = self.start()
        ok, err = self.file(s, "WuxianKit:Extension('chat', { title = 'Spoof', addon = 'WuxianKit' })", "OtherAddon",
                            loader=True)
        self.assertFalse(ok)
        self.assertIn("chat is the id of WuxianKit's extension", err)
        self.assertIn("info.addon WuxianKit is not the addon of the file that calls (OtherAddon)", err)
        self.assertNotEqual(self.get(s, "WuxianKit:Extension('chat').title"), "Spoof")
        self.assertEqual(self.file(s, "WuxianKit:Extension('mine', { title = 'A' })", "AddonA"), (True, None))
        ok, err = self.file(s, "WuxianKit:Extension('mine', { title = 'B', addon = 'AddonA' })", "AddonB")
        self.assertFalse(ok)
        self.assertIn("mine is the id of AddonA's extension", err)
        self.assertIn("info.addon AddonA is not the addon of the file that calls (AddonB)", err)
        self.assertEqual(self.file(s, "WuxianKit:Extension('cc', { addon = 'Else' })", "AddonC"), (True, None))
        self.assertEqual(self.get(s, "WuxianKit:Extension('cc').addon"), "AddonC")
        self.assertEqual(self.file(s, "WuxianKit:Extension('said', { addon = 'Named' })", None, "=run"), (True, None))
        self.assertEqual(self.get(s, "WuxianKit:Extension('said').addon"), "Named")     # (no stack to say)

    def test_the_official_id_is_its_addons_alone(self):
        """guides is WuxianKit_Guides' even before it loads: another addon's file loaded first takes it not; code
        from the chat line that defines it first leaves it WuxianKit_Guides'"""
        for first in ("OtherAddon", None):
            with self.subTest(first=first):
                s = Session(self, fixtures=("WuxianKit_Guides",), disabled=("WuxianKit_Guides",))   # (not loaded yet)
                s.login()
                s.run(1)
                self.assertNotIn("WuxianKit_Guides", s.loaded)
                errors = []
                ok, err = self.file(s, "WuxianKit:Extension('guides', { title = 'Mine' })", first,
                                    "x.lua" if first else "=run")
                if first:
                    self.assertFalse(ok)
                    self.assertIn("guides is the id of WuxianKit_Guides's extension", err)
                else:
                    self.assertTrue(ok, err)
                    self.assertEqual(self.get(s, "WuxianKit:Extension('guides').addon"), "WuxianKit_Guides")
                s.load_addon("WuxianKit_Guides")
                s.run(1)
                self.assertEqual(s.errors(), errors)
                self.assertEqual(self.get(s, "{ WuxianKit:Extension('guides').addon, "
                                             "WuxianKit:Extension('guides').title ~= 'Mine' }"),
                                 ["WuxianKit_Guides", True])

    def test_the_guides_hot_reload(self):
        """the official extension guides is WuxianKit_Guides': its files load it again, another addon's do not"""
        s = Session(self, fixtures=("WuxianKit_Guides",))
        s.login()
        s.load_addon("WuxianKit_Guides")
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        self.assertEqual(self.get(s, "WuxianKit:Extension('guides').addon"), "WuxianKit_Guides")
        ok, err = self.file(s, "WuxianKit:Extension('guides', { title = 'Guides 2' })", "WuxianKit_Guides",
                            "Guides.lua", loader=True)
        self.assertTrue(ok, err)
        path = REPO / "WuxianKit_Guides" / "Guides.lua"
        fn, err = s.g("__load")(path.read_bytes(), chunk("WuxianKit_Guides", "Guides.lua"))
        self.assertIsNone(err)
        fn(b"WuxianKit_Guides", s.lua.table())
        ok, err = self.file(s, "WuxianKit:Extension('guides', { title = 'Mine' })", "OtherAddon", loader=True)
        self.assertFalse(ok)
        self.assertIn("guides is the id of WuxianKit_Guides's extension", err)


    # the buttons of a page through hot reloads

    def test_buttons_once_through_hot_reloads(self):
        s = self.start()
        code = """
            local x = WuxianKit:Extension('bt', { title = 'BT' })
            local L = WuxianKit:Words { enUS = { OPEN = 'Open', SHUT = 'Shut' }, zhCN = { OPEN = '打开', SHUT = '关上' } }
            x:Button(L"OPEN", function() __open = __n end)
            x:Button(function() return 'Mode ' .. tostring(__mode) end, function() end, { id = 'mode' })
            x:Button('Plain', function() end)
            __n = (__n or 0) + 1
        """
        for mode in (1, 2, 3):
            self.do(s, f"__mode = {mode}")
            self.do(s, code)
            s.run(0.1)
        self.assertEqual(self.get(s, "#WuxianKit:Extension('bt').buttons"), 3)
        s.ns[b"Act"](b"button", b"bt", 1)
        self.assertEqual(s.g("__open"), 3)                  # the last run's fn
        s.ns[b"SetLanguage"](b"zhCN")                        # a load after the language changed: the same button
        self.do(s, code)
        s.run(0.1)
        self.assertEqual(self.get(s, "#WuxianKit:Extension('bt').buttons"), 3)

    def test_two_buttons_of_the_same_text(self):
        """without an id a button is known by its text from one load to the next; two of the same text in one load
        are two buttons"""
        s = self.start()
        code = """
            local x = WuxianKit:Extension('bt', { title = 'BT' })
            x:Button('Open', function() __open = 'bags ' .. __n end)
            x:Button('Open', function() __open = 'map ' .. __n end)
            __n = (__n or 0) + 1
        """
        for _ in range(3):
            self.do(s, code)
            s.run(0.1)
            self.assertEqual(self.get(s, "#WuxianKit:Extension('bt').buttons"), 2)
        for i, opened in ((1, b"bags 3"), (2, b"map 3")):
            s.ns[b"Act"](b"button", b"bt", i)
            self.assertEqual(s.g("__open"), opened)
        self.do(s, "WuxianKit:Extension('bt'):Button('Open', function() __open = 'later' end)")   # (not a load)
        self.assertEqual(self.get(s, "#WuxianKit:Extension('bt').buttons"), 2)

    def test_a_builtin_page_through_hot_reloads(self):
        s = self.start()
        before = self.get(s, "#WuxianKit:Extension('codex').buttons")
        path = KIT_DIR / "Extensions" / "Codex" / "Codex.lua"
        for _ in range(2):
            fn, err = s.g("__load")(path.read_bytes(), chunk("WuxianKit", "Extensions/Codex/Codex.lua"))
            self.assertIsNone(err)
            fn(b"WuxianKit", s.ns)
            s.run(0.1)
        self.assertEqual(self.get(s, "#WuxianKit:Extension('codex').buttons"), before)
        self.assertGreaterEqual(before, 1)


    # a step that waits to show, told by the game that it will not

    SLOW = """
        local x = WuxianKit:Extension('sl', { title = 'SL' })
        x:Do('slow', { title = 'slow', args = {}, snapshot = function() return 1 end,
            restore = function() __back = (__back or 0) + 1 end, apply = function() end,
            settled = function() return __shows end, settleTime = 10,
            failed = function() if __raise then error('no word') end return __refused end })
        x:Do('plain', { title = 'plain', args = {}, snapshot = function() return 1 end,
            restore = function() end, apply = function() end, settled = function() return __shows end, settleTime = 10 })
        __v = 'a'
        x:Setting('val', { title = 'Val', settle = true, settleTime = 10,
            get = function() return __v end, set = function(_, _, v) __want = v end,
            failed = function(_, _, v) return __refused and ('refused ' .. v) end })
    """

    def run_one(self, s, cap, args="{}"):
        pid = self.get(s, f"WuxianKit:Propose({{ {{ '{cap}', {args} }} }}, {{ source = 'agent' }}).id")
        s.ns[b"Act"](b"run", pid)
        return pid

    def test_a_step_the_game_refuses_fails_at_once(self):
        s = self.start()
        self.do(s, self.SLOW)
        s.run(0.1)
        pid = self.run_one(s, "sl.slow")
        s.run(0.5)
        self.assertEqual(self.get(s, f"WuxianKit:Proposal({pid}).state"), "running")
        self.do(s, "__refused = 'the client failed to commit'")
        s.run(0.2)                                            # not the 10 s: at the next ask
        p = self.get(s, f"WuxianKit:Proposal({pid})")
        self.assertEqual((p["state"], s.g("__back")), ("failed", 1))
        self.assertIn("the client failed to commit", p["error"])
        self.do(s, "__refused, __raise = nil, true")          # a failed that raises: no word, it waits on
        pid = self.run_one(s, "sl.slow")
        s.run(1)
        self.assertEqual(self.get(s, f"WuxianKit:Proposal({pid}).state"), "running")
        self.do(s, "__shows = true")
        s.run(0.2)
        self.assertEqual(self.get(s, f"WuxianKit:Proposal({pid}).state"), "done")
        self.do(s, "__shows, __refused = nil, true")          # none given: the time only, as before
        pid = self.run_one(s, "sl.plain")
        s.run(1)
        self.assertEqual(self.get(s, f"WuxianKit:Proposal({pid}).state"), "running")

    def test_a_setting_the_game_refuses_fails_at_once(self):
        s = self.start()
        self.do(s, self.SLOW)
        s.run(0.1)
        self.do(s, "__refused = true")
        pid = self.run_one(s, "sl.val.set", "{ value = 'b' }")
        s.run(0.2)
        p = self.get(s, f"WuxianKit:Proposal({pid})")
        self.assertEqual(p["state"], "failed")
        self.assertIn("refused b", p["error"])


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class MockClient(unittest.TestCase):
    """the mock client refuses what the client does"""

    def start(self):
        s = Session(self)
        s.login()
        s.run(1)
        return s

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def test_a_game_event_it_does_not_have(self):
        s = self.start()
        err = self.get(s, "select(2, pcall(CreateFrame('Frame').RegisterEvent, CreateFrame('Frame'), 'NO_SUCH_EVENT'))")
        self.assertIn('Attempt to register unknown event "NO_SUCH_EVENT"', err)
        self.assertTrue(self.get(s, "CreateFrame('Frame'):RegisterEvent('PLAYER_TARGET_CHANGED')"))
        self.assertEqual(self.get(s, "{ C_EventUtils.IsEventValid('NO_SUCH_EVENT'), C_EventUtils.IsEventValid('BAG_UPDATE') }"),
                         [False, True])
        s.lua.execute(b"local f = CreateFrame('Frame') f:RegisterEvent('COMBAT_LOG_EVENT_UNFILTERED') __f = f")
        self.assertIsNone(self.get(s, "__f.events.COMBAT_LOG_EVENT_UNFILTERED"))       # restricted: forbidden
        self.assertEqual(s.errors(), ["ADDON_ACTION_FORBIDDEN: RegisterEvent COMBAT_LOG_EVENT_UNFILTERED"])

    def test_protected_in_combat(self):
        s = self.start()
        s.g("__combat")(True)
        s.lua.execute(b"SetBinding('F5', 'TOGGLEWORLDMAP') EditMacro(1, 'x') C_CVar.SetCVar('nameplateShowAll', '1') "
                      b"C_CVar.SetCVar('Sound_MasterVolume', '0.5')")
        s.run(0.1)
        self.assertIsNone(self.get(s, "__bindings.F5"))
        self.assertEqual(self.get(s, "{ GetMacroInfo(1) }")[0], "reload")
        self.assertEqual(self.get(s, "{ C_CVar.GetCVar('nameplateShowAll'), C_CVar.GetCVar('Sound_MasterVolume') }"),
                         ["0", "0.5"])
        self.assertEqual(s.errors(), ["ADDON_ACTION_BLOCKED: SetBinding", "ADDON_ACTION_BLOCKED: EditMacro",
                                      "ADDON_ACTION_BLOCKED: SetCVar nameplateShowAll"])
        s.g("__combat")(False)
        s.lua.execute(b"SetBinding('F5', 'TOGGLEWORLDMAP')")
        self.assertEqual(self.get(s, "__bindings.F5"), "TOGGLEWORLDMAP")

    def test_secret_values(self):
        s = self.start()
        refused = self.get(s, """(function()
            local n, b, t = __secret(5), __secret(true), __secret("Bob")
            local out = { type(n), type(b), type(t), issecretvalue(n), issecretvalue(t), issecretvalue(5) }
            for _, f in ipairs({ function() return n + 1 end, function() return n < 3 end, function() return #t end,
                function() return t:upper() end, function() return math.floor(n) end, function() return n == __secret(5) end }) do
                out[#out + 1] = (pcall(f))
            end
            out[#out + 1] = issecretvalue(t .. "!")
            out[#out + 1] = issecretvalue(("%s!"):format(t))
            out[#out + 1] = tostring(n)
            return out
        end)()""")
        self.assertEqual(refused, ["number", "boolean", "string", True, True, False,
                                   False, False, False, False, False, False, True, True, "<secret>"])

    def test_secret_values_through_the_core(self):
        s = self.start()
        s.lua.execute(b"""local ns = ...
            local n, t = __secret(5), __secret("Bob")
            __core = { WuxianKit:Value(n) == nil, WuxianKit:Clean(t) == nil, type(ns.Text(t)), ns.Text(t) ~= nil,
                ns.WireSize({ a = n, b = t }) > 0, ns.State.IsSecret(n) }""", s.ns)
        self.assertEqual(self.get(s, "__core"), [True, True, "string", True, True, True])
        self.assertEqual(s.errors(), [])


if __name__ == "__main__":
    unittest.main()
