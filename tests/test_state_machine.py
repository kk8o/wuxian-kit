"""Machines (Core/State/Machine.lua) under Lua 5.1 in the mock client: a spec checked when it is defined; starting and
its args; a transition's order; sub-states; timers and conditions that belong to their state; conditions compiled at
the first start; the mailbox (order, posts while one is handled, the budget, another run's events); activities (the
three waits, dropped when the state is left, an error); paused and resumed; what a run publishes; the cells and their
batches on the tree; how a run ends and who hears of it.
tests/test_state_machine_flow.py has the rest: needs, children, the proposals, the outer events, the heartbeat, the
extension going off, a definition replaced, the capabilities for the lab gate."""
import unittest

from kitmock import Session, lupa, py

SETUP = rb"""
local ns = ...
S, Clock, M, NS = ns.State, ns.Clock, ns.Machines, ns
demo = WuxianKit:Extension("demo", { title = "Demo" })
demo:Scope("mail", "Mail")
p = demo:Provide("demo", { shape = { n = "number", busy = "boolean", msg = "note", t = "table" } })
log = {}
function note(x) log[#log + 1] = x end
function hook(name) return function(m, ev) note(name) end end
function fails(fn, ...)
	local ok, err = pcall(fn, ...)
	return not ok and tostring(err) or false
end
-- two answers as a list (nil: "nil")
function two(a, b) return { a == nil and "nil" or a, b == nil and "nil" or b } end
function show(v)
	if type(v) ~= "table" then return tostring(v) end
	local keys, parts = {}, {}
	for k in pairs(v) do keys[#keys + 1] = k end
	table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
	for i, k in ipairs(keys) do parts[i] = tostring(k) .. "=" .. show(v[k]) end
	return "{" .. table.concat(parts, ",") .. "}"
end
-- the records of sm as they are told, a line for each batch: "by: cell=value, cell=value" (sm.demo. left out)
batches, causes = {}, {}
local last
function record()
	return S:On("sm", function(rec)
		local text = rec.path:gsub("^sm%.demo%.", "") .. "=" .. (rec.gone and "gone" or show(rec.to))
		if rec.batch and rec.batch == last then
			batches[#batches] = batches[#batches] .. ", " .. text
		else
			batches[#batches + 1] = tostring(rec.by) .. ": " .. text
			causes[#batches] = rec.cause or false
		end
		last = rec.batch
	end)
end
-- a machine's cells now
function cells(name) return (S:Snapshot("sm.demo." .. name)) end
-- the machines' lines in the core's log (ns.Log, part "sm"); lines(): since the last look, what they are about
function smlog() return NS.LogLines("sm") end
function lines()
	local out = {}
	for i, l in ipairs(smlog()) do out[i] = l.what .. " " .. tostring(l.machine) .. "#" .. tostring(l.run) end
	for i = #NS.logs, 1, -1 do NS.logs[i] = nil end
	return out
end
-- a -go-> b -fin-> done, b -back-> a; every hook noted
function simple(name, more)
	local spec = { initial = "a", states = {
		a = { enter = hook("a+"), exit = hook("a-"), on = { go = "b" } },
		b = { enter = hook("b+"), exit = hook("b-"), on = { fin = { done = true }, back = "a" } },
	} }
	for k, v in pairs(more or {}) do spec[k] = v end
	return demo:Machine(name, spec)
end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Machines(unittest.TestCase):
    setup = SETUP
    lab = ()                                               # the lab modules that are on (the start capabilities: sm)

    def start(self, errors=0, lab=None):
        s = Session(self, lab=self.lab if lab is None else lab)
        s.login()
        s.run(1)
        s.lua.execute(self.setup, s.ns)
        s.run(0.1)                                         # (an extension defined after the login goes on a frame later)
        self.addCleanup(lambda: self.assertEqual(len(s.errors()), errors, s.errors()))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def lines(self, s):
        """the machines' log since the last look"""
        return self.get(s, "lines()") or []

    def take(self, s, name="log"):
        """what came since the last look"""
        got = self.get(s, name) or []
        self.do(s, f"for i = #{name}, 1, -1 do {name}[i] = nil end")
        return got


