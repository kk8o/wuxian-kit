-- 界面指引 (UI guide): points at something for the player to do, and changes nothing in the game (Point): guide.highlight (a
-- glowing frame round a part of the UI, a note under it), guide.note (a note by a frame or mid-screen), guide.waypoint
-- (the map's pin, with its arrow; it takes the place of a pin the player had), guide.tour (notes one after another, the
-- player clicks Next; the event guide.tour says where it is), guide.clear (and the pin it put, while it is still that
-- one). A frame is named by a node of the UI tree (ui:<id>), its path (Tree.lua's: PlayerFrame.healthbar,
-- MerchantFrame[3]) or its global name (CharacterMicroButton); a forbidden one is refused. A highlight may instead be
-- round a place on the screen (rect, window pixels from the top left, as snap and the tree give them). What is protected
-- (casting, using an item, placing an action) an addon cannot do: the agent points at it here, and the player does it.
-- Highlights and notes go after `seconds` (30, at most 600), a tour when it ends or is closed.
-- Each answers where it put what it shows (pixels), whether the target is on the screen at all, and whether its text had
-- to be moved to stay on the screen (clamped): the agent cannot see the screen, so it is told.
-- The agent's texts (a highlight's, a note's text and title, a tour's steps and title) are escaped first, then their
-- {kind:id:name} tokens become the client's links (WuxianKit:Linkify), which the player can hover for the tooltip; an
-- item the client loads meanwhile becomes its link where it shows. All of it shows under WuxianKit's proposal window.
local Kit = WuxianKit
local S, C = Kit.Skin, Kit.Skin.C

local L = Kit:Words {
	zhCN = { TITLE = "界面指引", HIGHLIGHT = "高亮界面元素", NOTE = "显示说明", WAYPOINT = "设置地图路标",
		TOUR = "分步指引", CLEAR = "清除指引", OK = "关闭", NEXT = "下一步", DONE = "完成", STEP = "%d/%d",
		TOURING = "指引中：%s（%d/%d）" },
	enUS = { TITLE = "UI guide", HIGHLIGHT = "Highlight UI element", NOTE = "Show note", WAYPOINT = "Set map waypoint",
		TOUR = "Step-by-step guide", CLEAR = "Clear guide", OK = "Close", NEXT = "Next", DONE = "Done", STEP = "%d/%d",
		TOURING = "Guide: %s (%d/%d)" },
}

local Clear                                -- below: everything the guide shows, put away

-- the UI tree (Tree.lua, Changes.lua, State.lua, Adapters.lua; its panels Dom.lua and Debugger.lua; loaded after this
-- file) is part of the guide: it starts and stops with it
local guide = Kit:Extension("guide", { title = L"TITLE", version = Kit.VERSION, docs = "Extensions/Guide",
	defaults = { inspector = false },
	setup = function(self)
		-- each login and reload starts with the panels shut and no watching: 界面树, 界面镜像, 状态机 and 持续跟踪界面 are
		-- turned on for a while, never kept on from one time to the next
		local db = self.db
		if type(db) == "table" then
			db.inspector, db.mirror, db.smdebug = false, false, false
			if type(db.options) == "table" then db.options.watch = nil end
		end
		local tree = Kit.UITree
		if tree then
			tree:Refresh()
			if tree.Inspect then tree.Inspect() end
		end
	end,
	teardown = function()
		Clear()
		local tree = Kit.UITree
		if tree then
			tree:Stop()
			if tree.Inspect then tree.Inspect() end
		end
	end })

