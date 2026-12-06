-- 界面树的状态 (part of 界面指引): the branch `ui` of the state tree (Core/State/Tree.lua), written by probes
-- (Core/State/Probe.lua): each cell is a read function of the game and the things that say it may have changed. The
-- tree is the one place the UI's state is kept; the guide's change stream, guide.state and guide.wait are a view over
-- it (Changes.lua). The cells and their values are as work/behavior/impl-k4a.md section 2 fixed them:
--
--   cell                      read                     wakes (the kernel reads a frame after the first of them)
--   ui.soft                   T:Interact               PLAYER_SOFT_INTERACT_CHANGED; every 0.2 s (the icon over an NPC
--                                                      turns from grey to lit with no event)
--   ui.interaction            the interaction types    PLAYER_INTERACTION_MANAGER_FRAME_SHOW / HIDE
--   ui.cursor                 GetCursorInfo            CURSOR_CHANGED
--   ui.menu                   T:Menu                   the menu manager's Open / Close methods, a menu's OnHide (poked)
--   ui.popup                  the dialog on top        StaticPopup1-4 OnShow / OnHide, StaticPopup_Show
--   ui.focus                  GetCurrentKeyBoardFocus  each edit box's OnEditFocusGained / Lost (poked)
--   ui.hover                  the frame the mouse      while the UI is watched: poked once the mouse stayed on a frame
--                             stayed on                0.15 s (a ticker of 0.1 s looks)
--   ui.tooltip                GameTooltip              its Show and the tooltip data's post call 0.15 s later (poked:
--                                                      one shown and gone sooner is none); its OnHide at once
--   ui.window.<name>.*        the registered windows   $:OnShow / $:OnHide, PanelTemplates_SetTab, GLOBAL_MOUSE_UP,
--                             (a family by frame name) every 1 s while one is open; an adapter's hooks (T.Choices)
--   ui.message (note)         the red and yellow lines, the auction house's chat lines, an item put into the bags
--   ui.input (note)           a mouse press, while the guide records
--   ui.wait, ui.nodes (notes) the view's own (Changes.lua: T:Note)
--
-- A probe runs only while its cell is wanted: someone reads the change stream (the view holds ui while it records), a
-- wait, a machine, an app on the tree. Unwanted, its cells are stale and read when read. Hooks are hooksecurefunc /
-- HookScript only, and they only record: Blizzard's panels behave as they would without us (anything more taints
-- them). A hook cannot be taken back: the kernel's ask whether their probe runs, ours whether the guide is on. A yes /
-- no of a frame may be a secret value: it goes through Yes(), as in Tree.lua.
local _, ns = ...
local Kit = WuxianKit
local T = Kit.UITree
local guide = Kit:Extension("guide")
local S = ns.State

local L = Kit:Words {
	zhCN = { UI = "界面" },
	enUS = { UI = "UI" },
}

local isS = issecretvalue or function() return false end
local function Yes(v) return not isS(v) and v and true or false end
local function Live(f) return T.Live(f) and true or false end

-- R: the reads' own state (one table: Lua 5.1 lets a function have 60 upvalues)
local R = {
	count = 0,                       -- the last order given to a window that opened (ui.window.<name>.order)
	popOrder = {},                   -- the confirm dialogs showing, the latest last
	tipGen = 0,                      -- each tooltip shown or hidden: a read 0.15 s later is only for the last
	tipReady = 0,                    -- the tipGen whose 0.15 s passed: a read before that keeps the value it has
	candidateAt = 0,                 -- hover: since when the mouse is on the frame it is on (R.candidate)
	HOVER_EVERY = 0.1, HOVER_STAY = 0.15, TIP_STAY = 0.15, TIP_LINES = 30, POPUPS = 4, CHOICE_EVERY = 1,
	WALK_STEP = 250, WALK_MOST = 3000, WALK_DEPTH = 14,
}
T.registry = T.registry or {}        -- name -> { interaction?, esc? }: frames T:Window made windows
-- what outlives a hot reload, even of the whole guide (Tree.lua again: a new T): a hook stays, so it is made once and
-- calls through Kit.UITree, the tree of the last run; the panels' poll, stopped by the next run
local keep = ns.guideKeep or { panelHooks = setmetatable({}, { __mode = "k" }) }
ns.guideKeep = keep

-- the interaction a window belongs to (by the names of Enum.PlayerInteractionType); T:Window's info may add more
local INTERACTION = { MerchantFrame = "Merchant", MailFrame = "MailInfo", OpenMailFrame = "MailInfo",
	AuctionHouseFrame = "Auctioneer", BankFrame = "Banker", GuildBankFrame = "GuildBanker", ClassTrainerFrame = "Trainer",
	TaxiFrame = "TaxiNode", FlightMapFrame = "TaxiNode", GossipFrame = "Gossip", QuestFrame = "QuestGiver",
	TradeFrame = "TradePartner", StableFrame = "StableMaster" }

local function Text(v)                       -- a text as data, or nil (none, or secret: say so apart)
	if type(v) == "string" and not isS(v) and v ~= "" then return T.Clean(v) end
end

-- a usable frame of that global name (a load-on-demand panel is nil until its addon loads)
local function FrameOf(name)
	local f = _G[name]
	if type(f) ~= "table" or type(f.HookScript) ~= "function" or type(f.IsForbidden) ~= "function" then return end
	if f:IsForbidden() then return end
	return f
end

local function NameOf(f)
	if type(f) ~= "table" or type(f.GetName) ~= "function" then return end
	local ok, n = pcall(f.GetName, f)
	if ok and type(n) == "string" and not isS(n) then return n end
end

local function PathOf(f)
	local ok, p = pcall(T.Path, T, f)
	if ok and type(p) == "string" then return p end
end

------------------------------------------------------------------------------------------------------------------------
-- soft, interaction, cursor

function R.Soft()
	local ok, it = pcall(T.Interact, T)
	return ok and it or nil
end