class Definition(Machines):
    def test_a_spec_is_checked_when_it_is_defined(self):
        s = self.start()
        ok = "initial = 'a', states = { a = { on = { go = 'b' } }, b = {} }"
        bad = {
            "demo:Machine('Collect', {})": "demo: ext:Machine(name, spec): name is lowercase letters, digits and _",
            "demo:Machine('x', 5)": "demo.x: ext:Machine(name, spec): spec is a table",
            "demo:Machine('x', { " + ok + ", onn = {} })": "demo.x: the spec has no field onn (it has accepts, args, beat",
            "demo:Machine('x', { initial = 'a', states = {} })": "demo.x: states is { name = state }",
            "demo:Machine('x', { initial = 'c', states = { a = {}, b = {} } })":
                "demo.x: initial names one of its states (a, b)",
            "demo:Machine('x', { initial = 'a', states = { a = { entr = print } } })":
                "demo.x: state a has no field entr (it has activity, after, confirm, enter",
            "demo:Machine('x', { initial = 'a', states = { a = { enter = 5 } } })": "demo.x: state a: enter is a function",
            "demo:Machine('x', { initial = 'a', states = { a = { on = { go = 'c' } } } })":
                "demo.x: state a: on.go goes to c, which is no state (a)",
            "demo:Machine('x', { initial = 'a', states = { a = { on = { pause = 'a' } } } })":
                "demo.x: state a: on.pause: cancel, halted, manual, pause, preempted, resume are the runtime's own events",
            "demo:Machine('x', { initial = 'a', states = { a = { on = { go = 5 } } } })":
                "demo.x: state a: on.go is a state's name, a function or { to, guard, action, done, fail }",
            "demo:Machine('x', { initial = 'a', states = { a = { on = { go = { to = 'a', done = true } } } } })":
                "demo.x: state a: on.go has one of to, done and fail",
            "demo:Machine('x', { initial = 'a', states = { a = { on = { go = { guard = print } } } } })":
                "demo.x: state a: on.go has to, done, fail or action",
            "demo:Machine('x', { initial = 'a', states = { a = { on = { go = { fail = 'tired' } } } } })":
                "demo.x: state a: on.go.fail is one of blocked, cancelled, declined, error, expired, halted, lost, manual, "
                "preempted, refused, reload, replaced, timeout (the behaviour's own words go in detail)",
            "demo:Machine('x', { initial = 'a', states = { a = { on = { go = { to = 'a', detail = 'x' } } } } })":
                "demo.x: state a: on.go.detail is a string, beside fail or done = true",
            "demo:Machine('x', { initial = 'a', states = { a = { every = { tick = 0 }, on = { tick = print } } } })":
                "demo.x: state a: every.tick is seconds, above 0",
            "demo:Machine('x', { initial = 'a', states = { a = { every = { tick = 1 } } } })":
                "demo.x: state a: every.tick posts the event tick, and no on of the state has it",
            "demo:Machine('x', { initial = 'a', states = { a = { after = { late = 1 } } } })":
                "demo.x: state a: after.late posts the event late, and no on of the state has it",
            "demo:Machine('x', { initial = 'a', states = { a = { when = { hit = 5 }, on = { hit = print } } } })":
                "demo.x: state a: when is { event = condition }",
            "demo:Machine('x', { initial = 'a', states = { a = { when = { hit = { 'demo.n', eq = 1 } } } } })":
                "demo.x: state a: when.hit posts the event hit, and no on of the state has it",
            "demo:Machine('x', { initial = 'a', states = { a = { confirm = { title = 'Go on' } } } })":
                "demo.x: state a: confirm asks the player, and no on of the state has confirmed",
            "demo:Machine('x', { initial = 'a', states = { a = { confirm = {}, on = { confirmed = 'a' } } } })":
                "demo.x: state a: confirm.title is a text",
            "demo:Machine('x', { initial = 'a', states = { a = { states = { s = { states = { t = {} }, initial = 't' } }, "
            "initial = 's' } } })": "demo.x: state a.s: sub-states go one level deep",
            "demo:Machine('x', { initial = 'a', states = { a = { states = { s = {} } } } })":
                "demo.x: state a: initial names one of its sub-states (s)",
            "demo:Machine('x', { initial = 'a', states = { a = { initial = 's' } } })":
                "demo.x: state a: initial goes with states",
            "demo:Machine('x', { " + ok + ", args = { restart = 'boolean' } })":
                "demo.x: args: restart is the start capability's own",
            "demo:Machine('x', { " + ok + ", args = { sender = 5 } })": "demo.x: args: an argument's spec is a string",
            "demo:Machine('x', { " + ok + ", confirm = { titel = 'x' } })": "demo.x: confirm has no field titel",
            "demo:Machine('x', { " + ok + ", beat = 0 })": "demo.x: beat is seconds, above 0",
            "demo:Machine('x', { " + ok + ", on_manual = 'ignore' })": "demo.x: on_manual is \"pause\" or \"fail\"",
            "demo:Machine('x', { " + ok + ", accepts = { 5 } })": "demo.x: accepts is a list of event names",
            "demo:Machine('x', { " + ok + ", pause = 'now' })": "demo.x: pause is a function",
            "demo:Machine('x', { " + ok + ", needs = { whn = {} } })": "demo.x: needs has no field whn",
            "demo:Machine('x', { " + ok + ", needs = { machines = { other = 'done' } } })":
                "demo.x: needs.machines names other machines by their ids (<ext>.<name>), not other",
            "demo:Machine('x', { " + ok + ", needs = { machines = { ['demo.y'] = 'finished' } } })":
                "demo.x: needs.machines[demo.y] is the phase it must be in: one of cancelled, done, failed, paused, "
                "running, waiting",
            "demo:Machine('x', { " + ok + ", needs = { when = { 'demo.n', eq = 1 }, timeout = 0 } })":
                "demo.x: needs.timeout is seconds, above 0",
            "demo:Machine('" + "x" * 60 + "', { " + ok + " })": "a machine's id is at most 58 bytes",
        }
        n0 = self.get(s, "#M.order")                                               # (the built-in extensions' own)
        for code, why in bad.items():
            err = self.get(s, f"fails(function() {code} end)")
            self.assertTrue(err, code)
            self.assertIn(why, err, code)
        self.assertEqual(self.get(s, "#M.order"), n0)                               # none of them was defined
        self.do(s, "X = demo:Machine('x', { " + ok + ", needs = { claims = { 'keys' } } })")
        self.assertEqual(self.get(s, "{ M.Get('demo.x') == X, X.id, X.name, X.ext == demo, getmetatable(X) == M.Machine }"),
                         [True, "demo.x", "x", True, True])
        self.assertEqual(self.lines(s), ["claims demo.x#nil"])             # taken and ignored, with a line
        self.assertEqual(self.get(s, "X:Status()"), None)
        self.assertEqual(self.get(s, "cells('x')"), {})                             # nothing on the tree before a run

    def test_start_and_its_args(self):
        s = self.start()
        self.do(s, """
            D = demo:Machine("collect", { args = { sender = "string", count = "number?" }, initial = "a", states = {
                a = { enter = function(m, ev)
                    seen = { ev.name, ev.by, ev.data == m.args, m.args.sender, m.run, m.machine == D, next(m.data) == nil,
                        m.state, m.phase }
                    m.data.n = (m.data.n or 0) + 1
                    datas = datas or {}
                    datas[#datas + 1] = m.data
                end, on = { fin = { done = true } } } } })
            record()
        """)
        self.assertIn("demo.collect: sender is missing (string)", self.get(s, "fails(D.Start, D)"))
        self.assertIn("demo.collect: count is a number, not a string",
                      self.get(s, "fails(D.Start, D, { sender = 'r', count = 'many' })"))
        self.assertIn("demo.collect: no argument restart (it takes count (number?), sender (string))",
                      self.get(s, "fails(D.Start, D, { sender = 'r', restart = true })"))
        self.assertIn("by is a string", self.get(s, "fails(D.Start, D, { sender = 'r' }, 5)"))
        self.assertEqual(self.get(s, "cells('collect')"), {})
        self.assertEqual(self.get(s, "{ D:Start({ sender = 'bank' }) }"), [1])
        self.assertEqual(self.get(s, "seen"), ["start", "player", True, "bank", 1, True, True, "a", "running"])
        self.assertEqual(self.get(s, "cells('collect')"), {"run": 1, "phase": "running", "state": "a"})
        self.assertEqual(self.take(s, "batches"), ["player: collect.phase=running, collect.run=1, collect.state=a"])
        self.assertEqual(self.get(s, "D:Status()"), {"machine": "demo.collect", "run": 1, "phase": "running", "state": "a"})
        # one run at a time
        self.assertEqual(self.get(s, "two(D:Start({ sender = 'auction' }))"), ["nil", "running"])
        self.assertEqual(self.get(s, "cells('collect').run"), 1)
        self.do(s, "D:Post(1, 'fin')")
        self.assertEqual(self.get(s, "{ D:Start({ sender = 'auction' }, 'test') }"), [2])     # counted on, by as given
        self.assertEqual(self.take(s, "batches"), ["fin: collect.end={reason=done}, collect.phase=done",
                                                   "test: collect.end=gone, collect.phase=running, collect.run=2"])
        self.assertEqual(self.get(s, "{ seen[2], seen[4], seen[5], #datas, datas[1] ~= datas[2], datas[2].n }"),
                         ["test", "auction", 2, 2, True, 1])                                 # m.data is new with each run
        # a machine of an extension that is off does not start
        self.do(s, "NS.Switch('demo', false)")
        self.assertEqual(self.get(s, "two(D:Start({ sender = 'x' }))"), ["nil", "off"])

    def test_a_transition_in_its_order(self):
        s = self.start()
        self.do(s, """
            S:On("sm.demo.t", function(rec) note("tree " .. rec.path:match("[^.]+$") .. "=" .. tostring(rec.to) .. " by " .. rec.by) end)
            T = demo:Machine("t", { initial = "a", states = {
                a = { enter = hook("a+"), exit = hook("a-"), initial = "x",
                    states = { x = { enter = hook("x+"), exit = hook("x-") } },
                    on = {
                        go = { to = "b", guard = function(m, ev) note("guard " .. tostring(ev.data)) return ev.data end,
                            action = function(m, ev) note("action " .. ev.name .. " in " .. tostring(m.state)) end },
                        hum = function(m, ev) note("hum " .. m.state) end,
                    } },
                b = { enter = hook("b+"), exit = hook("b-"), initial = "y", after = { tick = 0 },
                    states = { y = { enter = hook("y+"), activity = function(m) note("activity in " .. m.state) end } },
                    on = { tick = function() note("tick") end } },
            } })
            T:Start()
        """)
        self.assertEqual(self.take(s), ["a+", "x+", "tree phase=running by player", "tree run=1 by player",
                                        "tree state=a.x by player"])
        self.do(s, "T:Post(1, 'go', false)")                                        # the guard says no: nothing
        self.assertEqual(self.take(s), ["guard false"])
        self.do(s, "T:Post(1, 'hum') T:Post(1, 'nothing') T:Post(1, 'tick')")       # an action; events nobody handles
        self.assertEqual(self.take(s), ["hum a.x"])
        self.assertEqual((self.get(s, "cells('t').state"), self.lines(s)), ("a.x", []))
        self.do(s, "T:Post(1, 'go', true)")
        self.assertEqual(self.take(s), ["guard true", "x-", "a-", "action go in a.x", "b+", "y+",
                                        "tree state=b.y by go", "activity in b.y"])
        s.run(0.1)
        self.assertEqual(self.take(s), ["tick"])                                    # the timer of the new state, after it all

    def test_sub_states(self):
        s = self.start()
        self.do(s, """
            T = demo:Machine("t", { initial = "a", states = {
                a = { enter = hook("a+"), exit = hook("a-"), initial = "x", every = { beat = 1 },
                    states = {
                        x = { enter = hook("x+"), exit = hook("x-"), on = { nxt = "y", up = function() note("x up") end } },
                        y = { enter = hook("y+"), exit = hook("y-"), on = { nxt = "x", out = "b", again = "y" } },
                    },
                    on = { up = function() note("a up") end, beat = function() note("beat") end, re = "a", sub = "a.y",
                        far = "b.q" } },
                b = { enter = hook("b+"), exit = hook("b-"), initial = "p",
                    states = { p = { enter = hook("p+") }, q = { enter = hook("q+") } }, on = { back = "x" } },
                x = { enter = hook("X+"), on = { home = "a" } },
            } })
            T:Start()
        """)
        self.assertEqual((self.take(s), self.get(s, "cells('t').state")), (["a+", "x+"], "a.x"))
        self.do(s, "T:Post(1, 'up')")                                               # the sub-state's handler first
        self.assertEqual(self.take(s), ["x up"])
        s.run(0.6)
        self.do(s, "T:Post(1, 'nxt')")                                              # to a sibling: the state around stays
        self.assertEqual((self.take(s), self.get(s, "cells('t').state")), (["x-", "y+"], "a.y"))
        self.do(s, "T:Post(1, 'up')")                                               # none of its own: the parent state's
        self.assertEqual(self.take(s), ["a up"])
        s.run(0.5)
        self.assertEqual(self.take(s), ["beat"])                                    # its timer went on through the change
        self.do(s, "T:Post(1, 'again')")                                            # to itself: left and entered again
        self.assertEqual(self.take(s), ["y-", "y+"])
        self.do(s, "T:Post(1, 'sub') T:Post(1, 'nxt') T:Post(1, 'sub')")            # the parent's handler to its sub-state
        self.assertEqual((self.take(s), self.get(s, "cells('t').state")), (["y-", "y+", "y-", "x+", "x-", "y+"], "a.y"))
        self.do(s, "T:Post(1, 're')")                                               # to the state by its own name: anew
        self.assertEqual((self.take(s), self.get(s, "cells('t').state")), (["y-", "a-", "a+", "x+"], "a.x"))
        s.run(0.9)
        self.assertEqual(self.take(s), [])                                          # its timer began again
        s.run(0.2)
        self.assertEqual(self.take(s), ["beat"])
        self.do(s, "T:Post(1, 'nxt') T:Post(1, 'out')")                             # out of the state: inner first; into
        self.assertEqual((self.take(s), self.get(s, "cells('t').state")),           # one with sub-states: its initial
                         (["x-", "y+", "y-", "a-", "b+", "p+"], "b.p"))
        s.run(3)
        self.assertEqual(self.take(s), [])                                          # a's timer ended with it
        self.do(s, "T:Post(1, 'back')")                                             # a bare name: a state of the machine
        self.assertEqual((self.take(s), self.get(s, "cells('t').state")), (["b-", "X+"], "x"))
        self.do(s, "T:Post(1, 'home') T:Post(1, 'far')")                            # a.b names a sub-state anywhere
        self.assertEqual((self.take(s), self.get(s, "cells('t').state")), (["a+", "x+", "x-", "a-", "b+", "q+"], "b.q"))

    def test_conditions_are_compiled_at_the_first_start(self):
        s = self.start()
        self.do(s, """
            late = WuxianKit:Extension("late", { title = "Late" })
            T = demo:Machine("t", { initial = "a", states = {
                a = { when = { hit = { "late.n", eq = 1 } }, on = { hit = { done = "hit" } } } } })
            record()
        """)
        s.run(0.1)
        self.assertEqual(self.get(s, "{ T:Start() }"), [1])                         # defined all right; the start fails
        cells = self.get(s, "cells('t')")
        self.assertEqual((cells["run"], cells["phase"], cells["end"]["reason"]), (1, "failed", "error"))
        self.assertIn("state a: when.hit: late.n names no cell or signal", cells["end"]["detail"])
        # two batches, as every run has: the one that starts it (no phase yet), the one that ends it
        self.assertEqual([b.split("=")[0] for b in self.take(s, "batches")], ["player: t.run", "player: t.end"])
        self.assertEqual(self.get(s, "T:Status().reason"), "error")
        self.do(s, "lp = late:Provide('late', { shape = { n = 'number' } })")       # the branch is there now
        self.assertEqual(self.get(s, "{ T:Start() }"), [2])
        self.assertEqual(self.get(s, "cells('t')"), {"run": 2, "phase": "running", "state": "a"})
        self.do(s, "lp:Set('n', 1, 'x')")
        self.assertEqual(self.get(s, "cells('t').phase"), "done")
        self.assertEqual(self.get(s, "{ T:Start() }"), [3])                         # kept: at once done again
        self.assertEqual(self.get(s, "cells('t')")["end"], {"reason": "done", "detail": "hit"})


