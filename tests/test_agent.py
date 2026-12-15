"""WuxianKit and the AI agent, end to end through 无限工坊's real WoWBridge, link and Service: the workshop's own mock
client (its tests.support.wowmock) with the kit's API mock (kitmock.KIT) on top and WuxianKit from this repo. Needs the
workshop's source (the environment variable WUXIAN_WORKSHOP names its folder) and its Python packages; skipped without
them."""
import asyncio
import os
import sys
import unittest
from pathlib import Path

from kitmock import KIT, KIT_DIR, install, py, run_files

WORKSHOP = Path(os.environ.get("WUXIAN_WORKSHOP") or "/nonexistent")
try:
    if not (WORKSHOP / "src" / "wuxianworkshop").is_dir():
        raise ImportError("WUXIAN_WORKSHOP does not name 无限工坊's source")
    sys.path[:0] = [str(WORKSHOP), str(WORKSHOP / "src")]
    from tests.support.wowmock import Session, lupa                  # the workshop's tests package
    from tests.support import pours                                  # 0.10.0: a long answer only pours
    from wuxianworkshop.daemon.api import ApiError, parse_run
    from wuxianworkshop.daemon.journal import Journal
    from wuxianworkshop.daemon.service import Service
    from wuxianworkshop.transport import link
except ImportError as e:                                               # pragma: no cover
    Session = lupa = None
    MISSING = str(e)


# the mouse, which the workshop's mock client has not: the frames under it (__foci), a frame's IsMouseOver
MOUSE = r"""
function GetMouseFoci() return __foci or {} end
local R = getmetatable(CreateFrame("Button")).__index
function R:IsMouseOver()
	for _, r in ipairs(__foci or {}) do
		while r do
			if r == self then return true end
			r = r.parent
		end
	end
	return false
end
"""


