-- 界面树 (the UI tree, seen): what the tree reads, as a DOM a person looks through beside the game. Two panels:
--   界面树    lists the menu, the windows (newest first) and the HUD in guide.tree's order, each with its nodes in the
--             tree's order: by default the nodes guide.tree tells and as many as it gives (80 a window), which is what
--             an agent gets when it asks with no options; 节点：全部 lists every frame read. On the screen it frames them
--             where the tree says they are, coloured by role (button sky, edit green, check / radio / slider amber, row
--             gold, a text grey, what is blocked red, a disabled one faint). A line picked (or 拾取: the node under the
--             mouse, found as guide.at finds it) shows at the bottom the JSON 无限工坊's App gets for it: guide.node, or
--             its window's guide.tree with the node marked. What the last mouse press brought is marked +, what it
--             changed ~. /wk tree, the button 界面树, or the option
--   界面镜像  a floating panel of its own: a window drawn again from the tree's data alone (the same nodes as the list,
--             at their rects scaled into it, coloured by role, with their texts); by it the menu, a confirm dialog and the
--             tooltip; the state machine's marks on it (the hovered node, the edit box with the keyboard, the picked
--             node); above it the window's own choice and the other slots in words. It follows the play as it happens:
--             what is not drawn is what an agent does not get. The window drawn is the one picked (a tab), else the one
--             the mouse last stayed in, else the newest. /wk mirror, the button 界面镜像, or the option
-- A node under the mouse (a line, a box of the drawing) is framed on the screen. While either shows the UI is watched.
-- They only read: nothing here clicks. The watching's own account (an operation, how long a read takes, what it
-- brought) is in 状态机 (Debugger.lua).
local Kit = WuxianKit
local S, C = Kit.Skin, Kit.Skin.C
local T = Kit.UITree
local W = T.watch
local D = T.Debug
local guide = Kit:Extension("guide")

local L = Kit:Words {
	zhCN = { TITLE = "界面树", OPT = "界面树", OPT_HINT = "可视化 UI DOM：Agent 读到的窗口与节点，框在屏幕上，下面是工坊 App 收到的 JSON。也可以用 /wk tree。重新登录或重载后关闭。",
		MIRROR = "界面镜像", MIRROR_OPT_HINT = "Agent 读到的界面：按数据把窗口重画成线框，放在一个悬浮框里，随操作更新。也可以用 /wk mirror。重新登录或重载后关闭。",
		MIRROR_HELP = "打开或关闭界面镜像", MIRROR_HINT = "鼠标移到画面里的节点上看它的数据；左键选中，界面树里显示它的 JSON。",
		AUTO = "自动", MENU = "菜单", NO_STAGE = "没有可画的窗口：打开一个窗口（背包、拍卖行、信箱）。",
		S_INTERACTION = "交互", S_MENU = "菜单", S_OPEN = "开", S_POPUP = "确认框", S_FOCUS = "焦点", S_CURSOR = "鼠标上",
		S_HOVER = "悬停", S_TIP = "提示框", S_WORLD = "世界", S_NONE = "没有交互、菜单、确认框、焦点、悬停或提示框",
		MARKS = "白框 悬停  绿框 焦点  金框 选中", SW_ON = "开", SW_OFF = "关", SWITCH = "%s：%s",
		SEARCHING = "搜索中", FAILED = "搜索失败", FOUND = "%d 条 · %s", COMPLETE = "齐", PARTIAL = "未齐",
		BUY = "第 %d 次购买", B_quote = "询价中", B_confirm = "待确认", B_buying = "购买中", B_done = "已购买",
		B_cancelled = "已取消", B_unavailable = "不可购买", B_failed = "购买失败", COINS = "%d金%d银%d铜",
		SELL = "第 %d 次寄售", P_pricing = "定价中", P_ready = "可创建", P_posting = "创建中", P_done = "已创建",
		P_cancelled = "已取下", P_failed = "创建失败", P_stopped = "无答复", PIECES = "%d 个", ITEM = "物品 %s",
		TAKE = "第 %d 次收取", T_taking = "收取中", T_done = "已收取", T_failed = "收取失败", T_stopped = "已中断", T_WHOLE = "整封", T_PARTIAL = "部分",
		D_sell = "第 %d 次出售", D_buyback = "第 %d 次购回", D_selling = "出售中", D_buying = "购回中",
		D_done_sell = "已出售", D_done_buyback = "已购回", D_failed = "失败", D_stopped = "已中断",
		HELP = "打开或关闭界面树", CLOSE = "关闭", FOLD = "收起", UNFOLD = "展开", SM = "状态机", PICK = "拾取", PICKING = "拾取中",
		BOX_sel = "框：选中", BOX_all = "框：全部", BOX_off = "框：关", NODES_def = "节点：默认", NODES_full = "节点：全部",
		HUD_on = "HUD：显示", HUD_off = "HUD：隐藏", JSON_node = "JSON：节点", JSON_tree = "JSON：窗口",
		OPS = "第 %d 次操作 · seq %d", MORE = "还有 %d 个（guide.tree 默认每个窗口给 %d 个）", UNREAD = "未读",
		NONE = "没有读到窗口：打开一个窗口（背包、拍卖行、信箱），或点一下任意面板。",
		BUTTON = "按钮", EDIT = "输入", CHECK = "勾选", ROW = "行", TEXT = "文字", BLOCKED = "被挡", NEW = "新", CHANGED = "改",
		PICK_HINT = "拾取：指向游戏界面，左键选中，右键退出", DISABLED = "不可用", SECRET = "读不到", OFF = "屏幕外", SELECTED = "选中",
		NOTHING = "点一行看它的 JSON，悬停一行在屏幕上框出它。" },
	enUS = { TITLE = "UI tree", OPT = "UI tree", OPT_HINT = "The UI as a DOM: the windows and nodes an agent reads, "
			.. "framed on the screen, and below the JSON 无限工坊's App gets. Also /wk tree. Off again after a login or reload.",
		MIRROR = "UI mirror", MIRROR_OPT_HINT = "The UI as an agent reads it: the windows drawn again from that data as "
			.. "wireframes, in a floating panel, as you play. Also /wk mirror. Off again after a login or reload.",
		MIRROR_HELP = "open or close the UI mirror", MIRROR_HINT = "Point at a node of the drawing for its data; left click "
			.. "picks it (the UI tree shows its JSON).",
		AUTO = "auto", MENU = "menu",
		NO_STAGE = "No window to draw: open one (bags, the auction house, the mailbox).",
		S_INTERACTION = "with", S_MENU = "menu", S_OPEN = "open", S_POPUP = "popup", S_FOCUS = "focus", S_CURSOR = "cursor",
		S_HOVER = "hover", S_TIP = "tooltip", S_WORLD = "world", S_NONE = "no interaction, menu, popup, focus, hover or tooltip",
		MARKS = "white hover  green focus  gold picked", SW_ON = "on", SW_OFF = "off", SWITCH = "%s: %s",
		SEARCHING = "searching", FAILED = "search failed", FOUND = "%d · %s", COMPLETE = "all", PARTIAL = "more to come",
		BUY = "purchase %d", B_quote = "asking the price", B_confirm = "to confirm", B_buying = "buying", B_done = "bought",
		B_cancelled = "cancelled", B_unavailable = "unavailable", B_failed = "failed", COINS = "%dg %ds %dc",
		SELL = "post %d", P_pricing = "pricing", P_ready = "ready", P_posting = "posting", P_done = "posted",
		P_cancelled = "taken out", P_failed = "failed", P_stopped = "no answer", PIECES = "×%d", ITEM = "item %s",
		TAKE = "take %d", T_taking = "taking", T_done = "taken", T_failed = "failed", T_stopped = "stopped", T_WHOLE = "whole letter", T_PARTIAL = "partly",
		D_sell = "sale %d", D_buyback = "buy-back %d", D_selling = "selling", D_buying = "buying back",
		D_done_sell = "sold", D_done_buyback = "bought back", D_failed = "failed", D_stopped = "stopped",
		HELP = "open or close the UI tree", CLOSE = "Close", FOLD = "Fold", UNFOLD = "Unfold", SM = "State machines", PICK = "Pick", PICKING = "Picking",
		BOX_sel = "boxes: picked", BOX_all = "boxes: all", BOX_off = "boxes: off", NODES_def = "nodes: default", NODES_full = "nodes: all",
		HUD_on = "HUD: shown", HUD_off = "HUD: hidden", JSON_node = "JSON: node", JSON_tree = "JSON: window",
		OPS = "operation %d · seq %d", MORE = "%d more (guide.tree gives %d a window by default)", UNREAD = "unread",
		NONE = "No window read: open one (bags, the auction house, the mailbox), or click any panel.",
		BUTTON = "button", EDIT = "edit", CHECK = "check", ROW = "row", TEXT = "text", BLOCKED = "blocked", NEW = "new", CHANGED = "changed",
		PICK_HINT = "Pick: point at the game's UI, left click to pick, right click to stop", DISABLED = "disabled",
		SECRET = "unreadable", OFF = "off screen", SELECTED = "selected",
		NOTHING = "Click a line for its JSON; hover one to frame it on the screen." },
}