class Events(Machines):
    def test_timers_belong_to_their_state(self):
        s = self.start()
        self.do(s, """
            T = demo:Machine("t", { initial = "a", states = {
                a = { every = { check = 0.5 }, after = { tired = 1.2, never = 60 },
                    on = { check = function(m, ev) note("check " .. ev.name) end, tired = "b", never = "b" } },
                b = { after = { rested = 1 }, on = { rested = "a" } },
            } })
            base = Clock:Count()
            T:Start()
        """)
        self.assertEqual(self.get(s, "Clock:Count() - base"), 3)
        s.run(1.15)
        self.assertEqual((self.take(s), self.get(s, "cells('t').state")), (["check check", "check check"], "a"))
        s.run(0.1)
        self.assertEqual((self.get(s, "cells('t').state"), self.get(s, "Clock:Count() - base")), ("b", 1))
        s.run(0.85)
        self.assertEqual((self.take(s), self.get(s, "cells('t').state")), ([], "b"))    # a's timers ended with it
        s.run(0.2)
        self.assertEqual((self.get(s, "cells('t').state"), self.get(s, "Clock:Count() - base")), ("a", 3))
        s.run(0.3)
        self.assertEqual(self.take(s), [])                                          # and begin anew when it is entered
        s.run(0.25)
        self.assertEqual(self.take(s), ["check check"])
        self.do(s, "T:Cancel()")
        self.assertEqual(self.get(s, "Clock:Count() - base"), 0)
        s.run(5)
        self.assertEqual(self.take(s), [])

    def test_a_timers_event_is_one_table_for_a_run(self):
        """an every at 0.1 s would make ten tables a second: its event (no data) is the same table each time it is
        posted, and another one for another run (one still in the mailbox must not turn into the new run's)"""
        s = self.start()
        self.do(s, """
            seen = {}
            T = demo:Machine("t", { initial = "a", states = {
                a = { every = { check = 0.1 }, on = { check = function(m, ev) seen[#seen + 1] = ev end } } } })
            T:Start()
        """)
        s.run(0.55)
        self.assertEqual(self.get(s, "{ #seen, seen[1] == seen[2] and seen[2] == seen[5], seen[1].run, seen[1].name, "
                                     "seen[1].data == nil }"), [5, True, 1, "check", True])
        self.do(s, "first = seen[1] seen = {} T:Start(nil, nil, true)")
        s.run(0.25)
        self.assertEqual(self.get(s, "{ #seen, seen[1] == seen[2], seen[1] ~= first, seen[1].run, first.run }"),
                         [2, True, True, 2, 1])

    def test_when_posts_each_time_its_condition_comes_true(self):
        s = self.start()
        self.do(s, """
            T = demo:Machine("t", { initial = "a", states = {
                a = { when = { free = { "demo.busy", eq = false }, said = { "demo.msg", note = true } },
                    on = { free = function(m, ev) note("free " .. tostring(ev.cause)) end,
                        said = function(m, ev) note("said " .. tostring(ev.cause)) end, go = "b" } },
                b = { when = { free = { "demo.busy", eq = false } },
                    on = { free = { to = "a", action = function(m, ev) note("b free " .. tostring(ev.cause)) end } } },
            } })
            -- the watches that judge now; kept(): all there are (those of the states the run is not in stand still)
            watching = function() local n = 0 for w in pairs(S.watchers) do if not w.idle then n = n + 1 end end return n end
            kept = function() local n = 0 for _ in pairs(S.watchers) do n = n + 1 end return n end
            p:Set("busy", true, "x")
            T:Start()
            record()
        """)
        self.assertEqual((self.take(s), self.get(s, "watching()")), ([], 2))
        self.do(s, "p:Set('busy', false, 'IDLE')")
        seq = self.get(s, "S.seq")
        self.assertEqual(self.take(s), [f"free {seq}"])                            # the record it came from is its cause
        self.do(s, "p:Set('busy', true, 'x') p:Set('busy', false, 'x') p:Note('msg', { text = 'hi' }, 'x')")
        self.assertEqual(self.take(s), [f"free {seq + 2}", f"said {seq + 3}"])
        # true as the state is entered: posted at once (no record: no cause), and the transition's batch has the cause
        self.do(s, "T:Post(1, 'go')")
        self.assertEqual((self.take(s), self.get(s, "cells('t').state"), self.get(s, "watching()"), self.get(s, "kept()")),
                         (["b free nil", "free nil"], "a", 2, 3))                 # b's is kept for the run, standing still
        self.assertEqual(self.take(s, "batches"), ["go: t.state=b", "free: t.state=a"])
        self.do(s, "p:Set('busy', true, 'x') T:Post(1, 'go') p:Set('busy', false, 'FREED')")
        seq = self.get(s, "S.seq")
        self.assertEqual(self.take(s), [f"b free {seq - 1}", "free nil"])
        self.assertEqual((self.take(s, "batches"), self.get(s, "causes[#causes]")),
                         (["go: t.state=b", "free: t.state=a"], seq - 1))
        self.do(s, "T:Cancel() p:Set('busy', true, 'x') p:Set('busy', false, 'x')")
        self.assertEqual((self.take(s), self.get(s, "kept()")), ([], 0))            # ended: nothing is watched

    def test_the_mailbox_handles_one_event_at_a_time(self):
        s = self.start()
        self.do(s, """
            T = demo:Machine("t", { initial = "a", states = { a = { on = {
                one = function(m)
                    note("one begins")
                    m:Post("two")
                    T:Post(m.run, "three")
                    U:Post(1, "poke")
                    note("one ends")
                end,
                two = function(m) note("two") m:Post("four") end,
                three = function() note("three") end,
                four = function() note("four") end,
                answer = function() note("answer") end,
            } } } })
            U = demo:Machine("u", { initial = "a", states = { a = { on = {
                poke = function(m) note("poke begins") T:Post(1, "answer") note("poke ends") end,
            } } } })
            T:Start() U:Start()
            T:Post(1, "one")
            note("returned")
        """)
        self.assertEqual(self.take(s), ["one begins", "one ends", "two", "three", "poke begins", "poke ends", "four",
                                        "answer", "returned"])

    def test_the_budget_of_one_go(self):
        s = self.start()
        self.do(s, """
            n = 0
            T = demo:Machine("t", { initial = "a", states = { a = { on = {
                ping = function(m) n = n + 1 U:Post(1, "pong") end, mark = hook("mark") } } } })
            U = demo:Machine("u", { initial = "a", states = { a = { on = { pong = function(m) T:Post(1, "ping") end } } } })
            T:Start() U:Start()
            T:Post(1, "ping")
        """)
        self.assertEqual((self.get(s, "n"), self.get(s, "M.BUDGET")), (100, 200))   # 200 events, then it gives way
        self.assertEqual(self.get(s, "smlog()[1].text"), "sm budget -#-: more than 200 events in one go (machines that post "
                         "to each other?): 1 wait for the next frame")
        self.assertEqual(self.lines(s), ["budget nil#nil"])
        self.do(s, "T:Post(1, 'mark')")                                             # nothing more is handled in this frame
        self.assertEqual((self.get(s, "n"), self.take(s)), (100, []))
        s.run(0.05)
        self.assertEqual((self.get(s, "n"), self.take(s)), (200, ["mark"]))         # the rest at the next frame, 200 again
        self.assertEqual(self.lines(s), ["budget nil#nil"])                # one line each time
        self.do(s, "U:Cancel()")
        s.run(0.05)
        self.assertEqual(self.get(s, "cells('u').phase"), "cancelled")
        n = self.get(s, "n")
        s.run(1)
        self.assertEqual(self.get(s, "n"), n)                                       # it ended there
        self.assertIn("dropped demo.u#1", self.lines(s))

    def test_another_runs_events_are_dropped(self):
        s = self.start()
        self.do(s, """
            T = simple("t")
            T:Start()
            T:Wait(function(info) note("ended " .. info.reason) end)
            T:Post(1, "go") T:Post(1, "fin")
            T:Post(1, "back")                                                  -- the run has ended
            T:Start()
            T:Post(1, "go")                                                    -- another run's
            T:Post(3, "go")                                                    -- one that is not yet
        """)
        self.assertEqual(self.take(s), ["a+", "a-", "b+", "b-", "ended done", "a+"])
        self.assertEqual(self.get(s, "cells('t')"), {"run": 2, "phase": "running", "state": "a"})
        self.assertEqual(self.get(s, "(function() local out = {} for i, l in ipairs(smlog()) do out[i] = l.text end return out end)()"),
                         ["sm dropped demo.t#1: the event back: the run has ended",
                          "sm dropped demo.t#1: the event go: the current run is 2",
                          "sm dropped demo.t#3: the event go: the current run is 2"])
        self.assertIn("event a name", self.get(s, "fails(T.Post, T, 'go')"))