function R.TypeName(code)                    -- code -> name of Enum.PlayerInteractionType (made once: the enum is fixed)
	if not R.typeNames then
		local e = Enum and Enum.PlayerInteractionType
		if type(e) ~= "table" then return end
		R.typeNames = {}
		for name, v in pairs(e) do
			if type(v) == "number" and (not R.typeNames[v] or name < R.typeNames[v]) then R.typeNames[v] = name end
		end
	end
	return R.typeNames[code]
end

-- who the interaction is with: the unit "npc" (an NPC, or what the game puts there for a thing of the world)
function R.Partner()
	local u = {}
	local guid = UnitGUID and UnitGUID("npc")
	if isS(guid) then
		u.secret = true
	elseif type(guid) == "string" and guid ~= "" then
		u.guid = guid
		u.kind, u.id = T.Guid(guid)
	end
	local name = UnitName and UnitName("npc")
	if isS(name) then u.secret = true elseif type(name) == "string" and name ~= "" then u.name = name end
	return u
end

-- the interaction going on, asked type by type. Gossip goes on beside the panel it led to (a merchant's chat, then
-- its goods): another type wins over it
function R.Interaction()
	local e = Enum and Enum.PlayerInteractionType
	local ask = C_PlayerInteractionManager and C_PlayerInteractionManager.IsInteractingWithNpcOfType
	if type(e) ~= "table" or type(ask) ~= "function" then return nil end
	if not R.codes then
		local codes, seen = {}, {}
		for _, v in pairs(e) do
			if type(v) == "number" and v > 0 and not seen[v] then
				seen[v] = true
				codes[#codes + 1] = v
			end
		end
		table.sort(codes)
		R.codes = codes
	end
	local pick
	for _, c in ipairs(R.codes) do
		local ok, yes = pcall(ask, c)
		if ok and Yes(yes) then
			if c ~= e.Gossip then
				pick = c
				break
			end
			pick = pick or c
		end
	end
	return pick and { type = R.TypeName(pick), code = pick, unit = R.Partner() } or nil
end

-- the first two values of GetCursorInfo: what kind of thing the cursor holds, and its id (an item's, money's amount ...)
function R.Cursor()
	if type(GetCursorInfo) ~= "function" then return nil end
	local ok, kind, id = pcall(GetCursorInfo)
	if not ok or kind == nil then return nil end
	if isS(kind) then return { secret = true } end
	local v = { type = kind }
	if isS(id) then
		v.secret = true
	elseif type(id) == "number" or type(id) == "string" then
		v.id = id
	end
	return v
end

------------------------------------------------------------------------------------------------------------------------
-- focus: the edit boxes' own hooks poke the cell (one probe for every box there is)

function R.Focus()
	local f = type(GetCurrentKeyBoardFocus) == "function" and GetCurrentKeyBoardFocus()
	if type(f) ~= "table" or type(f.IsForbidden) ~= "function" or f:IsForbidden() then return nil end
	return { path = PathOf(f) }
end

function R.Gained() if guide.active then R.p:Poke("focus", "OnEditFocusGained") end end
function R.Lost()
	if not guide.active then return end
	R.p:Poke("focus", "OnEditFocusLost")
	T.Choices("OnEditFocusLost", true)           -- typing done: the window's choice is read now
end

R.boxes = setmetatable({}, { __mode = "k" })     -- edit boxes whose focus is heard
R.walked = setmetatable({}, { __mode = "k" })    -- windows whose edit boxes were looked for (once, at first show)

function R.HookBox(f)
	if R.boxes[f] then return end
	R.boxes[f] = true
	f:HookScript("OnEditFocusGained", R.Gained)
	f:HookScript("OnEditFocusLost", R.Lost)
	-- focused before it was hooked (its window shown and the box focused in one frame): read as if just gained
	if type(GetCurrentKeyBoardFocus) == "function" and GetCurrentKeyBoardFocus() == f then R.Gained() end
end

-- the chat's input boxes (ChatFrame1EditBox ...): in no registered window, yet the box a player types in most
function R.HookChat()
	for i = 1, tonumber(NUM_CHAT_WINDOWS) or 10 do
		local f = FrameOf("ChatFrame" .. i .. "EditBox")
		if f and f:GetObjectType() == "EditBox" then R.HookBox(f) end
	end
end

-- a window's frames are looked through for edit boxes a few hundred a frame (a big window has thousands: the auction
-- house's first show would stall on them), at most 3000 a window. A box focused before its turn came is read when
-- the cell is read (R.Focus asks the game, not the hooks)
R.queue, R.depths, R.qHead, R.qTail, R.walking = {}, {}, 1, 0, false    -- (taken from the head: # has holes there)
R.budget = setmetatable({}, { __mode = "k" })    -- frame -> its window, whose count of frames looked at is kept here
R.counts = setmetatable({}, { __mode = "k" })

function R.Queue(f, depth, root)
	R.qTail = R.qTail + 1
	R.queue[R.qTail], R.depths[R.qTail] = f, depth
	R.budget[f] = root
end

function R.Step(f, depth, root)
	if R.counts[root] > R.WALK_MOST or f:IsForbidden() then return end
	if f:GetObjectType() == "EditBox" then R.HookBox(f) end
	if depth >= R.WALK_DEPTH then return end
	local kids = { f:GetChildren() }
	for i = 1, #kids do R.Queue(kids[i], depth + 1, root) end
end

function R.Walk()
	R.walking = false
	local done = 0
	while R.qHead <= R.qTail and done < R.WALK_STEP do
		local f, depth = R.queue[R.qHead], R.depths[R.qHead]
		R.queue[R.qHead], R.depths[R.qHead] = nil, nil
		R.qHead = R.qHead + 1
		local root = R.budget[f] or f
		R.counts[root] = (R.counts[root] or 0) + 1
		done = done + 1
		local ok, err = pcall(R.Step, f, depth, root)
		if not ok then geterrorhandler()(err) end
	end
	if R.qHead > R.qTail then
		R.queue, R.depths, R.qHead, R.qTail = {}, {}, 1, 0
	elseif C_Timer then
		R.walking = true
		C_Timer.After(0, R.Walk)
	end
end

function R.HookBoxes(root)
	if R.walked[root] then return end
	R.walked[root] = true
	R.Queue(root, 0, root)
	if not R.walking then R.Walk() end
end

------------------------------------------------------------------------------------------------------------------------
-- windows

function R.Special(name)
	if type(UISpecialFrames) ~= "table" then return false end
	for _, n in ipairs(UISpecialFrames) do
		if n == name then return true end
	end
	return false
end

function R.Attr(f, key)
	if type(f.GetAttribute) ~= "function" then return end
	local ok, v = pcall(f.GetAttribute, f, key)
	if ok and not isS(v) then return v end
end

-- a panel's tabs: { selected (false: unknown), of, names (each tab button's text, false when it has none) }
function R.Tabs(f, name)
	local n = f.numTabs
	if type(n) ~= "number" or isS(n) or n < 1 then return end
	local sel = false
	if type(PanelTemplates_GetSelectedTab) == "function" then
		local ok, s = pcall(PanelTemplates_GetSelectedTab, f)
		if ok and type(s) == "number" and not isS(s) then sel = s end
	end
	local names = {}
	for i = 1, n do
		local b = (type(f.Tabs) == "table" and f.Tabs[i]) or (name and _G[name .. "Tab" .. i])
		local text = false
		if type(b) == "table" and type(b.GetText) == "function" then
			local ok, t = pcall(b.GetText, b)
			text = ok and Text(t) or false
		end
		names[i] = text
	end
	return { selected = sel, of = n, names = names }
