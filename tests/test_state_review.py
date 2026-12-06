"""Regressions for the findings of the 12-05 review of the state layer (work/behavior/review-impl.md), under Lua 5.1
in the mock client. One class per finding: M1 (a batch is judged whole), S1 (latches released when an error escapes;
the heartbeat goes through the mailbox), S2 (what an extension subscribes through the lab's facade is its own), S3 (an
event of a state that was left is dropped), S4 (a child started outside the mailbox that ends at once), S5 (the UI
guide's branch: compares before it copies, lets go at its next look; K4b took the bridge away, the findings hold of
the branch itself), S6 (a machine's watches are kept for the run), and the smaller ones."""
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
        # (the guide's view hears the ui branch from the login: the subscribers there before the tests' own)
        s.lua.execute(b"BASE_SUBS = #NS.State.subs")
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


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class S1Latches(Base):
    """an error that gets past the protected calls (the client's "script ran too long") leaves no latch set"""

    CUT = """
        local safe = NS.Safe
        NS.Safe = function() error("script ran too long", 0) end
        cut = fails(%s)
        NS.Safe = safe
    """

    def test_the_telling_goes_on_after_a_round_that_was_cut(self):
        s = self.start()
        self.do(s, """
            told = {}
            S:On("demo.n", function(rec) told[#told + 1] = rec.to end)
            c = p:Cell("n")
            c:Set(1, "x")
        """)
        self.do(s, self.CUT % "c.Set, c, 2, 'x'")
        self.assertEqual(self.get(s, "{ cut, S.delivering, S.queue.n - S.queue.done }"), ["script ran too long", False, 0])
        self.do(s, "for i = 3, 12 do c:Set(i, 'x') end")
        self.assertEqual(self.get(s, "told"), [1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])      # (the record that was cut is lost)
        # cut in the middle of a batch: the records not told yet are told at the next frame, with nothing written
        self.do(s, "S:On('demo.s', function(rec) told[#told + 1] = rec.to end) for i = #told, 1, -1 do told[i] = nil end")
        self.do(s, self.CUT % "p.Patch, p, { n = 20, s = 'q' }, 'x'")
        self.assertEqual(self.get(s, "{ cut, S.delivering, S.queue.n - S.queue.done, #told }"), ["script ran too long", False, 1, 0])
        s.run(0.1)
        self.assertEqual(self.get(s, "{ told, S.queue.n }"), [["q"], 0])
        self.do(s, "p:Set('n', 21, 'x')")                                           # and no later record is of that batch
        self.assertEqual(self.get(s, "S:Changes(S.seq - 1).items[1].batch == nil"), True)

    def test_a_batch_that_was_cut_leaves_no_batch_open(self):
        s = self.start()
        self.do(s, """
            S:Hold("demo", "test")
            local commit = S.Commit
            S.Commit = function(...) S.Commit = commit commit(...) error("script ran too long", 0) end
            cut = fails(p.Patch, p, { n = 1, s = "a" }, "x")
            p:Set("z", "later", "x")
        """)
        self.assertEqual(self.get(s, "{ cut, S.batch == nil, S:Changes(S.seq - 1).items[1].batch == nil }"),
                         ["script ran too long", True, True])

    def test_the_mailbox_goes_on_after_an_event_that_was_cut(self):
        s = self.start()
        self.do(s, """
            handled = 0
            Mx = demo:Machine("mx", { initial = "a", states = { a = { on = { e = function() handled = handled + 1 end } } } })
            run = Mx:Start()
            Mx:Post(run, "e")
        """)
        self.do(s, self.CUT % "Mx.Post, Mx, run, 'e'")
        self.assertEqual(self.get(s, "{ cut, M.draining, M.queue.n - M.queue.at, handled }"), ["script ran too long", False, 0, 1])
        self.do(s, "for i = 1, 5 do Mx:Post(run, 'e') end")
        self.assertEqual(self.get(s, "handled"), 6)
        # cut with events still waiting: they are handled at the next frame
        self.do(s, """
            My = demo:Machine("my", { initial = "a", states = { a = { on = {
                two = function(m) m:Post("e") m:Post("e") end, e = function() handled = handled + 1 end } } } })
            run = My:Start()
            handled = 0
            local safe, n = NS.Safe, 0
            NS.Safe = function(...) n = n + 1 if n == 2 then error("script ran too long", 0) end return safe(...) end
            cut = fails(My.Post, My, run, "two")
            NS.Safe = safe
        """)
        self.assertEqual(self.get(s, "{ cut, M.draining, M.queue.n - M.queue.at, handled }"), ["script ran too long", False, 1, 0])
        s.run(0.1)
        self.assertEqual(self.get(s, "{ M.queue.n, handled }"), [0, 1])

    def test_a_frame_of_the_clock_that_was_cut_loses_no_timer(self):
        s = self.start()
        self.do(s, """
            fired = {}
            for i = 1, 3 do Clock:After(0.08, function() fired[#fired + 1] = i end) end
            every = Clock:Every(0.08, function() fired[#fired + 1] = "every" end)
        """)
        s.run(0.05)
        self.do(s, "safe = NS.Safe NS.Safe = function() error('script ran too long', 0) end")
        with self.assertRaises(lupa.LuaError):
            s.run(0.05)
        self.do(s, "NS.Safe = safe")
        self.assertEqual(self.get(s, "{ #fired, Clock.k > 0, Clock.awake }"), [0, True, True])
        s.run(0.05)
        self.assertEqual(self.get(s, "fired"), [2, 3, "every"])                     # (the one that was cut is lost)
        self.assertEqual(self.get(s, "{ Clock.k, Clock:Count() }"), [0, 1])
        s.run(0.05)
        self.assertEqual(self.get(s, "fired"), [2, 3, "every", "every"])            # the periodic one is set once, not twice
        self.do(s, "every:Cancel()")
        self.assertEqual(self.get(s, "{ Clock:Count(), Clock.awake }"), [0, False])

    def test_the_heartbeat_goes_through_the_mailbox(self):
        s = self.start()
        self.do(s, """
            S:Hold("sm", "test")
            Mb = demo:Machine("mb", { beat = 1, initial = "a", states = { a = { on = { fin = { done = true } } } } })
            run = Mb:Start()
        """)
        s.run(2.5)
        self.assertEqual(self.get(s, "S:Get('sm.demo.mb.beat')"), 2)
        self.do(s, "M.draining = true")                                             # a mailbox that does not move
        s.run(3)
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.mb.beat'), M.queue.n - M.queue.at }"), [2, 3])
        self.do(s, "M.draining = false M.Drain()")
        self.assertEqual(self.get(s, "S:Get('sm.demo.mb.beat')"), 5)
        s.run(5)
        self.assertEqual(self.get(s, "S:Get('sm.demo.mb.beat')"), 10)
        self.do(s, "Mb:Post(run, 'fin')")
        s.run(3)
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.mb.beat'), M.queue.n }"), [10, 0])


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class S3LeftState(Base):
    """what a state posts by itself is dropped once the state was left"""

    def test_a_when_of_the_state_that_was_left(self):
        s = self.start()
        self.do(s, """
            Mx = demo:Machine("mx", { initial = "a", states = {
                a = { when = { stuck = { "demo.b", eq = true } },
                    on = { poke = function(m) m:Post("go") p:Set("b", true, "x") end, go = "b",
                        stuck = { fail = "blocked", detail = "a was stuck" } } },
                b = { when = { stuck = { "demo.n", eq = 99 } },          -- b's own: never true here
                    on = { stuck = { fail = "blocked", detail = "b was stuck" }, back = "a" } } } })
            run = Mx:Start()
            lines()
            Mx:Post(run, "poke")
        """)
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.mx.state'), S:Get('sm.demo.mx.phase') }"), ["b", "running"])
        self.assertIn("the event stuck: the state a it came from was left", self.get(s, "NS.LogLines('sm')[1].text"))
        self.assertEqual(self.get(s, "lines()"), ["dropped demo.mx#1"])
        # b's own when still fails the run, and a entered again gets its own
        self.do(s, "Mx:Post(run, 'back')")
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.mx.phase'), S:Get('sm.demo.mx.end').detail }"), ["failed", "a was stuck"])

    def test_a_timer_of_the_state_that_was_left(self):
        s = self.start()
        self.do(s, """
            -- more events than the budget in one go: the rest waits for the next frame, and a's after is due by then
            My = demo:Machine("my", { initial = "a", states = {
                a = { after = { timeout = 0.05 }, on = { spin = function() end, go = "b", again = "a",
                    timeout = { fail = "timeout", detail = "a's 0.05 s" } } },
                b = { after = { timeout = 60 }, on = { spin = function() end,
                    timeout = { fail = "timeout", detail = "b's 60 s" } } } } })
            run = My:Start()
            M.draining = true                                -- (the mailbox busy: what comes waits its turn)
            My:Post(run, "again")
        """)
        s.run(0.1)                                                                  # a's timeout is posted behind it
        self.do(s, "lines() M.draining = false M.Drain()")
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.my.state'), S:Get('sm.demo.my.phase') }"), ["a", "running"])
        self.assertEqual(self.get(s, "lines()"), ["dropped demo.my#1"])             # a was left and entered again
        self.do(s, "M.draining = true My:Post(run, 'go')")
        s.run(0.1)                                                                  # the timeout of a's second time
        self.do(s, "M.draining = false M.Drain()")
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.my.state'), S:Get('sm.demo.my.phase') }"), ["b", "running"])
        self.assertEqual(self.get(s, "lines()"), ["dropped demo.my#1"])
        s.run(1)
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.my.state'), S:Get('sm.demo.my.phase') }"), ["b", "running"])
        self.do(s, "run = My:Start(nil, nil, true)")                                # a state that is not left: its own timer
        s.run(0.2)
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.my.phase'), S:Get('sm.demo.my.end').detail }"), ["failed", "a's 0.05 s"])


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class S4Child(Base):
    """a child started while the mailbox is idle that ends at once still reaches its parent"""

    def test_await_and_the_child_event(self):
        s = self.start()
        self.do(s, """
            Child = demo:Machine("child", { initial = "x", states = { x = { when = { boom = { "nowhere.at.all", eq = 1 } },
                on = { boom = { done = true } } } } })               -- its condition names nothing: it fails as it starts
            Parent = demo:Machine("parent", { initial = "idle", states = {
                idle = { on = { go = "work", child = function(m, ev) say("child event", ev.data.run, ev.data.phase) end } },
                work = { activity = function(m)
                        local info = m:Await(m.data.kid)
                        say("await", info.phase, info.reason)
                        m:Post("fin")
                    end,
                    on = { fin = { done = true } } } } })
            run = Parent:Start()
            local m = Parent.cur
            m.data.kid = m:Start("demo.child")               -- outside the mailbox, as an extension's own handler would
            say("child", m.data.kid, S:Get("sm.demo.child.phase"))
            Parent:Post(run, "go")
        """)
        self.assertEqual(self.said(s), ["child event 1 failed", "child 1 failed", "await failed error"])
        self.assertEqual(self.get(s, "S:Get('sm.demo.parent.phase')"), "done")


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class S2Owned(Base):
    """what an extension subscribes through the lab's facade is its own: replaced on a hot reload, gone when it goes off"""
    lab = ("state",)

    FILE = """
        function file()                                  -- the extension's file, as 无限工坊's load runs it
            local ext = WuxianKit:Extension("other", { title = "Other" })
            local State = WuxianKit:Lab("state")
            State:On(ext, "demo.n", function(rec) heard[#heard + 1] = "on" end)
            State:Watch(ext, { "demo.n", gt = 100 }, function(holds) heard[#heard + 1] = "watch" end)
            State:Wait(ext, { "demo.n", eq = 500 }, 60, function(r) heard[#heard + 1] = "wait" end)
            State:Lease(ext, "demo.w", 60)
            if State.Tick then State:Tick(ext, "demo.facing", 0.1, function() ticks = ticks + 1 end) end
            if not kept then                             -- registered once, behind a guard of its own
                kept = State:On(ext, "demo.s", function(rec) heard[#heard + 1] = "kept" end)
            end
        end
        heard, ticks = {}, 0
        p:Signal("facing", { read = function() return 1 end })
        State = WuxianKit:Lab("state")
        function took() local n = 0 for _, o in ipairs(S.owned[NS.extensions.other] or {}) do n = n + 1 end return n end
    """

    def take(self, s):
        got = self.get(s, "heard") or []
        self.do(s, "for i = #heard, 1, -1 do heard[i] = nil end")
        return got

    def test_a_hot_reload_replaces_and_going_off_gives_back(self):
        s = self.start()
        self.do(s, self.FILE + " file()")
        s.run(0.1)                                                                  # (its window closes, it goes on)
        self.do(s, "p:Set('n', 1, 'x') p:Set('s', 'a', 'x')")
        self.assertEqual(self.take(s), ["on", "kept"])
        self.assertEqual(self.get(s, "{ took(), #S.subs - BASE_SUBS, #S.wants }"), [6, 4, 6])   # subs: on, the watch's, the wait's, kept; wants: + the lease, the tick
        self.do(s, "file()")
        s.run(0.1)
        self.do(s, "file()")                                                        # two hot reloads
        s.run(0.1)
        self.do(s, "ticks = 0 p:Set('n', 2, 'x') p:Set('s', 'b', 'x')")
        self.assertEqual(self.take(s), ["on", "kept"])                              # once each: the earlier runs' are gone
        self.assertEqual(self.get(s, "{ took(), #S.subs - BASE_SUBS, #S.wants }"), [6, 4, 6])
        s.run(1)
        self.assertEqual(self.get(s, "ticks"), 10)
        self.do(s, "p:Set('n', 500, 'x')")
        self.assertEqual(self.take(s), ["on", "watch", "wait"])                     # one watch, one wait
        # what was registered at run time (in no run) stays through a reload
        self.do(s, "p:Set('n', 4, 'x')")
        self.assertEqual(self.take(s), ["on", "watch"])
        self.do(s, "late = State:On(NS.extensions.other, 'demo.b', function() heard[#heard + 1] = 'late' end) file()")
        s.run(0.1)
        self.do(s, "p:Set('b', true, 'x')")
        self.assertEqual(self.take(s), ["late"])
        # its extension goes off: all of it is given back
        self.do(s, "NS.Switch('other', false) ticks = 0 p:Set('n', 3, 'x') p:Set('s', 'c', 'x') p:Set('b', false, 'x')")
        s.run(1)
        self.assertEqual((self.take(s), self.get(s, "ticks")), ([], 0))
        self.assertEqual(self.get(s, "{ took(), #S.subs - BASE_SUBS, #S.wants, p:Wanted(), next(S.waits) == nil, next(S.leases) == nil, "
                                     "Clock:Count() }"), [0, 0, 0, False, True, True, 0])
        # while it is switched off nothing is taken; back on, its setup (or its file) subscribes again
        self.assertEqual(self.get(s, "{ State:On(NS.extensions.other, 'demo.n', function() end) == nil, #S.subs - BASE_SUBS }"), [True, 0])
        self.do(s, "NS.Switch('other', true) file()")
        s.run(0.1)
        self.do(s, "p:Set('n', 5, 'x')")
        self.assertEqual(self.take(s), ["on"])

    def test_what_it_ended_itself_is_forgotten_and_the_owner_is_an_extension(self):
        s = self.start()
        self.do(s, self.FILE + """
            other = WuxianKit:Extension("other", { title = "Other" })
        """)
        s.run(0.1)
        self.do(s, """
            for i = 1, 50 do
                local t = State:On(other, "demo.n", function() end)
                State:Off(t)
                State:Wait(other, { "demo.n", eq = -1 }, 0.01)
            end
        """)
        s.run(0.5)
        self.do(s, "t = State:On(other, 'demo.n', function() end)")
        self.assertEqual(self.get(s, "took()"), 1)
        self.assertIn("ext is the extension that subscribes", self.get(s, "fails(State.On, State, 'demo.n', function() end)"))
        self.assertIn("ext is the extension that subscribes", self.get(s, "fails(State.Watch, State, { 'demo.n', eq = 1 }, print)"))
        # the core's own subscriptions have no owner and stay
        self.do(s, "mine = S:On('demo.n', function() heard[#heard + 1] = 'core' end) NS.Switch('other', false) p:Set('n', 9, 'x')")
        self.assertEqual(self.take(s), ["core"])


