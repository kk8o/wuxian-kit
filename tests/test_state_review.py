"""Regressions for the findings of the 12-05 review of the state layer (work/behavior/review-impl.md), under Lua 5.1
in the mock client. One class per finding: M1 (a batch is judged whole), S1 (latches released when an error escapes;
the heartbeat goes through the mailbox), S2 (what an extension subscribes through the lab's facade is its own), S3 (an
event of a state that was left is dropped), S4 (a child started outside the mailbox that ends at once), S5 (the
bridge of the UI guide: compares before it copies, lingers before it stops), S6 (a machine's watches are kept for
the run), and the smaller ones."""
import unittest

from kitmock import Session, lupa, py

SETUP = rb"""
local ns = ...
S, Clock, Cond, M, NS = ns.State, ns.Clock, ns.Cond, ns.Machines, ns
demo = WuxianKit:Extension("demo", { title = "Demo" })
p = demo:Provide("demo", { shape = { n = "number", s = "string", z = "string", b = "boolean", t = "table", msg = "note",
	["w.*.open"] = "boolean" } })
out = {}
function say(...)
	local parts = {}
	for i = 1, select("#", ...) do parts[i] = tostring((select(i, ...))) end
	out[#out + 1] = table.concat(parts, " ")
end
function fails(fn, ...)
	local ok, err = pcall(fn, ...)
	return not ok and tostring(err) or false
end
function cells()
	local n = 0
	for _ in pairs(S.cells) do n = n + 1 end
	return n
end
-- the machines' lines in the core's log since the last look: "what machine#run"
function lines(part)
	local got = {}
	for _, l in ipairs(NS.LogLines(part or "sm")) do got[#got + 1] = tostring(l.what) .. " " .. tostring(l.machine) .. "#" .. tostring(l.run) end
	for i = #NS.logs, 1, -1 do NS.logs[i] = nil end
	return got
end
BOTH = { all = { { "demo.n", eq = 2 }, { "demo.s", eq = "a" } } }
"""


