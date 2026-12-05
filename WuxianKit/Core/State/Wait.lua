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

function W.Open(conds, who, judge)
	S.watchn = S.watchn + 1
	local w = { n = S.watchn, conds = conds, who = who, judge = judge, view = {}, ons = {}, ticks = {}, seq = S.seq,
		gen = S.gen, k = 0 }
	w.hear = function(rec, from, more) W.Heard(w, rec, from, more) end
	S.watchers[w] = true
	W.Sync(w)
	return w
end

-- subscribed and read as the conditions ask now. Nothing is judged meanwhile: subscribing may read stale cells (their
-- records are no events), and a provider that is told it is wanted may register a signal (looked up once more then)
function W.Sync(w)
	w.opening = true
	for _ = 1, 4 do
		w.gen = S.gen
		W.Bind(w)
		W.Seed(w)
		if w.gen == S.gen then break end
	end
	w.opening = nil
end

-- the subscriptions and ticks as the conditions ask now: new ones made, those no longer asked for ended
function W.Bind(w)
	local paths, signals, list = {}, {}, {}
	for _, c in ipairs(w.conds) do
		for _, path in ipairs(c:Paths()) do
			if not paths[path] then
				paths[path] = true
				if not w.ons[path] then list[#list + 1] = path end
			end
		end
		for _, path in ipairs(c:Signals()) do signals[path] = true end
	end
	for path, token in pairs(w.ons) do
		if not paths[path] then
			w.ons[path] = nil
			S:Off(token)
		end
	end
	for path, token in pairs(w.ticks) do
		if not signals[path] then
			w.ticks[path] = nil
			S:Off(token)
		end
	end
	table.sort(list)
	for _, path in ipairs(list) do
		local token = S:On(path, w.hear)
		S.tokens[token].who = w.who
		w.ons[path] = token
	end
	list = {}
	for path in pairs(signals) do
		if not w.ticks[path] and S.signals[path] then list[#list + 1] = path end
	end
	table.sort(list)
	for _, path in ipairs(list) do
		w.ticks[path] = S:Tick(path, S.BEAT, function(value) W.Ticked(w, path, value) end)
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
	if w.closed or rec.seq <= w.seq then return end      -- (one record may come by two subscriptions)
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
-- order they began to keep it. (Nothing is told meanwhile: what a judge writes waits its turn.)
function S.Batched()
	local held = S.held
	for i = 1, #held do
		local w = held[i]
		held[i] = nil
		local k = w.k
		if k > 0 then
			w.k = 0
			local recs, froms = w.recs, w.froms
			if not (w.closed or w.opening) then ns.Safe(w.judge, w, recs[k], froms[k], k) end
			for j = k, 1, -1 do recs[j], froms[j] = nil, nil end
		end
	end
end

function W.Ticked(w, path, value)
	if w.closed then return end
	if value == nil then value = S.NONE end
	w.view[path] = value
	w.judge(w, nil, nil)
end

-- a provider or a signal came, went or was replaced: looked up again, read again, judged again
function W.Rebind(w)
	if w.closed or w.opening then return end
	W.Sync(w)
	w.judge(w, nil, nil)
end

function W.Regen()
	local list
	for w in pairs(S.watchers) do
		if w.gen ~= S.gen and not w.opening then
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
	for _, token in pairs(w.ons) do S:Off(token) end
	for _, token in pairs(w.ticks) do S:Off(token) end
	w.ons, w.ticks = {}, {}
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

-- the cells of the wait's conditions (by path), and a view with their signals as they are now. Each cell is read
-- once: one that was stale is read here, not in the middle of a replay
function W.Ground(x)
	local paths, seen, view = {}, {}, {}
	for _, c in ipairs({ x.c, x.f }) do
		c:Paths()                                       -- (looked up again when a provider changed)
		for _, leaf in ipairs(c.leaves) do
			local key = leaf.cell
			if key and not seen[key] then
				seen[key] = true
				if leaf.kind == "signal" then
					local v = S.Read(leaf.node, nil, "signal")
					if v == nil then v = S.NONE end
					view[key] = v
				else
					paths[#paths + 1] = key
					if not leaf.node.dead then S.Read(leaf.node, nil, "cell") end
				end
			end
		end
	end
	return paths, view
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
	local paths, view = W.Ground(x)
	local ok, rec
	if since and since < S.seq and #paths > 0 then
		if S:Lost(since, paths) > 0 then
			x.lost = true
			ok = W.Check(x, view)
		else
			ok, rec = W.Replay(x, since, paths, view)
		end
	else
		ok = W.Check(x, view)
	end
	if ok ~= nil then return x.id, true, W.End(x, ok, rec) end
	x.watch = W.Open({ c, f }, "wait " .. x.id, function(w, r, from, k)
		local ended, by = W.Check(x, w.view, r, from, w.recs, w.froms, k)
		if ended ~= nil then W.End(x, ended, by) end
	end)
	ok = W.Check(x, x.watch.view)                       -- (subscribing read what was stale)
	if ok ~= nil then return x.id, true, W.End(x, ok) end
	S.waits[x.id] = x
	x.started = Clock:Now()
	if seconds < math.huge then x.timer = Clock:After(seconds, function() W.End(x, false, nil, true) end) end
	return x.id, false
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