class Activities(Machines):
    def test_an_activity_waits(self):
        s = self.start()
        self.do(s, """
            t0 = GetTime()
            local function at(what) note(what .. " " .. math.floor((GetTime() - t0) * 10 + 0.01) / 10) end
            T = demo:Machine("t", { initial = "cal", states = {
                cal = {
                    activity = function(m, ev)
                        at("began " .. ev.name)
                        m:Publish("step", 1)
                        local v = m:Wait(1)
                        at("waited " .. tostring(v))
                        local r = m:WaitFor({ "demo.n", eq = 1 }, 5)
                        at("n " .. tostring(r.ok) .. " " .. tostring(r.rec and r.rec.by))
                        r = m:WaitFor({ "demo.n", eq = 1 })                    -- as things are: no giving way
                        at("at once " .. tostring(r.ok))
                        r = m:WaitFor({ "demo.n", eq = 2 }, 2)
                        at("timeout " .. tostring(r.ok) .. " " .. tostring(r.timeout))
                        note(tostring(select(2, pcall(m.Wait, m, 1))))
                        m:Post("settled")
                        at("posted")
                    end,
                    on = { settled = { done = "settled" }, poke = function() p:Set("n", 1, "POKE") note("poke done") end },
                },
            } })
            record()
            T:Start()
            note("started")
        """)
        self.assertEqual(self.take(s), ["began start 0", "started"])                # the first stretch runs as it is entered
        self.assertEqual(self.take(s, "batches"), ["player: t.phase=running, t.run=1, t.state=cal", "player: t.pub.step=1"])
        s.run(0.9)
        self.assertEqual(self.take(s), [])
        s.run(0.2)
        self.assertEqual(self.take(s), ["waited nil 1"])
        s.run(1)
        self.do(s, "T:Post(1, 'poke')")                                             # woken through the mailbox: after the
        self.assertEqual(self.take(s), ["poke done", "n true POKE 2.1", "at once true 2.1"])       # handler that wrote
        self.assertEqual(self.get(s, "next(S.waits) ~= nil"), True)
        s.run(1.9)
        self.assertEqual(self.take(s), [])
        s.run(0.2)
        got = self.take(s)
        self.assertEqual((got[0], got[2]), ("timeout false true 4.1", "posted 4.1"))
        self.assertIn("attempt to yield across metamethod/C-call boundary", got[1])    # Lua 5.1: not inside pcall
        self.assertEqual(self.get(s, "cells('t')")["end"], {"reason": "done", "detail": "settled"})
        self.assertEqual((self.get(s, "next(S.waits)"), self.lines(s)), (None, []))
        self.assertIn("m:Wait(seconds) is for the activity of a state the run is in",
                      self.get(s, "fails(function() T.cur:Wait(1) end)"))

    def test_an_activity_is_dropped_when_its_state_is_left(self):
        s = self.start()
        self.do(s, """
            T = demo:Machine("t", { initial = "a", states = {
                a = { activity = function(m) note("a began") m:Wait(2) note("a went on") end,
                    exit = hook("a-"), on = { go = "b", wait = "c" } },
                b = { activity = function(m) note("b began") m:WaitFor({ "demo.n", eq = 1 }, 2) note("b went on") end,
                    on = { go = "a" } },
                c = { activity = function(m) note("c began") end, on = { go = "a" } },
            } })
            base = Clock:Count()
            T:Start()
        """)
        s.run(1)
        self.do(s, "T:Post(1, 'go')")
        self.assertEqual(self.take(s), ["a began", "a-", "b began"])
        self.assertEqual((self.get(s, "Clock:Count() - base"), self.get(s, "next(S.waits) ~= nil")), (1, True))
        s.run(1)
        self.do(s, "T:Post(1, 'go')")                                               # a again: a new coroutine
        self.assertEqual(self.take(s), ["a began"])
        self.assertEqual((self.get(s, "Clock:Count() - base"), self.get(s, "next(S.waits)")), (1, None))
        self.do(s, "p:Set('n', 1, 'x')")
        s.run(1.5)
        self.assertEqual(self.take(s), [])                                          # neither the first a nor b went on
        s.run(0.6)
        self.assertEqual(self.take(s), ["a went on"])                               # the second a, 2 s after it began
        self.do(s, "T:Post(1, 'wait') T:Post(1, 'go') T:Cancel()")                  # one that ended is nothing to drop
        self.assertEqual(self.take(s), ["a-", "c began", "a began", "a-"])
        s.run(5)
        self.assertEqual((self.take(s), self.get(s, "Clock:Count() - base"), self.lines(s)), ([], 0, []))

    def test_an_activity_that_fails_fails_the_run(self):
        s = self.start(errors=1)                                                    # reported as a hook's error is
        self.do(s, """
            T = demo:Machine("t", { initial = "a", states = {
                a = { exit = hook("a-"), activity = function(m)
                    m:Wait(0.5)
                    local t = nil
                    return t.field
                end } } })
            T:Start()
            T:Wait(function(info) ended = info end)
        """)
        s.run(0.4)
        self.assertEqual(self.get(s, "cells('t').phase"), "running")
        s.run(0.2)
        end = self.get(s, "cells('t')")["end"]
        self.assertEqual((self.get(s, "cells('t').phase"), end["reason"], self.take(s)), ("failed", "error", ["a-"]))
        self.assertIn("attempt to index local 't' (a nil value)", end["detail"])
        self.assertEqual(self.get(s, "ended.detail"), end["detail"])
        line = self.get(s, "smlog()[1]")
        self.assertEqual((line["what"], line["machine"], line["run"]), ("activity", "demo.t", 1))
        self.assertIn("attempt to index local 't'", line["text"])
        self.assertIn("in function", line["stack"])                                 # where it failed
        told = s.errors()[0]                                                        # the error handler: the message, then
        first, _, stack = told.partition(chr(10))
        self.assertIn("attempt to index local 't' (a nil value)", first)
        self.assertIn("in function", stack)                                         # the coroutine's own stack

    def test_a_hook_that_fails_fails_the_run(self):
        s = self.start(errors=1)                                                    # reported, as every callback's
        self.do(s, """
            T = demo:Machine("t", { initial = "a", states = {
                a = { on = { go = "b" } },
                b = { enter = function() error("no way", 0) end, exit = hook("b-") },
            } })
            T:Start() T:Post(1, "go")
        """)
        self.assertEqual(self.get(s, "cells('t')"), {"run": 1, "phase": "failed", "state": "b",
                                                    "end": {"reason": "error", "detail": "no way"}})
        self.assertEqual(self.take(s), ["b-"])
        self.assertIn("no way", s.errors()[0])


