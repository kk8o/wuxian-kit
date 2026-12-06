-- 界面树的商人 (the UI tree's merchant): T:Panel("MerchantFrame") - the buy-back tab's count and the last deal - and the
-- hooks that read it again. Moved out of Adapters.lua as it was (K4c step 0); the merchant's adapter (its goods, what
-- was sold) stays there. The readers it shares are T.Feed (Adapters.lua).
WuxianKit:Extension("guide")                 -- (its window: run alone, as a hot reload runs it, what it hears
local T = WuxianKit.UITree                   -- takes the place of what it heard before)
local F = T.Feed
local isS, Plain, Yes, Shown, Num = F.isS, F.Plain, F.Yes, F.Shown, F.Num
local Again, Now, Hear = F.Again, F.Now, F.Hear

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
