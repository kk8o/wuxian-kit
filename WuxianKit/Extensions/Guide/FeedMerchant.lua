-- 界面树的商人 (the UI tree's merchant): T:Panel("MerchantFrame") - the buy-back tab's count and the last deal - and the
-- hooks that read it again. The deal is a machine of the core, guide.deal (sm.guide.deal), written with the guide's
-- effects helper (Effects.lua); the merchant's adapter (its goods, what was sold) stays in Adapters.lua.
-- The readers it shares are T.Feed (Adapters.lua).
WuxianKit:Extension("guide")                 -- (its window: run alone, as a hot reload runs it, what it hears
local _, ns = ...                            -- takes the place of what it heard before)
local T = WuxianKit.UITree
local E = T.Effects
local F = T.Feed
local isS, Plain, Yes, Shown, Num = F.isS, F.Plain, F.Yes, F.Shown, F.Num
local Hear = F.Hear

local L = WuxianKit:Words {
	zhCN = { DEAL = "商人买卖" },
	enUS = { DEAL = "Merchant deal" },
}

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

-- the buy-back tab as last checked for a sale with no start heard (an item dropped on the merchant): set when the
-- merchant shows, when a deal begins or ends and at each MERCHANT_UPDATE. Not a phase of a deal (those are the
-- machine's): an observation kept between two events, since only a comparison with the tab before tells such a sale
local seen

-- a sale begun while the deal before it was still under way (preempted, not done by then): the tab's next move may be
-- that one's answer. Set by the preempt, taken by the next deal as it starts (m.data.after)
local after = false

-- whether the bag slot of a sale (m.data) still holds what was sold: true, false, or nil when it cannot be read
local function Held(d)
	if not (d.bag and d.slot and C_Container and C_Container.GetContainerItemInfo) then return nil end
	local ok, info = pcall(C_Container.GetContainerItemInfo, d.bag, d.slot)
	if not ok or isS(info) then return nil end
	return type(info) == "table" and Num(info.itemID) == d.itemID and Num(info.stackCount) == d.count
end

-- whether the deal (m.data: what the hook knew, backs the tab then) is done by the buy-back tab now. A sale: the tab's
-- last line moved (one more, or with twelve the oldest goes and the last is another), or the bag slot it came from no
-- longer holds it (with twelve lines of the same stack the tab looks the same after the sale); its price then the
-- tab's. A sale begun while the one before was under way (after): its slot alone tells (the tab moves for the one
-- before too: the second of two quick sales is not done by the first's answer), the tab only when the slot cannot be
-- read and its last line is this sale (item and count); its price only from such a line. A buy-back: its line gone
-- (one fewer, or another in its place)
local function Done(m)
	local d, now = m.data, Backs()
	if d.kind == "sell" then
		local held = Held(d)
		local mine = now.id == d.itemID and (not d.after or now.count == d.count)
		local gone
		if d.after then
			if held ~= nil then gone = not held else gone = mine and Moved(now, d.backs) end
		else
			gone = Moved(now, d.backs) or held == false
		end
		if gone and mine then
			local price = select(3, BackAt(now.n))
			if price then m:Publish("price", price) end
		end
		return gone
	end
	local id, count = BackAt(d.index)
	return now.n < d.backs.n or id ~= d.itemID or count ~= d.count
end

local function Look(m) if Done(m) then m:Done() end end

-- guide.deal: one sale or buy-back, from the click (an item right-clicked in the bags while the merchant is open:
-- C_Container.UseContainerItem; a line clicked on the buy-back tab: BuybackItem) until the buy-back tab shows it
-- (done). A sale heard only on the tab begins and is done at once. A red line while dealing: failed, reason refused;
-- another deal asked for before one ends: done when the tab shows it by now, else stopped (failed, reason preempted:
-- its answer may still come, and a sale after it does not take that answer for its own);
-- the merchant closed: cancelled, forgotten. Seen in the game: the money and the tab change together 0.5-0.8 s after a
-- sale, 0.45 s after a buy-back, with MERCHANT_UPDATE; no chat line. One machine starts in one state: a buy-back
-- starts in selling and goes on to buying at once (the event buy, before Begin returns)
local Deal = E.Define("deal", {
	title = L"DEAL",
	window = "MerchantFrame", key = "deal",
	fields = { "kind", "bag", "slot", "index", "itemID", "count", "price" },
	refused = { "selling", "buying" },
	doc = "a sale to the merchant or a buy-back: pub kind (sell, buyback), bag and slot (a sale) or index (a "
		.. "buy-back), itemID, count, price; done once the buy-back tab shows it (a sale seen only there: done as it "
		.. "starts), failed refused on a red line (pub.reason), failed preempted when the next deal came first, "
		.. "cancelled when the merchant closed. State selling or buying (a buy-back passes through selling at its start)",
	preempt = function(m)
		after = not Done(m)
		if after then return "stopped" end
		return "done"
	end,
	ended = function() seen = Backs() end,
	initial = "selling",
	states = {
		selling = {
			enter = function(m)
				m.data.after, after = after or nil, false
				if m.data.seen then m:Done()
				elseif m.data.kind == "buyback" then m:Post("buy") end
			end,
			on = { look = Look, buy = "buying" },
		},
		buying = { on = { look = Look } },
	},
})

-- the hooks: made once for the UI session (a hook stays through a hot reload: made again, each click would begin two
-- deals, the second preempting the first), they call the feed of the last load (keep.merchant)
local function Begin(fields, by)
	fields.backs = Backs()                              -- (m.data only: the tab before the game moves on)
	seen = fields.backs
	E.Begin(Deal, fields, by, true)
end
local keep = ns.guideKeep or {}
ns.guideKeep = keep
keep.merchant = { Begin = Begin, BackAt = BackAt }

local function HookMerchant()
	if keep.merchantHooked then return end
	keep.merchantHooked = true
	local function Feed() return keep.merchant end
	if C_Container and type(C_Container.UseContainerItem) == "function" then
		hooksecurefunc(C_Container, "UseContainerItem", function(bag, slot)
			if not Shown(MerchantFrame) or not C_Container.GetContainerItemInfo then return end
			local ok, info = pcall(C_Container.GetContainerItemInfo, bag, slot)
			if not ok or type(info) ~= "table" or isS(info) or Yes(info.hasNoValue) then return end
			local id, count = Num(info.itemID), Num(info.stackCount) or 1
			local unit = id and C_Item and C_Item.GetItemInfo and Num(select(11, C_Item.GetItemInfo(id)))
			Feed().Begin({ kind = "sell", bag = Num(bag), slot = Num(slot), itemID = id, count = count,
				price = unit and unit * count or nil }, "UseContainerItem")
		end)
	end
	if type(BuybackItem) == "function" then
		hooksecurefunc("BuybackItem", function(index)
			local f = Feed()
			local id, count, price = f.BackAt(Num(index))
			f.Begin({ kind = "buyback", index = Num(index), itemID = id, count = count, price = price }, "BuybackItem")
		end)
	end
end
Hear("MERCHANT_SHOW", function() HookMerchant() seen = nil end)
-- the deal's answer: read at once (Hear), the read looks. With no deal under way, a tab that grew or moved since it
-- was last checked is a sale with no start heard: one begun and done at once
Hear("MERCHANT_UPDATE", function()
	local now, before = Backs(), seen
	seen = now
	if E.Live(Deal) or not (before and now.id) then return end
	if now.n > before.n or (now.n == before.n and Moved(now, before)) then
		E.Begin(Deal, { kind = "sell", itemID = now.id, count = now.count, price = select(3, BackAt(now.n)),
			seen = true }, "MERCHANT_UPDATE")
	end
end)
-- (the helper's too: the deal cancelled and forgotten, heard first: defined above)
Hear("MERCHANT_CLOSED", function() seen = nil end)

T:Panel("MerchantFrame", function()
	HookMerchant()
	local now = Backs()
	if seen == nil then seen = now end                  -- (the first look at the tab since the merchant showed)
	local st = { buyback = now.n > 0 and now.n or nil }  -- none: the tab empty
	E.Project(Deal, st, true)
	return st
end)
