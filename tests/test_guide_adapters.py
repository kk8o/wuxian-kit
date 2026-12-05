"""界面树的面板适配 (Adapters.lua of 界面指引) under Lua 5.1 in the mock client: what an adapter puts behind an icon
(an adapter of another addon, bag slots, a merchant's goods and buy-back, the mailbox) and the HUD (the unit frames, the
action bars, the stance bar, the bags' bar, the micro menu, the minimap) read like windows. An adapter's name for a
thing is node.label, node.text stays the screen's: labels are read off the raw nodes (T:Read), so these tests do not
hang on how the tree exports them."""
import unittest

from kitmock import Session, click, lupa, py

# the same panel as test_guide_tree.py's (kept apart: each file is its own)
SETUP = rb"""
UIParent:SetSize(1024, 768)
UIPanelWindows = { TestPanel = {} }
function place(f, l, b, w, h) f.__rect = { l, b, w, h } return f end
TestPanel = place(CreateFrame("Frame", "TestPanel", UIParent), 100, 200, 400, 300)
TestPanel:EnableMouse(true)
local title = TestPanel:CreateFontString()
title:SetText("|cffffd100Test panel|r")
local ok = place(CreateFrame("Button", "TestPanelOK", TestPanel), 120, 220, 80, 22)
ok:SetText("OK")
TestPanel.Search = place(CreateFrame("EditBox", nil, TestPanel), 120, 460, 200, 20)
TestPanel.Search:SetText("sword")
local cb = place(CreateFrame("CheckButton", "TestPanelCheck", TestPanel), 330, 460, 20, 20)
cb:SetText("Usable only")
cb:SetChecked(true)
TestPanel.List = place(CreateFrame("Frame", nil, TestPanel), 120, 260, 360, 180)
for i = 1, 3 do
	local row = place(CreateFrame("Button", nil, TestPanel.List), 120, 440 - i * 30, 360, 28)
	row:EnableMouse(true)
	local name = place(CreateFrame("Frame", nil, row), 200, 440 - i * 30, 200, 28)
	name:CreateFontString():SetText("Sword " .. i)
	if i == 1 then
		row.MoneyDisplay = place(CreateFrame("Frame", nil, row), 120, 440 - i * 30, 70, 28)
		for _, part in ipairs({ { "GoldDisplay", "9" }, { "SilverDisplay", "22" }, { "CopperDisplay", "0" } }) do
			local m = place(CreateFrame("Frame", nil, row.MoneyDisplay), 120, 440 - i * 30, 20, 28)
			row.MoneyDisplay[part[1]] = m
			m:CreateFontString():SetText(part[2])
		end
		row.rowData = { auctionID = 77, buyoutAmount = 92200, itemKey = { itemID = 15258, itemLevel = 65 }, other = {} }
		local sel = row:CreateTexture()
		sel:SetAtlas("auctionhouse-ui-row-select")
	end
end
for slot = 2, 4, 2 do                               -- bag 0: slot 2 holds 12 Linen Cloth, slot 4 is empty
	local b = place(CreateFrame("Button", nil, TestPanel), 400 + slot * 10, 220, 36, 36)
	b:SetID(slot)
	b.GetBagID = function() return 0 end
	b.GetItemID = function() end
end
local hidden = place(CreateFrame("Button", "TestPanelHidden", TestPanel), 300, 220, 80, 22)
hidden:SetText("Never")
hidden:Hide()
local chat = place(CreateFrame("ScrollingMessageFrame", "ChatFrame1", UIParent), 0, 0, 400, 150)
chat:EnableMouse(true)
chat:CreateFontString():SetText("[Someone]: psst")
Other = place(CreateFrame("Frame", "OtherWindow", UIParent), 600, 300, 200, 200)
Other:EnableMouse(true)
Other:Hide()
__menu = nil
Menu = { GetManager = function() return { GetOpenMenu = function() return __menu end } end }
-- a root's nodes as the adapters left them, the frame left out (T:Read's own nodes, before any export)
function __raw(root)
	local out = {}
	for _, n in ipairs(WuxianKit.UITree:Read(root).nodes) do
		out[#out + 1] = { key = n.key, label = n.label, text = n.text, data = n.data, clicks = n.clicks, role = n.role,
			empty = n.empty, secret = n.secret, selected = n.selected }
	end
	return out
end
"""


CLICKS = ["LeftButtonUp", "RightButtonUp"]


