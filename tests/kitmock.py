"""A mock WoW client for WuxianKit under Lua 5.1 (lupa): BASE is the client itself (time and timers, frames and their
events and OnUpdate (one frame drawn at the end of each __run(dt)), the chat frame, the error handler), KIT what the core and its extensions use of the WoW API (settings, chat,
addon messages, addon management over a list of installed addons, combat, items and spells, secret values; key
bindings, macros, Edit Mode, talents, gear, bags, C_EncodingUtil and what Sense reads, each as the client behaves: a
macro, a layout put in use, a talent loadout, gear show a moment later). Session is
one UI session: WuxianKit loaded from this repo, the fixtures in tests/fixtures/ installed beside it.

tests/test_agent.py runs KIT inside 无限工坊's own mock client (its tests.support.wowmock) instead, with the real WoWBridge."""
import shutil
import tempfile
from pathlib import Path

try:
    import lupa.lua51 as lupa
except ImportError:      # pragma: no cover
    lupa = None

REPO = Path(__file__).resolve().parents[1]
KIT_DIR = REPO / "WuxianKit"
FIXTURES = REPO / "tests" / "fixtures"
EVENTS = REPO / "tests" / "fixtures" / "client_events.txt"  # WuxianKit's own: a test elsewhere may point FIXTURES at its addons
_events = None


def client_events():
    """the game events the client knows: {name: True, or "restricted"} (tests/fixtures/client_events.txt: a name a line,
    one only Blizzard's code may register followed by "restricted")"""
    global _events
    if _events is None:
        known = {}
        for line in EVENTS.read_text(encoding="utf-8").splitlines():
            name, _, mark = line.strip().partition(" ")
            if name and not name.startswith("#"):
                known[name] = mark or True
        _events = known
    return _events

