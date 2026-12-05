"""The state tree (Core/State/Tree.lua) under Lua 5.1 in the mock client: providers and who owns a branch, cells and
their handles, when a write is a change, no value (S.NONE) and secret values, cells that settle, signals and their
ticks, the numbered record (batches, the ring, what is lost), recording only what is wanted and the providers' on and
off, writes that are at once while the telling is queued, the cells' lists of subscribers, an extension going off and
a hot reload, reading (into a table, snapshots, readers) and what the parts built on the tree look up."""
import unittest

from kitmock import Session, lupa, py

# an extension that provides the branch demo; hooks: what its on and off were called with; log: what hear() heard
SETUP = rb"""
local ns = ...
S, Clock, NS = ns.State, ns.Clock, ns
demo = WuxianKit:Extension("demo", { title = "Demo" })
x = WuxianKit:Extension("x", { title = "X" })             -- another, for the branches the tests make and take back
hooks, log = {}, {}
SHAPE = {
	n = "number", s = "string", b = "boolean", t = "table", any = "any", msg = "note",
	["w.*.open"] = "boolean", ["w.*.state.*"] = "table", ["w.Mail.open"] = "boolean",
	hover = { type = "table", settle = 0.15 }, shallow = { type = "table", depth = 1 },
}
SPEC = {
	title = "Demo", doc = "a branch for the tests", shape = SHAPE,
	on = function(ext, sub, path) hooks[#hooks + 1] = "on:" .. sub .. ":" .. path end,
	off = function(ext, sub, path) hooks[#hooks + 1] = "off:" .. sub .. ":" .. path end,
}
p = demo:Provide("demo", SPEC)
function hear(prefix, opts, into)
	into = into or log
	return S:On(prefix, function(rec, from)
		into[#into + 1] = { seq = rec.seq, path = rec.path, to = rec.to, gone = rec.gone, note = rec.note, by = rec.by,
			cause = rec.cause, batch = rec.batch, from = from }
	end, opts)
end
function fails(fn, ...)
	local ok, err = pcall(fn, ...)
	return not ok and tostring(err) or false
end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class StateTree(unittest.TestCase):
    def start(self, errors=0):
        s = Session(self)
        s.login()
        s.run(1)
        s.lua.execute(SETUP, s.ns)
        s.run(0.1)                                         # (an extension defined after the login goes on a frame later)
        self.addCleanup(lambda: self.assertEqual(len(s.errors()), errors, s.errors()))
        # the guide's view hears the ui branch from the login (passive: it makes nothing recorded), so the tree has a
        # subscriber before the tests' own: their tokens are not 1, and S.subs is not empty without them
        self.base_subs = self.get(s, "#S.subs")
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def own(self, s):
        """the branches the tests' two extensions provide, as registered"""
        return [p for p in self.get(s, "S.providerOrder") or [] if p.split(".")[0] in ("demo", "x")]

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def take(self, s, name="log"):
        """what was heard since the last look"""
        got = self.get(s, name) or []
        self.do(s, f"for i = #{name}, 1, -1 do {name}[i] = nil end")
        return got

    def paths(self, s, name="log"):
        return [(r["path"], r.get("to")) for r in self.take(s, name)]

    # ------------------------------------------------------------------------------------------------ providers, cells

    def test_a_cell_and_its_handle(self):
        s = self.start()
        self.do(s, "open = p:Cell('w.Mail.open')")
        self.assertTrue(self.get(s, "open == p:Cell('w.Mail.open')"))              # the same handle each time
        self.assertEqual(self.get(s, "open.path"), "demo.w.Mail.open")
        self.assertIsNone(self.get(s, "open:Get()"))
        self.assertTrue(self.get(s, "open:Set(true, 'MAIL_SHOW')"))
        self.assertFalse(self.get(s, "open:Set(true, 'MAIL_SHOW')"))               # the value there: nothing
        self.assertTrue(self.get(s, "S:Get('demo.w.Mail.open')"))
        self.assertTrue(self.get(s, "p:Set('w.Bank.open', true, 'x')"))            # by sub-path: the same cell
        self.assertTrue(self.get(s, "p:Cell('w.Bank.open'):Get()"))
        self.assertTrue(self.get(s, "S.cells['demo.w.Bank.open'] == p:Cell('w.Bank.open')"))
        self.assertTrue(self.get(s, "p.NONE == S.NONE"))
        # the declaration with fewer * is the cell's: w.Mail.open before w.*.open
        self.assertEqual(self.get(s, "open.decl.key"), "w.Mail.open")
        self.assertEqual(self.get(s, "p:Cell('w.Bank.open').decl.key"), "w.*.open")

    def test_one_provider_for_a_prefix(self):
        s = self.start()
        for call, word in (("demo:Provide('demo.w', { shape = {} })", "lies over extension demo's demo"),   # above or below
                           ("x:Provide('x.a.b', { shape = {} })", None),
                           ("x:Provide('x.a', { shape = {} })", "lies over extension x's x.a.b"),
                           ("x:Provide('x', { shape = {} })", "lies over extension x's x.a.b"),
                           ("x:Provide('x.a.b.c', { shape = {} })", "lies over extension x's x.a.b"),
                           ("x:Provide('x.a.c', { shape = {} })", None)):                # beside it
            err = self.get(s, f"fails(function() {call} end)")
            if word:
                self.assertIn(word, err, call)
            else:
                self.assertFalse(err, call)
        self.assertEqual(self.own(s), ["demo", "x.a.b", "x.a.c"])
        self.do(s, "x:Provide('x.a.b', nil) x:Provide('x.a.c', nil)")               # taken back: free again
        self.assertFalse(self.get(s, "fails(function() x:Provide('x', { shape = {} }) end)"))

    def test_whose_a_branch_is(self):
        s = self.start()
        self.do(s, "kit, guide = NS.extensions.kit, NS.extensions.guide")
        # by the first segment: an extension's own id; kit, sm and lab are the core's, ui the guide's
        for call, word in (
                ("x:Provide('demo', { shape = {} })", "x: the state branch demo is not this extension's to provide: demo is "
                                                      "the root of the extension of that id; an extension provides x and what "
                                                      "is under it (x.name)"),
                ("x:Provide('demo.other', { shape = {} })", "is not this extension's to provide"),
                ("x:Provide('y', { shape = {} })", "y is the root of the extension of that id"),
                ("x:Provide('sm', { shape = {} })", "sm is extension kit's (kit, sm and lab are the core's, ui the guide's)"),
                ("x:Provide('sm.x.drive', { shape = {} })", "sm is extension kit's"),
                ("x:Provide('kit.x', { shape = {} })", "kit is extension kit's"),
                ("x:Provide('lab', { shape = {} })", "lab is extension kit's"),
                ("x:Provide('ui', { shape = {} })", "ui is extension guide's"),
                ("demo:Provide('ui.window', { shape = {} })", "ui is extension guide's"),
                ("kit:Provide('ui', { shape = {} })", "ui is extension guide's"),
                ("guide:Provide('sm', { shape = {} })", "sm is extension kit's"),
                ("kit:Provide('demo.more', { shape = {} })", "demo is the root of the extension of that id"),
                ("x:Provide('demo', nil)", "is not this extension's to provide")):      # nor taken back by another
            err = self.get(s, f"fails(function() {call} end)")
            self.assertTrue(err and word in err, f"{call}: {err}")
        self.assertEqual(self.own(s), ["demo"])                                     # nothing of them was registered
        self.assertIsNone(self.get(s, "S.providers.y or S.providers['sm.x.drive'] or S.providers['kit.x'] or S.providers['demo.more']"))
        # the owners' own: not refused for whose it is (the core and the guide may hold some of these already, or a
        # branch over them: that is another error)
        for call in ("kit:Provide('sm.k2test', { shape = { phase = 'string' } })", "kit:Provide('kit.k2test', { shape = {} })",
                     "kit:Provide('lab.k2test', { shape = {} })", "guide:Provide('ui.k2test', { shape = { popup = 'string' } })",
                     "guide:Provide('guide.k2test', { shape = {} })", "x:Provide('x', { shape = {} })"):
            err = self.get(s, f"fails(function() {call} end)")
            self.assertTrue(not err or "lies over" in err, f"{call}: {err}")
        self.assertEqual(self.own(s), ["demo", "x"])

    def test_paths_shapes_and_values_that_are_refused(self):
        s = self.start()
        long = ".".join(["abcdefghijkl"] * 10)
        for call, word in (
                ("demo:Provide('', { shape = {} })", "one segment or more"),
                ("demo:Provide('a..b', { shape = {} })", "is no path"),
                ("demo:Provide('a.b-c', { shape = {} })", "is no path"),
                ("demo:Provide('a.b.c.d.e.f.g.h.i', { shape = {} })", "at most 8 segments"),
                (f"demo:Provide('{long}', {{ shape = {{}} }})", "at most 120 bytes"),
                ("x:Provide('x', {})", "shape is a table"),
                ("x:Provide('x', { shape = { a = 'text' } })", "is of type"),
                ("x:Provide('x', { shape = { ['a b'] = 'string' } })", "is no path"),
                ("x:Provide('x', { shape = { a = 'table', ['a.b'] = 'string' } })", "lies inside"),
                ("x:Provide('x', { shape = { ['a.*'] = 'table', ['a.b.c'] = 'string' } })", "lies inside"),
                ("x:Provide('x.b.c.d', { shape = { ['e.f.g.h.i'] = 'string' } })", "deeper than 8"),
                ("x:Provide('x', { shape = { a = { type = 'table', settle = 0 } } })", "settle"),
                ("x:Provide('x', { shape = { a = { type = 'note', settle = 1 } } })", "do not settle"),
                ("x:Provide('x', { shape = {}, on = 1 })", "on is a function"),
                ("p:Cell('nope')", "is not a cell of the state branch demo"),
                ("p:Cell('w.Mail')", "is not a cell"),
                ("p:Cell('w.Mail.open.more')", "is not a cell"),
                ("p:Set('n', 'one', 'x')", "demo.n is declared number, not string"),
                ("p:Cell('s'):Set(1, 'x')", "demo.s is declared string, not number"),
                ("p:Set('msg', 'text', 'x')", "takes notes only"),
                ("p:Set('msg', '<secret>text', 'x')", "takes notes only"),
                ("p:Set('any', print, 'x')", "plain data, not a function"),
                ("p:Patch({ n = 1, s = 2 }, 'x')", "demo.s is declared string"),
                ("S:On('a..b', print)", "is no path"),
                ("S:On('demo')", "fn is a function"),
                ("S:Cell('nowhere.at.all')", "no state branch holds"),
                ("S:Cell('demo.nope')", "not in the shape")):
            err = self.get(s, f"fails(function() {call} end)")
            self.assertTrue(err and word in err, f"{call}: {err}")
        self.assertIsNone(self.get(s, "S.providers.x"))                             # nothing of them was registered
        self.assertIsNone(self.get(s, "S:Get('demo.n')"))                           # the patch: judged whole, then written
        self.assertTrue(self.get(s, "p:Set('any', 1, 'x') and p:Set('any', 'one', 'x') and p:Set('any', { 1 }, 'x')"))

    def test_when_a_write_is_a_change(self):
        s = self.start()
        self.do(s, "hear('demo')")
        self.assertEqual(self.get(s, "{ p:Set('n', 1, 'a'), p:Set('n', 1, 'a'), p:Set('n', 2, 'a') }"), [True, False, True])
        # tables: compared through; another table of the same content is no change
        self.assertTrue(self.get(s, "p:Set('t', { a = 1, list = { 1, 2, { x = true } } }, 'a')"))
        self.assertFalse(self.get(s, "p:Set('t', { a = 1, list = { 1, 2, { x = true } } }, 'a')"))
        self.assertTrue(self.get(s, "p:Set('t', { a = 1, list = { 1, 2, { x = false } } }, 'a')"))
        self.assertTrue(self.get(s, "p:Set('t', { a = 1, list = { 1, 2 } }, 'a')"))          # a field less
        self.assertTrue(self.get(s, "p:Set('t', { a = 1, list = { 1, 2 }, b = 0 }, 'a')"))   # a field more
        # depth = 1: the fields compared, tables in them by identity
        self.do(s, "inner = { 1 }")
        self.assertTrue(self.get(s, "p:Set('shallow', { a = 1, inner = inner }, 'a')"))
        self.assertFalse(self.get(s, "p:Set('shallow', { a = 1, inner = inner }, 'a')"))
        self.assertTrue(self.get(s, "p:Set('shallow', { a = 1, inner = { 1 } }, 'a')"))
        self.assertEqual([r["path"] for r in self.take(s)],
                         ["demo.n", "demo.n", "demo.t", "demo.t", "demo.t", "demo.t", "demo.shallow", "demo.shallow"])

    def test_a_provider_says_what_is_the_same(self):
        s = self.start()
        self.do(s, """
            q = x:Provide("x.q", {
                shape = { row = "table", own = { type = "table", same = function(a, b) return #a == #b end } },
                same = function(a, b, sub) seen = sub return a.id == b.id end,
            })
            hear("x.q")
        """)
        self.assertTrue(self.get(s, "q:Set('row', { id = 1, at = 10 }, 'a')"))
        self.assertFalse(self.get(s, "q:Set('row', { id = 1, at = 20 }, 'a')"))    # the provider's same: by id
        self.assertEqual(self.get(s, "S:Get('x.q.row.at')"), 10)                      # the value there stays
        self.assertEqual(self.get(s, "seen"), "row")
        self.assertTrue(self.get(s, "q:Set('row', { id = 2 }, 'a')"))
        self.assertTrue(self.get(s, "q:Set('own', { 1, 2 }, 'a')"))
        self.assertFalse(self.get(s, "q:Set('own', { 3, 4 }, 'a')"))               # the cell's own same: by length
        self.assertTrue(self.get(s, "q:Set('own', { 3 }, 'a')"))
        self.assertEqual(len(self.take(s)), 4)

    def test_no_value(self):
        s = self.start()
        self.do(s, "hear('demo')")
        self.assertFalse(self.get(s, "p:Set('n', S.NONE, 'a')"))                   # none there: nothing
        self.do(s, "p:Set('n', 5, 'a') p:Set('b', false, 'a')")
        self.assertIs(self.get(s, "S:Get('demo.b')"), False)                        # false is a value
        self.assertTrue(self.get(s, "p:Set('n', S.NONE, 'gone')"))
        self.assertIsNone(self.get(s, "S:Get('demo.n')"))
        self.assertTrue(self.get(s, "p:Set('b', nil, 'gone')"))                     # nil in Set: the same
        self.assertEqual(self.get(s, "(S:Snapshot('demo'))"), {})
        recs = self.take(s)
        self.assertEqual([(r["path"], r.get("to"), r.get("gone"), r.get("from")) for r in recs],
                         [("demo.n", 5, None, None), ("demo.b", False, None, None),
                          ("demo.n", None, True, 5), ("demo.b", None, True, False)])
        items = self.get(s, "S:Changes(0).items")
        self.assertEqual(items[2], {"seq": 3, "t": items[2]["t"], "by": "gone", "path": "demo.n", "gone": True})
        self.assertEqual(items[1]["to"], False)

    def test_secret_values(self):
        s = self.start()
        self.do(s, "hear('demo')")
        self.assertTrue(self.get(s, "p:Set('s', '<secret>one', 'a')"))              # kept as { secret = true }, any type
        self.assertEqual(self.get(s, "S:Get('demo.s')"), {"secret": True})
        self.assertFalse(self.get(s, "p:Set('s', '<secret>two', 'a')"))             # never compared: secret stays secret
        self.assertTrue(self.get(s, "p:Set('s', 'plain', 'a')"))
        self.assertTrue(self.get(s, "p:Set('t', { name = '<secret>x', deep = { hp = '<secret>y', n = 1 } }, 'a')"))
        self.assertEqual(self.get(s, "S:Get('demo.t')"), {"name": {"secret": True}, "deep": {"hp": {"secret": True}, "n": 1}})
        self.assertFalse(self.get(s, "p:Set('t', { name = '<secret>z', deep = { hp = '<secret>w', n = 1 } }, 'a')"))
        self.assertTrue(self.get(s, "p:Set('t', { name = 'known', deep = { hp = '<secret>w', n = 1 } }, 'a')"))
        self.assertTrue(self.get(s, "p:Note('msg', '<secret>text', 'a')"))
        self.assertTrue(self.get(s, "p:Patch({ n = '<secret>n' }, 'a') == 1"))
        recs = self.take(s)
        self.assertEqual(recs[0]["to"], {"secret": True})
        self.assertEqual(recs[-2]["note"], {"secret": True})
        self.assertEqual(recs[-1]["to"], {"secret": True})
        self.assertEqual(len(recs), 6)

    # ------------------------------------------------------------------------------------------------ settle, stale, signals

    def test_a_cell_that_settles(self):
        s = self.start()
        self.do(s, "hear('demo') hover = p:Cell('hover')")
        self.assertFalse(self.get(s, "hover:Set({ path = 'A' }, 'move')"))          # not yet
        self.assertIsNone(self.get(s, "hover:Get()"))
        s.run(0.1)
        self.do(s, "hover:Set({ path = 'B' }, 'move')")                             # another before it stayed: from anew
        s.run(0.1)
        self.assertIsNone(self.get(s, "hover:Get()"))
        self.do(s, "hover:Set({ path = 'B' }, 'again')")                            # the same again: its time goes on
        s.run(0.1)
        self.assertEqual(self.get(s, "hover:Get()"), {"path": "B"})
        recs = self.take(s)
        self.assertEqual([(r["to"], r["by"]) for r in recs], [({"path": "B"}, "move")])       # A was never there
        self.do(s, "hover:Set({ path = 'C' }, 'move')")
        s.run(0.05)
        self.do(s, "hover:Set({ path = 'B' }, 'back')")                             # back at the value there: nothing waits
        s.run(0.5)
        self.assertEqual(self.take(s), [])
        self.assertEqual(self.get(s, "Clock:Count()"), 0)
        self.do(s, "hover:Set(S.NONE, 'leave')")                                    # gone settles too
        self.assertEqual(self.get(s, "hover:Get()"), {"path": "B"})
        s.run(0.2)
        self.assertEqual([(r.get("gone"), r["by"]) for r in self.take(s)], [(True, "leave")])
        self.do(s, "p:Patch({ hover = { path = 'D' }, n = 1 }, 'patch')")            # in a patch: n at once, hover later
        self.assertEqual(self.paths(s), [("demo.n", 1)])
        s.run(0.2)
        self.assertEqual(self.paths(s), [("demo.hover", {"path": "D"})])

    def test_a_stale_cell_is_read_when_asked(self):
        s = self.start()
        self.do(s, """
            reads, focus = 0, "Search"
            cell = p:Cell("s")
            function read() reads = reads + 1 return focus end
            cell:Stale(read, "focus")
        """)
        self.assertEqual(self.get(s, "reads"), 0)                                   # nobody wants it: not read
        self.assertEqual(self.get(s, "S:Get('demo.s')"), "Search")                  # asked: read once
        self.assertEqual(self.get(s, "S:Get('demo.s')"), "Search")
        self.assertEqual(self.get(s, "reads"), 1)
        self.do(s, "focus = 'Price' cell:Stale()")
        self.assertEqual(self.get(s, "reads"), 1)
        self.do(s, "h = hear('demo.s')")                                            # someone starts to want it: read
        self.assertEqual(self.get(s, "reads"), 2)
        self.assertEqual([(r["to"], r["by"]) for r in self.take(s)], [("Price", "focus")])
        self.do(s, "focus = 'Name' cell:Stale()")                                   # wanted: read at once
        self.assertEqual(self.get(s, "reads"), 3)
        self.assertEqual(self.paths(s), [("demo.s", "Name")])
        self.do(s, "cell:Stale() cell:Stale()")                                     # as it was: read, no record
        self.assertEqual((self.get(s, "reads"), self.take(s)), (5, []))
        self.do(s, "S:Off(h) focus = nil cell:Stale()")
        self.assertEqual(self.get(s, "(S:Snapshot('demo'))"), {})                     # a snapshot reads it too (none now)
        self.assertEqual(self.get(s, "reads"), 6)
        self.do(s, "cell:Stale() cell:Set('written', 'x')")                         # a write: no longer stale
        self.assertEqual((self.get(s, "cell:Get()"), self.get(s, "reads")), ("written", 6))
        # a cell that settles, read because someone asked: written at once
        self.do(s, "hover = p:Cell('hover') hover:Stale(function() return { path = 'A' } end, 'asked')")
        self.assertEqual(self.get(s, "hover:Get()"), {"path": "A"})
        self.do(s, "hear('demo.hover') hover:Stale(function() return { path = 'B' } end)")   # said stale while wanted: settles
        self.assertEqual((self.get(s, "hover:Get()"), self.take(s)), ({"path": "A"}, []))
        s.run(0.2)
        self.assertEqual([(r["to"], r["by"]) for r in self.take(s)], [({"path": "B"}, "asked")])
        self.assertIn("read is given the first time", self.get(s, "fails(function() p:Stale('n') end)"))

    def test_signals(self):
        s = self.start()
        self.do(s, """
            reads, facing = 0, 1.5
            p:Signal("facing", { read = function() reads = reads + 1 return facing end })
            p:Signal("at", { read = function() return { x = 10, y = 20, unit = "<secret>u" } end })
            hear("demo")
        """)
        self.assertEqual(self.get(s, "S:Get('demo.facing')"), 1.5)                  # read when asked
        self.assertEqual(self.get(s, "S:Get('demo.at.y')"), 20)
        self.assertEqual(self.get(s, "S:Get('demo.at.unit')"), {"secret": True})
        self.assertEqual(self.get(s, "S:Cell('demo.at.x'):Get()"), 10)
        self.assertEqual(self.get(s, "reads"), 1)
        s.run(1)
        self.assertEqual(self.get(s, "reads"), 1)                                   # nobody ticks: not read
        self.assertEqual(self.take(s), [])                                          # never a record
        self.assertEqual(self.get(s, "(S:Snapshot('demo'))"), {})                     # nor in a snapshot
        self.take(s, "hooks")
        self.do(s, "ticks = {} tick = S:Tick('demo.facing', 0.1, function(v) ticks[#ticks + 1] = v end)")
        self.assertEqual(self.take(s, "hooks"), ["on:facing:demo.facing"])          # a tick is a want of the provider's
        s.run(0.55)
        self.do(s, "facing = 2")
        s.run(0.5)
        self.assertEqual(self.take(s, "ticks"), [1.5] * 5 + [2] * 5)
        self.assertEqual(self.get(s, "reads"), 11)
        self.assertEqual(self.get(s, "S:Changes(0).seq"), 0)                        # no number taken
        self.do(s, "S:Off(tick)")
        self.assertEqual(self.take(s, "hooks"), ["off:facing:demo.facing"])
        s.run(1)
        self.assertEqual((self.get(s, "reads"), self.get(s, "Clock:Count()")), (11, 0))
        for call, word in (("S:Tick('demo.n', 0.1, print)", "is no signal"),
                           ("S:Tick('demo.facing', 0, print)", "above 0"),
                           ("p:Signal('n', { read = print })", "where the shape has the cell n"),
                           ("p:Signal('w.Mail', { read = print })", "where the shape has the cell"),
                           ("p:Signal('t.inside', { read = print })", "where the shape has the cell t"),
                           ("p:Signal('x', {})", "spec has read")):
            self.assertIn(word, self.get(s, f"fails(function() {call} end)"), call)
        self.do(s, "p:Signal('facing', nil)")
        self.assertIsNone(self.get(s, "S:Get('demo.facing')"))

    # ------------------------------------------------------------------------------------------------ the record

    def test_records_and_batches(self):
        s = self.start()
        self.do(s, "hear('demo') p:Set('n', 1, 'first') p:Set('s', 'old', 'first')")
        self.take(s)
        n = self.get(s, "p:Patch({ n = 2, s = S.NONE, b = true, ['w.Mail.open'] = true, t = S.NONE }, 'EVENT', 2)")
        self.assertEqual(n, 4)                                                      # t had no value: no change, no record
        recs = self.take(s)
        self.assertEqual([r["seq"] for r in recs], [3, 4, 5, 6])                    # numbered in a row, by sub-path
        self.assertEqual([r["path"] for r in recs], ["demo.b", "demo.n", "demo.s", "demo.w.Mail.open"])
        self.assertEqual({r["batch"] for r in recs}, {3})                           # each carries the first's seq
        self.assertEqual({(r["by"], r["cause"]) for r in recs}, {("EVENT", 2)})
        self.assertEqual((recs[2].get("gone"), recs[2]["from"], recs[1]["from"]), (True, "old", 1))
        self.assertEqual(self.get(s, "p:Patch({ n = 2, b = true }, 'EVENT')"), 0)   # nothing changed: no batch
        self.assertEqual(self.get(s, "p:Patch({ n = 3 }, 'EVENT')"), 1)
        self.assertEqual([(r["seq"], r["batch"]) for r in self.take(s)], [(7, 7)])
        seq = self.get(s, "p:Cell('msg'):Note({ level = 'error', text = 'No' }, 'UI_ERROR_MESSAGE', 7)")
        self.assertEqual(seq, 8)
        self.assertTrue(self.get(s, "p:Note('msg', nil, 'bare')"))
        notes = self.take(s)
        self.assertEqual(notes[0], {"seq": 8, "path": "demo.msg", "note": {"level": "error", "text": "No"},
                                    "by": "UI_ERROR_MESSAGE", "cause": 7})
        self.assertIs(notes[1]["note"], True)
        self.assertIsNone(self.get(s, "S:Get('demo.msg')"))                         # a note changes no value
        out = self.get(s, "S:Changes(2)")
        self.assertEqual((out["seq"], out["epoch"], len(out["items"])), (9, self.get(s, "S.epoch"), 7))
        self.assertNotIn("lost", out)
        self.assertTrue(all("from" not in r for r in out["items"]))                 # what goes out has no from
        self.assertEqual(sorted(out["items"][0]), ["batch", "by", "cause", "path", "seq", "t", "to"])
        self.assertEqual(out["items"][0]["t"], s.now())
        # inside: the ring by place, with the value before
        self.assertEqual(self.get(s, "S:Count()"), 9)
        self.assertEqual(self.get(s, "S:Place(2)"), 3)
        self.assertEqual(self.get(s, "S:Place(9)"), 10)
        self.assertEqual(self.get(s, "(function() local rec, from = S:At(4) return { rec.path, rec.to, from } end)()"),
                         ["demo.n", 2, 1])
        self.assertEqual(self.get(s, "S:Changes(0, 'demo.w').items[1].path"), "demo.w.Mail.open")
        self.assertEqual(len(self.get(s, "S:Changes(0, { 'demo.w', 'demo.msg' }).items")), 3)
        self.assertEqual(len(self.get(s, "S:Changes(0, 'demo.w.Mail.open.inside').items")), 1)   # inside the cell: the cell's
        self.assertEqual(self.get(s, "S:Changes(0, 'other').items"), {})

    def test_the_ring_and_what_fell_out_of_it(self):
        s = self.start()
        self.do(s, "hear('demo.s') S:Hold('demo.n') for i = 1, 1005 do p:Set('n', i, 'count') end p:Set('s', 'x', 'a')")
        self.assertEqual(self.get(s, "S.seq"), 1006)
        out = self.get(s, "S:Changes(0)")
        self.assertEqual((len(out["items"]), out["lost"], out["items"][0]["seq"], out["items"][-1]["seq"]), (1000, 6, 7, 1006))
        out = self.get(s, "S:Changes(3)")
        self.assertEqual((len(out["items"]), out["lost"]), (1000, 3))
        out = self.get(s, "S:Changes(6)")                                           # all after it are kept
        self.assertEqual((len(out["items"]), out.get("lost")), (1000, None))
        self.assertEqual(self.get(s, "S:Changes(1000).items[1].to"), 1001)
        self.assertEqual(self.get(s, "S:Changes(0, 'demo.s').lost"), None)          # what fell out was not under demo.s
        self.assertEqual(self.get(s, "S:Changes(0, 'demo.n').lost"), 6)
        out = self.get(s, "S:Changes(5000)")                                        # another session's number: from 0
        self.assertEqual((out["reset"], len(out["items"]), out["lost"]), (True, 1000, 6))
        self.assertEqual(len(self.take(s)), 1)

    def test_recorded_only_while_wanted(self):
        s = self.start()
        self.do(s, "p:Set('n', 1, 'a') p:Set('n', 2, 'a') p:Set('s', 'x', 'a') p:Set('n', 3, 'a')")
        self.assertEqual(self.get(s, "S:Get('demo.n')"), 3)                         # the value follows
        self.assertEqual(self.get(s, "S.seq"), 2)                                   # a stretch of a cell: one number
        out = self.get(s, "S:Changes(0)")
        self.assertEqual((out["items"], out["lost"], out["seq"]), ({}, 4, 2))
        self.assertEqual(self.get(s, "S:Changes(0, 'demo.s').lost"), 1)             # counted where they were
        self.assertEqual(self.get(s, "S:Changes(2).lost"), None)                    # a reader that has the number: none
        self.do(s, "p:Set('n', 4, 'a')")                                            # after it was handed out: a new number
        self.assertEqual((self.get(s, "S.seq"), self.get(s, "S:Changes(2).lost"), self.get(s, "S:Changes(0).lost")), (3, 1, 5))
        # a lease: recorded for that long
        token = self.get(s, "S.token") + 1                                          # (the next token: the guide's view has one)
        self.assertEqual(self.get(s, "{ S:Lease('demo.n', 2, 'reader') }"), [3, token])   # the seq to read from, its token
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))
        self.assertFalse(self.get(s, "p:Cell('s'):Wanted()"))
        self.do(s, "p:Set('n', 5, 'a') p:Set('s', 'y', 'a')")
        out = self.get(s, "S:Changes(3)")
        self.assertEqual(([(r["path"], r["to"]) for r in out["items"]], out["lost"]), ([("demo.n", 5)], 1))
        self.assertEqual(self.get(s, "S:Changes(3, 'demo.n').lost"), None)
        s.run(1.5)
        self.do(s, "S:Lease('demo.n', 2, 'reader')")                                # again: from now
        s.run(1.5)
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))
        s.run(1)
        self.assertFalse(self.get(s, "p:Cell('n'):Wanted()"))                       # run out
        self.do(s, "S:Lease('demo', 60, 'a') S:Lease('demo', 60, 'b') S:Lease('demo', 0, 'a')")
        self.assertTrue(self.get(s, "p:Cell('s'):Wanted()"))                        # b's still holds
        self.do(s, "S:Lease('demo', 0, 'b')")
        self.assertFalse(self.get(s, "p:Cell('s'):Wanted()"))
        self.assertEqual(self.get(s, "Clock:Count()"), 0)
        # a hold (a wait under way): recorded until it is let go; a passive subscriber makes nothing recorded
        self.do(s, "hold = S:Hold('demo.w', 'wait 1') hear('demo', { passive = true })")
        self.do(s, "p:Set('w.Mail.open', true, 'a') p:Set('n', 6, 'a')")
        self.assertEqual(self.paths(s), [("demo.w.Mail.open", True)])               # it hears what others make recorded
        self.do(s, "S:Off(hold) p:Set('w.Mail.open', false, 'a')")
        self.assertEqual(self.take(s), [])
        self.assertIsNone(self.get(s, "next(S.wants)"))

    def test_many_stretches_are_summed_per_cell(self):
        s = self.start()
        self.do(s, "S.LOG = 4")                                                     # (before any: the log is a ring)
        self.do(s, "for i = 1, 20 do p:Set('n', i, 'a') p:Set('s', tostring(i), 'a') S:Told() end")
        self.assertEqual(self.get(s, "S.seq"), 40)
        self.assertEqual(self.get(s, "S.log.n"), 4)
        self.assertEqual(self.get(s, "S:Changes(0).lost"), 40)
        self.assertEqual(self.get(s, "S:Changes(0, 'demo.n').lost"), 20)
        self.assertEqual(self.get(s, "S:Changes(38).lost"), 2)                      # the last ones are kept one by one
        self.assertEqual(self.get(s, "S:Changes(40).lost"), None)
        self.assertGreaterEqual(self.get(s, "S:Changes(10, 'demo.s').lost"), 15)    # far behind: no fewer than were lost

    def test_the_providers_on_and_off(self):
        s = self.start()
        self.assertEqual(self.take(s, "hooks"), [])
        self.assertFalse(self.get(s, "p:Wanted()"))
        self.do(s, "a = hear('demo.w.Mail')")
        self.assertEqual(self.take(s, "hooks"), ["on:w.Mail:demo.w.Mail"])          # the first to want that prefix
        self.do(s, "b = hear('demo.w.Mail') c = S:Hold('demo.w.Mail')")
        self.assertEqual(self.take(s, "hooks"), [])                                 # wanted already
        self.do(s, "d = hear('demo') e = hear('') f = S:Lease('demo.hover.path', 5, 'x') g = hear('other.x')")
        self.assertEqual(self.take(s, "hooks"), ["on::demo", "on:hover.path:demo.hover.path"])   # the whole branch: ""
        self.assertEqual(self.get(s, "{ p:Wanted(), p:Wanted('w'), p:Wanted('w.Mail.open'), p:Wanted('hover') }"), [True] * 4)
        self.do(s, "h = hear('demo.n', { passive = true })")
        self.assertEqual(self.take(s, "hooks"), [])                                 # a passive one wants nothing
        self.do(s, "S:Off(a) S:Off(b) S:Off(d)")
        self.assertEqual(self.take(s, "hooks"), [])                                 # c still holds w.Mail, e the branch
        self.do(s, "S:Off(c) S:Off(e) S:Off(e)")
        self.assertEqual(self.take(s, "hooks"), ["off:w.Mail:demo.w.Mail", "off::demo"])
        self.assertEqual(self.get(s, "{ p:Wanted('w'), p:Wanted('hover'), p:Wanted('hover.path.x'), p:Wanted() }"),
                         [False, True, True, True])
        s.run(5.1)                                                                  # the lease ran out
        self.assertEqual(self.take(s, "hooks"), ["off:hover.path:demo.hover.path"])
        self.assertFalse(self.get(s, "p:Wanted()"))
        # a provider that comes while its branch is wanted hears of it at once
        self.do(s, "hear('x.late.n') hear('x.late.n') late = {} "
                   "x:Provide('x.late', { shape = { n = 'number' }, on = function(_, sub) late[#late + 1] = sub end })")
        self.assertEqual(self.get(s, "late"), ["n"])

    def test_the_hooks_get_the_provider_and_off_says_why(self):
        """on and off get the provider itself (on may run before Provide has answered), and off the reason: the last
        who wanted it is gone (unwanted), or the branch goes while it is wanted (off, reload, gone)"""
        s = self.start()
        self.do(s, """
            calls = {}
            function spec(tag)
                return { shape = { n = "number", ["w.*.open"] = "boolean" },
                    on = function(ext, sub, path, prov)
                        calls[#calls + 1] = tag .. " on " .. sub .. " " .. tostring(prov == S.providers["x.h"]) .. " " .. ext.id
                        prov:Set("n", 1, "seed")                               -- usable at once, also inside Provide
                    end,
                    off = function(ext, sub, path, prov, why)
                        calls[#calls + 1] = tag .. " off " .. sub .. " " .. tostring(why) .. " " .. tostring(prov == S.providers["x.h"] or prov.gone == true)
                    end }
            end
            a = hear("x.h")                                                    -- wanted before it is provided
            q = x:Provide("x.h", spec("one"))
        """)
        self.assertEqual(self.take(s, "calls"), ["one on  true x"])                 # in Provide, with the provider
        self.assertEqual(self.get(s, "S:Get('x.h.n')"), 1)
        self.do(s, "b = hear('x.h.w') S:Off(b)")
        self.assertEqual(self.take(s, "calls"), ["one on w true x", "one off w unwanted true"])
        self.do(s, "x:Provide('x.h', spec('two'))")                                 # a hot reload: the old spec's off
        self.assertEqual(self.take(s, "calls"), ["one off  reload true", "two on  true x"])
        self.do(s, "NS.Switch('x', false)")
        self.assertEqual(self.take(s, "calls"), ["two off  off true"])
        self.do(s, "NS.Switch('x', true)")
        self.assertEqual(self.take(s, "calls"), ["two on  true x"])
        self.do(s, "x:Provide('x.h', nil)")                                         # taken back
        self.assertEqual(self.take(s, "calls"), ["two off  gone true"])
        self.do(s, "S:Off(a)")
        self.assertEqual(self.take(s, "calls"), [])

    def test_a_cell_a_reader_made_is_told_to_the_provider(self):
        """the spec's read: a reader named a cell the shape declares and the provider never touched; the provider may
        mark it stale, and the read then asks it"""
        s = self.start()
        self.do(s, """
            made, world = {}, { Mail = true }
            q = x:Provide("x.r", { shape = { ["w.*.open"] = "boolean", n = "number" },
                read = function(ext, cell, prov)
                    made[#made + 1] = cell.sub .. " " .. tostring(prov == q) .. " " .. ext.id
                    local name = cell.sub:match("^w%.(.+)%.open$")
                    if name then cell:Stale(function() return world[name] end, "read") end
                end })
            own = q:Cell("w.Own.open")                                         -- the provider's own: not told
        """)
        self.assertEqual(self.take(s, "made"), [])
        self.assertIs(self.get(s, "S:Get('x.r.w.Mail.open')"), True)                # made by the read, and read
        self.assertEqual(self.take(s, "made"), ["w.Mail.open true x"])
        self.do(s, "world.Mail = nil")
        self.assertIs(self.get(s, "S:Get('x.r.w.Mail.open')"), True)                # there now: asked no more (not stale)
        self.assertEqual(self.take(s, "made"), [])
        self.assertIsNone(self.get(s, "S:Get('x.r.w.Bank.open')"))
        self.assertTrue(self.get(s, "S:Shape('x.r.n') ~= nil and S:Cell('x.r.w.Shop.open') ~= nil"))
        self.assertEqual(self.take(s, "made"), ["w.Bank.open true x", "w.Shop.open true x"])   # (S:Shape makes no cell)
        self.assertIsNone(self.get(s, "S:Get('x.r.zzz')"))                          # not in the shape: nothing made
        self.assertEqual(self.take(s, "made"), [])
        self.do(s, "NS.Switch('x', false) S:Get('x.r.w.Off.open')")                 # its extension off: not asked
        self.assertEqual(self.take(s, "made"), [])
        self.do(s, "NS.Switch('x', true)")
        self.assertIn("read is a function", self.get(s, "fails(x.Provide, x, 'x.bad', { shape = {}, read = 1 })"))

    # ------------------------------------------------------------------------------------------------ telling

    def test_a_write_is_at_once_and_the_telling_queued(self):
        s = self.start()
        self.do(s, """
            order, depth, deepest = {}, 0, 0
            S:On("demo", function(rec)                               -- A: answers n = 1 with two more writes
                depth = depth + 1
                deepest = math.max(deepest, depth)
                order[#order + 1] = "A" .. rec.seq
                if rec.path == "demo.n" and rec.to == 1 then
                    p:Set("n", 2, "A")
                    seen = { S:Get("demo.n"), S.seq, S:Changes(1).items[1].to }     -- written at once, recorded at once
                    p:Set("s", "after", "A")
                end
                depth = depth - 1
            end)
            S:On("demo", function(rec)                               -- B: hears them in the order written
                depth = depth + 1
                deepest = math.max(deepest, depth)
                order[#order + 1] = "B" .. rec.seq .. "=" .. tostring(rec.to) .. "/" .. tostring(S:Get(rec.path))
                depth = depth - 1
            end)
            p:Set("n", 1, "test")
            after = { S:Get("demo.n"), S.seq }
        """)
        self.assertEqual(self.get(s, "seen"), [2, 2, 2])
        # B gets record 1 before A's answers, though the tree is at 2 by then: the value of that moment is rec.to
        self.assertEqual(self.get(s, "order"), ["A1", "B1=1/2", "A2", "B2=2/2", "A3", "B3=after/after"])
        self.assertEqual(self.get(s, "deepest"), 1)                                 # never one inside another
        self.assertEqual(self.get(s, "after"), [2, 3])                              # all told before Set returned

    def test_a_subscriber_that_fails_does_not_stop_the_rest(self):
        s = self.start(errors=1)
        self.do(s, "S:On('demo', function() error('boom') end) hear('demo') p:Set('n', 1, 'a')")
        self.assertEqual(self.paths(s), [("demo.n", 1)])
        self.assertIn("boom", s.errors()[0])

    def test_writes_in_answer_without_end(self):
        s = self.start(errors=2)                                                    # (said once for each round cut short)
        self.do(s, """
            S.BUDGET = 50
            told = 0
            S:On("demo.n", function(rec)
                told = told + 1
                if rec.to < 120 then p:Set("n", rec.to + 1, "again") end
            end)
            p:Set("n", 1, "start")
        """)
        self.assertEqual(self.get(s, "told"), 50)                                   # one round's worth, and it is said
        self.assertIn("more than 50 records told in one round", s.errors()[0])
        self.assertEqual(self.get(s, "S:Get('demo.n')"), 51)
        s.run(0.2)                                                                  # the rest at the next frames
        self.assertEqual((self.get(s, "told"), self.get(s, "S:Get('demo.n')")), (120, 120))

    def test_the_cells_lists_follow_the_subscriptions(self):
        s = self.start()
        self.do(s, "n = p:Cell('n') n:Set(1, 'a')")
        self.assertEqual(self.take(s), [])
        self.do(s, "a = hear('demo.n') n:Set(2, 'a')")                               # subscribed after the cell was written
        self.assertEqual(self.paths(s), [("demo.n", 2)])
        self.do(s, "other = {} b = hear('demo', nil, other) n:Set(3, 'a') S:Off(a) n:Set(4, 'a')")
        self.assertEqual(self.paths(s), [("demo.n", 3)])
        self.assertEqual(self.paths(s, "other"), [("demo.n", 3), ("demo.n", 4)])
        self.do(s, "S:Off(b) n:Set(5, 'a')")
        self.assertEqual((self.take(s), self.take(s, "other")), ([], []))
        self.assertEqual(self.get(s, "#S.subs"), self.base_subs)                    # (the guide's view: start())
        # in a callback: one who subscribes there starts with the next write, one taken away there hears no more
        self.do(s, """
            late, gone = {}, {}
            S:On("demo.n", function(rec)
                if rec.to == 6 then
                    hear("demo.n", nil, late)
                    S:Off(victim)
                    n:Set(7, "in callback")
                end
            end)
            victim = hear("demo.n", nil, gone)
            n:Set(6, "a")
        """)
        self.assertEqual(self.paths(s, "late"), [("demo.n", 7)])
        self.assertEqual(self.paths(s, "gone"), [])

    # ------------------------------------------------------------------------------------------------ off, hot reload

    def test_the_extension_goes_off_and_on(self):
        s = self.start()
        self.do(s, "h = hear('demo') n = p:Cell('n') p:Patch({ n = 1, s = 'x' }, 'a') p:Set('hover', { path = 'A' }, 'a') "
                   "p:Signal('facing', { read = function() return 1 end })")
        self.take(s)
        self.take(s, "hooks")
        self.do(s, "NS.Switch('demo', false)")
        recs = self.take(s)
        self.assertEqual([(r["path"], r.get("gone"), r["by"], r["from"]) for r in recs],
                         [("demo.n", True, "off", 1), ("demo.s", True, "off", "x")])  # gone, told as any change
        self.assertEqual(len({r["batch"] for r in recs}), 1)
        self.assertEqual(self.take(s, "hooks"), ["off::demo"])
        self.assertEqual(self.get(s, "(S:Snapshot('demo'))"), {})
        self.assertFalse(self.get(s, "n:Set(2, 'a') or p:Set('s', 'y', 'a') or p:Note('msg', 1, 'a') or p:Patch({ n = 3 }, 'a') > 0"))
        self.assertIsNone(self.get(s, "S:Get('demo.n')"))                           # off: its writes are not taken
        self.assertIsNone(self.get(s, "S:Get('demo.facing')"))                      # nor its signals read
        self.do(s, "ticks = 0 tick = S:Tick('demo.facing', 0.1, function() ticks = ticks + 1 end)")
        s.run(1)
        self.assertEqual(self.take(s), [])                                          # what waited to settle went too
        self.assertEqual(self.get(s, "ticks"), 0)
        self.do(s, "S:Off(tick)")
        self.assertTrue(self.get(s, "S.providers.demo == p"))                       # the branch is still its own
        self.do(s, "NS.Switch('demo', true)")
        self.assertEqual(self.take(s, "hooks"), ["on::demo"])
        self.assertTrue(self.get(s, "n:Set(2, 'a')"))                               # the same handle
        self.assertEqual(self.paths(s), [("demo.n", 2)])
        self.assertEqual(self.get(s, "S:Get('demo.facing')"), 1)
        # with nobody recording: gone all the same, and lost to a reader from before
        self.do(s, "S:Off(h) seq = S:Told() NS.Switch('demo', false)")
        self.assertEqual((self.get(s, "S:Get('demo.n')"), self.get(s, "S:Changes(seq).lost")), (None, 1))

    def test_a_hot_reload_replaces_the_provider(self):
        s = self.start()
        self.do(s, """
            hear("demo")
            n, s_, open = p:Cell("n"), p:Cell("s"), p:Cell("w.Mail.open")
            reader = S:Cell("demo.s")
            p:Patch({ n = 1, s = "x", ["w.Mail.open"] = true }, "a")
            p:Signal("facing", { read = function() return 1 end })
            gen = S.gen
            heard = {}
            NS.OnChange(function(what, x) if what == "provider" then heard[#heard + 1] = x.prefix end end)
            p2 = demo:Provide("demo", {                       -- the files ran again: a shape without s and w
                shape = { n = "number", fresh = "string" },
                on = function(ext, sub) hooks[#hooks + 1] = "new on:" .. sub end,
            })
        """)
        self.assertTrue(self.get(s, "p2 == p"))                                     # the same provider
        self.assertEqual(self.take(s, "hooks"), ["on::demo", "off::demo", "new on:"])   # the old spec's off, the new one's on
        recs = self.take(s)[3:]
        self.assertEqual([(r["path"], r.get("gone"), r["by"]) for r in recs],
                         [("demo.n", True, "reload"), ("demo.s", True, "reload"), ("demo.w.Mail.open", True, "reload")])
        self.assertEqual(self.get(s, "(S:Snapshot('demo'))"), {})                     # it starts empty
        self.assertGreater(self.get(s, "S.gen"), self.get(s, "gen"))
        self.assertEqual(self.get(s, "heard"), ["demo"])
        self.assertTrue(self.get(s, "n:Set(2, 'a')"))                               # still in the shape: the handle writes
        self.assertTrue(self.get(s, "p:Cell('n') == n and not n.dead"))
        self.assertFalse(self.get(s, "s_:Set('y', 'a') or open:Set(true, 'a')"))    # no longer in it: dead
        self.assertTrue(self.get(s, "s_.dead and open.dead"))
        self.assertIsNone(self.get(s, "S.cells['demo.s']"))
        self.assertIn("is not a cell", self.get(s, "fails(function() p:Cell('s') end)"))
        self.assertIsNone(self.get(s, "reader:Get()"))                              # a reader looks its path up again
        self.assertIsNone(self.get(s, "S:Get('demo.facing')"))                      # the signals are registered anew
        self.assertTrue(self.get(s, "p:Set('fresh', 'new', 'a')"))
        self.assertEqual(self.paths(s), [("demo.n", 2), ("demo.fresh", "new")])
        self.do(s, "demo:Provide('demo', SPEC)")                                    # s is back: a new cell, the reader finds it
        self.do(s, "p:Set('s', 'again', 'a')")
        self.assertEqual(self.get(s, "reader:Get()"), "again")
        self.assertTrue(self.get(s, "s_.dead and p:Cell('s') ~= s_"))
        # taken back: the branch is nobody's
        self.do(s, "demo:Provide('demo', nil)")
        self.assertEqual(self.get(s, "{ S.providers.demo == nil, p.gone, n.dead, n:Set(9, 'a'), S:Get('demo.n') == nil }"),
                         [True, True, True, False, True])
        self.assertIn("was taken back", self.get(s, "fails(function() p:Cell('n') end)"))
        self.assertFalse(self.get(s, "p:Set('n', 9, 'a') or p:Note('msg', 1, 'a') or p:Patch({ n = 9 }, 'a') > 0"))
        self.assertEqual(self.take(s)[-1]["by"], "gone")

    def test_before_its_extension_is_on(self):
        s = Session(self)
        s.login()
        s.run(1)
        s.lua.execute(SETUP, s.ns)                                                  # defined: on a frame later
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        self.assertFalse(self.get(s, "demo.active"))
        self.do(s, "n = p:Cell('n') hear('demo')")                                  # its cells can be had, and wanted
        self.assertFalse(self.get(s, "n:Set(1, 'early')"))                          # its writes are not taken yet
        self.assertEqual((self.get(s, "S:Get('demo.n')"), self.get(s, "S.seq"), self.take(s, "hooks")), (None, 0, []))
        s.run(0.1)
        self.assertEqual(self.take(s, "hooks"), ["on::demo"])                       # on: it hears what is wanted
        self.assertTrue(self.get(s, "n:Set(1, 'now')"))
        self.assertEqual(self.paths(s), [("demo.n", 1)])

    # ------------------------------------------------------------------------------------------------ reading

    def test_reading(self):
        s = self.start()
        self.do(s, """
            p:Set("w.Mail.open", true, "a")
            p:Set("w.Mail.state.take", { phase = "done", items = { { id = 7 }, { id = 9 } } }, "a")
            p:Set("w.Bank.open", false, "a")
            p:Set("n", 1, "a")
        """)
        self.assertEqual(self.get(s, "S:Get('demo.w.Mail.state.take.phase')"), "done")     # into the cell's table
        self.assertEqual(self.get(s, "S:Get('demo.w.Mail.state.take.items.2.id')"), 9)     # a list's place
        self.assertIsNone(self.get(s, "S:Get('demo.w.Mail.state.take.phase.more')"))
        self.assertIsNone(self.get(s, "S:Get('demo.w.Mail.state.none')"))                  # declared, not written
        self.assertIsNone(self.get(s, "S:Get('demo.nope') or S:Get('nowhere') or S:Get('a..b') or S:Get(5)"))
        self.assertTrue(self.get(s, "S:Get('demo.w.Mail.state.take') == p:Cell('w.Mail.state.take'):Get()"))  # the tree's own
        snap = self.get(s, "(S:Snapshot('demo'))")
        self.assertEqual(snap, {"n": 1, "w": {"Mail": {"open": True, "state": {"take": {
            "phase": "done", "items": [{"id": 7}, {"id": 9}]}}}, "Bank": {"open": False}}})
        self.assertEqual(self.get(s, "select(2, S:Snapshot('demo'))"), self.get(s, "S.seq"))
        self.assertFalse(self.get(s, "(S:Snapshot('demo.w.Mail.state.take') == S:Get('demo.w.Mail.state.take'))"))   # a copy
        self.assertEqual(self.get(s, "(S:Snapshot('demo.w.Mail'))"), snap["w"]["Mail"])
        self.assertEqual(self.get(s, "(S:Snapshot('demo.w.Mail.state.take.items'))"), [{"id": 7}, {"id": 9}])
        self.assertEqual(self.get(s, "(S:Snapshot(''))"), {"demo": snap})
        self.assertEqual(self.get(s, "(S:Snapshot('demo', 1))"), {"n": 1, "w": {"more": True}})
        self.assertEqual(self.get(s, "(S:Snapshot('demo', 3))"),
                         {"n": 1, "w": {"Mail": {"open": True, "state": {"more": True}}, "Bank": {"open": False}}})
        self.assertEqual(self.get(s, "(S:Snapshot('demo.w.Mail.state', 2))"), {"take": {"phase": "done", "items": {"more": True}}})
        self.assertEqual(self.get(s, "(S:Snapshot('nowhere'))"), {})
        # a reader: the path looked up once
        self.do(s, "phase = S:Cell('demo.w.Mail.state.take.phase')")
        self.assertTrue(self.get(s, "phase == S:Cell('demo.w.Mail.state.take.phase')"))
        self.assertEqual((self.get(s, "phase:Get()"), self.get(s, "phase.path")), ("done", "demo.w.Mail.state.take.phase"))
        self.do(s, "p:Set('w.Mail.state.take', { phase = 'failed' }, 'a')")
        self.assertEqual(self.get(s, "phase:Get()"), "failed")
        self.assertIsNone(self.get(s, "phase.Set"))                                 # read only
        self.assertIsNone(self.get(s, "S:Cell('demo.s'):Get()"))                    # declared, not written yet

    def test_what_the_parts_built_on_it_look_up(self):
        s = self.start()
        self.do(s, "p:Signal('at', { read = function() return { x = 1 } end })")
        look = "(function(path) local node, rest, kind = S.Resolve(path) return { node and node.path or false, rest or false, kind or false } end)"
        self.assertEqual(self.get(s, look + "('demo.n')"), ["demo.n", False, "cell"])
        self.assertEqual(self.get(s, look + "('demo.w.Mail.state.take.items.2')"), ["demo.w.Mail.state.take", ["items", "2"], "cell"])
        self.assertEqual(self.get(s, look + "('demo.at.x')"), ["demo.at", ["x"], "signal"])
        self.assertTrue(self.get(s, "S.Resolve('demo.s') == p:Cell('s')"))          # the cell itself: made when declared
        self.assertEqual(self.get(s, "S.Read(S.Resolve('demo.at.x'))"), 1)
        for path, word in (("demo.w", "not in the shape"), ("demo", "is a state branch"), ("x.y", "no state branch holds"),
                           ("a..b", "is no path"), ("", "names a cell or a signal")):
            self.assertIn(word, self.get(s, look + f"('{path}')")[1], path)
        self.assertEqual(self.get(s, "S:Shape('demo.hover.path')"),
                         {"kind": "cell", "type": "table", "settle": 0.15, "cell": "demo.hover", "rest": ["path"], "branch": "demo"})
        self.assertEqual(self.get(s, "S:Shape('demo.msg')"), {"kind": "cell", "type": "note", "cell": "demo.msg", "branch": "demo"})
        self.assertEqual(self.get(s, "S:Shape('demo.at')"), {"kind": "signal", "cell": "demo.at", "branch": "demo"})
        self.assertIn("not in the shape", self.get(s, "select(2, S:Shape('demo.nope'))"))
        self.assertIs(self.get(s, "S.NONE ~= nil and tostring(S.NONE) == 'S.NONE'"), True)

    # ------------------------------------------------------------------------------------------------ the mock's checks

    def test_the_mock_holds_values_to_the_rules(self):
        s = self.start()
        self.do(s, "kept = { a = 1 } p:Set('t', kept, 'a') kept.a = 2")            # changed after the tree took it
        self.assertIn("was changed after it was written", self.get(s, "fails(function() p:Set('t', { a = 3 }, 'a') end)"))
        self.assertIn("was changed after it was written", self.get(s, "fails(__state_audit)"))
        self.do(s, "kept.a = 1")
        self.assertFalse(self.get(s, "fails(__state_audit)"))
        self.assertIn("more than 2000", self.get(s, "fails(function() p:Set('s', ('x'):rep(2001), 'a') end)"))
        self.assertIn("has a hole", self.get(s, "fails(function() p:Set('t', { 1, nil, 3 }, 'a') end)"))
        self.assertIn("plain data, not a function", self.get(s, "fails(function() p:Set('t', { f = print }, 'a') end)"))
        self.assertEqual(self.get(s, "S:Get('demo.t')"), {"a": 1})


if __name__ == "__main__":
    unittest.main()
