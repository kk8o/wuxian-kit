"""What goes out of the game to the agent, and what stays on the bus (Core/Bridge.lua's ns.Forward, ext:Event's forward
and kept; the guide's event lease in Extensions/Guide/Tree.lua): each event out of the game while 无限工坊's link stands
by makes it open a session, so the guide's events (guide.change, guide.ui, guide.waited) go only while somebody outside
listens: for T.LISTEN seconds after guide.changes, guide.wait or guide.tree with `watch`, while an agent's watch lasts,
the option `watch` is on or the state machines' debugger shows. While an addon on the bus listens (Kit:Wants), the bus
and the change stream keep every one. This WoWBridge is older (no Listening): the guide's read lease forwards. A drop of
the guide's (its stream has them) is not told in kit.dropped; another extension's is, while 无限工坊 is linked."""
import unittest

from kitmock import Session, lupa, py
from test_standalone import bridge

# WoWBridge's handle keeps what it was given (topic and data); __online is its Online()
EMIT = "__sent = __sent or {} __sent[#__sent + 1] = { topic = topic, data = data } return true"


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Forward(unittest.TestCase):
    def start(self, online=True):
        s = Session(self, saved={"WoWBridge": bridge("0.10.0", online=True, emit=EMIT)})
        s.lua.execute(b"__online = " + (b"true" if online else b"false"))
        s.lua.execute(b"T = WuxianKit.UITree __bus = {} "
                      b"WuxianKit:On('kit.*', function(topic, data) __bus[#__bus + 1] = { topic = topic, data = data } end)")
        s.lua.globals()[b"__ns"] = s.ns
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        self.clear(s)
        return s

    def clear(self, s):
        s.lua.execute(b"__sent, __bus = {}, {}")

    def listen(self, s, topic):
        """an addon on the bus listens to topic (a catch-all '*' listener does not count: Kit:Wants)"""
        s.lua.execute(f"WuxianKit:On({topic!r}, function(topic, data) __bus[#__bus + 1] = {{ topic = topic, data = data }} end)"
                      .encode())

    def sent(self, s, topic):
        return [e["data"] for e in py(s.g("__sent")) or [] if e["topic"] == topic]

    def bus(self, s, topic):
        return [e["data"] for e in py(s.g("__bus")) or [] if e["topic"] == topic]

    def call(self, s, cap, args="{}"):
        s.lua.execute(f"__answer = WuxianKit:Call({cap!r}, {args})".encode())
        return py(s.g("__answer"))

    def push(self, s, n=1):
        s.lua.execute(f"for i = 1, {n} do T:Push('menu', false, {{ open = true }}) end".encode())

    # ------------------------------------------------------------------------------------------------------------------
    # the guide's events: only while one listens

    def test_unheard_the_guide_change_stays_in_the_game(self):
        s = self.start()
        self.listen(s, "guide.change")                                         # an addon in the game listens
        self.assertIs(s.lua.eval(b"T:Heard()"), False)
        seq = s.lua.eval(b"T.seq")
        self.push(s, 3)
        s.run(1)
        self.assertEqual(self.sent(s, "guide.change"), [])                     # nothing rang 无限工坊's doorbell
        self.assertEqual(len(self.bus(s, "guide.change")), 3)                  # the bus heard each
        items = self.call(s, "guide.changes", f"{{ since = {seq} }}")["items"]
        self.assertEqual([i["slot"] for i in items], ["menu"] * 3)             # and the stream kept them

    def test_guide_changes_starts_a_lease_and_it_runs_out(self):
        s = self.start()
        self.listen(s, "guide.change")
        self.call(s, "guide.changes", "{ since = 0 }")
        self.push(s)
        self.assertEqual([e["slot"] for e in self.sent(s, "guide.change")], ["menu"])
        s.run(100)
        self.call(s, "guide.changes", "{ since = 0 }")                         # read again: renewed from now
        s.run(110)
        self.push(s)
        self.assertEqual(len(self.sent(s, "guide.change")), 2)
        s.run(11)                                                              # 121 s after the last read
        self.assertIs(s.lua.eval(b"T:Heard()"), False)
        self.push(s, 2)
        self.assertEqual(len(self.sent(s, "guide.change")), 2)
        self.assertEqual(len(self.bus(s, "guide.change")), 4)

    def test_guide_wait_listens_past_its_timeout(self):
        s = self.start()
        got = self.call(s, "guide.wait", "{ ['until'] = { popup = true }, timeout = 120 }")
        self.assertIn("wait", got)
        self.push(s)
        self.assertEqual(len(self.sent(s, "guide.change")), 1)
        s.run(121)
        waited = self.sent(s, "guide.waited")
        self.assertEqual([(w["id"], w["ok"], w["timeout"]) for w in waited], [(got["wait"], False, True)])
        s.run(15)
        self.assertIs(s.lua.eval(b"T:Heard()"), False)

    def test_a_watch_listens_and_guide_ui_goes_only_then(self):
        s = self.start()
        # the UI tree's inspector holds the watching for the player: guide.ui on the bus, not to the agent
        s.lua.execute(b"__m = CreateFrame('Frame', nil, UIParent) __menu = nil "
                      b"Menu = { GetManager = function() return { GetOpenMenu = function() return __menu end } end }")
        self.listen(s, "guide.ui")                                             # an addon on the bus listens
        s.lua.execute(b"T:Hold('inspector', true)")
        s.lua.execute(b"__menu = __m")                                         # a menu opens
        s.run(1)
        self.assertEqual([e["window"] for e in self.bus(s, "guide.ui") if e["kind"] == "menu"], ["open"])
        self.assertEqual(self.sent(s, "guide.ui"), [])
        s.lua.execute(b"T:Hold('inspector', false)")
        # an agent's watch: guide.ui and guide.change go out, for the watch and LISTEN seconds after the call
        self.call(s, "guide.tree", "{ watch = 5, brief = true }")
        s.lua.execute(b"__menu = nil")                                         # and closes
        s.run(1)
        self.assertEqual([e["window"] for e in self.sent(s, "guide.ui") if e["kind"] == "menu"], ["open", "closed"])
        self.push(s)
        self.assertEqual(len(self.sent(s, "guide.change")), 1)
        s.run(110)
        self.push(s)
        self.assertEqual(len(self.sent(s, "guide.change")), 2)
        s.run(15)
        self.push(s)
        self.assertEqual(len(self.sent(s, "guide.change")), 2)

    def test_the_option_and_the_debugger_listen(self):
        s = self.start()
        self.listen(s, "guide.change")
        s.lua.execute(b"__ns.SetOption(WuxianKit:Extension('guide'), 'watch', true)")
        self.push(s)
        self.assertEqual(len(self.sent(s, "guide.change")), 1)
        s.lua.execute(b"__ns.SetOption(WuxianKit:Extension('guide'), 'watch', false)")
        self.push(s)
        self.assertEqual(len(self.sent(s, "guide.change")), 1)
        s.g("SlashCmdList")[b"WUXIANKIT"](b"sm")                              # /wk sm: the state machines' debugger
        self.assertTrue(s.g("WuxianKitStateDebugger")[b"shown"])
        self.push(s)
        self.assertEqual(len(self.sent(s, "guide.change")), 2)
        s.g("SlashCmdList")[b"WUXIANKIT"](b"sm")                              # closed
        self.assertFalse(s.g("WuxianKitStateDebugger")[b"shown"])
        self.push(s)
        self.assertEqual(len(self.sent(s, "guide.change")), 2)
        self.assertEqual(len(self.bus(s, "guide.change")), 4)

    def test_the_manifest_has_no_gate(self):
        s = self.start()
        guide = next(e for e in self.call(s, "kit.manifest")["extensions"] if e["id"] == "guide")
        change = next(e for e in guide["events"] if e["topic"] == "guide.change")
        self.assertEqual(set(change), {"topic", "doc", "data", "quiet"})        # (sent while one listens)
        self.assertIs(change["quiet"], True)

    # ------------------------------------------------------------------------------------------------------------------
    # kit.dropped

    def test_the_guides_drops_are_not_told(self):
        s = self.start()
        self.call(s, "guide.changes")
        self.push(s, 40)                                                       # more than the extensions' share at once
        n = len(self.sent(s, "guide.change"))
        self.assertTrue(0 < n < 40, n)
        s.run(12)
        self.assertEqual((self.sent(s, "kit.dropped"), self.bus(s, "kit.dropped")), ([], []))

    def test_another_extensions_drops_are_told(self):
        s = self.start()
        self.call(s, "guide.changes")
        self.push(s, 20)
        s.lua.execute(b"for i = 1, 30 do WuxianKit:Emit('demo.tick', { n = i }) end")
        n = len(self.sent(s, "demo.tick"))
        self.assertTrue(0 <= n < 30, n)
        s.run(6)
        told = self.sent(s, "kit.dropped")
        self.assertEqual(told, [{"count": 30 - n, "topics": {"demo.tick": 30 - n}}])

    def test_drops_are_told_once_linked(self):
        s = self.start(online=False)
        s.lua.execute(b"for i = 1, 30 do WuxianKit:Emit('demo.tick', { n = i }) end")
        n = len(self.sent(s, "demo.tick"))
        s.run(12)
        self.assertEqual(self.bus(s, "kit.dropped"), [])                       # not linked: the tally waits
        s.lua.execute(b"__online = true")
        s.run(1)
        self.assertEqual(self.sent(s, "kit.dropped"), [{"count": 30 - n, "topics": {"demo.tick": 30 - n}}])
        self.assertEqual(len(self.bus(s, "kit.dropped")), 1)


if __name__ == "__main__":
    unittest.main()