BASE = r"""
local py = ...
local clock = py.t0
local timers, frames, updaters = {}, {}, {}
function GetTime() return clock end
function time(t) if t then return os.time(t) end return math.floor(clock) end
date = os.date
C_Timer = {}
function C_Timer.After(d, fn) timers[#timers + 1] = { t = clock + d, fn = fn } end
function C_Timer.NewTicker(d, fn)
	local tk = { t = clock + d, fn = fn, every = d }
	timers[#timers + 1] = tk
	return { Cancel = function() tk.dead = true end }
end
function __run(dt)
	local target = clock + dt
	while true do
		local best, bi
		for i, tm in ipairs(timers) do
			if not tm.dead and (best == nil or tm.t < best.t) then best, bi = tm, i end
		end
		if not best or best.t > target then break end
		clock = best.t
		if best.every then best.t = best.t + best.every else table.remove(timers, bi) end
		best.fn()
	end
	clock = target
	-- a frame was drawn: the OnUpdate of each frame that shows, with the seconds since the one before
	for i = 1, #updaters do
		local f = updaters[i]
		local fn = f.scripts.OnUpdate
		if fn and f:IsVisible() then fn(f, dt) end
	end
end
function __load(src, name) local f, err = loadstring(src, name) return f, err end
-- debugstack([thread,] [start [, count1 [, count2]]]): the call stack as the client gives it, a line a level from start
-- (1: the function that calls it), count1 lines from the top and count2 from the bottom (12 and 10), "..." between
function debugstack(a, b, c, d)
	local co
	if type(a) == "thread" then co, a, b, c = a, b, c, d end
	local start, top, bottom = a or 1, b or 12, c or 10
	local tb
	if co then tb = debug.traceback(co, "", start - 1) else tb = debug.traceback("", start + 1) end
	local lines = {}
	for line in tb:gmatch("[^\n]+") do
		line = line:gsub("^%s+", "")
		if line ~= "" and line ~= "stack traceback:" then lines[#lines + 1] = line end
	end
	if #lines > top + bottom then
		local cut = {}
		for i = 1, top do cut[#cut + 1] = lines[i] end
		if bottom > 0 then
			cut[#cut + 1] = "..."
			for i = #lines - bottom + 1, #lines do cut[#cut + 1] = lines[i] end
		end
		lines = cut
	end
	return #lines > 0 and table.concat(lines, "\n") .. "\n" or ""
end
function __dump(v)
	if type(v) == "table" then
		local parts = {}
		for k, x in pairs(v) do
			local key = type(k) == "string" and ("[%q]"):format(k) or ("[" .. tostring(k) .. "]")
			parts[#parts + 1] = key .. "=" .. __dump(x)
		end
		return "{" .. table.concat(parts, ",") .. "}"
	elseif type(v) == "string" then
		return ("%q"):format(v)
	end
	return tostring(v)
end

local Region = {}
Region.__index = Region
local REGIONS = { Texture = true, FontString = true }
local function new(kind, parent)
	local r = setmetatable({ kind = kind, parent = parent, shown = true, scripts = {}, events = {} }, Region)
	if parent then
		local list = REGIONS[kind] and "__regions" or "__kids"
		parent[list] = parent[list] or {}
		table.insert(parent[list], r)
	end
	return r
end
for _, m in ipairs({ "SetFrameStrata", "SetFrameLevel", "SetToplevel", "SetClampedToScreen", "EnableMouse", "SetMovable",
	"RegisterForDrag", "RegisterForClicks", "SetAllPoints", "SetJustifyH", "SetJustifyV",
	"SetTexture", "SetTexCoord", "SetPushedTextOffset", "SetHighlightTexture", "SetIgnoreParentScale", "SetClipsChildren",
	"EnableMouseWheel", "SetAutoFocus", "SetFontObject", "SetTextInsets", "SetMaxLetters", "HighlightText" }) do
	Region[m] = function() end
end
function Region:SetMultiLine(on) self.multiline = on and true or false end
function Region:SetSize(w, h) self.w, self.h = w, h end
function Region:SetWidth(w) self.w = w end
function Region:SetHeight(h) self.h = h end
function Region:GetWidth() return self.w or 0 end
function Region:GetHeight() return self.h or 0 end
function Region:GetLeft() return self.left or 100 end
function Region:GetTop() return self.top or 700 end
function Region:GetBottom() return self.bottom or 600 end
-- its anchors (GetNumPoints / GetPoint, in the order set; one of the same point again takes its place), the last one
-- set also in .point; its scale, opacity and click insets (the window that runs proposals checks them before a run)
function Region:SetPoint(...)
	self.point = { ... }
	self.points = self.points or {}
	for i, p in ipairs(self.points) do
		if p[1] == self.point[1] then self.points[i] = self.point return end
	end
	table.insert(self.points, self.point)
end
function Region:ClearAllPoints() self.points = {} end
function Region:GetNumPoints() return #(self.points or {}) end
function Region:GetPoint(i)
	local p = (self.points or {})[i or 1]
	if p then return unpack(p) end
end
function Region:SetScale(v) self.scale = v end
function Region:GetScale() return self.scale or 1 end
function Region:GetAlpha() return self.alpha or 1 end
function Region:GetEffectiveAlpha()
	local a, r = 1, self
	while r do a, r = a * (r.alpha or 1), r.parent end
	return a
end
function Region:SetHitRectInsets(l, r, t, b) self.insets = { l, r, t, b } end
function Region:GetHitRectInsets() return unpack(self.insets or { 0, 0, 0, 0 }) end
function Region:SetParent(p) self.parent = p end
function Region:Show()
	local was = self.shown
	self.shown = true
	if not was and self.scripts.OnShow then self.scripts.OnShow(self) end
end
function Region:Hide()
	local was = self.shown
	self.shown = false
	if was and self.scripts.OnHide then self.scripts.OnHide(self) end
end
function Region:SetShown(v) if v then self:Show() else self:Hide() end end
function Region:IsShown() return self.shown end
-- the game events the client knows (py.events: tests/fixtures/client_events.txt, name -> true, or "restricted" for one
-- only Blizzard's code may register): another raises, as the client does; a restricted one is forbidden (not
-- registered, ADDON_ACTION_FORBIDDEN: __action_refused). A test may add one: __events_known[name] = true
__events_known = py.events
local function Known(e, verb)
	local k = __events_known and __events_known[e]
	if __events_known and k == nil then
		error(("Frame:%sEvent(): Attempt to %s unknown event %q"):format(verb, verb:lower(), tostring(e)), 3)
	end
	return k
end
function Region:RegisterEvent(e)
	if Known(e, "Register") == "restricted" then return __action_refused("FORBIDDEN", "RegisterEvent " .. e) end
	self.events[e] = true
	return true
end
function Region:UnregisterEvent(e)
	Known(e, "Unregister")
	self.events[e] = nil
end
C_EventUtils = { IsEventValid = function(e) return __events_known == nil or __events_known[e] ~= nil end }
function Region:UnregisterAllEvents() self.events = {} end
function Region:SetScript(k, fn)
	self.scripts[k] = fn
	if k == "OnUpdate" and fn and not self.__updates then
		self.__updates = true
		updaters[#updaters + 1] = self
	end
end
function Region:GetScript(k) return self.scripts[k] end
function Region:CreateTexture() return new("Texture", self) end
function Region:SetColorTexture(r, g, b, a) self.rgb = { r, g, b, a } end
function Region:SetVertexColor() end
function Region:CreateFontString() return new("FontString", self) end
function Region:SetText(t)                    -- (an edit box's OnTextChanged: not the player's input)
	self.text = t
	if self.kind == "EditBox" and self.scripts.OnTextChanged then self.scripts.OnTextChanged(self, false) end
end
function Region:GetText() if type(self.text) ~= "table" then return self.text end end   -- (f.text: a child kept by the addon)
function Region:SetTextColor(r, g, b, a) self.color = { r, g, b, a } end
-- a text's height: one line of 14; with __wrap (set by a test) a text wider than its width wraps, as in the client, a
-- line of 14 for each width's worth of it (GetStringWidth). The screen's height is UIParent's (UIParent:SetHeight)
function Region:SetWordWrap(on) self.nowrap = not on end
function Region:GetStringHeight()
	if not (__wrap and self.w and self.w > 0) or self.nowrap then return 14 end
	return 14 * math.max(1, math.ceil(self:GetStringWidth() / self.w))
end
function Region:SetFontString(fs) self.fontString = fs end
function Region:SetEnabled(v) self.enabled = v and true or false end
function Region:IsEnabled() return self.enabled ~= false end
function Region:SetChecked(v) self.checked = v and true or false end
function Region:GetChecked() return self.checked end
function Region:StartMoving() end
function Region:SetScrollChild(child) self.scrollChild = child end
function Region:HasFocus() return self.focus or false end
function Region:SetAlpha(a) self.alpha = a end
function Region:GetStringWidth() return #(self.text or "") * 7 end
function Region:IsVisible()
	local f = self
	while f do
		if not f.shown then return false end
		f = f.parent
	end
	return true
end
function Region:SetFocus() self.focus = true end
function Region:ClearFocus()
	local was = self.focus
	self.focus = false
	if was and self.scripts.OnEditFocusLost then self.scripts.OnEditFocusLost(self) end
end
function Region:SetVerticalScroll(v) self.scrollTop = v end
function Region:GetVerticalScroll() return self.scrollTop or 0 end
function Region:StopMovingOrSizing() end
function Region:SetHyperlinksEnabled(v) self.hyperlinks = v and true or false end
function Region:SetMouseMotionEnabled(v) self.motion = v and true or false end
function Region:GetObjectType() return self.kind end
function Region:GetName() return self.__name end
-- what the UI tree reads of a frame (Extensions/Guide/Tree.lua): its children and regions, its place (__rect = { left,
-- bottom, width, height } in UI units, set by a test; else from its size), its strata and level, whether it takes the
-- mouse, a texture's atlas, an id
function Region:GetChildren() return unpack(self.__kids or {}) end
function Region:GetRegions() return unpack(self.__regions or {}) end
function Region:GetParent() return self.parent end
function Region:IsForbidden() return self.forbidden or false end
function Region:GetRect()
	if self.__rect then return unpack(self.__rect) end
	return self.left or 100, self.bottom or 600, self.w or 0, self.h or 0
end
function Region:GetEffectiveScale()
	local v, r = 1, self
	while r do v, r = v * (r.scale or 1), r.parent end
	return v
end
function Region:SetFrameStrata(strata) self.strata = strata end
function Region:GetFrameStrata() return self.strata or (self.parent and self.parent:GetFrameStrata()) or "MEDIUM" end
function Region:SetFrameLevel(level) self.level = level end
function Region:GetFrameLevel()
	if self.level then return self.level end              -- as in the client: one above its parent's
	return self.parent and self.parent:GetFrameLevel() + 1 or 0
end
-- the strata in the order the client draws them; __above(a, b): whether a is drawn above b (and takes the mouse first
-- where both are): a later strata, or the same and a greater level. Raise: above every other frame in its strata
local STRATA = { BACKGROUND = 1, LOW = 2, MEDIUM = 3, HIGH = 4, DIALOG = 5, FULLSCREEN = 6, FULLSCREEN_DIALOG = 7, TOOLTIP = 8 }
function __above(a, b)
	local sa, sb = STRATA[a:GetFrameStrata()] or 3, STRATA[b:GetFrameStrata()] or 3
	if sa ~= sb then return sa > sb end
	return a:GetFrameLevel() > b:GetFrameLevel()
end
function Region:Raise()
	local strata, top = self:GetFrameStrata(), 0
	for _, f in ipairs(frames) do
		local under = f
		while under and under ~= self do under = under.parent end      -- (its own children go up with it)
		if not under and f:GetFrameStrata() == strata then top = math.max(top, f:GetFrameLevel()) end
	end
	if top >= self:GetFrameLevel() then self.level = top + 1 end
end
function Region:EnableMouse(on) self.mouse = on and true or false end
function Region:IsMouseEnabled() return self.mouse or false end
function Region:SetAtlas(atlas) self.atlas = atlas end
function Region:GetAtlas() return self.atlas end
function Region:SetID(id) self.id = id end
function Region:GetID() return self.id or 0 end
function Region:SetNonSpaceWrap() end
function Region:SetSpacing() end
-- a click: nothing on a disabled button; a check button turns over first (as in the client)
function Region:Click(which)
	if self.enabled == false then return end
	if self.kind == "CheckButton" then self.checked = not self.checked end
	if self.scripts.OnClick then self.scripts.OnClick(self, which or "LeftButton") end
end
-- the mouse: the frames under it (__foci, also GetMouseFoci); IsMouseOver: the frame or a part of it is one of them.
-- __MouseClick: a click with the mouse (on the frame, then its OnClick); Click alone is one from Lua (/click, :Click())
function Region:IsMouseOver()
	for _, r in ipairs(__foci or {}) do
		while r do
			if r == self then return true end
			r = r.parent
		end
	end
	return false
end
function Region:__MouseClick(which)
	local was = __foci
	__foci = { self }
	self:Click(which)
	__foci = was
end
-- the keyboard: the keys held (__keys[name] = true; ALT, CTRL, SHIFT, META too). __press(key): the key as the client
-- writes it (CTRL-SHIFT-F) pressed, what it is bound to run (WuxianKit's two bindings) while it is down
__keys = {}
function IsKeyDown(key) return __keys[key] or false end
function IsAltKeyDown() return __keys.ALT or false end
function IsControlKeyDown() return __keys.CTRL or false end
function IsShiftKeyDown() return __keys.SHIFT or false end
function IsMetaKeyDown() return __keys.META or false end
function __press(key)
	local base = (key == "-" or key:sub(-2) == "--") and "-" or key:match("([^%-]+)$")
	for m in key:sub(1, #key - #base):gmatch("(%u+)%-") do __keys[m] = true end
	__keys[base] = true
	local run = ({ WUXIANKIT_YES = WuxianKit_Yes, WUXIANKIT_NO = WuxianKit_No })[__bindings[key]]
	if run then run() end
	__keys = {}
end

UIParent = new("Frame")
WorldFrame = new("Frame")
-- the screen in pixels (one UI unit is one pixel here), the frames under the mouse (__foci, set by a test), a clock in ms
function GetPhysicalScreenSize() return 1024, 768 end
function GetMouseFoci() return __foci or {} end
function debugprofilestop() return clock * 1000 end
UISpecialFrames = {}
tinsert = table.insert
__locale = "enUS"
function GetLocale() return __locale end
function CreateFrame(kind, name, parent)
	local f = new(kind, parent)
	if name then _G[name], f.__name = f, name end
	frames[#frames + 1] = f
	return f
end
function GetFramesRegisteredForEvent(event)
	local out = {}
	for _, f in ipairs(frames) do if f.events[event] then out[#out + 1] = f end end
	return unpack(out)
end
function __fire(event, ...)
	for _, f in ipairs(frames) do
		if f.events[event] and f.scripts.OnEvent then f.scripts.OnEvent(f, event, ...) end
	end
end
-- hooks as in the client: hooksecurefunc([table,] name, fn) runs fn after the function, HookScript after the script
function hooksecurefunc(t, name, fn)
	if type(t) == "string" then t, name, fn = _G, t, name end
	local old = t[name]
	if type(old) ~= "function" then error("hooksecurefunc: no function " .. tostring(name)) end
	t[name] = function(...)
		local r = { old(...) }
		fn(...)
		return unpack(r)
	end
end
function Region:HookScript(k, fn)
	local old = self.scripts[k]
	self.scripts[k] = old and function(...) old(...) fn(...) end or fn
end
-- the keyboard focus (__focus), what the cursor holds (__cursor = { type, id, ... }), the interaction going on with an
-- NPC or a thing (__interaction: a type's number), a panel's tabs (f.selectedTab)
function GetCurrentKeyBoardFocus() return __focus end
function GetCursorInfo() if __cursor then return unpack(__cursor) end end
Enum = Enum or {}
Enum.PlayerInteractionType = { None = 0, TradePartner = 1, Item = 2, Gossip = 3, QuestGiver = 4, Merchant = 5, TaxiNode = 6,
	Trainer = 7, Banker = 8, GuildBanker = 10, Registrar = 11, Vendor = 12, MailInfo = 17, Auctioneer = 21, StableMaster = 22 }
C_PlayerInteractionManager = { IsInteractingWithNpcOfType = function(t) return __interaction == t end }
function PanelTemplates_GetSelectedTab(f) return f.selectedTab end
function PanelTemplates_SetTab(f, id) f.selectedTab = id end
-- the tooltip: what it was asked to show ({ owner, link, shown })
-- the red lines mid-screen: what an addon (or Blizzard's auction house) puts up with no event
UIErrorsFrame = { AddExternalErrorMessage = function(self, text) end }
-- the chat tabs, and the auction house's lines the game writes into them
NUM_CHAT_WINDOWS = 2
ChatFrame1, ChatFrame2 = new("Frame"), new("Frame")
ChatFrame1.AddMessage = function(self, text) end
ChatFrame2.AddMessage = function(self, text) end
-- their edit boxes: Enter sends the line typed; a slash command's function gets the rest of it and the box (as the
-- client's ParseText). __type(line[, box]): the player types a line in a chat box (ChatFrame1's) and presses Enter
local function ChatEnter(self)
	local cmd, msg = (self.text or ""):match("^(/%S+)%s*(.-)%s*$")
	self.text = ""
	if not cmd then return end
	cmd = cmd:upper()
	for key, fn in pairs(SlashCmdList) do
		for i = 1, 9 do
			local name = rawget(_G, "SLASH_" .. key .. i)
			if type(name) == "string" and name:upper() == cmd then return fn(msg, self) end
		end
	end
end
for i, cf in ipairs({ ChatFrame1, ChatFrame2 }) do
	local box = new("EditBox", cf)
	box.chatFrame, cf.editBox, _G["ChatFrame" .. i .. "EditBox"] = cf, box, box
	box:SetScript("OnEnterPressed", ChatEnter)
end
function __type(line, box)
	box = box or ChatFrame1EditBox
	__keys.ENTER, box.text = true, line
	if box.scripts.OnTextChanged then box.scripts.OnTextChanged(box, true) end   -- (typed: the player's input)
	box.scripts.OnEnterPressed(box)
	__keys.ENTER = nil
end
ERR_AUCTION_STARTED = "已开始拍卖。"
ERR_AUCTION_COMMODITY_WON_S = "你赢得了对%s的竞标（%d）"
ERR_AUCTION_DATABASE_ERROR = "内部拍卖错误"
-- an item put into the bags from elsewhere (a letter's attachment taken)
LOOT_ITEM_PUSHED_SELF = "你获得了物品：%s"
LOOT_ITEM_PUSHED_SELF_MULTIPLE = "你获得了物品：%sx%d"
LOOT_ITEM_SELF = "你获得了战利品：%s"
GameTooltip = setmetatable({ kind = "GameTooltip", shown = false, scripts = {}, events = {} }, Region)
function GameTooltip:SetOwner(owner) self.owner, self.link, self.lines = owner, nil, nil end
function GameTooltip:GetOwner() return self.owner end
function GameTooltip:AddLine(text) self.lines = self.lines or {} self.lines[#self.lines + 1] = text end
function GameTooltip:SetHyperlink(link)
	if type(link) ~= "string" or not link:find("^%a+:") then error("bad link") end
	self.link = link
end
DEFAULT_CHAT_FRAME = { AddMessage = function(_, msg) py.chat(msg) end }
SlashCmdList = {}
__errors = {}
local errorHandler = function(msg) __errors[#__errors + 1] = tostring(msg) end
-- an action the client keeps from an addon ("BLOCKED": a protected function called in combat; "FORBIDDEN": one only
-- Blizzard's code may do): nothing is done, the client fires ADDON_ACTION_<kind> and tells the player (a line in
-- __errors, so that a test's "no errors" sees it; __blocks lists them)
__blocks = {}
function __action_refused(kind, what)
	__blocks[#__blocks + 1] = { kind = kind, what = what }
	__errors[#__errors + 1] = ("ADDON_ACTION_%s: %s"):format(kind, what)
	__fire("ADDON_ACTION_" .. kind, "WuxianKit", what)
end
function geterrorhandler() return errorHandler end
function print(...) py.chat(table.concat({ ... }, " ")) end
C_AddOns = {}
"""

