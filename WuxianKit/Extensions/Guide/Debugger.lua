-- 状态机调试 (the state machines' debugger, part of 界面指引): the UI tree's state slots as the player acts, for a person
-- to see whether each one moves as the game does. A see-through panel: the slots now (what changed flashes), the values
-- a slot has had and the moves between them, the change stream with what moved each item (by), the waits under way,
-- and at the bottom the JSON 无限工坊's App gets for what is picked: the panel asks WoWBridge.Call itself, the same call
-- the App's goes through, so it is the same text, not a copy made to look like it. On the screen it frames what the
-- picked slot is about (a window, the confirm dialog, the box with the keyboard, the menu), where the tree says it is.
-- A person marks a wrong move (T:Review): guide.reviews hands the marks on. It only reads: nothing here clicks.
-- /wk sm, the button beside 界面树, or the option.
local Kit = WuxianKit
local S, C = Kit.Skin, Kit.Skin.C
local T = Kit.UITree
local guide = Kit:Extension("guide")

local L = Kit:Words {
	zhCN = { TITLE = "状态机调试", OPT = "状态机调试", OPT_HINT = "七个状态槽、转换流、等待，以及工坊 App 收到的 JSON。也可以用 /wk sm。",
		HELP = "打开或关闭状态机调试", CLOSE = "关闭", FOLD = "收起", UNFOLD = "展开", BACK = "底衬 %d%%",
		SLOTS = "状态条", STATES = "状态槽与消息", GRAPH = "状态图 · %s", STREAM = "转换流", ALL = "全部", ONLY = "只看 %s", WAITS = "等待",
		TRY = "试等", MISSED = "漏了", JSON = "JSON · %s · %d 字节", NO_WB = "没有 WoWBridge：工坊 App 收不到数据，这里也没有 JSON。",
		PRETTY = "排版", RAW = "原文", MARK = "标错", WRONG = "变错了", LATE = "晚了", UNWANTED = "不该变",
		MARKED = "已标 %d 条", NOW = "刚刚", AGO = "%d 秒前", READ_NOW = "现读", NO_WAITS = "没有进行中的等待",
		WAIT_ROW = "#%d %s · 已等 %.0f / %d 秒", TRY_HINT = "试等：选一个条件，30 秒内成立就会出现在转换流里",
		NONE_SEEN = "这次还没变过", MISSED_DONE = "已记下：在 #%d 漏了一次变化", MARK_DONE = "已标 #%d：%s",
		PLAYER = "player" },
	enUS = { TITLE = "State machines", OPT = "State machines", OPT_HINT = "The seven state slots, the change stream, the "
			.. "waits, and the JSON 无限工坊's App gets. Also /wk sm.",
		HELP = "open or close the state machines' debugger", CLOSE = "Close", FOLD = "Fold", UNFOLD = "Unfold", BACK = "back %d%%",
		SLOTS = "Slots", STATES = "slots and messages", GRAPH = "Graph · %s", STREAM = "Changes", ALL = "all", ONLY = "only %s", WAITS = "Waits",
		TRY = "Try a wait", MISSED = "Missed", JSON = "JSON · %s · %d bytes", NO_WB = "No WoWBridge: the App gets nothing, and there is no JSON here.",
		PRETTY = "Pretty", RAW = "Raw", MARK = "Mark", WRONG = "wrong", LATE = "late", UNWANTED = "unwanted",
		MARKED = "%d marked", NOW = "now", AGO = "%ds ago", READ_NOW = "read now", NO_WAITS = "no wait under way",
		WAIT_ROW = "#%d %s · %.0f / %d s", TRY_HINT = "Try a wait: pick a condition; when it holds within 30 s it shows in the changes",
		NONE_SEEN = "no change yet", MISSED_DONE = "noted: a change missed at #%d", MARK_DONE = "marked #%d: %s",
		PLAYER = "player" },
}

local floor, max, min = math.floor, math.max, math.min
local isS = issecretvalue or function() return false end

local W, ROW, PAD = 460, 16, 10
local STATE_SLOTS = { "soft", "interaction", "windows", "menu", "popup", "focus", "cursor" }
local BACKS = { 0, 0.3, 0.6, 0.85 }
local GREY, GREEN, RED, GOLD, BLUE = "|cff9c9ea6", "|cff6fcf97", "|cfff28b82", "|cffd8a85a", "|cff7fb3e0"

local win
local sel = { kind = "slot", slot = "interaction" }
local mode = "state"                                -- the stream: state (the slots, messages, waits), slot (the picked one's), all
local MODES = { "state", "slot", "all" }
local IN_STATE = { soft = true, interaction = true, windows = true, menu = true, popup = true, focus = true, cursor = true,
	message = true, wait = true }
local pretty = false
local dirty, refreshed = true, 0
local note, noteAt
local Render
local soon = false

-- a render shortly (several changes in one frame make one); a ticker keeps the ages and the waits moving while it shows
local function Soon()
	dirty = true
	if soon or not (C_Timer and C_Timer.After) then return end
	soon = true
	C_Timer.After(0.1, function()
		soon = false
		if Render then Render() end
	end)
end

------------------------------------------------------------------------------------------------------------------------
-- what is heard: per slot how often it moved, when last, and the values it had with the moves between them

local stats = {}                                    -- slot -> { count, seq, at, seen = { label = order }, order = {labels}, moves = { "a>b" = n } }
local flashes = {}                                  -- slot -> GetTime() of the last change

local function Plain(s) return (tostring(s):gsub("|", "||")) end

local function Short(s, n)
	s = tostring(s)
	local out, c = {}, 0
	for ch in s:gmatch("[%z\1-\127\194-\244][\128-\191]*") do
		c = c + 1
		if c > n then
			out[#out + 1] = ".."
			break
		end
		out[#out + 1] = ch
	end
	return table.concat(out)
end

-- a slot's value in a few words: what the graph calls a state
local function Label(slot, v)
	if v == false or v == nil then return "false" end
	if isS(v) then return "<secret>" end
	if type(v) ~= "table" then return tostring(v) end
	if slot == "interaction" then
		local who = type(v.unit) == "table" and not v.unit.secret and v.unit.name
		return tostring(v.type or v.code or "?") .. (who and (" · " .. who) or "")
	elseif slot == "windows" then
		return tostring(v.name or "?") .. (v.tab and (" tab " .. v.tab) or "")
	elseif slot == "menu" then
		return "open"
	elseif slot == "popup" then
		return tostring(v.which or "?")
	elseif slot == "focus" then
		return tostring(v.path or "?")
	elseif slot == "cursor" then
		return tostring(v.type or "?") .. (v.id and (" " .. tostring(v.id)) or "")
	elseif slot == "soft" then
		return tostring(v.secret and "<secret>" or v.name or v.kind or "?")
	end
	return "{..}"
end

-- the windows slot is a list: its value now is the names, first opened first
local function NowLabel(slot)
	local v = T.state and T.state[slot]
	if slot == "windows" then
		if type(v) ~= "table" or #v == 0 then return "[]" end
		local names = {}
		for i, w in ipairs(v) do names[i] = Label("windows", w) end
		return table.concat(names, ", ")
	end
	return Label(slot, v)
end

local function Heard(item)
	local slot = item.slot
	flashes[slot] = GetTime()
	if item.from ~= nil then
		local st = stats[slot]
		if not st then
			st = { count = 0, seen = {}, order = {}, moves = {} }
			stats[slot] = st
		end
		st.count, st.seq, st.at = st.count + 1, item.seq, GetTime()
		local a, b = Label(slot, item.from), Label(slot, item.to)
		for _, l in ipairs({ a, b }) do
			if not st.seen[l] then
				st.order[#st.order + 1] = l
				st.seen[l] = #st.order
			end
		end
		local k = a .. "\0" .. b
		st.moves[k] = (st.moves[k] or 0) + 1
	end
	Soon()
end

T:On("*", Heard)

------------------------------------------------------------------------------------------------------------------------
-- the JSON the App gets: WoWBridge.Call, the call its own requests go through

local function Bridge(name, args)
	local wb = WoWBridge
	if type(wb) ~= "table" or type(wb.Call) ~= "function" then return nil end
	local ok, text = pcall(wb.Call, "WuxianKit", name, args or {})
	if ok and type(text) == "string" then return text end
end

-- the end of the JSON value that starts at i (an object, an array, a string, or a word / number)
local function ValueEnd(s, i)
	local c = s:sub(i, i)
	if c == '"' then
		local j = i + 1
		while j <= #s do
			local d = s:sub(j, j)
			if d == "\\" then j = j + 2 elseif d == '"' then return j else j = j + 1 end
		end
		return #s
	elseif c == "{" or c == "[" then
		local depth, j, inStr = 0, i, false
		while j <= #s do
			local d = s:sub(j, j)
			if inStr then
				if d == "\\" then j = j + 1 elseif d == '"' then inStr = false end
			elseif d == '"' then
				inStr = true
			elseif d == "{" or d == "[" then
				depth = depth + 1
			elseif d == "}" or d == "]" then
				depth = depth - 1
				if depth == 0 then return j end
			end
			j = j + 1
		end
		return #s
	end
	local e = s:find("[,}%]]", i)
	return e and e - 1 or #s
end

-- where `"key":value` sits in s (1-based, inclusive), the first one
local function Span(s, key)
	local a, b = s:find('"' .. key .. '":', 1, true)
	if not a then return end
	return a, ValueEnd(s, b + 1)
end

-- whitespace only: the same text, laid out
local function Pretty(s)
	local out, depth, inStr, i = {}, 0, false, 1
	local function nl() out[#out + 1] = "\n" .. ("  "):rep(depth) end
	while i <= #s do
		local c = s:sub(i, i)
		if inStr then
			out[#out + 1] = c
			if c == "\\" then
				out[#out + 1] = s:sub(i + 1, i + 1)
				i = i + 1
			elseif c == '"' then
				inStr = false
			end
		elseif c == '"' then
			inStr = true
			out[#out + 1] = c
		elseif c == "{" or c == "[" then
			local close = c == "{" and "}" or "]"
			if s:sub(i + 1, i + 1) == close then
				out[#out + 1] = c .. close
				i = i + 1
			else
				out[#out + 1] = c
				depth = depth + 1
				nl()
			end
		elseif c == "}" or c == "]" then
			depth = depth - 1
			nl()
			out[#out + 1] = c
		elseif c == "," then
			out[#out + 1] = c
			nl()
		elseif c == ":" then
			out[#out + 1] = ": "
		else
			out[#out + 1] = c
		end
		i = i + 1
	end
	return table.concat(out)
end

-- what the picked thing is, as the App would ask for it: (name, args, key to mark)
local function Asked()
	if sel.kind == "item" then
		return "guide.changes", { since = sel.seq - 1, slots = { sel.slot } }, nil
	elseif sel.kind == "wait" then
		return "guide.waits", {}, nil
	end
	return "guide.state", {}, sel.slot
end

------------------------------------------------------------------------------------------------------------------------
-- on the screen: what the picked slot is about, framed where the tree says it is

local boxes = {}

local function Box(i)
	local b = boxes[i]
	if b then return b end
	b = CreateFrame("Frame", nil, UIParent)
	b:SetFrameStrata("TOOLTIP")
	b:EnableMouse(false)
	T:Skip(b)
	b.edges = {}
	for k = 1, 4 do
		local t = b:CreateTexture(nil, "OVERLAY")
		S.Fill(t, C.sky, 0.95)
		b.edges[k] = t
	end
	b.edges[1]:SetPoint("TOPLEFT") b.edges[1]:SetPoint("TOPRIGHT") b.edges[1]:SetHeight(2)
	b.edges[2]:SetPoint("BOTTOMLEFT") b.edges[2]:SetPoint("BOTTOMRIGHT") b.edges[2]:SetHeight(2)
	b.edges[3]:SetPoint("TOPLEFT") b.edges[3]:SetPoint("BOTTOMLEFT") b.edges[3]:SetWidth(2)
	b.edges[4]:SetPoint("TOPRIGHT") b.edges[4]:SetPoint("BOTTOMRIGHT") b.edges[4]:SetWidth(2)
	b.tag = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	b.tag:SetPoint("BOTTOMLEFT", b, "TOPLEFT", 0, 2)
	S.Ink(b.tag, C.sky)
	boxes[i] = b
	return b
end

-- a rect of game window pixels (top left) as UIParent's units
local function Put(b, x, y, w, h, tag)
	local _, physH = GetPhysicalScreenSize()
	local u = UIParent:GetEffectiveScale() * physH / 768
	b:ClearAllPoints()
	b:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", x / u, (physH - y) / u)
	b:SetSize(max(4, w / u), max(4, h / u))
	b.tag:SetText(tag and Plain(Short(tag, 40)) or "")
	b:Show()
end

local function FrameRect(f)
	if type(f) ~= "table" or not T.Live(f) then return end
	local x, y, w, h = T.Rect(f)
	if x and not isS(x) then return x, y, w, h end
end

local function Frames()
	local out = {}
	local function add(f, tag)
		local x, y, w, h = FrameRect(f)
		if x then out[#out + 1] = { x, y, w, h, tag } end
	end
	local st = T.state or {}
	local slot = sel.slot
	if sel.kind == "item" then
		local item
		for _, it in ipairs(T:Changes(sel.seq - 1, { sel.slot }).items) do
			if it.seq == sel.seq then item = it end
		end
		if item and item.slot == "input" and item.x then
			out[#out + 1] = { item.x - 6, item.y - 6, 12, 12, item.path or item.button }
		elseif item and item.name then
			add(_G[item.name], item.name)
		end
		if #out > 0 then return out end
	end
	if slot == "windows" then
		for _, w in ipairs(type(st.windows) == "table" and st.windows or {}) do add(_G[w.name], w.name) end
	elseif slot == "interaction" and st.interaction then
		for _, w in ipairs(type(st.windows) == "table" and st.windows or {}) do
			if w.interaction == st.interaction.type then add(_G[w.name], st.interaction.type) end
		end
	elseif slot == "menu" and st.menu then
		add(T:Menu(), "menu")
	elseif slot == "popup" and st.popup then
		for i = 1, 4 do
			local f = _G["StaticPopup" .. i]
			if f and f.which == st.popup.which and T.Live(f) then add(f, st.popup.which) end
		end
	elseif slot == "focus" and st.focus then
		add(T:Resolve(st.focus.path), st.focus.path)
	end
	return out
end

local function Frame()
	local list = (win and win:IsShown() and not win.folded) and Frames() or {}
	for i, r in ipairs(list) do
		if i > 8 then break end
		Put(Box(i), r[1], r[2], r[3], r[4], r[5])
	end
	for i = #list + 1, #boxes do boxes[i]:Hide() end
end

------------------------------------------------------------------------------------------------------------------------
-- the panel

-- rows of a list: columns of these widths (each a text of its own: the font is not of one width), then r.text for the
-- rest; meta: a text at the right end, of that width
local function Rows(parent, n, height, onClick, cols, meta)
	local rows = {}
	for i = 1, n do
		local r = CreateFrame("Button", nil, parent)
		r:SetHeight(height or ROW)
		r:SetPoint("TOPLEFT", 0, -(i - 1) * (height or ROW))
		r:SetPoint("TOPRIGHT", 0, -(i - 1) * (height or ROW))
		r.bg = r:CreateTexture(nil, "BACKGROUND")
		r.bg:SetAllPoints()
		r.bg:SetColorTexture(0, 0, 0, 0)
		local x = 4
		r.cols = {}
		for k, w in ipairs(cols or {}) do
			local c = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
			c:SetPoint("LEFT", x, 0)
			c:SetWidth(w - 4)
			c:SetJustifyH("LEFT")
			c:SetWordWrap(false)
			r.cols[k] = c
			x = x + w
		end
		if meta then
			r.meta = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
			r.meta:SetPoint("RIGHT", -4, 0)
			r.meta:SetWidth(meta)
			r.meta:SetJustifyH("RIGHT")
			r.meta:SetWordWrap(false)
			S.Ink(r.meta, C.muted)
		end
		r.text = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
		r.text:SetPoint("LEFT", x, 0)
		r.text:SetPoint("RIGHT", meta and r.meta or r, meta and "LEFT" or "RIGHT", -4, 0)
		r.text:SetJustifyH("LEFT")
		r.text:SetWordWrap(false)
		r:RegisterForClicks("LeftButtonUp")
		r:SetScript("OnClick", function(self) if onClick then onClick(self) end end)
		rows[i] = r
	end
	return rows
end

local function Heading(parent, anchor, y)
	local fs = parent:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	fs:SetPoint("TOPLEFT", anchor, "BOTTOMLEFT", 0, y or -6)
	S.Ink(fs, C.gold)
	return fs
end

local function Small(parent, label, onClick, w)
	local b = S.Button(parent, label, false, onClick)
	b:SetSize(w or 56, 18)
	b.label:SetFontObject("GameFontHighlightSmall")
	return b
end

local function Pick(kind, slot, seq, id)
	sel = { kind = kind, slot = slot, seq = seq, id = id }
	dirty = true
	Render()
end

-- the marking menu of a stream row
local marker
local function Marker(row)
	if not marker then
		marker = CreateFrame("Frame", nil, win)
		marker:SetFrameStrata("FULLSCREEN_DIALOG")
		marker:SetSize(186, 26)
		local bg = marker:CreateTexture(nil, "BACKGROUND")
		bg:SetAllPoints()
		S.Fill(bg, C.ink, 0.95)
		local prev
		for _, k in ipairs({ "wrong", "late", "unwanted" }) do
			local b = Small(marker, L[k:upper()], function()
				local m = T:Review(k, marker.seq)
				marker:Hide()
				if m then note, noteAt = L.MARK_DONE:format(marker.seq, L[k:upper()]), GetTime() end
				dirty = true
				Render()
			end, 58)
			if prev then b:SetPoint("LEFT", prev, "RIGHT", 3, 0) else b:SetPoint("LEFT", 4, 0) end
			prev = b
		end
		marker:EnableMouse(true)
		T:Skip(marker)
	end
	marker.seq = row.seq
	marker:ClearAllPoints()
	marker:SetPoint("RIGHT", row, "RIGHT", -40, 0)
	marker:Show()
end

local function TryWait(cond)
	T:Wait(cond, 30)
	note, noteAt = L.TRY_HINT, GetTime()
	dirty = true
end

local TRIES = { { menu = true }, { popup = true }, { interaction = true }, { cursor = true }, { focus = true },
	{ menu = false } }
local tryAt = 0

local function Build()
	win = S.Panel("WuxianKitStateDebugger", W, 720, "smdebug")
	T:Skip(win)
	for _, r in ipairs({ win:GetRegions() }) do               -- the panel's own fill: its strength is the back's
		if r.GetDrawLayer and r:GetDrawLayer() == "BACKGROUND" then win.back = r end
	end
	local function Back()
		if win.back then S.Fill(win.back, C.panel, BACKS[guide.db.smBack or 3] or 0.6) end
	end
	win.ApplyBack = Back

	win.title = S.Text(win, C.gold)
	win.title:SetPoint("TOPLEFT", PAD, -8)
	win.title:SetText(L.TITLE)
	win.seqText = S.Text(win, C.muted, true)
	win.seqText:SetPoint("LEFT", win.title, "RIGHT", 10, 0)
	win.close = Small(win, L.CLOSE, function() guide.db.smdebug = false; win:Hide() end, 48)
	win.close:SetPoint("TOPRIGHT", -6, -6)
	win.fold = Small(win, L.FOLD, function()
		win.folded = not win.folded
		dirty = true
		Render()
	end, 48)
	win.fold:SetPoint("RIGHT", win.close, "LEFT", -4, 0)
	win.backBtn = Small(win, "", function()
		guide.db.smBack = ((guide.db.smBack or 3) % #BACKS) + 1
		Back()
		Render()
	end, 70)
	win.backBtn:SetPoint("RIGHT", win.fold, "LEFT", -4, 0)

	local body = CreateFrame("Frame", nil, win)
	body:SetPoint("TOPLEFT", PAD, -30)
	body:SetPoint("BOTTOMRIGHT", -PAD, PAD)
	win.body = body
	local top = body:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	top:SetPoint("TOPLEFT", 0, 0)
	S.Ink(top, C.gold)
	top:SetText(L.SLOTS)

	-- the slots
	local slotsBox = CreateFrame("Frame", nil, body)
	slotsBox:SetPoint("TOPLEFT", top, "BOTTOMLEFT", 0, -3)
	slotsBox:SetSize(W - 2 * PAD, 8 * ROW)
	win.slotRows = Rows(slotsBox, 8, ROW, function(r) Pick("slot", r.slot) end, { 84 }, 150)
	for i, s in ipairs(STATE_SLOTS) do win.slotRows[i].slot = s end
	win.slotRows[8].slot = "player"

	-- the graph
	win.graphHead = Heading(body, slotsBox, -6)
	win.graph = body:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	win.graph:SetPoint("TOPLEFT", win.graphHead, "BOTTOMLEFT", 4, -3)
	win.graph:SetWidth(W - 2 * PAD - 8)
	win.graph:SetJustifyH("LEFT")
	win.graph:SetSpacing(2)

	-- the stream
	local streamTop = CreateFrame("Frame", nil, body)
	streamTop:SetPoint("TOPLEFT", win.graphHead, "BOTTOMLEFT", 0, -66)
	streamTop:SetSize(1, 1)
	win.streamHead = Heading(body, streamTop, 0)
	win.only = Small(body, "", function()
		for i, m in ipairs(MODES) do
			if m == mode then
				mode = MODES[i % #MODES + 1]
				break
			end
		end
		win.scroll = 0
		Render()
	end, 110)
	win.only:SetPoint("LEFT", win.streamHead, "RIGHT", 8, 0)
	win.marked = body:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	win.marked:SetPoint("LEFT", win.only, "RIGHT", 8, 0)
	S.Ink(win.marked, C.bad)
	local streamBox = CreateFrame("Frame", nil, body)
	streamBox:SetPoint("TOPLEFT", win.streamHead, "BOTTOMLEFT", 0, -4)
	streamBox:SetSize(W - 2 * PAD, 10 * ROW)
	win.streamRows = Rows(streamBox, 10, ROW, function(r)
		if r.seq then Pick("item", r.slot, r.seq) end
	end, { 40, 78 })
	for _, r in ipairs(win.streamRows) do
		r.mark = Small(r, L.MARK, function() Marker(r) end, 36)
		r.mark:SetPoint("RIGHT", -2, 0)
		r.mark:SetHeight(14)
		r.text:SetPoint("RIGHT", r.mark, "LEFT", -4, 0)
	end
	win.scroll = 0
	streamBox:EnableMouseWheel(true)
	streamBox:SetScript("OnMouseWheel", function(_, delta)
		win.scroll = max(0, (win.scroll or 0) - delta * 3)
		Render()
	end)

	-- the waits
	win.waitHead = Heading(body, streamBox, -6)
	win.try = Small(body, L.TRY, function()
		tryAt = tryAt % #TRIES + 1
		TryWait(TRIES[tryAt])
		Render()
	end, 60)
	win.try:SetPoint("LEFT", win.waitHead, "RIGHT", 8, 0)
	win.missed = Small(body, L.MISSED, function()
		T:Review("missed")
		note, noteAt = L.MISSED_DONE:format(T.seq), GetTime()
		Render()
	end, 50)
	win.missed:SetPoint("LEFT", win.try, "RIGHT", 4, 0)
	local waitBox = CreateFrame("Frame", nil, body)
	waitBox:SetPoint("TOPLEFT", win.waitHead, "BOTTOMLEFT", 0, -4)
	waitBox:SetSize(W - 2 * PAD, 3 * ROW)
	win.waitRows = Rows(waitBox, 3, ROW, function(r) if r.id then Pick("wait", nil, nil, r.id) end end)
	win.note = body:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	win.note:SetPoint("TOPLEFT", waitBox, "BOTTOMLEFT", 0, -2)
	win.note:SetPoint("RIGHT", body, "RIGHT")
	win.note:SetJustifyH("LEFT")
	S.Ink(win.note, C.ok)

	-- the JSON
	win.jsonHead = Heading(body, waitBox, -18)
	win.prettyBtn = Small(body, L.PRETTY, function()
		pretty = not pretty
		dirty = true
		Render()
	end, 44)
	win.prettyBtn:SetPoint("LEFT", win.jsonHead, "RIGHT", 8, 0)
	local sf = CreateFrame("ScrollFrame", nil, body)
	sf:SetPoint("TOPLEFT", win.jsonHead, "BOTTOMLEFT", 0, -4)
	sf:SetPoint("BOTTOMRIGHT", body, "BOTTOMRIGHT", 0, 0)
	local jbg = sf:CreateTexture(nil, "BACKGROUND")
	jbg:SetAllPoints()
	S.Fill(jbg, C.ink, 0.6)
	local eb = CreateFrame("EditBox", nil, sf)
	eb:SetMultiLine(true)
	eb:SetAutoFocus(false)
	eb:SetFontObject("GameFontHighlightSmall")
	eb:SetWidth(W - 2 * PAD - 8)
	eb:SetTextInsets(4, 4, 4, 4)
	eb:SetMaxLetters(0)
	eb:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
	eb:SetScript("OnTextChanged", function(self, user)          -- read only: what the player types is put back
		if user and self.kept then self:SetText(self.kept) end
	end)
	sf:SetScrollChild(eb)
	sf:EnableMouseWheel(true)
	sf:SetScript("OnMouseWheel", function(self, delta)
		local most = max(0, eb:GetHeight() - self:GetHeight())
		self:SetVerticalScroll(min(most, max(0, self:GetVerticalScroll() - delta * 40)))
	end)
	win.json, win.jsonScroll = eb, sf

	win:SetScript("OnShow", function()
		T:Hold("smdebug", true)
		if not win.ticker and C_Timer and C_Timer.NewTicker then
			win.ticker = C_Timer.NewTicker(0.5, function() Render() end)
		end
		Soon()
		Render()
	end)
	win:SetScript("OnHide", function()
		T:Hold("smdebug", false)
		if win.ticker then
			win.ticker:Cancel()
			win.ticker = nil
		end
		if marker then marker:Hide() end
		Frame()
	end)
	Back()
end

local function Ago(at)
	if not at then return "—" end
	local s = GetTime() - at
	return s < 1.5 and L.NOW or L.AGO:format(s)
end

local function SlotRows()
	local now = GetTime()
	for i, r in ipairs(win.slotRows) do
		local slot = r.slot
		r.cols[1]:SetText(slot)
		if slot == "player" then
			local p = T:Player() or {}
			r.text:SetText(("%s %s, %s  facing %s"):format(Plain(p.zone or "?"), tostring(p.x or "?"), tostring(p.y or "?"),
				tostring(p.facing or "?")))
			r.meta:SetText(L.READ_NOW)
		else
			local st = stats[slot]
			r.text:SetText(Plain(Short(NowLabel(slot), 34)))
			r.meta:SetText(st and ("#" .. st.seq .. " · " .. Ago(st.at) .. " · " .. st.count) or L.NONE_SEEN)
		end
		local f = flashes[slot] and now - flashes[slot] or 99
		if sel.kind == "slot" and sel.slot == slot then
			S.Fill(r.bg, C.skySoft, 0.9)
		elseif f < 1.2 then
			local on = T.state and T.state[slot]
			S.Fill(r.bg, (on and on ~= false and not (type(on) == "table" and slot == "windows" and #on == 0)) and C.ok or C.muted,
				0.45 * (1 - f / 1.2))
		else
			r.bg:SetColorTexture(0, 0, 0, 0)
		end
	end
end

local function Graph()
	local slot = sel.slot or "interaction"
	if slot == "player" or sel.kind == "wait" then slot = "interaction" end
	win.graphHead:SetText(L.GRAPH:format(slot))
	local st = stats[slot]
	if not st then
		win.graph:SetText(GREY .. L.NONE_SEEN .. "|r")
		return
	end
	local now = Label(slot, slot == "windows" and false or (T.state and T.state[slot]))
	local nodes = {}
	for _, l in ipairs(st.order) do
		nodes[#nodes + 1] = (l == now and slot ~= "windows") and (GOLD .. "[" .. Plain(Short(l, 18)) .. "]|r")
			or ("[" .. Plain(Short(l, 18)) .. "]")
	end
	local moves = {}
	for k, n in pairs(st.moves) do
		local a, b = k:match("^(.-)%z(.*)$")
		moves[#moves + 1] = { a = a, b = b, n = n }
	end
	table.sort(moves, function(p, q)
		if p.n ~= q.n then return p.n > q.n end
		return (st.seen[p.a] or 0) < (st.seen[q.a] or 0)
	end)
	local lines = { table.concat(nodes, "  ") }
	local cells = {}
	for i = 1, min(#moves, 6) do
		local m = moves[i]
		local same = m.a == m.b
		cells[#cells + 1] = (same and RED or "") .. Plain(Short(m.a, 14)) .. " -> " .. Plain(Short(m.b, 14)) .. " x" .. m.n
			.. (same and "|r" or "")
	end
	for i = 1, #cells, 2 do lines[#lines + 1] = cells[i] .. (cells[i + 1] and ("    " .. cells[i + 1]) or "") end
	win.graph:SetText(table.concat(lines, "\n"))
end

local function Value(slot, v)
	return Plain(Short(Label(slot, v), 16))
end

local function Stream()
	local slot = sel.slot
	if slot == "player" or not slot then slot = nil end
	win.streamHead:SetText(L.STREAM)
	if mode == "slot" and not slot then mode = "state" end
	win.only:SetText(mode == "slot" and L.ONLY:format(slot) or mode == "all" and L.ALL or L.STATES)
	local items = T:Changes(0, mode == "slot" and { slot } or nil).items
	if mode == "state" then
		local keep = {}
		for _, it in ipairs(items) do
			if IN_STATE[it.slot] then keep[#keep + 1] = it end
		end
		items = keep
	end
	local marks = {}
	for _, m in ipairs(T:Reviews()) do marks[m.seq] = true end
	win.marked:SetText(#T:Reviews() > 0 and L.MARKED:format(#T:Reviews()) or "")
	local first = #items - (win.scroll or 0)
	if first < 1 then
		win.scroll = max(0, #items - 1)
		first = min(#items, 1)
	end
	for i, r in ipairs(win.streamRows) do
		local it = items[first - i + 1]                 -- newest first
		if it then
			r.seq, r.slot = it.seq, it.slot
			local what
			if it.from ~= nil then
				what = Value(it.slot, it.from) .. " -> " .. Value(it.slot, it.to)
				if it.slot == "windows" and it.name then what = (it.to and "+ " or "- ") .. Plain(Short(it.name, 24)) end
			elseif it.slot == "message" then
				what = (it.level == "error" and RED or "") .. Plain(Short(it.text or "", 30)) .. "|r"
			elseif it.slot == "input" then
				what = tostring(it.button) .. " " .. Plain(Short(it.path or "", 30))
			elseif it.slot == "wait" then
				what = "wait #" .. tostring(it.id) .. (it.ok and (GREEN .. " ok|r") or (RED .. (it.timeout and " timeout" or " failed") .. "|r"))
			elseif it.slot == "nodes" then
				what = Plain(Short(it.window or "", 20)) .. " +" .. (it.added or 0) .. " -" .. (it.removed or 0) .. " ~" .. (it.changed or 0)
			else
				what = ""
			end
			r.cols[1]:SetText((marks[it.seq] and RED or GREY) .. "#" .. it.seq .. "|r")
			r.cols[2]:SetText(it.slot)
			r.text:SetText(what .. (it.by and (GREY .. " · " .. Plain(it.by) .. "|r") or ""))
			r.mark:SetShown(it.from ~= nil and not marks[it.seq])
			if sel.kind == "item" and sel.seq == it.seq then S.Fill(r.bg, C.skySoft, 0.9) else r.bg:SetColorTexture(0, 0, 0, 0) end
			r:Show()
		else
			r.seq = nil
			r:Hide()
		end
	end
end

local function Waits()
	win.waitHead:SetText(L.WAITS)
	local list = T:Waits()
	for i, r in ipairs(win.waitRows) do
		local w = list[i]
		if w then
			local parts = {}
			for k, v in pairs(w.cond) do parts[#parts + 1] = k .. "=" .. tostring(type(v) == "table" and "[..]" or v) end
			r.id = w.id
			r.text:SetText(L.WAIT_ROW:format(w.id, Plain(table.concat(parts, " ")), w.waited, w.timeout))
			if sel.kind == "wait" and sel.id == w.id then S.Fill(r.bg, C.skySoft, 0.9) else r.bg:SetColorTexture(0, 0, 0, 0) end
			r:Show()
		elseif i == 1 then
			r.id = nil
			r.text:SetText(GREY .. L.NO_WAITS .. "|r")
			r.bg:SetColorTexture(0, 0, 0, 0)
			r:Show()
		else
			r:Hide()
		end
	end
	win.note:SetText((note and GetTime() - noteAt < 8) and Plain(note) or "")
end

local function Json()
	local name, args, key = Asked()
	local text = Bridge(name, args)
	if not text then
		win.jsonHead:SetText(L.JSON:format(name, 0))
		win.json.kept = L.NO_WB
		win.json:SetText(L.NO_WB)
		return
	end
	win.jsonHead:SetText(L.JSON:format(name, #text))
	local shown = pretty and Pretty(text) or text
	if shown == win.json.raw then return end
	win.json.raw = shown
	local safe = shown:gsub("|", "||")
	win.json.kept = safe
	win.json:SetText(safe)
	if key then
		local a, b = Span(safe, key)
		if a then win.json:HighlightText(a - 1, b) else win.json:HighlightText(0, 0) end
	end
end

function Render()
	if not (win and win:IsShown()) then return end
	dirty = false
	win.seqText:SetText("seq " .. tostring(T.seq or 0))
	win.backBtn:SetText(L.BACK:format(floor((BACKS[guide.db.smBack or 3] or 0.6) * 100 + 0.5)))
	win.fold:SetText(win.folded and L.UNFOLD or L.FOLD)
	if win.folded then
		win.body:Hide()
		win:SetHeight(30)
		Frame()
		return
	end
	win.body:Show()
	win:SetHeight(720)
	SlotRows()
	Graph()
	Stream()
	Waits()
	Json()
	Frame()
end

local function Apply()
	local on = guide.active and guide.db and guide.db.smdebug
	if on and not win then Build() end
	if not win then return end
	if on then
		S.Place(win, "smdebug", "LEFT", 20, 0)
		win.ApplyBack()
		win:Show()
	else
		win:Hide()
	end
end
T.StateDebugger = Apply

guide:Option("smdebug", { title = L"OPT", kind = "boolean", default = false, hint = L"OPT_HINT",
	get = function() return guide.db.smdebug end, set = function(v) guide.db.smdebug = v and true or false end,
	changed = function() Apply() end })

local function Toggle()
	guide.db.smdebug = not guide.db.smdebug
	Apply()
end
T.ToggleStateDebugger = Toggle

guide:Command("sm", Toggle, L"HELP")
guide:Button(L"TITLE", Toggle)
guide:On("PLAYER_ENTERING_WORLD", Apply)
