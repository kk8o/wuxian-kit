"""界面跟踪 as a machine (K4c's N, work/behavior/k4c.md section 2): the watching of 界面指引 is the machine guide.watch,
one run a stretch of watching. Under Lua 5.1 in the mock client: an agent's lease ends on time (and is lengthened),
holders come and go (pub.holders), the option and its tick, a loading screen stops its timers, a mouse press is read
by the machine's own timers (no C_Timer), the note ui.nodes it pokes, the guide off, a hot reload."""
import unittest

from kitmock import KIT_DIR, Session, lupa, py

# a registered panel with a button, and another window
SETUP = rb"""
UIParent:SetSize(1024, 768)
UIPanelWindows = { TestPanel = {} }
function place(f, l, b, w, h) f.__rect = { l, b, w, h } return f end
TestPanel = place(CreateFrame("Frame", "TestPanel", UIParent), 100, 200, 400, 300)
TestPanel:EnableMouse(true)
local ok = place(CreateFrame("Button", "TestPanelOK", TestPanel), 120, 220, 80, 22)
ok:SetText("OK")
Other = place(CreateFrame("Frame", "OtherWindow", UIParent), 600, 300, 200, 200)
Other:EnableMouse(true)
Other:Hide()
"""

HELPERS = rb"""
local ns = ...
S, NS, M = ns.State, ns, ns.Machines
log = {}
function hear(prefix)
	return S:On(prefix, function(rec)
		log[#log + 1] = { path = rec.path, to = rec.to, gone = rec.gone, note = rec.note, by = rec.by, t = rec.t }
	end)
end
function status() return M.Get("guide.watch"):Status() end
function pub(key) return S:Get("sm.guide.watch.pub." .. key) end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Watch(unittest.TestCase):
    def start(self):
        s = Session(self)
        s.lua.execute(SETUP)
        s.lua.execute(HELPERS, s.ns)
        s.login()
        s.run(1)
        self.do(s, "hear('sm.guide.watch')")
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def call(self, s, cap, args="{}"):
        s.lua.execute(f"__answer = WuxianKit:Call({cap!r}, {args})".encode())
        return py(s.g("__answer"))

    def take(self, s):
        got = self.get(s, "log") or []
        self.do(s, "for i = #log, 1, -1 do log[i] = nil end")
        return got

    def status(self, s):
        st = self.get(s, "status()") or {}
        return {k: st.get(k) for k in ("run", "phase", "state", "reason", "detail")}

    def on(self, s):
        return self.get(s, "WuxianKit.UITree.watch.on")

    def option(self, s, name, value):
        self.do(s, f"NS.SetOption(WuxianKit:Extension('guide'), {name!r}, {str(value).lower()})")

    # ------------------------------------------------------------------------------------------------ the lease

    def test_a_lease_ends_on_time(self):
        s = self.start()
        self.assertIsNone(self.get(s, "status()"))                                  # nobody asked: no run yet
        self.option(s, "poll", 2)                                                   # (ticks far apart)
        t0 = s.now()
        self.call(s, "guide.tree", "{ watch = 5, brief = true }")
        self.assertEqual(self.status(s), {"run": 1, "phase": "running", "state": "watching.idle", "reason": None,
                                          "detail": None})
        self.assertTrue(self.on(s))
        got = self.take(s)
        self.assertEqual({r["by"] for r in got}, {"lease"})                         # started by the lease, one batch
        self.assertEqual(self.get(s, "pub('holders')"), ["lease"])
        self.assertAlmostEqual(self.get(s, "pub('lease')"), t0 + 5, places=6)
        # lengthened 3 seconds in: pub.lease moves, the run goes on past the first end
        s.run(3)
        self.call(s, "guide.tree", "{ watch = 5, brief = true }")
        self.assertAlmostEqual(self.get(s, "pub('lease')"), t0 + 8, places=6)
        self.assertEqual([(r["path"], r["by"]) for r in self.take(s)], [("sm.guide.watch.pub.lease", "renew")])
        s.run(4.9)
        self.assertEqual(self.status(s)["phase"], "running")
        # it runs out: the run ends at that moment (within a frame), not at the next tick
        s.run(0.15)
        self.assertEqual(self.status(s), {"run": 1, "phase": "done", "state": "watching.idle", "reason": "done",
                                          "detail": "lease"})
        self.assertFalse(self.on(s))
        end = [r for r in self.take(s) if r["path"] == "sm.guide.watch.end"]
        self.assertEqual(end[-1]["to"], {"reason": "done", "detail": "lease"})
        self.assertGreaterEqual(end[-1]["t"], t0 + 8 - 1e-6)
        self.assertLessEqual(end[-1]["t"], t0 + 8 + 0.05 + 1e-6)
        self.assertIsNone(self.get(s, "WuxianKit.UITree.watch.lease"))

    def test_a_lease_out_with_a_holder_left(self):
        s = self.start()
        self.call(s, "guide.tree", "{ watch = 2, brief = true }")
        self.do(s, "WuxianKit.UITree:Hold('inspector', true)")
        self.assertEqual(self.get(s, "pub('holders')"), ["inspector", "lease"])
        s.run(2.1)
        # the lease ran out, the inspector still holds: the same run, the lease gone from what it publishes
        self.assertEqual(self.status(s)["run"], 1)
        self.assertEqual(self.status(s)["phase"], "running")
        self.assertEqual((self.get(s, "pub('holders')"), self.get(s, "pub('lease')")), (["inspector"], None))
        self.assertIsNone(self.get(s, "WuxianKit.UITree.watch.lease"))

    # ------------------------------------------------------------------------------------------------ holders

    def test_holders_come_and_go(self):
        s = self.start()
        T = "WuxianKit.UITree"
        self.do(s, f"{T}:Hold('mirror', true)")
        self.assertEqual(self.status(s)["phase"], "running")
        self.assertEqual({r["by"] for r in self.take(s)}, {"mirror"})               # the run's cause
        self.do(s, f"{T}:Hold('inspector', true)")
        self.option(s, "watch", True)
        self.assertEqual(self.get(s, "pub('holders')"), ["option", "inspector", "mirror"])
        self.do(s, f"{T}:Hold('mirror', false)")
        self.assertEqual(self.get(s, "pub('holders')"), ["option", "inspector"])
        self.option(s, "watch", False)
        self.assertEqual(self.get(s, "pub('holders')"), ["inspector"])
        self.assertEqual(self.status(s)["run"], 1)                                  # all of it one run
        self.take(s)
        self.do(s, f"{T}:Hold('inspector', false)")                                # the last one lets go
        self.assertEqual(self.status(s), {"run": 1, "phase": "done", "state": "watching.idle", "reason": "done",
                                          "detail": "released"})
        self.assertFalse(self.on(s))
        self.assertEqual([r.get("to") for r in self.take(s) if r["path"] == "sm.guide.watch.end"],
                         [{"reason": "done", "detail": "released"}])
        # held again: the next run, what the one before published gone
        self.do(s, f"{T}:Hold('inspector', true)")
        self.assertEqual((self.status(s)["run"], self.get(s, "pub('holders')")), (2, ["inspector"]))

    # ------------------------------------------------------------------------------------------------ the option

    def test_the_option_and_its_tick(self):
        s = self.start()
        self.option(s, "watch", True)
        self.assertEqual(self.status(s)["phase"], "running")
        self.assertEqual({r["by"] for r in self.take(s)}, {"option"})
        self.assertEqual(self.get(s, "M.Get('guide.watch').states.watching.timers[1].seconds"), 0.3)
        # another tick: the machine defined anew (the run ends, reason replaced), a run started again
        self.option(s, "poll", 1)
        self.assertEqual(self.get(s, "M.Get('guide.watch').states.watching.timers[1].seconds"), 1)
        self.assertEqual(self.status(s)["run"], 2)
        got = self.take(s)
        self.assertIn({"reason": "replaced"}, [r.get("to") for r in got if r["path"] == "sm.guide.watch.end"])
        self.assertTrue(self.on(s))
        # a change is seen at the next tick, and told half a second after: two ticks of a second
        self.do(s, "TestPanelOK:SetText('Go')")
        s.run(0.9)
        self.assertEqual(self.get(s, "WuxianKit.UITree:Changes(0, { 'nodes' })")["items"], {})
        s.run(1.2)
        items = self.get(s, "WuxianKit.UITree:Changes(0, { 'nodes' })")["items"]
        self.assertEqual([(i["window"], i["changed"]) for i in items], [("TestPanel", 1)])
        # off: the run ends, its detail the option
        self.option(s, "watch", False)
        self.assertEqual((self.status(s)["phase"], self.status(s)["detail"]), ("done", "option"))
        self.assertFalse(self.on(s))
        # the machine is listed as any (no start capability: the player's and the agent's wants start it)
        self.assertIsNone(self.get(s, "WuxianKit:Capability('guide.watch.start')"))

    def test_the_note_nodes(self):
        s = self.start()
        self.do(s, "hear('ui.nodes')")
        self.call(s, "guide.tree", "{ watch = 30, brief = true }")
        self.do(s, "TestPanelOK:SetText('Go')")
        s.run(1)
        notes = [r for r in self.take(s) if r["path"] == "ui.nodes"]
        self.assertEqual([(r["note"], r["by"]) for r in notes],
                         [({"window": "TestPanel", "added": 0, "removed": 0, "changed": 1}, "tick")])
        items = self.get(s, "WuxianKit.UITree:Changes(0, { 'nodes' })")["items"]
        self.assertEqual([{k: i[k] for k in ("slot", "window", "added", "removed", "changed")} for i in items],
                         [{"slot": "nodes", "window": "TestPanel", "added": 0, "removed": 0, "changed": 1}])
        self.assertEqual(self.get(s, "WuxianKit.UITree.watch.marks[TestPanel]"), items[0]["seq"])
        # T:Note('nodes') by hand: one item (the view's own note, no by), not two
        self.do(s, "WuxianKit.UITree:Note('nodes', { window = 'TestPanel', added = 1, removed = 0, changed = 0 })")
        items = self.get(s, "WuxianKit.UITree:Changes(0, { 'nodes' })")["items"]
        self.assertEqual(len(items), 2)
        self.assertEqual([r.get("by") for r in self.take(s) if r["path"] == "ui.nodes"], [None])

    # ------------------------------------------------------------------------------------------------ the clock

    def test_a_loading_screen_stops_its_timers(self):
        s = self.start()
        t0 = s.now()
        self.call(s, "guide.tree", "{ watch = 2, brief = true }")
        self.do(s, "TestPanelOK:SetText('Go')")
        s.fire("LOADING_SCREEN_ENABLED")
        s.run(5)
        # no tick while it is up: nothing read, nothing told; the lease is past by the game's time, the run goes on
        self.assertEqual(self.get(s, "WuxianKit.UITree:Changes(0, { 'nodes' })")["items"], {})
        self.assertEqual(self.status(s)["phase"], "running")
        self.assertGreater(s.now(), t0 + 2)
        s.fire("LOADING_SCREEN_DISABLED")
        # back: the clock goes on where it stood, the lease's timer with it (two seconds of the clock after its start)
        s.run(1.9)
        self.assertEqual(self.status(s)["phase"], "running")
        s.run(0.15)
        self.assertEqual((self.status(s)["phase"], self.status(s)["detail"]), ("done", "lease"))

    def test_a_tick_waits_for_the_loading_screen(self):
        s = self.start()
        self.option(s, "watch", True)
        self.do(s, "TestPanelOK:SetText('Go')")
        s.fire("LOADING_SCREEN_ENABLED")
        s.run(3)
        self.assertEqual(self.get(s, "WuxianKit.UITree:Changes(0, { 'nodes' })")["items"], {})
        s.fire("LOADING_SCREEN_DISABLED")
        s.run(1)
        items = self.get(s, "WuxianKit.UITree:Changes(0, { 'nodes' })")["items"]
        self.assertEqual([(i["window"], i["changed"]) for i in items], [("TestPanel", 1)])

    # ------------------------------------------------------------------------------------------------ the mouse

    def test_a_press_is_read_by_the_machines_timers(self):
        s = self.start()
        self.option(s, "watch", True)
        self.take(s)
        # from now on every C_Timer the client is asked for is counted
        self.do(s, "__ct = 0 local a, n = C_Timer.After, C_Timer.NewTicker "
                   "C_Timer.After = function(...) __ct = __ct + 1 return a(...) end "
                   "C_Timer.NewTicker = function(...) __ct = __ct + 1 return n(...) end")
        self.do(s, "__foci = { TestPanelOK }")
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        self.assertEqual(self.status(s)["state"], "watching.look")
        self.assertEqual(self.get(s, "WuxianKit.UITree.watch.ops"), 1)
        self.assertEqual(self.get(s, "WuxianKit.UITree.watch.clicked.text"), "OK")
        self.do(s, "TestPanelOK:SetText('Go') __foci = {}")
        s.fire("GLOBAL_MOUSE_UP", "LeftButton")
        s.run(0.1)                                                                  # the press and the release read
        self.assertEqual(self.get(s, "WuxianKit.UITree.watch.views[TestPanel].changed[1].text"), "Go")
        self.assertEqual(self.status(s)["state"], "watching.look")
        s.run(0.55)                                                                 # settled: idle again
        self.assertEqual(self.status(s)["state"], "watching.idle")
        # a press while it looks enters it again: its timers start again
        self.do(s, "__foci = { TestPanelOK }")
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        s.run(0.5)
        s.fire("GLOBAL_MOUSE_UP", "LeftButton")
        s.run(0.5)
        self.assertEqual(self.status(s)["state"], "watching.look")
        s.run(0.15)
        self.assertEqual(self.status(s)["state"], "watching.idle")
        self.assertEqual(self.get(s, "__ct"), 0)                                   # not one C_Timer
        self.assertEqual(self.get(s, "WuxianKit.UITree.watch.ops"), 2)
        # what goes on the tree for the presses: the state only (no count of them)
        got = self.take(s)
        self.assertEqual({r["path"] for r in got}, {"sm.guide.watch.state"})
        self.assertEqual([r["to"] for r in got], ["watching.look", "watching.idle", "watching.look", "watching.idle"])
        self.assertIsNone(self.get(s, "pub('ops')"))

    # ------------------------------------------------------------------------------------------------ off, reload

    def test_the_guide_off(self):
        s = self.start()
        self.option(s, "watch", True)
        self.call(s, "guide.tree", "{ watch = 30, brief = true }")
        self.do(s, "NS.Disable(NS.extensions.guide)")
        self.assertEqual(self.status(s), {"run": 1, "phase": "cancelled", "state": "watching.idle",
                                          "reason": "cancelled", "detail": "extension"})
        self.assertFalse(self.on(s))
        self.assertIsNone(self.get(s, "S:Get('sm.guide.watch.run')"))               # its cells gone
        self.assertIsNone(self.get(s, "WuxianKit.UITree.watch.lease"))
        s.run(31)                                                                   # nothing of it runs on
        self.assertFalse(self.on(s))
        self.do(s, "NS.Enable(NS.extensions.guide)")                            # on again: nobody wants it
        self.assertFalse(self.on(s))
        self.do(s, "WuxianKit.UITree:Hold('inspector', true)")
        self.assertEqual((self.status(s)["run"], self.status(s)["phase"]), (2, "running"))   # counted on

    def test_a_hot_reload(self):
        s = self.start()
        self.option(s, "watch", True)
        self.do(s, "WuxianKit.UITree:Hold('inspector', true) old = WuxianKit.UITree.watch __foci = { TestPanelOK }")
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        s.run(1)
        self.take(s)
        load = s.g("__load")
        for name in ("Guide.lua", "Tree.lua", "State.lua", "Changes.lua", "Adapters.lua", "Debug.lua", "Dom.lua",
                     "Debugger.lua"):
            path = KIT_DIR / "Extensions" / "Guide" / name
            fn, err = load(path.read_bytes(), f"@WuxianKit/Extensions/Guide/{name}".encode())
            self.assertIsNone(err)
            fn(b"WuxianKit", s.ns)
        got = self.take(s)
        ends = [(r["to"], r["by"]) for r in got if r["path"] == "sm.guide.watch.end" and r.get("to")]
        self.assertEqual(ends, [({"reason": "replaced"}, "reload")])                # the run of the file before
        self.assertEqual(self.status(s), {"run": 2, "phase": "running", "state": "watching.idle", "reason": None,
                                          "detail": None})
        self.assertEqual([r["by"] for r in got if r["path"] == "sm.guide.watch.run"], ["option"])
        self.assertEqual(self.get(s, "pub('holders')"), ["option", "inspector"])    # as things are
        self.assertTrue(self.get(s, "WuxianKit.UITree.watch ~= old and WuxianKit.UITree.watch.on and not old.on"))
        # a press: the new file's watching hears it, once
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        s.run(1)
        self.assertEqual((self.get(s, "WuxianKit.UITree.watch.ops"), self.get(s, "old.ops")), (2, 1))
        self.assertEqual(self.get(s, "WuxianKit.UITree.watch.clicked.text"), "OK")


if __name__ == "__main__":
    unittest.main()