KIT = r"""
local py = ...
-- combat: __combat(true / false) fires the events as the client does
local combat = false
function InCombatLockdown() return combat end
function __combat(on)
	combat = on
	__fire(on and "PLAYER_REGEN_DISABLED" or "PLAYER_REGEN_ENABLED")
end

-- what an addon may not do in combat (a protected function, as the client has it): __protected(name, fn) runs fn out of
-- combat; in combat the call does nothing and the client refuses it (__action_refused, where the mock client has it)
function __protected(name, fn)
	return function(...)
		if combat then
			if __action_refused then __action_refused("BLOCKED", name) end
			return
		end
		return fn(...)
	end
end

-- secret values: a string starting with "<secret>" counts as one (what most tests hand in); __secret(v) makes one of v's
-- type (a number, a boolean, a string) as the client gives it: type() says that type, and arithmetic, comparing it
-- (<, <=, with another secret), its length, indexing it, a math.* or string.* function on it raise; joined (..) or
-- formatted (string.format) it makes a secret string; tostring gives "<secret>". What the client also refuses and this
-- mock cannot: == with a plain value, it tested as a boolean (if, not), it as a table key
local rawtype, secrets = type, setmetatable({}, { __mode = "k" })
local secretBase = newproxy(true)
local function Secret(v)
	local p = newproxy(secretBase)
	secrets[p] = rawtype(v)
	return p
end
__secret = Secret
local SM = getmetatable(secretBase)
local function Refuse(what) return function() error("attempt to " .. what .. " a secret value", 2) end end
for _, op in ipairs({ "__add", "__sub", "__mul", "__div", "__mod", "__pow", "__unm" }) do
	SM[op] = Refuse("perform arithmetic on")
end
SM.__lt, SM.__le, SM.__eq = Refuse("compare"), Refuse("compare"), Refuse("compare")
SM.__len, SM.__index, SM.__call = Refuse("get the length of"), Refuse("index"), Refuse("call")
SM.__concat = function() return Secret("") end
SM.__tostring = function() return "<secret>" end
function type(v) return secrets[v] or rawtype(v) end
local format = string.format
string.format = function(f, ...)
	for i = 1, select("#", ...) do
		if secrets[(select(i, ...))] then return Secret("") end
	end
	return format(f, ...)
end
function issecretvalue(v)
	return secrets[v] ~= nil or rawtype(v) == "string" and v:sub(1, 8) == "<secret>"
end

-- settings
__cvars = {
	nameplateShowAll = { value = "0", default = "0", category = 4, help = "If true, nameplates are shown all the time." },
	nameplateMaxDistance = { value = "41", default = "41", category = 4, help = "The max distance to show nameplates." },
	Sound_MasterVolume = { value = "1.0", default = "1.0", category = 7, help = "Master volume (0.0 to 1.0)" },
	graphicsQuality = { value = "3", default = "3", category = 1, help = "Graphics quality" },
	secureThing = { value = "1", default = "1", category = 4, help = "a secure one", secure = true },
	readOnlyThing = { value = "1", default = "1", category = 2, help = "a read-only one", readOnly = true },
	stubborn = { value = "a", default = "a", category = 4, help = "the client keeps its value", keep = true },
	nameplateClamped = { value = "41", default = "41", category = 4, help = "the client clamps it at 60", max = 60 },
	nameplateCastBarDisplay = { value = "\2[", default = "\2[", category = 4, help = "which cast bars nameplates show" },
	closedInfoFrames = { value = "\2@@@D", default = "\2", category = 4, help = "tutorials seen" },
}
local function cv(name)
	for k, c in pairs(__cvars) do
		if k:lower() == tostring(name):lower() then return c end
	end
end
-- a setting the client keeps from addons in combat (the nameplates'; c.combat = true for another)
local function Guarded(c, name)
	return c and (c.combat or tostring(name):lower():find("^nameplate")) and InCombatLockdown()
end
C_CVar = {
	GetCVarInfo = function(name)
		local c = cv(name)
		if not c then return nil end
		return c.value, c.default, false, false, c.locked or false, c.secure or false, c.readOnly or false
	end,
	GetCVar = function(name) local c = cv(name) return c and c.value end,
	SetCVar = function(name, value)
		local c = cv(name)
		if not c or c.secure or c.readOnly then return false end
		if Guarded(c, name) then return __action_refused and __action_refused("BLOCKED", "SetCVar " .. name) end
		if c.max and tonumber(value) and tonumber(value) > c.max then
			c.value = tostring(c.max)
		elseif not c.keep then
			c.value = tostring(value)
		end
		return true
	end,
	-- a bit-field setting: the byte 2, then six bits a byte from "@" (64); bits count from 1
	GetCVarBitfield = function(name, index)
		local c = cv(name)
		local b = c and c.value:byte(math.floor((index - 1) / 6) + 2)
		return b ~= nil and math.floor((b - 64) / 2 ^ ((index - 1) % 6)) % 2 == 1
	end,
	SetCVarBitfield = function(name, index, on)
		local c = cv(name)
		if not c or c.secure or c.readOnly then return false end
		if Guarded(c, name) then return __action_refused and __action_refused("BLOCKED", "SetCVarBitfield " .. name) end
		local bytes, slot, bit = { c.value:byte(2, -1) }, math.floor((index - 1) / 6) + 1, (index - 1) % 6
		for j = #bytes + 1, slot do bytes[j] = 64 end
		local has = math.floor((bytes[slot] - 64) / 2 ^ bit) % 2 == 1
		if on and not has then bytes[slot] = bytes[slot] + 2 ^ bit elseif not on and has then bytes[slot] = bytes[slot] - 2 ^ bit end
		local out = { string.char(2) }
		for j = 1, #bytes do out[#out + 1] = string.char(bytes[j]) end
		c.value = table.concat(out)
		return true
	end,
}
Enum = Enum or {}
Enum.ConsoleCategory = { Debug = 0, Graphics = 1, Console = 2, Combat = 3, Game = 4, Default = 5, Net = 6, Sound = 7 }
Enum.ConsoleCommandType = { Cvar = 0, Command = 1 }
function ConsoleGetAllCommands()
	local out = { { command = "reloadui", help = "reload", category = 2, commandType = 1 } }
	for k, c in pairs(__cvars) do
		out[#out + 1] = { command = k, help = c.help, category = c.category, commandType = 0 }
	end
	return out
end

-- chat
__sent, __addon_sent, __lockdown, __throttle = {}, {}, false, 0
C_ChatInfo = {
	SendChatMessage = function(text, chatType, lang, target)
		__sent[#__sent + 1] = { text = text, type = chatType, target = target }
	end,
	InChatMessagingLockdown = function() return __lockdown end,
	SendAddonMessage = function(prefix, text, channel, target)
		if __throttle > 0 then
			__throttle = __throttle - 1
			return 3
		end
		__addon_sent[#__addon_sent + 1] = { prefix = prefix, text = text, channel = channel, target = target }
		return 0
	end,
	RegisterAddonMessagePrefix = function() return true end,
}
function SendChatMessage(...) return C_ChatInfo.SendChatMessage(...) end   -- (the old name)
__guid = "Player-1-00000001"      -- the character playing (a test logs in as another by setting it)
function UnitGUID(unit) return unit == "player" and __guid or nil end
__group = nil                     -- the party beside the player: { { name, class, level, role } }
local function Member(unit)
	local n = type(unit) == "string" and unit:match("^party(%d)$")
	return n and __group and __group[tonumber(n)] or nil
end
-- a character's name has two parts on this client: UnitName gives them as name and second value, GetUnitName whole
__surname = "Forever"
function UnitName(unit)
	if unit == "player" then return "Wuxian", __surname end
	local m = Member(unit)
	return m and m.name or nil
end
function GetUnitName(unit, whole)
	local name, second = UnitName(unit)
	if name and whole and second and second ~= "" then return name .. " " .. second end
	return name
end
function Ambiguate(name) return (name:gsub("%-.*$", "")) end

-- items and spells: an item is known once asked for
__items = { [7166] = { name = "Copper Dagger" } }
C_Item = {
	GetItemInfo = function(id)
		local i = __items[id]
		if i and i.known then return i.name, ("|cffffffff|Hitem:%d::::::::1:::::::|h[%s]|h|r"):format(id, i.name) end
	end,
	RequestLoadItemDataByID = function(id) if __items[id] then __items[id].known = true end end,
}
C_Spell = { GetSpellLink = function(id) return ("|cff71d5ff|Hspell:%d:0|h[Spell %d]|h|r"):format(id, id) end }

-- the installed addons: { name, title, meta = { [field] = value }, loaded, disabled }; LoadAddOn runs an addon's files
__installed = __installed or {}
local function addon(which)
	if type(which) == "number" then return __installed[which] end
	for _, a in ipairs(__installed) do
		if a.name == which then return a end
	end
end
C_AddOns.GetNumAddOns = function() return #__installed end
C_AddOns.GetAddOnInfo = function(which)
	local a = addon(which)
	if not a then return nil end
	return a.name, a.title or a.name, a.notes or "", not a.disabled, a.reason or a.disabled and "DISABLED" or "DEMAND_LOADED",
		"INSECURE"
end
C_AddOns.GetAddOnMetadata = function(which, field)
	local a = addon(which)
	return a and a.meta[field] or nil
end
C_AddOns.IsAddOnLoaded = function(which)
	local a = addon(which)
	return a and a.loaded or false, a and a.loaded or false
end
-- a character is its GUID, as the client has it: another string matches none (asked, every addon is on)
local function ThisCharacter(character) return character == nil or character == UnitGUID("player") end
C_AddOns.GetAddOnEnableState = function(which, character)
	local a = addon(which)
	if not ThisCharacter(character) then return a and 2 or 0 end
	return (a and not a.disabled) and 2 or 0
end
C_AddOns.LoadAddOn = function(name)
	local a = addon(name)
	if not a then return false, "MISSING" end
	if a.loaded then return true end
	if a.disabled then return false, "DISABLED" end
	py.load_addon(name)
	a.loaded = true
	__fire("ADDON_LOADED", name)
	return true
end
C_AddOns.DoesAddOnExist = function(which) return addon(which) ~= nil end
C_AddOns.EnableAddOn = function(which, character)
	local a = addon(which)
	if a and ThisCharacter(character) then a.disabled = false end
end
C_AddOns.DisableAddOn = function(which, character)
	local a = addon(which)
	if a and ThisCharacter(character) then a.disabled = true end
end
C_AddOns.SaveAddOns = function() __addonsSaved = (__addonsSaved or 0) + 1 end

local function Deep(v)
	if type(v) ~= "table" then return v end
	local t = {}
	for k, x in pairs(v) do t[k] = Deep(x) end
	return t
end

local function ItemLink(id, name) return ("|cffffffff|Hitem:%d::::::::1:::::::|h[%s]|h|r"):format(id, name) end

-- key bindings: __bindings[key] = command; the client's list of commands (GetBinding) in its order
__bindings = { ["1"] = "ACTIONBUTTON1", ["2"] = "ACTIONBUTTON2", M = "TOGGLEWORLDMAP", W = "MOVEFORWARD" }
__bindingList = { { "HEADER_MOVEMENT", "BINDING_HEADER_MOVEMENT" }, { "MOVEFORWARD", "BINDING_HEADER_MOVEMENT" },
	{ "HEADER_ACTIONBAR", "BINDING_HEADER_ACTIONBAR" }, { "ACTIONBUTTON1", "BINDING_HEADER_ACTIONBAR" },
	{ "ACTIONBUTTON2", "BINDING_HEADER_ACTIONBAR" }, { "TOGGLEWORLDMAP", "BINDING_HEADER_INTERFACE" } }
BINDING_HEADER_MOVEMENT, BINDING_HEADER_ACTIONBAR, BINDING_HEADER_INTERFACE = "Movement Keys", "Action Bar", "Interface Panel"
BINDING_NAME_MOVEFORWARD, BINDING_NAME_ACTIONBUTTON1 = "Move Forward", "Action Button 1"
BINDING_NAME_ACTIONBUTTON2, BINDING_NAME_TOGGLEWORLDMAP = "Action Button 2", "Open World Map"
__bindingSaves = 0
function GetBindingAction(key) return __bindings[key] or "" end
function SetBinding(key, command)
	if type(key) ~= "string" or key == "" then return false end
	__bindings[key] = command
	return true
end
function SaveBindings() __bindingSaves = __bindingSaves + 1 end
SetBinding, SaveBindings = __protected("SetBinding", SetBinding), __protected("SaveBindings", SaveBindings)
function GetCurrentBindingSet() return 1 end
function GetNumBindings() return #__bindingList end
function GetBindingKey(command)
	local keys = {}
	for k, c in pairs(__bindings) do
		if c == command then keys[#keys + 1] = k end
	end
	table.sort(keys)
	return unpack(keys)
end
function GetBinding(i)
	local b = __bindingList[i]
	if b then return b[1], b[2], GetBindingKey(b[1]) end
end

-- macros: the account's numbered 1.., the character's 121..; the client makes and changes one a moment later (a
-- placeholder first), firing UPDATE_MACROS
__macros = { account = { { name = "reload", icon = 134400, body = "/reload\n" } }, character = {} }
local function SortMacros(list) table.sort(list, function(x, y) return x.name:lower() < y.name:lower() end) end
local function MacroAt(i)
	i = tonumber(i) or 0
	if i >= 121 then return __macros.character[i - 120], __macros.character, i - 120 end
	return __macros.account[i], __macros.account, i
end
local function Soon(fn) C_Timer.After(0.03, function() fn() __fire("UPDATE_MACROS") end) end
function GetNumMacros() return #__macros.account, #__macros.character end
function GetMacroIndexByName(name)
	for i, m in ipairs(__macros.account) do if m.name == name then return i end end
	for i, m in ipairs(__macros.character) do if m.name == name then return 120 + i end end
	return 0
end
-- a question-mark macro shows the icon of the spell it casts (here 135907 for any /cast); the icon it keeps is what
-- C_Macro.GetSelectedMacroIcon gives
function GetMacroInfo(i)
	local m = MacroAt(i)
	if m then return m.name, m.icon == 134400 and m.body:find("/cast") and 135907 or m.icon, m.body end
end
C_Macro = { GetSelectedMacroIcon = function(i) local m = MacroAt(i) return m and m.icon end }
-- the action bars: slot -> { kind, id }
__actions = {}
function GetActionInfo(slot) local a = __actions[slot] if a then return a[1], a[2] end end
function GetMacroBody(i)
	local m = MacroAt(i)
	return m and m.body
end
function CreateMacro(name, icon, body, perCharacter)
	local list = perCharacter and __macros.character or __macros.account
	local m = { name = "placeholder", icon = 134400, body = "" }
	list[#list + 1] = m
	SortMacros(list)
	Soon(function()
		m.name, m.icon, m.body = name, icon, body
		SortMacros(list)
	end)
	for i, x in ipairs(list) do
		if x == m then return (perCharacter and 120 or 0) + i end
	end
end
function EditMacro(i, name, icon, body)
	local m, list = MacroAt(i)
	if not m then return nil end
	Soon(function()
		m.name, m.icon, m.body = name or m.name, icon or m.icon, body or m.body
		SortMacros(list)
	end)
	return i
end
function DeleteMacro(i)
	local m, list, j = MacroAt(i)
	if m then
		table.remove(list, j)
		__fire("UPDATE_MACROS")
	end
end
CreateMacro, EditMacro = __protected("CreateMacro", CreateMacro), __protected("EditMacro", EditMacro)
DeleteMacro = __protected("DeleteMacro", DeleteMacro)

-- Edit Mode: the client's presets, then the player's layouts; the layout put in use shows a moment later
Enum.EditModeLayoutType = { Preset = 0, Account = 1, Character = 2, Override = 3 }
__presets = { { layoutName = "Modern", layoutType = 0, systems = {} }, { layoutName = "Classic", layoutType = 0, systems = {} } }
__editMode = { activeLayout = 3, layouts = { { layoutName = "Mine", layoutType = 1, systems = { { system = 3, systemIndex = 5,
	anchorInfo = { point = "TOPLEFT", relativeTo = "UIParent", relativePoint = "TOPLEFT", offsetX = 20, offsetY = -200 },
	settings = {}, isInDefaultPosition = true } } } } }
EditModePresetLayoutManager = { GetCopyOfPresetLayouts = function() return Deep(__presets) end }
C_EditMode = {
	GetLayouts = function() return Deep(__editMode) end,
	SaveLayouts = function(info) __editMode = Deep(info) end,
	SetActiveLayout = function(i) C_Timer.After(0.05, function() __editMode.activeLayout = i end) end,
	OnLayoutAdded = function() end,
	OnLayoutDeleted = function() __editMode.activeLayout = 1 end,     -- the client's first preset, as measured
	IsValidLayoutName = function(name) return type(name) == "string" and name ~= "" and #name <= 32 end,
	ConvertLayoutInfoToString = function(info)
		local copy = Deep(info)
		copy.layoutName, copy.layoutType = nil, nil
		return "EM1:" .. __dump(copy)
	end,
	ConvertStringToLayoutInfo = function(text)
		if type(text) ~= "string" or text:sub(1, 4) ~= "EM1:" then return nil end
		local f = loadstring("return " .. text:sub(5))
		local ok, t = pcall(f or error)
		return ok and type(t) == "table" and t or nil
	end,
}

-- talent loadouts of the current specialization; loading one takes a moment
Enum.LoadConfigResult = { Error = 0, NoChangesNecessary = 1, LoadInProgress = 2, Ready = 3 }
__talents = { spec = 1484, loadouts = { [101] = "Leveling", [102] = "Dungeons" }, selected = 101 }
PlayerUtil = { GetCurrentSpecID = function() return __talents.spec end }
C_ClassTalents = {
	GetConfigIDsBySpecID = function()
		local ids = {}
		for id in pairs(__talents.loadouts) do ids[#ids + 1] = id end
		table.sort(ids)
		return ids
	end,
	GetLastSelectedSavedConfigID = function() return __talents.selected end,
	CanEditTalents = function() return true, "" end,
	LoadConfig = function(id)
		if not __talents.loadouts[id] then return Enum.LoadConfigResult.Error, "no such loadout" end
		if id == __talents.selected then return Enum.LoadConfigResult.NoChangesNecessary end
		return Enum.LoadConfigResult.LoadInProgress   -- which loadout is in use is the talent window's to say (below)
	end,
	UpdateLastSelectedSavedConfigID = function(spec, id) C_Timer.After(0.5, function() __talents.selected = id end) end,
}
C_Traits = {
	GetConfigInfo = function(id)
		local name = __talents.loadouts[id]
		return name and { ID = id, name = name } or nil
	end,
	GenerateImportString = function(id) return "TALENTS" .. id end,
}

-- what is worn (slot -> item link) and the equipment sets; putting one on, or an item, takes a moment
__worn = { [1] = ItemLink(100, "Cap"), [5] = ItemLink(101, "Shirt") }
__gearSets = { [0] = { name = "Healing", icon = 134400, items = { [1] = ItemLink(200, "Hood"), [5] = ItemLink(201, "Robe") } } }
function GetInventoryItemLink(unit, slot) if unit == "player" then return __worn[slot] end end
C_Item.EquipItemByName = function(link, slot) C_Timer.After(0.1, function() __worn[slot] = link end) end
C_EquipmentSet = {
	CanUseEquipmentSets = function() return true end,
	GetEquipmentSetIDs = function()
		local ids = {}
		for id in pairs(__gearSets) do ids[#ids + 1] = id end
		table.sort(ids)
		return ids
	end,
	GetEquipmentSetID = function(name)
		for id, set in pairs(__gearSets) do
			if set.name == name then return id end
		end
		return nil
	end,
	GetEquipmentSetInfo = function(id)
		local set = __gearSets[id]
		if not set then return nil end
		local n, on = 0, 0
		for slot, link in pairs(set.items) do
			n = n + 1
			if __worn[slot] == link then on = on + 1 end
		end
		return set.name, set.icon, id, n == on, n, on, n - on, 0, 0
	end,
	UseEquipmentSet = function(id)
		local set = __gearSets[id]
		if not set then return false end
		C_Timer.After(0.2, function()
			for slot, link in pairs(set.items) do __worn[slot] = link end
		end)
		return true
	end,
	CreateEquipmentSet = function(name, icon)                        -- a moment later, as the client does
		local items = {}
		for slot, link in pairs(__worn) do items[slot] = link end
		C_Timer.After(0.1, function()
			local id = 0
			while __gearSets[id] do id = id + 1 end
			__gearSets[id] = { name = name, icon = icon or 134400, items = items }
			if __gearTakenBack then C_Timer.After(0.3, function() __gearSets[id] = nil end) end   -- as seen once
		end)
	end,
	DeleteEquipmentSet = function(id) __gearSets[id] = nil end,
}

-- the bags: bag -> { size, items = { [slot] = info } }
NUM_BAG_SLOTS, NUM_TOTAL_EQUIPPED_BAG_SLOTS = 4, 5
__bags = { [0] = { size = 16, items = {
		[1] = { itemID = 7166, stackCount = 1, hyperlink = ItemLink(7166, "Copper Dagger"), quality = 1 },
		[2] = { itemID = 2589, stackCount = 12, hyperlink = ItemLink(2589, "Linen Cloth"), quality = 1 },
		[3] = { itemID = 2589, stackCount = 8, hyperlink = ItemLink(2589, "Linen Cloth"), quality = 1 } } },
	[1] = { size = 6, items = {} } }
__sorts = 0
C_Container = {
	GetContainerNumSlots = function(bag)
		local b = __bags[bag]
		return b and b.size or 0
	end,
	GetContainerNumFreeSlots = function(bag)
		local b = __bags[bag]
		if not b then return 0, 0 end
		local used = 0
		for _ in pairs(b.items) do used = used + 1 end
		return b.size - used, 0
	end,
	GetContainerItemInfo = function(bag, slot)
		local b = __bags[bag]
		local i = b and b.items[slot]
		if i then return { itemID = i.itemID, stackCount = i.stackCount, hyperlink = i.hyperlink, quality = i.quality } end
	end,
	SortBags = function() __sorts = __sorts + 1 end,
}

-- C_EncodingUtil: a round trip of the same shape (Lua literals for CBOR, a mark for compression, hex for base64)
C_EncodingUtil = {
	SerializeCBOR = function(v) return __dump(v) end,
	DeserializeCBOR = function(text)
		local f = loadstring("return " .. text)
		if not f then error("not CBOR") end
		return f()
	end,
	CompressString = function(text) return "Z" .. text end,
	DecompressString = function(text)
		if text:sub(1, 1) ~= "Z" then error("not compressed") end
		return text:sub(2)
	end,
	EncodeBase64 = function(text) return (text:gsub(".", function(c) return ("%02x"):format(c:byte()) end)) end,
	DecodeBase64 = function(text)
		if #text % 2 == 1 or text:find("[^%x]") then error("not base64") end
		return (text:gsub("%x%x", function(h) return string.char(tonumber(h, 16)) end))
	end,
}

-- the character and what Sense reads of it: where it is, its quests, professions, reputations, currencies, group
__player = { level = 8, class = { "Priest", "PRIEST", 5 }, race = "Night Elf", faction = "Alliance", xp = 190, xpMax = 5400,
	money = 480, itemLevel = 9.46 }
function UnitLevel(unit)
	if unit == "player" then return __player.level end
	local m = Member(unit)
	return m and m.level
end
function UnitClass(unit)
	if unit == "player" then return unpack(__player.class) end
	local m = Member(unit)
	if m then return m.class, m.class end
end
function UnitRace(unit) if unit == "player" then return __player.race, "NightElf", 4 end end
function GetClassInfo(id) if id == 5 then return "Priest", "PRIEST", 5 end end
C_CreatureInfo = { GetRaceInfo = function(id) if id == 4 then return { raceName = "Night Elf", raceID = 4 } end end }
function UnitFactionGroup(unit) if unit == "player" then return __player.faction, __player.faction end end
function UnitXP() return __player.xp end
function UnitXPMax() return __player.xpMax end
function GetXPExhaustion() return nil end
function GetMoney() return __player.money end
function GetAverageItemLevel() return __player.itemLevel, __player.itemLevel end
function GetRealmName() return "Forever" end
function GetGuildInfo(unit) if unit == "player" then return "Wuxian Guild", "Member", 3 end end
function IsResting() return false end
function UnitHealth() return __secret(100) end
function UnitGroupRolesAssigned(unit)
	local m = Member(unit)
	return m and m.role or "NONE"
end
function UnitIsConnected() return true end
function UnitIsGroupLeader(unit) return unit == "player" end
function IsInGroup() return __group ~= nil end
function IsInRaid() return false end
function GetNumGroupMembers() return __group and #__group + 1 or 0 end
C_SpecializationInfo = {
	GetSpecialization = function() return 1 end,
	GetSpecializationInfo = function() return 1484, "Holy" end,
}
C_Map = {
	GetBestMapForUnit = function() return 2521 end,
	GetMapInfo = function(id) return { mapID = id, name = "Zephyr Isle" } end,
	GetPlayerMapPosition = function() return { GetXY = function() return 0.41847, 0.62278 end } end,
}
function GetZoneText() return "Zephyr Isle" end
function GetSubZoneText() return "" end
function IsInInstance() return false, "none" end
function GetInstanceInfo() return "Zephyr Isle", "none", 0, "", 5, 0, false, 2521 end
__quests = {
	{ title = "Zephyr Isle", isHeader = true },
	{ title = "Healing Herbs", questID = 3001, level = 7,
		objectives = { { text = "Peacebloom: 3/5", finished = false, numFulfilled = 3, numRequired = 5 } } },
	{ title = "A Letter", questID = 3002, level = 8, complete = true, objectives = {} },
}
C_QuestLog = {
	GetNumQuestLogEntries = function() return #__quests, 2 end,
	GetInfo = function(i)
		local q = __quests[i]
		if q then return { title = q.title, questID = q.questID, level = q.level, isHeader = q.isHeader or false } end
	end,
	IsComplete = function(id)
		for _, q in ipairs(__quests) do
			if q.questID == id then return q.complete or false end
		end
		return false
	end,
	GetQuestObjectives = function(id)
		for _, q in ipairs(__quests) do
			if q.questID == id then return q.objectives end
		end
		return {}
	end,
}
__professions = { [1] = { "Leatherworking", 136247, 37, 75, 0, 0, 165 }, [2] = { "Skinning", 134366, 73, 75, 0, 0, 393 },
	[4] = { "Fishing", 136245, 1, 75, 0, 0, 356 } }
function GetProfessions() return 1, 2, nil, 4, nil end
function GetProfessionInfo(i)
	local p = __professions[i]
	if p then return unpack(p) end
end
FACTION_STANDING_LABEL4, FACTION_STANDING_LABEL5 = "Neutral", "Friendly"
__factions = { { name = "Alliance", factionID = 469, isHeader = true },
	{ name = "Darnassus", factionID = 69, reaction = 5, currentStanding = 4200, currentReactionThreshold = 3000,
		nextReactionThreshold = 9000, isWatched = true },
	{ name = "Stormwind", factionID = 72, reaction = 4, currentStanding = 100, currentReactionThreshold = 0,
		nextReactionThreshold = 3000 } }
C_Reputation = {
	GetNumFactions = function() return #__factions end,
	GetFactionDataByIndex = function(i) return __factions[i] end,
}
C_CurrencyInfo = {
	GetCurrencyListSize = function() return 2 end,
	GetCurrencyListInfo = function(i)
		if i == 1 then return { name = "Misc", isHeader = true } end
		if i == 2 then return { name = "Honor", quantity = 10, maxQuantity = 0, isHeader = false } end
	end,
}

-- the guild: in one unless __guild = false; __guildMembers[name] = true for those MemberExistsByName knows
__guild, __guildMembers = true, {}

-- the map's pin
UiMapPoint = { CreateFromCoordinates = function(map, x, y) return { uiMapID = map, position = { x = x, y = y } } end }
C_Map.CanSetUserWaypointOnMap = function(map) return map ~= 947 end      -- 947: a map that takes no pin
C_Map.SetUserWaypoint = function(point) __waypoint = point return true end
C_Map.GetUserWaypoint = function() return __waypoint end
C_Map.ClearUserWaypoint = function() __waypoint = nil end
C_SuperTrack = { SetSuperTrackedUserWaypoint = function(on) __superTracked = on end }
function IsInGuild() return __guild end
C_GuildInfo = { MemberExistsByName = function(name) return __guildMembers[name] == true end }

-- the Settings panel's options that are no single CVar, as the client keeps them: the action bars shown (the server
-- mirrors a change back __barMirror seconds later), the modifier keys, guild invites, the window's size (a moment
-- later), the character models; UpdateWindow and RestartGx counted; a graphics quality's values for its details
for name, value in pairs({ statusText = "0", statusTextDisplay = "NONE", autoSelfCast = "1", softTargetEnemy = "1",
	cameraYawMoveSpeed = "180", cameraPitchMoveSpeed = "90", autoLootDefault = "0", lootUnderMouse = "1",
	gxMaximize = "0", gxMaxFrameLatency = "3", gxapi = "D3D11", vsync = "1", graphicsShadowQuality = "3",
	graphicsViewDistance = "6", graphicsParticleDensity = "4", graphicsSSAO = "2", raidGraphicsQuality = "3",
	raidGraphicsShadowQuality = "2" }) do
	__cvars[name] = { value = value, default = value, category = name:find("^gx") and 1 or name:find("raphics") and 1 or 4,
		help = name }
end
__barToggles, __barMirror = { false, false, false, false, false, false, false }, 0.2
function GetActionBarToggles() return unpack(__barToggles, 1, 7) end
function SetActionBarToggles(...)
	local want = { ... }
	C_Timer.After(__barMirror, function()
		for i = 1, 7 do __barToggles[i] = want[i] and true or false end
	end)
end
__modifiers = { SELFCAST = "ALT", FOCUSCAST = "NONE", PICKUPACTION = "SHIFT", AUTOLOOTTOGGLE = "SHIFT", MOUSEOVERCAST = "NONE" }
function GetModifiedClick(action) return __modifiers[action] end
function SetModifiedClick(action, key)
	if __modifiers[action] then __modifiers[action] = key end
end
__declineGuild = false
function GetAutoDeclineGuildInvites() return __declineGuild end
function SetAutoDeclineGuildInvites(on) __declineGuild = on and true or false end
__window, __windowUpdates, __gxRestarts = { x = 1295, y = 971 }, 0, 0
C_VideoOptions = {
	GetGameWindowSizes = function() return { { x = 1280, y = 720 }, { x = 1295, y = 971 }, { x = 1920, y = 1080 } } end,
	GetCurrentGameWindowSize = function() return { x = __window.x, y = __window.y } end,
	SetGameWindowSize = function(x, y) C_Timer.After(0.1, function() __window = { x = x, y = y } end) end,
}
function UpdateWindow() __windowUpdates = __windowUpdates + 1 end
function RestartGx() __gxRestarts = __gxRestarts + 1 end
__sd = false
C_GameRules = C_GameRules or {}
C_GameRules.IsSDHDToggleEnabled = function() return true end
C_GameRules.AccountHasSDEnabled = function() return __sd end
C_GameRules.SetSDHDToggleValue = function(on) __sd = on end
-- a quality's value for a detail: the quality less one, at most 4 (a raid's one less still)
function GetGraphicsCVarValueForQualityLevel(cvar, level, raid) return math.max(0, math.min(level - 1, 4) - (raid and 1 or 0)) end
Enum.SoftTargetEnableFlags = { None = 0, Gamepad = 1, Kbm = 2, Any = 3 }
STATUSTEXT_LABEL, STATUS_TEXT_VALUE, STATUS_TEXT_PERCENT, STATUS_TEXT_BOTH, NONE = "Status Text", "Numeric Value",
	"Percentage", "Both", "None"
OPTION_SHOW_ACTION_BAR, AUTO_SELF_CAST_KEY_TEXT, SELF_CAST = "Action Bar %d", "Self Cast Key", "Self Cast"
ALT_KEY, CTRL_KEY, SHIFT_KEY, NONE_KEY = "ALT key", "CTRL key", "SHIFT key", "None"
SELF_CAST_AUTO, SELF_CAST_KEY_PRESS, SELF_CAST_AUTO_AND_KEY_PRESS = "Auto", "Key Press", "Auto and Key Press"
BLOCK_GUILD_INVITES, WINDOW_SIZE, CHARACTER_MODELS = "Block Guild Invites", "Window Size", "Character Models"
STANDARD_DEFINITION, HIGH_DEFINITION, TRIPLE_BUFFER = "Classic", "Modern", "Triple Buffering"

-- the Settings panel (Blizzard_Settings_Shared) as tables: the game's categories in two groups and an addon's, their
-- lists' initializers and the settings they show: CVars' (one shown negated, one with a slider), proxies (an option, one
-- that stands for a CVar, one the player changes), a modifier key, a check box with a slider, the graphics quality
-- section (its settings by CVar), one mirrored in a second category
CVarSettingMixin, ProxySettingMixin = { Init = function() end }, { Init = function() end }
ModifiedClickSettingMixin = { Init = function() end }
Settings = Settings or {}
Settings.CategorySet = { Game = 1, AddOns = 2 }
local function Setting(mixin, variable, kind, name, more)
	local s = { variable = variable, variableType = kind, name = name, Init = mixin.Init }
	for k, v in pairs(more or {}) do s[k] = v end
	return s
end
local function Init(data) return { data = data } end
local loot = Init({ setting = Setting(CVarSettingMixin, "autoLootDefault", "boolean", "Auto Loot"), name = "Auto Loot",
	tooltip = "Loot everything at once" })
local controls = { name = "Controls", subcategories = {}, categorySet = 1 }
local bars = { name = "Action Bars", subcategories = {}, categorySet = 1 }
local graphics = { name = "Graphics", subcategories = {}, categorySet = 1 }
local addon = { name = "SomeAddon", subcategories = {}, categorySet = 2 }
local quality = Setting(ProxySettingMixin, "PROXY_GRAPHICS_QUALITY", "number", "Graphics Quality", { cvar = "graphicsQuality" })
local shadows = Setting(ProxySettingMixin, "PROXY_SHADOW_QUALITY", "number", "Shadow Quality", { cvar = "graphicsShadowQuality" })
SettingsPanel = {
	CategoryList = { groups = {
		{ groupText = "Gameplay", categorySet = 1, categories = { controls, bars } },
		{ groupText = "System", categorySet = 1, categories = { graphics } },
		{ groupText = "AddOns", categorySet = 2, categories = { addon } } } },
	categoryLayouts = {
		[controls] = { initializers = {
			loot,
			Init({ setting = Setting(CVarSettingMixin, "lootUnderMouse", "boolean", "Open Loot Window at Mouse",
				{ valueTransformer = function(v) return not v end }), name = "Open Loot Window at Mouse" }),
			Init({ setting = Setting(ModifiedClickSettingMixin, "SELFCAST", "string", "Self Cast Key"), name = "Self Cast Key" }),
			Init({ setting = Setting(ProxySettingMixin, "PROXY_SELF_CAST", "number", "Self Cast"), name = "Self Cast" }),
			Init({ setting = Setting(ProxySettingMixin, "PROXY_STATUS_TEXT", "number", "Status Text"), name = "Status Text",
				tooltip = "Show health and power on the unit frames" }),
			Init({ setting = Setting(ProxySettingMixin, "PROXY_DISABLE_CHAT", "boolean", "Disable Chat"), name = "Disable Chat" }),
			Init({ cbSetting = Setting(CVarSettingMixin, "Sound_MasterVolume", "number", "Master"), cbLabel = "Master Volume",
				sliderSetting = Setting(ProxySettingMixin, "PROXY_MOUSE_LOOK_SPEED", "number", "Mouse Look Speed"),
				sliderLabel = "Mouse Look Speed", sliderOptions = { minValue = 90, maxValue = 270, steps = 18 } }),
			{ data = { name = "Movement Keys", bindingIndex = 3 } } } },               -- a key binding: no setting
		[bars] = { initializers = {
			Init({ setting = Setting(ProxySettingMixin, "PROXY_SHOW_ACTIONBAR_2", "boolean", "Action Bar 2"), name = "Action Bar 2" }),
			loot } },                                                                   -- mirrored from Controls
		[graphics] = { initializers = {
			Init({ setting = Setting(ProxySettingMixin, "PROXY_DISPLAY_MODE", "boolean", "Display Mode"), name = "Display Mode" }),
			Init({ setting = Setting(ProxySettingMixin, "PROXY_RESOLUTION", "string", "Window Size"), name = "Window Size" }),
			{ data = { name = "Graphics Quality", settings = { graphicsQuality = quality, graphicsShadowQuality = shadows },
				raidSettings = {} }, searchTags = { "PICTURE", "SHADOW QUALITY" } } } },        -- the panel's search words
		[addon] = { initializers = { Init({ setting = Setting(CVarSettingMixin, "nameplateShowAll", "boolean", "Addon's"),
			name = "Addon's" }) } },
	},
}
-- the settings panel is a frame, hidden (the player opens it: Session.bind_run binds a key there)
setmetatable(SettingsPanel, getmetatable(UIParent))
SettingsPanel.kind, SettingsPanel.shown, SettingsPanel.scripts, SettingsPanel.events = "Frame", false, {}, {}
"""


