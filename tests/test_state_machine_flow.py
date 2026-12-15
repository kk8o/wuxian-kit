"""Machines (Core/State/Machine.lua), the rest (tests/test_state_machine.py has the runtime itself): needs (waiting,
begun by itself, the timeout); children; starting through a proposal (the click, a pre-approved category, combat,
undo); a state that asks the player; the outer events; the heartbeat; the extension going off; a definition replaced;
restart; the capabilities the lab gate declares; the gate of the start capabilities; a UI reload."""
import unittest

from kitmock import lupa, py
from test_state_machine import SETUP, Machines


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Needs(Machines):
    def test_waiting_until_its_needs_are_met(self):
        s = self.start()
        self.do(s, """
            T = demo:Machine("t", {
                needs = { when = { "demo.busy", ne = true }, machines = { ["demo.sort"] = "done" }, timeout = 30 },
                initial = "a", states = { a = { enter = hook("a+"), on = { fin = { done = true } } } } })
            C = simple("sort")
            base = Clock:Count()
            p:Set("busy", true, "x")
            record()
        """)
        self.assertEqual(self.get(s, "T:Start()"), 1)
        self.assertEqual(self.get(s, "cells('t')"), {"run": 1, "phase": "waiting",
                                                    "waiting": {"when": True, "machines": ["demo.sort"]}})
        self.assertEqual(self.take(s, "batches"), ["player: t.phase=waiting, t.run=1, t.waiting={machines={1=demo.sort},when=true}"])
        self.assertEqual((self.take(s), self.get(s, "T:Status().phase"), self.get(s, "Clock:Count() - base")),
                         ([], "waiting", 1))
        self.assertEqual(self.get(s, "two(T:Start())"), ["nil", "running"])         # it is under way
        self.do(s, "T:Post(1, 'fin')")                                              # in no state yet: nothing
        self.do(s, "p:Set('busy', false, 'IDLE')")
        seq = self.get(s, "S.seq")
        self.assertEqual((self.take(s, "batches"), self.get(s, "causes[#causes]")),
                         (["needs: t.waiting={machines={1=demo.sort}}"], seq - 1))    # what is missing follows
        self.do(s, "C:Start() C:Post(1, 'go')")
        self.assertEqual(self.get(s, "cells('t').phase"), "waiting")
        self.take(s)
        self.take(s, "batches")
        self.do(s, "C:Post(1, 'fin')")                                              # the last one met: it begins by itself
        self.assertEqual(self.take(s), ["b-", "a+"])
        got = self.take(s, "batches")
        self.assertEqual(got, ["fin: sort.end={reason=done}, sort.phase=done",
                               "needs: t.phase=running, t.state=a, t.waiting=gone"])
        self.assertEqual(self.get(s, "cells('t')"), {"run": 1, "phase": "running", "state": "a"})
        self.assertEqual(self.get(s, "causes[#causes]"), self.get(s, "S.seq") - 3)  # the record of sort's phase
        self.assertEqual((self.get(s, "Clock:Count() - base"), self.get(s, "next(S.watchers)")), (0, None))
        s.run(40)                                                                   # the timeout ended with the waiting
        self.assertEqual(self.get(s, "cells('t').phase"), "running")
        self.do(s, "T:Post(1, 'fin') T:Start()")                                    # met as it starts: running at once
        self.assertEqual(self.take(s, "batches")[-1], "player: t.end=gone, t.phase=running, t.run=2")
        self.assertEqual(self.get(s, "next(S.watchers)"), None)

    def test_needs_not_met_in_time(self):
        s = self.start()
        self.do(s, """
            T = demo:Machine("t", { needs = { when = { "demo.busy", ne = true }, timeout = 3 },
                initial = "a", states = { a = { enter = hook("a+") } } })
            base = Clock:Count()
            p:Set("busy", true, "x")
            record()
            T:Start()
            T:Wait(function(info) note("heard " .. info.reason .. " " .. tostring(info.detail)) end)
        """)
        s.run(2.9)
        self.assertEqual(self.get(s, "cells('t').phase"), "waiting")
        s.run(0.2)
        self.assertEqual(self.get(s, "cells('t')"), {"run": 1, "phase": "failed", "end": {"reason": "blocked", "detail": "needs"}})
        self.assertEqual(self.take(s, "batches")[-1], "timeout: t.end={detail=needs,reason=blocked}, t.phase=failed, t.waiting=gone")
        self.assertEqual(self.take(s), ["heard blocked needs"])
        self.assertEqual((self.get(s, "Clock:Count() - base"), self.get(s, "next(S.watchers)")), (0, None))
        # paused while it waits: the timeout stands still, and it begins when it is resumed
        self.do(s, "T:Start() T:Pause()")
        s.run(10)
        self.do(s, "p:Set('busy', false, 'x')")
        self.assertEqual((self.get(s, "cells('t').phase"), self.take(s)), ("paused", []))
        self.do(s, "T:Resume()")
        self.assertEqual((self.get(s, "cells('t').phase"), self.take(s)), ("running", ["a+"]))
        self.do(s, "T:Cancel() p:Set('busy', true, 'x') T:Start() T:Cancel()")     # cancelled while it waits
        self.assertEqual((self.get(s, "cells('t').phase"), self.get(s, "cells('t').run"),
                          self.get(s, "Clock:Count() - base"), self.get(s, "next(S.watchers)")), ("cancelled", 3, 0, None))


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Children(Machines):
    def test_children(self):
        s = self.start()
        self.do(s, """
            C = demo:Machine("child", { args = { n = "number" }, initial = "a", states = {
                a = { enter = hook("c+"), exit = hook("c-"), on = { fin = function(m) m:Done({ n = m.args.n }) end } } } })
            P = demo:Machine("parent", { initial = "a", states = {
                a = { enter = function(m) note("started " .. show(two(m:Start("demo.child", { n = 7 })))) end,
                    on = { child = function(m, ev) note("child " .. show(ev.data)) end, wait = "w", fin = { done = true } } },
                w = { activity = function(m)
                        local run = m:Start("demo.child", { n = 8 })
                        local info = m:Await(run)
                        note("awaited " .. show(info))
                        note("again " .. m:Await(run, "demo.child").run)       -- one that ended: at once
                        note(fails(m.Await, m, 99))
                        m:Start("demo.child", { n = 9 })
                    end,
                    on = { child = function(m, ev) note("child of w " .. ev.data.reason) end } },
            } })
        """)
        self.assertEqual(self.get(s, "P:Start()"), 1)
        self.assertEqual(self.take(s), ["started {1=1,2=nil}", "c+"])               # the child begins after the handler
        self.assertEqual(self.get(s, "cells('child')"), {"run": 1, "phase": "running", "state": "a",
                                                        "parent": {"machine": "demo.parent", "run": 1}})
        self.do(s, "C:Post(1, 'fin')")
        self.assertEqual(self.take(s), ["c-", "child {machine=demo.child,phase=done,reason=done,result={n=7},run=1}"])
        # the parent paused and resumed: the child with it; one paused on its own stays so
        self.do(s, "P:Post(1, 'wait')")
        self.assertEqual(self.take(s), ["c+"])
        self.do(s, "P:Pause()")
        self.assertEqual((self.get(s, "cells('parent').phase"), self.get(s, "cells('child').phase")), ("paused", "paused"))
        self.do(s, "P:Resume()")
        self.assertEqual((self.get(s, "cells('parent').phase"), self.get(s, "cells('child').phase")), ("running", "running"))
        self.do(s, "C:Pause() P:Pause() P:Resume()")
        self.assertEqual((self.get(s, "cells('parent').phase"), self.get(s, "cells('child').phase")), ("running", "paused"))
        self.do(s, "C:Resume() C:Post(2, 'fin')")
        got = self.take(s)
        self.assertEqual(got[:4], ["c-", "child of w done",
                                   "awaited {machine=demo.child,phase=done,reason=done,result={n=8},run=2}", "again 2"])
        self.assertIn("m:Await(run, machine): this run started no child with run 99", got[4])
        self.assertEqual(got[5:], ["c+"])
        self.assertEqual(self.get(s, "cells('child').parent"), {"machine": "demo.parent", "run": 1})
        # the parent cancelled: the child too
        self.do(s, "P:Cancel()")
        self.assertEqual(self.take(s), ["c-"])
        self.assertEqual(self.get(s, "cells('child')")["end"], {"reason": "cancelled", "detail": "parent"})
        # and when the parent ends in any way
        self.do(s, "P:Start() P:Post(2, 'fin')")
        self.assertEqual(self.take(s), ["started {1=4,2=nil}", "c+", "c-"])
        self.assertEqual((self.get(s, "cells('parent').phase"), self.get(s, "cells('child')")["end"]),
                         ("done", {"reason": "cancelled", "detail": "parent"}))
        # a machine that runs already is no child: the start is refused, and it goes on when the parent ends
        self.do(s, "C:Start({ n = 1 }) P:Start() P:Post(3, 'fin')")
        self.assertEqual(self.take(s), ["c+", "started {1=nil,2=running}"])
        self.assertEqual((self.get(s, "cells('child').phase"), self.get(s, "cells('child').parent")), ("running", None))
        self.assertIn("m:Start(machine, args): no machine demo.nope", self.get(s, "fails(function() P.cur:Start('demo.nope') end)"))

    def test_a_child_started_by_a_run_that_ends_at_once(self):
        s = self.start(errors=1)
        self.do(s, """
            C = simple("child")
            P = demo:Machine("parent", { initial = "a", states = {
                a = { enter = function(m) kid = m:Start("demo.child") error("no way", 0) end } } })
            P:Start()
        """)
        self.assertEqual((self.get(s, "kid"), self.get(s, "cells('parent').phase"), self.get(s, "cells('child')"), self.take(s)),
                         (1, "failed", {}, []))                                     # it never begins
        self.assertEqual((self.get(s, "C:Start()"), self.get(s, "cells('child').phase")), (2, "running"))


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Proposed(Machines):
    lab = ("state", "sm")                                  # (the start capabilities are the lab module sm's)
    COLLECT = """
        D = demo:Machine("collect", { title = "Collect", doc = "collects the mail", args = { sender = "string" },
            confirm = { title = "Collect the mail", category = "mail" },
            initial = "a", states = { a = { enter = hook("a+"), exit = hook("a-"), on = { fin = { done = true } } } } })
        function call(args) return WuxianKit:Call("demo.collect.start", args, { source = "agent" }) end
        function state(id) return WuxianKit:Proposal(id).state end
    """

    def test_started_by_a_proposal(self):
        s = self.start()
        self.do(s, "N = simple('plain')" + self.COLLECT + "record()")
        self.assertEqual(self.get(s, "WuxianKit:Capability('demo.plain.start')"), None)    # no confirm, no args: Lua only
        cap = self.get(s, "WuxianKit:Capability('demo.collect.start')")
        self.assertEqual((cap["kind"], cap["title"], cap["args"], cap["undoable"]),
                         ("do", "Collect the mail", {"sender": "string", "restart": "boolean?"}, True))
        self.assertIn("proposes to start the machine demo.collect: collects the mail", cap["doc"])
        self.do(s, "pr = call({ sender = 'bank' })")
        step = self.get(s, "pr.steps[1]")
        self.assertEqual((self.get(s, "pr.state"), step["cap"], step["scope"], step["preview"]),
                         ("pending", "demo.collect.start", "demo.mail", ["Collect the mail"]))
        self.assertEqual((self.get(s, "cells('collect')"), self.take(s)), ({}, []))   # nothing yet
        self.assertTrue(self.get(s, "NS.Act('run', pr.id)"))
        self.assertEqual((self.get(s, "state(pr.id)"), self.get(s, "WuxianKit:Proposal(pr.id).steps[1].result")),
                         ("done", {"run": 1}))                                      # done: it started, no more
        self.assertEqual((self.get(s, "cells('collect')"), self.take(s)), ({"run": 1, "phase": "running", "state": "a"}, ["a+"]))
        self.assertEqual(self.take(s, "batches"), ["proposal: collect.phase=running, collect.run=1, collect.state=a"])
        self.assertEqual(self.get(s, "D.cur.args"), {"sender": "bank"})             # (restart is not the machine's)
        # under way: refused, unless restart
        self.assertIn("demo.collect.start: demo.collect is running (run 1): restart = true replaces it",
                      self.get(s, "fails(call, { sender = 'auction' })"))
        self.assertIn("demo.collect.start: sender is a string, not a number", self.get(s, "fails(call, { sender = 5 })"))
        self.do(s, "pr = call({ sender = 'auction', restart = true }) NS.Act('run', pr.id)")
        self.assertEqual((self.take(s), self.get(s, "cells('collect').run"), self.get(s, "D.cur.args.sender")),
                         (["a-", "a+"], 2, "auction"))
        self.assertEqual(self.take(s, "batches"), ["restart: collect.end={reason=replaced}, collect.phase=cancelled",
                                                   "proposal: collect.end=gone, collect.phase=running, collect.run=2"])
        # its category pre-approved: without the click
        self.do(s, "D:Cancel() NS.Act('grant', 'demo.mail', true) pr = call({ sender = 'guild' })")
        self.assertEqual((self.get(s, "pr.state"), self.get(s, "pr.auto"), self.get(s, "cells('collect').run"),
                          self.get(s, "cells('collect').phase")), ("done", True, 3, "running"))
        # a start that fails at once fails the proposal
        self.do(s, """
            B = demo:Machine("bad", { confirm = true, initial = "a", states = {
                a = { when = { x = { "demo.nope", eq = 1 } }, on = { x = "a" } } } })
            pr = WuxianKit:Call("demo.bad.start", {})
            NS.Act("run", pr.id)
        """)
        self.assertEqual(self.get(s, "state(pr.id)"), "failed")
        self.assertIn("demo.bad did not start: state a: when.x: demo.nope names no cell or signal", self.get(s, "WuxianKit:Proposal(pr.id).error"))

    def test_a_start_that_failed_having_changed_nothing_is_put_back(self):
        """a start that failed before its run began, replacing none (no run, or one that ended at its start): nothing to
        put back, so the failure says no step stayed and the history keeps nothing; one that replaced a run under way
        did change the game (that run is cancelled): told as left, kept in the history"""
        s = self.start(errors=1)                                                    # (the hook's error, reported)
        self.do(s, self.COLLECT + """
            B = demo:Machine("bad", { confirm = true, initial = "a", states = {
                a = { when = { x = { "demo.nope", eq = 1 } }, on = { x = "a" } } } })
            pr = WuxianKit:Call("demo.bad.start", {})
            NS.Act("run", pr.id)
        """)
        p = self.get(s, "WuxianKit:Proposal(pr.id)")
        self.assertEqual((p["state"], p.get("left")), ("failed", None))
        self.assertNotIn("not put back", p["error"])
        self.assertNotIn("is over", s.chat())
        self.assertEqual(self.get(s, "WuxianKit:Proposal(pr.id).undoable"), None)
        self.assertFalse(any(h["id"] == p["id"] for h in self.get(s, "WuxianKitDB.history") or []))
        # with steps before it: those are put back, the start has nothing to
        self.do(s, """
            pr = WuxianKit:Propose({ { "demo.collect.start", { sender = "bank" } }, { "demo.bad.start", {} } },
                { source = "agent" })
            NS.Act("run", pr.id)
        """)
        p = self.get(s, "WuxianKit:Proposal(pr.id)")
        self.assertEqual((p["state"], p.get("left"), self.get(s, "cells('collect').phase")), ("failed", None, "cancelled"))
        # a run under way replaced by a start that then failed: that run stays cancelled, and that is told
        self.do(s, """
            K = demo:Machine("flaky", { confirm = true, args = { bad = "boolean?" }, initial = "a", states = {
                a = { enter = function(m) if m.args.bad then error("no way") end end } } })
            K:Start({})
            pr = WuxianKit:Call("demo.flaky.start", { bad = true, restart = true })
            NS.Act("run", pr.id)
        """)
        p = self.get(s, "WuxianKit:Proposal(pr.id)")
        self.assertEqual((p["state"], p.get("left")), ("failed", [1]), p.get("error"))
        self.assertIn("not put back: step 1 (demo.flaky.start): That run of demo.flaky is over", p["error"])
        self.assertTrue(any(h["id"] == p["id"] for h in self.get(s, "WuxianKitDB.history")))

    def test_undoing_the_proposal_cancels_that_run(self):
        s = self.start()
        self.do(s, self.COLLECT + "pr = call({ sender = 'bank' }) NS.Act('run', pr.id)")
        self.assertEqual((self.get(s, "WuxianKit:Proposal(pr.id).undoable"), self.get(s, "cells('collect').phase")), (True, "running"))
        self.assertTrue(self.get(s, "NS.Act('undo', pr.id)"))
        self.assertEqual((self.get(s, "state(pr.id)"), self.get(s, "cells('collect')")),
                         ("undone", {"run": 1, "phase": "cancelled", "state": "a",
                                     "end": {"reason": "cancelled", "detail": "undone"}}))
        self.assertEqual(self.take(s), ["a+", "a-"])
        # a run that is no longer the current one is left alone, and the undo says it did nothing
        self.do(s, "pr = call({ sender = 'bank' }) NS.Act('run', pr.id) D:Post(2, 'fin') D:Start({ sender = 'mine' })")
        self.assertEqual(self.get(s, "{ NS.Act('undo', pr.id) }"), [False, "That run of Collect is over: nothing to undo"])
        self.assertEqual((self.get(s, "state(pr.id)"), self.get(s, "cells('collect').run"), self.get(s, "cells('collect').phase")),
                         ("done", 3, "running"))
        self.assertIn("That run of Collect is over: nothing to undo", s.chat())
        self.do(s, "D:Post(3, 'fin')")                                              # over, and no other run since: the same
        self.assertEqual(self.get(s, "{ NS.Act('undo', pr.id) }"), [False, "That run of Collect is over: nothing to undo"])

    def test_in_combat_the_start_waits(self):
        s = self.start()
        self.do(s, self.COLLECT)
        s.g("__combat")(True)
        self.do(s, "pr = call({ sender = 'bank' }) NS.Act('run', pr.id)")
        self.assertEqual((self.get(s, "state(pr.id)"), self.get(s, "cells('collect')")), ("queued", {}))
        s.g("__combat")(False)
        self.assertEqual((self.get(s, "state(pr.id)"), self.get(s, "cells('collect').phase")), ("done", "running"))

    def test_in_combat_a_confirmation_runs_at_once(self):
        """the start waits for the end of combat; a running machine's confirmation does not (it changes nothing in the
        game)"""
        s = self.start()
        self.do(s, """
            B = demo:Machine("buy", { title = "Buying", initial = "look", states = {
                look = { on = { found = "ask" } },
                ask = { confirm = { title = "Buy it" }, on = { confirmed = "pay" } },
                pay = { on = { fin = { done = true } } },
            } })
            function last() local list = WuxianKit:Proposals() return list[#list] end
            function state(id) return WuxianKit:Proposal(id).state end
            B:Start() B:Post(1, "found")
        """)
        s.g("__combat")(True)
        self.do(s, "id = last().id NS.Act('run', id)")
        self.assertEqual((self.get(s, "state(id)"), self.get(s, "cells('buy').state")), ("done", "pay"))
        s.g("__combat")(False)

    def test_a_state_that_asks_the_player(self):
        s = self.start()
        self.assertEqual(self.get(s, "WuxianKit:Capability('kit.sm.confirm')"), None)    # none until a machine asks
        self.do(s, """
            B = demo:Machine("buy", { title = "Buying", initial = "look", states = {
                look = { on = { found = "ask", maybe = "ask2", hurry = "ask3" } },
                ask = { confirm = { title = "Buy it", category = "spend" }, enter = hook("ask+"), exit = hook("ask-"),
                    on = { confirmed = "pay" } },
                ask2 = { confirm = { title = "Really", ttl = 20 },
                    on = { confirmed = "pay", declined = "look", expired = { fail = "timeout", detail = "nobody home" } } },
                ask3 = { confirm = { title = "Quick" }, after = { tired = 5 }, on = { confirmed = "pay", tired = "look" } },
                pay = { enter = hook("pay+"), on = { fin = { done = true } } },
            } })
            function open()                                                   -- the proposal that waits for the player
                local list = WuxianKit:Proposals()
                local pr = list[#list]
                return pr.state == "pending" and pr or nil
            end
            function state(id) return WuxianKit:Proposal(id).state end
            record()
            B:Start() B:Post(1, "found")
        """)
        self.assertEqual(self.get(s, "WuxianKit:Capability('kit.sm.confirm').kind"), "do")
        pr = self.get(s, "open()")
        step = pr["steps"][0]
        self.assertEqual((pr["title"], pr["source"], step["cap"], step["args"], step["scope"], step["preview"][0]),
                         ("Buy it", "addon:demo", "kit.sm.confirm", {"machine": "demo.buy", "run": 1, "state": "ask"},
                          "demo.spend", "Buying: Buy it"))             # the extension's own category
        self.assertEqual((self.get(s, "cells('buy').state"), self.take(s)), ("ask", ["ask+"]))   # it stays in the state
        self.do(s, "id = open().id NS.Act('run', id)")
        self.assertEqual((self.get(s, "state(id)"), self.get(s, "cells('buy').state"), self.take(s)),
                         ("done", "pay", ["ask-", "pay+"]))
        self.assertEqual(self.take(s, "batches")[-1], "confirmed: buy.state=pay")
        # declined, with no handler: the run fails with that reason
        self.do(s, "B:Post(1, 'fin') B:Start() B:Post(2, 'found') id = open().id NS.Act('decline', id)")
        self.assertEqual((self.get(s, "state(id)"), self.get(s, "cells('buy').phase"), self.get(s, "cells('buy')")["end"]),
                         ("declined", "failed", {"reason": "declined"}))
        self.assertEqual(self.take(s, "batches")[-1], "declined: buy.end={reason=declined}, buy.phase=failed")
        # expired, with no handler
        self.do(s, "B:Start() B:Post(3, 'found') id = open().id")
        s.run(301)
        self.assertEqual((self.get(s, "state(id)"), self.get(s, "cells('buy')")["end"]), ("expired", {"reason": "expired"}))
        # with handlers they decide
        self.do(s, "B:Start() B:Post(4, 'maybe') id = open().id NS.Act('decline', id)")
        self.assertEqual((self.get(s, "cells('buy').phase"), self.get(s, "cells('buy').state")), ("running", "look"))
        self.do(s, "B:Post(4, 'maybe') id = open().id")
        s.run(21.5)
        self.assertEqual((self.get(s, "state(id)"), self.get(s, "cells('buy')")["end"]),
                         ("expired", {"reason": "timeout", "detail": "nobody home"}))
        # the state left before the player answered: the proposal is taken back
        self.take(s)
        self.do(s, "B:Start() B:Post(5, 'hurry') id = open().id")
        s.run(5.2)
        self.assertEqual((self.get(s, "state(id)"), self.get(s, "cells('buy').state"), self.get(s, "cells('buy').phase")),
                         ("declined", "look", "running"))
        self.assertFalse(self.get(s, "NS.Act('run', id)"))
        self.do(s, "B:Post(5, 'hurry') id = open().id B:Cancel()")                  # so when the run ends
        self.assertEqual(self.get(s, "state(id)"), "declined")
        # only a run that waits in that state can be confirmed
        self.assertEqual(self.get(s, "WuxianKit:Check('kit.sm.confirm', { machine = 'demo.buy', run = 5, state = 'ask3' })"),
                         "demo.buy is not waiting for this confirmation (run 5, state ask3)")
        # no category: a scope of the step's own that nobody can tick (kit.sm.<ext>.<name>)
        self.do(s, "B:Start() B:Post(6, 'maybe')")
        self.assertEqual(self.get(s, "open().steps[1].scope"), "kit.sm.demo.buy")
        self.do(s, "B:Cancel()")
        # its category pre-approved (the extension's, <ext>.<category>): confirmed as it is entered
        self.take(s)
        self.do(s, "NS.Act('grant', 'demo.spend', true) B:Start() B:Post(7, 'found')")
        self.assertEqual((self.get(s, "cells('buy').state"), self.take(s), self.get(s, "open()")),
                         ("pay", ["ask+", "ask-", "pay+"], None))

    def test_one_category_for_the_start_and_the_way(self):
        """a state's confirm.category is the scope the start capability has: ticked once, the player is asked neither
        to start nor on the way"""
        s = self.start()
        self.do(s, """
            D = demo:Machine("parcel", { title = "Parcel", confirm = { title = "Send", category = "mail" },
                initial = "write", states = {
                    write = { on = { seal = "ask" } },
                    ask = { confirm = { title = "Seal the parcel", category = "mail" }, on = { confirmed = "on" } },
                    on = { on = { fin = { done = true } } } } })
            function pending()
                local n = 0
                for _, pr in ipairs(WuxianKit:Proposals()) do
                    if pr.state == "pending" then n = n + 1 end
                end
                return n
            end
        """)
        self.do(s, "pr = WuxianKit:Call('demo.parcel.start', {}, { source = 'agent' })")
        self.assertEqual((self.get(s, "pr.state"), self.get(s, "pr.steps[1].scope")), ("pending", "demo.mail"))
        self.do(s, "NS.Act('run', pr.id) D:Post(1, 'seal')")
        self.assertEqual((self.get(s, "pending()"), self.get(s, "cells('parcel').state")), (1, "ask"))   # not ticked: asked
        self.do(s, "D:Cancel() NS.Act('grant', 'demo.mail', true)")                 # the player ticks Mail
        self.do(s, "pr = WuxianKit:Call('demo.parcel.start', {}, { source = 'agent' }) D:Post(2, 'seal')")
        self.assertEqual((self.get(s, "pr.auto"), self.get(s, "pending()"), self.get(s, "cells('parcel').state")),
                         (True, 0, "on"))
        # only the core's own capability may name another extension's category
        self.do(s, """
            other = WuxianKit:Extension("other", { title = "Other" })
            cap = other:Do("stamp", { title = "Stamp", scope = function() return "mail", demo end, apply = function() end })
        """)
        s.run(0.1)
        self.assertEqual(self.get(s, "WuxianKit:Call('other.stamp', {}).steps[1].scope"), "other.mail")


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Outer(Machines):
    def test_the_outer_events(self):
        s = self.start()
        self.do(s, """
            T = demo:Machine("t", { cancel = hook("cancel hook"), pause = hook("pause hook"), resume = hook("resume hook"),
                initial = "a", states = { a = { exit = hook("a-"), on = { fin = { done = true } } } } })
            F = demo:Machine("f", { on_manual = "fail", initial = "a", states = { a = {} } })
            record()
            T:Start() T:Post(1, "halted", "link lost")
        """)
        self.assertEqual(self.take(s), ["a-"])
        self.assertEqual(self.take(s, "batches")[-1], "halted: t.end={detail=link lost,reason=halted}, t.phase=failed")
        self.do(s, "T:Start() T:Pause() T:Post(2, 'halted', { detail = 'again' })")   # paused too: it never goes on
        self.assertEqual(self.take(s), ["pause hook", "a-"])
        self.assertEqual(self.get(s, "cells('t')")["end"], {"reason": "halted", "detail": "again"})
        self.do(s, "T:Resume()")
        self.assertEqual((self.get(s, "cells('t').phase"), self.take(s)), ("failed", []))
        self.do(s, "T:Start() T:Post(3, 'manual')")                                 # the player's hand: paused by default
        self.assertEqual((self.take(s), self.take(s, "batches")[-1]), (["pause hook"], "manual: t.phase=paused"))
        self.do(s, "T:Post(3, 'resume') T:Post(3, 'preempted')")
        self.assertEqual((self.take(s), self.take(s, "batches")), (["resume hook", "pause hook"],
                                                                   ["resume: t.phase=running", "preempted: t.phase=paused"]))
        self.do(s, "T:Post(3, 'cancel', 'enough')")
        self.assertEqual((self.take(s), self.take(s, "batches")),
                         (["a-", "cancel hook"], ["cancel: t.end={detail=enough,reason=cancelled}, t.phase=cancelled"]))
        self.do(s, "F:Start() F:Post(1, 'manual', { detail = 'the player moved' })")   # or the run fails, when it says so
        self.assertEqual(self.take(s, "batches")[-1], "manual: f.end={detail=the player moved,reason=manual}, f.phase=failed")

    def test_the_heartbeat(self):
        s = self.start()
        self.do(s, """
            H = demo:Machine("h", { beat = 1, initial = "a", states = { a = { on = { fin = { done = true } } } } })
            token = record()
            H:Start()
        """)
        self.assertEqual(self.take(s, "batches"), ["player: h.beat=0, h.phase=running, h.run=1, h.state=a"])
        s.run(2.1)
        self.assertEqual(self.take(s, "batches"), ["beat: h.beat=1", "beat: h.beat=2"])
        self.do(s, "H:Pause()")
        s.run(5)
        self.assertEqual(self.take(s, "batches"), ["pause: h.phase=paused"])        # it stands still with the run
        self.do(s, "H:Resume()")
        s.run(1.1)
        self.assertEqual(self.take(s, "batches"), ["resume: h.phase=running", "beat: h.beat=3"])
        self.do(s, "S:Off(token) seq = S:Told()")                                   # nobody records it: the count goes on
        s.run(3)
        self.assertEqual((self.get(s, "S:Get('sm.demo.h.beat')"), self.get(s, "#S:Changes(seq, 'sm').items"),
                          self.get(s, "S:Changes(seq, 'sm').lost")), (6, 0, 3))
        self.do(s, "record() base = Clock:Count() H:Post(1, 'fin')")
        s.run(3)
        self.assertEqual(self.take(s, "batches"), ["fin: h.end={reason=done}, h.phase=done"])   # ended: no more
        self.assertEqual((self.get(s, "cells('h').beat"), self.get(s, "Clock:Count() - base")), (6, -1))
        self.do(s, "H:Start()")
        self.assertEqual(self.take(s, "batches"), ["player: h.beat=0, h.end=gone, h.phase=running, h.run=2"])


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Replaced(Machines):
    lab = ("state", "sm")

    def test_its_extension_goes_off(self):
        s = self.start()
        self.do(s, """
            T = simple("t", { confirm = { title = "Go" } })
            U = simple("u")
            T:Start() U:Start() U:Post(1, "go") U:Post(1, "fin")
            T:Wait(function(info) note("heard " .. info.reason .. " " .. tostring(info.detail)) end)
            m1 = T.cur
            record()
            log = {}
        """)
        self.assertEqual(self.get(s, "WuxianKit:Capability('demo.t.start').kind"), "do")
        self.do(s, "NS.Switch('demo', false)")
        self.assertEqual(self.take(s), ["a-", "heard cancelled extension"])
        self.assertEqual(self.take(s, "batches"), [
            "off: t.end={detail=extension,reason=cancelled}, t.phase=cancelled",
            "off: t.end=gone, t.phase=gone, t.run=gone, t.state=gone",
            "off: u.end=gone, u.phase=gone, u.run=gone, u.state=gone"])             # one that had ended too
        self.assertEqual((self.get(s, "cells('t')"), self.get(s, "cells('u')"), self.get(s, "WuxianKit:Capability('demo.t.start')")),
                         ({}, {}, None))
        self.assertEqual((self.get(s, "two(T:Start())"), self.get(s, "m1:Publish('x', 1)")), (["nil", "off"], False))
        self.do(s, "NS.Switch('demo', true)")
        self.assertEqual((self.get(s, "T:Start()"), self.get(s, "cells('t')"), self.get(s, "WuxianKit:Capability('demo.t.start').kind")),
                         (2, {"run": 2, "phase": "running", "state": "a"}, "do"))   # the runs count on

    def test_a_definition_replaced(self):
        s = self.start()
        self.do(s, """
            T = simple("t")
            T:Start() T:Post(1, "go")
            T:Wait(function(info) note("heard " .. info.reason) end)
            record()
            T2 = demo:Machine("t", { args = { n = "number?" }, initial = "z", states = {
                z = { enter = hook("z+"), on = { fin = { done = "new" } } } } })
        """)
        self.assertEqual(self.take(s), ["a+", "a-", "b+", "b-", "heard replaced"])  # the old definition's exit
        self.assertEqual((self.get(s, "T2 == T"), self.get(s, "cells('t')")),
                         (True, {"run": 1, "phase": "cancelled", "state": "b", "end": {"reason": "replaced"}}))
        self.assertEqual(self.take(s, "batches"), ["reload: t.end={reason=replaced}, t.phase=cancelled"])
        self.assertEqual(self.get(s, "WuxianKit:Capability('demo.t.start').args"), {"n": "number?", "restart": "boolean?"})
        self.do(s, "T:Start() T:Post(2, 'go')")
        self.assertEqual((self.take(s), self.get(s, "cells('t').state"), self.get(s, "cells('t').run")), (["z+"], "z", 2))
        # one that does not pass leaves the definition as it is
        self.assertIn("demo.t: initial names one of its states (z)",
                      self.get(s, "fails(demo.Machine, demo, 't', { initial = 'q', states = { z = {} } })"))
        self.do(s, "T:Post(2, 'fin')")
        self.assertEqual(self.get(s, "cells('t')")["end"], {"reason": "done", "detail": "new"})

    def test_restart_replaces_the_run(self):
        s = self.start()
        self.do(s, """
            T = simple("t")
            T:Start()
            T:Wait(function(info) note("heard " .. info.phase .. " " .. info.reason) end)
            record()
        """)
        self.assertEqual(self.get(s, "two(T:Start())"), ["nil", "running"])
        self.assertEqual(self.get(s, "T:Start(nil, 'again', true)"), 2)
        self.assertEqual(self.take(s), ["a+", "a-", "heard cancelled replaced", "a+"])
        self.assertEqual(self.take(s, "batches"), ["restart: t.end={reason=replaced}, t.phase=cancelled",
                                                   "again: t.end=gone, t.phase=running, t.run=2"])
        self.assertEqual(self.get(s, "T:Start(nil, nil, true)"), 3)                 # (of one that runs or not)
        self.do(s, "T:Cancel()")
        self.assertEqual(self.get(s, "T:Start(nil, nil, true)"), 4)
        self.assertEqual(self.get(s, "cells('t')"), {"run": 4, "phase": "running", "state": "a"})

    def test_a_ui_reload_ends_everything(self):
        s = self.start()
        self.do(s, "T = simple('t') T:Start() T:Start(nil, nil, true)")
        self.assertEqual(self.get(s, "cells('t').run"), 2)
        s2 = s.reload()
        s2.login()
        s2.run(1)
        s2.lua.execute(SETUP, s2.ns)
        s2.run(0.1)
        self.assertEqual((self.get(s2, "(S:Snapshot('sm'))"), self.get(s2, "M.Get('demo.t')")), ({}, None))   # nothing is kept
        self.do(s2, "T = simple('t')")
        self.assertEqual((self.get(s2, "T:Start()"), s2.errors()), (1, []))         # and runs count from 1 again


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Gate(Machines):
    def test_the_capabilities_for_the_lab(self):
        s = self.start(lab=("state", "sm"))                # (declared here on an extension of the test's own)
        self.do(s, "labx = WuxianKit:Extension('labx', { title = 'Lab' })")
        s.run(0.1)
        self.do(s, """
            caps = M.Declare(labx, "sm.")
            ids = {}
            for i, c in ipairs(caps) do ids[i] = c.id .. " " .. c.kind end
            D = demo:Machine("collect", { title = "Collect", doc = "collects", args = { sender = "string" }, beat = 2,
                accepts = { "full", "taken" }, initial = "a", states = { a = { on = {
                    taken = { done = "taken" }, full = function(m, ev) note("full " .. tostring(ev.data)) end,
                    secret = hook("secret") } } } })
            function call(name, args, opts) return WuxianKit:Call("labx.sm." .. name, args, opts) end
            M.OnWaited = function(data) waited = data end
        """)
        self.assertEqual(self.get(s, "ids"), ["labx.sm.list see", "labx.sm.status see", "labx.sm.pause keep",
                                              "labx.sm.cancel keep", "labx.sm.resume do", "labx.sm.wait see",
                                              "labx.sm.post keep"])
        self.assertEqual([r for r in self.get(s, "call('list')") if not r["machine"].startswith("guide.")], [   # (and the guide's)
            {"machine": "demo.collect", "title": "Collect", "doc": "collects", "args": {"sender": "string"},
             "start": "demo.collect.start", "beat": 2, "accepts": ["full", "taken"], "states": ["a"]}])
        seq = self.get(s, "S.seq")
        self.assertEqual(self.get(s, "call('status', { machine = 'demo.collect' })"), {"machine": "demo.collect", "seq": seq})
        self.assertIn("no machine demo.nope (labx.sm.list lists them)", self.get(s, "fails(call, 'status', { machine = 'demo.nope' })"))
        self.assertIn("demo.collect is not running", self.get(s, "fails(call, 'pause', { machine = 'demo.collect' })"))
        self.assertIn("demo.collect has not run yet", self.get(s, "fails(call, 'wait', { machine = 'demo.collect' })"))
        self.do(s, "D:Start({ sender = 'r' })")
        got = self.get(s, "call('status', { machine = 'demo.collect' })")
        got.pop("seq")
        self.assertEqual(got, {"machine": "demo.collect", "run": 1, "phase": "running", "state": "a", "beat": 0})
        row = [r for r in self.get(s, "call('list')") if r["machine"] == "demo.collect"][0]
        self.assertEqual((row["run"], row["phase"], row["state"]), (1, "running", "a"))
        # pause at once, resume by a proposal
        self.assertEqual(self.get(s, "call('pause', { machine = 'demo.collect' })"), {"run": 1, "phase": "paused"})
        self.assertIn("run 2 of demo.collect is not its current run (1)",
                      self.get(s, "fails(call, 'resume', { machine = 'demo.collect', run = 2 })"))
        self.do(s, "pr = call('resume', { machine = 'demo.collect', run = 1 })")
        self.assertEqual((self.get(s, "pr.state"), self.get(s, "pr.steps[1].preview[1]"), self.get(s, "D:Status().phase")),
                         ("pending", "Resume: Collect", "paused"))
        self.do(s, "NS.Act('run', pr.id)")
        self.assertEqual((self.get(s, "WuxianKit:Proposal(pr.id).steps[1].result"), self.get(s, "D:Status().phase")),
                         ({"run": 1, "phase": "running"}, "running"))
        self.assertIn("demo.collect is not paused", self.get(s, "fails(call, 'resume', { machine = 'demo.collect' })"))
        # post: what the machine accepts, and halted
        self.assertEqual(self.get(s, "call('post', { machine = 'demo.collect', run = 1, event = 'full', data = 'bags' })"),
                         {"run": 1, "phase": "running"})
        self.assertEqual(self.take(s), ["full bags"])
        self.assertIn("demo.collect takes halted, full, taken from outside, not secret",
                      self.get(s, "fails(call, 'post', { machine = 'demo.collect', run = 1, event = 'secret' })"))
        self.assertIn("demo.collect takes halted, full, taken from outside, not cancel",
                      self.get(s, "fails(call, 'post', { machine = 'demo.collect', run = 1, event = 'cancel' })"))
        self.assertIn("run 2 of demo.collect is not its current run (1)",
                      self.get(s, "fails(call, 'post', { machine = 'demo.collect', run = 2, event = 'full' })"))
        self.assertEqual(self.take(s), [])
        # wait: told when the run ends
        w = self.get(s, "call('wait', { machine = 'demo.collect', timeout = 5 })")
        self.assertEqual((sorted(w), w["seq"], w["epoch"], self.get(s, "waited")),
                         (["epoch", "seq", "wait"], self.get(s, "S.seq"), self.get(s, "S.epoch"), None))
        self.do(s, "call('post', { machine = 'demo.collect', run = 1, event = 'taken' })")
        self.assertEqual(self.get(s, "waited"), {"wait": w["wait"], "ok": True, "seq": self.get(s, "S.seq"),
                                                 "machine": "demo.collect", "run": 1, "phase": "done", "reason": "done",
                                                 "detail": "taken"})
        self.assertEqual(self.get(s, "call('wait', { machine = 'demo.collect', run = 1 })"),
                         {"ended": True, "machine": "demo.collect", "run": 1, "phase": "done", "reason": "done",
                          "detail": "taken"})                                     # ended already: at once
        self.assertIn("demo.collect has no run 2 yet", self.get(s, "fails(call, 'wait', { machine = 'demo.collect', run = 2 })"))
        self.do(s, "waited = nil D:Start({ sender = 'r' }) w = call('wait', { machine = 'demo.collect', timeout = 1 })")
        self.assertIn("run 1 of demo.collect is over and not kept (its current run is 2)",
                      self.get(s, "fails(call, 'wait', { machine = 'demo.collect', run = 1 })"))
        s.run(1.1)
        self.assertEqual(self.get(s, "waited"), {"wait": self.get(s, "w.wait"), "ok": False, "timeout": True,
                                                 "seq": self.get(s, "waited.seq"), "machine": "demo.collect", "run": 2})
        self.do(s, "waited = nil w = call('wait', { machine = 'demo.collect' }) D:Start({ sender = 'r' }, nil, true)")
        self.assertEqual((self.get(s, "waited.ok"), self.get(s, "waited.run"), self.get(s, "waited.phase"),
                          self.get(s, "waited.reason")), (True, 2, "cancelled", "replaced"))    # replaced: it ended
        # halted from outside, and cancel at once
        self.assertEqual(self.get(s, "call('post', { machine = 'demo.collect', run = 3, event = 'halted', data = 'lost' })"),
                         {"run": 3, "phase": "failed"})
        self.do(s, "D:Start({ sender = 'r' })")
        self.assertEqual(self.get(s, "call('cancel', { machine = 'demo.collect' }, { source = 'agent' })"),
                         {"run": 4, "phase": "cancelled"})
        self.assertEqual(self.get(s, "(S:Snapshot('sm.demo.collect.end'))"), {"reason": "cancelled", "detail": "agent"})
        self.assertEqual(self.lines(s), [])

    def test_the_start_capabilities_wait_for_the_lab(self):
        s = self.start()
        self.do(s, """
            NS.Lab = {}                                                        -- there is a lab: until it says so, none
            T = simple("t", { confirm = { title = "Go" } })
        """)
        self.assertEqual((self.get(s, "M.Open()"), self.get(s, "WuxianKit:Capability('demo.t.start')"), self.get(s, "T:Start()")),
                         (False, None, 1))                                          # from Lua it starts all the same
        self.do(s, "M.Open = function() return true end M.Refresh()")               # the lab module sm went on
        self.assertEqual(self.get(s, "WuxianKit:Capability('demo.t.start').kind"), "do")
        self.do(s, "U = simple('u', { args = { n = 'number' } }) NS.Lab = nil")
        self.assertEqual(self.get(s, "WuxianKit:Capability('demo.u.start').args"), {"n": "number", "restart": "boolean?"})


if __name__ == "__main__":
    unittest.main()
