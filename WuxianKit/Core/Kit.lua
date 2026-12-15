-- WuxianKit, the extension framework (扩展框架) of 无限工坊: the core and its extensions. An extension declares what it
-- can do; the core does the rest: checks the arguments, turns whatever changes the game into a proposal the player
-- confirms, keeps what ran so it can be undone, keeps the player's pre-approvals, the extension's storage, game events
-- and timers, its page in the window, and hands every capability and event to the AI agent. The core's files, in load
-- order:
--   Locale.lua     its words
--   Kit.lua        the public table WuxianKit: words, the bus, the load / login / logout hooks, small helpers
--   Schema.lua     argument specs
--   Extension.lua  the extension object and its life (defined, on, off), storage, game events, timers
--   State/         the state layer: Clock.lua (one timer driver), Tree.lua (the state tree and its record: ns.State),
--                  Cond.lua and Wait.lua (conditions, waits and watches over it), Out.lua (what goes outside the game),
--                  Machine.lua (state machines: ns.Machines, ext:Machine; loaded after the apps)
--   Kinds.lua      the five kinds of capability and the pattern built on them, Setting; Call / Propose; the manifest
--   Digest.lua     the digest: items gathered into wakes, for apps
--   Proposals.lua  the proposal pipeline: preview, the player's Run, combat, undo, what goes without asking
--   Comm.lua       addon messages between players' clients (WuxianKit.Comm)
--   Bridge.lua     the AI agent, through 无限工坊's WoWBridge when it is there
--   UI/            the proposal window, the core's window (/wk) and OptionsPanel, the copy box (WuxianKit:Copy)
--   Builtins.lua   the core's own extension, "kit"
--   Lab.lua        the lab's gate: previews of interfaces that are not public yet, each off until the player says so
--   Apps/          the apps: declarations, runs, what they hear (through the extensions' sources), kit.app.*
-- Extensions/<Name>/<Name>.lua are the built-in extensions (on unless the player turned one off). Another addon becomes
-- an extension with the same calls; its .toc says ## Dependencies: WuxianKit, ## X-WuxianKit-Extension: <id> and
-- ## LoadOnDemand: 1, and the core loads it at login unless it was turned off.
local addonName, ns = ...

local Kit = { VERSION = C_AddOns and C_AddOns.GetAddOnMetadata and C_AddOns.GetAddOnMetadata(addonName, "Version") or "?" }
WuxianKit = Kit
ns.Kit = Kit

-- "a.b.c" (or "a.b", "a"; anything after the numbers ignored) -> { a, b, c }, else nil
local function Semver(v)
	local a, b, c = tostring(v or ""):match("^%s*(%d+)%.?(%d*)%.?(%d*)")
	if not a then return nil end
	return { tonumber(a), tonumber(b) or 0, tonumber(c) or 0 }
end

-- WuxianKit:Requires(version): whether this WuxianKit is version ("0.5.0") or newer; false when it cannot tell. For
-- addons that use it when it is there and a newer call only when it has it
function Kit:Requires(version)
	local have, want = Semver(Kit.VERSION), Semver(version)
	if not (have and want) then return false end
	for i = 1, 3 do
		if have[i] ~= want[i] then return have[i] > want[i] end
	end
	return true
end

------------------------------------------------------------------------------------------------------------------------
-- the versions an addon needs: its .toc's ## X-Wuxian-Requires: workshop 0.10.0, WuxianKit 0.7.0. Comma separated
-- items "<name> <version>": name is workshop (无限工坊) or an addon folder (any case), version 1 to 3 dot-separated
-- numbers (missing parts are 0). An item without a version, or one that does not parse, is ignored. Minimums only, judged
-- when the named thing is there: whether it must be there at all is the game's ## Dependencies. 无限工坊's packer and its
-- judge read the same field (the same rules, the same test cases: tests/fixtures/shared/cases.json)

-- a version as a requirement: "0.7" -> "0.7.0"; nil unless 1 to 3 dot-separated numbers of 1 to 6 digits and nothing
-- else
local function Wanted(v)
	if type(v) ~= "string" or not (v:match("^%d+$") or v:match("^%d+%.%d+$") or v:match("^%d+%.%d+%.%d+$"))
		or v:find("%d%d%d%d%d%d%d") then
		return nil
	end
	local n = Semver(v)
	return ("%d.%d.%d"):format(n[1], n[2], n[3])
end

-- whether a word names a folder as a requirement may: 1 to 64 letters, digits, _ ! . -, not . or - first
local function Named(name)
	return #name <= 64 and name:match("^[%w_!][%w_!%.%-]*$") ~= nil
end

-- the field's text -> { [name] = "0.7.0" } (the name as first written; a name given twice, in any case: the higher
-- version, as both must be met)
function ns.ParseRequires(text)
	local needs = {}
	if type(text) ~= "string" then return needs end
	for item in (text .. ","):gmatch("([^,]*),") do
		local name, version = item:match("^%s*(%S+)%s+(%S+)%s*$")
		version = Wanted(version)
		if name and version and Named(name) then
			local key, low = name, name:lower()
			for k in pairs(needs) do
				if k:lower() == low then key = k break end
			end
			if not needs[key] or not ns.VersionMet(version, needs[key]) then needs[key] = version end
		end
	end
	return needs