# the quest guide (Extensions/Route, WuxianKit_Guides): what the game's own tracking reads, run after a Session's start
# (session.lua.execute(ROUTE.encode())). __track(id) super-tracks a quest, __watched the watch list, __waypoints[id] =
# { map, x, y } (0-1) the next waypoint, __turnin(id) turns one in as the client does (out of the log, flagged done,
# QUEST_TURNED_IN), __objective(id, j, have) moves an objective (QUEST_LOG_UPDATE); objectives get the client's type
ROUTE = r"""
__superQuest, __watched, __waypoints, __turnedIn = 0, {}, {}, {}
C_SuperTrack.GetSuperTrackedQuestID = function() return __superQuest end
function __track(id)
	__superQuest = id or 0
	__fire("SUPER_TRACKING_CHANGED")
end
local function Quest(id)
	for i, q in ipairs(__quests) do
		if q.questID == id then return q, i end
	end
end
C_QuestLog.GetNumQuestWatches = function() return #__watched end
C_QuestLog.GetQuestIDForQuestWatchIndex = function(i) return __watched[i] end
C_QuestLog.GetNextWaypoint = function(id)
	local w = __waypoints[id]
	if w then return w[1], w[2], w[3] end
end
C_QuestLog.IsQuestFlaggedCompleted = function(id) return __turnedIn[id] == true end
C_QuestLog.GetTitleForQuestID = function(id)
	local q = Quest(id)
	return q and q.title or nil
end
C_QuestLog.GetLogIndexForQuestID = function(id)
	local _, i = Quest(id)
	return i
end
function __turnin(id)
	local _, i = Quest(id)
	if i then table.remove(__quests, i) end
	__turnedIn[id] = true
	for j, w in ipairs(__watched) do
		if w == id then table.remove(__watched, j) break end
	end
	if __superQuest == id then __superQuest = 0 end
	__fire("QUEST_TURNED_IN", id, 100, 0)
	__fire("QUEST_LOG_UPDATE")
end
function __objective(id, j, have)
	local o = Quest(id).objectives[j]
	o.numFulfilled = have
	o.finished = have >= o.numRequired
	o.text = ("%s: %d/%d"):format(o.name or "?", have, o.numRequired)
	__fire("QUEST_LOG_UPDATE")
end
__quests[2].objectives[1].type, __quests[2].objectives[1].name = "item", "Peacebloom"
C_Item.GetItemNameByID = function(id) return __items[id] and __items[id].name end
__bags = {}
C_Item.GetItemCount = function(id) return __bags[id] or 0 end
"""