# a window whose choice has a list of 14 rows of 6 fields (an auction house's results) and a small field that changes;
# measure(n, fn): the bytes fn makes, with the protected calls as the game's (xpcall hands arguments on: no closure)
FEED = rb"""
local ns = ...
Clock = ns.Clock
__rows = {}
for i = 1, 14 do __rows[i] = { id = i, name = "Item " .. i, count = i, price = i * 100, owner = "Someone", left = 2 } end
__page = 1
T:Window('LooseFrame', {})
T:Panel('LooseFrame', function() return { page = __page, results = __rows, search = { text = "linen", exact = false } } end)
LooseFrame:Show()
function measure(n, fn)
	local audit, try, safe = S.audit, NS.Try, NS.Safe
	S.audit = nil
	NS.Try = function(f, ...) return pcall(f, ...) end
	NS.Safe = function(f, ...) return (pcall(f, ...)) end
	collectgarbage() collectgarbage()
	collectgarbage("stop")
	local before = collectgarbage("count")
	for i = 1, n do fn(i) end
	local after = collectgarbage("count")
	collectgarbage("restart")
	S.audit, NS.Try, NS.Safe = audit, try, safe
	return (after - before) * 1024 / n
end
reads = 0
local state = T.State
T.State = function(...) reads = reads + 1 return state(...) end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class S5Feed(unittest.TestCase):
    """the UI guide's branch ui (Extensions/Guide/State.lua's probes, Changes.lua's view; K4a's bridge StateFeed.lua is
    gone): it compares before it copies, and the view lets go of the branch at its next look"""

    def start(self, lab=()):
        import test_guide_ui as tg
        s = Session(self, lab=lab)
        s.lua.execute(tg.SETUP)
        s.lua.execute(tg.HELPERS, s.ns)
        s.login()
        s.run(1)
        s.lua.execute(FEED, s.ns)
        s.run(0.2)
        self.do(s, "wr = 0 local q = NS.Probe.Lookup(T.ui, 'window.*') local read = q.def.read "
                   "q.def.read = function(...) wr = wr + 1 return read(...) end")   # (the windows' reads)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def take(self, s):
        got = self.get(s, "log") or []
        self.do(s, "for i = #log, 1, -1 do log[i] = nil end")
        return [(r["path"][3:], "gone" if r.get("gone") else r.get("to"), r.get("by")) for r in got]

    def held(self, s):
        """whether the guide's view holds the whole branch (the stream records)"""
        return self.get(s, "T.view.holds[''] ~= nil")

    def test_what_did_not_change_is_neither_copied_nor_written(self):
        s = self.start()
        self.do(s, "all = hear('ui')")
        s.frame()
        self.take(s)
        self.do(s, """
            panel = measure(50, function() return T.PanelState(LooseFrame) end)        -- the panel's own read
            same = measure(50, function(i) T.Choices('x', true) end)                     -- read, nothing changed
            fed = measure(50, function(i) __page = __page + 1 T.Choices('x', true) end)  -- read, one value changed
        """)
        got = self.take(s)
        self.assertEqual((len(got), {r[0] for r in got}), (50, {"window.LooseFrame.state.page"}))   # one record each
        # a window with 90 values: read and compared, nothing copied (here: the panel's read 6.4 KB, the probe's 7.5)
        self.assertLess(self.get(s, "same - panel"), 1500)
        # one of them changed: its record, the guide's item and what the subscriber makes of it (~2.4 KB)
        self.assertLess(self.get(s, "fed - same"), 3000)
        # a list that did change is written whole, a field that went is gone, a new one comes
        self.do(s, "__rows[7] = { id = 7, name = 'Other', count = 1, price = 5, owner = 'Me', left = 1 } "
                   "T:Panel('LooseFrame', function() return { page = __page, results = __rows, sort = 'price' } end) "
                   "T.Choices('x', true)")
        got = self.take(s)
        self.assertEqual([(r[0], r[1] if not isinstance(r[1], (dict, list)) else "table") for r in got],
                         [("window.LooseFrame.state.results", "table"), ("window.LooseFrame.state.search", "gone"),
                          ("window.LooseFrame.state.sort", "price")])
        self.assertEqual(self.get(s, "S:Get('ui.window.LooseFrame.state.results.7.name')"), "Other")
        self.assertTrue(self.get(s, "S:Get('ui.window.LooseFrame.state.results') ~= __rows"))   # the tree's own copy
        # at rest, the panel open (held: its adapter reads it): a read of its cell reads nothing; nothing read each
        # second either (the panels' poll runs only while the stream records: 12-05, ~9 KB a second at the AH)
        self.do(s, "S:Off(all)")
        s.run(1.1)
        self.assertFalse(self.held(s))
        self.do(s, "rest = measure(1, function() return S:Get('ui.window.LooseFrame.open') end) wr = 0")
        self.assertLess(self.get(s, "rest"), 100)
        self.do(s, "collectgarbage() collectgarbage() collectgarbage('stop') k0 = collectgarbage('count')")
        s.run(10)
        self.do(s, "k1 = collectgarbage('count') collectgarbage('restart')")
        self.assertEqual(self.get(s, "wr"), 0)
        self.assertLess(self.get(s, "(k1 - k0) * 1024 / 10"), 1000)                 # (the mock's own clock)

    def test_it_lets_go_at_its_next_look(self):
        s = self.start()
        self.assertFalse(self.held(s))
        # a hold of the tree is no reader of the guide: the view holds nothing more, the stream does not record (the
        # windows' probe runs already for the open panel: nothing read anew)
        self.do(s, "w = S:Hold('ui.window.LooseFrame.open', 'test')")
        self.assertEqual((self.held(s), self.get(s, "T:Recording()"), self.get(s, "wr")), (False, False, 0))
        self.do(s, "S:Off(w)")
        # a reader of the guide: held, the stream records
        self.do(s, "w = T:On('*', function() end)")
        self.assertEqual((self.held(s), self.get(s, "T:Recording()"), self.get(s, "wr")), (True, True, 0))
        # the last reader gone: the view holds on until its next look (each second); one who comes within it finds it
        # held, nothing read anew
        self.do(s, "T:Off(w)")
        self.assertEqual((self.held(s), self.get(s, "T:Recording()")), (True, False))
        s.run(0.5)
        self.do(s, "__page = 77 T.Choices('x', true)")
        self.assertEqual((self.get(s, "wr"), self.get(s, "S:Get('ui.window.LooseFrame.state.page')")), (1, 77))
        self.do(s, "all = hear('ui') w = T:On('*', function() end) wr = 0")
        s.run(4)
        self.assertEqual((self.held(s), self.get(s, "wr"), self.get(s, "#log")), (True, 4, 0))   # the poll, no seed
        self.do(s, "S:Off(all) T:Off(w)")
        s.run(1.1)
        self.assertFalse(self.held(s))
        # waits of the tree that follow each other: no hold of the view, nothing read for any of them
        self.do(s, "wr = 0 for i = 1, 20 do local id = S:Wait({ 'ui.window.MerchantFrame.open', eq = true }, 5) S:Unwait(id) end")
        self.assertEqual((self.held(s), self.get(s, "wr")), (False, 0))
        s.run(1.1)
        self.assertEqual((self.held(s), self.get(s, "T:Recording()")), (False, False))
        # a wait at rest reads its cell and holds it: the panel gone, it ends
        self.do(s, "id = S:Wait({ 'ui.window.LooseFrame.open', has = false }, 5, function(r) ended = r.ok end)")
        self.assertIs(self.get(s, "S:Get('ui.window.LooseFrame.open')"), True)
        self.do(s, "LooseFrame:Hide()")
        s.frame()
        self.assertEqual(self.get(s, "ended"), True)

    def test_the_branch_going_while_it_is_held(self):
        import test_guide_ui as tg
        s = self.start()
        guide = s.ns[b"extensions"][b"guide"]
        self.do(s, "w = T:On('*', function() end) T:Off(w)")                       # (held until its next look)
        self.assertTrue(self.held(s))
        s.ns[b"Disable"](guide)                                                     # the guide off: at once
        self.assertFalse(self.held(s))
        self.assertEqual(self.get(s, "next(T.ui.wanted)"), None)
        s.ns[b"Enable"](guide)
        s.run(0.1)
        self.do(s, "w = T:On('*', function() end) T:Off(w)")
        self.assertTrue(self.held(s))
        tg.GuideUi.rerun(self, s, "State.lua", "Changes.lua")                       # a hot reload: the run before lets go
        s.run(1.1)
        self.assertFalse(self.held(s))
        self.do(s, "LooseFrame:Hide()")
        s.frame()
        self.assertEqual(self.get(s, "S:Get('ui.window.LooseFrame.open') == nil"), True)
        self.do(s, "log = {} hear('ui') LooseFrame:Show()")
        s.frame()
        self.assertEqual(len([r for r in self.take(s) if r[0] == "window.LooseFrame.open"]), 1)   # once, by the new run

    def test_a_read_from_outside_at_rest_is_right_and_leaves_no_cell(self):
        s = self.start(lab=("state",))
        self.do(s, """
            LooseFrame:Hide()                                -- (nothing held: at rest)
            function get(path) return WuxianKit:Call("lab.state.get", { path = path }) end
            function count() local n, st = 0, 0 for _ in pairs(S.cells) do n = n + 1 end for _ in pairs(S.stales) do st = st + 1 end return n, st end
        """)
        s.run(0.1)
        self.do(s, """
            S:Get("ui.popup")                                -- (a read at rest)
            n0, st0 = count()
            SpecialFrame:Show()                              -- opened at rest, never named before
        """)
        self.assertFalse(self.held(s))
        self.assertEqual(self.get(s, "get('ui.window.SpecialFrame.open')"), {"value": True, "seq": self.get(s, "S.seq")})
        s.run(0.1)
        self.do(s, "n1, st1 = count() for i = 1, 300 do if get('ui.window.NoSuch' .. i .. '.open').none ~= true then error('none') end end "
                   "n2, st2 = count()")
        self.assertEqual((self.get(s, "{ n2 - n1, st2 - st1 }"), self.held(s)), ([0, 0], False))

    def test_a_secret_value_is_judged_before_anything_is_asked_of_it(self):
        s = self.start()
        self.do(s, "all = hear('ui') __cursor = { 'money', '<secret>5' }")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual(self.get(s, "(S:Snapshot('ui.cursor'))"), {"type": "money", "secret": True})
        self.take(s)
        self.do(s, "__cursor = { 'money', '<secret>7' }")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual(self.take(s), [])                                          # a secret is a secret: nothing changed


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class S6Kept(Base):
    """a machine keeps the watches of its states' when for the run: entering a state again makes nothing anew"""

    def test_the_watches_of_a_state_are_kept_for_the_run(self):
        s = self.start()
        self.do(s, """
            reads = 0
            p:Signal("facing", { read = function() reads = reads + 1 return 1 end })
            Mx = demo:Machine("mx", { initial = "a", states = {
                a = { when = { odd = { "demo.b", eq = true }, turned = { "demo.facing", gt = 2 } },
                    on = { odd = function(m, ev) say("odd", ev.cause ~= nil) end, turned = function() end, go = "b" } },
                b = { when = { big = { "demo.n", gt = 10 } }, on = { big = function() say("big") end, go = "a" } } } })
            run = Mx:Start()
            Mx:Post(run, "go") Mx:Post(run, "go")            -- each state entered once
            made, tokens, ver = S.watchn, S.token, S.ver
            for i = 1, 50 do Mx:Post(run, "go") Mx:Post(run, "go") end
        """)
        self.assertEqual(self.get(s, "{ S.watchn - made, S.token - tokens, S.ver - ver }"), [0, 0, 0])
        # the state the run is not in: its when stands still (no event, its signal not sampled), its cells stay recorded
        self.do(s, "Mx:Post(run, 'go') reads = 0 p:Set('b', true, 'x')")
        s.run(1)
        self.assertEqual((self.said(s), self.get(s, "reads"), self.get(s, "p:Cell('b'):Wanted()")), ([], 0, True))
        self.do(s, "p:Set('n', 11, 'x')")
        self.assertEqual(self.said(s), ["big"])
        # entered again: true as it is entered (no record: no cause), then by each record
        self.do(s, "Mx:Post(run, 'go')")
        self.assertEqual(self.said(s), ["odd false"])
        s.run(0.5)
        self.assertGreaterEqual(self.get(s, "reads"), 4)                            # its signal is sampled again
        self.do(s, "p:Set('n', 12, 'x') p:Set('b', false, 'x') p:Set('b', true, 'x')")
        self.assertEqual(self.said(s), ["odd true"])
        # what was written while it stood still is no event to it
        self.do(s, "p:Set('n', 1, 'x') Mx:Post(run, 'go') p:Set('b', false, 'x') p:Set('b', true, 'x') p:Set('b', false, 'x') "
                   "Mx:Post(run, 'go') p:Set('n', 20, 'x')")
        self.assertEqual(self.said(s), [])
        # the run ends: nothing is watched, nothing wanted for it
        self.do(s, "Mx:Cancel(run) reads = 0")
        s.run(0.5)
        self.assertEqual(self.get(s, "{ next(S.watchers) == nil, #S.subs - BASE_SUBS, #S.wants, p:Wanted(), reads }"), [True, 0, 0, False, 0])
        self.do(s, "run = Mx:Start() p:Set('b', true, 'x')")                        # the next run makes its own
        self.assertEqual(self.said(s), ["odd true"])

    def test_a_subscription_to_one_cell_leaves_the_other_cells_lists(self):
        s = self.start()
        self.do(s, """
            S:On("demo.s", function() end)
            p:Set("s", "a", "x") p:Set("n", 1, "x")
            list, ver = p:Cell("s").subs, S.ver
            for i = 1, 20 do
                local id = S:Wait({ "demo.n", eq = -1 }, 5)
                p:Set("n", i + 1, "x") p:Set("s", "b" .. i, "x")
                S:Unwait(id)
            end
            heard = 0
            local t = S:On("demo.n", function() heard = heard + 1 end)
            p:Set("n", 100, "x")
            S:Off(t)
            p:Set("n", 101, "x")
        """)
        self.assertEqual(self.get(s, "{ S.ver == ver, p:Cell('s').subs == list, heard, p:Cell('n'):Wanted() }"),
                         [True, True, 1, False])
        self.do(s, "h = S:Hold('demo', 'x')")                                       # a branch: every cell's list is made anew
        self.assertEqual(self.get(s, "{ S.ver > ver, p:Cell('n'):Wanted() }"), [True, True])


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Promised(Base):
    """what 无限工坊 is promised of a machine's cells (its executors tell by it which run a pub cell is of): the batch
    that starts a run writes run and leaves end with no value; the batch that ends it, another one, writes end with
    the final phase. And the answers { wait, seq, epoch } of the two wait capabilities"""
    lab = ("state", "sm")

    RECORD = """
        batches = {}                                     -- each batch as told: { by, more (as told with its records), cells }
        S:On("sm.demo", function(rec, from, more)
            local b = batches[#batches]
            if not (b and rec.batch and b.batch == rec.batch) then
                b = { batch = rec.batch or false, by = rec.by, more = "", cells = {} }
                batches[#batches + 1] = b
            end
            b.more = b.more .. (more and "+" or ".")
            b.cells[rec.path:gsub("^sm%.demo%.", "")] = rec.gone and "gone" or (type(rec.to) == "table" and (rec.to.reason or "table") or rec.to)
        end)
        function took()
            local out = {}
            for i, b in ipairs(batches) do out[i] = { by = b.by, more = b.more, cells = b.cells } end
            batches = {}
            return out
        end
    """

    def cells(self, s):
        return [b["cells"] for b in self.get(s, "took()")]

    def test_the_batch_that_starts_a_run_and_the_batch_that_ends_it(self):
        s = self.start()
        self.do(s, self.RECORD + """
            D = demo:Machine("d", { beat = 1, initial = "a", states = {
                a = { enter = function(m) m:Publish("keys", { W = true }) end, exit = function(m) m:Publish("keys", {}) end,
                    on = { fin = { done = "arrived" }, bad = { fail = "timeout" } } } } })
            run = D:Start()
        """)
        got = self.get(s, "took()")
        self.assertEqual([b["cells"] for b in got], [{"d.run": 1, "d.phase": "running", "d.state": "a", "d.beat": 0, "d.pub.keys": "table"}])
        self.assertEqual(got[0]["more"], "++++.")                                    # one batch: more until its last record
        self.do(s, "D:Post(run, 'fin')")
        self.assertEqual(self.cells(s), [{"d.phase": "done", "d.end": "done", "d.pub.keys": "table"}])
        # the next run: run written, end gone, with what the run before left, in one batch; its end another batch
        self.do(s, "run = D:Start() D:Post(run, 'bad')")
        self.assertEqual(self.cells(s), [
            {"d.run": 2, "d.end": "gone", "d.phase": "running", "d.pub.keys": "table"},
            {"d.phase": "failed", "d.end": "timeout", "d.pub.keys": "table"}])
        # replaced by a restart: the old run's end batch, then the new run's start batch
        self.do(s, "run = D:Start() took() run = D:Start(nil, nil, true)")
        self.assertEqual(self.cells(s), [
            {"d.phase": "cancelled", "d.end": "replaced", "d.pub.keys": "table"},
            {"d.run": 4, "d.end": "gone", "d.phase": "running", "d.pub.keys": "table"}])
        self.do(s, "D:Cancel(run) took()")

    def test_a_run_that_ends_as_it_starts_has_both_batches(self):
        s = self.start()
        self.do(s, self.RECORD + """
            B = demo:Machine("b", { initial = "x", states = { x = { when = { boom = { "nowhere.at.all", eq = 1 } },
                on = { boom = { done = true } } } } })       -- its condition does not compile: each start fails
            B:Start()
        """)
        self.assertEqual(self.cells(s), [{"b.run": 1}, {"b.phase": "failed", "b.end": "error"}])
        self.do(s, "B:Start()")                              # the same end again: still written, in a batch of its own
        self.assertEqual(self.cells(s), [{"b.run": 2, "b.end": "gone", "b.phase": "gone"}, {"b.phase": "failed", "b.end": "error"}])
        # a hook of its first state defines the machine anew: the run ends replaced before its first batch was written
        self.do(s, """
            spec = { initial = "x", states = { x = { enter = function(m)
                if not again then again = true demo:Machine("r", spec) end
            end } } }
            R = demo:Machine("r", spec)
            R:Start()
        """)
        self.assertEqual(self.cells(s), [{"r.run": 1}, {"r.phase": "cancelled", "r.end": "replaced"}])
        # needs not met: the start batch has run and waiting; the end (blocked) is its own batch
        self.do(s, """
            N = demo:Machine("n", { needs = { when = { "demo.b", eq = true }, timeout = 1 }, initial = "x", states = { x = {} } })
            N:Start()
        """)
        s.run(1.2)
        self.assertEqual(self.cells(s), [{"n.run": 1, "n.phase": "waiting", "n.waiting": "table"},
                                         {"n.phase": "failed", "n.end": "blocked", "n.waiting": "gone"}])

    def test_the_wait_capabilities_answer_the_epoch(self):
        s = self.start()
        self.do(s, """
            W = demo:Machine("w", { initial = "a", states = { a = { on = { fin = { done = true } } } } })
            W:Start()
            a = WuxianKit:Call("lab.state.wait", { ["until"] = { path = "demo.n", eq = 77 }, timeout = 5 })
            b = WuxianKit:Call("lab.sm.wait", { machine = "demo.w", timeout = 5 })
            heard = {}
            WuxianKit:On("kit.state.waited", function(_, d) heard[#heard + 1] = { d.wait, d.epoch } end)
            p:Set("n", 77, "x") W:Post(1, "fin")
        """)
        epoch = self.get(s, "S.epoch")
        self.assertEqual(self.get(s, "{ a, b }"), [{"wait": 1, "seq": self.get(s, "a.seq"), "epoch": epoch},
                                                   {"wait": 2, "seq": self.get(s, "b.seq"), "epoch": epoch}])
        self.assertEqual(self.get(s, "heard"), [[1, epoch], [2, epoch]])            # the event's wait and epoch are the answer's


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Smaller(Base):
    """the review's optional items"""

    def test_10_machines_hear_their_extension_going_off_before_its_branch_empties(self):
        s = self.start()
        self.do(s, """
            p:Set("b", true, "init")
            Mo = demo:Machine("mo", { initial = "a", states = { a = {
                when = { lost = { "demo.b", ne = true } },
                exit = function() say("exit") end,
                on = { lost = function(m) say("lost handled", demo.active, m.phase) end } } } })
            Mo:Start()
            NS.Switch("demo", false)
            say(S:Get("sm.demo.mo.phase"), Mo.cur.phase, Mo.cur.detail)
        """)
        self.assertEqual(self.said(s), ["exit", "nil cancelled extension"])

    def test_1_a_secret_value_is_asked_first(self):
        s = self.start()
        self.do(s, """
            S:Hold("sm", "test")
            Mz = demo:Machine("mz", { initial = "a", states = { a = { on = {
                pub = function(m) m:Publish("hp", "<secret>120") m:Publish("gone", "<secret>1") m:Publish("gone", nil) end,
                fin = function(m) m:Done("<secret>result", "<secret>detail") end } } } })
            run = Mz:Start()
            Mz:Post(run, "pub")
            say(S:Get("sm.demo.mz.pub.hp").secret, S:Get("sm.demo.mz.pub.gone"))
            Mz:Cancel(run, "<secret>why")                    -- a secret detail is none
            say(S:Get("sm.demo.mz.phase"), S:Get("sm.demo.mz.end").detail)
            run = Mz:Start()
            Mz:Post(run, "fin")
            local e = S:Get("sm.demo.mz.end")
            say(e.reason, e.result.secret, e.detail.secret)
            say(M.Detail({ data = { detail = "<secret>x" } }), M.Detail({ data = "plain" }), M.Detail({ data = { detail = "in" } }))
            say(fails(Cond.Compile, { "demo.n", eq = "<secret>5" }))
        """)
        got = self.said(s)
        self.assertEqual(got[:4], ["true nil", "cancelled nil", "done true true", "nil plain in"])
        self.assertIn("eq is plain data (strings, numbers, true or false, tables of them), not a secret value", got[4])

    def test_2_a_read_from_outside_leaves_no_cell(self):
        s = self.start(lab=("state",))
        self.do(s, """
            function get(path) return WuxianKit:Call("lab.state.get", { path = path }) end
            function stales() local n = 0 for _ in pairs(S.stales) do n = n + 1 end return n end
            before, stale = cells(), stales()
            for i = 1, 1000 do
                local a = get("demo.w.Frame" .. i .. ".open")
                if a.none ~= true or a.value ~= nil then error("no value expected") end
            end
            say(cells() - before, stales() - stale)
            say(NS.StateOut.Top("demo.w.Other.open.inside"), NS.StateOut.Top("demo.w"), (S:Snapshot("demo.w.Snap.open")),
                S:Shape("demo.w.Shape.open").cell, cells() - before)
            say(fails(get, "demo.nope"), fails(get, "elsewhere.x"))
            p:Set("w.Real.open", true, "x")
            say(get("demo.w.Real.open").value, get("demo.t.a.b").none)
            say(S:Get("demo.w.Game.open"), cells() - before)             -- (in the game a reader's cell is kept, as before)
        """)
        self.assertEqual(self.said(s), [
            "0 0", "demo.w.Other.open demo.w nil demo.w.Shape.open 0",
            "demo.nope is not in the shape of the state branch demo no state branch holds elsewhere.x",
            "true true", "nil 2"])
        # a provider that hears of cells a reader names (its read) may give one a value: asked, kept only with a value
        self.do(s, """
            world = { Mail = true }
            mine = WuxianKit:Extension("mine", { title = "Mine" })
        """)
        s.run(0.1)
        self.do(s, """
            asked = 0
            q = mine:Provide("mine", { shape = { ["w.*.open"] = "boolean" },
                read = function(ext, cell)
                    asked = asked + 1
                    local name = cell.sub:match("^w%.(.+)%.open$")
                    cell:Stale(function() return world[name] end, "read")
                end })
            before = cells()
            for i = 1, 200 do get("mine.w.Frame" .. i .. ".open") end
            say(asked, cells() - before, stales() - stale)
            say(get("mine.w.Mail.open").value, cells() - before)
        """)
        self.assertEqual(self.said(s), ["200 0 0", "true 1"])

    def test_3_a_write_before_the_extension_is_on_is_said_once(self):
        s = self.start()
        self.do(s, """
            lines("state")
            early = WuxianKit:Extension("early", { title = "Early" })    -- another addon's: on a frame later
            q = early:Provide("early", { shape = { n = "number", msg = "note" } })
            E = early:Machine("m", { initial = "a", states = { a = {} } })
            say(early.active, q:Set("n", 1, "init"), q:Note("msg", {}, "x"), q:Patch({ n = 2 }, "x"), E:Start())
            say(#NS.LogLines("state"), NS.LogLines("state")[1].text)
            say(unpack(lines("sm")))
        """)
        got = self.said(s)
        self.assertEqual(got[0], "nil false false 0 nil off")
        self.assertTrue(got[1].startswith("1 state: a write to the branch early was not taken: its extension early is not on yet"), got[1])
        self.assertEqual(got[2], "early early.m#nil")
        s.run(0.1)
        self.do(s, "lines('state') say(early.active, q:Set('n', 3, 'x'), S:Get('early.n'), E:Start())")
        self.assertEqual(self.said(s), ["true true 3 1"])
        # switched off by the player: not on by intent, nothing is said
        self.do(s, "NS.Switch('early', false) lines('state') q.early, E.early = nil, nil "
                   "say(q:Set('n', 4, 'x'), E:Start(), #NS.LogLines('state'), #NS.LogLines('sm'))")
        self.assertEqual(self.said(s), ["false nil 0 0"])

    def test_7_those_who_wait_for_a_run_that_never_begins_are_told(self):
        s = self.start()
        self.do(s, """
            K = demo:Machine("k", { initial = "x", states = { x = { on = { fin = { done = true } } } } })
            P = demo:Machine("par", { initial = "x", states = { x = {
                enter = function(m)
                    m:Fail("timeout")                       -- the parent's end comes first: the child never begins
                    local run = m:Start("demo.k")
                    say("wait", K:Wait(run, function(info) say("told", info.run, info.phase, info.reason, info.detail) end))
                end } } })
            P:Start()
            say(S:Get("sm.demo.par.phase"), S:Get("sm.demo.k.phase"), K.starting, K:Wait(1, print))
        """)
        self.assertEqual(self.said(s), ["wait false", "told 1 cancelled cancelled parent", "failed nil nil nil no such run"])
        # defined anew, and its extension going off, before the mailbox came to the start
        self.do(s, """
            M.draining = true
            local run = K:Start()
            K:Wait(run, function(info) say("told", info.run, info.phase, info.reason, info.detail) end)
            K = demo:Machine("k", { initial = "x", states = { x = {} } })
            run = K:Start()
            K:Wait(run, function(info) say("told", info.run, info.phase, info.reason, info.detail) end)
            M.draining = false
            NS.Switch("demo", false)
            M.Drain()
        """)
        self.assertEqual(self.said(s), ["told 2 cancelled replaced nil", "told 3 cancelled cancelled extension"])

    def test_8_who_asks_for_a_module_is_looked_at_only_at_first(self):
        s = self.start(lab=("state",))
        self.do(s, """
            stacks = 0
            function debugstack() stacks = stacks + 1 return "Interface/AddOns/SomeAddon/Main.lua:5: in main chunk" end
            for i = 1, 100 do facade = WuxianKit:Lab("state") end
            say(facade ~= nil, stacks, #NS.LogLines("lab"))
            debugstack = nil
        """)
        self.assertEqual(self.said(s), ["true 16 1"])


if __name__ == "__main__":
    unittest.main()
