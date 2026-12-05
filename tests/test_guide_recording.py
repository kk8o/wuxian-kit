"""界面指引 at rest (Changes.lua's T:Recording, State.lua, Tree.lua, Debugger.lua) under Lua 5.1 in the mock client: with
nobody reading, waiting on or watching the UI, the change stream records nothing, the slots that move all the time
(tooltip, soft, focus, hover) are not read and the chat is not looked at, and guide.state reads them when asked; once
somebody listens it is as before (the other test_guide_* files have a listener). Also: the UI session's epoch across a
reload, guide.change without `from`, a core that can say who listens (Kit:Wants), the state machines' debugger hearing
the stream only while it shows, the watching's subscribers' errors told, the marks' size."""
import unittest

from kitmock import Session, lupa, py
from test_standalone import bridge

# counted: each read of the tooltip's lines, each probe of the soft target's cursor, each look under the mouse. A
# tooltip with lines, a soft target, a confirm dialog
SETUP = rb"""
T = WuxianKit.UITree
__reads = { lines = 0, probe = 0, foci = 0 }
__lines = {}
for i = 1, 3 do
	_G['GameTooltipTextLeft' .. i] = CreateFrame('Frame'):CreateFontString()
	_G['GameTooltipTextRight' .. i] = CreateFrame('Frame'):CreateFontString()
end
function GameTooltip:NumLines() __reads.lines = __reads.lines + 1 return #__lines end
function __tip(text)
	__lines = { text }
	GameTooltipTextLeft1:SetText(text)
	GameTooltip:SetOwner(UIParent)
	GameTooltip:Show()
end
__near = nil
local name, guid, exists = UnitName, UnitGUID, UnitExists
function UnitExists(u) if u == 'softinteract' then return __near ~= nil end return exists and exists(u) end
function UnitName(u) if u == 'softinteract' then return __near and __near.name end return name(u) end
function UnitGUID(u) if u == 'softinteract' then return __near and __near.guid end return guid(u) end
function SetUnitCursorTexture(tex, u)
	__reads.probe = __reads.probe + 1
	tex.GetTexture = function() return __near and 'Cursor Cursor_Pickup_32' end
	return __near ~= nil
end
local foci = GetMouseFoci
function GetMouseFoci() __reads.foci = __reads.foci + 1 return foci() end
__bus = {}
WuxianKit:On('*', function(topic, data) __bus[#__bus + 1] = { topic = topic, data = data } end)
"""