@unittest.skipIf(Session is None or lupa is None, "无限工坊's source is not there (WUXIAN_WORKSHOP)")
class Agent(unittest.TestCase):
    def setUp(self):
        self.got, self.journal = [], Journal()
        s = Session(self)
        self.addCleanup(s.close)
        lua = s.lua
        lua.execute(KIT.encode(), lua.table_from({b"load_addon": lambda name: None}))
        install(lua, [KIT_DIR], loaded=("WuxianKit",))
        lua.execute(MOUSE.encode())                                        # before WuxianKit keeps what it asks
        self.ns = run_files(self, lua, KIT_DIR)                           # the core's private table: the player's switches
        s.loaded.append("WuxianKit")
        # the workshop's mock client draws no frames (no OnUpdate): the state layer's clock (Core/State/Clock.lua) runs
        # off a ticker here, as a frame would run it
        lua.execute(b"local ns = ... C_Timer.NewTicker(0.05, function() if ns.Clock.awake then ns.Clock:Run() end end)",
                    self.ns)

        def on_debug(kind, text):
            self.got.append((kind, text))
            self.journal.add(kind, text)
        comp = link.Companion(s.addons, clock=s.now, log=lambda text: None, on_debug=on_debug)
        s.comp = comp
        svc = Service(lambda **kw: None, journal=self.journal)
        got = self.got

        async def data(verb, payload, timeout_ms=10000, what="call"):     # the daemon's data call, over this session
            job = comp.data_call(verb, payload)
            for _ in range(400):
                s.run(0.25)
                text = next((t for k, t in got if k == "RUN" and t.startswith(f"{job} ")), None)
                if text is not None:
                    return job, Service.run_result(parse_run(text))
            self.fail(f"no RUN result for data call {job}")
        svc.data, svc.data_calls = data, comp.data_calls
        pours.wire(self, svc, comp, s)                                    # the rest of a long answer
        comp.new_process("P1-100")
        s.login()
        s.run(8)
        self.s, self.svc = s, svc

    def events(self, topic):
        return asyncio.run(self.svc.addon_events(addon="WuxianKit", topic=topic, limit=1000))["events"]

    def call(self, name, args=None):
        return asyncio.run(self.svc.call_exposed("WuxianKit", name, args))["result"]

    def test_the_agent_calls_and_hears(self):
        s, svc = self.s, self.svc
        api = asyncio.run(svc.addon_api("WuxianKit"))
        names = [e["name"] for e in api["exposed"]]
        for want in ("kit.propose", "kit.extensions", "kit.extension.set", "kit.undo", "tune.cvar.set", "tune.cvar.find",
                     "chat.send", "kit.app.open", "kit.app.declare", "kit.app.stop"):
            self.assertIn(want, names)
        doc = next(e["doc"] for e in api["exposed"] if e["name"] == "tune.cvar.set")
        self.assertTrue(doc.startswith("[Change: a proposal.] proposes to change a client setting (CVar)"), doc)
        self.assertIn("Options: _title, _ttl", doc)
        ready = self.events("kit.ready")[0]["data"]
        self.assertEqual(set(ready), {"version", "revision"})                # (the extensions: kit.extensions)
        self.assertEqual(ready["revision"], self.call("kit.revision")["revision"])
        self.assertEqual({e["id"] for e in self.call("kit.extensions")},
                         {"kit", "chat", "tune", "gate", "data", "guide", "sense", "game", "codex", "route", "lab"})
        found = self.call("tune.cvar.find", {"text": "maxdistance", "limit": 1})
        self.assertEqual([c["name"] for c in found], ["nameplateMaxDistance"])
        s.slash("set hotLoad off")                                        # only data calls from here on
        res = self.call("tune.cvar.set", {"name": "nameplateShowAll", "value": 1, "_title": "show all nameplates"})
        self.assertEqual((res["state"], res["source"], res["title"]), ("pending", "agent", "show all nameplates"))
        plain = lambda p: [line for st in p["steps"] for line in st["preview"]]          # the agent reads no color codes
        self.assertTrue(plain(res) and not any("|c" in line or "|r" in line for line in plain(res)), plain(res))
        self.assertIn("If true, nameplates are shown all the time.", plain(res))      # the help line, its color gone
        s.run(4)
        self.assertEqual([e["data"]["state"] for e in self.events("kit.proposal")], ["pending"])
        run = s.lua.globals()[b"WuxianKitProposal"][b"run"]
        run.Click(run)                                                    # from Lua: refused, the mouse is not on Run
        s.run(4)
        self.assertEqual(self.events("kit.proposal")[-1]["data"]["state"], "pending")
        s.lua.execute(b"__foci = { WuxianKitProposal.run } WuxianKitProposal.run:Click() __foci = nil")   # the mouse
        s.run(4)
        done = self.events("kit.proposal")[-1]["data"]
        self.assertEqual((done["id"], done["state"]), (res["id"], "done"))
        self.assertEqual(plain(done), plain(res))                                  # the event as plain as the answer
        self.assertEqual(s.lua.globals()[b"__cvars"][b"nameplateShowAll"][b"value"], b"1")
        ran = self.call("kit.history")[-1]
        self.assertEqual((ran["id"], set(ran["steps"][0]), plain(ran)), (res["id"], {"cap", "args", "preview"}, plain(res)))
        both = self.call("kit.propose", {"title": "quieter", "steps": [
            {"cap": "tune.cvar.set", "args": {"name": "Sound_MasterVolume", "value": 0.3}},
            {"cap": "chat.send", "args": {"channel": "guild", "text": "brb"}}]})
        self.assertEqual([st["cap"] for st in both["steps"]], ["tune.cvar.set", "chat.send"])
        with self.assertRaises(ApiError) as cm:
            self.call("tune.cvar.set", {"name": "secureThing", "value": 0})
        self.assertIn("secureThing is secure", cm.exception.message)
        self.call("kit.app.open", {"app": "ear", "minutes": 5, "temp": {"hear": ["chat:guild"]}})
        s.lua.globals()[b"__fire"](b"CHAT_MSG_GUILD", b"anyone know the way?", b"Asker-Realm", b"", b"", b"", b"", 0, 0, b"", 1,
                                   90, b"Player-1-00000002")
        s.run(4)
        heard = self.events("app.ear")[-1]["data"]["items"][-1]
        self.assertEqual((heard["plain"], heard["sender"], heard["channel"], heard["source"]),
                         ("anyone know the way?", "Asker", "guild", "chat"))
        self.assertEqual(self.events("kit.app")[-1]["data"]["app"], "ear")
        self.assertEqual(py(s.lua.eval(b"__errors")) or [], [])

    def test_the_lab_and_the_state_tree(self):
        """the lab through the real link: kit.lab.list, a module the player switches on (kit.changed, its capabilities
        exposed then), lab.state.get / watch / changes with a path in upper case, the event kit.state, an app that hears
        state:<prefix>"""
        s = self.s
        names = lambda: [e["name"] for e in asyncio.run(self.svc.addon_api("WuxianKit"))["exposed"]]
        self.assertIn("kit.lab.list", names())
        self.assertNotIn("lab.state.get", names())
        row = self.call("kit.lab.list")[0]
        self.assertEqual((row["id"], row["version"], row["status"], row["on"], row["pending_off"]),
                         ("state", 1, "试验", False, False))
        self.assertEqual(set(row), {"id", "version", "status", "title", "why", "users", "decide_by", "on", "pending_off", "used_by",
                                    "needs"})
        with self.assertRaises(ApiError):
            self.call("lab.state.get", {"path": "demo.n"})
        changed = len(self.events("kit.changed"))
        self.assertTrue(self.ns[b"Act"](b"lab", b"state", True)[0])       # the player ticks it in the /wk window
        s.lua.execute(b"local demo = WuxianKit:Extension('demo', { title = 'Demo' }) "
                      b"__p = demo:Provide('demo', { shape = { n = 'number', ['w.*.open'] = 'boolean' } })")
        s.run(4)
        self.assertGreater(len(self.events("kit.changed")), changed)
        self.assertEqual([(m["id"], m["on"]) for m in self.call("kit.lab.list")], [("state", True), ("sm", False)])
        for want in ("lab.state.get", "lab.state.changes", "lab.state.watch"):
            self.assertIn(want, names())
        self.assertIn("lab", {e["id"] for e in self.call("kit.extensions")})
        watch = self.call("lab.state.watch", {"prefixes": ["demo"], "seconds": 60})
        self.assertEqual((set(watch), watch["seconds"]), ({"seq", "epoch", "seconds"}, 60))
        s.lua.execute(b"__p:Set('n', 7, 'x') __p:Set('w.MailFrame.open', true, 'MAIL_SHOW')")
        s.run(4)
        self.assertEqual(self.call("lab.state.get", {"path": "demo.w.MailFrame.open"})["value"], True)
        self.assertEqual(self.call("lab.state.get", {"prefix": "demo"})["tree"], {"n": 7, "w": {"MailFrame": {"open": True}}})
        got = self.call("lab.state.changes", {"since": watch["seq"], "prefixes": ["demo.w"], "epoch": watch["epoch"]})
        self.assertEqual([(r["path"], r["to"], r["by"]) for r in got["items"]], [("demo.w.MailFrame.open", True, "MAIL_SHOW")])
        events = self.events("kit.state")
        self.assertEqual([[(r["path"], r["to"]) for r in e["data"]["items"]] for e in events],
                         [[("demo.n", 7), ("demo.w.MailFrame.open", True)]])
        self.assertEqual(events[0]["data"]["epoch"], watch["epoch"])
        st = self.call("kit.app.open", {"app": "mail", "minutes": 5, "temp": {"hear": ["state:demo.w.MailFrame"]}})
        self.assertEqual(st["hear"], ["state:demo.w.MailFrame"])
        s.lua.execute(b"__p:Set('w.MailFrame.open', false, 'MAIL_CLOSED')")
        s.run(4)
        heard = self.events("app.mail")[-1]["data"]["items"][-1]
        self.assertEqual((heard["source"], heard["path"], heard["to"], heard["by"]),
                         ("state", "demo.w.MailFrame.open", False, "MAIL_CLOSED"))
        self.assertEqual(py(s.lua.eval(b"__errors")) or [], [])

    def test_a_machine_started_and_followed_from_outside(self):
        """the lab modules state and sm through the real link: the player switches sm on, an extension defines a machine
        (through the facade), the agent starts it by its start capability (its category pre-approved: no click), an app
        hears the machine's records as state:sm.<machine> items (epoch, prev), lab.sm.post reports to it, and the
        lab.sm.wait ends with the event kit.state.waited"""
        s = self.s
        names = lambda: [e["name"] for e in asyncio.run(self.svc.addon_api("WuxianKit"))["exposed"]]
        self.assertTrue(self.ns[b"Act"](b"lab", b"sm", True)[0])          # the player ticks it: state goes on with it
        s.lua.execute(b"""
            local demo = WuxianKit:Extension("demo", { title = "Demo" })
            demo:Scope("mail", "Mail")
            __collect = WuxianKit:Lab("sm"):Machine(demo, "collect", {
                title = "Collect", doc = "collects the mail", args = { sender = "string" },
                confirm = { title = "Collect the mail", category = "mail" }, accepts = { "taken" },
                initial = "taking", states = {
                    taking = { enter = function(m) m:Publish("want", { count = 3 }) end,
                        exit = function(m) m:Publish("want", {}) end,
                        on = { taken = { done = "taken" } } } } })
        """)
        s.run(4)
        self.assertEqual([(m["id"], m["on"]) for m in self.call("kit.lab.list")], [("state", True), ("sm", True)])
        for want in ("lab.sm.list", "lab.sm.status", "lab.sm.wait", "lab.sm.post", "lab.state.wait", "demo.collect.start"):
            self.assertIn(want, names())
        row = next(m for m in self.call("lab.sm.list") if m["machine"] == "demo.collect")
        self.assertEqual((row["start"], row["accepts"], row["states"]), ("demo.collect.start", ["taken"], ["taking"]))
        self.assertTrue(self.ns[b"Act"](b"grant", b"demo.mail", True))    # the player lets Mail go without asking
        st = self.call("kit.app.open", {"app": "clerk", "minutes": 5, "temp": {"hear": ["state:sm.demo.collect"]}})
        self.assertEqual(st["hear"], ["state:sm.demo.collect"])
        res = self.call("demo.collect.start", {"sender": "bank"})
        self.assertEqual((res["state"], res["auto"], res["steps"][0]["scope"], res["steps"][0]["result"]),
                         ("done", True, "demo.mail", {"run": 1}))
        s.run(4)
        items = [i for e in self.events("app.clerk") for i in e["data"]["items"]]
        cells = {i["path"][len("sm.demo.collect."):]: i.get("to") for i in items}
        self.assertEqual(cells, {"run": 1, "phase": "running", "state": "taking", "pub.want": {"count": 3}})
        epoch = self.call("lab.state.get", {"path": "sm.demo.collect.run"})
        self.assertEqual(epoch["value"], 1)
        self.assertEqual({i["epoch"] for i in items}, {self.call("lab.state.watch", {"prefixes": ["sm"], "seconds": 0})["epoch"]})
        self.assertEqual([i["prev"] for i in items], [0] + [i["seq"] for i in items[:-1]])   # nothing missing between
        self.assertTrue(all(i["by"] == "proposal" and i["source"] == "state" for i in items))
        wait = self.call("lab.sm.wait", {"machine": "demo.collect", "timeout": 60})
        self.assertEqual(set(wait), {"wait", "seq", "epoch"})
        self.assertEqual(self.events("kit.state.waited"), [])
        self.assertEqual(self.call("lab.sm.post", {"machine": "demo.collect", "run": 1, "event": "taken"}),
                         {"run": 1, "phase": "done"})
        s.run(4)
        told = [e["data"] for e in self.events("kit.state.waited")]
        self.assertEqual(len(told), 1)
        self.assertEqual({k: told[0][k] for k in ("wait", "ok", "machine", "run", "phase", "reason", "detail")},
                         {"wait": wait["wait"], "ok": True, "machine": "demo.collect", "run": 1, "phase": "done",
                          "reason": "done", "detail": "taken"})
        self.assertEqual(told[0]["epoch"], items[0]["epoch"])
        after = [i for e in self.events("app.clerk") for i in e["data"]["items"]][len(items):]
        # (an empty Lua table has no kind: on the wire the want let go is [], not {})
        self.assertEqual({i["path"][len("sm.demo.collect."):]: i.get("to") for i in after},
                         {"end": {"reason": "done", "detail": "taken"}, "phase": "done", "pub.want": []})
        self.assertEqual(after[0]["prev"], items[-1]["seq"])
        status = self.call("lab.sm.status", {"machine": "demo.collect"})
        self.assertEqual((status["phase"], status["end"], status["seq"]), ("done", {"reason": "done", "detail": "taken"},
                                                                         told[0]["seq"]))
        # a state wait through the link: ended as it is asked, and a condition that does not read is the error
        self.assertEqual(self.call("lab.state.wait", {"until": {"path": "sm.demo.collect.phase", "eq": "done"}})["ok"], True)
        with self.assertRaises(ApiError) as cm:
            self.call("lab.state.wait", {"until": {"path": "sm.demo.collect.fase", "eq": "done"}})
        self.assertIn("until: sm.demo.collect.fase names no cell or signal", cm.exception.message)
        self.assertEqual(py(s.lua.eval(b"__errors")) or [], [])


if __name__ == "__main__":
    unittest.main()