-- sizes in UI units: the glow's space round its target, its bright edge, the two soft bands outside that, the gap to a
-- highlight's text and to a note. A button of the action bar is some 45 pixels: a 3-unit gold line round it was lost in
-- the bar's own gold art (seen in the game), so the edge is thicker, brighter, lined dark inside, and glows outside
local SECONDS, MOST, PAD, EDGE, GLOW, GAP, NOTE_GAP = 30, 600, 5, 4, 6, 6, 32
local BRIGHT, DARK = { 1, 0.86, 0.25, 1 }, { 0, 0, 0, 0.85 }
-- above the game's windows, dialogs and menus (a menu is in the fullscreen dialog strata, at levels from 9500): the
-- tooltip strata, at a low level they never raise; WuxianKit's proposal window, in that strata too, raises itself above
-- them at each draw: the agent's words never cover what the player reads there before Run
local STRATA, LEVEL = "TOOLTIP", 1
local marks, note, tour = {}, nil, nil     -- the highlight frames (a pool), the note frame, the tour going on
local pinned                              -- the map pin the guide put: { map, x, y } (0-1)
local floor, min, max = math.floor, math.min, math.max

local function Seconds(s) return max(1, min(tonumber(s) or SECONDS, MOST)) end
local function Round(v) return floor(v + 0.5) end

-- the agent's words as the guide keeps them: | doubled (no color, texture or link of theirs takes effect), lines kept;
-- their tokens are linkified only when drawn (Put)
local function Clean(s) return s and (tostring(s):gsub("|", "||")) or nil end

-- an escaped text drawn on a font string with the client's links for its tokens; how many links it has
local function Put(fs, raw)
	local text, n = Kit:Linkify(raw or "")
	fs:SetText(text)
	return n
end

local function IsFrame(obj) return type(obj) == "table" and type(obj.GetObjectType) == "function" end

-- a path walked here when the UI tree has no T:Resolve: names and fields from a global one, "[n]" for the n-th child
-- frame (how Tree.lua writes a path past a frame with neither)
local function Walk(path)
	local obj
	for part in path:gmatch("[^%.]+") do
		local name, rest = part:match("^([^%[]*)(.*)$")
		if name ~= "" then
			if obj == nil then obj = _G[name] elseif type(obj) == "table" then obj = obj[name] else obj = nil end
		end
		for n in rest:gmatch("%[(%d+)%]") do
			obj = IsFrame(obj) and obj.GetChildren and select(tonumber(n), obj:GetChildren()) or nil
		end
		if obj == nil then break end
	end
	return obj
end

-- a frame by a node of the UI tree ("ui:<id>", a `ref` of guide.tree or guide.find: how an unnamed frame, such as a
-- line of a list, is pointed at), its path or its global name; or nil and why. The tree's own T:Resolve reads its paths
-- first (it is the one that writes them); the walk here stands in while it is not there
local function Target(path)
	local tree = Kit.UITree
	local id = path:match("^ui:(%d+)$")
	local obj
	if id then
		obj = tree and tree:Frame(id)
		if not obj then return nil, ("no node %s now (read guide.tree or guide.find again)"):format(path) end
	else
		if tree and tree.Resolve then obj = tree:Resolve(path) end
		if not IsFrame(obj) then obj = Walk(path) end
		if not IsFrame(obj) then
			return nil, ("no frame %s (a ui:<id> ref, a path, or a global name)"):format(path)
		end
	end
	if obj.IsForbidden and obj:IsForbidden() then return nil, ("%s is forbidden to addons"):format(path) end
	return obj
end

------------------------------------------------------------------------------------------------------------------------
-- where things are, in pixels of the game window from its top left (as snap and the UI tree give them)

-- the window's size in pixels, and how many pixels one unit of UIParent is (the other way round of Tree.lua's RectOf):
-- the guide's frames are UIParent's children, so their offsets are in those units
local function Screen()
	local w, h = GetPhysicalScreenSize()
	return w, h, UIParent:GetEffectiveScale() * h / 768
end

-- a frame's place in pixels: x, y, w, h; nil when it has none, nil and true when it is secret (a frame anchored to a
-- secret one): the UI tree's T.Rect, which a texture or a frame half set up may fail
local function Pixels(f)
	local tree = Kit.UITree
	if not (tree and tree.Rect) then return end
	local ok, x, y, w, h, secret = pcall(tree.Rect, f)
	if not ok then return end
	if secret then return nil, nil, nil, nil, true end
	return x, y, w, h
