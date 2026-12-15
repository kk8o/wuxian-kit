"""界面指引的收信与买卖两台机器 (FeedMail.lua: guide.take; FeedMerchant.lua: guide.deal) under Lua 5.1
in the mock client: the branch sm.guide.take / sm.guide.deal - the batch that starts a run (by the hook's name, its
pub), the batch that ends it (end: reason, detail, result); a take preempted (done partial, or failed preempted); a red
line (failed refused, its text); a sale heard only on the buy-back tab (begun and done at once); the window closed
(cancelled, forgotten by guide.state); a hot reload (the run under way replaced, n counts on, the hooks not made twice).
What guide.state and guide.changes show of the two is test_guide_adapters.py's and the recordings' (test_state_golden.py)."""
import unittest

import kitmock
from kitmock import KIT_DIR, Session, lupa, py

SETUP = rb"""
UIParent:SetSize(1024, 768)
function place(f, l, b, w, h) f.__rect = { l, b, w, h } return f end
UIPanelWindows = { MailFrame = { area = "left" }, MerchantFrame = { area = "left" } }
-- the mailbox: two letters, one of two stacks and 50 silver, one of a stack
local mf = place(CreateFrame("Frame", "MailFrame", UIParent), 40, 140, 380, 520)
mf:EnableMouse(true)
mf:Hide()
InboxFrame = CreateFrame("Frame", "InboxFrame", mf)
InboxFrame.pageNum = 1
OpenMailFrame = place(CreateFrame("Frame", "OpenMailFrame", UIParent), 430, 140, 380, 520)
OpenMailFrame:Hide()
OpenMailFrame.Update = function() end
__mail = { { money = 5000, items = { { 14047, 20 }, { 2589, 5 } } }, { money = 0, items = { { 4306, 10 } } } }
function GetInboxNumItems() return #__mail, #__mail end
function GetInboxHeaderInfo(i)
	local m = __mail[i]
	if not m then return end
	local n = 0
	for _ in pairs(m.items) do n = n + 1 end
	return nil, nil, "Karus", "Letter " .. i, m.money, 0, 3, n, true
end
function GetInboxItem(i, a)
	local m = __mail[i]
	local it = m and m.items[a]
	if it then return "Item " .. it[1], it[1], nil, it[2] end
end
function TakeInboxItem(i, a) end
function TakeInboxMoney(i) end
function AutoLootMailItem(i) end
-- the merchant: the buy-back tab (__back: { itemID, count, price } per line)
local vf = place(CreateFrame("Frame", "MerchantFrame", UIParent), 40, 140, 380, 520)
vf:EnableMouse(true)
vf:Hide()
vf.selectedTab = 1
__back = {}
function GetNumBuybackItems() return #__back end
function GetBuybackItemInfo(i) local b = __back[i] if b then return "Item " .. b[1], nil, b[3], b[2] end end
C_MerchantFrame = { GetBuybackItemID = function(i) return __back[i] and __back[i][1] end }
function BuybackItem(i) end
C_Container.UseContainerItem = function(bag, slot) end
local info = C_Item.GetItemInfo
C_Item.GetItemInfo = function(id) if id == 2589 then return "Linen Cloth", nil, 1, 5, 1, "", "", 200, "", nil, 13 end return info(id) end
"""

