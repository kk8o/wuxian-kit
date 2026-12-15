"""The state layer's fixes after the review of 12-15 (K2), under Lua 5.1 in the mock client: an error that gets past the
protected calls (the client's "script ran too long") leaves no latch in the probes' reading of a frame (the probes not
read yet are read at the next) nor in a follower's lookup (it judges again); kit.state goes at most 4 a second and is
never kept, so it takes no room of kit.proposal; a state whose enter failed is not armed (no timers, conditions,
confirmation, activity)."""
import unittest

from kitmock import Session, lupa, py
from test_carry import CARRIER

# a WoWBridge before 0.10.3: no Listening, Emit says only whether it took the event (not when __why says busy)
OLDER = (CARRIER.replace(b'VERSION = "0.10.3"', b'VERSION = "0.10.2"')
         .replace(b"\t\t\tListening = function(self, topic) return __listening[topic] == true end,\n", b"")
         .replace(b'return why ~= "rate" and why ~= "full", why', b'return why ~= "busy"'))
assert OLDER.count(b"Listening") == 0 and OLDER != CARRIER

SETUP = rb"""
local ns = ...
NS, S, P, M, Clock, Out = ns, ns.State, ns.Probe, ns.Machines, ns.Clock, ns.StateOut
__events_known.EV_A, __events_known.EV_B = true, true         -- (the tests' own events: the client has them)
demo = WuxianKit:Extension("demo", { title = "Demo" })
game = { a = 1, b = 1 }
p = demo:Provide("demo", { shape = { a = "number", b = "number", n = "number" } })
out = {}
function say(...)
	local parts = {}
	for i = 1, select("#", ...) do parts[i] = tostring((select(i, ...))) end
	out[#out + 1] = table.concat(parts, " ")
end
-- the next call of fn (a field of t) cut as the client cuts a script that ran too long
function cut(t, name)
	local fn = t[name]
	t[name] = function(...) t[name] = fn error("script ran too long", 0) end
end
-- the next protected call (ns.Safe or ns.Try: guard) of fn cut past the protection, as the client's cut goes
function cutPast(guard, fn)
	local real = NS[guard]
	NS[guard] = function(f, ...)
		if f == fn then NS[guard] = real error("script ran too long", 0) end
		return real(f, ...)
	end
end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Latches(unittest.TestCase):
    def start(self, lab=(), errors=0, **kw):
        s = Session(self, lab=lab, **kw)
        s.lua.execute(b"__online = true")
        s.login()
        s.run(1)
        s.lua.execute(SETUP, s.ns)
        s.run(0.1)
        self.addCleanup(lambda: self.assertEqual(len(s.errors()), errors, s.errors()))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    # 1. the probes

    def test_a_cut_frame_of_probes_reads_the_rest_at_the_next(self):
        s = self.start(errors=1)                            # (the clock's timers run protected: reported)
        self.do(s, """
            p:Probe("a", { read = function() return game.a end, wake = { "EV_A" } })
            p:Probe("b", { read = function() return game.b end, wake = { "EV_B" } })
            hold = S:Hold("demo", "test")
        """)
        s.run(0.1)
        self.do(s, "game.a, game.b = 2, 2")
        s.fire("EV_A")
        s.fire("EV_B")
        self.do(s, "cutPast('Safe', P.Read)")               # (the first read of the frame: probe a's)
        s.run(0.1)
        s.run(0.1)
        self.assertEqual(self.get(s, "{ S:Get('demo.a'), S:Get('demo.b') }"), [1, 2])   # b read at the next frame
        self.do(s, "game.a, game.b = 3, 3")
        s.fire("EV_A")
        s.fire("EV_B")
        s.run(0.1)
        self.assertEqual(self.get(s, "{ S:Get('demo.a'), S:Get('demo.b') }"), [3, 3])
        self.assertEqual(self.get(s, "{ P.of[p].at.a.dirty, P.of[p].at.b.dirty }"), [False, False])

    def test_a_cut_read_at_rest_leaves_no_latch(self):
        s = self.start(errors=1)
        self.do(s, """
            p:Probe("a", { read = function() return game.a end, wake = { "EV_A" } })
            cell = p:Cell("a")
            game.a = 2
            cutPast("Try", P.RestReadNow)
        """)
        self.do(s, "S:Get('demo.a')")
        self.assertIsNone(self.get(s, "P.of[p].at.a.restReading"))
        self.do(s, "game.a = 5")
        self.assertEqual(self.get(s, "S:Get('demo.a')"), 5)

    # 2. the followers

    def test_a_cut_lookup_leaves_the_watch_judging(self):
        s = self.start(errors=1)                            # (the provider's change is told under ns.Safe: reported)
        self.do(s, """
            hold = S:Hold("demo", "t")
            p:Set("n", 1, "x")
            token = S:Watch({ "demo.n", eq = 5 }, function(holds) say("watch", holds) end)
            cut(S.W, "Seed")
            x = WuxianKit:Extension("x", { title = "X" })
        """)
        s.run(0.1)
        self.do(s, "x:Provide('x', { shape = { v = 'number' } })")        # every follower looked up again: cut
        self.assertIsNone(self.get(s, "S.tokens[token].watch.opening"))
        self.do(s, "p:Set('n', 5, 'x')")
        s.run(0.1)
        self.assertIn("watch true", self.get(s, "out"))

    def test_a_watch_cut_as_it_opens_is_closed(self):
        s = self.start()
        self.do(s, "hold = S:Hold('demo', 't') before = 0 for _ in pairs(S.watchers) do before = before + 1 end "
                   "cut(S.W, 'Seed')")
        with self.assertRaises(lupa.LuaError):
            self.do(s, "S:Watch({ 'demo.n', eq = 5 }, function() end)")
        self.assertEqual(self.get(s, "(function() local n = 0 for _ in pairs(S.watchers) do n = n + 1 end return n - before end)()"), 0)

    # 3. kit.state

    def test_kit_state_four_a_second_and_every_record(self):
        s = self.start(lab=("state",))
        self.do(s, """
            states, n = {}, 0
            WuxianKit:On("kit.state", function(_, d) states[#states + 1] = d end)
            WuxianKit:Call("lab.state.watch", { prefixes = { "demo" } })
            ticker = C_Timer.NewTicker(0.05, function() n = n + 1 p:Set("n", n, "x") end)
        """)
        s.run(2)
        self.do(s, "ticker:Cancel()")
        s.run(0.5)
        got = self.get(s, "states")
        self.assertLessEqual(len(got), 9)                  # 2 s: at most one every 0.25 s
        self.assertGreaterEqual(len(got), 7)
        self.assertEqual([r["to"] for d in got for r in d["items"]], list(range(1, self.get(s, "n") + 1)))

    def test_kit_state_is_never_kept(self):
        s = self.start(lab=("state",), saved={"WoWBridge": CARRIER})
        self.do(s, "__listening['kit.state'] = true WuxianKit:Call('lab.state.watch', { prefixes = { 'demo' } }) "
                   "__why['kit.state'] = 'rate' p:Set('n', 1, 'x')")
        s.run(0.1)
        self.do(s, "WuxianKit:Extension('demo'):Do('go', { title = 'go', args = {}, apply = function() end }) ")
        s.run(0.1)
        self.do(s, "__p = WuxianKit:Call('demo.go', {}, { source = 'agent' })")
        sent = self.get(s, "__sent")
        state = [e for e in sent if e["topic"] == "kit.state"]
        proposal = [e for e in sent if e["topic"] == "kit.proposal"]
        self.assertEqual([e.get("keep") for e in state], [None])
        self.assertTrue(proposal and all(e["keep"] for e in proposal))
        s.run(5.5)                                           # (let go: its records are read again, no drop told)
        self.assertEqual([e for e in self.get(s, "__sent") if e["topic"] == "kit.dropped"], [])

    def test_a_kit_state_not_sent_is_told_again(self):
        """one WoWBridge did not take (rate, full; busy: an older one) is owed: GAP seconds on, a short one
        {epoch, seq, more = true} (the reader reads changes), again each GAP until one goes; then nothing more"""
        for wb, refused in ((CARRIER, "rate"), (CARRIER, "full"), (OLDER, "busy")):
            with self.subTest(refused=refused):
                s = self.start(lab=("state",), saved={"WoWBridge": wb})
                self.do(s, "__listening['kit.state'] = true "
                           "WuxianKit:Call('lab.state.watch', { prefixes = { 'demo' } })")
                s.run(0.5)
                self.do(s, f"__sent = {{}} __why['kit.state'] = '{refused}' p:Set('n', 1, 'x')")
                s.run(0.1)

                def states():
                    return [e["data"] for e in self.get(s, "__sent") if e["topic"] == "kit.state"]
                self.assertEqual([r["to"] for r in states()[0]["items"]], [1])
                self.do(s, "p:Set('n', 2, 'x')")                 # (one more meanwhile: the short one covers it)
                s.run(0.6)
                self.assertGreaterEqual(len(states()), 3)        # tried again each GAP
                self.assertTrue(all(d.get("more") for d in states()[1:]), states())
                self.do(s, "__why['kit.state'] = nil __sent = {}")
                s.run(0.3)
                got = states()
                self.assertEqual(len(got), 1)
                self.assertEqual((got[0].get("more"), got[0].get("seq"), "items" in got[0]),
                                 (True, self.get(s, "Out.last"), False))
                s.run(2)
                self.assertEqual(len(states()), 1)               # it went: nothing owed
                self.do(s, "p:Set('n', 3, 'x')")
                s.run(0.3)
                self.assertEqual([r["to"] for r in states()[1]["items"]], [3])
                self.assertEqual([e for e in self.get(s, "__sent") if e["topic"] == "kit.dropped"], [])

    # 5. a state whose enter failed

    def test_a_state_whose_enter_failed_is_not_armed(self):
        s = self.start(errors=1)
        self.do(s, """
            proposals = {}
            WuxianKit:On("kit.proposal", function(_, pr) proposals[#proposals + 1] = pr.state end)
            Mx = demo:Machine("mx", { initial = "a", states = {
                a = { on = { go = "b" } },
                b = { enter = function() say("enter b") error("enter broke", 0) end, confirm = { title = "Go on?" },
                      after = { late = 0.5 }, when = { five = { "demo.n", eq = 5 } },
                      activity = function(m) say("activity b") end,
                      on = { late = function() say("late") end, five = function() say("five") end,
                          confirmed = { done = true } },
                      exit = function() say("exit b") end } } })
            run = Mx:Start()
            Mx:Post(run, "go")
        """)
        s.run(1)
        self.do(s, "p:Set('n', 5, 'x')")
        s.run(0.1)
        self.assertEqual(self.get(s, "out"), ["enter b", "exit b"])
        self.assertEqual(self.get(s, "proposals"), {})
        self.assertEqual(self.get(s, "{ Mx.cur.phase, Mx.cur.reason, Mx.cur.detail }"), ["failed", "error", "enter broke"])


if __name__ == "__main__":
    unittest.main()
