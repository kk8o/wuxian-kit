-- 界面树的状态槽 (part of 界面指引): small state machines that hold only facts of the game, each moved by its own
-- events and hooks (a timer only for hover, which no event tells): soft, interaction, windows, menu, popup, focus,
-- cursor, hover, tooltip. Every change goes to the
-- numbered stream (Changes.lua, T:Push). T:State() reads them all at once; the agent's guide.state is that.
--
--   soft         what the game marks for interacting (T:Interact)            PLAYER_SOFT_INTERACT_CHANGED
--   interaction  { type, code, unit }: the game's interaction with an NPC     PLAYER_INTERACTION_MANAGER_FRAME_SHOW / HIDE
--   windows      the registered windows open, first opened first; a window   their OnShow / OnHide; PanelTemplates_SetTab;
--                with a T:Panel also keeps its own choice (state)              its choice: see Choices below
--   menu         { open = true }                                              the menu manager's Open / Close methods
--   popup        { which, text? }: the confirm dialog on top                  StaticPopup1-4 OnShow / OnHide
--   focus        { path }: the edit box that has the keyboard                 OnEditFocusGained / Lost of the windows' boxes and the chat's, read the frame after
--   cursor       { type, id? }: what the cursor holds                         CURSOR_CHANGED
--   hover        { path, ref, window? } or { world, unit? }: what the mouse is on, while watched    GetMouseFoci, asked
--   tooltip      { owner?, kind?, id?, unit?, lines, rect?, secret? }: what GameTooltip shows    its Show, OnHide; the tooltip
--                data's post call
--
-- A slot with nothing is false. At load, when the guide is turned on and at PLAYER_ENTERING_WORLD every slot is read
-- from the game as it is (no change is recorded then: nothing moved, we only looked).
--
-- While the stream does not record (T:Recording, Changes.lua: nobody reads it, waits on it or watches) the slots still
-- follow their events, but a change is no item (T.Unrecorded counts it lost), and the four that move all the time are
-- not read at all: tooltip (each tooltip shown), soft (each NPC the character turns to), focus (each box typed in) and
-- hover (read only while watched, its ticker runs only then). They are marked stale and read when asked: T:State,
-- T:Soft, guide.state, and as soon as somebody starts recording (T.Fresh).
--
-- Hooks are hooksecurefunc / HookScript only, and they only record: Blizzard's panels behave as they would without
-- us (anything more taints them). A hook cannot be taken back: while the guide is off they do nothing, and turning it
-- on again reads every slot anew. A yes / no of a frame may be a secret value: it goes through Yes(), as in Tree.lua.
local Kit = WuxianKit
local T = Kit.UITree
local guide = Kit:Extension("guide")

local L = Kit:Words {
	zhCN = { STATE = "界面状态" },
	enUS = { STATE = "UI state" },
}

local isS = issecretvalue or function() return false end
local function Yes(v) return not isS(v) and v and true or false end
local function Live(f) return T.Live(f) and true or false end

local S = { soft = false, interaction = false, windows = {}, menu = false, popup = false, focus = false, cursor = false,
	hover = false, tooltip = false }
T.state = S
T.registry = T.registry or {}        -- name -> { interaction?, esc? }: frames T:Window made windows

-- the interaction a window belongs to (by the names of Enum.PlayerInteractionType); T:Window's info may add more
local INTERACTION = { MerchantFrame = "Merchant", MailFrame = "MailInfo", OpenMailFrame = "MailInfo",
	AuctionHouseFrame = "Auctioneer", BankFrame = "Banker", GuildBankFrame = "GuildBanker", ClassTrainerFrame = "Trainer",
	TaxiFrame = "TaxiNode", FlightMapFrame = "TaxiNode", GossipFrame = "Gossip", QuestFrame = "QuestGiver",
	TradeFrame = "TradePartner", StableFrame = "StableMaster" }
local POPUPS = 4

-- two plain values alike (tables by their fields): a slot set to what it holds already is no change
local function Same(a, b)
	if a == b then return true end
	if type(a) ~= "table" or type(b) ~= "table" then return false end
	for k, v in pairs(a) do
		if not Same(v, b[k]) then return false end
	end
	for k in pairs(b) do
		if a[k] == nil then return false end
	end
	return true
end

local function Recording() return T.Recording ~= nil and T:Recording() end

