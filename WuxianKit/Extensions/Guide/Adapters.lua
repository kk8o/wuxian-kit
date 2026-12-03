-- 界面树的面板适配 (the UI tree's panel adapters): what a panel shows only as an icon or as scattered numbers, asked
-- of the game by what the control itself knows. The walk gives "a button here, this large"; an adapter gives "this is
-- 20 Rugged Leather, bag 0 slot 3". One adapter per kind of panel, each small; add one with
--   WuxianKit.UITree:Adapter(name, function(node, frame) ... return "row" | "empty" | nil end)
-- It sets node.text (what a player would call the thing) and node.data (plain values only), and answers "row" when the
-- node is one line of a list (its children fold into it), "empty" for an empty slot. It reads; it changes nothing.
--
-- Here: bag slots, an auction's row, the mailbox (inbox lines, a letter's attachments, attachments being sent), a
-- merchant's goods and what was sold to them.
local Kit = WuxianKit
local T = Kit.UITree
local Clean, Coin = T.Clean, T.Coin

local isS = issecretvalue or function() return false end

local function Stack(name, count) return Clean(name) .. ((count or 1) > 1 and (" x" .. count) or "") end

-- a bag slot: the button knows its bag and its slot
T:Adapter("bag", function(n, f)
	if not (f.GetBagID and f.GetItemID and C_Container and C_Container.GetContainerItemInfo) then return end
	local ok, bag = pcall(f.GetBagID, f)
	local slot = f:GetID()
	if not ok or not bag or isS(bag) or bag < 0 or not slot or slot <= 0 then return end
	local info = C_Container.GetContainerItemInfo(bag, slot)
	if not (info and info.itemID) then return "empty" end
	local name = info.itemName or (info.hyperlink and info.hyperlink:match("%[(.-)%]")) or ("item " .. info.itemID)
	n.text = Stack(name, info.stackCount)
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

-- the mailbox: an inbox line is a frame named MailItem<n> whose icon button has no text; a letter's attachments are
-- icons; so are the ones being sent
T:Adapter("mail", function(n, f)
	local key = n.key
	local idx = key:match("^MailItem(%d+)$")
	if idx and GetInboxHeaderInfo then
		local btn = _G[key .. "Button"]
		local mi = btn and btn.index
		if not mi or isS(mi) then mi = ((InboxFrame and InboxFrame.pageNum or 1) - 1) * 7 + tonumber(idx) end
		local _, _, sender, subject, money, cod, _, items, wasRead = GetInboxHeaderInfo(mi)
		if not (sender or subject) then return end
		n.text = Clean(subject or "") .. " | " .. Clean(sender or "?")
		n.data = { mail = mi, sender = sender, subject = subject, items = items, read = wasRead and true or false,
			money = (money or 0) > 0 and money or nil, cod = (cod or 0) > 0 and cod or nil }
		if n.data.money then n.text = n.text .. " | +" .. Coin(money) end
		if n.data.cod then n.text = n.text .. " | COD " .. Coin(cod) end
		return "row"
	end
	if key:match("^OpenMailAttachmentButton%d+$") and GetInboxItem and InboxFrame and InboxFrame.openMailID then
		local slot = f:GetID()
		local name, itemID, _, count = GetInboxItem(InboxFrame.openMailID, slot)
		if not name then return "empty" end
		n.text = Stack(name, count)
		n.data = { mail = InboxFrame.openMailID, attach = slot, itemID = itemID, count = count }
		return "row"
	end
	local sm = key:match("^SendMailAttachment(%d+)$")
	if sm and GetSendMailItem then
		local name, itemID, _, count = GetSendMailItem(tonumber(sm))
		if not name then return "empty" end
		n.text = Stack(name, count)
		n.data = { attach = tonumber(sm), itemID = itemID, count = count }
		return "row"
	end
end)

-- a merchant: a line of goods is a frame named MerchantItem<n> holding a name, an icon button (its id is the index
-- on this page's list) and a price in three buttons; on the buy-back tab the same lines show what was sold. The slot
-- beside the repair buttons (MerchantBuyBackItem) is the last thing sold
local function Cost(index)                  -- what a thing costs besides money: "30 Honor, 2 Token"
	if not (GetMerchantItemCostInfo and GetMerchantItemCostItem) then return end
	local parts = {}
	for i = 1, GetMerchantItemCostInfo(index) or 0 do
		local _, value, link, currency = GetMerchantItemCostItem(index, i)
		local name = currency or (link and link:match("%[(.-)%]"))
		if value and not isS(value) and value > 0 then parts[#parts + 1] = value .. " " .. Clean(name or "?") end
	end
	return #parts > 0 and table.concat(parts, ", ") or nil
end

local function Buyback(n, index)
	if not GetBuybackItemInfo then return end
	local name, _, price, count = GetBuybackItemInfo(index)
	if not name then return end
	n.text = Stack(name, count) .. " | " .. Coin(price or 0)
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
	if not key:match("^MerchantItem%d+$") then return end
	local btn = _G[key .. "ItemButton"]
	local index = btn and btn:GetID()
	if not index or isS(index) or index <= 0 then return end
	if MerchantFrame and MerchantFrame.selectedTab == 2 then return Buyback(n, index) end
	local info = C_MerchantFrame and C_MerchantFrame.GetItemInfo and C_MerchantFrame.GetItemInfo(index)
	if not (info and info.name) then return end
	local price, cost = info.price or 0, info.hasExtendedCost and Cost(index) or nil
	n.text = Stack(info.name, info.stackCount)
	if price > 0 or not cost then n.text = n.text .. " | " .. Coin(price) end
	if cost then n.text = n.text .. " | " .. cost end
	local left = (info.numAvailable or -1) >= 0 and info.numAvailable or nil
	if left then n.text = n.text .. " | stock " .. left end
	n.data = { merchant = index, itemID = GetMerchantItemID and GetMerchantItemID(index) or nil, price = price,
		count = info.stackCount, stock = left, cost = cost }
	if info.isUsable == false then n.data.usable = false end
	if info.isPurchasable == false then n.data.purchasable = false end   -- the game's word, as it gives it
	return "row"
end)
