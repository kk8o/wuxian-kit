"""拍卖行的购买与寄售 as machines (ARCHITECTURE.md section 17): a purchase is a run of guide.buy, a
post a run of guide.sell (FeedAH.lua, with the guide's effects helper Effects.lua). Under Lua 5.1 in the mock client:
the batches that begin and end a run on sm.guide.*, the end's reason and detail (refused, timeout, preempted no more:
a post is kept or cancelled, cancelled with closed, taken out, replaced, dialog closed), the window's state
(guide.state) said by the same by, a post with no answer stopped after 5 s, an item put in while one posts, the
auction house closed, a hot reload. test_guide_adapters.py and the golden recording keep the window's side as it was."""
import unittest

import kitmock
from kitmock import KIT_DIR, Session, lupa, py

# the auction house with its commodity buy dialog and commodity sell frame (as test_state_golden.py has them)
SETUP = rb"""
UIParent:SetSize(1024, 768)
UIPanelWindows = UIPanelWindows or {}
function place(f, l, b, w, h) f.__rect = { l, b, w, h } return f end
Enum.AuctionHouseFilter = { None = 0, PoorQuality = 6 }
AuctionCategories = { { name = "Weapons" } }
UIPanelWindows.AuctionHouseFrame = { area = "doublewide" }
local ah = place(CreateFrame("Frame", "AuctionHouseFrame", UIParent), 40, 140, 800, 540)
ah:EnableMouse(true)
ah:Hide()
ah.displayMode = { "CategoriesList", "SearchBar", "CommoditiesBuyFrame" }
C_AuctionHouse = {
	SendBrowseQuery = function() end, GetBrowseResults = function() return {} end, HasFullBrowseResults = function() return true end,
	SendSearchQuery = function() end, GetNumCommoditySearchResults = function() return 3 end,
	HasFullCommoditySearchResults = function() return true end,
}
local d = CreateFrame("Frame", nil, ah)
ah.BuyDialog = d
d.BuyNowButton = CreateFrame("Button", nil, d)
d.CancelButton = CreateFrame("Button", nil, d)
d.OkayButton = CreateFrame("Button", nil, d)
d.PriceFrame = CreateFrame("Frame", nil, d)
d.PriceFrame.GetAmount = function() return __price end
d.Notification = CreateFrame("Frame", nil, d)
__note = d.Notification:CreateFontString()
d:Hide() d.OkayButton:Hide() d.Notification:Hide()
C_Item.DoesItemExist = function(loc) return type(loc) == "table" end
C_Item.GetItemID = function(loc) return loc.id end
local sf = CreateFrame("Frame", nil, ah)
ah.CommoditiesSellFrame = sf
sf.PostButton = CreateFrame("Button", nil, sf)
sf.PriceInput = CreateFrame("Frame", nil, sf)
sf.PriceInput.GetAmount = function() return __unit end
__qty, __unit = 5, 8
sf.GetItem = function(self) return __loc end
sf.GetQuantity = function() return __qty end
sf.GetTotalPrice = function() return __loc and __qty * __unit or 100 end
sf.GetDuration = function() return 2 end
sf.GetDepositAmount = function() return __loc and 1 or 0 end
sf.CanPostItem = function() if not __loc then return false, "No item" end if __wait then return false, "Too fast" end return true end
sf.UpdatePostButtonState = function(self) self.PostButton:SetEnabled((self:CanPostItem())) end
sf.UpdateTotalPrice = function() end
sf.SetItem = function(self, loc) __loc = loc self:UpdatePostButtonState() end
sf.PostItem = function(self) self:SetItem(nil) end
sf.PostButton:SetEnabled(false)
"""

