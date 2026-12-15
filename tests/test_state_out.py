"""The state tree outside the game (Core/State/Out.lua), the lab module `state`'s: the capabilities lab.state.get,
lab.state.changes, lab.state.watch (a lease for each caller) and lab.state.wait (ended as it is asked, or told later
by the event kit.state.waited); the event kit.state (the watched records of one frame as one event, { more } when they
are too many, nothing without a watch or a listener); the source state (state:<path prefix>, paths as written, upper
case too) that apps hear, which keeps the branch recorded, its items with epoch and prev; and nothing at all of it
while the module is off. (The lab module sm's part of the file: tests/test_state_sm.py.)"""
import unittest

from kitmock import Session, lupa, py
from test_carry import CARRIER
from test_delivery import TAKE
from test_standalone import bridge

# two extensions that provide the branches demo and other; bus: the kit.state events an addon on the bus hears (when
# listen() was called)
SETUP = rb"""
local ns = ...
NS, S, Out, Clock = ns, ns.State, ns.StateOut, ns.Clock
demo = WuxianKit:Extension("demo", { title = "Demo" })
p = demo:Provide("demo", { title = "Demo", shape = {
	n = "number", s = "string", t = "table", msg = "note",
	["w.*.open"] = "boolean", ["w.*.state.*"] = "table", ["big.*"] = "string" } })
other = WuxianKit:Extension("other", { title = "Other" })     -- (a branch is its extension's own: by its first segment)
q = other:Provide("other", { title = "Other", shape = { n = "number" } })
mine = WuxianKit:Extension("mine", { title = "Mine" })        -- (provides nothing till a test does, through the facade)
bus, waited = {}, {}
function listen()
	WuxianKit:On("kit.state", function(topic, data) bus[#bus + 1] = data end)
	WuxianKit:On("kit.state.waited", function(topic, data) waited[#waited + 1] = data end)
end
function call(id, args, opts) return WuxianKit:Call(id, args, opts) end
function fails(fn, ...)
	local ok, err = pcall(fn, ...)
	return not ok and tostring(err) or false
end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class StateOut(unittest.TestCase):
    def start(self, lab=("state",), listen=True, **kw):
        s = Session(self, lab=lab, **kw)
        s.lua.execute(b"__online = true __events = {} WuxianKit:On('*', function(topic, data) "
                      b"__events[#__events + 1] = { topic = topic, data = data } end)")
        s.login()
        s.run(1)
        s.lua.execute(SETUP, s.ns)
        if listen:
            s.lua.execute(b"listen()")
        s.run(0.1)                                         # (an extension defined after the login goes on a frame later)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        self.addCleanup(lambda: s.lua.execute(b"__state_audit()"))     # nothing handed out was the tree's own
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def bus(self, s):
        got = self.get(s, "bus") or []
        self.do(s, "bus = {}")
        return got

    # ---------------------------------------------------------------------------------------------- the capabilities

    def test_get(self):
        s = self.start()
        self.do(s, "p:Set('n', 5, 'x') p:Set('w.MailFrame.open', true, 'MAIL_SHOW') "
                   "p:Set('t', { a = { b = 2 }, list = { 'x', 'y' } }, 'x')")
        seq = self.get(s, "S.seq")
        self.assertEqual(self.get(s, "call('lab.state.get', { path = 'demo.n' })"), {"value": 5, "seq": seq})
        self.assertEqual(self.get(s, "call('lab.state.get', { path = 'demo.w.MailFrame.open' }).value"), True)
        self.assertEqual(self.get(s, "call('lab.state.get', { path = 'demo.t.a.b' }).value"), 2)      # into a cell
        self.assertEqual(self.get(s, "call('lab.state.get', { path = 'demo.s' })"), {"none": True, "seq": seq})
        self.do(s, "__t = call('lab.state.get', { path = 'demo.t' }).value __t.a.b = 99")           # a copy: the caller's
        self.assertEqual(self.get(s, "S:Get('demo.t.a.b')"), 2)
        tree = self.get(s, "call('lab.state.get', { prefix = 'demo' })")
        self.assertEqual(tree, {"seq": seq, "tree": {"n": 5, "w": {"MailFrame": {"open": True}},
                                                     "t": {"a": {"b": 2}, "list": ["x", "y"]}}})
        self.assertEqual(self.get(s, "call('lab.state.get', { prefix = 'demo.w' }).tree"), {"MailFrame": {"open": True}})
        self.assertEqual(self.get(s, "call('lab.state.get', { prefix = 'demo', depth = 1 }).tree.w"), {"more": True})
        self.assertEqual(set(self.get(s, "call('lab.state.get', { prefix = '' }).tree")) & {"demo", "other"}, {"demo"})
        for args, why in (("{}", "give path (a cell) or prefix (a branch), one of them"),
                          ("{ path = 'demo.n', prefix = 'demo' }", "one of them"),
                          ("{ path = 'demo.zzz' }", "demo.zzz is not in the shape of the state branch demo"),
                          ("{ path = 'nosuch.n' }", "no state branch holds nosuch.n"),
                          ("{ path = 'demo' }", "demo is a state branch, not a cell"),
                          ("{ prefix = 'nosuch' }", "no state branch holds nosuch (the branches: "),
                          ("{ prefix = 'demo.zzz' }", "not in the shape"),
                          ("{ prefix = 'bad path' }", "is no path")):
            self.assertIn(why, self.get(s, f"fails(call, 'lab.state.get', {args})"), args)

    def test_watch_and_changes(self):
        s = self.start()
        self.do(s, "p:Set('n', 1, 'x')")                                  # nobody wants it: not recorded
        first = self.get(s, "call('lab.state.changes', {})")
        self.assertEqual((first["items"], first["lost"]), ({}, 1))
        seq = self.get(s, "S.seq")
        answer = self.get(s, "call('lab.state.watch', { prefixes = { 'demo' } }, { source = 'agent' })")
        self.assertEqual(answer, {"seq": seq, "epoch": self.get(s, "S.epoch"), "seconds": 120})
        self.assertEqual(self.get(s, "S.leases['out:agent|demo'].who"), "out:agent")
        self.assertEqual(self.get(s, "S.leases['out:agent|demo'].timer:Left()"), 120)
        self.do(s, "p:Set('n', 2, 'x') p:Patch({ ['w.MailFrame.open'] = true, s = 'hi' }, 'MAIL_SHOW') "
                   "p:Note('msg', { level = 'error' }, 'UI_ERROR_MESSAGE') q:Set('n', 7, 'x') p:Set('n', nil, 'y')")
        got = self.get(s, f"call('lab.state.changes', {{ since = {seq}, prefixes = {{ 'demo' }} }})")
        self.assertNotIn("lost", got)
        self.assertEqual([(r["path"], r.get("to"), r.get("gone"), r.get("note"), r["by"]) for r in got["items"]],
                         [("demo.n", 2, None, None, "x"), ("demo.s", "hi", None, None, "MAIL_SHOW"),
                          ("demo.w.MailFrame.open", True, None, None, "MAIL_SHOW"),
                          ("demo.msg", None, None, {"level": "error"}, "UI_ERROR_MESSAGE"),
                          ("demo.n", None, True, None, "y")])
        self.assertEqual(got["items"][1]["batch"], got["items"][1]["seq"])
        self.assertTrue(all("from" not in r and r["seq"] > seq and "t" in r for r in got["items"]))
        self.assertEqual(got["seq"], self.get(s, "S.seq"))
        self.assertTrue(self.get(s, "call('lab.state.changes', { since = 0 }).items[1] ~= S:At(1)"))   # copies
        only = self.get(s, f"call('lab.state.changes', {{ since = {seq}, prefixes = {{ 'demo.w' }} }})")
        self.assertEqual([r["path"] for r in only["items"]], ["demo.w.MailFrame.open"])
        # the epoch read before is not this session's: from 0, reset
        other = self.get(s, f"call('lab.state.changes', {{ since = {got['seq']}, epoch = 1 }})")
        self.assertEqual((other["reset"], len(other["items"])), (True, 5))
        same = self.get(s, f"call('lab.state.changes', {{ since = {got['seq']}, epoch = S.epoch }})")
        self.assertEqual((same.get("reset"), same["items"]), (None, {}))
        for cap, args, why in (("changes", "{ prefixes = { 'nosuch' } }", "no state branch holds nosuch"),
                               ("changes", "{ prefixes = { 1 } }", "a list of path prefixes"),
                               ("watch", "{ prefixes = { 'demo.zzz' } }", "not in the shape"),
                               ("watch", "{ prefixes = 'demo' }", "prefixes is a table"),
                               ("watch", "{}", "prefixes is missing")):
            self.assertIn(why, self.get(s, f"fails(call, 'lab.state.{cap}', {args})"), args)

    def test_a_watch_ends_and_is_renewed(self):
        s = self.start()
        idle = self.get(s, "{ Clock:Count(), #S.subs, #S.wants }")
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo', 'demo.w' }, seconds = 10 })")
        self.assertEqual(self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), [idle[0] + 4, idle[1] + 2, idle[2] + 2])
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))
        s.run(6)
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' }, seconds = 10 })")          # renewed
        s.run(6)
        self.assertEqual(sorted(self.get(s, "Out.watches")), ["out:?|demo"])                   # the other one ran out
        self.assertEqual(sorted(self.get(s, "Out.subs")), ["demo"])
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))
        s.run(5)
        self.assertEqual(self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), idle)             # all of it gone
        self.assertEqual((self.get(s, "Out.watches"), self.get(s, "Out.subs"), self.get(s, "S.leases")), ({}, {}, {}))
        self.assertFalse(self.get(s, "p:Cell('n'):Wanted()"))
        # two callers on one prefix: one subscription; 0 seconds gives a lease back; with no WoWBridge that says who
        # listens (the lease itself sends) at most 600
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' } }, { source = 'agent' }) "
                   "__got = call('lab.state.watch', { prefixes = { 'demo' }, seconds = 9999 }, { source = 'addon:x' })")
        self.assertEqual(self.get(s, "__got.seconds"), 600)
        self.assertEqual(self.get(s, "{ Out.subs.demo.n, #S.subs - " + str(idle[1]) + " }"), [2, 1])
        self.assertEqual(self.get(s, "S.leases['out:addon:x|demo'].timer:Left()"), 600)
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' }, seconds = 0 }, { source = 'agent' })")
        self.assertEqual(sorted(self.get(s, "Out.watches")), ["out:addon:x|demo"])
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' }, seconds = 0 }, { source = 'addon:x' })")
        self.assertEqual(self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), idle)

    def test_a_lease_for_each_caller(self):
        """every call through WoWBridge has the source agent: a reader names itself (who), and its lease is its own"""
        s = self.start()
        idle = self.get(s, "{ Clock:Count(), #S.subs, #S.wants }")
        agent = "{ source = 'agent' }"
        self.do(s, f"call('lab.state.watch', {{ prefixes = {{ 'demo' }}, who = 'mirror-1' }}, {agent}) "
                   f"call('lab.state.watch', {{ prefixes = {{ 'demo' }}, who = 'mirror-2', seconds = 30 }}, {agent}) "
                   f"call('lab.state.watch', {{ prefixes = {{ 'demo' }} }}, {agent})")
        self.assertEqual(sorted(self.get(s, "Out.watches")),
                         ["out:agent:mirror-1|demo", "out:agent:mirror-2|demo", "out:agent|demo"])
        self.assertEqual(self.get(s, "S.leases['out:agent:mirror-1|demo'].who"), "out:agent:mirror-1")
        self.assertEqual(self.get(s, "Out.subs.demo.n"), 3)                         # one subscription for the three
        # one gives its lease back: the others' stay, the branch is still recorded
        self.do(s, f"call('lab.state.watch', {{ prefixes = {{ 'demo' }}, who = 'mirror-1', seconds = 0 }}, {agent})")
        self.assertEqual(sorted(self.get(s, "Out.watches")), ["out:agent:mirror-2|demo", "out:agent|demo"])
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))
        self.do(s, f"call('lab.state.watch', {{ prefixes = {{ 'demo' }}, seconds = 0 }}, {agent})")   # the unnamed one
        self.assertEqual(sorted(self.get(s, "Out.watches")), ["out:agent:mirror-2|demo"])
        self.do(s, f"call('lab.state.watch', {{ prefixes = {{ 'demo' }}, who = 'mirror-2', seconds = 60 }}, {agent})")
        self.assertEqual(self.get(s, "S.leases['out:agent:mirror-2|demo'].timer:Left()"), 60)   # renewed, its own
        s.run(61)
        self.assertEqual((self.get(s, "Out.watches"), self.get(s, "{ Clock:Count(), #S.subs, #S.wants }")), ({}, idle))
        for who in ("''", "'a b'", "'x|demo'", "('n'):rep(41)"):
            self.assertIn("who is a name of your own: letters, digits, _ . : -, at most 40 bytes",
                          self.get(s, f"fails(call, 'lab.state.watch', {{ prefixes = {{ 'demo' }}, who = {who} }})"), who)
        self.assertIn("who is a string", self.get(s, "fails(call, 'lab.state.watch', { prefixes = { 'demo' }, who = 5 })"))

    def test_a_long_lease_and_what_was_granted(self):
        """with a WoWBridge that says who listens a lease is up to 12 hours; the answer says the seconds granted (cut
        to the most, 0 when given back); a who's last call decides, fewer seconds too"""
        s = self.start(listen=False, saved={"WoWBridge": CARRIER})
        idle = self.get(s, "{ Clock:Count(), #S.subs, #S.wants }")
        watch = "call('lab.state.watch', {{ prefixes = {{ 'demo' }}, who = 'mirror'{} }}, {{ source = 'agent' }})"
        key = "S.leases['out:agent:mirror|demo']"
        for args, granted in ((", seconds = 43200", 43200), (", seconds = 99999", 43200), ("", 120),
                              (", seconds = 1800.5", 1800.5)):
            got = self.get(s, watch.format(args))
            self.assertEqual((got["seconds"], set(got)), (granted, {"seq", "epoch", "seconds"}), args)
            self.assertEqual(self.get(s, key + ".timer:Left()"), granted, args)
        self.assertEqual(self.get(s, "Out.count"), 1)                                      # the same one, renewed
        self.do(s, "__long = Out.checker ~= nil")
        self.assertTrue(self.get(s, "__long"))                                              # longer than SURE: checked
        self.assertEqual(self.get(s, watch.format(", seconds = 60"))["seconds"], 60)       # fewer: the last call decides
        self.assertEqual((self.get(s, key + ".timer:Left()"), self.get(s, "Out.checker == nil")), (60, True))
        for args in (", seconds = 0", ", seconds = -5"):
            got = self.get(s, watch.format(args))
            self.assertEqual(got["seconds"], 0, args)                                       # given back
        self.assertEqual((self.get(s, "Out.watches"), self.get(s, "S.leases"), self.get(s, "Out.count")), ({}, {}, 0))
        self.assertEqual(self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), idle)

    def test_a_long_lease_nobody_hears_stops_recording(self):
        """past its first 600 s a long lease records only while kit.state is heard (WoWBridge's Listening): unheard
        for a minute it gives the branch back (a reader reads lost), heard again it records and sends again; a call
        renews the 600 s; at its end all of it goes"""
        s = self.start(listen=False, saved={"WoWBridge": CARRIER})
        idle = self.get(s, "{ Clock:Count(), #S.subs, #S.wants }")
        sent = lambda: [[r["to"] for r in e["data"]["items"]] for e in self.get(s, "__sent") or [] if e["topic"] == "kit.state"]
        self.do(s, "__listening['kit.state'] = true __sent = {}")
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' }, seconds = 43200, who = 'mirror' }, { source = 'agent' })")
        s.run(3 * 3600, dt=60)                                                         # heard all along: recorded
        self.do(s, "p:Set('n', 1, 'x')")
        s.run(0.05)
        self.assertEqual((self.get(s, "p:Cell('n'):Wanted()"), sent()), (True, [[1]]))
        # the reader goes: nothing goes out at once (Listening), and a minute later nothing is recorded either
        self.do(s, "__listening['kit.state'] = nil __sent = {}")
        seq = self.get(s, "S.seq")
        s.run(90, dt=5)
        self.assertFalse(self.get(s, "p:Cell('n'):Wanted()"))
        self.assertEqual((sorted(self.get(s, "Out.watches")), self.get(s, "S.leases")), (["out:agent:mirror|demo"], {}))
        self.do(s, "p:Set('n', 2, 'x')")
        s.run(0.05)
        got = self.get(s, f"call('lab.state.changes', {{ since = {seq}, prefixes = {{ 'demo' }} }})")
        self.assertEqual((got["items"], got["lost"], sent()), ({}, 1, []))
        # heard again: recorded and sent again, the lease for the time the watch has left
        self.do(s, "__listening['kit.state'] = true")
        s.run(15, dt=5)
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))
        left = self.get(s, "S.leases['out:agent:mirror|demo'].timer:Left()")
        self.assertAlmostEqual(left, self.get(s, "Out.watches['out:agent:mirror|demo'].timer:Left()"), places=3)
        self.assertLess(left, 43200 - 3 * 3600)
        self.do(s, "p:Set('n', 3, 'x')")
        s.run(0.05)
        self.assertEqual(sent(), [[3]])
        # a call renews the 600 s: recorded unheard till they are over
        self.do(s, "__listening['kit.state'] = nil "
                   "call('lab.state.watch', { prefixes = { 'demo' }, seconds = 43200, who = 'mirror' }, { source = 'agent' })")
        s.run(590, dt=5)
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))
        s.run(30, dt=5)
        self.assertFalse(self.get(s, "p:Cell('n'):Wanted()"))
        # a lease of 600 s or fewer is not checked: recorded unheard till its end (a reader that reads changes only)
        self.do(s, "call('lab.state.watch', { prefixes = { 'other' }, seconds = 600, who = 'poll' }, { source = 'agent' })")
        s.run(595, dt=5)
        self.assertTrue(self.get(s, "q:Cell('n'):Wanted()"))
        s.run(10, dt=5)
        self.assertEqual(sorted(self.get(s, "Out.watches")), ["out:agent:mirror|demo"])
        s.run(43200, dt=300)                                                           # the long one's end: all gone
        self.assertEqual((self.get(s, "Out.watches"), self.get(s, "S.leases"), self.get(s, "Out.checker == nil")),
                         ({}, {}, True))
        self.assertEqual(self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), idle)

    def test_watches_at_most(self):
        """at most WATCHES at once: one more lets go one that does not record (nobody heard it), else the oldest call's"""
        s = self.start(listen=False, saved={"WoWBridge": CARRIER})
        self.do(s, "Out.WATCHES = 3")
        watch = "call('lab.state.watch', {{ prefixes = {{ 'demo' }}, seconds = 3600, who = '{}' }}, {{ source = 'agent' }})"
        for who in ("a", "b", "c"):
            self.do(s, watch.format(who))
            s.run(1)
        self.do(s, watch.format("a"))                                                  # renewed: a's call is newest now
        self.do(s, watch.format("d"))
        self.assertEqual(sorted(self.get(s, "Out.watches")), ["out:agent:a|demo", "out:agent:c|demo", "out:agent:d|demo"])
        self.do(s, "Out.Record(Out.watches['out:agent:d|demo'], false)")             # (as nobody heard it)
        self.do(s, watch.format("e"))
        self.assertEqual(sorted(self.get(s, "Out.watches")), ["out:agent:a|demo", "out:agent:c|demo", "out:agent:e|demo"])
        self.assertEqual((self.get(s, "Out.count"), self.get(s, "Out.subs.demo.n"), len(self.get(s, "S.leases"))), (3, 3, 3))
        self.assertIn("let go of out:agent:b|demo", "\n".join(l["text"] for l in self.get(s, "NS.LogLines('state')") or []))

    # ------------------------------------------------------------------------------------------------ lab.state.wait

    def waited(self, s):
        got = self.get(s, "waited") or []
        self.do(s, "waited = {}")
        return got

    def test_a_wait_that_ends_as_it_is_asked(self):
        s = self.start()
        self.do(s, "p:Set('n', 5, 'x') p:Set('w.MailFrame.open', true, 'MAIL_SHOW')")
        idle = self.get(s, "{ Clock:Count(), #S.subs, #S.wants }")
        got = self.get(s, "call('lab.state.wait', { ['until'] = { path = 'demo.n', eq = 5 } })")
        self.assertEqual(got, {"ok": True, "seq": self.get(s, "S.seq")})            # holds as things are: no record
        self.assertEqual(self.get(s, "call('lab.state.wait', { ['until'] = { all = { { path = 'demo.n', gt = 4 }, "
                                     "{ 'demo.w.MailFrame.open', eq = true } } } }).ok"), True)
        # fail holds as things are: ok false
        got = self.get(s, "call('lab.state.wait', { ['until'] = { path = 'demo.n', eq = 6 }, "
                          "fail = { path = 'demo.w.MailFrame.open', eq = true } })")
        self.assertEqual(got, {"ok": False, "seq": self.get(s, "S.seq")})
        # since: what came after that seq counts, and the record that made it so is told (a copy)
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' } })")
        seq = self.get(s, "S.seq")
        self.do(s, "p:Set('n', 6, 'first') p:Set('n', 7, 'second')")
        got = self.get(s, f"call('lab.state.wait', {{ ['until'] = {{ path = 'demo.n', eq = 6 }}, since = {seq} }})")
        self.assertEqual((got["ok"], got["rec"]["path"], got["rec"]["to"], got["rec"]["by"], got["seq"], "wait" in got),
                         (True, "demo.n", 6, "first", self.get(s, "S.seq"), False))
        self.assertNotIn("from", got["rec"])
        self.do(s, f"r = call('lab.state.wait', {{ ['until'] = {{ path = 'demo.n', eq = 6 }}, since = {seq} }}) "
                   "r.rec.to = 99")
        self.assertEqual(self.get(s, f"S:Changes({seq}, 'demo').items[1].to"), 6)    # the ring's own is untouched
        # records after since that were not kept: judged by the state as it is, and said
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' }, seconds = 0 }) p:Set('n', 8, 'x')")
        got = self.get(s, f"call('lab.state.wait', {{ ['until'] = {{ path = 'demo.n', eq = 8 }}, since = {seq} }})")
        self.assertEqual((got["ok"], got["lost"], "rec" in got), (True, True, False))
        s.run(0.05)                                                                 # (the frame's kit.state has gone)
        self.assertEqual((self.waited(s), self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), self.get(s, "S:Waits()")),
                         ([], idle, {}))                                            # nothing told, nothing left

    def test_a_wait_that_ends_later_is_told(self):
        s = self.start()
        self.do(s, "p:Set('n', 1, 'x')")
        idle = self.get(s, "{ Clock:Count(), #S.subs, #S.wants }")
        w = self.get(s, "call('lab.state.wait', { ['until'] = { path = 'demo.n', eq = 3 }, who = 'me' }, { source = 'agent' })")
        self.assertEqual(w, {"wait": w["wait"], "seq": self.get(s, "S.seq"), "epoch": self.get(s, "S.epoch")})
        waits = self.get(s, "S:Waits()")
        self.assertEqual((waits[0]["id"], waits[0]["who"], waits[0]["timeout"]), (w["wait"], "out:agent:me", 10))
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))                         # recorded while it waits
        self.do(s, "p:Set('n', 2, 'x')")
        self.assertEqual(self.waited(s), [])
        self.do(s, "p:Set('n', 3, 'DONE')")
        got = self.waited(s)
        self.assertEqual(len(got), 1)
        rec = got[0].pop("rec")
        self.assertEqual(got[0], {"wait": w["wait"], "ok": True, "seq": self.get(s, "S.seq"), "epoch": self.get(s, "S.epoch")})
        self.assertEqual((rec["path"], rec["to"], rec["by"], rec["seq"], "from" in rec), ("demo.n", 3, "DONE", got[0]["seq"], False))
        self.assertTrue(self.get(s, "waited ~= nil and S:At(S:Count()) ~= nil"))
        self.assertEqual((self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), self.get(s, "S:Waits()")), (idle, {}))
        # fail comes first: ok false, with its record
        w = self.get(s, "call('lab.state.wait', { ['until'] = { path = 'demo.n', eq = 9 }, "
                        "fail = { path = 'demo.msg', note = { level = 'error' } } })")
        self.do(s, "p:Note('msg', { level = 'info' }, 'x') p:Note('msg', { level = 'error', text = 'Bag full' }, 'UI_ERROR_MESSAGE')")
        got = self.waited(s)
        self.assertEqual([(g["wait"], g["ok"], g["rec"]["note"], g.get("timeout")) for g in got],
                         [(w["wait"], False, {"level": "error", "text": "Bag full"}, None)])
        # the timeout: 10 s when not given, as asked, at most 120
        w = self.get(s, "call('lab.state.wait', { ['until'] = { path = 'demo.n', eq = 9 } })")
        s.run(9.9)
        self.assertEqual(self.waited(s), [])
        s.run(0.2)
        self.assertEqual(self.waited(s), [{"wait": w["wait"], "ok": False, "timeout": True, "seq": self.get(s, "S.seq"),
                                           "epoch": self.get(s, "S.epoch")}])
        self.do(s, "a = call('lab.state.wait', { ['until'] = { path = 'demo.n', eq = 9 }, timeout = 2 }) "
                   "b = call('lab.state.wait', { ['until'] = { path = 'demo.n', eq = 9 }, timeout = 9999 })")
        self.assertEqual([x["timeout"] for x in self.get(s, "S:Waits()")], [2, 120])
        s.run(2.1)
        self.assertEqual([(g["wait"], g["timeout"]) for g in self.waited(s)], [(self.get(s, "a.wait"), True)])
        s.run(118)
        self.assertEqual([(g["wait"], g["timeout"]) for g in self.waited(s)], [(self.get(s, "b.wait"), True)])
        self.assertEqual(self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), idle)
        events = next(e for e in self.get(s, "WuxianKit:Manifest().extensions") if e["id"] == "kit")["events"]
        event = next(e for e in events if e["topic"] == "kit.state.waited")
        self.assertEqual((event["quiet"], self.get(s, "NS.emitted['kit.state.waited'].kept")), (True, True))

    def test_a_condition_that_does_not_read_is_the_error(self):
        s = self.start()
        for args, why in (
                ("{}", "until is missing"),
                ("{ ['until'] = 'demo.n' }", "until is a table"),
                ("{ ['until'] = {} }", "until: a condition is a table: a test of one cell such as"),
                ("{ ['until'] = { path = 'demo.w.Mail.opn', eq = true } }",
                 "until: demo.w.Mail.opn names no cell or signal: the state branch demo has nothing there. Next to it: "),
                ("{ ['until'] = { path = 'nosuch.n', eq = 1 } }", "until: nosuch.n names no cell or signal"),
                ("{ ['until'] = { path = 'demo.n', eq = '5' } }", "never holds"),
                ("{ ['until'] = { path = 'demo.n', eq = 1, gt = 0 } }", "until: "),
                ("{ ['until'] = { any = { { path = 'demo.n', eq = 1 }, { path = 'demo.zzz', has = true } } } }", "until: any[2]: "),
                ("{ ['until'] = { path = 'demo.n', eq = 1 }, fail = { path = 'demo.zzz', has = true } }", "fail: demo.zzz"),
                ("{ ['until'] = { path = 'demo.n', eq = 1 }, timeout = -1 }", "timeout is seconds, 0 or more (10 when not given, at most 120)"),
                ("{ ['until'] = { path = 'demo.n', eq = 1 }, since = -1 }", "since is a seq read before"),
                ("{ ['until'] = { path = 'demo.n', eq = 1 }, who = 'a b' }", "who is a name of your own")):
            self.assertIn(why, self.get(s, f"fails(call, 'lab.state.wait', {args})"), args)
        self.assertEqual((self.get(s, "S:Waits()"), self.waited(s)), ({}, []))

    def test_waited_goes_while_someone_hears(self):
        wait = "w = call('lab.state.wait', { ['until'] = { path = 'demo.n', eq = 3 } }) p:Set('n', 3, 'x') p:Set('n', 0, 'x')"
        # a WoWBridge that says who listens decides
        s = self.start(listen=False, saved={"WoWBridge": CARRIER})
        sent = lambda: [e for e in self.get(s, "__sent") or [] if e["topic"] == "kit.state.waited"]
        self.do(s, wait)
        self.assertEqual((sent(), self.get(s, "S:Waits()")), ([], {}))               # ended, and 无限工坊 does not listen
        self.do(s, "__listening['kit.state.waited'] = true " + wait)
        got = sent()
        self.assertEqual([(e["keep"], e["data"]["wait"], e["data"]["ok"]) for e in got], [(True, self.get(s, "w.wait"), True)])
        self.assertIn("lab.state.wait", self.get(s, "__exposed"))
        # an older one cannot say: the caller asked for it, it goes
        emit = "__sent = __sent or {} __sent[#__sent + 1] = { topic = topic, data = data } return true"
        s = self.start(listen=False, saved={"WoWBridge": bridge("0.10.0", online=True, emit=emit)})
        self.do(s, "__sent = {} " + wait)
        self.assertEqual([e["data"]["ok"] for e in self.get(s, "__sent") if e["topic"] == "kit.state.waited"], [True])

    # ---------------------------------------------------------------------------------------------------- kit.state

    def test_one_event_for_the_records_of_a_frame(self):
        s = self.start()
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' } })")
        self.do(s, "p:Set('n', 1, 'x') p:Set('s', 'a', 'x') q:Set('n', 1, 'x') p:Note('msg', nil, 'x')")
        self.assertEqual(self.bus(s), [])                                 # not in the frame they were written in
        s.run(0.05)
        events = self.bus(s)
        self.assertEqual(len(events), 1)
        self.assertEqual(set(events[0]), {"epoch", "items"})
        self.assertEqual(events[0]["epoch"], self.get(s, "S.epoch"))
        self.assertEqual([(r["path"], r.get("to"), r.get("note")) for r in events[0]["items"]],
                         [("demo.n", 1, None), ("demo.s", "a", None), ("demo.msg", None, True)])    # not the other branch
        self.assertTrue(all("from" not in r for r in events[0]["items"]))
        self.do(s, "p:Set('n', 2, 'x')")
        s.run(0.3)
        self.do(s, "p:Set('n', 3, 'x')")
        s.run(0.3)
        self.assertEqual([[r["to"] for r in e["items"]] for e in self.bus(s)], [[2], [3]])       # at most 4 a second
        s.run(1)
        self.assertEqual(self.bus(s), [])                                 # nothing written: nothing sent
        self.assertEqual(self.get(s, "NS.emitted['kit.state'].kept"), True)

    def test_a_record_under_two_watched_prefixes_goes_once(self):
        s = self.start()
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo', 'demo.w', 'other' } })")
        self.do(s, "p:Set('w.MailFrame.open', true, 'x') q:Set('n', 4, 'x') p:Set('w.MailFrame.open', false, 'x')")
        s.run(0.05)
        events = self.bus(s)
        self.assertEqual([[(r["path"], r["to"]) for r in e["items"]] for e in events],
                         [[("demo.w.MailFrame.open", True), ("other.n", 4), ("demo.w.MailFrame.open", False)]])

    def test_too_many_bytes_or_records_go_as_more(self):
        s = self.start()
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' } })")
        self.do(s, "for i = 1, 3 do p:Set('big.b' .. i, ('x'):rep(1800), 'x') end")
        s.run(0.05)
        events = self.bus(s)
        self.assertEqual(len(events), 1)
        self.assertEqual(len(events[0]["items"]), 3)                      # 5,400 bytes and what holds them: it fits
        self.do(s, "for i = 1, 4 do p:Set('big.b' .. i, ('y'):rep(1800), 'x') end")
        s.run(0.3)
        self.assertEqual(self.bus(s), [{"epoch": self.get(s, "S.epoch"), "seq": self.get(s, "S.seq"), "more": True}])
        self.do(s, "for i = 1, 300 do p:Set('n', i, 'x') end")           # more records than one event holds
        s.run(0.3)
        self.assertEqual(self.bus(s), [{"epoch": self.get(s, "S.epoch"), "seq": self.get(s, "S.seq"), "more": True}])
        self.assertEqual(self.get(s, "{ Out.n, #Out.items }"), [0, 0])
        self.do(s, "p:Set('n', 0, 'x')")                                  # and the next one is a plain one again
        s.run(0.3)
        self.assertEqual([len(e["items"]) for e in self.bus(s)], [1])

    def test_nothing_without_a_watch(self):
        s = self.start()
        idle = self.get(s, "{ Clock:Count(), #S.subs, #S.wants }")
        self.do(s, "h = S:On('demo', function() end)")                    # recorded for someone in the game
        self.do(s, "p:Set('n', 1, 'x') p:Set('s', 'a', 'x')")
        s.run(0.2)
        self.assertEqual(self.bus(s), [])
        self.assertEqual(self.get(s, "{ Out.n, Out.timer == nil }"), [0, True])
        self.do(s, "S:Off(h)")
        self.assertEqual(self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), idle)

    def test_with_no_wowbridge_the_lease_sends(self):
        s = self.start(listen=False)                                      # nobody on the bus names kit.state
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' } }) p:Set('n', 1, 'x')")
        s.run(0.05)
        got = [e["data"] for e in self.get(s, "__events") if e["topic"] == "kit.state"]
        self.assertEqual([[r["to"] for r in e["items"]] for e in got], [[1]])

    def test_a_wowbridge_that_says_who_listens_decides(self):
        s = self.start(listen=False, saved={"WoWBridge": CARRIER})
        sent = lambda: [e for e in self.get(s, "__sent") or [] if e["topic"] == "kit.state"]
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' } }) p:Set('n', 1, 'x')")
        s.run(0.05)
        self.assertEqual(sent(), [])                                      # watched, and 无限工坊 does not listen
        self.assertEqual(self.get(s, "{ Out.n, #Out.items }"), [0, 0])    # let go, not kept for later
        self.do(s, "__listening['kit.state'] = true p:Set('n', 2, 'x') p:Set('s', 'a', 'x')")
        s.run(0.05)
        got = sent()
        self.assertEqual([(e.get("keep"), [r["to"] for r in e["data"]["items"]]) for e in got], [(None, [2, "a"])])   # (a hint: not kept)
        self.assertIn("lab.state.watch", self.get(s, "__exposed"))        # the capabilities went to WoWBridge too
        events = next(e for e in self.get(s, "WuxianKit:Manifest().extensions") if e["id"] == "kit")["events"]
        self.assertEqual(next(e for e in events if e["topic"] == "kit.state")["quiet"], True)

    def test_an_older_wowbridge_gets_it_by_the_lease(self):
        emit = "__sent = __sent or {} __sent[#__sent + 1] = { topic = topic, data = data } return true"
        s = self.start(listen=False, saved={"WoWBridge": bridge("0.10.0", online=True, emit=emit)})
        self.do(s, "__sent = {} p:Set('n', 1, 'x')")
        s.run(0.05)
        self.assertEqual([e for e in self.get(s, "__sent") or [] if e["topic"] == "kit.state"], [])
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' } }) p:Set('n', 2, 'x')")
        s.run(0.05)
        self.assertEqual([[r["to"] for r in e["data"]["items"]] for e in self.get(s, "__sent") if e["topic"] == "kit.state"],
                         [[2]])

    # --------------------------------------------------------------------------------------------- the source state

    def test_the_source_checks_and_covers(self):
        s = self.start()
        self.do(s, "src = NS.sources.state.spec")
        self.assertEqual(self.get(s, "NS.sources.state.ext.id"), "kit")
        for what in ("demo", "demo.w", "demo.w.MailFrame", "demo.w.MailFrame.open", "demo.w.MailFrame.state.results",
                     "demo.t.a.b", "other.n"):
            self.assertIsNone(self.get(s, f"src.check({what!r})"), what)
        for what, why in (("nosuch", "no state branch holds nosuch"), ("demo.zzz", "not in the shape"),
                          ("demo.w.MailFrame.shut", "not in the shape"), ("demo.*", "is no path"),
                          ("demo..n", "is no path"), ("a.b.c.d.e.f.g.h.i", "at most 8 segments"),
                          ("demo." + "x" * 120, "at most 120 bytes")):
            self.assertIn(why, self.get(s, f"src.check({what!r})"), what)
        for a, b, want in (("demo", "demo.w.MailFrame", True), ("demo.w.MailFrame", "demo", False),
                           ("demo.w.Mail", "demo.w.MailFrame", False),             # whole segments
                           ("demo.w.mailframe", "demo.w.MailFrame.open", False),   # as written
                           ("demo.w.MailFrame", "demo.w.MailFrame.open", True),
                           ("demo.t.a", "demo.t", True), ("demo.t", "demo.t.a.b", True),     # in one cell: the same records
                           ("demo", "other", False)):
            self.assertEqual(self.get(s, f"src.covers({a!r}, {b!r})"), want, (a, b))
        self.assertEqual(self.get(s, "NS.SourceValues(NS.sources.state)"),
                         ["demo", "other", "sm", "ui"])                              # (sm: the core's, ui: the guide's)
        kit = next(e for e in self.get(s, "WuxianKit:Manifest().extensions") if e["id"] == "kit")
        self.assertIn("state", [x["name"] for x in kit["sources"]])

    def items(self, s, app):
        return [i for e in self.get(s, "__events") or [] if e["topic"] == "app." + app for i in e["data"]["items"]]

    def test_an_app_hears_it_and_the_branch_is_recorded(self):
        s = self.start(saved={"WoWBridge": bridge("0.9.7")})
        self.assertFalse(self.get(s, "p:Cell('w.MailFrame.open'):Wanted()"))
        st = self.get(s, "__fns['kit.app.open']({ app = 'mail', lease = 0, temp = { hear = { "
                         "'state:demo.w.MailFrame.open', 'state:demo.w', 'state:demo.n', 'state:demo.w.MailFrame' } } })")
        self.assertEqual((st["on"], st["hear"]), (True, ["state:demo.w", "state:demo.n"]))     # what another covers: once
        self.assertTrue(self.get(s, "p:Cell('w.MailFrame.open'):Wanted()"))          # the app wants it: recorded
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))
        self.assertFalse(self.get(s, "p:Cell('s'):Wanted()"))
        self.assertEqual(self.get(s, "next(Out.watches)"), None)                     # no lease, and so no kit.state
        seq = self.get(s, "S.seq")
        self.do(s, "p:Set('w.MailFrame.open', true, 'MAIL_SHOW') p:Set('s', 'no', 'x') "
                   "p:Set('w.MailFrame.state.take', { phase = 'done' }, 'take') p:Set('n', 3, 'x')")
        s.run(0.5)
        got = self.items(s, "mail")
        self.assertEqual([(i["source"], i["path"], i["to"], i["by"]) for i in got],
                         [("state", "demo.w.MailFrame.open", True, "MAIL_SHOW"),
                          ("state", "demo.w.MailFrame.state.take", {"phase": "done"}, "take"), ("state", "demo.n", 3, "x")])
        self.assertTrue(all("from" not in i for i in got))
        self.assertEqual([e for e in self.get(s, "__events") if e["topic"] == "kit.state"], [])
        changes = self.get(s, f"call('lab.state.changes', {{ since = {seq}, prefixes = {{ 'demo.w' }} }})")
        self.assertEqual((len(changes["items"]), changes.get("lost")), (2, None))
        self.get(s, "__fns['kit.app.stop']({ app = 'mail' })")
        self.assertFalse(self.get(s, "p:Cell('w.MailFrame.open'):Wanted()"))         # the app stopped: no longer
        for hear, why in (("state:nosuch.x", "state:nosuch.x: no state branch holds nosuch.x"),
                          ("state:demo.w.*", "is no path")):
            ok, err = s.lua.eval(f"pcall(__fns['kit.app.declare'], {{ app = 'bad', hear = {{ {hear!r} }} }})".encode())
            self.assertFalse(ok)
            self.assertIn(why, err.decode())

    def test_an_item_says_its_session_and_the_one_before_it(self):
        """epoch and prev: a reader sees a gap, or a reload, without asking; prev counts for each hear entry by itself,
        and an item sent again is the one it was"""
        s = self.start(saved={"WoWBridge": bridge("0.9.7", emit=TAKE)})
        st = self.get(s, "__fns['kit.app.open']({ app = 'mir', lease = 0, temp = { hear = { 'state:demo.w', 'state:demo.n' } } })")
        self.assertEqual(st["hear"], ["state:demo.w", "state:demo.n"])
        got = lambda: [i for w in self.get(s, "__got") or [] if w["app"] == "mir" for i in w["items"]]
        self.do(s, "p:Set('n', 1, 'x') p:Set('w.MailFrame.open', true, 'MAIL_SHOW') p:Set('s', 'unheard', 'x') "
                   "p:Set('n', 2, 'x') p:Patch({ ['w.MailFrame.open'] = false, ['w.Bank.open'] = true }, 'y')")
        s.run(1.5)
        items = got()
        epoch = self.get(s, "S.epoch")
        self.assertEqual([(i["path"], i["to"]) for i in items],
                         [("demo.n", 1), ("demo.w.MailFrame.open", True), ("demo.n", 2), ("demo.w.Bank.open", True),
                          ("demo.w.MailFrame.open", False)])
        self.assertTrue(all(i["epoch"] == epoch and i["source"] == "state" for i in items))
        n = [i for i in items if i["path"] == "demo.n"]
        w = [i for i in items if i["path"].startswith("demo.w.")]
        self.assertEqual([i["prev"] for i in n], [0, n[0]["seq"]])                  # each entry's own chain, from 0
        self.assertEqual([i["prev"] for i in w], [0, w[0]["seq"], w[1]["seq"]])
        self.assertEqual(w[1]["batch"], w[1]["seq"])                                # (a batch: the items of it in a row)
        # an item whose wake did not go is sent again as it was: the same seq, path, t, epoch and prev
        self.do(s, "__take = false p:Set('n', 3, 'x')")
        s.run(2.5)
        self.assertGreaterEqual(self.get(s, "__refused"), 1)
        self.assertEqual(len(got()), 5)
        held = self.get(s, "__fns['kit.app.recent']({ app = 'mir', since = 0 }).items")[-1]
        self.do(s, "__take = nil")
        s.run(1.5)
        again = got()[-1]
        self.assertEqual(again, held)
        self.assertEqual((again["path"], again["to"], again["prev"], again["epoch"], again["seq"], again["t"]),
                         ("demo.n", 3, n[1]["seq"], epoch, self.get(s, "S.seq"), again["t"]))
        self.assertEqual(again["t"], self.get(s, "S:At(S:Count()).t"))
        # the app subscribed anew (stopped and opened again): its entries begin at 0 again
        self.get(s, "__fns['kit.app.stop']({ app = 'mir' })")
        self.get(s, "__fns['kit.app.open']({ app = 'mir', lease = 0, temp = { hear = { 'state:demo.n' } } })")
        self.do(s, "p:Set('n', 4, 'x')")
        s.run(1.5)
        self.assertEqual((got()[-1]["to"], got()[-1]["prev"]), (4, 0))

    def test_a_long_path_is_an_entry(self):
        """a state path may be 120 bytes: longer than what another source's entry may say (64)"""
        s = self.start(saved={"WoWBridge": bridge("0.9.7")})
        long = "demo.w." + "AuctionHouseFrame" * 4 + ".state." + "browseResults" * 2          # 108 bytes
        self.assertGreater(len(long), 64)
        st = self.get(s, f"__fns['kit.app.open']({{ app = 'long', lease = 0, temp = {{ hear = {{ 'state:{long}' }} }} }})")
        self.assertEqual((st["on"], st["hear"]), (True, ["state:" + long]))
        self.do(s, f"p:Set({long[5:]!r}, {{ n = 1 }}, 'x')")
        s.run(0.5)
        self.assertEqual([i["path"] for i in self.items(s, "long")], [long])
        ok, err = s.lua.eval(f"pcall(__fns['kit.app.declare'], {{ app = 'bad', hear = {{ 'bus:{'x' * 65}' }} }})".encode())
        self.assertFalse(ok)
        self.assertIn("what at most 64 bytes", err.decode())                        # the others: as before

    def test_a_remembered_declaration_outlives_its_branch_and_the_module(self):
        """an app's declaration is read again at load, before every extension has provided its branch, and maybe with
        the module off: it stays (only what is no path is refused then), waits, and hears once all is there"""
        s = self.start(saved={"WoWBridge": bridge("0.9.7")})
        long = "demo.w." + "AuctionHouseFrame" * 4 + ".state." + "browseResults" * 2
        self.get(s, "__fns['kit.app.declare']({ app = 'fan', hear = { 'state:demo.w.MailFrame' }, lease = 0 })")
        self.get(s, f"__fns['kit.app.declare']({{ app = 'far', hear = {{ 'state:{long}' }}, lease = 0 }})")
        self.get(s, "__fns['kit.app.open']({ app = 'fan' })")
        s2 = s.reload()                                                   # the module on, the branch demo not provided yet
        s2.login()
        s2.run(1)
        self.addCleanup(lambda: self.assertEqual(s2.errors(), []))
        st = self.get(s2, "__fns['kit.app.status']({ app = 'fan' })")
        self.assertEqual((st["on"], st["hear"], st.get("waiting")), (True, ["state:demo.w.MailFrame"], None))
        self.assertEqual(self.get(s2, "__fns['kit.app.status']({ app = 'far' }).hear"), ["state:" + long])
        self.assertIn("no state branch holds demo.w",                     # a new one is held to what is there
                      self.get(s2, "select(2, pcall(__fns['kit.app.declare'], { app = 'new', hear = { 'state:demo.w' } }))"))
        s2.lua.execute(b"__events = {} WuxianKit:On('*', function(topic, data) "
                       b"__events[#__events + 1] = { topic = topic, data = data } end)")
        s2.lua.execute(SETUP, s2.ns)                                      # its extension loads after all
        s2.run(0.1)
        self.do(s2, "p:Set('w.MailFrame.open', true, 'MAIL_SHOW')")
        s2.run(0.5)
        self.assertEqual([i["path"] for i in self.items(s2, "fan")], ["demo.w.MailFrame.open"])
        self.assertEqual(s2.lab("state", False), (True, None))
        s3 = s2.reload()                                                  # the module off: no source state
        s3.login()
        s3.run(1)
        self.addCleanup(lambda: self.assertEqual(s3.errors(), []))
        st = self.get(s3, "__fns['kit.app.status']({ app = 'fan' })")
        off = "Needs the lab module State tree: switch it on from the Lab page"   # (its source is the module's)
        self.assertEqual((st["on"], st["waiting"]), (True, off))
        self.assertEqual(self.get(s3, "__fns['kit.app.status']({ app = 'far' }).blocked"), off)
        self.assertEqual(s3.lab("state"), (True, None))                   # switched on again: there at once
        s3.run(0.5)
        self.assertNotIn("waiting", self.get(s3, "__fns['kit.app.status']({ app = 'fan' })"))

    # ------------------------------------------------------------------------------------------------------ the gate

    def test_off_there_is_nothing_of_it(self):
        s = self.start(lab=(), listen=True)
        self.assertEqual(self.get(s, "{ Out.on, NS.sources.state, NS.emitted['kit.state'] }"), {})
        self.assertEqual(self.get(s, "#NS.extensions.lab.capOrder"), 0)            # (the lab's row: nothing on it)
        self.assertEqual([c["id"] for c in self.get(s, "WuxianKit:Capabilities()") if "state" in c["id"]
                          and c["id"].startswith("lab.")], [])
        self.assertIn("lab_off: lab.state.get is the lab module state's",
                      self.get(s, "fails(call, 'lab.state.get', { path = 'demo.n' })"))
        idle = self.get(s, "{ Clock:Count(), #S.subs, #S.wants }")
        self.do(s, "for i = 1, 50 do p:Set('n', i, 'x') end p:Note('msg', nil, 'x')")
        s.run(1)
        self.assertEqual(self.bus(s), [])
        self.assertEqual(self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), idle)
        self.assertEqual(self.get(s, "{ Out.n, next(Out.watches), next(Out.subs), Out.timer }"), [0])
        self.assertEqual(self.get(s, "S:Count()"), 0)                                # and the tree records nothing
        ok, err = s.lua.eval(b"pcall(WuxianKit.Call, WuxianKit, 'kit.app.declare', { app = 'x', hear = { 'state:demo' } })")
        self.assertFalse(ok)
        self.assertIn("state:demo: lab_off: state is the lab module state's", err.decode())
        # switched on: all of it is there at once
        self.assertEqual(s.lab("state"), (True, None))
        self.assertEqual(self.get(s, "call('lab.state.get', { path = 'demo.n' }).value"), 50)
        self.assertEqual(self.get(s, "NS.sources.state.ext.id"), "kit")
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' } }) p:Set('n', 51, 'x')")
        s.run(0.05)
        self.assertEqual([[r["to"] for r in e["items"]] for e in self.bus(s)], [[51]])

    def test_the_facade(self):
        s = self.start()
        self.do(s, "State = WuxianKit:Lab('state')")
        self.assertTrue(self.get(s, "State.NONE == S.NONE"))
        self.do(s, "heard = {} t = State:On(mine, 'demo', function(rec, from) heard[#heard + 1] = { rec.path, rec.to, from } end)")
        self.do(s, "pp = State:Provide(mine, 'mine', { shape = { v = 'number' } }) pp:Set('v', 1, 'x') p:Set('n', 4, 'x') "
                   "p:Set('n', 5, 'x')")
        self.assertEqual(self.get(s, "heard"), [["demo.n", 4], ["demo.n", 5, 4]])
        self.assertEqual(self.get(s, "{ State:Get('mine.v'), State:Cell('demo.n'):Get(), State:Snapshot('demo').n }"), [1, 5, 5])
        self.assertEqual(len(self.get(s, "State:Changes(0, 'demo').items")), 2)
        self.do(s, "State:Off(t) State:Lease(mine, 'other', 5, 'me')")
        self.assertTrue(self.get(s, "q:Cell('n'):Wanted()"))
        self.assertTrue(self.get(s, "S.leases['ext:mine:me|other'] ~= nil"))        # the lease is the extension's own
        self.assertIn("ext is an extension", self.get(s, "fails(State.Provide, State, {}, 'x', { shape = {} })"))
        # what subscribes takes the extension first (whose it is: tests/test_state_review.py)
        for call in ("State.On, State, 'demo', function() end", "State.Lease, State, 'other', 5",
                     "State.Wait, State, { 'demo.n', eq = 5 }, 3", "State.Watch, State, { 'demo.n', eq = 5 }, function() end",
                     "State.Tick, State, 'demo.x', 1, function() end"):
            self.assertIn("ext is the extension that subscribes", self.get(s, f"fails({call})"), call)
        self.assertTrue(self.get(s, "select(2, State:Wait(mine, { 'demo.n', eq = 5 }, 3))"))   # met as things are
        self.assertTrue(self.get(s, "select(2, State:Watch(mine, { 'demo.n', eq = 5 }, function() end))"))
        self.assertFalse(self.get(s, "State:Unwait(999)"))
        self.assertIsNone(self.get(s, "State.Flush"))                                # the tree's insides are not handed out


if __name__ == "__main__":
    unittest.main()
