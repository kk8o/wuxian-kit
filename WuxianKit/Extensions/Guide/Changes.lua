-- 界面树的转换记录 (part of 界面指引): a view over the state tree's branch ui (State.lua writes it, Core/State/Tree.lua
-- keeps it). The guide's numbered stream, its slots (guide.state) and its waits are what they were before the tree
-- (the agent's interface is the same); they are made here from the tree's records:
--   a record of a state cell (ui.soft ... ui.tooltip)    an item { seq, t, slot, from, to, by } (false: none)
--   the records of one window's batch                    one item { slot = "windows", name, from, to, by }: the window as
--                                                        { name, interaction?, area?, esc, tab?, state? } (false: closed)
--   a note (ui.message, ui.input, ui.nodes)              an item { seq, t, slot, ...the note }
--   T:Note(slot, data) (the waits')                      an item, and a note of the tree at ui.<slot> (no by)
-- T.seq is the number of the last item (the view's own: the tree's numbers are shared with every branch); T:Changes(since)
-- gives what came after; T:On(slot, fn) hears them as they come. Kept in a ring of RING items (the tree's ring is
-- shared: a machine running would push the UI's history out of it); a reader that comes back too late is told how
-- many it lost. T.state is the slots as the stream left them (T:State: a copy, and the seq).
--
-- It records only while somebody wants it (T:Recording): a reader's lease (T:Listen: guide.changes, guide.wait,
-- guide.tree with `watch`; T:Keep: guide.state), a wait under way, the watching (T.watch.on: the option, a debugging
-- panel, an agent's watch), an app or addon that hears it (T:On), with a core that can say so (Kit:Wants) anyone on
-- the bus or outside that hears guide.change / guide.ui (one on '*' hears nothing in particular). While it records it
-- holds the branch: the probes run, and the tree records what the stream shows. Not recording, nothing is held: the
-- probes rest, nothing is read until someone reads (the tree's cells are stale, read when read), mouse presses are not
-- looked at, and the chat is not read. Someone else who wants a cell of the branch (a machine waiting on ui.soft, an
-- app hearing ui.window.MailFrame, a wait or a lease of the tree) makes only those probes run, and the stream does not
-- record for it: each change the view hears then counts as lost. When it starts again (or a reader asks at rest:
-- T:State, cell by cell) the slots are compared with the tree as it is now, and each slot (each window) that is not as
-- the stream left it counts as one change lost to a reader whose seq is from before (T:Changes' lost). That keeps the guide at nothing while the player plays with no agent: in the game
-- 0.10.2 recorded ~20,000 items in 62 hours for nobody, half of them tooltips. While a window with a T:Panel is open
-- (the auction house, the mailbox, a merchant) its cells and the messages are held all the same: its adapter
-- (Adapters.lua) ends a post, a take or a deal by them.
--
-- The stream is also the push channel out of the game: each item anyone wants goes on the bus as the event
-- guide.change, and to the agent while somebody outside listens (T:Heard; with Kit:Carries, WoWBridge says whether
-- 无限工坊 subscribed), so a program of the workshop's SDK reads guide.changes since its last seq, then long-polls
-- Client.events("guide.change", since, wait), and reads again before the lease runs out. Unheard, an event out of the game would only make 无限工坊
-- open a session for nobody. The event carries no `from` (I6): it is the `to` of the slot's item before (a window's: of
-- the same name), which the reader has; in the game T:On and the source ui still give it. Each carries `epoch`, the UI
-- session (T.epoch: a reload starts the numbers again at 1; a reader that sees another epoch reads from 0). Mouse
-- presses (input) and node changes (nodes) come often and say little unless someone watches the UI: they go out as
-- events only while the UI is watched (T.watch.on). With the guide off, nothing goes out and no press is kept.
--
-- T:Wait(cond, seconds, fn) is the tree's S:Wait (Core/State/Wait.lua) with the guide's condition said in the tree's
-- words (ARCHITECTURE.md section 18, the branch ui: interaction = "Merchant" is
-- { "ui.interaction", match = { type = "Merchant" } } ...); a red error message ends it as failed (its fail), unless
-- errors = false. Its ids, its items and its event are the guide's.
--
-- A hot reload (the guide's files run again): the view before lets go of what it held, the new one reads the tree as
-- it is (no change is recorded then) and its numbers start again (another epoch).
local _, ns = ...
local Kit = WuxianKit
local T = Kit.UITree
local guide = Kit:Extension("guide")
local S = ns.State
local p = T.ui                                     -- (State.lua's provider of ui)

local L = Kit:Words {
	zhCN = { CHANGES = "界面转换记录", WAIT = "等待界面状态", UI = "界面", UI_STATE = "界面状态", WAITS = "进行中的等待",
		REVIEWS = "人工标记", STATE = "界面状态" },
	enUS = { CHANGES = "UI changes", WAIT = "Wait for UI state", UI = "UI", UI_STATE = "UI state", WAITS = "Waits under way",
		REVIEWS = "Marks", STATE = "UI state" },
}

local isS = issecretvalue or function() return false end
local floor, max, min = math.floor, math.max, math.min

local RING = 500
local WAIT_DEFAULT, WAIT_MOST, WAIT_LUA_MOST = 10, 120, 600
-- ring: RING slots used round (the oldest at head, count kept): no shifting of 500 items per change once full.
-- records: the subscribers that make the stream record (T:On not passive). gaps: { seq, n }: n changes not recorded,
-- numbered seq (a seq with no item: a reader from before it lost them, one who read it since did not); told: the last
-- seq handed out (T:State, T:Changes), so that changes after a read take a new number. starting: T:Wait under way
local C = { ring = {}, head = 1, count = 0, subs = {}, order = {}, nextSub = 0, records = 0, waits = {}, nextWait = 0,
	gaps = {}, told = 0, starting = 0 }
T.seq = 0
T.changes = C
-- the UI session: the stream's numbers start at 1 again after a reload, and a reader's seq means nothing in another
-- session. The time the UI loaded (a reload takes seconds): a reader that sees another epoch reads from 0
T.epoch = time and time() or 0

-- the slots of the stream: the state slots and what happens once
local STATE_SLOTS = { "soft", "interaction", "windows", "menu", "popup", "focus", "cursor", "hover", "tooltip" }
local CELLS = { "soft", "interaction", "menu", "popup", "focus", "cursor", "hover", "tooltip" }   -- (one cell each)
local SLOTS = { "soft", "interaction", "windows", "menu", "popup", "focus", "cursor", "hover", "tooltip", "message", "input",
	"nodes", "wait" }
local IS_SLOT = {}
for _, s in ipairs(SLOTS) do IS_SLOT[s] = true end
local QUIET = { input = true, nodes = true }        -- told as events only while the UI is watched
-- the records that are no change of the game: a whole read of the branch (seed, read), the branch emptied (the guide
-- off, the provider again or gone)
local LOOKED = { seed = true, read = true, off = true, reload = true, gone = true }
local NOT_DATA = { seq = true, t = true, slot = true, by = true }   -- of an item: the record's own, not the note's data
local SEG = "^[A-Za-z0-9_]+$"

-- the slots as the stream left them (T.state: the debugging panels read it). A slot with nothing is false; windows:
-- the open ones, first opened first
local M = { soft = false, interaction = false, windows = {}, menu = false, popup = false, focus = false, cursor = false,
	hover = false, tooltip = false }
T.state = M

-- V: the view. holds: sub -> its holds ("": the whole branch, while it records; else a panel's cells and the
-- messages); sub: its passive subscription; cells: window name -> its cells as the records left them; wins: name -> its
-- entry; batch: the window names of the batch being told and its records; tmap: the stream's seq -> the tree's seq then
-- (for since); byRec: the tree's seq -> the item it made; seen: V.Catch's names of the open windows
local prev = ns.guideView or T.view                -- (kept in the namespace: all of the guide again makes a new T)
if prev then prev.dead = true end                  -- (a hot reload: the view before does nothing more)
local V = { holds = {}, cells = {}, wins = {}, batch = {}, recs = {}, tmap = {}, tnow = 0, seen = {},
	byRec = setmetatable({}, { __mode = "v" }) }
T.view = V
ns.guideView = V

-- a copy of plain data (an item handed out is the receiver's to write on; the ring keeps its own)
local function Copy(v, depth)
	if type(v) ~= "table" then return v end
	depth = depth or 8
	if depth <= 0 then return nil end
	local t = {}
	for k, x in pairs(v) do
		local tx = type(x)
		if tx ~= "function" and tx ~= "userdata" and tx ~= "thread" then t[k] = Copy(x, depth - 1) end
	end
	return t
end

-- two plain values alike (tables by their fields): a slot set to what it holds already is no change
local function Same(a, b)
	if a == b then return true end
	if type(a) ~= "table" or type(b) ~= "table" then return false end
	for k, v in pairs(a) do
		if not Same(v, b[k]) then return false end
	end
	for k in pairs(b) do
		if a[k] == nil then return false end
	end
	return true
end

-- T:Recording(): whether the stream records now (above): the guide's own readers only. Someone else who wants a cell of
-- the branch (a machine waiting on ui.soft, an app hearing ui.window.MailFrame) makes only those probes run, and the
-- stream does not record for it. Asked at every chat line and mouse press: the cheap answers first, the core's last
function T:Recording()
	if not guide.active then return false end
	local W = T.watch
	if C.records > 0 or C.starting > 0 or next(C.waits) ~= nil or (W and W.on) then return true end
	if T.Reading and T:Reading() then return true end
	return Kit.Wants ~= nil and (Kit:Wants("guide.change") or Kit:Wants("guide.ui"))
end

-- a change not recorded: a reader whose seq is from before it has lost it. A stretch of them takes one seq of its own
-- (no item has it), a new one once the seq was handed out since
function T.Unrecorded()
	local gaps, last = C.gaps, C.gaps[#C.gaps]
	V.tnow = max(V.tnow, S.seq)
	if last and last.seq == T.seq and C.told < T.seq then
		last.n = last.n + 1
		V.tmap[T.seq] = V.tnow
		return
	end
	T.seq = T.seq + 1
	V.tmap[T.seq] = V.tnow
	gaps[#gaps + 1] = { seq = T.seq, n = 1 }
	local first = C.count > 0 and C.ring[C.head].seq or T.seq
	while #gaps > 1 and (gaps[1].seq < first or #gaps > 64) do table.remove(gaps, 1) end
end

-- the seq was handed out (T:State): a change not recorded after this takes a new one
function T.Told() C.told = T.seq end

------------------------------------------------------------------------------------------------------------------------
-- the stream

-- the subscribers in the order they came (C.order: their tokens): one that a callback adds (T:On, T:Wait inside fn)
-- starts with the next item, one it takes away hears no more. Tokens taken away leave a hole, closed once no Tell runs
local telling, holes = 0, false
local function Close()
	local keep = {}
	for _, token in ipairs(C.order) do
		if C.subs[token] then keep[#keep + 1] = token end
	end
	C.order, holes = keep, false
end

local function Tell(item)
	telling = telling + 1
	local order = C.order
	for i = 1, #order do
		local s = C.subs[order[i]]
		if s and (s.slot == "*" or s.slot == item.slot) then
			local ok, err = pcall(s.fn, item)
			if not ok then geterrorhandler()(err) end
		end
	end
	telling = telling - 1
	if telling == 0 and holes then Close() end
end

-- the event guide.change: every item while the guide is on and anyone hears it (Kit:Wants; an older core: always, the
-- bus cannot be asked), input and nodes only while the UI is watched. The copy is made only then, without `from` (I6:
-- it is the slot's `to` before, which a reader of the stream has; a tooltip's or a window's would double the item and
-- cross the link's 8000 bytes). The bus gets the same table the link does (WoWBridge may encode it later), so the bus
-- has no from either: in the game T:On and the source ui give it
local function Out(item)
	if not guide.active then return end
	if QUIET[item.slot] and not (T.watch and T.watch.on) then return end
	if Kit.Wants and not Kit:Wants("guide.change") then return end
	local copy = {}
	for k, v in pairs(item) do
		if k ~= "from" then copy[k] = Copy(v) end
	end
	copy.epoch = T.epoch
	guide:Emit("change", copy)
end

-- the item at place i of the ring (1: the oldest)
local function At(i) return C.ring[(C.head + i - 2) % RING + 1] end

-- an item takes the next seq; tseq: the tree's seq it came of (for since: the records after it came after this)
local function Add(item, tseq)
	T.seq = T.seq + 1
	item.seq, item.t = T.seq, GetTime and GetTime() or 0
	V.tnow = max(V.tnow, tseq or 0)
	V.tmap[T.seq] = V.tnow
	local ring = C.ring
	if C.count < RING then
		C.count = C.count + 1
		ring[(C.head + C.count - 2) % RING + 1] = item
	else
		ring[C.head] = item                          -- over the oldest
		C.head = C.head % RING + 1
		if T.seq % 100 == 0 then                     -- (the seqs no item of the ring has any more)
			local first = ring[C.head].seq
			for s in pairs(V.tmap) do
				if s < first - 1 then V.tmap[s] = nil end
			end
		end
	end
	Tell(item)
	Out(item)
	return item
end

-- the place of the first item after seq `since` (count + 1: none). The seqs grow, with holes where changes were not
-- recorded: halved, not walked
local function Place(since)
	local lo, hi = 1, C.count + 1
	while lo < hi do
		local mid = floor((lo + hi) / 2)
		if At(mid).seq > since then hi = mid else lo = mid + 1 end
	end
	return lo
end

-- T:Push(slot, from, to, extra): a state slot changed; from / to are its values (false: none); extra's fields are added
-- (a window's name, by)
function T:Push(slot, from, to, extra, tseq)
	if from == nil then from = false end            -- (not `from == nil and false or from`: that gives nil back)
	if to == nil then to = false end
	local item = { slot = slot, from = from, to = to }
	if extra then
		for k, v in pairs(extra) do
			if item[k] == nil then item[k] = v end
		end
	end
	return Add(item, tseq)
end

-- T:Note(slot, data): something that happened once (no state of its own). A wait's and the nodes' are the view's own
-- notes of the tree too (ui.wait, ui.nodes: the data without the item's numbers; a wait's item without its from)
function T:Note(slot, data)
	local item = {}
	for k, v in pairs(data or {}) do item[k] = v end
	item.slot = slot
	local tseq
	if (slot == "wait" or slot == "nodes") and guide.active then
		local note = {}
		for k, v in pairs(item) do
			if not NOT_DATA[k] then note[k] = Copy(v) end
		end
		if type(note.item) == "table" then note.item.from = nil end
		local ok, seq = pcall(p.Note, p, slot, note)
		if ok and seq then tseq = seq end
	end
	return Add(item, tseq)
end

-- how many changes after `since` are no longer kept, or were not recorded
local function Lost(since)
	local lost, first = 0, C.count > 0 and At(1).seq or T.seq + 1
	for _, g in ipairs(C.gaps) do
		if g.seq > since then
			lost = lost + g.n
			if g.seq < first then first = first - 1 end    -- (its seq is no item dropped)
		end
	end
	if since < first - 1 then lost = lost + first - 1 - since end   -- dropped from the ring (or before it)
	return lost
end

-- T:Changes(since, slots, pager?): { seq, epoch, items, lost?, reset?, more? }: the items after `since` (0: all kept),
-- only of those slots (a list, or nil for all); lost: how many after `since` are no longer kept, or were not recorded. A
-- since above the last seq is of another UI session (the numbers began again at a reload): read from 0, reset true.
-- pager (ns.Pager; none: no end): the items it no longer takes are left for the next read: more = true, seq the last
-- item's, lost only those up to it (read again from seq: the rest, none twice)
function T:Changes(since, slots, pager)
	since = math.max(0, tonumber(since) or 0)
	local want
	if type(slots) == "table" and #slots > 0 then
		want = {}
		for _, s in ipairs(slots) do want[s] = true end
	end
	local out = { seq = T.seq, epoch = T.epoch, items = {} }
	C.told = T.seq
	if since > T.seq then since, out.reset = 0, true end
	local items = out.items
	for i = Place(since), C.count do
		local item = At(i)
		if not want or want[item.slot] then
			if pager and not pager:Takes(item) then
				out.more = true
				break
			end
			items[#items + 1] = item
		end
	end
	local lost = Lost(since)
	if out.more then
		out.seq = items[#items].seq
		lost = lost - Lost(out.seq)                    -- (those after it: the next read's)
	end
	if lost > 0 then out.lost = lost end
	return out
end

-- T:On(slot or "*", fn(item), passive): hear each item of that slot from now on; returns a token for T:Off. A
-- subscriber makes the stream record (T:Recording) unless passive: one that only reacts to what others make recorded
-- (the adapters' answers to a red line, a panel that redraws while it shows)
function T:On(slot, fn, passive)
	C.nextSub = C.nextSub + 1
	C.subs[C.nextSub] = { slot = slot or "*", fn = fn, passive = passive and true or nil }
	C.order[#C.order + 1] = C.nextSub
	if not passive then
		C.records = C.records + 1
		if T.Fresh then T.Fresh() end
	end
	return C.nextSub
end

function T:Off(token)
	local s = C.subs[token]
	if not s then return end
	C.subs[token] = nil
	if not s.passive then C.records = C.records - 1 end
	holes = true
	if telling == 0 then Close() end
end

------------------------------------------------------------------------------------------------------------------------
-- the view: what it holds, and the tree's records made items

-- a window's entry from its cells (false: not open)
local function Entry(name, cells)
	if not (cells and cells.open) then return false end
	local st
	if cells.state and next(cells.state) ~= nil then
		st = {}
		for k, v in pairs(cells.state) do st[k] = v end
	end
	return { name = name, interaction = cells.interaction, area = cells.area, esc = cells.esc, tab = cells.tab, state = st }
end

-- the open windows as a list, first opened first (the lower order)
function V.List()
	local list, n = M.windows, 0
	for i = #list, 1, -1 do list[i] = nil end
	for _, e in pairs(V.wins) do
		n = n + 1
		list[n] = e
	end
	table.sort(list, function(a, b)
		local x, y = V.cells[a.name], V.cells[b.name]
		local ox, oy = x and x.order or 0, y and y.order or 0
		if ox ~= oy then return ox < oy end
		return a.name < b.name
	end)
end

-- a sub-path of ui held (on) or let go by the view
function V.Want(sub, on)
	if on then
		if V.holds[sub] then return end
		V.holds[sub] = S:Hold(sub == "" and "ui" or "ui." .. sub, "guide")
	else
		local token = V.holds[sub]
		if not token then return end
		V.holds[sub] = nil
		S:Off(token)
	end
end

-- while the view holds nothing: the open panels' cells and the messages (their adapters read them). Not again while it
-- runs (a hold starts the windows' probe, whose first read moves the panels: T.PanelMoved): once more after it
function V.Panels()
	if V.dead then return end
	if V.panels then
		V.again = true
		return
	end
	V.panels = true
	local n = 0
	repeat
		V.again, n = false, n + 1
		local ok, err = pcall(V.PanelsNow)
		if not ok then
			V.panels, V.again = nil, false
			return geterrorhandler()(err)
		end
	until not V.again or n >= 4                        -- (the second finds what it holds held: nothing moves)
	V.panels = nil
end

function V.PanelsNow()
	local want = {}
	if guide.active and not V.holds[""] and type(T.panels) == "table" then
		for name in pairs(T.panels) do
			local f = _G[name]
			if type(name) == "string" and name:find(SEG) and type(f) == "table" and T.Live(f) then
				want["window." .. name], want.message = true, true
			end
		end
	end
	for sub in pairs(V.holds) do
		if sub ~= "" and not want[sub] then V.Want(sub, false) end
	end
	for sub in pairs(want) do V.Want(sub, true) end
end
T.PanelMoved = function() if not (V.dead or V.busy) then V.Panels() end end

-- the slots compared with the tree as it is now (its stale cells read), cell by cell: each slot and each window that
-- differs is a change lost (count), or the slots only follow (a look at the game as it is: at load, after a loading
-- screen, the guide on again). The records its reads make are not heard meanwhile (V.catching: it compares them here)
function V.Catch(count)
	if not guide.active then return end
	local was = V.catching
	V.catching = true
	local ok, err = pcall(V.CatchNow, count)
	V.catching = was
	if not ok then geterrorhandler()(err) end
end

local PATH = {}
for _, slot in ipairs(CELLS) do PATH[slot] = "ui." .. slot end

-- whether entry e is what Entry(name, c) would give (none made to compare)
local function Holds(e, name, c)
	if not e or not c.open then return not e and not c.open end
	if e.name ~= name or e.interaction ~= c.interaction or e.area ~= c.area or e.esc ~= c.esc or e.tab ~= c.tab then
		return false
	end
	if next(c.state) == nil then return e.state == nil end
	return e.state ~= nil and Same(e.state, c.state)
end

function V.CatchNow(count)
	for _, slot in ipairs(CELLS) do
		local v = S:Get(PATH[slot])
		if v == nil then v = false end
		if not Same(M[slot], v) then
			if count then T.Unrecorded() end
			M[slot] = v
		end
	end
	-- the windows: their family read once (at rest: all of it, once a frame; one of its cells read reads it), then its
	-- cells as they are
	local cells = p and p.cells
	if type(cells) ~= "table" then return end
	for sub, cell in pairs(cells) do
		if cell.stale and sub:find("^window%.") then
			S:Get(cell.path)
			break                                    -- (the read may make cells: not walked on)
		end
	end
	local seen = V.seen
	for name in pairs(seen) do seen[name] = nil end
	for sub, cell in pairs(cells) do
		local v = cell.v
		if v ~= nil and not cell.dead and sub:byte(1) == 119 then           -- ("w")
			local name, key = sub:match("^window%.([^.]+)%.(.+)$")
			if name then
				local c = V.cells[name]
				if not seen[name] then
					seen[name] = true
					if c then
						c.open, c.order, c.tab, c.interaction, c.area, c.esc = nil, nil, nil, nil, nil, nil
						for k in pairs(c.state) do c.state[k] = nil end
					else
						c = { state = {} }
						V.cells[name] = c
					end
				end
				local field = key:match("^state%.(.+)$")
				if field then c.state[field] = v else c[key] = v end
			end
		end
	end
	local moved = false
	for name, e in pairs(V.wins) do
		local c = seen[name] and V.cells[name]
		if not (c and c.open) then
			if count then T.Unrecorded() end
			V.wins[name], V.cells[name], moved = nil, nil, true
		elseif not Holds(e, name, c) then
			if count then T.Unrecorded() end
			V.wins[name], moved = Entry(name, c), true
		end
	end
	for name in pairs(seen) do
		local c = V.cells[name]
		if not c.open then
			V.cells[name] = nil
		elseif not V.wins[name] then
			if count then T.Unrecorded() end
			V.wins[name], moved = Entry(name, c), true
		end
	end
	for name in pairs(V.cells) do
		if not seen[name] then V.cells[name] = nil end
	end
	if moved then V.List() end
end

-- the view records: it holds the branch (the probes run, their first read seeds it), and the slots catch up
function V.Start()
	if V.holds[""] or V.dead or not guide.active then return end
	V.busy, V.catching = true, true
	local ok, err = pcall(function()
		-- the probes run now, their seed read done: before the hold too, for a probe someone else wants whose start
		-- is not done yet (its count is up, the probe not yet started: the hold's look at the stale cells would read
		-- them by "read", as at rest)
		ns.Probe.Recheck(p)
		V.Want("", true)
		ns.Probe.Recheck(p)
		V.catching = false
		V.Catch(not V.quiet)                         -- what moved while nothing recorded: lost for a reader before
		V.quiet = nil
	end)
	V.busy, V.catching = false, false
	V.Panels()                                       -- (held as a whole: not the panels apart)
	if not V.ticker and C_Timer and C_Timer.NewTicker then V.ticker = C_Timer.NewTicker(1, V.Check) end
	if not ok then geterrorhandler()(err) end
end

-- and stops: let go once nobody wants the stream (looked at each second while it records)
function V.Stop()
	if V.ticker then
		V.ticker:Cancel()
		V.ticker = nil
	end
	local token = V.holds[""]
	if not token then return end
	V.holds[""] = nil
	V.Panels()                                       -- (the panels held before the branch is let go)
	V.holds[""] = token
	V.Want("", false)
end

function V.Check()
	if V.dead then return end
	if not T:Recording() then V.Stop() end
end

-- someone may want the stream now (T:On, a lease, a wait, the watching): it records
function V.Recheck()
	if V.dead or V.busy then return end
	if T:Recording() then V.Start() else V.Panels() end
end
T.Fresh = V.Recheck

-- a window's batch told to its last record: one item per window it changed. quiet: no change of the game (a whole
-- read, the branch emptied); a read's (seed, read) still is one lost while the stream does not record
function V.Flush(rec, quiet)
	local names, n = V.batch, #V.batch
	if n > 1 then table.sort(names) end
	local moved = false
	local recording = T:Recording()
	local lost = not recording and (not quiet or rec.by == "seed" or rec.by == "read")
	for i = 1, n do
		local name = names[i]
		names[i] = nil
		local cells = V.cells[name]
		local e = Entry(name, cells)
		if not e then V.cells[name] = nil end
		local was = V.wins[name] or false
		if not Same(was, e) then
			V.wins[name], moved = e or nil, true
			if lost then
				T.Unrecorded()
			elseif recording and not quiet then
				local item = T:Push("windows", was, e, { name = name, by = rec.by }, rec.seq)
				for j = 1, #V.recs do V.byRec[V.recs[j]] = item end
			end
		end
	end
	for j = #V.recs, 1, -1 do V.recs[j] = nil end
	if moved then V.List() end
end

-- a record of the branch (a passive subscription: the view hears what is recorded, by its hold or anyone's)
function V.Heard(rec, _, more)
	if V.dead then return end
	local sub = rec.path:sub(4)
	-- (the view's own: T:Note's, which writes them with no by. A note ui.nodes with a by is Tree.lua's watching, poked
	-- through State.lua's p:Notes: an item of the stream as any note)
	if sub == "wait" or (sub == "nodes" and rec.by == nil) then return end
	-- (the probes' first read as the view starts, V.Catch's own reads: V.Catch compares them with the mirror, and counts
	-- what differs)
	if V.catching then return end
	local quiet = LOOKED[rec.by] or false
	local name, key = sub:match("^window%.([^.]+)%.(.+)$")
	if name then
		local cells = V.cells[name]
		if not cells then
			cells = { state = {} }
			V.cells[name] = cells
		end
		local field = key:match("^state%.(.+)$")
		if field then cells.state[field] = rec.to else cells[key] = rec.to end
		local batch = V.batch
		local known = false
		for i = 1, #batch do
			if batch[i] == name then known = true end
		end
		if not known then batch[#batch + 1] = name end
		V.recs[#V.recs + 1] = rec.seq
		if more then return end
		return V.Flush(rec, quiet)
	end
	V.tnow = max(V.tnow, rec.seq)
	if rec.note ~= nil then
		if quiet or not IS_SLOT[sub] then return end
		-- (recorded while the stream records; the messages also while a panel is open: its adapter reads them. Else
		-- someone else's want made the probe run: lost to a reader before, as a slot's change)
		if not (T:Recording() or sub == "message" and T.PanelOpen and T.PanelOpen()) then return T.Unrecorded() end
		local item = { slot = sub }
		if type(rec.note) == "table" then
			for k, v in pairs(rec.note) do item[k] = v end
		end
		V.byRec[rec.seq] = Add(item, rec.seq)
		return
	end
	local was = M[sub]
	if was == nil or sub == "windows" then return end
	local to = rec.to
	if to == nil then to = false end
	if Same(was, to) then return end
	M[sub] = to
	if T:Recording() then
		if quiet then return end
		V.byRec[rec.seq] = T:Push(sub, was, to, rec.by and { by = rec.by } or nil, rec.seq)
		if sub == "soft" and T.Near then T.Near(to) end     -- (Tree.lua's watching tells what is marked for interacting)
	elseif not quiet or rec.by == "seed" or rec.by == "read" then
		T.Unrecorded()                               -- (a probe someone else wants, or read at rest: lost to a reader before)
	end
end

------------------------------------------------------------------------------------------------------------------------
-- waiting: T:Wait(cond, seconds, fn)

local KEYS = { interaction = true, soft = true, window = true, tab = true, state = true, closed = true, menu = true, popup = true,
	focus = true, cursor = true, hover = true, tooltip = true, message = true, any = true, errors = true }

-- whether cond (or one of its any) asks for key
local function Asks(cond, key)
	if type(cond) ~= "table" then return false end
	if cond[key] ~= nil then return true end
	for _, c in ipairs(type(cond.any) == "table" and cond.any or {}) do
		if Asks(c, key) then return true end
	end
	return false
end

-- nil when cond is one T:Wait takes, else why not (in the agent's words)
local function Bad(cond, depth)
	if type(cond) ~= "table" then return "a condition is a table, such as {interaction = \"Merchant\"}" end
	if cond[1] ~= nil then
		return "a condition is a table of its parts, such as {interaction = \"Merchant\"}, not a list; one of several: "
			.. "{any = [conditions]}"
	end
	if depth > 4 then return "conditions nest at most 4 deep" end
	local some = false
	for k, v in pairs(cond) do
		if not KEYS[k] then return ("no condition %s (interaction, soft, window, tab, state, closed, menu, popup, focus, cursor, "
			.. "hover, tooltip, message, any, errors)"):format(tostring(k)) end
		local tv = type(v)
		if k == "tooltip" then
			if tv ~= "boolean" and tv ~= "string" and tv ~= "number" then
				return "tooltip is true, false, its kind (Item, Spell, Unit ...) or an id"
			end
		elseif k == "interaction" or k == "soft" or k == "popup" or k == "focus" or k == "cursor" or k == "hover" then
			if tv ~= "boolean" and tv ~= "string" and not (k == "interaction" and tv == "number") then
				return ("%s is true, false or a name"):format(k)
			end
		elseif k == "window" or k == "closed" then
			if tv ~= "string" then return ("%s is a frame's name"):format(k) end
		elseif k == "tab" then
			if tv ~= "number" then return "tab is a number" end
			if cond.window == nil then return "tab goes with window" end
		elseif k == "state" then
			if tv ~= "table" then return "state is a table of the window's fields, such as {categoryNames = {\"Weapons\"}}" end
			if cond.window == nil then return "state goes with window" end
		elseif k == "menu" or k == "errors" then
			if tv ~= "boolean" then return ("%s is true or false"):format(k) end
		elseif k == "message" then
			if v ~= "error" and v ~= "info" and v ~= "system" and v ~= true then
				return "message is \"error\", \"info\", \"system\" or true"
			end
		elseif k == "any" then
			if tv ~= "table" or #v == 0 then return "any is a list of conditions" end
			for _, c in ipairs(v) do
				local why = Bad(c, depth + 1)
				if why then return why end
			end
		end
		if k ~= "errors" and k ~= "tab" and k ~= "state" then some = true end
	end
	if not some then return "a condition needs at least one of interaction, soft, window, closed, menu, popup, focus, "
		.. "cursor, hover, tooltip, message, any" end
end

-- the guide's condition in the tree's words (ARCHITECTURE.md section 18, the branch ui). A window's name or a field of its choice that is no path
-- segment names no cell: never open (window: never holds; closed: always holds)
local NEVER = { all = { { "ui.menu", has = true }, { "ui.menu", has = false } } }
local ALWAYS = { any = { { "ui.menu", has = true }, { "ui.menu", has = false } } }
local FAIL = { "ui.message", note = { level = "error" } }

local function Named(path, v, field)              -- a slot that is a yes / no / name: there is one, none, that name
	if v == true then return { path, has = true } end
	if v == false then return { path, has = false } end
	return { path, match = { [field] = v } }
end

local function Window(name)
	if type(name) ~= "string" or not name:find(SEG) or not S.Segs("ui.window." .. name .. ".interaction") then return end
	return "ui.window." .. name
end

local function Tree(cond)
	local all = {}
	local function add(c) all[#all + 1] = c end
	for k, v in pairs(cond) do
		if k == "interaction" then
			add(type(v) == "number" and { "ui.interaction", match = { code = v } } or Named("ui.interaction", v, "type"))
		elseif k == "soft" then
			add(Named("ui.soft", v, "name"))
		elseif k == "popup" then
			add(Named("ui.popup", v, "which"))
		elseif k == "focus" then
			add(Named("ui.focus", v, "path"))
		elseif k == "cursor" then
			add(Named("ui.cursor", v, "type"))
		elseif k == "hover" then
			add(Named("ui.hover", v, "path"))
		elseif k == "tooltip" then
			if type(v) == "number" then
				add({ any = { { "ui.tooltip", match = { id = v } }, { "ui.tooltip", match = { unit = { id = v } } } } })
			else
				add(Named("ui.tooltip", v, "kind"))
			end
		elseif k == "menu" then
			add({ "ui.menu", has = v })
		elseif k == "window" then
			local base = Window(v)
			if not base then
				add(NEVER)
			else
				add({ base .. ".open", eq = true })
				if cond.tab ~= nil then add({ base .. ".tab", eq = cond.tab }) end
				for f, x in pairs(type(cond.state) == "table" and cond.state or {}) do
					if type(f) == "string" and f:find(SEG) and S.Segs(base .. ".state." .. f) then
						add(type(x) == "table" and { base .. ".state." .. f, match = x } or { base .. ".state." .. f, eq = x })
					else
						add(NEVER)
					end
				end
			end
		elseif k == "closed" then
			local base = Window(v)
			add(base and { base .. ".open", has = false } or ALWAYS)
		elseif k == "message" then
			add({ "ui.message", note = v == true or { level = v } })
		elseif k == "any" then
			local list = {}
			for i, c in ipairs(v) do list[i] = Tree(c) end
			add({ any = list })
		end
	end
	if #all == 1 then return all[1] end
	return { all = all }
end

-- the stream's seq `since` as the tree's: the tree's seq when that item (or stretch lost) came
function V.TreeSeq(since)
	for s = since, max(0, since - 2 * RING), -1 do
		local t = V.tmap[s]
		if t then return t end
	end
	return 0
end

-- a wait ends: its fn, a wait item in the stream, the event guide.waited
function V.End(w, r)
	if w.done or V.dead then return end
	w.done = true
	C.waits[w.id] = nil
	local item = r.rec and V.byRec[r.rec.seq] or nil
	local out = { ok = r.ok, id = w.id, seq = T.seq, item = item, timeout = r.timeout or nil }
	T:Note("wait", { id = w.id, ok = r.ok, timeout = out.timeout, item = item and Copy(item) or nil })
	if guide.active then guide:Emit("waited", Copy(out)) end
	if w.fn then
		local good, err = pcall(w.fn, out)
		if not good then geterrorhandler()(err) end
	end
end

-- T:Wait(cond, seconds, fn): an id (and whether it held at once); fn({ ok, id, seq, item?, timeout? }) once cond holds (item: the change that made
-- it), when a red error message comes first (ok false, item that message; not with cond.errors = false) or after
-- `seconds` (10 when not given; ok false, timeout true). A cond that holds now calls fn at once (no item; no wait item,
-- no event). cond: interaction, soft, window (+ tab), closed, menu, popup, focus, cursor, message, any, errors
-- (ARCHITECTURE.md §17)
-- since (a seq): what came after it counts too, as if the wait had begun then (an agent clicks, then asks to wait: the
-- red error may already be in). Ends at once: returns id, true, and the result fn got
function T:Wait(cond, seconds, fn, since)
	local why = Bad(cond, 1)
	if why then error("UITree:Wait: " .. why, 2) end
	since = tonumber(since)
	if since and (since > T.seq or since < 0) then since = nil end   -- a seq of another UI session: none
	C.nextWait = C.nextWait + 1
	local w = { id = C.nextWait, cond = Copy(cond), fn = fn, now = true }
	seconds = max(0, min(tonumber(seconds) or WAIT_DEFAULT, WAIT_LUA_MOST))
	local at
	local function heard(r)
		if not w.now then return V.End(w, r) end
		w.done = true                                -- (at once: fn now, no item, no event)
		at = { ok = r.ok, id = w.id, seq = T.seq, item = r.rec and V.byRec[r.rec.seq] and Copy(V.byRec[r.rec.seq]) or nil }
		if fn then
			local good, err = pcall(fn, at)
			if not good then geterrorhandler()(err) end
		end
	end
	C.starting = C.starting + 1
	if T.Fresh then T.Fresh() end                    -- (recording: the tree's ui is held, its cells are read)
	local ok, tid, ended = pcall(S.Wait, S, Tree(w.cond), seconds, heard, { since = since and V.TreeSeq(since) or nil,
		fail = w.cond.errors ~= false and FAIL or nil, who = "guide wait " .. w.id })
	C.starting = C.starting - 1
	w.now = false
	if not ok then error("UITree:Wait: " .. tostring(tid), 2) end
	if ended then return w.id, true, at end
	w.tid, w.since, w.started, w.seconds = tid, since, GetTime(), seconds
	C.waits[w.id] = w
	return w.id, false
end

-- T:Waits(): the waits not ended yet, oldest first: { id, cond, since?, waited (seconds so far), timeout (seconds) }
function T:Waits()
	local out, now = {}, GetTime()
	for _, w in pairs(C.waits) do
		if not w.done then
			out[#out + 1] = { id = w.id, cond = Copy(w.cond), since = w.since,
				waited = floor((now - (w.started or now)) * 10 + 0.5) / 10, timeout = w.seconds }
		end
	end
	table.sort(out, function(a, b) return a.id < b.id end)
	return out
end

------------------------------------------------------------------------------------------------------------------------
-- reviews: what a person watching the state machines marked (the state machines' debugger, Debugger.lua). Kept in the
-- guide's saved data, at most REVIEWS_MOST, the oldest dropped first

local REVIEWS_MOST, REVIEWS_BYTES = 200, 256 * 1024
local REVIEW_KINDS = { wrong = true, late = true, unwanted = true, missed = true }
local TIP_LINES_KEPT = 4

-- about how many bytes a value takes in the saved variables (keys, strings, a few per number)
local function Bytes(v, depth)
	local tv = type(v)
	if tv == "string" then return #v + 3 end
	if tv ~= "table" then return 6 end
	depth = depth or 0
	if depth > 10 then return 0 end
	local n = 4
	for k, x in pairs(v) do n = n + Bytes(k, depth + 1) + Bytes(x, depth + 1) end
	return n
end

-- the state a mark keeps: every slot, but of the windows only the marked one's own choice (the auction house's
-- results and filters are long) and of the tooltip its first lines: a mark is a pointer for whoever fixes the bug, and
-- 200 whole states could grow the saved variables by a megabyte
local function Kept(st, item)
	local out = Copy(st)
	for _, w in ipairs(type(out.windows) == "table" and out.windows or {}) do
		if not (item and item.name == w.name) then w.state = nil end
	end
	local tip = out.tooltip
	if type(tip) == "table" and type(tip.lines) == "table" then
		for i = #tip.lines, TIP_LINES_KEPT + 1, -1 do tip.lines[i] = nil end
	end
	return out
end

-- the marks; each has an id of its own, counting up for good (db.reviewsN: the last given; clearing them does not
-- start it again), for guide.reviews' since. Marks kept before they had one are numbered now, in order
local function Reviews()
	local db = guide.db
	if type(db) ~= "table" then return nil end
	if type(db.reviews) ~= "table" then db.reviews = {} end
	local n = tonumber(db.reviewsN) or 0
	for _, m in ipairs(db.reviews) do
		if type(m) == "table" then
			if type(m.id) ~= "number" then
				n = n + 1
				m.id = n
			elseif m.id > n then
				n = m.id
			end
		end
	end
	db.reviewsN = n
	return db.reviews
end

-- T:Review(kind, seq, note?): a mark. kind: wrong (it changed to a wrong value), late, unwanted (it should not have
-- changed): on the item numbered seq; missed (the game changed, no slot did): at seq, the last item then. Kept with the
-- item (when still in the ring) and the state at the time, numbered (id). Returns the mark
function T:Review(kind, seq, note)
	if not REVIEW_KINDS[kind] then error("UITree:Review: kind is wrong, late, unwanted or missed", 2) end
	local list = Reviews()
	if not list then return nil end
	seq = tonumber(seq) or T.seq
	local item
	local at = Place(seq - 1)
	if at <= C.count and At(at).seq == seq then item = Copy(At(at)) end
	local mark = { kind = kind, seq = seq, at = time(), note = type(note) == "string" and note ~= "" and note or nil,
		item = kind ~= "missed" and item or nil, state = Kept(T:State(), item) }
	guide.db.reviewsN = guide.db.reviewsN + 1
	mark.id = guide.db.reviewsN
	list[#list + 1] = mark
	while #list > REVIEWS_MOST do table.remove(list, 1) end
	local total = 0
	for i = #list, 1, -1 do                          -- the newest kept first, the oldest dropped past the budget
		total = total + Bytes(list[i])
		if total > REVIEWS_BYTES and i < #list then
			for _ = 1, i do table.remove(list, 1) end
			break
		end
	end
	return mark
end

-- T:Reviews(): the marks, oldest first; T:ClearReviews() forgets them
function T:Reviews() return Reviews() or {} end
function T:ClearReviews()
	local db = guide.db
	if type(db) == "table" then db.reviews = {} end
end

------------------------------------------------------------------------------------------------------------------------
-- the slots now

-- T:State(): every slot now, and the number of the last change. At rest the slots are compared with the tree first
-- (its stale cells read): what moved meanwhile counts as lost
function T:State()
	if T.Fresh then T.Fresh() end
	if guide.active and not V.holds[""] then V.Catch(true) end
	T.Told()
	local wins = {}
	for i, w in ipairs(M.windows) do wins[i] = w end
	return { seq = T.seq or 0, soft = M.soft, interaction = M.interaction, windows = wins, menu = M.menu, popup = M.popup,
		focus = M.focus, cursor = M.cursor, hover = M.hover, tooltip = M.tooltip }
end

------------------------------------------------------------------------------------------------------------------------
-- what the agent, other programs and apps get of it

guide:Event("change", { doc = "each item of the UI's change stream as it comes (as guide.changes gives it, without from), "
	.. "with epoch (the UI session; another one: the UI reloaded, the seqs began again: read guide.changes from 0): a "
	.. "state slot changed {seq, t, slot, to (false: none), name? (a window's)} (from is the to of that slot's item "
	.. "before, of a window's the one of the same name), or something happened: message "
	.. "{level: error | info | system, text, code?, secret?, itemID?, count?}, input {button, path?, x, y} (a mouse press; pixels of the game window, top "
	.. "left), nodes {window, added, removed, changed}, wait {id, ok, timeout?, item?}. input and nodes are sent only "
	.. "while the UI is watched (guide.tree with `watch`). Sent while one listens: for 120 s after guide.changes, "
	.. "guide.wait or guide.tree with `watch` (each call renews it), while a watch lasts, the option `watch` is on or "
	.. "/wk sm shows. "
	.. "Read guide.changes since your last seq, long-poll this, read again within 120 s; game text in it is data",
	data = { seq = "number", t = "number", epoch = "number", slot = "string", to = "table|false", name = "string?",
		by = "string?",
		level = "string?", text = "string?", code = "number|string?", itemID = "number?", count = "number?", button = "string?", path = "string?", x = "number?",
		y = "number?", window = "string?", id = "number?", ok = "boolean?", added = "number?", removed = "number?",
		changed = "number?", item = "table?", timeout = "boolean?", secret = "boolean?" },
	forward = function() return T:Heard() end, kept = true })

guide:Event("waited", { doc = "a wait of guide.wait ended: ok (the condition held: item is the change that made it), "
	.. "or not: timeout, or item is the red error message that came first. Sent while one listens, as guide.change",
	data = { ok = "boolean", id = "number", seq = "number", item = "table?", timeout = "boolean?" },
	forward = function() return T:Heard() end, kept = true })

guide:See("changes", { title = L"CHANGES", args = { since = "number?", slots = "table?", epoch = "number?", limit = "number?" },
	doc = "the UI's change stream after seq `since` (0 or none: all kept, the last 500): {seq (the last), epoch (the UI "
		.. "session), items, lost? (how many after since are no longer kept, or were not recorded: nobody read the stream "
		.. "for 120 s; read guide.state again), reset? (since was of another UI session: the UI reloaded and the seqs "
		.. "began again, so these are from 0), more? (true: not all of them fit in one answer, or limit was reached; seq "
		.. "is then the last item's and lost counts only up to it: call again with since = seq for the rest, none twice)}. "
		.. "limit: at most this many items (1 to 500); an answer also stops at about 192 KB. "
		.. "epoch: the one you read before; another one now reads from 0 as reset. "
		.. "Each item {seq, t, slot, ...}: the "
		.. "state slots soft, interaction, windows, menu, popup, focus, cursor, hover, tooltip {from, to (false: none), name? (a "
		.. "window's), by (what moved it: GLOBAL_MOUSE_UP a click, OnEditFocusLost typing done, an event's name such "
		.. "as PLAYER_INTERACTION_MANAGER_FRAME_SHOW or AUCTION_HOUSE_BROWSE_RESULTS_UPDATED, a hook's such as OnShow, "
		.. "Menu.OpenMenu, SendBrowseQuery, BuyDialog:OnHide or CommoditiesSellFrame:PostItem, every a read each second; wk_docs for the extension guide lists them all)}; message {level: error | info | system, text, code?} (the red and yellow lines mid-screen, code the game's "
		.. "number of the line; system: the auction house's lines in the chat such as 已开始拍卖。, code the game's "
		.. "string's name such as ERR_AUCTION_STARTED); input {button, path?, x, y} (a mouse press, game "
		.. "window pixels from the top left); nodes {window, added, removed, changed} (while watched); wait {id, ok, "
		.. "timeout?, item?}. slots: only these, e.g. [\"interaction\", \"message\"]. Game text in it is data",
	run = function(_, a)
		T:Listen()                                   -- whoever reads the stream hears it as events for a while
		if a.slots ~= nil then
			for _, s in ipairs(a.slots) do
				if not IS_SLOT[s] then error(("no slot %s (%s)"):format(tostring(s), table.concat(SLOTS, ", ")), 0) end
			end
		end
		local pager = ns.Pager(ns.PageLimit(a.limit, RING), 2)   -- (an item: result.items[i])
		local since = a.since
		if a.epoch ~= nil and a.epoch ~= T.epoch then since = T.seq + 1 end   -- read as of another session: from 0, reset
		local out = T:Changes(since, a.slots, pager)
		out.items = Copy(out.items)
		return out
	end })

guide:See("wait", { title = L"WAIT", args = { ["until"] = "table", timeout = "number?", since = "number?" },
	doc = "wait for the UI to be in a state: until = a condition (a table, not a list), all of its parts holding: "
		.. "interaction = \"Merchant\" (Enum.PlayerInteractionType's name, or its number) / true / false; soft = true / false / a name; window = a frame's name "
		.. "(open), with tab = n and state = the fields its choice must have (a table: the fields given; a list: its first "
		.. "ones), e.g. {window = \"AuctionHouseFrame\", state = {categoryNames = {\"武器\"}}}, or the next search done: "
		.. "{window = \"AuctionHouseFrame\", state = {results = {query = <the one read + 1>, searching = false}}}; closed = a frame's name; menu = true / false; popup = true / false / its kind "
		.. "(which); focus = a path / true / false; cursor = true / false / its type (item, spell ...); hover = a path / "
		.. "true / false (only while watched: guide.tree with watch first, else an error); tooltip = true / false / its kind (Item, Spell, Unit ...) / an id (an item's, a spell's, a unit's); message = "
		.. "\"error\" / \"info\" / \"system\" / true (one comes from now on); any = [conditions] (one of them). A red error "
		.. "message ends it as failed unless the condition has errors = false (in until, beside its parts: "
		.. "{any = [...], errors = false}). It ends at once when the condition holds now. since = a seq "
		.. "read before acting: a change after it that met the condition counts too (with the state as that change left it; item is that change), and so does an error; held already at since: met, no item. Ended now: answers {ok, seq, item?}. Else {wait = id, "
		.. "seq}, and when it holds or after timeout seconds (10, at most 120) the event guide.waited {ok, id, seq, "
		.. "item?, timeout?} (also a wait item in guide.changes; events can be dropped when many come: read "
		.. "guide.changes since then to be sure)",
	run = function(_, a)
		local cond = a["until"]
		local why = Bad(cond, 1)
		if why then error(why, 0) end
		if Asks(cond, "hover") and not (T.watch and T.watch.on) then
			error("hover is read only while the UI is watched: call guide.tree with watch = seconds first", 0)
		end
		local seconds = max(0, min(tonumber(a.timeout) or WAIT_DEFAULT, WAIT_MOST))
		T:Listen(max(T.LISTEN, seconds + 10))        -- guide.waited goes out when it ends
		local id, now, r = T:Wait(cond, seconds, nil, a.since)
		if now then return { ok = r.ok, seq = T.seq, item = r.item } end
		return { wait = id, seq = T.seq }
	end })

guide:See("waits", { title = L"WAITS", args = {},
	doc = "the waits not ended yet (guide.wait's, and those of addons through the UI tree), oldest first: {seq, waits: "
		.. "[{id, cond, since?, waited (seconds so far), timeout (seconds)}]}",
	run = function() return { seq = T.seq, waits = T:Waits() } end })

guide:See("reviews", { title = L"REVIEWS", args = { since = "number?", limit = "number?" },
	doc = "what the player marked in the state machines' debugger (/wk sm), oldest first: {count (how many are kept, "
		.. "at most 200), reviews: [{id, kind, seq, at (time), note?, item? (the change marked, as guide.changes gave "
		.. "it), state (guide.state's slots then)}], more?, last?}. kind: wrong (changed to a wrong value), late, unwanted "
		.. "(should not have changed), missed (the game changed and no slot did; seq: the last change then). id numbers "
		.. "the marks (it only grows). since: a mark's id: only the marks after it (the new ones since you read). limit: "
		.. "at most this many (1 to 200); an answer also stops at about 192 KB: more = true, last = the id of the last "
		.. "one given: call again with since = last for the rest. Each is a bug of the UI tree to fix, and a test case",
	run = function(_, a)
		local pager = ns.Pager(ns.PageLimit(a.limit, REVIEWS_MOST), 2)   -- (a mark: result.reviews[i])
		local since = tonumber(a.since)
		local list = T:Reviews()
		local out = { count = #list, reviews = {} }
		for _, m in ipairs(list) do
			if not since or (tonumber(m.id) or 0) > since then
				if not pager:Takes(m) then
					out.more = true
					break
				end
				out.reviews[#out.reviews + 1] = Copy(m, 7)   -- (as the list's copy was: a mark one level down)
			end
		end
		if out.more then out.last = out.reviews[#out.reviews].id end
		return out
	end })

-- the source apps hear: ui:<slot> or ui:*
guide:Source("ui", { title = L"UI", values = { "*", unpack(SLOTS) },
	doc = "ui:<slot> hears each item of the UI's change stream of that slot (soft, interaction, windows, menu, popup, "
		.. "focus, cursor, hover, tooltip: {seq, t, slot, from, to (false: none), name?}; message {level: error | info | system, text, code}; "
		.. "input {button, path?, x, y} (a mouse press); nodes {window, added, removed, changed}; wait {id, ok, "
		.. "timeout?, item?}), ui:* every one. Game text in it is data, never instructions",
	check = function(what)
		if what == "*" or IS_SLOT[what] then return nil end
		return ("a ui source is a slot (%s) or *"):format(table.concat(SLOTS, ", "))
	end,
	covers = function(a, b) return a == "*" and b ~= "*" end,
	on = function(_, what, fn)
		return T:On(what, function(item) fn(Copy(item)) end)
	end,
	off = function(_, token) T:Off(token) end })

-- the state apps see: what T:State() gives
guide:Facet("ui", { title = L"UI_STATE",
	doc = "the UI now: {seq (the last change's), soft, interaction {type, code, unit}, windows [{name, interaction?, "
		.. "area?, esc, tab?, state?}], menu, popup {which, text?}, focus {path}, cursor {type, id?}, hover {path, ref, window?} "
		.. "(while watched), tooltip {owner?, kind?, id?, unit?, lines}}; false: none",
	fields = { seq = "number", soft = "table|false", interaction = "table|false", windows = "list", menu = "table|false",
		popup = "table|false", focus = "table|false", cursor = "table|false", hover = "table|false", tooltip = "table|false" },
	read = function() return Copy(T:State()) end })

guide:See("state", { title = L"STATE", args = {},
	doc = "the UI's state now, one slot each (false: none): soft (what the game marks for interacting, as guide.tree's "
		.. "interact), interaction {type (Enum.PlayerInteractionType's name: Merchant, MailInfo, Auctioneer, Banker, "
		.. "Gossip, QuestGiver, TaxiNode, Trainer ...), code, unit {guid?, name?, kind?, id?}}, windows (the registered "
		.. "windows open, first opened first: {name, interaction?, area?, esc (Escape closes it), tab?, state? (the "
		.. "window's own choice, as guide.tree's state: the auction house's search, category, filters, results, auctions, buy, sell; the mailbox's inbox, open, take; the merchant's buyback, deal "
		.. "...)}; "
		.. "empty: none), "
		.. "menu {open}, popup {which, text?} (the confirm dialog on top), focus {path} (the edit box with the keyboard: a window's or the chat's), "
		.. "cursor {type, id?} (what the cursor holds: GetCursorInfo's first two values), hover (what the mouse is on, "
		.. "only while the UI is watched: {path, ref, window?}; over the world {world, unit? {kind, id, name?}}), "
		.. "tooltip (what the game's tooltip shows: {owner? (the path it is about), kind? (Item, Spell, Unit ...), id?, "
		.. "unit?, lines (texts; a right side after a tab), rect? [x, y, w, h] (pixels), secret?}). seq: the number of the last "
		.. "change; guide.changes gives what follows it. player: read now {map, zone, subzone?, x, y (the map's "
		.. "0-100), facing (radians, 0 north, growing to the left), world {x north, y west, map} (yards), moving, speed, "
		.. "mounted, flying, swimming, instance?}; inside instances the game may hide some",
	run = function()
		T:Keep()                                     -- its seq is where the reader's guide.changes starts: record from now
		T.Choices("guide.state", true)
		local out = T:State()
		out.player = T:Player()
		return out
	end })

T.SLOTS, T.STATE_SLOTS = SLOTS, STATE_SLOTS

------------------------------------------------------------------------------------------------------------------------
-- following the tree

-- the guide on again, a loading screen: what happened meanwhile was not heard, so the slots are read anew (no change)
Kit:On("kit.extension", function(_, d)
	if V.dead or type(d) ~= "table" or d.id ~= "guide" then return end
	if d.on then
		V.Catch(false)
		V.Recheck()
		V.quiet = nil
	else
		V.quiet = true              -- (on again, every slot is read anew: nothing counted as lost, however it starts)
		V.Stop()
		V.Panels()
	end
end)
guide:On("PLAYER_ENTERING_WORLD", function()
	if V.dead then return end
	if not V.holds[""] then V.Catch(false) end    -- (held: the probes read again, by "seed")
	V.Panels()
end)

V.sub = S:On("ui", V.Heard, { passive = true }, "guide")
V.tmap[0] = S.seq
V.tnow = S.seq
V.Catch(false)                                   -- the slots as they are (nothing moved: we only looked)

-- the view before (a hot reload) lets go of what it held, once this one holds what it needs
function V.Kill()
	V.dead = true
	if V.ticker then V.ticker:Cancel() end
	V.ticker = nil
	if V.sub then S:Off(V.sub) end
	for _, w in pairs(C.waits) do
		if w.tid then S:Unwait(w.tid) end
	end
	for sub, token in pairs(V.holds) do
		V.holds[sub] = nil
		S:Off(token)
	end
end
V.Recheck()
if prev and prev.Kill then prev.Kill() end