AH_PANEL = rb"""
Enum.AuctionHouseFilter = { None = 0, UncollectedOnly = 1, UsableOnly = 2, PoorQuality = 6, CommonQuality = 7,
	ArtifactQuality = 12 }
AuctionCategories = { { name = "Weapons" }, { name = "Armor" }, { name = "Containers" }, { name = "Consumables" },
	{ name = "Tradeskill", subCategories = { { name = "Parts" }, { name = "Cloth" }, { name = "|cffffffffLeather|r" } } } }
UIPanelWindows.AuctionHouseFrame = { area = "doublewide" }
local ah = place(CreateFrame("Frame", "AuctionHouseFrame", UIParent), 40, 140, 800, 540)
ah:EnableMouse(true)
ah.displayMode = { "CategoriesList", "SearchBar", "BrowseResultsFrame" }
ah.SearchBar = CreateFrame("Frame", nil, ah)
ah.SearchBar.SearchBox = CreateFrame("EditBox", nil, ah.SearchBar)
ah.SearchBar.SearchBox:SetText("")
local fb = CreateFrame("Button", nil, ah.SearchBar)
ah.SearchBar.FilterButton = fb
fb.GetLevelRange = function() return 1, 1 end
fb.GetFilters = function() return { [1] = false, [2] = false, [6] = true, [7] = false, [12] = true } end
fb.ClearFiltersButton = CreateFrame("Button", nil, fb)
fb.ResetButton = CreateFrame("Button", nil, fb)
fb.ResetButton:Hide()
ah.CategoriesList = CreateFrame("Frame", nil, ah)
ah.CategoriesList.GetSelectedCategory = function() return 5, 3, nil end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Adapters(unittest.TestCase):
    def start(self):
        s = Session(self)
        s.lua.execute(b"__events = {} WuxianKit:On('*', function(topic, data) "
                      b"__events[#__events + 1] = { topic = topic, data = data } end)")
        s.lua.execute(SETUP)
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def call(self, s, cap, args="{}"):
        s.lua.execute(f"__answer = WuxianKit:Call({cap!r}, {args})".encode())
        return py(s.g("__answer"))

    def ui(self, s):
        return [e["data"] for e in py(s.g("__events")) or [] if e["topic"] == "guide.ui"]

    def raw(self, s, root):
        """the nodes of a root (a global name) as the adapters left them, by key"""
        return {n["key"]: n for n in py(s.lua.eval(f"__raw({root})".encode()))}

    def panel(self, s, **kw):
        args = ", ".join(f"{k} = {v}" for k, v in kw.items())
        tree = self.call(s, "guide.tree", "{ " + args + " }")
        return tree["windows"][0], {n["key"]: n for n in tree["windows"][0]["nodes"]}

    def test_an_adapter(self):
        # another addon's adapter: its name for the thing, its data, a row
        s = self.start()
        s.lua.execute(b"local b = place(CreateFrame('Button', 'TestPanelPet', TestPanel), 420, 300, 36, 36) "
                      b"WuxianKit.UITree:Adapter('pets', function(node, frame) "
                      b"  if node.key == 'TestPanelPet' then node.label, node.data = 'Wolf', { level = 12 } return 'row' end end)")
        _, nodes = self.panel(s)
        self.assertEqual((nodes["TestPanelPet"]["role"], nodes["TestPanelPet"]["data"]), ("row", {"level": 12}))
        self.assertEqual(self.raw(s, "TestPanel")["TestPanelPet"]["label"], "Wolf")

    def test_how_a_panel_is_set(self):
        # the auction house opened again with the last search's settings (seen in the game: a level range of 1-1, poor
        # quality, 杂货 > 皮革, the little x by the filter button): the window's state tells them, read of the game
        s = self.start()
        s.lua.execute(AH_PANEL)
        s.run(1)
        tree = self.call(s, "guide.tree", "{ window = 'AuctionHouseFrame', brief = true }")
        self.assertEqual(tree["windows"][0]["state"], {
            "search": "", "minLevel": 1, "maxLevel": 1, "filters": ["PoorQuality", "ArtifactQuality"], "filtered": True,
            "category": [5, 3], "categoryNames": ["Tradeskill", "Leather"],
            "display": ["CategoriesList", "SearchBar", "BrowseResultsFrame"]})
        # the default: no x, nothing picked
        s.lua.execute(b"AuctionHouseFrame.SearchBar.FilterButton.ClearFiltersButton:Hide() "
                      b"AuctionHouseFrame.SearchBar.FilterButton.GetFilters = function() return {} end "
                      b"AuctionHouseFrame.CategoriesList.GetSelectedCategory = function() return nil end")
        state = self.call(s, "guide.tree", "{ window = 'AuctionHouseFrame', brief = true }")["windows"][0]["state"]
        self.assertEqual((state["filtered"], len(state["filters"]), state["category"]), (False, 0, False))
        # another addon's panel; one that fails or answers nothing leaves no state
        s.lua.execute(b"WuxianKit.UITree:Panel('TestPanel', function(f) return { page = 2, sort = { 'name', 'up' } } end)")
        test = "{ window = 'TestPanel', brief = true }"
        self.assertEqual(self.call(s, "guide.tree", test)["windows"][0]["state"], {"page": 2, "sort": ["name", "up"]})
        s.lua.execute(b"WuxianKit.UITree:Panel('TestPanel', function(f) error('no') end)")
        self.assertNotIn("state", self.call(s, "guide.tree", test)["windows"][0])

    def test_a_panel_choice_is_state(self):
        # a window's choice is in the windows slot: a change of it is a change of the window (read after a click, when
        # a box lets go of the keyboard, each second, when guide.state is asked); a wait can ask for it
        s = self.start()
        s.lua.execute(AH_PANEL + b"AuctionHouseFrame:Hide()")
        s.fire("ADDON_LOADED", "Blizzard_AuctionHouseUI")
        s.lua.execute(b"AuctionHouseFrame:Show()")
        def window():
            ws = self.call(s, "guide.state")["windows"]
            return next(w for w in ws if w["name"] == "AuctionHouseFrame")
        self.assertEqual(window()["state"]["categoryNames"], ["Tradeskill", "Leather"])
        def last():
            items = py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))
            return items[-1]
        seq = py(s.lua.eval(b"WuxianKit.UITree.seq"))
        # a click picks Weapons: heard on the next frame
        s.lua.execute(b"AuctionHouseFrame.CategoriesList.GetSelectedCategory = function() return 1 end")
        s.fire("GLOBAL_MOUSE_UP", "LeftButton")
        s.run(0.05)
        item = last()
        self.assertEqual((item["name"], item["by"], item["from"]["state"]["categoryNames"], item["to"]["state"]["categoryNames"]),
                         ("AuctionHouseFrame", "GLOBAL_MOUSE_UP", ["Tradeskill", "Leather"], ["Weapons"]))
        self.assertEqual(item["seq"], seq + 1)
        # a wait for a choice: the fields given (a list: its first ones)
        cond = "{ window = 'AuctionHouseFrame', state = { categoryNames = { '%s' } } }"
        self.assertTrue(self.call(s, "guide.wait", "{ ['until'] = " + cond % "Weapons" + " }")["ok"])
        self.assertIn("wait", self.call(s, "guide.wait", "{ ['until'] = " + cond % "Armor" + ", timeout = 10 }"))
        with self.assertRaisesRegex(Exception, "state goes with window"):
            self.call(s, "guide.wait", "{ ['until'] = { state = { search = 'x' } } }")
        # changed with no click (a key, another addon): the poll hears it, and the wait ends
        s.lua.execute(b"AuctionHouseFrame.CategoriesList.GetSelectedCategory = function() return 2 end")
        s.run(1.1)
        self.assertEqual((last()["by"], last()["to"]["state"]["categoryNames"]), ("every", ["Armor"]))   # (K4b: the kernel's name)
        self.assertEqual(py(s.lua.eval(b"#WuxianKit.UITree:Waits()")), 0)
        # typing in its search box: not read letter by letter; the box letting go reads it, as does guide.state
        n = len(py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items")))
        s.lua.execute(b"__focus = AuctionHouseFrame.SearchBar.SearchBox AuctionHouseFrame.SearchBar.SearchBox:SetText('Lin')")
        s.run(2)
        self.assertEqual(len(py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))), n)
        self.assertEqual(window()["state"]["search"], "Lin")
        self.assertEqual(last()["by"], "guide.state")
        # nobody reads any more (the leases ran out): the poll reads nothing, guide.state still does when asked
        s.lua.execute(b"__focus = nil")
        s.run(130)
        self.assertIs(py(s.lua.eval(b"WuxianKit.UITree:Recording()")), False)
        s.lua.execute(b"__asked = 0 AuctionHouseFrame.CategoriesList.GetSelectedCategory = "
                      b"function() __asked = __asked + 1 return 1 end")
        s.run(3)
        self.assertEqual(s.g("__asked"), 0)
        self.assertEqual(window()["state"]["categoryNames"], ["Weapons"])
        self.assertGreater(s.g("__asked"), 0)

    def test_a_search_is_two_changes(self):
        # a search sent is one change of the window (searching), its results another (the search done: how many, all
        # of them or more to come); a wait can ask for the second. One item's auctions the same, while its buy frame
        # shows. Forgotten when the auction house closes
        s = self.start()
        s.lua.execute(AH_PANEL + rb"""
