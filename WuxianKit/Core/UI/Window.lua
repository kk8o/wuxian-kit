-- The core's window (/wk, the addon compartment): the extensions on the left, the selected one's page on the right, made
-- from what it declared (no extension writes window code): its state and the switch to turn it on or off, its own
-- status line and buttons, its options (the player's choices, made only here or in an OptionsPanel),
-- its scopes to tick "without asking", each ticked one with its budget (a button that goes through the usual ones), and
-- what it can do, a line of titles for each kind. The core's own page lists, instead of what it can do (that is the
-- agent's), what has not run yet, to stop, what ran, to undo, and the lab's modules with their switches (Lab.lua). A
-- page longer than the window scrolls with the mouse wheel (the core's does once it has eight lines of history), and
-- so does the list at the left (no row of it is shown cut at an edge: one that does not fit whole waits for the
-- wheel, and a line at the bottom says how many do). One window: nothing else is spread over the screen.
-- WuxianKit:OptionsPanel(id, parent, width) draws an extension's options in another addon's window with the same
-- controls; both change the same values (the "option" action) and both redraw when one changes.
-- The list, as 无限工坊's App has its extensions: the core's row (扩展框架), then 内置 (无限工坊's own extensions), then
-- 已添加 (the others: another addon's in the game, and the ones added to this computer, which 无限工坊 names:
-- ns.LocalList), each of those with where it runs: a small mark at the right for the game, one for this computer (the
-- name comes first; the words are on the page, and under the mouse). An extension in the game and one of 无限工坊's
-- list are one row when they are one extension (ns.LocalOf: the same id, or its addon among those the local one
-- brings). There is no list of apps: an app is on the page of the extension it came with, under its own heading, as
-- its card (UI.AppCard, AppPanel.lua: 交给 AI for
-- an app with a prompt), and a row whose app runs has a dot (green; gold while it waits). An app's row is found by
-- the extension its declaration names, else the local extension that brought it, else its addon's extension (an addon
-- with apps and no extension is a row itself). Only an app an agent declared by itself, with no extension at all, is
-- a row of its own, in a last group (Agent 应用) that is there only then, its page the card with a remove button.
-- An app whose local extension 无限工坊 does not list (it gave no list, or one without it: the extension is gone, or
-- nobody added it) is on the row of the game extension of that id when there is one, else on a row made from the
-- app's own label; that page says so and its cards have the remove button too, as nothing in 无限工坊's App would take
-- such an app away. A local extension's page (and the row of one in the game too: 游戏选项, then 本机选项) has its
-- local options (from 无限工坊's list) after the game's: the player changes one there and 无限工坊 is told
-- (kit.local.option, sent by the core); the value shows at once, marked until 无限工坊's next list confirms it; the
-- text ones are 无限工坊's App's to change, a line each at the end; all of them dim while 无限工坊 is not linked.
-- The window first opens on the first row with an app that runs (none: the core's). The core's page ends with the
-- hidden apps that run (后台监听: a program's plumbing is not listed, but the player sees what listens and can stop
-- it). WuxianKit:Window(id) opens a row by its id, a local extension's id or an app's. /wk <app> opens the page its
-- card is on; /wk <app> <word or words> gives it the player's command or words (less and more of an app with pace
-- answer with where its activity is now); the
-- words /wk keeps for itself (ns.SLASH_WORDS) come first and are no app's id.
-- UI.Canvas: the drawing pieces, for AppPanel.lua's card (one canvas drawn at a time).
local _, ns = ...
local Kit, L, UI = ns.Kit, ns.L, ns.UI
local S, C = UI.Skin, UI.Skin.C
-- what tells the player's own hand, kept at load (Skin.lua): a macro's /run that replaces these later changes nothing
local Pointed, KeyDown = S.Pointed, S.KeyDown
local typeF, ipairsF, pcallF, issecret = type, ipairs, pcall, issecretvalue
local After = C_Timer.After
local GetBindingKeyF, GetBindingActionF = GetBindingKey, GetBindingAction
local sub, match, find = string.sub, string.match, string.find
local KEY_MODS = { { "ALT", IsAltKeyDown }, { "CTRL", IsControlKeyDown }, { "SHIFT", IsShiftKeyDown },
	{ "META", IsMetaKeyDown } }
local M = ns.Methods

-- the words of the apps' parts (the window's pages, the card, the slash command)
local A = Kit:Words {
	zhCN = {
		PILL = "应用", TEMP = "临时", BY_AGENT = "Agent 声明", REMOVE = "移除",
		APP = "应用 · %s", TEMP_APP = "临时应用 · %s", APP_OPTIONS = "应用选项",
		ADDS = "补充：%s", ADDS_TO = "补充到应用：%s", MANAGED = "在无限工坊 App 中管理",
		UNLISTED = "无限工坊未列出此扩展", GAME_OPTIONS = "游戏选项", LOCAL_OPTIONS = "本机选项",
		LOCAL_TEXT = "以下在无限工坊 App 中修改", LOCAL_VALUE = "%s：%s", LOCAL_DEFAULT = "默认", PENDING = "待确认",
		FACT_GAME = "游戏", FACT_LOCAL = "本机端", LOCAL_STATE = { on = "运行中", idle = "未运行", off = "已停用" },
		LOCAL_ON = "本机端运行中", LOCAL_OFF = "本机端未运行", LOCAL_STOPPED = "已停止",
		LOCAL_LEFT = "本机端无响应，已停止", START = "开始", LIST_MORE = "另有 %d 项",
		LOCAL_HELD = "点「开始」前保持停止",
		WAITING = "等待中", WAIT_HINT = "就绪后自动开始",
		LISTENERS = "后台监听", LISTEN_MORE = "%s 等 %d 项", LISTEN_UNTIL = "至 %s",
		NO_LINK = "无限工坊未连接", NO_LINK_HINT = "打开无限工坊 App，游戏保持在前台或窗口模式",
		EXT_OFF = "扩展「%s」未启用", EXT_OFF_HINT = "启用后才能接入", OPEN_EXT = "打开扩展页",
		UNTIL = "Agent 在场至 %s", PRESENT = "Agent 在场", LEFT = "Agent 已离开",
		SEEN = "最近应答 %d 分钟前", SEEN_NOW = "最近应答 刚刚", UNSEEN = "Agent 尚未应答", SAID = "今天发言 %d 条",
		READY = "可以接入 Agent",
		HAND = "交给 AI", HAND_HOW = "按 Ctrl+C 复制，粘贴到 AI 对话里",
		NAME = "「%s」",
		SENT = "已告知%s：%s", SAID_TO = "已转告%s", NOT_RUNNING = "%s未运行", USAGE = "%s的指令：%s",
		NO_WORDS = "%s不接受指令", HELP = "应用：",
	},
	enUS = {
		PILL = "App", TEMP = "Temporary", BY_AGENT = "Declared by an agent", REMOVE = "Remove",
		APP = "App · %s", TEMP_APP = "Temporary app · %s", APP_OPTIONS = "App options",
		ADDS = "Additions: %s", ADDS_TO = "Adds to the apps: %s", MANAGED = "Managed in the Wuxian Workshop app",
		UNLISTED = "Wuxian Workshop does not list this extension", GAME_OPTIONS = "Game options",
		LOCAL_OPTIONS = "Local options", LOCAL_TEXT = "Changed in the Wuxian Workshop app", LOCAL_VALUE = "%s: %s",
		LOCAL_DEFAULT = "Default", PENDING = "Unconfirmed",
		FACT_GAME = "Game", FACT_LOCAL = "Local part", LOCAL_STATE = { on = "Running", idle = "Not running", off = "Disabled" },
		LOCAL_ON = "Local part running", LOCAL_OFF = "Local part not running", LOCAL_STOPPED = "Stopped",
		LOCAL_LEFT = "Local part not responding, stopped", START = "Start", LIST_MORE = "%d more",
		LOCAL_HELD = "Stays stopped until you click Start",
		WAITING = "Waiting", WAIT_HINT = "Starts by itself once ready",
		LISTENERS = "Background listeners", LISTEN_MORE = "%s, %d in all", LISTEN_UNTIL = "until %s",
		NO_LINK = "Wuxian Workshop not connected", NO_LINK_HINT = "Open the Wuxian Workshop app; keep the game in front or windowed",
		EXT_OFF = "Extension %s is off", EXT_OFF_HINT = "Turn it on to connect", OPEN_EXT = "Open its page",
		UNTIL = "Agent here until %s", PRESENT = "Agent here", LEFT = "Agent has left",
		SEEN = "Last answer %d min ago", SEEN_NOW = "Last answer just now", UNSEEN = "Agent has not answered yet",
		SAID = "Said today: %d",
		READY = "Ready to connect an agent",
		HAND = "Hand to AI", HAND_HOW = "Press Ctrl+C to copy, then paste it into your AI chat",
		NAME = "%s",
		SENT = "Told %s: %s", SAID_TO = "Passed on to %s", NOT_RUNNING = "%s is not running", USAGE = "%s takes: %s",
		NO_WORDS = "%s takes no commands", HELP = "Apps:",
	},
}
UI.AppWords = A

local W, H, LEFT = 670, 520, 206
local TITLE_W = W - LEFT - 210            -- a page's title: room after it for its two capsules
local BODY, ROW = H - 66, 19              -- the page's height; a line's (Put: 14 and 5 between)
local ITEM, FOOT = 22, 18                 -- a row of the list; the line under a list that does not fit
local WANT = 15                           -- seconds a page asked for that is not there yet is waited for
local HISTORY_SHOWN = 8
local KIND_ORDER = { "see", "say", "do", "keep", "point" }
local NUMBER_W = 80                       -- a number option's box
local f                                   -- the frame, made the first time it opens
local selected                            -- the page shown: its row's id (Rows); nil at first
local wanted, wantedAt                    -- a page WuxianKit:Window was asked for and did not find (yet), and when
local cv                                  -- the canvas being drawn: the window (f) or an OptionsPanel

------------------------------------------------------------------------------------------------------------------------
-- a canvas's pieces, from its pools: cv.body holds them, cv.width is its width, cv.y where the next line goes

-- a line of text (single: cut to one line, "..." at the end)
local function Put(x, color, text, width, single)
	cv.nText = cv.nText + 1
	local fs = cv.texts[cv.nText]
	if not fs then
		fs = S.Text(cv.body)
		cv.texts[cv.nText] = fs
	end
	fs:ClearAllPoints()
	fs:SetPoint("TOPLEFT", cv.body, "TOPLEFT", x, -cv.y)
	fs:SetWidth(width or (cv.width - 12 - x))
	fs:SetWordWrap(not single)
	S.Ink(fs, color)
	fs:SetText(text)
	fs:Show()
	cv.y = cv.y + math.max(14, fs:GetStringHeight()) + 5
	return fs
end

local function PutCheck(x, label, on, onClick, labelWidth)
	cv.nCheck = cv.nCheck + 1
	local c = cv.checks[cv.nCheck]
	if not c then
		c = S.Check(cv.body, function(self, checked) if self.onClick then self.onClick(checked, self) end end)
		cv.checks[cv.nCheck] = c
	end
	c:ClearAllPoints()
	c:SetPoint("TOPLEFT", cv.body, "TOPLEFT", x, -cv.y)
	c.label:SetWidth(labelWidth or (cv.width - 42 - x))   -- one line, cut with "..." at the page's edge
	c.label:SetWordWrap(false)
	c.label:SetText(label)
	c.Set(on)
	c.onClick = onClick
	S.Usable(c, true)
	c:Show()
	cv.y = cv.y + 22
	return c
end

-- ends the edit a box of canvas c holds: the keyboard let go, and what was typed (when it changed) given to what it was
-- typed for (the box's own onCommit, as when it loses the keyboard by itself), once the draw is over (Finish: a commit
-- draws again, and must not in the middle of this draw)
local function EndEdit(c, e)
	local typed, commit = e:GetText() or "", e.onCommit
	local changed = typed ~= e.kept
	e.kept = typed                                          -- (so losing the keyboard, below, commits nothing itself)
	e:ClearFocus()
	if changed and commit then
		c.late = c.late or {}
		c.late[#c.late + 1] = function() commit(typed, e) end
	end
end

-- key: what the box edits (a page's option). The boxes are used again by their place, so one that holds the keyboard
-- is still being typed in: for the same key it keeps its text (a redraw does not take it away); for another (another
-- page, the options moved) its edit ends first, so nothing typed for one option is ever committed to another
local function PutEdit(x, text, onCommit, width, key)
	cv.nEdit = cv.nEdit + 1
	local e = cv.edits[cv.nEdit]
	if not e then
		e = S.Edit(cv.body, function(self, value) if self.onCommit then self.onCommit(value, self) end end)
		cv.edits[cv.nEdit] = e
	end
	e:ClearAllPoints()
	e:SetPoint("TOPLEFT", cv.body, "TOPLEFT", x, -cv.y)
	e:SetWidth(width or (cv.width - 32 - x))
	if e:HasFocus() and (key == nil or e.key ~= key) then EndEdit(cv, e) end
	S.Usable(e, true)
	e.key, e.onCommit = key, onCommit
	if not e:HasFocus() then
		e.kept = text
		e:SetText(text)
	end
	e:Show()
	cv.y = cv.y + 28
	return e
end

local function PutButton(x, y, label, primary, onClick, w)
	cv.nButton = cv.nButton + 1
	local b = cv.buttons[cv.nButton]
	if not b then
		b = S.Button(cv.body, label, primary, function(self) if self.onClick then self.onClick(self) end end)
		b:HookScript("OnEnter", function(self)              -- its hint, when it has one (an extension's button)
			if not (self.hint and GameTooltip) then return end
			GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
			GameTooltip:SetText(self.label:GetText() or "")
			GameTooltip:AddLine(self.hint, 0.61, 0.62, 0.65, true)
			GameTooltip:Show()
		end)
		b:HookScript("OnLeave", function(self)
			if GameTooltip and GameTooltip:GetOwner() == self then GameTooltip:Hide() end
		end)
		cv.buttons[cv.nButton] = b
	end
	b.label:SetText(label)
	b.primary, b.onClick, b.hint = primary, onClick, nil
	b:SetSize(w or 86, 22)
	b:ClearAllPoints()
	b:SetPoint("TOPLEFT", cv.body, "TOPLEFT", x, -y)
	S.Enable(b, true)
	b:Show()
	return b
end

-- a button's width for its label, at least least
local function Fit(b, least)
	return math.max(least or 0, math.ceil(b.label:GetStringWidth()) + 20)
end

local function Heading(text)
	cv.y = cv.y + 6
	Put(0, C.gold, text)
end

-- drawing a canvas: Begin, its pieces, Finish (what it did not use of its pools hidden: a box no longer drawn ends its
-- edit as one put to another use does; then, last, what the ended edits commit, each of which may draw again)
local function Begin(c)
	cv = c
	c.nText, c.nCheck, c.nButton, c.nEdit, c.y = 0, 0, 0, 0, 0
end

local function Finish(c)
	for i = c.nText + 1, #c.texts do c.texts[i]:Hide() end
	for i = c.nCheck + 1, #c.checks do c.checks[i]:Hide() end
	for i = c.nButton + 1, #c.buttons do c.buttons[i]:Hide() end
	for i = c.nEdit + 1, #c.edits do
		local e = c.edits[i]
		if e:HasFocus() then EndEdit(c, e) end
		e.key = nil
		e:Hide()
	end
	local late = c.late
	c.late = nil
	for _, commit in ipairs(late or {}) do commit() end
end

------------------------------------------------------------------------------------------------------------------------
-- the player's own hand: what lets more go without them (a scope ticked for pre-approval, its budget raised, an extension
-- or a lab module turned on, an option that widens: whose proposals Gate takes) counts only from their hand, as Run
-- does: a click with the mouse on the control (S.Pointed), text in a box sent with Enter (typed). From Lua (:Click(),
-- /click in a macro, a script's commit) it is refused, said in the chat box, and the page drawn again as it was. Taking
-- one back (a scope unticked, a budget lowered, off) needs no hand: it only lets less go

local function ByHand(control, typed)
	if typed then
		if KeyDown("ENTER") or KeyDown("NUMPADENTER") then return true end
	elseif Pointed(control) then
		return true
	end
	ns.Say(L.BY_HAND_SET)
	UI.Refresh()
	return false
end

------------------------------------------------------------------------------------------------------------------------
-- options, on the window's page and in an OptionsPanel

local function ValueText(o, v)
	if o.kind == "list" then return table.concat(type(v) == "table" and v or {}, L.SEP) end
	return v == nil and "" or tostring(v)
end

-- whether option o going from before to after lets more go without the player (ext:Option's widens: true, a boolean
-- turned on or any other change of another kind; widens(before, after) decides by itself, an error counts as widening)
local function Widens(o, before, after)
	local w = o.widens
	if type(w) == "function" then
		local ok, v = pcall(w, before, after)
		return not ok or (v and true or false)
	end
	if not w then return false end
	if o.kind == "boolean" or o.kind == nil then return after == true and before ~= true end
	return ValueText(o, before) ~= ValueText(o, after)
end

-- a row of buttons ({ label, primary, fn, least, off }) from x0 (0), each as wide as its label (at least least), wrapped
-- at the edge; off: drawn but not to be clicked
local function ButtonRow(list, x0)
	x0 = x0 or 0
	local y, x = cv.y, x0
	for _, it in ipairs(list) do
		local b = PutButton(x, y, it[1], it[2], it[3])
		if it[5] then S.Enable(b, false) end
		local w = Fit(b, it[4] or 48)
		if x > x0 and x + w > cv.width - 12 then             -- no room left on this row: the next
			x, y = x0, y + 28
			b:ClearAllPoints()
			b:SetPoint("TOPLEFT", cv.body, "TOPLEFT", x, -y)
		end
		b:SetWidth(w)
		x = x + w + 6
	end
	cv.y = y + 28
end

-- options from a source: the names in order; entry(name) -> the option ({ title, kind, choices, unit, hint }) and its
-- value; set(name, value) when the player changes it. Each with its control: a check box, a text box, a number box and
-- its unit, a row of buttons (the chosen one gold), a text box of items. indent: each title on the left, its control
-- from there on the same row (the core's page: as its language row), its hint under the control. scope: whose options
-- they are ("ext:tune", "app:guild"), for the boxes' keys (PutEdit). off: shown, dim, and not to be changed
local function Options(order, entry, set, indent, scope, off)
	local x = indent or 0
	local ink = off and C.muted or C.fg
	for _, name in ipairs(order) do
		local o, value = entry(name)
		local key = scope and (scope .. ":" .. name) or nil
		local function Set(v, control)                         -- (a change that widens: from the player's hand only)
			local typed = not (o.kind == "boolean" or o.kind == nil or o.kind == "choice")
			if Widens(o, select(2, entry(name)), v) and not ByHand(control, typed) then return end
			set(name, v)
		end
		if type(o) ~= "table" then                             -- (gone meanwhile)
		elseif o.kind == "boolean" or o.kind == nil then
			S.Usable(PutCheck(0, ns.T(o.title), value, Set), not off)
		else
			if indent then                                     -- the title beside the control
				local y = cv.y + 4
				cv.y = y
				Put(0, ink, ns.T(o.title), indent - 6, true)
				cv.y = o.kind == "choice" and y - 3 or y - 4
			else
				Put(0, ink, ns.T(o.title))
			end
			if o.kind == "number" then
				local y = cv.y
				S.Usable(PutEdit(x, ValueText(o, value), Set, NUMBER_W, key), not off)
				if o.unit ~= nil then
					local after = cv.y
					cv.y = y + 4
					Put(x + NUMBER_W + 8, C.muted, ns.T(o.unit), cv.width - 20 - NUMBER_W - x, true)
					cv.y = after
				end
			elseif o.kind == "choice" then
				local row = {}
				for _, c in ipairs(type(o.choices) == "table" and o.choices or {}) do
					local v = c.value
					if v == nil then v = c[1] end
					row[#row + 1] = { ns.T(c.label or c[2] or v), v == value, function(b) Set(v, b) end, nil, off }
				end
				ButtonRow(row, x)
			else                                                   -- text, list
				S.Usable(PutEdit(x, ValueText(o, value), Set, nil, key), not off)
				if o.kind == "list" and not o.hint then Put(x, C.muted, L.OPTION_LIST_HINT) end   -- its own hint says it
			end
		end
		if type(o) == "table" and o.hint then Put(o.kind == "boolean" and 0 or x, C.muted, ns.T(o.hint)) end
	end
end

-- an extension's options; a change is the "option" action, as the window's always were
local function ExtOptions(ext, indent)
	local id = ext.id
	Options(ext.optionOrder, function(name) return ext.options[name], ext:Get(name) end,
		function(name, v) ns.Act("option", id, name, v) end, indent, "ext:" .. id)
end

-- a local extension's options (无限工坊's list: ns.LocalList), under their heading (本机选项 on the row of one in the
-- game too, 选项 on its own): boolean, number and choice with the controls above, a change the "local.option" action:
-- the new value shows at once, marked 待确认 until 无限工坊's next list confirms it or puts back what holds (none in
-- time: back by itself, ns.SetLocalOption). While 无限工坊 is not linked they are dim and cannot be changed, and a
-- line says so. The texts are 无限工坊's App's to change: after the others, under one line that says so, a line each,
-- "title: value" (none set: its default, else 默认). Their texts are a manifest's: escaped
local function LocalOptions(id, list, heading)
	Heading(heading)
	local off = not Kit:AgentOnline()
	if off then Put(0, C.gold, A.NO_LINK) end
	local byName, texts = {}, {}
	for _, o in ipairs(list) do byName[o.name] = o end
	local function Entry(name)
		local o = byName[name]
		local e = UI.EscapedOption(o)
		if o.pending == nil then return e, o.value end
		e.title = ("%s  |cffd8a85a%s|r"):format(e.title, A.PENDING)
		return e, o.pending.value
	end
	local function Set(name, v) ns.Act("local.option", id, name, v) end
	for _, o in ipairs(list) do
		if o.kind == "text" then
			texts[#texts + 1] = o
		else
			Options({ o.name }, Entry, Set, nil, "local:" .. id, off)
		end
	end
	if #texts == 0 then return end
	Put(0, C.muted, A.LOCAL_TEXT)
	for _, o in ipairs(texts) do
		local value = o.value ~= "" and o.value or o.default
		Put(0, off and C.muted or C.fg, A.LOCAL_VALUE:format(UI.EscapedOption(o).title,
			value ~= nil and value ~= "" and ns.Escape(value) or A.LOCAL_DEFAULT), nil, true)
	end
end

UI.Canvas = { Begin = Begin, Finish = Finish, Put = Put, ButtonRow = ButtonRow, Heading = Heading, Options = Options,
	Current = function() return cv end }

------------------------------------------------------------------------------------------------------------------------
-- an extension's page

local function StateText(e)
	if e.state == "missing" then return L.STATE.missing:format(ns.ReasonText(e.reason)) end
	if e.state == "outdated" then return ns.UnmetText(e.unmet) end
	return L.STATE[e.state] or e.state
end

-- what an outdated or too old extension lacks, as a note under its state when that state is not already it (loaded
-- anyway: on / off; disabled; missing); nil when it lacks nothing
local function GateNote(e)
	if not e.gate or e.state == e.gate then return nil end
	return e.gate == "outdated" and ns.UnmetText(e.unmet) or L.STATE.too_old
end

-- the placeholder of an extension that is not on: one too old for what it needs, or for this WuxianKit, cannot go on by
-- enabling it
local function NotOnText(e)
	if e and e.state == "too_old" then return L.CAPS_AFTER_UPDATE end
	if not (e and e.state == "outdated") then return L.NO_CAPABILITIES end
	for _, u in ipairs(e.unmet or {}) do
		if u.name:lower() == "wuxiankit" then return L.CAPS_AFTER_KIT end
	end
	return L.CAPS_AFTER_ADDON
end

-- what an extension can do: a line of titles for each kind (a title said once); e: its row (ns.ExtensionList)
local function Capabilities(ext, e)
	if ext and ext.active and #ext.capOrder == 0 then return end   -- on, and nothing an agent can call: no heading
	Heading(L.CAPABILITIES)
	if not ext or not ext.active then return Put(0, C.muted, NotOnText(e)) end
	local byKind, seen = {}, {}
	for _, name in ipairs(ext.capOrder) do
		local c = ext.caps[name]
		local title = ns.T(c.title)
		if not seen[c.kind .. title] then
			seen[c.kind .. title] = true
			byKind[c.kind] = byKind[c.kind] or {}
			table.insert(byKind[c.kind], title)
		end
	end
	for _, kind in ipairs(KIND_ORDER) do
		if byKind[kind] then Put(0, C.fg, L.KIND_LINE:format(L.KIND[kind] or kind, table.concat(byKind[kind], L.SEP))) end
	end
end

-- budgets for a ticked scope: { per, most } (and used, how many ran without asking in the last per seconds), or none
-- (true, or a table without them: no limit)
local PRESETS = { { per = 600, most = 1 }, { per = 600, most = 3 }, { per = 600, most = 6 }, { per = 3600, most = 10 } }

local function BudgetKey(b)
	if type(b) == "table" and tonumber(b.per) and tonumber(b.most) then return b.per .. "/" .. b.most end
	return "any"
end

-- the budgets the button goes through: the scope's suggested one, the usual ones, no limit (false); none twice
local function Budgets(scope)
	local out, seen = {}, {}
	local function Add(b)
		local key = BudgetKey(b)
		if seen[key] then return end
		seen[key] = true
		out[#out + 1] = b and { per = b.per, most = b.most } or false
	end
	local suggested = ns.ScopeBudget(scope)
	if suggested then Add(suggested) end
	for _, b in ipairs(PRESETS) do Add(b) end
	Add(false)
	return out
end

local function NextBudget(scope, g)
	local list, key = Budgets(scope), BudgetKey(g)
	for i = 1, #list do
		if BudgetKey(list[i]) == key then return list[i % #list + 1] end
	end
	return list[1]
end

-- whether budget b (false: no limit) lets no more go than grant g does now (ns.Grants' entry: {} for no limit): a limit
-- where it had none, or no more steps in no shorter a time. Going to it needs no hand
local function Tighter(g, b)
	if BudgetKey(g) == "any" then return true end
	if not b then return false end
	return b.most <= g.most and b.per >= g.per
end

local function BudgetText(g)
	if BudgetKey(g) == "any" then return L.BUDGET_ANY end
	local text = L.BUDGET:format(S.Duration(g.per), g.most)
	if tonumber(g.used) then text = text .. " · " .. L.COUNT:format(g.used, g.most) end
	return text
end

-- the lab's modules (Lab.lua), on the lab's own page before its capabilities: a line of what the lab is, then under
-- 模块 each module with its switch (its title, status and version; ticked: it runs and stays on, Lab.Look), and the
-- line that says otherwise (it goes off after a reload, with a module it needs too; it did not start); why it is there; the version by which it is settled; what it needs;
-- who uses it (Lab.UsedBy: what would stop with it), who asked for it undeclared, and the built-in extensions that go on
-- without it. Only here does a switch change (the "lab" action)
local function LabUser(LW, u)
	local where = LW.WHERE[u.where] or u.where
	local state = u.state and LW.USER_STATE[u.state]
	return LW.USER:format(ns.Escape(u.title), state and (where .. " · " .. state) or where)
end

local function LabSwitches()
	local Lab = ns.Lab
	local list = Lab.Info(true)
	if #list == 0 then return end
	local LW = Lab.W
	Put(0, C.muted, LW.LAB_HINT)                            -- (a built-in row has no notes: what the lab is, here)
	Heading(LW.MODULES)
	for _, m in ipairs(list) do
		local id = m.id
		local ticked, note = Lab.Look(id)                   -- (what it does: not the saved switch alone)
		PutCheck(0, LW.MODULE:format(ns.Escape(m.title), LW.STATUS[m.status] or m.status, m.version), ticked,
			function(on, c)
				if on and not ByHand(c) then return end
				ns.Act("lab", id, on)
			end)
		if note then Put(22, C.amber, note) end
		if m.why ~= "" then Put(22, C.muted, ns.Escape(m.why)) end
		if type(m.decide_by) == "string" and m.decide_by ~= "" then
			Put(22, C.muted, LW.DECIDE_BY:format(ns.Escape(m.decide_by)))
		end
		if #m.needs > 0 then
			local names = {}
			for i, need in ipairs(m.needs) do names[i] = ns.Escape(Lab.Name(need)) end
			Put(22, C.muted, LW.NEEDS:format(table.concat(names, L.SEP)))
		end
		local users, late, inside = {}, {}, {}
		for _, u in ipairs(m.used_by or {}) do
			if u.kind == "builtin" then
				inside[#inside + 1] = LabUser(LW, u)
			elseif u.declared == false then
				late[#late + 1] = ns.Escape(u.title)
			else
				users[#users + 1] = LabUser(LW, u)
			end
		end
		Put(22, C.muted, #users > 0 and LW.USED_BY:format(table.concat(users, L.SEP)) or LW.USED_BY_NONE)
		if #late > 0 then Put(22, C.amber, LW.UNDECLARED_BY:format(table.concat(late, L.SEP))) end
		if #inside > 0 then Put(22, C.muted, LW.INSIDE:format(table.concat(inside, L.SEP))) end
	end
end

-- the hidden apps that run (UI.Listeners, AppPanel.lua), under their heading: a line each (its name, what it hears,
-- until when) with a stop. None: nothing drawn
local function Listeners()
	local list = UI.Listeners()
	if #list == 0 then return end
	Heading(A.LISTENERS)
	for _, a in ipairs(list) do
		local parts = {}
		if a.hears then parts[#parts + 1] = a.hears end
		if a.ends then parts[#parts + 1] = A.LISTEN_UNTIL:format(date("%H:%M", a.ends)) end
		local y = cv.y
		Put(0, C.fg, #parts > 0 and ("%s  |cff9c9ea6%s|r"):format(a.name, table.concat(parts, " · ")) or a.name,
			W - LEFT - 150, true)
		PutButton(W - LEFT - 128, y - 2, L.STOP, false, function() ns.Act("app.stop", a.id) end, 70)
	end
end

------------------------------------------------------------------------------------------------------------------------
-- the rows of the list

-- what an addon's .toc says of it (## Version, ## Author ...), or nil
local function Meta(addon, field)
	local ok, v = pcall(C_AddOns.GetAddOnMetadata, addon, field)
	if ok and type(v) == "string" and v ~= "" then return v end
end

-- Rows(): the list's groups in order ({ kind (core, sys, custom, agent), list }) and every row. A row: { id (what
-- `selected` holds), title, version, addon, author, notes, where (game, local, both), state (on, off, disabled,
-- missing), apps (its rows of UI.Apps; one with unlisted: 无限工坊's list came without its local extension), running,
-- waiting (one of its apps is), localId, localOptions and part (a local extension's, or one in the game too: its id
-- in 无限工坊's list, its local options, its entry there), and one of: ext (a row of ns.ExtensionList, with its
-- fields), managed (a local extension: 无限工坊's App turns it on and off), unlisted (a local extension 无限工坊 does
-- not list, known by its apps' label only: they can be removed here), loose (an agent's app with no extension: app,
-- temp), or none (an addon with apps and no extension) }. Texts are ready to draw
local function Rows()
	local groups = { { kind = "core", list = {} }, { kind = "sys", list = {} }, { kind = "custom", list = {} },
		{ kind = "agent", list = {} } }
	local all, byId, byAddon, byLocal, half = {}, {}, {}, {}, {}
	local function Add(g, e)
		e.apps = {}
		table.insert(groups[g].list, e)
		all[#all + 1] = e
		return e
	end
	for _, e in ipairs(ns.ExtensionList()) do
		e.ext, e.where = true, "game"
		byId[e.id] = e
		if e.addon and not e.builtin then byAddon[e.addon] = byAddon[e.addon] or e end
		Add(e.core and 1 or e.official and 2 or 3, e)
		local x = ns.LocalOf(e.id, not e.builtin and e.addon or nil)   -- its half on this computer: one row for both
		if x and not half[x] then half[x] = e end
	end
	for _, x in ipairs(ns.LocalList()) do                    -- the ones on this computer, as 无限工坊 names them
		local row = half[x]
		if row then                                           -- in the game too: its row there, marked
			row.where, row.adds = "both", x.adds
			row.author = row.author or (x.author and ns.Escape(x.author))
		else
			row = Add(3, { id = "local:" .. x.id, title = ns.Escape(x.title), version = x.version and ns.Escape(x.version),
				author = x.author and ns.Escape(x.author), notes = x.notes and ns.Escape(x.notes), where = x.where,
				state = x.on and "on" or "off", managed = true, adds = x.adds })
		end
		row.localId, row.localOptions, row.part = x.id, x.options, x
		byLocal[x.id] = row
	end
	for _, a in ipairs(UI.Apps()) do
		local outside = a.by ~= "addon"                       -- not an addon's own declaration
		local row = a.extension and byId[a.extension] or a.localId and byLocal[a.localId] or nil
		if not row and a.localId and byId[a.localId] then     -- no list (yet), or not in it: the game extension of that id
			row = byId[a.localId]
			a.unlisted = ns.LocalKnown()
		end
		row = row or not outside and a.addon and byAddon[a.addon] or nil
		if row then                                           -- (found)
		elseif a.localId then                                 -- not in 无限工坊's list (or no list): the app's own label
			row = Add(3, { id = "local:" .. a.localId, title = a.from, where = "local", state = "on", unlisted = true,
				localId = a.localId })
			byLocal[a.localId] = row
		elseif not outside and a.addon then                   -- an addon with apps and no extension: the addon
			local ok, _, title = pcall(C_AddOns.GetAddOnInfo, a.addon)
			row = Add(3, { id = "addon:" .. a.addon, title = ok and type(title) == "string" and title ~= "" and title
				or ns.Escape(a.addon), addon = a.addon, version = Meta(a.addon, "Version"), author = Meta(a.addon, "Author"),
				where = "game", state = "on" })
			byAddon[a.addon] = row
		else                                                  -- an agent's, by itself
			row = Add(4, { id = "app:" .. a.id, app = a.id, title = a.title, temp = a.temp, loose = true, state = "on" })
		end
		table.insert(row.apps, a)
		row.running = row.running or a.on
		row.waiting = row.waiting or a.waiting ~= nil
	end
	return groups, all
end

-- the row a page names: a row's own id (an extension's id, "local:<id>" ...), else the row of the local extension of
-- that id ("local:<id>" too: one in the game too is the game's row), else the row app `page` ("app:<id>" too) is on.
-- nil: none
local function Find(page)
	local _, all = Rows()
	for _, e in ipairs(all) do
		if e.id == page then return e.id end
	end
	local part = page:match("^local:(.+)$") or page
	for _, e in ipairs(all) do
		if e.localId == part then return e.id end
	end
	local app = page:match("^app:(.+)$") or page
	for _, e in ipairs(all) do
		for _, a in ipairs(e.apps) do
			if a.id == app then return e.id end
		end
	end
end

-- whether the window is drawing the page of row id now (the card: no button to a page that is this one)
function UI.OnPage(id) return cv == f and f ~= nil and selected == id end

------------------------------------------------------------------------------------------------------------------------
-- the pages

-- a page's title, then its capsules: its kind, and where it runs (none: no second capsule)
local function Title(text, kind, tone, where)
	local title = Put(0, C.fg, text, TITLE_W, true)
	f.pill.Set(kind, tone)
	f.pill:ClearAllPoints()
	f.pill:SetPoint("LEFT", title, "LEFT", math.min(math.ceil(title:GetStringWidth()), TITLE_W) + 8, 0)
	f.pill:Show()
	f.where:SetShown(where ~= nil)
	if where then
		f.where.Set(L.WHERE[where] or where, "sys")
		f.where:ClearAllPoints()
		f.where:SetPoint("LEFT", f.pill, "RIGHT", 6, 0)
	end
end

-- the local extensions that are on and add to app id (无限工坊's list), their titles in a line; nil: none
local function Adders(id)
	local names = {}
	for _, x in ipairs(ns.LocalList()) do
		for _, app in ipairs(x.on and x.adds or {}) do
			if app == id then names[#names + 1] = ns.Escape(x.title) end
		end
	end
	return #names > 0 and table.concat(names, L.SEP) or nil
end

-- a row's apps, each under its heading: its card (its own options under 应用选项: the page has the extension's 选项
-- too; with 移除 when 无限工坊 does not list its extension), then the local extensions that add to it
local function Apps(e)
	for _, a in ipairs(e.apps) do
		local id = a.id
		Heading((a.temp and A.TEMP_APP or A.APP):format(a.title))
		UI.AppCard(id, (e.unlisted or a.unlisted) and { { A.REMOVE, false, function() ns.Act("app.forget", id) end } }
			or nil, A.APP_OPTIONS)
		local adds = Adders(a.id)
		if adds then Put(0, C.muted, A.ADDS:format(adds)) end
	end
end

-- the half of an extension on this computer in a word: 运行中, 未运行 (on, its program not running), 已停用
local function PartWord(x)
	return A.LOCAL_STATE[not x.on and "off" or x.running and "on" or "idle"]
end

-- the words that are there, one space between
local function Words(...)
	local out = {}
	for i = 1, select("#", ...) do
		local w = select(i, ...)
		if w ~= nil and w ~= "" then out[#out + 1] = w end
	end
	return table.concat(out, " ")
end

local function Page(e)
	local ext = e.ext and ns.extensions[e.id] or nil
	local part = e.part                                     -- its entry in 无限工坊's list (a local extension, or both)
	local both = e.ext and part ~= nil                      -- one extension, its two halves on this page
	Title(e.title or e.id, e.official and L.GROUP.sys or L.GROUP.custom, e.official and "sys" or "custom", e.where)
	local facts = {}
	if both then                                            -- "游戏 1.2.0 已启用 · 本机端 1.2.0 运行中"
		facts[1] = Words(A.FACT_GAME, e.version, StateText(e))
		facts[2] = Words(A.FACT_LOCAL, part.version and ns.Escape(part.version), PartWord(part))
	elseif part then
		if e.version then facts[#facts + 1] = L.VERSION:format(e.version) end
		facts[#facts + 1] = PartWord(part)
	else
		if e.ext or e.version then facts[#facts + 1] = L.VERSION:format(e.version or "?") end
		if e.ext then facts[#facts + 1] = StateText(e) end
	end
	if not e.builtin and e.addon and e.addon ~= e.title then facts[#facts + 1] = e.addon end
	if e.author then facts[#facts + 1] = L.AUTHOR:format(e.author) end
	if #facts > 0 then Put(0, C.muted, table.concat(facts, " · ")) end
	if e.ext and GateNote(e) then Put(0, C.amber, GateNote(e)) end
	if e.lab_unmet then Put(0, C.amber, ns.Lab.UnmetText(e.lab_unmet)) end   -- (it runs without them: 需要实验室模块「状态机」…)
	if e.notes then Put(0, C.muted, e.notes) end
	if e.managed then Put(0, C.muted, A.MANAGED) end        -- on, off, removed: in 无限工坊's App, not here
	if e.unlisted then Put(0, C.muted, A.UNLISTED) end      -- (nothing there to remove it with: its apps' cards do)
	if e.adds and #e.adds > 0 then                          -- the apps it adds to (their documents, their wakes)
		local names = {}
		for _, id in ipairs(e.adds) do names[#names + 1] = UI.AppTitle(id) end
		Put(0, C.muted, A.ADDS_TO:format(table.concat(names, L.SEP)))
	end
	-- (an outdated or too old one the kit did not load has no switch: it cannot go on; one loaded anyway keeps on / off,
	-- and its switch)
	local held = e.state == "outdated" or e.state == "too_old"
	if e.ext and not e.core and not ns.FIXED[e.id] and e.state ~= "disabled" and e.state ~= "missing" and not held then
		PutCheck(0, L.ENABLED, ext ~= nil and ext.active == true, function(on, c)
			if on and not ByHand(c) then return end
			ns.Act("switch", e.id, on)
		end)
	end
	if ext and ns.Lab and ext == ns.Lab.ext then LabSwitches() end   -- the lab: its modules' switches, then the rest
	if e.core then                                          -- the core: the language, the chosen one marked
		local y = cv.y + 4
		cv.y = y
		Put(0, C.fg, L.LANGUAGE, 70)
		local choice = ns.LanguageChoice()
		for i, lang in ipairs(ns.LANGUAGES) do
			PutButton(76 + (i - 1) * 84, y - 3, lang[2] or L.LANG_AUTO, lang[1] == choice,
				function() ns.Act("language", lang[1]) end, 78)
		end
		cv.y = y + 26
		if ext and #ext.optionOrder > 0 then ExtOptions(ext, 76) end   -- its options (称呼) as rows like the language's
	end
	if ext and ext.active then
		if ext.status then
			local ok, line = pcall(ext.status, ext)
			if ok and line then Put(0, C.sky, ns.Text(line)) end
		end
		if ext.buttons then                                   -- its buttons: a switch gold while on, its hint a tooltip
			local y, x, notes, seen = cv.y, 0, {}, {}
			for i, b in ipairs(ext.buttons) do
				local on = false
				if b.on then
					local ok, v = pcall(b.on, ext)
					on = ok and v and true or false
				end
				local btn = PutButton(x, y, ns.T(b.label), on, function() ns.Act("button", e.id, i) end)
				btn.hint = b.hint and ns.T(b.hint) or nil
				x = x + 96
				local note = b.note and ns.T(b.note)
				if note and not seen[note] then
					seen[note] = true
					notes[#notes + 1] = note
				end
			end
			cv.y = y + 30
			for _, note in ipairs(notes) do Put(0, C.muted, note) end   -- the lines under the row
		end
	end
	Apps(e)                                                 -- the apps it came with
	if ext and not e.core and #ext.optionOrder > 0 then     -- the player's choices for it, made here and only here
		Heading(both and A.GAME_OPTIONS or L.OPTIONS)
		ExtOptions(ext)
	end
	if e.localOptions then                                  -- its local part's, after the game's
		LocalOptions(e.localId, e.localOptions, both and A.LOCAL_OPTIONS or L.OPTIONS)
	end
	if e.core then                                          -- the core: what has not run yet, a stop for each
		local open = ns.Open()
		if #open > 0 then
			Heading(L.OPEN)
			for _, id in ipairs(open) do
				local p = ns.Get(id)
				local y = cv.y
				Put(0, C.fg, ("#%d  |cff7fb3e0%s|r  %s"):format(p.id, L.OPEN_STATE[p.state] or p.state,
					p.title or p.steps[1].preview[1] or ""), W - LEFT - 150, true)
				PutButton(W - LEFT - 128, y - 2, p.state == "pending" and L.DECLINE or L.CANCEL, false,
					function() ns.Act("decline", id) end, 70)
			end
		end
	end
	if ext and #ext.scopeOrder > 0 then                     -- each ticked one with its budget, a click the next one
		Heading(L.PERMISSIONS)
		Put(0, C.muted, L.PERMISSIONS_HINT)
		local grants = ns.Grants()
		for _, scope in ipairs(ext.scopeOrder) do
			local g = grants[scope]
			local y = cv.y
			local function Grant(on, c)
				if on and not ByHand(c) then return end
				ns.Act("grant", scope, on)
			end
			if g then
				local b = PutButton(0, y - 3, BudgetText(g), false, function(b)
					local next = NextBudget(scope, g)
					if not Tighter(g, next) and not ByHand(b) then return end
					ns.Act("grant", scope, true, next)
				end)
				local w = Fit(b, 90)
				b:SetWidth(w)
				b:ClearAllPoints()
				b:SetPoint("TOPLEFT", cv.body, "TOPLEFT", cv.width - 12 - w, -(y - 3))
				PutCheck(0, ns.T(ext.scopes[scope]), true, Grant, cv.width - 62 - w)
			else
				PutCheck(0, ns.T(ext.scopes[scope]), false, Grant)
			end
		end
	end
	if not e.core then
		if e.ext then Capabilities(ext, e) end                 -- (a local extension's are 无限工坊's tools, not the game's)
		return
	end
	Heading(L.HISTORY)                                      -- the core: what ran, newest first
	do
		local h = ns.History()
		if #h == 0 then Put(0, C.muted, L.NO_HISTORY) end
		for i = #h, 1, -1 do
			if #h - i == HISTORY_SHOWN then
				Put(0, C.muted, L.HISTORY_MORE:format(i))
				break
			end
			local x = h[i]
			local first = x.steps[1] and x.steps[1].preview and x.steps[1].preview[1] or ""
			local y = cv.y
			Put(0, x.undone and C.muted or C.fg, ("#%d  %s  %s%s"):format(x.id, date("%H:%M", x.ran),
				x.undone and ("(" .. L.UNDONE_MARK .. ")  ") or "", x.title or first), W - LEFT - 150, true)
			if x.undoable and not x.undone then
				PutButton(W - LEFT - 128, y - 2, L.UNDO, false, function() ns.Act("undo", x.id) end, 70)
			end
		end
	end
	Listeners()                                            -- what listens in the background, whoever started it
end

-- the page of an app an agent declared by itself: its title (a temporary one's capsule says so), who declared it, its
-- card with a remove button
local function AppPage(e)
	Title(e.title, e.temp and A.TEMP or A.PILL, "custom")
	Put(0, C.muted, A.BY_AGENT)
	UI.AppCard(e.app, { { A.REMOVE, false, function() ns.Act("app.forget", e.app) end } })
end

------------------------------------------------------------------------------------------------------------------------
-- the window

local function Frame()
	if f then return f end
	f = S.Panel("WuxianKitWindow", W, H, "window", true)    -- solid: the chat behind it does not show through its pages
	-- a scrolled part's thumb: a thin bar at its right, there only while it has more than it shows
	local function Thumb(scroll, dx)
		local t = f:CreateTexture(nil, "OVERLAY")
		S.Fill(t, C.goldD)
		t:Hide()
		function scroll.place()
			local range, top, view = scroll.range or 0, scroll:GetVerticalScroll(), scroll:GetHeight()
			t:SetShown(range > 0)
			if range <= 0 then return end
			local h = math.max(24, math.floor(view * view / (view + range)))
			t:ClearAllPoints()
			t:SetPoint("TOPRIGHT", scroll, "TOPRIGHT", dx, -math.floor((view - h) * math.min(1, top / range) + 0.5))
			t:SetSize(3, h)
		end
		scroll.thumb = t
	end
	-- a scrolled part's own fill, over whatever lies between the window and its page
	local function Solid(scroll)
		local bg = scroll:CreateTexture(nil, "BACKGROUND")
		bg:SetAllPoints()
		S.Fill(bg, C.panel)
	end
	tinsert(UISpecialFrames, "WuxianKitWindow")             -- Esc closes it
	f.title = S.Text(f, C.gold)
	f.title:SetPoint("TOPLEFT", 14, -12)
	f.title:SetText(L.TITLE)
	f.agent = S.Text(f, C.muted)
	f.agent:SetPoint("TOPLEFT", 14, -32)
	f.close = S.Button(f, "×", false, function() f:Hide() end)
	f.close:SetSize(24, 24)
	f.close:SetPoint("TOPRIGHT", -8, -8)
	f.side = CreateFrame("ScrollFrame", nil, f)              -- the list, cut at the window's edge, scrolled by the wheel
	f.side:SetPoint("TOPLEFT", 10, -56)
	f.side:SetSize(LEFT - 10, BODY)
	f.side:EnableMouseWheel(true)
	f.side:SetScript("OnMouseWheel", function(self, delta)
		self:SetVerticalScroll(math.max(0, math.min(self:GetVerticalScroll() - delta * 2 * 24, f.sideRange or 0)))
		UI.FitList()
	end)
	Solid(f.side)
	Thumb(f.side, -1)
	f.foot = S.Text(f, C.muted, true)                        -- under a list that does not fit: how many rows are below
	f.foot:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", 18, 12)
	f.foot:Hide()
	f.list = CreateFrame("Frame", nil, f.side)
	f.list:SetSize(LEFT - 10, BODY)
	f.side:SetScrollChild(f.list)
	f.items, f.nItems, f.nHeads = {}, 0, 0
	f.scroll = CreateFrame("ScrollFrame", nil, f)            -- the page, cut at the window's edge, scrolled by the wheel
	f.scroll:SetPoint("TOPLEFT", LEFT + 14, -56)
	f.scroll:SetSize(W - LEFT - 28, BODY)
	f.scroll:EnableMouseWheel(true)
	f.scroll:SetScript("OnMouseWheel", function(self, delta)
		self:SetVerticalScroll(math.max(0, math.min(self:GetVerticalScroll() - delta * 3 * ROW, f.range or 0)))
		self.place()
	end)
	Solid(f.scroll)
	Thumb(f.scroll, 7)
	f.body = CreateFrame("Frame", nil, f.scroll)
	f.body:SetSize(W - LEFT - 28, BODY)
	f.width = W - LEFT - 28
	f.scroll:SetScrollChild(f.body)
	f.more = S.Text(f, C.muted, true)
	f.more:SetPoint("TOPRIGHT", -40, -34)
	f.more:SetText(L.SCROLL)
	f.texts, f.checks, f.buttons, f.edits, f.heads = {}, {}, {}, {}, {}
	f.pill, f.where = S.Pill(f.body), S.Pill(f.body)
	local sep = f:CreateTexture(nil, "BORDER")
	sep:SetPoint("TOPLEFT", LEFT + 2, -56)
	sep:SetSize(1, H - 66)
	S.Fill(sep, C.line)
	return f
end

local function Item(i)
	local b = f.items[i]
	if not b then
		b = CreateFrame("Button", nil, f.list)
		b:SetSize(LEFT - 14, 22)
		b.bg = b:CreateTexture(nil, "BACKGROUND")
		b.bg:SetAllPoints()
		b.dot = b:CreateTexture(nil, "ARTWORK")             -- one of its apps runs: a dot before the title
		b.dot:SetSize(6, 6)
		b.dot:SetPoint("LEFT", 3, 0)
		if b.CreateMaskTexture and b.dot.AddMaskTexture then
			local m = b:CreateMaskTexture()
			m:SetTexture("Interface\\Masks\\CircleMaskScalable", "CLAMPTOBLACKADDITIVE", "CLAMPTOBLACKADDITIVE")
			m:SetAllPoints(b.dot)
			b.dot:AddMaskTexture(m)
		end
		b.label = S.Text(b, C.fg)
		b.label:SetPoint("LEFT", 12, 0)
		b.label:SetWordWrap(false)                          -- a long title: one line, cut with "..."
		b.state = S.Text(b, C.muted, true)                  -- a temporary app's word, dim, at the right
		b.state:SetPoint("RIGHT", -8, 0)
		b.state:SetJustifyH("RIGHT")
		b.marks = {}                                        -- where it runs: a mark for the game, one for this computer
		for i, place in ipairs({ "game", "local" }) do
			local m = b:CreateTexture(nil, "ARTWORK")
			m:SetSize(6, 6)
			m:SetPoint("RIGHT", -19 + (i - 1) * 10, 0)
			S.Fill(m, place == "game" and C.sky or C.gold)
			if b.CreateMaskTexture and m.AddMaskTexture then
				local mask = b:CreateMaskTexture()
				mask:SetTexture("Interface\\Masks\\CircleMaskScalable", "CLAMPTOBLACKADDITIVE", "CLAMPTOBLACKADDITIVE")
				mask:SetAllPoints(m)
				m:AddMaskTexture(mask)
			end
			b.marks[place] = m
		end
		b:SetScript("OnClick", function(self)
			selected, wanted = self.id, nil
			f.scroll:SetVerticalScroll(0)
			UI.Refresh()
		end)
		b:SetScript("OnEnter", function(self)               -- the marks in words (and a name cut short, whole)
			if not (self.where and GameTooltip) then return end
			GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
			GameTooltip:SetText(("%s\n|cff9c9ea6%s|r"):format(self.label:GetText() or "",
				L.WHERE[self.where] or self.where))
			GameTooltip:Show()
		end)
		b:SetScript("OnLeave", function(self)
			if GameTooltip and GameTooltip:GetOwner() == self then GameTooltip:Hide() end
		end)
		f.items[i] = b
	end
	return b
end

-- the list as it fits: of a list longer than its place the rows and headings cut at an edge are not shown (the wheel
-- brings them whole), and the line under it says how many rows are below
function UI.FitList()
	local top, view = f.side:GetVerticalScroll(), f.side:GetHeight()
	local below = 0
	for i = 1, f.nItems do
		local b = f.items[i]
		b:SetShown(b.top >= top - 0.5 and b.top + ITEM <= top + view + 0.5)
		if b.top + ITEM > top + view + 0.5 then below = below + 1 end
	end
	for i = 1, f.nHeads do
		local h = f.heads[i]
		h:SetShown(h.top >= top - 0.5 and h.top + 20 <= top + view + 0.5)
	end
	f.foot:SetShown(below > 0)
	if below > 0 then f.foot:SetText(A.LIST_MORE:format(below)) end
	f.side.place()
end

function UI.DrawWindow()
	if not (f and f:IsShown()) then return end
	f.title:SetText(L.TITLE)
	f.more:SetText(L.SCROLL)
	f.agent:SetText(not ns.bound and "" or Kit:AgentOnline() and L.AGENT_ON or L.AGENT_OFF)   -- none without 无限工坊
	local groups, all = Rows()
	if wanted then                                          -- a page asked for before its row was there
		if GetTime() - wantedAt > WANT then
			wanted = nil
		else
			local want = Find(wanted)
			if want then
				selected, wanted, f.reveal = want, nil, true
				f.scroll:SetVerticalScroll(0)
			end
		end
	end
	local current
	for _, e in ipairs(all) do
		if e.id == selected then current = e end
	end
	if not current then                                    -- none chosen yet, or gone: the first whose app runs, else the core
		for _, e in ipairs(all) do
			if e.running then current = current or e end
		end
		current = current or all[1]
		selected, f.reveal = current.id, true
	end
	f.ticks = #current.apps > 0                            -- (UI.TickApps)
	local n, nHead, y = 0, 0, 0
	local at                                               -- the selected row's place in the list
	for _, g in ipairs(groups) do
		if #g.list > 0 then
			if g.kind ~= "core" then                          -- (the core's row: by itself, above the groups)
				nHead = nHead + 1
				local h = f.heads[nHead] or S.Text(f.list, C.muted, true)
				f.heads[nHead] = h
				h:ClearAllPoints()
				h:SetPoint("TOPLEFT", f.list, "TOPLEFT", 8, -y - 3)
				h:SetText(L.GROUP[g.kind])
				h.top = y
				y = y + 20
			end
			for _, e in ipairs(g.list) do
				n = n + 1
				local b = Item(n)
				b:ClearAllPoints()
				b:SetPoint("TOPLEFT", 0, -y)
				b.id, b.top = e.id, y
				if e.id == selected then at = y end
				local tag = e.temp and A.TEMP or ""
				b.state:SetText(tag)
				b.state:SetShown(tag ~= "")
				b.where = g.kind == "custom" and e.where or nil     -- its marks: the name has the row but for them
				b.marks.game:SetShown(b.where == "game" or b.where == "both")
				b.marks["local"]:SetShown(b.where == "local" or b.where == "both")
				b.label:SetText(e.title or e.id)
				b.label:SetWidth(LEFT - 34
					- (b.where and 24 or tag ~= "" and math.ceil(b.state:GetStringWidth()) + 6 or 0))
				b.dot:SetShown(e.running and true or false)
				S.Fill(b.dot, e.waiting and C.gold or C.ok)
				S.Fill(b.bg, e.id == selected and C.goldSoft or C.panel2)
				S.Ink(b.label, e.state == "on" and C.fg or C.muted)
				y = y + 24
			end
			y = y + 8
		end
	end
	for i = n + 1, #f.items do f.items[i]:Hide() end
	for i = nHead + 1, #f.heads do f.heads[i]:Hide() end
	f.nItems, f.nHeads = n, nHead
	local view = y - 8 > BODY and BODY - FOOT or BODY      -- a list that does not fit: room under it for its line
	f.side:SetHeight(view)
	f.sideRange = math.max(0, y - 8 - view)                -- how far the list scrolls
	f.list:SetHeight(view + f.sideRange)
	local top = math.min(f.side:GetVerticalScroll(), f.sideRange)
	if f.reveal and at then                                -- a page just chosen for the player: its row in sight
		if at < top then top = math.max(0, at - 20) elseif at + ITEM > top + view then top = at + ITEM - view end
	end
	f.reveal = nil
	f.side:SetVerticalScroll(top)
	f.side.range = f.sideRange
	UI.FitList()
	Begin(f)
	if current.loose then AppPage(current) else Page(current) end
	f.range = math.max(0, f.y + 8 - BODY)                  -- how far the page scrolls
	f.body:SetHeight(BODY + f.range)
	if f.scroll:GetVerticalScroll() > f.range then f.scroll:SetVerticalScroll(f.range) end
	f.more:SetShown(f.range > 0)
	f.scroll.range = f.range
	f.scroll.place()
	Finish(f)
end

------------------------------------------------------------------------------------------------------------------------
-- WuxianKit:OptionsPanel(id, parent, width): extension id's options in another addon's window

local panels = setmetatable({}, { __mode = "k" })       -- every panel made (and the apps' cards), to redraw

-- another panel to redraw with the window: p:Refresh() while it is visible (AppPanel.lua's cards)
function UI.AddPanel(p) panels[p] = true end

local function DrawPanel(p)
	if not ns.extensions[p.ext.id] then return end
	Begin(p)
	ExtOptions(p.ext)
	Finish(p)
	p:SetHeight(math.max(1, p.y))
end

-- a frame in parent, width wide (parent's width, else 300), its height as its options take; p:Refresh() draws it
-- again (it does by itself when it shows and when an option changes). nil when there is no such extension or it has
-- no options
function Kit:OptionsPanel(id, parent, width)
	local ext = type(id) == "string" and ns.extensions[id]
	if not ext or #ext.optionOrder == 0 then return nil end
	parent = parent or UIParent
	width = tonumber(width) or (parent.GetWidth and parent:GetWidth()) or 0
	if not (ns.Finite(width) and width > 0) then width = 300 end
	local p = CreateFrame("Frame", nil, parent)
	p:SetWidth(width)
	p.ext, p.body, p.width = ext, p, width
	p.texts, p.checks, p.buttons, p.edits = {}, {}, {}, {}
	p.Refresh = DrawPanel
	p:SetScript("OnShow", DrawPanel)
	panels[p] = true
	DrawPanel(p)
	return p
end

function UI.Toggle()
	Frame()
	if f:IsShown() then
		f:Hide()
	else
		S.Place(f, "window", "CENTER", 60, -20)          -- clear of the frame code WoWBridge shows top left
		f:Show()
		UI.DrawWindow()
	end
end

-- WuxianKit:Window(page): the window, open and in front, on an extension's page ("tune", "chat" ...; "kit" the core's),
-- on a local extension's ("voice" or "local:voice": the row of its half in the game when it has one), or on the page
-- an app's card is on (the app's id, or "app:<id>"): an extension of that name comes first, then a local extension,
-- then an app. Without one, on the page it showed last (at first the first whose app runs, else the core's). One that
-- is not there: the page it showed, and false; should its row come within a few seconds (无限工坊's list after a
-- reload), the window goes there then. For other addons' buttons (WoWBridge's panel, its minimap button, an addon's
-- own slash command)
function Kit:Window(page)
	Frame()
	local want = type(page) == "string" and Find(page) or nil
	wanted = nil
	if want then
		if want ~= selected then
			selected = want
			f.scroll:SetVerticalScroll(0)
		end
		f.reveal = true
	elseif type(page) == "string" then
		wanted, wantedAt = page, GetTime()
	end
	if not f:IsShown() then
		S.Place(f, "window", "CENTER", 60, -20)
		f:Show()
	end
	f:Raise()
	UI.DrawWindow()
	return want ~= nil or type(page) ~= "string"
end

function UI.Refresh()
	UI.DrawProposal()
	UI.DrawWindow()
	for p in pairs(panels) do
		if p:IsVisible() then p:Refresh() end
	end
end

-- every few seconds (AppPanel.lua): a page with an app's card drawn again ("last answer n min ago")
function UI.TickApps()
	if f and f:IsShown() and f.ticks then UI.DrawWindow() end
end

function UI.Tick()
	UI.TickProposal()
	if f and f:IsShown() then f.agent:SetText(not ns.bound and "" or Kit:AgentOnline() and L.AGENT_ON or L.AGENT_OFF) end
end

------------------------------------------------------------------------------------------------------------------------
-- what the window's own buttons do, the slash command, the key bindings, the addon compartment

ns.AddAction("switch", function(id, on)
	local ok, why = ns.Switch(id, on)
	UI.Refresh()
	return ok, why
end)
ns.AddAction("option", function(id, name, value)
	local ext = ns.extensions[id]
	local ok = ext ~= nil and ns.SetOption(ext, name, value)
	UI.Refresh()
	return ok
end)
ns.AddAction("local.option", function(id, name, value)
	local ok = ns.SetLocalOption(id, name, value)
	UI.Refresh()
	return ok
end)
ns.AddAction("language", function(choice)
	ns.SetLanguage(choice)
	return true
end)
ns.AddAction("button", function(id, i)
	local ext = ns.extensions[id]
	local b = ext and ext.buttons and ext.buttons[i]
	if not b then return false end
	local ok = ns.Safe(b.fn, ext)
	UI.Refresh()
	return ok
end)

-- /wk <app> <rest>: the page its card is on when nothing follows; a word that names one of its controls (UI.AppControl: a word of
-- ns.CONTROL_WORDS, or the cmd or the label of one of its own) the command, given by its cmd; else the player's words,
-- when it takes them; else what it takes. Only a rest of one word is a command: words that begin with one ("stop
-- greeting new members") are what the player says
local function AppCommand(id, rest)
	if rest == "" then return Kit:Window("app:" .. id) end
	local name = A.NAME:format(UI.AppTitle(id))
	local c = not rest:find("%s") and UI.AppControl(id, rest) or nil
	if c then
		local ok, told = Kit:AppControl(id, c.cmd)
		if not ok then return ns.Say(A.NOT_RUNNING:format(name)) end
		if type(told) == "table" and told.activity then     -- less, more of an app with pace: where its activity is now
			local aw = ns.apps.W
			local words = { quiet = aw.A_QUIET, normal = aw.A_NORMAL, lively = aw.A_LIVELY }
			if told.edge then return ns.Say(aw.ACTIVITY_EDGE[told.activity] or words[told.activity]) end
			return ns.Say(aw.ACTIVITY_STEP:format(words[told.was] or told.was, words[told.activity] or told.activity))
		end
		return ns.Say(A.SENT:format(name, c.label))
	end
	if Kit:AppSay(id, rest) then return ns.Say(A.SAID_TO:format(name)) end
	local words = UI.AppWordList(id)
	if words == "" then return ns.Say(A.NO_WORDS:format(name)) end
	ns.Say(A.USAGE:format(name, words))
end

-- /wk's own words (lowercase), each with what it does with the rest of the line. They come before an extension's
-- command and an app's id, so neither can take one. ns.SLASH_WORDS: the set of them, for whoever checks a name
-- (Decl.lua's CheckId: an app's id is none of these)
local SLASH = {}

-- /wk yes | no [n]: the one numbered, the one shown, or the oldest. Yes (the key binding's too) runs only what the
-- window's Run would (UI.Ready: every step seen, the wait over; a number not in front comes to the front), else says why
local function Answer(yes, rest)
	local id = tonumber(rest:match("^(%d+)"))
	id = id or UI.Current() or (yes and ns.Waiting() or ns.Open())[1]
	if not id then return ns.Say(yes and L.NONE_PENDING or L.NONE_OPEN) end
	local p = ns.Get(id)
	if not (p and (p.state == "pending" or not yes and (p.state == "waiting" or p.state == "queued"))) then
		return ns.Say(L.NOT_OPEN:format(id))
	end
	local why = yes and UI.Ready(id)
	if why then return ns.Say(L.YES_WAIT[why]:format(id)) end
	ns.Act(yes and "run" or "decline", id)
end

-- Run stays the player's own hand: /wk yes counts only typed in a chat box and sent with Enter, not from a macro (its
-- lines go by a hidden edit box of the client's), nor from Lua (SlashCmdList.WUXIANKIT('yes'), ChatEdit_SendText). It
-- is taken when the line comes (the box it came from is a chat frame's, one hooked before, Enter held down, and the
-- last change of its text was the player's typing: OnTextChanged's userInput, so a line a script put there with
-- SetText or ChatFrameUtil.OpenChat for the player's next Enter is not, and the line the player typed is this /wk yes:
-- a /run typed and sent that puts /wk yes in the box and sends it is not), and runs once that box's OnEnterPressed is
-- over (its hook, after the client's own): a line sent another way never gets there, and is refused on the next frame.
-- The key binding (WuxianKit_Yes) runs only while its key is held down, a key the player bound in the game's key
-- bindings (RunKeys, below).
local typed = {}                                   -- [edit box] = true: a chat frame's, OnEnterPressed hooked
local user = {}                                    -- [edit box] = true: the last change of its text was the player's
local said = {}                                    -- [edit box] = the text the player last typed there
local asked                                        -- { rest, box }: /wk yes taken, waiting for its box's Enter

local function Entered(box)
	local a = asked
	if a and a.box == box then
		asked = nil
		Answer(true, a.rest)
	end
end

local function Changed(box, userInput)
	user[box] = userInput == true
	if userInput == true then
		local text = box.GetText and box:GetText()
		said[box] = typeF(text) == "string" and text or nil
	end
end

-- the line the player typed is this /wk yes (with this rest): a script run by the player's Enter on another line (/run
-- that puts /wk yes in the box and sends it, as ChatEdit_SendText; the client tells the box's change only later) sends
-- a line the player never typed
local function Typed(box, rest)
	local text = said[box]
	if typeF(text) ~= "string" then return false end
	local cmd, word, more = text:match("^%s*(/%S+)%s+(%S+)%s*(.-)%s*$")
	return cmd ~= nil and cmd:lower() == "/wk" and word:lower() == "yes" and more == rest
end

-- the chat frames' edit boxes hooked (the client makes one for each chat tab and whisper window)
local function HookBoxes()
	local function Hook(box)
		if typeF(box) == "table" and box.HookScript and not typed[box] then
			typed[box] = true
			box:HookScript("OnEnterPressed", Entered)
			box:HookScript("OnTextChanged", Changed)
		end
	end
	for i = 1, NUM_CHAT_WINDOWS or 10 do Hook(_G["ChatFrame" .. i .. "EditBox"]) end
	for _, name in ipairsF(typeF(CHAT_FRAMES) == "table" and CHAT_FRAMES or {}) do Hook(_G[name .. "EditBox"]) end
end
HookBoxes()
ns.When("load", HookBoxes)
if typeF(FCF_OpenTemporaryWindow) == "function" then hooksecurefunc("FCF_OpenTemporaryWindow", HookBoxes) end

local Down = KeyDown

function SLASH.yes(rest, box)
	if not (box and typed[box] and (Down("ENTER") or Down("NUMPADENTER"))) then
		HookBoxes()
		return ns.Say(L.BY_HAND)
	end
	if not (user[box] and Typed(box, rest)) then return ns.Say(L.BY_HAND) end   -- (put there, or sent, by a script)
	local a = { rest = rest, box = box }
	asked = a
	After(0, function()
		if asked == a then
			asked = nil
			ns.Say(L.BY_HAND)
		end
	end)
end
function SLASH.no(rest) Answer(false, rest) end

function SLASH.lang(rest)
	local want = ({ auto = "auto", zh = "zhCN", zhcn = "zhCN", en = "enUS", enus = "enUS" })[rest:lower()]
	if not want then return ns.Say(L.LANG_USAGE) end
	ns.Act("language", want)
end

function SLASH.help()
	ns.Say(L.HELP)
	local words = {}
	for word, c in pairs(ns.Commands()) do
		if c.ext.active and c.help and not SLASH[word] then words[#words + 1] = word end
	end
	table.sort(words)
	for _, word in ipairs(words) do ns.Say(L.HELP_COMMAND:format(word, ns.T(ns.Commands()[word].help))) end
	local apps = UI.Apps()
	if #apps > 0 then ns.Say(A.HELP) end
	for _, a in ipairs(apps) do
		local takes = UI.AppWordList(a.id)
		ns.Say(L.HELP_COMMAND:format(a.id, a.title .. (takes ~= "" and (" · " .. takes) or "")))
	end
end

ns.SLASH_WORDS = {}
for word in pairs(SLASH) do ns.SLASH_WORDS[word] = true end

SLASH_WUXIANKIT1 = "/wk"
SlashCmdList.WUXIANKIT = function(msg, box)
	local cmd, rest = (msg or ""):match("^%s*(%S*)%s*(.-)%s*$")
	cmd = cmd:lower()
	local command = ns.Commands()[cmd]
	if SLASH[cmd] then                                      -- /wk's own, before any other's
		SLASH[cmd](rest, box)
	elseif command and command.ext.active then             -- an extension's own: /wk <word> ...
		ns.Safe(command.fn, command.ext, rest)
	elseif cmd ~= "" and ns.App(cmd) then                  -- an app's: /wk <app> [word or words]
		AppCommand(cmd, rest)
	else
		UI.Toggle()
	end
end

-- the key bindings' names (the client's key binding settings read them), in the language in force
local function Bindings()
	BINDING_HEADER_WUXIANKIT = L.BINDING_HEADER
	BINDING_NAME_WUXIANKIT_YES = L.BINDING_YES
	BINDING_NAME_WUXIANKIT_NO = L.BINDING_NO
end
Bindings()
ns.When("load", Bindings)                               -- the player's language is known from here
ns.OnChange(function(what)
	if what ~= "language" then return end
	Bindings()
	local choice = ns.LanguageChoice()
	for _, lang in ipairs(ns.LANGUAGES) do
		if lang[1] == choice then ns.Say(L.LANG_SET:format(lang[2] or L.LANG_AUTO_LONG)) end
	end
	UI.Refresh()
end)

-- Run's keys (WUXIANKIT_YES) count only as the player bound them in the game's key bindings (the settings panel, or
-- quick keybind mode): those bound at the first login (none known yet: what is bound then), kept in WuxianKitDB.runKeys
-- for the binding set in use (the account's, or the character's), and taken again whenever the bindings change while
-- the key bindings are open, and when they close. A key bound to Run another way (a macro's SetBinding, even with
-- SaveBindings and a reload) is not taken: the chat box says so once, pressing it says so again, and the /wk window
-- shows Run's keys. (A script that opens the settings panel to bind is not told apart: the gate is what loads.)
local trusted                                      -- [key] = true: Run's keys as the player bound them; nil: not known
local told = {}                                    -- [key] = true: said already that it is not taken
local panels = {}                                  -- the game's key bindings, as the client made them (kept once seen)

local function RunKeys()
	local out = {}
	if not GetBindingKeyF then return out end
	for _, k in ipairsF({ GetBindingKeyF("WUXIANKIT_YES") }) do
		if typeF(k) == "string" then out[#out + 1] = k end
	end
	return out
end

local function SetName()
	local set = GetCurrentBindingSet and GetCurrentBindingSet()
	return set == 2 and ("char:" .. tostring(UnitGUID and UnitGUID("player") or "?")) or "account"
end

local function Keep()                              -- the keys bound now are the player's
	local list = RunKeys()
	trusted, told = {}, {}
	for _, k in ipairsF(list) do trusted[k] = true end
	if ns.db then
		ns.db.runKeys = typeF(ns.db.runKeys) == "table" and ns.db.runKeys or {}
		ns.db.runKeys[SetName()] = list
	end
end

local function Known()                             -- at login: the saved ones, else what is bound now
	local saved = ns.db and typeF(ns.db.runKeys) == "table" and ns.db.runKeys[SetName()]
	if typeF(saved) ~= "table" then return Keep() end
	trusted = {}
	for _, k in ipairsF(saved) do
		if typeF(k) == "string" then trusted[k] = true end
	end
end

local function Open()                              -- the key bindings are open now
	for _, p in ipairsF(panels) do
		local ok, on = pcallF(M.IsShown, p)
		if ok and on then return true end
	end
	return false
end

local function Panel(name)                         -- kept the first time it is the client's own frame
	local p = _G[name]
	if typeF(p) ~= "table" or not M.IsShown or not pcallF(M.IsShown, p) then return end
	for _, q in ipairsF(panels) do
		if q == p then return end
	end
	panels[#panels + 1] = p
	if p.HookScript then p:HookScript("OnHide", function() if trusted then Keep() end end) end
end

local function Panels()
	Panel("SettingsPanel")
	Panel("QuickKeybindFrame")
end

local keys = CreateFrame("Frame")
keys:RegisterEvent("UPDATE_BINDINGS")
keys:RegisterEvent("ADDON_LOADED")
keys:SetScript("OnEvent", function(_, event, name)
	if event == "ADDON_LOADED" then
		if name == "Blizzard_QuickKeybind" or name == "Blizzard_Settings_Shared" then Panels() end
		return
	end
	if not trusted then return end                  -- (before the login: the bindings as they load)
	if Open() then return Keep() end
	for _, k in ipairsF(RunKeys()) do
		if not trusted[k] and not told[k] then
			told[k] = true
			ns.Say(L.RUN_KEY_NEW:format(k))
		end
	end
	UI.Refresh()
end)
ns.When("login", function()
	Panels()
	Known()
end)

-- Run's keys for the /wk window: "F9", those not taken marked (nil: none bound), and whether one is not taken
function UI.RunKeyText()
	local parts, untaken = {}, false
	for _, k in ipairsF(RunKeys()) do
		local ok = trusted and trusted[k]
		parts[#parts + 1] = ok and k or L.RUN_KEY_NOT_TAKEN:format(k)
		untaken = untaken or not ok
	end
	return #parts > 0 and table.concat(parts, L.SEP) or nil, untaken
end

-- whether a key bound to Run is held down now, with its modifiers, and the keys held are not another binding's
-- (SHIFT-F bound to a macro while F is Run's); the second answer: the key held, when it is Run's but not taken
local function RunKeyHeld()
	if not (GetBindingKeyF and GetBindingActionF) then return false end
	local untaken
	for _, key in ipairsF(RunKeys()) do
		local base = (key == "-" or sub(key, -2) == "--") and "-" or match(key, "([^%-]+)$")
		if base and Down(base) then
			local want, combo = "-" .. sub(key, 1, #key - #base), ""
			local ok = true
			for _, m in ipairsF(KEY_MODS) do
				local d = typeF(m[2]) == "function" and m[2]()
				local held = not (issecret and issecret(d)) and d and true or false
				local wanted = find(want, "-" .. m[1] .. "-", 1, true) ~= nil
				if wanted and not held then ok = false end
				if held then combo = combo .. m[1] .. "-" end
			end
			local action = ok and GetBindingActionF(combo .. base, true)
			if ok and (action == "WUXIANKIT_YES" or action == "" or action == nil) then
				if trusted and trusted[key] then return true end
				untaken = key
			end
		end
	end
	return false, untaken
end

function WuxianKit_Yes()
	local held, untaken = RunKeyHeld()
	if untaken then return ns.Say(L.RUN_KEY_NEW:format(untaken)) end
	if not held then return ns.Say(L.BY_HAND) end
	Answer(true, "")
end
function WuxianKit_No() SlashCmdList.WUXIANKIT("no") end

-- whether text a key or a macro runs (a macro's text, a key's command) runs a proposal: /wk yes (any of /wk's names, in
-- any case), WuxianKit_Yes, /wk's function called from Lua, a click on a frame of WuxianKit's. Run stays the player's
-- own: a key for it they bind in the game's key bindings (WUXIANKIT_YES), a macro for it they write; a proposal sets up
-- neither (tune.binding.set and tune.macro.set refuse them), else a key pressed for something else would run the next
-- one, another player's too. What it catches are the plain ways to write it, not every way Lua can
function ns.RunsProposals(text)
	if type(text) ~= "string" then return false end
	local t = text:lower()
	if t:find("wuxiankit_yes", 1, true) then return true end
	if t:find("wuxiankit", 1, true) and (t:find("slashcmdlist", 1, true) or t:find("/click", 1, true)) then return true end
	local names = { "/wk", "/wuxiankit" }
	for i = 1, 9 do
		local name = rawget(_G, "SLASH_WUXIANKIT" .. i)
		if type(name) == "string" then names[#names + 1] = name:lower() end
	end
	for _, name in ipairs(names) do
		if t:find(name:gsub("%p", "%%%0") .. "%s+yes") then return true end
	end
	return false
end
function WuxianKit_OnCompartment() UI.Toggle() end

-- the addon compartment's tooltip: the title, and a line when an extension is outdated or too old (its gate; loaded or
-- not, but not one disabled in the addon list or missing), the too old after the outdated (never a chat line). The client hands over (the addon's name, the menu's button); the button is the one
-- frame among them
local OUTDATED = "|cffe89a3c%s|r"

function UI.OutdatedLine()
	local kit, other, old = 0, 0, 0
	for _, e in ipairs(ns.ExtensionList()) do
		local counted = e.state ~= "disabled" and e.state ~= "missing"     -- (loaded anyway: counted, on or off)
		if counted and e.gate == "too_old" then old = old + 1 end
		if counted and e.gate == "outdated" then
			local byKit = false
			for _, u in ipairs(e.unmet or {}) do
				if u.name:lower() == "wuxiankit" then byKit = true end
			end
			if byKit then kit = kit + 1 else other = other + 1 end
		end
	end
	local lines = {}
	if kit > 0 then lines[#lines + 1] = OUTDATED:format(L.OUTDATED_KIT:format(kit)) end
	if other > 0 then lines[#lines + 1] = OUTDATED:format(L.OUTDATED_ADDON:format(other)) end
	if old > 0 then lines[#lines + 1] = OUTDATED:format(L.TOO_OLD:format(old)) end
	return #lines > 0 and table.concat(lines, "\n") or nil
end

function WuxianKit_OnCompartmentEnter(...)
	if not GameTooltip then return end
	local owner
	for i = 1, select("#", ...) do
		local v = select(i, ...)
		if type(v) == "table" and type(v.GetObjectType) == "function" then owner = v end
	end
	if not owner then return end
	local line = UI.OutdatedLine()
	GameTooltip:SetOwner(owner, "ANCHOR_LEFT")
	GameTooltip:SetText(L.TITLE .. (line and "\n" .. line or ""))
	GameTooltip:Show()
end

function WuxianKit_OnCompartmentLeave(...)
	if not GameTooltip then return end
	for i = 1, select("#", ...) do
		local v = select(i, ...)
		if type(v) == "table" and GameTooltip:GetOwner() == v then GameTooltip:Hide() end
	end
end
