"""界面树的转换记录 (Changes.lua of 界面指引) under Lua 5.1 in the mock client: the numbered stream (a ring that tells a late
reader how many it lost, subscribing and unsubscribing), the red and yellow messages, the player's mouse presses (the
frame pressed as a path, the place in game window pixels), what goes out as the event guide.change (input only while the
UI is watched, nothing with the guide off), waiting (holding now, holding later, a timeout, a red error first, any), the
capabilities guide.changes and guide.wait, and the source and the facet ui that apps hear and see.

The stream's own parts (the ring, subscribing, what goes out) are fed by hand (T:Push, T:Note). A wait is judged on the
tree (K4b: T:Wait is S:Wait): there the state is written as the probes would write it, into the ui branch (Put, Win)."""
import unittest

from kitmock import Session, lupa, py

# a registered panel with a named button and an unnamed edit box under its field Search; a frame the guide skips (its
# own note); the mouse (GetCursorPosition is in units of a screen 768 high, from the bottom left)
SETUP = rb"""
UIParent:SetSize(1024, 768)
UIPanelWindows = { TestPanel = {} }
function place(f, l, b, w, h) f.__rect = { l, b, w, h } return f end
TestPanel = place(CreateFrame("Frame", "TestPanel", UIParent), 100, 200, 400, 300)
TestPanel:EnableMouse(true)
place(CreateFrame("Button", "TestPanelOK", TestPanel), 120, 220, 80, 22):SetText("OK")
TestPanel.Search = place(CreateFrame("EditBox", nil, TestPanel), 120, 460, 200, 20)
Own = place(CreateFrame("Frame", nil, UIParent), 600, 600, 100, 50)
Own.Close = CreateFrame("Button", nil, Own)
__cx, __cy = 100, 700
function GetCursorPosition() return __cx, __cy end
T = WuxianKit.UITree
__events = {}
local function keep(topic, data) __events[#__events + 1] = { topic = topic, data = data } end
WuxianKit:On('*', function(topic, data) if topic ~= 'guide.change' then keep(topic, data) end end)
WuxianKit:On('guide.change', keep)  -- an addon on the bus listens ('*' wants nothing in particular: Kit:Wants)
__ended = {}
function Ended(r) __ended[#__ended + 1] = r end
-- the ui branch written as State.lua's probes write it: one batch (false: none); a window's cells (nil: closed)
function Put(map, by)
	for k, v in pairs(map) do if v == false then map[k] = __ns.State.NONE end end
	return T.ui:Patch(map, by or "test")
end
function Win(name, t)
	local m = {}
	for _, k in ipairs({ "open", "order", "tab", "esc", "interaction", "area" }) do
		m["window." .. name .. "." .. k] = t and t[k] or false
	end
	if t then m["window." .. name .. ".open"], m["window." .. name .. ".order"] = true, t.order or 1 end
	return Put(m)
end
function Last(slot) local items = T:Changes(0, { slot }).items return items[#items] end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Changes(unittest.TestCase):
    def start(self):
        s = Session(self)
        s.lua.execute(SETUP)
        s.lua.globals()[b"__ns"] = s.ns
        s.lua.execute(b"T:On('*', function() end)")         # an app hears ui:*: the stream records (test_guide_recording)
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def lua(self, s, code):
        return py(s.lua.eval(code.encode()))

    def call(self, s, cap, args="{}"):
        s.lua.execute(f"__answer = WuxianKit:Call({cap!r}, {args})".encode())
        return py(s.g("__answer"))

    def fails(self, s, code):
        ok, err = s.lua.eval(f"pcall(function() {code} end)".encode())
        self.assertFalse(ok, code)
        return err.decode()

    def events(self, s, topic):
        return [e["data"] for e in py(s.g("__events")) or [] if e["topic"] == topic]

    def items(self, s, since=0, slots="nil"):
        return self.lua(s, f"T:Changes({since}, {slots}).items")

    def ended(self, s):
        return py(s.g("__ended")) or []

    @staticmethod
    def bare(item):
        return {k: v for k, v in item.items() if k not in ("seq", "t")}

    # ------------------------------------------------------------------------------------------------------------------
    # the stream

    def test_the_ring_and_what_is_lost(self):
        s = self.start()
        base = self.lua(s, "T.seq")
        s.lua.execute(b"for i = 1, 510 do T:Push('menu', false, { open = true }) end T:Note('message', { level = 'info', text = 'hi' })")
        seq = self.lua(s, "T.seq")
        self.assertEqual(seq, base + 511)
        all_ = self.lua(s, "T:Changes(0)")
        self.assertEqual((all_["seq"], len(all_["items"])), (seq, 500))
        self.assertEqual(all_["lost"], seq - 500)                                   # all before the 500 kept
        self.assertEqual(all_["items"][0]["seq"], seq - 499)
        late = self.lua(s, f"T:Changes({seq - 3})")
        self.assertEqual(([i["seq"] for i in late["items"]], late.get("lost")), ([seq - 2, seq - 1, seq], None))
        only = self.lua(s, f"T:Changes({seq - 3}, {{ 'message' }})")["items"]
        self.assertEqual([self.bare(i) for i in only], [{"slot": "message", "level": "info", "text": "hi"}])
        self.assertEqual(self.lua(s, f"T:Changes({seq})")["items"], {})              # nothing new
        # a push: none is false; extra's fields go on it, not over its own
        item = self.lua(s, "T:Push('windows', nil, { name = 'TestPanel', esc = true }, { name = 'TestPanel', slot = 'x' })")
        self.assertEqual(self.bare(item), {"slot": "windows", "from": False, "to": {"name": "TestPanel", "esc": True},
                                           "name": "TestPanel"})

    def test_subscribing(self):
        s = self.start()
        s.lua.execute(b"""
            __heard = {}
            __a = T:On('message', function(item) __heard[#__heard + 1] = 'a:' .. item.slot end)
            __b = T:On('*', function(item) __heard[#__heard + 1] = 'b:' .. item.slot end)
            __c = T:On('menu', function(item) error('a broken subscriber') end)
            __d = T:On('menu', function(item)                          -- one that subscribes and unsubscribes as it hears
                __heard[#__heard + 1] = 'd:' .. item.slot
                T:Off(__d)
                T:On('menu', function() __heard[#__heard + 1] = 'e' end)
            end)
        """)
        s.lua.execute(b"T:Note('message', { level = 'info' }) T:Push('menu', false, { open = true })")
        self.assertEqual(self.lua(s, "__heard"), ["a:message", "b:message", "b:menu", "d:menu"])
        self.assertEqual(len(s.errors()), 1)                                        # told, the others still heard
        s.lua.execute(b"__errors = {} T:Off(__a) T:Off(__c) T:Note('message', { level = 'info' }) T:Push('menu', { open = true }, false)")
        self.assertEqual(self.lua(s, "__heard")[4:], ["b:message", "b:menu", "e"])

    # ------------------------------------------------------------------------------------------------------------------
    # what happens once

    def test_messages(self):
        s = self.start()
        s.fire("UI_ERROR_MESSAGE", 51, "|cffff2020You can't do that yet.|r")
        s.fire("UI_INFO_MESSAGE", 280, "Quest accepted:\nThe Defias")
        s.fire("UI_ERROR_MESSAGE", 3, "<secret>Not enough mana")
        got = [self.bare(i) for i in self.items(s, slots="{ 'message' }")]
        self.assertEqual(got, [{"slot": "message", "level": "error", "code": 51, "text": "You can't do that yet."},
                               {"slot": "message", "level": "info", "code": 280, "text": "Quest accepted: The Defias"},
                               {"slot": "message", "level": "error", "code": 3, "secret": True}])
        # each goes out as guide.change, watched or not
        self.assertEqual([e["slot"] for e in self.events(s, "guide.change") if e["slot"] == "message"], ["message"] * 3)
        # a red line put up with no event (the auction house's errors)
        s.lua.execute(b"UIErrorsFrame:AddExternalErrorMessage('|cffff2020Internal auction error|r')")
        self.assertEqual(self.bare(self.items(s, slots="{ 'message' }")[-1]),
                         {"slot": "message", "level": "error", "text": "Internal auction error"})
        # the auction house's lines the game writes into the chat itself: only those, once for all tabs
        n = len(self.items(s, slots="{ 'message' }"))
        s.lua.execute("ChatFrame1:AddMessage('已开始拍卖。') ChatFrame2:AddMessage('已开始拍卖。') "
                      "ChatFrame1:AddMessage('[综合] 某人：已开始拍卖。') "
                      "ChatFrame1:AddMessage('你赢得了对坏石头的竞标（1）')".encode())
        got = [self.bare(i) for i in self.items(s, slots="{ 'message' }")[n:]]
        self.assertEqual(got, [{"slot": "message", "level": "system", "code": "ERR_AUCTION_STARTED", "text": "已开始拍卖。"},
                               {"slot": "message", "level": "system", "code": "ERR_AUCTION_COMMODITY_WON_S",
                                "text": "你赢得了对坏石头的竞标（1）"}])
        # an item put into the bags from elsewhere (a letter's attachment): its id and count; looted items not read
        n = len(self.items(s, slots="{ 'message' }"))
        link = "|cffffffff|Hitem:14047::::::::60:::::|h[符文布]|h|r"
        s.fire("CHAT_MSG_LOOT", "你获得了物品：" + link + "x20")
        s.fire("CHAT_MSG_LOOT", "你获得了物品：" + link)
        s.fire("CHAT_MSG_LOOT", "你获得了战利品：" + link)
        got = [self.bare(i) for i in self.items(s, slots="{ 'message' }")[n:]]
        self.assertEqual(got, [
            {"slot": "message", "level": "system", "code": "LOOT_ITEM_PUSHED_SELF_MULTIPLE", "text": "你获得了物品：[符文布]x20",
             "itemID": 14047, "count": 20},
            {"slot": "message", "level": "system", "code": "LOOT_ITEM_PUSHED_SELF", "text": "你获得了物品：[符文布]",
             "itemID": 14047, "count": 1}])

    def test_mouse_presses(self):
        s = self.start()
        s.lua.execute(b"__foci = { TestPanel, TestPanelOK }")                      # the deepest is the one pressed
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        s.lua.execute(b"__foci = { TestPanel.Search } __cx, __cy = 0, 768")
        s.fire("GLOBAL_MOUSE_DOWN", "RightButton")
        # the guide's own frames are left out: the press is kept, without a path
        s.lua.execute(b"T:Skip(Own) __foci = { Own.Close }")
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        s.lua.execute(b"__foci = { TestPanel, Own.Close }")
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        # a screen twice as large: the place in its pixels
        s.lua.execute(b"__foci = {} GetPhysicalScreenSize = function() return 2048, 1536 end __cx, __cy = 100, 700")
        s.fire("GLOBAL_MOUSE_DOWN", "MiddleButton")
        got = [self.bare(i) for i in self.items(s, slots="{ 'input' }")]
        self.assertEqual(got, [
            {"slot": "input", "button": "LeftButton", "path": "TestPanelOK", "x": 100, "y": 68},
            {"slot": "input", "button": "RightButton", "path": "TestPanel.Search", "x": 0, "y": 0},
            {"slot": "input", "button": "LeftButton", "x": 0, "y": 0},
            {"slot": "input", "button": "LeftButton", "path": "TestPanel", "x": 0, "y": 0},
            {"slot": "input", "button": "MiddleButton", "x": 200, "y": 136}])

    def test_what_goes_out_as_events(self):
        s = self.start()
        n0 = len(self.events(s, "guide.change"))
        s.lua.execute(b"__foci = { TestPanelOK }")
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        s.lua.execute(b"T:Note('nodes', { window = 'TestPanel', added = 1, removed = 0, changed = 0 }) "
                      b"T:Push('cursor', false, { type = 'item', id = 2589 })")
        # not watched: the press and the nodes are kept, only the cursor goes out
        self.assertEqual([i["slot"] for i in self.items(s)][-3:], ["input", "nodes", "cursor"])
        self.assertEqual([e["slot"] for e in self.events(s, "guide.change")][n0:], ["cursor"])
        out = self.events(s, "guide.change")[-1]
        self.assertEqual(self.bare(out), {"slot": "cursor", "to": {"type": "item", "id": 2589},
                                          "epoch": self.lua(s, "T.epoch")})        # no from (I6); the UI session
        out["to"]["id"] = 0                                                         # a copy: the ring keeps its own
        self.assertEqual(self.items(s)[-1]["to"]["id"], 2589)
        # watched (an agent asked for a while): presses and nodes go out too
        self.call(s, "guide.tree", "{ watch = 30 }")
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        s.lua.execute(b"T:Note('nodes', { window = 'TestPanel', added = 0, removed = 1, changed = 0 })")
        self.assertEqual([e["slot"] for e in self.events(s, "guide.change")][-2:], ["input", "nodes"])
        # the guide off: no event, and no press kept (what other parts push is still kept)
        s.lua.execute(b"__ns.Disable(__ns.extensions.guide)")
        n, seq = len(self.events(s, "guide.change")), self.lua(s, "T.seq")
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        s.fire("UI_ERROR_MESSAGE", 51, "No")
        s.lua.execute(b"T:Push('menu', false, { open = true })")
        self.assertEqual(len(self.events(s, "guide.change")), n)
        self.assertEqual([i["slot"] for i in self.items(s, seq)], ["menu"])

    # ------------------------------------------------------------------------------------------------------------------
    # waiting

    def test_waiting_for_a_state(self):
        s = self.start()
        # holds now: fn at once, no item, nothing in the stream
        s.lua.execute(b"Put({ interaction = { type = 'Merchant', code = 5, unit = { name = 'Tharynn' } } })")
        seq = self.lua(s, "T.seq")
        s.lua.execute(b"__id, __now = T:Wait({ interaction = 'Merchant' }, 5, Ended)")
        self.assertEqual((self.lua(s, "__now"), self.ended(s)), (True, [{"ok": True, "id": self.lua(s, "__id"), "seq": seq}]))
        self.assertEqual(self.lua(s, "T.seq"), seq)
        for cond in ("{ interaction = true }", "{ interaction = 5 }", "{ soft = false }", "{ closed = 'MailFrame' }",
                     "{ menu = false, popup = false, focus = false, cursor = false }",
                     "{ any = { { popup = true }, { interaction = 'Merchant' } } }"):
            self.assertTrue(self.lua(s, f"select(2, T:Wait({cond}, 5))"), cond)
        for cond in ("{ interaction = 'Banker' }", "{ interaction = false }", "{ soft = true }", "{ window = 'MailFrame' }",
                     "{ message = 'error' }", "{ any = { { popup = true }, { menu = true } } }"):
            self.assertFalse(self.lua(s, f"select(2, T:Wait({cond}, 0.01, function() end))"), cond)
        s.run(0.1)
        # holds later: by the change that made it (State.lua may set the slot after it pushes: the push is enough)
        s.lua.execute(b"__ended = {} __id = T:Wait({ window = 'MailFrame', tab = 2 }, 5, Ended)")
        s.lua.execute(b"Win('MailFrame', { esc = true, tab = 1 })")
        self.assertEqual(self.ended(s), [])
        s.lua.execute(b"Put({ menu = { open = true } })")                           # another slot: still not
        s.lua.execute(b"Win('MailFrame', { esc = true, tab = 2 }) __item = Last('windows')")
        r = self.ended(s)
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["ok"], r[0]["id"], r[0]["item"]["seq"], r[0]["seq"]),
                         (True, self.lua(s, "__id"), self.lua(s, "__item.seq"), self.lua(s, "__item.seq")))
        # its end: a wait item in the stream right after, and the event guide.waited
        wait = self.items(s)[-1]
        self.assertEqual((wait["slot"], wait["id"], wait["ok"], wait["item"]["slot"], wait["seq"]),
                         ("wait", self.lua(s, "__id"), True, "windows", self.lua(s, "__item.seq") + 1))
        self.assertEqual(self.events(s, "guide.waited")[-1]["id"], self.lua(s, "__id"))
        # closed, and a slot in the state already set before the push
        s.lua.execute(b"__ended = {} T:Wait({ closed = 'MailFrame' }, 5, Ended) Win('MailFrame')")
        self.assertEqual(self.ended(s)[0]["ok"], True)
        # popup by its kind, any, a cursor type, the soft target by name
        s.lua.execute(b"__ended = {} "
                      b"T:Wait({ any = { { interaction = 'Banker' }, { popup = 'DELETE_ITEM' } } }, 5, Ended) "
                      b"T:Wait({ cursor = 'item' }, 5, Ended) T:Wait({ soft = 'Mailbox' }, 5, Ended) "
                      b"Put({ popup = { which = 'CONFIRM_BINDER' } }) Put({ popup = { which = 'DELETE_ITEM' } }) "
                      b"Put({ cursor = { type = 'spell', id = 1 } }) Put({ cursor = { type = 'item', id = 2 } }) "
                      b"Put({ soft = { name = 'Mailbox', kind = 'object' } })")
        self.assertEqual([(r["ok"], r["item"]["slot"], r["item"]["to"].get("which") or r["item"]["to"].get("type")
                           or r["item"]["to"]["name"]) for r in self.ended(s)],
                         [(True, "popup", "DELETE_ITEM"), (True, "cursor", "item"), (True, "soft", "Mailbox")])

    def test_a_wait_that_ends_otherwise(self):
        s = self.start()
        # a timeout
        s.lua.execute(b"__id = T:Wait({ interaction = 'Merchant' }, 3, Ended)")
        s.run(2.9)
        self.assertEqual(self.ended(s), [])
        s.run(0.2)
        r = self.ended(s)
        self.assertEqual((r[0]["ok"], r[0]["timeout"], r[0]["id"], "item" in r[0]), (False, True, self.lua(s, "__id"), False))
        self.assertEqual(self.bare(self.items(s)[-1]), {"slot": "wait", "id": self.lua(s, "__id"), "ok": False, "timeout": True})
        self.assertEqual(self.events(s, "guide.waited")[-1], r[0])
        # a red error message first: failed, with it; a yellow one does not end it
        s.lua.execute(b"__ended = {} __id = T:Wait({ interaction = 'Merchant' }, 5, Ended) "
                      b"__calm = T:Wait({ interaction = 'Merchant', errors = false }, 5, Ended) "
                      b"__want = T:Wait({ message = 'error' }, 5, Ended) __any = T:Wait({ message = true }, 5, Ended)")
        s.fire("UI_INFO_MESSAGE", 280, "Quest accepted")
        self.assertEqual([(r["id"], r["ok"]) for r in self.ended(s)], [(self.lua(s, "__any"), True)])
        s.fire("UI_ERROR_MESSAGE", 51, "You are too far away.")
        r = {x["id"]: x for x in self.ended(s)}
        self.assertEqual((r[self.lua(s, "__id")]["ok"], r[self.lua(s, "__id")]["item"]["text"]), (False, "You are too far away."))
        self.assertEqual((r[self.lua(s, "__want")]["ok"], r[self.lua(s, "__want")]["item"]["level"]), (True, "error"))
        self.assertNotIn(self.lua(s, "__calm"), r)                                  # errors = false: it goes on
        s.lua.execute(b"Put({ interaction = { type = 'Merchant', code = 5 } })")
        self.assertEqual(self.ended(s)[-1]["id"], self.lua(s, "__calm"))
        s.run(6)                                                                   # an ended wait times out no more
        self.assertEqual(len(self.ended(s)), 4)
        # a broken fn is told, and the wait still ends
        s.lua.execute(b"T:Wait({ menu = true }, 5, function() error('broken') end) Put({ menu = { open = true } })")
        self.assertEqual(self.items(s)[-1]["slot"], "wait")
        self.assertEqual(len(s.errors()), 1)
        s.lua.execute(b"__errors = {}")
        # what is no condition
        for cond, why in (("{}", "needs at least one"), ("{ errors = false }", "needs at least one"),
                          ("{ bogus = 1 }", "no condition bogus"), ("{ tab = 2 }", "tab goes with window"),
                          ("{ message = 'warn' }", "message is"), ("{ any = {} }", "any is a list"),
                          ("{ any = { { nope = true } } }", "no condition nope"), ("'Merchant'", "a condition is a table"),
                          ("{ { menu = true } }", "not a list")):
            self.assertIn(why, self.fails(s, f"T:Wait({cond}, 1)"), cond)

    # ------------------------------------------------------------------------------------------------------------------
    # the capabilities, the source and the facet

    def test_the_capabilities(self):
        s = self.start()
        seq = self.lua(s, "T.seq")
        s.fire("UI_ERROR_MESSAGE", 51, "No")
        s.lua.execute(b"T:Push('menu', false, { open = true })")
        got = self.call(s, "guide.changes", f"{{ since = {seq} }}")
        self.assertEqual((got["seq"], [i["slot"] for i in got["items"]]), (seq + 2, ["message", "menu"]))
        got = self.call(s, "guide.changes", f"{{ since = {seq}, slots = {{ 'menu' }} }}")
        self.assertEqual([i["slot"] for i in got["items"]], ["menu"])
        got["items"][0]["to"]["open"] = "x"                                         # a copy
        self.assertEqual(self.items(s)[-1]["to"]["open"], True)
        self.assertIn("no slot nope", self.fails(s, "WuxianKit:Call('guide.changes', { slots = { 'nope' } })"))
        # wait: holding now answers at once
        s.lua.execute(b"Put({ menu = { open = true } })")
        self.assertEqual(self.call(s, "guide.wait", "{ ['until'] = { menu = true } }"), {"ok": True, "seq": seq + 3})
        # else a wait id; the end comes as guide.waited
        got = self.call(s, "guide.wait", "{ ['until'] = { interaction = 'Merchant' }, timeout = 30 }")
        self.assertEqual(sorted(got), ["seq", "wait"])
        s.lua.execute(b"Put({ interaction = { type = 'Merchant', code = 5 } })")
        waited = self.events(s, "guide.waited")[-1]
        self.assertEqual((waited["ok"], waited["id"], waited["item"]["to"]["type"]), (True, got["wait"], "Merchant"))
        # the timeout: 10 by default, at most 120
        got = self.call(s, "guide.wait", "{ ['until'] = { popup = true } }")
        s.run(9.9)
        self.assertNotEqual(self.events(s, "guide.waited")[-1]["id"], got["wait"])
        s.run(0.2)
        self.assertEqual((self.events(s, "guide.waited")[-1]["id"], self.events(s, "guide.waited")[-1]["timeout"]),
                         (got["wait"], True))
        got = self.call(s, "guide.wait", "{ ['until'] = { popup = true }, timeout = 500 }")
        s.run(120.1)
        self.assertEqual(self.events(s, "guide.waited")[-1]["id"], got["wait"])
        self.assertIn("no condition bogus", self.fails(s, "WuxianKit:Call('guide.wait', { ['until'] = { bogus = 1 } })"))
        # hover is read only while watched: not watching, asking for it is an error (also inside any)
        for cond in ("{ hover = true }", "{ any = { { menu = true }, { hover = 'X' } } }"):
            self.assertIn("only while the UI is watched", self.fails(s, f"WuxianKit:Call('guide.wait', {{ ['until'] = {cond} }})"))
        s.lua.execute(b"T.watch.on = true")
        self.assertIn("wait", self.call(s, "guide.wait", "{ ['until'] = { hover = true }, timeout = 1 }"))
        s.lua.execute(b"T.watch.on = false")
        self.assertIn("until is missing", self.fails(s, "WuxianKit:Call('guide.wait', {})"))
        # since: what came after that seq counts (the agent clicked first, then asked to wait)
        before = self.lua(s, "T.seq")
        s.fire("UI_ERROR_MESSAGE", 51, "Not enough money")
        got = self.call(s, "guide.wait", f"{{ ['until'] = {{ popup = true }}, since = {before} }}")
        self.assertEqual((got["ok"], got["item"]["text"]), (False, "Not enough money"))
        got = self.call(s, "guide.wait", f"{{ ['until'] = {{ message = 'error' }}, since = {before} }}")
        self.assertEqual((got["ok"], got["item"]["slot"]), (True, "message"))
        got = self.call(s, "guide.wait", f"{{ ['until'] = {{ popup = true, errors = false }}, since = {before} }}")
        self.assertEqual(sorted(got), ["seq", "wait"])
        # without since, the earlier error does not count
        self.assertEqual(sorted(self.call(s, "guide.wait", "{ ['until'] = { popup = true } }")), ["seq", "wait"])
        # since, with a state met and gone again before the wait: it counts, as that change left the state
        before = self.lua(s, "T.seq")
        s.lua.execute(b"Put({ popup = { which = 'CONFIRM_BINDER' } }) Put({ popup = false })")
        got = self.call(s, "guide.wait", f"{{ ['until'] = {{ popup = 'CONFIRM_BINDER' }}, since = {before} }}")
        self.assertEqual((got["ok"], got["item"]["slot"], got["item"]["to"]), (True, "popup", {"which": "CONFIRM_BINDER"}))
        got = self.call(s, "guide.wait", f"{{ ['until'] = {{ popup = 'DELETE_ITEM' }}, since = {before} }}")
        self.assertEqual(sorted(got), ["seq", "wait"])
        # held already at since, gone by now: met, with no item (none of the changes after since made it so)
        s.lua.execute(b"Put({ menu = false, popup = { which = 'CONFIRM_BINDER' } })")
        before = self.lua(s, "T.seq")
        s.lua.execute(b"Put({ menu = { open = true } }) Put({ popup = false })")
        got = self.call(s, "guide.wait", f"{{ ['until'] = {{ popup = 'CONFIRM_BINDER' }}, since = {before} }}")
        self.assertEqual((got["ok"], "item" in got), (True, False))
        s.lua.execute(b"Put({ menu = false })")
        # a change after since made it hold and it holds still: item is that change (the state now is not asked first)
        before = self.lua(s, "T.seq")
        s.lua.execute(b"Put({ menu = { open = true } })")
        got = self.call(s, "guide.wait", f"{{ ['until'] = {{ menu = true }}, since = {before} }}")
        self.assertEqual((got["ok"], got["item"]["slot"], got["item"]["seq"]), (True, "menu", before + 1))
        # without since it holds now: at once, no item
        self.assertEqual(sorted(self.call(s, "guide.wait", "{ ['until'] = { menu = true } }")), ["ok", "seq"])
        s.lua.execute(b"Put({ menu = false })")
        # a unit's tooltip by its id
        s.lua.execute(b"Put({ tooltip = { kind = 'Unit', unit = { kind = 'npc', id = 251965 }, lines = { 'x' } } })")
        self.assertIs(self.call(s, "guide.wait", "{ ['until'] = { tooltip = 251965 } }")["ok"], True)
        self.assertEqual(sorted(self.call(s, "guide.wait", "{ ['until'] = { tooltip = 7 }, timeout = 1 }")), ["seq", "wait"])
        s.lua.execute(b"Put({ tooltip = false })")
        # a since below 0 reads as 0: nothing said lost that was not
        self.assertEqual(self.call(s, "guide.changes", "{ since = -5 }").get("lost"),
                         self.call(s, "guide.changes", "{ since = 0 }").get("lost"))
        # a system line asked for by its level
        before = self.lua(s, "T.seq")
        s.lua.execute(b"T.ui:Note('message', { level = 'info', text = 'hi' }, 'test') "
                      b"T.ui:Note('message', { level = 'system', code = 'ERR_AUCTION_STARTED', text = 'x' }, 'test')")
        got = self.call(s, "guide.wait", f"{{ ['until'] = {{ message = 'system' }}, since = {before} }}")
        self.assertEqual((got["ok"], got["item"]["level"]), (True, "system"))

    def test_waits_under_way(self):
        s = self.start()
        self.assertEqual(self.lua(s, "T:Waits()"), {})
        s.lua.execute(b"__since = T.seq __w1 = T:Wait({ popup = true }, 30, nil, __since) __w2 = T:Wait({ menu = true }, 5)")
        s.run(2)
        waits = self.lua(s, "T:Waits()")
        self.assertEqual([(w["id"], w["cond"], w.get("since"), w["timeout"]) for w in waits],
                         [(self.lua(s, "__w1"), {"popup": True}, self.lua(s, "__since"), 30), (self.lua(s, "__w2"), {"menu": True}, None, 5)])
        self.assertTrue(all(w["waited"] >= 1 for w in waits))
        answer = self.call(s, "guide.waits")
        self.assertEqual([w["id"] for w in answer["waits"]], [w["id"] for w in waits])
        s.lua.execute(b"Put({ menu = { open = true } })")
        self.assertEqual([w["cond"] for w in self.lua(s, "T:Waits()")], [{"popup": True}])
        s.run(40)                                                                    # timed out: gone
        self.assertEqual(self.lua(s, "T:Waits()"), {})

    def test_reviews(self):
        s = self.start()
        self.assertEqual(self.call(s, "guide.reviews"), {"count": 0, "reviews": {}})
        s.lua.execute(b"T.state.menu = { open = true } __seq = T:Push('menu', false, { open = true }).seq")
        seq = self.lua(s, "__seq")
        mark = self.lua(s, f"T:Review('unwanted', {seq}, 'opened by itself')")
        self.assertEqual((mark["kind"], mark["seq"], mark["note"]), ("unwanted", seq, "opened by itself"))
        self.assertEqual(self.bare(mark["item"]), {"slot": "menu", "from": False, "to": {"open": True}})
        self.assertEqual(mark["state"]["menu"], {"open": True})
        missed = self.lua(s, "T:Review('missed')")
        self.assertNotIn("item", missed)
        self.assertEqual(missed["seq"], self.lua(s, "T.seq"))
        self.assertIn("kind is", self.fails(s, "T:Review('nope', 1)"))
        got = self.call(s, "guide.reviews")
        self.assertEqual((got["count"], [r["kind"] for r in got["reviews"]]), (2, ["unwanted", "missed"]))
        s.lua.execute(b"for i = 1, 210 do T:Review('late') end")                    # the oldest dropped
        self.assertEqual(self.lua(s, "#T:Reviews()"), 200)
        s.lua.execute(b"T:ClearReviews()")
        self.assertEqual(self.call(s, "guide.reviews")["count"], 0)

    def test_the_source_and_the_facet(self):
        s = self.start()
        m = py(s.lua.eval(b"WuxianKit:Manifest()"))
        guide = next(e for e in m["extensions"] if e["id"] == "guide")
        self.assertIn("ui", [x["name"] for x in guide["sources"]])
        self.assertIn("ui", [x["name"] for x in guide["facets"]])
        self.assertTrue({"guide.change", "guide.waited"} <= {e["topic"] for e in guide["events"]})
        self.assertTrue({"guide.changes", "guide.wait"} <= {c["id"] for c in guide["capabilities"]})
        source = next(x for x in guide["sources"] if x["name"] == "ui")
        self.assertEqual(source["values"][:4], ["*", "soft", "interaction", "windows"])
        # an app hears ui:<slot>: each item a new table
        s.lua.execute(b"""
            local src = __ns.sources.ui
            __check = { src.spec.check('message'), src.spec.check('*'), src.spec.check('nope') }
            __covers = { src.spec.covers('*', 'message'), src.spec.covers('message', '*') }
            __heard = {}
            __tok = src.spec.on(src.ext, 'message', function(item) item.id = 99 __heard[#__heard + 1] = item end)
        """)
        self.assertEqual(self.lua(s, "__check"), {3: "a ui source is a slot (soft, interaction, windows, menu, popup, "
                                                     "focus, cursor, hover, tooltip, message, input, nodes, wait) or *"})
        self.assertEqual(self.lua(s, "__covers"), [True, False])
        s.fire("UI_ERROR_MESSAGE", 51, "No")
        s.lua.execute(b"T:Push('menu', false, { open = true })")
        heard = self.lua(s, "__heard")
        self.assertEqual([(h["slot"], h["text"], h["id"]) for h in heard], [("message", "No", 99)])
        self.assertNotIn("id", self.items(s)[-2])                                    # the app wrote on its own copy
        s.lua.execute(b"local src = __ns.sources.ui src.spec.off(src.ext, __tok)")
        s.fire("UI_ERROR_MESSAGE", 51, "No")
        self.assertEqual(len(self.lua(s, "__heard")), 1)
        # an app sees ui: T:State() now
        s.lua.execute(b"T.state.interaction = { type = 'Merchant', code = 5 }")
        state = self.lua(s, "__ns.facets.ui.spec.read(__ns.facets.ui.ext)")
        self.assertEqual((state["seq"], state["interaction"], state["menu"]),
                         (self.lua(s, "T.seq"), {"type": "Merchant", "code": 5}, False))


if __name__ == "__main__":
    unittest.main()
