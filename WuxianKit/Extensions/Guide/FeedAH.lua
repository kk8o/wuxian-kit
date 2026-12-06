-- 界面树的拍卖行 (the UI tree's auction house): the window's own state as T:Panel("AuctionHouseFrame") gives it - the
-- search as it is set, the searches sent and what came back, buying a commodity, posting - and the hooks that read it
-- again. Moved out of Adapters.lua as it was (K4c step 0); the readers it shares are T.Feed (Adapters.lua).
WuxianKit:Extension("guide")                 -- (its window: run alone, as a hot reload runs it, what it hears
local T = WuxianKit.UITree                   -- takes the place of what it heard before)
local F = T.Feed
local isS, Plain, Yes, Name, Shown, Num = F.isS, F.Plain, F.Yes, F.Name, F.Shown, F.Num
local Again, Now, Valid, Hear, guide = F.Again, F.Now, F.Valid, F.Hear, F.guide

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
-- buying a commodity, read from its dialog (AuctionHouseFrame.BuyDialog) as the player sees it: shown with its buy
-- button grey (quote: the price asked of the server), the button lit (confirm), grey again (buying: 立即购买 clicked),
-- then closed: done when it closed while buying (the game closes it once the purchase went through), cancelled when
-- it closed before. A notice in it with only its okay button (the price gone, the purchase refused): unavailable
-- before buying, failed after. n counts up for the session as a search's query does. Seen in the game: the server may
-- send a red 内部拍卖错误 just after a purchase that went through (the money taken, the item in the bags)
local buy, buys = false, 0
-- posting, read from the sell frame shown (CommoditiesSellFrame or ItemSellFrame) with its own getters: an item in it
-- with its create button grey is pricing (the frame asks the server for the going price; reason is why it cannot post,
-- in the client's words: 未选择物品, 你太快了), lit is ready; the create button clicked empties the frame at once
-- (posting: what it held is kept), the game's chat line 已开始拍卖。 is done, a red line while posting failed; the
-- item taken out before posting cancelled. n counts up for the session
local sell, sells = false, 0
local sellHold = false                       -- a read that must not start the next post (the one replaced ends first)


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
Hear("AUCTION_HOUSE_CLOSED", function() search = { browse = false, item = false } buy = false sell = false end)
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

-- the buy dialog: read while it shows; its hooks read again at each step
local function Lit(b) return Shown(b) and b.IsEnabled and Yes(b:IsEnabled()) or false end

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

local function BuyRead(d)
	if not buy or buy.ended then
		buys = buys + 1
		local it = search.item
		buy = { n = buys, itemID = it and it.itemID or nil, phase = "quote" }
	end
	if Shown(d.OkayButton) and not Shown(d.BuyNowButton) then
		buy.phase = buy.phase == "buying" and "failed" or (buy.phase == "failed" and "failed" or "unavailable")
	elseif Lit(d.BuyNowButton) then
		buy.phase, buy.lit = "confirm", true
	elseif buy.lit then
		buy.phase = "buying"
	end
	local pf = d.PriceFrame
	if Shown(pf) and pf.GetAmount then
		local ok, amount = pcall(pf.GetAmount, pf)
		if ok then buy.total = Num(amount) or buy.total end
	end
	buy.notice = Notice(d) or buy.notice
end

local hookedDialog = false
local function HookDialog(d)
	if hookedDialog or type(d) ~= "table" or not d.HookScript then return end
	hookedDialog = true
	d:HookScript("OnShow", function()
		-- a new purchase: read as it shows (one going on shows again when the whole UI comes back from Alt+Z)
		if not buy or buy.ended then buy = false end
		Again("BuyDialog:OnShow")
	end)
	d:HookScript("OnHide", function(self)
		-- OnHide also comes when only a parent hid (the whole UI put away with Alt+Z): the purchase goes on
		if Yes(self:IsShown()) then return end
		if buy and not buy.ended then
			if buy.phase == "buying" then buy.phase = "done"
			elseif buy.phase == "quote" or buy.phase == "confirm" then buy.phase = "cancelled" end
			buy.ended = true
		end
		-- at once: the game closes it on the purchase's answer, and the list's refresh comes in the same frame
		Now("BuyDialog:OnHide")
	end)
	local b = d.BuyNowButton
	if type(b) == "table" then
		for _, m in ipairs({ "SetEnabled", "Enable", "Disable" }) do
			-- set up before it shows too: then its OnShow is the by
			if type(b[m]) == "function" then
				hooksecurefunc(b, m, function() if Shown(d) then Again("BuyNowButton:" .. m) end end)
			end
		end
	end
	if type(d.Notification) == "table" and d.Notification.HookScript then
		d.Notification:HookScript("OnShow", function() Again("BuyDialog.Notification:OnShow") end)
	end
end

-- the sell frames: read with their own getters (Blizzard's AuctionHouseSellFrameMixin)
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

-- the frame now into sell; true when its phase changed (a new item, the button lit or grey). keep: only the one
-- already there (a new item is its SetItem's: read on the next frame, by it)
local function SellRead(sf, keep)
	local id = SellItem(sf)
	if not id then
		-- empty: taken out before posting (while posting the frame is empty too: it stays posting). Not from a hook:
		-- the create button empties it before its PostItem returns
		if not keep and sell and not sell.ended and sell.phase ~= "posting" then
			sell.phase, sell.ended, sell.reason = "cancelled", true, nil
			return true
		end
		return false
	end
	local was = sell and sell.phase
	if sell and not sell.ended and sell.phase == "posting" then
		-- the next item in while the one posted waits for its answer (half a second in the game): that answer first,
		-- then the next starts on a later read. No answer in 5 s (a warning the player said no to): stopped
		if keep or sellHold or GetTime() - (sell.at or 0) < 5 then return false end
		sell.phase, sell.ended = "stopped", true
		return true
	end
	if not sell or sell.ended then
		if keep or sellHold then return false end
		sells = sells + 1
		sell = { n = sells }
		was = nil
	elseif keep and id ~= sell.itemID then
		return false                             -- another item: its SetItem's (the one there ends first)
	end
	sell.itemID = id
	sell.quantity = Num(Call(sf, "GetQuantity"))
	sell.unitPrice = Num(Call(sf.PriceInput, "GetAmount"))
	sell.total = Num(Call(sf, "GetTotalPrice"))
	sell.duration = Num(Call(sf, "GetDuration"))
	sell.deposit = Num(Call(sf, "GetDepositAmount"))
	local b = sf.PostButton
	local lit = Shown(b) and b.IsEnabled and Yes(b:IsEnabled()) or false
	sell.phase = lit and "ready" or "pricing"
	local _, why = Call(sf, "CanPostItem")
	sell.reason = not lit and type(why) == "string" and not isS(why) and why ~= "" and Name(why) or nil
	return sell.phase ~= was
end

local hookedSell = {}
local function HookSell(sf, name)
	if hookedSell[name] or type(sf) ~= "table" then return end
	hookedSell[name] = true
	local function H(m, fn) if type(sf[m]) == "function" then hooksecurefunc(sf, m, fn) end end
	-- an item put in or taken out: read on the next frame (the create button clicked empties it too: posting first)
	H("SetItem", function()
		-- another item put in over the one there (seen in the game: right-clicking the next stack in the bags): that
		-- one is cancelled, a change of its own now; the new one starts on the next frame
		local id = Shown(sf) and SellItem(sf)
		if id and sell and not sell.ended and sell.phase ~= "posting" and id ~= sell.itemID then
			sell.phase, sell.ended, sell.reason = "cancelled", true, nil
			sellHold = true
			Now(name .. ":SetItem")
			sellHold = false
		end
		Again(name .. ":SetItem")
	end)
	-- the price came, the quantity or the price typed: kept as they are now; a change only when the button lit or
	-- went grey (each letter typed would be one)
	local function Keep(by) return function() if Shown(sf) and SellRead(sf, true) then Again(by) end end end
	H("UpdatePostButtonState", Keep(name .. ":UpdatePostButtonState"))
	H("UpdateTotalPrice", Keep(name .. ":UpdateTotalPrice"))
	-- posted (the create button, or Enter in a price box): what it held is the last read
	H("PostItem", function()
		if sell and not sell.ended and sell.phase ~= "posting" then
			sell.phase, sell.reason, sell.at = "posting", nil, GetTime()
			Now(name .. ":PostItem")
		end
	end)
	local b = sf.PostButton
	if type(b) == "table" and b.HookScript then
		b:HookScript("OnMouseDown", function() if Shown(sf) then SellRead(sf, true) end end)   -- the last read, fresh
	end
end

-- the post's answer: AUCTION_HOUSE_AUCTION_CREATED (0.47 s after the click in the game), or the game's chat line
-- 已开始拍卖。 (the same frame; it is not there when the chat shows no system lines), or a red line. Read with the next
-- item held back: the answer is a change of its own
local function Answered(phase, reason, by)
	if not sell or sell.ended or sell.phase ~= "posting" then return end
	sell.phase, sell.ended, sell.reason = phase, true, reason
	sellHold = true
	Now(by)
	sellHold = false
end
if Valid("AUCTION_HOUSE_AUCTION_CREATED") then
	guide:On("AUCTION_HOUSE_AUCTION_CREATED", function() Answered("done", nil, "AUCTION_HOUSE_AUCTION_CREATED") end)
end
T:On("message", function(item)
	if type(item) ~= "table" then return end
	if item.level == "system" and item.code == "ERR_AUCTION_STARTED" then
		Answered("done", nil, "ERR_AUCTION_STARTED")
	elseif item.level == "error" then
		Answered("failed", item.text, "UI_ERROR_MESSAGE")
	end
end, true)                                          -- passive: read while its window is open (T.PanelOpen)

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
	if Shown(ah.BuyDialog) then BuyRead(ah.BuyDialog) end
	for _, k in ipairs({ "CommoditiesSellFrame", "ItemSellFrame" }) do
		if Shown(ah[k]) then SellRead(ah[k]) end
	end
	if sell then
		local copy = {}
		for k, v in pairs(sell) do if k ~= "at" then copy[k] = v end end
		st.sell = copy
	end
	if buy then
		local copy = {}
		for k, v in pairs(buy) do
			if k ~= "lit" then copy[k] = v end
		end
		st.buy = copy
	end
	return st
end)
