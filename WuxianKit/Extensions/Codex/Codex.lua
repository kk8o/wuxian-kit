-- 图鉴 (Codex): the player's characters for wuxianwow.com's 我的角色. Every character that logs in is kept in the
-- account's saved variables (its name, realm, class, race, level and professions, and what it wears and its talents, for the
-- site's 战斗模拟器: the items with their enchants, the talent nodes with points in them); /wk codex (or the button on its page)
-- opens a small window: tick the characters, copy the link (Ctrl+C) and open it in a browser, or paste it into the site's
-- 我的角色. The link's part after # never reaches the site's server, and the site keeps the characters in that browser only.
-- Nothing is sent from the game.
--
-- 解谜进度 (the site's 解谜与彩蛋): for the character logged in, the extension asks the game about the quests and items on its
-- list (Secrets.lua, made by tools/codex_secrets.py from the site's data/secrets.json): a quest done
-- (C_QuestLog.IsQuestFlaggedCompleted, hidden flag quests too), an item had (a toy, a mount or a pet learned, or one in the
-- bags, the bank or worn). What was met once stays met (a key used up was had); what was asked and not met is the last
-- answer. It asks at login, when a quest is turned in, a toy, mount or pet learned, the bags settle (at most every 2 s),
-- and when the window opens. A call the client lacks, that errors or answers a secret value counts as not asked.
--
-- 副本任务 (the site's instance pages, 接任务: its docs/inst-quests.md): with the 解谜 list, the extension asks about the
-- instance quests of Quests.lua (tools/codex_quests.py, from the site's data/inst_quests.json): a quest done stays done;
-- and it reads the quest log (every quest in it). It asks at the same moments, and when a quest is accepted or removed.
-- 接任务人: when the game shows a quest's text (QUEST_DETAIL) or a quest is accepted (QUEST_ACCEPTED), the extension keeps
-- who gave it and where, in codex.db.givers[quest] = { npc or obj (from the quest giver's GUID), item (the item that
-- starts it), name, map, x, y (outside: the player's map, 0-100), inst (inside an instance: its map; no position there),
-- seen, build }; the latest wins, 2,000 at most (the oldest go). Not in the code: the site's tools/ingame_givers.py reads
-- them from the saved variables of the site owner's game.
-- NPC: when the player deals with an NPC (a creature or a vehicle: its gossip, its quest greeting, a quest's text,
-- progress or reward, its shop; not in combat), the extension keeps it in codex.db.npcs[npc] = { name, sub (its title:
-- the tooltip's second line when that is not the level, faction or PvP line), level, map, x, y (outside: the player's
-- map, 0-100, two decimals), inst (inside an instance: its map; no position there), area, zone (the subzone and the
-- zone), near (in reach: CheckInteractDistance 3), starts = { [quest] = seen } (the quests it gives: its gossip and
-- greeting, a quest's text), ends = { [quest] = seen } (those it takes: its gossip and greeting, a quest's progress and
-- reward), shop = { seen, repairs, items = { { item, copper, stack, limited (numAvailable when limited), cost = { { item
-- | currency, n } ... }, rep = { faction, standing } (the reputation an item asks for, read off its tooltip) } ... } in
-- the shop's order, standing = { faction, name, standing, value } (the player's with that faction) }, seen, build }. Met
-- again: the quests add up, the rest is the latest read, the shop the last one read whole; 2,000 at most (the oldest
-- go). What is new (an NPC, a quest, a shop's list) is told in the player's own chat; the option codex.db.npcNote turns
-- that off. Not in the code either: the site's tools/ingame_givers.py reads them.
--
-- The code (the site's app/src/mychar.ts reads it):
--   <character>[,<character>...]!<check>
--   character = class.level.race[.profession-skill...][*g<gear>][*t<talents>][*q<ids>][*r<ids>][*o<ids>][*p<ids>]
--               [*l<ids>][~name[@realm]]   ids: ChrClasses, ChrRaces, SkillLine; name and realm percent-encoded UTF-8
--   gear      = slot-item[-enchant] joined by "_", by slot: the inventory slot in decimal, the item and its enchant
--               (SpellItemEnchantment) in base 36; the shirt and the tabard left out
--   talents   = the nodes of the class's talent tree with points in them, by node: the rank, then the node's distance from the
--               one before (the first: from 0) in base 36, joined by "_" ("3a": rank 3, 10 on)
--   q r o p   = 解谜进度: q the quests asked and done, r asked and not done, o the items asked and had, p asked and not had;
--               ids ascending, the first itself, then each one's distance from the one before, in base 36, joined by "_";
--               a part with no ids left out, so all four for a character never asked about; q also holds the
--               副本任务 done (those not done are not written: the site takes an instance quest not in q as not done
--               when the code has *l)
--   l         = 副本任务: the quests in the quest log, written as q is; always there (empty: "*l") once the log was read
--               with a 副本任务 list, absent for a character never asked about
--   check     = two base-36 digits of h, h = (h * 31 + byte) % 1296 over the bytes before "!", from 0
local Kit = WuxianKit
local S = Kit.Skin
local C = S.C
local issecret = issecretvalue or function() return false end

local SITE = "https://wuxianwow.com/#me="
local SHOWN = 12                      -- characters listed in the window, the latest first

local L = Kit:Words {
	zhCN = { TITLE = "图鉴", WINDOW = "导出到无限图鉴", OPEN = "导出角色",
		HELP = "导出角色到无限图鉴（wuxianwow.com）的「我的角色」",
		HINT = "勾选要导出的角色，按 Ctrl+C 复制下面的链接，在浏览器里打开；也可以粘到图鉴「我的角色」的「导入角色码」。带上的装备、附魔与天赋可在图鉴的战斗模拟器里「用这个角色」，解谜进度在图鉴的「解谜与彩蛋」里显示，做过和已接的副本任务在副本页的「接任务」里标出。",
		PRIVATE = "链接里 # 后面的内容不会发给网站服务器，角色只保存在你的浏览器里。",
		WITH_NAME = "带上角色名和服务器", NONE = "还没有记录到角色：登录一次角色就会记下。", NONE_PICKED = "至少勾选一个角色。",
		MORE = "另有 %d 个角色没有列出（只列最近登录的 %d 个）。", FORGET = "移除", CLOSE = "关闭",
		STATUS = "已记录 %d 个角色。登录过的角色会自动记下（名字、服务器、职业、种族、等级、专业、装备与附魔、天赋、解谜进度、副本任务），接任务时记下接任务人与位置，打过交道的 NPC 记下位置、任务与商店货单（已记 %d 个），只存在本机。",
		GEAR = "装备 %d 件", TALENTS = "天赋 %d 点", SECRETS = "解谜 %d / %d", INSTQ = "副本任务 已接 %d",
		LEVEL = "%d 级",
		NPC_NOTE = "记下 NPC 时提示", NPC_NOTE_HINT = "在自己的聊天框里提示新记下的 NPC、任务与商店货单，只有自己看得见。",
		NOTED = "记下 %s", NOTED_WITH = "记下 %s（%s）", JOIN = "、",
		STARTS = "接 %d", ENDS = "交 %d", SHOP = "商店 %d 件" },
	enUS = { TITLE = "Codex", WINDOW = "Export to Wuxian Codex", OPEN = "Export characters",
		HELP = "export characters to Wuxian Codex (wuxianwow.com), its 我的角色",
		HINT = "Tick the characters, press Ctrl+C to copy the link below and open it in a browser; or paste it into the site's My characters, Import code. The gear, enchants and talents go along, for the site's combat simulator; the secrets progress shows in the site's Secrets, the instance quests done and taken on the instance pages.",
		PRIVATE = "What follows # in the link never reaches the site's server; the characters stay in your browser only.",
		WITH_NAME = "Include name and realm", NONE = "No character kept yet: log one in once.", NONE_PICKED = "Tick one character at least.",
		MORE = "%d more not listed (only the %d logged in last).", FORGET = "Remove", CLOSE = "Close",
		STATUS = "%d characters kept. Characters that log in are kept (name, realm, class, race, level, professions, gear and enchants, talents, secrets progress, instance quests), who gave a quest and where when it is taken, and the NPCs dealt with, their place, quests and shop (%d kept), on this computer only.",
		GEAR = "%d items", TALENTS = "%d talent points", SECRETS = "secrets %d / %d", INSTQ = "instance quests taken %d",
		LEVEL = "level %d",
		NPC_NOTE = "Tell when an NPC is kept", NPC_NOTE_HINT = "A line in your own chat for each NPC, quest and shop list newly kept; only you see it.",
		NOTED = "kept %s", NOTED_WITH = "kept %s (%s)", JOIN = ", ",
		STARTS = "gives %d", ENDS = "takes %d", SHOP = "shop %d items" },
}

local codex = Kit:Extension("codex", { title = L"TITLE", version = Kit.VERSION, defaults = { chars = {}, withName = true, givers = {},
	npcs = {}, npcNote = true } })

local function V(v)
	if issecret(v) then return nil end
	return v
end

-- the character logged in now, or nil while the client does not tell (a loading screen)
-- what the character wears: { slot, item, enchant } by slot (the shirt and the tabard left out)
local function Gear()
	local out = {}
	for slot = 1, 18 do
		local link = slot ~= 4 and V(GetInventoryItemLink("player", slot))
		local id, ench
		if type(link) == "string" then id, ench = link:match("item:(%d+):(%-?%d*)") end
		if id and tonumber(id) > 0 then out[#out + 1] = { slot, tonumber(id), math.max(tonumber(ench) or 0, 0) } end
	end
	return out
end

-- the talent tree's nodes with points in them: { node, rank } by node; {} when the client has no talent tree to read
local function Talents()
	local out = {}
	local ok = pcall(function()
		local cfg = C_ClassTalents.GetActiveConfigID()
		local info = cfg and C_Traits.GetConfigInfo(cfg)
		local tree = info and info.treeIDs and info.treeIDs[1]
		if not tree then return end
		for _, node in ipairs(C_Traits.GetTreeNodes(tree) or {}) do
			local n = C_Traits.GetNodeInfo(cfg, node)
			local rank = n and V(n.ranksPurchased)
			if rank and rank > 0 then out[#out + 1] = { node, math.min(rank, 9) } end
		end
	end)
	if not ok then return {} end
	table.sort(out, function(a, b) return a[1] < b[1] end)
	return out
end

local function Current()
	local name = GetUnitName and V(GetUnitName("player", true)) or V((UnitName("player")))
	local realm = V(GetRealmName())
	local _, _, cls = UnitClass("player")
	local _, _, race = UnitRace("player")
	local lv = V(UnitLevel("player"))
	cls, race = V(cls), V(race)
	if not (name and realm and cls and lv and lv > 0) then return nil end
	local profs, list = {}, { GetProfessions() }
	for n = 1, select("#", GetProfessions()) do
		local i = list[n]
		if i then
			local _, _, level, _, _, _, line = GetProfessionInfo(i)
			if V(line) and V(level) then profs[#profs + 1] = { line, level } end
		end
	end
	return { name = name, realm = realm, cls = cls, race = race or 0, lv = lv, profs = profs, gear = Gear(), talents = Talents(), seen = time() }
end

local me                            -- the key of the character logged in, once kept

local function Remember()
	local c = Current()
	if not (c and type(codex.db.chars) == "table") then return end
	me = c.realm .. "|" .. c.name
	local was = codex.db.chars[me]
	if type(was) == "table" and type(was.secrets) == "table" then c.secrets = was.secrets end
	if type(was) == "table" and type(was.instq) == "table" then c.instq = was.instq end
	codex.db.chars[me] = c
end

------------------------------------------------------------------------------------------------------------------------
-- 解谜进度: secrets = { q = { [quest] = true }, r = {...}, o = { [item] = true }, p = {...}, stamp, at } on the character

-- what fn answers, or nothing when the client lacks it or it errors
local function Ask(fn, ...)
	if type(fn) ~= "function" then return end
	local r = { pcall(fn, ...) }
	if not r[1] then return end
	return unpack(r, 2, table.maxn(r))
end

-- true: done; false: not done; nil: no answer
local function QuestDone(id)
	local done = V((Ask(C_QuestLog and C_QuestLog.IsQuestFlaggedCompleted, id)))
	if type(done) == "boolean" then return done end
end

-- true: had (a toy, a mount or a pet learned, or one in the bags, the bank or worn); false: not; nil: no answer;
-- "later": not had so far, and the client has not loaded the item yet (the mount and pet calls answer nothing till then)
local function ItemHad(id, last)
	if V((Ask(PlayerHasToy or (C_ToyBox and C_ToyBox.PlayerHasToy), id))) == true then return true end
	local mj = C_MountJournal
	local mount = mj and V((Ask(mj.GetMountFromItem, id)))
	if type(mount) == "number" and V((select(11, Ask(mj.GetMountInfoByID, mount)))) == true then return true end
	local pj = C_PetJournal
	local species = pj and V((select(13, Ask(pj.GetPetInfoByItemID, id))))
	if type(species) == "number" then
		local n = V((Ask(pj.GetNumCollectedInfo, species)))
		if type(n) == "number" and n > 0 then return true end
	end
	local count = V((Ask(C_Item and C_Item.GetItemCount, id, true)))
	if type(count) ~= "number" then return nil end
	if count > 0 then return true end
	if not last and V((Ask(C_Item.IsItemDataCachedByID, id))) == false then
		Ask(C_Item.RequestLoadItemDataByID, id)
		return "later"
	end
	return false
end

-- the quests in the quest log ({ [quest] = true }; the headers and the hidden ones left out), or nil when the client
-- does not tell
local function QuestLog()
	local log = C_QuestLog
	local n = log and V((Ask(log.GetNumQuestLogEntries)))
	if type(n) ~= "number" then return nil end
	local out = {}
	for i = 1, n do
		local info = V((Ask(log.GetInfo, i)))
		local id = type(info) == "table" and not V(info.isHeader) and not V(info.isHidden) and V(info.questID)
		if type(id) == "number" and id > 0 then out[id] = true end
	end
	return out
end

-- 副本任务: instq = { q = { [quest] = true } done, l = { [quest] = true } the quest log, stamp, at } on the character
local function ScanInstance(c)
	local list = codex.quests
	if type(list) ~= "table" or type(list.q) ~= "table" then return end
	local iq = type(c.instq) == "table" and c.instq or {}
	iq.q = type(iq.q) == "table" and iq.q or {}
	for _, id in ipairs(list.q) do
		if QuestDone(id) then iq.q[id] = true end
	end
	local log = QuestLog()
	if log then iq.l = log end                                     -- the log not told: as last read
	iq.stamp, iq.at = list.stamp, time()
	c.instq = iq
end

-- asks the game about the list for the character logged in; last: the second pass, for the items loaded since the first
local function Scan(last)
	local list, c = codex.secrets, me and type(codex.db.chars) == "table" and codex.db.chars[me]
	if type(c) ~= "table" then return end
	if not last then ScanInstance(c) end
	if type(list) ~= "table" then return end
	local s = type(c.secrets) == "table" and c.secrets or {}
	s.q, s.o = type(s.q) == "table" and s.q or {}, type(s.o) == "table" and s.o or {}
	local r, p, later = {}, {}, false
	for _, id in ipairs(list.q or {}) do
		local done = QuestDone(id)
		if done then s.q[id] = true elseif done == false and not s.q[id] then r[id] = true end
	end
	for _, id in ipairs(list.i or {}) do
		local had = ItemHad(id, last)
		if had == true then
			s.o[id] = true
		elseif had == "later" then
			later = true
			if type(s.p) == "table" and s.p[id] then p[id] = true end     -- as last asked, till the second pass
		elseif had == false and not s.o[id] then
			p[id] = true
		end
	end
	s.r, s.p, s.stamp, s.at = r, p, list.stamp, time()
	c.secrets = s
	if later then C_Timer.After(2, function() Scan(true) end) end
end
codex.Scan = Scan

-- after things have settled: at most one scan every 2 s
local scanning
local function ScanSoon()
	if scanning then return end
	scanning = true
	C_Timer.After(2, function()
		scanning = nil
		Scan()
	end)
end

-- the characters kept, the latest first: { key, char }
local function Kept()
	local out = {}
	for key, c in pairs(type(codex.db.chars) == "table" and codex.db.chars or {}) do
		if type(c) == "table" and c.cls and c.lv then out[#out + 1] = { key = key, char = c } end
	end
	table.sort(out, function(a, b) return (a.char.seen or 0) > (b.char.seen or 0) end)
	return out
end

local function Pct(s)
	return (tostring(s):gsub("[^%w%-_]", function(ch) return ("%%%02X"):format(ch:byte()) end))
end

local function B36(n)
	local DIGITS, out = "0123456789abcdefghijklmnopqrstuvwxyz", ""
	n = math.floor(n)
	repeat
		local d = n % 36
		out = DIGITS:sub(d + 1, d + 1) .. out
		n = math.floor(n / 36)
	until n == 0
	return out
end

-- the *g and *t parts of a character's code ("" when it has none)
local function GearCode(gear)
	local parts = {}
	for _, g in ipairs(gear or {}) do
		parts[#parts + 1] = g[1] .. "-" .. B36(g[2]) .. ((g[3] or 0) > 0 and ("-" .. B36(g[3])) or "")
	end
	return #parts > 0 and ("*g" .. table.concat(parts, "_")) or ""
end
local function TalentCode(talents)
	local parts, last = {}, 0
	for _, t in ipairs(talents or {}) do
		parts[#parts + 1] = t[2] .. B36(t[1] - last)
		last = t[1]
	end
	return #parts > 0 and ("*t" .. table.concat(parts, "_")) or ""
end
-- a set of ids ({ [id] = true }) as one part of 解谜进度 ("" when it has none), leaving out those in skip
local function IdsCode(tag, set, skip)
	local ids = {}
	for id, on in pairs(type(set) == "table" and set or {}) do
		if on and type(id) == "number" and not (type(skip) == "table" and skip[id]) then ids[#ids + 1] = id end
	end
	table.sort(ids)
	local parts, last = {}, 0
	for _, id in ipairs(ids) do
		parts[#parts + 1] = B36(id - last)
		last = id
	end
	return #parts > 0 and ("*" .. tag .. table.concat(parts, "_")) or ""
end
-- the *q *r *o *p parts, then *l ("" for a character never asked about): q the 解谜 quests and the 副本任务 done
local function SecretsCode(s, iq)
	local hasS, hasI = type(s) == "table", type(iq) == "table"
	if not (hasS or hasI) then return "" end
	s = hasS and s or {}
	local q = {}
	for _, set in ipairs({ s.q, hasI and iq.q or nil }) do
		for id, on in pairs(type(set) == "table" and set or {}) do
			if on then q[id] = true end
		end
	end
	local out = IdsCode("q", q) .. IdsCode("r", s.r, q) .. IdsCode("o", s.o) .. IdsCode("p", s.p, s.o)
	if hasI and type(iq.l) == "table" then
		local l = IdsCode("l", iq.l)
		out = out .. (l ~= "" and l or "*l")
	end
	return out
end
-- 副本任务 in the quest log now: those of the list (nil for a character never asked about)
local function TakenCount(iq)
	if type(iq) ~= "table" or type(iq.l) ~= "table" then return nil end
	local n = 0
	for _, id in ipairs(type(codex.quests) == "table" and type(codex.quests.q) == "table" and codex.quests.q or {}) do
		if iq.l[id] then n = n + 1 end
	end
	return n
end
-- 解谜进度 as counts, as in the code: met (q and o), asked (met, r and p); nil for a character never asked about
local function Count(set, skip)
	local n = 0
	for id, on in pairs(type(set) == "table" and set or {}) do
		if on and not (type(skip) == "table" and skip[id]) then n = n + 1 end
	end
	return n
end
local function SecretsCount(s)
	if type(s) ~= "table" then return nil end
	local met = Count(s.q) + Count(s.o)
	return met, met + Count(s.r, s.q) + Count(s.p, s.o)
end

local function Check(s)
	local h = 0
	for i = 1, #s do h = (h * 31 + s:byte(i)) % 1296 end
	local DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
	local a, b = math.floor(h / 36) + 1, h % 36 + 1
	return DIGITS:sub(a, a) .. DIGITS:sub(b, b)
end

-- the code of the characters given, with their names or without
function codex.Code(chars, withName)
	local parts = {}
	for _, c in ipairs(chars) do
		local p = { c.cls, c.lv, c.race or 0 }
		for _, pr in ipairs(c.profs or {}) do p[#p + 1] = pr[1] .. "-" .. pr[2] end
		local s = table.concat(p, ".") .. GearCode(c.gear) .. TalentCode(c.talents) .. SecretsCode(c.secrets, c.instq)
		if withName and c.name then s = s .. "~" .. Pct(c.name) .. (c.realm and ("@" .. Pct(c.realm)) or "") end
		parts[#parts + 1] = s
	end
	local payload = table.concat(parts, ",")
	return payload .. "!" .. Check(payload)
end

local function Who(c)
	local cls = GetClassInfo and GetClassInfo(c.cls)
	local race = C_CreatureInfo and C_CreatureInfo.GetRaceInfo and C_CreatureInfo.GetRaceInfo(c.race or 0)
	local s = ("%s · %s · %s %s%s"):format(c.name or "?", c.realm or "?", L.LEVEL:format(c.lv), race and race.raceName or "", cls or "")
	if c.gear and #c.gear > 0 then s = s .. " · " .. L.GEAR:format(#c.gear) end
	local pts = 0
	for _, t in ipairs(c.talents or {}) do pts = pts + t[2] end
	if pts > 0 then s = s .. " · " .. L.TALENTS:format(pts) end
	local met, asked = SecretsCount(c.secrets)
	if asked and asked > 0 then s = s .. " · " .. L.SECRETS:format(met, asked) end
	local taken = TakenCount(c.instq)
	if taken and taken > 0 then s = s .. " · " .. L.INSTQ:format(taken) end
	return s
end

------------------------------------------------------------------------------------------------------------------------
-- 接任务人: codex.db.givers[quest] = { npc | obj, item, name, map, x, y | inst, seen, build }

local GIVERS = 2000                   -- kept at most; the oldest go first

-- the quest giver: { npc | obj, name }; false for a player (a quest shared); nil when the client does not tell
local function GiverOf(unit)
	local guid = V((Ask(UnitGUID, unit)))
	if type(guid) ~= "string" then return nil end
	local kind = guid:match("^(%a+)%-")
	if kind == "Player" then return false end
	local id = tonumber(guid:match("^%a+%-%d+%-%d+%-%d+%-%d+%-(%d+)") or "")
	if not id then return nil end
	local out = { name = Kit:Clean(V((Ask(UnitName, unit)))) }
	if kind == "Creature" or kind == "Vehicle" then out.npc = id elseif kind == "GameObject" then out.obj = id else return nil end
	return out
end

-- where the player is: inside an instance { inst }, else { map, x, y } (x, y 0-100, in steps of 1 / scale: a tenth when
-- not given)
local function Where(scale)
	scale = scale or 10
	local inside, kind = Ask(IsInInstance)
	if V(inside) and V(kind) ~= "none" then
		local inst = V((select(8, Ask(GetInstanceInfo))))
		return { inst = type(inst) == "number" and inst or nil }
	end
	local map = C_Map and V((Ask(C_Map.GetBestMapForUnit, "player")))
	if type(map) ~= "number" then return {} end
	local out = { map = map }
	local pos = V((Ask(C_Map.GetPlayerMapPosition, map, "player")))
	if type(pos) == "table" and type(pos.GetXY) == "function" then
		local x, y = Ask(pos.GetXY, pos)
		x, y = V(x), V(y)
		if type(x) == "number" and type(y) == "number" and (x > 0 or y > 0) then
			out.x, out.y = math.floor(x * 100 * scale + 0.5) / scale, math.floor(y * 100 * scale + 0.5) / scale
		end
	end
	return out
end

local function Build()
	local version, build = Ask(GetBuildInfo)
	version, build = V(version), V(build)
	if type(version) == "string" and build then return version .. "." .. tostring(build) end
end

-- the record for a quest the game shows or accepts now (unit: who the quest frame talks to), or nil when it says
-- nothing (a quest a player shared, or no giver, item or instance known)
local function Giver(unit, item)
	local who = GiverOf(unit)
	item = V(item)
	local fromItem = type(item) == "number" and item > 0
	if who == false and not fromItem then return nil end           -- a player shared it
	local rec = Where()
	for k, v in pairs(who or {}) do rec[k] = v end
	if fromItem then rec.item = item end
	if not (rec.npc or rec.obj or rec.item or rec.inst) then return nil end
	rec.seen, rec.build = time(), Build()
	return rec
end

local function Keep(quest, rec)
	if type(codex.db.givers) ~= "table" then codex.db.givers = {} end
	local g = codex.db.givers
	local new = g[quest] == nil
	g[quest] = rec
	if not new then return end
	local n, oldest, at = 0, nil, math.huge
	for id, r in pairs(g) do
		n = n + 1
		local seen = type(r) == "table" and tonumber(r.seen) or 0
		if seen < at or (seen == at and id < oldest) then oldest, at = id, seen end
	end
	if n > GIVERS and oldest then g[oldest] = nil end
end

local showing                         -- the quest the game shows now: { quest, rec }

local function Detail(item)
	local quest = V((Ask(GetQuestID)))
	if type(quest) ~= "number" or quest <= 0 then showing = nil return end
	local rec = Giver("questnpc", item) or (not item and Giver("npc"))
	showing = { quest = quest, rec = rec }
	if rec then Keep(quest, rec) end
end
codex.Detail = Detail

local function Accepted(quest)
	quest = V(quest)
	if type(quest) ~= "number" or quest <= 0 then return end
	local rec
	if showing and showing.quest == quest then
		rec = showing.rec
		if rec then rec.seen = time() end
	else
		rec = Giver("questnpc")
	end
	showing = nil
	if rec then Keep(quest, rec) end
end
codex.Accepted = Accepted

------------------------------------------------------------------------------------------------------------------------
-- NPC: codex.db.npcs[npc] = { name, sub, level, map, x, y | inst, area, zone, near, starts, ends, shop, seen, build }

local NPCS = 2000                     -- kept at most; the oldest go first
local LATEST = { "name", "sub", "level", "area", "zone", "near" }     -- false in what was read: known to be none

local function Fighting()
	return V((Ask(InCombatLockdown))) == true
end

-- the NPC one of the units is (the first whose GUID is told): unit, id; nothing for a player, a game object or none
local function NpcOf(...)
	for i = 1, select("#", ...) do
		local unit = select(i, ...)
		local who = GiverOf(unit)
		if who == false or (who and not who.npc) then return end
		if who then return unit, who.npc, who.name end
	end
end

-- its title: the tooltip's second line, unless that is the level line, the faction's or PvP; false: none; nil: not told
local function Title(unit)
	local tip = C_TooltipInfo and V((Ask(C_TooltipInfo.GetUnit, unit)))
	if type(tip) ~= "table" or type(tip.lines) ~= "table" then return nil end
	local line = tip.lines[2]
	if type(line) ~= "table" then return false end
	if issecret(line.leftText) then return nil end
	local text = Kit:Clean(line.leftText)
	if not text then return false end
	local level = type(LEVEL) == "string" and LEVEL ~= "" and LEVEL or "等级"
	if text:find(level, 1, true) then return false end
	for _, other in ipairs({ FACTION_ALLIANCE or "联盟", FACTION_HORDE or "部落", PVP or "PvP" }) do
		if text == other then return false end
	end
	return text:match("^<(.+)>$") or text
end

-- what the game tells of the NPC now (false: told none, nil: not told)
local function Look(unit, name)
	local lv = V((Ask(UnitLevel, unit)))
	local look = Where(100)
	look.name, look.sub = name, Title(unit)
	if type(lv) == "number" then look.level = lv > 0 and lv or false end
	local area, zone = V((Ask(GetSubZoneText))), V((Ask(GetZoneText)))
	if type(area) == "string" then look.area = Kit:Clean(area) or false end
	if type(zone) == "string" then look.zone = Kit:Clean(zone) or false end
	local near = V((Ask(CheckInteractDistance, unit, 3)))
	if near ~= nil then look.near = near and true or false end
	return look
end

-- the NPC's record, met now: the latest read on the old one (made when new; the oldest goes past NPCS); rec, new
local function Meet(id, look)
	if type(codex.db.npcs) ~= "table" then codex.db.npcs = {} end
	local all = codex.db.npcs
	local r, new = all[id], false
	if type(r) ~= "table" then
		r, new = {}, true
		all[id] = r
	end
	for _, k in ipairs(LATEST) do
		if look[k] ~= nil then r[k] = look[k] or nil end
	end
	if look.map or look.inst then r.map, r.x, r.y, r.inst = look.map, look.x, look.y, look.inst end
	r.seen, r.build = time(), Build() or r.build
	if new then
		local n, oldest, at = 0, nil, math.huge
		for k, x in pairs(all) do
			n = n + 1
			local seen = type(x) == "table" and tonumber(x.seen) or 0
			if k ~= id and (seen < at or (seen == at and k < oldest)) then oldest, at = k, seen end
		end
		if n > NPCS and oldest then all[oldest] = nil end
	end
	return r, new
end

-- quests into r.starts or r.ends (a set: { [quest] = seen }); how many were not there yet
local function AddQuests(r, key, ids)
	local set, added = type(r[key]) == "table" and r[key] or {}, 0
	for _, id in ipairs(ids) do
		if set[id] == nil then added = added + 1 end
		set[id] = time()
	end
	if next(set) then r[key] = set end
	return added
end

local function Size(set)
	local n = 0
	for _ in pairs(type(set) == "table" and set or {}) do n = n + 1 end
	return n
end

-- a line in the player's own chat (never a chat channel), unless codex.db.npcNote is off
local function Note(r, id, shop)
	if codex.db.npcNote == false then return end
	local parts = {}
	local starts, ends = Size(r.starts), Size(r.ends)
	if starts > 0 then parts[#parts + 1] = L.STARTS:format(starts) end
	if ends > 0 then parts[#parts + 1] = L.ENDS:format(ends) end
	if shop then parts[#parts + 1] = L.SHOP:format(#shop.items) end
	local name = r.name or ("#" .. id)
	codex:Tell(#parts > 0 and L.NOTED_WITH:format(name, table.concat(parts, L.JOIN)) or L.NOTED:format(name))
end

-- the quest ids in a list of quest infos ({ questID } each)
local function Ids(list)
	local out = {}
	for _, q in ipairs(type(list) == "table" and list or {}) do
		local id = type(q) == "table" and V(q.questID)
		if type(id) == "number" and id > 0 then out[#out + 1] = id end
	end
	return out
end

-- the NPC talked to (one of units) gives starts and takes ends; kept, and told when something is new
local function Talk(units, starts, ends)
	if Fighting() then return end
	local unit, id, name = NpcOf(unpack(units))
	if not id then return end
	local r, new = Meet(id, Look(unit, name))
	local added = AddQuests(r, "starts", starts or {}) + AddQuests(r, "ends", ends or {})
	if new or added > 0 then Note(r, id) end
	return r
end

local function Gossip()
	local g = C_GossipInfo
	if not g then return end
	Talk({ "npc" }, Ids(V((Ask(g.GetAvailableQuests)))), Ids(V((Ask(g.GetActiveQuests)))))
end
codex.Gossip = Gossip

-- the quest log's quest of a title (an active quest the greeting names only by its title)
local function LogQuest(title)
	local log = C_QuestLog
	local n = log and V((Ask(log.GetNumQuestLogEntries)))
	if type(title) ~= "string" or type(n) ~= "number" then return nil end
	for i = 1, n do
		local info = V((Ask(log.GetInfo, i)))
		if type(info) == "table" and not V(info.isHeader) and V(info.title) == title then return V(info.questID) end
	end
end

local function Greeting()
	local starts, ends = {}, {}
	for i = 1, tonumber(V((Ask(GetNumAvailableQuests)))) or 0 do
		local id = V((select(5, Ask(GetAvailableQuestInfo, i))))
		if type(id) == "number" and id > 0 then starts[#starts + 1] = id end
	end
	for i = 1, tonumber(V((Ask(GetNumActiveQuests)))) or 0 do
		local id = V((Ask(GetActiveQuestID, i)))
		if type(id) ~= "number" or id <= 0 then id = LogQuest(V((Ask(GetActiveTitle, i)))) end
		if type(id) == "number" and id > 0 then ends[#ends + 1] = id end
	end
	Talk({ "questnpc", "npc" }, starts, ends)
end
codex.Greeting = Greeting

-- a quest's text (gives), its progress or its reward (takes)
local function QuestTalk(key)
	local quest = V((Ask(GetQuestID)))
	if type(quest) ~= "number" or quest <= 0 then return end
	Talk({ "questnpc", "npc" }, key == "starts" and { quest } or nil, key == "ends" and { quest } or nil)
end

-- the shop -------------------------------------------------------------------------------------------------------------

-- the reputation patterns ("需要 树皮地洞 - 尊敬"): the client's own (ITEM_REQ_REPUTATION), then the Chinese one
local function RepPatterns()
	local out = {}
	if type(ITEM_REQ_REPUTATION) == "string" and select(2, ITEM_REQ_REPUTATION:gsub("%%s", "")) == 2 then
		local p = ITEM_REQ_REPUTATION:gsub("[%(%)%.%%%+%-%*%?%[%]%^%$]", "%%%0"):gsub("%%%%s", "(.-)")
		out[#out + 1] = "^" .. p .. "$"
	end
	out[#out + 1] = "需要(.-) %- (.+)"
	return out
end

-- the standing names (FACTION_STANDING_LABEL1..8, and the female ones): { [name] = reaction }
local function Standings()
	local out = {}
	for i = 1, 8 do
		for _, k in ipairs({ "FACTION_STANDING_LABEL" .. i, "FACTION_STANDING_LABEL" .. i .. "_FEMALE" }) do
			local s = _G[k]
			if type(s) == "string" and s ~= "" then out[s] = i end
		end
	end
	return out
end

local function Trim(s) return (s:gsub("^%s+", ""):gsub("%s+$", "")) end

-- the reputation the shop's item i asks for: { faction, standing } off its tooltip, or nil
local function Rep(i)
	local tip = C_TooltipInfo and V((Ask(C_TooltipInfo.GetMerchantItem, i)))
	if type(tip) ~= "table" or type(tip.lines) ~= "table" then return nil end
	local patterns, standings = RepPatterns(), Standings()
	for _, line in ipairs(tip.lines) do
		local text = type(line) == "table" and Kit:Clean(line.leftText)
		for _, p in ipairs(text and patterns or {}) do
			local faction, standing = text:match(p)
			if faction then
				faction, standing = Trim(faction), Trim(standing)
				if faction ~= "" and standings[standing] then return { faction = faction, standing = standing } end
			end
		end
	end
end

-- what item i costs besides money: { { item | currency, n } ... }, or nil
local function Cost(i)
	local n = V((Ask(GetMerchantItemCostInfo, i)))
	if type(n) ~= "number" or n <= 0 then return nil end
	local out = {}
	for j = 1, n do
		local _, value, link = Ask(GetMerchantItemCostItem, i, j)
		value, link = V(value), V(link)
		if type(value) == "number" and type(link) == "string" then
			local cur, item = tonumber(link:match("currency:(%d+)") or ""), tonumber(link:match("item:(%d+)") or "")
			if cur then out[#out + 1] = { currency = cur, n = value } elseif item then out[#out + 1] = { item = item, n = value } end
		end
	end
	return #out > 0 and out or nil
end

-- the player's standing with a faction (by its name, among the factions listed): { faction, name, standing, value }
local function Standing(name)
	local rep = C_Reputation
	local n = rep and V((Ask(rep.GetNumFactions)))
	for i = 1, type(n) == "number" and n or 0 do
		local d = V((Ask(rep.GetFactionDataByIndex, i)))
		if type(d) == "table" and V(d.name) == name then
			local reaction, value = V(d.reaction), V(d.currentStanding)
			local label = type(reaction) == "number" and _G["FACTION_STANDING_LABEL" .. reaction]
			return { faction = V(d.factionID), name = name, standing = type(label) == "string" and label or nil,
				value = type(value) == "number" and value or nil }
		end
	end
	return { name = name }
end

-- the shop open now: { seen, repairs, items, standing }, and whether every item was told (an item not loaded yet has no
-- link); nil when the client does not tell
local function Shop()
	local n = V((Ask(GetMerchantNumItems)))
	if type(n) ~= "number" then return nil end
	local mf = C_MerchantFrame
	local newer = mf and type(mf.GetItemInfo) == "function"
	local items, whole, rep = {}, true, nil
	for i = 1, n do
		local link = V((Ask(GetMerchantItemLink, i)))
		local item = type(link) == "string" and tonumber(link:match("item:(%d+)") or "")
		local price, stack, avail
		if newer then
			local info = V((Ask(mf.GetItemInfo, i)))
			if type(info) == "table" then price, stack, avail = V(info.price), V(info.stackCount), V(info.numAvailable) end
		else
			local _, _, p, s, a = Ask(GetMerchantItemInfo, i)
			price, stack, avail = V(p), V(s), V(a)
		end
		if item and item > 0 then
			local row = { item = item, copper = type(price) == "number" and price or nil,
				stack = type(stack) == "number" and stack or nil, cost = Cost(i), rep = Rep(i) }
			if type(avail) == "number" and avail >= 0 then row.limited = avail end
			rep = rep or row.rep
			items[#items + 1] = row
		else
			whole = false
		end
	end
	local shop = { seen = time(), items = items, repairs = V((Ask(CanMerchantRepair))) and true or nil }
	if rep then shop.standing = Standing(rep.faction) end
	return shop, whole
end
codex.Shop = Shop

-- a shop's list as text, to tell a change (what is left the same when the player buys: how many a limited one has left)
local function ShopKey(shop)
	if type(shop) ~= "table" then return "" end
	local parts = { shop.repairs and "r" or "-" }
	for _, it in ipairs(type(shop.items) == "table" and shop.items or {}) do
		local p = { tostring(it.item), tostring(it.copper), tostring(it.stack), it.limited and "l" or "-" }
		for _, c in ipairs(type(it.cost) == "table" and it.cost or {}) do
			p[#p + 1] = (c.item and ("i" .. tostring(c.item)) or ("c" .. tostring(c.currency))) .. "x" .. tostring(c.n)
		end
		if type(it.rep) == "table" then p[#p + 1] = tostring(it.rep.faction) .. "=" .. tostring(it.rep.standing) end
		parts[#parts + 1] = table.concat(p, ",")
	end
	return table.concat(parts, ";")
end

local merchant                        -- the shop open now: { id, tries, reading }

-- reads the shop open now into its NPC's record (one not whole is kept only for an NPC with no shop yet, or at the last
-- try; tried again a second later); told when the list is new or changed
local TRIES = 4
local function ReadShop()
	local m = merchant
	if not m then return end
	m.reading = nil
	if Fighting() then                                             -- after the fight, if it is still open
		m.reading = true
		C_Timer.After(1, ReadShop)
		return
	end
	local _, id = NpcOf("npc")
	local r = id == m.id and type(codex.db.npcs) == "table" and codex.db.npcs[id]
	if type(r) ~= "table" then return end
	local shop, whole = Shop()
	if not shop then return end
	m.tries = m.tries + 1
	local last = m.tries >= TRIES
	if not (whole or last) then
		m.reading = true
		C_Timer.After(1, ReadShop)
		if r.shop then return end
	end
	local changed = ShopKey(r.shop) ~= ShopKey(shop)
	r.shop = shop
	if changed and (whole or last) then Note(r, id, shop) end
end
codex.ReadShop = ReadShop

local function MerchantShow()
	merchant = nil
	if Fighting() then return end
	local unit, id, name = NpcOf("npc")
	if not id then return end
	Meet(id, Look(unit, name))
	merchant = { id = id, tries = 0, reading = true }
	C_Timer.After(0.3, ReadShop)
end

local function MerchantUpdate()
	if merchant and not merchant.reading then
		merchant.reading = true
		C_Timer.After(0.3, ReadShop)
	end
end

------------------------------------------------------------------------------------------------------------------------
-- the window

local f
local W = 560
local off = {}                        -- the keys ticked off in this window (all ticked when it opens)

local function Link()
	local picked = {}
	for _, k in ipairs(Kept()) do
		if not off[k.key] and #picked < SHOWN then picked[#picked + 1] = k.char end
	end
	if #picked == 0 then return nil end
	return SITE .. codex.Code(picked, codex.db.withName)
end

local Draw

local function Frame()
	if f then return f end
	f = S.Panel("WuxianKitCodexWindow", W, 200, "codex")
	tinsert(UISpecialFrames, "WuxianKitCodexWindow")
	f.title = S.Text(f, C.gold)
	f.title:SetPoint("TOPLEFT", 14, -12)
	f.close = S.Button(f, "×", false, function() f:Hide() end)
	f.close:SetSize(24, 24)
	f.close:SetPoint("TOPRIGHT", -8, -8)
	f.hint = S.Text(f, C.fg)
	f.hint:SetWidth(W - 28)
	f.rows, f.forgets = {}, {}
	f.name = S.Check(f, function(_, on)
		codex.db.withName = on
		Draw()
	end)
	f.more = S.Text(f, C.muted, true)
	f.more:SetWidth(W - 28)
	f.edit = S.Edit(f, function() end)
	f.edit:SetWidth(W - 28)
	f.edit:SetMaxLetters(0)
	f.edit:SetScript("OnTextChanged", function(self, user)        -- read only: what was typed goes, the link stays
		if user then
			self:SetText(self.link or "")
			self:HighlightText()
		end
	end)
	f.edit:SetScript("OnEditFocusGained", function(self) self:HighlightText() end)
	f.edit:SetScript("OnEditFocusLost", function(self) self:HighlightText(0, 0) end)
	f.edit:SetScript("OnEscapePressed", function() f:Hide() end)
	f.edit:SetScript("OnEnterPressed", function(self) self:HighlightText() end)
	f.private = S.Text(f, C.muted, true)
	f.private:SetWidth(W - 28)
	f.done = S.Button(f, L.CLOSE, true, function() f:Hide() end)
	return f
end

function Draw()
	if not (f and f:IsShown()) then return end
	f.title:SetText(L.WINDOW)
	f.hint:ClearAllPoints()
	f.hint:SetPoint("TOPLEFT", 14, -40)
	f.hint:SetText(L.HINT)
	local y = 40 + f.hint:GetStringHeight() + 12
	local kept = Kept()
	for i = 1, math.max(#f.rows, math.min(#kept, SHOWN)) do
		local k = i <= SHOWN and kept[i]
		local row, x = f.rows[i], f.forgets[i]
		if k then
			if not row then
				row = S.Check(f, function(self, on)
					off[self.key] = not on or nil
					Draw()
				end)
				row.label:SetWidth(W - 110)
				row.label:SetWordWrap(false)
				f.rows[i] = row
				x = S.Button(f, L.FORGET, false, function(self)
					codex.db.chars[self.key] = nil
					off[self.key] = nil
					Draw()
				end)
				x:SetSize(52, 18)
				f.forgets[i] = x
			end
			row.key, x.key = k.key, k.key
			row:ClearAllPoints()
			row:SetPoint("TOPLEFT", 14, -y)
			row.label:SetText(Who(k.char))
			row.Set(not off[k.key])
			row:Show()
			x.label:SetText(L.FORGET)
			x:ClearAllPoints()
			x:SetPoint("TOPRIGHT", -14, -y + 1)
			x:Show()
			y = y + 22
		elseif row then
			row:Hide()
			x:Hide()
		end
	end
	f.more:ClearAllPoints()
	f.more:SetPoint("TOPLEFT", 14, -y)
	if #kept == 0 then
		f.more:SetText(L.NONE)
	elseif #kept > SHOWN then
		f.more:SetText(L.MORE:format(#kept - SHOWN, SHOWN))
	else
		f.more:SetText("")
	end
	if f.more:GetText() ~= "" then y = y + f.more:GetStringHeight() + 6 end
	y = y + 4
	f.name:ClearAllPoints()
	f.name:SetPoint("TOPLEFT", 14, -y)
	f.name.label:SetText(L.WITH_NAME)
	f.name.Set(codex.db.withName)
	y = y + 26
	local link = Link()
	f.edit.link = link or ""
	f.edit:ClearAllPoints()
	f.edit:SetPoint("TOPLEFT", 14, -y)
	f.edit:SetText(link or L.NONE_PICKED)
	f.edit.kept = f.edit:GetText()
	if link then
		f.edit:SetFocus()
		f.edit:HighlightText()
	else
		f.edit:ClearFocus()
	end
	y = y + 30
	f.private:ClearAllPoints()
	f.private:SetPoint("TOPLEFT", 14, -y)
	f.private:SetText(L.PRIVATE)
	y = y + f.private:GetStringHeight() + 12
	f.done.label:SetText(L.CLOSE)
	f.done:ClearAllPoints()
	f.done:SetPoint("TOPRIGHT", -14, -y)
	f:SetHeight(y + 36)
end

local function Open()
	Remember()
	Scan()
	Frame()
	for k in pairs(off) do off[k] = nil end
	S.Place(f, "codex", "CENTER", 0, 60)
	f:Show()
	f:Raise()
	Draw()
end
codex.Open = Open

codex:On("PLAYER_ENTERING_WORLD", function()
	Remember()
	Scan()
end)
-- 解谜进度 and 副本任务: a quest turned in, accepted or removed (abandoned), a toy, mount or pet learned, the bags settled
for _, event in ipairs({ "QUEST_TURNED_IN", "QUEST_ACCEPTED", "QUEST_REMOVED", "NEW_TOY_ADDED", "NEW_MOUNT_ADDED",
	"NEW_PET_ADDED", "BAG_UPDATE_DELAYED" }) do
	codex:On(event, ScanSoon)
end
-- 接任务人
codex:On("QUEST_DETAIL", function(_, _, item) Detail(item) end)
codex:On("QUEST_ACCEPTED", function(_, _, quest) Accepted(quest) end)
-- NPC: its gossip, its quest greeting, a quest's text, progress and reward, its shop
codex:On("GOSSIP_SHOW", function() Gossip() end)
codex:On("QUEST_GREETING", function() Greeting() end)
codex:On("QUEST_DETAIL", function() QuestTalk("starts") end)
codex:On("QUEST_PROGRESS", function() QuestTalk("ends") end)
codex:On("QUEST_COMPLETE", function() QuestTalk("ends") end)
codex:On("MERCHANT_SHOW", function() MerchantShow() end)
codex:On("MERCHANT_UPDATE", function() MerchantUpdate() end)
codex:On("MERCHANT_CLOSED", function() merchant = nil end)
codex:Option("npcNote", { title = L"NPC_NOTE", hint = L"NPC_NOTE_HINT", default = true,
	get = function() if type(codex.db) == "table" then return codex.db.npcNote end end,
	set = function(on) if type(codex.db) == "table" then codex.db.npcNote = on and true or false end end })
codex:On("PLAYER_LEVEL_UP", function() C_Timer.After(1, Remember) end)
codex:On("SKILL_LINES_CHANGED", function() Remember() end)
-- gear and talents: after the change has settled (a set swaps several items, a talent change comes in steps)
local pending
local function Later()
	if pending then return end
	pending = true
	C_Timer.After(1, function()
		pending = nil
		Remember()
	end)
end
codex:On("PLAYER_EQUIPMENT_CHANGED", Later)
codex:On("TRAIT_CONFIG_UPDATED", Later)
codex:Status(function(self) return L.STATUS:format(#Kept(), Size(codex.db.npcs)) end)
codex:Button(L"OPEN", function() Open() end)
codex:Command("codex", function() Open() end, L"HELP")
