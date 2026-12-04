-- 界面树的面板适配 (the UI tree's panel adapters): what a panel shows only as an icon or as scattered numbers, asked
-- of the game by what the control itself knows. The walk gives "a button here, this large"; an adapter gives "this is
-- Rugged Leather, 20 of it, bag 0 slot 3". One adapter per kind of panel, each small; add one with
--   WuxianKit.UITree:Adapter(name, function(node, frame) ... return "row" | "empty" | nil end)
-- It sets node.label (what a player would call the thing) and node.data (the game's ids and raw values: numbers,
-- strings, booleans), and answers "row" when the node is one line of a list (its children fold into it), "empty" for
-- an empty slot (its data still says which slot, with empty = true). node.text stays what the screen shows: an adapter
-- never writes over it, so what is read off the screen and what is asked of the game are not mixed; and it puts no
-- number into the label (the count, the key, the level are in the data). node.clicks, where it sets it, is the
-- buttons Blizzard's template registered for clicks (frames made before the tree's hook cannot tell it themselves).
-- It reads; it changes nothing.
--
-- Here: the HUD (a unit frame, an action button, a stance, a bag of the bags' bar, a micro menu button), bag slots, an
-- auction's row, the mailbox (inbox lines, a letter's attachments, attachments being sent), a merchant's goods and what
-- was sold to them. And the two HUD parts the tree does not pin itself: the micro menu and the minimap.
local Kit = WuxianKit
local T = Kit.UITree
local Clean = T.Clean

local isS = issecretvalue or function() return false end

local function Plain(v) return v ~= nil and not isS(v) end

-- a game's yes / no that may be secret: unreadable counts as no (as the tree's own Yes)
local function Yes(v) return not isS(v) and v and true or false end

-- a name as a label: readable, not empty, no color codes; nil otherwise
local function Name(s)
	if type(s) ~= "string" or isS(s) or s == "" then return end
	return Clean(s)
end

-- the buttons an item slot, an action button and a merchant's goods register (Blizzard's templates: left and right,
-- on release). A new table each time: whoever gets the node may keep it
local function Clicks() return { "LeftButtonUp", "RightButtonUp" } end

-- what is always on the screen besides what the tree pins itself: the micro menu (character, spellbook, ... and the
-- game menu) and the minimap with its zone name and buttons, which the tree would otherwise take for a window
T:Pin("MicroMenuContainer")
T:Pin("MinimapCluster")