end

-- whether the version that is there (has) is needs or newer. One that is not a row of numbers (a development build, "?",
-- none) is not judged: true. Text after the numbers ("0.10.0.dev3", "1.2.1-beta") is ignored
function ns.VersionMet(needs, has)
	local want, got = Semver(needs), Semver(has)
	if not (want and got) then return true end
	for i = 1, 3 do
		if got[i] ~= want[i] then return got[i] > want[i] end
	end
	return true
end

-- the folder of the installed addon named `name` in any case, or nil
local function Folder(name)
	local want = name:lower()
	for i = 1, C_AddOns.GetNumAddOns() do
		local folder = C_AddOns.GetAddOnInfo(i)
		if type(folder) == "string" and folder:lower() == want then return folder end
	end
end

-- WuxianKit:Needs(addon) -> needs, unmet: what the addon's .toc asks for ({ [name] = "0.7.0" }; nil when nothing) and
-- the folder requirements not met now ({ { name, needs, has } } by name; nil when all are). workshop is not judged in
-- the game (the kit cannot know 无限工坊's version); WuxianKit is judged by this one's version, another folder by its
-- .toc's Version; a folder that is not installed counts as met
function Kit:Needs(addon)
	if type(addon) ~= "string" or not (C_AddOns and C_AddOns.GetAddOnMetadata) then return nil end
	local ok, text = pcall(C_AddOns.GetAddOnMetadata, addon, "X-Wuxian-Requires")
	local needs = ns.ParseRequires(ok and text or nil)
	if next(needs) == nil then return nil end
	local unmet = {}
	for name, version in pairs(needs) do
		local has
		if name:lower() == "wuxiankit" then
			has = Kit.VERSION
		elseif name ~= "workshop" then
			local folder = Folder(name)
			local got, v = false, nil
			if folder then got, v = pcall(C_AddOns.GetAddOnMetadata, folder, "Version") end
			has = got and v or nil
		end
		if has ~= nil and not ns.VersionMet(version, has) then
			unmet[#unmet + 1] = { name = name, needs = version, has = ns.Text(has) }
		end
	end
	table.sort(unmet, function(a, b) return a.name < b.name end)
	return needs, #unmet > 0 and unmet or nil
end

-- the floor: this addon's ## X-WuxianKit-Floor: 0.6.0, the oldest WuxianKit an extension may have been made for and
-- still run on this one (the same version syntax as X-Wuxian-Requires); nil when none or it does not parse: nothing is
-- too old. The other direction of X-Wuxian-Requires: that one catches an extension made for a newer WuxianKit
Kit.FLOOR = Wanted(C_AddOns and C_AddOns.GetAddOnMetadata and C_AddOns.GetAddOnMetadata(addonName, "X-WuxianKit-Floor"))

-- what an extension that names no WuxianKit was made for: the declarations began with 0.10.0, so 0.7.0 or earlier (the
-- best case)
ns.LEGACY = "0.7.0"

-- ns.Built(addon, needs) -> built, old: the WuxianKit an extension addon (## X-WuxianKit-Extension) was made for (its
-- X-Wuxian-Requires item for WuxianKit, in any case; else LEGACY) and whether that is older than the floor. nil when
-- the kit has no floor or the addon is no extension addon (the core and the built-in extensions are never too old)
function ns.Built(addon, needs)
	if not Kit.FLOOR or type(addon) ~= "string" or addon == addonName then return nil end
	local ok, id = pcall(C_AddOns.GetAddOnMetadata, addon, "X-WuxianKit-Extension")
	if not (ok and type(id) == "string" and id ~= "") then return nil end
	local built = ns.LEGACY
	for name, version in pairs(needs or {}) do
		if name:lower() == "wuxiankit" then built = version end
	end
	return built, not ns.VersionMet(Kit.FLOOR, built)
end

-- why a too-old extension is not loaded, for the agent
function ns.TooOldReason(id, built)
	return ("%s was made for WuxianKit %s; this WuxianKit %s runs extensions made for %s or later: update %s"):format(
		id, built, ns.Text(Kit.VERSION), Kit.FLOOR, id)
end

-- the language of the words: the player's choice (WuxianKitDB.lang: "zhCN" or "enUS"); none = WoWBridge's
-- (WoWBridge.Language(), from 0.10.3: one language setting for 无限工坊's addons), else the client's: Chinese on a
-- Chinese client, else English
local LANGS = { zhCN = true, enUS = true }
local bridgeLang, bridgeAt, bridgeRead      -- WoWBridge's, read at most once a frame (every word looks it up)

local function BridgeLang()
	local get = type(WoWBridge) == "table" and WoWBridge.Language
	if type(get) ~= "function" then return nil end
	local now = GetTime()
	if bridgeAt ~= now then
		bridgeAt = now
		local ok, v = pcall(get)
		v = ok and LANGS[v] and v or nil
		if v ~= bridgeLang then
			bridgeLang = v
			if bridgeRead and not ns.lang then                  -- the player switched it in WoWBridge: every part redraws
				C_Timer.After(0, function() ns.Changed("language") end)
			end
		end
		bridgeRead = true
	end
	return bridgeLang
end

function ns.Lang()
	if LANGS[ns.lang] then return ns.lang end
	local wb = BridgeLang()
	if wb then return wb end
	local locale = GetLocale()
	return (locale == "zhCN" or locale == "zhTW") and "zhCN" or "enUS"
end

-- { zhCN = {...}, enUS = {...} } -> the words, each looked up when used: in the language in force, English where it has
-- none. L"KEY" is a text for a declaration (an extension's title, a capability's, an option's ...): looked up whenever
-- it is shown, so it follows a change of language too
function Kit:Words(set)
	local en, zh = set.enUS or {}, set.zhCN or {}
	return setmetatable({}, {
		__index = function(_, k)
			local v = ns.Lang() == "zhCN" and zh[k] or nil
			if v == nil then v = en[k] end
			return v
		end,
		__call = function(self, k) return function() return self[k] end end,
	})
end

ns.L = Kit:Words(ns.WORDS)
local L = ns.L

-- a declared text as shown: a string, or a function that gives one (L"KEY")
function ns.T(x)
	if type(x) ~= "function" then return x end
	local ok, s = pcall(x)
	return ok and s ~= nil and tostring(s) or "?"
end

-- tostring that never raises (a secret value, a __tostring that errors)
function ns.Text(v)
	if issecretvalue and issecretvalue(v) then return "<secret>" end
	local ok, s = pcall(tostring, v)
	return ok and type(s) == "string" and s or ("<" .. type(v) .. ">")
end

-- text from outside (an argument, the agent's words, another player's) as it is drawn: | doubled, so no color, texture,
-- link or line code in it takes effect, and line breaks as spaces. WuxianKit:Escape(text) is the same for extensions'
-- previews: everything a preview shows of its args goes through it
function ns.Escape(v)
	return (ns.Text(v):gsub("|", "||"):gsub("[\r\n]+", " "))
end

function Kit:Escape(v)
	return ns.Escape(v)
end

-- whether v is a number neither NaN nor infinite. On this client NaN compares equal to every number, so no comparison
-- tells it: its text does ("nan", "inf", "1.#INF", "-1.#IND")
function ns.Finite(v)
	return type(v) == "number" and not tostring(v):find("[nN#]")
end

------------------------------------------------------------------------------------------------------------------------
-- the rules the kit holds what it is given to, in one table: the checks (Apps/Decl.lua, Apps/Report.lua, Builtins.lua)
-- read their numbers and patterns here, and the manifest carries it as `limits` (ns.Limits) for 无限工坊, whose own
-- checks then cannot drift from these. Flat dotted keys; .bytes is a length in bytes (UTF-8), .max a count; a list is
-- a set of words. Where a text is cut rather than refused the doc says so (ARCHITECTURE.md section 7).
-- A pattern is matched whole, in a subset Lua patterns and Python's re read alike: letters, digits and _ as
-- themselves, classes [...] of those and ranges (a-z), a - last in a class as itself, and * + ? after a letter, digit,
-- _ or class. No anchors (Lua: s:match("^" .. p .. "$"), ns.Whole; Python: re.fullmatch(p, s)), no escapes, ., groups,
-- alternation or {m,n}. ns.Whole refuses one outside it, so a change here cannot mean two things.
ns.LIMITS = {
	["name.bytes"] = 64,                     -- an event's topic, a capability's id (NAME_MAX)
	["extension.id"] = "[a-z][a-z0-9_]*",
	-- (app.<id> are the apps' wakes; lab is the lab's own extension, state and sm its modules: Lab.lua; ui is the
	-- state tree's branch of the UI, the guide's: an extension of that id could provide no branch, State/Tree.lua)
	["extension.reserved"] = { "app", "lab", "state", "sm", "ui" },
	["app.id"] = "[a-z][a-z0-9_]*", ["app.id.bytes"] = 24,
	-- ["app.reserved"]: /wk's own words (UI/Window.lua's ns.SLASH_WORDS), filled in by ns.Limits
	["app.title.bytes"] = 48, ["app.hint.bytes"] = 120, ["app.label.bytes"] = 24, ["app.word.bytes"] = 32,
	["app.prompt"] = "[a-z0-9][a-z0-9_-]*", ["app.prompt.bytes"] = 48,
	["app.hear.max"] = 16, ["app.see.max"] = 8, ["app.list.max"] = 16, ["app.controls.max"] = 12,
	["app.option.max"] = 8, ["app.option.choices.max"] = 8,
	["app.minutes"] = 120, ["app.minutes.max"] = 720,
	["app.lease"] = 600, ["app.lease.min"] = 60, ["app.lease.max"] = 43200,
	["app.agent.max"] = 8, ["app.local.max"] = 16, ["app.temp.max"] = 4,
	-- a local extension's options as kit.local.set takes them: an option out of these rules is left out, a text cut
	["option.max"] = 16, ["option.choices.max"] = 12, ["option.step.positive"] = true,
	["option.kinds"] = { "boolean", "number", "choice", "text" },
	["option.name"] = "[a-z][a-z0-9_]*", ["option.name.bytes"] = 40,
	["option.title.bytes"] = 60, ["option.hint.bytes"] = 120, ["option.unit.bytes"] = 24, ["option.label.bytes"] = 24,
	["option.text.bytes"] = 200,
	-- kit.local.set's list: more extensions, ids or folders than these are left out, a text cut
	["local.max"] = 32, ["local.id"] = "[a-z][a-z0-9_]*", ["local.id.bytes"] = 40, ["local.list.max"] = 16,
	["local.addon.bytes"] = 64, ["local.title.bytes"] = 60, ["local.version.bytes"] = 24, ["local.author.bytes"] = 40,
	["local.notes.bytes"] = 200,
	-- kit.app.report: refused when out of these
	["report.key.bytes"] = 64, ["report.step"] = "[a-z0-9_]+", ["report.step.bytes"] = 24, ["report.text.bytes"] = 200,
	["report.count.nonneg"] = true, ["report.data.bytes"] = 4096, ["report.kept"] = 8,
	["report.states"] = { "run", "done", "failed", "retry" },
}

-- whether p is in the subset above (the anchors not written)
local function Subset(p)
	if type(p) ~= "string" or p == "" then return false end
	local i, n, atom = 1, #p, false
	while i <= n do
		local c = p:sub(i, i)
		if c:match("[%w_]") then
			atom, i = true, i + 1
		elseif c == "[" then
			local close = p:find("]", i + 1, true)
			if not close or close == i + 1 then return false end
			local body = p:sub(i + 1, close - 1)
			if body:sub(1, 1) == "^" then body = body:sub(2) end
			body = body:gsub("%-$", "")                       -- a - last is itself in both
			if not body:gsub("[%w_]%-[%w_]", ""):match("^[%w_]*$") then return false end
			atom, i = true, close + 1
		elseif (c == "*" or c == "+" or c == "?") and atom then
			atom, i = false, i + 1
		else
			return false
		end
	end
	return true
end

local wholes = {}

-- the Lua pattern that matches the text of limit `key` whole; an error for a key that is no pattern of the subset
function ns.Whole(key)
	local w = wholes[key]
	if w then return w end
	local p = ns.LIMITS[key]
	if not Subset(p) then error(("ns.LIMITS[%s] is no pattern of the subset Lua and Python share"):format(key), 2) end
	w = "^" .. p .. "$"
	wholes[key] = w
	return w
end

-- whether text s matches limit `key`'s pattern whole
function ns.Fits(key, s)
	return type(s) == "string" and s:match(ns.Whole(key)) ~= nil
end

for key, v in pairs(ns.LIMITS) do                         -- (a pattern out of the subset fails as the file loads)
	if type(v) == "string" then ns.Whole(key) end
end

-- the limits as the manifest carries them: a copy, app.reserved filled in (sorted)
function ns.Limits()
	local out = {}
	for k, v in pairs(ns.LIMITS) do
		if type(v) == "table" then
			local copy = {}
			for i, x in ipairs(v) do copy[i] = x end
			v = copy
		end
		out[k] = v
	end
	local reserved = {}
	for word in pairs(ns.SLASH_WORDS or {}) do reserved[#reserved + 1] = word end
	table.sort(reserved)
	out["app.reserved"] = reserved
	return out
end

-- s cut to at most n bytes on a character boundary (UTF-8), "…" where it was cut
function ns.Cut(s, n)
	if #s <= n then return s end
	return (s:sub(1, n):gsub("[\192-\255][\128-\191]*$", "")) .. "…"
end

------------------------------------------------------------------------------------------------------------------------
-- small helpers for extensions (0.6): reading the game without tripping over secret values, game text as plain text

-- WuxianKit:Value(v): v as an addon may use it, or nil when the client keeps it secret (or will not let it be read)
function Kit:Value(v)
	if v == nil then return nil end
	if issecretvalue and issecretvalue(v) then return nil end
	if canaccessvalue and not canaccessvalue(v) then return nil end
	return v
end

-- WuxianKit:Clean(text): game text as one plain line: no colours, textures, atlases; a link as its text ("[name]");
-- line breaks and runs of spaces as one space, trimmed. nil for nil, secret, not a string or nothing left
function Kit:Clean(text)
	text = Kit:Value(text)
	if type(text) ~= "string" then return nil end
	text = text:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|cn[^:]*:", ""):gsub("|r", "")
		:gsub("|T.-|t", ""):gsub("|A.-|a", ""):gsub("|H.-|h(.-)|h", "%1"):gsub("|n", " ")
		:gsub("[\r\n]+", " "):gsub("%s%s+", " "):gsub("^%s+", ""):gsub("%s+$", "")
	return text ~= "" and text or nil
end

-- game links, both ways: WuxianKit:Links reads the links in game text as { kind, id, name }; an agent writes the same
-- as a token {kind:id:name} in a text it hands in (chat.send, guide.note, guide.tour, guide.highlight), and
-- WuxianKit:Linkify puts the client's own link in its place. Only links the client gives: never a |H code built here,
-- so nothing in a token can draw more than the client's link for that id. The kinds and the client's call for each:
--   item         C_Item.GetItemInfo(id): once the item's data is loaded (asked for when it is not: nil now)
--   spell        C_Spell.GetSpellLink(id): any spell (mounts and professions are spells too)
--   recipe       C_TradeSkillUI.GetRecipeLink(recipe spell id): learned or not; its link is |Henchant:
--   achievement  GetAchievementLink(id): it carries the player's own progress
--   currency     C_CurrencyInfo.GetCurrencyLink(id)
--   quest        GetQuestLink(quest id): only a quest in the player's log
-- A token the client gives no link for (an unknown kind, an id it does not know, a quest not in the log, an item not
-- loaded yet) shows as [name] ([id] without a name), and is no error.

-- a token: {kind:id:name}, the name optional ({item:2589})
local TOKEN = "{(%a+):(%d+):?([^}]*)}"

-- a link's type in game text -> its kind, where they differ; a token may say either
local LINK_KIND = { enchant = "recipe" }

local function ItemLink(id)
	local _, link = C_Item.GetItemInfo(id)
	if not link and C_Item.RequestLoadItemDataByID then C_Item.RequestLoadItemDataByID(id) end
	return link
end

-- kind -> fn(id): the client's link (globals looked up when called)
local LINKERS = {
	item = ItemLink,
	spell = function(id) return C_Spell.GetSpellLink(id) end,
	recipe = function(id) return C_TradeSkillUI.GetRecipeLink(id) end,
	achievement = function(id) return GetAchievementLink(id) end,
	currency = function(id) return C_CurrencyInfo.GetCurrencyLink(id) end,
	quest = function(id) return GetQuestLink(id) end,
}

local function Kind(kind)
	if type(kind) ~= "string" then return nil end
	kind = kind:lower()
	return LINK_KIND[kind] or kind
end

-- WuxianKit:Links(text): the links in game text, in order: { { kind (item, spell, recipe, achievement, currency, quest,
-- or the link's own type for others: trade, talent ...), id (the first number of the link's data, or nil), name (its
-- text without brackets) } }; a kind and id from here make a token for WuxianKit:Linkify
function Kit:Links(text)
	local out = {}
	text = Kit:Value(text)
	if type(text) ~= "string" then return out end
	for kind, data, name in text:gmatch("|H(%a+):([^|]*)|h%[(.-)%]|h") do
		out[#out + 1] = { kind = LINK_KIND[kind] or kind, id = tonumber(data:match("^(%-?%d+)")), name = name }
	end
	return out
end

-- WuxianKit:Link(kind, id): the client's link for it, or nil (a kind it has no link for, an id it does not know, an
-- item whose data is not loaded yet: asked for, so it is there a moment later)
function Kit:Link(kind, id)
	local get = LINKERS[Kind(kind) or ""]
	id = tonumber(id)
	if not get or not ns.Finite(id) or id <= 0 or id ~= math.floor(id) then return nil end
	local ok, link = pcall(get, id)
	link = ok and Kit:Value(link) or nil
	if type(link) ~= "string" or not link:find("|H", 1, true) then return nil end
	return link
end

local function Bracketed(id, name)
	return "[" .. (name ~= "" and name or id) .. "]"
end

-- WuxianKit:Linkify(text): text with each {kind:id:name} the client's link, or [name] where it gives none; and how many
-- links it put in. Nothing else in text changes: text from outside is escaped first (WuxianKit:Escape), then linkified,
-- so that only the client's links take effect
function Kit:Linkify(text)
	if type(text) ~= "string" or Kit:Value(text) == nil then return text, 0 end
	local n = 0
	text = text:gsub(TOKEN, function(kind, id, name)
		local link = Kit:Link(kind, id)
		if not link then return Bracketed(id, name) end
		n = n + 1
		return link
	end)
	return text, n
end

-- WuxianKit:Unlink(text): text with each {kind:id:name} as [name] ([id] without a name), as the player reads it in
-- plain text: for counting, a plain preview, the agent's copy
function Kit:Unlink(text)
	if type(text) ~= "string" or Kit:Value(text) == nil then return text end
	return (text:gsub(TOKEN, function(_, id, name) return Bracketed(id, name) end))
end

-- WuxianKit:Preload(text): asks the client for the items of text's tokens it has not loaded, so that their links are
-- there by the time they are shown or sent; how many it is still loading
function Kit:Preload(text)
	if type(text) ~= "string" or Kit:Value(text) == nil then return 0 end
	local n = 0
	for kind, id in text:gmatch(TOKEN) do
		if Kind(kind) == "item" and not Kit:Link("item", id) then n = n + 1 end
	end
	return n
end

local CLASSIFICATIONS = { normal = true, elite = true, rare = true, rareelite = true, worldboss = true, trivial = true,
	minus = true }

-- WuxianKit:Unit(unit): what an addon may read of a unit, or nil when there is none: { name, fullName (as other players
-- address a player: both parts of a two-part name), level (-1: ??), classification, creature, player, hostile,
-- class (classFile, players) }; a field the client keeps secret is left out
function Kit:Unit(unit)
	local V = function(v) return Kit:Value(v) end
	local ok, out = pcall(function()
		if not (UnitExists and V(UnitExists(unit))) then return nil end
		local o = {}
		local name = V((UnitName(unit)))
		if type(name) == "string" and name ~= "" then o.name = name end
		local full = GetUnitName and V(GetUnitName(unit, true))
		if type(full) == "string" and full ~= "" then o.fullName = full end
		local level = V(UnitLevel(unit))
		if type(level) == "number" then o.level = level end
		local cls = UnitClassification and V(UnitClassification(unit))
		if CLASSIFICATIONS[cls] then o.classification = cls end
		local creature = UnitCreatureType and V(UnitCreatureType(unit))
		if type(creature) == "string" and creature ~= "" then o.creature = creature end
		if V(UnitIsPlayer(unit)) then
			o.player = true
			local _, file = UnitClass(unit)
			o.class = V(file)
		end
		if UnitCanAttack and V(UnitCanAttack("player", unit)) then o.hostile = true end
		return o
	end)
	return ok and out or nil
end

-- WuxianKit:Pattern(fmt): a GlobalStrings format ("%s has joined the guild.") as a pattern that matches its messages:
-- anchored, %s captures text, %d a number, the rest literal; nil for nothing usable
function Kit:Pattern(fmt)
	if type(fmt) ~= "string" or fmt == "" then return nil end
	local parts, i = { "^" }, 1
	while i <= #fmt do
		local spec = fmt:match("^%%%d*%$?[sd]", i)
		if spec then
			parts[#parts + 1] = spec:sub(-1) == "d" and "(%d+)" or "(.+)"
			i = i + #spec
		elseif fmt:sub(i, i + 1) == "%%" then
			parts[#parts + 1] = "%%"
			i = i + 2
		else
			local c = fmt:sub(i, i)
			if c:find("[%^%$%(%)%%%.%[%]%*%+%-%?]") then c = "%" .. c end
			parts[#parts + 1] = c
			i = i + 1
		end
	end
	parts[#parts + 1] = "$"
	return table.concat(parts)
end

-- WuxianKit:NewId(): the next number of the core's one counter (WuxianKitDB.lastId), for chat messages and app
-- items alike, so that no two ever share an id, through reloads too. ns.BumpId(n): the counter goes on from at
-- least n (what an older counter reached)
local lastId = 0
function ns.BumpId(n)
	n = tonumber(n)
	if not ns.Finite(n) then return end
	if n > lastId then lastId = math.floor(n) end
	if ns.db and (tonumber(ns.db.lastId) or 0) < lastId then ns.db.lastId = lastId end
end

function Kit:NewId()
	local id = math.max(lastId, ns.db and tonumber(ns.db.lastId) or 0) + 1
	lastId = id
	if ns.db then ns.db.lastId = id end
	return id
end

-- WuxianKit:Me(): a small picture of the player for an AI app (the core's facet me): { name (whole), nickname (the
-- core's option 称呼: what an AI calls the player; "" = by name), level, class, classToken, zone, subzone, combat, dead
-- (dead or a ghost), resting, xp (this level's experience, a whole percent; nil at the top level) }
function Kit:Me()
	local V = function(v) return Kit:Value(v) end
	local core = ns.extensions and ns.extensions.kit
	local nick = core and core.options and core.options.nickname and core:Get("nickname") or ""
	nick = type(nick) == "string" and nick:match("^%s*(.-)%s*$") or ""
	local className, classToken = UnitClass("player")
	local name = GetUnitName and V(GetUnitName("player", true)) or V((UnitName("player")))
	local level = V(UnitLevel("player"))
	local top = GetMaxLevelForPlayerExpansion and V(GetMaxLevelForPlayerExpansion()) or nil
	local xp, most = UnitXP and V(UnitXP("player")), UnitXPMax and V(UnitXPMax("player"))
	local pct
	if type(xp) == "number" and type(most) == "number" and most > 0
		and not (type(top) == "number" and type(level) == "number" and level >= top) then
		pct = math.max(0, math.min(100, math.floor(xp / most * 100)))
	end
	return { name = name, nickname = nick, level = level, class = V(className),
		classToken = V(classToken), zone = Kit:Clean(GetZoneText and GetZoneText()),
		subzone = Kit:Clean(GetSubZoneText and GetSubZoneText()),
		combat = ((InCombatLockdown and InCombatLockdown()) or
			(UnitAffectingCombat and V(UnitAffectingCombat("player")))) and true or false,
		dead = UnitIsDeadOrGhost and V(UnitIsDeadOrGhost("player")) and true or false,
		resting = IsResting and V(IsResting()) and true or false, xp = pct }
end

-- a chat line the player reads (not print: WoWBridge forwards print output to the daemon)
function ns.Say(text)
	if DEFAULT_CHAT_FRAME then DEFAULT_CHAT_FRAME:AddMessage(L.TAG .. text) end
end

-- ns.Try(fn, ...) -> pcall's answers, an error reported to the error handler where it was raised (xpcall: the stack
-- shows the failing code, not this line). ns.Safe(fn, ...) -> whether it ran. The game's xpcall passes arguments on; a
-- plain Lua 5.1 one does not, and gets a closure
local function Report(e)
	local handler = geterrorhandler and geterrorhandler()
	if handler then handler(e) end
	return e
end

local XARGS = select(2, xpcall(function(x) return x end, Report, true)) == true

local function Try(fn, ...)
	if XARGS then return xpcall(fn, Report, ...) end
	local n, args = select("#", ...), { ... }
	return xpcall(function() return fn(unpack(args, 1, n)) end, Report)
end
ns.Try = Try

local function Safe(fn, ...)
	return (Try(fn, ...))
end
ns.Safe = Safe

-- the core's log: ns.Log(text, part, more) keeps the last LOG_MOST lines in memory, for whoever debugs the core (the
-- lab's gate, the machines; nothing shows them yet). A line is { t = GetTime() (as the state tree's records), time =
-- time(), text, part? (whose line it is: "lab", "sm"), and the fields of more (the machines': what, machine, run,
-- stack) }. ns.LogLines(part) -> the lines, oldest first (part: those of that part only, a new list)
local LOG_MOST = 100
ns.logs = {}

function ns.Log(text, part, more)
	local line = type(more) == "table" and more or {}
	line.t, line.time, line.text, line.part = GetTime and GetTime() or 0, time and time() or 0, ns.Text(text), part
	local logs = ns.logs
	logs[#logs + 1] = line
	if #logs > LOG_MOST then table.remove(logs, 1) end
	return line
end

function ns.LogLines(part)
	if part == nil then return ns.logs end
	local out = {}
	for _, line in ipairs(ns.logs) do
		if line.part == part then out[#out + 1] = line end
	end
	return out
end

------------------------------------------------------------------------------------------------------------------------
-- hooks: the core's parts hear of its moments (its saved variables are there, login, logout) and of what changed (an
-- extension, a capability, a scope) without knowing of each other

local moments = { load = {}, login = {}, logout = {} }
local changes = {}

function ns.When(moment, fn) table.insert(moments[moment], fn) end
function ns.OnChange(fn) changes[#changes + 1] = fn end
function ns.Changed(what, x)
	for _, fn in ipairs(changes) do Safe(fn, what, x) end
end

local frame = CreateFrame("Frame")
frame:RegisterEvent("ADDON_LOADED")
frame:RegisterEvent("PLAYER_LOGIN")
frame:RegisterEvent("PLAYER_LOGOUT")
frame:SetScript("OnEvent", function(_, event, arg)
	local moment = event == "ADDON_LOADED" and "load" or event == "PLAYER_LOGIN" and "login" or "logout"
	if moment == "load" then
		if arg ~= addonName then return end
		WuxianKitDB = type(WuxianKitDB) == "table" and WuxianKitDB or {}
		ns.db = WuxianKitDB
		ns.lang = LANGS[ns.db.lang] and ns.db.lang or nil
	end
	for _, fn in ipairs(moments[moment]) do Safe(fn, ns.db) end
end)

-- the player's choice of language: "zhCN", "enUS" or "auto" (the client's); every part shows it at once
function ns.SetLanguage(choice)
	ns.lang = LANGS[choice] and choice or nil
	if ns.db then ns.db.lang = ns.lang end
	ns.Changed("language")
end

-- "auto", "zhCN" or "enUS": what the player chose
function ns.LanguageChoice()
	return ns.lang or "auto"
end

------------------------------------------------------------------------------------------------------------------------
-- the bus: WuxianKit:On(topic, fn(topic, data)) hears a topic ("chat.message"), a module's ("chat.*") or all ("*");
-- WuxianKit:Emit(topic, data) tells them, and the agent (Bridge.lua); not a topic of the core's own (kit.*, app.*)

-- listeners: token -> listener; order: the listeners in the order they came. An event goes to those in order when it
-- began: one added by a listener while it goes out hears the next event, one taken off is not called again (Off makes
-- a new list; the event going out keeps the one it began with)
local listeners, order, token = {}, {}, 0

-- a listener's topic read once: all ("*"), a prefix ("chat.*" -> "chat."), else the topic itself; every event asks
-- each listener, so nothing of it is cut or made per event
function Kit:On(topic, fn)
	if type(topic) ~= "string" or type(fn) ~= "function" then error("WuxianKit:On(topic, fn)", 2) end
	token = token + 1
	local l = { topic = topic, fn = fn }
	if topic == "*" then
		l.all = true
	elseif topic:sub(-2) == ".*" then
		l.prefix = topic:sub(1, -2)
	end
	listeners[token] = l
	order[#order + 1] = l
	return token
end

function Kit:Off(t)
	local l = listeners[t]
	if not l then return end
	listeners[t], l.dead = nil, true
	local kept = {}
	for _, x in ipairs(order) do
		if not x.dead then kept[#kept + 1] = x end
	end
	order = kept
end

local function Hears(l, topic)
	if l.all or l.topic == topic then return true end
	return l.prefix ~= nil and topic:find(l.prefix, 1, true) == 1
end

-- an event's topic and a capability's id are at most NAME_MAX bytes: what WoWBridge carries, and the same without it
ns.NAME_MAX = ns.LIMITS["name.bytes"]

-- the core's own topics: kit.* (what the core tells: kit.app, kit.option, kit.local.option ...) and app.* (the apps'
-- wakes). WuxianKit:Emit refuses them, and the core sends them with ns.EmitCore. This keeps an addon from sending one
-- by mistake (无限工坊 acts on some as the player's own doing); it is no wall: every addon runs in the one Lua
-- environment, and one that means to can reach whatever the core can
local function Reserved(topic)
	local head = topic:match("^([^.]*)")
	return head == "kit" or head == "app"
end

-- (what ns.Forward says of the agent's copy: kit.state's whether it went)
local function Bus(topic, data)
	local list = order
	for i = 1, #list do
		local l = list[i]
		if not l.dead and Hears(l, topic) then Safe(l.fn, topic, data) end
	end
	if not ns.Forward then return nil end
	local ok, went = pcall(ns.Forward, topic, data)       -- the agent's copy (Bridge.lua) never breaks the bus
	if ok then return went end
end

-- WuxianKit:Wants(topic): whether anyone would hear the event now, so that an extension need not make (or record) one
-- nobody takes: a listener on the bus that names the topic or its prefix (WuxianKit:On, an app that hears it; one on
-- all, "*", hears everything and wants nothing in particular: it does not count), the forward() its ext:Event declared
-- (an extension's own lease), or 无限工坊 (WoWBridge's handle:Listening, from 0.10.3: the App is there and does not
-- keep the topic quiet). A forward() must not ask WuxianKit:Wants of its own topic (it would ask itself)
function Kit:Wants(topic)
	if type(topic) ~= "string" then return false end
	for _, l in ipairs(order) do
		if not l.all and Hears(l, topic) then return true end
	end
	local spec = ns.emitted and ns.emitted[topic]
	if spec and spec.forward then
		local ok, yes = pcall(spec.forward)
		if ok and yes then return true end
	end
	return ns.Listening ~= nil and ns.Listening(topic) == true
end

-- WuxianKit:Carries(): whether WoWBridge can say who listens (its handle has Listening, 0.10.3): then 无限工坊's own
-- subscriptions decide what goes out, and an extension's lease (the guide's read lease) need only keep its records.
-- An older WoWBridge cannot: the lease must still forward
function Kit:Carries() return ns.Listening ~= nil end

function Kit:Emit(topic, data)
	if type(topic) ~= "string" or topic == "" or #topic > ns.NAME_MAX then
		error(("WuxianKit:Emit(topic, data): topic is a string of at most %d bytes"):format(ns.NAME_MAX), 2)
	end
	if Reserved(topic) then
		error(("WuxianKit:Emit(topic, data): kit.* and app.* are WuxianKit's own topics (not %s)"):format(topic), 2)
	end
	Bus(topic, data)
end

-- a bus event of the core's own (kit.*, app.*)
function ns.EmitCore(topic, data)
	return Bus(topic, data)
end

-- whether 无限工坊 is linked now: WuxianKit took a WoWBridge handle (ns.bound, Bridge.lua) and WoWBridge's own
-- Online() says so (one that has none, or whose Online raises, is not)
function Kit:AgentOnline()
	if not ns.bound or type(WoWBridge.Online) ~= "function" then return false end
	local ok, online = pcall(WoWBridge.Online)
	return ok and online == true
end