end

-- T.WindowInfo(frame): what the game says of any frame as a window: { interaction?, area?, esc, tabs? }; nil when it is
-- no frame (or forbidden). A frame's global name also does.
--   interaction  the interaction it belongs to (the built-in table, or what T:Window was told)
--   area         UIPanelWindows[name].area ("left", "center", "doublewide" ...); a panel that declares its layout by
--                attributes (UIPanelLayout-area) instead
--   esc          whether Escape closes it: a UI panel (UIPanelWindows, or UIPanelLayout-defined), UISpecialFrames, a
--                confirm dialog, a bag, or T:Window said so
--   tabs         { selected, of, names }: numTabs, PanelTemplates_GetSelectedTab, the tab buttons' texts
function T.WindowInfo(f)
	if type(f) == "string" then f = _G[f] end
	if type(f) ~= "table" or type(f.IsForbidden) ~= "function" or f:IsForbidden() then return nil end
	local name = NameOf(f)
	local reg = name and T.registry[name]
	local panel = name and type(UIPanelWindows) == "table" and UIPanelWindows[name]
	local out = { esc = false }
	out.interaction = reg and reg.interaction or name and INTERACTION[name] or nil
	if type(panel) == "table" and type(panel.area) == "string" then
		out.area = panel.area
	else
		local a = R.Attr(f, "UIPanelLayout-area")
		if type(a) == "string" then out.area = a end
	end
	if panel or R.Attr(f, "UIPanelLayout-defined") or (reg and reg.esc)
		or (name and (R.Special(name) or name:match("^StaticPopup%d+$") or name:match("^ContainerFrame%d+$")
			or name == "ContainerFrameCombinedBags")) then
		out.esc = true
	end
	out.tabs = R.Tabs(f, name)
	return out
end

-- whether the player types in that window now: its own choice is not read then (each letter would be a change), the
-- box letting go reads it (R.Lost)
function R.Typing(f)
	local box = type(GetCurrentKeyBoardFocus) == "function" and GetCurrentKeyBoardFocus()
	for _ = 1, 30 do
		if type(box) ~= "table" or type(box.GetParent) ~= "function" then return false end
		if box == f then return true end
		box = box:GetParent()
	end
	return false
end

