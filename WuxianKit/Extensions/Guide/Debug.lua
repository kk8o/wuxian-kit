-- The parts the guide's two debugging panels share (Dom.lua: 界面树, Debugger.lua: 状态机调试): the JSON pane, which shows
-- what 无限工坊's App gets (asked of WoWBridge.Call, the call the App's own requests go through, so it is the same text,
-- not a copy made to look like it) with a part of it marked; boxes drawn on the screen where the tree says a thing is;
-- rows of a list; small buttons; the see-through back a person sets. Nothing here clicks or reads the game itself.
local Kit = WuxianKit
local S, C = Kit.Skin, Kit.Skin.C
local T = Kit.UITree
local guide = Kit:Extension("guide")

local L = Kit:Words {
	zhCN = { PRETTY = "排版", RAW = "原文", JSON = "JSON · %d 字节 · %s %s", NO_WB = "没有 WoWBridge：工坊 App 收不到数据，这里也没有 JSON。",
		BACK = "底衬 %d%%" },
	enUS = { PRETTY = "Pretty", RAW = "Raw", JSON = "JSON · %d bytes · %s %s", NO_WB = "No WoWBridge: the App gets nothing, and there is no JSON here.",
		BACK = "back %d%%" },
}

local max, min, floor = math.max, math.min, math.floor

local D = {}
T.Debug = D

D.ROW = 16
D.HEX = { sky = "7fb3e0", ok = "6fcf97", amber = "e89a3c", gold = "d8a85a", muted = "9c9ea6", bad = "f28b82", fg = "e8e4d8" }

-- a text of the game's shown as it is: no code of its own takes effect
function D.Plain(s) return (tostring(s):gsub("|", "||")) end

-- the first n characters of a UTF-8 text
function D.Short(s, n)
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

-- a text in a colour of the skin's (D.HEX)
function D.Hue(name, s) return "|cff" .. (D.HEX[name] or D.HEX.fg) .. s .. "|r" end

------------------------------------------------------------------------------------------------------------------------
-- the JSON the App gets

-- WoWBridge.Call's answer as it is (a string), or nil when there is no WoWBridge
function D.Bridge(name, args)
	local wb = WoWBridge
	if type(wb) ~= "table" or type(wb.Call) ~= "function" then return nil end
	local ok, text = pcall(wb.Call, "WuxianKit", name, args or {})
	if ok and type(text) == "string" then return text end
end

local SPECIAL = '[\\"{}%[%]]'

-- the end of the JSON value that starts at i (an object, an array, a string, or a word / number)
local function ValueEnd(s, i)
	local c = s:sub(i, i)
	if c == '"' then
		local j = i + 1
		while true do
			local k = s:find('[\\"]', j)
			if not k then return #s end
			if s:sub(k, k) == "\\" then j = k + 2 else return k end
		end
	elseif c == "{" or c == "[" then
		local depth, j, inStr = 0, i, false
		while true do
			local k = s:find(SPECIAL, j)
			if not k then return #s end
			local d = s:sub(k, k)
			if inStr then
				if d == "\\" then k = k + 1 elseif d == '"' then inStr = false end
			elseif d == '"' then
				inStr = true
			elseif d == "{" or d == "[" then
				depth = depth + 1
			elseif d == "}" or d == "]" then
				depth = depth - 1
				if depth == 0 then return k end
			end
			j = k + 1
		end
	end
	local e = s:find("[,}%]\n]", i)
	return e and e - 1 or #s
end

-- where `"key":value` sits in s (1-based, inclusive), the first one; laid out or not
function D.Span(s, key)
	local a, b = s:find('"' .. key .. '":', 1, true)
	if not a then return end
	local i = b + 1
	while s:sub(i, i) == " " do i = i + 1 end
	return a, ValueEnd(s, i)
end

