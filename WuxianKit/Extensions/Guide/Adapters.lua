-- 界面树的面板适配 (the UI tree's panel adapters): what a panel shows only as an icon or as scattered numbers, asked
-- of the game by what the control itself knows. The walk gives "a button here, this large"; an adapter gives "this is
-- 20 Rugged Leather, bag 0 slot 3". One adapter per kind of panel, each small; add one with
--   WuxianKit.UITree:Adapter(name, function(node, frame) ... return "row" | "empty" | nil end)
-- It sets node.text (what a player would call the thing) and node.data (plain values only), and answers "row" when the
-- node is one line of a list (its children fold into it), "empty" for an empty slot. It reads; it changes nothing.
--
-- Here: the HUD (a unit frame, an action button, a stance, a bag of the bags' bar), bag slots, an auction's row, the
-- mailbox (inbox lines, a letter's attachments, attachments being sent), a merchant's goods and what was sold to them.
local Kit = WuxianKit
local T = Kit.UITree
local Clean, Coin = T.Clean, T.Coin

local isS = issecretvalue or function() return false end

local function Stack(name, count) return Clean(name) .. ((count or 1) > 1 and (" x" .. count) or "") end

local function Plain(v) return v ~= nil and not isS(v) end

-- a unit frame (the player's, the target's, the focus', and inside them the pet's and the target's target): who it
-- shows. Health and power are secret on this client, in and out of combat: they are given only if they can be read
local UNITS = { PlayerFrame = true, TargetFrame = true, FocusFrame = true, PetFrame = true, TargetFrameToT = true,
	FocusFrameToT = true }

T:Adapter("unit", function(n, f)
	if not (UNITS[n.key] and UnitExists) then return end
	local u = f.unit
	if type(u) ~= "string" or isS(u) then return end
	local there = UnitExists(u)
	if isS(there) or not there then return end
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
	local dead = UnitIsDeadOrGhost and UnitIsDeadOrGhost(u)
	if Plain(dead) and dead then d.dead = true end
	local hp, most = UnitHealth and UnitHealth(u), UnitHealthMax and UnitHealthMax(u)
	if Plain(hp) and Plain(most) then d.health, d.healthMax = hp, most end
	n.text = d.name and (Clean(d.name) .. (d.level and (" Lv" .. (d.level > 0 and d.level or "??")) or "")) or nil
	n.data = d
	if n.depth > 0 then return "row" end           -- one inside another (the target's target): a line of its parent
end)

-- an action button: it knows its slot (.action); the game says what the slot holds. Its text is what a player calls
-- it and the key that presses it, as the button shows: "Heroic Strike [2]". What changes all the time (whether it
-- can be used now, the seconds its cooldown has left) is in the data only, and only when the game lets it be read
T:Adapter("action", function(n, f)
	local slot = f.action
	if type(slot) ~= "number" or isS(slot) or not (HasAction and GetActionInfo) then return end
	local has = HasAction(slot)
	if isS(has) then return end
	if not has then return "empty" end
	local kind, id = GetActionInfo(slot)
	if isS(kind) or isS(id) then
		n.secret = true
		return "row"
	end
	local name
	if kind == "spell" and id and C_Spell and C_Spell.GetSpellName then
		name = C_Spell.GetSpellName(id)
	elseif kind == "item" and id and C_Item and C_Item.GetItemNameByID then
		name = C_Item.GetItemNameByID(id)
	end
	if not Plain(name) then name = GetActionText and GetActionText(slot) end      -- a macro's name
	local bind = f.commandName and GetBindingKey and GetBindingKey(f.commandName) or nil
	if not Plain(bind) then bind = nil end
	n.text = Clean(Plain(name) and name or (kind or "?")) .. (bind and (" [" .. bind .. "]") or "")
	n.data = { action = slot, kind = kind, id = id, bind = bind }
	if not n.checked then n.checked = nil end       -- the button is a check box: lit while the action is on, else no state
	if kind == "item" and GetActionCount then
		local count = GetActionCount(slot)
		if Plain(count) then n.data.count = count end
	end
	if IsUsableAction then
		local usable = IsUsableAction(slot)
		if Plain(usable) and usable == false then n.data.usable = false end
	end
	if GetActionCooldown then
		local ok, start, duration = pcall(GetActionCooldown, slot)
		if ok and Plain(start) and Plain(duration) and duration > 1.5 then
			local left = math.ceil(start + duration - GetTime())
			if left > 0 then n.data.cooldown = left end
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
	local name = C_Spell and C_Spell.GetSpellName and C_Spell.GetSpellName(spell)
	n.text = Clean(Plain(name) and name or ("stance " .. i))
	n.data = { stance = i, id = spell }
	n.checked = nil                                 -- the button is a check box; `selected` says which is in use
	if Plain(active) and active then n.selected = true end
	return "row"
end)

-- a bag on the bags' bar (the backpack and the bags equipped): its name, how full it is. It comes before the bag
-- slots' adapter: these buttons know a bag too, but are no slot of one
T:Adapter("bagbar", function(n, f)
	local key = n.key
	if not (key == "MainMenuBarBackpackButton" or key:match("^CharacterBag%dSlot$") or key:match("^CharacterReagentBag%dSlot$")) then
		return
	end
	if not (f.GetBagID and C_Container and C_Container.GetContainerNumSlots) then return end
	local ok, bag = pcall(f.GetBagID, f)
	if not ok or not Plain(bag) then return end
	local size = C_Container.GetContainerNumSlots(bag)
	if not Plain(size) or size <= 0 then return "empty" end        -- no bag is equipped there
	local free = C_Container.GetContainerNumFreeSlots and C_Container.GetContainerNumFreeSlots(bag) or nil
	if not Plain(free) then free = nil end
	local name = C_Container.GetBagName and C_Container.GetBagName(bag)
	n.text = Clean(Plain(name) and name or ("bag " .. bag)) .. (free and (" " .. (size - free) .. "/" .. size) or "")
	n.data = { bag = bag, size = size, free = free }
	return "row"
end)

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
