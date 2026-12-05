-- 界面指引喂状态树 (part of 界面指引; a bridge, for the time being): the guide's state slots (State.lua) and what happens
-- once (Changes.lua), fed into the core's state tree (Core/State/Tree.lua) as the branch `ui`, so that conditions,
-- waits and machines can be written on the UI before the guide itself is rebuilt on the tree. None of the guide's own
-- files knows of it: it hears T:On as an app's source does, and reads T:State(). The cells and their values are the
-- ones the rebuilt guide will write (work/behavior/state.md 4.2); this file goes then.
--
--   slot          cells (a slot or a field with no value: no cell value; the guide's false is the tree's absence)
--   soft          ui.soft            { name?, kind, id?, cursor?, ready?, secret? }
--   interaction   ui.interaction     { type, code, unit = { guid?, name?, kind?, id?, secret? } }
--   menu          ui.menu            { open = true }
--   popup         ui.popup           { which?, text?, secret? }
--   cursor        ui.cursor          { type, id?, secret? }
--   focus         ui.focus           { path }
--   hover         ui.hover           { path, ref, window? } or { world = true, unit }; only while the guide watches the UI
--   tooltip       ui.tooltip         { owner?, kind?, id?, unit?, lines, rect?, secret? }
--   windows       per window open, by its frame's name:
--                 ui.window.<name>.open          true
--                 ui.window.<name>.order         a number that grows with each opening: the lower opened first (the
--                                                guide's list is the open windows by it); only compared, never counted
--                 ui.window.<name>.tab           the tab selected (a number), where the game says
--                 ui.window.<name>.interaction   the interaction it belongs to ("Merchant")
--                 ui.window.<name>.area          its UI panel area ("left")
--                 ui.window.<name>.esc           whether Escape closes it
--                 ui.window.<name>.state.<field> its own choice (its T:Panel), one cell per top-level field, the field's
--                                                value as it is: the auction house's search, filters, category, results,
--                                                auctions, buy, sell ...; the mailbox's inbox, open, take ...; the
--                                                merchant's buyback, deal
--   message       ui.message         a note { level, text?, code?, secret?, itemID?, count? }
--   input         ui.input           a note { button?, path?, x?, y? }
--   nodes         ui.nodes           a note { window, added, removed, changed }
--   wait          ui.wait            a note { id, ok, timeout?, item? } (item: the guide's item that ended it, without
--                                    its from)
--
-- A record of the guide becomes records of the tree with the guide's `by` (an event's name, a hook's); a note of the
-- guide has none. `cause` is not used: it is a seq of the tree, and the guide's numbers are its own. A window's record
-- (opened, closed, its tab or its choice changed) is one p:Patch of that window's cells: one batch, of the cells that
-- differ; closed, all its cells go in one batch.
--
-- Fed only while wanted. The first to want anything under ui (the provider's on) makes this file read the guide's
-- state into the cells (one batch, by "seed": what the cells did not have is recorded then, yet nothing moved just
-- now) and hear the guide's stream (T:On, not passive: the guide records while ui is wanted, as it does for an app).
-- The last to go (off) ends that. Unwanted, nothing is heard and the guide is as without this file. The cells are
-- stale then (cell:Stale): one that is read reads the guide's state into the whole branch first (by "read"; the
-- windows' choices too, as guide.state does; once per frame and number of the guide's stream), and all are stale
-- again. So at rest S:Get of a state cell and S:Snapshot of ui or of ui.window are right. A window's cell is right
-- when the cell is there: of a window this file has written before, or the open of one the guide's panels or T:Window
-- name. One that is not there yet (a window first opened at rest), read by its own path, has no value: the tree makes
-- a cell on reading it and asks its provider nothing. Who must be sure wants the path first (S:Hold, a wait, a
-- condition do).
--
-- The guide's slots are read anew without a record at PLAYER_ENTERING_WORLD and when the guide is turned on again:
-- the branch is seeded again then (at once after a loading screen; a frame after the guide went on, once its own
-- handler has read the slots: until then the branch stays as the core left it when the guide went off, empty). While
-- the guide is off the core keeps the branch empty and takes no write. A hot reload (this file run again) provides ui
-- again: the core empties the branch and the new run seeds it; the run before does nothing more (its spec is no
-- longer the provider's).
--
-- A window whose frame name is no path segment ([A-Za-z0-9_]+) or too long for a path is left out, and so is such a
-- field of a window's choice. Every table is copied before the tree gets it (a table handed to the tree is the
-- tree's, and the guide keeps its own).
local Kit = WuxianKit
local T = Kit.UITree
local guide = Kit:Extension("guide")
if type(guide.Provide) ~= "function" then return end      -- (a core without the state tree)

local L = Kit:Words {
	zhCN = { UI = "界面" },
	enUS = { UI = "UI" },
}

local STATE = { "soft", "interaction", "menu", "popup", "cursor", "focus", "hover", "tooltip" }
local NOTES = { "message", "input", "nodes", "wait" }
local IS_STATE, IS_NOTE = {}, {}
for _, s in ipairs(STATE) do IS_STATE[s] = true end
for _, s in ipairs(NOTES) do IS_NOTE[s] = true end
local SEGMENT = "^[A-Za-z0-9_]+$"
local NOT_DATA = { seq = true, t = true, slot = true, by = true }   -- of a guide's note: the record's own, not its data

-- F: the feed. token: T:On's while it hears the guide (changes: the stream it is of); fresh: the guide's slots can be
-- read (not from the guide going on until its own handler has read them); wins: frame name -> its cells' sub-paths
-- (false: left out); open: name -> true for the windows the branch has open; count: the last order given
local F = { fresh = guide.active and true or false, wins = {}, open = {}, count = 0, cell = {}, read = {} }
local p, spec

-- this run's spec is no longer the provider's (the file ran again, or the branch was taken back): it does nothing more
local function Dead() return p == nil or p.gone or p.spec ~= spec end

local function Copy(v, depth)
	local tv = type(v)
	if tv == "string" or tv == "number" or tv == "boolean" then return v end
	if tv ~= "table" then return nil end
	depth = depth or 8
	if depth <= 0 then return nil end
	local t = {}
	for k, x in pairs(v) do t[k] = Copy(x, depth - 1) end
	return t
end

-- a window's cells by its frame's name, made once: { open, order, tab, interaction, area, esc (sub-paths), base (of
-- its state's fields), field (name -> sub-path, false: left out), had (the fields the branch has), n (its order) }
local function Win(name)
	local w = F.wins[name]
	if w ~= nil then return w end
	w = false
	if type(name) == "string" and name:find(SEGMENT) then
		local base = "window." .. name .. "."
		if pcall(p.Cell, p, base .. "interaction") then          -- (the longest of them: too long a path is an error)
			w = { open = base .. "open", order = base .. "order", tab = base .. "tab", interaction = base .. "interaction",
				area = base .. "area", esc = base .. "esc", base = base .. "state.", field = {}, had = {} }
		end
	end
	F.wins[name] = w
	return w
end

local function Field(w, k)
	local sub = w.field[k]
	if sub == nil then
		sub = false
		if type(k) == "string" and k:find(SEGMENT) and pcall(p.Cell, p, w.base .. k) then sub = w.base .. k end
		w.field[k] = sub
	end
	return sub
end

-- into map: the cells of window w as the guide's entry e has them (nil: closed, none of them)
local function Entry(map, w, e)
	local NONE = p.NONE
	map[w.open] = e and true or NONE
	map[w.order] = e and w.n or NONE
	map[w.tab] = e and type(e.tab) == "number" and e.tab or NONE
	map[w.interaction] = e and type(e.interaction) == "string" and e.interaction or NONE
	map[w.area] = e and type(e.area) == "string" and e.area or NONE
	if e then map[w.esc] = e.esc and true or false else map[w.esc] = NONE end
	local st = e and type(e.state) == "table" and e.state or nil
	for k in pairs(w.had) do
		if not st or st[k] == nil then
			map[w.field[k]] = NONE
			w.had[k] = nil
		end
	end
	for k, v in pairs(st or {}) do
		local sub = Field(w, k)
		if sub then v = Copy(v) else v = nil end
		if v ~= nil then
			map[sub] = v
			w.had[k] = true
		end
	end
end

-- a window opens in the branch: the next order
local function Opens(name, w)
	F.count = F.count + 1
	w.n = F.count
	F.open[name] = true
end

-- the guide's state read into the whole branch, as one batch (F.Sync: an error in it is told, and stops nothing else)
local function Sync(by)
	if T.Choices then T.Choices("guide.state", true) end      -- (the windows' choices have no event: read, as guide.state does)
	local st = T:State()
	local map, NONE = {}, p.NONE
	for _, slot in ipairs(STATE) do
		local v = st[slot]
		map[slot] = type(v) == "table" and Copy(v) or NONE
	end
	local seen, last = {}, 0
	for _, e in ipairs(st.windows or {}) do
		local w = Win(e.name)
		if w then
			seen[e.name] = true
			-- the guide's list is the order: one the branch has later than the one before it opened anew meanwhile
			if not F.open[e.name] or w.n <= last then Opens(e.name, w) end
			last = w.n
			Entry(map, w, e)
		end
	end
	for name in pairs(F.open) do
		if not seen[name] then
			F.open[name] = nil
			Entry(map, F.wins[name], nil)
		end
	end
	p:Patch(map, by)
end

function F.Sync(by)
	local ok, err = pcall(Sync, by)
	if not ok then geterrorhandler()(err) end
end

-- an item of the guide's stream
function F.Hear(item)
	local slot = item.slot
	if slot == "windows" then
		local name = item.name
		local w = name and Win(name)
		if not w then return end
		local e = type(item.to) == "table" and item.to or nil
		if not e then
			F.open[name] = nil
		elseif not F.open[name] then
			Opens(name, w)
		end
		local map = {}
		Entry(map, w, e)
		p:Patch(map, item.by)
	elseif IS_STATE[slot] then
		F.cell[slot]:Set(type(item.to) == "table" and Copy(item.to) or nil, item.by)
	elseif IS_NOTE[slot] then
		local data = {}
		for k, v in pairs(item) do
			if not NOT_DATA[k] then data[k] = Copy(v) end
		end
		if type(data.item) == "table" then data.item.from = nil end    -- (a wait's: the to of the item before, twice the size)
		F.cell[slot]:Note(data, item.by)
	end
end

-- at rest: nobody wants ui (not: wanted and the branch itself going), the guide on and its slots read
local function Resting()
	return not (F.token or F.busy or Dead()) and F.fresh and guide.active and not p:Wanted()
end

-- at rest every cell is stale, read from the guide when someone reads it
local function Mark(cell)
	if F.read[cell] then return cell:Stale() end
	F.read[cell] = true
	cell:Stale(function() return F.Asked(cell) end, "read")
end

function F.Rest()
	if not Resting() then return end
	for _, names in ipairs({ T.panels or {}, T.registry or {} }) do    -- the windows known by name: their open at least
		for name in pairs(names) do
			local w = Win(name)
			if w then p:Cell(w.open) end
		end
	end
	for _, cell in pairs(p.cells) do
		if cell.decl.type ~= "note" then Mark(cell) end
	end
end

-- a stale cell is read. At rest: the guide's state into the branch (once per frame and number of the guide's stream:
-- a snapshot reads every cell), and stale again, this cell too: nothing tells this file of the next change
function F.Asked(cell)
	if Resting() then
		local now = GetTime()
		if now ~= F.readAt or T.seq ~= F.readSeq then
			F.busy = true
			F.Sync("read")
			F.busy = nil
			F.readAt, F.readSeq = now, T.seq
			F.Rest()
		else
			cell:Stale()
		end
	end
	return cell.v
end

function F.Start()
	if F.token or not guide.active or Dead() then return end
	if F.fresh then F.Sync("seed") end                -- (else the guide just went on: seeded a frame later, Later)
	F.changes = T.changes
	F.token = T:On("*", F.Hear)
end

function F.Stop()
	if F.token then
		if T.changes == F.changes then T:Off(F.token) end
		F.token, F.changes = nil, nil
	end
	F.Rest()
end

-- the guide's slots were (or are about to be) read anew with no record: the branch follows a frame later
local function Later()
	if F.later then return end
	F.later = true
	C_Timer.After(0, function()
		F.later = nil
		if Dead() or not guide.active then return end
		F.fresh = true
		if F.token then F.Sync("seed") else F.Rest() end
	end)
end

spec = {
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
	on = function() F.Start() end,
	off = function(_, sub)
		-- the last who wanted anything is gone; or this part is still wanted and the branch itself goes (the guide
		-- turned off, the provider replaced by a hot reload or taken back)
		if p.wanted[sub] or not p:Wanted() then F.Stop() end
	end,
}
p = guide:Provide("ui", spec)                         -- (its on, called in here for what is wanted already, finds no p yet)
for _, slot in ipairs(STATE) do F.cell[slot] = p:Cell(slot) end
for _, slot in ipairs(NOTES) do F.cell[slot] = p:Cell(slot) end
if guide.active then
	if p:Wanted() then F.Start() else F.Rest() end
end

Kit:On("kit.extension", function(_, d)
	if Dead() or type(d) ~= "table" or d.id ~= "guide" then return end
	if d.on then Later() else F.fresh = false end
end)

-- after State.lua's handler (registered before this one), which read the slots: at once, and once more a frame later
guide:On("PLAYER_ENTERING_WORLD", function()
	if Dead() or not (F.token and F.fresh) then return end
	F.Sync("seed")
	Later()
end)
