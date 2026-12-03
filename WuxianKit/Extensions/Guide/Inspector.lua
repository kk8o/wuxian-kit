-- 界面树的调试窗口 (the UI tree's inspector): what WuxianKit.UITree reads, shown to the player as text, every open window
-- one section (the current one first, an open menu above them), scrolled with the wheel. While it shows the UI is
-- watched; per window it lists what the last operation brought (a confirm dialog's buttons first), the controls one
-- can use now (what is blocked is only counted), new texts, and the rows of lists with their data. It is for seeing
-- whether the tree is right: nothing is left out for being long, it scrolls. /wk tree, or the option, opens it.
local Kit = WuxianKit
local S, C = Kit.Skin, Kit.Skin.C
local T = Kit.UITree
local W = T.watch
local guide = Kit:Extension("guide")

local L = Kit:Words {
	zhCN = { TITLE = "界面树", SM = "状态机", OPT = "调试窗口", OPT_HINT = "列出每个打开的窗口里读到的控件、状态与位置。也可以用 /wk tree。",
		HELP = "打开或关闭界面树的调试窗口", CLOSE = "关闭", OPS = "第 %d 次操作", WHEEL = "滚轮翻页",
		WINDOWS = "窗口 %d：%s", OPENED = "打开：%s", CLOSED = "关闭：%s", MENU = "弹出菜单", CURRENT = "（当前）",
		NODES = "节点 %d", CLICKED = "点击：%s", SINCE = "本次操作后  新出现 %d  消失 %d  改变 %d",
		CONTROLS = "可操作的控件", BLOCKED = "（另有 %d 个被挡住，没列）", NEWTEXT = "新出现的文字",
		ROWS = "列表 %d 行", EMPTY = "，空格 %d 个", MORE = "（还有 %d 行）", MORE_CONTROLS = "（还有更多）",
		BUTTONS = "%d 个按钮：", SECRET = "（读不到）", DISABLED = "（不可用）", SELECTED = "[选中] ",
		NONE = "打开一个窗口（背包、拍卖行、信箱），或点一下任意面板。",
		NEAR = "可交互目标：%s", NEAR_NONE = "可交互目标：无", NEAR_ICON = "图标 %s", ICON_Pickup = "钱袋", ICON_Speak = "对话", ICON_Quest = "任务", ICON_Mail = "信箱",
		NEAR_READY = "可交互", NEAR_FAR = "距离不够（灰色）",
		KIND_npc = "NPC", KIND_object = "物体", KIND_player = "玩家", KIND_pet = "宠物" },
	enUS = { TITLE = "UI tree", SM = "States", OPT = "Inspector", OPT_HINT = "Lists the controls, states and places read in every open "
			.. "window. Also /wk tree.",
		HELP = "open or close the UI tree's inspector", CLOSE = "Close", OPS = "operation %d", WHEEL = "wheel to scroll",
		WINDOWS = "%d windows: %s", OPENED = "opened: %s", CLOSED = "closed: %s", MENU = "Menu", CURRENT = " (current)",
		NODES = "%d nodes", CLICKED = "clicked: %s", SINCE = "since this operation  new %d  gone %d  changed %d",
		CONTROLS = "controls", BLOCKED = " (%d more are blocked, not listed)", NEWTEXT = "new texts",
		ROWS = "%d rows", EMPTY = ", %d empty", MORE = "(%d more rows)", MORE_CONTROLS = "(more)",
		BUTTONS = "%d buttons: ", SECRET = " (unreadable)", DISABLED = " (disabled)", SELECTED = "[selected] ",
		NONE = "Open a window (bags, the auction house, the mailbox), or click any panel.",
		NEAR = "interact: %s", NEAR_NONE = "interact: none", NEAR_ICON = "icon %s", ICON_Pickup = "money bag", ICON_Speak = "speak", ICON_Quest = "quest", ICON_Mail = "mail",
		NEAR_READY = "in reach", NEAR_FAR = "too far (grey)",
		KIND_npc = "NPC", KIND_object = "object", KIND_player = "player", KIND_pet = "pet" },
}

local GREEN, RED, YELLOW, GREY, GOLD, BLUE = "|cff40ff40", "|cffff6060", "|cffffff40", "|cff999999", "|cffffd100", "|cff40c0ff"
local win, note, noteAt

local Live = T.Live

-- the first n characters of a UTF-8 text
local function Short(s, n)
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

-- a text of the game's shown as it is: no code of its own takes effect
local function Plain(s) return (s:gsub("|", "||")) end

local function Line(n, mark)
	local s = mark or ""
	if n.role == "check" then
		s = s .. (n.checked and "[x] " or "[ ] ")
	elseif n.role == "radio" then
		s = s .. (n.checked and "(o) " or "( ) ")
	end
	if n.selected then s = s .. L.SELECTED end
	s = s .. n.type .. " " .. Plain(Short(n.key, 16))
	local name = n.label or n.text           -- what an adapter named it, else what it shows
	if name then s = s .. " \"" .. Plain(Short(name, 20)) .. "\"" end
	if n.disabled then s = s .. L.DISABLED end
	if n.secret then s = s .. L.SECRET elseif n.x then s = s .. " [" .. n.x .. "," .. n.y .. " " .. n.w .. "x" .. n.h .. "]" end
	return s
end

local function Control(n) return n.role and not n.row and not n.inRow and not n.empty and not n.off end

local function Section(t, c, v, current)
	local nodes = v.nodes
	t[#t + 1] = GOLD .. "== " .. Plain(Short(v.name, 26)) .. (current and L.CURRENT or "") .. " ==|r  "
		.. L.NODES:format(#nodes) .. ("  %.1f ms"):format(v.ms)
	if current and W.clicked then
		local k = W.clicked
		t[#t + 1] = L.CLICKED:format(k.type .. " " .. Plain(Short(k.key, 20)) .. (k.text and (" \"" .. Plain(Short(k.text, 16)) .. "\"") or ""))
	end
	local acc = W.acc[c]
	local fresh = acc and acc.added or {}
	if acc then
		local na, nc = 0, 0
		for _, n in pairs(acc.added) do
			if Live(n.frame) then na = na + 1 end
		end
		for _ in pairs(acc.changed) do nc = nc + 1 end
		if na + nc + acc.removed > 0 then t[#t + 1] = L.SINCE:format(na, acc.removed, nc) end
	end
	-- the controls: what this operation brought first, what is blocked only counted, the rest in the tree's order
	local function isFresh(n) return fresh[n.id] and (n.text or n.role == "edit") end
	local first, blocked = {}, 0
	for _, n in ipairs(nodes) do
		if Control(n) then
			if n.blocked then blocked = blocked + 1 elseif isFresh(n) then first[#first + 1] = n end
		end
	end
	t[#t + 1] = GREY .. "-- " .. L.CONTROLS .. (blocked > 0 and L.BLOCKED:format(blocked) or "") .. " --|r"
	for i = 1, math.min(#first, 12) do t[#t + 1] = GREEN .. Line(first[i], "+ ") .. "|r" end
	local cap, i = #t + 40, 1
	while i <= #nodes do
		if #t >= cap then
			t[#t + 1] = GREY .. L.MORE_CONTROLS .. "|r"
			break
		end
		local n = nodes[i]
		local indent = (" "):rep(math.min(n.depth, 5))
		local ok = Control(n) and not n.blocked and not isFresh(n) and (n.text or n.role ~= "button" or n.key:sub(1, 1) ~= "#")
		if ok and n.text and n.role == "button" and n.key:sub(1, 1) == "#" then
			-- four or more unnamed buttons in a row on one level (a list of categories) make one line
			local names, j, cnt = { n.text }, i + 1, 1
			while nodes[j] and nodes[j].depth >= n.depth do
				local d = nodes[j]
				if d.depth == n.depth then
					if Control(d) and d.text and d.role == "button" and not d.blocked and not isFresh(d) and d.key:sub(1, 1) == "#" then
						cnt = cnt + 1
						names[#names + 1] = d.text
					else
						break
					end
				end
				j = j + 1
			end
			if cnt >= 4 then
				t[#t + 1] = indent .. GREY .. L.BUTTONS:format(cnt) .. "|r" .. Plain(Short(table.concat(names, " "), 30))
				i = j
			else
				t[#t + 1] = indent .. Line(n)
				i = i + 1
			end
		else
			if ok then t[#t + 1] = indent .. Line(n) end
			i = i + 1
		end
	end
	if acc then
		local txt = {}
		for _, n in pairs(acc.added) do
			if Live(n.frame) and n.text and not n.role and not n.inRow then txt[#txt + 1] = n end
		end
		table.sort(txt, function(p, q)
			if (p.y or 0) ~= (q.y or 0) then return (p.y or 0) < (q.y or 0) end
			return (p.x or 0) < (q.x or 0)
		end)
		if #txt > 0 then
			t[#t + 1] = GREY .. "-- " .. L.NEWTEXT .. " --|r"
			for k = 1, math.min(#txt, 8) do t[#t + 1] = GREEN .. Line(txt[k], "+ ") .. "|r" end
		end
	end
	local rows, empty = {}, 0
	for _, n in ipairs(nodes) do
		if n.row then rows[#rows + 1] = n elseif n.empty then empty = empty + 1 end
	end
	if #rows > 0 or empty > 0 then
		t[#t + 1] = BLUE .. "-- " .. L.ROWS:format(#rows) .. (empty > 0 and L.EMPTY:format(empty) or "") .. " --|r"
		for k = 1, math.min(#rows, 60) do
			local n = rows[k]
			local s = " " .. k .. ". " .. (n.selected and (GOLD .. L.SELECTED .. "|r") or "") .. Plain(Short(n.label or n.text or "?", 32))
			local count = n.data and (n.data.count or n.data.quantity)
			if type(count) == "number" and count > 1 then s = s .. " x" .. count end
			local id = n.data and (n.data.itemID or n.data.id)
			if id then s = s .. " " .. GREY .. "#" .. id .. "|r" end
			if n.x then s = s .. " [" .. n.x .. "," .. n.y .. "]" end
			t[#t + 1] = s
		end
		if #rows > 60 then t[#t + 1] = GREY .. " " .. L.MORE:format(#rows - 60) .. "|r" end
	end
	t[#t + 1] = " "
end

-- what the game marks for interacting: its name, what it is and its id, the icon over it
local ICON, KINDS = { Pickup = L.ICON_Pickup, Speak = L.ICON_Speak, Quest = L.ICON_Quest, Mail = L.ICON_Mail }, { npc = L.KIND_npc, object = L.KIND_object, player = L.KIND_player,
	pet = L.KIND_pet }

local function NearLine()
	local it = W.near
	if not it then return GREY .. L.NEAR_NONE .. "|r" end
	local s = it.secret and L.SECRET or Plain(it.name or "?")
	if it.kind then s = s .. GREY .. "  " .. (KINDS[it.kind] or it.kind) .. (it.id and (" #" .. it.id) or "") .. "|r" end
	if it.cursor then
		s = s .. GREY .. "  " .. L.NEAR_ICON:format(it.cursor .. (ICON[it.cursor] and ("（" .. ICON[it.cursor] .. "）") or "")) .. "|r"
	end
	if it.ready ~= nil then s = s .. "  " .. (it.ready and (GREEN .. L.NEAR_READY) or (GREY .. L.NEAR_FAR)) .. "|r" end
	return BLUE .. L.NEAR:format("|r" .. s)
end

local function Render()
	if not (win and win:IsShown()) then return end
	local t = {}
	t[#t + 1] = GREY .. L.OPS:format(W.ops) .. "  ·  " .. L.WHEEL .. "|r"
	t[#t + 1] = NearLine()
	if note and GetTime() - noteAt < 10 then t[#t + 1] = note end
	local m, a = W.menu, W.panel
	if a == m then a = nil end
	local names = {}
	for _, c in ipairs(W.wins) do
		if Live(c) then
			local nm = Plain(Short(T:Name(c), 20))
			names[#names + 1] = c == a and (GOLD .. "[" .. nm .. "]|r") or nm
		end
	end
	if #names > 0 then t[#t + 1] = L.WINDOWS:format(#names, table.concat(names, "  ")) end
	t[#t + 1] = " "
	local shown = 0
	local mv = Live(m) and W.views[m]
	if mv then
		shown = shown + 1
		t[#t + 1] = GREEN .. "== " .. L.MENU .. " ==|r  " .. L.NODES:format(#mv.nodes) .. ("  %.1f ms"):format(mv.ms)
		local k = 0
		for _, n in ipairs(mv.nodes) do
			if n.text and n.depth > 0 and not n.inRow and k < 40 then
				k = k + 1
				t[#t + 1] = " " .. Line(n)
			end
		end
		t[#t + 1] = " "
	end
	if Live(a) and W.views[a] then
		shown = shown + 1
		Section(t, a, W.views[a], true)
	end
	for k = #W.wins, 1, -1 do
		local c = W.wins[k]
		if c ~= a and c ~= m and Live(c) and W.views[c] then
			shown = shown + 1
			Section(t, c, W.views[c], false)
		end
	end
	if shown == 0 then
		t[#t + 1] = L.NONE
		t[#t + 1] = " "
	end
	for _, c in ipairs(T:Pinned()) do            -- what is always there comes last
		if W.views[c] then Section(t, c, W.views[c], false) end
	end
	win.text:SetText(table.concat(t, "\n"))
	win.content:SetHeight(math.max(win.text:GetStringHeight() + 16, 10))
	local most = math.max(0, win.content:GetHeight() - win.scroll:GetHeight())
	if win.scroll:GetVerticalScroll() > most then win.scroll:SetVerticalScroll(most) end
end

local function Build()
	win = S.Panel("WuxianKitUITreeInspector", 430, 600, "uitree")
	T:Skip(win)
	win.title = S.Text(win, C.gold)
	win.title:SetPoint("TOPLEFT", 12, -10)
	win.close = S.Button(win, L.CLOSE, false, function() guide.db.inspector = false; win:Hide() end)
	win.close:SetPoint("TOPRIGHT", -8, -6)
	win.sm = S.Button(win, L.SM, false, function() if T.ToggleStateDebugger then T.ToggleStateDebugger() end end)
	win.sm:SetPoint("RIGHT", win.close, "LEFT", -6, 0)
	win.scroll = CreateFrame("ScrollFrame", nil, win)
	win.scroll:SetPoint("TOPLEFT", 10, -34)
	win.scroll:SetPoint("BOTTOMRIGHT", -10, 10)
	win.content = CreateFrame("Frame", nil, win.scroll)
	win.content:SetSize(410, 10)
	win.scroll:SetScrollChild(win.content)
	win.text = S.Text(win.content, C.fg, true)
	win.text:SetPoint("TOPLEFT", 0, 0)
	win.text:SetWidth(410)
	win.text:SetNonSpaceWrap(true)
	win.text:SetSpacing(1)
	win.scroll:EnableMouseWheel(true)
	win.scroll:SetScript("OnMouseWheel", function(self, delta)
		local most = math.max(0, win.content:GetHeight() - self:GetHeight())
		self:SetVerticalScroll(math.min(most, math.max(0, self:GetVerticalScroll() - delta * 80)))
	end)
	win:SetScript("OnShow", function()
		T:Hold("inspector", true)
		Render()
	end)
	win:SetScript("OnHide", function() T:Hold("inspector", false) end)
end

-- shows or hides the inspector as the stored choice says
local function Apply()
	local on = guide.active and guide.db and guide.db.inspector
	if on and not win then Build() end
	if not win then return end
	if on then
		win.title:SetText(L.TITLE)
		win.close.label:SetText(L.CLOSE)
		S.Place(win, "uitree", "RIGHT", -20, 0)
		win:Show()
	else
		win:Hide()
	end
end
T.Inspect = Apply

T:Subscribe(function(kind, info)
	if kind == "open" then
		note, noteAt = GREEN .. L.OPENED:format(Plain(info.name)) .. "|r", GetTime()
	elseif kind == "close" then
		note, noteAt = RED .. L.CLOSED:format(Plain(info.name)) .. "|r", GetTime()
	end
	Render()
end)

guide:Option("inspector", { title = L"OPT", kind = "boolean", default = false, hint = L"OPT_HINT",
	get = function() return guide.db.inspector end, set = function(v) guide.db.inspector = v and true or false end,
	changed = function() Apply() end })

local function Toggle()
	guide.db.inspector = not guide.db.inspector
	Apply()
end

guide:Command("tree", Toggle, L"HELP")
guide:Button(L"TITLE", Toggle)
guide:On("PLAYER_ENTERING_WORLD", Apply)
