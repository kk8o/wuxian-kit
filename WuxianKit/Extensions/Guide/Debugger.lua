-- 状态机 (the state machines' debugger, part of 界面指引): the UI tree's state slots as the player acts, for a person
-- to see whether each one moves as the game does. A see-through panel: the slots now (what changed flashes), the values
-- a slot has had and the moves between them, the change stream with what moved each item (by), the waits under way,
-- and at the bottom the JSON 无限工坊's App gets for what is picked: the panel asks WoWBridge.Call itself, the same call
-- the App's goes through, so it is the same text, not a copy made to look like it. On the screen it frames what the
-- picked slot is about (a window, the confirm dialog, the box with the keyboard, the menu), where the tree says it is.
-- A person marks a wrong move (T:Review): guide.reviews hands the marks on. 界面读取 is the watching's own account (who
-- holds it, the operation the last mouse press began and what it clicked, each window read: its nodes, how long the read
-- took, what this operation brought; the HUD's reads together): a window picked there shows its guide.tree, brief. The
-- nodes themselves are 界面树's (Dom.lua). It only reads: nothing here clicks. /wk sm, the button beside 界面树, or the
-- option.
local Kit = WuxianKit
local S, C = Kit.Skin, Kit.Skin.C
local T = Kit.UITree
local W = T.watch
local D = T.Debug
local guide = Kit:Extension("guide")

local L = Kit:Words {
	zhCN = { TITLE = "状态机", OPT = "状态机", OPT_HINT = "状态槽、转换记录、等待、人工标记，以及工坊 App 收到的 JSON。也可以用 /wk sm。重新登录或重载后关闭。",
		HELP = "打开或关闭状态机", CLOSE = "关闭", FOLD = "收起", UNFOLD = "展开", TREE = "界面树",
		SLOTS = "状态槽", STATES = "状态槽与消息", GRAPH = "状态图 · %s", STREAM = "转换记录", ALL = "全部", ONLY = "只看 %s", WAITS = "等待",
		TRY = "试等", MISSED = "漏了", MARK = "标错", WRONG = "变错了", LATE = "晚了", UNWANTED = "不该变",
		MARKED = "已标 %d 条", NOW = "刚刚", AGO = "%d 秒前", READ_NOW = "现读", NO_WAITS = "没有进行中的等待",
		WAIT_ROW = "#%d %s · 已等 %.0f / %d 秒", TRY_HINT = "试等：选一个条件，30 秒内成立就会出现在转换记录里",
		NONE_SEEN = "这次还没变过", MISSED_DONE = "已记下：在 #%d 漏了一次变化", MARK_DONE = "已标 #%d：%s",
		MARK_OTHER = "已标 #%d：变错了 · 不对就点旁边改成另一种", VALUES = "%d 个取值",
		PLAYER = "player", READ = "界面读取", WATCH_ON = "监视 开", WATCH_OFF = "监视 关", HOLDERS = "持有 %s", POLL = "每 %.1f 秒",
		HUD = "HUD %d 个 · %.1f 毫秒", OP = "第 %d 次操作", CLICKED = "点了 %s", NO_OP = "还没有点击", READS = "%d 节点 · %.1f 毫秒",
		SINCE_OP = "本次操作 +%d -%d ~%d", MARKED_AT = "改于 #%d", NO_READ = "没有在读的窗口" },
	enUS = { TITLE = "State machines", OPT = "State machines", OPT_HINT = "The state slots, the changes, the waits, the "
			.. "marks, and the JSON 无限工坊's App gets. Also /wk sm. Off again after a login or reload.",
		HELP = "open or close the state machines", CLOSE = "Close", FOLD = "Fold", UNFOLD = "Unfold", TREE = "UI tree",
		SLOTS = "Slots", STATES = "slots and messages", GRAPH = "Graph · %s", STREAM = "Changes", ALL = "all", ONLY = "only %s", WAITS = "Waits",
		TRY = "Try a wait", MISSED = "Missed", MARK = "Mark", WRONG = "wrong", LATE = "late", UNWANTED = "unwanted",
		MARKED = "%d marked", NOW = "now", AGO = "%ds ago", READ_NOW = "read now", NO_WAITS = "no wait under way",
		WAIT_ROW = "#%d %s · %.0f / %d s", TRY_HINT = "Try a wait: pick a condition; when it holds within 30 s it shows in the changes",
		NONE_SEEN = "no change yet", MISSED_DONE = "noted: a change missed at #%d", MARK_DONE = "marked #%d: %s",
		MARK_OTHER = "marked #%d: wrong · or change it beside", VALUES = "%d values",
		PLAYER = "player", READ = "Reading the UI", WATCH_ON = "watching", WATCH_OFF = "not watching", HOLDERS = "held by %s",
		POLL = "every %.1f s", HUD = "HUD %d · %.1f ms", OP = "operation %d", CLICKED = "clicked %s", NO_OP = "no click yet",
		READS = "%d nodes · %.1f ms", SINCE_OP = "this operation +%d -%d ~%d", MARKED_AT = "changed #%d", NO_READ = "no window read" },
}

local floor, max, min = math.floor, math.max, math.min
local isS = issecretvalue or function() return false end

local WIDTH, HEIGHT, ROW, PAD = 460, 760, D.ROW, 10
local STATE_SLOTS = { "soft", "interaction", "windows", "menu", "popup", "focus", "cursor", "hover", "tooltip" }
local GREY, GREEN, RED, GOLD = "|cff9c9ea6", "|cff6fcf97", "|cfff28b82", "|cffd8a85a"

local win
local sel = { kind = "slot", slot = "interaction" }
local mode = "state"                                -- the stream: state (the slots, messages, waits), slot (the picked one's), all
local MODES = { "state", "slot", "all" }
local IN_STATE = { soft = true, interaction = true, windows = true, menu = true, popup = true, focus = true, cursor = true,
	tooltip = true, message = true, wait = true }
local dirty = true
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

local KEEP = 30                                     -- values kept per slot for the graph
local GRAPH_NODES, GRAPH_LINES = 8, 3               -- the values the graph shows, the lines of moves under them
local stats = {}                                    -- slot -> { count, seq, at, seen = { label = order }, order = {labels}, moves = { "a>b" = n } }
local flashes = {}                                  -- slot -> GetTime() of the last change

local Plain, Short = D.Plain, D.Short

-- a slot's value in a few words: what the graph calls a state
local function Label(slot, v)
	if v == false or v == nil then return "false" end
	if isS(v) then return "<secret>" end
	if type(v) ~= "table" then return tostring(v) end
	if slot == "interaction" then
		local who = type(v.unit) == "table" and not v.unit.secret and v.unit.name
		return tostring(v.type or v.code or "?") .. (who and (" · " .. who) or "")
	elseif slot == "windows" then
		local st, choice = v.state, nil
		if type(st) == "table" then
			local parts = {}
			if type(st.categoryNames) == "table" then
				for i, n in ipairs(st.categoryNames) do parts[i] = tostring(n) end
			end
			if type(st.search) == "string" and st.search ~= "" then parts[#parts + 1] = "\"" .. st.search .. "\"" end
			if #parts > 0 then choice = table.concat(parts, " > ") end
			-- a search's phase, not its count: the graph's states stay few
			for _, k in ipairs({ "buy", "sell", "take", "deal" }) do
				if type(st[k]) == "table" then
					choice = (choice and (choice .. " · ") or "") .. k .. " " .. tostring(st[k].phase)
				end
			end
			for _, k in ipairs({ "results", "auctions" }) do
				local r = st[k]
				if type(r) == "table" then
					local phase = r.searching and "searching" or r.failed and "failed" or r.complete and "all" or "partial"
					choice = (choice and (choice .. " · ") or "") .. k .. " " .. phase
				end
			end
		end
		return tostring(v.name or "?") .. (v.tab and (" tab " .. v.tab) or "") .. (choice and (" · " .. choice) or "")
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
	elseif slot == "hover" then
		if v.world then
			local u = type(v.unit) == "table" and v.unit or {}
			return "world · " .. tostring(u.secret and "<secret>" or u.name or u.kind or "?")
		end
		return tostring(v.path or "?")
	elseif slot == "tooltip" then
		if v.kind then return tostring(v.kind) .. (v.id and (" " .. tostring(v.id)) or "") end
		local first = type(v.lines) == "table" and v.lines[1]
		return first and tostring(first):gsub("\t.*", "") or "shown"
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
		-- the graph keeps the last KEEP values a slot had (hover paths, tooltips and searches keep making new ones)
		while #st.order > KEEP do
			local gone = table.remove(st.order, 1)
			st.seen[gone] = nil
			for m in pairs(st.moves) do
				if m:sub(1, #gone + 1) == gone .. "\0" or m:sub(-(#gone + 1)) == "\0" .. gone then st.moves[m] = nil end
			end
		end
		for i, l in ipairs(st.order) do st.seen[l] = i end
	end
	Soon()
end

-- heard only while the panel shows (OnShow / OnHide below): a panel never opened costs nothing, and showing it holds
-- the watching, so the stream records meanwhile
local heard

------------------------------------------------------------------------------------------------------------------------
-- the JSON the App gets (Debug.lua's pane asks WoWBridge.Call, the call its own requests go through)

-- what the picked thing is, as the App would ask for it: (name, args, the part to mark)
local function Asked()
	if sel.kind == "item" then
		return "guide.changes", { since = sel.seq - 1, slots = { sel.slot } }, nil
	elseif sel.kind == "wait" then
		return "guide.waits", {}, nil
	elseif sel.kind == "window" then
		if sel.menu then return "guide.tree", { brief = true, hud = false }, { key = "menu" } end
		return "guide.tree", { window = sel.name, brief = true }, nil
	end
	return "guide.state", {}, { key = sel.slot }
end

------------------------------------------------------------------------------------------------------------------------
-- on the screen: what the picked slot is about, framed where the tree says it is

local boxes = D.Boxes(30)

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
	if sel.kind == "window" then
		add(sel.root, sel.name)
		return out
	end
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
	elseif slot == "hover" and st.hover and st.hover.path then
		add(T:Resolve(st.hover.path), st.hover.path)
	elseif slot == "tooltip" and st.tooltip then
		add(GameTooltip, "GameTooltip")
	end
	return out
end

local function Frame()
	local list = (win and win:IsShown() and not win.folded) and Frames() or {}
	local n = min(#list, 8)
	for i = 1, n do
		local r = list[i]
		boxes:Put(i, r[1], r[2], r[3], r[4], C.sky, 2, r[5])
	end
	boxes:From(n + 1)
end

------------------------------------------------------------------------------------------------------------------------
-- the panel

local Rows, Heading, Small = D.Rows, D.Heading, D.Small

local function Pick(kind, slot, seq, id, root)
	sel = { kind = kind, slot = slot, seq = seq, id = id }
	if kind == "window" then sel.root, sel.name, sel.menu = root, slot, root == W.menu end
	dirty = true
	Render()
end

-- a stream row marked: 标错 marks it wrong at once; beside the row, for a few seconds, the other kinds to change it to
local marker
local function Marker(row)
	if not row.seq then return end
	local m = T:Review("wrong", row.seq)
	if not m then return end
	note, noteAt = L.MARK_OTHER:format(row.seq), GetTime()
	if not marker then
		marker = CreateFrame("Frame", nil, win)
		marker:SetFrameStrata("FULLSCREEN_DIALOG")
		marker:SetSize(126, 22)
		local bg = marker:CreateTexture(nil, "BACKGROUND")
		bg:SetAllPoints()
		S.Fill(bg, C.ink, 0.95)
		local prev
		for _, k in ipairs({ "late", "unwanted" }) do
			local b = Small(marker, L[k:upper()], function()
				if marker.mark then
					marker.mark.kind = k
					note, noteAt = L.MARK_DONE:format(marker.mark.seq, L[k:upper()]), GetTime()
				end
				marker:Hide()
				dirty = true
				Render()
			end, 58)
			if prev then b:SetPoint("LEFT", prev, "RIGHT", 3, 0) else b:SetPoint("LEFT", 3, 0) end
			prev = b
		end
		marker:EnableMouse(true)
		T:Skip(marker)
	end
	marker.mark = m
	marker:ClearAllPoints()
	marker:SetPoint("RIGHT", row, "RIGHT", -40, 0)
	marker:Show()
	local shown = m
	if C_Timer and C_Timer.After then
		C_Timer.After(6, function() if marker.mark == shown then marker:Hide() end end)
	end
	dirty = true
	Render()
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
	win = S.Panel("WuxianKitStateDebugger", WIDTH, HEIGHT, "smdebug")
	T:Skip(win)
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
	win.backBtn, win.ApplyBack = D.Back(win, "smBack", function() Render() end)
	win.backBtn:SetPoint("RIGHT", win.fold, "LEFT", -4, 0)
	win.tree = Small(win, L.TREE, function() if T.ToggleTree then T.ToggleTree() end end, 52)
	win.tree:SetPoint("RIGHT", win.backBtn, "LEFT", -4, 0)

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
	slotsBox:SetSize(WIDTH - 2 * PAD, (#STATE_SLOTS + 1) * ROW)
	win.slotRows = Rows(slotsBox, #STATE_SLOTS + 1, ROW, function(r) Pick("slot", r.slot) end, { 84 }, 150)
	for i, s in ipairs(STATE_SLOTS) do win.slotRows[i].slot = s end
	win.slotRows[#STATE_SLOTS + 1].slot = "player"

	-- the graph
	win.graphHead = Heading(body, slotsBox, -6)
	-- the values on one line (the newest first; what does not fit is cut), the moves under it on at most three: the
	-- stream below stays where it is however many values a slot had (a busy city's soft targets)
	win.graphNodes = body:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	win.graphNodes:SetPoint("TOPLEFT", win.graphHead, "BOTTOMLEFT", 4, -3)
	win.graphNodes:SetWidth(WIDTH - 2 * PAD - 8)
	win.graphNodes:SetJustifyH("LEFT")
	win.graphNodes:SetWordWrap(false)
	win.graph = body:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	win.graph:SetPoint("TOPLEFT", win.graphNodes, "BOTTOMLEFT", 0, -2)
	win.graph:SetWidth(WIDTH - 2 * PAD - 8)
	win.graph:SetJustifyH("LEFT")
	win.graph:SetSpacing(2)
	if win.graph.SetMaxLines then win.graph:SetMaxLines(GRAPH_LINES) end

	-- the stream
	local streamTop = CreateFrame("Frame", nil, body)
	streamTop:SetPoint("TOPLEFT", win.graphHead, "BOTTOMLEFT", 0, -56)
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
	streamBox:SetSize(WIDTH - 2 * PAD, 7 * ROW)
	win.streamRows = Rows(streamBox, 7, ROW, function(r)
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
	waitBox:SetSize(WIDTH - 2 * PAD, 3 * ROW)
	win.waitRows = Rows(waitBox, 3, ROW, function(r) if r.id then Pick("wait", nil, nil, r.id) end end)
	win.note = body:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	win.note:SetPoint("TOPLEFT", waitBox, "BOTTOMLEFT", 0, -2)
	win.note:SetPoint("RIGHT", body, "RIGHT")
	win.note:SetJustifyH("LEFT")
	S.Ink(win.note, C.ok)

	-- reading the UI: the watching, the operation, each window read
	win.readHead = Heading(body, waitBox, -18)
	win.readLine = body:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	win.readLine:SetPoint("TOPLEFT", win.readHead, "BOTTOMLEFT", 0, -3)
	win.readLine:SetPoint("RIGHT", body, "RIGHT")
	win.readLine:SetHeight(28)
	win.readLine:SetJustifyH("LEFT")
	win.readLine:SetJustifyV("TOP")
	local readBox = CreateFrame("Frame", nil, body)
	readBox:SetPoint("TOPLEFT", win.readLine, "BOTTOMLEFT", 0, -2)
	readBox:SetSize(WIDTH - 2 * PAD, 3 * ROW)
	win.readRows = Rows(readBox, 3, ROW, function(r)
		if r.root then Pick("window", r.name, nil, nil, r.root) end
	end, { 130 }, 70)

	-- the JSON
	win.pane = D.JsonPane(body, readBox, WIDTH - 2 * PAD, -6)
	win.json = win.pane.eb

	win:SetScript("OnShow", function()
		T:Hold("smdebug", true, true)                -- and the guide's events go to the agent while it shows (T:Heard)
		heard = heard or T:On("*", Heard, true)
		if not win.ticker and C_Timer and C_Timer.NewTicker then
			win.ticker = C_Timer.NewTicker(0.5, function() Render() end)
		end
		Soon()
		Render()
		if T.PanelsChanged then T.PanelsChanged() end
	end)
	win:SetScript("OnHide", function()
		T:Hold("smdebug", false)
		if heard then
			T:Off(heard)
			heard = nil
		end
		if T.PanelsChanged then T.PanelsChanged() end
		if win.ticker then
			win.ticker:Cancel()
			win.ticker = nil
		end
		if marker then marker:Hide() end
		Frame()
	end)
end

-- 界面读取: who holds the watching, how often it looks, the HUD's reads together; the operation the last mouse press
-- began and what it clicked; each window read (the menu, then the newest first; the current one gold): its nodes, how
-- long the read took, what this operation brought (+ new, - gone, ~ changed), the seq it last changed after
local function Reading()
	win.readHead:SetText(L.READ)
	local holders = {}
	for k in pairs(W.holders or {}) do holders[#holders + 1] = tostring(k) end
	table.sort(holders)
	local hudN, hudMs = 0, 0
	for _, c in ipairs(T:Pinned()) do
		local v = W.views[c]
		if v then hudN, hudMs = hudN + 1, hudMs + (v.ms or 0) end
	end
	local line1 = (W.on and L.WATCH_ON or L.WATCH_OFF)
		.. (#holders > 0 and ("  ·  " .. L.HOLDERS:format(table.concat(holders, ", "))) or "")
		.. "  ·  " .. L.POLL:format(tonumber(guide:Get("poll")) or 0.3) .. "  ·  " .. L.HUD:format(hudN, hudMs)
	local k = W.clicked
	local what = k and (tostring(k.type) .. " " .. Short(k.key or "?", 20) .. (k.text and (' "' .. Short(k.text, 16) .. '"') or ""))
	local line2 = L.OP:format(W.ops or 0) .. "  ·  " .. (what and L.CLICKED:format(Plain(what)) or L.NO_OP)
	win.readLine:SetText(GREY .. line1 .. "|r\n" .. line2)
	local list = {}
	if W.menu and W.views[W.menu] then list[#list + 1] = W.menu end
	for i = #(W.wins or {}), 1, -1 do
		local c = W.wins[i]
		if c ~= W.menu and T.Live(c) and W.views[c] then list[#list + 1] = c end
	end
	if sel.kind == "window" then
		local still = false
		for _, c in ipairs(list) do
			if c == sel.root then still = true end
		end
		if not still then sel = { kind = "slot", slot = "interaction" } end
	end
	for i, r in ipairs(win.readRows) do
		local c = list[i]
		if c then
			local v, acc = W.views[c], W.acc[c]
			r.root, r.name = c, v.name
			local current = c == W.panel
			r.cols[1]:SetText((current and GOLD or "") .. Plain(Short(v.name, 22)) .. (current and "|r" or ""))
			local s = L.READS:format(#v.nodes, v.ms or 0)
			if acc then
				local na, nc = 0, 0
				for _, n in pairs(acc.added) do
					if T.Live(n.frame) then na = na + 1 end
				end
				for _ in pairs(acc.changed) do nc = nc + 1 end
				s = s .. "  ·  " .. L.SINCE_OP:format(na, acc.removed, nc)
			end
			r.text:SetText(s)
			r.meta:SetText(W.marks and W.marks[c] and L.MARKED_AT:format(W.marks[c]) or "")
			D.Ground(r, sel.kind == "window" and sel.root == c)
			r:Show()
		elseif i == 1 then
			r.root = nil
			r.cols[1]:SetText("")
			r.text:SetText(GREY .. L.NO_READ .. "|r")
			r.meta:SetText("")
			D.Ground(r, false)
			r:Show()
		else
			r.root = nil
			r:Hide()
		end
	end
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
	if slot == "player" or sel.kind == "wait" or sel.kind == "window" then slot = "interaction" end
	local st = stats[slot]
	win.graphHead:SetText(L.GRAPH:format(slot) .. (st and ("  ·  " .. L.VALUES:format(#st.order)) or ""))
	if not st then
		win.graphNodes:SetText(GREY .. L.NONE_SEEN .. "|r")
		win.graph:SetText("")
		return
	end
	local now = Label(slot, slot == "windows" and false or (T.state and T.state[slot]))
	local current = slot ~= "windows" and st.seen[now] and now
	local nodes = {}
	if current then nodes[1] = GOLD .. "[" .. Plain(Short(current, 18)) .. "]|r" end
	for i = #st.order, 1, -1 do
		local l = st.order[i]
		if #nodes >= GRAPH_NODES then break end
		if l ~= current then nodes[#nodes + 1] = "[" .. Plain(Short(l, 18)) .. "]" end
	end
	win.graphNodes:SetText(table.concat(nodes, "  "))
	local moves = {}
	for k, n in pairs(st.moves) do
		local a, b = k:match("^(.-)%z(.*)$")
		moves[#moves + 1] = { a = a, b = b, n = n }
	end
	table.sort(moves, function(p, q)
		if p.n ~= q.n then return p.n > q.n end
		return (st.seen[p.a] or 0) < (st.seen[q.a] or 0)
	end)
	local lines = {}
	local cells = {}
	for i = 1, min(#moves, 2 * GRAPH_LINES) do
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
	if slot == "player" or sel.kind == "window" or not slot then slot = nil end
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

-- asked again only when the pick or the stream moved: guide.state reads the windows' choices, and asking it each half
-- second would be the debugger making changes of its own
local jsonKey
local function Json()
	local name, args, mark = Asked()
	local key = tostring(name) .. D.Args(args) .. tostring(mark and (mark.key or mark.ref) or "") .. "#" .. tostring(T.seq or 0)
	if key == jsonKey then return end
	jsonKey = key
	win.pane:Show(name, args, mark)
end

function Render()
	if not (win and win:IsShown()) then return end
	dirty = false
	win.seqText:SetText("seq " .. tostring(T.seq or 0))
	win.fold:SetText(win.folded and L.UNFOLD or L.FOLD)
	if win.folded then
		win.body:Hide()
		win:SetHeight(30)
		Frame()
		return
	end
	win.body:Show()
	win:SetHeight(HEIGHT)
	SlotRows()
	Graph()
	Stream()
	Waits()
	Reading()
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