# RestedXP as WuxianKit_Guides reads it (RestedXP v4.11.29, as measured): LibStub's AceEvent-3.0 (RegisterMessage(obj,
# message, fn), fn(message, args...) on __send; UnregisterMessage once __unregisters() ran) and AceAddon-3.0 (GetAddon
# ("RXPGuides") is __rxp, whose currentGuide is RestedXP's own); RXP_INSTALLED puts RXPGuides in the installed list,
# loaded
RXP = r"""
__msgs = {}
local AceEvent = {}
function AceEvent.RegisterMessage(obj, msg, fn)
	__msgs[msg] = __msgs[msg] or {}
	table.insert(__msgs[msg], fn)
end
function __unregisters()
	AceEvent.UnregisterMessage = function(obj, msg) __msgs[msg] = nil end
end
function __send(msg, ...)
	for _, fn in ipairs(__msgs[msg] or {}) do fn(msg, ...) end
end
__rxp = {}
local AceAddon = { GetAddon = function(self, name, silent) if name == "RXPGuides" then return __rxp end end }
function LibStub(name, silent)
	if name == "AceEvent-3.0" then return AceEvent end
	if name == "AceAddon-3.0" then return AceAddon end
	if not silent then error("no " .. name) end
end
"""
RXP_INSTALLED = r"""
__installed[#__installed + 1] = { name = "RXPGuides", title = "RestedXP Guides", meta = {}, loaded = true }
"""