-- a change: an item of the stream while it records, else only counted
local function Push(slot, from, to, extra)
	if not T.Push then return end
	if Recording() then T:Push(slot, from, to, extra) elseif T.Unrecorded then T.Unrecorded() end
end

-- the slots not read while the stream does not record (their readers are below): slot -> true while stale. Each
-- event skipped counts as a change not recorded (it likely was one)
local stale, readers = {}, {}
local function Skip(slot)
	stale[slot] = true
	if T.Unrecorded then T.Unrecorded() end
end

-- a slot takes a value; a different one is a change (quiet: a look at the game as it is, not recorded). by: what moved
-- it (an event's name, a hook's), kept in the change as `by`
local function Set(slot, value, quiet, by)
	if value == nil then value = false end
	stale[slot] = nil
	local was = S[slot]
	if Same(was, value) then return end
	S[slot] = value
	if not quiet then Push(slot, was, value, by and { by = by } or nil) end
end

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

------------------------------------------------------------------------------------------------------------------------
-- paths (T:Path is Tree.lua's; until it is there, the same rule here: a global name, a parent's field, the nth child)

local function Fallback(f)
	local tail = ""
	for _ = 1, 40 do
		local n = NameOf(f)
		if n then return n .. tail end
		local p = f:GetParent()
		if not p or p:IsForbidden() then return end
		local key
		for k, v in pairs(p) do
			if type(k) == "string" and not isS(v) and v == f then
				key = k
				break
			end
		end
		if key then
			tail = "." .. key .. tail
		else
			local kids, at = { p:GetChildren() }, 0
			for i = 1, #kids do
				if kids[i] == f then
					at = i
					break
				end
			end
			tail = "[" .. at .. "]" .. tail
		end
		f = p
	end
end

local function PathOf(f)
	if T.Path then
		local ok, p = pcall(T.Path, T, f)
		if ok and type(p) == "string" then return p end
	end
	local ok, p = pcall(Fallback, f)
	return ok and p or nil
end

------------------------------------------------------------------------------------------------------------------------
-- soft, interaction, cursor

local function ReadSoft()
	local ok, it = pcall(T.Interact, T)
	return ok and it or false
end

local typeNames                              -- code -> name of Enum.PlayerInteractionType (made once: the enum is fixed)
local function TypeName(code)
	if not typeNames then
		local e = Enum and Enum.PlayerInteractionType
		if type(e) ~= "table" then return end
		typeNames = {}
		for name, v in pairs(e) do
			if type(v) == "number" and (not typeNames[v] or name < typeNames[v]) then typeNames[v] = name end
		end
	end
	return typeNames[code]
end

-- who the interaction is with: the unit "npc" (an NPC, or what the game puts there for a thing of the world)
local function Partner()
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

local function Interaction(code)
	return { type = TypeName(code), code = code, unit = Partner() }
end