HELPERS = rb"""
local ns = ...
S, NS, M = ns.State, ns, ns.Machines
log = {}
function hear(prefix)
	return S:On(prefix, function(rec)
		log[#log + 1] = { path = rec.path, to = rec.to, gone = rec.gone, by = rec.by, batch = rec.batch, t = rec.t }
	end)
end
function status(name)
	local info = M.Get("guide." .. name):Status()
	return info and { run = info.run, phase = info.phase, state = info.state, reason = info.reason,
		detail = info.detail } or nil
end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class FeedAH(unittest.TestCase):
    def start(self):
        s = Session(self)
        s.lua.execute(SETUP)
        s.lua.execute(HELPERS, s.ns)
        s.login()
        s.run(1)
        self.do(s, "hear('sm.guide.buy') hear('sm.guide.sell') __sub = WuxianKit.UITree:On('*', function() end)")  # (records)
        s.fire("ADDON_LOADED", "Blizzard_AuctionHouseUI")
        s.fire("AUCTION_HOUSE_SHOW")
        self.do(s, "AuctionHouseFrame:Show() C_AuctionHouse.SendSearchQuery({ itemID = 2589 }, {}, false)")
        s.fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
        s.run(0.5)                                     # (between two of the panel's reads each second)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def take(self, s):
        got = self.get(s, "log") or []
        self.do(s, "for i = #log, 1, -1 do log[i] = nil end")
        return got

    def batches(self, recs, name):
        """sm.guide.<name>'s records as batches: [(by, {sub-path: value})], gone cells as None"""
        out, at = [], {}
        prefix = f"sm.guide.{name}."
        for r in recs:
            if not r["path"].startswith(prefix):
                continue
            key = r.get("batch") or id(r)
            if key not in at:
                at[key] = len(out)
                out.append((r["by"], {}))
            out[at[key]][1][r["path"][len(prefix):]] = None if r.get("gone") else r.get("to")
        return out

    def state(self, s):
        ws = py(s.lua.eval(b"WuxianKit:Call('guide.state', {})"))["windows"]
        return next(w for w in ws if w["name"] == "AuctionHouseFrame").get("state", {})

    def last(self, s, key):
        """the window's last change: (by, its state's key)"""
        items = self.get(s, "WuxianKit.UITree:Changes(0, { 'windows' }).items") or []
        items = [i for i in items if (i.get("to") or {}).get("name") == "AuctionHouseFrame"]
        i = items[-1]
        return i["by"], ((i.get("to") or {}).get("state") or {}).get(key)

    def status(self, s, name):
        st = self.get(s, f"status('{name}')") or {}
        return {k: st.get(k) for k in ("run", "phase", "state", "reason", "detail")}

    # ------------------------------------------------------------------------------------------------ buying

    def test_a_purchase(self):
        s = self.start()
        # 购买 clicked: the dialog shows, its button grey. One batch begins the run, by the dialog's hook
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show()")
        self.assertEqual(self.batches(self.take(s), "buy"), [
            ("BuyDialog:OnShow", {"run": 1, "phase": "running", "state": "quote", "pub.itemID": 2589})])
        s.run(0.05)
        self.assertEqual(self.last(s, "buy"), ("BuyDialog:OnShow", {"n": 1, "itemID": 2589, "phase": "quote"}))
        # the price came: lit (the window by the button's hook; sm by the machine's events)
        self.do(s, "__price = 40 AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(true)")
        s.run(0.05)
        self.assertEqual(self.batches(self.take(s), "buy"), [("look", {"pub.total": 40}), ("lit", {"state": "confirm"})])
        self.assertEqual(self.last(s, "buy"), ("BuyNowButton:SetEnabled",
                                               {"n": 1, "itemID": 2589, "phase": "confirm", "total": 40}))
        # 立即购买 clicked: buying. A red line now is nothing of it (the server's 内部拍卖错误 after a purchase that went
        # through: the purchase hears no red lines)
        self.do(s, "AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(false)")
        s.run(0.05)
        s.fire("UI_ERROR_MESSAGE", 1, "Internal auction error")
        s.run(0.05)
        self.assertEqual(self.status(s, "buy")["state"], "buying")
        self.take(s)
        # the game closes it: done, the end its own batch; the window by the dialog's OnHide
        self.do(s, "AuctionHouseFrame.BuyDialog:Hide()")
        self.assertEqual(self.batches(self.take(s), "buy"), [("hide", {"phase": "done", "end": {"reason": "done"}})])
        self.assertEqual(self.last(s, "buy"), ("BuyDialog:OnHide", {"n": 1, "itemID": 2589, "phase": "done",
                                                                     "total": 40, "ended": True}))

    def test_a_purchase_that_did_not_happen(self):
        s = self.start()
        dialog = "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:Show() d.OkayButton:Hide() d.Notification:Hide() "
        # closed before buying: cancelled, the detail says how
        self.do(s, dialog + "d.BuyNowButton:SetEnabled(true) d:Show()")
        s.run(0.05)
        self.assertEqual(self.status(s, "buy")["state"], "confirm")
        self.do(s, "AuctionHouseFrame.BuyDialog:Hide()")
        self.assertEqual(self.status(s, "buy"), {"run": 1, "phase": "cancelled", "state": "confirm",
                                                 "reason": "cancelled", "detail": "dialog closed"})
        self.assertEqual(self.last(s, "buy"), ("BuyDialog:OnHide", {"n": 1, "itemID": 2589, "phase": "cancelled",
                                                                     "ended": True}))
        # the whole UI put away with Alt+Z and back: OnHide with the dialog still shown, OnShow again - the same run
        self.do(s, dialog + "d.BuyNowButton:SetEnabled(false) d:Show()")
        s.run(0.05)
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.scripts.OnHide(d) d.scripts.OnShow(d)")
        s.run(0.05)
        self.assertEqual(self.status(s, "buy"), {"run": 2, "phase": "running", "state": "quote", "reason": None,
                                                 "detail": None})
        # the price gone: a notice with only its okay button. Failed, refused, unavailable - at once, the dialog still
        # there (before, its end waited for the dialog to close)
        self.take(s)
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:Hide() d.OkayButton:Show() "
                   "__note:SetText('No longer available') d.Notification:Show()")
        s.run(0.05)
        self.assertEqual(self.status(s, "buy"), {"run": 2, "phase": "failed", "state": "quote", "reason": "refused",
                                                 "detail": "unavailable"})
        self.assertEqual(self.batches(self.take(s), "buy")[-1][1]["end"], {"reason": "refused", "detail": "unavailable"})
        self.assertEqual(self.state(s)["buy"], {"n": 2, "itemID": 2589, "phase": "unavailable", "ended": True,
                                                "notice": "No longer available"})
        self.do(s, "AuctionHouseFrame.BuyDialog:Hide()")
        self.assertEqual(self.state(s)["buy"]["phase"], "unavailable")
        # refused after 立即购买: failed, the notice its detail
        self.do(s, dialog + "d.BuyNowButton:SetEnabled(false) d:Show() d.BuyNowButton:SetEnabled(true)")
        s.run(0.05)
        self.do(s, "AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(false)")
        s.run(0.05)
        self.assertEqual(self.status(s, "buy")["state"], "buying")
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:Hide() d.OkayButton:Show() "
                   "__note:SetText('Not enough gold') d.Notification:Show()")
        s.run(0.05)
        self.assertEqual(self.status(s, "buy"), {"run": 3, "phase": "failed", "state": "buying", "reason": "refused",
                                                 "detail": "Not enough gold"})
        self.assertEqual(self.last(s, "buy"), ("BuyDialog.Notification:OnShow",
                                               {"n": 3, "itemID": 2589, "phase": "failed", "ended": True,
                                                "notice": "Not enough gold"}))
        # the same with no text in the notice: failed all the same (not unavailable)
        self.do(s, "AuctionHouseFrame.BuyDialog:Hide() __note:SetText('') " + dialog
                + "d.BuyNowButton:SetEnabled(false) d:Show() d.BuyNowButton:SetEnabled(true)")
        s.run(0.05)
        self.do(s, "AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(false)")
        s.run(0.05)
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:Hide() d.OkayButton:Show()")
        self.do(s, "AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(false)")      # (a hook that reads it)
        s.run(0.05)
        self.assertEqual(self.status(s, "buy"), {"run": 4, "phase": "failed", "state": "buying", "reason": "refused",
                                                 "detail": None})
        self.assertEqual(self.state(s)["buy"]["phase"], "failed")

    def test_a_purchase_that_went_through_with_the_ui_put_away(self):
        s = self.start()
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show() __price = 40 "
                   "d.BuyNowButton:SetEnabled(true)")
        s.run(0.05)
        self.do(s, "AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(false)")                    # 立即购买: buying
        s.run(0.05)
        self.assertEqual(self.status(s, "buy")["state"], "buying")
        # Alt+Z: OnHide with the dialog still shown; the purchase goes through and the game closes the dialog while
        # the UI is away - no OnHide, it was not visible
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.scripts.OnHide(d) d.shown = false")
        s.run(0.05)
        self.assertEqual(self.status(s, "buy")["state"], "buying")
        self.take(s)
        # the next purchase's dialog: the one before is done (unseen), and this one begins
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show()")
        batches = self.batches(self.take(s), "buy")
        self.assertEqual(batches[0], ("done", {"phase": "done", "end": {"reason": "done", "detail": "unseen"}}))
        self.assertEqual(batches[1][1]["run"], 2)
        self.assertEqual(self.status(s, "buy"), {"run": 2, "phase": "running", "state": "quote", "reason": None,
                                                 "detail": None})
        # back from Alt+Z before buying: the same run, as before
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.scripts.OnHide(d) d.scripts.OnShow(d)")
        s.run(0.05)
        self.assertEqual(self.status(s, "buy")["run"], 2)

    def test_a_purchase_with_the_ui_put_away_then_no_other(self):
        """the purchase went through with the UI put away (the dialog closed, no OnHide), and no other follows: the
        next read once the UI is back ends it done (unseen); the auction house closed before any read: done (unseen)
        too, not cancelled. A dialog still open when the auction house closes: cancelled, as ever"""
        def bought(s):
            self.do(s, "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show() __price = 40 "
                       "d.BuyNowButton:SetEnabled(true)")
            s.run(0.05)
            self.do(s, "AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(false)")                # buying
            s.run(0.05)
            self.assertEqual(self.status(s, "buy")["state"], "buying")
            self.do(s, "local d = AuctionHouseFrame.BuyDialog d.scripts.OnHide(d) d.shown = false")   # Alt+Z; through

        s = self.start()
        bought(s)
        self.get(s, "WuxianKit:Call('guide.state', {})")                         # the UI back: a read
        self.assertEqual(self.status(s, "buy"), {"run": 1, "phase": "done", "state": "buying", "reason": "done",
                                                 "detail": "unseen"})
        s.fire("AUCTION_HOUSE_CLOSED")
        self.assertEqual(self.status(s, "buy")["phase"], "done")
        s = self.start()
        bought(s)
        self.take(s)
        s.fire("AUCTION_HOUSE_CLOSED")                                           # no read before: the close looks
        self.assertEqual(self.status(s, "buy"), {"run": 1, "phase": "done", "state": "buying", "reason": "done",
                                                 "detail": "unseen"})
        self.assertEqual(self.batches(self.take(s), "buy")[0][1]["end"], {"reason": "done", "detail": "unseen"})
        s = self.start()
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show() __price = 40 "
                   "d.BuyNowButton:SetEnabled(true)")
        s.run(0.05)
        self.do(s, "AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(false)")
        s.run(0.05)
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.scripts.OnHide(d)")  # Alt+Z; the purchase not answered
        s.fire("AUCTION_HOUSE_CLOSED")
        self.assertEqual(self.status(s, "buy"), {"run": 1, "phase": "cancelled", "state": "buying", "reason": "cancelled",
                                                 "detail": "closed"})

    # ------------------------------------------------------------------------------------------------ posting

    def sell_tab(self, s):
        self.do(s, "AuctionHouseFrame.displayMode = { 'CommoditiesSellFrame', 'CommoditiesSellList' }")
        s.fire("GLOBAL_MOUSE_UP", "LeftButton")
        s.run(0.05)
        self.take(s)

    def test_a_post(self):
        s = self.start()
        self.sell_tab(s)
        # a stack put in: the run begins as it was put in, all of the frame read into its first batch
        self.do(s, "__wait = true AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 2589 })")
        self.assertEqual(self.batches(self.take(s), "sell"), [
            ("CommoditiesSellFrame:SetItem", {"run": 1, "phase": "running", "state": "pricing",
                                              "pub.itemID": 2589, "pub.quantity": 5, "pub.unitPrice": 8,
                                              "pub.total": 40, "pub.duration": 2, "pub.deposit": 1,
                                              "pub.reason": "Too fast"})])
        s.run(0.05)
        self.assertEqual(self.last(s, "sell"), ("CommoditiesSellFrame:SetItem",
                                                {"n": 1, "itemID": 2589, "quantity": 5, "unitPrice": 8, "total": 40,
                                                 "duration": 2, "deposit": 1, "phase": "pricing", "reason": "Too fast"}))
        # the price came: ready
        self.do(s, "__wait = false AuctionHouseFrame.CommoditiesSellFrame:UpdatePostButtonState()")
        self.assertEqual(self.batches(self.take(s), "sell"), [("keep", {"pub.reason": None}), ("lit", {"state": "ready"})])
        s.run(0.05)                                    # (a hook's read waiting for the frame would lend its by)
        # posted: posting, what it held kept
        self.do(s, "AuctionHouseFrame.CommoditiesSellFrame:PostItem()")
        self.assertEqual(self.batches(self.take(s), "sell"), [("post", {"state": "posting"})])
        s.run(0.05)
        # the game's chat line: done; the window by the line's name
        self.do(s, "ChatFrame1:AddMessage('已开始拍卖。')")
        self.assertEqual(self.batches(self.take(s), "sell"), [("started", {"phase": "done", "end": {"reason": "done"}})])
        self.assertEqual(self.last(s, "sell"), ("ERR_AUCTION_STARTED",
                                                {"n": 1, "itemID": 2589, "quantity": 5, "unitPrice": 8, "total": 40,
                                                 "duration": 2, "deposit": 1, "phase": "done", "ended": True}))
        # the game's event after it: nothing of it (no read of the window either)
        n = len(self.get(s, "WuxianKit.UITree:Changes(0, { 'windows' }).items"))
        s.fire("AUCTION_HOUSE_AUCTION_CREATED")
        self.assertEqual((self.take(s), len(self.get(s, "WuxianKit.UITree:Changes(0, { 'windows' }).items"))), ([], n))

    def test_a_post_refused_or_with_no_answer(self):
        s = self.start()
        self.sell_tab(s)
        # a red line while posting: failed, refused, its text the detail and the reason
        self.do(s, "AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 2589 })")
        s.run(0.05)                                    # (a hook's read waiting for the frame would lend its by)
        self.do(s, "AuctionHouseFrame.CommoditiesSellFrame:PostItem()")
        s.run(0.05)
        self.take(s)
        s.fire("UI_ERROR_MESSAGE", 1, "Not enough items")
        self.assertEqual(self.batches(self.take(s), "sell"), [
            ("refused", {"pub.reason": "Not enough items"}),
            ("fail", {"phase": "failed", "end": {"reason": "refused", "detail": "Not enough items"}})])
        self.assertEqual(self.status(s, "sell"), {"run": 1, "phase": "failed", "state": "posting", "reason": "refused",
                                                  "detail": "Not enough items"})
        self.assertEqual(self.last(s, "sell")[0], "UI_ERROR_MESSAGE")
        self.assertEqual(self.state(s)["sell"]["phase"], "failed")
        # a red line before posting is nothing of it
        self.do(s, "AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 2589 })")
        s.fire("UI_ERROR_MESSAGE", 1, "Too far away")
        self.assertEqual(self.status(s, "sell")["phase"], "running")
        # no answer at all (a warning the player said no to): stopped 5 s after the click, no next item needed
        s.run(0.3)
        self.do(s, "AuctionHouseFrame.CommoditiesSellFrame:PostItem()")
        s.run(4.9)
        self.assertEqual(self.status(s, "sell")["state"], "posting")
        self.take(s)
        s.run(0.2)
        self.assertEqual(self.batches(self.take(s), "sell"), [("stall", {"phase": "failed", "end": {"reason": "timeout"}})])
        self.assertEqual(self.last(s, "sell"), ("stall", {"n": 2, "itemID": 2589, "quantity": 5, "unitPrice": 8,
                                                          "total": 40, "duration": 2, "deposit": 1, "phase": "stopped",
                                                          "ended": True}))

    def test_the_next_item(self):
        s = self.start()
        self.sell_tab(s)
        sf = "AuctionHouseFrame.CommoditiesSellFrame"
        # another stack put in over the one there: that one cancelled (replaced), a change of its own, then the next
        self.do(s, f"__qty = 2 {sf}:SetItem({{ id = 4304 }})")
        s.run(0.05)
        self.take(s)
        self.do(s, f"{sf}:SetItem({{ id = 2589 }})")
        self.assertEqual(self.batches(self.take(s), "sell"), [
            ("cancel", {"phase": "cancelled", "end": {"reason": "cancelled", "detail": "replaced"}}),
            ("CommoditiesSellFrame:SetItem", {"run": 2, "phase": "running", "state": "pricing", "end": None,
                                              "pub.itemID": 2589}),   # (the other figures as they were: no record)
            ("lit", {"state": "ready"})])
        s.run(0.05)
        items = self.get(s, "WuxianKit.UITree:Changes(0, { 'windows' }).items")
        self.assertEqual([(i["by"], i["to"]["state"]["sell"]["n"], i["to"]["state"]["sell"]["phase"]) for i in items[-2:]],
                         [("CommoditiesSellFrame:SetItem", 1, "cancelled"), ("CommoditiesSellFrame:SetItem", 2, "ready")])
        # the same item put in again: the run goes on, read again
        self.do(s, f"__qty = 3 {sf}:SetItem({{ id = 2589 }})")
        s.run(0.05)
        self.assertEqual((self.status(s, "sell")["run"], self.state(s)["sell"]["quantity"]), (2, 3))
        # taken out before posting: cancelled, taken out
        self.do(s, f"{sf}:SetItem(nil)")
        s.run(0.05)
        self.assertEqual(self.status(s, "sell"), {"run": 2, "phase": "cancelled", "state": "ready",
                                                  "reason": "cancelled", "detail": "taken out"})
        self.assertEqual(self.last(s, "sell")[0], "CommoditiesSellFrame:SetItem")
        # put in while one posts: that one goes on (kept); its answer a change of its own, then the next begins
        self.do(s, f"{sf}:SetItem({{ id = 2589 }})")
        s.run(0.05)
        self.do(s, f"{sf}:PostItem()")
        s.run(0.05)
        self.do(s, f"{sf}:SetItem({{ id = 4306 }})")
        s.run(0.05)
        self.assertEqual(self.status(s, "sell")["run"], 3)
        self.assertEqual((self.state(s)["sell"]["n"], self.state(s)["sell"]["phase"]), (3, "posting"))
        s.fire("AUCTION_HOUSE_AUCTION_CREATED")
        self.assertEqual(self.last(s, "sell")[0], "AUCTION_HOUSE_AUCTION_CREATED")
        self.assertEqual((self.last(s, "sell")[1]["n"], self.last(s, "sell")[1]["phase"]), (3, "done"))
        s.frame()
        s.frame()
        self.assertEqual(self.status(s, "sell")["run"], 4)
        self.assertEqual(self.last(s, "sell"), ("CommoditiesSellFrame:SetItem",
                                                {"n": 4, "itemID": 4306, "quantity": 3, "unitPrice": 8, "total": 24,
                                                 "duration": 2, "deposit": 1, "phase": "ready"}))

    # ------------------------------------------------------------------------------------------------ closed, reloaded

    def test_the_auction_house_closed(self):
        s = self.start()
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show() d:Hide()")
        self.sell_tab(s)
        self.do(s, "AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 2589 })")
        s.run(0.05)
        self.assertEqual((self.state(s)["buy"]["phase"], self.state(s)["sell"]["phase"]), ("cancelled", "ready"))
        n = len(self.get(s, "WuxianKit.UITree:Changes(0, { 'windows' }).items"))
        # closed: the post under way cancelled (closed), both forgotten - in one change of the window, by the event
        s.fire("AUCTION_HOUSE_CLOSED")
        self.assertEqual(self.status(s, "sell"), {"run": 1, "phase": "cancelled", "state": "ready",
                                                  "reason": "cancelled", "detail": "closed"})
        items = self.get(s, "WuxianKit.UITree:Changes(0, { 'windows' }).items")
        self.assertEqual(len(items), n + 1)
        self.assertEqual(items[-1]["by"], "AUCTION_HOUSE_CLOSED")
        self.assertFalse({"buy", "sell", "auctions"} & set(items[-1]["to"]["state"]))
        # (the machines still say how the last runs ended; the window forgot them)
        self.assertEqual(self.status(s, "buy")["phase"], "cancelled")
        # opened again: the next ones count on
        s.fire("AUCTION_HOUSE_SHOW")
        self.do(s, "AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 4306 })")
        s.run(0.05)
        self.assertEqual(self.state(s)["sell"]["n"], 2)

    def test_the_auction_house_closed_twice(self):
        """walking away (12-15, in the game): AUCTION_HOUSE_CLOSED twice in one frame, the interaction's hide with it:
        the purchase under way ends once (cancelled, closed), the window changes once; again: nothing"""
        s = self.start()
        self.do(s, "__price = 40 local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show() "
                   "d.BuyNowButton:SetEnabled(true)")
        s.run(0.05)
        self.do(s, "AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(false)")
        s.run(0.05)
        self.assertEqual(self.status(s, "buy")["state"], "buying")
        self.take(s)
        hide = "PLAYER_INTERACTION_MANAGER_FRAME_HIDE"
        events = [("AUCTION_HOUSE_CLOSED",), ("AUCTION_HOUSE_CLOSED",), (hide, 21), (hide, 21), (hide, 0)]
        items = lambda: self.get(s, "WuxianKit.UITree:Changes(0, { 'windows' }).items") or []
        n = len(items())
        for e in events:
            s.fire(*e)
        got = self.batches(self.take(s), "buy")
        self.assertEqual([c.get("end") for _, c in got], [{"reason": "cancelled", "detail": "closed"}])
        self.assertEqual(self.status(s, "buy")["run"], 1)
        self.assertEqual(len(items()), n + 1)
        self.assertEqual(items()[-1]["by"], "AUCTION_HOUSE_CLOSED")
        s.frame()
        n = len(items())
        for e in events:
            s.fire(*e)
        s.frame()
        recs = self.take(s)
        self.assertEqual((self.batches(recs, "buy"), self.batches(recs, "sell"), len(items())), ([], [], n))

    def test_a_hot_reload(self):
        s = self.start()
        self.sell_tab(s)
        self.do(s, "AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 2589 })")
        s.run(0.05)
        self.take(s)
        load = s.g("__load")
        # the guide's files run again (无限工坊's load); then this file alone
        for paths in ([p for p in kitmock.toc(KIT_DIR)[1] if p.parent.name == "Guide"],
                      [KIT_DIR / "Extensions" / "Guide" / "FeedAH.lua"]):
            for path in paths:
                fn, err = load(path.read_bytes(), f"@WuxianKit/{path.relative_to(KIT_DIR).as_posix()}".encode())
                self.assertIsNone(err)
                fn(b"WuxianKit", s.ns)
        # the run under way ended cancelled, replaced (before, it was simply gone); the window shows it so
        ends = [(b, x["end"]) for b, x in self.batches(self.take(s), "sell") if x.get("end")]
        self.assertEqual(ends, [("reload", {"reason": "replaced"})])
        s.run(0.05)
        self.assertEqual(self.state(s)["sell"], {"n": 1, "itemID": 2589, "quantity": 5, "unitPrice": 8, "total": 40,
                                                 "duration": 2, "deposit": 1, "phase": "cancelled", "ended": True})
        # the hooks stay once (each calls the latest file's function): the next item begins one run, n counting on
        self.do(s, "__calls = 0 local A = NS.feedAH for _, k in ipairs({ 'SetItem', 'BuyShow' }) do local f = A[k] "
                   "A[k] = function(...) __calls = __calls + 1 return f(...) end end")
        self.do(s, "AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 4306 })")
        s.run(0.05)
        self.assertEqual(self.get(s, "__calls"), 1)
        self.assertEqual((self.status(s, "sell")["run"], self.state(s)["sell"]["n"], self.state(s)["sell"]["phase"]),
                         (2, 2, "ready"))
        self.do(s, "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show()")
        s.run(0.05)
        self.assertEqual(self.get(s, "__calls"), 2)
        # (the searches are the new file's: none yet, so no itemID)
        self.assertEqual(self.state(s)["buy"], {"n": 1, "phase": "quote"})
        self.do(s, "AuctionHouseFrame.BuyDialog:Hide()")
        self.assertEqual(self.status(s, "buy"), {"run": 1, "phase": "cancelled", "state": "quote",
                                                 "reason": "cancelled", "detail": "dialog closed"})


if __name__ == "__main__":
    unittest.main()
