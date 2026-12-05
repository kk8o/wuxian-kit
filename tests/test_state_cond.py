"""Conditions over the state tree (Core/State/Cond.lua) under Lua 5.1 in the mock client: the tests of a leaf (eq, ne,
has, among, match, gt, lt, near), paths that go on into a cell's table, all / any / none, signals, the edge tests
(changed, note) that hold only by the record judged, a view laid over the tree, what a condition that cannot be
compiled is told (in words for an agent), what a compiled condition depends on, and looking the paths up again once a
provider is registered anew."""
import unittest

from kitmock import Session, lupa, py

SETUP = rb"""
local ns = ...
S, Clock, Cond, NS = ns.State, ns.Clock, ns.Cond, ns
demo = WuxianKit:Extension("demo", { title = "Demo" })
SHAPE = {
	n = "number", s = "string", b = "boolean", t = "table", any = "any", msg = "note",
	["w.*.open"] = "boolean", ["w.*.tab"] = "number", ["w.*.state.*"] = "table",
	hover = { type = "table", settle = 0.15 },
}
p = demo:Provide("demo", { title = "Demo", shape = SHAPE })
reads, facing = 0, 1.5
function signals()
	p:Signal("facing", { read = function() reads = reads + 1 return facing end })
	p:Signal("at", { read = function() return { x = 10, y = 20 } end })
end
signals()
function holds(cond, view, rec, from) return Cond.Compile(cond):Holds(view, rec, from) end
function fails(fn, ...)
	local ok, err = pcall(fn, ...)
	return not ok and tostring(err) or false
end
function why(cond) return select(2, Cond.Build(cond)) or false end
-- the last record of the ring and the value before it
function last() return S:At(S:Count()) end
"""