# what the state tree (Core/State/Tree.lua) is held to under test and not in the game, where it would cost at every
# write: a value is plain data (no function or userdata, no list with a hole), one cell's value comes to at most 2,000
# bytes as text, and a table handed to the tree is not changed afterwards (its text is kept and compared when the cell
# is written again, and by __state_audit() for every cell). Run with the core's private table once its files have run
STATE_AUDIT = r"""
local ns = ...
local S = ns.State
if not S then return end
local MOST = 2000
local function Text(v, depth)
	local t = type(v)
	if t == "string" then return ("%q"):format(v) end
	if t == "number" or t == "boolean" then return tostring(v) end
	if t ~= "table" then error(("a state value is plain data, not a %s"):format(t), 0) end
	if depth > 16 then error("a state value nested deeper than 16 tables", 0) end
	local keys, n, numbers = {}, 0, 0
	for k in pairs(v) do
		if type(k) ~= "string" and type(k) ~= "number" then error("a state value's keys are strings and numbers", 0) end
		n = n + 1
		keys[n] = k
		if type(k) == "number" then numbers = numbers + 1 end
	end
	if numbers > 0 and numbers == n and #v ~= n then error("a list in a state value has a hole", 0) end
	table.sort(keys, function(a, b)
		if type(a) ~= type(b) then return type(a) == "number" end
		return a < b
	end)
	local parts = {}
	for i, k in ipairs(keys) do parts[i] = "[" .. Text(k, depth) .. "]=" .. Text(v[k], depth + 1) end
	return "{" .. table.concat(parts, ",") .. "}"
end
local sums = setmetatable({}, { __mode = "k" })      -- a table the tree took -> its text then
local function Kept(cell)
	local v = cell.v
	if type(v) == "table" and sums[v] and sums[v] ~= Text(v, 1) then
		error(("state: the value of %s was changed after it was written (a table handed to the tree is the tree's)")
			:format(cell.path), 0)
	end
end
S.audit = function(cell, value)
	Kept(cell)
	local ok, text = pcall(Text, value, 1)
	if not ok then error(("state: %s: %s"):format(cell.path, text), 0) end
	if #text > MOST then
		error(("state: the value of %s comes to %d bytes, more than %d: make its cells finer"):format(cell.path, #text, MOST), 0)
	end
	if type(value) == "table" then
		if sums[value] and sums[value] ~= text then
			error(("state: the table written to %s was changed after it was handed to the tree"):format(cell.path), 0)
		end
		sums[value] = text
	end
end
function __state_audit()
	for _, cell in pairs(S.cells) do Kept(cell) end
end
"""