NEAR = b"__near = { name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0' }"


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Recording(unittest.TestCase):
    def start(self, before=b"", **kw):
        s = Session(self, **kw)
        s.lua.execute(SETUP)
        if before:
            s.lua.execute(before)
        s.lua.globals()[b"__ns"] = s.ns
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def lua(self, s, code):
        return py(s.lua.eval(code.encode()))

    def call(self, s, cap, args="{}"):
        s.lua.execute(f"__answer = WuxianKit:Call({cap!r}, {args})".encode())
        return py(s.g("__answer"))

    def reads(self, s):
        return self.lua(s, "__reads")

    def bus(self, s, topic):
        return [e["data"] for e in py(s.g("__bus")) or [] if e["topic"] == topic]

    def act(self, s):
        """the player at play: a tooltip, an NPC turned to, the camera turned, a red line, an auction house line in the
        chat, something on the cursor, a dialog"""
        s.lua.execute(b"__tip('Linen Cloth')")
        s.run(0.3)
        s.lua.execute(NEAR)
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        s.lua.execute(b"__foci = { UIParent }")
        s.fire("GLOBAL_MOUSE_DOWN", "RightButton")
        s.fire("UI_ERROR_MESSAGE", 51, "You are too far away.")
        s.lua.execute("ChatFrame1:AddMessage('已开始拍卖。') ChatFrame1:AddMessage('[综合] 某人：hello')".encode())
        s.lua.execute(b"GetCursorInfo = function() return 'item', 2589 end")
        s.fire("CURSOR_CHANGED")
        s.run(0.3)

    # ------------------------------------------------------------------------------------------------------------------
    # at rest

    def test_nobody_listens_nothing_is_recorded_or_read(self):
        s = self.start()
        self.assertIs(self.lua(s, "T:Recording()"), False)
        seq, reads = self.lua(s, "T.seq"), self.reads(s)
        self.act(s)
        self.assertEqual(self.lua(s, "T.changes.count"), 0)                         # no item, nothing in the ring
        self.assertEqual(self.bus(s, "guide.change"), [])                           # no event, no copy
        self.assertEqual(self.reads(s), reads)                                      # tooltip, cursor probe, foci: unread
        # the slots that follow their events still do (compared, not pushed); the moving ones are read when asked
        # (K4b: what was not recorded is found when the view catches up - here guide.state -, the slots that differ
        # counted: one number for them all)
        state = self.call(s, "guide.state")
        self.assertEqual(state["cursor"], {"type": "item", "id": 2589})
        self.assertEqual(state["tooltip"]["lines"], ["Linen Cloth"])
        self.assertEqual(state["soft"]["name"], "Innkeeper Gryshka")
        self.assertEqual(state["seq"], seq + 1)                                     # one number for what was not recorded
        self.assertEqual((self.reads(s)["lines"], self.reads(s)["probe"]), (reads["lines"] + 1, reads["probe"] + 1))
        # a reader whose seq is from before is told it lost what was not recorded; one who read the state since is not
        self.assertGreaterEqual(self.lua(s, f"T:Changes({seq}).lost"), 3)          # tooltip, soft, cursor at least
        self.assertNotIn("lost", self.lua(s, f"T:Changes({seq + 1})"))
        s.run(240)                                                                  # at rest again: a new number
        s.lua.execute(b"GetCursorInfo = function() return nil end")
        s.fire("CURSOR_CHANGED")
        got = self.call(s, "guide.changes", f"{{ since = {seq + 1} }}")             # (K4b: found as it catches up)
        self.assertEqual((got["seq"], got.get("lost")), (seq + 2, 1))
        # the hover ticker does not run: nothing looked under the mouse for a while
        foci = self.reads(s)["foci"]
        s.run(2)
        self.assertEqual(self.reads(s)["foci"], foci)

    def test_guide_state_then_changes_records_in_between(self):
        """guide.state's seq is where a reader starts: what comes after it is recorded for the guide.changes that follows,
        with nothing sent to the agent for it"""
        s = self.start()
        seq = self.call(s, "guide.state")["seq"]
        self.assertIs(self.lua(s, "T:Recording()"), True)
        self.assertIs(self.lua(s, "T:Heard()"), False)
        s.lua.execute(b"GetCursorInfo = function() return 'item', 2589 end")
        s.fire("CURSOR_CHANGED")
        s.frame()                                                                   # (K4b: read at the frame's end)
        got = self.call(s, "guide.changes", f"{{ since = {seq} }}")
        self.assertEqual(([i["slot"] for i in got["items"]], got.get("lost")), (["cursor"], None))
        s.run(240)
        self.assertIs(self.lua(s, "T:Recording()"), False)

    def test_a_listener_records_as_before(self):
        s = self.start()
        seq = self.lua(s, "T.seq")
        self.call(s, "guide.changes", f"{{ since = {seq} }}")                       # an agent reads: a lease
        self.assertIs(self.lua(s, "T:Recording()"), True)
        reads = self.reads(s)
        self.act(s)
        slots = [i["slot"] for i in self.call(s, "guide.changes", f"{{ since = {seq} }}")["items"]]
        # (K4b: the soft target is read at the frame's end, after the notes of that frame)
        self.assertEqual(slots, ["tooltip", "input", "message", "message", "soft", "cursor"])
        self.assertGreater(self.reads(s)["lines"], reads["lines"])
        # once for the event, not again for the watching; (K4b) and again by the 0.2 s read while recorded (grey turning
        # lit is told by no event): 0.3 s after it, at most once more
        self.assertIn(self.reads(s)["probe"] - reads["probe"], (1, 2))
        self.assertEqual(len(self.bus(s, "guide.change")), 5)                       # input only while watched
        # the lease runs out: at rest again
        s.run(121)
        self.assertIs(self.lua(s, "T:Recording()"), False)

    def test_what_makes_it_record(self):
        s = self.start()
        for on, off in (("__w = T:Wait({ popup = true }, 30)", "T:Wait({ popup = false }, 1) T:Push('popup', false, false)"),
                        ("__tok = T:On('message', function() end)", "T:Off(__tok)"),
                        ("T:Hold('test', true)", "T:Hold('test', false)"),
                        ("T:Lease(5)", "T:Stop()")):
            s.lua.execute(on.encode())
            self.assertIs(self.lua(s, "T:Recording()"), True, on)
            s.lua.execute(off.encode())
            s.run(31)
            self.assertIs(self.lua(s, "T:Recording()"), False, off)
        # a passive subscriber (an adapter's, a panel's) does not
        s.lua.execute(b"__tok = T:On('*', function() end, true)")
        self.assertIs(self.lua(s, "T:Recording()"), False)
        # the guide off: never
        s.lua.execute(b"T:Listen() __ns.Disable(__ns.extensions.guide)")
        self.assertIs(self.lua(s, "T:Recording()"), False)

    def test_messages_while_a_panel_is_open(self):
        """a merchant, the mailbox or the auction house open: their adapters end a deal by a red line, so the lines are read
        then, recording or not; the chat's own lines too"""
        s = self.start(b"MerchantFrame = CreateFrame('Frame', 'MerchantFrame', UIParent) MerchantFrame:Hide()")
        seq = self.lua(s, "T.seq")
        s.lua.execute(b"MerchantFrame:Show()")                                      # (K4b: the panel itself, held)
        self.assertIs(self.lua(s, "T:Recording()"), False)
        s.fire("UI_ERROR_MESSAGE", 51, "You are too far away.")
        s.lua.execute("ChatFrame1:AddMessage('已开始拍卖。') ChatFrame1:AddMessage('[综合] 某人：hello')".encode())
        items = self.lua(s, f"T:Changes({seq}).items")
        self.assertEqual([(i["level"], i.get("code")) for i in items], [("error", 51), ("system", "ERR_AUCTION_STARTED")])

    def test_turning_to_listen_reads_the_stale_slots(self):
        s = self.start()
        s.lua.execute(b"__tip('Linen Cloth')")
        s.run(0.3)
        self.assertIs(self.lua(s, "T.state.tooltip"), False)                        # not read
        s.lua.execute(b"T:Listen()")                                                # read now, quietly
        self.assertEqual(self.lua(s, "T.state.tooltip.lines"), ["Linen Cloth"])
        seq = self.lua(s, "T.seq")
        s.lua.execute(b"GameTooltip:Hide()")
        s.frame()                                                                   # (K4b: read at the frame's end)
        self.assertEqual([(i["from"]["lines"], i["to"]) for i in self.lua(s, f"T:Changes({seq}).items")],
                         [(["Linen Cloth"], False)])

    # ------------------------------------------------------------------------------------------------------------------
    # a core that can say who wants (Kit:Wants) and a WoWBridge that can say who listens (Kit:Carries)

    def test_kit_wants(self):
        s = self.start(b"__wants = {} function WuxianKit:Wants(topic) return __wants[topic] == true end "
                       b"function WuxianKit:Carries() return true end")
        self.assertIs(self.lua(s, "T:Recording()"), False)
        s.lua.execute(b"__wants['guide.change'] = true")                            # 无限工坊 subscribed
        self.assertIs(self.lua(s, "T:Recording()"), True)
        s.lua.execute(b"T:Push('menu', false, { open = true })")
        self.assertEqual(len(self.bus(s, "guide.change")), 1)
        s.lua.execute(b"__wants['guide.change'] = nil __tok = T:On('*', function() end)")
        s.lua.execute(b"T:Push('menu', { open = true }, false)")                    # recorded, not sent: nobody wants it
        self.assertEqual((len(self.bus(s, "guide.change")), self.lua(s, "T.changes.count")), (1, 2))
        # the read lease records, but says nothing of who hears the events: WoWBridge's Listening does (Kit:Carries)
        s.lua.execute(b"T:Off(__tok)")
        self.call(s, "guide.changes")
        self.assertEqual((self.lua(s, "T:Recording()"), self.lua(s, "T:Heard()")), (True, False))
        s.lua.execute(b"T:Lease(5)")                                                # an agent's watch still says yes
        self.assertIs(self.lua(s, "T:Heard()"), True)

    # ------------------------------------------------------------------------------------------------------------------
    # I6: epoch and from

    def test_epoch_across_a_reload(self):
        s = self.start()
        self.call(s, "guide.changes")
        s.lua.execute(b"for i = 1, 5 do T:Push('menu', false, { open = i }) end")
        old = self.call(s, "guide.changes", "{ since = 0 }")
        self.assertEqual((old["seq"], len(old["items"])), (5, 5))
        self.assertEqual(self.bus(s, "guide.change")[-1]["epoch"], old["epoch"])
        s2 = s.reload()
        s2.lua.execute(SETUP)
        s2.login()
        s2.run(1)
        self.addCleanup(lambda: self.assertEqual(s2.errors(), []))
        self.call(s2, "guide.changes")
        s2.lua.execute(b"T:Push('menu', false, { open = 1 }) T:Push('menu', { open = 1 }, false)")
        # the old reader's since is above the new seq: read from 0, reset
        got = self.call(s2, "guide.changes", f"{{ since = {old['seq']} }}")
        self.assertNotEqual(got["epoch"], old["epoch"])
        self.assertEqual((got["seq"], len(got["items"]), got.get("reset")), (2, 2, True))
        # since below the new seq, but the epoch given is the old one: read from 0 too
        got = self.call(s2, "guide.changes", f"{{ since = 1, epoch = {old['epoch']} }}")
        self.assertEqual((len(got["items"]), got.get("reset")), (2, True))
        got = self.call(s2, "guide.changes", f"{{ since = 1, epoch = {got['epoch']} }}")
        self.assertEqual((len(got["items"]), got.get("reset")), (1, None))
        # a wait's since from the old session counts as none
        got = self.call(s2, "guide.wait", f"{{ ['until'] = {{ menu = true }}, since = {old['seq']}, timeout = 1 }}")
        self.assertIn("wait", got)

    def test_guide_change_goes_out_without_from(self):
        emit = "__sent = __sent or {} __sent[#__sent + 1] = { topic = topic, data = data } return true"
        s = self.start(saved={"WoWBridge": bridge("0.10.0", online=True, emit=emit)})
        s.lua.execute(b"__online = true")
        self.call(s, "guide.changes")
        s.lua.execute(b"__heard = {} T:On('windows', function(item) __heard[#__heard + 1] = item end)")
        s.lua.execute(b"T:Push('windows', false, { name = 'MailFrame', state = { inbox = 3 } }, { name = 'MailFrame' })"
                      b"T:Push('windows', { name = 'MailFrame', state = { inbox = 3 } }, false, { name = 'MailFrame' })")
        sent = [e["data"] for e in py(s.g("__sent")) or [] if e["topic"] == "guide.change"]
        self.assertEqual([("from" in d, d["to"], d["name"]) for d in sent],
                         [(False, {"name": "MailFrame", "state": {"inbox": 3}}, "MailFrame"), (False, False, "MailFrame")])
        self.assertEqual(self.lua(s, "__heard[2].from"), {"name": "MailFrame", "state": {"inbox": 3}})   # T:On keeps it
        items = self.call(s, "guide.changes", "{ slots = { 'windows' } }")["items"]
        self.assertEqual(items[-1]["from"], {"name": "MailFrame", "state": {"inbox": 3}})                # and the stream

    # ------------------------------------------------------------------------------------------------------------------
    # the debugger, the watching, the marks

    def test_the_debugger_hears_only_while_it_shows(self):
        s = self.start()
        n = self.lua(s, "#T.changes.order")
        s.lua.execute(b"T:Listen() T:Push('menu', false, { open = true })")
        self.assertIsNone(s.g("WuxianKitStateDebugger"))                            # never opened: never built
        s.g("SlashCmdList")[b"WUXIANKIT"](b"sm")
        self.assertEqual(self.lua(s, "#T.changes.order"), n + 1)
        self.assertIs(self.lua(s, "T:Recording()"), True)
        s.g("SlashCmdList")[b"WUXIANKIT"](b"sm")                                    # closed: unsubscribed
        self.assertEqual(self.lua(s, "#T.changes.order"), n)
        s.g("SlashCmdList")[b"WUXIANKIT"](b"sm")                                    # and again on the next show
        self.assertEqual(self.lua(s, "#T.changes.order"), n + 1)
        s.g("SlashCmdList")[b"WUXIANKIT"](b"sm")

    def test_a_big_window_looked_through_over_frames(self):
        """the edit boxes of a window shown the first time are hooked a few hundred frames a frame, not all at once"""
        s = self.start(b"UIPanelWindows = { BigFrame = {} } BigFrame = CreateFrame('Frame', 'BigFrame', UIParent) BigFrame:Hide() "
                       b"for i = 1, 600 do CreateFrame('Button', nil, BigFrame) end "
                       b"BigBox = CreateFrame('EditBox', nil, BigFrame)")
        # (K4b: looked through as the window is read, i.e. while the UI is recorded, at the frame's end)
        s.lua.execute(b"T:Listen() BigFrame:Show()")
        s.frame()
        self.assertIsNone(self.lua(s, "BigBox.scripts.OnEditFocusGained"))         # not yet: 250 a frame
        s.run(0.2)
        self.assertIsNotNone(s.lua.eval(b"BigBox.scripts.OnEditFocusGained"))

    def test_a_watchers_error_is_told(self):
        s = self.start()
        s.lua.execute(b"__told = 0 T:Subscribe(function() error('a broken watcher') end) "
                      b"T:Subscribe(function() __told = __told + 1 end) T:Hold('test', true)")
        s.lua.execute(b"__menu = CreateFrame('Frame', nil, UIParent) "
                      b"Menu = { GetManager = function() return { GetOpenMenu = function() return __menu end } end }")
        s.run(1)
        errors = s.errors()
        self.assertTrue(errors and all("a broken watcher" in e for e in errors), errors)
        self.assertGreater(self.lua(s, "__told"), 0)                                # the next one still heard
        s.lua.execute(b"__errors = {} T:Hold('test', false)")

    def test_clicks_heard_cheaply(self):
        s = self.start()
        s.lua.execute(b"__a = CreateFrame('Button', 'ClickA', UIParent) __b = CreateFrame('Button', 'ClickB', UIParent) "
                      b"__c = CreateFrame('Button', 'ClickC', UIParent) "
                      b"__a:RegisterForClicks('LeftButtonUp', 'RightButtonUp') __b:RegisterForClicks('LeftButtonUp', 'RightButtonUp') "
                      b"__c:RegisterForClicks('<secret>x', 'LeftButtonUp')")
        for name, want in (("ClickA", ["LeftButtonUp", "RightButtonUp"]), ("ClickB", ["LeftButtonUp", "RightButtonUp"]),
                           ("ClickC", ["LeftButtonUp"])):
            self.assertEqual(self.lua(s, f"T:Node('{name}').clicks"), want, name)

    def test_a_mark_keeps_what_it_needs(self):
        s = self.start()
        s.lua.execute(b"T:Listen() T.state.windows = { { name = 'AuctionHouseFrame', state = { results = { count = 9 } } }, "
                      b"{ name = 'MailFrame', state = { inbox = 3 } } } "
                      b"T.state.tooltip = { lines = { '1', '2', '3', '4', '5', '6' } } "
                      b"__seq = T:Push('windows', false, T.state.windows[2], { name = 'MailFrame' }).seq")
        mark = self.lua(s, "T:Review('wrong', __seq)")
        self.assertEqual(mark["state"]["windows"], [{"name": "AuctionHouseFrame"}, {"name": "MailFrame", "state": {"inbox": 3}}])
        self.assertEqual(mark["state"]["tooltip"]["lines"], ["1", "2", "3", "4"])
        self.assertEqual(self.lua(s, "T.state.tooltip.lines[6]"), "6")              # the state itself untouched
        # many large marks: the oldest dropped to keep the saved variables small
        s.lua.execute(b"T.state.tooltip = false T.state.windows = {} "
                      b"for i = 1, 60 do T:Review('missed', nil, string.rep('x', 8000)) end")
        n = self.lua(s, "#T:Reviews()")
        self.assertTrue(20 < n < 40, n)


if __name__ == "__main__":
    unittest.main()
