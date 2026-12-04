"""The transport is WoWBridge's (P8 / I1 of the plan of 12-05; Core/Bridge.lua): with a WoWBridge whose handle has
Listening (0.10.3), the core's events go with Emit's opts.keep and nothing waits in the kit; the extensions' go without
the kit's own share, and what Emit says was not taken ("rate", "full"; "muted" is no drop) is told in kit.dropped; an
event declared with a forward goes while Listening(topic) says so; WoWBridge.Size sizes, WoWBridge.Language is the
language unless the player chose one. WuxianKit:Wants (I4). The quarter-second ticker runs only while it has work. An
older WoWBridge keeps today's path (test_forward.py)."""
import unittest

from kitmock import Session, lupa, py
from test_standalone import bridge

# a WoWBridge 0.10.3 (a Lua literal): Emit keeps { topic, data, keep } in __sent and answers __why[topic] or "sent";
# Listening answers __listening[topic]; Language __lang; Size counts in __sized and answers __size (nil: none)
CARRIER = b"""(function()
	__sent, __why, __listening, __exposed, __fns = {}, {}, {}, {}, {}
	return { VERSION = "0.10.3", EVENT_DEPTH = 8,
		Online = function() return __online end,
		Language = function() return __lang end,
		Size = function(v) __sized = (__sized or 0) + 1 return __size end,
		Bind = function(addon) return {
			Expose = function(self, name, fn, doc) __exposed[#__exposed + 1] = name __fns[name] = fn end,
			Emit = function(self, topic, data, opts)
				__sent[#__sent + 1] = { topic = topic, data = data, keep = opts and opts.keep or nil }
				local why = __why[topic] or "sent"
				return why ~= "rate" and why ~= "full", why
			end,
			Listening = function(self, topic) return __listening[topic] == true end,
		} end }
end)()"""