class Paused(Machines):
    def test_paused_and_resumed(self):
        s = self.start()
        self.do(s, """
            t0 = GetTime()
            local function at(what) note(what .. " " .. math.floor((GetTime() - t0) * 10 + 0.01) / 10) end
            T = demo:Machine("t", {
                pause = function(m, ev) at("pause hook " .. ev.name) m:Publish("want", {}) end,
                resume = function(m, ev) at("resume hook") m:Publish("want", { count = 3 }) end,
                initial = "a", states = {
                -- (each a little short of a frame's time: which frame it comes due in is then certain)
                a = { after = { late = 1.98 }, every = { tick = 1.48 }, when = { free = { "demo.busy", eq = false } },
                    activity = function(m)
                        m:Wait(1.18)
                        at("waited")
                        local r = m:WaitFor({ "demo.n", eq = 1 }, 0.98)
                        at("for " .. tostring(r.ok))
                    end,
                    on = { late = function() at("late") end, tick = function() at("tick") end,
                        free = function() at("free") end, hello = function(m, ev) at("hello " .. ev.data) end } } } })
            p:Set("busy", true, "x")
            T:Start()
            record()
        """)
        s.run(1)
        self.assertEqual(self.get(s, "{ T:Pause(), T:Pause() }"), [True, True])     # (again: nothing)
        self.assertEqual(self.take(s), ["pause hook pause 1"])
        self.assertEqual(self.take(s, "batches"), ["pause: t.phase=paused, t.pub.want={}"])
        self.do(s, "p:Set('busy', false, 'x') T:Post(1, 'hello', 'one') T:Post(1, 'hello', 'two')")
        s.run(10)
        self.assertEqual((self.take(s), self.take(s, "batches")), ([], []))         # nothing moves while it is paused
        self.assertEqual(self.get(s, "T:Status().phase"), "paused")
        self.do(s, "T:Resume()")
        # the events held, in their order; then the when, judged once as things are now (it stood still meanwhile)
        self.assertEqual(self.take(s), ["resume hook 11", "hello one 11", "hello two 11", "free 11"])
        self.assertEqual(self.take(s, "batches"), ["resume: t.phase=running, t.pub.want={count=3}"])
        s.run(0.3)
        self.assertEqual(self.take(s), ["waited 11.2"])                             # 1.2 s of its own time
        s.run(0.4)
        self.assertEqual(self.take(s), ["tick 11.5"])
        self.do(s, "T:Post(1, 'manual')")                                           # by default the player's hand pauses
        self.assertEqual((self.take(s), self.take(s, "batches")),
                         (["pause hook manual 11.7"], ["manual: t.phase=paused, t.pub.want={}"]))
        s.run(5)
        self.assertEqual(self.take(s), [])                                          # the WaitFor's timeout stands still too
        self.do(s, "T:Resume() T:Resume()")
        self.assertEqual(self.take(s), ["resume hook 16.7"])
        s.run(0.2)
        self.assertEqual(self.take(s), [])
        s.run(0.2)
        self.assertEqual(self.take(s), ["late 17"])                                 # 2 s of its own time
        s.run(0.2)
        self.assertEqual(self.take(s), ["for false 17.2"])                          # 1.2 + 1 s of its own
        self.do(s, "T:Post(1, 'preempted')")
        self.assertEqual((self.take(s), self.get(s, "cells('t').phase")), (["pause hook preempted 17.3"], "paused"))
        self.do(s, "T:Cancel()")                                                    # the outer events are handled paused
        self.assertEqual(self.get(s, "cells('t').phase"), "cancelled")


