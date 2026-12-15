-- 界面指引的效果帮手 (the guide's effects helper): what the four feeds (a purchase, a post, a take, a deal: FeedAH.lua,
-- FeedMail.lua, FeedMerchant.lua) share once each is a machine of the core (Core/State/Machine.lua). The guide's own,
-- not an interface: T.Effects, written E below. One player's action is one run: the hook that hears it begins it, the
-- machine reads the game when it is told to look, its states are the phases, and the window's state (T:Panel) is a
-- projection of where the run is (ARCHITECTURE.md section 17, the four feeds as machines).
--
--   local Sell = E.Define("sell", {          -- the machine guide.sell (sm.guide.sell); again (a hot reload): replaced
--       window = "AuctionHouseFrame",        -- whose state it is; its close event (below) forgets it
--       key = "sell",                        -- the field of the window's state: E.Project(Sell, st) sets st.sell
--       fields = { "itemID", "quantity" },   -- the pub keys the projection shows (others published stay on sm only)
--       refused = { "posting" },             -- the states that hear the red lines (the helper adds when and on)
--       preempt = function(m, ev) ... end,   -- another begins while this runs: the game read, then how it ends
--       ended = function(fx, info) end,      -- optional: a run ended (after the window was read again)
--       closed = "AUCTION_HOUSE_CLOSED",     -- optional: the window's own is known (CLOSED below); false: none
--       closing = true,                      -- optional: the run under way looks once more before the close cancels it
--       title = "...", doc = "...",          -- optional, as the machine's
--       initial = "pricing",
--       states = { pricing = { on = { look = Look } }, posting = { after = { stall = 5 }, on = { ... } } },
--   })
--   E.Begin(fx, fields, by, later) -> run | nil, why      a new run: the one under way is preempted first (below), then
--                         the machine starts with by as the by of its first batch. fields: what the hook knew (read
--                         before the game moves on); those named in spec.fields are published with the first batch,
--                         all of them are in m.data (m.data.itemID ...). why: "running" (preempt answered keep),
--                         "off", "later" (called while a machine's event is handled: it begins on the next frame)
--   E.Look(fx, by, later)          the event look for the run under way (none: nothing is posted), then the window
--                         read again with by. later: as a hook's Again - the panels poked with by now, the event and
--                         the read on the next frame (out of Blizzard's call); else at once, as an event's Now
--   E.Post(fx, event, by, later)   the same with another event (a game event that is itself the answer: created)
--   E.Send(fx, event, by) -> moved      the event at once and no read of the window: whether the run's state or phase
--                         changed (or it ended); false: no run under way; nil, "busy" inside a machine's handling. For
--                         a hook that reads the window only when something moved: if E.Send(...) then E.Later(by) end
--   E.Read(by), E.Later(by, fn)    the open panels read at once (Adapters.lua's Now) / on the next frame, poked with by
--                         meanwhile (its Again; fn first)
--   E.Cancel(fx, detail, by)       the run under way ends cancelled with that detail ("taken out")
--   E.Live(fx) -> info | nil       the run under way (Machine:Status()'s info), none when there is none
--   E.Project(fx, st, look) -> t | nil  for T:Panel: { n, phase, ended?, ...the fields published, ...result } (sets
--                         st[key] when st is given). n is the run; phase is the state while it runs, after it ended the
--                         word of E.Phase; nothing after the window closed (until the next run) or before the first
--                         run. look: the run under way gets look first (by "panel"), as the old feeds read the game in
--                         T:Panel - any read of the window (the poll each second, a wake) moves it on; its end then
--                         reads no window again (this read is the one)
--   E.Phase(info) -> word          the guide's phase of a run that ended: done -> done; cancelled ->
--                         cancelled; failed: refused -> failed (detail "unavailable": unavailable), preempted or timeout
--                         -> stopped, cancelled -> cancelled, any other (error) -> failed
--   E.Cause(ev) -> rec | nil       the record of the tree that led to an event (a when's: the note, rec.note; rec.by)
--
-- The machine's spec is the core's (states, on, after, every, when, enter, exit), with these taken by the helper:
--   on.preempt            each top-level state gets it (a state may not have its own). spec.preempt(m, ev) reads the
--                         game and answers how the run ends: nil or "done" (it was done by now), "partial" (done,
--                         result { partial = true }), "stopped" (failed, reason preempted), "cancelled" (cancelled),
--                         or "keep" (it goes on, and nothing new begins: Begin answers nil, "running"); a second answer
--                         is the detail. No spec.preempt: stopped
--   when.refused          in each state of spec.refused: { "ui.message", note = { level = "error" } }; its on.refused,
--                         when the state has none: the red line's text published as reason, the run failed (reason
--                         refused, detail the text). A state's own on.refused takes the event instead (E.Cause(ev))
--   every handler         wrapped: the window is read again after what it did (below)
--   the initial state's enter     wrapped: Begin's fields published, m.data filled, then the spec's own enter
-- End a run in a handler with the core's words: { done = true }, m:Done(result, detail), { fail = "refused", detail =
-- "unavailable" }, m:Fail("refused", text), { fail = "timeout" }; cancelled with E.Cancel(fx, detail).
--
-- The window follows the machine. After Begin, Look and Post the open panels are read with their by; when a run ends
-- they are read at once with the by of what ended it (an entry point's by, the red line's own by - UI_ERROR_MESSAGE -,
-- the event of a timer or a when of the machine's own, else the end's reason); an event of the machine's own that
-- does not end it (a timer, a when) reads them on the next frame, with its name (a when's: the by of the record that
-- made it true). So guide.state and sm.guide.<name> say the same, and the window's change is named by what caused it.
-- The close event (CLOSED, or spec.closed): the run under way is cancelled (detail "closed") and every run so far is
-- forgotten by the projection; with spec.closing it gets look first (an answer the game gave unseen ends it so). So is the interaction manager's hide of the window's interaction (INTERACTION, or
-- spec.interaction: a name of Enum.PlayerInteractionType; false: none): seen in the game (12-06), MAIL_CLOSED never
-- comes on this client (no Blizzard file registers it), the mailbox goes with PLAYER_INTERACTION_MANAGER_FRAME_HIDE
-- (MailInfo). Both may come: the second finds nothing under way and forgets what is forgotten already.
-- Begin, Look, Post and Send are for hooks, game events and timers, outside a machine's handling: called inside one
-- (the mailbox busy) the first three wait for the next frame, Send answers nil. T:Panel's function calls E.Project
-- only (with look, the one event it posts). What they set while they run (fx.inside, fx.next, fx.projecting) goes back
-- however they end: an error that gets past the protected calls ("script ran too long") leaves none of it set.
local _, ns = ...
local guide = WuxianKit:Extension("guide")
local T = WuxianKit.UITree
local S, MS = ns.State, ns.Machines

local E = { fx = {} }                                  -- name -> fx
T.Effects = E

E.CLOSED = { AuctionHouseFrame = "AUCTION_HOUSE_CLOSED", MailFrame = "MAIL_CLOSED", MerchantFrame = "MERCHANT_CLOSED" }
E.INTERACTION = { AuctionHouseFrame = "Auctioneer", MailFrame = "MailInfo", MerchantFrame = "Merchant" }
E.FINAL = { done = true, failed = true, cancelled = true }
E.SPEC = { window = true, key = true, fields = true, refused = true, preempt = true, ended = true, closed = true,
	interaction = true, closing = true,
	title = true, doc = true, initial = true, states = true }
E.VERDICT = { done = true, partial = true, stopped = true, cancelled = true, keep = true }
E.REFUSED = { "ui.message", note = { level = "error" } }

------------------------------------------------------------------------------------------------------------------------
-- reading the window again

-- at once (as Adapters.lua's Now)
function E.Read(by)
	if T.Choices then T.Choices(by, true) end
end

-- on the next frame (as Again): the panels poked with by meanwhile
function E.Later(by, fn)
	if T.Pending then T.Pending(by) end
	if C_Timer and C_Timer.After then
		C_Timer.After(0, function()
			if fn then fn() end
			E.Read(by)
		end)
	end
end

------------------------------------------------------------------------------------------------------------------------
-- the record behind an event, and why the window changed

function E.Cause(ev)
	local seq = type(ev) == "table" and ev.cause
	if type(seq) ~= "number" then return nil end
	local i = S:Place(seq - 1)
	if i > S:Count() then return nil end
	local rec = S:At(i)
	if rec and rec.seq == seq then return rec end
end

-- the by of what an event did: an entry point's, the record's that made a when true, else the event's own name
function E.Why(fx, ev)
	if fx.inside then return fx.inside end
	local rec = E.Cause(ev)
	if rec and type(rec.by) == "string" then return rec.by end
	return type(ev) == "table" and ev.name or "sm"
end

-- a handler of the spec's (or none), wrapped: what it did is followed by the window
function E.Wrap(fx, fn)
	return function(m, ev)
		fx.why = E.Why(fx, ev)
		local inside = fx.inside
		if fn then fn(m, ev) end
		if not inside and C_Timer and C_Timer.After then
			-- an event of the machine's own: the window on the next frame, unless the run's end read it meanwhile
			local why = fx.why
			C_Timer.After(0, function()
				if fx.why ~= why then return end
				fx.why = nil
				E.Read(why)
			end)
		end
	end
end

-- a run ended: the window read at once, by what ended it; then the spec's ended
function E.Ended(fx, info)
	local by = fx.why or fx.inside or info.reason or "sm"
	fx.why = nil
	if not fx.projecting then E.Read(by) end
	local fn = fx.spec.ended
	if fn then
		local ok, err = pcall(fn, fx, info)
		if not ok then geterrorhandler()(err) end
	end
end

------------------------------------------------------------------------------------------------------------------------
-- defining one

local function Bad(name, text, ...)
	error(("Effects.Define(%s): %s"):format(tostring(name), select("#", ...) > 0 and text:format(...) or text), 3)
end

local function Copy(v)
	if type(v) ~= "table" then return v end
	local t = {}
	for k, x in pairs(v) do t[k] = Copy(x) end
	return t
end

-- a handler as the core reads it (a state's name, a function, a table), wrapped
local function Handler(fx, h)
	if type(h) == "string" then return { to = h, action = E.Wrap(fx) } end
	if type(h) == "function" then return E.Wrap(fx, h) end
	if type(h) == "table" then
		local t = {}
		for k, x in pairs(h) do t[k] = x end
		t.action = E.Wrap(fx, h.action)
		return t
	end
	return h                                           -- (the core says what is wrong with it)
end

-- a state of the spec, copied with its handlers wrapped (sub-states too)
local function State(fx, s)
	if type(s) ~= "table" then return s end
	local t = {}
	for k, x in pairs(s) do t[k] = x end
	if type(s.on) == "table" then
		t.on = {}
		for event, h in pairs(s.on) do t.on[event] = Handler(fx, h) end
	end
	if type(s.when) == "table" then
		t.when = {}
		for event, c in pairs(s.when) do t.when[event] = c end
	end
	if type(s.states) == "table" then
		t.states = {}
		for n, sub in pairs(s.states) do t.states[n] = State(fx, sub) end
	end
	return t
end

-- the default answer to a red line: its text published as reason, the run failed
function E.Refused(fx)
	return function(m, ev)
		local rec = E.Cause(ev)
		local note = rec and rec.note
		local text = type(note) == "table" and type(note.text) == "string" and note.text or nil
		if rec and type(rec.by) == "string" then fx.why = rec.by end
		m:Publish("reason", text)
		m:Fail("refused", text)
	end
end

-- another run begins: the spec's preempt reads the game, its answer ends this one (or keeps it)
function E.Preempt(fx)
	return function(m, ev)
		local verdict, detail = "stopped", nil
		local fn = fx.spec.preempt
		if fn then
			verdict, detail = fn(m, ev)
			verdict = verdict or "done"
		end
		if not E.VERDICT[verdict] then
			error(("%s: preempt answers done, partial, stopped, cancelled or keep (not %s)"):format(fx.def.id,
				tostring(verdict)))
		end
		if type(detail) ~= "string" then detail = nil end
		fx.verdict = verdict
		if verdict == "keep" then return end
		if verdict == "done" then m:Done(nil, detail)
		elseif verdict == "partial" then m:Done({ partial = true }, detail)
		elseif verdict == "stopped" then m:Fail("preempted", detail)
		else fx.def:Cancel(m.run, detail or "replaced") end
	end
end

function E.Define(name, spec)
	if type(name) ~= "string" or not name:match("^[a-z][a-z0-9_]*$") then Bad(name, "name is lowercase letters, digits and _") end
	if type(spec) ~= "table" then Bad(name, "spec is a table") end
	for k in pairs(spec) do
		if not E.SPEC[k] then Bad(name, "the spec has no field %s", tostring(k)) end
	end
	if type(spec.window) ~= "string" then Bad(name, "window is a window's global name") end
	if type(spec.key) ~= "string" or not spec.key:match("^[%w_]+$") then Bad(name, "key is a name (letters, digits, _)") end
	if spec.fields ~= nil and type(spec.fields) ~= "table" then Bad(name, "fields is a list of pub keys") end
	if spec.refused ~= nil and type(spec.refused) ~= "table" then Bad(name, "refused is a list of states") end
	for _, k in ipairs({ "preempt", "ended" }) do
		if spec[k] ~= nil and type(spec[k]) ~= "function" then Bad(name, "%s is a function", k) end
	end
	local closed = spec.closed
	if closed == nil then closed = E.CLOSED[spec.window] end
	if closed ~= false and closed ~= nil and type(closed) ~= "string" then Bad(name, "closed is an event's name or false") end
	if spec.closing ~= nil and type(spec.closing) ~= "boolean" then Bad(name, "closing is true or false") end
	if type(spec.states) ~= "table" then Bad(name, "states is { name = state }") end

	local fx = { name = name, spec = spec, window = spec.window, key = spec.key, closed = closed or nil, forgot = 0,
		fields = {}, paths = {} }
	local known = {}
	for _, k in ipairs(spec.fields or {}) do
		if type(k) ~= "string" or not k:match("^[%w_]+$") then Bad(name, "fields: %s is no pub key", tostring(k)) end
		if not known[k] then
			known[k] = true
			fx.fields[#fx.fields + 1] = k
		end
	end
	if spec.refused and next(spec.refused) and not known.reason then fx.fields[#fx.fields + 1] = "reason" end
	for i, k in ipairs(fx.fields) do fx.paths[i] = "sm.guide." .. name .. ".pub." .. k end

	local states = {}
	for n, s in pairs(spec.states) do
		if type(s) == "table" and type(s.on) == "table" and s.on.preempt ~= nil then
			Bad(name, "state %s: on.preempt is the helper's (spec.preempt says how a run ends)", tostring(n))
		end
		states[n] = State(fx, s)
	end
	for n, s in pairs(states) do
		if type(s) == "table" then
			s.on = s.on or {}
			s.on.preempt = E.Preempt(fx)
		end
	end
	for _, path in ipairs(spec.refused or {}) do
		local top, sub = tostring(path):match("^([^.]+)%.?(.*)$")
		local s = states[top]
		if s and sub ~= "" then s = type(s.states) == "table" and s.states[sub] or nil end
		if type(s) ~= "table" then Bad(name, "refused: %s is no state", tostring(path)) end
		s.when = s.when or {}
		if s.when.refused == nil then s.when.refused = E.REFUSED end
		s.on = s.on or {}
		if s.on.refused == nil then s.on.refused = E.Wrap(fx, E.Refused(fx)) end
	end
	local first = states[spec.initial]
	if type(first) == "table" then
		local enter = first.enter
		first.enter = function(m, ev)
			if type(ev) == "table" and ev.name == "start" then
				local f = fx.next
				fx.next = nil
				if f then
					for k, v in pairs(f) do m.data[k] = v end
					for _, k in ipairs(fx.fields) do
						if f[k] ~= nil then m:Publish(k, f[k]) end
					end
				end
			end
			if enter then return enter(m, ev) end
		end
	end

	local ok, def = pcall(guide.Machine, guide, name,
		{ title = spec.title, doc = spec.doc, initial = spec.initial, states = states })
	if not ok then error(def, 2) end
	fx.def = def
	E.fx[name] = fx
	if fx.closed and (not C_EventUtils or C_EventUtils.IsEventValid(fx.closed)) then
		guide:On(fx.closed, function() E.Closed(fx) end)
	end
	local kind = spec.interaction
	if kind == nil then kind = E.INTERACTION[spec.window] end
	if kind ~= false and kind ~= nil and type(kind) ~= "string" then Bad(name, "interaction is a name of Enum.PlayerInteractionType or false") end
	local code = kind and Enum and Enum.PlayerInteractionType and Enum.PlayerInteractionType[kind]
	if code then
		guide:On("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", function(_, _, which)
			if which == code then E.Closed(fx) end
		end)
	end
	return fx
end

------------------------------------------------------------------------------------------------------------------------
-- what the feeds call

function E.Live(fx)
	local info = fx.def:Status()
	if info and not E.FINAL[info.phase] then return info end
	return nil
end

-- the waiter of a run: its end reads the window (a run that has ended already: at once)
local function Watch(fx, run)
	fx.def:Wait(run, function(info) E.Ended(fx, info) end)
end

-- fn(...) with fx.inside = by (what the window's reads are named by meanwhile): the latch is let go however fn ends,
-- an error that gets past the protected calls (the client's "script ran too long") too; then the error goes on
function E.Inside(fx, by, fn, ...)
	local was = fx.inside
	fx.inside, fx.why = by, nil
	local ok, a, b = pcall(fn, ...)
	fx.inside, fx.why, fx.next = was, nil, nil
	if not ok then error(a, 0) end
	return a, b
end

-- Begin's part inside: the run under way preempted, the new one started
function E.Starting(fx, fields, by)
	local def = fx.def
	local restart
	local info = E.Live(fx)
	if info then
		fx.verdict = nil
		def:Post(info.run, "preempt", by)              -- (the mailbox idle: handled, and the end too, when it returns)
		if fx.verdict == "keep" then return nil, "running" end
		restart = E.Live(fx) ~= nil                    -- (paused: its events wait; it is replaced)
	end
	fx.next = fields or {}
	local run, why = def:Start(nil, by, restart)
	fx.next = nil
	if run then Watch(fx, run) end
	return run, why
end

function E.Begin(fx, fields, by, later)
	if MS.draining then
		E.Later(by, function() E.Begin(fx, fields, by) end)
		return nil, "later"
	end
	local run, why = E.Inside(fx, by, E.Starting, fx, fields, by)
	if later then E.Later(by) else E.Read(by) end
	return run, why
end

function E.Send(fx, event, by)
	if MS.draining then return nil, "busy" end
	local info = E.Live(fx)
	if not info then return false end
	local def = fx.def
	E.Inside(fx, by, def.Post, def, info.run, event, by)
	local now = def:Status()
	return not now or now.run ~= info.run or now.phase ~= info.phase or now.state ~= info.state
end

function E.Post(fx, event, by, later)
	if later or MS.draining then
		E.Later(by, function() E.Send(fx, event, by) end)
		return
	end
	E.Send(fx, event, by)
	E.Read(by)
end

function E.Look(fx, by, later)
	return E.Post(fx, "look", by, later)
end

function E.Cancel(fx, detail, by)
	local info = E.Live(fx)
	if not info then return false end
	if by then fx.why = by end
	return fx.def:Cancel(info.run, detail)
end

-- the window's close event: the run under way cancelled (with spec.closing, unless its look ends it first), every
-- run so far forgotten
function E.Closed(fx)
	if E.fx[fx.name] ~= fx then return end              -- (defined anew since)
	local info = fx.def:Status()
	if not info then return end
	fx.forgot = info.run
	if not E.FINAL[info.phase] then
		local def = fx.def
		if fx.spec.closing and not MS.draining then
			E.Inside(fx, fx.closed, def.Post, def, info.run, "look", fx.closed)
			local now = def:Status()
			if not now or now.run ~= info.run or E.FINAL[now.phase] then return end
		end
		E.Inside(fx, fx.closed, def.Cancel, def, info.run, "closed")
	end
end

function E.Phase(info)
	local phase, reason = info.phase, info.reason
	if phase == "done" then return "done" end
	if phase == "cancelled" or reason == "cancelled" then return "cancelled" end
	if reason == "refused" then return info.detail == "unavailable" and "unavailable" or "failed" end
	if reason == "preempted" or reason == "timeout" then return "stopped" end
	return "failed"
end

function E.Project(fx, st, look)
	if look and E.Live(fx) and not MS.draining then
		-- the run looks first, as the read that asks (its end reads no window again: this read is the one)
		local was = fx.projecting
		fx.projecting = true
		local ok, err = pcall(E.Send, fx, "look", "panel")
		fx.projecting = was
		if not ok then error(err, 0) end
	end
	local info = fx.def:Status()
	local out
	if info and info.run > fx.forgot then
		out = {}
		for i, key in ipairs(fx.fields) do
			local ok, v = S:Look(fx.paths[i])
			if ok and v ~= nil then out[key] = Copy(v) end
		end
		out.n = info.run
		if E.FINAL[info.phase] then
			out.phase, out.ended = E.Phase(info), true
			if type(info.result) == "table" then
				for k, v in pairs(info.result) do out[k] = Copy(v) end
			end
		else
			out.phase = info.state
		end
	end
	if st then st[fx.key] = out end
	return out
end