AuctionHouseFrame:Hide()
__browse, __full, __auctions = {}, false, 0
C_AuctionHouse = {
	SendBrowseQuery = function(query) end, RequestMoreBrowseResults = function() end,
	GetBrowseResults = function() return __browse end, HasFullBrowseResults = function() return __full end,
	SendSearchQuery = function(itemKey, sorts, separateOwnerItems) end,
	GetNumItemSearchResults = function(itemKey) return __auctions end, HasFullItemSearchResults = function(itemKey) return true end,
	GetNumCommoditySearchResults = function(itemID) return __auctions end,
	HasFullCommoditySearchResults = function(itemID) return false end,
}
""")
        s.fire("ADDON_LOADED", "Blizzard_AuctionHouseUI")
        s.fire("AUCTION_HOUSE_SHOW")
        s.lua.execute(b"AuctionHouseFrame:Show()")
        s.run(0.05)
        def state():
            ws = self.call(s, "guide.state")["windows"]
            return next(w for w in ws if w["name"] == "AuctionHouseFrame")["state"]
        def last():
            return py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))[-1]
        self.assertNotIn("results", state())                                        # nothing searched yet
        s.lua.execute(b"C_AuctionHouse.SendBrowseQuery({})")
        s.run(0.05)
        self.assertEqual((last()["by"], last()["to"]["state"]["results"]),
                         ("SendBrowseQuery", {"query": 1, "searching": True, "count": 0, "complete": False}))
        s.lua.execute(b"__browse = { {}, {}, {} }")
        s.fire("AUCTION_HOUSE_BROWSE_RESULTS_UPDATED")
        s.run(0.05)
        self.assertEqual((last()["by"], last()["to"]["state"]["results"]),
                         ("AUCTION_HOUSE_BROWSE_RESULTS_UPDATED", {"query": 1, "searching": False, "count": 3, "complete": False}))
        # the next page: a wait for all of them ends when it comes
        cond = "{ window = 'AuctionHouseFrame', state = { results = { complete = true } } }"
        self.assertIn("wait", self.call(s, "guide.wait", "{ ['until'] = " + cond + ", timeout = 10 }"))
        s.lua.execute(b"C_AuctionHouse.RequestMoreBrowseResults()")
        s.run(0.05)
        self.assertTrue(last()["to"]["state"]["results"]["searching"])
        s.lua.execute(b"__browse = { {}, {}, {}, {}, {} } __full = true")
        s.fire("AUCTION_HOUSE_BROWSE_RESULTS_ADDED", {})
        s.run(0.05)
        self.assertEqual(state()["results"], {"query": 1, "searching": False, "count": 5, "complete": True})   # the same search
        self.assertEqual(py(s.lua.eval(b"#WuxianKit.UITree:Waits()")), 0)
        # failed
        s.lua.execute(b"C_AuctionHouse.SendBrowseQuery({})")
        s.fire("AUCTION_HOUSE_BROWSE_FAILURE")
        s.run(0.05)
        self.assertEqual(state()["results"], {"query": 2, "searching": False, "count": 0, "complete": False, "failed": True})
        # the next search done, not the one before: wait for its number (the earlier results, still there, do not end it)
        cond = "{ window = 'AuctionHouseFrame', state = { results = { query = 3, searching = false } } }"
        self.assertIn("wait", self.call(s, "guide.wait", "{ ['until'] = " + cond + ", timeout = 10 }"))
        s.lua.execute(b"C_AuctionHouse.SendBrowseQuery({})")
        s.run(0.05)
        self.assertEqual(py(s.lua.eval(b"#WuxianKit.UITree:Waits()")), 1)                     # sent: not done yet
        s.fire("AUCTION_HOUSE_BROWSE_RESULTS_UPDATED")
        self.assertEqual(py(s.lua.eval(b"#WuxianKit.UITree:Waits()")), 0)
        # one item's auctions, while its buy frame shows (and the browse list does not)
        s.lua.execute(b"AuctionHouseFrame.displayMode = { 'ItemBuyFrame' } "
                      b"C_AuctionHouse.SendSearchQuery({ itemID = 2589, itemLevel = 5 }, {}, false)")
        s.run(0.05)
        self.assertEqual((last()["by"], state()["auctions"]),
                         ("SendSearchQuery", {"query": 1, "itemID": 2589, "commodity": False, "searching": True, "count": 0, "complete": False}))
        self.assertNotIn("results", state())
        s.lua.execute(b"__auctions = 4")
        s.fire("ITEM_SEARCH_RESULTS_UPDATED", {})
        s.run(0.05)
        self.assertEqual((last()["by"], state()["auctions"]),
                         ("ITEM_SEARCH_RESULTS_UPDATED", {"query": 1, "itemID": 2589, "commodity": False, "searching": False, "count": 4, "complete": True}))
        s.lua.execute(b"AuctionHouseFrame.displayMode = { 'CommoditiesBuyFrame' }")
        self.assertEqual(state()["auctions"], {"query": 1, "itemID": 2589, "commodity": True, "searching": False, "count": 4, "complete": False})
        # a commodity's results come in the same frame as a browse update (as in the game): each event is the by of
        # what it changed
        s.lua.execute(b"C_AuctionHouse.SendSearchQuery({ itemID = 2589, itemLevel = 5 }, {}, false)")
        s.run(0.05)
        s.lua.execute(b"__auctions = 47")
        s.fire("AUCTION_HOUSE_BROWSE_RESULTS_UPDATED")
        s.fire("COMMODITY_SEARCH_RESULTS_UPDATED", 2589)
        s.run(0.05)
        self.assertEqual((last()["by"], last()["to"]["state"]["auctions"]["count"]), ("COMMODITY_SEARCH_RESULTS_UPDATED", 47))
        # closed and opened again: nothing searched
        s.fire("AUCTION_HOUSE_CLOSED")
        s.lua.execute(b"AuctionHouseFrame.displayMode = { 'CategoriesList', 'SearchBar', 'BrowseResultsFrame' }")
        self.assertNotIn("results", state())
        self.assertNotIn("auctions", state())

    def test_buying_from_its_dialog(self):
        # a commodity bought, read from its dialog as the player sees it: the buy button grey (quote), lit (confirm),
        # grey again (buying), the dialog closed (done); closed before buying: cancelled; a notice with only its okay
        # button: unavailable. Each step is a change of the window, by the dialog's hook
        s = self.start()
        s.lua.execute(AH_PANEL + rb"""
AuctionHouseFrame:Hide()
C_AuctionHouse = {
	SendBrowseQuery = function() end, GetBrowseResults = function() return {} end, HasFullBrowseResults = function() return true end,
	SendSearchQuery = function() end, GetNumCommoditySearchResults = function() return 3 end,
	HasFullCommoditySearchResults = function() return true end,
}
local d = CreateFrame("Frame", nil, AuctionHouseFrame)
AuctionHouseFrame.BuyDialog = d
d.BuyNowButton = CreateFrame("Button", nil, d)
d.CancelButton = CreateFrame("Button", nil, d)
d.OkayButton = CreateFrame("Button", nil, d)
d.PriceFrame = CreateFrame("Frame", nil, d)
d.PriceFrame.GetAmount = function() return __price end
d.Notification = CreateFrame("Frame", nil, d)
__note = d.Notification:CreateFontString()
d:Hide() d.OkayButton:Hide() d.Notification:Hide()
""")
        s.fire("ADDON_LOADED", "Blizzard_AuctionHouseUI")
        s.fire("AUCTION_HOUSE_SHOW")
        s.lua.execute(b"AuctionHouseFrame:Show() AuctionHouseFrame.displayMode = { 'CategoriesList', 'SearchBar', 'CommoditiesBuyFrame' } "
                      b"C_AuctionHouse.SendSearchQuery({ itemID = 271893 }, {}, false)")
        s.fire("COMMODITY_SEARCH_RESULTS_UPDATED", 271893)
        s.run(0.05)
        def state():
            ws = self.call(s, "guide.state")["windows"]
            return next(w for w in ws if w["name"] == "AuctionHouseFrame")["state"]
        def last():
            return py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))[-1]
        self.assertNotIn("buy", state())
        # 购买 clicked: the dialog asks the price, its buttons grey
        s.lua.execute(b"local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show()")
        state()                                     # a panel of the guide asks before the next frame: still the hook's
        s.run(0.05)
        self.assertEqual((last()["by"], last()["to"]["state"]["buy"]), ("BuyDialog:OnShow", {"n": 1, "itemID": 271893, "phase": "quote"}))
        # the price came: lit
        s.lua.execute(b"__price = 8 AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(true)")
        s.run(0.05)
        self.assertEqual((last()["by"], last()["to"]["state"]["buy"]),
                         ("BuyNowButton:SetEnabled", {"n": 1, "itemID": 271893, "phase": "confirm", "total": 8}))
        # a wait for this purchase's end
        cond = "{ window = 'AuctionHouseFrame', state = { buy = { n = 1, ended = true } } }"
        self.assertIn("wait", self.call(s, "guide.wait", "{ ['until'] = " + cond + ", timeout = 10 }"))
        # 立即购买 clicked: grey again
        s.lua.execute(b"AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(false)")
        s.run(0.05)
        self.assertEqual(state()["buy"]["phase"], "buying")
        self.assertEqual(py(s.lua.eval(b"#WuxianKit.UITree:Waits()")), 1)
        # it went through: the game closes the dialog
        s.lua.execute(b"AuctionHouseFrame.BuyDialog:Hide()")
        s.fire("COMMODITY_SEARCH_RESULTS_UPDATED", 271893)    # the list's refresh in the same frame, as in the game
        s.run(0.05)
        done = [i for i in py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))
                if i["to"]["state"].get("buy", {}).get("phase") == "done" and i["from"]["state"]["buy"]["phase"] == "buying"]
        self.assertEqual(done[0]["by"], "BuyDialog:OnHide")
        self.assertEqual((done[0]["by"], done[0]["to"]["state"]["buy"]),
                         ("BuyDialog:OnHide", {"n": 1, "itemID": 271893, "phase": "done", "total": 8, "ended": True}))
        self.assertEqual(py(s.lua.eval(b"#WuxianKit.UITree:Waits()")), 0)
        # the next: closed before buying is cancelled
        s.lua.execute(b"local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show() "
                      b"d.BuyNowButton:SetEnabled(true)")
        s.run(0.05)
        self.assertEqual(state()["buy"]["n"], 2)
        s.lua.execute(b"AuctionHouseFrame.BuyDialog:Hide()")
        s.run(0.05)
        self.assertEqual((state()["buy"]["n"], state()["buy"]["phase"]), (2, "cancelled"))
        # the price gone: a notice with only its okay button, its text kept
        s.lua.execute(b"local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show() "
                      b"d.BuyNowButton:Hide() d.OkayButton:Show() __note:SetText('No longer available') d.Notification:Show()")
        s.run(0.05)
        self.assertEqual((state()["buy"]["phase"], state()["buy"]["notice"]), ("unavailable", "No longer available"))
        s.lua.execute(b"AuctionHouseFrame.BuyDialog:Hide()")
        s.run(0.05)
        self.assertEqual((state()["buy"]["n"], state()["buy"]["phase"], state()["buy"]["ended"]), (3, "unavailable", True))
        # forgotten when the auction house closes
        s.fire("AUCTION_HOUSE_CLOSED")
        self.assertNotIn("buy", state())

    def test_posting_from_the_sell_frame(self):
        # posting, read from the sell frame with its own getters: an item in it and its button grey (pricing, with the
        # frame's reason), lit (ready), the button clicked empties the frame (posting, what it held kept), the game's
        # chat line done; taken out before: cancelled; a red line while posting: failed
        s = self.start()
        s.lua.execute(AH_PANEL + rb"""