def toc(folder):
    """(the ## fields of an addon's .toc, the Lua files it loads in order as paths)"""
    meta, files = {}, []
    for line in (folder / f"{folder.name}.toc").read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line.startswith("## ") and ":" in line:
            key, _, value = line[3:].partition(":")
            meta[key.strip()] = value.strip()
        elif line and not line.startswith("#") and line.endswith(".lua"):
            files.append(folder.joinpath(*line.split("\\")))
    return meta, files


def install(lua, folders, loaded=(), disabled=()):
    """the installed list the KIT mock reads: one entry per addon folder"""
    installed = lua.globals()[b"__installed"]
    for i, folder in enumerate(folders, 1):
        meta, _ = toc(folder)
        installed[i] = lua.table_from({
            b"name": folder.name.encode(), b"title": meta.get("Title", folder.name).encode(),
            b"meta": lua.table_from({k.encode(): v.encode() for k, v in meta.items()}),
            b"loaded": folder.name in loaded, b"disabled": folder.name in disabled})


def chunk(folder, path):
    """the name the client gives a file of an addon's: what its errors and the call stack (debugstack) show"""
    return f"@Interface/AddOns/{folder}/{path}".encode()


def run_files(test, lua, folder, ns=None):
    """an addon's files run as the client runs them, with (its name, its private table) as \"...\""""
    load = lua.globals()[b"__load"]
    ns = ns if ns is not None else lua.table()
    for path in toc(folder)[1]:
        fn, err = load(path.read_bytes(), chunk(folder.name, path.relative_to(folder).as_posix()))
        test.assertIsNone(err, f"{folder.name}: {err}")
        fn(folder.name.encode(), ns)
    return ns


