-- 界面树 (UI tree), part of 界面指引: what the UI shows now, as data. WuxianKit.UITree reads the open windows (the game's
-- panels, the bags, a drop-down menu, whatever the player clicked) into nodes: each a frame with its type, key, text,
-- role, state (checked, selected, enabled, blocked), its place in window pixels (top-left origin) and, where an adapter
-- knows the panel, the data behind it (Adapters.lua: the item of a bag slot, the auction of a row, a letter).
-- It only reads: it writes nothing on the game's frames (ids live in tables of its own) and reads no secret value (a
-- secret text or place makes the node `secret`).
--
-- Two ways to use it:
--   on demand   T:Snapshot / T:Find read the windows at that moment: no timer, no cost while nobody asks. The agent's
--               guide.tree and guide.find are these.
--   watching    T:Watch: mouse presses, releases and a ticker (option `poll`) re-read the open windows, changes are
--               gathered per operation (a mouse press starts one) and told: T:Subscribe(fn) in the game, the event
--               guide.ui to the agent. On while the option `watch` is on, the inspector shows, or an agent asked for a
--               while (guide.tree with `watch`).
--
-- What the client does that shaped it (all seen in the game, 1.60.1.71139):
--   * A list button or a menu item is rebuilt or gone once clicked: at GLOBAL_MOUSE_UP GetMouseFoci() is empty for
--     them (at DOWN it has them), so both are heard, and the ticker catches what neither saw.
--   * A drop-down menu has no parent: Menu.GetManager():GetOpenMenu() names it.
--   * The bags hang under ContainerFrameContainer, a child of UIParent as large as the screen that takes no mouse; four
--     more such containers exist. Such a container is looked into; it is not a window itself.
--   * A confirm dialog inside a panel lays a mouse-taking overlay over it: what lies under is `blocked`.
--   * One click changes several roots at once (the panel, a menu, a window it opens): changes are kept per operation
--     and per root, never "the last read wins".
--   * The action bars, the bags' bar and the unit frames (the player's, the target's with the target's target in it,
--     the focus') are always there and are no windows (a bar is 45 units high, none is opened or closed by the
--     player): they are the HUD, named in T.pinned, read like a window and given beside the windows (`hud`). A click
--     in one counts as an operation but does not make it the current window. A unit's health and power are secret
--     even out of combat (the player's maximum is not); its name, level, class and GUID are not.
--   * A shown frame can lie wholly outside the screen (the main action bar's page number and arrows, 26 pixels left
--     of the edge): such a node is `offscreen`, given only with `full`, and never found.
--   * A unit frame's parts (the target's, once the player has a target) answer IsMouseEnabled and the like with a
--     secret boolean, in the open world too: testing one raises. Every yes / no of a frame goes through Yes(): what
--     cannot be read counts as no.
--   * The icon that lights up over an NPC when the player comes near is no frame: the client draws it in the world
--     (no nameplate is there), and only for what the character faces. The game names what it marks as the unit
--     "softinteract" (name, GUID) and tells which icon it shows through SetUnitCursorTexture: "Cursor_Pickup_32" lit
--     (near enough to interact), "Cursor_UnablePickup_32" grey (too far). PLAYER_SOFT_INTERACT_CHANGED says when
--     either changes (it fires with the same GUID twice when only the grey turns lit). A thing of the world (a
--     mailbox) gets no icon, it is only drawn brighter; UnitExists("softinteract") is false for it, yet UnitName,
--     UnitGUID ("GameObject-...") and the cursor ("Cursor_Mail_32") answer. T:Interact.
local Kit = WuxianKit
local guide = Kit:Extension("guide")

local L = Kit:Words {
	zhCN = { TREE = "界面树", FIND = "查找界面元素", OPT_WATCH = "持续跟踪界面", OPT_POLL = "检查间隔", SECONDS = "秒",
		OPT_WATCH_HINT = "打开的窗口有变化时通知 Agent 和别的插件。关闭时只在被问到时读取。" },
	enUS = { TREE = "UI tree", FIND = "Find UI elements", OPT_WATCH = "Keep watching the UI", OPT_POLL = "Check every",
		SECONDS = "s", OPT_WATCH_HINT = "Tells the agent and other addons when an open window changes. Off: the UI is "
			.. "read only when asked." },
}

local T = { VERSION = 1, adapters = {} }
Kit.UITree = T

local isS = issecretvalue or function() return false end
local floor, min, max = math.floor, math.min, math.max
local ROLE = { Button = "button", CheckButton = "check", EditBox = "edit", Slider = "slider" }
local STRATA = { WORLD = 0, BACKGROUND = 1, LOW = 2, MEDIUM = 3, HIGH = 4, DIALOG = 5, FULLSCREEN = 6, FULLSCREEN_DIALOG = 7,
	TOOLTIP = 8 }
local MAX_NODES, MAX_DEPTH = 800, 14

