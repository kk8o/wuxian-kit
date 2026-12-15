-- Waits and watches: a condition (Cond.lua) followed over the state tree. Methods of ns.State (S below).
--
--   S:Wait(cond, seconds, fn, opts) -> id, ended, result
--       fn(result) once: cond holds (ok = true; rec: the record that made it so, none when it held without one), the
--       condition opts.fail held first (ok = false, rec likewise), or `seconds` passed (ok = false, timeout = true).
--       result = { ok, id, seq (S.seq then), rec?, timeout?, lost? }; rec is the ring's own record: not to be changed.
--       A wait that ends at once (cond or fail holds as things are, or held since opts.since) has called fn when this
--       returns: ended is true and result what fn got. Otherwise id, false.
--       seconds: 10 when not given (S.WAIT_DEFAULT); math.huge: no timeout. opts.most: no longer than this (what
--       comes in by a capability passes S.WAIT_MOST, 120)
--       opts.since (a seq read before acting): the records after it count too, as if the wait had begun then: the
--       cells of the conditions are laid back to what they were at since (the records' values before, newest first),
--       then the records are judged in order (a batch as one, below), edge tests too. Held at since already: ok, no rec. When some change
--       of those cells after since is not kept (S:Lost: not recorded then, or out of the ring) nothing is replayed:
--       result.lost = true and only the state as it is counts. Signals take no part: they are as they are now
--       opts.fail: a condition; opts.who: a word for S:Waits()
--   S:Unwait(id) -> whether it was waiting      ended without fn
--   S:Waits() -> { { id, cond, fail?, since?, waited, timeout?, who? }, ... }     those under way, oldest first; cond
--       and fail are copies of the sources, waited the seconds so far (to 0.1), timeout the seconds asked
--
--   S:Watch(cond, fn, opts) -> token, holds
--       fn(holds, rec) each time the truth of cond changes (rec: the record that changed it, of a batch its last; none
--       when a signal's sample or a provider registered anew did). holds, returned: the truth when the watch began (fn is not called
--       for it). An edge test (changed, note) holds only at its record: fn(true, rec) for each such record, and no
--       fn(false) after it. S:Off(token) or S:Unwatch(token) ends it. cond may be compiled (Cond.Compile): a machine
--       compiles its when and needs once and watches them run after run
--   S:Idle(token, idle) -> holds
--       a watch stands still (idle = true: nothing is judged, fn is not called, its signals are not sampled; it stays
--       subscribed, so its cells stay recorded) or goes on (false) as if it had begun now: holds is the truth then,
--       and fn is not called for it. Standing still, holds is the truth it stood at. Nothing is made anew either way:
--       a machine keeps the watches of a state's when for the run and lets them stand still while the run is in
--       another state, or paused. nil: no such watch
--
-- While a wait or a watch is under way the cells of its conditions are recorded (it subscribes to them: no S:Hold is
-- needed beside that) and their signals are sampled every 0.1 s (S.BEAT, S:Tick): a signal's condition is judged at its
-- samples, and at the records with the last sample. Ended, both stop.
-- A wait or a watch judges by its own view of its cells, which follows the records as they are told: so each record is
-- judged with the state as that record left it, though the tree may be further by then (Tree.lua: a write is at once,
-- the telling is queued). fn runs through ns.Safe, in the telling: the write that made the condition hold is done.
-- A batch (the records of one p:Patch) is one change: it is judged once its last record is told, with the state as
-- the whole batch left it, never with some of its cells written and others not. An edge test (changed, note) is still
-- judged record by record, each against that state. The record a wait or a watch names for a batch: the first record
-- of the batch that the condition holds by when it has an edge test (the record its edge is about); with no edge test
-- the batch's last record (of those at the cells of the conditions). A wait asks its condition of the whole batch
-- before its fail. A replay (opts.since) judges the records batch by batch in the same way.
-- A provider registered anew (S.gen): the conditions look their paths up again, the view is read anew.
local _, ns = ...
local S, Clock, Cond = ns.State, ns.Clock, ns.Cond

S.BEAT = 0.1
S.WAIT_DEFAULT, S.WAIT_MOST = 10, 120
S.waits, S.waitn = {}, 0                -- id -> a wait under way; the last id given
S.watchers, S.watchn = {}, 0            -- the followers under way (a set); how many were made

local W = {}
S.W = W

------------------------------------------------------------------------------------------------------------------------
-- a follower: some compiled conditions, the subscriptions to their cells, the ticks of their signals, and the view:
-- cell path -> the value as of the last record told (S.NONE: none), signal path -> the last sample.
-- judge(w, rec, from) is called for each record of those cells, and with no record after a sample or a new lookup

-- view: a table to use for the view (a wait's, read already)
function W.Open(conds, who, judge, view)
	S.watchn = S.watchn + 1
	local w = { n = S.watchn, conds = conds, who = who, judge = judge, view = view or {}, ons = {}, ticks = {},
		seq = S.seq, gen = S.gen, k = 0 }
	w.hear = function(rec, from, more) W.Heard(w, rec, from, more) end
	S.watchers[w] = true
	local ok, err = pcall(W.Sync, w)
	if not ok then                                      -- (cut: what it subscribed so far goes with it)
		W.Close(w)
		error(err, 0)
	end
	return w
end

-- subscribed and read as the conditions ask now. Nothing is judged meanwhile: subscribing may read stale cells (their
-- records are no events), and a provider that is told it is wanted may register a signal (looked up once more then)
-- An error that gets past the protected calls (the client's "script ran too long") leaves no latch: it judges again
function W.Sync(w)
	w.opening = true
	local ok, err = pcall(W.Bound, w)
	w.opening = nil
	if not ok then error(err, 0) end
end

function W.Bound(w)
	for _ = 1, 4 do
		w.gen = S.gen
		W.Bind(w)
		W.Seed(w)
		if w.gen == S.gen then break end
	end
end

-- whether one of the conditions asks for path (signal: among its signals; else among its cells)
function W.Asks(conds, path, signal)
	for i = 1, #conds do
		local list = signal and conds[i]:Signals() or conds[i]:Paths()
		for j = 1, #list do
			if list[j] == path then return true end
		end
	end
	return false
end

-- the items of a and b that have is without, each once, sorted: nil when there are none, the item itself when it is
-- one (the usual: a condition on one cell makes no list), else a list
function W.Lacking(a, b, have)
	local one, list
	for _ = 1, 2 do
		for i = 1, #a do
			local path = a[i]
			if not have[path] and path ~= one then
				if not one then
					one = path
				else
					list = list or { one }
					local known = false
					for j = 1, #list do
						if list[j] == path then known = true end
					end
					if not known then list[#list + 1] = path end
				end
			end
		end
		a = b
	end
	if not list then return one end
	table.sort(list)
	return list
end

-- the subscriptions and ticks as the conditions ask now: new ones made (in the order of their paths), those no longer
-- asked for ended. (A follower has one condition or two: a watch's, a wait's and its fail.)
function W.Bind(w)
	local conds, ons, ticks = w.conds, w.ons, w.ticks
	local c, f = conds[1], conds[2]
	if w.bound then                                     -- bound before: the conditions were looked up again since
		for path, token in pairs(ons) do
			if not W.Asks(conds, path, false) then
				ons[path] = nil
				S:Off(token)
			end
		end
		for path, token in pairs(ticks) do
			if not W.Asks(conds, path, true) then
				ticks[path] = nil
				S:Off(token)
			end
		end
	end
	w.bound = true
	local new = W.Lacking(c:Paths(), f and f:Paths() or S.EMPTY, ons)
	if type(new) == "string" then
		ons[new] = S:On(new, w.hear, nil, w.who)
	elseif new then
		for i = 1, #new do ons[new[i]] = S:On(new[i], w.hear, nil, w.who) end
	end
	new = W.Lacking(c:Signals(), f and f:Signals() or S.EMPTY, ticks)
	if type(new) == "string" then new = { new } end
	for i = 1, new and #new or 0 do
		local path = new[i]
		if S.signals[path] then ticks[path] = S:Tick(path, S.BEAT, function(value) W.Ticked(w, path, value) end) end
	end
end

-- the view from the tree as it is
function W.Seed(w)
	local view = w.view
	for _, c in ipairs(w.conds) do
		for _, leaf in ipairs(c.leaves) do
			local key, node = leaf.cell, leaf.node
			if key then
				local v
				if not node.dead then v = S.Read(node, nil, leaf.kind) end
				if v == nil then v = S.NONE end
				view[key] = v
			end
		end
	end
end

-- judge(w, rec, from, k): a record was told (k nil), or a batch to its last record (k of its records came to this
-- follower: w.recs[1 .. k], w.froms[1 .. k]; rec, from: the last of them), or a sample came (no rec)
function W.Heard(w, rec, from, more)
	if w.closed or w.idle or rec.seq <= w.seq then return end     -- (one record may come by two subscriptions)
	w.seq = rec.seq
	if rec.note == nil then
		local v = rec.to
		if v == nil then v = S.NONE end
		w.view[rec.path] = v
	end
	if w.opening then return end
	local k = w.k
	if more or k > 0 then                               -- one of a batch: kept until the batch's last record is told
		local recs = w.recs
		if not recs then
			recs, w.froms = {}, {}
			w.recs = recs
		end
		if k == 0 then S.held[#S.held + 1] = w end
		k = k + 1
		w.k, recs[k], w.froms[k] = k, rec, from
		return
	end
	w.judge(w, rec, from)
end

-- a batch is told to its last record (Tree.lua's S.Flush): the followers that kept records of it judge it, in the
-- order they began to keep it. (Nothing is told meanwhile: what a judge writes waits its turn.) The list is a new one
-- before the first is judged: an error that gets past ns.Safe (the client's "script ran too long") leaves no follower
-- in it, and those not judged yet let go of what they kept (they judge again at the next record, by their view)
function S.Batched()
	local held = S.held
	local n = #held
	if n == 0 then return end
	S.held = {}
	local ok, err = pcall(W.Judges, held, n)
	if ok then return end
	for i = 1, n do
		local w = held[i]
		if w then
			held[i], w.k = nil, 0
			local recs, froms = w.recs, w.froms
			for j = #recs, 1, -1 do recs[j], froms[j] = nil, nil end
		end
	end
	error(err, 0)
end

function W.Judges(held, n)
	for i = 1, n do
		local w = held[i]
		local k = w.k
		if k > 0 then
			w.k = 0
			local recs, froms = w.recs, w.froms
			if not (w.closed or w.opening) then ns.Safe(w.judge, w, recs[k], froms[k], k) end
			for j = k, 1, -1 do recs[j], froms[j] = nil, nil end
		end
		held[i] = nil
	end
end

function W.Ticked(w, path, value)
	if w.closed or w.idle then return end
	if value == nil then value = S.NONE end
	w.view[path] = value
	w.judge(w, nil, nil)
end

-- a provider or a signal came, went or was replaced: looked up again, read again, judged again
function W.Rebind(w)
	if w.closed or w.opening or w.idle then return end
	W.Sync(w)
	w.judge(w, nil, nil)
end

-- the follower stands still (on: it hears and judges nothing, its signals are not sampled; its subscriptions stay,
-- so its cells stay recorded and nothing is made anew when it goes on), or goes on as if it had begun now: looked up
-- again when a provider changed meanwhile, the view read from the tree; what was written before is no event to it
function W.Rest(w, on)
	if w.closed or (w.idle or false) == on then return end
	for _, token in pairs(w.ticks) do S:Sample(token, not on) end
	if on then
		w.idle = true
		for j = w.k, 1, -1 do w.recs[j], w.froms[j] = nil, nil end
		w.k = 0
		return
	end
	w.idle = nil
	if w.gen ~= S.gen then
		W.Sync(w)
	else
		w.opening = true                                -- (reading may read stale cells: their records are no events)
		local ok, err = pcall(W.Seed, w)
		w.opening = nil
		if not ok then error(err, 0) end
	end
	w.seq = S.seq
end

function W.Regen()
	local list
	for w in pairs(S.watchers) do
		if w.gen ~= S.gen and not w.opening and not w.idle then
			list = list or {}
			list[#list + 1] = w
		end
	end
	if not list then return end
	table.sort(list, function(a, b) return a.n < b.n end)
	for _, w in ipairs(list) do W.Rebind(w) end
end

ns.OnChange(function(what)
	if what == "provider" then W.Regen() end
end)

function W.Close(w)
	if not w or w.closed then return end
	w.closed, w.k = true, 0
	S.watchers[w] = nil
	local ons, ticks = w.ons, w.ticks
	for path, token in pairs(ons) do
		ons[path] = nil
		S:Off(token)
	end
	for path, token in pairs(ticks) do
		ticks[path] = nil
		S:Off(token)
	end
end

------------------------------------------------------------------------------------------------------------------------
-- waits

-- whether c holds, and the record it holds by. One record (or none: by the state alone): that one. A batch (recs[1 ..
-- k], froms[1 .. k]; view is the state as the whole batch left it; rec, from: its last record): with an edge test the
-- first record of the batch it holds at, with none the last
function W.Holds(c, view, rec, from, recs, froms, k)
	if not (k and k > 1 and c.edge) then return c:Holds(view, rec, from), rec end
	for i = 1, k do
		if c:Holds(view, recs[i], froms[i]) then return true, recs[i] end
	end
	return false
end

-- true: the wait's condition holds; false: its fail does; nil: neither. And the record that it is by
function W.Check(x, view, rec, from, recs, froms, k)
	local ok, by = W.Holds(x.c, view, rec, from, recs, froms, k)
	if ok then return true, by end
	if x.f then
		ok, by = W.Holds(x.f, view, rec, from, recs, froms, k)
		if ok then return false, by end
	end
end

function W.End(x, ok, rec, timeout)
	if x.done then return end
	x.done = true
	S.waits[x.id] = nil
	if x.timer then x.timer:Cancel() end
	W.Close(x.watch)
	local r = { ok = ok, id = x.id, seq = S.seq, rec = rec, timeout = timeout or nil, lost = x.lost or nil }
	if x.fn then ns.Safe(x.fn, r) end
	return r
end

-- a view with the signals of the wait's conditions as they are now (the wait's follower takes it for its own). Each
-- cell is read once: one that was stale is read here, not in the middle of a replay
function W.Ground(x)
	local view, c = {}, x.c
	for _ = 1, x.f and 2 or 1 do
		c:Paths()                                       -- (looked up again when a provider changed)
		local leaves = c.leaves
		for i = 1, #leaves do
			local leaf = leaves[i]
			local key = leaf.cell
			if key and view[key] == nil then
				if leaf.kind == "signal" then
					local v = S.Read(leaf.node, nil, "signal")
					if v == nil then v = S.NONE end
					view[key] = v
				elseif not leaf.node.dead then
					S.Read(leaf.node, nil, "cell")
				end
			end
		end
		c = x.f
	end
	return view
end

-- the cells of the wait's conditions, by path (a new list: for S:Lost and a replay)
function W.Cells(x)
	local paths, seen, c = {}, {}, x.c
	for _ = 1, x.f and 2 or 1 do
		local list = c:Paths()
		for i = 1, #list do
			local path = list[i]
			if not seen[path] then
				seen[path] = true
				if S.cells[path] then paths[#paths + 1] = path end
			end
		end
		c = x.f
	end
	return paths
end

function W.Timeout(timer)
	W.End(timer.x, false, nil, true)
end

-- the records after since judged as if the wait had begun then: true / false and the record that ended it (none: it
-- held at since already), or nil: it did not end, and view is the state as it is
function W.Replay(x, since, paths, view)
	local refs = {}
	for i = 1, #paths do refs[paths[i]] = true end
	local first, last = S:Place(since), S:Count()
	for i = last, first, -1 do                          -- back to since: each cell as it was before its first record after it
		local rec, from = S:At(i)
		if refs[rec.path] and rec.note == nil then
			if from == nil then from = S.NONE end
			view[rec.path] = from
		end
	end
	local ok = W.Check(x, view)
	if ok ~= nil then return ok end
	local recs, froms, i = {}, {}, first
	while i <= last do                                  -- batch by batch (a record of no batch: by itself)
		local rec, from = S:At(i)
		local batch, k = rec.batch, 0
		repeat
			local path = rec.path
			if refs[path] then
				if rec.note == nil then
					local v = rec.to
					if v == nil then v = S.NONE end
					view[path] = v
				end
				k = k + 1
				recs[k], froms[k] = rec, from
			end
			i = i + 1
			if not batch or i > last then break end
			rec, from = S:At(i)
		until rec.batch ~= batch
		if k > 0 then
			local by
			ok, by = W.Check(x, view, recs[k], froms[k], recs, froms, k)
			if ok ~= nil then return ok, by end
		end
	end
end

function S:Wait(cond, seconds, fn, opts)
	if opts ~= nil and type(opts) ~= "table" then error("S:Wait(cond, seconds, fn, opts): opts is a table", 2) end
	opts = opts or S.EMPTY
	local c, err = Cond.Build(cond)
	if not c then error("S:Wait(cond, seconds, fn, opts): " .. err, 2) end
	local f
	if opts.fail ~= nil then
		f, err = Cond.Build(opts.fail)
		if not f then error("S:Wait(cond, seconds, fn, opts): fail: " .. err, 2) end
	end
	if fn ~= nil and type(fn) ~= "function" then error("S:Wait(cond, seconds, fn, opts): fn is a function", 2) end
	if seconds == nil then seconds = S.WAIT_DEFAULT end
	if type(seconds) ~= "number" or not (seconds >= 0) then
		error("S:Wait(cond, seconds, fn, opts): seconds is a number, 0 or more (math.huge: no timeout)", 2)
	end
	if ns.Finite(opts.most) and seconds > opts.most then seconds = math.max(0, opts.most) end
	local since = tonumber(opts.since)
	if since and (since < 0 or since > S.seq) then since = nil end     -- (a seq of another session: none)
	S.waitn = S.waitn + 1
	local x = { id = S.waitn, c = c, f = f, fn = fn, since = since, seconds = seconds, who = opts.who }
	local view = W.Ground(x)
	local paths = since and since < S.seq and W.Cells(x)
	local ok, rec
	if paths and #paths > 0 then
		if S:Lost(since, paths) > 0 then
			x.lost = true
			ok = W.Check(x, view)
		else
			ok, rec = W.Replay(x, since, paths, view)   -- (ended: view is of that moment; not ended: the state as it is)
		end
	else
		ok = W.Check(x, view)
	end
	if ok ~= nil then return x.id, true, W.End(x, ok, rec) end
	x.watch = W.Open({ c, f }, "wait " .. x.id, W.Waited, view)
	x.watch.x = x
	ok = W.Check(x, view)                               -- (subscribing read what was stale)
	if ok ~= nil then return x.id, true, W.End(x, ok) end
	S.waits[x.id] = x
	x.started = Clock:Now()
	if seconds < math.huge then
		x.timer = Clock:After(seconds, W.Timeout)
		x.timer.x = x
	end
	return x.id, false
end

-- a wait's follower judges (a record, a batch, a sample: W.Heard)
function W.Waited(w, rec, from, k)
	local x = w.x
	if not x then return end                            -- (told while it was being made: S:Wait looks once it is)
	local ended, by = W.Check(x, w.view, rec, from, w.recs, w.froms, k)
	if ended ~= nil then W.End(x, ended, by) end
end

-- a wait's timeout stands still (on) or goes on (a machine's run is paused)
function S:PauseWait(id, on)
	local x = S.waits[id]
	if not (x and x.timer) then return end
	if on then x.timer:Pause() else x.timer:Resume() end
end

function S:Unwait(id)
	local x = S.waits[id]
	if not x then return false end
	x.done = true
	S.waits[id] = nil
	if x.timer then x.timer:Cancel() end
	W.Close(x.watch)
	return true
end

function S:Waits()
	local out, now = {}, Clock:Now()
	for _, x in pairs(S.waits) do
		out[#out + 1] = { id = x.id, cond = S.Copy(x.c.cond, Cond.COPY), fail = x.f and S.Copy(x.f.cond, Cond.COPY) or nil,
			since = x.since, waited = math.floor((now - x.started) * 10 + 0.5) / 10,
			timeout = x.seconds < math.huge and x.seconds or nil, who = x.who }
	end
	table.sort(out, function(a, b) return a.id < b.id end)
	return out
end

------------------------------------------------------------------------------------------------------------------------
-- watches

-- a record (or a sample: no record) judged for a watch. h: whether the condition holds by the record; l: whether it
-- holds once the record is past (the same unless it has an edge test). A truth that differs from the standing one is
-- told at its record; going back to the standing one after an edge is not
function W.Level(x, rec, from)
	local c, view, prev = x.c, x.watch.view, x.holds
	local h = c:Holds(view, rec, from)
	local l = h
	if rec and c.edge then l = c:Holds(view) end
	x.holds = l
	if h ~= prev then ns.Safe(x.fn, h, rec) end
	if l ~= h and h == prev and not x.dead then ns.Safe(x.fn, l, rec) end
end

function W.Unwatch(x)
	W.Close(x.watch)
end

function S:Watch(cond, fn, opts)
	local c, err = Cond.Build(cond)
	if not c then error("S:Watch(cond, fn, opts): " .. err, 2) end
	if type(fn) ~= "function" then error("S:Watch(cond, fn, opts): fn is a function", 2) end
	local x = { kind = "watch", c = c, fn = fn, off = W.Unwatch, holds = false }
	local token = S.Token(x)
	x.watch = W.Open({ c }, type(opts) == "table" and opts.who or ("watch " .. token), function(w, rec, from, k)
		if x.dead then return end
		if not (k and k > 1 and c.edge) then return W.Level(x, rec, from) end
		local recs, froms = w.recs, w.froms                 -- a batch and an edge test: record by record
		for i = 1, k do
			if x.dead then break end
			W.Level(x, recs[i], froms[i])
		end
	end)
	x.holds = c:Holds(x.watch.view)
	return token, x.holds
end

function S:Unwatch(token)
	local x = S.tokens[token]
	if x and x.kind == "watch" then S:Off(token) end
end

function S:Idle(token, idle)
	local x = S.tokens[token]
	if not x or x.kind ~= "watch" then return nil end
	local w = x.watch
	if idle then
		local was = not w.idle and x.holds or false      -- (already still: what it stood at is not known)
		W.Rest(w, true)
		return was and true or false
	end
	W.Rest(w, false)
	x.holds = x.c:Holds(w.view)
	return x.holds
end
