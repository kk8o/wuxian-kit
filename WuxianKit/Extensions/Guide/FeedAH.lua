-- 界面树的拍卖行 (the UI tree's auction house): the window's own state as T:Panel("AuctionHouseFrame") gives it - the
-- search as it is set, the searches sent and what came back, buying a commodity, posting - and the hooks that read it
-- again. Buying and posting are machines of the core (guide.buy, guide.sell) written with the guide's effects helper
-- (Effects.lua); the readers it shares are T.Feed (Adapters.lua).
local _, ns = ...
WuxianKit:Extension("guide")                 -- (its window: run alone, as a hot reload runs it, what it hears
local T = WuxianKit.UITree                   -- takes the place of what it heard before)
local F, E = T.Feed, T.Effects
local isS, Plain, Yes, Name, Shown, Num = F.isS, F.Plain, F.Yes, F.Name, F.Shown, F.Num
local Again, Valid, Hear, guide = F.Again, F.Valid, F.Hear, F.guide

local L = WuxianKit:Words {
	zhCN = { BUY = "拍卖行购买", SELL = "拍卖行寄售" },
	enUS = { BUY = "Auction house purchase", SELL = "Auction house post" },
}

-- the hooks on Blizzard's frames stay for the session (hooksecurefunc, HookScript): set once, they call A's functions,
-- which each load of this file sets anew (a hot reload hooks nothing twice: a purchase would begin twice)
local A = ns.feedAH or { hooked = setmetatable({}, { __mode = "k" }) }
ns.feedAH = A

-- the auction house as it is set: the search text, the category picked on the left, the level range and the filters
-- (Enum.AuctionHouseFilter's names, as the game keeps them on the filter button), whether they differ from the default
-- (the little x by the filter button shows), and what it displays (its displayMode: the parts showing). A player who
-- opens it again finds the last search's settings: this is what to read before telling them how to start afresh
local FILTER_NAMES
local function FilterName(v)
	if not FILTER_NAMES then
		FILTER_NAMES = {}
		for k, x in pairs(Enum and Enum.AuctionHouseFilter or {}) do FILTER_NAMES[x] = k end
	end
	return FILTER_NAMES[v] or v
end

-- the searches the auction house sent, and what came back. The game tells when results come (..._RESULTS_UPDATED, then
-- ..._ADDED as more pages come) but not that a search went out: the functions that send one are hooked (they only
-- record). Each step reads the window again at once, with the event or the function as its by: a search sent is one
-- change of the window (searching), its results another (the search done). Forgotten when the auction house closes
local search = { browse = false, item = false }  -- browse = { searching, count?, failed? }; item = { itemKey, itemID, searching }
-- each search's number, counted up for the whole session (closing the auction house does not reset them): read it,
-- then wait for the next one to be done, and an earlier search's results, still there, cannot end the wait
local queries = { browse = 0, item = 0 }


local function BrowseCount()
	local ok, list = pcall(C_AuctionHouse.GetBrowseResults)
	return ok and type(list) == "table" and not isS(list) and #list or 0
end

local hookedAH = false
local function HookAH()
	if hookedAH or type(C_AuctionHouse) ~= "table" then return end
	hookedAH = true
	local function On(name, fn)
		if type(C_AuctionHouse[name]) == "function" then hooksecurefunc(C_AuctionHouse, name, fn) end
	end
	On("SendBrowseQuery", function()
		queries.browse = queries.browse + 1
		search.browse = { searching = true }
		Again("SendBrowseQuery")
	end)
	On("RequestMoreBrowseResults", function()        -- the list scrolled to its end: the next page
		if search.browse then search.browse.searching = true end
		Again("RequestMoreBrowseResults")
	end)
	local function Item(by)
		return function(itemKey)
			local key = type(itemKey) == "table" and not isS(itemKey) and itemKey or nil
			queries.item = queries.item + 1
			search.item = { itemKey = key, itemID = key and Num(key.itemID), searching = true }
			Again(by)
		end
	end
	On("SendSearchQuery", Item("SendSearchQuery"))
	On("RefreshItemSearchResults", Item("RefreshItemSearchResults"))
	On("RefreshCommoditySearchResults", function(itemID)
		queries.item = queries.item + 1
		search.item = { itemID = Num(itemID), searching = true }
		Again("RefreshCommoditySearchResults")
	end)
end

Hear("AUCTION_HOUSE_SHOW", function() HookAH() end)
-- closed: the searches forgotten before the machines' close (below) reads the window, then read once more
if Valid("AUCTION_HOUSE_CLOSED") then
	guide:On("AUCTION_HOUSE_CLOSED", function() search = { browse = false, item = false } end)
end
for _, event in ipairs({ "AUCTION_HOUSE_BROWSE_RESULTS_UPDATED", "AUCTION_HOUSE_BROWSE_RESULTS_ADDED" }) do
	Hear(event, function()
		search.browse = { searching = false, count = BrowseCount() }
	end)
end
Hear("AUCTION_HOUSE_BROWSE_FAILURE", function()
	search.browse = { searching = false, count = 0, failed = true }
end)
for _, event in ipairs({ "ITEM_SEARCH_RESULTS_UPDATED", "ITEM_SEARCH_RESULTS_ADDED", "COMMODITY_SEARCH_RESULTS_UPDATED",
	"COMMODITY_SEARCH_RESULTS_ADDED" }) do
	Hear(event, function()
		if search.item then search.item.searching = false end
	end)
end

local function Lit(b) return Shown(b) and b.IsEnabled and Yes(b:IsEnabled()) or false end

-- buying a commodity (guide.buy), read from its dialog (AuctionHouseFrame.BuyDialog) as the player sees it: a run
-- begins as it shows, with its buy button grey (quote: the price asked of the server), the button lit (confirm), grey
-- again (buying: 立即购买 clicked), then closed: done when it closed while buying (the game closes it once the purchase
-- went through), cancelled when it closed before. A notice in it with only its okay button (the price gone, the
-- purchase refused): failed, reason refused - its detail unavailable before buying, the notice after. It hears no red
-- line (seen in the game: the server may send a red 内部拍卖错误 just after a purchase that went through, the money
-- taken, the item in the bags)
local function Notice(d)
	local nf = d.Notification
	if not Shown(nf) or not nf.GetRegions then return nil end
	for _, r in ipairs({ nf:GetRegions() }) do
		if r.GetObjectType and r:GetObjectType() == "FontString" and Shown(r) then
			local text = r:GetText()
			if Plain(text) and text ~= "" then return Name(text) end
		end
	end
end

local function Dialog()
	local ah = AuctionHouseFrame
	return type(ah) == "table" and ah.BuyDialog or nil
end

local Buy
local function BuyLook(m)
	local d = Dialog()
	if not Shown(d) then
		-- closed: its OnHide says how it ended. But one closed while the UI was put away (Alt+Z) had none (it was not
		-- visible): closed while buying, the purchase went through (a refusal keeps it open, its okay button shown)
		if m.state == "buying" then m:Done(nil, "unseen") end
		return
	end
	local pf = d.PriceFrame
	if Shown(pf) and pf.GetAmount then
		local ok, amount = pcall(pf.GetAmount, pf)
		if ok and Num(amount) then m:Publish("total", Num(amount)) end
	end
	local notice = Notice(d)
	if notice then m:Publish("notice", notice) end
	if Shown(d.OkayButton) and not Shown(d.BuyNowButton) then
		local detail = "unavailable"                 -- (the price gone before buying; after, the notice says why)
		if m.state == "buying" then detail = notice end
		m:Fail("refused", detail)
	elseif Lit(d.BuyNowButton) then
		m.data.lit = true
		if m.state ~= "confirm" then m:Post("lit") end
	elseif m.data.lit and m.state ~= "buying" then
		m:Post("grey")
	end
end

local function Dismissed() E.Cancel(Buy, "dialog closed") end

Buy = E.Define("buy", {
	window = "AuctionHouseFrame", key = "buy", fields = { "itemID", "total", "notice" },
	title = L"BUY",
	doc = "a commodity bought at the auction house, from its dialog showing to its closing: quote (the price asked), "
		.. "confirm (立即购买 lit), buying (clicked); done when the dialog closes while buying, cancelled before, "
		.. "failed (refused) when it shows only its okay button; one buying whose dialog closed with the UI put away "
		.. "(Alt+Z, no OnHide): done, detail unseen, at the next read, the next dialog or the auction house closing. "
		.. "pub: itemID, total, notice",
	-- shown again while it goes on: the whole UI back from Alt+Z, the same run. But while buying: the purchase went
	-- through with the UI put away (Alt+Z) and the game closed the dialog then - no OnHide, as it was not visible -, and
	-- this is the next purchase's dialog: the one before is done (detail unseen), as when it closes while buying
	preempt = function(m)
		if m.state == "buying" then return "done", "unseen" end
		return "keep"
	end,
	closing = true,                                  -- (the auction house closed: a look first, as above)
	initial = "quote",
	states = {
		quote = { on = { look = BuyLook, lit = "confirm", grey = "buying", hide = Dismissed } },
		confirm = { on = { look = BuyLook, grey = "buying", hide = Dismissed } },
		buying = { on = { look = BuyLook, lit = "confirm", hide = { done = true } } },
	},
})

function A.BuyShow()
	local it = search.item
	E.Begin(Buy, { itemID = it and it.itemID or nil }, "BuyDialog:OnShow", true)
end

function A.BuyHide(d)
	-- OnHide also comes when only a parent hid (the whole UI put away with Alt+Z): the purchase goes on. At once: the
	-- game closes it on the purchase's answer, and the list's refresh comes in the same frame
	if Yes(d:IsShown()) then return end
	E.Post(Buy, "hide", "BuyDialog:OnHide")
end

function A.BuyLook(d, by)
	if Shown(d) then E.Look(Buy, by, true) end
end

local function HookDialog(d)
	if type(d) ~= "table" or not d.HookScript or A.hooked[d] then return end
	A.hooked[d] = true
	d:HookScript("OnShow", function() A.BuyShow() end)
	d:HookScript("OnHide", function(self) A.BuyHide(self) end)
	local b = d.BuyNowButton
	if type(b) == "table" then
		for _, m in ipairs({ "SetEnabled", "Enable", "Disable" }) do
			-- set up before it shows too: then its OnShow is the by
			if type(b[m]) == "function" then hooksecurefunc(b, m, function() A.BuyLook(d, "BuyNowButton:" .. m) end) end
		end
	end
	if type(d.Notification) == "table" and d.Notification.HookScript then
		d.Notification:HookScript("OnShow", function() A.BuyLook(d, "BuyDialog.Notification:OnShow") end)
	end
end

-- posting (guide.sell), read from the sell frame (CommoditiesSellFrame or ItemSellFrame) with its own getters
-- (Blizzard's AuctionHouseSellFrameMixin): a run begins when an item is put in. Its create button grey is pricing (the
-- frame asks the server for the going price; reason is why it cannot post, in the client's words: 未选择物品, 你太快了),
-- lit is ready; the create button clicked empties the frame at once (posting: what it held is kept). Its answer:
-- AUCTION_HOUSE_AUCTION_CREATED (0.47 s after the click in the game), or the game's chat line 已开始拍卖。 (the same
-- frame; it is not there when the chat shows no system lines): done; a red line while posting: failed (refused); no
-- answer in 5 s (a warning the player said no to): failed (timeout), stopped. The item taken out before posting:
-- cancelled; another item put in over it: cancelled (replaced), and the next run. An item put in while one is posting
-- waits for that answer (a change of its own), then begins
local function Call(f, m, ...)
	if type(f) ~= "table" or type(f[m]) ~= "function" then return nil end
	local ok, a, b = pcall(f[m], f, ...)
	if ok then return a, b end
end

local function SellItem(sf)
	local loc = Call(sf, "GetItem")
	if type(loc) ~= "table" or isS(loc) or not (C_Item and C_Item.DoesItemExist and C_Item.GetItemID) then return nil end
	local ok, there = pcall(C_Item.DoesItemExist, loc)
	if not ok or not Yes(there) then return nil end
	local ok2, id = pcall(C_Item.GetItemID, loc)
	return ok2 and Num(id) or nil
end

local SELLS = { "CommoditiesSellFrame", "ItemSellFrame" }
local function SellFrame(name)
	local ah = AuctionHouseFrame
	return type(ah) == "table" and type(name) == "string" and ah[name] or nil
end

local Sell
-- the run's frame read. keep: only the item already there, the figures typed and the button lit or grey (another item
-- is its SetItem's; the frame empty is the create button's, before its PostItem returns: posting comes first)
local function SellRead(m, keep)
	local sf = SellFrame(m.data.frame)
	if not Shown(sf) then return end
	local id = SellItem(sf)
	if not id then
		if not keep then
			m:Publish("reason", nil)
			E.Cancel(Sell, "taken out")
		end
		return
	end
	if keep and id ~= m.data.itemID then return end
	m.data.itemID = id
	m:Publish("itemID", id)
	m:Publish("quantity", Num(Call(sf, "GetQuantity")))
	m:Publish("unitPrice", Num(Call(sf.PriceInput, "GetAmount")))
	m:Publish("total", Num(Call(sf, "GetTotalPrice")))
	m:Publish("duration", Num(Call(sf, "GetDuration")))
	m:Publish("deposit", Num(Call(sf, "GetDepositAmount")))
	local lit = Lit(sf.PostButton)
	local _, why = Call(sf, "CanPostItem")
	m:Publish("reason", not lit and type(why) == "string" and not isS(why) and why ~= "" and Name(why) or nil)
	if lit ~= (m.state == "ready") then m:Post(lit and "lit" or "grey") end
end

local function SellLook(m) SellRead(m) end
local function SellKeep(m) SellRead(m, true) end
local POST = { to = "posting", action = function(m) m:Publish("reason", nil) end }

Sell = E.Define("sell", {
	window = "AuctionHouseFrame", key = "sell",
	fields = { "itemID", "quantity", "unitPrice", "total", "duration", "deposit" },
	refused = { "posting" },
	title = L"SELL",
	doc = "an item posted at the auction house, from its being put into the sell frame: pricing (the create button "
		.. "grey, pub.reason why), ready (lit), posting (clicked); done by the game's answer, failed (refused) by a red "
		.. "line, failed (timeout) with no answer in 5 s; cancelled when taken out or another put in. pub: itemID, "
		.. "quantity, unitPrice, total, duration, deposit, reason",
	preempt = function(m)
		if m.state == "posting" then return "keep" end   -- its answer first (ended begins the next)
		m:Publish("reason", nil)
		return "cancelled"                                -- another item put in over it
	end,
	ended = function(fx, info)
		-- the next item, put in while this one waited for its answer, begins now (on the next frame)
		if info.phase == "cancelled" then return end
		for _, name in ipairs(SELLS) do
			local sf = SellFrame(name)
			local id = Shown(sf) and SellItem(sf)
			if id then
				E.Begin(Sell, { itemID = id, frame = name }, name .. ":SetItem", true)
				return
			end
		end
	end,
	initial = "pricing",
	states = {
		pricing = {
			enter = function(m, ev) if type(ev) == "table" and ev.name == "start" then SellRead(m) end end,     -- as it was put in
			on = { look = SellLook, keep = SellKeep, lit = "ready", post = POST },
		},
		ready = { on = { look = SellLook, keep = SellKeep, grey = "pricing", post = POST } },
		posting = {
			after = { stall = 5 },
			when = { started = { "ui.message", note = { level = "system", code = "ERR_AUCTION_STARTED" } } },
			on = {
				stall = { fail = "timeout" },
				created = { done = true },
				-- (the window's change by the line's name, not the chat function's)
				started = { done = true, action = function() Sell.why = "ERR_AUCTION_STARTED" end },
			},
		},
	},
})

-- an item put in: a new run, unless it is the one there again (read on the next frame, by it); the one there,
-- another item, is cancelled first (a change of its own); one posting waits for its answer. Taken out, or emptied by
-- the create button: read on the next frame (posting first)
function A.SetItem(sf, name)
	local by = name .. ":SetItem"
	local id = Shown(sf) and SellItem(sf)
	if not id then return E.Look(Sell, by, true) end
	local cur = E.Live(Sell) and E.Project(Sell)
	if cur and cur.phase ~= "posting" and cur.itemID == id then return E.Look(Sell, by, true) end
	E.Begin(Sell, { itemID = id, frame = name }, by, true)
end

-- the price came, the quantity or the price typed: kept as they are now; a change only when the button lit or went
-- grey (each letter typed would be one)
function A.Keep(sf, by)
	if Shown(sf) and E.Send(Sell, "keep", by) then E.Later(by) end
end

-- posted (the create button, or Enter in a price box): what it held is the last read
function A.PostItem(name)
	local cur = E.Live(Sell)
	if cur and cur.state ~= "posting" then E.Post(Sell, "post", name .. ":PostItem") end
end

local function HookSell(sf, name)
	if type(sf) ~= "table" or A.hooked[sf] then return end
	A.hooked[sf] = true
	local function H(m, fn) if type(sf[m]) == "function" then hooksecurefunc(sf, m, fn) end end
	H("SetItem", function() A.SetItem(sf, name) end)
	H("UpdatePostButtonState", function() A.Keep(sf, name .. ":UpdatePostButtonState") end)
	H("UpdateTotalPrice", function() A.Keep(sf, name .. ":UpdateTotalPrice") end)
	H("PostItem", function() A.PostItem(name) end)
	local b = sf.PostButton
	if type(b) == "table" and b.HookScript then           -- the last read, fresh
		b:HookScript("OnMouseDown", function() if Shown(sf) then E.Send(Sell, "keep", "PostButton:OnMouseDown") end end)
	end
end

if Valid("AUCTION_HOUSE_AUCTION_CREATED") then
	guide:On("AUCTION_HOUSE_AUCTION_CREATED", function()
		local cur = E.Live(Sell)
		if cur and cur.state == "posting" then E.Post(Sell, "created", "AUCTION_HOUSE_AUCTION_CREATED") end
	end)
end
Hear("AUCTION_HOUSE_CLOSED", function() end)        -- (after the machines' close: one read with all of it gone)

-- the summaries: results (the browse list) while the list shows, auctions (one item's) while its buy frame shows
local function Summaries(st, shows)
	local b = search.browse
	if shows.BrowseResultsFrame and b then
		local full = false
		if not b.searching and not b.failed and type(C_AuctionHouse.HasFullBrowseResults) == "function" then
			full = Yes(C_AuctionHouse.HasFullBrowseResults())
		end
		st.results = { query = queries.browse, searching = b.searching, count = b.count or 0, complete = full, failed = b.failed }
	end
	local it = search.item
	local commodity = shows.CommoditiesBuyFrame == true
	if (shows.ItemBuyFrame or commodity) and it then
		local count, full
		if not it.searching then
			local A = C_AuctionHouse
			if commodity and it.itemID and A.GetNumCommoditySearchResults then
				count, full = A.GetNumCommoditySearchResults(it.itemID), A.HasFullCommoditySearchResults(it.itemID)
			elseif not commodity and it.itemKey and A.GetNumItemSearchResults then
				count, full = A.GetNumItemSearchResults(it.itemKey), A.HasFullItemSearchResults(it.itemKey)
			end
		end
		st.auctions = { query = queries.item, itemID = it.itemID, commodity = commodity, searching = it.searching, count = Num(count) or 0,
			complete = full ~= nil and Yes(full) or false }
	end
end

T:Panel("AuctionHouseFrame", function(ah)
	HookAH()                                     -- opened before this file heard AUCTION_HOUSE_SHOW (a reload)
	HookDialog(ah.BuyDialog)
	HookSell(ah.CommoditiesSellFrame, "CommoditiesSellFrame")
	HookSell(ah.ItemSellFrame, "ItemSellFrame")
	local st = {}
	local bar = ah.SearchBar
	local box = bar and bar.SearchBox
	if box and box.GetText then
		local text = box:GetText()
		if Plain(text) then st.search = text end
	end
	local fb = bar and bar.FilterButton
	if fb then
		if fb.GetLevelRange then
			local lo, hi = fb:GetLevelRange()
			-- 0: no bound (the boxes empty)
			if Plain(lo) and type(lo) == "number" and lo > 0 then st.minLevel = lo end
			if Plain(hi) and type(hi) == "number" and hi > 0 then st.maxLevel = hi end
		end
		if fb.GetFilters then
			local on, list = fb:GetFilters(), {}
			if type(on) == "table" then
				for v, yes in pairs(on) do
					if type(v) == "number" and yes == true then list[#list + 1] = v end
				end
				table.sort(list)
				for i, v in ipairs(list) do list[i] = FilterName(v) end
				st.filters = list
			end
		end
		st.filtered = Shown(fb.ClearFiltersButton) or Shown(fb.ResetButton)
	end
	local cl = ah.CategoriesList
	if cl and cl.GetSelectedCategory then
		local a, b, c = cl:GetSelectedCategory()
		local path, names = {}, {}
		local node = { subCategories = AuctionCategories }
		for _, i in ipairs({ a, b, c }) do
			if type(i) ~= "number" then break end
			path[#path + 1] = i
			node = node and node.subCategories and node.subCategories[i]
			names[#names + 1] = node and Name(node.name) or false
		end
		st.category = #path > 0 and path or false
		if #path > 0 then st.categoryNames = names end
	end
	if type(ah.displayMode) == "table" then
		local parts = {}
		for _, p in ipairs(ah.displayMode) do
			if type(p) == "string" then parts[#parts + 1] = p end
		end
		st.display = parts
		local shows = {}
		for _, p in ipairs(parts) do shows[p] = true end
		if type(C_AuctionHouse) == "table" then Summaries(st, shows) end
	end
	-- the purchase and the post: each read of the window moves the run under way on first (look), as the player sees it
	E.Project(Buy, st, true)
	E.Project(Sell, st, true)
	return st
end)