AuctionHouseFrame:Hide()
C_AuctionHouse = {}
C_Item.DoesItemExist = function(loc) return type(loc) == "table" end
C_Item.GetItemID = function(loc) return loc.id end
local sf = CreateFrame("Frame", nil, AuctionHouseFrame)
AuctionHouseFrame.CommoditiesSellFrame = sf
sf.PostButton = CreateFrame("Button", nil, sf)
sf.PriceInput = CreateFrame("Frame", nil, sf)
sf.PriceInput.GetAmount = function() return __unit end
__qty, __unit = 2, 8
sf.GetItem = function(self) return __loc end
sf.GetQuantity = function() return __qty end
sf.GetTotalPrice = function() return __loc and __qty * __unit or 100 end
sf.GetDuration = function() return 2 end
sf.GetDepositAmount = function() return __loc and 1 or 0 end
sf.CanPostItem = function() if not __loc then return false, "No item" end if __wait then return false, "Too fast" end return true end
sf.UpdatePostButtonState = function(self) self.PostButton:SetEnabled((self:CanPostItem())) end
sf.UpdateTotalPrice = function() end
sf.SetItem = function(self, loc) __loc = loc self:UpdatePostButtonState() end
sf.PostItem = function(self) __posted = true self:SetItem(nil) end
sf.PostButton:SetEnabled(false)
""")
        s.fire("ADDON_LOADED", "Blizzard_AuctionHouseUI")
        s.fire("AUCTION_HOUSE_SHOW")
        s.lua.execute(b"AuctionHouseFrame:Show() AuctionHouseFrame.displayMode = { 'CommoditiesSellFrame', 'CommoditiesSellList' }")
        s.run(0.05)
        def state():
            ws = self.call(s, "guide.state")["windows"]
            return next(w for w in ws if w["name"] == "AuctionHouseFrame")["state"]
        def last():
            return py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))[-1]
        self.assertNotIn("sell", state())                                          # nothing in it
        # a stack right-clicked in: the frame asks the going price, its button grey
        s.lua.execute(b"__wait = true AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 271893 })")
        s.run(0.05)
        self.assertEqual((last()["by"], last()["to"]["state"]["sell"]),
                         ("CommoditiesSellFrame:SetItem", {"n": 1, "itemID": 271893, "quantity": 2, "unitPrice": 8,
                          "total": 16, "duration": 2, "deposit": 1, "phase": "pricing", "reason": "Too fast"}))
        # the price came: lit
        s.lua.execute(b"__wait = false AuctionHouseFrame.CommoditiesSellFrame:UpdatePostButtonState()")
        s.run(0.05)
        self.assertEqual((last()["by"], last()["to"]["state"]["sell"]["phase"]),
                         ("CommoditiesSellFrame:UpdatePostButtonState", "ready"))
        # the quantity typed: kept, no change of its own
        n = len(py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items")))
        s.lua.execute(b"__qty = 1 AuctionHouseFrame.CommoditiesSellFrame:UpdateTotalPrice()")
        s.run(0.05)
        self.assertEqual(len(py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))), n)
        # a wait for this post's end, then the create button: the frame empties at once, what it held kept
        cond = "{ window = 'AuctionHouseFrame', state = { sell = { n = 1, ended = true } } }"
        self.assertIn("wait", self.call(s, "guide.wait", "{ ['until'] = " + cond + ", timeout = 10 }"))
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:PostItem()")
        s.run(0.05)
        # (K4b: one read a frame, named by its first wake - SetItem's hook, which runs inside PostItem before PostItem's)
        self.assertEqual((last()["by"], last()["to"]["state"]["sell"]),
                         ("CommoditiesSellFrame:SetItem", {"n": 1, "itemID": 271893, "quantity": 1, "unitPrice": 8,
                          "total": 8, "duration": 2, "deposit": 1, "phase": "posting"}))
        self.assertEqual(py(s.lua.eval(b"#WuxianKit.UITree:Waits()")), 1)
        # the game's chat line: done
        s.lua.execute("ChatFrame2:AddMessage('已开始拍卖。')".encode())   # (this file's ChatFrame1 is a frame of its own)
        s.run(0.05)
        self.assertEqual((last()["by"], last()["to"]["state"]["sell"]["phase"], last()["to"]["state"]["sell"]["ended"]),
                         ("ERR_AUCTION_STARTED", "done", True))
        self.assertEqual(py(s.lua.eval(b"#WuxianKit.UITree:Waits()")), 0)
        # the next, taken out before posting: cancelled
        s.lua.execute(b"__qty = 2 AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 4304 })")
        s.run(0.05)
        self.assertEqual((state()["sell"]["n"], state()["sell"]["phase"]), (2, "ready"))
        # another stack put in over it: that one cancelled (a change of its own), the new one the next
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 2589 })")
        s.run(0.05)
        items = py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))
        self.assertEqual([(i["by"], i["to"]["state"]["sell"]["n"], i["to"]["state"]["sell"]["itemID"],
                           i["to"]["state"]["sell"]["phase"]) for i in items[-2:]],
                         [("CommoditiesSellFrame:SetItem", 2, 4304, "cancelled"), ("CommoditiesSellFrame:SetItem", 3, 2589, "ready")])
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:SetItem(nil)")
        s.run(0.05)
        self.assertEqual((last()["by"], state()["sell"]["phase"], state()["sell"]["ended"]),
                         ("CommoditiesSellFrame:SetItem", "cancelled", True))
        # a red line while posting: failed, with its text
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 2589 })")
        s.run(0.05)
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:PostItem()")
        s.fire("UI_ERROR_MESSAGE", 1, "Not enough items")
        s.run(0.05)
        self.assertEqual((state()["sell"]["n"], state()["sell"]["phase"], state()["sell"]["reason"]), (4, "failed", "Not enough items"))
        # the game's event answers (no chat line: the chat shows no system lines); the next item put in while the post
        # waits for it starts after that answer, which is a change of its own
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 2589 })")
        s.run(0.05)
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:PostItem()")
        s.run(0.05)
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 4306 })")
        s.run(0.05)
        self.assertEqual((state()["sell"]["n"], state()["sell"]["phase"]), (5, "posting"))
        s.fire("AUCTION_HOUSE_AUCTION_CREATED")
        self.assertEqual((last()["by"], last()["to"]["state"]["sell"]["n"], last()["to"]["state"]["sell"]["phase"]),
                         ("AUCTION_HOUSE_AUCTION_CREATED", 5, "done"))
        s.run(1.1)
        self.assertEqual((state()["sell"]["n"], state()["sell"]["itemID"], state()["sell"]["phase"]), (6, 4306, "ready"))
        # no answer at all (a warning the player said no to): stopped once 5 s went by and the next one is in
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:PostItem()")
        s.run(0.05)
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 2589 })")
        s.run(2)
        self.assertEqual((state()["sell"]["n"], state()["sell"]["phase"]), (6, "posting"))
        s.run(5)
        stops = [i["to"]["state"]["sell"] for i in py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))
                 if i["to"] and "sell" in i["to"].get("state", {})]
        self.assertEqual([(x["n"], x["phase"]) for x in stops[-2:]], [(6, "stopped"), (7, "ready")])
        # forgotten when the auction house closes
        s.lua.execute(b"AuctionHouseFrame.CommoditiesSellFrame:SetItem(nil)")
        s.run(0.05)
        s.fire("AUCTION_HOUSE_CLOSED")
        self.assertNotIn("sell", state())

    def test_bag_slots(self):
        # a bag slot: the item's name is the label, the count only in the data; an empty slot is counted, its data
        # says which slot it is; both take the template's clicks
        s = self.start()
        s.lua.execute(b"local b = place(CreateFrame('Button', 'TestPanelSlot3', TestPanel), 460, 220, 36, 36) "
                      b"b:SetID(3) b.GetBagID = function() return 0 end b.GetItemID = function() end "
                      b"b:CreateFontString():SetText('8')")
        raw = self.raw(s, "TestPanel")
        slots = [n for n in raw.values() if (n.get("data") or {}).get("slot")]
        full = {n["data"]["slot"]: n for n in slots}
        self.assertEqual((full[2]["label"], full[2].get("text"), full[2]["data"], full[2]["clicks"], full[2]["role"]),
                         ("Linen Cloth", None, {"bag": 0, "slot": 2, "itemID": 2589, "count": 12}, CLICKS, "row"))
        self.assertEqual((full[3]["label"], full[3]["text"]), ("Linen Cloth", "8"))   # the screen's count stays its text
        self.assertEqual((full[4].get("label"), full[4]["data"], full[4]["clicks"], full[4]["empty"]),
                         (None, {"bag": 0, "slot": 4, "empty": True}, CLICKS, True))
        win, nodes = self.panel(s)
        self.assertEqual(win["empty"], 1)
        self.assertEqual(sorted(n["data"]["slot"] for n in nodes.values() if (n.get("data") or {}).get("bag") == 0), [2, 3])

    def test_a_merchant(self):
        # a line of goods is a named frame holding a name, an icon button (its id is the index) and a price in buttons:
        # the adapter makes it one row with what the game knows of the thing; its text stays the name on the screen,
        # its label is the game's name, the prices are data; the icon button takes the clicks; an empty line stays out
        s = self.start()
        s.lua.execute(rb"""
            local goods = { { name = "Light Shot", price = 10, stackCount = 200, numAvailable = -1, isUsable = true, isPurchasable = true },
                { name = "|cff1eff00Hunter's Musket|r", price = 1324, stackCount = 1, numAvailable = 2, isUsable = false, isPurchasable = false },
                { name = "Tabard", price = 0, stackCount = 1, numAvailable = -1, isUsable = true, isPurchasable = true, hasExtendedCost = true } }
            C_MerchantFrame = { GetItemInfo = function(i) return goods[i] end, GetBuybackItemID = function(i) return 8170 end }
            function GetMerchantItemID(i) return 2500 + i end
            function GetMerchantItemCostInfo(i) return 1 end
            function GetMerchantItemCostItem(i, k) return 1, 30, nil, "Honor" end
            function GetNumBuybackItems() return 1 end
            function GetBuybackItemInfo(i) if i == 1 then return "Rugged Leather", 1, 500, 20 end end
            MerchantFrame = TestPanel
            for i = 1, 4 do
                local line = place(CreateFrame("Frame", "MerchantItem" .. i, TestPanel), 120, 400 - i * 20, 180, 18)
                line:CreateFontString():SetText(goods[i] and goods[i].name or "")
                local b = place(CreateFrame("Button", "MerchantItem" .. i .. "ItemButton", line), 120, 400 - i * 20, 18, 18)
                b:SetID(i)
                place(CreateFrame("Button", "MerchantItem" .. i .. "MoneyFrameCopperButton", line), 140, 400 - i * 20, 30, 10):SetText("10")
            end
            local back = place(CreateFrame("Frame", "MerchantBuyBackItem", TestPanel), 320, 220, 60, 40)
            place(CreateFrame("Button", "MerchantBuyBackItemItemButton", back), 320, 220, 40, 40)
        """)
        def goods():
            win, nodes = self.panel(s)
            return win, {k: n["data"] for k, n in nodes.items() if n.get("role") == "row" and "Merchant" in k}
        win, rows = goods()
        self.assertEqual(rows["MerchantItem1"], {"merchant": 1, "itemID": 2501, "price": 10, "count": 200})
        self.assertEqual(rows["MerchantItem2"], {"merchant": 2, "itemID": 2502, "price": 1324, "count": 1, "stock": 2,
                                                 "usable": False, "purchasable": False})
        self.assertEqual(rows["MerchantItem3"], {"merchant": 3, "itemID": 2503, "price": 0, "count": 1, "cost": "30 Honor"})
        self.assertEqual(rows["MerchantBuyBackItem"], {"buyback": 1, "itemID": 8170, "price": 500, "count": 20})
        self.assertNotIn("MerchantItem4", rows)
        keys = [n["key"] for n in win["nodes"]]
        self.assertNotIn("MerchantItem1ItemButton", keys)                           # folded into its row
        self.assertNotIn("MerchantItem1MoneyFrameCopperButton", keys)
        raw = self.raw(s, "TestPanel")
        self.assertEqual({k: (raw[k].get("label"), raw[k].get("text")) for k in ("MerchantItem1", "MerchantItem2", "MerchantBuyBackItem")}, {
            "MerchantItem1": ("Light Shot", "Light Shot"),                # the screen: the name the line shows
            "MerchantItem2": ("Hunter's Musket", "Hunter's Musket"),
            "MerchantBuyBackItem": ("Rugged Leather", None)})
        self.assertEqual((raw["MerchantItem1ItemButton"]["clicks"], raw["MerchantBuyBackItemItemButton"]["clicks"]), (CLICKS, CLICKS))
        self.assertNotIn("clicks", raw["MerchantItem1"])
        # the buy-back tab: the same lines show what was sold
        s.lua.execute(b"MerchantFrame.selectedTab = 2")
        rows = goods()[1]
        self.assertEqual(rows["MerchantItem1"], {"buyback": 1, "itemID": 8170, "price": 500, "count": 20})
        self.assertNotIn("MerchantItem2", rows)
        self.assertEqual(self.raw(s, "TestPanel")["MerchantItem1"]["label"], "Rugged Leather")

    def test_dealing_with_a_merchant(self):
        # the merchant's state: the buy-back tab's count and the last deal, judged from that tab: a sale (an item
        # right-clicked in the bags) done when the tab's last line changes, a buy-back done when its line goes; a sale
        # seen only on the tab (an item dropped on the merchant) done at once; a red line failed; another deal first:
        # stopped
        s = self.start()
        s.lua.execute(rb"""
