-- Probes: a cell of the state tree as a read function and the things that say it may have changed. Events, hooks and
-- timers are only wakes ("look again"); the value always comes from read(). ns.Probe, written P below; the core's
-- own for now (the UI guide is the first to use it), not part of the lab's facade.
--
--   p:Probe(sub, { read, wake?, list?, diff? }) -> probe     p is a provider (ext:Provide); nil in place of the spec
--                                                            takes the probe back
--     sub     a cell of the shape ("cursor"); or a sub-path with cells under it ("player": read gives a flat map of
--             them, below); or either with one "*" segment: a family ("window.*"), one member per name list() gives
--     read()            the value now; S.NONE (or nil): none; S.KEEP: this read does not count, the cell keeps what it
--                       has (the player types in that window). A family's: read(name, old), old what the last read of
--                       that member gave (not to be changed). For a sub-path with cells under it (a family's member
--                       too) the value is a flat map of sub-paths below it to values, { open = true, order = 3,
--                       ["state.search"] = "x" }: written as one p:Patch, the keys it no longer has S.NONE; a key's
--                       value S.KEEP keeps that cell as it is. A key the shape does not have is left out
--     wake    what says it may have changed, mixed at will (the hints they carry are not used):
--               "EVENT_NAME", ...         game events
--               hook = { "Frame:Script" }   HookScript on the frame of that global name (or a.b.c path from _G);
--                                           in a family "$" stands for the member's name ("$:OnShow")
--               func = { "Name" }           hooksecurefunc on a global function, or { "Table.method" }
--               every = seconds             a timer (the shared clock). In a family it runs while a member has a
--                                           value and reads those only
--             In a family a "$" hook (or a poke of a member) reads that member; any other wake asks list() again and
--             reads every member, and a member it no longer names goes
--     list()  a family's names now (a frame's global name for windows); a name that is no path segment is left out
--     diff(old, new)    the cell is a note (a value too big for a cell): the probe keeps the last value itself and
--                       notes what diff makes of the two (nil: nothing). old is nil when it starts to be wanted
--     settle and same are the shape's ({ type, settle, depth, same }, the provider's same): a probe takes neither
--   p:Notes(sub, wake, make)       sub a note cell: on each wake, make(by, ...) (the event's or the hook's arguments
--                                  after the source's name) gives the note's data, or nil for none. Once-only things
--                                  that cannot be read back (a red line, a click). nil in place of wake takes it back
--   p:Poke(sub, by, ...)           a wake from the provider's own hook (a menu manager's method, every edit box, a
--                                  tooltip's post call): sub a probe's (a family's: all of it), a member's ("window.
--                                  MailFrame"), or a Notes' (make(by, ...) at once). -> whether it is wanted now
--   p:Sync(sub, by)                read now, not next frame (what answers a reader at once: the guide's guide.state):
--                                  a wake already waiting for the frame lends its by, and is done. -> whether it read
--   p:Probing(sub)                 whether the probe (or Notes) of sub is wanted now
--   S.KEEP, p.KEEP                 the sentinel
--
-- What the kernel does for every probe:
--   * on demand: a probe runs while its path is wanted (a subscription, a lease, a wait: the provider's on and off,
--     which it chains to the spec's own) and its extension is on: its events are registered, its timer runs, its hooks
--     are installed (the first time; a hook cannot be taken back, so each hook's body asks first whether its probe
--     runs). The first want reads it at once (by "seed"). Unwanted, nothing is registered or timed, and its cells are
--     stale: a reader (S:Get, a snapshot, a cell a reader names first) reads them on the spot (by "read"; a family:
--     the whole family, once per frame). A family's path is wanted as the part before its "*" is ("window").
--   * one read per frame: a wake only marks the probe dirty and keeps where the first came from; at the next frame (the
--     shared clock: frozen while a loading screen is up, so what woke meanwhile is read after) each dirty probe is read
--     once. Two probes are never one batch.
--   * by: the first wake of that frame: the event's name, "Frame:Script" (with the member's name for "$"), the
--     function's ("Table.method"), "every", the poke's by. An unchanged value makes no record (the tree compares).
--   * a frame or a function not there yet (a load-on-demand panel) is hooked once it is: at each ADDON_LOADED and
--     each start; a family is read again at ADDON_LOADED (list() may name more now), every running probe at
--     PLAYER_ENTERING_WORLD (by "seed", as at its start: after a loading screen the whole is read anew, nothing moved
--     just now).
--   * the extension off: they stop, the tree empties the branch; on again: read anew. The branch provided again (a hot
--     reload) or taken back: the probes of the spec before die quietly (their hooks stay, and do nothing); the file's
--     new run declares its own.
-- The provider's spec gets this file's on, off and read in place of its own, which they call first (P.Wrap): a
-- provider that declares a probe has its on, off and read called as before. Its read is there for every cell a reader
-- makes now (S:Look made cells for a provider with a read only).
-- Everything hangs on tables (no pile of file-level locals: Lua 5.1 lets a function have 200 locals and 60 upvalues).
local _, ns = ...
local S, Clock = ns.State, ns.Clock
local Provider = S.meta.Provider

S.KEEP = S.KEEP or setmetatable({}, { __tostring = function() return "S.KEEP" end })
Provider.KEEP = S.KEEP

local P = {
	of = setmetatable({}, { __mode = "k" }),       -- provider -> { list = probes as declared, at = sub -> probe }
	own = setmetatable({}, { __mode = "k" }),      -- a provider's spec -> its own { on, off, read } (P.Wrap)
	events = {}, counts = {},                      -- event -> its listeners; how many of them run now
	hooks = setmetatable({}, { __mode = "k" }),    -- frame -> script -> listeners: one HookScript each, ever
	funcs = setmetatable({}, { __mode = "k" }),    -- table -> name -> listeners: one hooksecurefunc each, ever
	pending = {},                                  -- listener -> true: its frame or function is not there yet
	dirty = {}, spare = {}, n = 0,                 -- the probes woken since the last frame, in the order woken
	patch = {},                                    -- (one table for every p:Patch: the tree keeps none of it)
	ALWAYS = { ADDON_LOADED = true, PLAYER_ENTERING_WORLD = true },     -- registered all the time (P.OnEvent)
	SEG = "^[A-Za-z0-9_]+$",
	EMPTY = {},
}
ns.Probe = P

------------------------------------------------------------------------------------------------------------------------
-- declaring

-- wake as given -> { events, hooks, mhooks (with "$"), funcs, every }, or nil and why not
function P.Wakes(wake, family, notes)
	local w = { events = {}, hooks = {}, mhooks = {}, funcs = {} }
	if wake == nil then return w end
	if type(wake) == "string" then wake = { wake } end
	if type(wake) ~= "table" then return nil, "wake is { event names ..., hook = {...}, func = {...}, every = seconds }" end
	local n = #wake
	for i = 1, n do
		local e = wake[i]
		if type(e) ~= "string" or not e:find("^[A-Z][A-Z0-9_]*$") then
			return nil, ("wake: %s is no event's name"):format(ns.Text(e))
		end
		if e == "COMBAT_LOG_EVENT_UNFILTERED" then           -- (restricted on this client: registering it is refused)
			return nil, "wake: COMBAT_LOG_EVENT_UNFILTERED is restricted on this client: no probe hears it"
		end
		w.events[#w.events + 1] = e
	end
	for k, v in pairs(wake) do
		if type(k) == "number" and k >= 1 and k <= n and k % 1 == 0 then
			-- (the events, above)
		elseif k == "hook" or k == "func" then
			if type(v) == "string" then v = { v } end
			if type(v) ~= "table" then return nil, ("wake.%s is a list of names"):format(k) end
			for _, h in ipairs(v) do
				if k == "hook" then
					local frame = type(h) == "string" and h:match("^([%w_$.]+):(%a+)$")
					if not frame then return nil, ("wake.hook: %s is no \"Frame:Script\""):format(ns.Text(h)) end
					if frame:find("$", 1, true) then
						if not family then return nil, ("wake.hook: %s: $ stands for a family's member (a path with *)"):format(h) end
						w.mhooks[#w.mhooks + 1] = h
					else
						w.hooks[#w.hooks + 1] = h
					end
				else
					if type(h) ~= "string" or not h:find("^[%a_][%w_]*$") and not h:find("^[%a_][%w_.]*%.[%a_][%w_]*$") then
						return nil, ("wake.func: %s is no \"Name\" or \"Table.method\""):format(ns.Text(h))
					end
					w.funcs[#w.funcs + 1] = h
				end
			end
		elseif k == "every" then
			if notes then return nil, "wake.every: notes have nothing to read on a beat" end
			if not (ns.Finite(v) and v > 0) then return nil, "wake.every is seconds above 0" end
			w.every = v
		else
			return nil, ("wake: %s is not known (event names, hook, func, every)"):format(ns.Text(k))
		end
	end
	return w
end

-- whether some declaration of p's shape lies under the segments from place `from` on (a "*" on either side matches)
function P.Under(p, segs, from)
	local left = #segs - from + 1
	for _, d in ipairs(p.decls) do
		if d.n > left then
			local hit = true
			for k = 1, left do
				local x, y = d.segs[k], segs[from + k - 1]
				if x ~= y and x ~= "*" and y ~= "*" then
					hit = false
					break
				end
			end
			if hit then return d end
		end
	end
end

-- p:Probe and p:Notes: the probe, or nil and why not
function P.Declare(p, sub, def, notes)
	if p.gone then return nil, ("the state branch %s was taken back"):format(p.prefix) end
	if type(sub) ~= "string" or sub == "" then return nil, "sub is a sub-path of the branch" end
	local segs, err = S.Segs(p.dot .. sub, true)
	if not segs then return nil, err end
	local from, star, stars = #p.segs + 1, nil, 0
	for i = from, #segs do
		if segs[i] == "*" then star, stars = i, stars + 1 end
	end
	if stars > 1 then return nil, ("%s: a family has one * (its members' names)"):format(sub) end
	local family = stars == 1
	if notes and family then return nil, ("%s: notes are one cell (no *)"):format(sub) end
	local decl, kind = S.Decl(p.decls, segs, from, true), "cell"
	if not decl then
		if notes or not P.Under(p, segs, from) then
			return nil, ("%s.%s names no cell of the branch's shape%s"):format(p.prefix, sub, notes and "" or ", nor any below it")
		end
		kind = "map"
	end
	local note = kind == "cell" and decl.type == "note"
	if notes then
		if not note then return nil, ("%s.%s is no note cell (declared %s)"):format(p.prefix, sub, decl.type) end
		if type(def.read) ~= "function" then return nil, "make is a function" end
	else
		if type(def) ~= "table" or type(def.read) ~= "function" then return nil, "the spec has read()" end
		if def.settle ~= nil or def.same ~= nil then
			return nil, "settle and same are the shape's: declare { type, settle, same } there (or the provider's same)"
		end
		if family ~= (def.list ~= nil) then return nil, "list() goes with a family (a path with *), and only there" end
		if family and type(def.list) ~= "function" then return nil, "list is a function" end
		if note and type(def.diff) ~= "function" then
			return nil, ("%s.%s is a note cell: diff(old, new) makes the notes (or p:Notes)"):format(p.prefix, sub)
		end
		if def.diff ~= nil and not note then return nil, "diff goes with a note cell" end
	end
	local wake, why = P.Wakes(def.wake, family, notes)
	if not wake then return nil, why end
	local probe = { p = p, spec = p.spec, sub = sub, def = def, notes = notes, family = family, kind = kind, note = note,
		wake = wake, members = {}, ls = {}, bad = {}, segs = S.Rest(segs, from) }
	if family then
		local head = table.concat(segs, ".", from, star - 1)
		local tail = table.concat(segs, ".", star + 1, #segs)
		probe.head = head == "" and "" or head .. "."
		probe.tail = tail == "" and "" or "." .. tail
		probe.base = head
	else
		probe.head, probe.tail, probe.base = sub, "", sub
		probe.members[""] = { name = "", root = sub, keys = {}, cells = {}, subs = {}, ls = {}, hooked = true }
	end
	probe.restRead = function(cell) return P.RestRead(probe, cell) end
	probe.tick = function() P.Wake(probe, "every") end
	for _, e in ipairs(wake.events) do probe.ls[#probe.ls + 1] = P.Listener(probe, "event", e) end
	for _, h in ipairs(wake.hooks) do probe.ls[#probe.ls + 1] = P.Listener(probe, "hook", h) end
	for _, f in ipairs(wake.funcs) do probe.ls[#probe.ls + 1] = P.Listener(probe, "func", f) end
	return probe
end

-- the probe takes its place among p's (the one at the same sub before it dies), and starts or rests as p is now
function P.Add(p, probe)
	local rec = P.Rec(p)
	local old = rec.at[probe.sub]
	if old then P.Kill(old) end
	rec.at[probe.sub] = probe
	rec.list[#rec.list + 1] = probe
	P.Wrap(p)
	P.Recheck(p)
	return probe
end

function P.Rec(p)
	local rec = P.of[p]
	if not rec then
		rec = { list = {}, at = {} }
		P.of[p] = rec
	end
	for i = #rec.list, 1, -1 do                         -- (those of a spec before: gone)
		if not P.Current(rec.list[i]) then P.Kill(rec.list[i]) end
	end
	return rec
end

function Provider:Probe(sub, def)
	if def == nil then return P.Remove(self, sub) end
	local probe, err = P.Declare(self, sub, def, false)
	if not probe then error(("p:Probe(sub, spec): %s"):format(err), 2) end
	return P.Add(self, probe)
end

function Provider:Notes(sub, wake, make)
	if wake == nil and make == nil then return P.Remove(self, sub) end
	local probe, err = P.Declare(self, sub, { wake = wake, read = make }, true)
	if not probe then error(("p:Notes(sub, wake, make): %s"):format(err), 2) end
	return P.Add(self, probe)
end

function P.Remove(p, sub)
	local rec = P.of[p]
	local probe = rec and rec.at[sub]
	if probe then P.Kill(probe) end
end

-- the probe of sub (a probe's or a Notes' sub), or a family's whose member sub is ("window.MailFrame"): probe, name
function P.Lookup(p, sub)
	local rec = P.of[p]
	if not rec or type(sub) ~= "string" then return end
	local probe = rec.at[sub]
	if probe and P.Current(probe) then return probe end
	for _, q in ipairs(rec.list) do
		if q.family and P.Current(q) then
			local head, tail = q.head, q.tail
			if sub:sub(1, #head) == head and sub:sub(-#tail) == tail or tail == "" and sub:sub(1, #head) == head then
				local name = sub:sub(#head + 1, #sub - #tail)
				if name:find(P.SEG) then return q, name end
			end
		end
	end
end

function Provider:Poke(sub, by, ...)
	local probe, name = P.Lookup(self, sub)
	if not probe then error(("p:Poke(sub, by): %s is no probe's of the branch %s"):format(ns.Text(sub), self.prefix), 2) end
	by = by == nil and "poke" or ns.Text(by)
	if probe.notes then
		if not probe.live then return false end
		ns.Safe(P.Noted, probe, by, ...)
		return true
	end
	return P.Wake(probe, by, name)
end

function Provider:Sync(sub, by)
	local probe, name = P.Lookup(self, sub)
	if not probe or probe.notes then
		error(("p:Sync(sub, by): %s is no probe's of the branch %s"):format(ns.Text(sub), self.prefix), 2)
	end
	if not probe.live then return false end            -- (at rest its cells are read when they are read)
	by = probe.dirty and not probe.skip and probe.by or (by == nil and "sync" or ns.Text(by))
	if name then
		local m = P.Ensure(probe, name)
		if m then ns.Safe(P.ReadMember, probe, m, by) end
		return true
	end
	if probe.dirty then probe.skip = true end           -- (read now: the frame's read has nothing left to do)
	ns.Safe(P.Read, probe, by, probe.mq, true, false)
	probe.mq = nil
	return true
end

function Provider:Probing(sub)
	local probe = P.Lookup(self, sub)
	return probe ~= nil and probe.live == true
end

-- whether the probe is still of its provider's spec (not one before a hot reload, not of a branch taken back)
function P.Current(probe)
	return not probe.dead and not probe.p.gone and probe.p.spec == probe.spec
end

------------------------------------------------------------------------------------------------------------------------
-- on and off: the provider's spec chained

-- the spec's on, off and read become this file's, which call the spec's own first. Once per spec
function P.Wrap(p)
	local spec = p.spec
	if P.own[spec] then return end
	local own = { on = spec.on, off = spec.off, read = spec.read }
	P.own[spec] = own
	spec.on = function(ext, sub, path, q)
		if own.on then ns.Safe(own.on, ext, sub, path, q) end
		P.Recheck(q or p)
	end
	spec.off = function(ext, sub, path, q, why)
		if own.off then ns.Safe(own.off, ext, sub, path, q, why) end
		if why == "reload" or why == "gone" then P.Bury(q or p, spec) else P.Recheck(q or p, why) end
	end
	spec.read = function(ext, cell, q)
		if own.read then ns.Safe(own.read, ext, cell, q) end
		P.Made(q or p, cell)
	end
end

-- the probes of p's spec `spec` die (the branch is provided again, or taken back)
function P.Bury(p, spec)
	local rec = P.of[p]
	if not rec then return end
	for i = #rec.list, 1, -1 do
		local probe = rec.list[i]
		if probe.spec == spec then P.Kill(probe) end
	end
end

-- each of p's probes runs or rests as p is wanted now. why: off's (the extension went off: "off")
function P.Recheck(p, why)
	local rec = P.of[p]
	if not rec then return end
	local list = {}
	for i, probe in ipairs(rec.list) do list[i] = probe end
	local on = p.ext.active
	for _, probe in ipairs(list) do
		if not P.Current(probe) then
			P.Kill(probe)
		elseif not probe.dead then
			local want = on and p:Wanted(probe.notes and probe.sub or probe.base)
			if want then
				if not probe.live then P.Start(probe) end
			elseif probe.live then
				P.Stop(probe, on and "unwanted" or (why or "off"))
			elseif on then
				P.Rest(probe)
			else
				P.Reset(probe)
			end
		end
	end
end

-- the extension went on or off: Tree.lua's ns.StateLive, then each of its branches with probes as it is now
P.StateLive = ns.StateLive
function ns.StateLive(ext)
	P.StateLive(ext)
	for _, prefix in ipairs(S.providerOrder) do
		local p = S.providers[prefix]
		if p and p.ext == ext and P.of[p] then P.Recheck(p, "off") end
	end
end

function P.Start(probe)
	probe.live, probe.resting = true, false
	for _, l in ipairs(probe.ls) do
		if l.kind == "event" then P.Need(l.target, 1) else P.Install(l) end
	end
	if probe.notes then return end
	P.Unstale(probe)
	P.ReadAll(probe, "seed")
	P.Beat(probe)
end

-- why: "unwanted" (it rests: its cells stale), else the branch is emptied ("off") or goes ("reload", "gone")
function P.Stop(probe, why)
	probe.live = false
	for _, l in ipairs(probe.ls) do
		if l.kind == "event" then P.Need(l.target, -1) end
	end
	if probe.timer then probe.timer:Cancel() end
	if probe.notes then return end
	if why == "unwanted" then
		if probe.note then                                -- (a diff starts from nothing when wanted again)
			for _, m in pairs(probe.members) do m.last = nil end
		end
		P.Rest(probe)
	else
		P.Reset(probe)
	end
end

-- the branch was emptied: nothing is kept of what was written, nothing is stale
function P.Reset(probe)
	probe.resting = false
	for _, m in pairs(probe.members) do
		m.keys, m.last = {}, nil
	end
end

function P.Kill(probe)
	if probe.dead then return end
	if probe.live then P.Stop(probe, "gone") end
	probe.dead = true
	P.Unlisten(probe.ls)
	for _, m in pairs(probe.members) do P.Unlisten(m.ls) end
	local rec = P.of[probe.p]
	if not rec then return end
	if rec.at[probe.sub] == probe then rec.at[probe.sub] = nil end
	for i = #rec.list, 1, -1 do
		if rec.list[i] == probe then table.remove(rec.list, i) end
	end
end

------------------------------------------------------------------------------------------------------------------------
-- at rest: the cells stale, read when read

-- where cell sub-path `sub` lies for the probe: true, the member's name ("" for one not a family), the key in its map
-- (nil: the member's cell itself); nil when it is none of the probe's
function P.Match(probe, sub)
	local head, name, rest = probe.head, "", nil
	if sub:sub(1, #head) ~= head then return end
	if probe.family then
		name, rest = sub:sub(#head + 1):match("^([^.]+)(.*)$")
		if not name then return end
		local tail = probe.tail
		if rest:sub(1, #tail) ~= tail then return end
		rest = rest:sub(#tail + 1)
	else
		rest = sub:sub(#head + 1)
	end
	if probe.kind == "cell" then
		if rest == "" then return true, name end
		return
	end
	if rest:sub(1, 1) == "." and #rest > 1 then return true, name, rest:sub(2) end
end

-- every cell of the probe stale (force: again, also those read since). One with no cell yet makes one to stand for it
-- (an anchor): a snapshot of the branch reads the stale cells it covers
function P.Rest(probe, force)
	if probe.notes or probe.dead or probe.live or not probe.p.ext.active then return end
	if probe.resting and not force then return end
	probe.resting = true
	if probe.note then return end                       -- (a note is never stale)
	local any = false
	for sub, cell in pairs(probe.p.cells) do
		if cell:Type() ~= "note" and P.Match(probe, sub) then
			any = true
			cell:Stale(probe.restRead, "read")
		end
	end
	if not any then P.Anchor(probe) end
end

function P.Anchor(probe)
	local p, root = probe.p, nil
	if probe.family then
		local ok, names = ns.Try(probe.def.list)
		if not ok or type(names) ~= "table" then return end
		for _, name in ipairs(names) do
			local m = P.Ensure(probe, name)
			if m then
				root = m.root
				break
			end
		end
	else
		root = probe.head
	end
	if not root then return end
	local sub = root
	if probe.kind == "map" then
		local key = P.AnchorKey(probe)
		if not key then return end
		sub = root .. "." .. key
	end
	local ok, cell = pcall(p.Cell, p, sub)
	if ok and cell:Type() ~= "note" then cell:Stale(probe.restRead, "read") end
end

-- a key of the map that the shape declares with no "*" of its own (for the anchor), or nil
function P.AnchorKey(probe)
	local segs, n = probe.segs, #probe.segs
	for _, d in ipairs(probe.p.decls) do
		if d.n > n and d.type ~= "note" then
			local hit = true
			for k = 1, d.n do
				local x = d.segs[k]
				if k <= n then
					if x ~= segs[k] and x ~= "*" and segs[k] ~= "*" then hit = false end
				elseif x == "*" then
					hit = false
				end
				if not hit then break end
			end
			if hit then return table.concat(d.segs, ".", n + 1, d.n) end
		end
	end
end

-- a cell a reader made (the spec's read): one of a resting probe's is stale as its others are
function P.Made(p, cell)
	local rec = P.of[p]
	if not rec or not p.ext.active or cell:Type() == "note" then return end
	for _, probe in ipairs(rec.list) do
		if not probe.notes and not probe.live and P.Current(probe) and P.Match(probe, cell.sub) then
			cell:Stale(probe.restRead, "read")
			return
		end
	end
end

-- the cells of a probe that starts are read now: none is stale any more
function P.Unstale(probe)
	for cell in pairs(S.stales) do
		if cell.p == probe.p and P.Match(probe, cell.sub) then S.Fresh(cell) end
	end
end

-- a stale cell of a resting probe is read (Tree.lua's S.Refresh): its value now, and stale again (nothing tells the
-- probe of the next change). One cell: read() alone; a map or a family: all of it, once per frame
-- (Not again while it reads: a cell wanted before its probe starts - the provider's own on reading the branch, as its
-- count is up and P.Recheck not yet run - is refreshed by its cell:Stale() at once, which would read it here again)
function P.RestRead(probe, cell)
	if probe.live or not P.Current(probe) or probe.restReading then return cell:Peek() end
	probe.restReading = true
	local fine, ok, out = pcall(ns.Try, P.RestReadNow, probe, cell)
	if not fine then                                    -- (an error past ns.Try, "script ran too long": no latch left,
		pcall(cell.Stale, cell)                         -- and the cell is read again when next asked)
		probe.restReading = nil
		error(ok, 0)
	end
	probe.restReading = nil
	if not ok then return cell:Peek() end
	return out
end

function P.RestReadNow(probe, cell)
	if probe.kind == "cell" and not probe.family then
		local out = cell:Peek()
		local ok, v = ns.Try(probe.def.read)
		if ok and v ~= S.KEEP then
			if v == S.NONE then v = nil end
			probe.members[""].last, out = v, v
		end
		cell:Stale()
		return out
	end
	local now = GetTime()
	if probe.restAt ~= now then
		probe.restAt = now
		P.ReadAll(probe, "read")
		P.Rest(probe, true)
	else
		cell:Stale()
	end
	return cell:Peek()
end

------------------------------------------------------------------------------------------------------------------------
-- wakes

function P.Wake(probe, by, name)
	if not probe.live then return false end
	probe.skip = nil
	if name then
		local mq = probe.mq
		if not mq then
			mq = {}
			probe.mq = mq
		end
		if not mq[name] then
			mq[name] = true
			mq[#mq + 1] = name
		end
	elseif by == "every" and probe.family then
		probe.present = true
	else
		probe.all = true
	end
	if not probe.dirty then
		probe.dirty, probe.by = true, by
		P.n = P.n + 1
		P.dirty[P.n] = probe
		P.Soon()
	end
	return true
end

-- the frame's reading comes at the next frame
function P.Soon()
	local t = P.timer
	if not t then
		P.timer = Clock:After(0, P.Flush)
	elseif not t:Active() then
		t:Restart(0)
	end
end

-- the next frame: each probe woken is read once (a wake while they are read: the frame after). An error that gets
-- past the protected read (the client's "script ran too long") leaves no latch: the probes not read yet are read at the
-- next frame, still woken as they were
function P.Flush()
	local list, n = P.dirty, P.n
	P.dirty, P.spare, P.n, P.at = P.spare, list, 0, 0
	local ok, err = pcall(P.ReadList, list, n)
	if ok then return end
	for i = P.at + 1, n do
		local probe = list[i]
		list[i] = nil
		P.n = P.n + 1
		P.dirty[P.n] = probe
	end
	if P.n > 0 then P.Soon() end
	error(err, 0)
end

function P.ReadList(list, n)
	for i = 1, n do
		P.at = i
		local probe = list[i]
		list[i] = nil
		local by, mq, all, present, skip = probe.by, probe.mq, probe.all, probe.present, probe.skip
		probe.dirty, probe.by, probe.mq, probe.all, probe.present, probe.skip = false, nil, nil, false, false, nil
		if probe.live and not skip and P.Current(probe) then ns.Safe(P.Read, probe, by, mq, all, present) end
	end
end

-- a probe's read: one not a family as a whole; a family's members woken by name (mq), then all of it (all: list()
-- asked again) or those with a value (present: the beat)
function P.Read(probe, by, mq, all, present)
	if not probe.family then
		P.ReadMember(probe, probe.members[""], by)
		return P.Beat(probe)
	end
	local done = {}
	for i = 1, mq and #mq or 0 do
		local m = P.Ensure(probe, mq[i])
		if m and not done[m] then
			done[m] = true
			P.ReadMember(probe, m, by)
		end
	end
	if all then
		P.ReadAll(probe, by, done)
	elseif present then
		local names = {}
		for name, m in pairs(probe.members) do
			if not done[m] and m.last ~= nil then names[#names + 1] = name end
		end
		table.sort(names)
		for _, name in ipairs(names) do P.ReadMember(probe, probe.members[name], by) end
	end
	P.Beat(probe)
end

-- all of the probe: a family's names asked again; a member it no longer names goes (one batch of gone)
function P.ReadAll(probe, by, done)
	if not probe.family then
		local m = probe.members[""]
		if not (done and done[m]) then P.ReadMember(probe, m, by) end
		return
	end
	local ok, names = ns.Try(probe.def.list)
	if not ok then return end
	if type(names) ~= "table" then names = P.EMPTY end
	local seen = {}
	for _, name in ipairs(names) do
		if type(name) == "string" and not S.IsSecret(name) and not seen[name] then
			seen[name] = true
			local m = P.Ensure(probe, name)
			if m and not (done and done[m]) then
				if done then done[m] = true end
				P.ReadMember(probe, m, by)
			end
		end
	end
	local gone
	for name in pairs(probe.members) do
		if not seen[name] then
			gone = gone or {}
			gone[#gone + 1] = name
		end
	end
	if not gone then return end
	table.sort(gone)
	for _, name in ipairs(gone) do
		local m = probe.members[name]
		P.Apply(probe, m, nil, by)
		P.Unlisten(m.ls)
		probe.members[name] = nil
	end
end

-- a family's member of that name (made, and its hooks installed while the probe runs), or nil for a name that is no
-- path segment
function P.Ensure(probe, name)
	if type(name) ~= "string" or S.IsSecret(name) then return end      -- (a secret value is no table key)
	local m = probe.members[name]
	if not m then
		if probe.bad[name] then return end
		local root = probe.head .. name .. probe.tail
		if not name:find(P.SEG) or not S.Segs(probe.p.dot .. root) then
			probe.bad[name] = true
			return
		end
		if probe.kind == "cell" and not pcall(probe.p.Cell, probe.p, root) then
			probe.bad[name] = true
			return
		end
		m = { name = name, root = root, keys = {}, cells = {}, subs = {}, ls = {} }
		probe.members[name] = m
	end
	if probe.live and not m.hooked then
		m.hooked = true
		for _, h in ipairs(probe.wake.mhooks) do
			local l = P.Listener(probe, "hook", (h:gsub("%$", name)), name)
			m.ls[#m.ls + 1] = l
			P.Install(l)
		end
	end
	return m
end

function P.ReadMember(probe, m, by)
	local ok, v
	if probe.family then ok, v = ns.Try(probe.def.read, m.name, m.last) else ok, v = ns.Try(probe.def.read) end
	if not ok or v == S.KEEP then return end
	if v == S.NONE then v = nil end
	P.Apply(probe, m, v, by)
end

-- the member's value written: one cell (a note: diff of the last and this), or a map as one p:Patch
function P.Apply(probe, m, v, by)
	local p = probe.p
	if probe.kind == "cell" then
		local cell = m.cell
		if not cell or cell.dead then
			cell = p:Cell(m.root)
			m.cell = cell
		end
		local last = m.last
		m.last = v
		if probe.note then
			local ok, d = ns.Try(probe.def.diff, last, v)
			if ok and d ~= nil then cell:Note(d, by) end
		else
			ns.Try(cell.Set, cell, v, by)
		end
		return
	end
	if v ~= nil and type(v) ~= "table" then
		ns.Safe(error, ("%s.%s: read gave a %s, not a map of sub-paths to values"):format(p.prefix, m.root, type(v)), 0)
		return
	end
	local patch, keys, old, now, n = P.patch, m.keys, m.last, {}, 0
	for key, x in pairs(v or P.EMPTY) do
		local sub = P.KeySub(probe, m, key)
		if not sub then
			-- (no cell of the shape: left out)
		elseif x == S.KEEP then
			if keys[key] then
				now[key] = true
				v[key] = old and old[key]
			else
				v[key] = nil
			end
		else
			now[key] = true
			local cell = P.KeyCell(probe, m, key, sub)
			if not cell:Has(x) then
				patch[sub] = x
				n = n + 1
			end
		end
	end
	for key in pairs(keys) do
		if not now[key] then
			local sub = m.subs[key]
			if P.KeyCell(probe, m, key, sub):Peek() ~= nil then
				patch[sub] = S.NONE
				n = n + 1
			end
		end
	end
	m.keys, m.last = now, v
	if n > 0 then ns.Try(p.Patch, p, patch, by) end
	for k in pairs(patch) do patch[k] = nil end
end

-- the sub-path of a member's key (false: the shape has no cell there, or a note cell), made once
function P.KeySub(probe, m, key)
	local sub = m.subs[key]
	if sub ~= nil then return sub end
	sub = false
	if type(key) == "string" then
		local s = m.root .. "." .. key
		local ok, cell = pcall(probe.p.Cell, probe.p, s)
		if ok and cell:Type() ~= "note" then
			sub = s
			m.cells[key] = cell
		end
	end
	m.subs[key] = sub
	return sub
end

function P.KeyCell(probe, m, key, sub)
	local cell = m.cells[key]
	if not cell or cell.dead then
		cell = probe.p:Cell(sub)
		m.cells[key] = cell
	end
	return cell
end

-- the beat (every): while the probe runs; a family's while a member has a value
function P.Beat(probe)
	local every = probe.wake.every
	if not every then return end
	local want = probe.live
	if want and probe.family then
		want = false
		for _, m in pairs(probe.members) do
			if m.last ~= nil then
				want = true
				break
			end
		end
	end
	local t = probe.timer
	if want then
		if not t then
			probe.timer = Clock:Every(every, probe.tick)
		elseif not t:Active() then
			t:Restart()
		end
	elseif t then
		t:Cancel()
	end
end

-- a Notes' wake: make(by, ...) -> the note's data, or nil
function P.Noted(probe, by, ...)
	local ok, data = ns.Try(probe.def.read, by, ...)
	if not ok or data == nil then return end
	local m = probe.members[""]
	local cell = m.cell
	if not cell or cell.dead then
		cell = probe.p:Cell(probe.sub)
		m.cell = cell
	end
	cell:Note(data, by)
end

------------------------------------------------------------------------------------------------------------------------
-- listeners: the events, hooks and functions that wake a probe

function P.Listener(probe, kind, target, member)
	local l = { probe = probe, kind = kind, target = target, by = target, member = member }
	if kind == "event" then
		local list = P.events[target]
		if not list then
			list = {}
			P.events[target] = list
		end
		list[#list + 1] = l
		l.list = list
	end
	return l
end

-- dead: no more wakes (taken out of its list the next time the list is told: P.Fire)
function P.Unlisten(ls)
	for _, l in ipairs(ls) do
		l.dead = true
		P.pending[l] = nil
	end
end

-- a value at a path of fields from _G ("a.b.c"), or nil
function P.Find(path)
	local t = _G
	for seg in path:gmatch("[^.]+") do
		if type(t) ~= "table" then return end
		t = t[seg]
	end
	return t
end

-- a hook's or a function's listener into the one hook of its frame and script (its table and name), made the first
-- time; one whose frame or function is not there yet waits (P.pending: P.Retry)
function P.Install(l)
	if l.on or l.dead or l.failed then return end
	local reg, key, list
	if l.kind == "hook" then
		local path, script = l.target:match("^(.+):(%a+)$")
		local f = P.Find(path)
		if type(f) ~= "table" or type(f.HookScript) ~= "function" then
			P.pending[l] = true
			return
		end
		if type(f.IsForbidden) == "function" and f:IsForbidden() then return P.Fail(l) end
		reg = P.hooks[f]
		if not reg then
			reg = {}
			P.hooks[f] = reg
		end
		key, list = script, reg[script]
		if not list then
			if type(f.HasScript) == "function" and not f:HasScript(script) then return P.Fail(l) end
			list = {}
			if not pcall(f.HookScript, f, script, function(...) P.Fire(list, ...) end) then return P.Fail(l) end
		end
	else
		local path, name = l.target:match("^(.+)%.([%a_][%w_]*)$")
		local t = _G
		if path then t = P.Find(path) else name = l.target end
		if type(t) ~= "table" or type(t[name]) ~= "function" then
			P.pending[l] = true
			return
		end
		reg = P.funcs[t]
		if not reg then
			reg = {}
			P.funcs[t] = reg
		end
		key, list = name, reg[name]
		if not list then
			list = {}
			if not pcall(hooksecurefunc, t, name, function(...) P.Fire(list, ...) end) then return P.Fail(l) end
		end
	end
	reg[key] = list
	list[#list + 1] = l
	l.list, l.on = list, true
	P.pending[l] = nil
end

function P.Fail(l)
	l.failed = true
	P.pending[l] = nil
end

-- the listeners waiting for their frame or function, of the probes that run
function P.Retry()
	for l in pairs(P.pending) do
		if l.dead then P.pending[l] = nil elseif l.probe.live then P.Install(l) end
	end
end

-- a hook, a function or an event came: each listener of a probe that runs wakes it (a Notes': makes its note)
function P.Fire(list, ...)
	local dead = false
	for i = 1, #list do
		local l = list[i]
		if not l or l.dead then
			dead = true
		elseif l.probe.live then
			if l.probe.notes then ns.Safe(P.Noted, l.probe, l.by, ...) else P.Wake(l.probe, l.by, l.member) end
		end
	end
	if dead then
		local j = 0
		for i = 1, #list do
			local l = list[i]
			list[i] = nil
			if l and not l.dead then
				j = j + 1
				list[j] = l
			end
		end
	end
end

-- an event's listeners that run: one more (d = 1) or one fewer (-1); registered while there are any
function P.Need(event, d)
	local c = (P.counts[event] or 0) + d
	P.counts[event] = c
	if P.ALWAYS[event] then return end
	if c == 1 and d > 0 then
		if C_EventUtils and C_EventUtils.IsEventValid and not C_EventUtils.IsEventValid(event) then return end
		pcall(P.frame.RegisterEvent, P.frame, event)
	elseif c == 0 then
		pcall(P.frame.UnregisterEvent, P.frame, event)
	end
end

-- the probes that run, of every branch in the order provided: each woken by `by` (families: only those)
function P.WakeAll(by, families)
	for _, prefix in ipairs(S.providerOrder) do
		local rec = P.of[S.providers[prefix]]
		if rec then
			for _, probe in ipairs(rec.list) do
				if probe.live and not probe.notes and (probe.family or not families) then P.Wake(probe, by) end
			end
		end
	end
end

function P.OnEvent(event, ...)
	if event == "ADDON_LOADED" then
		P.Retry()                                       -- (a load-on-demand panel is there now)
		P.WakeAll(event, true)
	elseif event == "PLAYER_ENTERING_WORLD" then
		P.WakeAll("seed")                               -- (a whole read anew, as at the start: nothing moved just now)
	end
	local list = P.events[event]
	if list then P.Fire(list, ...) end
end

P.frame = CreateFrame("Frame")
P.frame:SetScript("OnEvent", function(_, event, ...) P.OnEvent(event, ...) end)
for event in pairs(P.ALWAYS) do P.frame:RegisterEvent(event) end