# the records of a machine's branch since a seq, as batches in order: { by, cells = { sub-path = value } } (a cell
# that went: "<gone>"). A run's end is a batch of its own, by done or fail (m:Done / m:Fail are events of their own)
HELPERS = rb"""
local ns = ...
S = ns.State
__sm = S:On("sm.guide", function() end)                -- (the branch recorded: someone hears it)
function __batches(name, since)
	local prefix = "sm.guide." .. name
	local r = S:Changes(since or 0, { prefix })
	local out, at = {}, {}
	for _, rec in ipairs(r.items or {}) do
		local id = rec.batch or rec.seq
		local b = at[id]
		if not b then
			b = { by = rec.by, cells = {} }
			out[#out + 1] = b
			at[id] = b
		end
		local key = rec.path:sub(#prefix + 2)
		if rec.gone or rec.to == nil then b.cells[key] = "<gone>" else b.cells[key] = rec.to end
	end
	return out
end
function __seq() return S:Changes(0, { "sm.guide" }).seq end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class FeedMachines(unittest.TestCase):
    def start(self, window):
        s = Session(self)
        s.lua.execute(SETUP)
        s.login()
        s.run(1)
        s.lua.execute(HELPERS, s.ns)
        s.lua.execute(b"__sub = WuxianKit.UITree:On('*', function() end)")     # (the guide's stream records)
        if window == "MailFrame":
            s.fire("ADDON_LOADED", "Blizzard_MailFrame")
            s.fire("MAIL_SHOW")
            s.lua.execute(b"MailFrame:Show() InboxFrame.openMailID = 1 OpenMailFrame:Show()")
        else:
            s.fire("ADDON_LOADED", "Blizzard_MerchantFrame")
            s.fire("MERCHANT_SHOW")
            s.lua.execute(b"MerchantFrame:Show()")
        s.run(0.05)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def seq(self, s):
        return self.get(s, "__seq()")

    def batches(self, s, name, since):
        return self.get(s, f"__batches({name!r}, {since})") or []

    @staticmethod
    def ends(got):
        """the batches that end a run: (by, end)"""
        return [(b["by"], b["cells"]["end"]) for b in got if isinstance(b["cells"].get("end"), dict)]

    def sm(self, s, name):
        return self.get(s, f"(S:Snapshot('sm.guide.{name}'))")

    def state(self, s, window):
        ws = self.get(s, "WuxianKit:Call('guide.state', {})")["windows"]
        return next(w for w in ws if w["name"] == window).get("state") or {}

    def last(self, s, window):
        """the window's last change: (by, its state)"""
        items = self.get(s, "WuxianKit.UITree:Changes(0, { 'windows' }).items") or []
        mine = [i for i in items if (i.get("to") or {}).get("name") == window]
        return mine[-1]["by"], (mine[-1]["to"].get("state") or {})

    # ------------------------------------------------------------------------------------------------ guide.take

    def test_a_take_starts_and_ends(self):
        s = self.start("MailFrame")
        since = self.seq(s)
        self.do(s, "TakeInboxItem(1, 1)")
        s.run(0.05)
        first = self.batches(s, "take", since)
        # the batch that starts it: by the hook, the run, its state, what the hook knew published (the inbox: m.data)
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["by"], "TakeInboxItem")
        cells = first[0]["cells"]
        self.assertEqual({k: cells[k] for k in ("run", "phase", "state")}, {"run": 1, "phase": "running", "state": "taking"})
        self.assertEqual({k[4:]: v for k, v in cells.items() if k.startswith("pub.")},
                         {"mail": 1, "slot": 1, "itemID": 14047, "count": 20})
        self.assertNotIn("end", {k for k, v in cells.items() if v != "<gone>"})
        # a read that finds nothing gone: no batch
        since = self.seq(s)
        self.do(s, "OpenMailFrame:Update()")
        s.run(0.05)
        self.assertEqual(self.batches(s, "take", since), [])
        # the slot emptied, the server's answer read: the batch that ends it, by the machine's event (the window's own
        # change is by the game's event)
        self.do(s, "__mail[1].items[1] = nil")
        s.fire("MAIL_SUCCESS")
        got = self.batches(s, "take", since)
        self.assertEqual(self.ends(got), [("done", {"reason": "done"})])
        self.assertEqual(got[-1]["cells"].get("phase"), "done")
        self.assertEqual(self.last(s, "MailFrame")[0], "MAIL_SUCCESS")
        self.assertEqual(self.sm(s, "take")["end"], {"reason": "done"})
        # the next run: the pub of the one before goes with its first batch
        since = self.seq(s)
        self.do(s, "TakeInboxMoney(1)")
        s.run(0.05)
        cells = self.batches(s, "take", since)[0]["cells"]
        self.assertEqual((cells["run"], cells["pub.money"], cells["pub.slot"], cells["pub.itemID"], cells["end"]),
                         (2, 5000, "<gone>", "<gone>", "<gone>"))
        self.assertEqual(self.sm(s, "take")["pub"], {"mail": 1, "money": 5000})

    def test_a_take_preempted(self):
        s = self.start("MailFrame")
        # a whole letter shift-clicked, one of its two items gone, then shift-clicked again: done, partial
        self.do(s, "AutoLootMailItem(1)")
        s.run(0.05)
        self.do(s, "__mail[1].items[1] = nil")
        since = self.seq(s)
        self.do(s, "AutoLootMailItem(1)")
        s.run(0.05)
        got = self.batches(s, "take", since)
        self.assertEqual([b["by"] for b in got], ["done", "AutoLootMailItem"])          # (the end: an event of its own)
        self.assertEqual(self.ends(got), [("done", {"reason": "done", "result": {"partial": True}})])
        self.assertEqual(got[1]["cells"]["run"], 2)
        # nothing of it gone, another asked for: stopped (failed, reason preempted)
        since = self.seq(s)
        self.do(s, "TakeInboxItem(1, 2)")
        s.run(0.05)
        got = self.batches(s, "take", since)
        self.assertEqual(self.ends(got), [("fail", {"reason": "preempted"})])
        self.assertEqual(got[0]["cells"]["phase"], "failed")
        # gone by now, though nothing read it: done
        self.do(s, "__mail[1].items[2] = nil")
        since = self.seq(s)
        self.do(s, "TakeInboxMoney(1)")
        s.run(0.05)
        self.assertEqual(self.ends(self.batches(s, "take", since)), [("done", {"reason": "done"})])
        # the window: each end its own change, the hook's by
        items = self.get(s, "WuxianKit.UITree:Changes(0, { 'windows' }).items")
        takes = [(i["by"], (i["to"].get("state") or {}).get("take")) for i in items if i["to"].get("name") == "MailFrame"]
        self.assertEqual([(by, t["n"], t["phase"]) for by, t in takes if t][-5:],
                         [("AutoLootMailItem", 2, "taking"), ("TakeInboxItem", 2, "stopped"),
                          ("TakeInboxItem", 3, "taking"), ("TakeInboxMoney", 3, "done"),
                          ("TakeInboxMoney", 4, "taking")])

    def test_a_take_refused(self):
        s = self.start("MailFrame")
        self.do(s, "AutoLootMailItem(1)")
        s.run(0.05)
        since = self.seq(s)
        s.fire("UI_ERROR_MESSAGE", 51, "Inventory is full.")
        got = self.batches(s, "take", since)
        # the red line's event publishes its text, the end comes after (an event of its own)
        self.assertEqual([b["by"] for b in got], ["refused", "fail"])
        self.assertEqual(got[0]["cells"], {"pub.reason": "Inventory is full."})
        self.assertEqual(self.ends(got), [("fail", {"reason": "refused", "detail": "Inventory is full."})])
        self.assertEqual(self.last(s, "MailFrame"), ("UI_ERROR_MESSAGE", self.state(s, "MailFrame")))
        self.assertEqual(self.state(s, "MailFrame")["take"]["phase"], "failed")
        # once it ended a red line is nothing of it; nor is one with no take under way
        since = self.seq(s)
        s.fire("UI_ERROR_MESSAGE", 51, "Again.")
        s.frame()
        self.assertEqual(self.batches(s, "take", since), [])

    def test_the_mailbox_closed(self):
        s = self.start("MailFrame")
        self.do(s, "TakeInboxItem(1, 1)")
        s.run(0.05)
        s.fire("MAIL_CLOSED")
        self.assertEqual(self.sm(s, "take")["end"], {"reason": "cancelled", "detail": "closed"})
        self.assertEqual(self.last(s, "MailFrame")[0], "MAIL_CLOSED")
        self.assertNotIn("take", self.state(s, "MailFrame"))                        # forgotten
        # a take that ended before is forgotten too; the next counts on
        s.fire("MAIL_SHOW")
        self.do(s, "TakeInboxMoney(1) __mail[1].money = 0")
        s.fire("MAIL_SUCCESS")
        self.assertEqual(self.state(s, "MailFrame")["take"]["n"], 2)
        s.fire("MAIL_CLOSED")
        self.assertNotIn("take", self.state(s, "MailFrame"))
        self.assertEqual(self.sm(s, "take")["end"], {"reason": "done"})              # (sm keeps the last run)

    def changes(self, s, window):
        items = self.get(s, "WuxianKit.UITree:Changes(0, { 'windows' }).items") or []
        return [i for i in items if (i.get("to") or {}).get("name") == window]

    def closed_twice(self, s, window, name, events):
        """the close events as the game sends them (12-15: each twice in one frame): one end of the run under way,
        one change of the window; then again with no run under way: nothing at all"""
        since, n = self.seq(s), len(self.changes(s, window))
        for e in events:
            s.fire(*e)
        got = self.batches(s, name, since)
        self.assertEqual([end for _, end in self.ends(got)], [{"reason": "cancelled", "detail": "closed"}])
        self.assertEqual(len(got), 1)
        self.assertNotIn(name, self.state(s, window))
        self.assertEqual(len(self.changes(s, window)), n + 1)
        s.frame()
        since, n = self.seq(s), len(self.changes(s, window))
        for e in events:
            s.fire(*e)
        s.frame()
        self.assertEqual((self.batches(s, name, since), len(self.changes(s, window))), ([], n))

    def test_the_mailbox_closed_twice(self):
        """walking away from the mailbox (12-15, in the game): the interaction's hide twice, then one of type 0"""
        s = self.start("MailFrame")
        self.do(s, "TakeInboxItem(1, 1)")
        s.run(0.05)
        self.assertEqual(self.sm(s, "take")["phase"], "running")
        hide = "PLAYER_INTERACTION_MANAGER_FRAME_HIDE"
        self.closed_twice(s, "MailFrame", "take", [(hide, 17), (hide, 17), (hide, 0), ("MAIL_CLOSED",), ("MAIL_CLOSED",)])

    def test_the_merchant_closed_twice(self):
        s = self.start("MerchantFrame")
        self.do(s, "BuybackItem(1)")
        s.run(0.05)
        self.assertEqual(self.sm(s, "deal")["phase"], "running")
        hide = "PLAYER_INTERACTION_MANAGER_FRAME_HIDE"
        self.closed_twice(s, "MerchantFrame", "deal", [("MERCHANT_CLOSED",), ("MERCHANT_CLOSED",), (hide, 5), (hide, 5),
                                                         (hide, 0)])

    # ------------------------------------------------------------------------------------------------ guide.deal

    def test_a_sale_and_a_buy_back(self):
        s = self.start("MerchantFrame")
        since = self.seq(s)
        self.do(s, "C_Container.UseContainerItem(0, 3)")
        s.run(0.05)
        got = self.batches(s, "deal", since)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["by"], "UseContainerItem")
        cells = got[0]["cells"]
        self.assertEqual((cells["run"], cells["state"]), (1, "selling"))
        self.assertEqual({k[4:]: v for k, v in cells.items() if k.startswith("pub.") and v != "<gone>"},
                         {"kind": "sell", "bag": 0, "slot": 3, "itemID": 2589, "count": 8, "price": 104})
        # the tab one longer: done; its price the tab's
        since = self.seq(s)
        self.do(s, "__back[1] = { 2589, 8, 110 }")
        s.fire("MERCHANT_UPDATE")
        got = self.batches(s, "deal", since)
        self.assertEqual([(b["by"], b["cells"]) for b in got[:1]], [("look", {"pub.price": 110})])
        self.assertEqual(self.ends(got), [("done", {"reason": "done"})])
        self.assertEqual(self.state(s, "MerchantFrame")["deal"]["price"], 110)
        # a buy-back: it starts in selling and goes on to buying before the hook returns, a batch of its own (here the
        # start batch writes no state: selling was the cell's value already)
        since = self.seq(s)
        self.do(s, "MerchantFrame.selectedTab = 2 BuybackItem(1)")
        got = self.batches(s, "deal", since)
        self.assertEqual([b["by"] for b in got], ["BuybackItem", "buy"])
        self.assertEqual((got[0]["cells"]["run"], got[0]["cells"]["pub.kind"], got[0]["cells"]["pub.index"]),
                         (2, "buyback", 1))
        self.assertEqual(got[1]["cells"], {"state": "buying"})
        s.run(0.05)
        self.assertEqual(self.last(s, "MerchantFrame"),
                         ("BuybackItem", {"buyback": 1, "deal": {"n": 2, "kind": "buyback", "index": 1, "itemID": 2589,
                                                                 "count": 8, "price": 110, "phase": "buying"}}))
        # its line gone: done
        self.do(s, "table.remove(__back, 1)")
        s.fire("MERCHANT_UPDATE")
        self.assertEqual((self.sm(s, "deal")["end"], self.sm(s, "deal")["phase"]), ({"reason": "done"}, "done"))

    def test_a_sale_heard_only_on_the_tab(self):
        s = self.start("MerchantFrame")
        since = self.seq(s)
        self.do(s, "__back[1] = { 7166, 1, 25 }")
        s.fire("MERCHANT_UPDATE")
        got = self.batches(s, "deal", since)
        # begun and done at once: the start batch, then the end (another batch), both by MERCHANT_UPDATE's run
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0]["by"], "MERCHANT_UPDATE")
        self.assertEqual(got[0]["cells"]["run"], 1)
        self.assertEqual(self.ends(got), [("done", {"reason": "done"})])
        self.assertEqual(self.last(s, "MerchantFrame"),
                         ("MERCHANT_UPDATE", {"buyback": 1, "deal": {"n": 1, "kind": "sell", "itemID": 7166, "count": 1,
                                                                     "price": 25, "phase": "done", "ended": True}}))
        self.assertNotIn("seen", self.sm(s, "deal")["pub"])                      # (m.data only)
        # the same tab again: nothing; a deal that ended on a read before its MERCHANT_UPDATE is no second sale
        since = self.seq(s)
        s.fire("MERCHANT_UPDATE")
        self.assertEqual(self.batches(s, "deal", since), [])
        self.do(s, "C_Container.UseContainerItem(0, 2)")
        s.run(0.05)
        self.do(s, "__back[2] = { 2589, 12, 156 }")
        self.get(s, "WuxianKit:Call('guide.state', {})")                         # (a read: it looks, the sale done)
        self.assertEqual(self.sm(s, "deal")["end"], {"reason": "done"})
        since = self.seq(s)
        s.fire("MERCHANT_UPDATE")
        self.assertEqual(self.batches(s, "deal", since), [])
        self.assertEqual(self.sm(s, "deal")["run"], 2)

    def test_a_deal_refused_and_preempted(self):
        s = self.start("MerchantFrame")
        self.do(s, "__back[1] = { 2589, 8, 104 }")
        s.fire("MERCHANT_UPDATE")                                               # (run 1: a sale on the tab)
        self.do(s, "BuybackItem(1)")
        s.run(0.05)
        since = self.seq(s)
        s.fire("UI_ERROR_MESSAGE", 51, "You don't have enough money.")
        got = self.batches(s, "deal", since)
        self.assertEqual(self.ends(got), [("fail", {"reason": "refused", "detail": "You don't have enough money."})])
        self.assertEqual(self.state(s, "MerchantFrame")["deal"]["reason"], "You don't have enough money.")
        # clicked twice before the answer: the first stopped
        since = self.seq(s)
        self.do(s, "BuybackItem(1) BuybackItem(1)")
        got = self.batches(s, "deal", since)
        self.assertEqual(self.ends(got), [("fail", {"reason": "preempted"})])
        self.assertEqual((self.sm(s, "deal")["run"], self.sm(s, "deal")["state"]), (4, "buying"))
        # the merchant closed: cancelled, forgotten (the tab's count stays)
        s.fire("MERCHANT_CLOSED")
        self.assertEqual(self.sm(s, "deal")["end"], {"reason": "cancelled", "detail": "closed"})
        self.assertEqual(self.state(s, "MerchantFrame"), {"buyback": 1})

    def test_two_quick_sales(self):
        """the second sale clicked before the first's answer: the first stopped (preempted); the first's answer on the
        tab does not end the second (nor give it the first's price): its own bag slot does, its price from its own
        line; a red line for it after the first's answer still fails it"""
        s = self.start("MerchantFrame")
        self.do(s, "C_Container.UseContainerItem(0, 2)")                       # A: 12 linen
        self.do(s, "C_Container.UseContainerItem(0, 3)")                       # B: 8 linen, before A's answer
        s.run(0.05)
        self.assertEqual((self.sm(s, "deal")["run"], self.sm(s, "deal")["state"]), (2, "selling"))
        self.do(s, "__bags[0].items[2] = nil __back[1] = { 2589, 12, 156 }")    # A's answer
        s.fire("MERCHANT_UPDATE")
        sm = self.sm(s, "deal")
        self.assertEqual((sm["run"], sm["phase"], sm["pub"]["price"]), (2, "running", 104))
        self.get(s, "WuxianKit:Call('guide.state', {})")                         # (a read looks too: still selling)
        self.assertEqual(self.sm(s, "deal")["phase"], "running")
        self.do(s, "__bags[0].items[3] = nil __back[2] = { 2589, 8, 110 }")     # B's answer
        s.fire("MERCHANT_UPDATE")
        sm = self.sm(s, "deal")
        self.assertEqual((sm["run"], sm["end"], sm["pub"]["price"]), (2, {"reason": "done"}, 110))
        # again, B refused: its red line after A's answer fails it
        self.do(s, "__bags[0].items[2] = { itemID = 2589, stackCount = 12 } "
                   "__bags[0].items[3] = { itemID = 2589, stackCount = 8 }")
        self.do(s, "C_Container.UseContainerItem(0, 2) C_Container.UseContainerItem(0, 3)")
        s.run(0.05)
        self.do(s, "__bags[0].items[2] = nil __back[3] = { 2589, 12, 156 }")
        s.fire("MERCHANT_UPDATE")
        self.assertEqual(self.sm(s, "deal")["phase"], "running")
        s.fire("UI_ERROR_MESSAGE", 51, "That item can't be sold.")
        sm = self.sm(s, "deal")
        self.assertEqual((sm["run"], sm["end"]), (4, {"reason": "refused", "detail": "That item can't be sold."}))
        # a sale after one that was done by then is as ever: the tab's move ends it
        self.do(s, "__bags[0].items[2] = { itemID = 2589, stackCount = 12 } C_Container.UseContainerItem(0, 2)")
        s.run(0.05)
        self.do(s, "__back[4] = { 2589, 12, 156 }")
        s.fire("MERCHANT_UPDATE")
        self.assertEqual((self.sm(s, "deal")["run"], self.sm(s, "deal")["end"]), (5, {"reason": "done"}))

    # ------------------------------------------------------------------------------------------------ hot reload

    def hot(self, s, name):
        path = next(p for p in kitmock.toc(KIT_DIR)[1] if p.name == name)
        fn, err = s.g("__load")(path.read_bytes(), f"@WuxianKit/{path.relative_to(KIT_DIR).as_posix()}".encode())
        self.assertIsNone(err)
        fn(b"WuxianKit", s.ns)

    def test_hot_reload(self):
        s = self.start("MailFrame")
        self.do(s, "TakeInboxItem(1, 1)")
        s.run(0.05)
        self.hot(s, "FeedMail.lua")
        s.run(0.05)
        # the run under way: cancelled, replaced; guide.state shows it so
        self.assertEqual(self.sm(s, "take")["end"], {"reason": "replaced"})
        self.assertEqual(self.state(s, "MailFrame")["take"], {"n": 1, "phase": "cancelled", "ended": True, "mail": 1,
                                                              "slot": 1, "itemID": 14047, "count": 20})
        # the hooks were not made again: one click, one run (n counts on), taking
        self.do(s, "TakeInboxItem(1, 2)")
        s.run(0.05)
        self.assertEqual(self.state(s, "MailFrame")["take"], {"n": 2, "phase": "taking", "mail": 1, "slot": 2,
                                                              "itemID": 2589, "count": 5})
        # and it ends as before, the close event the new definition's
        self.do(s, "__mail[1].items[2] = nil")
        s.fire("MAIL_SUCCESS")
        self.assertEqual(self.state(s, "MailFrame")["take"]["phase"], "done")
        s.fire("MAIL_CLOSED")
        self.assertNotIn("take", self.state(s, "MailFrame"))
        # the merchant's too
        s.fire("MERCHANT_SHOW")
        self.do(s, "MerchantFrame:Show() C_Container.UseContainerItem(0, 3)")
        s.run(0.05)
        self.hot(s, "FeedMerchant.lua")
        self.do(s, "C_Container.UseContainerItem(0, 3)")
        s.run(0.05)
        self.assertEqual((self.sm(s, "deal")["run"], self.sm(s, "deal")["state"]), (2, "selling"))
        self.assertEqual(self.state(s, "MerchantFrame")["deal"]["n"], 2)


if __name__ == "__main__":
    unittest.main()