UIPanelWindows.MerchantFrame = { area = "left" }
local mf = place(CreateFrame("Frame", "MerchantFrame", UIParent), 40, 140, 380, 520)
mf:EnableMouse(true)
mf:Hide()
mf.selectedTab = 1
__back = {}
function GetNumBuybackItems() return #__back end
function GetBuybackItemInfo(i) local b = __back[i] if b then return "Item " .. b[1], nil, b[3], b[2] end end
C_MerchantFrame = { GetBuybackItemID = function(i) return __back[i] and __back[i][1] end }
function BuybackItem(i) end
C_Container.UseContainerItem = function(bag, slot) end
local info = C_Item.GetItemInfo
C_Item.GetItemInfo = function(id) if id == 2589 then return "Linen Cloth", nil, 1, 5, 1, "", "", 200, "", nil, 13 end return info(id) end
""")
        s.fire("ADDON_LOADED", "Blizzard_MerchantFrame")
        s.fire("MERCHANT_SHOW")
        s.lua.execute(b"MerchantFrame:Show()")
        s.run(0.05)
        def state():
            ws = self.call(s, "guide.state")["windows"]
            return next(w for w in ws if w["name"] == "MerchantFrame").get("state")
        def last():
            return py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))[-1]
        self.assertIsNone(state())                                          # nothing sold yet
        # an item right-clicked in the bags: selling, what the slot held kept; the tab one longer: sold
        cond = "{ window = 'MerchantFrame', state = { deal = { n = 1, ended = true } } }"
        self.assertIn("wait", self.call(s, "guide.wait", "{ ['until'] = " + cond + ", timeout = 10 }"))
        s.lua.execute(b"C_Container.UseContainerItem(0, 3)")
        s.run(0.05)
        self.assertEqual((last()["by"], last()["to"]["state"]["deal"]),
                         ("UseContainerItem", {"n": 1, "kind": "sell", "bag": 0, "slot": 3, "itemID": 2589, "count": 8,
                                               "price": 104, "phase": "selling"}))
        s.lua.execute(b"__back[1] = { 2589, 8, 104 }")
        s.fire("MERCHANT_UPDATE")
        self.assertEqual((last()["by"], last()["to"]["state"]["buyback"], last()["to"]["state"]["deal"]["phase"],
                          last()["to"]["state"]["deal"]["ended"]), ("MERCHANT_UPDATE", 1, "done", True))
        self.assertEqual(py(s.lua.eval(b"#WuxianKit.UITree:Waits()")), 0)
        # an item dropped on the merchant: only the tab says it, a sale done at once
        s.lua.execute(b"__back[2] = { 7166, 1, 25 }")
        s.fire("MERCHANT_UPDATE")
        self.assertEqual(state()["deal"], {"n": 2, "kind": "sell", "itemID": 7166, "count": 1, "price": 25,
                                           "phase": "done", "ended": True})
        # the buy-back tab: the first line clicked, buying; the line gone: bought back
        s.lua.execute(b"MerchantFrame.selectedTab = 2 BuybackItem(1)")
        s.run(0.05)
        self.assertEqual(state()["deal"], {"n": 3, "kind": "buyback", "index": 1, "itemID": 2589, "count": 8,
                                           "price": 104, "phase": "buying"})
        s.lua.execute(b"table.remove(__back, 1)")
        s.fire("MERCHANT_UPDATE")
        self.assertEqual((state()["buyback"], state()["deal"]["n"], state()["deal"]["phase"]), (1, 3, "done"))
        # not enough money: failed with the red line
        s.lua.execute(b"BuybackItem(1)")
        s.run(0.05)
        s.fire("UI_ERROR_MESSAGE", 51, "You don't have enough money.")
        self.assertEqual((state()["deal"]["n"], state()["deal"]["phase"], state()["deal"]["reason"]),
                         (4, "failed", "You don't have enough money."))
        # twelve lines of the same stack: the tab looks the same after the sale, the bag slot tells it
        s.lua.execute(b"for i = 1, 12 do __back[i] = { 2589, 8, 104 } end __bags[0].items[3] = { itemID = 2589, stackCount = 8 }")
        s.fire("MERCHANT_UPDATE")
        s.lua.execute(b"C_Container.UseContainerItem(0, 3)")
        s.run(0.05)
        s.lua.execute(b"__bags[0].items[3] = nil")
        s.fire("MERCHANT_UPDATE")
        self.assertEqual((state()["deal"]["kind"], state()["deal"]["phase"]), ("sell", "done"))
        # a buy-back whose line went before the next was clicked, with no MERCHANT_UPDATE read between: its end is told
        # as a change of its own
        s.lua.execute(b"BuybackItem(12)")
        s.run(0.05)
        n = state()["deal"]["n"]
        s.lua.execute(b"__back[12] = nil BuybackItem(1)")
        s.run(0.05)
        ends = [i["to"]["state"]["deal"] for i in py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))[-2:]]
        self.assertEqual([(d["n"], d["phase"]) for d in ends], [(n, "done"), (n + 1, "buying")])
        s.lua.execute(b"for i = 2, 12 do __back[i] = nil end")
        s.fire("MERCHANT_UPDATE")
        # clicked twice before the answer: the first stopped, as its own change
        s.lua.execute(b"BuybackItem(1) BuybackItem(1)")
        s.run(0.05)
        ends = [i["to"]["state"]["deal"] for i in py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))[-2:]]
        self.assertEqual([(d["n"], d["phase"]) for d in ends], [(9, "stopped"), (10, "buying")])
        # forgotten when the merchant closes
        s.fire("MERCHANT_CLOSED")
        self.assertEqual(state(), {"buyback": 1})

    def test_taking_from_the_mail(self):
        # the mailbox's state: the inbox, the letter open, and the last take, done when the mail shows it gone (the
        # slot empty, the letter gone), failed on a red line; a letter's last item deletes it, the next ones move up
        s = self.start()
        s.lua.execute(rb"""