-- where the object holding `"ref":"<ref>"` sits in s (a node of guide.tree), laid out or not
function D.Holding(s, ref)
	local a = s:find('"ref":"' .. ref .. '"', 1, true) or s:find('"ref": "' .. ref .. '"', 1, true)
	if not a then return end
	local stack, inStr, j = {}, false, 1
	while true do
		local k = s:find(SPECIAL, j)
		if not k or k >= a then break end
		local d = s:sub(k, k)
		if inStr then
			if d == "\\" then k = k + 1 elseif d == '"' then inStr = false end
		elseif d == '"' then
			inStr = true
		elseif d == "{" or d == "[" then
			stack[#stack + 1] = k
		else
			stack[#stack] = nil
		end
		j = k + 1
	end
	for k = #stack, 1, -1 do
		if s:sub(stack[k], stack[k]) == "{" then return stack[k], ValueEnd(s, stack[k]) end
	end
end

-- whitespace only: the same text, laid out
function D.Pretty(s)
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

-- a call's arguments in a few words, as one would write them: {window=AuctionHouseFrame, full=true}
function D.Args(args)
	local keys = {}
	for k in pairs(args or {}) do keys[#keys + 1] = tostring(k) end
	table.sort(keys)
	local parts = {}
	for _, k in ipairs(keys) do
		local v = args[k]
		if type(v) == "table" then
			local items = {}
			for i, x in ipairs(v) do items[i] = tostring(x) end
			v = "[" .. table.concat(items, ",") .. "]"
		end
		parts[#parts + 1] = k .. "=" .. tostring(v)
	end
	return "{" .. table.concat(parts, ", ") .. "}"
end

------------------------------------------------------------------------------------------------------------------------
-- pieces of a panel

function D.Heading(parent, anchor, y)
	local fs = parent:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
	fs:SetPoint("TOPLEFT", anchor, "BOTTOMLEFT", 0, y or -6)
	S.Ink(fs, C.gold)
	return fs
end

-- a small flat button, w wide; b.fit = n: as wide as its label (n at least), each time it is set
function D.Small(parent, label, onClick, w)
	local b = S.Button(parent, label, false, onClick)
	b:SetSize(w or 56, 18)
	b.label:SetFontObject("GameFontHighlightSmall")
	-- a label set anew keeps the small font (seen in the game: two of the bar's labels came back in the large one)
	local set = b.SetText
	function b:SetText(text)
		set(self, text)
		self.label:SetFontObject("GameFontHighlightSmall")
		if self.fit then self:SetWidth(max(self.fit, math.ceil(self.label:GetStringWidth()) + 14)) end
	end
	return b
end

-- rows of a list: columns of these widths (each a text of its own: the font is not of one width), then r.text for the
-- rest; meta: a text at the right end, of that width
function D.Rows(parent, n, height, onClick, cols, meta)
	height = height or D.ROW
	local rows = {}
	for i = 1, n do
		local r = CreateFrame("Button", nil, parent)
		r:SetHeight(height)
		r:SetPoint("TOPLEFT", 0, -(i - 1) * height)
		r:SetPoint("TOPRIGHT", 0, -(i - 1) * height)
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

-- a row's ground: picked, under the mouse, or nothing
function D.Ground(r, picked, over)
	if picked then
		S.Fill(r.bg, C.skySoft, 0.9)
	elseif over then
		S.Fill(r.bg, C.panel2, 0.8)
	else
		r.bg:SetColorTexture(0, 0, 0, 0)
	end
end

-- the see-through back: the panel's own fill, as strong as guide.db[key] says (0, 30, 60 or 85 per cent); a button turns
-- it over (made in `parent`, the panel by default). Gives the button and Apply()
local BACKS = { 0, 0.3, 0.6, 0.85 }
function D.Back(win, key, onChange, parent)
	for _, r in ipairs({ win:GetRegions() }) do
		if r.GetDrawLayer and r:GetDrawLayer() == "BACKGROUND" then win.back = r end
	end
	local b
	local function Apply()
		local a = BACKS[guide.db[key] or 3] or 0.6
		if win.back then S.Fill(win.back, C.panel, a) end
		if b then b:SetText(L.BACK:format(floor(a * 100 + 0.5))) end
	end
	b = D.Small(parent or win, "", function()
		guide.db[key] = ((guide.db[key] or 3) % #BACKS) + 1
		Apply()
		if onChange then onChange() end
	end, 70)
	Apply()
	return b, Apply
end

------------------------------------------------------------------------------------------------------------------------
-- boxes on the screen: none takes the mouse, the tree leaves them out. pool = D.Boxes(level); pool:Put(i, x, y, w, h,
-- color, thick, tag, alpha) at a rect of game window pixels (top left), pool:From(i) hides those from i on

local function Box(level)
	local b = CreateFrame("Frame", nil, UIParent)
	b:SetFrameStrata("TOOLTIP")
	b:SetFrameLevel(level)
	b:EnableMouse(false)
	T:Skip(b)
	b.edges = {}
	for k = 1, 4 do b.edges[k] = b:CreateTexture(nil, "OVERLAY") end
	b.tag = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	b.tag:SetPoint("BOTTOMLEFT", b, "TOPLEFT", 0, 2)
	b.tagBg = b:CreateTexture(nil, "ARTWORK")
	b.tagBg:SetPoint("TOPLEFT", b.tag, "TOPLEFT", -2, 1)
	b.tagBg:SetPoint("BOTTOMRIGHT", b.tag, "BOTTOMRIGHT", 2, -1)
	S.Fill(b.tagBg, C.ink, 0.75)
	return b
end

local function Edges(b, thick)
	if b.thick == thick then return end
	b.thick = thick
	local e = b.edges
	for k = 1, 4 do e[k]:ClearAllPoints() end
	e[1]:SetPoint("TOPLEFT") e[1]:SetPoint("TOPRIGHT") e[1]:SetHeight(thick)
	e[2]:SetPoint("BOTTOMLEFT") e[2]:SetPoint("BOTTOMRIGHT") e[2]:SetHeight(thick)
	e[3]:SetPoint("TOPLEFT") e[3]:SetPoint("BOTTOMLEFT") e[3]:SetWidth(thick)
	e[4]:SetPoint("TOPRIGHT") e[4]:SetPoint("BOTTOMRIGHT") e[4]:SetWidth(thick)
end

function D.Boxes(level)
	local pool = { list = {}, level = level or 10 }
	function pool:Put(i, x, y, w, h, color, thick, tag, alpha)
		local b = self.list[i]
		if not b then
			b = Box(self.level)
			self.list[i] = b
		end
		local _, physH = GetPhysicalScreenSize()
		local u = UIParent:GetEffectiveScale() * physH / 768
		b:ClearAllPoints()
		b:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", x / u, (physH - y) / u)
		b:SetSize(max(3, w / u), max(3, h / u))
		Edges(b, thick or 1)
		color = color or C.sky
		for k = 1, 4 do S.Fill(b.edges[k], color, alpha or 0.95) end
		if tag and tag ~= "" then
			b.tag:SetText(D.Plain(D.Short(tag, 48)))
			S.Ink(b.tag, color)
			b.tag:Show()
			b.tagBg:Show()
		else
			b.tag:SetText("")
			b.tag:Hide()
			b.tagBg:Hide()
		end
		b.rect = { x, y, w, h }
		b:Show()
		return b
	end
	function pool:From(i)
		for k = i, #self.list do self.list[k]:Hide() end
	end
	return pool
end

------------------------------------------------------------------------------------------------------------------------
-- the JSON pane: under `anchor`, down to the bottom of `parent`. pane:Show(name, args, mark) asks WoWBridge.Call and
-- shows the answer (laid out while 排版 is on); mark: { key = "x" } marks the first "x": value, { ref = "ui:12" } the
-- node holding that ref. pane.eb is the read-only box (select all and copy works)

function D.JsonPane(parent, anchor, width, gap)
	local p = { pretty = false }
	p.head = D.Heading(parent, anchor, gap or -6)
	p.prettyBtn = D.Small(parent, L.PRETTY, function()
		p.pretty = not p.pretty
		p.prettyBtn:SetText(p.pretty and L.RAW or L.PRETTY)
		p.raw = nil
		p:Again()
	end, 44)
	p.head:SetWidth(width - 52)                      -- a long call's words end in .., the switch keeps its place
	p.head:SetJustifyH("LEFT")
	p.head:SetWordWrap(false)
	p.prettyBtn:SetPoint("TOP", p.head, "TOP", 0, 2)
	p.prettyBtn:SetPoint("RIGHT", parent, "RIGHT", 0, 0)
	local sf = CreateFrame("ScrollFrame", nil, parent)
	sf:SetPoint("TOPLEFT", p.head, "BOTTOMLEFT", 0, -4)
	sf:SetPoint("BOTTOMRIGHT", parent, "BOTTOMRIGHT", 0, 0)
	local bg = sf:CreateTexture(nil, "BACKGROUND")
	bg:SetAllPoints()
	S.Fill(bg, C.ink, 0.6)
	local eb = CreateFrame("EditBox", nil, sf)
	eb:SetMultiLine(true)
	eb:SetAutoFocus(false)
	eb:SetFontObject("GameFontHighlightSmall")
	eb:SetWidth(width - 8)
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
	p.sf, p.eb = sf, eb

	function p:Show(name, args, mark)
		self.last = { name = name, args = args, mark = mark }
		local text = D.Bridge(name, args)
		if not text then
			self.head:SetText(L.JSON:format(0, name, D.Args(args)))
			self.raw = nil
			self.eb.kept = L.NO_WB
			self.eb:SetText(L.NO_WB)
			return
		end
		self.head:SetText(L.JSON:format(#text, name, D.Args(args)))
		local shown = self.pretty and D.Pretty(text) or text
		local markKey = mark and (mark.key or mark.ref) or ""
		if shown == self.raw and markKey == self.markKey then return end
		local call = name .. D.Args(args)
		local fresh = call ~= self.call                -- another call: from the top; the same one anew: where it was
		self.raw, self.markKey, self.call = shown, markKey, call
		local safe = shown:gsub("|", "||")
		self.eb.kept = safe
		self.eb:SetText(safe)
		if fresh then self.sf:SetVerticalScroll(0) end
		local a, b
		if mark and mark.key then
			a, b = D.Span(safe, mark.key)
		elseif mark and mark.ref then
			a, b = D.Holding(safe, mark.ref)
		end
		if a then
			self.eb:HighlightText(a - 1, b)
			-- scroll to it: its line among the lines, as far down as the box is high (laid out: one value a line)
			if self.pretty then
				local _, lines = safe:sub(1, a):gsub("\n", "")
				local most = max(0, self.eb:GetHeight() - self.sf:GetHeight())
				self.sf:SetVerticalScroll(min(most, max(0, lines * 12 - 24)))
			end
		else
			self.eb:HighlightText(0, 0)
		end
	end
	function p:Again()
		local l = self.last
		if l then self:Show(l.name, l.args, l.mark) end
	end
	return p
end