local floor, max, min = math.floor, math.max, math.min
local isS = issecretvalue or function() return false end
local Plain, Short, Hue = D.Plain, D.Short, D.Hue

local WIDTH, HEIGHT, PAD, ROW, ROWS = 440, 660, 10, D.ROW, 21
local TABS, HEAD_H = 6, 40                                -- 界面镜像: its tabs, the words above the drawing
local MW, STAGE_H = 640, 400
local STAGE_W = MW - 2 * PAD
local MH = 28 + 18 + 4 + HEAD_H + 4 + STAGE_H + 4 + 34 + PAD
local LIMIT, FULL_LIMIT, MAXBOX = 80, 400, 300           -- guide.tree's limit by default and at most; boxes at most

local win
local sel = {}                         -- { root (frame), id? }: the picked window, and the node picked in it
local over                             -- { root, id? }: what the mouse is over (a line, or the screen while picking)
local open = {}                        -- a root's name -> its lines shown (default: a window yes, the HUD no)
local boxMode, BOX_MODES = "sel", { "sel", "all", "off" }
local full, hud, jsonOf = false, true, "node"
local top, reveal = 1, nil             -- the first line shown; a node id to scroll to
local picking = false
local list, roots, byRoot, byId, byFrame = {}, {}, {}, {}, {}
local boxes, marks = D.Boxes(10), D.Boxes(60)
local pane, jsonKey, jsonAt, jsonLater = nil, nil, 0, false
local mirror                           -- 界面镜像
local Render, Toggle, ToggleMirror

-- a panel shown and not folded
local function Up(f) return f ~= nil and f:IsShown() and not f.folded end

local soon = false
local function Soon()
	if soon or not (C_Timer and C_Timer.After) then return end
	soon = true
	C_Timer.After(0.1, function()
		soon = false
		if Render then Render() end
	end)
end

------------------------------------------------------------------------------------------------------------------------
-- what the tree holds now, as guide.tree orders it: the menu, the windows newest first, the HUD. Each root's nodes as
-- guide.tree would give them with the options set here (telling ones, so many: the same Telling and limit)

local function Info(c)
	if type(T.WindowInfo) ~= "function" then return end
	local ok, info = pcall(T.WindowInfo, c)
	if ok and type(info) == "table" then return info end
end