-- the interaction going on, asked type by type. Gossip goes on beside the panel it led to (a merchant's chat, then
-- its goods): another type wins over it
local function ReadInteraction()
	local e = Enum and Enum.PlayerInteractionType
	local ask = C_PlayerInteractionManager and C_PlayerInteractionManager.IsInteractingWithNpcOfType
	if type(e) ~= "table" or type(ask) ~= "function" then return false end
	local codes, seen = {}, {}
	for _, v in pairs(e) do
		if type(v) == "number" and v > 0 and not seen[v] then
			seen[v] = true
			codes[#codes + 1] = v
		end
	end
	table.sort(codes)
	local pick
	for _, c in ipairs(codes) do
		local ok, yes = pcall(ask, c)
		if ok and Yes(yes) then
			if c ~= e.Gossip then
				pick = c
				break
			end
			pick = pick or c
		end
	end
	return pick and Interaction(pick) or false
end

-- the first two values of GetCursorInfo: what kind of thing the cursor holds, and its id (an item's, money's amount ...)
local function ReadCursor()
	if type(GetCursorInfo) ~= "function" then return false end
	local ok, kind, id = pcall(GetCursorInfo)
	if not ok or kind == nil then return false end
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
-- focus

local function ReadFocus(except)
	local f = type(GetCurrentKeyBoardFocus) == "function" and GetCurrentKeyBoardFocus()
	if type(f) ~= "table" or f == except or type(f.IsForbidden) ~= "function" or f:IsForbidden() then return false end
	return { path = PathOf(f) }
end

-- a box took or let go of the keyboard: the slot is read the frame after, as the game has it then (by the last one
-- heard). The keyboard passed from box to box, or taken and let go within one frame (the chat's box, ten times at a
-- login), is one change or none
local focusBy
local function FocusSoon(by)
	if not guide.active then return end
	if not Recording() then return Skip("focus") end
	local first = focusBy == nil
	focusBy = by
	if not first then return end
	C_Timer.After(0, function()
		local why = focusBy
		focusBy = nil
		if guide.active then Set("focus", ReadFocus(), false, why) end
	end)
end

local function Gained() FocusSoon("OnEditFocusGained") end

local Choices
local function Lost()
	FocusSoon("OnEditFocusLost")
	if guide.active and Choices then Choices("OnEditFocusLost", true) end
end

local boxes = setmetatable({}, { __mode = "k" })     -- edit boxes whose focus is heard
local walked = setmetatable({}, { __mode = "k" })    -- windows whose edit boxes were looked for (once, at first show)

local function HookBox(f)
	if boxes[f] then return end
	boxes[f] = true
	f:HookScript("OnEditFocusGained", Gained)
	f:HookScript("OnEditFocusLost", Lost)
end

-- the chat's input boxes (ChatFrame1EditBox ...): in no registered window, yet the box a player types in most
local function HookChat()
	for i = 1, tonumber(NUM_CHAT_WINDOWS) or 10 do
		local f = FrameOf("ChatFrame" .. i .. "EditBox")
		if f and f:GetObjectType() == "EditBox" then HookBox(f) end
	end
end

-- a window's frames are looked through for edit boxes a few hundred a frame (a big window has thousands: the auction
-- house's first show would stall on them), at most 3000 a window. A box focused before its turn came is read when
-- the slot is asked (ReadFocus asks the game, not the hooks)
local WALK_STEP, WALK_MOST, WALK_DEPTH = 250, 3000, 14
local queue, depths, qHead, qTail, walking = {}, {}, 1, 0, false    -- (taken from the head: # has holes there)
local budget = setmetatable({}, { __mode = "k" })    -- frame -> its window, whose count of frames looked at is kept here
local counts = setmetatable({}, { __mode = "k" })

local function Queue(f, depth, root)
	qTail = qTail + 1
	queue[qTail], depths[qTail] = f, depth
	budget[f] = root
end

local function Step(f, depth, root)
	if counts[root] > WALK_MOST or f:IsForbidden() then return end
	if f:GetObjectType() == "EditBox" then HookBox(f) end
	if depth >= WALK_DEPTH then return end
	local kids = { f:GetChildren() }
	for i = 1, #kids do Queue(kids[i], depth + 1, root) end
end

local function Walk()
	walking = false
	local done = 0
	while qHead <= qTail and done < WALK_STEP do
		local f, depth = queue[qHead], depths[qHead]
		queue[qHead], depths[qHead] = nil, nil
		qHead = qHead + 1
		local root = budget[f] or f
		counts[root] = (counts[root] or 0) + 1
		done = done + 1
		local ok, err = pcall(Step, f, depth, root)
		if not ok then geterrorhandler()(err) end
	end
	if qHead > qTail then
		queue, depths, qHead, qTail = {}, {}, 1, 0
	elseif C_Timer then
		walking = true
		C_Timer.After(0, Walk)
	end
end

local function HookBoxes(root)
	if walked[root] then return end
	walked[root] = true
	Queue(root, 0, root)
	if not walking then Walk() end
end

------------------------------------------------------------------------------------------------------------------------
-- windows

local function Special(name)
	if type(UISpecialFrames) ~= "table" then return false end
	for _, n in ipairs(UISpecialFrames) do
		if n == name then return true end
	end
	return false
end

local function Attr(f, key)
	if type(f.GetAttribute) ~= "function" then return end
	local ok, v = pcall(f.GetAttribute, f, key)
	if ok and not isS(v) then return v end
end

-- a panel's tabs: { selected (false: unknown), of, names (each tab button's text, false when it has none) }
local function Tabs(f, name)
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
		local a = Attr(f, "UIPanelLayout-area")
		if type(a) == "string" then out.area = a end
	end
	if panel or Attr(f, "UIPanelLayout-defined") or (reg and reg.esc)
		or (name and (Special(name) or name:match("^StaticPopup%d+$") or name:match("^ContainerFrame%d+$")
			or name == "ContainerFrameCombinedBags")) then
		out.esc = true
	end
	out.tabs = Tabs(f, name)
	return out
end

