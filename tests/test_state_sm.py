"""The lab module `sm` (Core/Lab.lua, Core/State/Out.lua's Out.Machines): the machines (Core/State/Machine.lua) outside
the game. Off: no lab.sm.*, no start capability, no facade, and machines run from Lua all the same. On (the module
state with it): lab.sm.list, status, pause, cancel, resume, wait, post; <ext>.<name>.start for the machines defined
before and after; the end of a lab.sm.wait as the event kit.state.waited; the facade WuxianKit:Lab("sm"). Off again:
after a reload."""
import unittest

from kitmock import Session, lupa, py

SETUP = rb"""
local ns = ...
NS, S, M, Out = ns, ns.State, ns.Machines, ns.StateOut
demo = WuxianKit:Extension("demo", { title = "Demo" })
demo:Scope("move", "Moving")
log, waited = {}, {}
function note(x) log[#log + 1] = x end
WuxianKit:On("kit.state.waited", function(topic, data) waited[#waited + 1] = data end)
function drive(name)
	return demo:Machine(name or "drive", { title = "Drive", doc = "walks a route", args = { route = "string" },
		confirm = { title = "Walk the route", category = "move" }, beat = 1, accepts = { "arrived" },
		initial = "walking", states = {
			walking = { enter = function(m) m:Publish("keys", { W = true }) end,
				exit = function(m) m:Publish("keys", {}) end,
				on = { arrived = { done = "arrived" } } } } })
end
function call(id, args, opts) return WuxianKit:Call(id, args, opts or { source = "agent" }) end
function fails(fn, ...)
	local ok, err = pcall(fn, ...)
	return not ok and tostring(err) or false
end
function has(id) return WuxianKit:Capability(id) ~= nil end
"""
CAPS = ["lab.sm.cancel", "lab.sm.list", "lab.sm.pause", "lab.sm.post", "lab.sm.resume", "lab.sm.status", "lab.sm.wait"]


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Sm(unittest.TestCase):
    def start(self, lab=("state", "sm"), s=None):
        s = s or Session(self, lab=lab)
        s.login()
        s.run(1)
        s.lua.execute(SETUP, s.ns)
        s.run(0.1)                                         # (an extension defined after the login goes on a frame later)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def caps(self, s):
        return sorted(c["id"] for c in self.get(s, "WuxianKit:Capabilities()") if c["id"].startswith("lab.sm."))

    def info(self, s):
        return {m["id"]: m for m in self.get(s, "WuxianKit:Call('kit.lab.list', {})")}

    def take(self, s, name="waited"):
        got = self.get(s, name) or []
        self.do(s, f"{name} = {{}}")
        return got

    # ------------------------------------------------------------------------------------------------------ the gate

    def test_off_there_is_nothing_of_it(self):
        for lab in ((), ("state",)):                                                # (the module state alone: no more)
            s = self.start(lab=lab)
            self.do(s, "D = drive()")
            self.assertEqual((self.caps(s), self.get(s, "has('demo.drive.start')"), self.get(s, "WuxianKit:Lab('sm')"),
                              self.get(s, "{ M.Open(), Out.sm, M.OnWaited }")), ([], False, None, [False]), lab)
            self.assertIn("no capability lab.sm.list", self.get(s, "fails(call, 'lab.sm.list', {})"))
            self.assertIn("no capability demo.drive.start", self.get(s, "fails(call, 'demo.drive.start', { route = 'r' })"))
            module = self.info(s)["sm"]
            self.assertEqual((module["on"], module["needs"], module["version"], module["status"], module["title"]),
                             (False, ["state"], 1, "试验", "Machines"))
            # the core's own use does not ask the gate: from Lua the machine runs
            self.assertEqual((self.get(s, "D:Start({ route = 'r' })"), self.get(s, "S:Get('sm.demo.drive.phase')")),
                             (1, "running"))

    def test_switched_on_it_is_there_at_once(self):
        s = self.start(lab=())
        self.do(s, "D = drive()")                                                   # defined before the switch
        self.assertEqual(s.lab("sm"), (True, None))
        info = self.info(s)
        self.assertEqual((info["sm"]["on"], info["state"]["on"]), (True, True))     # what it needs went on with it
        self.assertEqual((self.caps(s), self.get(s, "has('demo.drive.start')"), self.get(s, "has('lab.state.wait')")),
                         (CAPS, True, True))
        self.do(s, "E = drive('ride')")                                             # defined after it
        self.assertTrue(self.get(s, "has('demo.ride.start')"))
        rows = {r["machine"]: r for r in self.get(s, "call('lab.sm.list', {})") if r["machine"].startswith("demo.")}
        self.assertEqual((sorted(rows), rows["demo.drive"]["start"], rows["demo.ride"]["start"]),
                         (["demo.drive", "demo.ride"], "demo.drive.start", "demo.ride.start"))
        kinds = {c["id"]: c["kind"] for c in self.get(s, "WuxianKit:Capabilities()") if c["id"].startswith("lab.sm.")}
        self.assertEqual(kinds, {"lab.sm.list": "see", "lab.sm.status": "see", "lab.sm.wait": "see",
                                 "lab.sm.pause": "keep", "lab.sm.cancel": "keep", "lab.sm.post": "keep",
                                 "lab.sm.resume": "do"})
        self.assertIn("lab.sm.list lists them", self.get(s, "WuxianKit:Capability('lab.sm.status').doc"))

    def test_off_takes_a_reload(self):
        s = self.start()
        self.do(s, "D = drive()")
        self.assertEqual(s.lab("sm", False), (True, None))
        module = self.info(s)["sm"]
        self.assertEqual((module["on"], module["pending_off"]), (True, True))
        self.assertEqual((self.caps(s), self.get(s, "has('demo.drive.start')"), self.get(s, "WuxianKit:Lab('sm') ~= nil")),
                         (CAPS, True, True))                                        # until the reload it still runs
        s2 = self.start(s=s.reload())
        self.do(s2, "D = drive()")
        self.assertEqual((self.caps(s2), self.get(s2, "has('demo.drive.start')"), self.get(s2, "WuxianKit:Lab('sm')"),
                          self.get(s2, "has('lab.state.get')")), ([], False, None, True))   # state stays on
        # state switched off takes sm with it at the reload (it needs it)
        s3 = self.start()
        self.assertEqual(s3.lab("state", False), (True, ["Machines"]))
        s4 = self.start(s=s3.reload())
        info = self.info(s4)
        self.assertEqual((info["state"]["on"], info["sm"]["on"], self.caps(s4)), (False, False, []))

    # --------------------------------------------------------------------------------------------- the capabilities

    def test_started_by_its_capability_and_followed(self):
        s = self.start()
        self.do(s, "D = drive() NS.Act('grant', 'demo.move', true)")                 # the player ticked Moving
        row = [r for r in self.get(s, "call('lab.sm.list', {})") if r["machine"] == "demo.drive"][0]   # (and the guide's)
        self.assertEqual(row, {"machine": "demo.drive", "title": "Drive", "doc": "walks a route",
                               "args": {"route": "string"}, "start": "demo.drive.start", "beat": 1,
                               "accepts": ["arrived"], "states": ["walking"]})
        self.assertEqual(self.get(s, "call('lab.sm.status', { machine = 'demo.drive' })"),
                         {"machine": "demo.drive", "seq": self.get(s, "S.seq")})    # before its first run
        self.do(s, "call('lab.state.watch', { prefixes = { 'sm.demo.drive' }, who = 'test' })")
        pr = self.get(s, "call('demo.drive.start', { route = 'north' })")
        self.assertEqual((pr["state"], pr["auto"], pr["steps"][0]["scope"], pr["steps"][0]["result"]),
                         ("done", True, "demo.move", {"run": 1}))
        st = self.get(s, "call('lab.sm.status', { machine = 'demo.drive' })")
        st.pop("seq")
        self.assertEqual(st, {"machine": "demo.drive", "run": 1, "phase": "running", "state": "walking", "beat": 0,
                              "pub": {"keys": {"W": True}}})
        s.run(2.1)                                                                  # the heartbeat
        self.assertEqual(self.get(s, "call('lab.sm.status', { machine = 'demo.drive' }).beat"), 2)
        # pause at once, resume by a proposal (pending: asked)
        self.assertEqual(self.get(s, "call('lab.sm.pause', { machine = 'demo.drive' })"), {"run": 1, "phase": "paused"})
        self.do(s, "pr = call('lab.sm.resume', { machine = 'demo.drive', run = 1 })")
        self.assertEqual((self.get(s, "pr.state"), self.get(s, "pr.steps[1].scope")), ("pending", "lab.sm.resume"))
        self.do(s, "NS.Act('run', pr.id)")
        self.assertEqual(self.get(s, "S:Get('sm.demo.drive.phase')"), "running")
        # wait: told by kit.state.waited when the run ends
        w = self.get(s, "call('lab.sm.wait', { machine = 'demo.drive', timeout = 30 })")
        self.assertEqual((sorted(w), w["epoch"], self.take(s)), (["epoch", "seq", "wait"], self.get(s, "S.epoch"), []))
        self.assertIn("demo.drive takes halted, arrived from outside, not jump",
                      self.get(s, "fails(call, 'lab.sm.post', { machine = 'demo.drive', run = 1, event = 'jump' })"))
        self.assertEqual(self.get(s, "call('lab.sm.post', { machine = 'demo.drive', run = 1, event = 'arrived' })"),
                         {"run": 1, "phase": "done"})
        self.assertEqual(self.take(s), [{"wait": w["wait"], "ok": True, "seq": self.get(s, "S.seq"),
                                         "epoch": self.get(s, "S.epoch"), "machine": "demo.drive", "run": 1,
                                         "phase": "done", "reason": "done", "detail": "arrived"}])
        self.assertEqual(self.get(s, "call('lab.sm.wait', { machine = 'demo.drive' })"),
                         {"ended": True, "machine": "demo.drive", "run": 1, "phase": "done", "reason": "done",
                          "detail": "arrived"})                                     # ended already: answered
        # its records, as a reader of the tree has them
        got = self.get(s, "call('lab.state.changes', { since = 0, prefixes = { 'sm.demo.drive' } })")
        self.assertNotIn("lost", got)
        self.assertEqual([(r["path"][len("sm.demo.drive."):], r.get("to"), r["by"]) for r in got["items"]
                          if r["path"].endswith((".phase", ".pub.keys", ".end"))],
                         [("phase", "running", "proposal"), ("pub.keys", {"W": True}, "proposal"),
                          ("phase", "paused", "pause"), ("phase", "running", "resume"),
                          ("end", {"reason": "done", "detail": "arrived"}, "arrived"), ("phase", "done", "arrived"),
                          ("pub.keys", {}, "arrived")])
        # a wait that runs out, and cancel at once
        self.do(s, "call('demo.drive.start', { route = 'south' }) w = call('lab.sm.wait', { machine = 'demo.drive', timeout = 1 })")
        s.run(1.1)
        self.assertEqual(self.take(s), [{"wait": self.get(s, "w.wait"), "ok": False, "timeout": True,
                                         "seq": self.get(s, "S.seq"), "epoch": self.get(s, "S.epoch"),
                                         "machine": "demo.drive", "run": 2}])
        self.assertEqual(self.get(s, "call('lab.sm.cancel', { machine = 'demo.drive' })"), {"run": 2, "phase": "cancelled"})
        self.assertEqual(self.get(s, "S:Get('sm.demo.drive.end')"), {"reason": "cancelled", "detail": "agent"})
        for cap, args, why in (("status", "{ machine = 'demo.nope' }", "no machine demo.nope (lab.sm.list lists them)"),
                               ("pause", "{ machine = 'demo.drive' }", "demo.drive is not running"),
                               ("wait", "{ machine = 'demo.drive', run = 9 }", "demo.drive has no run 9 yet"),
                               ("post", "{ machine = 'demo.drive', run = 1, event = 'halted' }", "demo.drive is not running")):
            self.assertIn(why, self.get(s, f"fails(call, 'lab.sm.{cap}', {args})"), cap)
        self.assertEqual(self.get(s, "NS.LogLines('sm')"), {})

    # ----------------------------------------------------------------------------------------------------- the facade

    def test_the_facade(self):
        s = self.start()
        self.do(s, """
            Sm = WuxianKit:Lab("sm")
            T = Sm:Machine(demo, "t", { initial = "a", states = { a = { on = { fin = { done = true } } } } })
        """)
        self.assertTrue(self.get(s, "T == M.Get('demo.t') and Sm:Get('demo.t') == T and Sm:Get('demo.nope') == nil"))
        self.assertEqual((self.get(s, "Sm:Status('demo.t')"), self.get(s, "Sm:Status('demo.nope')")), (None, None))
        self.assertEqual(self.get(s, "T:Start()"), 1)
        self.assertEqual(self.get(s, "Sm:Status('demo.t').phase"), "running")
        self.assertFalse(self.get(s, "Sm:Wait('demo.t', 1, function(info) note(info.phase .. ' ' .. info.reason) end)"))
        self.do(s, "T:Post(1, 'fin')")
        self.assertEqual(self.take(s, "log"), ["done done"])
        self.assertEqual([r["machine"] for r in self.get(s, "Sm:List()") if not r["machine"].startswith("guide.")],
                         ["demo.t"])
        self.assertEqual(self.get(s, "select(2, Sm:Wait('demo.nope', 1, function() end))"), "no machine demo.nope")
        self.assertIn("ext is an extension", self.get(s, "fails(Sm.Machine, Sm, {}, 't', {})"))
        self.assertIn("demo.x: initial names one of its states (a)",
                      self.get(s, "fails(Sm.Machine, Sm, demo, 'x', { initial = 'q', states = { a = {} } })"))
        self.assertEqual(self.get(s, "{ Sm.Declare, Sm.Push, Sm.defs }"), {})        # the runtime's insides are not handed out


if __name__ == "__main__":
    unittest.main()
