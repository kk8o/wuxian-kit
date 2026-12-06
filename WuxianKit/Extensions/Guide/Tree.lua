-- 界面树 (UI tree), part of 界面指引: what the UI shows now, as data. WuxianKit.UITree reads the open windows (the game's
-- panels, the bags, a drop-down menu, whatever the player clicked) into nodes: each a frame with its type, key, path,
-- text, role, state (checked, selected, enabled, blocked), its place in window pixels (top-left origin) and, where an
-- adapter knows the panel, the data behind it (Adapters.lua: the item of a bag slot, the auction of a row, a letter).
-- T:Node gives every fact of one frame (where a click lands, what is seen of it, what it answers to); T:At what a pixel
-- of the screen falls on.
-- It only reads: it writes nothing on the game's frames (ids live in tables of its own) and reads no secret value (a
-- secret text or place makes the node `secret`); a password box's text is never read.
--
-- Two ways to use it:
--   on demand   T:Snapshot / T:Find / T:Node / T:At read the windows at that moment: no timer, no cost while nobody
--               asks, and no reading on demand disturbs what the watching compares. The agent's guide.tree, guide.find,
--               guide.node and guide.at are these.
--   watching    the machine guide.watch (a run: a stretch of watching; sm.guide.watch on the state tree): mouse
--               presses, releases and its tick (option `poll`) re-read the open windows, changes are
--               gathered per operation (a mouse press starts one) and told: T:Subscribe(fn) in the game, the event
--               guide.ui to the agent (while one listens: T:Heard), a `nodes` item in the numbered stream
--               (Changes.lua). On while the option `watch` is on, a debugging panel shows, or an agent asked for a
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
--     of the edge): such a node is `offscreen`, given only with `full` or include `offscreen`, and never found.
--   * A unit frame's parts (the target's, once the player has a target) answer IsMouseEnabled and the like with a
--     secret boolean, in the open world too: testing one raises. Every yes / no of a frame goes through Yes(): what
--     cannot be read counts as no; a fact of T:Node that cannot be read is left out and the node is `secret`.
--   * The icon that lights up over an NPC when the player comes near is no frame: the client draws it in the world
--     (no nameplate is there), and only for what the character faces. The game names what it marks as the unit
--     "softinteract" (name, GUID) and tells which icon it shows through SetUnitCursorTexture: "Cursor_Pickup_32" lit
--     (near enough to interact), "Cursor_UnablePickup_32" grey (too far). PLAYER_SOFT_INTERACT_CHANGED says when
--     either changes (it fires with the same GUID twice when only the grey turns lit). A thing of the world (a
--     mailbox) gets no icon, it is only drawn brighter; UnitExists("softinteract") is false for it, yet UnitName,
--     UnitGUID ("GameObject-...") and the cursor ("Cursor_Mail_32") answer. T:Interact.
--   * The game has no way to read which mouse buttons a button answers to (no GetRegisteredClicks): RegisterForClicks
--     is hooked once loaded (hooksecurefunc on the buttons' method table), what was registered before is the adapters'
--     to tell (node.clicks).
local _, ns = ...
local Kit = WuxianKit
local guide = Kit:Extension("guide")

local L = Kit:Words {
	zhCN = { TREE = "界面树", FIND = "查找界面元素", NODE = "界面元素详情", AT = "按坐标查找界面元素", WATCH = "界面跟踪",
		OPT_WATCH = "持续跟踪界面", OPT_POLL = "检查间隔", SECONDS = "秒",
		OPT_WATCH_HINT = "打开的窗口有变化时通知 Agent 和别的插件。关闭时只在被问到时读取。重新登录或重载后关闭。" },
	enUS = { TREE = "UI tree", FIND = "Find UI elements", NODE = "UI element details", AT = "UI element at a point",
		WATCH = "UI watching", OPT_WATCH = "Keep watching the UI", OPT_POLL = "Check every", SECONDS = "s",
		OPT_WATCH_HINT = "Tells the agent and other addons when an open window changes. Off: the UI is read only when "
			.. "asked. Off again after a login or reload." },
}

local T = { VERSION = 2, adapters = {} }
Kit.UITree = T

local isS = issecretvalue or function() return false end
local floor, ceil, min, max, abs = math.floor, math.ceil, math.min, math.max, math.abs
local ROLE = { Button = "button", CheckButton = "check", EditBox = "edit", Slider = "slider" }
local STRATA = { WORLD = 0, BACKGROUND = 1, LOW = 2, MEDIUM = 3, HIGH = 4, DIALOG = 5, FULLSCREEN = 6, FULLSCREEN_DIALOG = 7,
	TOOLTIP = 8 }
local MAX_NODES, MAX_DEPTH = 800, 14
local MAX_TARGETS, MAX_KIDS, MAX_TRIES = 6000, 100, 60
-- the scripts T:Node tells a frame has: what makes it answer a click, a press, the pointer, a drag, the wheel, a key
local SCRIPTS = { "OnClick", "OnMouseDown", "OnMouseUp", "OnEnter", "OnDragStart", "OnReceiveDrag", "OnMouseWheel",
	"OnEnterPressed", "OnEscapePressed" }
local IDENT = "^[%a_][%w_]*$"

local ids = setmetatable({}, { __mode = "k" })       -- frame -> its id, for as long as the frame lives
local byId = setmetatable({}, { __mode = "v" })      -- id -> frame
local skip = setmetatable({}, { __mode = "k" })      -- frames left out of every tree (the guide's own)
local clicks = setmetatable({}, { __mode = "k" })    -- button -> the mouse buttons it registered for, once loaded
local nextId, physW, physH = 0, 1024, 768

-- a frame's yes / no, which the game may keep secret: unreadable counts as no
local function Yes(v) return not isS(v) and v and true or false end

local function Live(f) return f and not f:IsForbidden() and Yes(f:IsShown()) end
T.Live = Live

-- a method's answers, or nothing when the frame has no such method or it fails (a fact asked of any frame: the client
-- raises on some types, the mock lacks some methods)
local function After(ok, ...) if ok then return ... end end
local function Ask(f, m, ...)
	local fn = f[m]
	if type(fn) ~= "function" then return end
	return After(pcall(fn, f, ...))
end

local function IsFrame(o) return type(o) == "table" and type(o.GetObjectType) == "function" and type(o.IsForbidden) == "function" end

local function IdOf(f)
	local id = ids[f]
	if not id then
		nextId = nextId + 1
		id = nextId
		ids[f], byId[id] = id, f
	end
	return id
end

-- T:Frame(id): the frame of a node id while it lives (guide.highlight takes "ui:<id>"); T:Ref(frame): its ref
function T:Frame(id) return byId[tonumber(id) or 0] end
function T:Ref(f) return "ui:" .. IdOf(f) end

-- T:Skip(frame): leaves a frame and what is in it out of every tree
function T:Skip(f) skip[f] = true end

-- a text as data: no color codes (|cffrrggbb, |cnNAME:), one line
-- the coins drawn in a text (an atlas or a texture) as g, s, c; any other picture left out
local COIN_ATLAS = { ["coin-gold"] = "g", ["coin-silver"] = "s", ["coin-copper"] = "c" }
local function Coin(path)
	local p = path:lower()
	return p:find("goldicon") and "g" or p:find("silvericon") and "s" or p:find("coppericon") and "c" or ""
end

function T.Clean(s)
	s = s:gsub("|A:([^:|]+)[^|]*|a", function(a) return COIN_ATLAS[a:lower()] or "" end):gsub("|T([^:|]+)[^|]*|t", Coin)
	return (s:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|cn[^:|]+:", ""):gsub("|r", ""):gsub("[\r\n\t]", " "))
end
local Clean = T.Clean

function T.Coin(m) return floor(m / 10000) .. "g " .. (floor(m / 100) % 100) .. "s " .. (m % 100) .. "c" end

------------------------------------------------------------------------------------------------------------------------
-- names and paths

-- a frame's own global name, or nil (none, or unreadable)
local function NameOf(f)
	local n = f:GetName()
	if n and not isS(n) then return n end
end

-- the fields of a parent that hold frames: frame -> the field's name. The first in name order wins, so the same frame
-- gets the same field every time (pairs has no order); only names a path can carry (an identifier) count
local function FieldMap(parent)
	local map = {}
	for k, v in pairs(parent) do
		if type(k) == "string" and not isS(v) and type(v) == "table" and k:match(IDENT) then
			local was = map[v]
			if not was or k < was then map[v] = k end
		end
	end
	return map
end

-- which child of its parent a frame is (from 1), or 0
local function IndexOf(f, parent)
	local kids = { parent:GetChildren() }
	for i = 1, #kids do
		if kids[i] == f then return i end
	end
	return 0
end

-- a frame's key under its parent: its global name, else the field of the parent that holds it, else "#<n>"
local function KeyOf(f, parent, i)
	local n = NameOf(f)
	if n then return n end
	local field = parent and FieldMap(parent)[f]
	if field then return field end
	return "#" .. (i or (parent and IndexOf(f, parent)) or 0)
end
T.KeyOf = KeyOf

-- T:Path(frame): a path that finds the frame again: its global name; else its parent's path and ".<field>" (the
-- parent's field holding it), else "[<n>]" (which child, from 1). It starts at the nearest named ancestor; nil when
-- there is none (a menu's items) or the way up is forbidden
function T:Path(f)
	if not IsFrame(f) then return end
	local parts = {}
	for _ = 1, 60 do
		if f:IsForbidden() then return end
		local name = NameOf(f)
		if name then
			parts[#parts + 1] = name
			local out = {}
			for i = #parts, 1, -1 do out[#out + 1] = parts[i] end
			return table.concat(out)
		end
		local p = f:GetParent()
		if not p or p:IsForbidden() then return end
		local field = FieldMap(p)[f]
		parts[#parts + 1] = field and ("." .. field) or ("[" .. IndexOf(f, p) .. "]")
		f = p
	end
end

-- T:Resolve(path): the frame a path (T:Path), a node's "ui:<id>" or a global name points at now; nil when none
function T:Resolve(path)
	if IsFrame(path) then return path end
	if type(path) ~= "string" or path == "" then return end
	local id = path:match("^ui:(%d+)$")
	if id then return T:Frame(id) end
	local obj = _G[path]
	if IsFrame(obj) then return obj end
	local head, rest = path:match("^([^%.%[]+)(.*)$")
	obj = head and _G[head]
	local pos = 1
	while IsFrame(obj) and pos <= #rest do
		if obj:IsForbidden() then return end
		local field, e = rest:match("^%.([%a_][%w_]*)()", pos)
		if field then
			obj, pos = obj[field], e
		else
			local n, e2 = rest:match("^%[(%d+)%]()", pos)
			n = tonumber(n)
			if not n or n < 1 then return end
			obj, pos = (select(n, obj:GetChildren())), e2
		end
	end
	if IsFrame(obj) and pos > #rest then return obj end
end

------------------------------------------------------------------------------------------------------------------------
-- reading frames

-- one pass over a frame's regions: its text (its own GetText, else up to three font strings it shows, joined), whether
-- it is a check box or a radio and checked (a CheckButton says so; a menu item draws ...ticksquare / ...tickradial and,
-- when on, ...checkmark / ...radialtick), whether it is selected (it shows a texture named ...select...). ty: its type
-- (a check box is told by its type: other frames may carry a GetChecked of their own). A password box's text is not
-- read: what the player types there is theirs
local function Scan(f, ty)
	local text, secret, role, checked, selected
	local password = ty == "EditBox" and Yes(Ask(f, "IsPassword"))
	if f.GetText and not password then
		local t = f:GetText()
		if isS(t) then secret = true elseif t and t ~= "" then text = Clean(t) end
	end
	local box = ty == "CheckButton" and f.GetChecked ~= nil
	if box then
		local c = f:GetChecked()
		role = "check"
		if not isS(c) then checked = c and true or false end
	end
	local own, nfs = text ~= nil or password, 0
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
	if not ok then return end
	-- (secret first: `not l` on a secret number is an error, 12-03: 561 times in five minutes)
	if isS(l) or isS(b) or isS(w) or isS(h) then return nil, nil, nil, nil, true end
	if not l then return end
	local s = f:GetEffectiveScale() * physH / 768
	return floor(l * s + 0.5), floor(physH - (b + h) * s + 0.5), floor(w * s + 0.5), floor(h * s + 0.5)
end
-- T.Rect(frame): its place in pixels of the game window, top-left origin: x, y, w, h (nil when unknown or secret)
function T.Rect(f)
	physW, physH = GetPhysicalScreenSize()
	return RectOf(f)
end

-- strata and level as one number: a frame with a greater one is drawn above (and takes the mouse first)
local function ZOf(f)
	local strata, level = f:GetFrameStrata(), f:GetFrameLevel()
	return (not isS(strata) and STRATA[strata] or 3) * 100000 + (not isS(level) and level or 0)
end

-- one frame as a node. field: the parent's field holding it (or nil); path: its path (nil: none)
local function Base(f, parent, i, depth, field, path)
	local ty = f:GetObjectType()
	local text, st, role, checked, selected = Scan(f, ty)
	local x, y, w, h, sr = RectOf(f)
	local n = { id = IdOf(f), depth = depth, type = ty, key = NameOf(f) or field or ("#" .. (i or 0)), path = path,
		text = text, role = role or ROLE[ty], checked = checked, selected = selected, x = x, y = y, w = w, h = h,
		secret = (st or sr) and true or nil, frame = f, z = ZOf(f), mouse = Yes(f:IsMouseEnabled()) or nil }
	-- wholly outside the screen (the main action bar keeps its page arrows left of the edge): there, but not to be seen
	if x and (x + w <= 0 or y + h <= 0 or x >= physW or y >= physH) then n.off = true end
	if f.IsEnabled then
		local enabled = f:IsEnabled()
		if not isS(enabled) and not enabled then n.disabled = true end
	end
	return n
end

local function Walk(f, parent, i, depth, out, field, path)
	if #out >= MAX_NODES or depth > MAX_DEPTH then return end
	if f:IsForbidden() or skip[f] or not Yes(f:IsShown()) then return end
	if f:GetObjectType() == "ScrollingMessageFrame" then return end   -- chat and the combat log: what other players say is no UI
	out[#out + 1] = Base(f, parent, i, depth, field, path)
	local kids = { f:GetChildren() }
	if #kids == 0 then return end
	local fields = FieldMap(f)
	for j = 1, #kids do
		local k = kids[j]
		local fk = fields[k]
		local kp = NameOf(k) or (path and (fk and (path .. "." .. fk) or (path .. "[" .. j .. "]")))
		Walk(k, f, j, depth + 1, out, fk, kp)
	end
end

-- T:Adapter(name, fn, opts): a panel's adapter. fn(node, frame) may set node.label (what it calls the thing; node.text
-- stays what the screen shows), node.data (game ids and raw values) and node.clicks, and answers "row" (the node is one
-- line of a list: its children fold into it), "empty" (an empty slot: counted, listed only when asked) or nil.
-- Adapters are asked in the order they were added, the first that answers wins; opts.before = another adapter's name
-- puts this one just before it. Adding a name again replaces it (in its place, unless `before` moves it)
function T:Adapter(name, fn, opts)
	local list, entry = self.adapters, { name = name, fn = fn }
	local before = type(opts) == "table" and opts.before or nil
	for i, a in ipairs(list) do
		if a.name == name then
			if not before then
				list[i] = entry
				return
			end
			table.remove(list, i)
			break
		end
	end
	if before then
		for i, a in ipairs(list) do
			if a.name == before then
				table.insert(list, i, entry)
				return
			end
		end
	end
	list[#list + 1] = entry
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
				if what == "row" then n.row, n.role = true, "row" elseif what == "empty" then n.empty, n.role = true, "row" end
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
	return n.type .. "|" .. (n.text or "") .. "|" .. (n.label or "") .. "|" .. tostring(n.checked)
		.. (n.selected and "|S" or "") .. (n.blocked and "|B" or "") .. (n.disabled and "|D|" or "|")
		.. (n.x and (n.x .. "," .. n.y .. "," .. n.w .. "," .. n.h) or "?")
end

-- one root read now, compared with nothing: { root, name, nodes }. What is read on demand goes through here, so asking
-- never takes a change away from the watching (T:Read keeps that comparison)
local function Gather(root)
	physW, physH = GetPhysicalScreenSize()
	local nodes = {}
	local parent = root:GetParent()
	local field = parent and FieldMap(parent)[root]
	Walk(root, parent, parent and IndexOf(root, parent) or 0, 0, nodes, field, T:Path(root))
	Enrich(nodes)
	Occlude(nodes)
	return { root = root, name = T:Name(root), nodes = nodes }
end

local prev = {}                              -- root id -> { node id -> its signature } of the last read

-- T:Read(root): one root now: { root, name, nodes, ms, first, added, changed, removed } (added and changed are node
-- lists, against the read before; first: there was none). The watching's reader: each call moves the comparison on
function T:Read(root)
	local t0 = debugprofilestop and debugprofilestop() or 0
	local v = Gather(root)
	local nodes = v.nodes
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
	v.first, v.added, v.changed, v.removed, v.gone = was == nil, added, changed, removed, gone
	v.ms = (debugprofilestop and debugprofilestop() or 0) - t0
	return v
end

function T:Forget(root) prev[IdOf(root)] = nil end

------------------------------------------------------------------------------------------------------------------------
-- windows

-- a container: a direct child of UIParent that takes no mouse and is as large as the screen (or has no size), there
-- only to hold windows
local function IsContainer(c)
	if c:GetParent() ~= UIParent or Yes(c:IsMouseEnabled()) then return false end
	local ok, _, _, w, h = pcall(c.GetRect, c)
	if not ok or isS(w) or isS(h) or not w then return false end
	local W, H = UIParent:GetWidth(), UIParent:GetHeight()
	return ((w >= W * 0.95 and h >= H * 0.95) or w <= 2 or h <= 2) and select("#", c:GetChildren()) > 0
end

-- large enough, and takes the mouse or holds a few things: a panel, not a hint or a floating text
local function WindowLike(c)
	local ok, _, _, w, h = pcall(c.GetRect, c)
	if not ok or isS(w) or isS(h) or not w or w < 60 or h < 60 then return false end
	return (Yes(c:IsMouseEnabled()) or select("#", c:GetChildren()) >= 4) and true or false
end

-- a window by the game's own account: a panel it lays out or closes with Escape, a bag, one with a close button, or
-- one an extension registered (T:Window, State.lua)
local function Registered(c)
	local name = NameOf(c)
	if not name then return false end
	if UIPanelWindows and UIPanelWindows[name] then return true end
	if T.registry and T.registry[name] then return true end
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

-- the watcher's state, for the debugging panels (Dom.lua, Debugger.lua). marks: root -> the seq after which it last opened or changed (guide.tree's
-- since). on: while a run of the machine guide.watch is in its state watching (below)
local W = { on = false, wins = {}, tops = {}, views = {}, acc = {}, ops = 0, subs = {}, pending = {}, marks = {} }
T.watch = W
do                                                 -- a hot reload: who wanted the watching still does (T:Refresh)
	local prev = ns and ns.guideWatch
	if prev then
		prev.dead = true                           -- (the file before does nothing more: its handlers stay registered)
		W.holders, W.ears, W.lease, W.heard, W.kept, W.ops = prev.holders, prev.ears, prev.lease, prev.heard, prev.kept,
			prev.ops or 0
	end
	if ns then ns.guideWatch = W end
end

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

-- what State.lua knows of a window (T.WindowInfo): { interaction?, area?, esc, tabs? } or nil
local function InfoOf(c)
	if type(T.WindowInfo) ~= "function" then return end
	local ok, info = pcall(T.WindowInfo, c)
	if ok and type(info) == "table" then return info end
end

-- T:Panel(name, fn(frame) -> table or nil): how a window (by its global name) is set now, asked of the game when it
-- is read: what it searches for, the category it shows, its filters (the auction house's). Not a node: what a panel
-- keeps beside its controls, which an agent needs before it can tell the player how to set it back. Plain values
-- (numbers, strings, booleans, lists of them); it reads, it changes nothing
T.panels = T.panels or {}
function T:Panel(name, fn) self.panels[name] = fn end

local function Plainly(v, depth)
	local tv = type(v)
	if v == nil or isS(v) then return end
	if tv == "number" or tv == "string" or tv == "boolean" then return v end
	if tv ~= "table" or depth > 3 or v.GetObjectType then return end
	local out = {}
	for k, x in pairs(v) do
		if (type(k) == "string" or type(k) == "number") and not isS(k) then out[k] = Plainly(x, depth + 1) end
	end
	return out
end

local function PanelOf(c)
	local name = NameOf(c)
	local fn = name and T.panels[name]
	if not fn then return end
	local ok, st = pcall(fn, c)
	if ok and type(st) == "table" then return Plainly(st, 1) end
end
-- T.PanelState(frame): a window's own choice as its T:Panel reads it now (nil: none told); State.lua keeps it in the
-- windows slot
T.PanelState = PanelOf

------------------------------------------------------------------------------------------------------------------------
-- as data for an agent

-- a node's data as told: an empty slot's says so (data.empty = true)
local function DataOf(n)
	if not n.empty then return n.data end
	local d = {}
	for k, v in pairs(n.data or {}) do d[k] = v end
	d.empty = true
	return d
end

-- one node as plain data: { ref, path?, type, role?, key, text?, label?, rect?, checked?, selected?, disabled?, blocked?,
-- secret?, offscreen?, data? }
local function Export(n)
	local e = { ref = "ui:" .. n.id, path = n.path, type = n.type, role = n.role, key = n.key, text = n.text,
		label = n.label, checked = n.checked, selected = n.selected, disabled = n.disabled, blocked = n.blocked,
		secret = n.secret, offscreen = n.off, data = DataOf(n) }
	if n.x then e.rect = { n.x, n.y, n.w, n.h } end
	return e
end
T.Export = Export

-- whether a node is worth telling by default: a control (not an unnamed, textless one), a row, or a text of its own.
-- inc: what guide.tree's include adds (empty slots, nodes off the screen)
local function Telling(n, inc)
	if n.inRow then return false end
	if n.empty then return inc and inc.empty or false end
	if n.off and not (inc and inc.offscreen) then return false end
	if n.row then return true end
	local said = n.text ~= nil or n.label ~= nil
	if n.role then return said or n.role == "edit" or n.key:sub(1, 1) ~= "#" end
	return said
end
T.Telling = Telling

-- a list of names as a set (guide.tree's fields and include take lists)
local function Set(list)
	if type(list) == "string" then return { [list] = true } end
	if type(list) ~= "table" then return end
	local s = {}
	for k, v in pairs(list) do
		if type(v) == "string" then s[v] = true elseif v == true and type(k) == "string" then s[k] = true end
	end
	return s
end

-- a view as data. o: { full, limit, brief, fields (a set), depth, inc (a set) }
local function ExportView(v, o)
	local nodes, rows, empty, more = {}, 0, 0, 0
	for _, n in ipairs(v.nodes) do
		if n.empty then empty = empty + 1 end
		if n.row then rows = rows + 1 end
		if not o.brief and (not o.depth or n.depth <= o.depth) and (o.full or Telling(n, o.inc)) then
			if #nodes < o.limit then
				local e = Export(n)
				if o.fields then
					local kept = { ref = e.ref }
					for k in pairs(o.fields) do kept[k] = e[k] end
					e = kept
				end
				nodes[#nodes + 1] = e
			else
				more = more + 1
			end
		end
	end
	local x, y, w, h = RectOf(v.root)
	local out = { name = v.name, ref = "ui:" .. IdOf(v.root), rect = x and { x, y, w, h } or nil, count = #v.nodes,
		rows = rows, empty = empty > 0 and empty or nil, more = more > 0 and more or nil }
	if not o.brief then out.nodes = nodes end
	out.state = PanelOf(v.root)
	local info = InfoOf(v.root)
	if info then
		for k, val in pairs(info) do
			if out[k] == nil then out[k] = val end
		end
	end
	return out
end

-- T:Interact(): what in the world the game marks for interacting now (the icon over an NPC the character faces, a
-- mailbox drawn brighter), or nil: { name?, kind ("npc" / "object" / "player" / "pet"), id? (the NPC's or the
-- object's), cursor? (the icon, by the game's name of it: Pickup is a merchant's or an innkeeper's money bag, Buy an
-- auctioneer's, Speak, Quest, Mail), ready? (true: the icon is lit, the character is near enough to interact; false: it is grey,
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

-- a state slot of State.lua (T:Soft, T:Interaction), false when there is none or it cannot be asked
local function Slot(m)
	if type(T[m]) ~= "function" then return false end
	local ok, v = pcall(T[m], T)
	if ok and v ~= nil then return v end
	return false
end

-- T:Snapshot{ window?, full?, limit?, hud?, brief?, fields?, depth?, include?, since? }: the open windows now as plain
-- data: { v, seq, screen = { w, h, unit }, soft, interaction, interact?, menu?, windows = { { name, ref, rect, count, rows,
-- empty?, more?, nodes, ...T.WindowInfo } }, hud? = { the same, one per pinned frame showing } }
-- window: only the one of that name (a pinned frame's too); full: every node, not only the telling ones; limit: nodes
-- per window (80, to 400); hud = false: leave the HUD out; brief: windows without nodes; fields: a node keeps only
-- these (and ref); depth: nodes that deep at most (the window is 0); include: "empty" lists empty slots, "offscreen"
-- what lies outside the screen; since (while watching): only the windows opened or changed after that seq (and
-- watching says whether it was used: false, not watching, every window)
function T:Snapshot(o)
	o = o or {}
	local opt = { full = o.full, brief = o.brief, limit = max(1, min(tonumber(o.limit) or 80, 400)), fields = Set(o.fields),
		depth = tonumber(o.depth), inc = Set(o.include) }
	local since = W.on and tonumber(o.since) or nil
	if since and since > (T.seq or 0) then since = nil end     -- a seq of another UI session (a reload): every window
	local function fresh(c)
		if not since then return true end
		local m = W.marks[c]
		return m ~= nil and m > since
	end
	local pw, ph = GetPhysicalScreenSize()
	local out = { v = T.VERSION, seq = T.seq or 0, epoch = T.epoch, screen = { w = pw, h = ph, unit = ph / 768 * UIParent:GetEffectiveScale() },
		soft = Slot("Soft"), interaction = Slot("Interaction"), player = Slot("Player"), windows = {} }
	local menu = T:Menu()
	if o.since ~= nil then out.watching = since ~= nil end
	if not o.window then out.interact = T:Interact() end
	if menu and (not o.window or o.window == "menu") and fresh(menu) then
		out.menu = ExportView(Gather(menu), opt)
		out.menu.name = "menu"                    -- (the frame has no name of its own: the window guide.find calls it)
	end
	local wins = T:Windows()
	for i = #wins, 1, -1 do                    -- the newest first
		local c = wins[i]
		if c ~= menu and (not o.window or T:Name(c) == o.window) and fresh(c) then
			out.windows[#out.windows + 1] = ExportView(Gather(c), opt)
		end
	end
	if o.hud ~= false then
		for _, c in ipairs(T:Pinned()) do
			if (not o.window or T:Name(c) == o.window) and fresh(c) then
				out.hud = out.hud or {}
				out.hud[#out.hud + 1] = ExportView(Gather(c), opt)
			end
		end
	end
	return out
end

-- whether frame a lies inside frame f (f itself is not)
local function Within(a, f)
	local p = a:GetParent()
	for _ = 1, 60 do
		if not p then return false end
		if p == f then return true end
		if p:IsForbidden() then return false end
		p = p:GetParent()
	end
	return false
end

-- whether every field of want equals the one of data
local function DataHas(data, want)
	if type(data) ~= "table" then return false end
	for k, v in pairs(want) do
		if data[k] ~= v then return false end
	end
	return true
end

-- T:Find{ text?, role?, type?, path?, data?, interaction?, window? }: the nodes now whose text or label holds `text`
-- (no case), of that role and type, inside the frame at `path` (not that frame), whose data has those fields equal, in a
-- window of that interaction (T.WindowInfo), in that window; at most 20, each as Export gives it plus `window`; an
-- exact text comes first. An empty slot is found only by its data
function T:Find(q)
	q = q or {}
	local want = type(q.text) == "string" and q.text:lower() or nil
	local data = type(q.data) == "table" and q.data or nil
	local under
	if q.path then
		under = T:Resolve(q.path)
		if not under then return {} end
	end
	if not (want or q.role or q.type or under or data or q.interaction) then return {} end
	local exact, rest = {}, {}
	local roots = T:Pinned()                   -- searched last: the menu and the windows, newest first, come before
	for _, c in ipairs(T:Windows()) do roots[#roots + 1] = c end
	local menu = T:Menu()
	if menu then roots[#roots + 1] = menu end
	for i = #roots, 1, -1 do
		local c = roots[i]
		local name = c == menu and "menu" or T:Name(c)
		local info = q.interaction and InfoOf(c)
		if (not q.window or name == q.window) and (not q.interaction or (info and info.interaction == q.interaction))
			and (not under or c == under or Within(under, c) or Within(c, under)) then
			for _, n in ipairs(Gather(c).nodes) do
				local text, label = n.text and n.text:lower(), n.label and n.label:lower()
				if not n.inRow and not n.off and (not n.empty or data) and (not q.role or n.role == q.role)
					and (not q.type or n.type == q.type)
					and (not want or (text and text:find(want, 1, true)) or (label and label:find(want, 1, true)))
					and (not under or Within(n.frame, under))
					and (not data or DataHas(DataOf(n), data)) then
					local e = Export(n)
					e.window = name
					if want and (text == want or label == want) then exact[#exact + 1] = e else rest[#rest + 1] = e end
				end
			end
		end
	end
	for _, e in ipairs(rest) do exact[#exact + 1] = e end
	for i = #exact, 21, -1 do exact[i] = nil end
	return exact
end

------------------------------------------------------------------------------------------------------------------------
-- one node's facts, and what a pixel falls on

-- the part two rectangles { x, y, w, h } share, or nil
local function Inter(a, b)
	local x, y = max(a[1], b[1]), max(a[2], b[2])
	local w, h = min(a[1] + a[3], b[1] + b[3]) - x, min(a[2] + a[4], b[2] + b[4]) - y
	if w <= 0 or h <= 0 then return end
	return { x, y, w, h }
end

-- whether a frame cuts off what is drawn of its children outside it: a scroll frame always does, others when set to
local function Clips(f)
	if f:GetObjectType() == "ScrollFrame" then return true end
	return Yes(Ask(f, "DoesClipChildren"))
end

-- where a frame takes the mouse, in pixels: its place less its hit insets
local function HitRect(f, x, y, w, h)
	local l, r, t, b = Ask(f, "GetHitRectInsets")
	if type(l) ~= "number" or isS(l) or isS(r) or isS(t) or isS(b) then return { x, y, w, h } end
	local s = f:GetEffectiveScale() * physH / 768
	return { x + l * s, y + t * s, w - (l + (r or 0)) * s, h - (t + (b or 0)) * s }
end

-- every frame on the screen that takes the mouse, with the part of it the mouse can reach (cut by the screen and the
-- frames that clip it) and its z; read once per question. The roots: UIParent's frames (a frame outside the windows
-- still takes a click), the open menu and `extra`
local function Targets(ctx, extra)
	if ctx.targets then return ctx.targets end
	local out, budget, seen = {}, MAX_TARGETS, {}
	local function walk(f, clip)
		if budget <= 0 or f:IsForbidden() or skip[f] or not Yes(f:IsShown()) then return end
		budget = budget - 1
		local x, y, w, h = RectOf(f)
		local inner = clip
		if x then
			if Yes(f:IsMouseEnabled()) then
				local r = Inter(clip, HitRect(f, x, y, w, h))
				if r then out[#out + 1] = { f = f, r = r, z = ZOf(f), o = #out + 1 } end
			end
			if Clips(f) then inner = Inter(clip, { x, y, w, h }) end
		end
		if not inner or f:GetObjectType() == "ScrollingMessageFrame" then return end
		local kids = { f:GetChildren() }
		for i = 1, #kids do walk(kids[i], inner) end
	end
	local screen = { 0, 0, physW, physH }
	local roots = Tops()
	roots[#roots + 1] = T:Menu()
	roots[#roots + 1] = extra
	for _, c in ipairs(roots) do
		if not seen[c] then
			seen[c] = true
			walk(c, screen)
		end
	end
	ctx.targets = out
	return out
end

-- the frame that takes a click at pixel (x, y): of those that take the mouse there, the one drawn on top (the greater
-- z; at the same z the one read later, a child over its parent)
local function Top(targets, x, y)
	local best
	for _, c in ipairs(targets) do
		local r = c.r
		if x >= r[1] and x < r[1] + r[3] and y >= r[2] and y < r[2] + r[4]
			and (not best or c.z > best.z or (c.z == best.z and c.o > best.o)) then
			best = c
		end
	end
	return best and best.f
end

-- the points of a rectangle tried for a click, as fractions of it: the middle first, then outward
local FRACS = {}
for _, fx in ipairs({ 0.5, 0.25, 0.75, 0.1, 0.9 }) do
	for _, fy in ipairs({ 0.5, 0.25, 0.75, 0.1, 0.9 }) do FRACS[#FRACS + 1] = { fx, fy } end
end
table.sort(FRACS, function(a, b)
	local da, db = abs(a[1] - 0.5) + abs(a[2] - 0.5), abs(b[1] - 0.5) + abs(b[2] - 0.5)
	if da ~= db then return da < db end
	if a[2] ~= b[2] then return a[2] < b[2] end
	return a[1] < b[1]
end)

local function Pixel(r, fx, fy)
	local x = min(max(floor(r[1] + r[3] * fx), ceil(r[1])), ceil(r[1] + r[3]) - 1)
	local y = min(max(floor(r[2] + r[4] * fy), ceil(r[2])), ceil(r[2] + r[4]) - 1)
	return x, y
end

-- the frames inside f (a set), to tell quickly whether a click lands in it
local function Inside(f)
	local set, n = {}, 0
	local function walk(p)
		local kids = { p:GetChildren() }
		for i = 1, #kids do
			local k = kids[i]
			if n < MAX_TARGETS and not set[k] then
				set[k], n = true, n + 1
				if not k:IsForbidden() then walk(k) end
			end
		end
	end
	walk(f)
	return set
end

-- a point where a click lands on f or something inside it: tried in the visible part of f (when it takes the mouse) and
-- of what takes the mouse inside it, the middle first. hit ({ x, y }) or nil; blocked: the first point tried was
-- covered (what lies over the middle), or every one was
local function Hit(f, ctx)
	local targets = Targets(ctx, T:Root(f))
	local inside = Inside(f)
	local areas = {}
	for _, c in ipairs(targets) do
		if c.f == f then table.insert(areas, 1, c.r) elseif inside[c.f] then areas[#areas + 1] = c.r end
	end
	if #areas == 0 then return end                     -- nothing of it takes the mouse: a click goes through
	local tries = 0
	for _, r in ipairs(areas) do
		for _, p in ipairs(FRACS) do
			local x, y = Pixel(r, p[1], p[2])
			local top = Top(targets, x, y)
			if top == f or (top and inside[top]) then return { x, y }, tries > 0 end
			tries = tries + 1
			if tries >= MAX_TRIES then return nil, true end
		end
	end
	return nil, true
end

-- the part of f that can be seen: its place cut by the frames above it that clip (a scroll frame) and by the screen
local function ClipOf(f, x, y, w, h)
	local r = Inter({ x, y, w, h }, { 0, 0, physW, physH })
	local p = f:GetParent()
	for _ = 1, 60 do
		if not r or not p or p:IsForbidden() then break end
		if Clips(p) then
			local px, py, pw, ph = RectOf(p)
			if px then r = Inter(r, { px, py, pw, ph }) end
		end
		p = p:GetParent()
	end
	return r
end

-- a frame as a node: the one its window's read gives (with what the adapters put on it, a row's text, what lies over
-- it), or, for a frame no window shows, one of its own
local function NodeOf(f, ctx)
	if Yes(Ask(f, "IsVisible")) and not skip[f] then
		local root = T:Root(f)
		if root then
			local map = ctx.reads[root]
			if not map then
				map = {}
				for _, n in ipairs(Gather(root).nodes) do map[n.frame] = n end
				ctx.reads[root] = map
			end
			if map[f] then return map[f] end
		end
	end
	physW, physH = GetPhysicalScreenSize()
	local parent = f:GetParent()
	local n = Base(f, parent, parent and IndexOf(f, parent) or 0, 0, parent and FieldMap(parent)[f], T:Path(f))
	Enrich({ n })
	return n
end

local function Facts(f, ctx, depth)
	local n = NodeOf(f, ctx)
	local e = Export(n)
	local hidden = false                       -- a fact the game keeps secret: left out, the node is `secret`
	local function B(v)
		if v == nil then return end
		if isS(v) then
			hidden = true
			return
		end
		return v and true or false
	end
	local function N(v)
		if isS(v) then
			hidden = true
			return
		end
		if type(v) == "number" then return v end
	end
	e.name = NameOf(f)
	local parent = f:GetParent()
	if parent then e.parent = T:Path(parent) end
	e.children = select("#", f:GetChildren())
	e.shown, e.visible = B(Ask(f, "IsShown")), B(Ask(f, "IsVisible"))
	e.z = n.z
	local scale = N(Ask(f, "GetEffectiveScale"))
	if scale then e.scale = floor(scale * 1000 + 0.5) / 1000 end
	e.blocked = nil
	if n.x then
		local clip = e.visible and ClipOf(f, n.x, n.y, n.w, n.h)
		e.clip = clip or false
		if clip then
			local hit, blocked = Hit(f, ctx)
			e.hit, e.blocked = hit, blocked or nil
		end
	end
	e.mouse = { enabled = B(Ask(f, "IsMouseEnabled")), click = B(Ask(f, "IsMouseClickEnabled")),
		wheel = B(Ask(f, "IsMouseWheelEnabled")) }
	e.protected = B(Ask(f, "IsProtected"))
	local scripts = {}
	for _, s in ipairs(SCRIPTS) do
		local fn = Ask(f, "GetScript", s)
		if fn ~= nil and not isS(fn) then scripts[#scripts + 1] = s end
	end
	e.scripts = scripts
	local keys = clicks[f] or n.clicks
	if type(keys) == "table" then
		local list = {}
		for i, k in ipairs(keys) do list[i] = k end
		e.clicks = list
	end
	if n.type == "EditBox" then
		local password = B(Ask(f, "IsPassword")) or false
		local ed = { focus = B(Ask(f, "HasFocus")) or false, max = N(Ask(f, "GetMaxLetters")),
			numeric = B(Ask(f, "IsNumeric")) or false, multiline = B(Ask(f, "IsMultiLine")) or false, password = password }
		if not password then
			local t = Ask(f, "GetText")
			if isS(t) then hidden = true elseif type(t) == "string" then ed.value = t end
		end
		e.edit = ed
	elseif n.type == "Slider" then
		local lo, hi = Ask(f, "GetMinMaxValues")
		e.slider = { value = N(Ask(f, "GetValue")), min = N(lo), max = N(hi), step = N(Ask(f, "GetValueStep")) }
	elseif n.type == "ScrollFrame" then
		e.scroll = { offset = N(Ask(f, "GetVerticalScroll")), range = N(Ask(f, "GetVerticalScrollRange")) }
	end
	local tip = f.tooltipText
	if isS(tip) then
		hidden = true
	elseif type(tip) == "string" and tip ~= "" then
		e.tip = Clean(tip)
	end
	if hidden then e.secret = true end
	if depth > 0 then
		local kids, list = { f:GetChildren() }, {}
		for i = 1, #kids do
			local k = kids[i]
			if ctx.kids < MAX_KIDS and not k:IsForbidden() and not skip[k] and k:GetObjectType() ~= "ScrollingMessageFrame" then
				ctx.kids = ctx.kids + 1
				list[#list + 1] = Facts(k, ctx, depth - 1)
			end
		end
		e.kids = list
	end
	return e
end

local function Context()
	physW, physH = GetPhysicalScreenSize()
	return { reads = {}, kids = 0 }
end

-- T:Node(target, { depth? }): every fact of one frame (target: a path, "ui:<id>", a global name or the frame). Its
-- node as guide.tree gives it, and name?, parent? (a path), children (how many), shown, visible, z, scale, clip? (the
-- part that can be seen, false: none), hit? ([x, y]: a click there lands on it or inside it), blocked? (its middle is
-- covered), mouse { enabled, click, wheel }, protected, scripts, clicks?, edit?, slider?, scroll?, tip?; depth 0-3:
-- its children's facts in `kids`. nil and why when there is no such frame
function T:Node(target, o)
	local f = T:Resolve(target)
	if not f then return nil, "no frame" end
	if f:IsForbidden() then return nil, "forbidden" end
	local depth = max(0, min(floor(tonumber(type(o) == "table" and o.depth or 0) or 0), 3))
	return Facts(f, Context(), depth)
end

-- T:At(x, y): what a click at that pixel of the game window lands on, if it is in a window, the menu or the HUD:
-- { node (as T:Node gives it), window (its name, "menu") }; false when it lands elsewhere or on nothing
function T:At(x, y)
	x, y = tonumber(x), tonumber(y)
	if not x or not y then return false end
	local ctx = Context()
	local f = Top(Targets(ctx), x, y)
	if not f then return false end
	local menu, name = T:Menu(), nil
	if menu and (f == menu or Within(f, menu)) then
		name = "menu"
	else
		local root = T:Root(f)
		if not root then return false end
		if IsPinned(root) then
			name = T:Name(root)
		else
			for _, c in ipairs(T:Windows()) do
				if c == root then name = T:Name(root) end
			end
		end
	end
	if not name then return false end
	return { node = Facts(f, ctx, 0), window = name }
end

-- the mouse buttons a button registers for, heard from now on (the game cannot be asked). The buttons' method table is
-- shared by every button, so one hook hears them all; a check button may have a table of its own. Every button the UI
-- makes passes here: the lists are shared (one per set of keys, read only: Facts copies them), and the hook runs
-- protected, so nothing of ours can break Blizzard's call
do
	local lists, EMPTY = {}, {}
	local function List(a, b, n)
		if n > 2 then return nil end                  -- more than two keys: made below
		local byA = lists[a]
		if not byA then
			byA = {}
			lists[a] = byA
		end
		local kb = n == 2 and b or false
		local l = byA[kb]
		if not l then
			l = n == 2 and { a, b } or { a }
			byA[kb] = l
		end
		return l
	end
	local function Heard(f, ...)
		local n = select("#", ...)
		local a, b = ...
		for i = 1, n do
			local k = select(i, ...)
			if type(k) ~= "string" or isS(k) then n = -1 break end
		end
		if n == 0 then
			clicks[f] = EMPTY
		elseif n > 0 then
			clicks[f] = List(a, b, n) or { ... }
		else                                           -- an odd or secret key among them: the plain ones
			local keys = {}
			for i = 1, select("#", ...) do
				local k = select(i, ...)
				if type(k) == "string" and not isS(k) then keys[#keys + 1] = k end
			end
			clicks[f] = keys
		end
	end
	local seen = {}
	for _, kind in ipairs({ "Button", "CheckButton" }) do
		local ok, b = pcall(CreateFrame, kind)
		local mt = ok and b and getmetatable(b)
		local methods = mt and mt.__index
		if type(methods) == "table" and not seen[methods] and type(methods.RegisterForClicks) == "function"
			and hooksecurefunc then
			seen[methods] = true
			hooksecurefunc(methods, "RegisterForClicks", function(f, ...) pcall(Heard, f, ...) end)
		end
		if ok and b and b.Hide then b:Hide() end
	end
end

------------------------------------------------------------------------------------------------------------------------
-- watching

-- a subscriber's error is reported, not swallowed: the handler runs where it failed, so the game's keeps the stack.
-- (xpcall takes no arguments in Lua 5.1: the call's are handed over in upvalues, read before anything else runs)
local function Report(err)
	local h = geterrorhandler and geterrorhandler()
	if h then h(err) end
	return err
end
local callFn, callKind, callInfo
local function Call()
	local fn, kind, info = callFn, callKind, callInfo
	return fn(kind, info)
end

local function Tell(kind, info)
	for _, fn in ipairs(W.subs) do
		callFn, callKind, callInfo = fn, kind, info
		xpcall(Call, Report)
	end
	callFn, callKind, callInfo = nil, nil, nil
end

-- T:Subscribe(fn): fn(kind, info) while watching: "open" / "close" { window, name }, "menu" { open },
-- "change" { window, name, view } (a root read anew and different), "op" { n, clicked } (a mouse press began one),
-- "interact" (what T:Interact gives, {} when nothing is marked any more). New code hears T:On (Changes.lua)
function T:Subscribe(fn) W.subs[#W.subs + 1] = fn end

local function Emit(kind, name, counts)
	if Kit.Wants and not Kit:Wants("guide.ui") then return end      -- nobody hears it: not even made
	guide:Emit("ui", { kind = kind, window = name, op = W.ops, added = counts and counts[1] or nil,
		removed = counts and counts[2] or nil, changed = counts and counts[3] or nil })
end

-- a root opened or changed now: guide.tree's since gives it to whoever read before this. No seq may have come yet
-- (a window the game did not register opens without one), so it counts as after the last one
local function Mark(c) W.marks[c] = (T.seq or 0) + 1 end

-- what the game marks for interacting changed (W.near: the last one seen). it: the state tree's ui.soft (State.lua's
-- probe reads T:Interact; Changes.lua hands each change of it on), false for none; nil: the cell read here
local function Near(quiet, it)
	if it == nil then it = T:Soft() end
	if it == false then it = nil end
	local sig = it and ((it.name or "?") .. "|" .. (it.id or "") .. "|" .. (it.cursor or "") .. "|" .. tostring(it.ready)) or ""
	if sig == W.nearSig then return end
	W.nearSig, W.near = sig, it
	if quiet or not W.on then return end
	Tell("interact", it or {})
	if Kit.Wants and not Kit:Wants("guide.ui") then return end
	guide:Emit("ui", { kind = "interact", op = W.ops, name = it and it.name or nil, id = it and it.id or nil,
		cursor = it and it.cursor or nil, ready = it and it.ready })
end

-- one root read; a change goes into this operation's account of the root, to the subscribers, and (gathered for half a
-- second) to the agent and the numbered stream
local function Track(root, quiet)
	local v = T:Read(root)
	local same = not v.first and #v.added == 0 and #v.changed == 0 and v.removed == 0
	if same and quiet and W.views[root] then return W.views[root] end
	W.views[root] = v
	if not v.first and not same then
		Mark(root)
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
	local was = false
	for i = #W.wins, 1, -1 do
		if W.wins[i] == c then
			table.remove(W.wins, i)
			was = true
		end
	end
	W.wins[#W.wins + 1] = c
	if not was then Mark(c) end                 -- a window now (a panel clicked): new to whoever read before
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
			W.views[c], W.acc[c], W.pending[c], W.marks[c] = nil, nil, nil, nil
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
			Mark(c)
			if not IsPinned(c) then W.panel, W.openedOp = c, W.ops end   -- the window an operation opened stays current
			Track(c)
			Tell("open", { window = c, name = T:Name(c) })
			Emit("open", T:Name(c))
		end
	end
	local m = T:Menu()
	if m ~= W.menu then
		if W.menu then W.marks[W.menu] = nil end
		W.menu = m
		if m then
			T:Forget(m)
			Mark(m)
		end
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

-- The watching is the machine guide.watch (Core/State/Machine.lua): one run is one stretch of watching, from the moment
-- somebody wants it (T:Refresh: the option `watch`, a holder, an agent's lease; the run's by says which) to the moment
-- nobody does (it ends done, its detail why: option, released, lease, stop, unwanted). No args and no confirm: it has no
-- start capability, the player's and the agent's wants start it. Its states:
--   watching      entered as the run begins: the windows open now are read, the hover is read (State.lua's
--                 T.Watching). Every `poll` seconds (the option, 0.2 to 2) its event tick: the known windows, the HUD
--                 and the menu read again, a root's changes told half a second after the first (guide.ui, and the note
--                 ui.nodes: State.lua's p:Notes, poked here). Its activity ends an agent's lease on time
--     .idle       nothing more
--     .look       a mouse press or release (the events down / up, GLOBAL_MOUSE_DOWN / UP posts them with the root
--                 clicked): 0.05 s later (look) the roots pressed and released are read; 0.6 s after a release (settle)
--                 its root once more, then idle. Another press or release enters it again: its timers start again
-- (the tick is the parent state's: a player who clicks on and on does not hold it up). renew: a holder came or went, the
-- lease moved. Published: pub.holders (who wants it: "option", each holder's name, "lease"), pub.lease (when the lease
-- runs out, GetTime's seconds). The presses are counted in W.ops only (no write of the tree per click). Its timers are
-- the core's clock: a loading screen stops them; the guide off ends the run (cancelled, detail extension); a hot reload
-- defines the machine anew (the run ends cancelled, reason replaced) and starts one again as things are (State.lua's
-- end). W.on: a run is in watching (the panels and Changes.lua read it)
local Watch                                       -- the machine (Define)
local FINAL = { done = true, failed = true, cancelled = true }
local LEASE_MOVED = { "sm.guide.watch.pub.lease", changed = true }   -- (what wakes the activity: renew wrote the lease)

local function Poll() return max(0.2, min(tonumber(guide:Get("poll")) or 0.3, 2)) end

-- who wants the watching now, as pub.holders says it ("option", the holders by name, "lease"), or nil: nobody
local function Wanted()
	if W.dead or not guide.active then return nil end
	local who, names = {}, {}
	if guide:Get("watch") then who[1] = "option" end
	for k in pairs(W.holders or {}) do names[#names + 1] = tostring(k) end
	table.sort(names)
	for _, n in ipairs(names) do who[#who + 1] = n end
	if W.lease and GetTime() <= W.lease then who[#who + 1] = "lease" end
	if #who == 0 then return nil end
	return who
end

local function Holders(m)
	m:Publish("holders", Wanted())
	m:Publish("lease", W.lease)
end

-- the run begins: what is open now is read (no change told), the hover is read from now on
local function Begin(m)
	W.on, W.wins, W.tops, W.views, W.acc, W.pending, W.panel, W.menu = true, {}, {}, {}, {}, {}, nil, nil
	W.marks, W.nearSig = {}, nil
	Near(true)
	Scan2(true)
	for _, c in ipairs(T:Pinned()) do
		Track(c, true)
		Mark(c)
	end
	if T.Watching then T.Watching(true) end          -- State.lua: the hover slot is read only now
	Holders(m)
end

-- the run ends, however it does
local function End()
	if not W.on then return end
	W.on = false
	if T.Watching then T.Watching(false) end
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
	for root, p in pairs(W.pending) do           -- a root's changes go out half a second after the first
		if now - p.at >= 0.5 then
			W.pending[root] = nil
			Emit("change", p.name, p)
			-- the note ui.nodes (the probe runs while the stream records, which it does while this watches); the
			-- stream's item it made (Changes.lua) is the root's mark
			local ui, seq = T.ui, T.seq
			if ui and ui:Poke("nodes", "tick", { window = p.name, added = p[1], removed = p[2], changed = p[3] })
				and T.seq ~= seq then
				W.marks[root] = T.seq
			end
		end
	end
end

-- a press or a release: its root is read when look comes (quiet: a press's, told only when it changed)
local function Queue(m, ev, quiet)
	local d = m.data
	d.roots, d.quiet = d.roots or {}, d.quiet or {}
	local n = (d.n or 0) + 1
	d.n, d.roots[n], d.quiet[n] = n, ev.data or false, quiet
end

local function Press(m, ev) Queue(m, ev, true) end

local function Release(m, ev)
	Queue(m, ev, false)
	m.data.settle, m.data.root = true, ev.data or false
end

local function Look(m)
	local d = m.data
	for i = 1, d.n or 0 do
		local root, quiet = d.roots[i], d.quiet[i]
		d.roots[i], d.quiet[i] = nil, nil
		Pass(root or nil, quiet)
	end
	d.n = 0
end

local function Settle(m)
	local d = m.data
	if not d.settle then return end              -- (entered by a press: nothing more to read)
	d.settle = nil
	Pass(d.root or nil, true)
end

-- the activity: an agent's lease ends when it runs out, not at the next tick. It waits for the lease to run out or to
-- move (renew writes pub.lease); once out, T:Refresh says whether anybody else still wants the watching
local function Leasing(m)
	while true do
		local lease = W.lease
		if lease and GetTime() >= lease - 0.001 then
			W.lease, lease = nil, nil
			T:Refresh(nil, "lease")
		end
		m:WaitFor(LEASE_MOVED, lease and max(0, lease - GetTime()) or nil)
	end
end

-- the machine, with the tick the option `poll` gives (defined anew when it changes: T:Refresh)
local function Define(poll)
	W.poll = poll
	Watch = guide:Machine("watch", {
		title = L"WATCH",
		doc = "the UI guide watching the UI: a run is a stretch of watching (the option watch, a debugging panel, an "
			.. "agent's guide.tree with watch); pub.holders says who wants it, pub.lease when an agent's watch runs out. "
			.. "It ends done when nobody wants it any more (its detail why). Its state is watching.idle, or "
			.. "watching.look for a moment after a mouse press or release",
		initial = "watching",
		states = {
			watching = {
				enter = Begin, exit = End,
				every = { tick = poll },
				activity = Leasing,
				on = {
					tick = function() Tick() end,
					renew = Holders,
					stop = function(m, ev) m:Done(nil, type(ev.data) == "string" and ev.data or nil) end,
					down = { to = "look", action = Press },
					up = { to = "look", action = Release },
				},
				initial = "idle",
				states = {
					idle = {},
					look = { after = { look = 0.05, settle = 0.6 },
						on = { look = Look, settle = { to = "idle", action = Settle } } },
				},
			},
		},
	})
end
Define(Poll())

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
	local st = Watch:Status()
	if st then Watch:Post(st.run, up and "up" or "down", root or false) end
end

-- T:Refresh(by, why): watching goes on or off by who wants it: the option, a holder (T:Hold: a debugging panel), an
-- agent's lease. by: the cause of a run it starts (else the first who wants it); why: the detail of the end of a run
-- nobody wants any more ("unwanted" when not given; "lease" when the lease ran out)
function T:Refresh(by, why)
	if W.dead then return end                    -- (a hot reload: the new file's T has the watching)
	local poll = Poll()
	if poll ~= W.poll then Define(poll) end      -- (a run under way ends, reason replaced: it starts again below)
	local who = Wanted()
	local st = Watch:Status()
	local live = st ~= nil and not FINAL[st.phase]
	if who then
		if live then Watch:Post(st.run, "renew") else Watch:Start(nil, by or who[1]) end
	elseif live then
		if not why and W.lease and GetTime() > W.lease then why = "lease" end
		Watch:Post(st.run, "stop", why or "unwanted")
	end
end

-- T:Hold(who, on, listens): `who` wants the watching while it holds (a debugging panel while it shows); listens: and
-- the guide's events go to the agent meanwhile (T:Heard)
function T:Hold(who, on, listens)
	W.holders, W.ears = W.holders or {}, W.ears or {}
	W.holders[who] = on and true or nil
	W.ears[who] = on and listens and true or nil
	if on and T.Fresh then T.Fresh() end
	self:Refresh(on and tostring(who) or nil, "released")
end

-- T:Lease(seconds): watching for that long from now (an agent that wants guide.ui for a while)
function T:Lease(seconds)
	W.lease = max(W.lease or 0, GetTime() + max(1, min(tonumber(seconds) or 60, 600)))
	self:Refresh("lease")
end

function T:Stop()
	W.holders, W.ears, W.lease = {}, {}, nil
	local st = Watch:Status()
	if st and not FINAL[st.phase] then Watch:Post(st.run, "stop", "stop") end
end

-- The guide's events (guide.change, guide.ui, guide.waited) go to the agent only while somebody outside the game
-- listens: each event out of the game while the link stands by makes 无限工坊 open a session, and nobody may be there
-- to hear it. The change stream keeps every one while it records (Changes.lua: T:Recording).
-- T:Listen(seconds): the read lease, LISTEN seconds when not given; guide.changes, guide.wait and guide.tree with
-- `watch` renew it: the stream records meanwhile, so a program that reads it again finds what came between. T:Heard():
-- whether one outside listens now (the forward of the guide's events): an agent's watch (T:Lease), the option `watch`
-- (the player asked to tell the agent), a holder that listens (the state machines' debugger: the person at it tests the
-- guide, often with an agent beside them); and the read lease, but only with a WoWBridge that cannot say who listens
-- (Kit:Carries false: an older one, or an older core): with one, its Listening says whether 无限工坊 hears guide.change (it subscribed), and a
-- lease that outlived its reader no longer rings the doorbell
local LISTEN = 120
T.LISTEN = LISTEN

function T:Listen(seconds)
	W.heard = max(W.heard or 0, GetTime() + max(1, min(tonumber(seconds) or LISTEN, 600)))
	if T.Fresh then T.Fresh() end
end

-- T:Keep(seconds): the stream records for that long (LISTEN when not given), and nothing goes out for it: guide.state
-- (its seq is where a reader's guide.changes starts). T:Reading(): whether either lease runs
function T:Keep(seconds)
	W.kept = max(W.kept or 0, GetTime() + max(1, min(tonumber(seconds) or LISTEN, 600)))
	if T.Fresh then T.Fresh() end
end

function T:Reading()
	local now = GetTime()
	return (W.heard ~= nil and now <= W.heard) or (W.kept ~= nil and now <= W.kept)
end

function T:Heard()
	local now = GetTime()
	-- (no `W.ears or {}`: asked at every chat line through Kit:Wants, a table each time was 0.75 KB/s at rest, 12-05)
	if (W.lease and now <= W.lease) or (W.ears ~= nil and next(W.ears) ~= nil) then return true end
	if not (Kit.Carries and Kit:Carries()) and W.heard and now <= W.heard then return true end
	return guide.active and guide:Get("watch") == true
end

guide:On("GLOBAL_MOUSE_DOWN", function() OnMouse(false) end)
guide:On("GLOBAL_MOUSE_UP", function() OnMouse(true) end)
guide:On("PLAYER_ENTERING_WORLD", function() T:Refresh() end)
-- each change of the cell ui.soft while watching (Changes.lua hands it on: the probe reads T:Interact once)
function T.Near(it) if W.on then Near(false, it) end end

------------------------------------------------------------------------------------------------------------------------
-- what the agent can do with it, and the player's options

guide:Event("ui", { doc = "while the UI is watched (the option, or guide.tree with `watch`): a window opened or closed "
	.. "(kind open / close, window its name), a menu opened or closed (kind menu, window open / closed), a window "
	.. "changed (kind change, with how many nodes were added, removed, changed; gathered for half a second), what the "
	.. "game marks for interacting changed (kind interact, with its name, id, cursor and ready as guide.tree gives "
	.. "`interact`; none of them: nothing is marked any more); op counts the player's mouse presses. Sent while one "
	.. "listens, as guide.change",
	data = { kind = "string", window = "string", op = "number", added = "number", removed = "number", changed = "number",
		name = "string", id = "number", cursor = "string", ready = "boolean" },
	forward = function() return T:Heard() end, kept = true })

-- guide.tree's answer kept under ns.ANSWER_BYTES (WoWBridge answers one of more than 256 KB with an error): the menu,
-- the windows newest first, then the HUD, while they fit (the first always goes); from the first that does not, they
-- are left out and named in cut (more = true): the caller reads each with window = its name
local function Fit(out)
	local menu, wins, hud = out.menu, out.windows, out.hud
	out.menu, out.windows, out.hud = nil, {}, nil
	local pager, cut = ns.Pager(nil, 2), {}
	pager.room = pager.room - ns.WireSize(out, ns.EVENT_DEPTH)     -- (what else the answer holds)
	local function Put(v, level)
		if #cut == 0 and pager:Takes(v, level) then return true end
		cut[#cut + 1] = v.name
		return false
	end
	if menu and Put(menu, 1) then out.menu = menu end
	for _, w in ipairs(wins) do
		if Put(w, 2) then out.windows[#out.windows + 1] = w end
	end
	for _, w in ipairs(hud or {}) do
		if Put(w, 2) then
			out.hud = out.hud or {}
			out.hud[#out.hud + 1] = w
		end
	end
	if #cut > 0 then out.more, out.cut = true, cut end
	return out
end

guide:See("tree", { title = L"TREE", args = { window = "string?", full = "boolean?", limit = "number?", watch = "number?",
		hud = "boolean?", brief = "boolean?", fields = "table?", depth = "number?", include = "table?", since = "number?" },
	doc = "the UI now: {v, seq, screen, soft, interaction, player (map, x, y, facing ..., as guide.state), "
		.. "interact?, menu?, windows, hud?, watching? (with since)}. Windows newest first, each {name, ref, rect, count, rows, empty?, more?, "
		.. "nodes, interaction?, area?, esc?, tabs?, state? (how the panel is set: the auction house's search, category, "
		.. "categoryNames, minLevel, maxLevel, filters, filtered, display, and after a search results {query, searching, "
		.. "count, complete, failed?} or auctions {query, itemID, commodity, searching, count, complete}; a purchase buy {n, itemID, "
		.. "phase (quote, confirm, buying, done, cancelled, unavailable, failed), total?, notice?, ended?}; a post sell {n, "
		.. "itemID, quantity, unitPrice, total, duration, deposit, phase (pricing, ready, posting, done, cancelled, stopped, "
		.. "failed), reason?, ended?}; the mailbox's inbox, total, page, open {mail, attachments, money?, cod?} and take "
		.. "{n, mail, slot?, itemID?, count?, money?, whole?, phase (taking, done, failed, stopped), partial?, reason?, ended?}; the merchant's buyback and deal {n, kind (sell, "
		.. "buyback), itemID, count, price, bag?, slot?, index?, phase (selling, buying, done, failed, stopped), reason?, "
		.. "ended?}; its rows' data "
		.. "has the prices in copper: minPrice, unitPrice, buyoutAmount)}; node {ref, path, type, "
		.. "role?, key, text? (on the screen), label? (an adapter's name for it), rect [x, y, w, h] (game window pixels, "
		.. "top-left), checked?, selected?, disabled?, blocked?, secret?, offscreen?, data? (game ids, raw values)}. "
		.. "Default: telling nodes only; full: all. window: only that one, by its frame's name (an open window or a HUD "
		.. "part; no menu and no interact then; not open: windows empty), or \"menu\": the menu open; limit: nodes per window (1 "
		.. "to 400, 80); brief: no nodes; fields: keep these node fields (and ref); depth: max depth; include: [\"empty\", "
		.. "\"offscreen\"]; since: only windows opened or changed after that seq, while watching (with watch, or a watch "
		.. "still on: watching then true); not watching it is left out (watching false: every window); hud = false: no HUD; "
		.. "watch = seconds (1 to 600): watch and emit guide.ui (a longer watch already on stays: it lengthens, never "
		.. "shortens). windows are not in the order they opened: "
		.. "guide.state's are. A ref or path goes to guide.node / highlight. Only what is drawn "
		.. "is there. An answer stops at about 192 KB (full on many windows): more = true and cut = the names of the "
		.. "menu, windows and HUD parts left out (from the first that did not fit); read each with window = its name.",
	run = function(_, a)
		if a.watch then
			T:Lease(a.watch)
			T:Listen()
		end
		return Fit(T:Snapshot(a))
	end })

guide:See("find", { title = L"FIND", args = { text = "string?", role = "string?", window = "string?", type = "string?",
		path = "string?", data = "table?", interaction = "string?" },
	doc = "nodes of the UI now (menu, windows, then HUD), at most 20 (20: there may be more; narrow it by window, role "
		.. "or path), as guide.tree gives them plus `window`. text: in "
		.. "text or label, no case, exact first; role: button, edit, check, radio, slider, row (another: none found); type: the frame type; "
		.. "path: under that frame; data: these fields equal ({itemID = 117}; finds empty slots too); interaction: in "
		.. "windows of that interaction (Merchant); window: that one (`menu`, a HUD part). Empty: not on the screen.",
	run = function(_, a)
		if not (a.text or a.role or a.type or a.path or a.data or a.interaction) then
			error("give text, role, type, path, data or interaction", 0)
		end
		return T:Find(a)
	end })

guide:See("node", { title = L"NODE", args = { path = "string?", ref = "string?", depth = "number?" },
	doc = "every fact of one frame (path, ref ui:<id> or global name): the node, name?, parent?, children, shown, "
		.. "visible, z, scale, clip (the visible part; false: none), hit? ([x, y] where a click lands on it), blocked?, "
		.. "mouse {enabled, click, wheel}, protected, scripts, clicks?, edit? {value?, focus, max, numeric, multiline, "
		.. "password}, slider? {value, min, max, step}, scroll? {offset, range}, tip?; depth 0-3: children in kids.",
	run = function(_, a)
		local target = a.ref or a.path
		if not target then error("give path or ref", 0) end
		local node, why = T:Node(target, { depth = a.depth })
		if not node then
			error(("%s %s now (read guide.tree or guide.find again)"):format(why or "no frame", target), 0)
		end
		return node
	end })

guide:See("at", { title = L"AT", args = { x = "number", y = "number" },
	doc = "what a click at pixel (x, y) of the game window lands on: the topmost frame taking the mouse there, in a "
		.. "window, the menu or the HUD: {node (as guide.node), window}; false: elsewhere or nothing.",
	run = function(_, a) return T:At(a.x, a.y) end })

guide:Option("watch", { title = L"OPT_WATCH", kind = "boolean", default = false, hint = L"OPT_WATCH_HINT",
	changed = function() T:Refresh("option", "option") end })
guide:Option("poll", { title = L"OPT_POLL", kind = "number", default = 0.3, min = 0.2, max = 2, step = 0.1, unit = L"SECONDS",
	changed = function() T:Refresh() end })            -- (another tick: the machine defined anew, a run started again)