end

-- whether a place has any of it on the screen
local function OnScreen(x, y, w, h)
	local sw, sh = Screen()
	return x + w > 0 and y + h > 0 and x < sw and y < sh
end

-- a box (bw x bh pixels) moved onto the screen, at its edge when it is bigger than the screen: its top left, and
-- whether it moved
local function Fit(x, y, bw, bh)
	local sw, sh = Screen()
	local fx, fy = max(0, min(x, sw - bw)), max(0, min(y, sh - bh))
	return fx, fy, math.abs(fx - x) > 0.5 or math.abs(fy - y) > 0.5
end

-- where a box (bw x bh pixels) goes by an area (x, y, w, h pixels), `gap` pixels from it: centered under it; above it
-- when it does not fit under (by the action bars), or on the side with more room when it fits on neither; then moved in
-- from the screen's edges (a button by the left edge: its text centered under it would start off the screen, as seen in
-- the game). Its top left, and whether it is anywhere but centered under the area (clamped)
local function Place(x, y, w, h, bw, bh, gap)
	local _, sh = Screen()
	local bx, by = x + (w - bw) / 2, y + h + gap
	local flipped = false
	if by + bh > sh then
		local above = y - gap - bh
		if above >= 0 or y > sh - (y + h) then by, flipped = above, true end
	end
	local fx, fy, moved = Fit(bx, by, bw, bh)
	return fx, fy, flipped or moved
end

------------------------------------------------------------------------------------------------------------------------
-- highlights

-- the glow breathes (its soft bands much more than its edge), so that the eye goes to it
local function Pulse(self)
	local p = 0.5 + 0.5 * math.sin(GetTime() * 6)
	for _, t in ipairs(self.edges) do t:SetAlpha(0.85 + 0.15 * p) end
	for _, t in ipairs(self.glows) do t:SetAlpha(0.35 + 0.65 * p) end
	if self.ends and GetTime() > self.ends then self:Hide() end
end