local function Lines()
	list, roots, byRoot, byId, byFrame = {}, {}, {}, {}, {}
	local menu = T:Menu()
	local function add(c, kind)
		if byRoot[c] then return end
		local v = W.views[c]
		local rt = { root = c, v = v, name = v and v.name or T:Name(c), menu = kind == "menu", hud = kind == "hud",
			info = Info(c), shown = {}, more = 0 }
		local o = open[rt.name]
		if o == nil then o = kind ~= "hud" end
		rt.open = o
		roots[#roots + 1], byRoot[c] = rt, rt
		list[#list + 1] = { kind = "root", r = rt }
		if not v then return end
		local limit = full and FULL_LIMIT or LIMIT
		for _, n in ipairs(v.nodes) do
			if full or T.Telling(n) then
				if #rt.shown < limit then
					rt.shown[#rt.shown + 1] = n
					byId[n.id] = { r = rt, n = n }
					if n.frame then byFrame[n.frame] = byId[n.id] end
					if o then list[#list + 1] = { kind = "node", r = rt, n = n } end
				else
					rt.more = rt.more + 1
				end
			end
		end
		if o and rt.more > 0 then list[#list + 1] = { kind = "more", r = rt } end
	end
	if menu then add(menu, "menu") end
	local wins = T:Windows()
	for i = #wins, 1, -1 do
		if wins[i] ~= menu then add(wins[i], "window") end
	end
	if hud then
		for _, c in ipairs(T:Pinned()) do add(c, "hud") end
	end
end

------------------------------------------------------------------------------------------------------------------------
-- on the screen

local HUES = { button = "sky", edit = "ok", check = "amber", radio = "amber", slider = "amber", row = "gold" }

local function HueOf(n)
	if n.blocked then return "bad" end
	return HUES[n.role] or "muted"
end

local function Name(n)
	return n.label or n.text or n.key
end

local function Marks()
	local i = 0
	if Up(win) or Up(mirror) then
		local function put(rt, n, color, thick, tag)
			local x, y, w, h
			if n then
				x, y, w, h = n.x, n.y, n.w, n.h
			else
				x, y, w, h = T.Rect(rt.root)
			end
			if x then
				i = i + 1
				marks:Put(i, x, y, w, h, color, thick, tag)
			end
		end
		local s = sel.root and byRoot[sel.root]
		if s then
			local e = sel.id and byId[sel.id]
			if e then
				put(s, nil, C.gold, 1)
				put(s, e.n, C.gold, 3, "ui:" .. e.n.id .. "  " .. Name(e.n))
			else
				put(s, nil, C.gold, 2, s.name)
			end
		end
		local o = over and byRoot[over.root]
		if o and not (over.root == sel.root and over.id == sel.id) then
			local e = over.id and byId[over.id]
			if e then put(o, e.n, C.fg, 2, "ui:" .. e.n.id .. "  " .. Name(e.n)) else put(o, nil, C.fg, 2, o.name) end
		end
		-- the state machine's hover (what the mouse stayed over) and the game's tooltip, framed where they are now
		local st = T.state or {}
		local function live(f, color, tag)
			if type(f) ~= "table" or not T.Live(f) then return end
			local x, y, w, h = T.Rect(f)
			if x and not isS(x) then
				i = i + 1
				marks:Put(i, x, y, w, h, color, 1, tag, 0.7)
			end
		end
		if not picking and type(st.hover) == "table" and st.hover.path then
			live(T:Resolve(st.hover.path), C.fg, "hover")
		end
		if st.tooltip then live(GameTooltip, C.sky, "tooltip") end
	end
	marks:From(i + 1)
end

local function Overlay()
	local i = 0
	if win and win:IsShown() and not win.folded and boxMode ~= "off" then
		for _, rt in ipairs(roots) do
			if (boxMode == "all" and rt.open) or (boxMode == "sel" and rt.root == sel.root) then
				for _, n in ipairs(rt.shown) do
					if n.x and not n.off and i < MAXBOX then
						i = i + 1
						boxes:Put(i, n.x, n.y, n.w, n.h, C[HueOf(n)], 1, nil,
							n.disabled and 0.35 or 0.85)
					end
				end
			end
		end
	end
	boxes:From(i + 1)
	Marks()
end

------------------------------------------------------------------------------------------------------------------------
-- the lines of the list

local function Over(line)
	if line and line.kind ~= "more" then
		over = { root = line.r.root, id = line.n and line.n.id }
	else
		over = nil
	end
	if not win then return end
	for _, r in ipairs(win.rows) do
		local l = r.line
		D.Ground(r, l and l.kind ~= "more" and l.r.root == sel.root and (l.n and l.n.id) == sel.id,
			l and line and l == line)
	end
	Marks()
end

local function Choose(line)
	if not line then return end
	if line.kind == "more" then
		full = true
	elseif line.kind == "root" then
		sel = { root = line.r.root }
	else
		sel = { root = line.r.root, id = line.n.id }
	end
	if Render then Render() end
end

local function Expand(line)
	if not line or line.kind ~= "root" then return end
	open[line.r.name] = not line.r.open
	if Render then Render() end
end

local function NewRow(parent, i)
	local r = CreateFrame("Button", nil, parent)
	r:SetHeight(ROW)
	r:SetPoint("TOPLEFT", 0, -(i - 1) * ROW)
	r:SetPoint("TOPRIGHT", 0, -(i - 1) * ROW)
	r.bg = r:CreateTexture(nil, "BACKGROUND")
	r.bg:SetAllPoints()
	r.bg:SetColorTexture(0, 0, 0, 0)
	r.fold = CreateFrame("Button", nil, r)
	r.fold:SetSize(16, ROW)
	r.fold:SetPoint("LEFT", 0, 0)
	r.fold.text = r.fold:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	r.fold.text:SetPoint("CENTER")
	S.Ink(r.fold.text, C.gold)
	r.fold:RegisterForClicks("LeftButtonUp")
	r.fold:SetScript("OnClick", function() Expand(r.line) end)
	r.tag = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	r.tag:SetJustifyH("LEFT")
	r.tag:SetWordWrap(false)
	r.meta = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	r.meta:SetPoint("RIGHT", -4, 0)
	r.meta:SetWidth(118)
	r.meta:SetJustifyH("RIGHT")
	r.meta:SetWordWrap(false)
	S.Ink(r.meta, C.muted)
	r.text = r:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	r.text:SetPoint("LEFT", r.tag, "RIGHT", 4, 0)
	r.text:SetPoint("RIGHT", r.meta, "LEFT", -4, 0)
	r.text:SetJustifyH("LEFT")
	r.text:SetWordWrap(false)
	r:RegisterForClicks("LeftButtonUp")
	r:SetScript("OnClick", function(self) Choose(self.line) end)
	r:SetScript("OnEnter", function(self) Over(self.line) end)
	r:SetScript("OnLeave", function() Over(nil) end)
	return r
end

local function FillRoot(r, rt)
	r.fold:Show()
	r.fold.text:SetText(rt.open and "-" or "+")
	r.tag:ClearAllPoints()
	r.tag:SetPoint("LEFT", 18, 0)
	r.tag:SetWidth(1)
	r.tag:SetText("")
	local s = Hue(rt.hud and "muted" or "gold", Plain(Short(rt.name, 30)))
	if rt.menu then s = s .. "  " .. Hue("muted", "menu") end
	if rt.hud then s = s .. "  " .. Hue("muted", "HUD") end
	if rt.info and rt.info.interaction then s = s .. "  " .. Hue("sky", Plain(rt.info.interaction)) end
	r.text:SetText(s)
	if rt.v then
		r.meta:SetText(("%d / %d · %.1f ms"):format(#rt.shown, #rt.v.nodes, rt.v.ms or 0))
	else
		r.meta:SetText(L.UNREAD)
	end
end

local function FillNode(r, rt, n)
	r.fold:Hide()
	r.tag:ClearAllPoints()
	r.tag:SetPoint("LEFT", 18 + min(n.depth or 0, 8) * 8, 0)
	r.tag:SetWidth(54)
	r.tag:SetText(Hue(HueOf(n), Plain(n.role or n.type)))
	local acc = W.acc[rt.root]
	local s = ""
	if acc and acc.added[n.id] then
		s = Hue("ok", "+ ")
	elseif acc and acc.changed[n.id] then
		s = Hue("amber", "~ ")
	end
	if n.role == "check" then
		s = s .. (n.checked and "[x] " or "[ ] ")
	elseif n.role == "radio" then
		s = s .. (n.checked and "(o) " or "( ) ")
	end
	if n.selected then s = s .. Hue("gold", "[" .. L.SELECTED .. "] ") end
	local said = n.label or n.text
	s = s .. (said and ('"' .. Plain(Short(said, 26)) .. '"') or Hue("muted", Plain(Short(n.key, 24))))
	if n.disabled then s = s .. " " .. Hue("muted", L.DISABLED) end
	if n.blocked then s = s .. " " .. Hue("bad", L.BLOCKED) end
	if n.secret then s = s .. " " .. Hue("muted", L.SECRET) end
	if n.off then s = s .. " " .. Hue("muted", L.OFF) end
	r.text:SetText(s)
	r.meta:SetText(n.x and (n.x .. "," .. n.y .. " " .. n.w .. "x" .. n.h) or "")
end

local function Fill()
	if reveal then                                -- a node picked on the screen: its line in view
		for i, l in ipairs(list) do
			if l.n and l.n.id == reveal and (i < top or i >= top + ROWS) then top = max(1, i - floor(ROWS / 2)) end
		end
		reveal = nil
	end
	top = max(1, min(top, max(1, #list - ROWS + 1)))
	for i, r in ipairs(win.rows) do
		local l = list[top + i - 1]
		r.line = l
		if not l then
			r:Hide()
		else
			if l.kind == "root" then
				FillRoot(r, l.r)
			elseif l.kind == "node" then
				FillNode(r, l.r, l.n)
			else
				r.fold:Hide()
				r.tag:ClearAllPoints()
				r.tag:SetPoint("LEFT", 26, 0)
				r.tag:SetWidth(1)
				r.tag:SetText("")
				r.text:SetText(Hue("muted", L.MORE:format(l.r.more, LIMIT)))
				r.meta:SetText("")
			end
			D.Ground(r, l.kind ~= "more" and l.r.root == sel.root and (l.n and l.n.id) == sel.id,
				over and l.kind ~= "more" and over.root == l.r.root and over.id == (l.n and l.n.id))
			r:Show()
		end
	end
	win.none:SetShown(#roots == 0)
end

------------------------------------------------------------------------------------------------------------------------
-- the picked one: a few words of it, and its JSON

local function Rect(x, y, w, h) return x and ("[" .. x .. ", " .. y .. ", " .. w .. ", " .. h .. "]") or "" end

-- a node in two lines: its ref, type, role, rect and words; its data, or its path
local function NodeWords(n)
	local said = n.label or n.text
	return Hue("gold", "ui:" .. n.id) .. "  " .. Plain(n.type) .. (n.role and (" · " .. n.role) or "")
		.. "  " .. Rect(n.x, n.y, n.w, n.h) .. (said and ("  " .. Plain(Short(said, 40))) or "") .. "\n"
		.. Hue("muted", type(n.data) == "table" and Plain(Short(D.Args(n.data), 90)) or Plain(Short(n.path or n.key, 70)))
end

local function MirrorDetail()
	if not (mirror and mirror.detail) then return end
	local e = over and over.id and byId[over.id] or sel.id and byId[sel.id]
	mirror.detail:SetText(e and NodeWords(e.n) or Hue("muted", L.MIRROR_HINT .. "\n" .. L.MARKS))
end

local function Detail()
	if not (win and win.detail) then return end
	if picking then
		win.detail:SetText(Hue("amber", L.PICK_HINT))
		return
	end
	local rt = sel.root and byRoot[sel.root]
	local e = sel.id and byId[sel.id]
	if e then
		win.detail:SetText(NodeWords(e.n))
	elseif rt then
		local x, y, w, h = T.Rect(rt.root)
		win.detail:SetText(Hue("gold", Plain(rt.name)) .. "  " .. Rect(x, y, w, h)
			.. (rt.info and rt.info.interaction and ("  " .. Plain(rt.info.interaction)) or ""))
	else
		win.detail:SetText(Hue("muted", L.NOTHING))
	end
end

-- what the App would ask for the picked one: (name, args, mark)
local function Asked()
	local function tree(window)
		local a = { window = window }
		if full then a.full, a.limit = true, FULL_LIMIT end
		if not hud then a.hud = false end
		return a
	end
	local rt = sel.root and byRoot[sel.root]
	if not rt then
		local a = tree(nil)
		a.brief = true
		return "guide.tree", a
	end
	if sel.id and jsonOf == "node" then return "guide.node", { ref = "ui:" .. sel.id } end
	local mark = sel.id and { ref = "ui:" .. sel.id } or nil
	if rt.menu then                         -- the menu is in guide.tree's answer only when no window is named
		local a = tree(nil)
		a.hud = false
		return "guide.tree", a, mark or { key = "menu" }
	end
	return "guide.tree", tree(rt.name), mark
end

local function Json()
	local name, args, mark = Asked()
	local key = name .. D.Args(args) .. (mark and (mark.key or mark.ref) or "")
	local now = GetTime()
	if key == jsonKey and now - jsonAt < 0.5 then      -- the same call at most twice a second; once more after
		if not jsonLater and C_Timer and C_Timer.After then
			jsonLater = true
			C_Timer.After(0.5, function()
				jsonLater = false
				if Render then Render() end
			end)
		end
		return
	end
	jsonKey, jsonAt = key, now
	pane:Show(name, args, mark)
end

------------------------------------------------------------------------------------------------------------------------
-- 画面: a window drawn again from the tree's data: the nodes the list has (rt.shown: those guide.tree tells, as many,
-- with the fields T.Export gives) at their rects scaled into the stage. Three layers: the window, what lies over it
-- (the menu, a confirm dialog, the tooltip, when by the window), the marks

local followed                          -- a window's name: the one the mouse last stayed in (the state's hover)
local newest                            -- the newest window's name when last drawn
local scene = { items = {} }            -- { rt, s, bx, by, ox, oy, items = { { r, n, x, y, w, h, top? } } }
local layers
local font

local function Font()
	if font == nil then
		font = false
		if type(CreateFont) == "function" and GameFontHighlightSmall and GameFontHighlightSmall.GetFont then
			pcall(function()
				local f = CreateFont("WuxianKitDomSmall")
				local path, _, flags = GameFontHighlightSmall:GetFont()
				f:SetFont(path, 9, flags)
				font = f
			end)
		end
	end
	return font or GameFontHighlightSmall
end

local function Layer(parent, level)
	local f = CreateFrame("Frame", nil, parent)
	f:SetAllPoints()
	f:SetFrameLevel(parent:GetFrameLevel() + level)
	return { f = f, pieces = {}, n = 0 }
end

local function Begin(layer) layer.n = 0 end

local function Finish(layer)
	for i = layer.n + 1, #layer.pieces do
		local p = layer.pieces[i]
		p.fill:Hide()
		for k = 1, 4 do p.e[k]:Hide() end
		p.text:Hide()
	end
end

-- one box at x, y (from the stage's top left), w by h. o: { fill, fillA, edge, edgeA, thick, text, ink, justify,
-- valign, alpha }
local function Put(layer, x, y, w, h, o)
	layer.n = layer.n + 1
	local p = layer.pieces[layer.n]
	if not p then
		p = { e = {} }
		p.fill = layer.f:CreateTexture(nil, "BACKGROUND")
		for k = 1, 4 do p.e[k] = layer.f:CreateTexture(nil, "BORDER") end
		p.text = layer.f:CreateFontString(nil, "OVERLAY")
		p.text:SetFontObject(Font())
		p.text:SetWordWrap(false)
		layer.pieces[layer.n] = p
	end
	local a = o.alpha or 1
	w, h = max(1, w), max(1, h)
	if o.fill then
		p.fill:ClearAllPoints()
		p.fill:SetPoint("TOPLEFT", x, -y)
		p.fill:SetSize(w, h)
		S.Fill(p.fill, o.fill, (o.fillA or 0.12) * a)
		p.fill:Show()
	else
		p.fill:Hide()
	end
	if o.edge then
		local t = o.thick or 1
		local spots = { { x, y, w, t }, { x, y + h - t, w, t }, { x, y, t, h }, { x + w - t, y, t, h } }
		for k = 1, 4 do
			local e, sp = p.e[k], spots[k]
			e:ClearAllPoints()
			e:SetPoint("TOPLEFT", sp[1], -sp[2])
			e:SetSize(max(1, sp[3]), max(1, sp[4]))
			S.Fill(e, o.edge, (o.edgeA or 0.9) * a)
			e:Show()
		end
	else
		for k = 1, 4 do p.e[k]:Hide() end
	end
	if o.text and w >= 12 then
		local th = max(h, 10)                    -- a box lower than a line: the line centred on it
		p.text:ClearAllPoints()
		p.text:SetPoint("TOPLEFT", x + 2, -(y + (h - th) / 2))
		p.text:SetSize(w - 4, th)
		p.text:SetJustifyH(o.justify or "LEFT")
		p.text:SetJustifyV(o.valign or "MIDDLE")
		S.Ink(p.text, o.ink or C.fg)
		p.text:SetAlpha(a)
		p.text:SetText(o.text)
		p.text:Show()
	else
		p.text:Hide()
	end
end

-- a node's words as drawn: a check's box, the text or label; a control with neither shows "?" (an agent cannot name it)
local function Said(n)
	local s = n.label or n.text
	if s ~= nil then s = Plain(s) end
	if n.role == "check" then return (n.checked and "[x] " or "[ ] ") .. (s or "") end
	if n.role == "radio" then return (n.checked and "(o) " or "( ) ") .. (s or "") end
	if s then return s end
	if n.secret or n.role then return "?", C.muted end
end

local function Look(rt, n)
	local hue = C[HueOf(n)]
	local o = { alpha = n.disabled and 0.4 or 1, justify = n.role == "button" and "CENTER" or "LEFT" }
	if n.role or n.blocked then o.edge, o.edgeA = hue, 0.85 end
	local acc = W.acc[rt.root]
	if n.selected or (n.checked and n.role ~= "check" and n.role ~= "radio") then
		o.fill, o.fillA = C.gold, 0.3
	elseif acc and acc.added[n.id] then
		o.fill, o.fillA = C.ok, 0.25
	elseif acc and acc.changed[n.id] then
		o.fill, o.fillA = C.amber, 0.25
	elseif n.role then
		o.fill, o.fillA = hue, 0.08
	end
	local text, ink = Said(n)
	o.text, o.ink = text, ink or (n.role and C.fg or C.muted)
	return o
end

-- whether rect a lies by rect b: within b grown on each side by `grow` of its size
local function By(a, b, grow)
	local gx, gy = b[3] * grow, b[4] * grow
	return a[1] < b[1] + b[3] + gx and a[1] + a[3] > b[1] - gx and a[2] < b[2] + b[4] + gy and a[2] + a[4] > b[2] - gy
end

local function DrawnRoot()
	if sel.root and byRoot[sel.root] then return byRoot[sel.root] end
	local st = T.state or {}
	local hv = type(st.hover) == "table" and st.hover.window
	local first, menu
	for _, rt in ipairs(roots) do
		if rt.menu then
			menu = rt
		elseif not rt.hud then
			first = first or rt
		end
	end
	if first and first.name ~= newest then          -- a window opened: it is drawn, until the mouse stays in another
		newest, followed = first.name, nil
	end
	for _, rt in ipairs(roots) do
		if not rt.hud and not rt.menu and rt.name == hv then followed = hv end
	end
	for _, rt in ipairs(roots) do
		if not rt.hud and not rt.menu and rt.name == followed then return rt end
	end
	return first or menu
end

local function Scene()
	local sc = { items = {}, extras = {} }
	sc.rt = DrawnRoot()
	if not sc.rt then return sc end
	local x, y, w, h = T.Rect(sc.rt.root)
	if not x then return sc end
	local box = { x, y, w, h }
	sc.box = box
	local bx, by, ex, ey = x, y, x + w, y + h
	local function grow(r)
		bx, by, ex, ey = min(bx, r[1]), min(by, r[2]), max(ex, r[1] + r[3]), max(ey, r[2] + r[4])
	end
	for _, n in ipairs(sc.rt.shown) do                -- nodes outside the window's own rect (the auction house's tabs)
		if n.x and not n.off then grow({ n.x, n.y, n.w, n.h }) end
	end
	for _, o in ipairs(roots) do
		if o ~= sc.rt and (o.menu or tostring(o.name):match("^StaticPopup%d+$")) then
			local ox, oy, ow, oh = T.Rect(o.root)
			if ox and By({ ox, oy, ow, oh }, box, 0.5) then
				sc.extras[#sc.extras + 1] = { r = o, rect = { ox, oy, ow, oh } }
				grow({ ox, oy, ow, oh })
			end
		end
	end
	local tip = T.state and T.state.tooltip
	if type(tip) == "table" and type(tip.rect) == "table" and By(tip.rect, box, 0.5) then
		sc.tip = tip
		grow(tip.rect)
	end
	local bw, bh = max(1, ex - bx), max(1, ey - by)
	sc.s = min(STAGE_W / bw, STAGE_H / bh, 1)
	sc.bx, sc.by = bx, by
	sc.ox, sc.oy = floor((STAGE_W - bw * sc.s) / 2), 0
	return sc
end

local function Map(sc, r)
	return sc.ox + (r[1] - sc.bx) * sc.s, sc.oy + (r[2] - sc.by) * sc.s, r[3] * sc.s, r[4] * sc.s
end

local function DrawNodes(sc, layer, rt, top)
	for _, n in ipairs(rt.shown) do
		if n.x and not n.off then
			local x, y, w, h = Map(sc, { n.x, n.y, n.w, n.h })
			Put(layer, x, y, w, h, Look(rt, n))
			sc.items[#sc.items + 1] = { r = rt, n = n, x = x, y = y, w = w, h = h, top = top }
		end
	end
end

-- the tooltip's lines as drawn: its first line gold, a right side after two spaces
local function TipText(tip)
	local out = {}
	for i, l in ipairs(type(tip.lines) == "table" and tip.lines or {}) do
		local left, right = tostring(l):match("^(.-)\t(.*)$")
		local s = Plain(left and (left .. "  " .. right) or tostring(l))
		out[i] = i == 1 and Hue("gold", s) or s
	end
	return table.concat(out, "\n")
end

local function Find(id)
	for _, it in ipairs(scene.items) do
		if it.n.id == id then return it end
	end
end

-- the drawn node of a frame, or of its nearest ancestor drawn
local function DrawnOf(f)
	for _ = 1, 40 do
		if type(f) ~= "table" then return end
		local e = byFrame[f]
		local it = e and Find(e.n.id)
		if it then return it end
		local ok, p = pcall(f.GetParent, f)
		f = ok and p or nil
	end
end

local function Ring(it, color, thick, fill)
	Put(layers.mark, it.x - 1, it.y - 1, it.w + 2, it.h + 2, { edge = color, thick = thick, fill = fill and color or nil,
		fillA = 0.15 })
end

local function DrawMarks()
	if not layers then return end
	Begin(layers.mark)
	local st = T.state or {}
	if type(st.hover) == "table" and type(st.hover.ref) == "string" then
		local id = tonumber(st.hover.ref:match("^ui:(%d+)$"))
		local it = id and (Find(id) or DrawnOf(T:Frame(id)))
		if it then Ring(it, C.fg, 1) end
	end
	if type(st.focus) == "table" and st.focus.path then
		local it = DrawnOf(T:Resolve(st.focus.path))
		if it then Ring(it, C.ok, 2) end
	end
	local o = over and over.id and Find(over.id)
	if o then Ring(o, C.fg, 2, true) end
	local s = sel.id and Find(sel.id)
	if s then Ring(s, C.gold, 2) end
	Finish(layers.mark)
end

-- a window's own choice in words (guide.tree's state of it): each field, a list's items with commas
local function Choice(st)
	if type(st) ~= "table" then return nil end
	local keys = {}
	for k in pairs(st) do keys[#keys + 1] = tostring(k) end
	-- a search's summary first (what a player looks at after searching), then the rest by name
	local FIRST = { buy = 1, sell = 2, take = 3, deal = 4, results = 5, auctions = 6 }
	local BUY_HUE = { done = "ok", buying = "amber", quote = "amber", confirm = "gold", cancelled = "muted", stopped = "muted",
		posting = "amber", pricing = "amber", ready = "gold", taking = "amber", selling = "amber" }
	local function Coins(c) return L.COINS:format(math.floor(c / 10000), math.floor(c / 100) % 100, c % 100) end
	table.sort(keys, function(a, b)
		local x, y = FIRST[a] or 9, FIRST[b] or 9
		if x ~= y then return x < y end
		return a < b
	end)
	local parts = {}
	for _, k in ipairs(keys) do
		local v = st[k]
		local s
		if k == "buy" and type(v) == "table" then
			-- a purchase: its number, its phase, the price, the dialog's notice
			s = L.BUY:format(tonumber(v.n) or 0) .. " · " .. (L["B_" .. tostring(v.phase)] or tostring(v.phase))
			local c = tonumber(v.total)
			if c then s = s .. " · " .. Coins(c) end
			if type(v.notice) == "string" then s = s .. " · " .. Short(v.notice, 40) end
			s = Hue(BUY_HUE[v.phase] or "bad", Plain(s))
		elseif k == "sell" and type(v) == "table" then
			-- a post: its number, its phase, how many for how much, why it cannot be made
			s = L.SELL:format(tonumber(v.n) or 0) .. " · " .. (L["P_" .. tostring(v.phase)] or tostring(v.phase))
			if tonumber(v.quantity) then s = s .. " · " .. L.PIECES:format(v.quantity) end
			if tonumber(v.total) then s = s .. " · " .. Coins(tonumber(v.total)) end
			if type(v.reason) == "string" then s = s .. " · " .. Short(v.reason, 40) end
			s = Hue(BUY_HUE[v.phase] or "bad", Plain(s))
		elseif k == "deal" and type(v) == "table" then
			-- a deal with the merchant: a sale or a buy-back, its number, its phase, how many for how much, why it failed
			local kind = v.kind == "buyback" and "buyback" or "sell"
			s = L["D_" .. kind]:format(tonumber(v.n) or 0) .. " · "
				.. (L["D_" .. tostring(v.phase) .. "_" .. kind] or L["D_" .. tostring(v.phase)] or tostring(v.phase))
			if tonumber(v.count) then s = s .. " · " .. L.PIECES:format(v.count) end
			if tonumber(v.price) then s = s .. " · " .. Coins(tonumber(v.price)) end
			if type(v.reason) == "string" then s = s .. " · " .. Short(v.reason, 40) end
			s = Hue(BUY_HUE[v.phase] or "bad", Plain(s))
		elseif k == "take" and type(v) == "table" then
			-- a take from the mail: its number, its phase, what (an item's count, the money, the whole letter), why it failed
			s = L.TAKE:format(tonumber(v.n) or 0) .. " · " .. (L["T_" .. tostring(v.phase)] or tostring(v.phase))
			if v.whole then s = s .. " · " .. L.T_WHOLE end
			if v.partial then s = s .. " · " .. L.T_PARTIAL end
			if tonumber(v.itemID) then s = s .. " · " .. L.ITEM:format(tostring(v.itemID)) end
			if tonumber(v.count) then s = s .. " · " .. L.PIECES:format(v.count) end
			if tonumber(v.money) and v.money > 0 then s = s .. " · " .. Coins(tonumber(v.money)) end
			if type(v.reason) == "string" then s = s .. " · " .. Short(v.reason, 40) end
			s = Hue(BUY_HUE[v.phase] or "bad", Plain(s))
		elseif FIRST[k] and type(v) == "table" then
			s = v.searching and L.SEARCHING or v.failed and L.FAILED
				or L.FOUND:format(tonumber(v.count) or 0, v.complete and L.COMPLETE or L.PARTIAL)
			if v.itemID then s = L.ITEM:format(tostring(v.itemID)) .. " · " .. s end
			s = Hue(v.searching and "amber" or v.failed and "bad" or "ok", Plain(s))   -- coloured: not cut, not escaped
		elseif type(v) == "table" then
			local list = {}
			for i, x in ipairs(v) do list[i] = type(x) == "table" and "{..}" or tostring(x) end
			s = #list > 0 and table.concat(list, ", ") or "[]"
		else
			s = tostring(v)
		end
		if s == "" then s = '""' end
		if not FIRST[k] then s = Plain(Short(s, 56)) end
		parts[#parts + 1] = Hue("muted", Plain(k)) .. " " .. s
	end
	return #parts > 0 and table.concat(parts, "  ") or nil
end

-- the slots that are not drawn as such (or not only), in words
local function SlotWords()
	local st = T.state or {}
	local parts = {}
	local function add(label, s) parts[#parts + 1] = Hue("muted", label) .. " " .. s end
	if type(st.interaction) == "table" then
		local u = type(st.interaction.unit) == "table" and st.interaction.unit
		add(L.S_INTERACTION, Plain(tostring(st.interaction.type)) .. (u and u.name and (" · " .. Plain(u.name)) or ""))
	end
	if st.menu then add(L.S_MENU, L.S_OPEN) end
	if type(st.popup) == "table" then add(L.S_POPUP, Plain(tostring(st.popup.which))) end
	if type(st.focus) == "table" then add(L.S_FOCUS, Plain(tostring(st.focus.path):match("([^%.]+)$") or "?")) end
	if type(st.cursor) == "table" then
		add(L.S_CURSOR, Plain(tostring(st.cursor.type)) .. (st.cursor.id and (" " .. tostring(st.cursor.id)) or ""))
	end
	if type(st.hover) == "table" then
		if st.hover.world then
			local u = type(st.hover.unit) == "table" and st.hover.unit or {}
			add(L.S_HOVER, L.S_WORLD .. " · " .. Plain(tostring(u.name or u.kind or "?")))
		else
			add(L.S_HOVER, Plain(tostring(st.hover.ref or st.hover.path)))
		end
	end
	if type(st.tooltip) == "table" then
		local first = type(st.tooltip.lines) == "table" and st.tooltip.lines[1]
		add(L.S_TIP, Plain((st.tooltip.kind and (st.tooltip.kind .. (st.tooltip.id and (" " .. st.tooltip.id) or "") .. " ") or "")
			.. Short(first and tostring(first):gsub("\t.*", "") or "", 24)))
	end
	return #parts > 0 and table.concat(parts, "  ") or Hue("muted", L.S_NONE)
end

-- the tabs: 自动, then the windows (newest first) and the menu
local function Tabs(drawn)
	local list = { { auto = true } }
	for _, rt in ipairs(roots) do
		if not rt.hud and #list < TABS then list[#list + 1] = { r = rt } end
	end
	local used = 0                     -- only those that fit in the stage's width (seen in the game: the 5th ran out)
	for i, b in ipairs(mirror.tabs) do
		local t = list[i]
		b.entry = t
		if t then
			local on = (t.auto and sel.root == nil) or (t.r ~= nil and sel.root ~= nil and drawn == t.r)
			local name = t.auto and L.AUTO or (t.r.menu and L.MENU or Plain(Short(t.r.name, 22)))
			b:SetText(on and Hue("gold", name) or name)
			used = used + (i > 1 and 4 or 0) + b:GetWidth()
			if used > STAGE_W then
				b.entry = nil
				used = STAGE_W + 1
			end
			b:SetShown(b.entry ~= nil)
		else
			b:Hide()
		end
	end
end

local function DrawStage()
	local sc = Scene()
	scene = sc
	Tabs(sc.rt)
	local head = SlotWords()
	if sc.rt then
		local rt = sc.rt
		local line = Hue("gold", Plain(Short(rt.name, 30)))
		if rt.info and rt.info.interaction then line = line .. "  " .. Hue("sky", Plain(rt.info.interaction)) end
		local choice = T.PanelState and Choice(T.PanelState(rt.root))
		if choice then line = line .. "  " .. choice end
		head = line .. "\n" .. head
	end
	mirror.head:SetText(head)
	Begin(layers.base)
	Begin(layers.top)
	if sc.s then
		local x, y, w, h = Map(sc, sc.box)
		Put(layers.base, x, y, w, h, { fill = C.ink, fillA = 0.6, edge = C.gold, edgeA = 0.6 })
		DrawNodes(sc, layers.base, sc.rt, false)
		for _, e in ipairs(sc.extras) do
			local ex, ey, ew, eh = Map(sc, e.rect)
			Put(layers.top, ex, ey, ew, eh, { fill = C.ink, fillA = 0.92, edge = C.sky, edgeA = 0.8 })
			DrawNodes(sc, layers.top, e.r, true)
		end
		if sc.tip then
			local tx, ty, tw, th = Map(sc, sc.tip.rect)
			Put(layers.top, tx, ty, tw, th, { fill = C.ink, fillA = 0.95, edge = C.sky, text = TipText(sc.tip),
				valign = "TOP" })
		end
	end
	Finish(layers.base)
	Finish(layers.top)
	mirror.stageNone:SetShown(sc.rt == nil)
	DrawMarks()
end

-- the drawn node at a place of the stage (its top left, the stage's units): over the window what lies over it, then the
-- smallest box there. It becomes what the mouse is over: framed on the stage and on the screen
local function StageAt(lx, ly)
	local best, area, top
	for _, it in ipairs(scene.items) do
		if lx >= it.x and lx <= it.x + it.w and ly >= it.y and ly <= it.y + it.h then
			local a = it.w * it.h
			if not best or (it.top and not top) or (it.top == top and a <= area) then best, area, top = it, a, it.top end
		end
	end
	local was = over and over.id
	over = best and { root = best.r.root, id = best.n.id } or nil
	if (over and over.id) ~= was then
		DrawMarks()
		Marks()
		MirrorDetail()
	end
	return best and best.n.id
end

------------------------------------------------------------------------------------------------------------------------
-- 拾取: the node under the mouse, as guide.at finds it (the top frame taking the mouse there), or the nearest one above
-- it that the list has. While picking a sheet over the screen takes the clicks: left picks, right stops

local catcher

-- px, py: pixels of the game window, top left
local function PointAt(px, py)
	local hit = T:At(px, py)
	local found
	local id = hit and hit.node and type(hit.node.ref) == "string" and tonumber(hit.node.ref:match("^ui:(%d+)$"))
	local f = id and T:Frame(id)
	for _ = 1, 40 do
		if not f then break end
		found = byFrame[f]
		if found then break end
		f = f:GetParent()
	end
	local was = over
	if found then
		over = { root = found.r.root, id = found.n.id }
		reveal = found.n.id
	else
		over = nil
	end
	if found and not found.r.open then              -- its window folded: open it, the lines are made anew
		open[found.r.name] = true
		if Render then Render() end
	elseif win and (was and was.id) ~= (over and over.id) then
		Fill()
		Marks()
	end
	return found and found.n.id
end

local function Picking(on)
	picking = on and true or false
	if picking and not catcher then
		catcher = CreateFrame("Frame", nil, UIParent)
		catcher:SetAllPoints(UIParent)
		catcher:SetFrameStrata("FULLSCREEN")
		catcher:EnableMouse(true)
		T:Skip(catcher)
		local t, lx, ly = 0, nil, nil
		catcher:SetScript("OnUpdate", function(_, elapsed)
			t = t + (elapsed or 0)
			if t < 0.08 or not GetCursorPosition then return end
			t = 0
			local cx, cy = GetCursorPosition()
			if cx == lx and cy == ly then return end
			lx, ly = cx, cy
			local _, physH = GetPhysicalScreenSize()
			PointAt(floor(cx * physH / 768 + 0.5), floor(physH - cy * physH / 768 + 0.5))
		end)
		catcher:SetScript("OnMouseUp", function(_, button)
			if button == "LeftButton" and over then
				sel = { root = over.root, id = over.id }
				reveal = over.id
			end
			Picking(false)
		end)
	end
	if catcher then catcher:SetShown(picking) end
	if win then win:SetFrameStrata(picking and "FULLSCREEN_DIALOG" or "DIALOG") end
	if Render then Render() end
end

------------------------------------------------------------------------------------------------------------------------
-- the panel

local function Turn(modes, now)
	for i, m in ipairs(modes) do
		if m == now then return modes[i % #modes + 1] end
	end
	return modes[1]
end

local function Build()
	win = S.Panel("WuxianKitUITree", WIDTH, HEIGHT, "uitree")
	T:Skip(win)
	win.title = S.Text(win, C.gold)
	win.title:SetPoint("TOPLEFT", PAD, -8)
	win.title:SetText(L.TITLE)
	win.ops = S.Text(win, C.muted, true)
	win.ops:SetPoint("LEFT", win.title, "RIGHT", 10, 0)
	win.close = D.Small(win, L.CLOSE, function()
		guide.db.inspector = false
		win:Hide()
	end, 48)
	win.close:SetPoint("TOPRIGHT", -6, -6)
	win.fold = D.Small(win, L.FOLD, function()
		win.folded = not win.folded
		if win.folded and picking then Picking(false) end
		Render()
	end, 48)
	win.fold:SetPoint("RIGHT", win.close, "LEFT", -4, 0)

	local body = CreateFrame("Frame", nil, win)
	body:SetPoint("TOPLEFT", PAD, -28)
	body:SetPoint("BOTTOMRIGHT", -PAD, PAD)
	win.body = body

	-- the tools, two rows (one ran out of the panel in the game): the other two panels' switches; then this panel's
	-- own: picking, what is framed, which nodes, the HUD
	win.mirror = D.Small(body, L.MIRROR, function()
		ToggleMirror()
		Render()
	end, 60)
	win.mirror:SetPoint("TOPLEFT", 0, 0)
	win.sm = D.Small(body, L.SM, function()
		if T.ToggleStateDebugger then T.ToggleStateDebugger() end
		Render()
	end, 52)
	win.sm:SetPoint("LEFT", win.mirror, "RIGHT", 4, 0)
	win.pick = D.Small(body, L.PICK, function() Picking(not picking) end, 50)
	win.pick:SetPoint("TOPLEFT", win.mirror, "BOTTOMLEFT", 0, -4)
	win.box = D.Small(body, "", function()
		boxMode = Turn(BOX_MODES, boxMode)
		Render()
	end, 66)
	win.box:SetPoint("LEFT", win.pick, "RIGHT", 4, 0)
	win.nodes = D.Small(body, "", function()
		full = not full
		Render()
	end, 74)
	win.nodes:SetPoint("LEFT", win.box, "RIGHT", 4, 0)
	win.hud = D.Small(body, "", function()
		hud = not hud
		Render()
	end, 70)
	win.hud:SetPoint("LEFT", win.nodes, "RIGHT", 4, 0)
	for _, b in ipairs({ win.mirror, win.sm, win.pick, win.box, win.nodes, win.hud }) do b.fit = 40 end
	win.backBtn, win.ApplyBack = D.Back(win, "domBack")
	win.backBtn:SetPoint("RIGHT", win.fold, "LEFT", -4, 0)

	-- what the colours of the boxes are
	win.legend = body:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	win.legend:SetPoint("TOPLEFT", win.pick, "BOTTOMLEFT", 0, -5)
	win.legend:SetText(table.concat({ Hue("sky", L.BUTTON), Hue("ok", L.EDIT), Hue("amber", L.CHECK), Hue("gold", L.ROW),
		Hue("muted", L.TEXT), Hue("bad", L.BLOCKED), Hue("ok", "+ " .. L.NEW), Hue("amber", "~ " .. L.CHANGED) }, "  "))

	-- the DOM
	local box = CreateFrame("Frame", nil, body)
	box:SetPoint("TOPLEFT", win.legend, "BOTTOMLEFT", 0, -5)
	box:SetSize(WIDTH - 2 * PAD, ROWS * ROW)
	local lbg = box:CreateTexture(nil, "BACKGROUND")
	lbg:SetAllPoints()
	S.Fill(lbg, C.ink, 0.35)
	win.rows = {}
	for i = 1, ROWS do win.rows[i] = NewRow(box, i) end
	box:EnableMouseWheel(true)
	box:SetScript("OnMouseWheel", function(_, delta)
		top = max(1, top - delta * 3)
		Render()
	end)
	win.none = box:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	win.none:SetPoint("TOPLEFT", 6, -6)
	win.none:SetPoint("RIGHT", box, "RIGHT", -6, 0)
	win.none:SetJustifyH("LEFT")
	win.none:SetText(L.NONE)
	S.Ink(win.none, C.muted)

	-- the picked one
	win.detail = body:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	win.detail:SetPoint("TOPLEFT", box, "BOTTOMLEFT", 2, -5)
	win.detail:SetPoint("RIGHT", body, "RIGHT", 0, 0)
	win.detail:SetHeight(28)
	win.detail:SetJustifyH("LEFT")
	win.detail:SetJustifyV("TOP")

	-- its JSON
	pane = D.JsonPane(body, win.detail, WIDTH - 2 * PAD, -4)
	win.json, win.pane = pane.eb, pane
	win.jsonOf = D.Small(body, "", function()
		jsonOf = jsonOf == "node" and "tree" or "node"
		jsonKey = nil
		Render()
	end, 74)
	win.jsonOf:SetPoint("RIGHT", pane.prettyBtn, "LEFT", -4, 0)
	pane.head:SetWidth(WIDTH - 2 * PAD - 130)

	win.PointAt, win.Choose, win.Picking = PointAt, Choose, Picking
	win.lines = function() return list end
	win.boxes, win.marks = boxes, marks
	win:SetScript("OnShow", function()
		T:Hold("inspector", true)
		jsonKey = nil
		Render()
	end)
	win:SetScript("OnHide", function()
		T:Hold("inspector", false)
		if picking then Picking(false) end
		boxes:From(1)
		if Up(mirror) then Marks() else marks:From(1) end
	end)
end

-- 界面镜像: the tabs, the window's choice and the slots in words, the drawing, what the mouse is over
local function BuildMirror()
	mirror = S.Panel("WuxianKitUIMirror", MW, MH, "uimirror")
	T:Skip(mirror)
	mirror.title = S.Text(mirror, C.gold)
	mirror.title:SetPoint("TOPLEFT", PAD, -8)
	mirror.title:SetText(L.MIRROR)
	mirror.close = D.Small(mirror, L.CLOSE, function()
		guide.db.mirror = false
		mirror:Hide()
	end, 48)
	mirror.close:SetPoint("TOPRIGHT", -6, -6)
	mirror.fold = D.Small(mirror, L.FOLD, function()
		mirror.folded = not mirror.folded
		Render()
	end, 48)
	mirror.fold:SetPoint("RIGHT", mirror.close, "LEFT", -4, 0)
	mirror.backBtn, mirror.ApplyBack = D.Back(mirror, "mirrorBack")
	mirror.backBtn:SetPoint("RIGHT", mirror.fold, "LEFT", -4, 0)
	mirror.tree = D.Small(mirror, L.TITLE, function() Toggle() end, 52)
	mirror.tree:SetPoint("RIGHT", mirror.backBtn, "LEFT", -4, 0)
	local area = CreateFrame("Frame", nil, mirror)
	area:SetPoint("TOPLEFT", PAD, -28)
	area:SetPoint("BOTTOMRIGHT", -PAD, PAD)
	mirror.body = area
	mirror.tabs = {}
	for i = 1, TABS do
		local b = D.Small(area, "", function(self)
			local e = self.entry
			if not e then return end
			sel = e.auto and {} or { root = e.r.root }
			Render()
		end, 40)
		b.fit = 40
		if i == 1 then b:SetPoint("TOPLEFT", 0, 0) else b:SetPoint("LEFT", mirror.tabs[i - 1], "RIGHT", 4, 0) end
		mirror.tabs[i] = b
	end
	mirror.head = area:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	mirror.head:SetPoint("TOPLEFT", mirror.tabs[1], "BOTTOMLEFT", 2, -4)
	mirror.head:SetSize(STAGE_W - 4, HEAD_H)
	mirror.head:SetJustifyH("LEFT")
	mirror.head:SetJustifyV("TOP")
	mirror.head:SetWordWrap(true)
	local stage = CreateFrame("Frame", nil, area)
	stage:SetPoint("TOPLEFT", 0, -(18 + 4 + HEAD_H + 4))
	stage:SetSize(STAGE_W, STAGE_H)
	stage:SetClipsChildren(true)
	stage.ground = stage:CreateTexture(nil, "BACKGROUND", nil, -8)
	stage.ground:SetAllPoints()
	stage.ground:SetColorTexture(0.03, 0.03, 0.04, 0.85)
	mirror.stage = stage
	local sbg = stage:CreateTexture(nil, "BACKGROUND")
	sbg:SetAllPoints()
	S.Fill(sbg, C.ink, 0.35)
	layers = { base = Layer(stage, 1), top = Layer(stage, 3), mark = Layer(stage, 5) }
	mirror.stageNone = stage:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	mirror.stageNone:SetPoint("TOPLEFT", 6, -6)
	mirror.stageNone:SetPoint("RIGHT", stage, "RIGHT", -6, 0)
	mirror.stageNone:SetJustifyH("LEFT")
	mirror.stageNone:SetText(L.NO_STAGE)
	S.Ink(mirror.stageNone, C.muted)
	-- the mouse over the stage: the drawn node under it; a left click picks it
	stage:EnableMouse(true)
	stage:SetScript("OnEnter", function(self) self.inside = true end)
	stage:SetScript("OnLeave", function(self)
		self.inside = false
		StageAt(-1, -1)
	end)
	local wait = 0
	stage:SetScript("OnUpdate", function(self, elapsed)
		wait = wait + (elapsed or 0)
		if not self.inside or wait < 0.05 or not GetCursorPosition then return end
		wait = 0
		local cx, cy = GetCursorPosition()
		local k = self:GetEffectiveScale()
		StageAt(cx / k - self:GetLeft(), self:GetTop() - cy / k)
	end)
	stage:SetScript("OnMouseUp", function(_, button)
		if button == "LeftButton" and over then
			sel = { root = over.root, id = over.id }
			reveal = over.id
			Render()
		end
	end)

	mirror.detail = area:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	mirror.detail:SetPoint("TOPLEFT", stage, "BOTTOMLEFT", 2, -4)
	mirror.detail:SetPoint("RIGHT", area, "RIGHT", 0, 0)
	mirror.detail:SetHeight(34)          -- two lines of the Chinese font
	mirror.detail:SetJustifyH("LEFT")
	mirror.detail:SetJustifyV("TOP")
	mirror.scene = function() return scene end
	mirror.layers = function() return layers end
	mirror.StageAt = StageAt
	mirror.Redraw = function() Render() end
	mirror:SetScript("OnShow", function()
		T:Hold("mirror", true)
		Render()
	end)
	mirror:SetScript("OnHide", function()
		T:Hold("mirror", false)
		if Up(win) then Render() else marks:From(1) end   -- the 界面树's switch says 关 again
	end)
end

function Render()
	local tree, draw = win ~= nil and win:IsShown(), mirror ~= nil and mirror:IsShown()
	if not (tree or draw) then return end
	Lines()
	if sel.root and not byRoot[sel.root] then sel = {} end       -- the picked window closed
	if sel.id and not byId[sel.id] then sel.id = nil end         -- the picked node is gone (or not listed now)
	if over and not byRoot[over.root] then over = nil end
	if tree then
		win.ops:SetText(L.OPS:format(W.ops or 0, T.seq or 0))
		win.fold:SetText(win.folded and L.UNFOLD or L.FOLD)
		if win.folded then
			win.body:Hide()
			win:SetHeight(28)
		else
			win.body:Show()
			win:SetHeight(HEIGHT)
			win.pick:SetText(picking and L.PICKING or L.PICK)
			win.box:SetText(L["BOX_" .. boxMode])
			win.nodes:SetText(full and L.NODES_full or L.NODES_def)
			win.hud:SetText(hud and L.HUD_on or L.HUD_off)
			win.jsonOf:SetText(L["JSON_" .. jsonOf])
			-- the other two panels' switches say whether they are open
			local db = guide.db or {}
			win.sm:SetText(L.SWITCH:format(L.SM, db.smdebug and L.SW_ON or L.SW_OFF))
			win.mirror:SetText(L.SWITCH:format(L.MIRROR, db.mirror and L.SW_ON or L.SW_OFF))
			win.jsonOf:SetShown(sel.id ~= nil)
			Fill()
			Detail()
			Json()
		end
		Overlay()
	end
	if draw then
		mirror.fold:SetText(mirror.folded and L.UNFOLD or L.FOLD)
		mirror.tree:SetText(L.TITLE)
		if mirror.folded then
			mirror.body:Hide()
			mirror:SetHeight(28)
		else
			mirror.body:Show()
			mirror:SetHeight(MH)
			DrawStage()
			MirrorDetail()
		end
		if not tree then Marks() end
	end
end

-- shows or hides the panel as the stored choice says
local function Apply()
	local on = guide.active and guide.db and guide.db.inspector
	if on and not win then Build() end
	if not win then return end
	if on then
		S.Place(win, "uitree", "RIGHT", -20, 0)
		win.ApplyBack()
		win:Show()
	else
		win:Hide()
	end
end
T.Inspect = Apply

local function Seen() return (win ~= nil and win:IsShown()) or (mirror ~= nil and mirror:IsShown()) end
T:Subscribe(function()
	if Seen() then Soon() end
end)
-- each change of the state machine (the drawing shows the slots)
T:On("*", function()
	if Seen() then Soon() end
end, true)                                          -- passive: showing, the panels hold the watching (it records)

guide:Option("inspector", { title = L"OPT", kind = "boolean", default = false, hint = L"OPT_HINT",
	get = function() return guide.db.inspector end, set = function(v) guide.db.inspector = v and true or false end,
	changed = function() Apply() end })

function Toggle()
	guide.db.inspector = not guide.db.inspector
	Apply()
end
T.ToggleTree = Toggle

local function ApplyMirror()
	local on = guide.active and guide.db and guide.db.mirror
	if on and not mirror then BuildMirror() end
	if not mirror then return end
	if on then
		S.Place(mirror, "uimirror", "TOPRIGHT", -480, -60)
		mirror.ApplyBack()
		mirror:Show()
	else
		mirror:Hide()
	end
end

guide:Option("mirror", { title = L"MIRROR", kind = "boolean", default = false, hint = L"MIRROR_OPT_HINT",
	get = function() return guide.db.mirror end, set = function(v) guide.db.mirror = v and true or false end,
	changed = function() ApplyMirror() end })

function ToggleMirror()
	guide.db.mirror = not guide.db.mirror
	ApplyMirror()
end
T.ToggleMirror = ToggleMirror
-- the 状态机 panel opened or closed: the 界面树's switch says so
function T.PanelsChanged() if Up(win) then Render() end end

guide:Command("tree", Toggle, L"HELP")
guide:Command("mirror", ToggleMirror, L"MIRROR_HELP")
guide:Button(L"TITLE", Toggle)
guide:Button(L"MIRROR", ToggleMirror)
guide:On("PLAYER_ENTERING_WORLD", function()
	Apply()
	ApplyMirror()
end)
