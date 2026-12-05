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
-- The last to go (off) ends that 5 seconds later (LINGER), unless someone wants ui again by then: waits that follow
-- each other and a machine that goes from state to state do not make it stop and start (each start reads the whole
-- of the guide's state). Unwanted and stopped, nothing is heard and the guide is as without this file. The cells are
-- stale then (cell:Stale): one that is read reads the guide's state into the whole branch first (by "read"; the
-- windows' choices too, as guide.state does; once per frame and number of the guide's stream), and all are stale
-- again. So at rest S:Get of a cell and S:Snapshot of ui or of ui.window are right, also of a cell that was never
-- there (a window first opened at rest, read by its own path): the tree tells the provider of a cell a reader made
-- (the spec's read), and at rest that one is stale as the others.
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
-- tree's, and the guide keeps its own), and compared with what the cell has before it is copied (cell:Has): what did
-- not change is neither copied nor written.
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
-- (false: left out); open: name -> true for the windows the branch has open; count: the last order given; map: the
-- cells of the window record being heard (used again for each); lingering, left: below
local F = { fresh = guide.active and true or false, wins = {}, open = {}, count = 0, cell = {}, map = {} }
local p, spec                                         -- (p: from the first of the spec's on, or from Provide's answer)
local IsSecret = issecretvalue or function() return false end
local LINGER = 5                                      -- seconds the feed goes on after the last who wanted ui left

-- this run's spec is no longer the provider's (the file ran again, or the branch was taken back): it does nothing more
local function Dead() return p == nil or not p:Is(spec) end

-- (a secret value is handed on as it is: the tree keeps { secret = true } for it; judged before anything else is
-- asked of the value)
local function Copy(v, depth)
	if IsSecret(v) then return v end
	local tv = type(v)
	if tv == "string" or tv == "number" or tv == "boolean" then return v end
	if tv ~= "table" then return nil end
	depth = depth or 8
	if depth <= 0 then return nil end
	local t = {}
	for k, x in pairs(v) do t[k] = Copy(x, depth - 1) end
	return t
end

-- v when it is of type t (or a secret value), else nil
local function Typed(v, t)
	if IsSecret(v) or type(v) == t then return v end
	return nil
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

-- into map: v (a string, a number, a boolean; nil: none) for the cell at sub, unless the cell has it
local function Put(map, sub, v)
	if IsSecret(v) then
		map[sub] = v
	elseif p:Cell(sub):Peek() ~= v then
		if v == nil then map[sub] = p.NONE else map[sub] = v end
	end
end

-- into map: what of window w's cells is not as the guide's entry e has it (nil: closed, none of them). A field of its
-- choice is compared with what the cell has before it is copied: an auction house's list of results that did not
-- change makes no copy and no write
local function Entry(map, w, e)
	local tab, interaction, area, esc, st
	if e then
		tab, interaction, area = Typed(e.tab, "number"), Typed(e.interaction, "string"), Typed(e.area, "string")
		esc = e.esc
		if not IsSecret(esc) then esc = esc and true or false end
		st = e.state
		if IsSecret(st) or type(st) ~= "table" then st = nil end
	end
	Put(map, w.open, e and true or nil)
	Put(map, w.order, e and w.n or nil)
	Put(map, w.tab, tab)
	Put(map, w.interaction, interaction)
	Put(map, w.area, area)
	Put(map, w.esc, esc)
	for k in pairs(w.had) do
		local v
		if st then v = st[k] end
		if not IsSecret(v) and v == nil then
			map[w.field[k]] = p.NONE
			w.had[k] = nil
		end
	end
	if not st then return end
	for k, v in pairs(st) do
		local sub = Field(w, k)
		if sub then
			if IsSecret(v) then
				map[sub], w.had[k] = v, true
			elseif p:Cell(sub):Has(v) then
				w.had[k] = true
			else
				v = Copy(v)
				if v ~= nil then map[sub], w.had[k] = v, true end
			end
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
		local v, cell = st[slot], p:Cell(slot)          -- (not F.cell: a seed may come before Provide has answered)
		if not IsSecret(v) and type(v) == "table" then
			if not cell:Has(v) then map[slot] = Copy(v) end
		elseif cell:Peek() ~= nil then
			map[slot] = NONE
		end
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
	if Dead() then return F.Stop() end                -- (provided again while it lingered: the new run feeds)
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
		local map = F.map                                   -- (one table for every record: the tree keeps none of it)
		for k in pairs(map) do map[k] = nil end
		Entry(map, w, e)
		if next(map) ~= nil then p:Patch(map, item.by) end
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
	if cell:Type() ~= "note" then cell:Stale(F.Asked, "read") end
end

function F.Rest()
	if Resting() then p:Each(Mark) end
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
	return cell:Peek()
end

function F.Start()
	if F.token or not guide.active or Dead() then return end
	-- seeded, unless a read read all of it in this very frame (a wait reads its cells, then subscribes), or the guide
	-- just went on (seeded a frame later: Later)
	if F.fresh and not (F.readAt == GetTime() and F.readSeq == T.seq) then F.Sync("seed") end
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

-- the last who wanted anything under ui is gone: the feed goes on for LINGER seconds, and stops then if nobody came
-- back. One who does within them (a wait after a wait, a machine from state to state) finds the branch fed: nothing
-- is read anew, the guide's stream is not left and taken again
function F.Linger()
	F.left = GetTime()
	if F.lingering or not F.token then return end
	F.lingering = true
	C_Timer.After(LINGER, F.Lingered)
end

function F.Lingered()
	F.lingering = nil
	if not F.token then return end
	if Dead() or not guide.active then return F.Stop() end
	if p:Wanted() then return end
	local more = LINGER - (GetTime() - F.left)
	if more > 0.01 then                                 -- (wanted and left again meanwhile: from that moment)
		F.lingering = true
		C_Timer.After(more, F.Lingered)
		return
	end
	F.Stop()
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
	on = function(_, _, _, provider)
		p = provider                                      -- (wanted already when it is provided: Provide has not answered yet)
		F.Start()
	end,
	off = function(_, _, _, _, why)
		-- the branch itself goes (the guide turned off, the provider replaced by a hot reload or taken back): at once;
		-- or the last who wanted anything is gone: a little later
		if why ~= "unwanted" then F.Stop() elseif not p:Wanted() then F.Linger() end
	end,
	read = function(_, cell)                              -- a reader made a cell: at rest it is read as the others are
		if Resting() then Mark(cell) end
	end,
}
p = guide:Provide("ui", spec)
for _, slot in ipairs(STATE) do F.cell[slot] = p:Cell(slot) end
for _, slot in ipairs(NOTES) do F.cell[slot] = p:Cell(slot) end
if guide.active then F.Rest() end                     -- (wanted: its on has started it; else at rest)

Kit:On("kit.extension", function(_, d)
	if Dead() or type(d) ~= "table" or d.id ~= "guide" then return end
	if d.on then
		Later()
	else
		F.fresh = false
		F.Stop()                                          -- (off while it lingered: nobody wanted ui, so no off told it)
	end
end)

-- after State.lua's handler (registered before this one), which read the slots: at once, and once more a frame later
guide:On("PLAYER_ENTERING_WORLD", function()
	if Dead() or not (F.token and F.fresh) then return end
	F.Sync("seed")
	Later()
end)