-- four bands round a frame: their outer side `out` units outside its edge (less than 0: inside), `size` thick; the
-- sides leave the corners to the top and bottom, so that a see-through band is not twice as strong there
local function Ring(m, out, size, color, alpha, into)
	for _, e in ipairs({ { "TOPLEFT", "TOPRIGHT", -out, out, out, out, true },
		{ "BOTTOMLEFT", "BOTTOMRIGHT", -out, -out, out, -out, true },
		{ "TOPLEFT", "BOTTOMLEFT", -out, out - size, -out, -out + size, false },
		{ "TOPRIGHT", "BOTTOMRIGHT", out, out - size, out, -out + size, false } }) do
		local t = m:CreateTexture(nil, "OVERLAY")
		t:SetPoint(e[1], m, e[1], e[3], e[4])
		t:SetPoint(e[2], m, e[2], e[5], e[6])
		if e[7] then t:SetHeight(size) else t:SetWidth(size) end
		S.Fill(t, color, alpha)
		into[#into + 1] = t
	end
end

local function Mark()
	for _, m in ipairs(marks) do
		if not m:IsShown() then return m end
	end
	local m = CreateFrame("Frame", nil, UIParent)
	m:SetFrameStrata(STRATA)
	m:SetFrameLevel(LEVEL)
	m.edges, m.glows, m.lines = {}, {}, {}
	Ring(m, GLOW * 2, GLOW, BRIGHT, 0.25, m.glows)        -- soft outside: seen against the dark of the world
	Ring(m, GLOW, GLOW, BRIGHT, 0.5, m.glows)
	Ring(m, 0, EDGE, BRIGHT, 1, m.edges)                  -- the edge itself
	Ring(m, -EDGE, 1, DARK, nil, m.lines)                 -- dark inside it: seen against the bars' gold art
	m.box = CreateFrame("Frame", nil, m)
	m.box:SetClampedToScreen(true)                        -- the client's own check, after ours (Place)
	m.box.bg = m.box:CreateTexture(nil, "BACKGROUND")
	m.box.bg:SetAllPoints()
	S.Fill(m.box.bg, C.panel, 0.92)
	m.text = S.Text(m.box, C.fg)
	m.text:SetPoint("CENTER")
	S.Hyperlinks(m.box, false)
	m:SetScript("OnUpdate", Pulse)
	if Kit.UITree then Kit.UITree:Skip(m) end            -- the guide's own frames are no part of the UI it reads
	marks[#marks + 1] = m
	return m
end

-- a highlight's label drawn (again: an item loaded meanwhile): its size follows its text, its place its size: by the
-- glow (m.area, pixels), on the screen (m.clamped: moved to be); under it as the client keeps it on the screen when the
-- glow's place is not known
local function Label(m)
	m.text:SetWidth(0)                                    -- its own width first, then at most 304 and wrapped
	local links = Put(m.text, m.raw)
	local w = min(304, m.text:GetStringWidth())
	m.text:SetWidth(max(1, w))
	m.box:SetSize(w + 16, m.text:GetStringHeight() + 10)
	S.Hyperlinks(m.box, links > 0)
	m.box:ClearAllPoints()
	m.clamped = nil
	if not m.area then
		m.box:SetPoint("TOP", m, "BOTTOM", 0, -GAP)
		return
	end
	local _, _, u = Screen()
	local x, y, w2, h = unpack(m.area)
	local bx, by, clamped = Place(x, y, w2, h, m.box:GetWidth() * u, m.box:GetHeight() * u, GAP * u)
	m.box:SetPoint("TOPLEFT", m, "TOPLEFT", (bx - x) / u, (y - by) / u)
	m.clamped = clamped
end

-- a highlight round a frame (it follows the frame) or a place in pixels (x, y, w, h); what it answers of where it is:
-- { rect?, onscreen?, clamped?, secret? }
local function Highlight(target, rect, text, seconds)
	local m = Mark()
	local _, _, u = Screen()
	local x, y, w, h, secret
	m:ClearAllPoints()
	if target then
		m:SetPoint("TOPLEFT", target, "TOPLEFT", -PAD, PAD)
		m:SetPoint("BOTTOMRIGHT", target, "BOTTOMRIGHT", PAD, -PAD)
		x, y, w, h, secret = Pixels(target)
	else
		x, y, w, h = rect[1], rect[2], rect[3], rect[4]
		m:SetPoint("TOPLEFT", UIParent, "TOPLEFT", x / u - PAD, PAD - y / u)
		m:SetSize(w / u + 2 * PAD, h / u + 2 * PAD)
	end
	local p = PAD * u
	m.area = x and { x - p, y - p, w + 2 * p, h + 2 * p } or nil
	m.raw = text
	Label(m)
	local said = text ~= nil and text ~= ""
	m.box:SetShown(said)
	m.ends = seconds and GetTime() + seconds or nil
	m:Show()
	if secret then return { secret = true } end
	if not x then return { onscreen = false } end          -- no place at all: nowhere on the screen
	local a = m.area
	local out = { rect = { Round(a[1]), Round(a[2]), Round(a[3]), Round(a[4]) }, onscreen = OnScreen(x, y, w, h) }
	if said then out.clamped = m.clamped and true or false end
	return out
end

------------------------------------------------------------------------------------------------------------------------
-- the note, and tours on it

local Close, Next

local function Note()
	if note then return note end
	note = CreateFrame("Frame", "WuxianKitGuideNote", UIParent)
	if Kit.UITree then Kit.UITree:Skip(note) end
	note:SetFrameStrata(STRATA)
	note:SetFrameLevel(LEVEL)
	note:SetClampedToScreen(true)
	note:SetSize(320, 90)
	local bg = note:CreateTexture(nil, "BACKGROUND")
	bg:SetAllPoints()
	S.Fill(bg, C.panel, 0.96)
	note.title = S.Text(note, C.gold)
	note.title:SetPoint("TOPLEFT", 12, -10)
	note.title:SetWidth(296)                             -- one line, cut with "..."
	note.title:SetWordWrap(false)
	note.text = S.Text(note, C.fg)
	note.text:SetPoint("TOPLEFT", 12, -32)
	note.text:SetWidth(296)
	S.Hyperlinks(note, false)
	note.ok = S.Button(note, L.OK, false, function() Close() end)
	note.ok:SetPoint("BOTTOMRIGHT", -10, 10)
	note.next = S.Button(note, L.NEXT, true, function() Next() end)
	note.next:SetPoint("RIGHT", note.ok, "LEFT", -8, 0)
	note:SetScript("OnUpdate", function(self)
		if self.ends and GetTime() > self.ends then Close() end
	end)
	note:Hide()
	return note
end

-- the note's title and text drawn (again: an item loaded meanwhile)
local function Texts(n)
	local links = Put(n.title, n.raw.title or L.TITLE) + Put(n.text, n.raw.text)
	n:SetHeight(math.max(90, n.text:GetStringHeight() + 72))
	S.Hyperlinks(n, links > 0)
end

-- the note, under its frame (above it, moved in, as a highlight's text: Place) or mid-screen; where it went:
-- { rect?, clamped? } (nothing when its frame's place is not known: under it, the client keeps it on the screen)
local function Show(text, target, title, seconds, stepping)
	local n = Note()
	n.raw = { title = title, text = text }
	Texts(n)
	n:ClearAllPoints()
	local sw, sh, u = Screen()
	local nw, nh = n:GetWidth() * u, n:GetHeight() * u
	local where = {}
	if not target then
		local x, y, clamped = Fit((sw - nw) / 2, (sh - nh) / 2 - 140 * u, nw, nh)
		n:SetPoint("TOPLEFT", UIParent, "TOPLEFT", x / u, -y / u)
		where = { rect = { Round(x), Round(y), Round(nw), Round(nh) }, clamped = clamped }
	else
		local tx, ty, tw, th = Pixels(target)
		if tx then
			local x, y, clamped = Place(tx, ty, tw, th, nw, nh, NOTE_GAP * u)
			n:SetPoint("TOPLEFT", target, "TOPLEFT", (x - tx) / u, (ty - y) / u)
			where = { rect = { Round(x), Round(y), Round(nw), Round(nh) }, clamped = clamped }
		else
			n:SetPoint("TOP", target, "BOTTOM", 0, -NOTE_GAP)
		end
	end
	n.ok.label:SetText(L.OK)                         -- in the language in force (it may have changed)
	n.next.label:SetText(L.NEXT)
	n.next:SetShown(stepping and true or false)
	n.ok:SetShown(true)
	n.ends = seconds and GetTime() + seconds or nil
	n:Show()
	return where
end

local function Step()
	local s = tour.steps[tour.at]
	for _, m in ipairs(marks) do m:Hide() end
	local target = s.frame and Target(s.frame) or nil
	if target then Highlight(target, nil, nil, nil) end
	local last = tour.at == #tour.steps
	Show(s.text, target, ("%s · %s"):format(tour.title or L.TITLE, L.STEP:format(tour.at, #tour.steps)), nil, true)
	note.next.label:SetText(last and L.DONE or L.NEXT)
	guide:Emit("tour", { step = tour.at, of = #tour.steps, state = "shown" })
end

function Next()
	if not tour then return Close() end
	if tour.at < #tour.steps then
		tour.at = tour.at + 1
		return Step()
	end
	guide:Emit("tour", { step = tour.at, of = #tour.steps, state = "done" })
	tour = nil
	Clear()
end

function Close()
	if tour then guide:Emit("tour", { step = tour.at, of = #tour.steps, state = "closed" }) end
	tour = nil
	if note then note:Hide() end
	for _, m in ipairs(marks) do m:Hide() end
end

-- a tour going on ends as closed: another note or tour takes its place, or the guide goes off
local function Drop()
	if tour then guide:Emit("tour", { step = tour.at, of = #tour.steps, state = "closed" }) end
	tour = nil
end

function Clear()
	Drop()
	if note then note:Hide() end
	for _, m in ipairs(marks) do m:Hide() end
end

-- an item's data came: what shows draws its texts again, so that an item token becomes its link (not for an item the
-- client does not know: drawing again would ask for it again, and again)
guide:On("GET_ITEM_INFO_RECEIVED", function(_, _, _, success)
	if success == false then return end
	if note and note:IsShown() and note.raw then Texts(note) end
	for _, m in ipairs(marks) do
		if m:IsShown() and m.raw then Label(m) end
	end
end)

------------------------------------------------------------------------------------------------------------------------
-- what it can do

-- the pin goes with the guide only while it is the one the guide put; whether it went
local function Unpin()
	local p = pinned and C_Map.GetUserWaypoint and C_Map.GetUserWaypoint()
	local gone = false
	if p and p.uiMapID == pinned.map and p.position and math.abs(p.position.x - pinned.x) < 1e-4
		and math.abs(p.position.y - pinned.y) < 1e-4 then
		C_Map.ClearUserWaypoint()
		gone = true
	end
	pinned = nil
	return gone
end

-- a rect argument: [x, y, w, h] in pixels, w and h above 0; or nil and why
local function Area(r)
	local x, y, w, h = r[1], r[2], r[3], r[4]
	for i = 1, 4 do                                       -- not ipairs: it stops at a missing one
		if type(r[i]) ~= "number" then return nil, "rect is [x, y, w, h] in pixels of the game window" end
	end
	if w <= 0 or h <= 0 then return nil, "rect: w and h above 0" end
	return { x, y, w, h }
end

guide:Event("tour", { doc = "a tour's progress: a step shown, the tour done or closed",
	data = { step = "number", of = "number", state = "string" } })

guide:Point("highlight", { title = L"HIGHLIGHT",
	args = { frame = "string?", rect = "table?", text = "string?", seconds = "number?" },
	doc = "a glowing frame for seconds (1 to 600, 30), with text by it, round a frame (a ui:<id> ref of guide.tree or "
		.. "guide.find, a path, or a global name: CharacterMicroButton, PlayerFrame.healthbar) or a rect [x, y, w, h] "
		.. "(pixels of the game window, top-left origin, as snap): one of the two. Answers {frame?, shown, rect?, onscreen, "
		.. "clamped?}: rect is the glow in pixels (none: the frame has no place yet); shown = false, the frame is hidden (ask the player to open its window "
		.. "first); onscreen = false, none of it is on the screen; clamped, its text was moved to stay on the screen; "
		.. "secret = true, its place is secret. Text takes {kind:<id>:<name>} links as guide.note",
	run = function(_, a)
		if (a.frame == nil) == (a.rect == nil) then error("give frame or rect, one of the two", 0) end
		local target, area, why
		if a.frame then
			target, why = Target(a.frame)
		else
			area, why = Area(a.rect)
		end
		if why then error(why, 0) end
		local out = Highlight(target, area, Clean(a.text), Seconds(a.seconds))
		out.frame = a.frame
		out.shown = (not target or target:IsVisible()) and true or false
		return out
	end })

guide:Point("note", { title = L"NOTE", args = { text = "string", frame = "string?", title = "string?", seconds = "number?" },
	doc = "a note for the player, by a frame (as for guide.highlight: under it, or above it when it does not fit) or "
		.. "mid-screen, with a title; for seconds (1 to 600, 30) or until they click it away; text is not empty; text and title take "
		.. "{kind:<id>:<name>} links (item, spell, recipe, achievement, currency, quest) as chat.send: the player can "
		.. "hover them. Answers {shown, rect?, clamped?}: shown = false, its frame is hidden; rect is the note in pixels; "
		.. "clamped, it was moved to stay on the screen",
	run = function(_, a)
		local target
		if a.frame then
			local why
			target, why = Target(a.frame)
			if not target then error(why, 0) end
		end
		local text = Clean(a.text)
		if not text or text == "" then error("text is empty: say something", 0) end
		Drop()
		local out = Show(text, target, Clean(a.title), Seconds(a.seconds), false)
		out.shown = (not target or target:IsVisible()) and true or false
		return out
	end })

guide:Point("waypoint", { title = L"WAYPOINT", args = { x = "number", y = "number", map = "number?" },
	doc = "sets the player's map pin, with its arrow, at x, y (0-100, as sense.position gives them) on map `map` (a map "
		.. "id; default the player's); it replaces a pin the player had set. Answers {map, x, y}; a map that is "
		.. "none, or takes no pin: an error",
	run = function(_, a)
		local map = a.map or C_Map.GetBestMapForUnit("player")
		if not map then error("no map here", 0) end
		if a.x < 0 or a.x > 100 or a.y < 0 or a.y > 100 then error("x and y are 0 to 100", 0) end
		if C_Map.GetMapInfo and not C_Map.GetMapInfo(map) then error(("no map %d"):format(map), 0) end
		if C_Map.CanSetUserWaypointOnMap and not C_Map.CanSetUserWaypointOnMap(map) then
			error(("map %d takes no pin"):format(map), 0)
		end
		C_Map.SetUserWaypoint(UiMapPoint.CreateFromCoordinates(map, a.x / 100, a.y / 100))
		pinned = { map = map, x = a.x / 100, y = a.y / 100 }
		if C_SuperTrack and C_SuperTrack.SetSuperTrackedUserWaypoint then C_SuperTrack.SetSuperTrackedUserWaypoint(true) end
		return { map = map, x = a.x, y = a.y }
	end })

guide:Point("tour", { title = L"TOUR", args = { steps = "table", title = "string?" },
	doc = "notes one after another, steps [{text, frame?}] (a frame is highlighted for its step), up to 20; the player "
		.. "clicks Next; the event guide.tour {step, of, state: shown, done, closed} says where it is; texts take "
		.. "{kind:<id>:<name>} links as guide.note. Answers {steps} (how many), the first shown",
	run = function(_, a)
		if #a.steps == 0 or #a.steps > 20 then error("steps: 1 to 20 of {text, frame?}", 0) end
		local steps = {}
		for i, s in ipairs(a.steps) do
			if type(s) ~= "table" or type(s.text) ~= "string" then error(("step %d is {text, frame?}"):format(i), 0) end
			if (Clean(s.text) or "") == "" then error(("step %d: its text is empty"):format(i), 0) end
			if s.frame ~= nil then
				local _, why = Target(tostring(s.frame))
				if why then error(("step %d: %s"):format(i, why), 0) end
			end
			steps[i] = { text = Clean(s.text), frame = s.frame and tostring(s.frame) or nil }
		end
		Clear()
		tour = { steps = steps, at = 1, title = Clean(a.title) }
		Step()
		return { steps = #steps }
	end })

guide:Point("clear", { title = L"CLEAR",
	doc = "put away what the guide shows (a tour ends as closed), and its map pin while that is still the one it put; "
		.. "answers {highlights, notes, tour, pin}: how many highlights and notes went, whether a tour and the pin did",
	run = function()
		local out = { highlights = 0, notes = note and note:IsShown() and 1 or 0, tour = tour ~= nil }
		for _, m in ipairs(marks) do
			if m:IsShown() then out.highlights = out.highlights + 1 end
		end
		Close()
		out.pin = Unpin()
		return out
	end })

guide:Status(function()
	if tour then return L.TOURING:format(tour.title and Kit:Unlink(tour.title) or L.TITLE, tour.at, #tour.steps) end
end)