class Base(unittest.TestCase):
    lab = ()

    def start(self, errors=0, lab=None):
        s = Session(self, lab=self.lab if lab is None else lab)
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

    def said(self, s):
        got = self.get(s, "out") or []
        self.do(s, "for i = #out, 1, -1 do out[i] = nil end")
        return got


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class M1Batch(Base):
    """a batch (one p:Patch) is judged once its last record is told, with the state as the whole batch left it"""

    def test_a_wait_does_not_end_on_half_a_batch(self):
        s = self.start()
        self.do(s, """
            p:Patch({ n = 1, s = "a" }, "init")
            S:Wait(BOTH, 5, function(r) say("ended", r.ok, r.rec and r.rec.path, r.timeout) end)
            p:Patch({ n = 2, s = "b" }, "both")              -- the tree never had n = 2 with s = "a"
        """)
        self.assertEqual(self.said(s), [])
        self.do(s, """p:Patch({ n = 1, s = "b" }, "back") p:Patch({ n = 2, s = "a" }, "now")""")
        self.assertEqual(self.said(s), ["ended true demo.s nil"])                   # no edge test: the batch's last record
        s.run(6)
        self.assertEqual(self.said(s), [])

    def test_a_watch_is_told_once_for_a_batch(self):
        s = self.start()
        self.do(s, """
            p:Patch({ n = 1, s = "a" }, "init")
            S:Watch(BOTH, function(holds, rec) say("watch", holds, rec and rec.path) end)
            p:Patch({ n = 2, s = "b" }, "both")
        """)
        self.assertEqual(self.said(s), [])
        self.do(s, """p:Patch({ n = 1, s = "c" }, "x") p:Patch({ n = 2, s = "a" }, "now") p:Patch({ n = 3, s = "d" }, "off")""")
        self.assertEqual(self.said(s), ["watch true demo.s", "watch false demo.s"])

    def test_a_replay_judges_batch_by_batch(self):
        s = self.start()
        self.do(s, """
            hold = S:Hold("demo", "test")
            p:Patch({ n = 1, s = "a" }, "init")
            seq = S:Told()
            p:Patch({ n = 2, s = "b" }, "both")
            local _, ended, r = S:Wait(BOTH, 5, nil, { since = seq })
            say("ended", ended)
            S:Unwait(1)
            seq = S:Told()
            p:Patch({ n = 1, s = "c" }, "x") p:Patch({ n = 2, s = "a" }, "now") p:Patch({ n = 3, s = "d" }, "off")
            _, ended, r = S:Wait(BOTH, 5, nil, { since = seq })
            say("ended", ended, r.ok, r.rec.path, r.rec.by)
        """)
        self.assertEqual(self.said(s), ["ended false", "ended true true demo.s now"])

    def test_a_batch_whose_last_record_goes_to_another(self):
        s = self.start()
        self.do(s, """
            p:Patch({ n = 1, z = "a" }, "init")
            S:On("demo.z", function(rec, from, more) say("z", rec.to, more) end)
            S:On("demo.n", function(rec, from, more) say("n", rec.to, more) end)
            S:Wait({ "demo.n", eq = 2 }, 5, function(r) say("ended", r.ok, r.rec.path, S:Get("demo.z")) end)
            p:Patch({ n = 2, z = "b" }, "both")              -- z's record is the batch's last, and not this wait's
        """)
        self.assertEqual(self.said(s), ["n 2 true", "z b false", "ended true demo.n b"])
        self.do(s, "p:Set('n', 7, 'one')")                                          # a record of no batch: more is false
        self.assertEqual(self.said(s), ["n 7 false"])

    def test_an_edge_test_is_judged_by_its_record_with_the_whole_batch(self):
        s = self.start()
        self.do(s, """
            p:Patch({ n = 1, s = "a" }, "init")
            S:Wait({ all = { { "demo.n", changed = true }, { "demo.s", eq = "b" } } }, 5,
                function(r) say("ended", r.ok, r.rec.path) end)
            S:Watch({ all = { { "demo.n", changed = true }, { "demo.s", eq = "b" } } },
                function(holds, rec) say("watch", holds, rec.path) end)
            p:Patch({ n = 2, s = "b" }, "both")
        """)
        self.assertEqual(self.said(s), ["ended true demo.n", "watch true demo.n"])  # the record the edge is about
        self.do(s, "p:Set('s', 'c', 'x') p:Patch({ n = 3, s = 'b' }, 'again')")
        self.assertEqual(self.said(s), ["watch true demo.n"])                       # each such record, no false after it

    def test_a_wait_asks_its_condition_of_the_whole_batch_before_its_fail(self):
        s = self.start()
        self.do(s, """
            p:Patch({ n = 1, s = "a" }, "init")
            S:Wait({ "demo.s", changed = true }, 5, function(r) say("ended", r.ok, r.rec.path) end,
                { fail = { "demo.n", changed = true } })
            p:Patch({ n = 2, s = "b" }, "both")              -- n's record comes first
        """)
        self.assertEqual(self.said(s), ["ended true demo.s"])

    def test_a_machines_when_and_a_watch_over_a_machines_batch(self):
        s = self.start()
        self.do(s, """
            S:Hold("demo", "test")
            p:Patch({ n = 1, s = "a" }, "init")
            Mx = demo:Machine("mx", { initial = "a", states = {
                a = { when = { both = BOTH }, on = { both = function(m) say("when", S:Get("demo.n"), S:Get("demo.s")) end } } } })
            Mx:Start()
            p:Patch({ n = 2, s = "b" }, "both")
        """)
        self.assertEqual(self.said(s), [])
        self.do(s, "p:Patch({ n = 1, s = 'c' }, 'x') p:Patch({ n = 2, s = 'a' }, 'now')")
        self.assertEqual(self.said(s), ["when 2 a"])
        # a machine's start batch: end, phase, run, state: no moment at which phase is running and state the last run's
        self.do(s, """
            A = demo:Machine("a", { initial = "walking", states = {
                walking = { on = { turn = "turning", fin = { done = true } } },
                turning = { on = { fin = { done = true } } } } })
            local r = A:Start() A:Post(r, "turn") A:Post(r, "fin")
            S:Watch({ all = { { "sm.demo.a.phase", eq = "running" }, { "sm.demo.a.state", eq = "turning" } } },
                function(holds, rec) say("watch", holds, rec and rec.path) end)
            r = A:Start()
        """)
        self.assertEqual(self.said(s), [])
        self.do(s, "A:Post(A.cur.run, 'turn')")
        self.assertEqual(self.said(s), ["watch true sm.demo.a.state"])


if __name__ == "__main__":
    unittest.main()