local ids = setmetatable({}, { __mode = "k" })       -- frame -> its id, for as long as the frame lives
local byId = setmetatable({}, { __mode = "v" })      -- id -> frame
local skip = setmetatable({}, { __mode = "k" })      -- frames left out of every tree (the guide's own)
local nextId, physW, physH = 0, 1024, 768

-- a frame's yes / no, which the game may keep secret: unreadable counts as no
local function Yes(v) return not isS(v) and v and true or false end

local function Live(f) return f and not f:IsForbidden() and Yes(f:IsShown()) end
T.Live = Live

local function IdOf(f)
	local id = ids[f]
	if not id then
		nextId = nextId + 1
		id = nextId
		ids[f], byId[id] = id, f
	end
	return id
end

-- T:Frame(id): the frame of a node id while it lives (guide.highlight takes "ui:<id>")
function T:Frame(id) return byId[tonumber(id) or 0] end

-- T:Skip(frame): leaves a frame and what is in it out of every tree
function T:Skip(f) skip[f] = true end

-- a text as data: no color codes (|cffrrggbb, |cnNAME:), one line
function T.Clean(s)
	return (s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|cn[^:|]+:", ""):gsub("|r", ""):gsub("[\r\n\t]", " "))
end
local Clean = T.Clean

function T.Coin(m) return floor(m / 10000) .. "g " .. (floor(m / 100) % 100) .. "s " .. (m % 100) .. "c" end

-- a frame's key under its parent: its global name, else the field of the parent that holds it, else "#<n>"
local function KeyOf(f, parent, i)
	local n = f:GetName()
	if n then return n end
	if parent then
		for k, v in pairs(parent) do
			if type(k) == "string" and not isS(v) and v == f then return k end
		end
	end
	return "#" .. (i or 0)
end
T.KeyOf = KeyOf

-- one pass over a frame's regions: its text (its own GetText, else up to three font strings it shows, joined), whether
-- it is a check box or a radio and checked (a CheckButton says so; a menu item draws ...ticksquare / ...tickradial and,
-- when on, ...checkmark / ...radialtick), whether it is selected (it shows a texture named ...select...). ty: its type
-- (a check box is told by its type: other frames may carry a GetChecked of their own)
local function Scan(f, ty)
	local text, secret, role, checked, selected
	if f.GetText then
		local t = f:GetText()
		if isS(t) then secret = true elseif t and t ~= "" then text = Clean(t) end
	end
	local box = ty == "CheckButton" and f.GetChecked ~= nil
	if box then
		local c = f:GetChecked()
		role = "check"
		if not isS(c) then checked = c and true or false end
	end
	local own, nfs = text ~= nil, 0
	local regs = { f:GetRegions() }
	for i = 1, #regs do
		local r = regs[i]
		local rt = r:GetObjectType()
		if rt == "FontString" then
			if not own and not secret and nfs < 3 and Yes(r:IsShown()) then
				local x = r:GetText()
				if isS(x) then
					secret = true
				elseif x and x ~= "" then
					nfs = nfs + 1
					text = text and (text .. " | " .. Clean(x)) or Clean(x)
				end
			end
		elseif rt == "Texture" and not box then
			local a = r:GetAtlas()
			if a and not isS(a) and a ~= "" then
				if a:find("ticksquare", 1, true) then
					role, checked = "check", checked or false
				elseif a:find("tickradial", 1, true) then
					role, checked = "radio", checked or false
				elseif Yes(r:IsShown()) and (a:find("checkmark", 1, true) or a:find("radialtick", 1, true)) then
					checked = true
				end
				if Yes(r:IsShown()) and a:lower():find("select", 1, true) then selected = true end
			end
		end
	end
	if not role then checked = nil end
	return text, secret, role, checked, selected
end

-- a frame's place in window pixels, top-left origin; nil, nil, nil, nil, true when it is secret
local function RectOf(f)
	local ok, l, b, w, h = pcall(f.GetRect, f)
	if not ok or not l then return end
	if isS(l) or isS(b) or isS(w) or isS(h) then return nil, nil, nil, nil, true end
	local s = f:GetEffectiveScale() * physH / 768
	return floor(l * s + 0.5), floor(physH - (b + h) * s + 0.5), floor(w * s + 0.5), floor(h * s + 0.5)
end

local function Walk(f, parent, i, depth, out)
	if #out >= MAX_NODES or depth > MAX_DEPTH then return end
	if f:IsForbidden() or skip[f] or not Yes(f:IsShown()) then return end
	local ty = f:GetObjectType()
	if ty == "ScrollingMessageFrame" then return end      -- chat and the combat log: what other players say is no UI
	local text, st, role, checked, selected = Scan(f, ty)
	local x, y, w, h, sr = RectOf(f)
	local strata, level = f:GetFrameStrata(), f:GetFrameLevel()
	local n = { id = IdOf(f), depth = depth, type = ty, key = KeyOf(f, parent, i), text = text, role = role or ROLE[ty],
		checked = checked, selected = selected, x = x, y = y, w = w, h = h, secret = (st or sr) and true or nil, frame = f,
		z = (not isS(strata) and STRATA[strata] or 3) * 100000 + (not isS(level) and level or 0),
		mouse = Yes(f:IsMouseEnabled()) or nil }
	-- wholly outside the screen (the main action bar keeps its page arrows left of the edge): there, but not to be seen
	if x and (x + w <= 0 or y + h <= 0 or x >= physW or y >= physH) then n.off = true end
	if f.IsEnabled then
		local enabled = f:IsEnabled()
		if not isS(enabled) and not enabled then n.disabled = true end
	end
	out[#out + 1] = n
	local kids = { f:GetChildren() }
	for j = 1, #kids do Walk(kids[j], f, j, depth + 1, out) end
end

-- T:Adapter(name, fn): a panel's adapter. fn(node, frame) may set node.text and node.data from what the game knows
-- behind an icon, and answers "row" (the node is one line of a list: its children fold into it), "empty" (an empty
-- slot: counted, not listed) or nil. Adapters run in the order they were added, the first that answers wins.
function T:Adapter(name, fn)
	for i, a in ipairs(self.adapters) do
		if a.name == name then
			self.adapters[i] = { name = name, fn = fn }
			return
		end
	end
	self.adapters[#self.adapters + 1] = { name = name, fn = fn }
end

local MONEY = { GoldDisplay = true, SilverDisplay = true, CopperDisplay = true }

local function Fold(nodes, i)                -- the nodes under nodes[i] belong to it; the index after them
	local j = i + 1
	while nodes[j] and nodes[j].depth > nodes[i].depth do
		nodes[j].inRow = true
		j = j + 1
	end
	return j
end

local function Enrich(nodes)
	for i, n in ipairs(nodes) do
		for _, a in ipairs(T.adapters) do
			local ok, what = pcall(a.fn, n, n.frame)
			if ok and what then
				if what == "row" then n.row, n.role = true, "row" elseif what == "empty" then n.empty = true end
				Fold(nodes, i)
				break
			end
		end
		-- a list's line drawn as a button with no text of its own: its children's texts make its text, gold, silver
		-- and copper one price
		if n.type == "Button" and not n.text and not n.empty and not n.row then
			local parts, money, j = {}, {}, i + 1
			while nodes[j] and nodes[j].depth > n.depth do
				local c = nodes[j]
				if c.text then
					if MONEY[c.key] then money[c.key] = c.text else parts[#parts + 1] = c.text end
				end
				j = j + 1
			end
			if money.GoldDisplay or money.SilverDisplay or money.CopperDisplay then
				table.insert(parts, 1, (money.GoldDisplay or "0") .. "g " .. (money.SilverDisplay or "0") .. "s "
					.. (money.CopperDisplay or "0") .. "c")
			end
			if #parts > 0 then
				n.text, n.row, n.role = table.concat(parts, " | "), true, "row"
				Fold(nodes, i)
			end
		end
	end
	-- a price outside a row (a confirm dialog's): the three sibling nodes become their parent's text
	for i, n in ipairs(nodes) do
		if not n.text and not n.inRow then
			local money, kids, j = {}, {}, i + 1
			while nodes[j] and nodes[j].depth > n.depth do
				local c = nodes[j]
				if c.depth == n.depth + 1 and MONEY[c.key] and c.text then
					money[c.key] = c.text
					kids[#kids + 1] = c
				end
				j = j + 1
			end
			if #kids > 0 then
				n.text = (money.GoldDisplay or "0") .. "g " .. (money.SilverDisplay or "0") .. "s "
					.. (money.CopperDisplay or "0") .. "c"
				for _, c in ipairs(kids) do c.inRow = true end
			end
		end
	end
end

-- blocked: something that takes the mouse lies above a control's middle (not what is inside the control itself)
local function Occlude(nodes)
	local blockers = {}
	for i, n in ipairs(nodes) do
		if n.mouse and n.x and n.w > 1 and n.h > 1 then blockers[#blockers + 1] = i end
	end
	for i, c in ipairs(nodes) do
		if c.role and c.role ~= "row" and c.x and c.w > 0 then
			local cx, cy = c.x + c.w / 2, c.y + c.h / 2
			local e = i + 1
			while nodes[e] and nodes[e].depth > c.depth do e = e + 1 end
			for _, bi in ipairs(blockers) do
				if bi < i or bi >= e then
					local b = nodes[bi]
					if b.z > c.z and cx >= b.x and cx < b.x + b.w and cy >= b.y and cy < b.y + b.h then
						c.blocked = true
						break
					end
				end
			end
		end
	end
end

local function Sig(n)
	return n.type .. "|" .. (n.text or "") .. "|" .. tostring(n.checked) .. (n.selected and "|S" or "")
		.. (n.blocked and "|B" or "") .. (n.disabled and "|D|" or "|")
		.. (n.x and (n.x .. "," .. n.y .. "," .. n.w .. "," .. n.h) or "?")
end

local prev = {}                              -- root id -> { node id -> its signature } of the last read

-- T:Read(root): one root now: { root, name, nodes, ms, first, added, changed, removed } (added and changed are node
-- lists, against the read before; first: there was none)
function T:Read(root)
	local t0 = debugprofilestop and debugprofilestop() or 0
	physW, physH = GetPhysicalScreenSize()
	local nodes = {}
	Walk(root, root:GetParent(), 0, 0, nodes)
	Enrich(nodes)
	Occlude(nodes)
	local rid = IdOf(root)
	local was, cur = prev[rid], {}
	local added, changed, removed, gone = {}, {}, 0, {}
	for _, n in ipairs(nodes) do
		local sig = Sig(n)
		cur[n.id] = sig
		if was then
			if was[n.id] == nil then added[#added + 1] = n elseif was[n.id] ~= sig then changed[#changed + 1] = n end
		end
	end
	if was then
		for id in pairs(was) do
			if cur[id] == nil then
				removed = removed + 1
				gone[#gone + 1] = id
			end
		end
	end
	prev[rid] = cur
	return { root = root, name = T:Name(root), nodes = nodes, first = was == nil, added = added, changed = changed,
		removed = removed, gone = gone, ms = (debugprofilestop and debugprofilestop() or 0) - t0 }
end

function T:Forget(root) prev[IdOf(root)] = nil end

------------------------------------------------------------------------------------------------------------------------
-- windows

-- a container: a direct child of UIParent that takes no mouse and is as large as the screen (or has no size), there
-- only to hold windows
local function IsContainer(c)
	if c:GetParent() ~= UIParent or Yes(c:IsMouseEnabled()) then return false end
	local ok, _, _, w, h = pcall(c.GetRect, c)
	if not ok or not w or isS(w) or isS(h) then return false end
	local W, H = UIParent:GetWidth(), UIParent:GetHeight()
	return ((w >= W * 0.95 and h >= H * 0.95) or w <= 2 or h <= 2) and select("#", c:GetChildren()) > 0
end

-- large enough, and takes the mouse or holds a few things: a panel, not a hint or a floating text
local function WindowLike(c)
	local ok, _, _, w, h = pcall(c.GetRect, c)
	if not ok or not w or isS(w) or isS(h) or w < 60 or h < 60 then return false end
	return (Yes(c:IsMouseEnabled()) or select("#", c:GetChildren()) >= 4) and true or false
end

-- a window by the game's own account: a panel it lays out or closes with Escape, a bag, or one with a close button
local function Registered(c)
	local name = c:GetName()
	if not name then return false end
	if UIPanelWindows and UIPanelWindows[name] then return true end
	if name:match("^ContainerFrame%d") then return true end
	if c.CloseButton or _G[name .. "CloseButton"] then return true end
	for _, special in ipairs(UISpecialFrames or {}) do
		if special == name then return true end
	end
	return false
end

function T:Name(c)
	local k = KeyOf(c, c:GetParent())
	if k:sub(1, 1) == "#" then
		local strata = c:GetFrameStrata()
		k = "(" .. c:GetObjectType() .. " " .. (isS(strata) and "?" or strata) .. ")"
	end
	return k
end

-- the top frames showing now: UIParent's children and what its containers hold (the tooltip strata is left out)
local function Tops()
	local out = {}
	local function take(c)
		if not skip[c] and Live(c) then
			local strata = c:GetFrameStrata()
			if isS(strata) or strata ~= "TOOLTIP" then out[#out + 1] = c end
		end
	end
	local kids = { UIParent:GetChildren() }
	for i = 1, #kids do
		local c = kids[i]
		if Live(c) and IsContainer(c) then
			local gk = { c:GetChildren() }
			for j = 1, #gk do take(gk[j]) end
		else
			take(c)
		end
	end
	return out
end

-- T:Root(frame): the window a frame is in (the child of UIParent, of WorldFrame or of a container above it)
function T:Root(f)
	if f == UIParent or f == WorldFrame then return end
	while true do
		local p = f:GetParent()
		if not p or p == UIParent or p == WorldFrame then return f end
		if p:IsForbidden() then return end
		if IsContainer(p) then return f end
		f = p
	end
end

-- T:Menu(): the drop-down menu open now, or nil
function T:Menu()
	local mgr = Menu and Menu.GetManager and Menu.GetManager()
	if mgr and type(mgr.GetOpenMenu) == "function" then
		local ok, m = pcall(mgr.GetOpenMenu, mgr)
		if ok and Live(m) then return m end
	end
end

local W = { on = false, wins = {}, tops = {}, views = {}, acc = {}, ops = 0, subs = {}, pending = {} }
T.watch = W                                   -- the watcher's state, for the inspector

-- the HUD: what is always on the screen and is no window (the action bars, the stance bar, the bags' bar, the unit
-- frames), by the global name of its frame. T:Pin(name) adds one; T:Pinned() gives those showing now, in the order
-- they were added
T.pinned = {}

function T:Pin(name)
	for _, n in ipairs(self.pinned) do
		if n == name then return end
	end
	self.pinned[#self.pinned + 1] = name
end

local function IsPinned(c)
	for _, n in ipairs(T.pinned) do
		if _G[n] == c then return true end
	end
	return false
end

function T:Pinned()
	local out = {}
	for _, n in ipairs(self.pinned) do
		local c = _G[n]
		if type(c) == "table" and type(c.IsForbidden) == "function" and not skip[c] and Live(c) then out[#out + 1] = c end
	end
	return out
end

for _, n in ipairs({ "PlayerFrame", "TargetFrame", "FocusFrame", "MainActionBar", "MultiBarBottomLeft",
	"MultiBarBottomRight", "MultiBarRight", "MultiBarLeft", "MultiBar5", "MultiBar6", "MultiBar7", "StanceBar",
	"PetActionBar", "PossessActionBar", "OverrideActionBar", "BagsBar" }) do
	T:Pin(n)
end

-- T:Windows(): the windows open now, the newest last: what the game registers as one, and (while watching) what
-- opened or was clicked since; what is pinned is none
function T:Windows()
	local out, seen = {}, {}
	for _, c in ipairs(Tops()) do
		if Registered(c) and WindowLike(c) and not IsPinned(c) then
			out[#out + 1] = c
			seen[c] = true
		end
	end
	for _, c in ipairs(W.wins) do
		if Live(c) and not seen[c] then
			out[#out + 1] = c
			seen[c] = true
		end
	end
	return out
end

------------------------------------------------------------------------------------------------------------------------
-- as data for an agent

-- one node as plain data: { ref, type, role?, key, text?, rect?, checked?, selected?, disabled?, blocked?, secret?, data? }
local function Export(n)
	local e = { ref = "ui:" .. n.id, type = n.type, role = n.role, key = n.key, text = n.text, checked = n.checked,
		selected = n.selected, disabled = n.disabled, blocked = n.blocked, secret = n.secret, offscreen = n.off,
		data = n.data }
	if n.x then e.rect = { n.x, n.y, n.w, n.h } end
	return e
end
T.Export = Export

-- whether a node is worth telling by default: a control (not an unnamed, textless one), a row, or a text of its own
local function Telling(n)
	if n.inRow or n.empty or n.off then return false end
	if n.row then return true end
	if n.role then return n.text ~= nil or n.role == "edit" or n.key:sub(1, 1) ~= "#" end
	return n.text ~= nil
end
T.Telling = Telling

local function ExportView(v, full, limit)
	local nodes, rows, empty, more = {}, 0, 0, 0
	for _, n in ipairs(v.nodes) do
		if n.empty then empty = empty + 1 end
		if n.row then rows = rows + 1 end
		if full or Telling(n) then
			if #nodes < limit then nodes[#nodes + 1] = Export(n) else more = more + 1 end
		end
	end
	local x, y, w, h = RectOf(v.root)
	return { name = v.name, ref = "ui:" .. IdOf(v.root), rect = x and { x, y, w, h } or nil, count = #v.nodes, rows = rows,
		empty = empty > 0 and empty or nil, more = more > 0 and more or nil, nodes = nodes }
end

-- T:Interact(): what in the world the game marks for interacting now (the icon over an NPC the character faces, a
-- mailbox drawn brighter), or nil: { name?, kind ("npc" / "object" / "player" / "pet"), id? (the NPC's or the
-- object's), cursor? (the icon, by the game's name of it: Pickup is the money bag of a merchant or an auctioneer,
-- Speak, Quest, Mail), ready? (true: the icon is lit, the character is near enough to interact; false: it is grey,
-- too far), secret? (its name is unreadable) }.
-- It has no place on the screen: the icon is drawn in the world, not by a frame
local KIND = { Creature = "npc", Vehicle = "npc", Pet = "pet", GameObject = "object", Player = "player" }
local probe

-- T.Guid(guid): what a GUID is of ("npc", "object", "player", "pet") and the NPC's or the object's id
function T.Guid(guid)
	if type(guid) ~= "string" or isS(guid) then return end
	local kind = guid:match("^(%a+)%-")
	return KIND[kind] or (kind and kind:lower()) or nil, tonumber(guid:match("^%a+%-%d+%-%d+%-%d+%-%d+%-(%d+)"))
end

function T:Interact()
	local u = "softinteract"
	if not (UnitExists and UnitGUID) then return end
	local name, guid = UnitName(u), UnitGUID(u)
	if not (UnitExists(u) or guid) then return end       -- a thing of the world is no unit that exists, yet it has a GUID
	local out = {}
	out.kind, out.id = T.Guid(guid)
	if name == nil or isS(name) then
		out.secret = true
	else
		local ok, whole = pcall(GetUnitName, u, true)     -- a player's name has two parts on this client
		out.name = out.kind == "player" and ok and whole and not isS(whole) and whole or name
	end
	if SetUnitCursorTexture then
		if not probe then
			local f = CreateFrame("Frame")
			f:Hide()
			probe = f:CreateTexture()
		end
		probe:SetTexture(nil)
		local ok, set = pcall(SetUnitCursorTexture, probe, u, 0, true)
		local tex = ok and set and probe:GetTexture()
		if type(tex) == "string" and not isS(tex) then
			local cursor = tex:match("_(%a+)_%d+$") or tex
			local far = cursor:match("^Unable(%u.*)$")         -- the grey one: too far to interact
			out.cursor, out.ready = far or cursor, not far
		end
	end
	return out
end

-- T:Snapshot{ window?, full?, limit?, hud? }: the open windows now as plain data:
-- { v, screen = { w, h, unit }, interact?, menu?, windows = { { name, ref, rect, count, rows, empty?, more?, nodes } },
--   hud? = { the same, one per pinned frame showing } }
-- window: only the one of that name (a pinned frame's too); full: every node, not only the telling ones; limit: nodes
-- per window (80, to 400); hud = false: leave the HUD out
function T:Snapshot(o)
	o = o or {}
	local limit = max(1, min(tonumber(o.limit) or 80, 400))
	local pw, ph = GetPhysicalScreenSize()
	local out = { v = T.VERSION, screen = { w = pw, h = ph, unit = ph / 768 * UIParent:GetEffectiveScale() }, windows = {} }
	local menu = T:Menu()
	if not o.window then out.interact = T:Interact() end
	if menu and not o.window then out.menu = ExportView(T:Read(menu), o.full, limit) end
	local wins = T:Windows()
	for i = #wins, 1, -1 do                    -- the newest first
		local c = wins[i]
		if c ~= menu and (not o.window or T:Name(c) == o.window) then
			out.windows[#out.windows + 1] = ExportView(T:Read(c), o.full, limit)
		end
	end
	if o.hud ~= false then
		for _, c in ipairs(T:Pinned()) do
			if not o.window or T:Name(c) == o.window then
				out.hud = out.hud or {}
				out.hud[#out.hud + 1] = ExportView(T:Read(c), o.full, limit)
			end
		end
	end
	return out
end

-- T:Find{ text?, role?, window? }: the nodes now whose text holds `text` (no case), of that role, in that window; at
-- most 20, each as Export gives it plus `window`; an exact text comes first
function T:Find(q)
	q = q or {}
	local want = q.text and q.text:lower()
	local exact, rest = {}, {}
	local roots = T:Pinned()                   -- searched last: the menu and the windows, newest first, come before
	for _, c in ipairs(T:Windows()) do roots[#roots + 1] = c end
	local menu = T:Menu()
	if menu then roots[#roots + 1] = menu end
	for i = #roots, 1, -1 do
		local c = roots[i]
		local name = c == menu and "menu" or T:Name(c)
		if not q.window or name == q.window then
			for _, n in ipairs(T:Read(c).nodes) do
				if not n.inRow and not n.empty and not n.off and (not q.role or n.role == q.role)
					and (not want or (n.text and n.text:lower():find(want, 1, true))) and (want or q.role) then
					local e = Export(n)
					e.window = name
					if want and n.text:lower() == want then exact[#exact + 1] = e else rest[#rest + 1] = e end
				end
			end
		end
	end
	for _, e in ipairs(rest) do exact[#exact + 1] = e end
	for i = #exact, 21, -1 do exact[i] = nil end
	return exact
end

------------------------------------------------------------------------------------------------------------------------
-- watching

local function Tell(kind, info)
	for _, fn in ipairs(W.subs) do pcall(fn, kind, info) end
end

-- T:Subscribe(fn): fn(kind, info) while watching: "open" / "close" { window, name }, "menu" { open },
-- "change" { window, name, view } (a root read anew and different), "op" { n, clicked } (a mouse press began one),
-- "interact" (what T:Interact gives, {} when nothing is marked any more)
function T:Subscribe(fn) W.subs[#W.subs + 1] = fn end

local function Emit(kind, name, counts)
	guide:Emit("ui", { kind = kind, window = name, op = W.ops, added = counts and counts[1] or nil,
		removed = counts and counts[2] or nil, changed = counts and counts[3] or nil })
end

-- what the game marks for interacting changed (W.near: the last one seen, for the inspector)
local function Near(quiet)
	local it = T:Interact()
	local sig = it and ((it.name or "?") .. "|" .. (it.id or "") .. "|" .. (it.cursor or "") .. "|" .. tostring(it.ready)) or ""
	if sig == W.nearSig then return end
	W.nearSig, W.near = sig, it
	if quiet or not W.on then return end
	Tell("interact", it or {})
	guide:Emit("ui", { kind = "interact", op = W.ops, name = it and it.name or nil, id = it and it.id or nil,
		cursor = it and it.cursor or nil, ready = it and it.ready })
end

-- one root read; a change goes into this operation's account of the root, to the subscribers, and (gathered for half a
-- second) to the agent
local function Track(root, quiet)
	local v = T:Read(root)
	local same = not v.first and #v.added == 0 and #v.changed == 0 and v.removed == 0
	if same and quiet and W.views[root] then return W.views[root] end
	W.views[root] = v
	if not v.first and not same then
		local acc = W.acc[root]
		if not acc then
			acc = { added = {}, changed = {}, removed = 0 }
			W.acc[root] = acc
		end
		for _, n in ipairs(v.added) do acc.added[n.id] = n end
		for _, n in ipairs(v.changed) do
			if acc.added[n.id] then acc.added[n.id] = n else acc.changed[n.id] = n end
		end
		for _, id in ipairs(v.gone) do
			if acc.added[id] then acc.added[id] = nil else acc.removed = acc.removed + 1 end
			acc.changed[id] = nil
		end
		local p = W.pending[root]
		if not p then
			p = { 0, 0, 0, at = GetTime(), name = v.name }
			W.pending[root] = p
		end
		p[1], p[2], p[3] = p[1] + #v.added, p[2] + v.removed, p[3] + #v.changed
	end
	Tell("change", { window = root, name = v.name, view = v })
	return v
end

local function AddWin(c)
	if skip[c] or IsPinned(c) or not WindowLike(c) then return false end
	for i = #W.wins, 1, -1 do
		if W.wins[i] == c then table.remove(W.wins, i) end
	end
	W.wins[#W.wins + 1] = c
	return true
end

-- windows that opened or closed since the last look, and the menu
local function Scan2(init)
	local cur, opened = {}, {}
	for _, c in ipairs(Tops()) do
		cur[c] = true
		if not W.tops[c] then opened[#opened + 1] = c end
	end
	for c in pairs(W.tops) do
		if not cur[c] then
			local was = false
			for i = #W.wins, 1, -1 do
				if W.wins[i] == c then
					table.remove(W.wins, i)
					was = true
				end
			end
			T:Forget(c)
			W.views[c], W.acc[c], W.pending[c] = nil, nil, nil
			if not init and (was or IsPinned(c) or (c:GetName() and WindowLike(c))) then
				if W.panel == c then W.panel = W.wins[#W.wins] end
				Tell("close", { window = c, name = T:Name(c) })
				Emit("close", T:Name(c))
			end
		end
	end
	W.tops = cur
	for _, c in ipairs(opened) do
		if init then
			if Registered(c) and AddWin(c) then Track(c) end
		elseif c:GetName() and (IsPinned(c) or AddWin(c)) then     -- a pinned frame showing up (a target taken) is told
			T:Forget(c)
			if not IsPinned(c) then W.panel, W.openedOp = c, W.ops end   -- the window an operation opened stays current
			Track(c)
			Tell("open", { window = c, name = T:Name(c) })
			Emit("open", T:Name(c))
		end
	end
	local m = T:Menu()
	if m ~= W.menu then
		W.menu = m
		if m then T:Forget(m) end
		Tell("menu", { open = m ~= nil })
		Emit("menu", m and "open" or "closed")
	end
	if m then Track(m, true) end
	if init and not W.panel then W.panel = W.wins[#W.wins] end
end

-- of the frames under the mouse (a click passes upward), the deepest
local function Pick(foci)
	local best, bd
	for i = 1, #foci do
		local f = foci[i]
		if not f:IsForbidden() and not skip[f] then
			local d, p = 0, f:GetParent()
			while p and d < 40 and not p:IsForbidden() do
				d = d + 1
				p = p:GetParent()
			end
			if not bd or d > bd then best, bd = f, d end
		end
	end
	return best
end

local function Pass(root, quiet)
	if not W.on then return end
	if root and root ~= W.menu and Live(root) then
		local keep = IsPinned(root) or (W.openedOp == W.ops and Live(W.panel) and root ~= W.panel)
		if not keep then
			W.panel = root
			AddWin(root)
		end
		Track(root, quiet)
	end
	Scan2()
end

local function OnMouse(up)
	if not W.on then return end
	local f = Pick(GetMouseFoci and GetMouseFoci() or {})
	local root = f and T:Root(f)
	if root and skip[root] then return end
	if not up and root then                    -- a press begins an operation: its account of changes starts empty
		W.ops = W.ops + 1
		W.acc = {}
		local ok, text = pcall(Scan, f, f:GetObjectType())
		W.clicked = { type = f:GetObjectType(), key = KeyOf(f, f:GetParent()), text = ok and text or nil }
		Tell("op", { n = W.ops, clicked = W.clicked })
	end
	C_Timer.After(0.05, function() Pass(root, not up) end)
	if up then C_Timer.After(0.6, function() Pass(root, true) end) end
end

local function Tick()
	if not W.on then return end
	for _, c in ipairs(W.wins) do
		if Live(c) then Track(c, true) end
	end
	if Live(W.panel) then Track(W.panel, true) end
	for _, c in ipairs(T:Pinned()) do Track(c, true) end
	Scan2()
	local now = GetTime()
	for root, p in pairs(W.pending) do           -- a root's changes go to the agent half a second after the first
		if now - p.at >= 0.5 then
			W.pending[root] = nil
			Emit("change", p.name, p)
		end
	end
	if W.lease and now > W.lease then
		W.lease = nil
		T:Refresh()
	end
end

local function Start()
	if W.on then return end
	W.on, W.wins, W.tops, W.views, W.acc, W.pending, W.panel, W.menu = true, {}, {}, {}, {}, {}, nil, nil
	W.nearSig = nil
	Near(true)
	Scan2(true)
	for _, c in ipairs(T:Pinned()) do Track(c, true) end
	W.ticker = C_Timer.NewTicker(max(0.2, min(tonumber(guide:Get("poll")) or 0.3, 2)), Tick)
end

local function Stop()
	if not W.on then return end
	W.on = false
	if W.ticker then W.ticker:Cancel() end
	W.ticker = nil
end

-- T:Refresh(): watching goes on or off by who wants it: the option, a holder (T:Hold: the inspector), an agent's lease
function T:Refresh()
	local want = guide.active and (guide:Get("watch") or next(W.holders or {}) ~= nil
		or (W.lease and GetTime() <= W.lease))
	if want then Start() else Stop() end
end

-- T:Hold(who, on): `who` wants the watching while it holds (the inspector while it shows)
function T:Hold(who, on)
	W.holders = W.holders or {}
	W.holders[who] = on and true or nil
	self:Refresh()
end

-- T:Lease(seconds): watching for that long from now (an agent that wants guide.ui for a while)
function T:Lease(seconds)
	W.lease = max(W.lease or 0, GetTime() + max(1, min(tonumber(seconds) or 60, 600)))
	self:Refresh()
end

function T:Stop()
	W.holders, W.lease = {}, nil
	Stop()
end

guide:On("GLOBAL_MOUSE_DOWN", function() OnMouse(false) end)
guide:On("GLOBAL_MOUSE_UP", function() OnMouse(true) end)
guide:On("PLAYER_ENTERING_WORLD", function() T:Refresh() end)
if not C_EventUtils or C_EventUtils.IsEventValid("PLAYER_SOFT_INTERACT_CHANGED") then
	guide:On("PLAYER_SOFT_INTERACT_CHANGED", function() Near() end)
end

------------------------------------------------------------------------------------------------------------------------
-- what the agent can do with it, and the player's options

guide:Event("ui", { doc = "while the UI is watched (the option, or guide.tree with `watch`): a window opened or closed "
	.. "(kind open / close, window its name), a menu opened or closed (kind menu, window open / closed), a window "
	.. "changed (kind change, with how many nodes were added, removed, changed; gathered for half a second), what the "
	.. "game marks for interacting changed (kind interact, with its name, id, cursor and ready as guide.tree gives "
	.. "`interact`; none of them: nothing is marked any more); op counts the player's mouse presses",
	data = { kind = "string", window = "string", op = "number", added = "number", removed = "number", changed = "number",
		name = "string", id = "number", cursor = "string", ready = "boolean" } })

guide:See("tree", { title = L"TREE", args = { window = "string?", full = "boolean?", limit = "number?", watch = "number?",
		hud = "boolean?" },
	doc = "the UI now, as data: the open windows (the game's panels, bags, mail ...), newest first, and an open drop-down "
		.. "menu. Each window {name, ref, rect, count, rows, empty?, more?, nodes}; each node {ref, type, role?, key, text?, "
		.. "rect [x, y, w, h] in window pixels from the top-left, checked?, selected?, disabled?, blocked? (something "
		.. "lies over it), secret? (unreadable), offscreen? (wholly outside the screen: only with full), data? (what is behind an icon: itemID, count, bag, slot, price ...)}. role: "
		.. "button, edit, check, radio, slider, row (a line of a list: text is its cells joined). By default only the "
		.. "telling nodes (controls, rows, texts); full = true gives every frame. window: only that one; limit: nodes per "
		.. "window (80, up to 400; `more` says how many were left out). A ref goes to guide.highlight / note / tour as "
		.. "`frame`. watch = seconds (up to 600): keep watching that long and emit guide.ui on changes. Only what is on "
		.. "the screen is there: a scrolled list holds the lines showing. interact (when there is one): what in the "
		.. "world the game marks for interacting, the icon over an NPC the character faces or a mailbox drawn brighter: "
		.. "{name, kind (npc, object, player, pet), id? (the NPC's or the object's), cursor? (the icon by the game's "
		.. "name: Pickup is a merchant's or an auctioneer's money bag, Speak, Quest, Mail), ready? (true: lit, near "
		.. "enough to interact; false: grey, too far), secret?}; it is drawn in the world and has no rect. hud: what "
		.. "is always on the screen, each given as a window is: the unit frames PlayerFrame, TargetFrame (the target's "
		.. "target is a row in it) and FocusFrame (text: the name and level; data {unit, name, level, kind, id? (an "
		.. "NPC's), class?, dead?}; health and power are secret), the action bars (a row per button that holds "
		.. "something: text its spell, item or macro and its key in brackets; data {action (the slot), kind (spell, "
		.. "item, macro ...), id, bind?, count?, usable = false?, cooldown? (seconds left)}), the stance bar (data "
		.. "{stance, id}; selected: the one in use) and the bags' bar (a row per bag: data {bag, size, free}); hud = "
		.. "false leaves it out, window = a pinned frame's name gives only that one",
	run = function(_, a)
		if a.watch then T:Lease(a.watch) end
		return T:Snapshot(a)
	end })

guide:See("find", { title = L"FIND", args = { text = "string?", role = "string?", window = "string?" },
	doc = "the nodes of the UI now whose text holds `text` (no case; an exact match first) and / or of `role` (button, "
		.. "edit, check, radio, slider, row), in the open windows, an open menu and the HUD (window: only that one; a "
		.. "menu is `menu`, a part of the HUD its name, as MainActionBar); at most 20, each as guide.tree gives a node, plus `window`. Give text or role. Use the `ref` as "
		.. "`frame` of guide.highlight to show the player where it is; an empty answer: it is not on the screen (a list "
		.. "not opened or scrolled away: ask the player, or point at what opens it)",
	run = function(_, a)
		if not a.text and not a.role then error("give text or role", 0) end
		return T:Find(a)
	end })

guide:Option("watch", { title = L"OPT_WATCH", kind = "boolean", default = false, hint = L"OPT_WATCH_HINT",
	changed = function() T:Refresh() end })
guide:Option("poll", { title = L"OPT_POLL", kind = "number", default = 0.3, min = 0.2, max = 2, step = 0.1, unit = L"SECONDS",
	changed = function()
		if W.on then
			Stop()
			T:Refresh()
		end
	end })