-- a unit frame (the player's, the target's, the focus', and inside them the pet's and the target's target): who it
-- shows. Its label is the name only; the level is in the data. Health and power are secret on this client, in and
-- out of combat: they are given only if they can be read
local UNITS = { PlayerFrame = true, TargetFrame = true, FocusFrame = true, PetFrame = true, TargetFrameToT = true,
	FocusFrameToT = true }

T:Adapter("unit", function(n, f)
	if not (UNITS[n.key] and UnitExists) then return end
	local u = f.unit
	if type(u) ~= "string" or isS(u) then return end
	if not Yes(UnitExists(u)) then return end
	local name = UnitName(u)
	local d = { unit = u }
	d.kind, d.id = T.Guid(UnitGUID(u))
	if Plain(name) then
		local ok, whole = pcall(GetUnitName, u, true)               -- a player's name has two parts on this client
		d.name = d.kind == "player" and ok and Plain(whole) and whole or name
	else
		n.secret = true
	end
	local level = UnitLevel and UnitLevel(u)
	if Plain(level) then d.level = level end
	if d.kind == "player" and UnitClass then
		local _, class = UnitClass(u)
		if Plain(class) then d.class = class end
	end
	if UnitIsDeadOrGhost and Yes(UnitIsDeadOrGhost(u)) then d.dead = true end
	local hp, most = UnitHealth and UnitHealth(u), UnitHealthMax and UnitHealthMax(u)
	if Plain(hp) and Plain(most) then d.health, d.healthMax = hp, most end
	n.label = Name(d.name)
	n.data = d
	if n.depth > 0 then return "row" end           -- one inside another (the target's target): a line of its parent
end)

-- an action button: it knows its slot (.action); the game says what the slot holds. Its label is what a player calls
-- what it holds; the key that presses it is data.bind. What changes all the time is in the data only, as the game
-- gives it: usable = false, nopower (IsUsableAction's second value: not enough mana, rage, energy), inrange = false
-- (IsActionInRange answers nil for an action with no range, which says nothing), the seconds its cooldown has left.
-- Why an action cannot be used is not guessed here
local function Bind(f)
	local cmd = f.commandName
	if type(cmd) ~= "string" or isS(cmd) or not GetBindingKey then return end
	local key = GetBindingKey(cmd)
	return Plain(key) and key ~= "" and key or nil
end

T:Adapter("action", function(n, f)
	local slot = f.action
	if type(slot) ~= "number" or isS(slot) or not (HasAction and GetActionInfo) then return end
	local has = HasAction(slot)
	if isS(has) then return end
	n.clicks = Clicks()
	if not has then
		n.data = { action = slot, bind = Bind(f), empty = true }
		return "empty"
	end
	local kind, id = GetActionInfo(slot)
	if isS(kind) or isS(id) then
		n.secret = true
		n.data = { action = slot, bind = Bind(f) }
		return "row"
	end
	local name
	if kind == "spell" and id and C_Spell and C_Spell.GetSpellName then
		name = C_Spell.GetSpellName(id)
	elseif kind == "item" and id and C_Item and C_Item.GetItemNameByID then
		name = C_Item.GetItemNameByID(id)
	end
	if not Plain(name) then name = GetActionText and GetActionText(slot) end      -- a macro's name
	n.label = Name(name)
	local d = { action = slot, kind = kind, id = id, bind = Bind(f) }
	n.data = d
	if not n.checked then n.checked = nil end       -- the button is a check box: lit while the action is on, else no state
	if kind == "item" and GetActionCount then
		local count = GetActionCount(slot)
		if Plain(count) then d.count = count end
	end
	if IsUsableAction then
		local usable, nopower = IsUsableAction(slot)
		if Plain(usable) and usable == false then d.usable = false end
		if Yes(nopower) then d.nopower = true end
	end
	if IsActionInRange then
		local inrange = IsActionInRange(slot)
		if Plain(inrange) and inrange == false then d.inrange = false end
	end
	if GetActionCooldown then
		local ok, start, duration = pcall(GetActionCooldown, slot)
		if ok and Plain(start) and Plain(duration) and duration > 1.5 then
			local left = math.ceil(start + duration - GetTime())
			if left > 0 then d.cooldown = left end
		end
	end
	return "row"
end)

-- a stance (form, aura, stealth) on the stance bar: the one in use is `selected`
T:Adapter("stance", function(n, f)
	local i = n.key:match("^StanceButton(%d+)$")
	if not (i and GetShapeshiftFormInfo) then return end
	i = tonumber(i)
	local _, active, _, spell = GetShapeshiftFormInfo(i)
	if not Plain(spell) then return end
	n.label = Name(C_Spell and C_Spell.GetSpellName and C_Spell.GetSpellName(spell))
	n.data = { stance = i, id = spell }
	n.checked = nil                                 -- the button is a check box; `selected` says which is in use
	if Yes(active) then n.selected = true end
	return "row"
end)

-- a bag on the bags' bar (the backpack and the bags equipped): its name; its size and free slots in the data. It
-- comes before the bag slots' adapter: these buttons know a bag too, but are no slot of one
T:Adapter("bagbar", function(n, f)
	local key = n.key
	if not (key == "MainMenuBarBackpackButton" or key:match("^CharacterBag%dSlot$") or key:match("^CharacterReagentBag%dSlot$")) then
		return
	end
	if not (f.GetBagID and C_Container and C_Container.GetContainerNumSlots) then return end
	local ok, bag = pcall(f.GetBagID, f)
	if not ok or not Plain(bag) then return end
	local size = C_Container.GetContainerNumSlots(bag)
	if not Plain(size) or size <= 0 then          -- no bag is equipped there
		n.data = { bag = bag, empty = true }
		return "empty"
	end
	local free = C_Container.GetContainerNumFreeSlots and C_Container.GetContainerNumFreeSlots(bag) or nil
	n.label = Name(C_Container.GetBagName and C_Container.GetBagName(bag))
	n.data = { bag = bag, size = size, free = Plain(free) and free or nil }
	return "row"
end)

-- a bag slot: the button knows its bag and its slot
T:Adapter("bag", function(n, f)
	if not (f.GetBagID and f.GetItemID and C_Container and C_Container.GetContainerItemInfo) then return end
	local ok, bag = pcall(f.GetBagID, f)
	local slot = f:GetID()
	if not ok or not Plain(bag) or bag < 0 or not Plain(slot) or slot <= 0 then return end
	n.clicks = Clicks()
	local info = C_Container.GetContainerItemInfo(bag, slot)
	if not (info and info.itemID) then
		n.data = { bag = bag, slot = slot, empty = true }
		return "empty"
	end
	n.label = Name(info.itemName) or Name(info.hyperlink and info.hyperlink:match("%[(.-)%]"))
	n.data = { bag = bag, slot = slot, itemID = info.itemID, count = info.stackCount }
	return "row"
end)

-- a row of the auction house's lists: Blizzard keeps the auction on the row (rowData); only its plain values are taken
T:Adapter("auction", function(n, f)
	local rd = f.rowData
	if type(rd) ~= "table" then return end
	local d = {}
	for k, v in pairs(rd) do
		if not isS(v) then
			local tv = type(v)
			if tv == "number" or tv == "string" or tv == "boolean" then
				d[k] = v
			elseif k == "itemKey" and tv == "table" then
				d.itemID, d.itemLevel = v.itemID, v.itemLevel
			end
		end
	end
	n.data = d                              -- its text comes from its cells (the tree folds them): no answer here
end)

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

local function Shown(f) return type(f) == "table" and f.IsShown and Yes(f:IsShown()) or false end

-- the searches the auction house sent, and what came back. The game tells when results come (..._RESULTS_UPDATED, then
-- ..._ADDED as more pages come) but not that a search went out: the functions that send one are hooked (they only
-- record). Each step reads the window again at once, with the event or the function as its by: a search sent is one
-- change of the window (searching), its results another (the search done). Forgotten when the auction house closes
local guide = Kit:Extension("guide")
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

-- a hooked function: read on the next frame (out of Blizzard's call); an event: at once, so that of two events in one
-- frame each is the by of what it changed (seen in the game: an item's results came with a browse update, and the
-- browse one, read first on the next frame, took the item's change)
local function Again(by)
	if T.Pending then T.Pending(by) end
	if T.Choices and C_Timer and C_Timer.After then C_Timer.After(0, function() T.Choices(by, true) end) end
end
local function Now(by)
	if T.Choices then T.Choices(by, true) end
end

local function Num(v) return type(v) == "number" and Plain(v) and v or nil end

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

local function Valid(event) return not C_EventUtils or C_EventUtils.IsEventValid(event) end
local function Hear(event, fn)
	if Valid(event) then guide:On(event, function(_, _, ...) fn(...) Now(event) end) end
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

-- the mailbox's own state: the inbox (how many letters, the page), the letter open, and the last take. A take starts
-- when the game is asked for it (an attachment clicked: TakeInboxItem; the money: TakeInboxMoney; a letter
-- shift-clicked in the inbox: AutoLootMailItem; for a letter with COD after its popup's yes) and is done when the mail
-- shows it gone: that slot empty or holding something else, the money 0, the letter emptied, or the inbox a letter
-- shorter (a letter emptied of all is deleted, and the next ones move up: its number then names another). A red line
-- while taking: failed; another asked for before it ends: done and partial when some of it went, else stopped. Seen in
-- the game: the slot empties 0.4 s after the click, a letter's last item closes it and 0.4 s later the inbox is one
-- shorter. n counts up for the session
local take, takes = false, 0

local function Inbox()
	if type(GetInboxNumItems) ~= "function" then return nil end
	local n, total = GetInboxNumItems()
	return Num(n), Num(total)
end

local function Attached(mail, slot)
	if type(GetInboxItem) ~= "function" then return nil end
	local ok, name, itemID, _, count = pcall(GetInboxItem, mail, slot)
	if not ok or not Plain(name) or not name then return nil end
	return Num(itemID), Num(count)
end

local function Header(mail)
	if type(GetInboxHeaderInfo) ~= "function" then return nil end
	local ok, _, _, _, _, money, cod, _, items = pcall(GetInboxHeaderInfo, mail)
	if not ok then return nil end
	return Num(money) or 0, Num(cod) or 0, Num(items) or 0
end

-- the take as the mail shows it now: done once it is gone
local function TakeRead()
	if not take or take.ended then return end
	local inbox = Inbox()
	local gone = inbox and take.inbox and inbox < take.inbox
	if not gone then
		local money, _, items = Header(take.mail)
		if take.slot then
			local id, count = Attached(take.mail, take.slot)
			gone = id ~= take.itemID or count ~= take.count
		elseif take.whole then
			gone = money == nil or (money == 0 and items == 0)
		else
			gone = money == nil or money == 0
		end
	end
	if gone then take.phase, take.ended = "done", true end
end

-- a take asked for while the last is still taking (seen in the game: a letter shift-clicked twice, the first stopped
-- after one item): the last ends first, as its own change (done when the mail shows it gone by now). Something of it
-- gone from the letter: done, partial; nothing: stopped
local function Taking(fields, by)
	if take and not take.ended then
		TakeRead()
		if not take.ended then
			local money, _, items = Header(take.mail)
			local some = take.whole and ((items or 0) < (take.attachments or 0) or (money or 0) < (take.money or 0))
			take.phase, take.ended, take.partial = some and "done" or "stopped", true, some or nil
		end
		Now(by)
	end
	takes = takes + 1
	take = fields
	take.n, take.phase, take.inbox = takes, "taking", Inbox()
	Again(by)
end

local function TakeState()
	if not take then return nil end
	local copy = {}
	for k, v in pairs(take) do
		if k ~= "inbox" then copy[k] = v end
	end
	return copy
end

local hookedMail = false
local function HookMail()
	if hookedMail then return end
	hookedMail = true
	if type(TakeInboxItem) == "function" then
		hooksecurefunc("TakeInboxItem", function(mail, slot)
			local id, count = Attached(mail, slot)
			Taking({ mail = Num(mail), slot = Num(slot), itemID = id, count = count }, "TakeInboxItem")
		end)
	end
	if type(TakeInboxMoney) == "function" then
		hooksecurefunc("TakeInboxMoney", function(mail)
			local money = Header(mail)
			Taking({ mail = Num(mail), money = money }, "TakeInboxMoney")
		end)
	end
	if type(AutoLootMailItem) == "function" then
		hooksecurefunc("AutoLootMailItem", function(mail)
			local money, _, items = Header(mail)
			Taking({ mail = Num(mail), whole = true, attachments = items, money = money }, "AutoLootMailItem")
		end)
	end
	-- the letter open drawn again (its attachments, its money): read on the next frame
	if OpenMailFrame and type(OpenMailFrame.Update) == "function" then
		hooksecurefunc(OpenMailFrame, "Update", function() Again("OpenMailFrame:Update") end)
	end
end
Hear("MAIL_SHOW", function() HookMail() end)
-- the server's answer (MAIL_SUCCESS) and the inbox drawn again: read at once (Hear)
Hear("MAIL_SUCCESS", function() end)
Hear("MAIL_INBOX_UPDATE", function() end)
Hear("MAIL_CLOSED", function() take = false end)
T:On("message", function(item)
	if not take or take.ended or type(item) ~= "table" or item.level ~= "error" then return end
	take.phase, take.ended, take.reason = "failed", true, item.text
	Now("UI_ERROR_MESSAGE")
end, true)                                          -- passive: read while its window is open (T.PanelOpen)

T:Panel("MailFrame", function()
	HookMail()
	local st = {}
	local n, total = Inbox()
	st.inbox, st.total = n, total
	if InboxFrame and Plain(InboxFrame.pageNum) then st.page = Num(InboxFrame.pageNum) end
	local id = InboxFrame and InboxFrame.openMailID
	if Shown(OpenMailFrame) and Num(id) then
		local money, cod, items = Header(id)
		st.open = { mail = id, attachments = items, money = money and money > 0 and money or nil,
			cod = cod and cod > 0 and cod or nil }
	end
	TakeRead()
	st.take = TakeState()
	return st
end)

-- the mailbox: an inbox line is a frame named MailItem<n> whose icon button has no text; a letter's attachments are
-- icons; so are the ones being sent. A letter is called by its subject; who sent it and the money are data
T:Adapter("mail", function(n, f)
	local key = n.key
	local idx = key:match("^MailItem(%d+)$")
	if idx and GetInboxHeaderInfo then
		local btn = _G[key .. "Button"]
		local mi = btn and btn.index
		if not Plain(mi) then mi = ((InboxFrame and InboxFrame.pageNum or 1) - 1) * 7 + tonumber(idx) end
		local _, _, sender, subject, money, cod, _, items, wasRead = GetInboxHeaderInfo(mi)
		if not (sender or subject) then return end
		n.label = Name(subject)
		n.data = { mail = mi, sender = sender, subject = subject, items = items, read = wasRead and true or false,
			money = (money or 0) > 0 and money or nil, cod = (cod or 0) > 0 and cod or nil }
		return "row"
	end
	if key:match("^OpenMailAttachmentButton%d+$") and GetInboxItem and InboxFrame and InboxFrame.openMailID then
		local slot = f:GetID()
		local name, itemID, _, count = GetInboxItem(InboxFrame.openMailID, slot)
		if not name then
			n.data = { mail = InboxFrame.openMailID, attach = slot, empty = true }
			return "empty"
		end
		n.label = Name(name)
		n.data = { mail = InboxFrame.openMailID, attach = slot, itemID = itemID, count = count }
		return "row"
	end
	local sm = key:match("^SendMailAttachment(%d+)$")
	if sm and GetSendMailItem then
		local name, itemID, _, count = GetSendMailItem(tonumber(sm))
		if not name then
			n.data = { attach = tonumber(sm), empty = true }
			return "empty"
		end
		n.label = Name(name)
		n.data = { attach = tonumber(sm), itemID = itemID, count = count }
		return "row"
	end
end)

-- a merchant: a line of goods is a frame named MerchantItem<n> holding a name, an icon button (its id is the index
-- on this page's list) and a price in three buttons; on the buy-back tab the same lines show what was sold. The slot
-- beside the repair buttons (MerchantBuyBackItem) is the last thing sold. The line is the row; its icon button, folded
-- into it, is what takes the clicks (left buys, right buys too; shift splits a stack)
local function Cost(index)                  -- what a thing costs besides money: "30 Honor, 2 Token"
	if not (GetMerchantItemCostInfo and GetMerchantItemCostItem) then return end
	local parts = {}
	for i = 1, GetMerchantItemCostInfo(index) or 0 do
		local _, value, link, currency = GetMerchantItemCostItem(index, i)
		local name = currency or (link and link:match("%[(.-)%]"))
		if Plain(value) and value > 0 then parts[#parts + 1] = value .. " " .. Clean(name or "?") end
	end
	return #parts > 0 and table.concat(parts, ", ") or nil
end

local function Buyback(n, index)
	if not GetBuybackItemInfo then return end
	local name, _, price, count = GetBuybackItemInfo(index)
	if not name then return end
	n.label = Name(name)
	n.data = { buyback = index, price = price, count = count,
		itemID = C_MerchantFrame and C_MerchantFrame.GetBuybackItemID and C_MerchantFrame.GetBuybackItemID(index) or nil }
	return "row"
end

T:Adapter("merchant", function(n, f)
	local key = n.key
	if key == "MerchantBuyBackItem" then
		local last = GetNumBuybackItems and GetNumBuybackItems() or 0
		return last > 0 and Buyback(n, last) or nil
	end
	if key:match("^MerchantItem%d+ItemButton$") or key == "MerchantBuyBackItemItemButton" then
		n.clicks = Clicks()                     -- inside its row: no answer, the row has answered
		return
	end
	if not key:match("^MerchantItem%d+$") then return end
	local btn = _G[key .. "ItemButton"]
	local index = btn and btn:GetID()
	if not Plain(index) or index <= 0 then return end
	if MerchantFrame and MerchantFrame.selectedTab == 2 then return Buyback(n, index) end
	local info = C_MerchantFrame and C_MerchantFrame.GetItemInfo and C_MerchantFrame.GetItemInfo(index)
	if not (info and info.name) then return end
	n.label = Name(info.name)
	n.data = { merchant = index, itemID = GetMerchantItemID and GetMerchantItemID(index) or nil, price = info.price or 0,
		count = info.stackCount, stock = (info.numAvailable or -1) >= 0 and info.numAvailable or nil,
		cost = info.hasExtendedCost and Cost(index) or nil }
	if info.isUsable == false then n.data.usable = false end
	if info.isPurchasable == false then n.data.purchasable = false end   -- the game's word, as it gives it
	return "row"
end)

-- the merchant's own state: the buy-back tab's count and the last deal, a sale or a buy-back, judged from the buy-back
-- tab. A sale starts when an item in the bags is right-clicked while the merchant is open (C_Container.UseContainerItem:
-- what the slot held kept), a buy-back when one is clicked on the buy-back tab (BuybackItem); a sale is done when the
-- buy-back tab's last line changes (one more, or with twelve the oldest goes and the last is another), a buy-back when
-- that line goes (one fewer, or another in its place). A sale heard only on the buy-back tab (an item dropped on the
-- merchant) is a done one at once. A red line while dealing: failed; another deal asked for before one ends: stopped.
-- Seen in the game: the money and the tab change together 0.5-0.8 s after a sale, 0.45 s after a buy-back, with
-- MERCHANT_UPDATE; no chat line. n counts up for the session
local deal, deals = false, 0
local seen                                  -- the buy-back tab as last read: whether a sale came with no start heard

local function BackAt(i)
	if not (GetBuybackItemInfo and i and i > 0) then return nil end
	local ok, name, _, price, count = pcall(GetBuybackItemInfo, i)
	if not ok or not Plain(name) or not name then return nil end
	local id
	if C_MerchantFrame and C_MerchantFrame.GetBuybackItemID then
		local ok2, v = pcall(C_MerchantFrame.GetBuybackItemID, i)
		id = ok2 and Num(v) or nil
	end
	return id, Num(count), Num(price)
end

local function Backs()
	local n = GetNumBuybackItems and Num(GetNumBuybackItems()) or 0
	local id, count = BackAt(n)
	return { n = n, id = id, count = count }
end
local function Moved(a, b) return a.n ~= b.n or a.id ~= b.id or a.count ~= b.count end

-- the deal as the buy-back tab shows it now; a sale with no start heard
local function DealRead()
	local now, before = Backs(), seen
	seen = now
	if deal and not deal.ended then
		local gone
		if deal.kind == "sell" then
			-- the tab's last line moved, or the bag slot it came from no longer holds it (with twelve lines of the same
			-- stack the tab looks the same after the sale)
			gone = Moved(now, deal.backs)
			if not gone and deal.bag and deal.slot and C_Container and C_Container.GetContainerItemInfo then
				local ok, info = pcall(C_Container.GetContainerItemInfo, deal.bag, deal.slot)
				if ok and not isS(info) then
					gone = type(info) ~= "table" or Num(info.itemID) ~= deal.itemID or Num(info.stackCount) ~= deal.count
				end
			end
			if gone and now.id == deal.itemID then deal.price = select(3, BackAt(now.n)) or deal.price end
		else
			local id, count = BackAt(deal.index)
			gone = now.n < deal.backs.n or id ~= deal.itemID or count ~= deal.count
		end
		if gone then deal.phase, deal.ended = "done", true end
	elseif before and now.id and (now.n > before.n or (now.n == before.n and Moved(now, before))) then
		deals = deals + 1
		deal = { n = deals, kind = "sell", itemID = now.id, count = now.count, price = select(3, BackAt(now.n)),
			phase = "done", ended = true }
	end
end

local function Dealing(fields, by)
	if deal and not deal.ended then
		DealRead()
		if not deal.ended then deal.phase, deal.ended = "stopped", true end
		Now(by)                                  -- its end, as its own change
	end
	deals = deals + 1
	deal = fields
	deal.n, deal.phase, deal.backs = deals, fields.kind == "sell" and "selling" or "buying", Backs()
	seen = deal.backs
	Again(by)
end

local hookedMerchant = false
local function HookMerchant()
	if hookedMerchant then return end
	hookedMerchant = true
	if C_Container and type(C_Container.UseContainerItem) == "function" then
		hooksecurefunc(C_Container, "UseContainerItem", function(bag, slot)
			if not Shown(MerchantFrame) or not C_Container.GetContainerItemInfo then return end
			local ok, info = pcall(C_Container.GetContainerItemInfo, bag, slot)
			if not ok or type(info) ~= "table" or isS(info) or Yes(info.hasNoValue) then return end
			local id, count = Num(info.itemID), Num(info.stackCount) or 1
			local unit = id and C_Item and C_Item.GetItemInfo and Num(select(11, C_Item.GetItemInfo(id)))
			Dealing({ kind = "sell", bag = Num(bag), slot = Num(slot), itemID = id, count = count,
				price = unit and unit * count or nil }, "UseContainerItem")
		end)
	end
	if type(BuybackItem) == "function" then
		hooksecurefunc("BuybackItem", function(index)
			local id, count, price = BackAt(Num(index))
			Dealing({ kind = "buyback", index = Num(index), itemID = id, count = count, price = price }, "BuybackItem")
		end)
	end
end
Hear("MERCHANT_SHOW", function() HookMerchant() seen = nil end)
Hear("MERCHANT_UPDATE", function() end)                  -- the deal's answer: read at once (Hear)
Hear("MERCHANT_CLOSED", function() deal, seen = false, nil end)
T:On("message", function(item)
	if not deal or deal.ended or type(item) ~= "table" or item.level ~= "error" then return end
	deal.phase, deal.ended, deal.reason = "failed", true, item.text
	Now("UI_ERROR_MESSAGE")
end, true)                                          -- passive: read while its window is open (T.PanelOpen)

T:Panel("MerchantFrame", function()
	HookMerchant()
	DealRead()
	local st = { buyback = seen and seen.n > 0 and seen.n or nil }          -- none: the tab empty
	if deal then
		local copy = {}
		for k, v in pairs(deal) do
			if k ~= "backs" then copy[k] = v end
		end
		st.deal = copy
	end
	return st
end)

-- a micro menu button (CharacterMicroButton and the others, inside MicroMenu): one row each. Its tooltip names it
-- with the key that opens it, "角色信息 |cffffd200(C)|r" on this client (MicroButtonTooltipText): the name is the
-- label, the key in the brackets data.bind; a button whose action has no key shows the name alone
T:Adapter("micro", function(n, f)
	if not (MicroMenu and n.type == "Button" and n.key:match("MicroButton$")) or f:GetParent() ~= MicroMenu then return end
	local tip = f.tooltipText
	local d = {}
	if type(tip) == "string" and not isS(tip) then
		local s = Clean(tip)
		local name, key = s:match("^(.-)%s*%(([^()]+)%)%s*$")
		n.label = Name(name or s)
		d.bind = key
	end
	n.data = d.bind and d or nil
	return "row"
end)
