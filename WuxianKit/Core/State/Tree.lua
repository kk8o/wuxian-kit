-- The state tree: one tree in the core of how things are now, and the numbered record of how it changed. ns.State,
-- written S below; not a public interface yet (the core's own parts and the built-in extensions use it; what goes out
-- comes later, through the lab gate).
--
-- Words:
--   path      segments [A-Za-z0-9_]+ joined by ".", at most 8 of them, at most 120 bytes ("" is the root, where a
--             prefix is asked for)
--   cell      the unit: one write, one comparison, one record, one thing to subscribe to. Which paths are cells is
--             what the provider's shape says. A cell's value is plain data (string, number, boolean, a table of those);
--             a cell with no value is not on the tree (false is a value). A table handed to the tree is the tree's from
--             then on: neither the provider nor a reader changes it
--   signal    a quantity that moves all the time (a position, a facing): no cell, never recorded; read when asked,
--             or on a subscriber's own beat (S:Tick)
--   provider  the extension code that owns a branch and writes it: ext:Provide(prefix, spec)
--   record    { seq, t, by, cause?, path, to } a write, { ..., gone = true } the value went, { ..., note = data }
--             something happened at the cell; those of one p:Patch also carry batch = the seq of its first. t is
--             GetTime() (the same within a frame: the order is seq's). by is a string (a function's, a game event's, a
--             machine event's name), cause the seq of the record that led to it
--
-- A provider:
--   local p = ext:Provide("ui", {
--       title = L"UI", doc = "...",
--       shape = {                                       -- sub-path -> type, or { type, settle?, depth?, same? }
--           popup = "string",                           -- one cell
--           ["window.*.open"] = "boolean",              -- * stands for one segment
--           ["window.*.state.*"] = "table",
--           hover = { type = "table", settle = 0.15 },  -- written once it has stayed 0.15 s
--           message = "note",                           -- takes notes only
--       },
--       on = function(ext, sub, path, p) end,           -- a prefix of the branch is wanted, by the first who wants it
--       off = function(ext, sub, path, p, why) end,     -- and no longer (sub "": the whole branch; p: the provider)
--       read = function(ext, cell, p) end,              -- optional: a reader named a cell that was not there yet
--       same = function(a, b, sub) end,                 -- optional: whether two tables are the same value
--   })
--   off's why: "unwanted" (the last who wanted it is gone), or the branch itself goes while it is still wanted: "off"
--   (its extension went off), "reload" (provided again: this is the old spec's off), "gone" (taken back): the words
--   that are the by of the records the values go with.
--   read: S:Get, a condition, a snapshot of one cell or anything else that looks a path up (S.Resolve) made a cell
--   the shape declares and the provider never touched. The tree asks nobody for a value: a provider whose cells are
--   read on demand marks the new one stale here (cell:Stale), or writes it. A cell made for a reader that keeps
--   nothing (S:Look: a capability's answer) and left without a value is dropped again, its handle dead: the provider
--   does not keep the handle read gave it, and asks p:Cell when it has something to write.
--   Types: string, number, boolean, table, any, note. No cell may lie inside another. One provider for a prefix: an
--   extension that provides a prefix again replaces its own (as a hot reload does): the old spec's off, every value of
--   the branch gone, the cells the new shape no longer has dead, then the new spec's on; the provider and the cells it
--   still has are the same objects. A prefix above or below one provided is an error.
--   Whose a branch is goes by its first segment: kit, sm and lab are the core's (the extension kit), ui is the guide's
--   (the extension guide), any other is the extension's of that id; a branch that is not the extension's own to
--   provide is an error.
--   ext:Provide(prefix, nil) takes it back. While its extension is off the branch is empty (the values go when it
--   goes off, off is called for what was wanted) and writes are not taken; on again, on is called for what is wanted
--   and the provider writes its branch anew.
--   p:Cell(sub) -> cell                     the cell's handle (the same each time): hold it where writes are frequent
--   cell:Set(value, by, cause) -> changed   nil or S.NONE: no value. Nothing happens when it is the value there
--                                           (scalars by ==; tables compared through, to the cell's depth, or by the
--                                           cell's or the provider's same). A secret value is kept as { secret = true }
--                                           (S.SECRET), judged here, before anything is compared. A value of another
--                                           type than declared is an error. A cell that settles answers false: the
--                                           value is written once it stayed that long (what came between is not kept)
--   cell:Note(data, by, cause) -> seq       something happened; no value changes. false when nobody records it
--   cell:Stale(read, by)                    the value may have changed and was not read: read(cell) gives it when
--                                           someone reads the cell or starts to want it (at once while it is wanted)
--   cell:Get(), cell:Wanted(), cell.path    its value (read first when stale); whether it is recorded now
--   cell:Peek(), cell:Type()                the value kept, as it is (a stale cell is not read); its declared type
--   cell:Has(value) -> same                 whether value is what the cell has (as cell:Set would find it: nothing to
--                                           write). value is not changed and not kept: asked before a table is copied
--                                           for the tree. false for a cell with a same of its own
--   p:Set(sub, value, by, cause), p:Note(sub, data, by, cause), p:Stale(sub, read, by)   the same by sub-path
--   p:Patch({ [sub] = value or S.NONE }, by, cause) -> how many changed     several cells as one batch: their records
--                                           are numbered in a row (by sub-path) and carry batch (p.NONE is S.NONE)
--   p:Signal(sub, { read = fn })            a signal (nil takes it back)
--   p:Wanted(sub)                           whether anyone wants sub, something in it or above it now
--   p:Each(fn, a)                           fn(cell, a) for each cell the branch has now (fn makes no cell)
--   p:Is(spec)                              whether spec is the provider's spec now (false once the branch was provided
--                                           again or taken back: what a file's earlier run asks before it goes on)
--
-- Reading (S:Get and the like give the tree's own tables: not to be changed):
--   S:Get(path)                 the value now: a cell's, a field inside a cell's table (more segments), a signal's
--   S:Cell(path) -> reader      reader:Get(), reader.path: for what is read often (the path is looked up once)
--   S:Snapshot(prefix, depth) -> copy, seq     the branch as plain data of the caller's own (signals left out); below
--                               depth levels of tables a table is { more = true }
--   S:Changes(since, prefixes) -> { seq, epoch, items, lost?, reset? }     the records after since under those
--                               prefixes (one, a list, or nil for all); lost: how many more changed there and are not
--                               kept (not recorded, or pushed out of the ring of 1,000); a since above seq is another
--                               session's: read from 0, reset = true. items are the ring's own records
--   S:Changes(since, prefixes, pager)          the same, stopping where the pager (ns.Pager, Bridge.lua) takes no
--                               more: more = true, seq the last item's, lost only up to it (the rest: read from seq)
--   S.seq, S.epoch             the last number given; the session (time() at load: numbers start again at a reload)
--
-- Subscribing:
--   S:On(prefix, fn(rec, from, more), opts) -> token    each record at or under prefix (or of the cell prefix lies
--                               in); from is the value before; more: the record is one of a batch (p:Patch) and
--                               another of that batch is still to be told (to this subscriber or another): the tree
--                               is as the whole batch left it, so what is judged over several cells is judged when
--                               more is false. opts.passive: hears what others make recorded only
--   S:Tick(path, seconds, fn(value)) -> token     a signal, read every seconds while subscribed
--   S:Lease(prefix, seconds, who) -> seq, token   no callback: the branch is recorded for that long (again: longer;
--                               0: no longer), for a reader outside
--   S:Hold(prefix, who) -> token                  the same without an end (a wait or a watch under way, Wait.lua,
--                               needs none: it subscribes to the cells of its condition)
--   S:Off(token)                                  (a watch's token too: S:Watch, Wait.lua)
--
-- Recorded on demand: a cell is recorded only while a subscription (not passive), a lease or a hold wants a prefix
-- that covers it. Unrecorded, its value still follows, no record is made and nobody is told; a stretch of such
-- changes of one cell takes one seq of its own with no record, so that a reader from before it is told lost. A prefix
-- wanted by its first (a tick counts, a passive subscription does not) calls the provider's on, by its last off.
--
-- A write is at once, the telling is queued: when Set returns, Get gives the new value and the record is in the ring;
-- the subscribers are told in seq order, and a write made while they are told is told after this round, never inside
-- it. So when a subscriber gets a record the tree may be further already: the value of that moment is rec.to. A record
-- goes to those subscribed when it was written. Each callback runs through ns.Safe.
--
-- For the parts built on it (conditions, waits, machines):
--   S.Resolve(path) -> node, rest, kind    kind "cell" or "signal"; rest: the segments inside the value, or nil. A
--                               cell declared and not written yet is made (the provider's read hears of it). nil,
--                               why when the path names neither
--   S:Look(path) -> true, value            the same read for one who keeps nothing (a capability's answer): a cell
--                               that is not there is not made, unless its provider has a read (which may give it a
--                               value), and then it is not kept when it has none. nil, why when the path names neither
--   S.Locate(path) -> p, sub, rest, decl   where the shapes say the path leads, nothing made (a signal: p, nil, rest,
--                               the signal); nil, why
--   S.Read(node, rest, kind)    the value there now
--   S:Shape(path) -> { kind, type, settle?, cell, rest?, branch }   what the shape says of it; nil, why
--   S:Count(), S:At(i) -> rec, from    the ring, 1 the oldest; S:Place(since): the place of the first record after
--                               since (Count() + 1: none); S:Lost(since, prefixes): as Changes' lost (0: none)
--   S:Told() -> seq             the seq, as handed out: a reader that keeps S.seq to read from later takes it here, so
--                               that an unrecorded change after it takes a new number
--   S.gen                       goes up when a provider or a signal is registered, replaced or taken back: a kept node
--                               is looked up again (node.dead says a cell is no more); ns.OnChange hears "provider", p
--                               each time
--   S.ROOTS                     first segment -> the id of the extension that provides under it (the others: their own)
--   S.audit                     nil in the game; a test harness sets audit(cell, value) to check every value taken
-- Everything hangs on tables (no pile of file-level locals: Lua 5.1 lets a function have 200 locals and 60 upvalues).
local _, ns = ...
local Clock = ns.Clock

local S = {
	NONE = setmetatable({}, { __tostring = function() return "S.NONE" end }),
	SECRET = { secret = true },
	EMPTY = {},
	RING = 1000,                 -- records kept
	LOG = 256,                   -- stretches of unrecorded changes kept one by one (older ones: summed per cell)
	DEPTH = 8,                   -- how deep tables are compared and looked through for secret values
	PATH_SEGS = 8, PATH_BYTES = 120,
	BUDGET = 5000,               -- records told in one round; more wait for the next frame
	TYPES = { string = true, number = true, boolean = true, table = true, any = true, note = true },
	ROOTS = { kit = "kit", sm = "kit", lab = "kit", ui = "guide" },
	seq = 0, told = 0, epoch = time and time() or 0, gen = 0, ver = 0, token = 0, dmax = 0, gmax = 0,
	providers = {}, providerOrder = {},      -- prefix -> provider; the prefixes as registered
	cells = {}, signals = {}, readers = {},  -- path -> cell, signal, reader
	subs = {}, wants = {},                   -- the subscriptions (S:On) and what is wanted, in the order they came
	tokens = {}, leases = {}, stales = {},   -- token -> what it stands for; who|prefix -> lease; cell -> true
	owned = {}, offs = {},                   -- extension -> what it holds (S.Own); those told when one goes off (S.OnOff)
	ring = { items = {}, froms = {}, head = 1, count = 0 },
	log = { items = {}, head = 1, n = 0 }, orphan = { dn = 0, dseq = 0, gn = 0, gseq = 0 },
	queue = { rec = {}, from = {}, subs = {}, n = 0, done = 0 },
	held = {},                               -- the followers that keep a batch until its last record is told (Wait.lua)
	scratch = { subs = {}, cells = {}, vals = {} },
}
ns.State = S
S.IsSecret = issecretvalue or function() return false end

local Provider, Cell, Reader = { NONE = S.NONE }, {}, {}
Provider.__index, Cell.__index, Reader.__index = Provider, Cell, Reader
S.meta = { Provider = Provider, Cell = Cell, Reader = Reader }

------------------------------------------------------------------------------------------------------------------------
-- paths

-- a path's segments, or nil and why not; star: "*" is a segment too (a shape's key). "" has none
function S.Segs(path, star)
	if type(path) ~= "string" then return nil, "a path is a string" end
	if #path > S.PATH_BYTES then return nil, ("a path is at most %d bytes"):format(S.PATH_BYTES) end
	local segs, n = {}, 0
	if path == "" then return segs end
	for seg in (path .. "."):gmatch("([^.]*)%.") do
		if not (seg:find("^[A-Za-z0-9_]+$") or (star and seg == "*")) then
			return nil, ("%q is no path: segments of letters, digits and _, joined by ."):format(path)
		end
		n = n + 1
		segs[n] = seg
	end
	if n > S.PATH_SEGS then return nil, ("%q is no path: at most %d segments"):format(path, S.PATH_SEGS) end
	return segs
end

-- whether prefix (pdot: with a "." after it) is path, lies above it or inside it (dot: path with a "." after it)
function S.Covers(prefix, pdot, path, dot)
	if prefix == "" or prefix == path then return true end
	return path:find(pdot, 1, true) == 1 or prefix:find(dot, 1, true) == 1
end

-- prefixes as asked (one, a list, nil) -> a list of { prefix, dot }, or nil for all
function S.Prefixes(prefixes)
	if type(prefixes) == "string" then prefixes = { prefixes } end
	if type(prefixes) ~= "table" or #prefixes == 0 then return nil end
	if prefixes.made then return prefixes end                   -- (made here before)
	local want = { made = true }
	for _, prefix in ipairs(prefixes) do
		if prefix == "" then return nil end
		if type(prefix) == "string" then want[#want + 1] = { prefix = prefix, dot = prefix .. "." } end
	end
	return want
end

function S.Among(want, path, dot)
	if not want then return true end
	for i = 1, #want do
		local w = want[i]
		if S.Covers(w.prefix, w.dot, path, dot) then return true end
	end
	return false
end

------------------------------------------------------------------------------------------------------------------------
-- values

-- a table as the tree keeps it: a secret value in it is S.SECRET (in place: the table is the tree's)
function S.Clean(t, depth)
	for k, v in pairs(t) do
		if S.IsSecret(v) then
			t[k] = S.SECRET
		elseif type(v) == "table" and v ~= S.SECRET and depth < S.DEPTH then
			S.Clean(v, depth + 1)
		end
	end
end

function S.Guard(v)
	if S.IsSecret(v) then return S.SECRET end
	if type(v) == "table" and v ~= S.SECRET then S.Clean(v, 1) end
	return v
end

-- whether two values are the same plain data, tables compared through for depth levels (below: by identity)
function S.Same(a, b, depth)
	if a == b then return true end
	if type(a) ~= "table" or type(b) ~= "table" or depth <= 0 then return false end
	for k, v in pairs(a) do
		local w = b[k]
		if v ~= w and not (type(v) == "table" and type(w) == "table" and S.Same(v, w, depth - 1)) then return false end
	end
	for k in pairs(b) do
		if a[k] == nil then return false end
	end
	return true
end

-- whether v, as the tree would keep it (a secret value in it: S.SECRET), is the value kept. v is another's table and
-- is not changed (S.Take would): what a provider asks before it copies a table for the tree (cell:Has)
function S.Alike(kept, v, depth)
	if S.IsSecret(v) then return kept == S.SECRET end
	if kept == v then return true end
	if type(kept) ~= "table" or type(v) ~= "table" or depth <= 0 then return false end
	for k, x in pairs(v) do
		if not S.Alike(kept[k], x, depth - 1) then return false end
	end
	for k in pairs(kept) do
		local x = v[k]
		if not S.IsSecret(x) and x == nil then return false end
	end
	return true
end

-- whether a and b are the same value of the cell
function S.Equal(cell, a, b)
	if a == b then return true end
	if type(a) ~= "table" or type(b) ~= "table" then return false end
	local d = cell.decl
	local same = d.same or cell.p.spec.same
	if same then
		local ok, yes = ns.Try(same, a, b, cell.sub)
		return ok and yes and true or false
	end
	return S.Same(a, b, d.depth or S.DEPTH)
end

-- a value as the cell takes it: true and the value (nil: none), or false and why not
function S.Take(cell, value)
	local want = cell.decl.type
	if want == "note" then return false, ("%s takes notes only (cell:Note)"):format(cell.path) end
	if S.IsSecret(value) then return true, S.SECRET end          -- (before anything: a secret value is not even compared with nil)
	if value == nil or value == S.NONE then return true, nil end
	local t = type(value)
	if t == "table" then
		if value ~= S.SECRET then S.Clean(value, 1) end
	elseif t ~= "string" and t ~= "number" and t ~= "boolean" then
		return false, ("%s: a state value is plain data, not a %s"):format(cell.path, t)
	end
	if want ~= "any" and t ~= want and value ~= S.SECRET then
		return false, ("%s is declared %s, not %s"):format(cell.path, want, t)
	end
	if S.audit then S.audit(cell, value) end
	return true, value
end

------------------------------------------------------------------------------------------------------------------------
-- the record: a ring of RING records (froms beside it: the value before, kept for replays and the subscribers, not
-- part of a record), and what is lost to a reader: the stretches of unrecorded changes (the last LOG of them one by
-- one, { seq, n, cell }), and per cell what is summed: the older stretches (cell.gn changes, the last numbered
-- cell.gseq) and the records pushed out of the ring (cell.dn of them, the last numbered cell.dseq). The count is
-- right for a reader that keeps up; one far behind (further than the ring and the LOG stretches reach) is told no
-- fewer than it lost, and never none

function S.Fold(cell, seq, n, k)
	local to = (cell and not cell.dead) and cell or S.orphan
	local kn, kseq, kmax = k .. "n", k .. "seq", k .. "max"
	to[kn] = (to[kn] or 0) + n
	if seq > (to[kseq] or 0) then to[kseq] = seq end
	if seq > S[kmax] then S[kmax] = seq end
end

-- a change of a cell that is not recorded. A stretch of them is one seq with no record; a new one once that seq may
-- be known (a record was made since, or the seq was handed out: S.told)
function S.Unrecorded(cell)
	local e = cell.gap
	if e and e.cell == cell and e.seq > S.told then
		e.n = e.n + 1
		return
	end
	local seq, L = S.seq + 1, S.log
	S.seq = seq
	if L.n < S.LOG then
		L.n = L.n + 1
		e = { seq = seq, n = 1, cell = cell }
		L.items[(L.head + L.n - 2) % S.LOG + 1] = e
	else
		e = L.items[L.head]                             -- the oldest: summed into its cell, its table used again
		S.Fold(e.cell, e.seq, e.n, "g")
		L.head = L.head % S.LOG + 1
		e.seq, e.n, e.cell = seq, 1, cell
	end
	cell.gap = e
end

-- a new record of the cell, numbered
function S.Record(cell, by, cause)
	local seq = S.seq + 1
	S.seq, S.told = seq, seq
	local rec = { seq = seq, t = GetTime(), by = by, cause = cause, path = cell.path }
	local batch = S.batch
	if batch then
		if batch == 0 then
			batch = seq
			S.batch = seq
		end
		rec.batch = batch
	end
	return rec
end

-- the record into the ring, and into the queue for those subscribed to the cell now
function S.Push(rec, from, cell)
	local R = S.ring
	local i
	if R.count < S.RING then
		R.count = R.count + 1
		i = (R.head + R.count - 2) % S.RING + 1
	else
		i = R.head                                      -- over the oldest
		local old = R.items[i]
		S.Fold(S.cells[old.path], old.seq, 1, "d")
		R.head = i % S.RING + 1
	end
	R.items[i], R.froms[i] = rec, from
	local subs = cell.subs
	if subs[1] then
		local q = S.queue
		local n = q.n + 1
		q.n, q.rec[n], q.from[n], q.subs[n] = n, rec, from, subs
	end
end

-- tells the queued records, in order. One at a time: called while it runs (a subscriber wrote) it returns, and the
-- round under way tells the new record after the ones before it. An error that gets past the subscribers' own
-- protection (the client's "script ran too long" does) leaves nothing shut: the latch is open again, the records not
-- told yet are told at the next frame, and the error goes on to whoever wrote
function S.Flush()
	if S.delivering then return end
	local q = S.queue
	if q.done == q.n then return end
	S.delivering = true
	local ok, err = pcall(S.Tell, q)
	S.delivering = false
	local rest = q.done < q.n
	if rest then
		if S.later then S.later:Restart(0) else S.later = Clock:After(0, S.Flush) end
	else
		q.n, q.done = 0, 0
	end
	if not ok then error(err, 0) end
	if rest then
		-- subscribers that answer each record with a write never end: the rest at the next frame, and it is said
		ns.Safe(error, ("WuxianKit state: more than %d records told in one round (subscribers that write in answer to "
			.. "each other?); the rest at the next frame"):format(S.BUDGET), 0)
	end
end

-- one round of the telling: at most BUDGET records
function S.Tell(q)
	local budget = S.BUDGET
	while q.done < q.n and budget > 0 do
		budget = budget - 1
		local i = q.done + 1
		q.done = i
		local rec, from, subs = q.rec[i], q.from[i], q.subs[i]
		q.rec[i], q.from[i], q.subs[i] = nil, nil, nil
		-- more: the next record to tell is of the same batch (a batch's records are queued in a row, all of them
		-- before any is told)
		local batch = rec.batch
		local more = batch ~= nil and i < q.n and q.rec[i + 1].batch == batch
		for j = 1, #subs do
			local s = subs[j]
			if not s.dead then ns.Safe(s.fn, rec, from, more) end
		end
		if not more and S.held[1] then S.Batched() end      -- (the waits and watches that kept a batch judge it: Wait.lua)
	end
end

function S:Count() return S.ring.count end

-- the record at place i of the ring (1: the oldest), and the value before it
function S:At(i)
	local R = S.ring
	local at = (R.head + i - 2) % S.RING + 1
	return R.items[at], R.froms[at]
end

-- the place of the first record after seq `since` (Count() + 1: none): the seqs grow, halved
function S:Place(since)
	local R = S.ring
	local items, head, lo, hi = R.items, R.head, 1, R.count + 1
	while lo < hi do
		local mid = math.floor((lo + hi) / 2)
		if items[(head + mid - 2) % S.RING + 1].seq > since then hi = mid else lo = mid + 1 end
	end
	return lo
end

function S:Told()
	S.told = S.seq
	return S.seq
end

-- how many changes after `since` under the prefixes are not kept (0: none)
function S:Lost(since, prefixes)
	local want, lost, L = prefixes, 0, S.log
	if not (type(want) == "table" and want.made) then want = S.Prefixes(want) end
	for i = 1, L.n do
		local e = L.items[(L.head + i - 2) % S.LOG + 1]
		if e.seq > since and S.Among(want, e.cell.path, e.cell.dot) then lost = lost + e.n end
	end
	if S.gmax > since then                              -- the stretches summed: all of a cell's when any is after since
		for path, cell in pairs(S.cells) do
			if cell.gseq and cell.gseq > since and S.Among(want, path, cell.dot) then lost = lost + cell.gn end
		end
		if S.orphan.gseq > since then lost = lost + S.orphan.gn end
	end
	if S.dmax > since then
		-- the records out of the ring: a cell's are numbered up to its dseq, each with a seq of its own, so no more of
		-- them are after since than dseq - since; and no more in all than the seqs between since and the oldest kept
		local out = 0
		for path, cell in pairs(S.cells) do
			if cell.dseq and cell.dseq > since and S.Among(want, path, cell.dot) then
				out = out + math.min(cell.dn, cell.dseq - since)
			end
		end
		if S.orphan.dseq > since then out = out + math.min(S.orphan.dn, S.orphan.dseq - since) end
		local R = S.ring
		lost = lost + math.min(out, R.items[R.head].seq - 1 - since)
	end
	return lost
end

function S:Changes(since, prefixes, pager)
	since = math.max(0, tonumber(since) or 0)
	local out = { seq = S.seq, epoch = S.epoch, items = {} }
	S.told = S.seq
	if since > S.seq then since, out.reset = 0, true end
	local want = S.Prefixes(prefixes)
	local R, items, n, known = S.ring, out.items, 0, {}
	for i = S:Place(since), R.count do
		local rec = R.items[(R.head + i - 2) % S.RING + 1]
		local path = rec.path
		local hit = not want or known[path]
		if hit == nil then
			hit = S.Among(want, path, path .. ".")
			known[path] = hit
		end
		if hit then
			if pager and not pager:Takes(rec) then
				out.more = true
				break
			end
			n = n + 1
			items[n] = rec
		end
	end
	local lost = S:Lost(since, want)
	if out.more then                                    -- (those after the last one given: the next read's)
		out.seq = items[n].seq
		lost = math.max(0, lost - S:Lost(out.seq, want))
	end
	if lost > 0 then out.lost = lost end
	return out
end

------------------------------------------------------------------------------------------------------------------------
-- cells

-- the cell's subscriptions and whether it is recorded, as things are wanted now (cell.ver is S.ver while they are: S.Unmatch);
-- a new list each time: the queue holds the one a record was written under
function S.Match(cell)
	local path, dot, subs, n, rec = cell.path, cell.dot, nil, 0, false
	local all = S.subs
	for i = 1, #all do
		local s = all[i]
		if S.Covers(s.prefix, s.dot, path, dot) then
			subs = subs or {}
			n = n + 1
			subs[n] = s
		end
	end
	all = S.wants
	for i = 1, #all do
		local w = all[i]
		if w.rec and S.Covers(w.prefix, w.dot, path, dot) then
			rec = true
			break
		end
	end
	cell.subs, cell.rec, cell.ver = subs or S.EMPTY, rec, S.ver
end

function S.Fresh(cell)
	cell.stale = nil
	S.stales[cell] = nil
end

-- the value into the cell (nil: none): whether it changed. The record is made and queued; the caller tells (S.Flush)
function S.Commit(cell, value, by, cause)
	local old = cell.v
	if S.Equal(cell, old, value) then return false end
	cell.v = value
	if cell.ver ~= S.ver then S.Match(cell) end
	if not cell.rec then
		S.Unrecorded(cell)
		return true
	end
	local rec = S.Record(cell, by, cause)
	if value == nil then rec.gone = true else rec.to = value end
	S.Push(rec, old, cell)
	return true
end

-- a cell that settles: the value waits (cell.pend, cell.pv) until it has stayed `seconds`; one timer per cell
function S.Settle(cell, value, by, cause, seconds)
	if cell.pend then
		if S.Equal(cell, cell.pv, value) then return false end        -- what waits already: its time goes on
		if S.Equal(cell, cell.v, value) then                          -- back at the value there: nothing waits
			cell.pend, cell.pv, cell.pby, cell.pcause = nil, nil, nil, nil
			cell.timer:Cancel()
			return false
		end
	elseif S.Equal(cell, cell.v, value) then
		return false
	end
	cell.pend, cell.pv, cell.pby, cell.pcause = true, value, by, cause
	if cell.timer then
		cell.timer:Restart(seconds)
	else
		cell.timer = Clock:After(seconds, function() S.Settled(cell) end)
	end
	return false
end

function S.Settled(cell)
	if not cell.pend then return end
	local value, by, cause = cell.pv, cell.pby, cell.pcause
	cell.pend, cell.pv, cell.pby, cell.pcause = nil, nil, nil, nil
	if S.Commit(cell, value, by, cause) then S.Flush() end
end

function S.Unsettle(cell)
	if not cell.pend then return end
	cell.pend, cell.pv, cell.pby, cell.pcause = nil, nil, nil, nil
	cell.timer:Cancel()
end

-- a write that is not taken because the provider's extension is not on yet (a file's body runs before it is: a
-- frame for another addon's extension): said once for the branch, in the core's log (part "state"). One the player
-- switched off is not on by intent: nothing is said
function S.Early(p)
	if p.early or p.gone or p.ext.active or not ns.IsOn(p.ext.id) then return end
	p.early = true
	ns.Log(("state: a write to the branch %s was not taken: its extension %s is not on yet (a file's body runs before it "
		.. "is; write in the extension's setup, or when the branch is wanted: the spec's on)"):format(p.prefix, p.ext.id),
		"state", { what = "early", branch = p.prefix })
end

function S.Write(cell, value, by, cause, level)
	if cell.dead or not cell.p.ext.active then
		if not cell.dead then S.Early(cell.p) end
		return false
	end
	local ok, v = S.Take(cell, value)
	if not ok then error(v, level) end
	if cell.stale then S.Fresh(cell) end
	local settle = cell.decl.settle
	if settle then
		S.Settle(cell, v, by, cause, settle)
		return false
	end
	if not S.Commit(cell, v, by, cause) then return false end
	S.Flush()
	return true
end

-- a stale cell read. direct: someone asked (written at once, also where the cell settles); not direct: the provider
-- said stale while the cell is wanted (as any write)
function S.Refresh(cell, direct)
	S.Fresh(cell)
	if cell.dead or not cell.p.ext.active then return end
	local ok, value = ns.Try(cell.read, cell)
	if not ok then return end
	local by = cell.staleBy or "stale"
	if not direct then
		ns.Try(S.Write, cell, value, by, nil, 0)
		return
	end
	local took, v = S.Take(cell, value)
	if not took then
		ns.Safe(error, v, 0)
		return
	end
	S.Unsettle(cell)
	if S.Commit(cell, v, by) then S.Flush() end
end

function Cell:Set(value, by, cause)
	local changed = S.Write(self, value, by, cause, 3)
	return changed
end

function Cell:Note(data, by, cause)
	if self.dead or not self.p.ext.active then
		if not self.dead then S.Early(self.p) end
		return false
	end
	data = S.Guard(data)                                -- (first: a secret value is not even compared with nil)
	if data == nil then data = true end
	if S.audit then S.audit(self, data) end
	if self.ver ~= S.ver then S.Match(self) end
	if not self.rec then
		S.Unrecorded(self)
		return false
	end
	local rec = S.Record(self, by, cause)
	rec.note = data
	S.Push(rec, nil, self)
	S.Flush()
	return rec.seq
end

function Cell:Stale(read, by)
	if read ~= nil and type(read) ~= "function" then error("cell:Stale(read, by): read is a function", 2) end
	if self.decl.type == "note" then error(("%s takes notes only (cell:Note)"):format(self.path), 2) end
	self.read = read or self.read
	if not self.read then error("cell:Stale(read, by): read is given the first time", 2) end
	if self.dead or not self.p.ext.active then return end
	if by ~= nil then self.staleBy = by end
	if self.ver ~= S.ver then S.Match(self) end
	if self.rec then
		S.Refresh(self, false)
	elseif not self.stale then
		self.stale = true
		S.stales[self] = true
	end
end

function Cell:Get()
	if self.stale then S.Refresh(self, true) end
	return self.v
end

function Cell:Wanted()
	if self.ver ~= S.ver then S.Match(self) end
	return self.rec
end

function Cell:Peek() return self.v end
function Cell:Type() return self.decl.type end

function Cell:Has(value)
	local d = self.decl
	if d.same or self.p.spec.same then return false end       -- (its own comparison: only a write tells)
	return S.Alike(self.v, value, d.depth or S.DEPTH)
end

------------------------------------------------------------------------------------------------------------------------
-- providers

-- a shape as the tree reads it: the declarations { key, segs, n, stars, type, settle, depth, same }, those with fewer
-- "*" first (a.b before a.*); or nil and why not. segs: how many segments the provider's prefix has
function S.Decls(shape, segs)
	if type(shape) ~= "table" then return nil, "shape is a table (sub-path -> type)" end
	local decls = {}
	for key, v in pairs(shape) do
		local ks, err = S.Segs(key, true)
		if not ks or #ks == 0 then return nil, ("shape: %s"):format(err or "a key is a sub-path") end
		if segs + #ks > S.PATH_SEGS then return nil, ("shape: %s is deeper than %d segments"):format(key, S.PATH_SEGS) end
		local d = { key = key, segs = ks, n = #ks, stars = 0 }
		if type(v) == "table" then
			d.type, d.settle, d.depth, d.same = v.type, v.settle, v.depth, v.same
		else
			d.type = v
		end
		if not S.TYPES[d.type] then
			return nil, ("shape: %s is of type string, number, boolean, table, any or note"):format(key)
		end
		if d.settle ~= nil and not (ns.Finite(d.settle) and d.settle > 0) then
			return nil, ("shape: %s's settle is seconds above 0"):format(key)
		end
		if d.depth ~= nil and not (ns.Finite(d.depth) and d.depth >= 1) then
			return nil, ("shape: %s's depth is 1 or more"):format(key)
		end
		if d.same ~= nil and type(d.same) ~= "function" then return nil, ("shape: %s's same is a function"):format(key) end
		if d.type == "note" and d.settle then return nil, ("shape: %s takes notes, which do not settle"):format(key) end
		for _, s in ipairs(ks) do
			if s == "*" then d.stars = d.stars + 1 end
		end
		decls[#decls + 1] = d
	end
	table.sort(decls, function(a, b)
		if a.stars ~= b.stars then return a.stars < b.stars end
		return a.key < b.key
	end)
	for i = 1, #decls do                                -- no cell inside another
		for j = 1, #decls do
			local a, b = decls[i], decls[j]
			if a.n < b.n then
				local inside = true
				for k = 1, a.n do
					local x, y = a.segs[k], b.segs[k]
					if x ~= "*" and y ~= "*" and x ~= y then
						inside = false
						break
					end
				end
				if inside then return nil, ("shape: %s lies inside %s (a cell holds no cells)"):format(b.key, a.key) end
			end
		end
	end
	return decls
end

-- the declaration that the segments of a whole path name from place `from` on: by all of them (exact), or by the
-- first of them (the rest leads into the cell's value)
function S.Decl(decls, segs, from, exact)
	local left = #segs - from + 1
	for i = 1, #decls do
		local d = decls[i]
		if d.n == left or (not exact and d.n < left) then
			local ds, hit = d.segs, true
			for j = 1, d.n do
				local s = ds[j]
				if s ~= "*" and s ~= segs[from + j - 1] then
					hit = false
					break
				end
			end
			if hit then return d end
		end
	end
end

-- the first declaration that the segments from place `from` on name, lie above or lead into (as far as both go, they
-- agree), or nil
function S.Under(decls, segs, from)
	local left = #segs - from + 1
	for i = 1, #decls do
		local d = decls[i]
		local ds, hit = d.segs, true
		for k = 1, math.min(d.n, left) do
			local x = ds[k]
			if x ~= "*" and x ~= segs[from + k - 1] then
				hit = false
				break
			end
		end
		if hit then return d end
	end
end

-- p's cell at sub (made when it is not there), or nil and why not
function S.CellOf(p, sub)
	local cell = p.cells[sub]
	if cell then
		if cell.made then cell.made = nil end           -- (asked for by its provider: kept, S.Unmake)
		return cell
	end
	if p.gone then return nil, ("the state branch %s was taken back"):format(p.prefix) end
	if type(sub) ~= "string" or sub == "" then return nil, ("%s: a cell's sub-path is a string"):format(p.prefix) end
	local path = p.dot .. sub
	local segs, err = S.Segs(path)
	if not segs then return nil, err end
	local d = S.Decl(p.decls, segs, #p.segs + 1, true)
	if not d then return nil, ("%s is not a cell of the state branch %s (its shape does not have it)"):format(path, p.prefix) end
	cell = setmetatable({ path = path, dot = path .. ".", sub = sub, p = p, decl = d, subs = S.EMPTY, rec = false,
		ver = -1 }, Cell)
	p.cells[sub] = cell
	S.cells[path] = cell
	return cell
end

function Provider:Cell(sub)
	local cell, err = S.CellOf(self, sub)
	if not cell then error(err, 2) end
	return cell
end

function Provider:Set(sub, value, by, cause)
	if self.gone then return false end
	local cell, err = S.CellOf(self, sub)
	if not cell then error(err, 2) end
	local changed = S.Write(cell, value, by, cause, 3)
	return changed
end

function Provider:Note(sub, data, by, cause)
	if self.gone then return false end
	local cell, err = S.CellOf(self, sub)
	if not cell then error(err, 2) end
	return cell:Note(data, by, cause)
end

function Provider:Stale(sub, read, by)
	if self.gone then return end
	local cell, err = S.CellOf(self, sub)
	if not cell then error(err, 2) end
	if read ~= nil and type(read) ~= "function" then error("p:Stale(sub, read, by): read is a function", 2) end
	return cell:Stale(read, by)
end

function S.Unscratch(n)
	local X = S.scratch
	for i = math.max(n, #X.subs), 1, -1 do X.subs[i], X.cells[i], X.vals[i] = nil, nil, nil end
end

function Provider:Patch(map, by, cause)
	if type(map) ~= "table" then error("p:Patch(map, by, cause): map is { [sub] = value or S.NONE }", 2) end
	if self.gone or not self.ext.active then
		S.Early(self)
		return 0
	end
	local X = S.scratch
	local subs, cells, vals, n = X.subs, X.cells, X.vals, 0
	S.Unscratch(0)
	for sub in pairs(map) do
		if type(sub) ~= "string" then
			S.Unscratch(n)
			error("p:Patch(map, by, cause): map is { [sub] = value or S.NONE }", 2)
		end
		n = n + 1
		subs[n] = sub
	end
	table.sort(subs)
	for i = 1, n do                                     -- all of it is judged before any of it is written
		local cell, err = S.CellOf(self, subs[i])
		local ok, v
		if cell then
			ok, v = S.Take(cell, map[subs[i]])
			if not ok then err = v end
		end
		if not ok then
			S.Unscratch(n)
			error(err, 2)
		end
		cells[i], vals[i] = cell, v
	end
	local ok, changed = pcall(S.Batch, cells, vals, n, by, cause)
	S.batch = nil                                       -- (whatever happened: no later record is of this batch)
	S.Unscratch(n)
	if not ok then error(changed, 0) end
	S.Flush()
	return changed
end

-- the cells of a p:Patch written: those not recorded and those that settle; then the batch. -> how many changed
function S.Batch(cells, vals, n, by, cause)
	local changed = 0
	for pass = 1, 2 do
		if pass == 2 then S.batch = 0 end
		for i = 1, n do
			local cell = cells[i]
			if cell.ver ~= S.ver then S.Match(cell) end
			local settle = cell.decl.settle
			if (cell.rec and not settle) == (pass == 2) then
				if cell.stale then S.Fresh(cell) end
				if settle then
					S.Settle(cell, vals[i], by, cause, settle)
				elseif S.Commit(cell, vals[i], by, cause) then
					changed = changed + 1
				end
			end
		end
	end
	return changed
end

function Provider:Signal(sub, spec)
	if self.gone then error(("the state branch %s was taken back"):format(self.prefix), 2) end
	local segs, err
	if type(sub) == "string" and sub ~= "" then segs, err = S.Segs(self.dot .. sub) end
	if not segs then error(("p:Signal(sub, spec): %s"):format(err or "sub is a sub-path"), 2) end
	local path = self.dot .. sub
	local old = self.signals[sub]
	if spec == nil then
		if not old then return end
		self.signals[sub], S.signals[path] = nil, nil
		S.gen = S.gen + 1
		ns.Changed("provider", self)
		return
	end
	if type(spec) ~= "table" or type(spec.read) ~= "function" then
		error("p:Signal(sub, spec): spec has read()", 2)
	end
	local d = S.Under(self.decls, segs, #self.segs + 1)   -- no cell at it, above it or inside it
	if d then error(("p:Signal(sub, spec): %s is where the shape has the cell %s"):format(path, d.key), 2) end
	local sig = { signal = true, path = path, dot = path .. ".", sub = sub, p = self, read = spec.read, spec = spec }
	self.signals[sub], S.signals[path] = sig, sig
	S.gen = S.gen + 1
	ns.Changed("provider", self)
	return sig
end

function Provider:Each(fn, a)
	for _, cell in pairs(self.cells) do fn(cell, a) end
end

function Provider:Is(spec)
	return not self.gone and self.spec == spec
end

function Provider:Wanted(sub)
	if sub == nil or sub == "" then return next(self.wanted) ~= nil end
	local dot = sub .. "."
	for w in pairs(self.wanted) do
		if S.Covers(w, w .. ".", sub, dot) then return true end
	end
	return false
end

-- which part of p's branch a want is for: "" (all of it: the want is p's prefix or above), a sub-path, or nil (none)
function S.Sub(p, w)
	local prefix = w.prefix
	if prefix == "" or prefix == p.prefix or p.prefix:find(w.dot, 1, true) == 1 then return "" end
	if prefix:find(p.dot, 1, true) == 1 then return prefix:sub(#p.dot + 1) end
end

-- the spec's on for what is wanted of p's branch, once its extension is on; S.Unhook: its off (the branch goes)
function S.Hook(p)
	if p.hooked or p.gone or not p.ext.active then return end
	p.hooked = true
	local on = p.spec.on
	if not on then return end
	local subs = {}
	for sub in pairs(p.wanted) do subs[#subs + 1] = sub end
	table.sort(subs)
	for _, sub in ipairs(subs) do ns.Safe(on, p.ext, sub, sub == "" and p.prefix or p.dot .. sub, p) end
end

-- why: "off", "reload" or "gone" (the branch goes while these are still wanted)
function S.Unhook(p, why)
	if not p.hooked then return end
	p.hooked = false
	local off = p.spec.off
	if not off then return end
	local subs = {}
	for sub in pairs(p.wanted) do subs[#subs + 1] = sub end
	table.sort(subs)
	for _, sub in ipairs(subs) do ns.Safe(off, p.ext, sub, sub == "" and p.prefix or p.dot .. sub, p, why) end
end

-- every value of p's branch gone (recorded as one batch where it is recorded), nothing waiting to settle, nothing
-- stale. The caller tells (S.Flush)
function S.Clear(p, by)
	local subs, n = S.scratch.subs, 0
	S.Unscratch(0)
	for sub, cell in pairs(p.cells) do
		S.Unsettle(cell)
		if cell.stale then S.Fresh(cell) end
		if cell.v ~= nil then
			n = n + 1
			subs[n] = sub
		end
	end
	if n == 0 then return end
	table.sort(subs)
	local ok, err = pcall(S.Empty, p, subs, n, by)
	S.batch = nil
	S.Unscratch(n)
	if not ok then error(err, 0) end
end

function S.Empty(p, subs, n, by)
	for pass = 1, 2 do
		if pass == 2 then S.batch = 0 end
		for i = 1, n do
			local cell = p.cells[subs[i]]
			if cell.ver ~= S.ver then S.Match(cell) end
			if cell.rec == (pass == 2) then S.Commit(cell, nil, by) end
		end
	end
end

-- a cell that is no more: its handle writes nothing, what was lost of it is anyone's
function S.Bury(cell)
	cell.dead = true
	cell.p.cells[cell.sub] = nil
	if S.cells[cell.path] == cell then S.cells[cell.path] = nil end
	local orphan = S.orphan
	if cell.dn then
		orphan.dn = orphan.dn + cell.dn
		if cell.dseq > orphan.dseq then orphan.dseq = cell.dseq end
	end
	if cell.gn then
		orphan.gn = orphan.gn + cell.gn
		if cell.gseq > orphan.gseq then orphan.gseq = cell.gseq end
	end
end

function S.Withdraw(p)
	S.Unhook(p, "gone")
	S.Clear(p, "gone")
	for _, cell in pairs(p.cells) do S.Bury(cell) end
	for _, sig in pairs(p.signals) do S.signals[sig.path] = nil end
	p.signals, p.gone = {}, true
	S.providers[p.prefix] = nil
	for i, prefix in ipairs(S.providerOrder) do
		if prefix == p.prefix then
			table.remove(S.providerOrder, i)
			break
		end
	end
	S.gen = S.gen + 1
	S.Flush()
	ns.Changed("provider", p)
end

function ns.Extension:Provide(prefix, spec)
	local segs, err = S.Segs(prefix)
	if not segs or #segs == 0 then
		error(("%s: ext:Provide(prefix, spec): %s"):format(self.id, err or "prefix is a path of one segment or more"), 2)
	end
	local root = segs[1]
	if (S.ROOTS[root] or root) ~= self.id then           -- whose the branch is goes by its first segment
		error(("%s: the state branch %s is not this extension's to provide: %s; an extension provides %s and what is "
			.. "under it (%s.name)"):format(self.id, prefix, S.ROOTS[root]
			and ("%s is extension %s's (kit, sm and lab are the core's, ui the guide's)"):format(root, S.ROOTS[root])
			or ("%s is the root of the extension of that id"):format(root), self.id, self.id), 2)
	end
	local p = S.providers[prefix]                        -- (its own, by the check above: one extension for an id)
	if not p then
		local dot = prefix .. "."
		for other, q in pairs(S.providers) do
			if S.Covers(prefix, dot, other, q.dot) then
				error(("%s: the state branch %s lies over extension %s's %s (one provider for a prefix, none above or "
					.. "below it)"):format(self.id, prefix, q.ext.id, other), 2)
			end
		end
	end
	if spec == nil then
		if p then S.Withdraw(p) end
		return
	end
	if type(spec) ~= "table" then error(("%s: ext:Provide(prefix, spec): spec is a table"):format(self.id), 2) end
	for _, k in ipairs({ "on", "off", "read", "same" }) do
		if spec[k] ~= nil and type(spec[k]) ~= "function" then
			error(("%s: the state branch %s's %s is a function"):format(self.id, prefix, k), 2)
		end
	end
	local decls
	decls, err = S.Decls(spec.shape, #segs)
	if not decls then error(("%s: the state branch %s's %s"):format(self.id, prefix, err), 2) end
	if p then                                           -- again (a hot reload): the same provider, empty, the new spec
		S.Unhook(p, "reload")
		S.Clear(p, "reload")
		p.spec, p.decls = spec, decls
		for sub, cell in pairs(p.cells) do
			local d = S.Decl(decls, S.Segs(cell.path), #segs + 1, true)
			if d then cell.decl = d else S.Bury(cell) end
		end
		for _, sig in pairs(p.signals) do S.signals[sig.path] = nil end
		p.signals = {}
	else
		p = setmetatable({ prefix = prefix, dot = prefix .. ".", segs = segs, ext = self, spec = spec, decls = decls,
			cells = {}, signals = {}, wanted = {} }, Provider)
		S.providers[prefix] = p
		S.providerOrder[#S.providerOrder + 1] = prefix
		for _, w in ipairs(S.wants) do
			local sub = S.Sub(p, w)
			if sub then p.wanted[sub] = (p.wanted[sub] or 0) + 1 end
		end
	end
	S.gen = S.gen + 1
	S.Hook(p)
	S.Flush()
	ns.Changed("provider", p)
	return p
end

-- S.OnOff(fn): fn(ext) when an extension goes off, before its branches are emptied (the machines: its runs end first,
-- so that none of them takes the values going for an event)
function S.OnOff(fn)
	S.offs[#S.offs + 1] = fn
end

-- an extension went on or off (Extension.lua's Enable and Disable): on, its providers hear what is wanted; off, those
-- who asked hear of it (S.OnOff), what it subscribed is given back (S.Disown), and its branches are empty
function ns.StateLive(ext)
	local any = false
	if not ext.active then
		for i = 1, #S.offs do ns.Safe(S.offs[i], ext) end
		S.Disown(ext)
	end
	for _, prefix in ipairs(S.providerOrder) do
		local p = S.providers[prefix]
		if p.ext == ext then
			if ext.active then
				S.Hook(p)
			else
				S.Unhook(p, "off")
				S.Clear(p, "off")
				any = true
			end
		end
	end
	if any then S.Flush() end
end

------------------------------------------------------------------------------------------------------------------------
-- what is wanted

-- the lists of the cells that prefix covers are stale (cell.subs, cell.rec: S.Match makes them anew at the cell's next
-- write): the cell it names alone when it names one (nothing lies inside a cell and a cell lies in none: a wait's or
-- a watch's subscription, made and ended often, leaves every other cell's list as it is), else all of them (S.ver)
function S.Unmatch(prefix)
	local cell = S.cells[prefix]
	if cell then cell.ver = -1 else S.ver = S.ver + 1 end
end

-- w (a subscription, a tick, a lease, a hold: { prefix, dot, rec }) starts or stops wanting its prefix: the lists of
-- the cells it covers are stale (S.Unmatch), the providers it concerns hear of a prefix wanted by its first and no
-- longer by its last, and the stale cells it covers are read
function S.Want(w, on)
	local wants = S.wants
	if on then
		wants[#wants + 1] = w
	else
		for i = 1, #wants do
			if wants[i] == w then
				table.remove(wants, i)
				break
			end
		end
	end
	S.Unmatch(w.prefix)
	for _, prefix in ipairs(S.providerOrder) do
		local p = S.providers[prefix]
		local sub = S.Sub(p, w)
		if sub then
			local n = p.wanted[sub]
			if on then
				p.wanted[sub] = (n or 0) + 1
				if not n and p.hooked and p.spec.on then
					ns.Safe(p.spec.on, p.ext, sub, sub == "" and prefix or p.dot .. sub, p)
				end
			elseif n then
				p.wanted[sub] = n > 1 and n - 1 or nil
				if n == 1 and p.hooked and p.spec.off then
					ns.Safe(p.spec.off, p.ext, sub, sub == "" and prefix or p.dot .. sub, p, "unwanted")
				end
			end
		end
	end
	if on and w.rec and next(S.stales) then
		local list
		for cell in pairs(S.stales) do
			if S.Covers(w.prefix, w.dot, cell.path, cell.dot) then
				list = list or {}
				list[#list + 1] = cell
			end
		end
		for _, cell in ipairs(list or S.EMPTY) do
			if cell.stale then S.Refresh(cell, true) end
		end
	end
end

function S.Token(x)
	S.token = S.token + 1
	x.token = S.token
	S.tokens[S.token] = x
	return S.token
end

-- (who: a word for whoever debugs, as S:Hold's: a wait's or a watch's subscription says whose it is)
function S:On(prefix, fn, opts, who)
	local segs, err = S.Segs(prefix)
	if not segs or type(fn) ~= "function" then
		error(("S:On(prefix, fn, opts): %s"):format(err or "fn is a function"), 2)
	end
	local s = { kind = "on", prefix = prefix, dot = prefix .. ".", fn = fn, who = who }
	if type(opts) == "table" and opts.passive then s.passive = true else s.rec = true end
	local token = S.Token(s)
	S.subs[#S.subs + 1] = s
	S.Unmatch(prefix)
	if s.rec then S.Want(s, true) end
	return token
end

function S:Tick(path, seconds, fn)
	if not S.signals[path] then error(("S:Tick(path, seconds, fn): %s is no signal"):format(ns.Text(path)), 2) end
	if not (ns.Finite(seconds) and seconds > 0) or type(fn) ~= "function" then
		error("S:Tick(path, seconds, fn): seconds is above 0, fn a function", 2)
	end
	local s = { kind = "tick", prefix = path, dot = path .. ".", fn = fn }
	local token = S.Token(s)
	S.Want(s, true)
	s.timer = Clock:Every(seconds, function()           -- (the signal is looked up each time: it may be registered anew)
		local sig = S.signals[path]
		if not sig or not sig.p.ext.active then return end
		local ok, value = ns.Try(sig.read)
		if ok then ns.Safe(fn, S.Guard(value)) end
	end)
	return token
end

function S:Hold(prefix, who)
	local segs, err = S.Segs(prefix)
	if not segs then error(("S:Hold(prefix, who): %s"):format(err), 2) end
	local h = { kind = "hold", prefix = prefix, dot = prefix .. ".", rec = true, who = who }
	local token = S.Token(h)
	S.Want(h, true)
	return token
end

function S:Lease(prefix, seconds, who)
	local segs, err = S.Segs(prefix)
	if not segs then error(("S:Lease(prefix, seconds, who): %s"):format(err), 2) end
	if seconds ~= nil and seconds ~= false and not ns.Finite(seconds) then
		error("S:Lease(prefix, seconds, who): seconds is a number (0: no longer)", 2)
	end
	who = who == nil and "?" or ns.Text(who)
	local key = who .. "|" .. prefix
	local l = S.leases[key]
	if not seconds or seconds <= 0 then
		if l then S:Off(l.token) end
		return S:Told()
	end
	if l then
		l.timer:Restart(seconds)
	else
		l = { kind = "lease", prefix = prefix, dot = prefix .. ".", rec = true, who = who, key = key }
		S.Token(l)
		S.leases[key] = l
		l.timer = Clock:After(seconds, function() S:Off(l.token) end)
		S.Want(l, true)
	end
	return S:Told(), l.token
end

function S:Off(token)
	local x = S.tokens[token]
	if not x then return end
	S.tokens[token] = nil
	x.dead = true
	if x.timer then x.timer:Cancel() end
	if x.off then return x.off(x) end                   -- (a token of another part's: a watch)
	if x.kind == "on" then
		local subs = S.subs
		for i = 1, #subs do
			if subs[i] == x then
				table.remove(subs, i)
				break
			end
		end
		S.Unmatch(x.prefix)
		if x.rec then S.Want(x, false) end
		return
	end
	if x.kind == "lease" then S.leases[x.key] = nil end
	S.Want(x, false)
end

-- the seconds a lease (or a tick: until its next sample) has left, by its token; nil when it is no more
function S:Left(token)
	local x = S.tokens[token]
	return x and x.timer and x.timer:Left() or nil
end

-- a tick's sampling stands still (on = false) or goes on; it stays subscribed all the while
function S:Sample(token, on)
	local x = S.tokens[token]
	if not (x and x.kind == "tick") then return end
	if on then x.timer:Resume() else x.timer:Pause() end
end

------------------------------------------------------------------------------------------------------------------------
-- what an extension holds: the subscriptions, leases, waits and watches it took through the lab's facade (Lab.lua)
-- are its own, as its game events and timers are (Extension.lua): one that a file's run registers takes the place of
-- the earlier runs' of the same key (a hot reload: ns.Mark, ns.Older), and all of them are given back when the
-- extension goes off. S.owned: extension -> { { key, token | wait, run?, setup? }, ... }

function S.Release(o)
	if o.token then S:Off(o.token) elseif o.wait then S:Unwait(o.wait) end
end

-- token (S:On's, S:Tick's, S:Lease's, S:Watch's) or wait (S:Wait's id) is ext's, under key
function S.Own(ext, key, token, wait)
	local x = ns.Mark(ext, { key = key, token = token, wait = wait })
	local old, list, n, gone = S.owned[ext], {}, 0, nil
	S.owned[ext] = list
	for i = 1, old and #old or 0 do
		local o = old[i]
		if (o.token and (S.tokens[o.token] == nil or o.token == token)) or (o.wait and S.waits[o.wait] == nil) then
			-- (ended, taken back by its holder, or this very one again: a lease renewed)
		elseif o.key == key and ns.Older(o, x.run) then
			gone = gone or {}
			gone[#gone + 1] = o
		else
			n = n + 1
			list[n] = o
		end
	end
	list[n + 1] = x
	for i = 1, gone and #gone or 0 do S.Release(gone[i]) end
end

function S.Disown(ext)
	local list = S.owned[ext]
	if not list then return end
	S.owned[ext] = nil
	for i = 1, #list do S.Release(list[i]) end
end

------------------------------------------------------------------------------------------------------------------------
-- reading

-- segs from place `from` on, or nil when there are none
function S.Rest(segs, from)
	if from > #segs then return nil end
	local rest = {}
	for i = from, #segs do rest[#rest + 1] = segs[i] end
	return rest
end

-- where the shapes say a path leads, nothing made: its provider, the sub-path of the cell it names or leads into,
-- the segments inside the value (nil: none), and that cell's declaration; a signal: the provider, nil, the segments
-- inside its value, the signal. nil, why when the path names neither
function S.Locate(path)
	local segs, err = S.Segs(path)
	if not segs or #segs == 0 then return nil, err or "a path names a cell or a signal" end
	local p, at, prefix
	for i = 1, #segs do                                  -- (providers do not lie inside each other: the first is it)
		prefix = prefix and (prefix .. "." .. segs[i]) or segs[i]
		p = S.providers[prefix]
		if p then
			at = i
			break
		end
	end
	if not p then return nil, ("no state branch holds %s"):format(path) end
	if at == #segs then return nil, ("%s is a state branch, not a cell"):format(path) end
	local sub
	for i = at + 1, #segs do
		sub = sub and (sub .. "." .. segs[i]) or segs[i]
		local sig = p.signals[sub]
		if sig then return p, nil, S.Rest(segs, i + 1), sig end
	end
	local d = S.Decl(p.decls, segs, at + 1, false)
	if not d then return nil, ("%s is not in the shape of the state branch %s"):format(path, p.prefix) end
	return p, table.concat(segs, ".", at + 1, at + d.n), S.Rest(segs, at + d.n + 1), d
end

-- look: for a reader that keeps nothing of it (S:Look). A cell the shape declares and nobody made yet is made only
-- for a provider that hears of such (its read: it may have a value to give), marked made; else the answer is false,
-- rest, "cell": the path names a cell, and it has no value
function S.Resolve(path, look)
	local cell = S.cells[path]
	if cell then
		if cell.made and not look then cell.made = nil end
		return cell, nil, "cell"
	end
	local sig = S.signals[path]
	if sig then return sig, nil, "signal" end
	local p, sub, rest, x = S.Locate(path)
	if not p then return nil, sub end
	if not sub then return x, rest, "signal" end
	cell = p.cells[sub]
	if cell then
		if cell.made and not look then cell.made = nil end
		return cell, rest, "cell"
	end
	local hears = p.spec.read and p.ext.active
	if look and not hears then return false, rest, "cell" end
	local err
	cell, err = S.CellOf(p, sub)                        -- made by this reader: the provider hears of it (its read)
	if not cell then return nil, err end
	if look then cell.made = true end
	if hears then ns.Safe(p.spec.read, p.ext, cell, p) end
	return cell, rest, "cell"
end

-- a cell made for a look has no value after it, and nobody else asked for it meanwhile (S.CellOf and S.Resolve take
-- the mark off): it is not kept. Readers from outside that name path after path leave no cells behind
function S.Unmake(cell)
	cell.made = nil
	if cell.v ~= nil or cell.pend or cell.dead then return end
	if cell.stale then S.Fresh(cell) end
	S.Bury(cell)
end

-- S:Look(path) -> true, value: the value at path, as S:Get reads it, for a reader that keeps nothing (a capability, a
-- snapshot of one cell): no cell is left behind for it. nil, why when the path names neither a cell nor a signal
function S:Look(path)
	local node, rest, kind = S.Resolve(path, true)
	if node == nil then return nil, rest end
	if not node then return true, nil end
	local v = S.Read(node, rest, kind)
	if node.made then S.Unmake(node) end
	return true, v
end

function S.Read(node, rest, kind)
	local v
	if kind == "signal" then
		if not node.p.ext.active or S.signals[node.path] ~= node then return nil end
		local ok, got = ns.Try(node.read)
		if not ok then return nil end
		v = S.Guard(got)
	else
		if node.stale then S.Refresh(node, true) end
		v = node.v
	end
	if rest then return S.Into(v, rest) end
	return v
end

-- a value inside a table: the segments one by one ("2": a list's place too)
function S.Into(v, rest)
	for i = 1, #rest do
		if type(v) ~= "table" then return nil end
		local k = rest[i]
		local x = v[k]
		if x == nil then
			local index = tonumber(k)
			if index then x = v[index] end
		end
		v = x
	end
	return v
end

function S:Get(path)
	local cell = S.cells[path]
	if cell then
		if cell.stale then S.Refresh(cell, true) end
		return cell.v
	end
	local node, rest, kind = S.Resolve(path)
	if not node then return nil end
	return S.Read(node, rest, kind)
end

function S:Cell(path)
	local r = S.readers[path]
	if r then return r end
	local node, rest, kind = S.Resolve(path)
	if not node then error(("S:Cell(path): %s"):format(ns.Text(rest)), 2) end
	r = setmetatable({ path = path, node = node, rest = rest, kind = kind, gen = S.gen }, Reader)
	S.readers[path] = r
	return r
end

function Reader:Get()
	if self.gen ~= S.gen then                           -- a provider came, went or was replaced: looked up again
		local node, rest, kind = S.Resolve(self.path)
		if node then self.node, self.rest, self.kind = node, rest, kind else self.node = nil end
		self.gen = S.gen
	end
	if not self.node then return nil end
	return S.Read(self.node, self.rest, self.kind)
end

function S:Shape(path)
	local p, sub, rest, x = S.Locate(path)
	if not p then return nil, sub end
	if not sub then return { kind = "signal", cell = x.path, rest = rest, branch = p.prefix } end
	return { kind = "cell", cell = p.dot .. sub, rest = rest, branch = p.prefix, type = x.type, settle = x.settle }
end

-- a copy of plain data, `left` levels of tables deep; a table below that is { more = true }
function S.Copy(v, left)
	if type(v) ~= "table" then return v end
	if left <= 0 then return { more = true } end
	local t = {}
	for k, x in pairs(v) do t[k] = S.Copy(x, left - 1) end
	return t
end

function S:Snapshot(prefix, depth)
	local segs, err = S.Segs(prefix)
	if not segs then error(("S:Snapshot(prefix, depth): %s"):format(err), 2) end
	depth = ns.Finite(depth) and depth >= 1 and math.floor(depth) or 2 * S.DEPTH
	if prefix ~= "" then
		local found, v = S:Look(prefix)
		if found then return S.Copy(v, depth), S:Told() end
	end
	local dot, stale = prefix == "" and "" or prefix .. ".", nil
	for cell in pairs(S.stales) do
		if prefix == "" or cell.path:find(dot, 1, true) == 1 then
			stale = stale or {}
			stale[#stale + 1] = cell
		end
	end
	for _, cell in ipairs(stale or S.EMPTY) do
		if cell.stale then S.Refresh(cell, true) end
	end
	local out = {}
	for path, cell in pairs(S.cells) do
		if cell.v ~= nil and (prefix == "" or path:find(dot, 1, true) == 1) then
			local t, level, last = out, 1, nil
			for seg in path:sub(#dot + 1):gmatch("[^.]+") do
				if last then
					level = level + 1
					if level > depth then break end
					local below = t[last]
					if not below then
						below = {}
						t[last] = below
					end
					t = below
				end
				last = seg
			end
			if level > depth then t[last] = { more = true } else t[last] = S.Copy(cell.v, depth - level) end
		end
	end
	return out, S:Told()
end