def addon_dir(name):
    """an addon of this repo beside WuxianKit (WuxianKit_Guides), else a fixture in tests/fixtures/"""
    own = REPO / name
    return own if (own / f"{name}.toc").exists() else FIXTURES / name


class Session:
    """one UI session: WuxianKit and the given fixtures installed (fixtures not loaded until LoadAddOn), the saved
    variables as Lua table literals {global: literal}; lab: the lab modules the player left switched on (their ids:
    WuxianKitDB.lab.on, as saved before this session). session.lab(id, on) is the player's switch in the window"""

    def __init__(self, test, fixtures=(), disabled=(), saved=None, locale="enUS", t0=1000.0, lab=()):
        self.test, self.fixtures, self.disabled = test, tuple(fixtures), tuple(disabled)
        self.lines, self.loaded = [], []
        self.lua = lupa.LuaRuntime(encoding=None, unpack_returned_tuples=True)
        lua = self.lua
        events = lua.table_from({k.encode(): (v.encode() if isinstance(v, str) else v) for k, v in client_events().items()})
        py = lua.table_from({b"t0": t0, b"chat": lambda m: self.lines.append(m.decode("utf-8", "replace")),
                             b"load_addon": self.load_addon, b"events": events})
        lua.execute(BASE.encode(), py)
        lua.execute(KIT.encode(), py)
        lua.globals()[b"__locale"] = locale.encode()
        for name, literal in (saved or {}).items():
            lua.execute(name.encode() + b" = " + literal)
        self.saved = saved or {}
        for module in lab:                             # the lab's switches, into the saved variables
            lua.execute(b"WuxianKitDB = type(WuxianKitDB) == 'table' and WuxianKitDB or {} "
                        b"WuxianKitDB.lab = type(WuxianKitDB.lab) == 'table' and WuxianKitDB.lab or {} "
                        b"WuxianKitDB.lab.on = type(WuxianKitDB.lab.on) == 'table' and WuxianKitDB.lab.on or {} "
                        b"WuxianKitDB.lab.on[" + repr(module).encode() + b"] = true")
        folders = [KIT_DIR] + [addon_dir(f) for f in self.fixtures]
        install(lua, folders, loaded=("WuxianKit",), disabled=self.disabled)
        self.ns = run_files(test, lua, KIT_DIR)        # the core's private table, for tests of its insides
        lua.execute(STATE_AUDIT.encode(), self.ns)     # the state tree's values are checked as they are written
        self.loaded.append("WuxianKit")

    def load_addon(self, name):
        name = name.decode() if isinstance(name, bytes) else name
        run_files(self.test, self.lua, addon_dir(name))
        self.loaded.append(name)

    def g(self, name):
        return self.lua.globals()[name.encode()]

    def fire(self, event, *args):
        self.g("__fire")(event.encode(), *[a.encode() if isinstance(a, str) else a for a in args])

    def login(self):
        self.fire("ADDON_LOADED", "WuxianKit")
        self.fire("PLAYER_LOGIN")
        self.fire("PLAYER_ENTERING_WORLD")

    def run(self, seconds, dt=0.05):
        step = self.g("__run")
        for _ in range(int(round(seconds / dt))):
            step(dt)

    def frame(self):
        """the next frame, at once: what waits for it (C_Timer.After(0): an app's wake of the frame's items) runs, the
        clock stays"""
        self.g("__run")(0)

    def now(self):
        return float(self.lua.eval(b"GetTime()"))

    def reload(self, **kw):
        """/reload: logout, then a new session with the saved variables WuxianKit wrote"""
        self.fire("PLAYER_LOGOUT")
        dump = self.g("__dump")
        saved = dict(self.saved)
        if self.g("WuxianKitDB") is not None:
            saved["WuxianKitDB"] = dump(self.g("WuxianKitDB"))
        kw.setdefault("fixtures", self.fixtures)
        kw.setdefault("disabled", self.disabled)
        kw.setdefault("t0", self.now() + 5)
        return Session(self.test, saved=saved, **kw)

    def lab(self, module, on=True):
        """the player switches a lab module in the /wk window (after the login): (whether it took, a note: why not, or
        the modules that need one switched off)"""
        ok, note = self.ns[b"Act"](b"lab", module.encode(), on)
        return ok, py(note)

    def typed(self, line):
        """the player types a line in the chat box and presses Enter (/wk yes ...)"""
        self.g("__type")(line.encode())

    def bind_run(self, key, command="WUXIANKIT_YES"):
        """the player binds a key in the game's key bindings (the settings panel open while it changes)"""
        self.lua.execute(b"SettingsPanel:Show() __bindings[" + repr(key).encode() + b"] = " + repr(command).encode())
        self.fire("UPDATE_BINDINGS")
        self.lua.execute(b"SettingsPanel:Hide()")

    def press(self, key):
        """the player presses a key (as the client writes it: CTRL-SHIFT-F) and what it is bound to runs"""
        self.g("__press")(key.encode())

    def chat(self):
        return"\n".join(self.lines)

    def errors(self):
        return [e.decode("utf-8", "replace") for e in (self.g("__errors") or {}).values()]


def texts(frame):
    """the texts of a frame's font strings that show, in the order made"""
    out = []
    for r in list((frame[b"__regions"] or {}).values()):
        if r[b"kind"] == b"FontString" and r[b"shown"] and r[b"text"]:
            out.append(r[b"text"].decode())
    return out


def typed_text(box, text):
    """the player types text into an edit box (its OnTextChanged with userInput true, as the client's)"""
    box.SetText(box, text.encode())
    changed = box[b"scripts"][b"OnTextChanged"]
    if changed:
        changed(box, True)


def type_into(box, text):
    """the player types text into an edit box and leaves it"""
    box.SetFocus(box)
    typed_text(box, text)
    box.ClearFocus(box)


def enter_into(lua, box, text):
    """the player types text into an edit box and presses Enter (held while its OnEnterPressed runs)"""
    box.SetFocus(box)
    typed_text(box, text)
    keys = lua.globals()[b"__keys"]
    keys[b"ENTER"] = True
    try:
        box[b"scripts"][b"OnEnterPressed"](box)
    finally:
        keys[b"ENTER"] = None


def click(frame):
    """a click with the mouse on a frame (the mouse on it, then its OnClick with the frame as self)"""
    if frame[b"__MouseClick"]:
        frame[b"__MouseClick"](frame)
    else:
        frame.Click(frame)


def py(v):
    """a Lua value as Python: a table with keys 1..n a list, other tables dicts, strings text"""
    if lupa.lua_type(v) == "table":
        items = {(k.decode() if isinstance(k, bytes) else k): py(x) for k, x in v.items()}
        if items and sorted(items, key=str) == sorted(range(1, len(items) + 1), key=str):
            return [items[i] for i in range(1, len(items) + 1)]
        return items
    return v.decode() if isinstance(v, bytes) else v


__all__ = ["BASE", "KIT", "ROUTE", "RXP", "RXP_INSTALLED", "STATE_AUDIT", "addon_dir", "Session", "toc", "install", "run_files", "texts", "click", "type_into", "py", "lupa", "KIT_DIR",
           "FIXTURES",
           "shutil", "tempfile"]

# the talent loadouts' commit, as the client answers it: LoadConfig's LoadInProgress is followed a moment later by
# TRAIT_CONFIG_UPDATED of the active config, or CONFIG_COMMIT_FAILED while __talents.fail is set (the one in use stays);
# which loadout is in use is the talent window's to set (UpdateLastSelectedSavedConfigID), at once
KIT += r"""
do
	local load = C_ClassTalents.LoadConfig
	__talents.active = 1
	C_ClassTalents.GetActiveConfigID = function() return __talents.active end
	C_ClassTalents.LoadConfig = function(id, autoApply)
		local result, why = load(id, autoApply)
		if result == Enum.LoadConfigResult.LoadInProgress then
			C_Timer.After(0.5, function()
				__fire(__talents.fail and "CONFIG_COMMIT_FAILED" or "TRAIT_CONFIG_UPDATED", __talents.active)
			end)
		end
		return result, why
	end
	C_ClassTalents.UpdateLastSelectedSavedConfigID = function(spec, id) __talents.selected = id end
end
"""