-- a window as the slot holds it: { name, interaction?, area?, esc, tab?, state? } (state: its own choice, as its
-- T:Panel reads it: the auction house's category, search, filters)
local function Entry(f, name)
	local info = T.WindowInfo(f) or { esc = false }
	local choice = T.PanelState and T.PanelState(f) or nil
	if type(choice) == "table" and next(choice) == nil then choice = nil end
	return { name = name, interaction = info.interaction, area = info.area, esc = info.esc,
		tab = info.tabs and info.tabs.selected or nil, state = choice }
end

local function IndexOf(name)
	for i, w in ipairs(S.windows) do
		if w.name == name then return i end
	end
end

local Poll
local function Opened(f, name, quiet, by)
	if IndexOf(name) then return end
	HookBoxes(f)
	local e = Entry(f, name)
	S.windows[#S.windows + 1] = e
	if e.state then Poll() end
	if not quiet then Push("windows", false, e, { name = name, by = by }) end
end

local function Closed(name, by)
	local i = IndexOf(name)
	if not i then return end
	local e = table.remove(S.windows, i)
	Push("windows", e, false, { name = name, by = by })
end

-- a window's entry read anew (its tab or its choice changed, T:Window told more): one change when it differs
local function Renew(f, name, by)
	local i = IndexOf(name)
	if not i then return end
	local old, new = S.windows[i], Entry(f, name)
	if Same(old, new) then return end
	S.windows[i] = new
	Push("windows", old, new, { name = name, by = by })
end

local hooked = {}                            -- name -> the frame its OnShow / OnHide are hooked on

-- a window's own choice changes with no event: read again those that have a T:Panel after a mouse button goes up (next
-- frame: the click's own work is done), when an edit box lets go of the keyboard, each second while one is open, and
-- when guide.state is asked. Not while the player types in that window (each letter would be a change): the box
-- letting go reads it
local CHOICE_EVERY = 1

local function Typing(f)
	local box = type(GetCurrentKeyBoardFocus) == "function" and GetCurrentKeyBoardFocus()
	for _ = 1, 30 do
		if type(box) ~= "table" or type(box.GetParent) ~= "function" then return false end
		if box == f then return true end
		box = box:GetParent()
	end
	return false
end

-- a hook reads on the next frame; a read nobody's doing asks for meanwhile (guide.state: the guide's own panels ask it
-- as they redraw; the poll) is that hook's: it takes its by (seen in the game: with the panels open every purchase
-- step came by guide.state). An event's read keeps its own
local pending
local PASSIVE = { ["guide.state"] = true, poll = true }
function T.Pending(by) pending = by end

function Choices(by, typing)
	if pending and (PASSIVE[by] or by == pending) then by, pending = pending, nil end
	if not guide.active or type(T.panels) ~= "table" then return end
	for i = 1, #S.windows do
		local w = S.windows[i]
		local f = w and hooked[w.name]
		if f and T.panels[w.name] and Live(f) and (typing or not Typing(f)) then Renew(f, w.name, by) end
	end
end
T.Choices = Choices

-- T.PanelOpen(): whether a window with a T:Panel is open (the auction house, the mailbox, a merchant): its adapter
-- reads the red lines and the chat's (Changes.lua reads them then, recording or not)
function T.PanelOpen()
	if type(T.panels) ~= "table" then return false end
	for i = 1, #S.windows do
		if T.panels[S.windows[i].name] then return true end
	end
	return false
end

-- the poll runs only while a window with a T:Panel is open, and reads only while the stream records: nobody hears its
-- changes otherwise, and guide.state reads the choices when asked (12-05: at the auction house it made WuxianKit
-- allocate about 9 KB a second with nobody listening)
local poll
function Poll()
	if poll or not (C_Timer and C_Timer.NewTicker) then return end
	poll = C_Timer.NewTicker(CHOICE_EVERY, function()
		for _, w in ipairs(S.windows) do
			if type(T.panels) == "table" and T.panels[w.name] then
				if Recording() then Choices("poll") end
				return
			end
		end
		poll:Cancel()
		poll = nil
	end)
end

-- hooks a registered window: the frame, and whether it was hooked just now
local function Hook(name)
	local f = FrameOf(name)
	if not f or hooked[name] == f then return f, false end
	hooked[name] = f
	f:HookScript("OnShow", function(self)
		if guide.active then Opened(self, name, false, "OnShow") end
	end)
	f:HookScript("OnHide", function(self)
		if not guide.active then return end
		-- OnHide also comes when only a parent hid (the whole UI put away with Alt+Z): the window is still open
		if Yes(self:IsShown()) then return end
		Closed(name, "OnHide")
	end)
	return f, true
