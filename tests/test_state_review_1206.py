"""Regressions for the findings of the review before 0.10.5 (the state layer and the lab), under Lua 5.1 in the mock
client: a paused run's when and needs stand still and what it holds is bounded; an error that gets past the protected
calls (the client's "script ran too long") leaves no latch set - a batch's judging, a run's end, an extension going
off -; a value too big for one answer goes out cut; a machine's accepts names no outer event; lab.sm.wait ended as it
is asked tells no event; a probe does not wake on COMBAT_LOG_EVENT_UNFILTERED."""
import unittest

from kitmock import lupa, py
from test_state_review import Base

CUT = "script ran too long"


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Paused(Base):
    """a paused run: its states' when and its needs stand still, judged once as it goes on; at most M.HELD events wait"""

    def test_a_when_stands_still_while_paused(self):
        s = self.start()
        self.do(s, """
            p:Set("b", false, "init")
            Mx = demo:Machine("mx", { initial = "a", states = {
                a = { when = { up = { "demo.b", eq = true } }, on = { up = function() say("up") end } } } })
            run = Mx:Start()
            Mx:Pause(run)
            for i = 1, 30 do p:Set("b", true, "x") p:Set("b", false, "x") end
        """)
        self.assertEqual(self.get(s, "#Mx.cur.held"), 0)                           # nothing came: it stood still
        self.do(s, "Mx:Resume(run)")
        self.assertEqual(self.said(s), [])                                          # false now: nothing
        self.do(s, "Mx:Pause(run) p:Set('b', true, 'x') Mx:Resume(run)")
        self.assertEqual(self.said(s), ["up"])                                      # true now, false as it paused: once
        self.do(s, "Mx:Pause(run) Mx:Resume(run)")
        self.assertEqual(self.said(s), [])                                          # true then and now: not again
        self.do(s, "p:Set('b', false, 'x') p:Set('b', true, 'x')")
        self.assertEqual(self.said(s), ["up"])                                      # and it goes on judging
        self.assertEqual(self.get(s, "lines()") or [], [])

    def test_needs_stand_still_while_paused(self):
        s = self.start()
        self.do(s, """
            p:Set("n", 1, "init")
            Mn = demo:Machine("mn", { needs = { when = { "demo.n", eq = 5 } }, initial = "a", states = { a = {} } })
            run = Mn:Start()
            Mn:Pause(run)
            p:Set("n", 5, "x")
        """)
        self.assertEqual(self.get(s, "{ Mn.cur.phase, #Mn.cur.held }"), ["paused", 0])
        self.do(s, "Mn:Resume(run)")
        self.assertEqual(self.get(s, "S:Get('sm.demo.mn.phase')"), "running")      # met as it went on: it begins

    def test_at_most_fifty_events_wait(self):
        s = self.start()
        self.do(s, """
            got = {}
            Mh = demo:Machine("mh", { accepts = { "e" }, initial = "a", states = {
                a = { on = { e = function(m, ev) got[#got + 1] = ev.data end } } } })
            run = Mh:Start()
            Mh:Pause(run)
            for i = 1, 80 do Mh:Post(run, "e", i) end
        """)
        self.assertEqual(self.get(s, "{ #Mh.cur.held, M.HELD }"), [50, 50])
        self.assertEqual(self.get(s, "lines()") or [], [])                          # said once, as it goes on
        self.do(s, "Mh:Resume(run)")
        self.assertEqual(self.get(s, "got"), list(range(31, 81)))                   # the newest, in their order
        self.assertIn("30 events", self.get(s, "NS.LogLines('sm')[#NS.LogLines('sm')].text"))
        self.assertEqual(self.get(s, "lines()"), ["held demo.mh#1"])
        self.do(s, "Mh:Pause(run) for i = 1, 3 do Mh:Post(run, 'e', i) end Mh:Resume(run)")
        self.assertEqual(self.get(s, "lines()") or [], [])                          # none dropped: no line


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Cut(Base):
    """an error that gets past the protected calls leaves no latch set, and what was cut works again after it"""

    def test_a_batch_cut_while_judged(self):
        s = self.start()
        self.do(s, """
            p:Patch({ n = 1, s = "x" }, "init")
            t1 = S:Watch({ all = { { "demo.n", eq = 2 }, { "demo.s", has = true } } }, function(h) say("one", h) end)
            t2 = S:Watch({ all = { { "demo.s", eq = "b" }, { "demo.n", has = true } } }, function(h) say("two", h) end)
            local j1, safe = S.tokens[t1].watch.judge, NS.Safe
            NS.Safe = function(fn, ...) if fn == j1 then error("script ran too long", 0) end return safe(fn, ...) end
            cut = fails(p.Patch, p, { n = 2, s = "b" }, "both")
            NS.Safe = safe
        """)
        self.assertEqual(self.get(s, "{ cut, #S.held, S.tokens[t2].watch.k }"), [CUT, 0, 0])
        self.assertEqual(self.said(s), [])                                          # (that batch is not judged)
        self.do(s, "p:Patch({ n = 3, s = 'c' }, 'x') p:Patch({ n = 2, s = 'b' }, 'again')")
        self.assertEqual(self.said(s), ["one true", "two true"])
        self.do(s, "p:Patch({ n = 1, s = 'a' }, 'back')")
        self.assertEqual(self.said(s), ["one false", "two false"])

    def test_an_end_cut_leaves_the_run_able_to_end(self):
        s = self.start(errors=1)
        self.do(s, """
            EXIT = function() say("exit") end
            Me = demo:Machine("me", { initial = "a", states = { a = { exit = EXIT } } })
            run = Me:Start()
            local try = NS.Try
            NS.Try = function(fn, ...) if fn == EXIT then error("script ran too long", 0) end return try(fn, ...) end
            Me:Cancel(run)
            NS.Try = try
        """)
        self.assertEqual(self.get(s, "{ Me.cur.ending == nil, Me.cur.final == nil, M.draining }"), [True, True, False])
        self.do(s, "Me:Cancel(run)")
        self.assertEqual(self.get(s, "{ Me.cur.phase, S:Get('sm.demo.me.phase'), S:Get('sm.demo.me.end').reason }"),
                         ["cancelled", "cancelled", "cancelled"])
        self.assertEqual(self.get(s, "Me:Start()"), 2)                              # and the next one runs
        self.assertIn(CUT, s.errors()[0])

    def test_a_start_cut_before_it_was_handled(self):
        s = self.start()
        self.do(s, """
            Ms = demo:Machine("ms", { initial = "a", states = { a = { on = { fin = { done = true } } } } })
            local safe = NS.Safe
            NS.Safe = function() error("script ran too long", 0) end
            cut = fails(Ms.Start, Ms)
            NS.Safe = safe
        """)
        self.assertEqual(self.get(s, "{ cut, Ms.starting == nil, M.draining }"), [CUT, True, False])
        self.assertIn("its start was cut: script ran too long", self.get(s, "NS.LogLines('sm')[#NS.LogLines('sm')].text"))
        self.assertIsNone(self.get(s, "S:Get('sm.demo.ms.run')"))                  # (unborn: no cell written)
        self.assertEqual(self.get(s, "lines()"), ["cut demo.ms#1"])
        self.assertEqual(self.get(s, "Ms:Start()"), 2)                              # the next one runs
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.ms.run'), S:Get('sm.demo.ms.phase') }"), [2, "running"])
        self.do(s, "Ms:Post(2, 'fin')")
        self.assertEqual(self.get(s, "S:Get('sm.demo.ms.phase')"), "done")

    def test_a_start_cut_while_it_was_handled(self):
        s = self.start()
        self.do(s, """
            ENTER = function() say("enter") end
            Ms = demo:Machine("ms", { initial = "a", states = { a = { enter = ENTER } } })
            local safe, try = NS.Safe, NS.Try
            -- the mailbox's handling unprotected, the state's enter cut: the error gets out of the start's middle
            NS.Safe = function(fn, ...) if fn == M.Handle then return fn(...) end return safe(fn, ...) end
            NS.Try = function(fn, ...) if fn == ENTER then error("script ran too long", 0) end return try(fn, ...) end
            cut = fails(Ms.Start, Ms)
            NS.Safe, NS.Try = safe, try
        """)
        self.assertEqual(self.get(s, "{ cut, Ms.starting == nil, Ms.cur.final, M.draining }"), [CUT, True, True, False])
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.ms.run'), S:Get('sm.demo.ms.phase'), S:Get('sm.demo.ms.end').reason }"),
                         [1, "failed", "error"])
        self.assertIn("its start was cut", self.get(s, "S:Get('sm.demo.ms.end').detail"))
        self.assertEqual(self.get(s, "Ms:Start()"), 2)
        self.assertEqual(self.get(s, "{ S:Get('sm.demo.ms.phase'), S:Get('sm.demo.ms.end') }"), ["running"])
        self.assertEqual(self.said(s), ["enter"])

    def test_an_extension_goes_off_when_its_state_branches_fail(self):
        s = self.start(errors=1)
        self.do(s, """
            torn, told = 0, {}
            cx = WuxianKit:Extension("cutx", { title = "Cut", teardown = function() torn = torn + 1 end })
            WuxianKit:On("kit.extension", function(_, data) told[#told + 1] = tostring(data.id) .. " " .. tostring(data.on) end)
        """)
        s.run(0.1)
        self.do(s, """
            told = {}
            local live = NS.StateLive
            NS.StateLive = function() error("script ran too long", 0) end
            NS.Disable(cx)
            NS.StateLive = live
        """)
        self.assertEqual(self.get(s, "{ torn, told, cx.active }"), [1, ["cutx false"], False])
        self.do(s, "NS.Enable(cx)")
        self.assertEqual(self.get(s, "{ told, cx.active }"), [["cutx false", "cutx true"], True])
        self.assertIn(CUT, s.errors()[0])


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Out(Base):
    """a value that alone is more than one answer's budget goes out as { cut = true, bytes }; machines' outer events
    are the runtime's; lab.sm.wait ended as it is asked; no probe hears the combat log"""
    lab = ("state", "sm")

    # (the tests' audit holds a cell to 2,000 bytes: not here)
    BIG = "S.audit = nil big = {} for i = 1, 30000 do big[i] = 'abcdefghij' end"

    def call(self, s, id, args):
        return self.get(s, f"WuxianKit:Call('{id}', {args}, {{ source = 'agent' }})")

    def test_a_record_too_big_for_an_answer(self):
        s = self.start()
        self.call(s, "lab.state.watch", "{ prefixes = { 'demo' } }")
        seq = self.get(s, "S:Told()")
        self.do(s, self.BIG + " p:Set('t', big, 'big') p:Set('n', 7, 'small') p:Note('msg', big, 'loud')")
        got = self.call(s, "lab.state.changes", f"{{ since = {seq}, prefixes = {{ 'demo' }} }}")
        items = got["items"]
        self.assertEqual([i["path"] for i in items], ["demo.t", "demo.n", "demo.msg"])
        self.assertEqual(items[0]["to"]["cut"], True)
        self.assertGreater(items[0]["to"]["bytes"], self.get(s, "NS.ANSWER_BYTES"))
        self.assertEqual((items[1]["to"], items[2]["note"]["cut"]), (7, True))
        self.assertNotIn("more", got)
        # read one at a time: each page moves on (the reader never asks for the same record twice)
        page = self.call(s, "lab.state.changes", f"{{ since = {seq}, prefixes = {{ 'demo' }}, limit = 1 }}")
        self.assertEqual((page["items"][0]["to"]["cut"], page["more"]), (True, True))
        page = self.call(s, "lab.state.changes", f"{{ since = {page['seq']}, prefixes = {{ 'demo' }}, limit = 1 }}")
        self.assertEqual(page["items"][0]["to"], 7)
        # get: the cell cut, a field inside it as it is
        self.assertEqual(self.call(s, "lab.state.get", "{ path = 'demo.t' }")["value"]["cut"], True)
        self.assertEqual(self.call(s, "lab.state.get", "{ path = 'demo.t.3' }")["value"], "abcdefghij")
        self.assertEqual(self.get(s, "NS.StateOut.Cut('short')"), "short")

    def test_a_machines_status_with_a_big_pub(self):
        s = self.start()
        self.do(s, self.BIG + """
            Mp = demo:Machine("mp", { initial = "a", states = { a = { enter = function(m)
                m:Publish("big", big) m:Publish("small", 3) end } } })
            Mp:Start()
        """)
        st = self.call(s, "lab.sm.status", "{ machine = 'demo.mp' }")
        self.assertEqual((st["pub"]["big"]["cut"], st["pub"]["small"]), (True, 3))

    def test_accepts_names_no_outer_event(self):
        s = self.start()
        for event in ("pause", "resume", "cancel", "manual", "preempted"):
            err = self.get(s, f"fails(demo.Machine, demo, 'ma', {{ accepts = {{ '{event}' }}, initial = 'a', "
                              f"states = {{ a = {{}} }} }})")
            self.assertIn(f"demo.ma: accepts: {event} is an outer event", err)
        self.assertFalse(self.get(s, "fails(demo.Machine, demo, 'ma', { accepts = { 'halted', 'taken' }, initial = 'a', "
                                     "states = { a = {} } })"))
        # so post never goes round the proposal resume asks for
        self.do(s, "Ma = M.Get('demo.ma') run = Ma:Start() Ma:Pause(run)")
        err = self.get(s, "fails(WuxianKit.Call, WuxianKit, 'lab.sm.post', { machine = 'demo.ma', run = run, "
                          "event = 'resume' }, { source = 'agent' })")
        self.assertIn("demo.ma takes halted, taken from outside, not resume", err)
        self.assertEqual(self.get(s, "Ma.cur.phase"), "paused")

    def test_only_the_player_answers_a_confirm(self):
        """confirmed, declined, expired and child are the runtime's alone (M.CORE): no accepts, timer or when names one,
        m:Post, Machine:Post and lab.sm.post refuse them, so nothing from outside clicks for the player"""
        s = self.start()
        for event in ("confirmed", "declined", "expired", "child"):
            err = self.get(s, f"fails(demo.Machine, demo, 'ma', {{ accepts = {{ '{event}' }}, initial = 'a', "
                              f"states = {{ a = {{ on = {{ {event} = {{ done = true }} }} }} }} }})")
            self.assertIn(f"demo.ma: accepts: {event} is ", err)
            self.assertIn("only", err)
            for kind in ("every", "after"):
                err = self.get(s, f"fails(demo.Machine, demo, 'ma', {{ initial = 'a', states = {{ a = {{ "
                                  f"{kind} = {{ {event} = 1 }}, on = {{ {event} = {{ done = true }} }} }} }} }})")
                self.assertIn(f"demo.ma: state a: {kind}.{event}: {event} is ", err)
            err = self.get(s, f"fails(demo.Machine, demo, 'ma', {{ initial = 'a', states = {{ a = {{ "
                              f"when = {{ {event} = {{ 'demo.b', eq = true }} }}, on = {{ {event} = {{ done = true }} }} "
                              f"}} }} }})")
            self.assertIn(f"demo.ma: state a: when.{event}: {event} is ", err)
        # a machine that asks, with the answer it waits for in no accepts: post, m:Post and Machine:Post refuse it
        self.do(s, """
            Mc = demo:Machine("mc", { accepts = { "taken" }, initial = "ask", states = {
                ask = { confirm = { title = "Really?" }, on = { confirmed = { done = "went on" }, declined = "ask",
                    child = { done = "child" }, poke = function(m) say(fails(m.Post, m, "confirmed")) end } } } })
            run = Mc:Start()
        """)
        for event in ("confirmed", "declined", "expired", "child"):
            err = self.get(s, f"fails(WuxianKit.Call, WuxianKit, 'lab.sm.post', {{ machine = 'demo.mc', run = run, "
                              f"event = '{event}' }}, {{ source = 'agent' }})")
            self.assertIn(f"demo.mc: {event} is ", err)
            self.assertIn(f"Machine:Post(run, event, data): {event} is ",
                          self.get(s, f"fails(Mc.Post, Mc, run, '{event}')"))
        self.do(s, "Mc:Post(run, 'poke')")
        self.assertIn("m:Post(event, data): confirmed is the player's answer", self.said(s)[0])
        # whatever else gets one into the mailbox (not the runtime's): dropped, with a line
        self.do(s, "M.Push({ def = Mc, run = run, name = 'confirmed' })")
        self.assertEqual((self.get(s, "S:Get('sm.demo.mc.phase')"), self.get(s, "S:Get('sm.demo.mc.state')")),
                         ("running", "ask"))
        self.assertIn("dropped demo.mc#1", self.get(s, "lines()"))
        # the player's click still goes on
        self.do(s, "local list = WuxianKit:Proposals() NS.Act('run', list[#list].id)")
        self.assertEqual(self.get(s, "S:Get('sm.demo.mc.end')"), {"reason": "done", "detail": "went on"})

    def test_a_machine_wait_ended_as_asked_tells_no_event(self):
        s = self.start()
        self.do(s, """
            waited = {}
            WuxianKit:On("kit.state.waited", function(_, data) waited[#waited + 1] = data end)
            Mw = demo:Machine("mw", { initial = "a", states = { a = {} } })
            run = Mw:Start()
            M.p:Set("demo.mw.run", 99, "x")           -- (the tree says another run: its fail holds as it is asked)
        """)
        got = self.call(s, "lab.sm.wait", "{ machine = 'demo.mw' }")
        self.assertEqual((got["ended"], got["machine"], got["run"]), (False, "demo.mw", 1))
        s.run(0.5)
        self.assertEqual(self.get(s, "#waited"), 0)
        self.do(s, "M.p:Set('demo.mw.run', run, 'x')")
        got = self.call(s, "lab.sm.wait", "{ machine = 'demo.mw' }")               # one that waits: told as before
        self.do(s, "Mw:Cancel(run)")
        self.assertEqual(self.get(s, "{ #waited, waited[1].wait, waited[1].reason }"), [1, got["wait"], "cancelled"])

    def test_no_probe_wakes_on_the_combat_log(self):
        s = self.start()
        self.do(s, "pc = WuxianKit:Extension('pcx', { title = 'P' }):Provide('pcx', { shape = { x = 'number' } })")
        err = self.get(s, "fails(pc.Probe, pc, 'x', { read = function() return 1 end, "
                          "wake = { 'PLAYER_ENTERING_WORLD', 'COMBAT_LOG_EVENT_UNFILTERED' } })")
        self.assertIn("COMBAT_LOG_EVENT_UNFILTERED is restricted", err)


if __name__ == "__main__":
    unittest.main()