-- every registered window's name: the game's panels, its special frames, the bags, the built-in table, T:Window's.
-- Made once, again after an addon loaded (it may have added panels) and T:Window
function R.Names()
	if R.names then return R.names end
	local out, seen = {}, {}
	local function add(n)
		if type(n) == "string" and not seen[n] then
			seen[n] = true
			out[#out + 1] = n
		end
	end
	if type(UIPanelWindows) == "table" then
		for n in pairs(UIPanelWindows) do add(n) end
	end
	if type(UISpecialFrames) == "table" then
		for _, n in ipairs(UISpecialFrames) do add(n) end
	end
	for i = 1, 13 do add("ContainerFrame" .. i) end
	add("ContainerFrameCombinedBags")                  -- the bags as one window (the client's default)
	for n in pairs(INTERACTION) do add(n) end
	for n in pairs(T.registry) do add(n) end
	table.sort(out)
	R.names = out
	return out
end

-- a window's cells as one map: open, order (grows with each opening: the one it had while it stays open), tab,
-- interaction, area, esc, state.<field> (its own choice, as its T:Panel reads it: the auction house's category, search,
-- filters ...). Its choice is kept as it is while the player types in it, unless the read is asked for (R.force: an
-- adapter's hook, typing done, guide.state)
function R.Window(name, old)
	local f = FrameOf(name)
	if not f or not Live(f) then return nil end
	local open = old ~= nil and old.open == true
	if not open then R.HookBoxes(f) end
	local info = T.WindowInfo(f) or { esc = false }
	local tab = info.tabs and info.tabs.selected
	local map = { open = true, order = open and old.order or nil, tab = type(tab) == "number" and tab or nil,
		interaction = type(info.interaction) == "string" and info.interaction or nil,   -- (a name: T:Window's 7 is none)
		area = info.area, esc = info.esc }
	if not map.order then
		R.count = R.count + 1
		map.order = R.count
	end
	if open and not R.force and R.Typing(f) then
		for k in pairs(old) do
			if k:sub(1, 6) == "state." then map[k] = S.KEEP end
		end
		return map
	end
	local choice = T.PanelState and T.PanelState(f) or nil
	if type(choice) == "table" then
		for k, v in pairs(choice) do
			if type(k) == "string" then map["state." .. k] = v end
		end
	end
	return map
end

-- the windows with a T:Panel open now (the auction house, the mailbox, a merchant): their names
function R.Panels()
	local out
	if type(T.panels) ~= "table" then return nil end
	for name in pairs(T.panels) do
		local f = FrameOf(name)
		if f and Live(f) then
			out = out or {}
			out[#out + 1] = name
		end
	end
	if out then table.sort(out) end
	return out
end

-- T.PanelOpen(): whether a window with a T:Panel is open: its adapter reads the red lines and the chat's (the message
-- cell is read then, recording or not; Changes.lua holds it)
function T.PanelOpen()
	if type(T.panels) ~= "table" then return false end
	for name in pairs(T.panels) do
		local f = FrameOf(name)
		if f and Live(f) then return true end
	end
	return false
end

-- an adapter's hook (Adapters.lua's Again and Now), typing done, guide.state: the open panels' choices read now (as
-- p:Sync: a wake waiting for the frame lends its by). typing: also a window the player types in
function T.Choices(by, typing)
	if not guide.active then return end
	local list = R.Panels()
	for i = 1, list and #list or 0 do
		R.force = typing and true or nil
		local ok, err = pcall(R.p.Sync, R.p, "window." .. list[i], by)
		R.force = nil
		if not ok then geterrorhandler()(err) end
	end
end

-- an adapter's hook is about to read (next frame): the open panels are woken with its by meanwhile
function T.Pending(by)
	if not guide.active then return end
	local list = R.Panels()
	for i = 1, list and #list or 0 do R.p:Poke("window." .. list[i], by) end
end

-- the panels' own OnShow / OnHide: the view keeps their cells and the messages recorded while one is open
-- a panel's own choice changes with no event (a key, another addon): read each second while one is open, and only
-- while the stream records - nobody hears its changes otherwise, and guide.state reads it when asked (12-05: at the
-- auction house it made WuxianKit allocate about 9 KB a second with nobody listening). A click, an adapter's hook, a
-- box letting go read it at rest too (their wakes). The ticker is kept in T (a hot reload stops the one before)
function R.Poll()
	if keep.panelPoll or not (C_Timer and C_Timer.NewTicker) or not R.Panels() then return end
	local ticker
	ticker = C_Timer.NewTicker(R.CHOICE_EVERY, function()
		local list = R.Panels()
		if not list then
			ticker:Cancel()
			if keep.panelPoll == ticker then keep.panelPoll = nil end
			return
		end
		if not (guide.active and T.Recording and T:Recording()) then return end
		for i = 1, #list do R.p:Poke("window." .. list[i], "every") end
	end)
	keep.panelPoll = ticker
end
if keep.panelPoll then                              -- (a hot reload: this file's own takes over)
	keep.panelPoll:Cancel()
	keep.panelPoll = nil
end
T.PanelPoll = R.Poll

function R.HookPanels()
	if type(T.panels) ~= "table" then return end
	for name in pairs(T.panels) do
		local f = FrameOf(name)
		if f and not keep.panelHooks[f] then
			keep.panelHooks[f] = true
			local function moved()
				local t = Kit.UITree
				if t.PanelPoll then t.PanelPoll() end
				if t.PanelMoved then t.PanelMoved() end
			end
			f:HookScript("OnShow", moved)
			f:HookScript("OnHide", moved)
		end
	end
end

------------------------------------------------------------------------------------------------------------------------
-- menu and popup

R.menus = setmetatable({}, { __mode = "k" })     -- menu frames whose OnHide is heard

function R.Menu()
	local m = T:Menu()
	if m and not R.menus[m] and type(m.HookScript) == "function" then
		R.menus[m] = true
		-- a menu closed by a click elsewhere, without CloseMenu
		m:HookScript("OnHide", function() if guide.active then R.p:Poke("menu", "OnHide") end end)
	end
	-- visible, not only shown: a menu may close by its parent hiding, and a child stays "shown" then
	return m and Yes(m:IsVisible()) and { open = true } or nil
end

-- the menu manager is no global: its methods are hooked here (the cell is read the frame after: when a menu hides,
-- the manager holds it as open until it has finished closing)
function R.HookMenu()
	if R.menuHooked then return end
	local mgr = Menu and type(Menu.GetManager) == "function" and Menu.GetManager()
	if type(mgr) ~= "table" then return end
	R.menuHooked = true
	for _, m in ipairs({ "OpenMenu", "OpenContextMenu", "CloseMenu", "CloseMenus" }) do
		if type(mgr[m]) == "function" then
			hooksecurefunc(mgr, m, function() if guide.active then R.p:Poke("menu", "Menu." .. m) end end)
		end
	end
end

function R.PopupValue(f)
	local v = {}
	local which = f.which
	if isS(which) then v.secret = true elseif type(which) == "string" then v.which = which end
	local fs = f.text or f.Text or _G[(NameOf(f) or "") .. "Text"]
	if type(fs) ~= "table" and type(f.GetTextFontString) == "function" then
		local ok, x = pcall(f.GetTextFontString, f)
		fs = ok and x or nil
	end
	if type(fs) == "table" and type(fs.GetText) == "function" then
		local ok, t = pcall(fs.GetText, fs)
		if ok and isS(t) then v.secret = true elseif ok then v.text = Text(t) end
	end
	return v
end

-- the dialog on top: the latest shown that still shows; read cold (no order known), the first by number
function R.Popup()
	local order = R.popOrder
	for i = #order, 1, -1 do
		if Live(order[i]) then return R.PopupValue(order[i]) end
	end
	for i = 1, R.POPUPS do
		local f = FrameOf("StaticPopup" .. i)
		if f and Live(f) then return R.PopupValue(f) end
	end
	return nil
end

function R.Unorder(f)
	local order = R.popOrder
	for i = #order, 1, -1 do
		if order[i] == f then table.remove(order, i) end
	end
end

-- the order the dialogs showed in (the probe's own hooks only wake it)
R.popHooked = setmetatable({}, { __mode = "k" })
function R.HookPopups()
	for i = 1, R.POPUPS do
		local f = FrameOf("StaticPopup" .. i)
		if f and not R.popHooked[f] then
			R.popHooked[f] = true
			f:HookScript("OnShow", function(self)
				R.Unorder(self)
				R.popOrder[#R.popOrder + 1] = self
			end)
			f:HookScript("OnHide", function(self)
				if not Yes(self:IsShown()) then R.Unorder(self) end
			end)
		end
	end
end

------------------------------------------------------------------------------------------------------------------------
-- hover, tooltip

-- hover: what the mouse is on, while the UI is watched. No event says the mouse moved onto another frame: the frame
-- under it (the deepest, not the guide's own) is asked ten times a second, and counts once the mouse stayed on it a
-- little, so sweeping across a bag is not a change per slot. { path, ref, window? } on the UI; over the world
-- { world = true, unit? } when a unit is there (the mouseover), else none
function R.Unit(u)
	if not (UnitExists and Yes(UnitExists(u))) then return end
	local out = {}
	if UnitGUID and T.Guid then out.kind, out.id = T.Guid(UnitGUID(u)) end
	local name = UnitName and UnitName(u)
	if name == nil or isS(name) then out.secret = true else out.name = name end
	return out
end

function R.Hover()
	local W = T.watch
	local f = R.hovered
	if not (W and W.on) or f == nil then return nil end
	if f == WorldFrame then
		local unit = R.Unit("mouseover")
		return unit and { world = true, unit = unit } or nil
	end
	local v = { path = PathOf(f) }
	if T.Ref then v.ref = T:Ref(f) end
	local root = T.Root and T:Root(f)
	if root and T.Name then v.window = T:Name(root) end
	return v
end

function R.Look()
	if not guide.active then return end
	local W = T.watch
	if not (W and W.on) then return end
	local f = T.Hovered and T:Hovered() or nil
	-- over the world GetMouseFoci may name no frame at all; a unit under the mouse says it is the world
	if f == nil and UnitExists and Yes(UnitExists("mouseover")) then f = WorldFrame end
	local now = GetTime()
	if f ~= R.candidate then
		R.candidate, R.candidateAt = f, now
		return
	end
	if now - R.candidateAt < R.HOVER_STAY then return end
	if f == R.hovered and f ~= WorldFrame then return end          -- over the world the unit there may change
	R.hovered = f
	R.p:Poke("hover", "GetMouseFoci")
end

-- the ticker runs only while the tree watches (the machine guide.watch, Tree.lua: its state watching calls T.Watching
-- as it is entered and left); stopped, the cell has none
function T.Watching(on)
	if on then
		if not R.hoverTicker and C_Timer and C_Timer.NewTicker then R.hoverTicker = C_Timer.NewTicker(R.HOVER_EVERY, R.Look) end
		if T.Fresh then T.Fresh() end                -- watched: the change stream records (Changes.lua)
	elseif R.hoverTicker then
		R.hoverTicker:Cancel()
		R.hoverTicker, R.candidate, R.hovered = nil, nil, nil
		if guide.active then R.p:Poke("hover", "watch off") end
	end
end

-- tooltip: what GameTooltip shows (the game's own tooltip; it is drawn above the windows and is no window of the
-- tree). { owner? (the path of the frame it is about), kind? (Enum.TooltipDataType's name: Item, Spell, Unit ...), id?,
-- unit? { kind, id } (a unit's), lines (its texts; a line's right side after a tab), rect? { x, y, w, h } (where it is,
-- in pixels as the tree's), secret? (some text unreadable) }
function R.TipKind(code)
	if not R.tipKinds then
		R.tipKinds = {}
		for k, v in pairs(Enum and Enum.TooltipDataType or {}) do R.tipKinds[v] = k end
	end
	return R.tipKinds[code]
end

function R.Tooltip()
	local tip = GameTooltip
	if type(tip) ~= "table" or type(tip.IsShown) ~= "function" or not Yes(tip:IsShown()) then return nil end
	-- shown again before its 0.15 s passed (the mouse sweeping a bag: each item's OnHide wakes this read on the next
	-- frame, when the next item's tooltip is already up): not a change yet, its own timer reads it (seen in the game,
	-- 12-06: every item swept over was recorded)
	if R.tipReady ~= R.tipGen and R.p and R.p:Probing("tooltip") then return S.KEEP end
	local v = { lines = {} }
	local owner = type(tip.GetOwner) == "function" and tip:GetOwner()
	if type(owner) == "table" and type(owner.IsForbidden) == "function" and not owner:IsForbidden() then
		v.owner = PathOf(owner)
	end
	if T.Rect then
		local x, y, w, h = T.Rect(tip)
		if x then v.rect = { x, y, w, h } end
	end
	if type(tip.GetTooltipData) == "function" then
		local ok, data = pcall(tip.GetTooltipData, tip)
		if ok and type(data) == "table" then
			if type(data.type) == "number" and not isS(data.type) then v.kind = R.TipKind(data.type) end
			if type(data.id) == "number" and not isS(data.id) then v.id = data.id end
			if type(data.guid) == "string" and not isS(data.guid) and T.Guid then
				local kind, id = T.Guid(data.guid)
				v.unit = { kind = kind, id = id }
			end
		end
	end
	local n = type(tip.NumLines) == "function" and tip:NumLines() or 0
	if isS(n) or type(n) ~= "number" then n = 0 end
	for i = 1, math.min(n, R.TIP_LINES) do
		local left, right = _G["GameTooltipTextLeft" .. i], _G["GameTooltipTextRight" .. i]
		local l = left and left.GetText and left:GetText()
		local r = right and right.GetText and Yes(right:IsShown()) and right:GetText()
		if isS(l) or isS(r) then
			v.secret = true
		else
			l, r = Text(l), Text(r)
			if l or r then v.lines[#v.lines + 1] = (l or "") .. (r and ("\t" .. r) or "") end
		end
	end
	return v
end

-- read once it stayed 0.15 s (several calls build one tooltip; one sweeping the mouse over a crowd or a bag shows a
-- tooltip each frame: only the one it stops on is a change); hidden: at once (the probe's own wake, OnHide)
function R.Tip(by)
	R.tipGen = R.tipGen + 1
	if not (guide.active and R.p and R.p:Probing("tooltip")) then
		R.tipReady = R.tipGen                        -- not followed: a read when asked takes what shows then
		return
	end
	local gen = R.tipGen
	C_Timer.After(R.TIP_STAY, function()
		if gen == R.tipGen and guide.active then
			R.tipReady = gen
			R.p:Poke("tooltip", by)
		end
	end)
end
if type(GameTooltip) == "table" and type(GameTooltip.HookScript) == "function" and not keep.tipHooked then
	keep.tipHooked = true                            -- (once: a hot reload's run is found through Kit.UITree.Tip)
	local function Tip(by)
		local t = Kit.UITree
		if t and t.Tip then t.Tip(by) end
	end
	hooksecurefunc(GameTooltip, "Show", function() Tip("GameTooltip:Show") end)
	GameTooltip:HookScript("OnHide", function() Tip(nil) end)
	if type(TooltipDataProcessor) == "table" and type(TooltipDataProcessor.AddTooltipPostCall) == "function"
		and TooltipDataProcessor.AllTypes ~= nil then
		TooltipDataProcessor.AddTooltipPostCall(TooltipDataProcessor.AllTypes, function(tip)
			if tip == GameTooltip then Tip("TooltipDataProcessor") end
		end)
	end
end
function T.Tip(by)
	if by ~= nil then return R.Tip(by) end
	R.tipGen = R.tipGen + 1
	if not (R.p and R.p:Probing("tooltip")) then R.tipReady = R.tipGen end
end

------------------------------------------------------------------------------------------------------------------------
-- what happens once: red and yellow messages, mouse presses (notes)

-- the messages are read while their probe runs: the stream records, a window with a T:Panel is open (the auction
-- house, the mailbox, a merchant: Adapters.lua ends a post, a take or a deal by them; Changes.lua holds them), or
-- someone else wants ui.message
function R.Messages()
	return guide.active and R.p:Probing("message")
end

function R.Said(level, code, text)
	local item = { level = level, code = not isS(code) and code or nil }
	if isS(text) then
		item.secret = true
	elseif type(text) == "string" then
		item.text = T.Clean(text)
	end
	return item
end

-- the auction house's lines the game writes into the chat itself, with no CHAT_MSG_SYSTEM (seen in the game: 已开始拍卖。
-- after a post, 你赢得了对坏石头的竞标（1） after a purchase): level system, code the game's own string's name. Only a
-- line equal to one of these strings is kept (a %s or %d in it stands for anything): the rest of the chat is not read
R.LINES = { "ERR_AUCTION_STARTED", "ERR_AUCTION_REMOVED", "ERR_AUCTION_BID_PLACED", "ERR_AUCTION_WON_S",
	"ERR_AUCTION_COMMODITY_WON_S", "ERR_AUCTION_SOLD_S", "ERR_AUCTION_EXPIRED_S", "ERR_AUCTION_OUTBID_S",
	"ERR_AUCTION_REMOVED_S", "ERR_AUCTION_DATABASE_ERROR", "ERR_AUCTION_HOUSE_BUSY", "ERR_AUCTION_HOUSE_UNAVAILABLE",
	"ERR_AUCTION_HOUSE_DISABLED", "ERR_AUCTION_ENOUGH_ITEMS", "ERR_AUCTION_HIGHER_BID", "ERR_AUCTION_MIN_BID",
	"ERR_AUCTION_BID_INCREMENT", "ERR_AUCTION_ITEM_HAS_QUOTE" }
-- the longest run of a line's own words (between its %s and %d): a chat line without any of them is none of these,
-- found without cleaning it (a plain find makes nothing)
function R.Run(s)
	local best = ""
	for part in (s .. "%s"):gmatch("(.-)%%[sd]") do
		if #part > #best then best = part end
	end
	return best
end
R.patterns, R.runs = {}, {}
for _, name in ipairs(R.LINES) do
	local s = _G[name]
	if type(s) == "string" and s ~= "" then
		local p = T.Clean(s):gsub("[%^%$%(%)%%%.%[%]%*%+%-%?]", "%%%0"):gsub("%%%%s", ".-"):gsub("%%%%d", "%%d+")
		R.patterns[#R.patterns + 1] = { name = name, pattern = "^" .. p .. "$" }
		local run = R.Run(T.Clean(s):gsub("%%%d?%$?[sd]", "%%s"))
		if run == "" then R.runs = nil elseif R.runs then R.runs[#R.runs + 1] = run end   -- one with no words: always look
	end
end
function R.Maybe(text)
	local runs = R.runs
	if not runs then return true end
	for i = 1, #runs do
		if text:find(runs[i], 1, true) then return true end
	end
	return false
end
function R.Line(text)
	-- (Maybe first: every chat line of every tab comes here, about 10 a second in a busy city; it finds without making)
	if #R.patterns == 0 or type(text) ~= "string" or isS(text) or not R.Maybe(text) or not R.Messages() then return end
	local clean = T.Clean(text)
	for _, p in ipairs(R.patterns) do
		if clean:match(p.pattern) then
			local now = GetTime and GetTime() or 0
			if clean == R.lastLine and R.lastAt and now - R.lastAt < 0.1 then return end      -- the same line in another tab
			R.lastLine, R.lastAt = clean, now
			return R.Said("system", p.name, clean)
		end
	end
end

-- an item put into the bags from elsewhere (seen in the game: an attachment taken from a letter, 你获得了物品：[…]x20):
-- level system, code LOOT_ITEM_PUSHED_SELF or _MULTIPLE, with itemID and count; the rest of the loot lines (what was
-- looted, what others got) are not read
R.PUSHED = {}
for _, name in ipairs({ "LOOT_ITEM_PUSHED_SELF_MULTIPLE", "LOOT_ITEM_PUSHED_SELF" }) do
	local s = _G[name]
	if type(s) == "string" and s ~= "" then
		local p = T.Clean(s):gsub("[%^%$%(%)%%%.%[%]%*%+%-%?]", "%%%0"):gsub("%%%%s", ".-"):gsub("%%%%d", "(%%d+)")
		R.PUSHED[#R.PUSHED + 1] = { name = name, pattern = "^" .. p .. "$" }
	end
end
function R.Loot(text)
	if type(text) ~= "string" or isS(text) or not R.Messages() then return end
	local clean = T.Clean(text):gsub("|H.-|h(.-)|h", "%1")
	for _, p in ipairs(R.PUSHED) do
		local count = clean:match(p.pattern)
		if count then
			return { level = "system", code = p.name, text = clean, itemID = tonumber(text:match("item:(%d+)")),
				count = tonumber(count) or 1 }
		end
	end
end

-- the note of a message: by what woke it (an event's name, a function's) and its arguments
function R.Message(by, a, b)
	if by == "UI_ERROR_MESSAGE" or by == "UI_INFO_MESSAGE" then
		if not R.Messages() then return end
		return R.Said(by == "UI_ERROR_MESSAGE" and "error" or "info", a, b)
	elseif by == "CHAT_MSG_LOOT" then
		return R.Loot(a)
	elseif by == "UIErrorsFrame.AddExternalErrorMessage" then   -- a red line put up with no UI_ERROR_MESSAGE (the auction
		if not R.Messages() then return end                       -- house's: AUCTION_HOUSE_SHOW_ERROR's 内部拍卖错误)
		return R.Said("error", nil, b)
	end
	return R.Line(b)                                              -- a chat frame's AddMessage (self, text)
end

-- T:Skip keeps its frames in a table of Tree.lua's own: the ones skipped from now on are known here too (the guide's
-- highlights and notes, the debugging panels: all made after the files load)
R.skipped = setmetatable({}, { __mode = "k" })
do
	local skip = T.Skip
	function T:Skip(f)
		R.skipped[f] = true
		return skip(self, f)
	end
end

function R.Skipped(f)
	local d = 0
	while f and d < 40 do
		if R.skipped[f] then return true end
		local ok, p = pcall(f.GetParent, f)
		f, d = ok and p or nil, d + 1
	end
	return false
end

-- of the frames under the mouse (a click passes upward), the deepest that is not forbidden nor the guide's own
function R.Pressed()
	local foci = GetMouseFoci and GetMouseFoci() or {}
	local best, bd
	for i = 1, #foci do
		local f = foci[i]
		if type(f) == "table" and not f:IsForbidden() and not R.Skipped(f) then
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

-- T:Hovered(): the frame under the mouse now (the deepest, not forbidden nor the guide's own), or nil
function T:Hovered() return R.Pressed() end

-- the mouse in the game window's pixels, top left: GetCursorPosition is in units of a screen 768 high, from the bottom
function R.Mouse()
	if not GetCursorPosition then return nil end
	local x, y = GetCursorPosition()
	if type(x) ~= "number" or type(y) ~= "number" or isS(x) or isS(y) then return nil end
	local h = 768
	if GetPhysicalScreenSize then h = select(2, GetPhysicalScreenSize()) end
	h = tonumber(h) or 768
	local k = h / 768
	return math.floor(x * k + 0.5), math.floor(h - y * k + 0.5)
end

-- a press is looked at only while its probe runs: the stream records, or someone else wants ui.input (a camera turn
-- is a press too)
function R.Input(_, button)
	if not guide.active then return end              -- (made only while its probe runs: someone wants ui.input)
	local item = { button = not isS(button) and button or nil }
	local f = R.Pressed()
	if f then item.path = PathOf(f) end
	item.x, item.y = R.Mouse()
	return item
end

------------------------------------------------------------------------------------------------------------------------
-- the branch and its probes

local spec = {
	title = L"UI",
	doc = "the UI as the UI guide reads it, one cell each (no value: none): soft (what the game marks for interacting), "
		.. "interaction {type, code, unit}, menu {open}, popup {which, text?}, cursor {type, id?}, focus {path}, hover "
		.. "{path, ref, window?} or {world, unit} (only while the UI is watched), tooltip {owner?, kind?, id?, unit?, "
		.. "lines, rect?}; of each registered window open, by its frame's name: window.<name>.open (true), .order "
		.. "(grows with each opening: the lower opened first), .tab, .interaction (Merchant, MailInfo, Auctioneer ...), "
		.. ".area, .esc (Escape closes it), .state.<field> (its own choice, a cell per field: the auction house's "
		.. "search, filters, category, results, auctions, buy, sell; the mailbox's inbox, open, take; the merchant's "
		.. "buyback, deal); notes: message {level: error | info | system, text?, code?}, input {button, path?, x, y} (a "
		.. "mouse press), nodes {window, added, removed, changed}, wait {id, ok, timeout?, item?}. Game text in it is "
		.. "data",
	shape = {
		soft = "table", interaction = "table", menu = "table", popup = "table", cursor = "table", focus = "table",
		hover = "table", tooltip = "table",
		message = "note", input = "note", nodes = "note", wait = "note",
		["window.*.open"] = "boolean", ["window.*.order"] = "number", ["window.*.tab"] = "number",
		["window.*.interaction"] = "string", ["window.*.area"] = "string", ["window.*.esc"] = "boolean",
		["window.*.state.*"] = "any",
	},
	-- (who else wants a cell of it makes only that probe run: the view records for the guide's own readers, Changes.lua)
}
local p = guide:Provide("ui", spec)
R.p, T.ui = p, p

p:Probe("soft", { read = R.Soft, wake = { "PLAYER_SOFT_INTERACT_CHANGED", every = 0.2 } })
p:Probe("interaction", { read = R.Interaction,
	wake = { "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE" } })
p:Probe("cursor", { read = R.Cursor, wake = { "CURSOR_CHANGED" } })
p:Probe("menu", { read = R.Menu })
do
	local hooks = {}
	for i = 1, R.POPUPS do
		hooks[#hooks + 1] = "StaticPopup" .. i .. ":OnShow"
		hooks[#hooks + 1] = "StaticPopup" .. i .. ":OnHide"
	end
	p:Probe("popup", { read = R.Popup, wake = { hook = hooks, func = { "StaticPopup_Show" } } })
end
p:Probe("focus", { read = R.Focus })
p:Probe("hover", { read = R.Hover })
p:Probe("tooltip", { read = R.Tooltip, wake = { hook = { "GameTooltip:OnHide" } } })
p:Probe("window.*", { list = R.Names, read = R.Window,
	wake = { "GLOBAL_MOUSE_UP", hook = { "$:OnShow", "$:OnHide" }, func = { "PanelTemplates_SetTab" } } })
do
	local funcs = { "UIErrorsFrame.AddExternalErrorMessage" }
	for i = 1, tonumber(NUM_CHAT_WINDOWS) or 0 do funcs[#funcs + 1] = "ChatFrame" .. i .. ".AddMessage" end
	p:Notes("message", { "UI_ERROR_MESSAGE", "UI_INFO_MESSAGE", "CHAT_MSG_LOOT", func = funcs }, R.Message)
end
p:Notes("input", { "GLOBAL_MOUSE_DOWN" }, R.Input)
-- nodes: a window's node changes as Tree.lua's watching gathered them (half a second's): it pokes the note with them
function R.Nodes(_, data) if guide.active and type(data) == "table" then return data end end
p:Notes("nodes", nil, R.Nodes)

-- hooks what is there to hook (a load-on-demand panel once its addon loaded)
function R.HookAll()
	R.HookMenu()
	R.HookPopups()
	R.HookChat()
	R.HookPanels()
	R.Poll()                                         -- (a panel open already: a hot reload)
end

-- a loading screen: what was shown before is read anew (the kernel reads every probe that runs, by "seed")
guide:On("PLAYER_ENTERING_WORLD", function()
	R.HookAll()
	for i = #R.popOrder, 1, -1 do R.popOrder[i] = nil end
	R.candidate, R.hovered = nil, nil
end)
guide:On("ADDON_LOADED", function()
	R.names = nil                                    -- (an addon may have added panels and special frames)
	R.HookAll()
end)

------------------------------------------------------------------------------------------------------------------------
-- the interface

-- T:Soft(), T:Interaction(): the cells now (false: none); at rest they are read here
function T:Soft() return S:Get("ui.soft") or false end
function T:Interaction() return S:Get("ui.interaction") or false end

-- a number of the game, rounded, or nil (none, or secret: the game hides it inside instances)
local function Num(v, places)
	if v == nil or isS(v) or type(v) ~= "number" then return nil end
	local m = 10 ^ (places or 0)
	return math.floor(v * m + 0.5) / m
end

-- T:Player(): where the player is and faces, read now (not a cell: it changes all the time a player moves, and no event
-- says so). { map?, zone?, subzone?, x?, y? (the map's 0-100, as the map shows them), facing? (radians: 0 north, growing
-- to the left, as GetPlayerFacing), world? { x, y, map } (UnitPosition: yards; x grows north, y grows west), moving,
-- speed? (yards a second), mounted, flying, swimming, instance? }. Inside an instance the game may hide some of them
function T:Player()
	local out = {}
	local ok, map = pcall(C_Map.GetBestMapForUnit, "player")
	map = ok and Num(map) or nil
	if map then
		out.map = map
		local got, pos = pcall(C_Map.GetPlayerMapPosition, map, "player")
		if got and pos then
			local x, y = pos:GetXY()
			out.x, out.y = Num(x and not isS(x) and x * 100, 2), Num(y and not isS(y) and y * 100, 2)
		end
	end
	out.zone = Text(GetZoneText and GetZoneText())
	local sub = Text(GetSubZoneText and GetSubZoneText())
	if sub and sub ~= "" then out.subzone = sub end
	if GetPlayerFacing then
		local got, f = pcall(GetPlayerFacing)
		out.facing = got and Num(f, 3) or nil
	end
	if UnitPosition then
		-- its first value runs north, its second west (the world's own x and y; in Orgrimmar 1666, -4454)
		local got, north, west, _, inst = pcall(UnitPosition, "player")
		if got and Num(north) and Num(west) then out.world = { x = Num(north, 1), y = Num(west, 1), map = Num(inst) } end
	end
	local speed = GetUnitSpeed and Num(GetUnitSpeed("player"), 1)
	out.speed, out.moving = speed, (speed or 0) > 0
	out.mounted = IsMounted and Yes(IsMounted()) or false
	out.flying = IsFlying and Yes(IsFlying()) or false
	out.swimming = IsSwimming and Yes(IsSwimming()) or false
	local inside, kind = IsInInstance()
	if Yes(inside) then out.instance = Text(kind) or true end
	return out
end

-- T:Window(name, info): a frame (by its global name) to count as a window: info { interaction?, esc? }. One open
-- already is read (a change)
function T:Window(name, info)
	if type(name) ~= "string" then error("UITree:Window(name, info): name is a frame's global name", 2) end
	T.registry[name] = type(info) == "table" and info or {}
	R.names = nil
	if guide.active and name:find("^[A-Za-z0-9_]+$") then p:Poke("window." .. name, "T:Window") end
end

-- T:Panel (Tree.lua) as it was, and a panel declared after the load hooked at once: one open already is held (its
-- cells and the messages: Changes.lua)
if T.Panel ~= T.panelWrap then T.panelOwn = T.Panel end   -- (a hot reload of this file alone: not wrapped twice)
function T.panelWrap(self, name, fn)
	T.panelOwn(self, name, fn)
	R.HookPanels()
	if T.PanelMoved then T.PanelMoved() end
end
T.Panel = T.panelWrap

R.HookAll()

-- a hot reload (the guide's files run again): Tree.lua's file defined its machine anew, which ended the run under way;
-- the watching starts again as things are (the option, the holders and a lease Tree.lua kept from the file before)
if guide.active and T.Refresh then T:Refresh() end