end

-- every registered window's name: the game's panels, its special frames, the bags, the built-in table, T:Window's
local function Names()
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
	return out
end

-- the windows open now: those listed keep their order, those found open are added after them
local function ReadWindows()
	local list = {}
	for _, w in ipairs(S.windows) do
		local f = hooked[w.name]
		if f and Live(f) then list[#list + 1] = Entry(f, w.name) end
	end
	local function listed(name)
		for _, w in ipairs(list) do
			if w.name == name then return true end
		end
	end
	for _, name in ipairs(Names()) do
		local f = hooked[name]
		if f and Live(f) and not listed(name) then
			HookBoxes(f)
			list[#list + 1] = Entry(f, name)
		end
	end
	for i = #S.windows, 1, -1 do S.windows[i] = nil end
	for i, w in ipairs(list) do
		S.windows[i] = w
		if w.state then Poll() end
	end
end

------------------------------------------------------------------------------------------------------------------------
-- menu and popup

local menuHooked = false
local menus = setmetatable({}, { __mode = "k" })     -- menu frames whose OnHide is heard

local MenuMoved
local function ReadMenu()
	local m = T:Menu()
	if m and not menus[m] and type(m.HookScript) == "function" then
		menus[m] = true
		m:HookScript("OnHide", function() MenuMoved("OnHide") end)   -- a menu closed by a click elsewhere, without CloseMenu
	end
	-- visible, not only shown: a menu may close by its parent hiding, and a child stays "shown" then
	return m and Yes(m:IsVisible()) and { open = true } or false
end
-- read now, and once more next frame: when a menu hides (a click elsewhere), the manager still holds it as open until it
-- has finished closing (seen in the game: the slot stayed open while IsAnyMenuOpen said no)
local later = false
function MenuMoved(by)
	if not guide.active then return end
	Set("menu", ReadMenu(), false, by)
	if not later and C_Timer then
		later = true
		C_Timer.After(0, function()
			later = false
			if guide.active then Set("menu", ReadMenu(), false, "next frame") end
		end)
	end
end

local function HookMenu()
	if menuHooked then return end
	local mgr = Menu and type(Menu.GetManager) == "function" and Menu.GetManager()
	if type(mgr) ~= "table" then return end
	menuHooked = true
	for _, m in ipairs({ "OpenMenu", "OpenContextMenu", "CloseMenu", "CloseMenus" }) do
		if type(mgr[m]) == "function" then hooksecurefunc(mgr, m, function() MenuMoved("Menu." .. m) end) end
	end
end

local popOrder = {}                          -- the confirm dialogs showing, the latest last
local popHooked = {}

local function PopupValue(f)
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
local function ReadPopup()
	for i = #popOrder, 1, -1 do
		if Live(popOrder[i]) then return PopupValue(popOrder[i]) end
	end
	for i = 1, POPUPS do
		local f = FrameOf("StaticPopup" .. i)
		if f and Live(f) then return PopupValue(f) end
	end
	return false
end

local function Unorder(f)
	for i = #popOrder, 1, -1 do
		if popOrder[i] == f then table.remove(popOrder, i) end
	end
end

local function HookPopups()
	for i = 1, POPUPS do
		local f = FrameOf("StaticPopup" .. i)
		if f and not popHooked[f] then
			popHooked[f] = true
			f:HookScript("OnShow", function(self)
				if not guide.active then return end
				Unorder(self)
				popOrder[#popOrder + 1] = self
				Set("popup", ReadPopup(), false, "OnShow")
			end)
			f:HookScript("OnHide", function(self)
				if not guide.active or Yes(self:IsShown()) then return end
				Unorder(self)
				Set("popup", ReadPopup(), false, "OnHide")
			end)
		end
	end
	-- a dialog already showing may be given another kind or text without hiding first
	if not popHooked.show and type(StaticPopup_Show) == "function" then
		popHooked.show = true
		hooksecurefunc("StaticPopup_Show", function()
			if guide.active then Set("popup", ReadPopup(), false, "StaticPopup_Show") end
		end)
	end
end

------------------------------------------------------------------------------------------------------------------------
-- hooking and reading it all

------------------------------------------------------------------------------------------------------------------------
-- hover, tooltip

-- hover: what the mouse is on, while the UI is watched. No event says the mouse moved onto another frame: the frame
-- under it (the deepest, not the guide's own) is asked ten times a second, and counts once the mouse stayed on it a
-- little, so sweeping across a bag is not a change per slot. { path, ref, window? } on the UI; over the world
-- { world = true, unit? } when a unit is there (the mouseover), else false
local HOVER_EVERY, HOVER_STAY = 0.1, 0.15
local hovered, candidate, candidateAt = nil, nil, 0

local function Unit(u)
	if not (UnitExists and Yes(UnitExists(u))) then return end
	local out = {}
	if UnitGUID and T.Guid then out.kind, out.id = T.Guid(UnitGUID(u)) end
	local name = UnitName and UnitName(u)
	if name == nil or isS(name) then out.secret = true else out.name = name end
	return out
end

local function HoverValue(f)
	if f == nil then return false end
	if f == WorldFrame then
		local unit = Unit("mouseover")
		return unit and { world = true, unit = unit } or false
	end
	local v = { path = PathOf(f) }
	if T.Ref then v.ref = T:Ref(f) end
	local root = T.Root and T:Root(f)
	if root and T.Name then v.window = T:Name(root) end
	return v
end

local function Hover()
	if not guide.active then return end
	local W = T.watch
	if not (W and W.on) then
		candidate, hovered = nil, nil
		if S.hover then Set("hover", false, false, "watch off") end
		return
	end
	local f = T.Hovered and T:Hovered() or nil
	-- over the world GetMouseFoci may name no frame at all; a unit under the mouse says it is the world
	if f == nil and UnitExists and Yes(UnitExists("mouseover")) then f = WorldFrame end
	local now = GetTime()
	if f ~= candidate then
		candidate, candidateAt = f, now
		return
	end
	if now - candidateAt < HOVER_STAY then return end
	if f == hovered and f ~= WorldFrame then return end          -- over the world the unit there may change
	hovered = f
	Set("hover", HoverValue(f), false, "GetMouseFoci")
end
-- the ticker runs only while the tree watches (Tree.lua's Start / Stop call T.Watching); stopped, the slot is false
local hoverTicker
function T.Watching(on)
	if on and not hoverTicker and C_Timer and C_Timer.NewTicker then
		hoverTicker = C_Timer.NewTicker(HOVER_EVERY, Hover)
	elseif not on and hoverTicker then
		hoverTicker:Cancel()
		hoverTicker = nil
		Hover()                                      -- the slot goes false ("watch off")
	end
end

-- tooltip: what GameTooltip shows (the game's own tooltip; it is drawn above the windows and is no window of the
-- tree). { owner? (the path of the frame it is about), kind? (Enum.TooltipDataType's name: Item, Spell, Unit ...), id?,
-- unit? { kind, id } (a unit's), lines (its texts; a line's right side after a tab), rect? { x, y, w, h } (where it is,
-- in pixels as the tree's), secret? (some text unreadable) }.
-- Read once it stayed 0.15 s (several calls build one tooltip; one sweeping the mouse over a crowd or a bag shows a
-- tooltip each frame: only the one it stops on is a change); hidden: false
local TIP_LINES = 30
local tipKinds

local function TipKind(code)
	if not tipKinds then
		tipKinds = {}
		for k, v in pairs(Enum and Enum.TooltipDataType or {}) do tipKinds[v] = k end
	end
	return tipKinds[code]
end

local function ReadTooltip()
	local tip = GameTooltip
	if type(tip) ~= "table" or type(tip.IsShown) ~= "function" or not Yes(tip:IsShown()) then return false end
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
			if type(data.type) == "number" and not isS(data.type) then v.kind = TipKind(data.type) end
			if type(data.id) == "number" and not isS(data.id) then v.id = data.id end
			if type(data.guid) == "string" and not isS(data.guid) and T.Guid then
				local kind, id = T.Guid(data.guid)
				v.unit = { kind = kind, id = id }
			end
		end
	end
	local n = type(tip.NumLines) == "function" and tip:NumLines() or 0
	if isS(n) or type(n) ~= "number" then n = 0 end
	for i = 1, math.min(n, TIP_LINES) do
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

local TIP_STAY = 0.15
local tipGen = 0
local function Tip(by)
	if not guide.active then return end
	if not Recording() then                        -- not read: guide.state reads it when asked
		tipGen = tipGen + 1
		return Skip("tooltip")
	end
	tipGen = tipGen + 1
	local gen = tipGen
	C_Timer.After(TIP_STAY, function()
		if gen == tipGen and guide.active then Set("tooltip", ReadTooltip(), false, by) end
	end)
end
if type(GameTooltip) == "table" and type(GameTooltip.HookScript) == "function" then
	hooksecurefunc(GameTooltip, "Show", function() Tip("GameTooltip:Show") end)
	GameTooltip:HookScript("OnHide", function()
		tipGen = tipGen + 1
		if not guide.active then return end
		if Recording() then
			Set("tooltip", false, false, "OnHide")
		elseif S.tooltip or stale.tooltip then
			S.tooltip, stale.tooltip = false, nil
			if T.Unrecorded then T.Unrecorded() end
		end
	end)
end
if type(TooltipDataProcessor) == "table" and type(TooltipDataProcessor.AddTooltipPostCall) == "function"
	and TooltipDataProcessor.AllTypes ~= nil then
	TooltipDataProcessor.AddTooltipPostCall(TooltipDataProcessor.AllTypes, function(tip)
		if tip == GameTooltip then Tip("TooltipDataProcessor") end
	end)
end

-- hooks what is there to hook (a load-on-demand panel once its addon loaded). quiet: only hook; else a window that
-- turns out to be open already is a change (it opened before we could hear it)
local function HookAll(quiet)
	HookMenu()
	HookPopups()
	HookChat()
	for _, name in ipairs(Names()) do
		local f, new = Hook(name)
		if new and not quiet and guide.active and Live(f) then Opened(f, name, false, "ADDON_LOADED") end
	end
end

-- every slot from the game as it is now; not recorded
local function Resync()
	HookAll(true)
	S.soft = ReadSoft()
	S.interaction = ReadInteraction()
	ReadWindows()
	S.menu = ReadMenu()
	for i = #popOrder, 1, -1 do popOrder[i] = nil end
	S.popup = ReadPopup()
	S.focus = ReadFocus()
	S.cursor = ReadCursor()
	S.hover, hovered, candidate = false, nil, nil
	S.tooltip = ReadTooltip()
	for k in pairs(stale) do stale[k] = nil end
end

if type(PanelTemplates_SetTab) == "function" then
	hooksecurefunc("PanelTemplates_SetTab", function(f)
		if not guide.active then return end
		local name = NameOf(f)
		if name and hooked[name] == f then Renew(f, name, "PanelTemplates_SetTab") end
	end)
end

local function Valid(event) return not C_EventUtils or C_EventUtils.IsEventValid(event) end

local entered = false                       -- the first PLAYER_ENTERING_WORLD came: loading is over
guide:On("PLAYER_ENTERING_WORLD", function()
	entered = true
	Resync()
end)
-- a load-on-demand panel (the auction house, the trainer ...) is there once its addon loaded; while the UI still loads,
-- what is found open is the state as it is, no change
guide:On("ADDON_LOADED", function() HookAll(not entered) end)
-- read once here (T:Interact probes the cursor's texture) and handed to the watching (Tree.lua's Near)
if Valid("PLAYER_SOFT_INTERACT_CHANGED") then
	guide:On("PLAYER_SOFT_INTERACT_CHANGED", function()
		if not Recording() then return Skip("soft") end
		local soft = ReadSoft()
		Set("soft", soft, false, "PLAYER_SOFT_INTERACT_CHANGED")
		if T.Near then T.Near(soft) end
	end)
end
if Valid("PLAYER_INTERACTION_MANAGER_FRAME_SHOW") then
	guide:On("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", function(_, _, code)
		if type(code) == "number" then Set("interaction", Interaction(code), false, "PLAYER_INTERACTION_MANAGER_FRAME_SHOW") end
	end)
end
if Valid("PLAYER_INTERACTION_MANAGER_FRAME_HIDE") then
	-- only the interaction it names ends: a new one may have begun before the old one's HIDE
	guide:On("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", function(_, _, code)
		if S.interaction and (code == nil or S.interaction.code == code) then Set("interaction", false, false, "PLAYER_INTERACTION_MANAGER_FRAME_HIDE") end
	end)
end
if Valid("CURSOR_CHANGED") then
	guide:On("CURSOR_CHANGED", function() Set("cursor", ReadCursor(), false, "CURSOR_CHANGED") end)
end
-- only a window with a T:Panel has a choice to read: no timer for the camera's mouse
if Valid("GLOBAL_MOUSE_UP") then
	local function Up() Choices("GLOBAL_MOUSE_UP") end
	guide:On("GLOBAL_MOUSE_UP", function()
		if guide.active and T.PanelOpen() then C_Timer.After(0, Up) end
	end)
end

-- the guide turned on again: what happened while it was off was not heard, so every slot is read anew
Kit:On("kit.extension", function(_, d)
	if type(d) == "table" and d.id == "guide" and d.on then Resync() end
end)

------------------------------------------------------------------------------------------------------------------------
-- the interface

-- the stale slots read now, quietly (they were not followed: no change is recorded for what moved meanwhile)
readers.tooltip, readers.soft, readers.focus = function() return ReadTooltip() end, ReadSoft, function() return ReadFocus() end
function T.Fresh()
	if not next(stale) then return end
	for slot in pairs(stale) do
		stale[slot] = nil
		if guide.active then S[slot] = readers[slot]() end
	end
end

-- T:State(): every slot now, and the number of the last change
function T:State()
	T.Fresh()
	if T.Told then T.Told() end
	local wins = {}
	for i, w in ipairs(S.windows) do wins[i] = w end
	return { seq = T.seq or 0, soft = S.soft, interaction = S.interaction, windows = wins, menu = S.menu, popup = S.popup,
		focus = S.focus, cursor = S.cursor, hover = S.hover, tooltip = S.tooltip }
end

function T:Soft()
	if stale.soft then T.Fresh() end
	return S.soft
end
function T:Interaction() return S.interaction end

-- a number of the game, rounded, or nil (none, or secret: the game hides it inside instances)
local function Num(v, places)
	if v == nil or isS(v) or type(v) ~= "number" then return nil end
	local m = 10 ^ (places or 0)
	return math.floor(v * m + 0.5) / m
end

-- T:Player(): where the player is and faces, read now (not a slot: it changes all the time a player moves, and no event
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

-- T:Window(name, info): a frame (by its global name) to count as a window: info { interaction?, esc? }. A frame not
-- made yet is hooked when an addon loads; one open already joins the slot (a change)
function T:Window(name, info)
	if type(name) ~= "string" then error("UITree:Window(name, info): name is a frame's global name", 2) end
	T.registry[name] = type(info) == "table" and info or {}
	local f = Hook(name)
	if f and guide.active and Live(f) then
		if IndexOf(name) then Renew(f, name, "T:Window") else Opened(f, name, false, "T:Window") end
	end
end

guide:See("state", { title = L"STATE", args = {},
	doc = "the UI's state now, one slot each (false: none): soft (what the game marks for interacting, as guide.tree's "
		.. "interact), interaction {type (Enum.PlayerInteractionType's name: Merchant, MailInfo, Auctioneer, Banker, "
		.. "Gossip, QuestGiver, TaxiNode, Trainer ...), code, unit {guid?, name?, kind?, id?}}, windows (the registered "
		.. "windows open, first opened first: {name, interaction?, area?, esc (Escape closes it), tab?, state? (the "
		.. "window's own choice, as guide.tree's state: the auction house's search, category, filters, results, auctions, buy, sell; the mailbox's inbox, open, take; the merchant's buyback, deal "
		.. "...)}; "
		.. "empty: none), "
		.. "menu {open}, popup {which, text?} (the confirm dialog on top), focus {path} (the edit box with the keyboard: a window's or the chat's), "
		.. "cursor {type, id?} (what the cursor holds: GetCursorInfo's first two values), hover (what the mouse is on, "
		.. "only while the UI is watched: {path, ref, window?}; over the world {world, unit? {kind, id, name?}}), "
		.. "tooltip (what the game's tooltip shows: {owner? (the path it is about), kind? (Item, Spell, Unit ...), id?, "
		.. "unit?, lines (texts; a right side after a tab), rect? [x, y, w, h] (pixels), secret?}). seq: the number of the last "
		.. "change; guide.changes gives what follows it. player: read now {map, zone, subzone?, x, y (the map's "
		.. "0-100), facing (radians, 0 north, growing to the left), world {x north, y west, map} (yards), moving, speed, "
		.. "mounted, flying, swimming, instance?}; inside instances the game may hide some",
	run = function()
		T:Keep()                                     -- its seq is where the reader's guide.changes starts: record from now
		Choices("guide.state", true)
		local out = T:State()
		out.player = T:Player()
		return out
	end })

Resync()
