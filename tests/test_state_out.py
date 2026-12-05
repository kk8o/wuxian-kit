"""The state tree outside the game (Core/State/Out.lua), all of it the lab module `state`'s: the capabilities
lab.state.get, lab.state.changes and lab.state.watch; the event kit.state (the watched records of one frame as one
event, { more } when they are too many, nothing without a watch or a listener); the source state (state:<path prefix>,
paths as written, upper case too) that apps hear, which keeps the branch recorded; and nothing at all of it while the
module is off."""
import unittest

from kitmock import Session, lupa, py
from test_carry import CARRIER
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
bus = {}
function listen()
	WuxianKit:On("kit.state", function(topic, data) bus[#bus + 1] = data end)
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
        self.assertEqual(answer, {"seq": seq, "epoch": self.get(s, "S.epoch")})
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
        # two callers on one prefix: one subscription; 0 seconds gives a lease back; at most 600
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' } }, { source = 'agent' }) "
                   "call('lab.state.watch', { prefixes = { 'demo' }, seconds = 9999 }, { source = 'addon:x' })")
        self.assertEqual(self.get(s, "{ Out.subs.demo.n, #S.subs - " + str(idle[1]) + " }"), [2, 1])
        self.assertEqual(self.get(s, "S.leases['out:addon:x|demo'].timer:Left()"), 600)
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' }, seconds = 0 }, { source = 'agent' })")
        self.assertEqual(sorted(self.get(s, "Out.watches")), ["out:addon:x|demo"])
        self.do(s, "call('lab.state.watch', { prefixes = { 'demo' }, seconds = 0 }, { source = 'addon:x' })")
        self.assertEqual(self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), idle)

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
        s.run(0.05)
        self.do(s, "p:Set('n', 3, 'x')")
        s.run(0.05)
        self.assertEqual([[r["to"] for r in e["items"]] for e in self.bus(s)], [[2], [3]])       # a frame, an event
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
        s.run(0.05)
        self.assertEqual(self.bus(s), [{"epoch": self.get(s, "S.epoch"), "seq": self.get(s, "S.seq"), "more": True}])
        self.do(s, "for i = 1, 300 do p:Set('n', i, 'x') end")           # more records than one event holds
        s.run(0.05)
        self.assertEqual(self.bus(s), [{"epoch": self.get(s, "S.epoch"), "seq": self.get(s, "S.seq"), "more": True}])
        self.assertEqual(self.get(s, "{ Out.n, #Out.items }"), [0, 0])
        self.do(s, "p:Set('n', 0, 'x')")                                  # and the next frame is a plain one again
        s.run(0.05)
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
        self.assertEqual([(e["keep"], [r["to"] for r in e["data"]["items"]]) for e in got], [(True, [2, "a"])])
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
        self.assertEqual(self.get(s, "NS.SourceValues(NS.sources.state)"), ["demo", "other", "ui"])   # (ui: the guide's)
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
        self.assertEqual((st["on"], st["waiting"]), (True, "Needs the source state"))
        self.assertEqual(self.get(s3, "__fns['kit.app.status']({ app = 'far' }).blocked"), "Needs the source state")
        self.assertEqual(s3.lab("state"), (True, None))                   # switched on again: there at once
        s3.run(0.5)
        self.assertNotIn("waiting", self.get(s3, "__fns['kit.app.status']({ app = 'fan' })"))

    # ------------------------------------------------------------------------------------------------------ the gate

    def test_off_there_is_nothing_of_it(self):
        s = self.start(lab=(), listen=True)
        self.assertEqual(self.get(s, "{ Out.on, NS.sources.state, NS.emitted['kit.state'], NS.extensions.lab }"), {})
        self.assertEqual([c["id"] for c in self.get(s, "WuxianKit:Capabilities()") if "state" in c["id"]
                          and c["id"].startswith("lab.")], [])
        self.assertIn("no capability lab.state.get", self.get(s, "fails(call, 'lab.state.get', { path = 'demo.n' })"))
        idle = self.get(s, "{ Clock:Count(), #S.subs, #S.wants }")
        self.do(s, "for i = 1, 50 do p:Set('n', i, 'x') end p:Note('msg', nil, 'x')")
        s.run(1)
        self.assertEqual(self.bus(s), [])
        self.assertEqual(self.get(s, "{ Clock:Count(), #S.subs, #S.wants }"), idle)
        self.assertEqual(self.get(s, "{ Out.n, next(Out.watches), next(Out.subs), Out.timer }"), [0])
        self.assertEqual(self.get(s, "S:Count()"), 0)                                # and the tree records nothing
        ok, err = s.lua.eval(b"pcall(WuxianKit.Call, WuxianKit, 'kit.app.declare', { app = 'x', hear = { 'state:demo' } })")
        self.assertFalse(ok)
        self.assertIn("no source state", err.decode())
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
        self.do(s, "heard = {} t = State:On('demo', function(rec, from) heard[#heard + 1] = { rec.path, rec.to, from } end)")
        self.do(s, "pp = State:Provide(mine, 'mine', { shape = { v = 'number' } }) pp:Set('v', 1, 'x') p:Set('n', 4, 'x') "
                   "p:Set('n', 5, 'x')")
        self.assertEqual(self.get(s, "heard"), [["demo.n", 4], ["demo.n", 5, 4]])
        self.assertEqual(self.get(s, "{ State:Get('mine.v'), State:Cell('demo.n'):Get(), State:Snapshot('demo').n }"), [1, 5, 5])
        self.assertEqual(len(self.get(s, "State:Changes(0, 'demo').items")), 2)
        self.do(s, "State:Off(t) State:Lease('other', 5, 'me')")
        self.assertTrue(self.get(s, "q:Cell('n'):Wanted()"))
        self.assertIn("ext is an extension", self.get(s, "fails(State.Provide, State, {}, 'x', { shape = {} })"))
        # what the core does not have yet is not there; once it has it, the facade forwards
        if not self.get(s, "S.Wait ~= nil"):
            self.assertIsNone(self.get(s, "State.Wait"))
            self.do(s, "function S:Wait(cond, seconds) return 'waited', self == S, cond, seconds end")
        self.assertTrue(self.get(s, "type(State.Wait) == 'function'"))
        if self.get(s, "S.Waits == nil"):                                           # the stand-in above
            self.assertEqual(self.get(s, "{ State:Wait('c', 3) }"), ["waited", True, "c", 3])
        else:                                                                        # K2's: met as things are
            self.assertTrue(self.get(s, "select(2, State:Wait({ 'demo.n', eq = 5 }, 3))"))
            self.assertTrue(self.get(s, "type(State.Watch) == 'function' and type(State.Unwait) == 'function'"))
        self.assertIsNone(self.get(s, "State.Flush"))                                # the tree's insides are not handed out


if __name__ == "__main__":
    unittest.main()