class Published(Machines):
    def test_what_a_run_publishes(self):
        s = self.start()
        self.do(s, """
            T = demo:Machine("t", { initial = "a", states = {
                a = { enter = function(m) m:Publish("want", { count = 3 }) m:Publish("n", 1) m:Publish("n", 2) end,
                    exit = function(m) m:Publish("want", {}) end,
                    on = { go = "b", check = function(m, ev)
                        m:Publish("item", ev.data)
                        note(show(S:Get("sm.demo.t.pub.item")))               -- with the event's batch: not yet
                    end } },
                b = { enter = function(m) m:Publish("n", nil) end, on = { fin = { done = true } } },
            } })
            record()
            T:Start()
            m1 = T.cur
        """)
        self.assertEqual(self.take(s, "batches"),
                         ["player: t.phase=running, t.pub.n=2, t.pub.want={count=3}, t.run=1, t.state=a"])
        self.do(s, "T:Post(1, 'check', { n = 1, item = 'A', count = 200 })")
        self.assertEqual((self.take(s), self.take(s, "batches")), (["nil"], ["check: t.pub.item={count=200,item=A,n=1}"]))
        self.do(s, "T:Post(1, 'check', { n = 1, item = 'A', count = 200 })")            # the value there: no record
        self.assertEqual(self.take(s, "batches"), [])
        self.do(s, "m1:Publish('note', 'hi')")                                      # outside an event: at once
        self.assertEqual((self.take(s, "batches"), self.get(s, "S:Get('sm.demo.t.pub.note')")),
                         (["publish: t.pub.note=hi"], "hi"))
        self.do(s, "T:Post(1, 'go')")
        self.assertEqual(self.take(s, "batches"), ["go: t.pub.n=gone, t.pub.want={}, t.state=b"])
        self.do(s, "m1:Publish('note', S.NONE)")
        self.assertEqual(self.take(s, "batches"), ["publish: t.pub.note=gone"])
        self.assertIn("m:Publish(key, value): key is letters, digits and _", self.get(s, "fails(m1.Publish, m1, 'a.b', 1)"))
        self.assertIn("m:Publish(fn, value): a value is plain data", self.get(s, "fails(m1.Publish, m1, 'fn', { f = print })"))
        self.do(s, "T:Post(1, 'fin')")
        self.assertEqual(self.get(s, "cells('t').pub"), {"want": {}, "item": {"n": 1, "item": "A", "count": 200}})   # they stay
        self.take(s, "batches")
        self.assertEqual(self.get(s, "m1:Publish('late', 1)"), False)               # a run that ended publishes nothing
        self.do(s, "T:Start()")                                                     # and go when the next run starts
        self.assertEqual(self.take(s, "batches"),
                         ["player: t.end=gone, t.phase=running, t.pub.item=gone, t.pub.n=2, t.pub.want={count=3}, t.run=2, "
                          "t.state=a"])
        self.assertEqual(self.get(s, "m1:Publish('late', 1)"), False)

    def test_a_value_the_tree_refuses(self):
        s = self.start(errors=1)                                                    # (the harness refuses 2,000 bytes)
        self.do(s, """
            T = demo:Machine("t", { initial = "a", states = {
                a = { on = { go = "b" } },
                b = { enter = function(m) m:Publish("big", ("x"):rep(3000)) m:Publish("ok", 1) end },
            } })
            T:Start() T:Post(1, "go")
        """)
        self.assertEqual(self.get(s, "cells('t')"), {"run": 1, "phase": "running", "state": "b"})   # its own cells go
        self.assertIn("demo.t: state: the value of sm.demo.t.pub.big comes to 3002 bytes", s.errors()[0])
        self.assertEqual(self.lines(s), ["write demo.t#1"])

    def test_the_cells_and_their_batches(self):
        s = self.start()
        self.do(s, """
            T = simple("t")
            since = S:Lease("sm", 60, "test")
            T:Start() T:Post(1, "go") T:Post(1, "fin") T:Start()
            out = S:Changes(since, "sm")
            list = {}
            for i, rec in ipairs(out.items) do
                list[i] = { rec.path, rec.gone and "gone" or show(rec.to), rec.by, rec.batch - since }
            end
        """)
        self.assertEqual(self.get(s, "list"), [
            ["sm.demo.t.phase", "running", "player", 1], ["sm.demo.t.run", "1", "player", 1],
            ["sm.demo.t.state", "a", "player", 1],
            ["sm.demo.t.state", "b", "go", 4],
            ["sm.demo.t.end", "{reason=done}", "fin", 5], ["sm.demo.t.phase", "done", "fin", 5],
            ["sm.demo.t.end", "gone", "player", 7], ["sm.demo.t.phase", "running", "player", 7],
            ["sm.demo.t.run", "2", "player", 7], ["sm.demo.t.state", "a", "player", 7]])
        self.assertEqual(self.get(s, "out.lost"), None)
        self.assertEqual(self.get(s, "S:Shape('sm.demo.t.pub.want').type"), "any")
        self.assertEqual(self.get(s, "S.providers.sm.ext.id"), "kit")               # the core's branch, one provider
        # nobody records it: the values follow all the same
        self.do(s, "S:Lease('sm', 0, 'test') seq = S:Told() T:Post(2, 'go')")
        self.assertEqual((self.get(s, "S:Get('sm.demo.t.state')"), self.get(s, "#S:Changes(seq, 'sm').items"),
                          self.get(s, "S:Changes(seq, 'sm').lost")), ("b", 0, 1))