UIPanelWindows.MailFrame = { area = "left" }
local mf = place(CreateFrame("Frame", "MailFrame", UIParent), 40, 140, 380, 520)
mf:EnableMouse(true)
mf:Hide()
InboxFrame = CreateFrame("Frame", "InboxFrame", mf)
InboxFrame.pageNum = 1
OpenMailFrame = place(CreateFrame("Frame", "OpenMailFrame", UIParent), 430, 140, 380, 520)
OpenMailFrame:Hide()
OpenMailFrame.Update = function() end
-- two letters: one of two stacks and 50 silver, one of a stack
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
""")
        s.fire("ADDON_LOADED", "Blizzard_MailFrame")
        s.fire("MAIL_SHOW")
        s.lua.execute(b"MailFrame:Show() InboxFrame.openMailID = 1 OpenMailFrame:Show()")
        s.run(0.05)
        def state():
            ws = self.call(s, "guide.state")["windows"]
            return next(w for w in ws if w["name"] == "MailFrame")["state"]
        def last():
            return py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))[-1]
        self.assertEqual(state(), {"inbox": 2, "total": 2, "page": 1, "open": {"mail": 1, "attachments": 2, "money": 5000}})
        # an attachment clicked: taking, what it held kept; a wait for it; the slot emptied: done
        cond = "{ window = 'MailFrame', state = { take = { n = 1, ended = true } } }"
        self.assertIn("wait", self.call(s, "guide.wait", "{ ['until'] = " + cond + ", timeout = 10 }"))
        s.lua.execute(b"TakeInboxItem(1, 1)")
        s.run(0.05)
        self.assertEqual((last()["by"], last()["to"]["state"]["take"]),
                         ("TakeInboxItem", {"n": 1, "mail": 1, "slot": 1, "itemID": 14047, "count": 20, "phase": "taking"}))
        s.lua.execute(b"__mail[1].items[1] = nil")
        s.fire("MAIL_SUCCESS")
        self.assertEqual((last()["by"], last()["to"]["state"]["take"]["phase"], last()["to"]["state"]["take"]["ended"]),
                         ("MAIL_SUCCESS", "done", True))
        self.assertEqual(py(s.lua.eval(b"#WuxianKit.UITree:Waits()")), 0)
        # the money: done when the letter shows none
        s.lua.execute(b"TakeInboxMoney(1)")
        s.run(0.05)
        self.assertEqual(state()["take"], {"n": 2, "mail": 1, "money": 5000, "phase": "taking"})
        s.lua.execute(b"__mail[1].money = 0 OpenMailFrame:Update()")
        s.run(0.05)
        self.assertEqual((last()["by"], state()["take"]["phase"]), ("OpenMailFrame:Update", "done"))
        # the letter's last item: the letter deleted, the next one moves up (the same slot now holds another item)
        s.lua.execute(b"TakeInboxItem(1, 2)")
        s.run(0.05)
        s.lua.execute(b"table.remove(__mail, 1) __mail[1].items[2] = { 2589, 5 } OpenMailFrame:Hide()")
        s.fire("MAIL_INBOX_UPDATE")
        # (K4b: one read a frame, named by its first wake - the letter hiding, before the event)
        self.assertEqual((last()["by"], state()["take"]["n"], state()["take"]["phase"]), ("OpenMailFrame:OnHide", 3, "done"))
        self.assertEqual(state()["inbox"], 1)
        self.assertNotIn("open", state())
        # a whole letter (shift-clicked in the inbox), the bags full: failed, with the red line
        s.lua.execute(b"AutoLootMailItem(1)")
        s.run(0.05)
        self.assertEqual(state()["take"], {"n": 4, "mail": 1, "whole": True, "attachments": 2, "money": 0, "phase": "taking"})
        s.fire("UI_ERROR_MESSAGE", 51, "Inventory is full.")
        self.assertEqual((state()["take"]["phase"], state()["take"]["reason"]), ("failed", "Inventory is full."))
        # shift-clicked twice: the first, stopped after one item, ends first (done, partial), as its own change
        s.lua.execute(b"AutoLootMailItem(1)")
        s.run(0.05)
        s.lua.execute(b"__mail[1].items[1] = nil AutoLootMailItem(1)")
        s.run(0.05)
        ends = [i["to"]["state"]["take"] for i in py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))[-2:]]
        self.assertEqual([(t["n"], t["phase"], t.get("partial"), t.get("ended")) for t in ends],
                         [(5, "done", True, True), (6, "taking", None, None)])
        # an attachment clicked twice before the first came: the first stopped
        s.lua.execute(b"TakeInboxItem(1, 2) TakeInboxItem(1, 2)")
        s.run(0.05)
        ends = [i["to"]["state"]["take"] for i in py(s.lua.eval(b"WuxianKit.UITree:Changes(0, { 'windows' }).items"))[-3:]]
        self.assertEqual([(t["n"], t["phase"]) for t in ends], [(6, "stopped"), (7, "stopped"), (8, "taking")])
        # forgotten when the mailbox closes
        s.fire("MAIL_CLOSED")
        s.lua.execute(b"MailFrame:Hide()")
        s.lua.execute(b"MailFrame:Show()")
        self.assertNotIn("take", state())

    def test_the_mailbox(self):
        # an inbox line is called by its subject, who sent it and the money are data; a letter's attachments and the
        # ones being sent are named items with the count in the data; an empty attachment slot says which one it is
        s = self.start()
        s.lua.execute(rb"""
            InboxFrame = { pageNum = 1, openMailID = 1 }
            function GetInboxHeaderInfo(i) if i == 1 then return nil, nil, "Karus", "Your auction sold", 9500, 0, 3, 1, true end end
            function GetInboxItem(m, a) if a == 1 then return "Linen Cloth", 2589, nil, 12 end end
            function GetSendMailItem(a) if a == 2 then return "Copper Dagger", 7166, nil, 1 end end
            local line = place(CreateFrame("Frame", "MailItem1", TestPanel), 120, 400, 300, 40)
            line:CreateFontString():SetText("Your auction sold")
            place(CreateFrame("Button", "MailItem1Button", line), 120, 400, 36, 36).index = 1
            for i = 1, 2 do
                place(CreateFrame("Button", "OpenMailAttachmentButton" .. i, TestPanel), 120 + i * 40, 300, 36, 36):SetID(i)
                place(CreateFrame("Button", "SendMailAttachment" .. i, TestPanel), 120 + i * 40, 250, 36, 36)
            end
        """)
        raw = self.raw(s, "TestPanel")
        got = {k: (raw[k].get("label"), raw[k]["data"], raw[k]["role"] if not raw[k].get("empty") else "empty") for k in (
            "MailItem1", "OpenMailAttachmentButton1", "OpenMailAttachmentButton2", "SendMailAttachment1", "SendMailAttachment2")}
        self.assertEqual(got, {
            "MailItem1": ("Your auction sold", {"mail": 1, "sender": "Karus", "subject": "Your auction sold", "items": 1,
                                                "read": True, "money": 9500}, "row"),
            "OpenMailAttachmentButton1": ("Linen Cloth", {"mail": 1, "attach": 1, "itemID": 2589, "count": 12}, "row"),
            "OpenMailAttachmentButton2": (None, {"mail": 1, "attach": 2, "empty": True}, "empty"),
            "SendMailAttachment1": (None, {"attach": 1, "empty": True}, "empty"),
            "SendMailAttachment2": ("Copper Dagger", {"attach": 2, "itemID": 7166, "count": 1}, "row")})
        self.assertEqual(raw["MailItem1"]["text"], "Your auction sold")

    HUD = rb"""
        -- the player's and the target's frame (the target's target inside it), an action bar of three buttons (a
        -- spell, an item, an empty one), the bags' bar (the backpack and a slot with no bag)
        function UnitExists(u) return u == "player" or (__target ~= nil and (u == "target" or u == "targettarget")) end
        local name, guid, level = UnitName, UnitGUID, UnitLevel
        function UnitName(u)
            if u == "target" then return __target.name end
            if u == "targettarget" then return "<secret>x" end
            return name(u)
        end
        function UnitGUID(u)
            if u == "target" then return "Creature-0-9735-1-4006220-3309-E71F4166AA" end
            if u == "targettarget" then return "Player-1-00000002" end
            return guid(u)
        end
        function UnitLevel(u) if u == "target" then return -1 end if u == "targettarget" then return 60 end return level(u) end
        function UnitHealth(u) return "<secret>h" end
        function UnitHealthMax(u) return 400 end
        function UnitIsDeadOrGhost(u) return u == "target" end
        PlayerFrame = place(CreateFrame("Button", "PlayerFrame", UIParent), 20, 660, 230, 100)
        PlayerFrame.unit = "player"
        PlayerFrame:EnableMouse(true)
        TargetFrame = place(CreateFrame("Button", "TargetFrame", UIParent), 260, 660, 230, 100)
        TargetFrame.unit = "target"
        TargetFrame:EnableMouse(true)
        TargetFrame:Hide()
        local tot = place(CreateFrame("Button", "TargetFrameToT", TargetFrame), 380, 620, 120, 50)
        tot.unit = "targettarget"
        MainActionBar = place(CreateFrame("Frame", "MainActionBar", UIParent), 0, 0, 560, 45)
        MainActionBar:EnableMouse(true)
        for i = 1, 3 do
            local box = place(CreateFrame("Frame", "MainActionBarButtonContainer" .. i, MainActionBar), (i - 1) * 46, 0, 45, 45)
            local b = place(CreateFrame("CheckButton", "ActionButton" .. i, box), (i - 1) * 46, 0, 45, 45)
            b.action, b.commandName = 72 + i, "ACTIONBUTTON" .. i
            b:EnableMouse(true)
            b:CreateFontString():SetText(tostring(i))           -- the key, as the button shows it
        end
        __actions = { [73] = { "spell", 78 }, [74] = { "item", 117 } }
        function HasAction(slot) return __actions[slot] ~= nil end
        function GetActionInfo(slot) local a = __actions[slot] if a then return a[1], a[2] end end
        C_Spell.GetSpellName = function(id) return id == 78 and "Heroic Strike" or nil end
        C_Item.GetItemNameByID = function(id) return id == 117 and "Tough Jerky" or nil end
        function GetBindingKey(command) return command:match("%d+$") end
        function GetActionCount(slot) return 5 end
        -- the game's raw values: 73 cannot be used for want of rage and its target is out of range; 74 has no range
        function IsUsableAction(slot) return slot == 74, slot == 73 end
        function IsActionInRange(slot) if slot == 73 then return false end end
        function GetActionCooldown(slot) if slot == 74 then return GetTime() - 2, 10 end return 0, 0 end
        BagsBar = place(CreateFrame("Frame", "BagsBar", UIParent), 700, 0, 300, 45)
        local pack = place(CreateFrame("Button", "MainMenuBarBackpackButton", BagsBar), 950, 0, 45, 45)
        pack.GetBagID = function() return 0 end
        pack.GetItemID = function() end
        local none = place(CreateFrame("Button", "CharacterBag0Slot", BagsBar), 900, 0, 45, 45)
        none.GetBagID = function() return 3 end
        none.GetItemID = function() end
        none:SetID(31)
        C_Container.GetContainerNumSlots = function(bag) return bag == 0 and 16 or 0 end
        C_Container.GetContainerNumFreeSlots = function(bag) return bag == 0 and 4 or 0 end
        C_Container.GetBagName = function(bag) return bag == 0 and "Backpack" or nil end
    """

    def hud(self, s, **kw):
        args = ", ".join(f"{k} = {v}" for k, v in kw.items())
        tree = self.call(s, "guide.tree", "{ " + args + " }")
        return tree, {h["name"]: h for h in tree.get("hud") or []}

    def test_the_hud(self):
        # what is always on the screen (the unit frames, the action bars, the bags' bar) is given beside the windows
        s = self.start()
        self.assertNotIn("hud", self.call(s, "guide.tree"))                         # none of it is there
        s.lua.execute(self.HUD)
        tree, hud = self.hud(s)
        self.assertEqual([w["name"] for w in tree["windows"]], ["TestPanel"])       # no window among it
        self.assertEqual(list(hud), ["PlayerFrame", "MainActionBar", "BagsBar"])    # the target's frame does not show
        # the player's frame: who it shows (the name its label, the level only in the data); a health that cannot be
        # read is left out
        me = hud["PlayerFrame"]["nodes"][0]
        self.assertEqual((me["key"], me["data"]), ("PlayerFrame", {
            "unit": "player", "kind": "player", "name": "Wuxian Forever", "level": 8, "class": "PRIEST"}))
        self.assertEqual(self.raw(s, "PlayerFrame")["PlayerFrame"]["label"], "Wuxian Forever")
        # an action button: what it holds; its key and what changes all the time only in the data, as the game gives
        # it (not usable, not enough power, out of range); an empty one counted
        bar = hud["MainActionBar"]
        rows = {n["key"]: n["data"] for n in bar["nodes"] if n.get("role") == "row"}
        self.assertEqual(rows, {
            "ActionButton1": {"action": 73, "kind": "spell", "id": 78, "bind": "1", "usable": False, "nopower": True,
                              "inrange": False},
            "ActionButton2": {"action": 74, "kind": "item", "id": 117, "bind": "2", "count": 5, "cooldown": 8}})
        self.assertEqual((bar["rows"], bar["empty"]), (2, 1))
        # the label is the name alone, the text what the button shows (its key); the empty one says which slot; all
        # three take the template's clicks
        raw = self.raw(s, "MainActionBar")
        self.assertEqual({k: (raw[k].get("label"), raw[k].get("text"), raw[k]["clicks"]) for k in ("ActionButton1", "ActionButton2", "ActionButton3")}, {
            "ActionButton1": ("Heroic Strike", "1", CLICKS), "ActionButton2": ("Tough Jerky", "2", CLICKS),
            "ActionButton3": (None, "3", CLICKS)})
        self.assertEqual((raw["ActionButton3"]["empty"], raw["ActionButton3"]["data"]), (True, {"action": 75, "bind": "3", "empty": True}))
        # the bags' bar: a bag by its name, its size and free slots in the data; a slot with no bag is counted, says
        # which bag it would be, and is no bag slot holding nothing
        bags = hud["BagsBar"]
        self.assertEqual([n["data"] for n in bags["nodes"] if n.get("role") == "row"], [{"bag": 0, "size": 16, "free": 4}])
        self.assertEqual(bags["empty"], 1)
        raw = self.raw(s, "BagsBar")
        self.assertEqual(raw["MainMenuBarBackpackButton"]["label"], "Backpack")
        self.assertEqual((raw["CharacterBag0Slot"]["empty"], raw["CharacterBag0Slot"]["data"]), (True, {"bag": 3, "empty": True}))
        # one of it by name, none of it, and finding in it (after the windows)
        tree, hud = self.hud(s, window="'MainActionBar'")
        self.assertEqual((tree["windows"], list(hud)), ({}, ["MainActionBar"]))
        self.assertNotIn("hud", self.call(s, "guide.tree", "{ hud = false }"))
        found = [(n["window"], n["key"]) for n in self.call(s, "guide.find", "{ role = 'row' }")]
        wins = [w for w, _ in found]
        self.assertEqual(wins[:wins.count("TestPanel")], ["TestPanel"] * wins.count("TestPanel"))
        self.assertIn(("MainActionBar", "ActionButton1"), found)
        self.assertIn(("BagsBar", "MainMenuBarBackpackButton"), found)
        # watching: a press on a bar counts as an operation, the bar does not become the current window; a target
        # taken is told, its frame holding the target's target as a row (its name unreadable); so is the target lost
        self.call(s, "guide.tree", "{ watch = 30 }")
        s.lua.execute(b"__foci = { ActionButton1 }")
        s.fire("GLOBAL_MOUSE_DOWN", b"LeftButton")
        s.fire("GLOBAL_MOUSE_UP", b"LeftButton")
        s.run(1)
        self.assertEqual(py(s.lua.eval(b"WuxianKit.UITree.watch.ops")), 1)
        self.assertEqual(py(s.lua.eval(b"WuxianKit.UITree.watch.panel:GetName()")), "TestPanel")
        s.lua.execute(b"__target = { name = 'Karus' } TargetFrame:Show()")
        s.run(1)
        self.assertEqual(self.ui(s)[-1], {"kind": "open", "window": "TargetFrame", "op": 1})
        target = self.hud(s)[1]["TargetFrame"]["nodes"]
        self.assertEqual(target[0]["data"], {"unit": "target", "kind": "npc", "id": 3309, "name": "Karus", "level": -1,
                                             "dead": True})
        tot = [n for n in target if n["key"] == "TargetFrameToT"][0]
        self.assertEqual((tot["role"], tot.get("text"), tot["secret"], tot["data"]),
                         ("row", None, True, {"unit": "targettarget", "kind": "player", "level": 60}))
        raw = self.raw(s, "TargetFrame")
        self.assertEqual((raw["TargetFrame"]["label"], raw["TargetFrameToT"].get("label")), ("Karus", None))
        s.lua.execute(b"__target = nil TargetFrame:Hide()")
        s.run(1)
        self.assertEqual(self.ui(s)[-1], {"kind": "close", "window": "TargetFrame", "op": 1})
        # 界面树 lists it after the windows, folded; opened, a button shows what it holds
        s.g("SlashCmdList")[b"WUXIANKIT"](b"tree")
        s.run(1)
        win = s.g("WuxianKitUITree")
        roots = py(s.lua.eval(b"(function() local out = {} for _, l in ipairs(WuxianKitUITree.lines()) do "
                              b"if l.kind == 'root' then out[#out + 1] = l.r.name end end return out end)()"))
        self.assertEqual(roots, ["TestPanel", "PlayerFrame", "MainActionBar", "BagsBar"])
        rows = [win[b"rows"][i] for i in range(1, 22) if win[b"rows"][i][b"shown"]]
        bar = [r for r in rows if "MainActionBar" in r[b"text"][b"text"].decode()][0]
        self.assertNotIn("Heroic Strike", " ".join(r[b"text"][b"text"].decode() for r in rows))
        click(bar[b"fold"])
        s.run(1)
        rows = [win[b"rows"][i] for i in range(1, 22) if win[b"rows"][i][b"shown"]]
        self.assertIn('"Heroic Strike"', " ".join(r[b"text"][b"text"].decode() for r in rows))

    # the stance bar, the micro menu and the minimap (UTF-8: the micro menu's tooltips are this client's)
    MORE = """
        StanceBar = place(CreateFrame("Frame", "StanceBar", UIParent), 0, 50, 90, 30)
        for i = 1, 2 do place(CreateFrame("CheckButton", "StanceButton" .. i, StanceBar), (i - 1) * 31, 50, 30, 30) end
        function GetShapeshiftFormInfo(i) return nil, i == 2, true, 2456 + i end
        C_Spell.GetSpellName = function(id) return id == 2457 and "Battle Stance" or nil end
        MicroMenuContainer = place(CreateFrame("Frame", "MicroMenuContainer", UIParent), 600, 50, 300, 40)
        MicroMenu = place(CreateFrame("Frame", "MicroMenu", MicroMenuContainer), 600, 50, 300, 40)
        for i, b in ipairs({ { "CharacterMicroButton", "角色信息 |cffffd200(C)|r" }, { "QuestLogMicroButton", "<secret>t" },
            { "StoreMicroButton", "商城" } }) do
            place(CreateFrame("Button", b[1], MicroMenu), 600 + (i - 1) * 30, 50, 28, 38).tooltipText = b[2]
        end
        MinimapCluster = place(CreateFrame("Frame", "MinimapCluster", UIParent), 820, 560, 200, 200)
        MinimapCluster:EnableMouse(true)
        UIPanelWindows.MinimapCluster = {}                -- what would make it a window: pinned, it is none
        local zone = place(CreateFrame("Button", "MinimapZoneText", MinimapCluster), 840, 740, 160, 16)
        zone:SetText("Elwynn Forest")
    """.encode("utf-8")

    def test_stances_micro_menu_minimap(self):
        s = self.start()
        s.lua.execute(self.MORE)
        tree, hud = self.hud(s)
        self.assertEqual([w["name"] for w in tree["windows"]], ["TestPanel"])        # the minimap is no window
        self.assertEqual(list(hud), ["StanceBar", "MicroMenuContainer", "MinimapCluster"])
        # a stance: its spell's name the label, the one in use selected; one with no readable name has no label
        self.assertEqual([n["data"] for n in hud["StanceBar"]["nodes"] if n.get("role") == "row"],
                         [{"stance": 1, "id": 2457}, {"stance": 2, "id": 2458}])
        raw = self.raw(s, "StanceBar")
        self.assertEqual([(raw[k].get("label"), raw[k].get("selected")) for k in ("StanceButton1", "StanceButton2")],
                         [("Battle Stance", None), (None, True)])
        # the micro menu: one row a button; the label is the tooltip without its key, the key data.bind; a tooltip
        # with no key gives the name alone, a secret one nothing
        self.assertEqual(hud["MicroMenuContainer"]["rows"], 3)
        raw = self.raw(s, "MicroMenuContainer")
        self.assertEqual({k: (raw[k].get("label"), raw[k].get("data"), raw[k]["role"]) for k in (
            "CharacterMicroButton", "QuestLogMicroButton", "StoreMicroButton")}, {
            "CharacterMicroButton": ("角色信息", {"bind": "C"}, "row"),
            "QuestLogMicroButton": (None, None, "row"),
            "StoreMicroButton": ("商城", None, "row")})
        # the minimap: read like the rest of the HUD
        self.assertIn("Elwynn Forest", [n.get("text") for n in hud["MinimapCluster"]["nodes"]])


if __name__ == "__main__":
    unittest.main()