VALUES = """
    p:Patch({ n = 5, s = "x", b = false, any = "one", ["w.Mail.open"] = true, ["w.Mail.tab"] = 2,
        t = { phase = "done", items = { { id = 7 }, { id = 9 } }, tags = { "a", "b", "c" }, deep = { a = { b = 1 } } },
        ["w.Mail.state.take"] = { phase = "taking", left = 3 } }, "test")
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class StateCond(unittest.TestCase):
    def start(self, errors=0, values=True):
        s = Session(self)
        s.login()
        s.run(1)
        s.lua.execute(SETUP, s.ns)
        s.run(0.1)                                         # (an extension defined after the login goes on a frame later)
        if values:
            s.lua.execute(VALUES.encode())
        self.addCleanup(lambda: self.assertEqual(len(s.errors()), errors, s.errors()))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def table(self, s, rows):
        for cond, want in rows:
            self.assertIs(self.get(s, f"holds({cond})"), want, cond)

    # ------------------------------------------------------------------------------------------------ the tests

    def test_the_tests_of_a_value(self):
        s = self.start()
        self.table(s, (
            ('{ "demo.n", eq = 5 }', True), ('{ "demo.n", eq = 6 }', False),
            ('{ "demo.n", ne = 6 }', True), ('{ "demo.n", ne = 5 }', False),
            ('{ path = "demo.n", eq = 5 }', True),                                  # the path by name: what JSON can say
            ('{ "demo.s", eq = "x" }', True), ('{ "demo.s", among = { "y", "x" } }', True),
            ('{ "demo.s", among = { "y", "z" } }', False), ('{ "demo.n", among = { 5 } }', True),
            ('{ "demo.any", eq = "one" }', True), ('{ "demo.any", eq = 1 }', False),
            # false is a value; no value is not false
            ('{ "demo.b", eq = false }', True), ('{ "demo.b", has = true }', True), ('{ "demo.b", ne = true }', True),
            ('{ "demo.w.Bank.open", has = false }', True), ('{ "demo.w.Bank.open", has = true }', False),
            ('{ "demo.w.Bank.open", eq = false }', False), ('{ "demo.w.Bank.open", ne = true }', True),
            ('{ "demo.w.Bank.open", ne = false }', True), ('{ "demo.w.Bank.open", among = { false } }', False),
            ('{ "demo.w.Mail.open", eq = true }', True), ('{ "demo.w.Mail.open", ne = true }', False),
            # numbers
            ('{ "demo.n", gt = 4 }', True), ('{ "demo.n", gt = 5 }', False), ('{ "demo.n", lt = 6 }', True),
            ('{ "demo.n", lt = 5 }', False), ('{ "demo.w.Bank.tab", gt = 0 }', False), ('{ "demo.w.Bank.tab", lt = 9 }', False),
            ('{ "demo.n", near = 5.2, within = 0.25 }', True), ('{ "demo.n", near = 5.2, within = 0.1 }', False),
            ('{ "demo.n", near = 5, within = 0 }', True), ('{ "demo.w.Bank.tab", near = 0, within = 100 }', False),
            ('{ "demo.any", gt = 0 }', False),                                      # a string there: not above anything
            # tables: eq compares through, match only the fields given
            ('{ "demo.w.Mail.state.take", eq = { phase = "taking", left = 3 } }', True),
            ('{ "demo.w.Mail.state.take", eq = { phase = "taking" } }', False),
            ('{ "demo.w.Mail.state.take", ne = { phase = "taking" } }', True),
            ('{ "demo.w.Mail.state.take", match = { phase = "taking" } }', True),
            ('{ "demo.w.Mail.state.take", match = { phase = "taking", left = 3 } }', True),
            ('{ "demo.w.Mail.state.take", match = { phase = "taking", left = 2 } }', False),
            ('{ "demo.w.Mail.state.take", match = { phase = "taking", more = true } }', False),
            ('{ "demo.w.Mail.state.take", match = {} }', True), ('{ "demo.w.Bank.state.take", match = {} }', False),
            ('{ "demo.t", match = { items = { { id = 7 } } } }', True),             # a list: by its first items
            ('{ "demo.t", match = { items = { { id = 7 }, { id = 9 } } } }', True),
            ('{ "demo.t", match = { items = { { id = 9 } } } }', False),
            ('{ "demo.t", match = { tags = { "a", "b" } } }', True), ('{ "demo.t", match = { tags = { "b" } } }', False),
            ('{ "demo.t", match = { deep = { a = { b = 1 } } } }', True), ('{ "demo.t", match = { deep = { a = { b = 2 } } } }', False),
            ('{ "demo.t", match = { phase = { "done" } } }', False),                # a table asked where a string is
            ('{ "demo.t", among = { { phase = "x" }, { phase = "done" } } }', False),   # among compares whole values
        ))

    def test_paths_into_a_cell(self):
        s = self.start()
        self.table(s, (
            ('{ "demo.t.phase", eq = "done" }', True), ('{ "demo.t.phase", ne = "done" }', False),
            ('{ "demo.t.phase", among = { "done", "failed" } }', True),
            ('{ "demo.t.items.2.id", eq = 9 }', True), ('{ "demo.t.items.2.id", gt = 8 }', True),      # a list's place
            ('{ "demo.t.items.3", has = false }', True), ('{ "demo.t.items.1", match = { id = 7 } }', True),
            ('{ "demo.t.items", eq = { { id = 7 }, { id = 9 } } }', True),
            ('{ "demo.t.deep.a.b", near = 1, within = 0.5 }', True),
            ('{ "demo.t.nope", has = false }', True), ('{ "demo.t.nope", eq = 1 }', False), ('{ "demo.t.nope", ne = 1 }', True),
            ('{ "demo.t.phase.further", has = false }', True),                      # into a string: nothing there
            ('{ "demo.w.Mail.state.take.left", lt = 4 }', True),
            ('{ "demo.w.Bank.state.take.left", has = false }', True),               # the cell has no value
            ('{ "demo.any.field", has = false }', True),
        ))

    def test_all_any_none(self):
        s = self.start()
        T, F = '{ "demo.n", eq = 5 }', '{ "demo.n", eq = 6 }'
        self.table(s, (
            (f"{{ all = {{ {T} }} }}", True), (f"{{ all = {{ {T}, {T} }} }}", True), (f"{{ all = {{ {T}, {F} }} }}", False),
            (f"{{ any = {{ {F}, {T} }} }}", True), (f"{{ any = {{ {F}, {F} }} }}", False), (f"{{ any = {{ {F} }} }}", False),
            (f"{{ none = {T} }}", False), (f"{{ none = {F} }}", True),
            (f"{{ none = {{ any = {{ {F}, {F} }} }} }}", True),
            (f"{{ all = {{ {T}, {{ any = {{ {F}, {{ none = {F} }} }} }} }} }}", True),
            (f"{{ all = {{ {T}, {{ any = {{ {F}, {{ none = {T} }} }} }} }} }}", False),
            ('{ all = { { "demo.w.Mail.open", eq = true }, { "demo.w.Mail.state.take", match = { phase = "taking" } }, '
             '{ "demo.s", among = { "x", "y" } }, { "demo.facing", near = 1.57, within = 0.1 } } }', True),
        ))

    def test_secret_values(self):
        s = self.start()
        self.do(s, "p:Set('s', '<secret>name', 'a') p:Set('t', { hp = '<secret>hp', n = 1 }, 'a')")
        self.table(s, (
            ('{ "demo.s", has = true }', True), ('{ "demo.s", eq = "name" }', False),
            ('{ "demo.s", eq = { secret = true } }', True),                         # what the tree keeps of it
            ('{ "demo.t.hp", match = { secret = true } }', True), ('{ "demo.t", match = { n = 1 } }', True),
            ('{ "demo.t.hp", gt = 0 }', False),
        ))

    def test_signals(self):
        s = self.start()
        before, seq = self.get(s, "reads"), self.get(s, "S.seq")
        self.table(s, (
            ('{ "demo.facing", near = 1.57, within = 0.1 }', True), ('{ "demo.facing", near = 1.57, within = 0.05 }', False),
            ('{ "demo.facing", gt = 1 }', True), ('{ "demo.facing", lt = 1 }', False), ('{ "demo.facing", eq = 1.5 }', True),
            ('{ "demo.facing", has = true }', True),
            ('{ "demo.at.x", lt = 11 }', True), ('{ "demo.at", match = { y = 20 } }', True), ('{ "demo.at.z", has = false }', True),
        ))
        self.assertEqual(self.get(s, "reads") - before, 6)                          # read when judged, once a leaf
        self.do(s, 'c = Cond.Compile({ all = { { "demo.facing", gt = 1 }, { "demo.at.x", gt = 1 }, { "demo.at.y", gt = 1 }, '
                   '{ "demo.n", gt = 1 } } })')
        self.assertEqual(self.get(s, "c:Signals()"), ["demo.facing", "demo.at"])
        self.assertEqual(self.get(s, "c:Paths()"), ["demo.n"])
        self.do(s, "facing = nil")
        self.table(s, (('{ "demo.facing", has = false }', True), ('{ "demo.facing", near = 0, within = 9 }', False)))
        self.assertEqual(self.get(s, "S.seq"), seq)                                 # nothing of it is recorded

    # ------------------------------------------------------------------------------------------------ edge tests, views

    def test_edge_tests_hold_by_the_record_judged(self):
        s = self.start()
        self.do(s, """
            S:Hold("demo")
            changed = Cond.Compile({ "demo.n", changed = true })
            noted = Cond.Compile({ "demo.msg", note = true })
            red = Cond.Compile({ "demo.msg", note = { level = "error" } })
            phase = Cond.Compile({ "demo.t.phase", changed = true })
            function judge(c) local rec, from = last() return c:Holds(nil, rec, from) end
        """)
        self.assertEqual(self.get(s, "{ changed.edge, noted.edge, Cond.Compile({ 'demo.n', eq = 1 }).edge }"), [True, True, False])
        self.assertEqual(self.get(s, "{ changed:Holds(), noted:Holds(), red:Holds(), phase:Holds() }"), [False] * 4)   # no record: never
        self.do(s, "p:Set('n', 6, 'a')")
        self.assertEqual(self.get(s, "{ judge(changed), judge(noted), judge(phase) }"), [True, False, False])
        self.do(s, "p:Set('s', 'y', 'a')")                                          # another cell's record
        self.assertFalse(self.get(s, "judge(changed)"))
        self.do(s, "p:Set('n', S.NONE, 'a')")                                       # its value gone: a change
        self.assertTrue(self.get(s, "judge(changed)"))
        self.do(s, "p:Note('n', 'ping', 'a')")                                      # a note at it: no change of it
        self.assertEqual(self.get(s, "{ judge(changed), judge(Cond.Compile({ 'demo.n', note = true })) }"), [False, True])
        self.do(s, "p:Note('msg', { level = 'info', text = 'Hello' }, 'a')")
        self.assertEqual(self.get(s, "{ judge(noted), judge(red), judge(changed) }"), [True, False, False])
        self.do(s, "p:Note('msg', { level = 'error', text = 'No' }, 'a')")
        self.assertEqual(self.get(s, "{ judge(noted), judge(red) }"), [True, True])
        self.do(s, "p:Note('msg', nil, 'a')")                                       # a note with no data
        self.assertEqual(self.get(s, "{ judge(noted), judge(red) }"), [True, False])
        # on a path into the cell: the value there is another
        self.do(s, "p:Set('t', { phase = 'done', other = 1 }, 'a')")
        self.assertFalse(self.get(s, "judge(phase)"))                               # the cell changed, phase did not
        self.assertTrue(self.get(s, "judge(Cond.Compile({ 'demo.t', changed = true }))"))
        self.do(s, "p:Set('t', { phase = 'failed', other = 1 }, 'a')")
        self.assertTrue(self.get(s, "judge(phase)"))
        self.do(s, "p:Set('t', S.NONE, 'a')")
        self.assertTrue(self.get(s, "judge(phase)"))
        # joined: by that record only
        self.do(s, "both = Cond.Compile({ all = { { 'demo.s', eq = 'y' }, { 'demo.msg', note = true } } }) "
                   "never = Cond.Compile({ none = { 'demo.msg', note = true } })")
        self.assertEqual(self.get(s, "{ both:Holds(), never:Holds() }"), [False, True])
        self.do(s, "p:Note('msg', 1, 'a')")
        self.assertEqual(self.get(s, "{ judge(both), judge(never) }"), [True, False])

    def test_a_view_laid_over_the_tree(self):
        s = self.start()
        self.do(s, 'c = Cond.Compile({ all = { { "demo.n", eq = 1 }, { "demo.s", eq = "x" } } })')
        self.assertFalse(self.get(s, "c:Holds()"))
        self.assertTrue(self.get(s, "c:Holds({ ['demo.n'] = 1 })"))                 # n from the view, s from the tree
        self.assertFalse(self.get(s, "c:Holds({ ['demo.n'] = 1, ['demo.s'] = S.NONE })"))
        self.assertTrue(self.get(s, "holds({ 'demo.s', has = false }, { ['demo.s'] = S.NONE })"))
        self.assertTrue(self.get(s, "holds({ 'demo.w.Mail.open', eq = false }, { ['demo.w.Mail.open'] = false })"))
        self.assertTrue(self.get(s, "holds({ 'demo.t.phase', eq = 'old' }, { ['demo.t'] = { phase = 'old' } })"))
        before = self.get(s, "reads")
        self.assertTrue(self.get(s, "holds({ 'demo.facing', gt = 3 }, { ['demo.facing'] = 3.1 })"))    # a signal's sample
        self.assertTrue(self.get(s, "holds({ 'demo.at.x', eq = 1 }, { ['demo.at'] = { x = 1 } })"))
        self.assertEqual(self.get(s, "reads"), before)                              # not read

    # ------------------------------------------------------------------------------------------------ compiling

    def test_what_cannot_be_compiled_is_said(self):
        s = self.start()
        for cond, word in (
                ("5", "a condition is a table: a test of one cell such as { \"ui.popup\", has = true }, or all = { conditions }, "
                      "any = { conditions }, none = condition (this is 5 (a number))"),
                ("'demo.n'", "a condition is a table"), ("nil", "a condition is a table"),
                ("{}", "this one names no cell"), ("{ eq = 5 }", "this one names no cell"),
                ("{ { 'demo.n', eq = 5 }, { 'demo.s', eq = 'x' } }", "several conditions are joined by all or any"),
                ("{ 'demo.n' }", "demo.n: the condition has no test: give one of eq, ne, has, among, match, gt, lt, near "
                                 "(with within), changed, note"),
                ("{ 'demo.n', equals = 5 }", "demo.n: no test equals (the tests are eq, ne,"),
                ("{ 'demo.n', eq = 5, gt = 4 }", "demo.n: one test per condition, this has eq, gt; join several with all = { ... }"),
                ("{ 'demo.n', 'demo.s', eq = 5 }", "demo.n: one path per condition"),
                ("{ 'demo.n', path = 'demo.n', eq = 5 }", "the path is given twice"),
                ("{ 'demo.n', eq = 5, within = 1 }", "within goes with near"),
                ("{ 'demo.n', near = 5 }", "near goes with within"), ("{ 'demo.n', near = 5, within = -1 }", "near goes with within"),
                ("{ 'demo.n', near = '5', within = 1 }", "near is a number, not \"5\" (a string)"),
                ("{ 'demo.n', gt = '4' }", "gt is a number, not \"4\" (a string)"), ("{ 'demo.n', lt = {} }", "lt is a number"),
                ("{ 'demo.n', has = 1 }", "has is true or false, not 1 (a number)"),
                ("{ 'demo.n', changed = false }", "changed is true"),
                ("{ 'demo.msg', note = 'error' }", "note is true (any note) or a table of the note's fields"),
                ("{ 'demo.s', among = 'x' }", "among is a list of values, at least one"), ("{ 'demo.s', among = {} }", "among is a list"),
                ("{ 'demo.t', match = 'done' }", "match is a table of the fields to compare"),
                ("{ 'demo.any', eq = print }", "eq is plain data (strings, numbers, true or false, tables of them), not a function"),
                ("{ 'demo.t', match = { f = print } }", "match is plain data"),
                # joins
                ("{ all = {} }", "all: all is a list of conditions, at least one"), ("{ any = 5 }", "any: any is a list of conditions"),
                ("{ all = { 'demo.n', eq = 5 } }", "each in its own table: all = { { path, test }, ... }"),
                ("{ all = { { 'demo.n', eq = 5 } }, any = { { 'demo.n', eq = 5 } } }", "in one table: one of all, any, none per condition"),
                ("{ 'demo.n', eq = 5, all = { { 'demo.s', eq = 'x' } } }", "this one has both"),
                ("{ none = { { 'demo.n', eq = 5 } } }", "none: several conditions are joined by all or any"),
                ("{ none = 5 }", "none: a condition is a table"),
                ("{ all = { { 'demo.n', eq = 5 }, { 'demo.n', eq = '5' } } }", "all[2]: demo.n is a number: eq = \"5\" (a string) never holds"),
                ("{ any = { { 'demo.n', eq = 5 }, { all = { { 'demo.n' } } } } }", "any[2].all[1]: demo.n: the condition has no test"),
                ("{ none = { none = { none = { none = { none = { none = { 'demo.n', eq = 1 } } } } } } }", "conditions nest at most 6 deep"),
                # paths
                ("{ 'a..b', eq = 1 }", "is no path"), ("{ '', eq = 1 }", "names a cell or a signal, such as ui.popup"),
                ("{ 'demo.w.Mail.opn', eq = true }", "demo.w.Mail.opn names no cell or signal: the state branch demo has nothing "
                                                     "there. Next to it: demo.w.*.open, demo.w.*.state.*, demo.w.*.tab "
                                                     "(* stands for one segment)"),
                ("{ 'demo.w.Mail', has = true }", "Next to it: demo.w.*.open, demo.w.*.state.*, demo.w.*.tab"),
                ("{ 'demo.w.Mail.state', has = true }", "Next to it: demo.w.*.state.* (* stands for one segment)"),
                ("{ 'demo.nope', eq = 1 }", "demo.nope names no cell or signal: the state branch demo has nothing there. The branch "
                                            "has: demo.any, demo.at (a signal), demo.b, demo.facing (a signal), demo.hover, "
                                            "demo.msg (takes notes), demo.n, demo.s, demo.t, demo.w.*.open, demo.w.*.state.*, "
                                            "demo.w.*.tab (* stands for one segment)"),
                ("{ 'demo', has = true }", "demo is a state branch, not a cell. In it: demo.any, demo.at (a signal)"),
                ("{ 'nowhere.x', eq = 1 }", "nowhere.x names no cell or signal: no state branch holds it. The branches are: "),
                # what the shape says of the path
                ("{ 'demo.n', eq = '5' }", "demo.n is a number: eq = \"5\" (a string) never holds"),
                ("{ 'demo.b', ne = 'false' }", "demo.b is a boolean: ne = \"false\" (a string) always holds"),
                ("{ 'demo.s', among = { 'x', 2 } }", "demo.s is a string: among has 2 (a number), which it never is"),
                ("{ 'demo.t', eq = 'done' }", "demo.t is a table: eq = \"done\" (a string) never holds"),
                ("{ 'demo.s', match = { a = 1 } }", "demo.s is a string, not a table: match compares a table's fields; use eq"),
                ("{ 'demo.s', gt = 1 }", "demo.s is a string, not a number: gt compares numbers"),
                ("{ 'demo.b', near = 1, within = 1 }", "demo.b is a boolean, not a number: near compares numbers"),
                ("{ 'demo.n.digits', eq = 1 }", "demo.n.digits: the cell is demo.n, a number, which has no fields"),
                ("{ 'demo.w.Mail.open.now', has = true }", "the cell is demo.w.Mail.open, a boolean, which has no fields"),
                ("{ 'demo.msg', eq = 'error' }", "demo.msg takes notes only and has no value: test it with note = true or "
                                                 "note = { fields }, not eq"),
                ("{ 'demo.msg', has = true }", "takes notes only"), ("{ 'demo.msg', changed = true }", "takes notes only"),
                ("{ 'demo.msg.level', note = true }", "the cell is demo.msg, a cell that takes notes, which has no fields"),
                ("{ 'demo.t.phase', note = true }", "a note comes to the cell (demo.t), not to a field in it"),
                ("{ 'demo.facing', changed = true }", "demo.facing is a signal: a signal is not recorded, so changed never holds; "
                                                      "test its value (near with within, gt, lt, eq)"),
                ("{ 'demo.at.x', note = true }", "is a signal")):
            err = self.get(s, f"why({cond})")
            self.assertTrue(err and word in err, f"{cond}: {err}")
        # Compile raises it, at the caller
        err = self.get(s, "fails(function() Cond.Compile({ 'demo.nope', eq = 1 }) end)")
        self.assertIn("condition: demo.nope names no cell or signal", err)
        self.assertIn("demo", self.get(s, "why({ 'nowhere.x', eq = 1 })").split("The branches are: ")[1].split(", "))
        # more paths next to it than are named
        self.do(s, "x = WuxianKit:Extension('x', { title = 'X' }) shape = {} for i = 1, 20 do shape[('c%02d'):format(i)] = 'number' end "
                   "x:Provide('x', { shape = shape })")
        self.assertIn("x.c10, x.c11, x.c12 and 8 more", self.get(s, "why({ 'x.nope', eq = 1 })"))
        many = "{ all = { " + ", ".join("{ 'demo.n', eq = %d }" % i for i in range(33)) + " } }"
        self.assertIn("a condition has at most 32 tests", self.get(s, f"why({many})"))
        # these are taken: the shape cannot say what is inside a table, or in a cell of any type
        for cond in ("{ 'demo.t.phase', gt = 1 }", "{ 'demo.any', gt = 1 }", "{ 'demo.any', match = { a = 1 } }",
                     "{ 'demo.s', eq = { secret = true } }", "{ 'demo.n', note = true }", "{ 'demo.hover.path', changed = true }",
                     "{ 'demo.w.Anything.open', has = false }", "{ path = 'demo.facing', near = 0, within = 0 }"):
            self.assertFalse(self.get(s, f"why({cond})"), cond)

    def test_a_compiled_condition(self):
        s = self.start()
        self.do(s, """
            src = { all = { { "demo.t.phase", eq = "done" }, { "demo.t", match = { tags = { "a" } } }, { "demo.n", gt = 1 },
                { "demo.facing", gt = 1 } } }
            c = Cond.Compile(src)
        """)
        self.assertTrue(self.get(s, "Cond.Compile(c) == c and Cond.Build(c) == c"))   # compiled already: itself
        self.assertEqual(self.get(s, "c:Paths()"), ["demo.t", "demo.n"])            # the cells, each once
        self.assertEqual(self.get(s, "c:Signals()"), ["demo.facing"])
        self.assertEqual(self.get(s, "#c.leaves"), 4)
        self.assertTrue(self.get(s, "c.leaves[1].node == p:Cell('t') and c.leaves[1].rest[1] == 'phase'"))   # looked up once
        self.assertTrue(self.get(s, "c:Holds()"))
        self.do(s, "src.all[3].gt = 100 src.all[2].match.tags[1] = 'z'")            # the source changed afterwards: a copy is kept
        self.assertTrue(self.get(s, "c:Holds()"))
        self.assertEqual(self.get(s, "{ c.cond.all[3].gt, c.cond.all[2].match.tags[1], c.cond ~= src }"), [1, "a", True])
        self.do(s, "p:Set('n', 0, 'a')")
        self.assertFalse(self.get(s, "c:Holds()"))
        # a cell declared and not written yet can be asked for
        self.assertTrue(self.get(s, "holds({ 'demo.w.New.open', ne = true })"))
        self.assertTrue(self.get(s, "S.cells['demo.w.New.open'] ~= nil"))

    def test_looked_up_again_when_a_provider_is_registered_anew(self):
        s = self.start()
        self.do(s, """
            c = Cond.Compile({ any = { { "demo.s", eq = "x" }, { "demo.t.phase", eq = "new" }, { "demo.facing", gt = 2 } } })
            gone = Cond.Compile({ "demo.s", has = false })
            old = c.leaves[1].node
        """)
        self.assertEqual(self.get(s, "{ c:Holds(), gone:Holds() }"), [True, False])
        # the files ran again: a shape where s is no more and t.phase is a cell of its own; the signals are not back yet
        self.do(s, "demo:Provide('demo', { shape = { n = 'number', ['t.phase'] = 'string' } })")
        self.assertEqual(self.get(s, "{ c:Holds(), gone:Holds() }"), [False, True])   # nothing is at demo.s: no value, no error
        self.assertTrue(self.get(s, "old.dead and c.leaves[1].node == nil and c.gen == S.gen"))
        self.assertEqual(self.get(s, "c:Paths()"), ["demo.s", "demo.t.phase", "demo.facing"])   # what names nothing: by its path
        self.assertEqual(self.get(s, "#c:Signals()"), 0)
        self.do(s, "p:Set('t.phase', 'new', 'a')")
        self.assertTrue(self.get(s, "c:Holds()"))                                   # the new cell
        self.assertTrue(self.get(s, "c.leaves[2].node == p:Cell('t.phase') and c.leaves[2].rest == nil"))
        self.do(s, "p:Set('t.phase', 'other', 'a') facing = 3 signals()")           # the signal is registered again
        self.assertTrue(self.get(s, "c:Holds()"))
        self.assertEqual(self.get(s, "c:Signals()"), ["demo.facing"])
        self.do(s, "facing = 1 demo:Provide('demo', { shape = SHAPE }) p:Set('s', 'x', 'a')")   # the first shape again
        self.assertEqual(self.get(s, "{ c:Holds(), gone:Holds() }"), [True, False])
        self.assertTrue(self.get(s, "c.leaves[1].node == p:Cell('s') and c.leaves[1].node ~= old"))
        self.do(s, "demo:Provide('demo', nil)")                                     # taken back: nothing anywhere
        self.assertEqual(self.get(s, "{ c:Holds(), gone:Holds() }"), [False, True])
        self.assertIn("no state branch holds it", self.get(s, "why({ 'demo.s', eq = 'x' })"))   # a new one is refused


if __name__ == "__main__":
    unittest.main()
