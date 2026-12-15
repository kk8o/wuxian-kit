"""Probes (Core/State/Probe.lua) under Lua 5.1 in the mock client: a cell as a read function and its wakes; one read a
frame however many wakes came (by: the first); no record for a value that did not change; events, timers and hooks
only while the path is wanted (hooks installed once, then gated); stale cells read on the spot while unwanted; S.KEEP
and S.NONE; a frame hooked once it is there; a family (window.*) written one batch per member, gone in one batch;
diff notes; p:Notes; p:Poke and p:Sync; the provider's own on and off chained; a hot reload, the extension off and on,
a loading screen, a reload of the UI."""
import unittest

from kitmock import Session, lupa, py

# an extension that provides the branch demo, the game it reads (game, the frames DemoA, DemoB), and how often each
# read ran (reads)
SETUP = rb"""
local ns = ...
S, Clock, NS, P = ns.State, ns.Clock, ns, ns.Probe
__events_known.DEMO_MOUSE_UP, __events_known.NODES = true, true      -- (the tests' own events: the client has them)
demo = WuxianKit:Extension("demo", { title = "Demo" })
reads, log, own = {}, {}, {}
game = { cursor = false, menu = false, n = 1, nodes = {}, x = 1, y = 2, hover = false }
SHAPE = {
	cursor = "table", menu = "table", num = "number", hover = { type = "table", settle = 0.15 }, nodes = "note",
	msg = "note", ["inbox.x"] = "number", ["inbox.y"] = "number",
	["w.*.open"] = "boolean", ["w.*.order"] = "number", ["w.*.tab"] = "number", ["w.*.state.*"] = "any",
}
function Spec()
	return { title = "Demo", doc = "a branch for the tests", shape = SHAPE,
		on = function(ext, sub) own[#own + 1] = "on:" .. sub if onHook then onHook(sub) end end,
		off = function(ext, sub, path, q, why) own[#own + 1] = "off:" .. sub .. ":" .. tostring(why) end }
end
SPEC = Spec()
p = demo:Provide("demo", SPEC)
function count(k) reads[k] = (reads[k] or 0) + 1 end
function ReadCursor()
	count("cursor")
	if game.cursor == "keep" then return S.KEEP end
	if not game.cursor then return S.NONE end
	return { type = game.cursor }
end
function ReadMenu()
	count("menu")
	return game.menu and { open = true } or nil
end
-- the windows: a frame's own fields say what it shows (tab, search); typing: its search is not read now
order = 0
names = { "DemoA", "DemoB", "bad-name", "<secret>w" }       -- (a name no segment, a secret one: left out)
function ReadWin(name, old)
	count("w:" .. name)
	local f = _G[name]
	if not f or not f:IsShown() then return S.NONE end
	local o = old and old.order
	if not o then
		order = order + 1
		o = order
	end
	return { open = true, order = o, tab = f.tab, ["state.search"] = f.typing and S.KEEP or f.search, bogus = 1 }
end
function Win(name)
	local f = CreateFrame("Frame", name)
	f:Hide()
	return f
end
DemoA, DemoB = Win("DemoA"), Win("DemoB")
_G["bad-name"] = Win("BadName")
DemoButton = CreateFrame("Button", "DemoButton")
function hear(prefix, opts)
	return S:On(prefix, function(rec, from)
		log[#log + 1] = { seq = rec.seq, path = rec.path, to = rec.to, gone = rec.gone, note = rec.note, by = rec.by,
			batch = rec.batch }
	end, opts)
end
function fails(fn, ...)
	local ok, err = pcall(fn, ...)
	return not ok and tostring(err) or false
end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class StateProbe(unittest.TestCase):
    def start(self, errors=0, s=None):
        if s is None:
            s = Session(self)
            s.login()
            s.run(1)
        s.lua.execute(SETUP, s.ns)
        s.run(0.1)                                         # (an extension defined after the login goes on a frame later)
        self.addCleanup(lambda: self.assertEqual(len(s.errors()), errors, s.errors()))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def take(self, s):
        """the records heard since the last look: (path under demo, value / 'gone' / the note, by)"""
        got = self.get(s, "log") or []
        self.do(s, "for i = #log, 1, -1 do log[i] = nil end")
        return [(r["path"][5:], "gone" if r.get("gone") else r.get("to", r.get("note")), r.get("by")) for r in got]

    def raw(self, s):
        got = self.get(s, "log") or []
        self.do(s, "for i = #log, 1, -1 do log[i] = nil end")
        return got

    def reads(self, s, key):
        return self.get(s, f"reads[{key!r}]") or 0

    def registered(self, s, event):
        return bool(self.get(s, f"P.frame.events[{event!r}]"))

    # ------------------------------------------------------------------------------------------------ one read a frame

    def test_wakes_in_one_frame_are_one_read(self):
        s = self.start()
        self.do(s, "p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED', hook = { 'DemoButton:OnClick' }, "
                   "func = { 'PickupItem' } } })")
        self.assertEqual(self.reads(s, "cursor"), 0)                    # unwanted: not read, nothing registered
        self.do(s, "PickupItem = function() end")                       # (a function made after the declaration)
        self.do(s, "tok = hear('demo.cursor')")
        self.assertEqual(self.take(s), [])                              # no cursor: nothing to write
        self.assertEqual(self.reads(s, "cursor"), 1)                    # the first want reads at once
        self.do(s, "game.cursor = 'item'")
        s.fire("CURSOR_CHANGED")
        self.do(s, "DemoButton:Click()")
        s.fire("CURSOR_CHANGED")
        self.do(s, "p:Poke('cursor', 'mine')")
        self.assertEqual(self.reads(s, "cursor"), 1)                    # only marked: read at the next frame
        s.frame()
        self.assertEqual(self.reads(s, "cursor"), 2)
        self.assertEqual(self.take(s), [("cursor", {"type": "item"}, "CURSOR_CHANGED")])     # by: the first
        s.frame()
        self.assertEqual(self.reads(s, "cursor"), 2)                    # nothing woke it since
        self.do(s, "DemoButton:Click()")
        self.do(s, "game.cursor = 'money'")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual(self.take(s), [("cursor", {"type": "money"}, "DemoButton:OnClick")])
        self.do(s, "PickupItem() game.cursor = false")                 # hooked at the start (it was there by then)
        s.frame()
        self.assertEqual(self.take(s), [("cursor", "gone", "PickupItem")])

    def test_an_unchanged_value_makes_no_record(self):
        s = self.start()
        self.do(s, "game.cursor = 'item' p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED' } }) "
                   "hear('demo.cursor')")
        self.assertEqual(self.take(s), [("cursor", {"type": "item"}, "seed")])
        n = self.get(s, "S.seq")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual(self.reads(s, "cursor"), 2)                    # read again ...
        self.assertEqual(self.take(s), [])                              # ... the same: nothing
        self.assertEqual(self.get(s, "S.seq"), n)

    def test_probes_of_one_frame_are_not_one_batch(self):
        s = self.start()
        self.do(s, "p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED' } }) "
                   "p:Probe('menu', { read = ReadMenu, wake = { 'CURSOR_CHANGED' } }) hear('demo')")
        self.do(s, "game.cursor, game.menu = 'item', true")
        s.fire("CURSOR_CHANGED")
        s.frame()
        got = self.raw(s)
        self.assertEqual([r["path"] for r in got], ["demo.cursor", "demo.menu"])         # in the order declared
        self.assertTrue(all(r.get("batch") is None for r in got))

    # ------------------------------------------------------------------------------------------------ on demand

    def test_events_timers_and_hooks_only_while_wanted(self):
        s = self.start()
        self.do(s, "p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED', hook = { 'DemoButton:OnClick' } } })"
                   " p:Probe('num', { read = function() count('num') return game.n end, wake = { every = 0.5 } })")
        self.assertFalse(self.registered(s, "CURSOR_CHANGED"))
        self.assertIsNone(self.get(s, "DemoButton.scripts.OnClick"))   # no hook before the first want
        clocks = self.get(s, "Clock:Count()")
        s.run(2)
        self.assertEqual(self.reads(s, "num"), 0)                       # no timer
        self.do(s, "a = hear('demo.cursor') b = hear('demo.num')")
        self.assertTrue(self.registered(s, "CURSOR_CHANGED"))
        self.assertIsNotNone(self.get(s, "DemoButton.scripts.OnClick"))
        self.assertEqual(self.get(s, "Clock:Count()"), clocks + 1)      # the beat
        self.assertEqual(self.reads(s, "num"), 1)                       # the seed
        s.run(1.1)
        self.assertEqual(self.reads(s, "num"), 3)                       # twice a second
        self.do(s, "game.n = 2")
        s.run(0.5)
        self.assertEqual(self.take(s)[-1], ("num", 2, "every"))
        # nobody wants them: unregistered, no timer, the hook stays and does nothing
        self.do(s, "S:Off(a) S:Off(b)")
        self.assertFalse(self.registered(s, "CURSOR_CHANGED"))
        self.assertEqual(self.get(s, "Clock:Count()"), clocks)
        before = self.reads(s, "num"), self.reads(s, "cursor")
        self.do(s, "DemoButton:Click()")
        s.fire("CURSOR_CHANGED")
        s.run(2)
        self.assertEqual((self.reads(s, "num"), self.reads(s, "cursor")), before)
        # wanted again: the same one hook, not a second
        self.do(s, "a = hear('demo.cursor')")
        self.assertEqual(self.get(s, "#P.hooks[DemoButton].OnClick"), 1)
        n = self.reads(s, "cursor")
        self.do(s, "DemoButton:Click()")
        s.frame()
        self.assertEqual(self.reads(s, "cursor"), n + 1)
        # a probe declared again at the same sub: still one hook on the frame, one listener
        self.do(s, "p:Probe('cursor', { read = ReadCursor, wake = { hook = { 'DemoButton:OnClick' } } })")
        self.do(s, "DemoButton:Click()")
        s.frame()
        self.assertEqual(self.reads(s, "cursor"), n + 3)               # its seed, and one read for the click
        self.assertFalse(self.registered(s, "CURSOR_CHANGED"))          # the old one's event went with it
        self.assertEqual(self.get(s, "#P.hooks[DemoButton].OnClick"), 1)
        self.assertEqual(self.get(s, "own"), ["on:cursor", "on:num", "off:cursor:unwanted", "off:num:unwanted",
                                              "on:cursor"])               # the spec's own on and off, as before

    def test_unwanted_cells_are_read_when_read(self):
        s = self.start()
        self.do(s, "game.cursor = 'item' p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED' } })")
        since = self.get(s, "S:Told()")
        self.assertEqual(self.get(s, "S:Get('demo.cursor')"), {"type": "item"})
        self.do(s, "game.cursor = 'spell'")
        self.assertEqual(self.get(s, "S:Get('demo.cursor.type')"), "spell")             # read on the spot, each time
        self.assertEqual(self.get(s, "(S:Snapshot('demo'))"), {"cursor": {"type": "spell"}})
        self.assertEqual(self.get(s, "select(2, S:Look('demo.cursor'))"), {"type": "spell"})
        self.do(s, "game.cursor = false")
        self.assertIsNone(self.get(s, "S:Get('demo.cursor')"))
        changes = self.get(s, f"S:Changes({since}, 'demo')")
        self.assertFalse(changes.get("items"))                          # not recorded ...
        self.assertGreater(changes["lost"], 0)                          # ... only counted
        self.assertEqual(self.get(s, "S.cells['demo.cursor'].staleBy"), "read")

    def test_keep_and_none(self):
        s = self.start()
        self.do(s, "game.cursor = 'item' p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED' } }) "
                   "tok = hear('demo.cursor')")
        self.take(s)
        self.do(s, "game.cursor = 'keep'")                              # this read does not count
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual(self.take(s), [])
        self.assertEqual(self.get(s, "S:Get('demo.cursor')"), {"type": "item"})
        self.do(s, "game.cursor = false")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual(self.take(s), [("cursor", "gone", "CURSOR_CHANGED")])
        self.assertIsNone(self.get(s, "S:Get('demo.cursor')"))
        # unwanted: KEEP keeps what the cell has
        self.do(s, "S:Off(tok) game.cursor = 'keep'")
        self.assertIsNone(self.get(s, "S:Get('demo.cursor')"))

    def test_a_frame_made_later_is_hooked_once_it_is_there(self):
        s = self.start()
        self.do(s, "p:Probe('menu', { read = ReadMenu, wake = { hook = { 'LateFrame:OnShow', 'LateFrame.Inner:OnHide' }, "
                   "func = { 'LateLib.Open' } } }) hear('demo.menu')")
        self.assertEqual(self.get(s, "(function() local n = 0 for _ in pairs(P.pending) do n = n + 1 end return n end)()"), 3)
        self.do(s, "LateFrame = CreateFrame('Frame', 'LateFrame') LateFrame:Hide() "
                   "LateFrame.Inner = CreateFrame('Frame', nil, LateFrame) LateLib = { Open = function() end }")
        self.do(s, "game.menu = true LateFrame:Show()")
        s.frame()
        self.assertEqual(self.take(s), [])                              # not hooked yet
        s.fire("ADDON_LOADED", "Blizzard_Late")                         # (its addon loaded: hooked now)
        self.assertEqual(self.get(s, "next(P.pending)"), None)
        s.frame()
        self.assertEqual(self.take(s), [])                              # (the menu read nothing new: open stays unknown)
        self.do(s, "LateFrame:Hide() LateFrame:Show()")
        s.frame()
        self.assertEqual(self.take(s), [("menu", {"open": True}, "LateFrame:OnShow")])
        self.do(s, "game.menu = false LateFrame.Inner:Hide()")
        s.frame()
        self.assertEqual(self.take(s), [("menu", "gone", "LateFrame.Inner:OnHide")])
        self.do(s, "game.menu = true LateLib.Open()")
        s.frame()
        self.assertEqual(self.take(s), [("menu", {"open": True}, "LateLib.Open")])

    # ------------------------------------------------------------------------------------------------ families

    WINDOWS = ("p:Probe('w.*', { list = function() return names end, read = ReadWin, "
               "wake = { 'DEMO_MOUSE_UP', hook = { '$:OnShow', '$:OnHide' }, every = 1 } })")

    def test_a_family_one_batch_a_member(self):
        s = self.start()
        self.do(s, self.WINDOWS)
        self.do(s, "hear('demo.w')")
        self.assertEqual(self.take(s), [])                              # none open
        self.assertIsNone(self.get(s, "S.cells['demo.w.bad-name.open']"))
        clocks = self.get(s, "Clock:Count()")                           # (no beat: no window open)
        self.do(s, "DemoA.tab, DemoA.search = 1, 'linen' DemoA:Show()")
        s.frame()
        got = self.raw(s)
        self.assertEqual([(r["path"], r["to"], r["by"]) for r in got],
                         [("demo.w.DemoA.open", True, "DemoA:OnShow"), ("demo.w.DemoA.order", 1, "DemoA:OnShow"),
                          ("demo.w.DemoA.state.search", "linen", "DemoA:OnShow"), ("demo.w.DemoA.tab", 1, "DemoA:OnShow")])
        self.assertEqual({r["batch"] for r in got}, {got[0]["seq"]})   # one batch
        self.assertEqual(self.get(s, "Clock:Count()"), clocks + 1)      # a window open: the beat runs
        # its choice changes with no event: the beat reads it; only what changed is written
        self.do(s, "DemoA.search = 'silk'")
        s.run(1.2)
        self.assertEqual(self.take(s), [("w.DemoA.state.search", "silk", "every")])
        # the player types: that field is kept as it is
        self.do(s, "DemoA.typing, DemoA.search, DemoA.tab = true, 'wo', 2")
        s.fire("DEMO_MOUSE_UP")
        s.frame()
        self.assertEqual(self.take(s), [("w.DemoA.tab", 2, "DEMO_MOUSE_UP")])
        self.do(s, "DemoA.typing = nil")
        s.fire("DEMO_MOUSE_UP")
        s.frame()
        self.assertEqual(self.take(s), [("w.DemoA.state.search", "wo", "DEMO_MOUSE_UP")])
        # another opens: its order is the next; the first's cells do not move
        self.do(s, "DemoB:Show()")
        s.frame()
        self.assertEqual(self.take(s), [("w.DemoB.open", True, "DemoB:OnShow"), ("w.DemoB.order", 2, "DemoB:OnShow")])
        # a field gone from its map: no value
        self.do(s, "DemoA.search = nil")
        s.fire("DEMO_MOUSE_UP")
        s.frame()
        self.assertEqual(self.take(s), [("w.DemoA.state.search", "gone", "DEMO_MOUSE_UP")])
        # closed: all its cells go, one batch
        self.do(s, "DemoA:Hide()")
        s.frame()
        got = self.raw(s)
        self.assertEqual([(r["path"], r.get("gone"), r["by"]) for r in got],
                         [("demo.w.DemoA.open", True, "DemoA:OnHide"), ("demo.w.DemoA.order", True, "DemoA:OnHide"),
                          ("demo.w.DemoA.tab", True, "DemoA:OnHide")])
        self.assertEqual({r["batch"] for r in got}, {got[0]["seq"]})
        self.do(s, "DemoB:Hide()")
        s.frame()
        self.take(s)
        self.assertEqual(self.get(s, "Clock:Count()"), clocks)          # none open: no beat
        self.do(s, "DemoA:Show()")                                      # opened anew: a new order
        s.frame()
        self.assertEqual(self.get(s, "S:Get('demo.w.DemoA.order')"), 3)
        self.take(s)
        # a member the list no longer names goes (one batch), and its hooks do nothing more
        self.do(s, "names = { 'DemoB' }")
        s.fire("DEMO_MOUSE_UP")
        s.frame()
        self.assertEqual(self.take(s), [("w.DemoA.open", "gone", "DEMO_MOUSE_UP"),
                                        ("w.DemoA.order", "gone", "DEMO_MOUSE_UP"), ("w.DemoA.tab", "gone", "DEMO_MOUSE_UP")])
        n = self.reads(s, "w:DemoA")
        self.do(s, "DemoA:Hide() DemoA:Show()")
        s.frame()
        self.assertEqual(self.reads(s, "w:DemoA"), n)
        # a member poked by its name: that one read alone
        self.do(s, "DemoB.tab = 4 DemoB:Show()")
        s.frame()
        self.take(s)
        nb = self.reads(s, "w:DemoB")
        self.do(s, "DemoB.tab = 5")
        self.assertTrue(self.get(s, "p:Poke('w.DemoB', 'mine')"))
        s.frame()
        self.assertEqual(self.take(s), [("w.DemoB.tab", 5, "mine")])
        self.assertEqual(self.reads(s, "w:DemoB"), nb + 1)

    def test_a_window_open_when_the_family_starts_and_at_addon_loaded(self):
        s = self.start()
        self.do(s, "DemoA:Show() " + self.WINDOWS)
        self.do(s, "hear('demo.w')")
        self.assertEqual(self.take(s), [("w.DemoA.open", True, "seed"), ("w.DemoA.order", 1, "seed")])
        # a name list() gives once an addon loaded: read at ADDON_LOADED
        self.do(s, "DemoC = Win('DemoC') DemoC:Show() names = { 'DemoA', 'DemoB', 'DemoC' }")
        s.fire("ADDON_LOADED", "Blizzard_C")
        s.frame()
        self.assertEqual(self.take(s), [("w.DemoC.open", True, "ADDON_LOADED"), ("w.DemoC.order", 2, "ADDON_LOADED")])
        self.do(s, "DemoC:Hide()")                                      # and hooked
        s.frame()
        self.assertEqual([x[2] for x in self.take(s)], ["DemoC:OnHide"] * 2)

    def test_a_family_at_rest(self):
        s = self.start()
        self.do(s, "DemoA.tab = 3 DemoA:Show() " + self.WINDOWS)
        # nothing was ever written: a cell stands for the family (stale), so a snapshot reads it all
        self.assertEqual(self.get(s, "(S:Snapshot('demo.w'))"), {"DemoA": {"open": True, "order": 1, "tab": 3}})
        self.assertFalse(self.registered(s, "DEMO_MOUSE_UP"))
        self.assertIsNone(self.get(s, "DemoA.scripts.OnShow"))         # no hook at rest
        # a window first opened at rest, read by its own path
        s.run(0.05)
        self.do(s, "DemoB:Show()")
        self.assertTrue(self.get(s, "S:Get('demo.w.DemoB.open')"))
        self.assertEqual(self.get(s, "S:Get('demo.w.DemoB.order')"), 2)
        # once a frame: a snapshot reads the family once for all its cells
        s.run(0.05)
        n = self.reads(s, "w:DemoA")
        self.assertEqual(set(self.get(s, "(S:Snapshot('demo'))")["w"]), {"DemoA", "DemoB"})
        self.assertEqual(self.reads(s, "w:DemoA"), n + 1)
        s.run(0.05)
        self.do(s, "DemoA:Hide()")
        self.assertEqual(set(self.get(s, "(S:Snapshot('demo.w'))")), {"DemoB"})
        # wanted: the cells are current, the stale marks gone
        s.run(0.05)
        self.do(s, "hear('demo.w.DemoB')")                             # (a member's path wants the family)
        self.assertTrue(self.registered(s, "DEMO_MOUSE_UP"))
        self.assertFalse(any(self.get(s, f"S.cells[{c!r}].stale") for c in ("demo.w.DemoB.open", "demo.w.DemoA.open")))
        self.do(s, "DemoB.tab = 7")
        s.fire("DEMO_MOUSE_UP")
        s.frame()
        self.assertEqual(self.take(s), [("w.DemoB.tab", 7, "DEMO_MOUSE_UP")])

    def test_the_own_on_reading_the_branch_before_its_probe_starts(self):
        # the provider's own on runs as the count of what is wanted is up and before its probes start: a cell of
        # a resting probe it reads (a snapshot) is wanted then, so its read stales it again, which refreshes it at once.
        # Read once, no loop (it overflowed the C stack); the probe starts right after and reads anew
        s = self.start()
        self.do(s, "DemoA.tab = 3 DemoA:Show() game.cursor = 'item' " + self.WINDOWS +
                   " p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED' } })")
        self.assertEqual(self.get(s, "(S:Snapshot('demo'))"), {"w": {"DemoA": {"open": True, "order": 1, "tab": 3}},
                                                                "cursor": {"type": "item"}})
        s.run(0.05)
        self.do(s, "seen = {} onHook = function(sub) seen[#seen + 1] = S:Snapshot('demo') end")
        self.do(s, "hear('demo.w.DemoA') hear('demo.cursor')")
        self.assertEqual(self.get(s, "seen[1].w"), {"DemoA": {"open": True, "order": 1, "tab": 3}})
        self.assertEqual(self.get(s, "seen[2].cursor"), {"type": "item"})
        self.assertTrue(self.get(s, "P.Lookup(p, 'w.DemoA').live and P.Lookup(p, 'cursor').live"))
        self.do(s, "DemoA.tab = 4")
        s.fire("DEMO_MOUSE_UP")
        s.frame()
        self.assertEqual(self.take(s), [("w.DemoA.tab", 4, "DEMO_MOUSE_UP")])

    def test_a_map_of_one_probe_is_one_batch(self):
        s = self.start()
        self.do(s, "p:Probe('inbox', { read = function() count('inbox') return { x = game.x, y = game.y } end, "
                   "wake = { 'MAIL_INBOX_UPDATE' } })")
        self.assertEqual(self.get(s, "(S:Snapshot('demo.inbox'))"), {"x": 1, "y": 2})     # at rest: read through its anchor
        self.do(s, "hear('demo.inbox')")
        self.do(s, "game.x, game.y = 5, 6")
        s.fire("MAIL_INBOX_UPDATE")
        s.frame()
        got = self.raw(s)
        self.assertEqual([(r["path"], r["to"]) for r in got], [("demo.inbox.x", 5), ("demo.inbox.y", 6)])
        self.assertEqual(got[0]["batch"], got[1]["batch"])

    # ------------------------------------------------------------------------------------------------ notes

    def test_diff_notes(self):
        s = self.start()
        self.do(s, """p:Probe('nodes', { read = function() count('nodes') local t = {} for i, v in ipairs(game.nodes) do t[i] = v end return t end,
            wake = { 'NODES' }, diff = function(old, new)
                local added = {}
                local had = {}
                for _, v in ipairs(old or {}) do had[v] = true end
                for _, v in ipairs(new) do if not had[v] then added[#added + 1] = v end end
                if #added == 0 then return nil end
                return { added = added }
            end })""")
        self.do(s, "game.nodes = { 'a' } hear('demo.nodes')")
        self.assertEqual(self.take(s), [("nodes", {"added": ["a"]}, "seed")])      # from nothing
        self.do(s, "game.nodes = { 'a', 'b' }")
        s.fire("NODES")
        s.frame()
        self.assertEqual(self.take(s), [("nodes", {"added": ["b"]}, "NODES")])
        s.fire("NODES")
        s.frame()
        self.assertEqual(self.take(s), [])                              # diff said nothing
        self.assertIsNone(self.get(s, "S.cells['demo.nodes'].v"))       # a note cell holds no value

    def test_notes(self):
        s = self.start()
        self.do(s, "p:Notes('msg', { 'UI_ERROR_MESSAGE', hook = { 'DemoButton:OnClick' } }, function(by, a, b) "
                   "count('msg') if a == 'quiet' then return nil end return { by = by, text = type(b) == 'string' and b or nil } end)")
        s.fire("UI_ERROR_MESSAGE", 50, "Not yet")
        self.assertFalse(self.registered(s, "UI_ERROR_MESSAGE"))
        self.assertEqual(self.reads(s, "msg"), 0)                       # unwanted: not made
        self.do(s, "tok = hear('demo.msg')")
        s.fire("UI_ERROR_MESSAGE", 50, "Not yet")                      # at once, no frame between
        self.assertEqual(self.take(s), [("msg", {"by": "UI_ERROR_MESSAGE", "text": "Not yet"}, "UI_ERROR_MESSAGE")])
        s.fire("UI_ERROR_MESSAGE", "quiet")
        self.assertEqual(self.take(s), [])                              # make said none
        self.do(s, "DemoButton:Click()")
        self.assertEqual(self.take(s), [("msg", {"by": "DemoButton:OnClick", "text": "LeftButton"},      # (frame, button)
                                         "DemoButton:OnClick")])
        self.assertTrue(self.get(s, "p:Poke('msg', 'mine', 1, 'poked')"))
        self.assertEqual(self.take(s), [("msg", {"by": "mine", "text": "poked"}, "mine")])
        self.do(s, "S:Off(tok)")
        self.assertFalse(self.get(s, "p:Poke('msg', 'mine')"))
        self.assertFalse(self.registered(s, "UI_ERROR_MESSAGE"))

    # ------------------------------------------------------------------------------------------------ poke, sync

    def test_poke_and_sync(self):
        s = self.start()
        self.do(s, "p:Probe('menu', { read = ReadMenu, wake = { hook = { 'DemoButton:OnClick' } } })")
        self.assertFalse(self.get(s, "p:Poke('menu', 'Menu.OpenMenu')"))          # unwanted: nothing to do
        self.assertFalse(self.get(s, "p:Probing('menu')"))
        self.do(s, "hear('demo.menu')")
        self.assertTrue(self.get(s, "p:Probing('menu')"))
        self.do(s, "game.menu = true")
        self.assertTrue(self.get(s, "p:Poke('menu', 'Menu.OpenMenu')"))
        s.frame()
        self.assertEqual(self.take(s), [("menu", {"open": True}, "Menu.OpenMenu")])
        # read now: a wake waiting for the frame lends its by, and is done
        self.do(s, "game.menu = false DemoButton:Click()")
        n = self.reads(s, "menu")
        self.assertTrue(self.get(s, "p:Sync('menu', 'guide.state')"))
        self.assertEqual(self.take(s), [("menu", "gone", "DemoButton:OnClick")])
        s.frame()
        self.assertEqual(self.reads(s, "menu"), n + 1)
        self.do(s, "game.menu = true")
        self.get(s, "p:Sync('menu', 'guide.state')")
        self.assertEqual(self.take(s), [("menu", {"open": True}, "guide.state")])
        for call in ("p:Poke('nothing')", "p:Sync('nothing')", "p:Sync('msg')"):
            self.assertIn("is no probe's of the branch demo", self.get(s, f"fails(function() {call} end)"), call)

    # ------------------------------------------------------------------------------------------------ declaring

    def test_what_a_probe_takes(self):
        s = self.start()
        for call, word in (
                ("p:Probe('cursor', { read = ReadCursor, settle = 0.1 })", "settle and same are the shape's"),
                ("p:Probe('cursor', { read = ReadCursor, list = function() end })", "list() goes with a family"),
                ("p:Probe('w.*', { read = ReadWin })", "list() goes with a family"),
                ("p:Probe('nodes', { read = ReadCursor })", "is a note cell: diff(old, new)"),
                ("p:Probe('cursor', { read = ReadCursor, diff = function() end })", "diff goes with a note cell"),
                ("p:Probe('cursor', { read = ReadCursor, wake = { 'not an event' } })", "is no event's name"),
                ("p:Probe('cursor', { read = ReadCursor, wake = { hook = { '$:OnShow' } } })", "$ stands for a family's member"),
                ("p:Probe('cursor', { read = ReadCursor, wake = { hook = { 'NoScript' } } })", "is no \"Frame:Script\""),
                ("p:Probe('cursor', { read = ReadCursor, wake = { func = { 'a:b' } } })", "is no \"Name\" or \"Table.method\""),
                ("p:Probe('cursor', { read = ReadCursor, wake = { soon = 1 } })", "soon is not known"),
                ("p:Probe('cursor', { read = ReadCursor, wake = { every = 0 } })", "every is seconds above 0"),
                ("p:Probe('nothing', { read = ReadCursor })", "names no cell of the branch's shape, nor any below it"),
                ("p:Probe('w.*.*', { read = ReadWin, list = function() end })", "a family has one *"),
                ("p:Probe('cursor', {})", "the spec has read()"),
                ("p:Notes('cursor', {}, function() end)", "is no note cell (declared table)"),
                ("p:Notes('msg', { every = 1 }, function() end)", "notes have nothing to read on a beat")):
            err = self.get(s, f"fails(function() {call} end)")
            self.assertTrue(err and word in err, f"{call}: {err}")
        self.assertEqual(self.get(s, "P.of[p] and #P.of[p].list or 0"), 0)          # nothing of them was declared
        self.do(s, "p:Probe('cursor', { read = ReadCursor }) p:Probe('cursor', nil)")
        self.assertEqual(self.get(s, "#P.of[p].list"), 0)               # taken back

    def test_settle_is_the_shapes(self):
        s = self.start()
        self.do(s, "p:Probe('hover', { read = function() return game.hover and { path = game.hover } or nil end, "
                   "wake = { every = 0.05 } }) hear('demo.hover')")
        for path in ("A", "B", "C"):                                    # swept across: none stays 0.15 s
            self.do(s, f"game.hover = {path!r}")
            s.run(0.1)
        self.assertEqual(self.take(s), [])
        s.run(0.3)
        self.assertEqual(self.take(s), [("hover", {"path": "C"}, "every")])

    # ------------------------------------------------------------------------------------------------ the branch's life

    def test_a_hot_reload(self):
        s = self.start()
        self.do(s, "game.cursor = 'item' p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED', "
                   "hook = { 'DemoButton:OnClick' } } }) tok = hear('demo.cursor')")
        self.take(s)
        # the file runs again: the branch provided anew, the probe declared anew with its new read
        self.do(s, "old = P.of[p].at.cursor SPEC = Spec() demo:Provide('demo', SPEC) "
                   "p:Probe('cursor', { read = function() count('new') return { type = 'new' } end, "
                   "wake = { 'CURSOR_CHANGED', hook = { 'DemoButton:OnClick' } } })")
        self.assertEqual(self.take(s), [("cursor", "gone", "reload"), ("cursor", {"type": "new"}, "seed")])
        self.assertTrue(self.get(s, "old.dead"))
        n = self.reads(s, "cursor")
        self.do(s, "DemoButton:Click()")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual(self.reads(s, "cursor"), n)                    # the old run reads nothing more
        self.assertEqual(self.reads(s, "new"), 2)                       # the new: its seed, and one read for both
        self.assertEqual(self.get(s, "#P.hooks[DemoButton].OnClick"), 1)
        self.assertEqual(self.get(s, "P.counts.CURSOR_CHANGED"), 1)
        # reloaded at rest: the old one is found dead when the new one is declared
        self.do(s, "S:Off(tok) SPEC = Spec() demo:Provide('demo', SPEC)")
        self.do(s, "p:Probe('menu', { read = ReadMenu })")
        self.assertEqual(self.get(s, "#P.of[p].list"), 1)
        # taken back: its probes die with it
        self.do(s, "hear('demo.menu') old = P.of[p].at.menu demo:Provide('demo', nil)")
        self.assertTrue(self.get(s, "old.dead"))

    def test_the_extension_off_and_on(self):
        s = self.start()
        self.do(s, "game.cursor = 'item' p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED' } }) "
                   "p:Probe('menu', { read = ReadMenu, wake = { 'CURSOR_CHANGED' } }) hear('demo.cursor')")
        self.take(s)
        self.do(s, "NS.Disable(demo)")
        self.assertEqual(self.take(s), [("cursor", "gone", "off")])
        self.assertFalse(self.registered(s, "CURSOR_CHANGED"))
        self.do(s, "game.cursor = 'money'")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual(self.take(s), [])
        self.assertIsNone(self.get(s, "S:Get('demo.menu')"))           # off: nothing, nothing read
        self.assertEqual(self.reads(s, "menu"), 0)
        self.do(s, "game.menu = true")
        self.do(s, "NS.Enable(demo)")
        self.assertEqual(self.take(s), [("cursor", {"type": "money"}, "seed")])        # read anew
        self.assertTrue(self.registered(s, "CURSOR_CHANGED"))
        self.assertEqual(self.get(s, "S:Get('demo.menu')"), {"open": True})            # unwanted: stale again, read
        self.do(s, "game.cursor = false")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual(self.take(s), [("cursor", "gone", "CURSOR_CHANGED")])

    def test_a_loading_screen(self):
        s = self.start()
        self.do(s, "p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED' } }) "
                   "p:Probe('num', { read = function() count('num') return game.n end, wake = { every = 0.5 } }) "
                   "hear('demo.cursor') hear('demo.num')")
        self.take(s)
        s.fire("PLAYER_LEAVING_WORLD")
        self.do(s, "game.cursor, game.n = 'item', 2")
        s.fire("CURSOR_CHANGED")
        n = self.reads(s, "num")
        s.run(3)
        self.assertEqual(self.take(s), [])                              # the clock stands still: nothing read
        self.assertEqual(self.reads(s, "num"), n)
        s.fire("PLAYER_ENTERING_WORLD")
        s.frame()
        self.assertEqual(self.take(s), [("cursor", {"type": "item"}, "CURSOR_CHANGED"),       # what woke meanwhile
                                        ("num", 2, "seed")])                                   # every probe that runs,
        # read anew by "seed" as at its start (after a loading screen nothing moved just now)

    def test_a_reload_of_the_ui(self):
        s = self.start()
        self.do(s, "game.cursor = 'item' p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED' } }) "
                   "hear('demo.cursor')")
        epoch = self.get(s, "S.epoch")
        s2 = s.reload()
        s2.login()
        s2.run(1)
        self.start(s=s2)
        self.do(s2, "game.cursor = 'spell' p:Probe('cursor', { read = ReadCursor, wake = { 'CURSOR_CHANGED' } }) "
                    "hear('demo.cursor')")
        got = self.raw(s2)
        self.assertEqual([(r["to"], r["by"]) for r in got], [({"type": "spell"}, "seed")])
        self.assertNotEqual(self.get(s2, "S.epoch"), epoch)


if __name__ == "__main__":
    unittest.main()