class Ended(Machines):
    def test_how_a_run_ends_and_who_hears(self):
        s = self.start(errors=1)
        self.do(s, """
            T = demo:Machine("t", { cancel = hook("cancel hook"), initial = "a", states = {
                a = { exit = hook("a-"), on = {
                    ok = function(m, ev) m:Done(ev.data, "all of it") note("after done") end,
                    no = function(m, ev) m:Fail(ev.data, "my words") end,
                    lost = { fail = "lost", detail = "the mob left", action = hook("action") },
                    fin = { done = "taken" },
                } } } })
            function heard(info) note("heard " .. show(info)) end
            record()
            T:Start()
        """)
        self.assertEqual(self.get(s, "T:Wait(1, heard)"), False)
        self.do(s, "T:Post(1, 'ok', { items = 3 })")
        self.assertEqual(self.take(s), ["after done", "a-",
                                        "heard {detail=all of it,machine=demo.t,phase=done,reason=done,result={items=3},run=1}"])
        self.assertEqual(self.get(s, "cells('t')"), {"run": 1, "phase": "done", "state": "a",
                                                    "end": {"reason": "done", "detail": "all of it", "result": {"items": 3}}})
        self.assertEqual(self.take(s, "batches")[-1], "done: t.end={detail=all of it,reason=done,result={items=3}}, t.phase=done")
        self.assertEqual(self.get(s, "T:Wait(1, heard)"), True)                     # ended already: told at once
        self.assertEqual(len(self.take(s)), 1)
        s.run(30)
        self.assertEqual(self.get(s, "cells('t').phase"), "done")                   # it stays until the next start
        self.do(s, "T:Start() T:Wait(heard)")                                       # (the current run)
        self.assertEqual(self.get(s, "two(T:Wait(1, heard))"), ["nil", "no such run"])    # an older run is not kept
        self.assertEqual(self.get(s, "two(T:Wait(3, heard))"), ["nil", "no such run"])
        self.do(s, "T:Post(2, 'no', 'timeout')")
        self.assertEqual(self.take(s), ["a-", "heard {detail=my words,machine=demo.t,phase=failed,reason=timeout,run=2}"])
        self.assertEqual(self.take(s, "batches")[-1], "fail: t.end={detail=my words,reason=timeout}, t.phase=failed")
        self.do(s, "T:Start() T:Post(3, 'no', 'tired')")                            # the reason is one of the fixed words
        self.assertIn("m:Fail(reason, detail): reason is one of blocked, cancelled", s.errors()[0])
        self.assertEqual((self.get(s, "cells('t').phase"), self.get(s, "cells('t')")["end"]["reason"]), ("failed", "error"))
        self.take(s)
        self.do(s, "T:Start() T:Post(4, 'lost')")
        self.assertEqual(self.take(s), ["a-", "action"])
        self.assertEqual(self.get(s, "cells('t')")["end"], {"reason": "lost", "detail": "the mob left"})
        self.do(s, "T:Start() T:Post(5, 'fin')")
        self.assertEqual(self.get(s, "cells('t')")["end"], {"reason": "done", "detail": "taken"})
        self.take(s)
        self.do(s, "T:Start() T:Wait(heard) T:Cancel(nil, 'enough')")
        self.assertEqual(self.take(s), ["a-", "cancel hook",
                                        "heard {detail=enough,machine=demo.t,phase=cancelled,reason=cancelled,run=6}"])
        self.assertEqual(self.take(s, "batches")[-1], "cancel: t.end={detail=enough,reason=cancelled}, t.phase=cancelled")
        self.assertEqual(self.get(s, "{ T:Cancel(), T:Pause(), T:Resume() }"), [False, False, False])   # nothing runs
        self.assertIn("m:Done(result, detail): a value is plain data",
                      self.get(s, "fails(function() T.cur:Done(print) end)"))

    def test_refused(self):
        """refused: the game said no (a red line, a notice with only its okay button); by m:Fail and by a handler's fail"""
        s = self.start()
        self.do(s, """
            T = demo:Machine("t", { initial = "a", states = {
                a = { on = {
                    red = function(m, ev) m:Fail("refused", ev.data) end,
                    gone = { fail = "refused", detail = "unavailable" },
                } } } })
            record()
            T:Start()
        """)
        self.do(s, "T:Post(1, 'red', 'Not enough money')")
        self.assertEqual(self.get(s, "cells('t')")["end"], {"reason": "refused", "detail": "Not enough money"})
        self.assertEqual(self.get(s, "cells('t').phase"), "failed")
        self.do(s, "T:Start() T:Post(2, 'gone')")
        self.assertEqual(self.take(s, "batches")[-1], "gone: t.end={detail=unavailable,reason=refused}, t.phase=failed")
        self.assertEqual(s.errors(), [])


if __name__ == "__main__":
    unittest.main()