# C_Timer.NewTicker counted before the kit loads: __tickers[period] = how many run (not cancelled)
TICKERS = b"""(function()
	__tickers = {}
	local new = C_Timer.NewTicker
	C_Timer.NewTicker = function(d, fn)
		__tickers[d] = (__tickers[d] or 0) + 1
		local t = new(d, fn)
		local cancel = t.Cancel
		t.Cancel = function(self)
			if not self.__gone then self.__gone = true __tickers[d] = __tickers[d] - 1 end
			return cancel(self)
		end
		return t
	end
	return true
end)()"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Carry(unittest.TestCase):
    def start(self, online=True, wb=CARRIER, locale="enUS"):
        s = Session(self, saved={"__counting": TICKERS, "WoWBridge": wb}, locale=locale)
        s.lua.execute(b"__online = " + (b"true" if online else b"false"))
        s.lua.globals()[b"__ns"] = s.ns
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        s.lua.execute(b"__sent = {}")
        return s

    def sent(self, s, topic=None):
        return [e for e in py(s.g("__sent")) or [] if topic is None or e["topic"] == topic]

    def tickers(self, s, period=0.25):
        return py(s.lua.eval(f"__tickers[{period}] or 0".encode()))

    def test_the_cores_events_go_kept_by_wowbridge(self):
        s = self.start()
        s.lua.execute(b"__why['kit.option'] = 'queued'")                     # WoWBridge keeps it till there is room
        s.lua.execute(b"__ns.EmitCore('kit.option', { app = 'a', name = 'n', value = 1 })")
        s.run(3)
        got = self.sent(s, "kit.option")
        self.assertEqual([(e["data"]["app"], e["keep"]) for e in got], [("a", True)])   # once: nothing waits here
        self.assertEqual(self.tickers(s), 0)

    def test_the_extensions_events_have_no_share_of_the_kits(self):
        s = self.start()
        s.lua.execute(b"for i = 1, 40 do WuxianKit:Emit('demo.tick', { n = i }) end")
        got = self.sent(s, "demo.tick")
        self.assertEqual(len(got), 40)                                       # WoWBridge decides, not the kit
        self.assertNotIn("keep", got[0])
        s.run(6)
        self.assertEqual(self.sent(s, "kit.dropped"), [])
        self.assertEqual(self.tickers(s), 0)                                 # no work: no ticker

    def test_drops_are_what_wowbridge_says(self):
        s = self.start()
        s.lua.execute(b"__why['demo.a'] = 'rate' __why['demo.b'] = 'full' __why['demo.c'] = 'muted' "
                      b"__why['demo.d'] = 'cut'")
        s.lua.execute(b"for _, t in ipairs({ 'demo.a', 'demo.a', 'demo.b', 'demo.c', 'demo.d' }) do "
                      b"WuxianKit:Emit(t, 1) end")
        self.assertEqual(self.tickers(s), 1)                                 # a tally to tell
        s.run(6)
        told = [e["data"] for e in self.sent(s, "kit.dropped")]
        self.assertEqual(told, [{"count": 3, "topics": {"demo.a": 2, "demo.b": 1}}])
        self.assertTrue(self.sent(s, "kit.dropped")[0]["keep"])
        self.assertEqual(self.tickers(s), 0)                                 # told: the ticker stops

    def test_the_tally_waits_for_the_link(self):
        s = self.start(online=False)
        s.lua.execute(b"__why['demo.a'] = 'rate' WuxianKit:Emit('demo.a', 1)")
        s.run(12)
        self.assertEqual(self.sent(s, "kit.dropped"), [])
        s.lua.execute(b"__online = true")
        s.run(1)
        self.assertEqual([e["data"]["count"] for e in self.sent(s, "kit.dropped")], [1])

    def test_a_kept_event_is_no_drop(self):
        s = self.start()
        s.lua.execute(b"__why['guide.change'] = 'rate' __listening['guide.change'] = true")
        s.lua.execute(b"WuxianKit.UITree:Push('menu', false, { open = true })")
        s.run(6)
        self.assertEqual(len(self.sent(s, "guide.change")), 1)
        self.assertEqual(self.sent(s, "kit.dropped"), [])

    def test_a_forward_asks_listening_then_the_forward(self):
        s = self.start()
        self.assertIs(s.lua.eval(b"WuxianKit:Carries()"), True)
        push = b"WuxianKit.UITree:Push('menu', false, { open = true })"
        s.lua.execute(push)
        self.assertEqual(self.sent(s, "guide.change"), [])                   # neither: stays on the bus
        s.lua.execute(b"__listening['guide.change'] = true")
        s.lua.execute(push)
        self.assertEqual(len(self.sent(s, "guide.change")), 1)               # 无限工坊 listens
        s.lua.execute(b"__listening['guide.change'] = nil")
        seq = s.lua.eval(b"WuxianKit.UITree.seq")
        s.lua.execute(b"__answer = WuxianKit:Call('guide.changes', {})")      # the guide's own read lease
        s.lua.execute(push)
        self.assertEqual(len(self.sent(s, "guide.change")), 1)               # WoWBridge says who listens: kept only
        s.lua.execute(f"__answer = WuxianKit:Call('guide.changes', {{ since = {seq} }})".encode())
        self.assertEqual([i["slot"] for i in py(s.g("__answer"))["items"]], ["menu"])

    def test_an_older_wowbridge_forwards_on_the_read_lease(self):
        s = Session(self, saved={"WoWBridge": bridge("0.10.0", online=True,
                                                     emit="__sent[#__sent + 1] = { topic = topic, data = data } return true")})
        s.lua.execute(b"__online, __sent = true, {}")
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        self.assertIs(s.lua.eval(b"WuxianKit:Carries()"), False)
        push = b"WuxianKit.UITree:Push('menu', false, { open = true })"
        s.lua.execute(push)
        self.assertEqual(self.sent(s, "guide.change"), [])                   # nobody listens
        s.lua.execute(b"__answer = WuxianKit:Call('guide.changes', {})")      # the read lease: it cannot ask, so forwards
        s.lua.execute(push)
        self.assertEqual(len(self.sent(s, "guide.change")), 1)

    def test_wake_went_unless_not_taken(self):
        s = self.start()
        for why, went in (("sent", True), ("queued", True), ("cut", True), ("rate", False), ("full", False),
                          ("muted", False)):
            s.lua.execute(f"__why['app.x'] = {why!r}".encode())
            self.assertIs(s.lua.eval(b"__ns.Forward('app.x', { n = 1 })"), went, why)

    def test_wire_size_is_wowbridges(self):
        s = self.start()
        s.lua.execute(b"__size = 1234")
        self.assertEqual(s.lua.eval(b"__ns.WireSize({ a = 1 })"), 1234)
        self.assertEqual(s.lua.eval(b"__ns.WireSize({ a = 1 }, __ns.EVENT_DEPTH)"), 1234)
        self.assertEqual(s.lua.eval(b"__ns.WireSize({ a = 1 }, 3)"), 7)        # another depth: the kit's own count
        s.lua.execute(b"__size = nil")
        self.assertEqual(s.lua.eval(b"__ns.WireSize({ a = 1 })"), 7)           # none from WoWBridge: the kit's

    def test_the_language_is_wowbridges_unless_chosen(self):
        s = self.start()
        self.assertEqual(s.lua.eval(b"__ns.Lang()"), b"enUS")                # none from WoWBridge: the client's
        s.lua.execute(b"__lang = 'zhCN'")
        s.run(0.1)
        self.assertEqual(s.lua.eval(b"__ns.Lang()"), b"zhCN")
        rev = py(s.lua.eval(b"WuxianKit:Manifest()"))
        self.assertEqual(rev["language"], "zhCN")
        s.run(1)
        self.assertEqual(py(s.lua.eval(b"WuxianKit:Manifest()"))["revision"], rev["revision"])
        s.lua.execute(b"__ns.SetLanguage('enUS')")                          # the player's choice wins
        self.assertEqual(s.lua.eval(b"__ns.Lang()"), b"enUS")
        s.lua.execute(b"__ns.SetLanguage('auto')")
        s.run(0.1)
        self.assertEqual(s.lua.eval(b"__ns.Lang()"), b"zhCN")

    def test_a_language_change_in_wowbridge_is_told(self):
        s = self.start()
        s.lua.execute(b"__ns.Lang()")
        s.lua.execute(b"__lang = 'zhCN'")
        s.run(0.1)
        s.lua.execute(b"__ns.Lang()")                                       # read: every part redraws
        s.run(1)
        changed = [e["data"] for e in self.sent(s, "kit.changed")]
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0]["revision"], py(s.lua.eval(b"WuxianKit:Manifest()"))["revision"])

    def test_an_older_wowbridge_keeps_the_kits_path(self):
        s = Session(self, saved={"__counting": TICKERS,
                                 "WoWBridge": bridge("0.10.0", online=True, emit="return __take")})
        s.lua.execute(b"__online, __take = true, false")
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        self.assertIsNone(s.ns[b"Listening"])
        self.assertEqual(self.tickers(s), 1)                                 # kit.ready waits here, to go again
        s.lua.execute(b"__take = true")
        s.run(1)
        self.assertIn(b"kit.ready", list(s.g("__emitted").values()))
        self.assertEqual(self.tickers(s), 0)                                 # sent: nothing left to do


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Wants(unittest.TestCase):
    def start(self, wb=None):
        saved = {"WoWBridge": wb} if wb else {}
        s = Session(self, saved=saved)
        s.lua.execute(b"__online = true")
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def wants(self, s, topic):
        return s.lua.eval(f"WuxianKit:Wants({topic!r})".encode())

    def test_a_listener_on_the_bus(self):
        s = self.start()
        self.assertIs(self.wants(s, "zz.ping"), False)
        t = s.lua.eval(b"WuxianKit:On('zz.*', function() end)")
        self.assertIs(self.wants(s, "zz.ping"), True)
        self.assertIs(self.wants(s, "zz"), False)                            # (zz.* hears zz.<something>)
        self.assertIs(self.wants(s, "zzz.ping"), False)
        s.lua.globals()[b"WuxianKit"].Off(s.lua.globals()[b"WuxianKit"], t)
        self.assertIs(self.wants(s, "zz.ping"), False)
        s.lua.execute(b"WuxianKit:On('zz.ping', function() end)")
        self.assertIs(self.wants(s, "zz.ping"), True)
        self.assertIs(self.wants(s, "zz.pong"), False)
        self.assertIs(s.lua.eval(b"WuxianKit:Wants(nil)"), False)
        s.lua.execute(b"WuxianKit:On('*', function() end)")                  # one on all wants nothing in particular
        self.assertIs(self.wants(s, "zz.pong"), False)

    def test_the_prefix_is_heard_as_before(self):
        s = self.start()
        s.lua.execute(b"__heard = {} WuxianKit:On('zz.*', function(t) __heard[#__heard + 1] = t end) "
                      b"WuxianKit:On('*', function(t) if t:sub(1, 3) == 'zz.' then __heard[#__heard + 1] = '*' .. t end end)")
        s.lua.execute(b"WuxianKit:Emit('zz.a', 1) WuxianKit:Emit('zz.b.c', 1) WuxianKit:Emit('zzz', 1)")
        self.assertEqual(sorted(py(s.g("__heard"))), sorted(["zz.a", "*zz.a", "zz.b.c", "*zz.b.c"]))

    def test_a_forward_and_wowbridges_listening(self):
        s = self.start(CARRIER)
        s.lua.execute(b"__on = false local x = WuxianKit:Extension('zz', {}) "
                      b"x:Event('tick', { doc = 'a tick', forward = function() return __on end })")
        s.run(0.1)
        self.assertIs(self.wants(s, "zz.tick"), False)
        s.lua.execute(b"__on = true")
        self.assertIs(self.wants(s, "zz.tick"), True)                        # its own lease
        s.lua.execute(b"__on = false __listening['zz.tick'] = true")
        self.assertIs(self.wants(s, "zz.tick"), True)                        # 无限工坊 listens
        manifest = py(s.lua.eval(b"WuxianKit:Manifest()"))
        zz = next(e for e in manifest["extensions"] if e["id"] == "zz")
        self.assertEqual(zz["events"][0]["quiet"], True)


if __name__ == "__main__":
    unittest.main()
