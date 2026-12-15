-- Machines: state machines with a life of their own, kept in the core (ns.Machines, written M below; not a public
-- interface yet: the core's own parts and the built-in extensions use it, what goes out comes through the lab gate).
-- A machine is defined once by its extension and runs one run at a time; where it is stands on the state tree, in the
-- branch sm (the core's, one provider for all machines):
--   sm.<ext>.<name>.run       3                       the run, counted from 1 in a UI session
--   sm.<ext>.<name>.phase     "running"               waiting -> running <-> paused -> done | failed | cancelled
--   sm.<ext>.<name>.state     "taking"                the state inside ("taking.side": a sub-state)
--   sm.<ext>.<name>.end       { reason, detail?, result? }     once it ended; reason is one of M.REASONS' words
--   sm.<ext>.<name>.waiting   { when?, machines? }    while phase is waiting: what of its needs is not met
--   sm.<ext>.<name>.parent    { machine, run }        the run that started it with m:Start
--   sm.<ext>.<name>.beat      17                      the heartbeat's count (a machine with beat = seconds): counted
--                                                     by the mailbox, so it stops when the mailbox does
--   sm.<ext>.<name>.pub.<key> ...                     what m:Publish wrote
-- What one event changes is written as one batch (p:Patch): by is the event's name, cause the seq of the record the
-- event came from (a when, a needs, a WaitFor). The cells of a run stay after it ended, until the next start.
-- Two batches of every run are promised to those who read the branch (无限工坊's executors tell by them which run a
-- pub cell is of): the batch that starts it writes run and leaves end with no value (with waiting, beat and every
-- pub.* of the run before; the phase and the state it starts with, or its own first pub.*, are in it too); the batch
-- that ends it writes end, with the final phase, and is another batch than the one that started it (a run that ends
-- as it starts, its conditions not compiling, has the first with no phase, then the second).
--
--   local Collect = ext:Machine("collect", {                   -- sm.<ext>.collect; again (a hot reload): replaced
--       title = L"COLLECT", doc = "...",
--       args = { count = "number" },                           -- as a capability's (Schema.lua)
--       confirm = { title = L"COLLECT", category = "mail" },   -- how the player is asked to start it (below)
--       needs = { when = cond, machines = { ["<ext>.sort"] = "done" }, timeout = 30 },
--       beat = 1,                                              -- seconds between heartbeats while it runs
--       accepts = { "taken" },                                 -- the events the post capability takes from outside
--                                                              -- (not an outer event: halted it takes anyway;
--                                                              -- not one of M.CORE, the runtime's own)
--       on_manual = "pause",                                   -- or "fail": what the outer event manual does
--       pause = function(m, ev) end, resume = function(m, ev) end, cancel = function(m, ev) end,
--       initial = "taking",
--       states = {
--           taking = {
--               enter = function(m, ev) m:Publish("want", { count = m.args.count }) end,
--               exit = function(m, ev) m:Publish("want", {}) end,         -- what ends a state is written here
--               every = { check = 0.1 }, after = { give_up = 120 },      -- timers post events, no more
--               when = { closed = { "ui.window.MailFrame.open", eq = false } },   -- so does a condition, when it comes true
--               on = {                                                   -- the transitions, and only here
--                   check = function(m, ev) end,                         -- an action; the state stays
--                   busy = "waiting",                                    -- to that state
--                   taken = { done = "taken" },                          -- the run ends: done (true, or its detail)
--                   give_up = { fail = "timeout", detail = "..." },      -- or failed, by one of M.REASONS' words
--                   closed = { to = "waiting", guard = function(m, ev) return true end, action = function(m, ev) end },
--               },
--               states = { side = { ... } }, initial = "side",           -- sub-states, one level deep
--               activity = function(m, ev) ... end,                      -- a coroutine, below
--               confirm = { title = "...", category = "..." },           -- asks the player on entry, below
--           },
--       },
--   })
-- A spec is checked when it is defined (an error names the machine and the field). Its conditions (when, needs) are
-- compiled at the first start, not when defined (the branches they name may load later), and kept: one whose path
-- names nothing then fails that start, reason error, the detail written for the developer.
--
-- The machine (what ext:Machine returns; M.Get("<ext>.<name>")):
--   Machine:Start(args, by, restart) -> run     nil, "running" while a run is under way and restart is not true (the
--                              old run then ends cancelled, reason replaced); nil, "off" while its extension is off.
--                              by ("player" when not given) is the by of the run's first batch
--   Machine:Post(run, event, data)              an event for that run (another run's is dropped)
--   Machine:Pause(run), :Resume(run), :Cancel(run, detail)     the outer events (run not given: the current run)
--   Machine:Wait(run, fn) -> ended              fn(info) once that run ended (at once when it has): info = { machine,
--                              run, phase, reason, detail, result }; nil, why for a run it does not know (an older one).
--                              A run that was started and never begins (its parent ended, its extension went off, the
--                              machine was defined anew first) ends cancelled for those who wait: detail parent or
--                              extension, or reason replaced
--   Machine:Status() -> info or nil             the current (or last) run
-- The run (m, what every hook gets; m.run, m.args, m.state, m.phase, m.machine; m.data is the behaviour's own table,
-- new with each run; every other field is the runtime's):
--   m:Post(event, data)        an event for this run
--   m:Publish(key, value)      sm.<ext>.<name>.pub.<key> (nil or S.NONE: no value). Within an event's handling the
--                              publishes are written with the event's batch (the last value of a key counts; a read
--                              in the same handler still sees the old one); outside one, at once, by "publish". What
--                              a run published goes when the next run starts
--   m:Done(result, detail), m:Fail(reason, detail)     ends the run, as an event of its own: what the caller does
--                              after it still runs. A reason of the behaviour's own: refused (the game said no: a red
--                              error line, a notice with only its okay button), timeout, lost, preempted
--   m:Start("<ext>.<name>", args) -> run        starts that machine as a child: its parent cell points here, this run
--                              gets the event child { machine, run, phase, reason, detail, result } when it ends, a
--                              pause or a resume of this run is the child's too, and when this run ends, however it
--                              does, the child is cancelled (detail "parent")
--   m:Wait(seconds), m:WaitFor(cond, seconds) -> S:Wait's result, m:Await(run, machine) -> the child's info
--                              in an activity only
--
-- The mailbox: one for all machines. An event is handled when it is posted, unless one is being handled: then it
-- waits its turn, and the outermost post returns when the mailbox is empty. At most M.BUDGET (200) events in one go:
-- the rest at the next frame, with a line in the log (machines that post to each other without end would freeze the
-- client). An event for a run that is no longer the current one, or that ended, is dropped with a line.
-- (An every's or an after's event has no data and is one table, posted again each time: a hook does not keep it.)
-- An event (ev: { name, data, cause, run }) goes to the state the run is in: its on, else its parent state's; none:
-- nothing happens (declined and expired fail the run with those reasons). What a state posts by itself (its every,
-- after and when, the answer to its confirmation) is that state's: one that waits its turn while the state is left is
-- dropped with a line, not handled by the state the run is in by then. A transition, in this order: guard (false:
-- nothing) -> exit, inner state first -> action -> enter, outer state first -> the batch on the tree -> the new
-- states' timers, conditions, confirmation and activity. Leaving a state ends its every, after, when, its activity
-- and its confirmation. To a sub-state of the state it is in, that state stays (its timers go on); to a state by its
-- own name, it is left and entered again. An error in a hook is reported and fails the run (reason error); a state
-- entered after it (its enter failed, or the action's) is not armed: no timers, conditions, confirmation or activity.
--
-- Activities: a state's activity(m, ev) runs as a coroutine from the moment the state is entered. m:Wait(seconds),
-- m:WaitFor(cond, seconds) (no seconds: no timeout) and m:Await(run) give way until then; the coroutine goes on
-- through the mailbox (an event of the runtime's), never from inside a callback of the tree. Leaving the state drops
-- the coroutine where it waits: nothing of it runs again, so what must be put back is written in exit. An error in it
-- fails the run (reason error, the message in detail) and is reported as a hook's is: to the error handler, with the
-- coroutine's stack after the message (the stack goes to the core's log too). Lua 5.1: a coroutine cannot
-- give way from inside pcall, a table.sort comparison, a gsub callback or a metamethod: the three waits raise an error
-- there. A coroutine is about 1 KB: a state entered several times a second uses after, not an activity.
--
-- Paused (the outer event pause, or manual and preempted): the timers stand still with the time they had left, the
-- activity is not woken, the states' when and the needs stand still (S:Idle: what comes and goes meanwhile posts
-- nothing), every event but the outer ones is held (at most M.HELD, the oldest dropped, one line in the log); resume
-- takes them up in the order they came, then judges the when once (one that holds now and did not as it paused posts
-- its event) and the needs. The
-- outer events are the runtime's own (a state's on cannot name them): pause, resume, cancel (ends cancelled), manual
-- (on_manual: pause, or fail with reason manual), preempted (pause), halted (fails with reason halted). A UI reload
-- ends everything: the branch is empty in the new session, runs count from 1 again, nothing is kept.
--
-- Asking the player: a machine with confirm or args has the capability <ext>.<name>.start (a Do: a proposal, queued
-- in combat as any; args plus restart). When it runs the run starts and the step answers { run }; undoing the
-- proposal cancels that run while it is still the current one (later: the undo fails and says the run is over). Without either it starts from Lua
-- only. These capabilities exist while M.Open() says so (the lab module sm, once Lab.lua is there). A state with
-- confirm proposes the step kit.sm.confirm { machine, run, state } when it is entered and stays; the outcome comes as
-- the event confirmed, declined or expired (the state has on.confirmed); leaving the state takes the proposal back.
-- Only the runtime posts those three and child (M.CORE): accepts, a timer or a when naming one is an error at the
-- definition, m:Post, Machine:Post and the post capability refuse them, and one that is not the runtime's is dropped
-- (otherwise lab.sm.post could click for the player).
-- A state's confirm.category is the machine's extension's own scope, as the start capability's is (<ext>.<category>:
-- the player who ticked it for the start is not asked again on the way); with none the step's scope is
-- kit.sm.<ext>.<name>, which nobody can tick: asked each time. kit.sm.confirm is not behind the lab's gate (it is
-- declared the first time a machine with such a state is defined, and proposed by the core alone).
--
-- Needs, before a run begins: when (a condition), machines ({ ["<ext>.<name>"] = "done" }: that machine's phase),
-- timeout. Not met: phase waiting, the cell waiting says what is missing ({ when = true, machines = { ids } }); the
-- conditions are watched and the run begins by itself; timeout seconds later it fails with reason blocked. (claims is
-- a later lab module's: taken and ignored, with a line.)
--
-- For the lab gate (the module sm: Out.Machines, State/Out.lua): M.Declare(ext, prefix) declares list, status, pause,
-- cancel, resume, wait and post on ext as <prefix><name>; M.Open and M.Refresh gate the start capabilities;
-- M.OnWaited(data) hears a wait capability's end.
-- What the runtime has to say for whoever debugs goes to the core's log (ns.Log, Kit.lua) as part "sm": M.Debug.
-- Everything hangs on tables (no pile of file-level locals: Lua 5.1 lets a function have 200 locals and 60 upvalues).
local _, ns = ...
local Kit, S, Clock, Cond, Schema = ns.Kit, ns.State, ns.Clock, ns.Cond, ns.Schema

local W = Kit:Words {
	zhCN = { SM = "状态机", CONFIRM = "步骤确认", LIST = "状态机列表", STATUS = "状态机状态", PAUSE = "状态机暂停",
		CANCEL = "状态机取消", RESUME = "状态机继续", WAIT = "状态机等待", POST = "状态机回报", RESUME_LINE = "继续：%s",
		STEP_LINE = "%s：%s", OVER = "%s 的这次运行已结束，无法撤销" },
	enUS = { SM = "Machines", CONFIRM = "Step confirmation", LIST = "Machines", STATUS = "A machine's state",
		PAUSE = "Pause a machine", CANCEL = "Cancel a machine", RESUME = "Resume a machine", WAIT = "Wait for a machine",
		POST = "Report to a machine", RESUME_LINE = "Resume: %s", STEP_LINE = "%s: %s",
		OVER = "That run of %s is over: nothing to undo" },
}

local M = {
	W = W,
	BUDGET = 200,                -- events handled in one go; more wait for the next frame
	HELD = 50,                   -- events held while a run is paused; more: the oldest are dropped
	REASONS = { done = true, blocked = true, lost = true, manual = true, preempted = true, halted = true, timeout = true,
		cancelled = true, declined = true, expired = true, replaced = true, reload = true, error = true, refused = true },
	PHASES = { waiting = true, running = true, paused = true, done = true, failed = true, cancelled = true },
	FINAL = { done = true, failed = true, cancelled = true },
	OUTER = { pause = "Paused", resume = "Resumed", cancel = "Cancelled", manual = "Manual", preempted = "Preempted",
		halted = "Halted" },
	-- the events only the runtime posts: the player's answer to a state's confirm (kit.sm.confirm ran; the proposal
	-- was declined, failed or expired) and a child run's end, which may be the player's answer in the child. No
	-- accepts, post, timer or when may name them: from outside they would answer for the player
	CORE = { confirmed = true, declined = true, expired = true, child = true },
	BY = { wake = "activity", needs = "needs", blocked = "timeout" },
	SPEC = { title = true, doc = true, args = true, confirm = true, needs = true, beat = true, initial = true,
		states = true, on_manual = true, pause = true, resume = true, cancel = true, accepts = true },
	STATE = { enter = true, exit = true, on = true, every = true, after = true, when = true, activity = true,
		states = true, initial = true, confirm = true },
	HANDLER = { to = true, guard = true, action = true, done = true, fail = true, detail = true },
	NEEDS = { when = true, machines = true, timeout = true, claims = true },
	CONFIRM = { title = true, category = true, preview = true, ttl = true },
	defs = {}, order = {},       -- "<ext>.<name>" -> machine; the ids as defined
	queue = { at = 0, n = 0 },   -- the mailbox: queue[at + 1 .. n] wait
	confirms = {},               -- proposal id -> { m, sc }: the confirmations the player has not answered
}
ns.Machines = M

local Machine, Run = {}, {}
Machine.__index, Run.__index = Machine, Run
M.Machine, M.Run = Machine, Run

-- a line in the core's log (ns.Log, part "sm": { t, time, text, part, what, machine, run, stack? }): what is "dropped"
-- (an event for a run that is not, or no longer, the current one, or of a state that was left), "budget" (more events
-- than BUDGET in one go), "activity" (an activity failed: stack), "claims", "write" (the tree refused a value),
-- "early" (started before its extension was on), "held" (events that came while paused were dropped), "cut" (a
-- start that an error past ns.Safe cut: M.Cut)
function M.Debug(what, def, run, text, stack)
	local line = ("sm %s %s#%s: %s"):format(what, def and def.id or "-", run and tostring(run) or "-", ns.Text(text))
	ns.Log(line, "sm", { what = what, machine = def and def.id or nil, run = run, stack = stack })
end

-- whether the start capabilities exist: always until there is a lab (Lab.lua), then only once the lab module sm is on
-- (Out.Machines, State/Out.lua, replaces this function and calls M.Refresh())
function M.Open()
	return ns.Lab == nil
end

function M.Get(id)
	return M.defs[id]
end

------------------------------------------------------------------------------------------------------------------------
-- the mailbox

function M.Push(e)
	local q = M.queue
	q.n = q.n + 1
	q[q.n] = e
	if not M.draining and not M.over then M.Drain() end
	return true
end

-- An error that gets past ns.Safe (the client's "script ran too long" does) leaves the mailbox open: the events
-- not handled yet are handled at the next frame, and the error goes on to whoever posted
function M.Drain()
	if M.draining then return end
	local q = M.queue
	M.draining, M.over = true, nil
	local ok, err = pcall(M.Round, q)
	local cut = M.at
	M.at, M.now = nil, nil
	if not ok and cut then pcall(M.Cut, cut, err) end   -- (still draining: what it posts waits its turn)
	M.draining = false
	if q.at == q.n then
		q.at, q.n = 0, 0
	else
		M.over = true                                   -- (until the next frame nothing more is handled)
		if M.later then M.later:Restart(0) else M.later = Clock:After(0, M.Drain) end
	end
	if not ok then error(err, 0) end
	if M.over then
		M.Debug("budget", nil, nil, ("more than %d events in one go (machines that post to each other?): %d wait for "
			.. "the next frame"):format(M.BUDGET, q.n - q.at))
	end
end

-- one go of the mailbox: at most BUDGET events
function M.Round(q)
	local budget = M.BUDGET
	while q.at < q.n and budget > 0 do
		budget = budget - 1
		local i = q.at + 1
		local e = q[i]
		q.at, q[i], M.at = i, nil, e
		ns.Safe(M.Handle, e)
		M.now, M.at = nil, nil
	end
end

-- the event being handled when an error got past ns.Safe (M.Drain): it is lost, as any. But a start that was cut would
-- leave its machine starting for ever (no next run could begin): the run ends failed, reason error, the detail says so -
-- as a run (its two batches) when it had become the machine's current one, else unborn (no cell written)
function M.Cut(e, err)
	local m, def = e.m, e.def
	if e.int ~= "start" or not m or m.final then return end
	local detail = ("its start was cut: %s"):format(ns.Text(err))
	M.Debug("cut", def, m.run, detail)
	if def.cur == m then
		if def.starting == m then def.starting = nil end
		return M.End(m, "failed", "error", detail, nil, "error")
	end
	M.Unborn(m, "error", detail, "failed")
end

function M.Handle(e)
	local def, int = e.def, e.int
	if int == "start" then return M.Started(def, e) end
	if int == "off" then return M.Off(def) end
	local m = def.cur
	if not m or m.run ~= e.run or m.final then
		if e.name then
			M.Debug("dropped", def, e.run, ("the event %s: %s"):format(ns.Text(e.name),
				m and m.run == e.run and "the run has ended" or ("the current run is %s"):format(m and m.run or "none")))
		end
		return
	end
	local sc = e.sc
	if sc and e.n and (sc.n ~= e.n or not sc.live or sc.m ~= m) then
		-- an event of a state's own (a timer's, a when's, a confirmation's answer) that waited its turn while the
		-- state was left: leaving a state ends them, so the state the run is in now does not get it
		M.Debug("dropped", def, e.run, ("the event %s: the state %s it came from was left"):format(ns.Text(e.name),
			sc.st.path))
		return
	end
	if int == "beat" then                               -- the heartbeat: the cell is written from here, so a mailbox that
		if m.phase == "running" then                    -- does not move shows as a beat that stopped
			m.beats = m.beats + 1
			def.beatCell = def.beatCell or M.p:Cell(def.sub.beat)
			def.beatCell:Set(m.beats, "beat")
		end
		return
	end
	M.now = m
	if int == "end" then return M.End(m, e.phase, e.reason, e.detail, e.result, e.by, nil, e) end
	local name = e.name
	local outer = name and M.OUTER[name]
	if outer then return M[outer](m, e) end
	if m.phase == "paused" then return M.Hold(m, e) end
	if int == "wake" then
		M.Wake(m, e)
	elseif int == "needs" then
		M.Needs(m, e)
	elseif int == "blocked" then
		if m.phase == "waiting" then M.End(m, "failed", "blocked", "needs", nil, "timeout") end
	elseif m.phase == "running" then
		M.Fire(m, e)
	end
	M.Settle(m, e)
end

-- after an event's handling: a hook that failed fails the run; else what was published is written
function M.Settle(m, e, by)
	if m.final then return end
	if m.fault then
		local fault = m.fault
		m.fault = nil
		return M.End(m, "failed", "error", fault, nil, "error", e and e.cause, e)
	end
	by = by or (e and (e.name or M.BY[e.int])) or "publish"
	for _ = 1, 4 do                                     -- (again: a subscriber told of the batch may have published)
		if not m.pend or m.final then break end
		M.Write(m, by, e and e.cause)
	end
end

------------------------------------------------------------------------------------------------------------------------
-- the tree

-- the run's cells to write with the next batch: { [sub-path] = value or S.NONE }
function M.Pend(m)
	local map = m.pend
	if not map then
		map = m.spare or {}
		m.spare, m.pend = nil, map
	end
	return map
end

-- the batch: what the run's hooks published and what the runtime set, by the event's name
function M.Write(m, by, cause)
	local map = m.pend
	if not map then return end
	m.pend, m.fresh = nil, nil
	local def = m.def
	def.wrote = true
	local ok, err = pcall(M.p.Patch, M.p, map, by, cause)
	if not ok then                                      -- a value the tree does not take: the runtime's own cells still go
		M.Debug("write", def, m.run, err)
		ns.Safe(error, ("%s: %s"):format(def.id, ns.Text(err)), 0)
		for sub in pairs(map) do
			if def.pubkey[sub] then map[sub] = nil end
		end
		local ended = map[def.sub["end"]]
		if type(ended) == "table" then map[def.sub["end"]] = { reason = ended.reason, detail = ended.detail } end
		pcall(M.p.Patch, M.p, map, by, cause)
	end
	for sub in pairs(map) do map[sub] = nil end
	if not m.pend then m.spare = map end
end

-- why v is no value for the tree, or nil: plain data (the tree looks again, and at secret values)
function M.Plain(v, depth)
	if S.IsSecret(v) then return nil end
	local t = type(v)
	if t == "string" or t == "number" or t == "boolean" then return nil end
	if t ~= "table" then
		return ("a value is plain data (strings, numbers, booleans, tables of them), not a %s"):format(t)
	end
	if depth > S.DEPTH then return ("a value is at most %d tables deep"):format(S.DEPTH) end
	for k, x in pairs(v) do
		if S.IsSecret(k) or (type(k) ~= "string" and type(k) ~= "number") then
			return "a table's keys are strings and numbers"
		end
		local why = M.Plain(x, depth + 1)
		if why then return why end
	end
end

-- whether v does as a detail: none, or a string (a secret one too: asked first, the tree keeps the mark for it)
function M.Words(v)
	return S.IsSecret(v) or v == nil or type(v) == "string"
end

-- every cell of the machine gone (its extension went off)
function M.Clear(def, by)
	if not def.wrote then return end
	def.wrote = nil
	local map = {}
	for _, sub in pairs(def.sub) do map[sub] = S.NONE end
	for key in pairs(def.pubs) do map[def.pubsub[key]] = S.NONE end
	def.pubs = {}
	pcall(M.p.Patch, M.p, map, by)
end

------------------------------------------------------------------------------------------------------------------------
-- hooks and how a run ends

-- a hook of the behaviour's: its answers after true; one that fails is reported and fails the run (M.Settle)
function M.Hook(m, fn, e)
	local ok, a = ns.Try(fn, m, e)
	if not ok then
		if not m.fault then m.fault = ns.Text(a) end
		return false
	end
	return true, a
end

-- an event's detail: its data when a string, or its data's detail (a secret value is none: judged before anything
-- else is asked of it)
function M.Detail(e)
	local d = e and e.data
	if S.IsSecret(d) then return nil end
	if type(d) == "table" then
		d = d.detail
		if S.IsSecret(d) then return nil end
	end
	if type(d) == "string" then return d end
	return nil
end

function M.Info(m)
	return { machine = m.def.id, run = m.run, phase = m.phase, reason = m.reason, detail = m.detail, result = m.result }
end

-- the run ends: the states it is in are left (inner first; their exit hooks), then `action` (a transition's), the
-- machine's cancel hook when it is cancelled, the last batch; then those who wait for it hear, its children are
-- cancelled, its parent gets the event child
-- An error that gets past the protected calls (the client's "script ran too long") does not leave it ending: the
-- latch goes, and a later end (a cancel) ends it
function M.End(m, ...)
	if m.final or m.ending then return end
	m.ending = true
	local ok, err = pcall(M.Ending, m, ...)
	m.ending = nil
	if not ok then error(err, 0) end
end

function M.Ending(m, phase, reason, detail, result, by, cause, e, action)
	local def = m.def
	e = e or { name = by, run = m.run }
	if m.fresh then
		-- it ends before its first batch was written (its conditions do not compile; a hook of its first states defined
		-- the machine anew): that batch goes first and by itself, with no phase yet, so that every run has the batch
		-- that starts it (run written, end gone) and, after it, the batch that ends it (end written)
		M.Pend(m)[def.sub.phase] = S.NONE
		M.Write(m, m.by)
	end
	if m.sub then M.Leave(m, m.sub, e) end
	if m.top then M.Leave(m, m.top, e) end
	M.Unwatch(def)
	if action then M.Hook(m, action, e) end
	if phase == "cancelled" and def.spec.cancel then M.Hook(m, def.spec.cancel, e) end
	M.Unneed(m)
	if def.beatTimer then def.beatTimer:Cancel() end
	m.phase, m.reason, m.detail, m.result = phase, reason, detail, result
	m.fault = nil                                       -- (a hook that failed while it ended was reported: the end stands)
	local map, sub = M.Pend(m), def.sub
	map[sub.phase], map[sub.waiting] = phase, S.NONE
	map[sub["end"]] = { reason = reason, detail = detail, result = result }
	M.Write(m, by, cause)
	M.Unhold(m)
	m.final, m.ending, m.held = true, nil, {}
	for _, c in ipairs(m.children) do
		local child, coming = c.def.cur, c.def.starting
		if coming and coming.run == c.run then             -- (started and not begun yet: it never does)
			M.Unborn(coming, "cancelled", "parent")
		elseif child and child.run == c.run and not child.final then
			M.Push({ def = c.def, run = c.run, name = "cancel", data = "parent" })
		end
	end
	local info = M.Info(m)
	local waiters = m.waiters
	m.waiters = {}
	for _, fn in ipairs(waiters) do ns.Safe(fn, info) end
	local parent = m.parent
	if parent and parent.def.cur == parent and not parent.final then M.ChildEnded(parent, m, info) end
end

-- a run that was started and will not begin (its parent ended, its extension went off, its machine was defined anew
-- before the mailbox came to it): it counts as cancelled (phase: failed, for a start that was cut: M.Cut), and those
-- who wait for it hear so (no cell is written: it never was the machine's run)
function M.Unborn(m, reason, detail, phase)
	local def = m.def
	if def.starting == m then def.starting = nil end
	if m.dead then return end
	m.dead, m.final, m.phase, m.reason, m.detail = true, true, phase or "cancelled", reason, detail
	local info = M.Info(m)
	local waiters = m.waiters
	m.waiters = {}
	for _, fn in ipairs(waiters) do ns.Safe(fn, info) end
	local parent = m.parent
	if parent and parent.def.cur == parent and not (parent.final or parent.ending) then M.ChildEnded(parent, m, info) end
end

function M.ChildEnded(parent, m, info)
	local entry
	for _, c in ipairs(parent.children) do
		if c.def == m.def and c.run == m.run then
			c.info, entry = info, c
		end
	end
	M.Push({ def = parent.def, run = parent.run, name = "child", data = info, core = true })
	for _, sc in ipairs({ parent.scSub or false, parent.scTop or false }) do
		if sc and sc.live and sc.co and entry and sc.await == entry then
			sc.await = nil
			M.Push(M.Waking(parent, sc, sc.co, sc.tick, info))
		end
	end
end

------------------------------------------------------------------------------------------------------------------------
-- states: entered, armed (their timers, conditions, confirmation, activity), left

function M.Enter(m, st, e)
	if st.parent then m.sub = st else m.top, m.sub = st, nil end
	m.state = st.path
	if st.enter then M.Hook(m, st.enter, e) end
end

-- a timer of a state's every or after came due. Its event has no data: one table for the timer, the run and the time
-- the state was entered, posted each time (an every of 0.1 s would make ten tables a second otherwise), so a hook
-- neither keeps nor changes it. sc, n: the state's scope and which entering of it this is (M.Handle drops the event
-- once the state was left)
function M.Timed(timer)
	local e, sc = timer.mev, timer.msc
	if not e or e.run ~= timer.mrun or e.n ~= sc.n then
		e = { def = timer.mdef, run = timer.mrun, name = timer.mname, sc = sc, n = sc.n }
		timer.mev = e
	end
	M.Push(e)
end

-- the scope of a state: what runs while the run is in it. One per state, used again each time it is entered (a
-- machine runs one run at a time); sc.n counts the times it was entered
function M.Scope(m, st)
	local def = m.def
	local sc = st.sc
	if not sc then
		sc = { st = st, tick = 0, n = 0, watches = {}, who = { who = "sm " .. def.id .. " " .. st.path } }
		st.sc = sc
		for _, w in ipairs(st.when) do
			w.fn = function(holds, rec)
				local run = sc.m
				if holds and sc.live and run then
					M.Push({ def = def, run = run.run, name = w.name, cause = rec and rec.seq or nil, sc = sc, n = sc.n })
				end
			end
		end
	end
	return sc
end

function M.Arm(m, st, e)
	if m.final or m.ending then return end              -- (a hook ended the run by defining its machine anew)
	if m.fault then return end                          -- (a hook failed: the run fails once the event is handled)
	local def = m.def
	local sc = M.Scope(m, st)
	sc.m, sc.live, sc.n = m, true, sc.n + 1
	if st.parent then m.scSub = sc else m.scTop = sc end
	for _, t in ipairs(st.timers) do
		local timer = t.timer
		if timer then
			timer:Restart()
		else
			timer = t.every and Clock:Every(t.seconds, M.Timed) or Clock:After(t.seconds, M.Timed)
			timer.mdef, timer.mname, timer.msc, t.timer = def, t.name, sc, timer
		end
		timer.mrun = m.run
	end
	local watches = sc.watches                          -- (kept for the run: made the first time the state is entered,
	for i, w in ipairs(st.when) do                      -- standing still while the run is in another state)
		local token = watches[i]
		local holds = token and S:Idle(token, false)
		if holds == nil then
			token, holds = S:Watch(w.c, w.fn, sc.who)
			watches[i] = token
		end
		if holds then                                    -- true as the state is entered
			M.Push({ def = def, run = m.run, name = w.name, sc = sc, n = sc.n })
		end
	end
	if st.confirm then M.Ask(m, st, sc) end
	if st.activity then
		sc.co = coroutine.create(st.activity)
		M.Resume(m, sc, m, e)
	end
end

function M.Disarm(sc)
	sc.live = false
	for _, t in ipairs(sc.st.timers) do
		if t.timer then t.timer:Cancel() end
	end
	for i = 1, #sc.watches do S:Idle(sc.watches[i], true) end     -- (ended with the run: M.Unwatch)
	sc.co, sc.await = nil, nil                          -- the activity is dropped where it waits
	if sc.wait then sc.wait:Cancel() end
	if sc.waitid then
		S:Unwait(sc.waitid)
		sc.waitid = nil
	end
	sc.confirming = nil
	local pid = sc.proposal
	if pid then                                         -- the proposal nobody answered is taken back
		sc.proposal, M.confirms[pid] = nil, nil
		pcall(ns.Act, "decline", pid)
	end
end

-- the run is over: the watches its states kept for it end
function M.Unwatch(def)
	local list = def.list
	for i = 1, #list do
		local sc = list[i].sc
		local watches = sc and sc.watches
		for j = watches and #watches or 0, 1, -1 do
			S:Off(watches[j])
			watches[j] = nil
		end
	end
end

function M.Leave(m, st, e)
	local sc = st.sc
	if sc and sc.live and sc.m == m then M.Disarm(sc) end
	if st.parent then m.sub, m.scSub = nil, nil else m.top, m.scTop = nil, nil end
	if st.exit then M.Hook(m, st.exit, e) end
end

-- the event goes to the state the run is in
function M.Fire(m, e)
	local name = e.name
	if M.CORE[name] and not e.core then                 -- (the entries refuse it already: whatever else gets one here)
		return M.Debug("dropped", m.def, m.run, ("the event %s: %s"):format(name, M.CoreWhy(name)))
	end
	local h = (m.sub and m.sub.on[name]) or (m.top and m.top.on[name])
	if not h then
		if name == "declined" or name == "expired" then
			M.End(m, "failed", name, M.Detail(e), nil, name, e.cause, e)
		end
		return
	end
	if h.guard then
		local ok, pass = M.Hook(m, h.guard, e)
		if not ok or not pass then return end
	end
	if h.done then
		return M.End(m, "done", "done", h.done ~= true and h.done or h.detail, nil, name, e.cause, e, h.action)
	elseif h.fail then
		return M.End(m, "failed", h.fail, h.detail, nil, name, e.cause, e, h.action)
	end
	local to = h.to
	if not to then
		if h.action then M.Hook(m, h.action, e) end
		return
	end
	local top = m.top
	local outer = to.parent or to
	local keep = to.parent ~= nil and to.parent == top   -- to a sub-state of the state it is in: that one stays
	if m.sub then M.Leave(m, m.sub, e) end
	if not keep then M.Leave(m, top, e) end
	if h.action then M.Hook(m, h.action, e) end
	if not keep then M.Enter(m, outer, e) end
	local inner = to.parent and to or outer.initial
	if inner then M.Enter(m, inner, e) end
	if m.final then return end                          -- (a hook ended the run by defining its machine anew: its end
	M.Pend(m)[m.def.sub.state] = m.state                -- was its last batch)
	M.Write(m, name, e.cause)
	if not keep then M.Arm(m, outer, e) end
	if inner then M.Arm(m, inner, e) end
end

------------------------------------------------------------------------------------------------------------------------
-- activities

function M.Stack(co)
	if type(debugstack) == "function" then
		local ok, s = pcall(debugstack, co)
		if ok and type(s) == "string" then return s end
	end
	if type(debug) == "table" and type(debug.traceback) == "function" then
		local ok, s = pcall(debug.traceback, co)
		if ok and type(s) == "string" then return s end
	end
	return ""
end

-- the activity goes on (or begins) with these values; one that fails fails the run
function M.Resume(m, sc, a, b)
	local co = sc.co
	local ok, err = coroutine.resume(co, a, b)
	if ok then
		if coroutine.status(co) == "dead" and sc.co == co then sc.co = nil end
		return
	end
	if sc.co == co then sc.co = nil end
	local text, stack = ns.Text(err), M.Stack(co)
	M.Debug("activity", m.def, m.run, text, stack)
	-- as a hook's error: to the error handler too, with the coroutine's own stack (the handler's is the mailbox's)
	local handler = geterrorhandler and geterrorhandler()
	if handler then pcall(handler, stack ~= "" and (text .. "\n" .. stack) or text) end
	if not m.fault then m.fault = text end
end

function M.Wake(m, e)
	local sc = e.sc
	if sc.live and sc.m == m and sc.co and sc.co == e.co and sc.tick == e.tick then M.Resume(m, sc, e.value) end
end

-- the scope whose activity is the coroutine that runs now, or an error
function M.Acting(m, what)
	local co = coroutine.running()
	local sc
	if co and m.def.cur == m and not m.final then
		if m.scSub and m.scSub.co == co then sc = m.scSub elseif m.scTop and m.scTop.co == co then sc = m.scTop end
	end
	if not sc then error(("m:%s is for the activity of a state the run is in"):format(what), 3) end
	sc.tick = sc.tick + 1
	return sc
end

-- the event that wakes a scope's activity: one table for the scope, used again each time (an activity waits for one
-- thing at a time; one posted twice is handled once: the second finds another tick)
function M.Waking(m, sc, co, tick, value, cause)
	local e = sc.wev
	if not e then
		e = { int = "wake", sc = sc }
		sc.wev = e
	end
	e.def, e.run, e.co, e.tick, e.value, e.cause = m.def, m.run, co, tick, value, cause
	return e
end

function M.Woke(timer)
	local sc = timer.msc
	local m = sc.m
	if sc.live and sc.co and m then M.Push(M.Waking(m, sc, sc.co, sc.tick)) end
end

function Run:Wait(seconds)
	if not ns.Finite(seconds) or seconds < 0 then error("m:Wait(seconds): seconds is a number, 0 or more", 2) end
	local sc = M.Acting(self, "Wait(seconds)")
	if sc.wait then
		sc.wait:Restart(seconds)
	else
		sc.wait = Clock:After(seconds, M.Woke)
		sc.wait.msc = sc
	end
	return coroutine.yield()
end

function Run:WaitFor(cond, seconds)
	if seconds ~= nil and (type(seconds) ~= "number" or not (seconds >= 0)) then
		error("m:WaitFor(cond, seconds): seconds is a number, 0 or more (not given: no timeout)", 2)
	end
	local c, err = Cond.Build(cond)
	if not c then error("m:WaitFor(cond, seconds): " .. err, 2) end
	local sc = M.Acting(self, "WaitFor(cond, seconds)")
	local m, co, tick, waiting = self, sc.co, sc.tick, false
	local id, ended, result = S:Wait(c, seconds or math.huge, function(r)
		if not waiting then return end                  -- (ended at once: the result is returned)
		if sc.waitid == r.id then sc.waitid = nil end
		M.Push(M.Waking(m, sc, co, tick, r, r.rec and r.rec.seq or nil))
	end, sc.who)
	if ended then return result end
	waiting, sc.waitid = true, id
	return coroutine.yield()
end

-- the child of this run with that run number (machine: its id, needed when two children share the number)
function M.Child(m, run, machine)
	local found
	for _, c in ipairs(m.children) do
		if c.run == run and (machine == nil or c.def.id == machine) then
			if found then return nil, ("two children have run %s: m:Await(run, machine) names the machine"):format(run) end
			found = c
		end
	end
	if not found then return nil, ("this run started no child with run %s"):format(ns.Text(run)) end
	return found
end

function Run:Await(run, machine)
	local child, why = M.Child(self, run, machine)
	if not child then error("m:Await(run, machine): " .. why, 2) end
	local sc = M.Acting(self, "Await(run, machine)")
	if child.info then return child.info end
	sc.await = child
	return coroutine.yield()
end

------------------------------------------------------------------------------------------------------------------------
-- what a run can do

function Run:Post(event, data)
	if type(event) ~= "string" or event == "" then error("m:Post(event, data): event is a name", 2) end
	if M.CORE[event] then error("m:Post(event, data): " .. M.CoreWhy(event), 2) end
	return M.Push({ def = self.def, run = self.run, name = event, data = data })
end

function Run:Publish(key, value)
	if type(key) ~= "string" or not key:match("^[%w_]+$") then
		error("m:Publish(key, value): key is letters, digits and _", 2)
	end
	local none = not S.IsSecret(value) and (value == nil or value == S.NONE)   -- (a secret value: asked first)
	local why = not none and M.Plain(value, 1)
	if why then error(("m:Publish(%s, value): %s"):format(key, why), 2) end
	local def = self.def
	if def.cur ~= self or (self.final and not self.ending) then return false end
	local sub = def.pubsub[key]
	if not sub then
		sub = def.dot .. "pub." .. key
		if #sub + 3 > S.PATH_BYTES then
			error(("m:Publish(%s, value): sm.%s is longer than %d bytes"):format(key, sub, S.PATH_BYTES), 2)
		end
		def.pubsub[key], def.pubkey[sub] = sub, key
	end
	def.pubs[key] = true
	if none then value = S.NONE end
	M.Pend(self)[sub] = value
	if M.now ~= self and not self.ending then M.Write(self, "publish") end   -- (else with the event's batch)
	return true
end

function Run:Done(result, detail)
	local why = (S.IsSecret(result) or result ~= nil) and M.Plain(result, 1)
	if why then error("m:Done(result, detail): " .. why, 2) end
	if not M.Words(detail) then error("m:Done(result, detail): detail is a string", 2) end
	return M.Push({ def = self.def, run = self.run, int = "end", name = "done", phase = "done", reason = "done",
		detail = detail, result = result, by = "done" })
end

function Run:Fail(reason, detail)
	if not M.REASONS[reason] or reason == "done" then
		error(("m:Fail(reason, detail): reason is one of %s (the behaviour's own words go in detail)")
			:format(M.Keys(M.REASONS, "done")), 2)
	end
	if not M.Words(detail) then error("m:Fail(reason, detail): detail is a string", 2) end
	return M.Push({ def = self.def, run = self.run, int = "end", name = "fail", phase = "failed", reason = reason,
		detail = detail, by = "fail" })
end

function Run:Start(id, args)
	local def = M.defs[id]
	if not def then error(("m:Start(machine, args): no machine %s"):format(ns.Text(id)), 2) end
	if self.def.cur ~= self or self.final then return nil, "ended" end
	return M.Start(def, args, "parent", false, self, 2)
end

------------------------------------------------------------------------------------------------------------------------
-- starting

function M.Start(def, args, by, restart, parent, level)
	if by ~= nil and type(by) ~= "string" then error("Machine:Start(args, by, restart): by is a string", level + 1) end
	local ok, a = pcall(Schema.Check, def.schema, args)
	if not ok then error(ns.Text(a), level + 1) end
	if not (def.ext.active and M.kit.active) then
		if not def.early and not def.ext.active and ns.IsOn(def.ext.id) then    -- (not on yet: said once)
			def.early = true
			M.Debug("early", def, nil, "started before its extension is on (a file's body runs before it is): not "
				.. "started; start it from the extension's setup or later")
		end
		return nil, "off"
	end
	local cur = def.cur
	if not restart and (def.starting or (cur and not cur.final)) then return nil, "running" end
	def.runs = def.runs + 1
	local m = setmetatable({ def = def, machine = def, run = def.runs, args = a, data = {}, by = by or "player",
		parent = parent, phase = "starting", held = {}, children = {}, waiters = {} }, Run)
	def.starting = m
	-- (a child is its parent's before it starts: one started with the mailbox idle may have ended when Push returns)
	if parent then parent.children[#parent.children + 1] = { def = def, run = m.run } end
	M.Push({ def = def, int = "start", m = m, name = "start", data = a, by = m.by, run = m.run })
	return m.run
end

function M.Started(def, e)
	local m = e.m
	if def.starting == m then def.starting = nil end
	if m.dead then return end                           -- (its extension went off, or it was defined anew, meanwhile)
	local old = def.cur
	if old and not old.final then M.End(old, "cancelled", "replaced", nil, nil, "restart") end
	def.cur, M.now, m.start, m.fresh = m, m, e, true
	local map, sub = M.Pend(m), def.sub
	map[sub.run] = m.run                                -- the run's first batch: what the run before left goes
	map[sub["end"]], map[sub.waiting], map[sub.state], map[sub.beat] = S.NONE, S.NONE, S.NONE, S.NONE
	map[sub.parent] = m.parent and { machine = m.parent.def.id, run = m.parent.run } or S.NONE
	for key in pairs(def.pubs) do map[def.pubsub[key]] = S.NONE end
	def.pubs = {}
	local why = M.Compile(def)
	if why then return M.End(m, "failed", "error", why, nil, m.by, nil, e) end
	local missing = M.Unmet(m)
	if missing then
		m.phase = "waiting"
		map[sub.phase], map[sub.waiting] = "waiting", missing
		M.Write(m, m.by)
	else
		M.Begin(m, m.by)
	end
	M.Settle(m, e, m.by)
end

-- the run begins: its first states are entered (the hooks get the start event: { name = "start", data = args, by })
function M.Begin(m, by, cause)
	local def, e = m.def, m.start
	m.phase, m.begun = "running", true                  -- (begun: its hooks may have changed the game)
	local top = def.initial
	M.Enter(m, top, e)
	local inner = top.initial
	if inner then M.Enter(m, inner, e) end
	if m.final then return end                          -- (a hook ended the run by defining its machine anew: its end
	local map, sub = M.Pend(m), def.sub                 -- was its last batch)
	map[sub.phase], map[sub.state], map[sub.waiting] = "running", m.state, S.NONE
	if def.beat then
		m.beats = 0
		map[sub.beat] = 0
	end
	M.Write(m, by, cause)
	M.Arm(m, top, e)
	if inner then M.Arm(m, inner, e) end
	if def.beat then
		local timer = def.beatTimer
		if timer then timer:Restart(def.beat) else
			timer = Clock:Every(def.beat, M.Beat)
			timer.mdef, def.beatTimer = def, timer
		end
	end
end

-- the heartbeat's timer came due: an event of the runtime's (int "beat"; one table for the timer and the run, as a
-- state's timers'), handled by the mailbox as any
function M.Beat(timer)
	local def = timer.mdef
	local m = def.cur
	if not m or m.final or m.phase ~= "running" then return end
	local e = timer.mev
	if not e or e.run ~= m.run then
		e = { def = def, run = m.run, int = "beat" }
		timer.mev = e
	end
	M.Push(e)
end

-- the conditions of the machine, compiled once: nil, or why one is none (said to the developer)
function M.Compile(def)
	if def.compiled then return nil end
	for _, st in ipairs(def.list) do
		for _, w in ipairs(st.when) do
			if not w.c then
				local c, err = Cond.Build(w.cond)
				if not c then return ("state %s: when.%s: %s"):format(st.path, w.name, err) end
				w.c = c
			end
		end
	end
	for _, item in ipairs(def.needs and def.needs.items or S.EMPTY) do
		if not item.c then
			local c, err = Cond.Build(item.cond)
			if not c then return ("needs.%s: %s"):format(item.machine and "machines" or "when", err) end
			item.c = c
		end
	end
	def.compiled = true
end

------------------------------------------------------------------------------------------------------------------------
-- needs

-- what of the needs is not met, as the cell waiting says it; nil: all are
function M.Missing(needs)
	local out
	for _, item in ipairs(needs.items) do
		if not item.holds then
			out = out or {}
			if item.machine then
				out.machines = out.machines or {}
				out.machines[#out.machines + 1] = item.machine
			else
				out.when = true
			end
		end
	end
	return out
end

-- the needs as the run starts: nil when all are met; else they are watched (and timed) and what is missing
function M.Unmet(m)
	local def = m.def
	local needs = def.needs
	if not needs then return nil end
	local all = true
	for _, item in ipairs(needs.items) do
		item.holds = item.c:Holds() and true or false
		all = all and item.holds
	end
	if all then return nil end
	m.needing = {}
	for i, item in ipairs(needs.items) do
		if not item.fn then
			item.fn = function(holds, rec)
				item.holds = holds and true or false
				local run = def.cur
				if run and run.needing and not run.final then
					M.Push({ def = def, run = run.run, int = "needs", cause = rec and rec.seq or nil })
				end
			end
		end
		local token, holds = S:Watch(item.c, item.fn, def.who)
		m.needing[i], item.holds = token, holds and true or false
	end
	local missing = M.Missing(needs)
	if not missing then                                 -- (met by what subscribing read)
		M.Unneed(m)
		return nil
	end
	if needs.timeout then
		local timer = needs.timer
		if timer then timer:Restart(needs.timeout) else
			timer = Clock:After(needs.timeout, function()
				local run = def.cur
				if run and run.needing and not run.final then M.Push({ def = def, run = run.run, int = "blocked" }) end
			end)
			needs.timer = timer
		end
	end
	return missing
end

function M.Unneed(m)
	local tokens = m.needing
	if not tokens then return end
	m.needing = nil
	for _, token in ipairs(tokens) do S:Off(token) end
	local needs = m.def.needs
	if needs and needs.timer then needs.timer:Cancel() end
end

-- a need changed (or the run is back from a pause): begun when all are met, else the cell waiting follows
function M.Needs(m, e)
	if m.phase ~= "waiting" then return end
	local missing = M.Missing(m.def.needs)
	if not missing then
		M.Unneed(m)
		return M.Begin(m, "needs", e.cause)
	end
	M.Pend(m)[m.def.sub.waiting] = missing
	M.Write(m, "needs", e.cause)
end

------------------------------------------------------------------------------------------------------------------------
-- the outer events

-- the timers of the run stand still (on) or go on. Its states' when and its needs stand still too (S:Idle): a
-- condition that comes and goes while it is paused posts nothing (M.Rejudge, as it goes on, judges them once)
function M.Freeze(m, on)
	local how = on and "Pause" or "Resume"
	for _, sc in ipairs({ m.scTop or false, m.scSub or false }) do
		if sc then
			for _, t in ipairs(sc.st.timers) do
				if t.timer then t.timer[how](t.timer) end
			end
			if sc.wait then sc.wait[how](sc.wait) end
			if sc.waitid then S:PauseWait(sc.waitid, on) end
			if on then
				local was = sc.was or {}
				sc.was = was
				for i, token in ipairs(sc.watches) do was[i] = S:Idle(token, true) and true or false end
			end
		end
	end
	local def = m.def
	if def.beatTimer then def.beatTimer[how](def.beatTimer) end
	if m.needing then
		if def.needs.timer then def.needs.timer[how](def.needs.timer) end
		if on then
			for _, token in ipairs(m.needing) do S:Idle(token, true) end
		end
	end
end

-- the run goes on: its states' when and its needs are judged once, as things are now. A when that holds now and did
-- not as the run was paused posts its event (after the events held meanwhile); the needs are read again (M.Resumed
-- posts "needs")
function M.Rejudge(m)
	local def = m.def
	for _, sc in ipairs({ m.scTop or false, m.scSub or false }) do
		if sc and sc.live and sc.m == m then
			local was = sc.was or S.EMPTY
			for i, token in ipairs(sc.watches) do
				local holds = S:Idle(token, false)
				if holds and not was[i] then
					M.Push({ def = def, run = m.run, name = sc.st.when[i].name, sc = sc, n = sc.n })
				end
			end
			sc.was = nil
		end
	end
	if m.needing then
		for i, token in ipairs(m.needing) do
			local holds = S:Idle(token, false)
			if holds ~= nil then def.needs.items[i].holds = holds and true or false end
		end
	end
end

-- an event that comes while the run is paused waits for it to go on: at most M.HELD of them, the oldest dropped (an
-- executor that reports again and again while nobody resumes)
function M.Hold(m, e)
	local held = m.held
	held[#held + 1] = e
	if #held > M.HELD then
		table.remove(held, 1)
		m.dropped = (m.dropped or 0) + 1
	end
end

-- the events held meanwhile are taken up (the run goes on) or let go (it ended): those dropped are said in one line
function M.Unhold(m)
	local n = m.dropped
	if not n then return end
	m.dropped = nil
	M.Debug("held", m.def, m.run, ("%d events that came while it was paused were dropped (at most %d are held)")
		:format(n, M.HELD))
end

function M.Paused(m, e)
	if m.phase ~= "running" and m.phase ~= "waiting" then return end
	m.back, m.phase = m.phase, "paused"
	M.Freeze(m, true)
	if m.def.spec.pause then M.Hook(m, m.def.spec.pause, e) end
	M.Pend(m)[m.def.sub.phase] = "paused"
	M.Write(m, e.name, e.cause)
	for _, c in ipairs(m.children) do
		local child = c.def.cur
		if child and child.run == c.run and (child.phase == "running" or child.phase == "waiting") then
			child.pausedBy = m
			M.Push({ def = c.def, run = c.run, name = "pause" })
		end
	end
	M.Settle(m, e)
end

function M.Resumed(m, e)
	if m.phase ~= "paused" then return end
	m.phase, m.back = m.back, nil
	M.Freeze(m, false)
	if m.def.spec.resume then M.Hook(m, m.def.spec.resume, e) end
	M.Pend(m)[m.def.sub.phase] = m.phase
	M.Write(m, e.name, e.cause)
	local held = m.held
	m.held = {}
	M.Unhold(m)
	for _, x in ipairs(held) do M.Push(x) end           -- what came meanwhile, in the order it came
	M.Rejudge(m)                                        -- (its when and needs, as things are now)
	if m.phase == "waiting" then M.Push({ def = m.def, run = m.run, int = "needs" }) end
	for _, c in ipairs(m.children) do
		local child = c.def.cur
		if child and child.run == c.run and child.pausedBy == m then
			child.pausedBy = nil
			M.Push({ def = c.def, run = c.run, name = "resume" })
		end
	end
	M.Settle(m, e)
end

function M.Cancelled(m, e)
	M.End(m, "cancelled", "cancelled", M.Detail(e), nil, "cancel", e.cause, e)
end

function M.Manual(m, e)
	if m.def.manual == "fail" then return M.End(m, "failed", "manual", M.Detail(e), nil, "manual", e.cause, e) end
	M.Paused(m, e)
end

function M.Preempted(m, e)
	M.Paused(m, e)
end

function M.Halted(m, e)
	M.End(m, "failed", "halted", M.Detail(e), nil, "halted", e.cause, e)
end

------------------------------------------------------------------------------------------------------------------------
-- the machine

function Machine:Start(args, by, restart)
	return M.Start(self, args, by, restart, nil, 2)
end

-- the run `run` names (not given: the current one) while it is under way, or nil
function M.Live(def, run)
	local m = def.cur
	if not m or m.final or (run ~= nil and m.run ~= run) then return nil end
	return m
end

function Machine:Post(run, event, data)
	if type(run) ~= "number" or type(event) ~= "string" or event == "" then
		error("Machine:Post(run, event, data): run is a run's number, event a name", 2)
	end
	if M.CORE[event] then error("Machine:Post(run, event, data): " .. M.CoreWhy(event), 2) end
	return M.Push({ def = self, run = run, name = event, data = data })
end

function Machine:Pause(run)
	local m = M.Live(self, run)
	return m ~= nil and M.Push({ def = self, run = m.run, name = "pause" })
end

function Machine:Resume(run)
	local m = M.Live(self, run)
	return m ~= nil and M.Push({ def = self, run = m.run, name = "resume" })
end

function Machine:Cancel(run, detail)
	local m = M.Live(self, run)
	return m ~= nil and M.Push({ def = self, run = m.run, name = "cancel", data = detail })
end

function Machine:Status()
	local m = self.cur
	if not m then return nil end
	local info = M.Info(m)
	info.state = m.state
	return info
end

function Machine:Wait(run, fn)
	if fn == nil and type(run) == "function" then run, fn = nil, run end
	if type(fn) ~= "function" or (run ~= nil and type(run) ~= "number") then
		error("Machine:Wait(run, fn): run is a run's number (not given: the current run), fn a function", 2)
	end
	local m = self.starting
	if not m or (run ~= nil and m.run ~= run) then m = self.cur end
	if not m or m.dead or (run ~= nil and m.run ~= run) then return nil, "no such run" end
	if m.final then
		ns.Safe(fn, M.Info(m))
		return true
	end
	m.waiters[#m.waiters + 1] = fn
	return false
end

-- its extension went off: the run under way is cancelled (detail "extension"), its cells go
function M.Off(def)
	if def.ext.active then return end
	local m = def.cur
	if m and not m.final then M.End(m, "cancelled", "cancelled", "extension", nil, "off") end
	M.Clear(def, "off")
end

-- (told before the extension's branches are emptied, S.OnOff: a when of its machine that reads its own branch does
-- not come true by the values going)
S.OnOff(function(ext)
	for _, id in ipairs(M.order) do
		local def = M.defs[id]
		if def.ext == ext then
			if def.starting then M.Unborn(def.starting, "cancelled", "extension") end
			if def.wrote or (def.cur and not def.cur.final) then M.Push({ def = def, int = "off" }) end
		end
	end
end)

------------------------------------------------------------------------------------------------------------------------
-- defining one: the spec is checked whole, then takes the place of the one before

function M.Bad(id, text, ...)
	error(("%s: %s"):format(id, select("#", ...) > 0 and text:format(...) or text), 0)
end

-- why an event of M.CORE's comes from the runtime alone (accepts, post, a timer, a when name it: an error)
function M.CoreWhy(event)
	if event == "child" then
		return "child is the runtime's own event (a child run ended; it may carry the player's answer there): "
			.. "only the runtime posts it"
	end
	return ("%s is the player's answer to a state's confirm: only the click on kit.sm.confirm (or its proposal "
		.. "declined or expired) posts it, nothing from outside"):format(event)
end

-- the names of a set in one line, sorted (but: left out)
function M.Keys(set, but)
	local out = {}
	for k in pairs(set) do
		if k ~= but then out[#out + 1] = tostring(k) end
	end
	table.sort(out)
	return table.concat(out, ", ")
end

function M.Sorted(t)
	local out = {}
	for k in pairs(t) do out[#out + 1] = k end
	table.sort(out, function(a, b) return tostring(a) < tostring(b) end)
	return out
end

-- every key of t is one of known
function M.Fields(id, what, t, known)
	for _, k in ipairs(M.Sorted(t)) do
		if not known[k] then M.Bad(id, "%s has no field %s (it has %s)", what, ns.Text(k), M.Keys(known)) end
	end
end

function M.Fn(id, what, v)
	if v ~= nil and type(v) ~= "function" then M.Bad(id, "%s is a function", what) end
end

function M.Title(id, what, v, must)
	if (v == nil and must) or (v ~= nil and type(v) ~= "string" and type(v) ~= "function") then
		M.Bad(id, "%s is a text (a string, or L\"KEY\")", what)
	end
end

-- a confirm: { title, category?, preview?, ttl? }
function M.Confirm(id, what, c, must)
	if type(c) ~= "table" then M.Bad(id, "%s is { title, category }", what) end
	M.Fields(id, what, c, M.CONFIRM)
	M.Title(id, what .. ".title", c.title, must)
	if c.category ~= nil and (type(c.category) ~= "string" or not c.category:match("^[a-z][a-z0-9_.]*$")) then
		M.Bad(id, "%s.category is a scope's name (lowercase letters, digits, _ and .)", what)
	end
	M.Fn(id, what .. ".preview", c.preview)
	if c.ttl ~= nil and not ns.Finite(c.ttl) then M.Bad(id, "%s.ttl is seconds", what) end
end

function M.State(id, name, s, parent, b)
	if type(name) ~= "string" or not name:match("^[%w_]+$") then
		M.Bad(id, "a state's name is letters, digits and _ (not %s)", ns.Text(name))
	end
	local path = parent and (parent.name .. "." .. name) or name
	local what = "state " .. path
	if type(s) ~= "table" then M.Bad(id, "%s is a table", what) end
	M.Fields(id, what, s, M.STATE)
	M.Fn(id, what .. ": enter", s.enter)
	M.Fn(id, what .. ": exit", s.exit)
	M.Fn(id, what .. ": activity", s.activity)
	local st = { name = name, path = path, parent = parent, enter = s.enter, exit = s.exit, activity = s.activity,
		raw = s, on = {}, timers = {}, when = {} }
	b.byPath[path] = st
	b.list[#b.list + 1] = st
	for _, kind in ipairs({ "every", "after" }) do
		local t = s[kind]
		if t ~= nil then
			if type(t) ~= "table" then M.Bad(id, "%s: %s is { event = seconds }", what, kind) end
			for _, event in ipairs(M.Sorted(t)) do
				local seconds = t[event]
				if type(event) ~= "string" or event == "" then M.Bad(id, "%s: %s is { event = seconds }", what, kind) end
				if M.CORE[event] then M.Bad(id, "%s: %s.%s: %s", what, kind, event, M.CoreWhy(event)) end
				if not ns.Finite(seconds) or seconds < 0 or (kind == "every" and seconds <= 0) then
					M.Bad(id, "%s: %s.%s is seconds%s", what, kind, event, kind == "every" and ", above 0" or ", 0 or more")
				end
				st.timers[#st.timers + 1] = { name = event, seconds = seconds, every = kind == "every", kind = kind }
			end
		end
	end
	if s.when ~= nil then
		if type(s.when) ~= "table" then M.Bad(id, "%s: when is { event = condition }", what) end
		for _, event in ipairs(M.Sorted(s.when)) do
			if type(event) ~= "string" or event == "" or type(s.when[event]) ~= "table" then
				M.Bad(id, "%s: when is { event = condition }", what)
			end
			if M.CORE[event] then M.Bad(id, "%s: when.%s: %s", what, event, M.CoreWhy(event)) end
			st.when[#st.when + 1] = { name = event, cond = s.when[event] }
		end
	end
	if s.confirm ~= nil then
		M.Confirm(id, what .. ": confirm", s.confirm, true)
		st.confirm = s.confirm
	end
	if s.states ~= nil then
		if parent then M.Bad(id, "%s: sub-states go one level deep", what) end
		if type(s.states) ~= "table" or next(s.states) == nil then M.Bad(id, "%s: states is { name = state }", what) end
		st.states = {}
		for _, n in ipairs(M.Sorted(s.states)) do st.states[n] = M.State(id, n, s.states[n], st, b) end
		st.initial = st.states[s.initial]
		if not st.initial then M.Bad(id, "%s: initial names one of its sub-states (%s)", what, M.Keys(st.states)) end
	elseif s.initial ~= nil then
		M.Bad(id, "%s: initial goes with states", what)
	end
	return st
end

-- the state a handler of st goes to by that name: "a.b" is that sub-state; a bare name is a sibling sub-state, else
-- a state of the machine, else a sub-state of st's own
function M.Target(id, st, event, name, b)
	local to
	if type(name) == "string" then
		if name:find(".", 1, true) then
			to = b.byPath[name]
		elseif st.parent and st.parent.states[name] then
			to = st.parent.states[name]
		elseif b.states[name] then
			to = b.states[name]
		elseif st.states then
			to = st.states[name]
		end
	end
	if not to then
		M.Bad(id, "state %s: on.%s goes to %s, which is no state (%s)", st.path, event, ns.Text(name), M.Keys(b.byPath))
	end
	return to
end

function M.Handlers(id, st, b)
	local on = st.raw.on
	if on == nil then return end
	local what = "state " .. st.path
	if type(on) ~= "table" then M.Bad(id, "%s: on is { event = handler }", what) end
	for _, event in ipairs(M.Sorted(on)) do
		local v = on[event]
		if type(event) ~= "string" or event == "" then M.Bad(id, "%s: on is { event = handler }", what) end
		if M.OUTER[event] then
			M.Bad(id, "%s: on.%s: %s are the runtime's own events (the machine's pause, resume and cancel hooks and "
				.. "on_manual say what they do here)", what, event, M.Keys(M.OUTER))
		end
		local h
		if type(v) == "string" then
			h = { to = M.Target(id, st, event, v, b) }
		elseif type(v) == "function" then
			h = { action = v }
		elseif type(v) == "table" then
			local w = ("%s: on.%s"):format(what, event)
			M.Fields(id, w, v, M.HANDLER)
			M.Fn(id, w .. ".guard", v.guard)
			M.Fn(id, w .. ".action", v.action)
			local ends = (v.to ~= nil and 1 or 0) + (v.done ~= nil and 1 or 0) + (v.fail ~= nil and 1 or 0)
			if ends > 1 then M.Bad(id, "%s has one of to, done and fail", w) end
			if ends == 0 and not v.action then M.Bad(id, "%s has to, done, fail or action", w) end
			h = { guard = v.guard, action = v.action }
			if v.to ~= nil then h.to = M.Target(id, st, event, v.to, b) end
			if v.done ~= nil then
				if v.done ~= true and (type(v.done) ~= "string" or v.done == "") then
					M.Bad(id, "%s.done is true, or the detail (a string)", w)
				end
				h.done = v.done
			end
			if v.fail ~= nil then
				if not M.REASONS[v.fail] or v.fail == "done" then
					M.Bad(id, "%s.fail is one of %s (the behaviour's own words go in detail)", w, M.Keys(M.REASONS, "done"))
				end
				h.fail = v.fail
			end
			if v.detail ~= nil then
				if type(v.detail) ~= "string" or not (v.fail or v.done == true) then
					M.Bad(id, "%s.detail is a string, beside fail or done = true", w)
				end
				h.detail = v.detail
			end
		else
			M.Bad(id, "%s: on.%s is a state's name, a function or { to, guard, action, done, fail }", what, event)
		end
		st.on[event] = h
	end
end

-- whether an event a state posts by itself has a handler: its own, its parent state's, or one of its sub-states'
function M.Handled(st, event)
	if st.on[event] or (st.parent and st.parent.on[event]) then return true end
	for _, sub in pairs(st.states or S.EMPTY) do
		if sub.on[event] then return true end
	end
	return false
end

function M.NeedsOf(id, needs)
	if needs == nil then return nil end
	if type(needs) ~= "table" then M.Bad(id, "needs is { when, machines, timeout }") end
	M.Fields(id, "needs", needs, M.NEEDS)
	local out = { items = {} }
	if needs.when ~= nil then
		if type(needs.when) ~= "table" then M.Bad(id, "needs.when is a condition") end
		out.items[1] = { cond = needs.when }
	end
	if needs.machines ~= nil then
		if type(needs.machines) ~= "table" then M.Bad(id, "needs.machines is { [\"<ext>.<name>\"] = phase }") end
		for _, other in ipairs(M.Sorted(needs.machines)) do
			local phase = needs.machines[other]
			if type(other) ~= "string" or not other:match("^[a-z][a-z0-9_]*%.[a-z][a-z0-9_]*$") or other == id then
				M.Bad(id, "needs.machines names other machines by their ids (<ext>.<name>), not %s", ns.Text(other))
			end
			if not M.PHASES[phase] then
				M.Bad(id, "needs.machines[%s] is the phase it must be in: one of %s", other, M.Keys(M.PHASES))
			end
			out.items[#out.items + 1] = { machine = other, cond = { "sm." .. other .. ".phase", eq = phase } }
		end
	end
	if needs.timeout ~= nil then
		if not ns.Finite(needs.timeout) or needs.timeout <= 0 then M.Bad(id, "needs.timeout is seconds, above 0") end
		out.timeout = needs.timeout
	end
	if needs.claims ~= nil then
		M.Debug("claims", { id = id }, nil, "needs.claims is a later lab module's: ignored")
	end
	return #out.items > 0 and out or nil
end

-- a spec as the runtime reads it, or an error that names the machine and the field
function M.Build(ext, name, spec)
	if type(name) ~= "string" or not name:match("^[a-z][a-z0-9_]*$") then
		error(("%s: ext:Machine(name, spec): name is lowercase letters, digits and _"):format(ext.id), 0)
	end
	local id = ext.id .. "." .. name
	if #id + 6 > ns.NAME_MAX then
		M.Bad(id, "a machine's id is at most %d bytes (its start capability is %s.start)", ns.NAME_MAX - 6, id)
	end
	if type(spec) ~= "table" then M.Bad(id, "ext:Machine(name, spec): spec is a table") end
	M.Fields(id, "the spec", spec, M.SPEC)
	M.Title(id, "title", spec.title)
	if spec.doc ~= nil and type(spec.doc) ~= "string" then M.Bad(id, "doc is a string") end
	for _, k in ipairs({ "pause", "resume", "cancel" }) do M.Fn(id, k, spec[k]) end
	local b = { spec = spec, states = {}, byPath = {}, list = {}, accepts = {} }
	if spec.args ~= nil and type(spec.args) ~= "table" then M.Bad(id, "args is { name = spec }") end
	local ok, parsed, text = pcall(Schema.Parse, spec.args)
	if not ok then M.Bad(id, "args: %s", ns.Text(parsed)) end
	if parsed.restart then M.Bad(id, "args: restart is the start capability's own (true: a run under way is replaced)") end
	b.schema = { id = id, args = parsed, argText = text }
	if spec.confirm ~= nil and spec.confirm ~= true then M.Confirm(id, "confirm", spec.confirm, false) end
	if spec.beat ~= nil and (not ns.Finite(spec.beat) or spec.beat <= 0) then M.Bad(id, "beat is seconds, above 0") end
	b.beat = spec.beat
	if spec.on_manual ~= nil and spec.on_manual ~= "pause" and spec.on_manual ~= "fail" then
		M.Bad(id, "on_manual is \"pause\" or \"fail\"")
	end
	b.manual = spec.on_manual or "pause"
	if spec.accepts ~= nil then
		if type(spec.accepts) ~= "table" then M.Bad(id, "accepts is a list of event names") end
		for _, event in ipairs(spec.accepts) do
			if type(event) ~= "string" or event == "" then M.Bad(id, "accepts is a list of event names") end
			if M.OUTER[event] and event ~= "halted" then      -- (post would go round the proposal resume asks for)
				M.Bad(id, "accepts: %s is an outer event, the runtime's: from outside it comes by lab.sm.pause, "
					.. "lab.sm.cancel or lab.sm.resume (a proposal), and post takes halted without accepts", event)
			end
			if M.CORE[event] then M.Bad(id, "accepts: %s", M.CoreWhy(event)) end
			b.accepts[event] = true
		end
	end
	if type(spec.states) ~= "table" or next(spec.states) == nil then M.Bad(id, "states is { name = state }") end
	for _, n in ipairs(M.Sorted(spec.states)) do b.states[n] = M.State(id, n, spec.states[n], nil, b) end
	b.initial = b.states[spec.initial]
	if not b.initial then M.Bad(id, "initial names one of its states (%s)", M.Keys(b.states)) end
	for _, st in ipairs(b.list) do M.Handlers(id, st, b) end
	for _, st in ipairs(b.list) do
		for _, t in ipairs(st.timers) do
			if not M.Handled(st, t.name) then
				M.Bad(id, "state %s: %s.%s posts the event %s, and no on of the state has it", st.path, t.kind, t.name, t.name)
			end
		end
		for _, w in ipairs(st.when) do
			if not M.Handled(st, w.name) then
				M.Bad(id, "state %s: when.%s posts the event %s, and no on of the state has it", st.path, w.name, w.name)
			end
		end
		if st.confirm then
			b.asks = true
			if not M.Handled(st, "confirmed") then
				M.Bad(id, "state %s: confirm asks the player, and no on of the state has confirmed", st.path)
			end
		end
	end
	b.needs = M.NeedsOf(id, spec.needs)
	return b
end

function ns.Extension:Machine(name, spec)
	local ok, b = pcall(M.Build, self, name, spec)
	if not ok then error(b, 2) end
	local id = self.id .. "." .. name
	local def = M.defs[id]
	if def then                                         -- again (a hot reload): the run of the old definition ends
		local m = def.cur
		if m and not m.final then M.End(m, "cancelled", "replaced", nil, nil, "reload") end
		if def.starting then M.Unborn(def.starting, "replaced") end
		if def.beatTimer then def.beatTimer:Cancel() end
		def.beatTimer = nil
	else
		local dot = id .. "."
		def = setmetatable({ id = id, ext = self, name = name, dot = dot, runs = 0, pubs = {}, pubsub = {}, pubkey = {},
			who = { who = "sm " .. id },
			sub = { run = dot .. "run", phase = dot .. "phase", state = dot .. "state", ["end"] = dot .. "end",
				waiting = dot .. "waiting", parent = dot .. "parent", beat = dot .. "beat" } }, Machine)
		M.defs[id] = def
		M.order[#M.order + 1] = id
	end
	def.spec, def.states, def.byPath, def.list, def.initial = spec, b.states, b.byPath, b.list, b.initial
	def.schema, def.beat, def.manual, def.accepts, def.needs = b.schema, b.beat, b.manual, b.accepts, b.needs
	def.compiled = nil
	if b.asks then M.ConfirmCap() end
	M.StartCap(def)
	return def
end

------------------------------------------------------------------------------------------------------------------------
-- asking the player: the start capability of a machine, and the step a state's confirm proposes

-- <ext>.<name>.start, for a machine with confirm or args, while M.Open() says so
function M.StartCap(def)
	local spec = def.spec
	if not (spec.confirm or spec.args) or not M.Open() then return end
	local confirm = type(spec.confirm) == "table" and spec.confirm or S.EMPTY
	local args = { restart = "boolean?" }
	for k, v in pairs(spec.args or S.EMPTY) do args[k] = v end
	local function Split(a)                             -- the machine's own args, and restart
		local own = {}
		for k, v in pairs(a) do
			if k ~= "restart" then own[k] = v end
		end
		return own, a.restart == true
	end
	def.cap = def.ext:Do(def.name .. ".start", {
		title = confirm.title or spec.title or def.name, args = args, scope = confirm.category,
		preview = confirm.preview,
		doc = ("proposes to start the machine %s%s. When the proposal runs the run starts: the step answers {run}, "
			.. "and the proposal done says no more than that it started (how the run goes: the state tree's "
			.. "sm.%s.phase, .state and .end). restart = true replaces a run under way (it ends cancelled, reason "
			.. "replaced); without it a machine that runs refuses. Undoing the proposal cancels that run (once the run "
			.. "is over the undo fails; a start that failed before its run began, replacing none, has nothing to "
			.. "undo)"):format(def.id,
			spec.doc and spec.doc ~= "" and (": " .. spec.doc) or "", def.id),
		check = function(_, a)
			local m = def.cur
			if a.restart ~= true and (def.starting or (m and not m.final)) then
				return ("%s is running (run %d): restart = true replaces it"):format(def.id, (def.starting or m).run)
			end
		end,
		-- the snapshot (taken right before apply, which fills it in): the run, and none = true while the start has
		-- changed nothing (no run; or one that failed at its start before it began, replacing none)
		snapshot = function()
			def.snap = { machine = def.id, run = def.runs + 1, epoch = S.epoch, none = true }
			return def.snap
		end,
		apply = function(_, a)
			local snap, own, restart = def.snap or {}, Split(a)
			def.snap = nil
			local old = def.cur
			old = old and not old.final and old or nil
			local run, why = M.Start(def, own, "proposal", restart, nil, 1)
			if not run then error(("%s did not start: %s"):format(def.id, ns.Text(why)), 0) end
			snap.run = run
			local m = def.cur
			if m and m.run == run and m.final and m.reason == "error" then
				if m.begun or (old and old.final) then snap.none = nil end
				error(("%s did not start: %s"):format(def.id, ns.Text(m.detail)), 0)
			end
			snap.none = nil
			return { run = run }
		end,
		restore = function(_, snap)                         -- undone: that run is cancelled, if it is still the one
			if type(snap) == "table" and snap.epoch == S.epoch then
				if snap.none then return end                -- it never started, or changed nothing: nothing to undo
				local m = def.cur
				if m and m.run == snap.run and not m.final then
					M.Push({ def = def, run = m.run, name = "cancel", data = "undone" })
					return
				end
			end
			-- over, replaced by a later run, or of a session before a reload: nothing was put back, and the undo says so
			error(W.OVER:format(ns.T(def.spec.title) or def.id), 0)
		end,
	})
	return def.cap
end

-- the start capabilities as M.Open() says now (called when the lab module sm goes on)
function M.Refresh()
	for _, id in ipairs(M.order) do
		local def = M.defs[id]
		if not def.cap then M.StartCap(def) end
	end
end

-- the run that waits for the player's answer in that state, and the state's scope; or nil and why not
function M.Confirming(a)
	local def = M.defs[a.machine]
	if not def then return nil, ("no machine %s"):format(ns.Text(a.machine)) end
	local m, st = def.cur, def.byPath[a.state]
	local sc = st and st.sc
	if not (m and not m.final and m.run == a.run and sc and sc.live and sc.m == m and sc.confirming) then
		return nil, ("%s is not waiting for this confirmation (run %s, state %s)"):format(def.id, ns.Text(a.run),
			ns.Text(a.state))
	end
	return m, sc, st
end

-- kit.sm.confirm: declared the first time a machine with a state that asks is defined
function M.ConfirmCap()
	if M.confirmCap then return M.confirmCap end
	M.confirmCap = M.kit:Do("sm.confirm", { title = W"CONFIRM",
		args = { machine = "string", run = "number", state = "string" },
		doc = "the core proposes this by itself, not an agent: a machine reached a state that asks the player before it "
			.. "goes on ({machine, run, state}). When the proposal runs the machine gets the event confirmed; declined or "
			.. "expired, those events. Refused unless that run waits in that state. It runs in combat too (it changes "
			.. "nothing in the game: whether to go on in a fight is the machine's own rule)",
		combat = true,                                  -- (the start waits for the end of combat, as any Do)
		-- the machine's extension's own category, <ext>.<category>, as its start capability's (ns.ScopeOf takes the
		-- extension as a second answer from the core's capabilities); with none: kit.sm.<ext>.<name>
		scope = function(_, a)
			local def = M.defs[a.machine]
			local st = def and def.byPath[a.state]
			local category = st and st.confirm and st.confirm.category
			if def and category then return category, def.ext end
			return "sm." .. ns.Text(a.machine)
		end,
		check = function(_, a)
			local m, why = M.Confirming(a)
			if not m then return why end
		end,
		preview = function(_, a)
			local m, _, st = M.Confirming(a)
			if not m then return nil end
			local def = m.def
			return W.STEP_LINE:format(ns.Escape(ns.T(def.spec.title) or def.id), ns.Escape(ns.T(st.confirm.title)))
		end,
		apply = function(_, a)
			local m, sc = M.Confirming(a)
			if not m then error(sc, 0) end
			sc.confirming = nil
			if sc.proposal then
				M.confirms[sc.proposal] = nil
				sc.proposal = nil
			end
			M.Push({ def = m.def, run = m.run, name = "confirmed", data = { state = a.state }, sc = sc, n = sc.n,
				core = true })
			return { run = m.run }
		end })
	return M.confirmCap
end

-- a state that asks was entered: the step is proposed, the run stays in the state
function M.Ask(m, st, sc)
	local def = m.def
	sc.confirming = true
	local step = { cap = M.ConfirmCap(), args = { machine = def.id, run = m.run, state = st.path } }
	local ok, p = pcall(ns.Propose, { step },
		{ source = "addon:" .. def.ext.id, title = ns.T(st.confirm.title), ttl = st.confirm.ttl })
	if not ok then
		sc.confirming = nil
		if not m.fault then m.fault = ns.Text(p) end
	elseif sc.confirming and sc.live then                -- (not answered while it was made: without the click it is)
		sc.proposal = p.id
		M.confirms[p.id] = { m = m, sc = sc }
	end
end

-- a proposal changed state: one of the confirmations that ended without running is the event declined or expired
Kit:On("kit.proposal", function(_, p)
	local c = type(p) == "table" and M.confirms[p.id]
	if not c then return end
	local state = p.state
	if state ~= "declined" and state ~= "expired" and state ~= "failed" and state ~= "done" and state ~= "undone" then
		return
	end
	M.confirms[p.id] = nil
	local sc, m = c.sc, c.m
	if sc.proposal == p.id then sc.proposal = nil end
	if state == "done" or state == "undone" or not (sc.live and sc.m == m and sc.confirming) then return end
	sc.confirming = nil
	M.Push({ def = m.def, run = m.run, name = state == "expired" and "expired" or "declined",
		data = { proposal = p.id, detail = state == "failed" and ns.Text(p.error) or nil }, sc = sc, n = sc.n, core = true })
end)

------------------------------------------------------------------------------------------------------------------------
-- the capabilities, for the lab gate to declare: M.Declare(ext, prefix) declares each on ext as <prefix><name>

-- the machine of that id, or an error in the agent's words
function M.Named(id, base)
	local def = M.defs[id]
	if not def or not def.ext.active then error(("no machine %s (%slist lists them)"):format(ns.Text(id), base), 0) end
	return def
end

-- its run under way (run: that one), or an error
function M.Running(def, run)
	local m = def.cur
	if not m or m.final then error(("%s is not running"):format(def.id), 0) end
	if run ~= nil and m.run ~= run then
		error(("run %s of %s is not its current run (%d)"):format(ns.Text(run), def.id, m.run), 0)
	end
	return m
end

-- the machines of the extensions that are on, as the list capability answers
function M.List()
	local out = {}
	for _, id in ipairs(M.order) do
		if M.defs[id].ext.active then out[#out + 1] = M.About(M.defs[id]) end
	end
	return out
end

function M.About(def)
	local spec, m = def.spec, def.cur
	local args, accepts, states = {}, {}, {}
	for k, s in pairs(def.schema.args) do args[k] = s.text end
	for event in pairs(def.accepts) do accepts[#accepts + 1] = event end
	table.sort(accepts)
	for _, st in ipairs(def.list) do states[#states + 1] = st.path end
	table.sort(states)
	return { machine = def.id, title = ns.T(spec.title) or def.name, doc = spec.doc or "", args = args,
		start = def.cap and def.cap.id or nil, beat = def.beat, accepts = accepts, states = states,
		run = m and m.run or nil, phase = m and m.phase or nil, state = m and m.state or nil,
		reason = m and m.reason or nil, detail = m and m.detail or nil }
end

-- a wait capability's wait ended: M.OnWaited(data), set by the lab module sm, tells it (the event kit.state.waited;
-- Out.Waited adds the session's epoch)
function M.Waited(def, run, r)
	local data = { wait = r.id, ok = r.ok, seq = r.seq, timeout = r.timeout, machine = def.id, run = run }
	local m = def.cur
	if m and m.run == run and M.FINAL[m.phase] then        -- (told with its last batch: it is ending)
		data.phase, data.reason, data.detail, data.result = m.phase, m.reason, m.detail, m.result
	end
	if M.OnWaited then ns.Safe(M.OnWaited, data) end
	return data
end

function M.Caps(base)
	local machine = ("machine is its id, <extension>.<name> (%slist lists them)"):format(base)
	return {
		{ kind = "See", name = "list", spec = { title = W"LIST",
			doc = ("the machines of the extensions that are on (a preview: lab module sm): [{machine, title, doc, args "
				.. "{name: spec}, start? (the capability that proposes to start it), beat? (seconds between heartbeats), "
				.. "accepts (the events %spost takes), states, and of its current or last run: run, phase (waiting, running, "
				.. "paused, done, failed, cancelled), state, reason, detail}]. A machine's cells are on the state tree under "
				.. "sm.<machine>"):format(base),
			run = function() return M.List() end } },
		{ kind = "See", name = "status", spec = { title = W"STATUS", args = { machine = "string" },
			doc = ("a machine's branch of the state tree, sm.<machine>, now: {machine, seq (the tree's last record number), "
				.. "run, phase, state, end? {reason, detail?, result?}, waiting? {when?, machines?}, parent? {machine, run}, "
				.. "beat?, pub? {key: value}}; only machine and seq before its first run. A pub value (or end.result) of "
				.. "more than about 192 KB comes as {cut = true, bytes}. %s"):format(machine),
			run = function(_, a)
				local def = M.Named(a.machine, base)
				local tree, seq = S:Snapshot("sm." .. def.id)
				tree = type(tree) == "table" and tree or {}
				tree.machine, tree.seq = def.id, seq
				local Out, pub, ended = ns.StateOut, tree.pub, tree["end"]     -- (a value too big for one answer: cut)
				if type(pub) == "table" then
					for k, v in pairs(pub) do pub[k] = Out.Cut(v) end
				end
				if type(ended) == "table" and ended.result ~= nil then ended.result = Out.Cut(ended.result) end
				return tree
			end } },
		{ kind = "Keep", name = "pause", spec = { title = W"PAUSE", args = { machine = "string", run = "number?" },
			doc = ("pauses a machine's run at once (run: only if it is that run): its timers stand still, events wait; "
				.. "%sresume proposes to go on. Answers {run, phase}. %s"):format(base, machine),
			run = function(_, a)
				local def = M.Named(a.machine, base)
				local m = M.Running(def, a.run)
				M.Push({ def = def, run = m.run, name = "pause" })
				return { run = m.run, phase = m.phase }
			end } },
		{ kind = "Keep", name = "cancel", spec = { title = W"CANCEL", args = { machine = "string", run = "number?" },
			doc = ("cancels a machine's run at once (run: only if it is that run): it ends cancelled, its children too. "
				.. "Answers {run, phase}. %s"):format(machine),
			run = function(_, a, opts)
				local def = M.Named(a.machine, base)
				local m = M.Running(def, a.run)
				local source = type(opts) == "table" and type(opts.source) == "string" and opts.source or nil
				M.Push({ def = def, run = m.run, name = "cancel", data = source })
				return { run = m.run, phase = m.phase }
			end } },
		{ kind = "Do", name = "resume", spec = { title = W"RESUME", args = { machine = "string", run = "number?" },
			doc = ("proposes to resume a machine's paused run (run: only if it is that run): its timers go on, the events "
				.. "held meanwhile are handled. The step answers {run, phase}. %s"):format(machine),
			check = function(_, a)
				local def = M.defs[a.machine]
				if not def or not def.ext.active then return ("no machine %s (%slist lists them)"):format(a.machine, base) end
				local m = def.cur
				if not m or m.final or m.phase ~= "paused" then return ("%s is not paused"):format(def.id) end
				if a.run ~= nil and m.run ~= a.run then
					return ("run %s of %s is not its current run (%d)"):format(ns.Text(a.run), def.id, m.run)
				end
			end,
			preview = function(_, a)
				local def = M.defs[a.machine]
				return W.RESUME_LINE:format(ns.Escape(def and ns.T(def.spec.title) or a.machine))
			end,
			apply = function(_, a)
				local def = M.Named(a.machine, base)
				local m = M.Running(def, a.run)
				if m.phase ~= "paused" then error(("%s is not paused"):format(def.id), 0) end
				M.Push({ def = def, run = m.run, name = "resume" })
				return { run = m.run, phase = m.phase }
			end } },
		{ kind = "See", name = "wait", spec = { title = W"WAIT",
			args = { machine = "string", run = "number?", timeout = "number?" },
			doc = ("waits for a machine's run to end (run not given: its current run). Ended already: answers {ended = "
				.. "true, machine, run, phase, reason, detail?, result?} at once. Else {wait, seq, epoch}: when the run ends, or "
				.. "timeout seconds passed (%d when not given, at most %d), the event kit.state.waited tells {wait, ok, seq, "
				.. "epoch, timeout?, machine, run, phase?, reason?, detail?, result?} (ok false: the timeout, or another run took "
				.. "its place). A hint as every event: %sstatus reads how it is. %s"):format(S.WAIT_DEFAULT, S.WAIT_MOST, base,
				machine),
			run = function(_, a)
				local def = M.Named(a.machine, base)
				local m = def.cur
				local run = a.run
				if run == nil then
					if not m then error(("%s has not run yet"):format(def.id), 0) end
					run = m.run
				elseif not m or run > m.run then
					error(("%s has no run %s yet"):format(def.id, ns.Text(run)), 0)
				elseif run < m.run then
					error(("run %s of %s is over and not kept (its current run is %d)"):format(ns.Text(run), def.id, m.run), 0)
				end
				if m.final then
					local info = M.Info(m)
					info.ended = true
					return info
				end
				if a.timeout ~= nil and (not ns.Finite(a.timeout) or a.timeout < 0) then
					error("timeout is seconds, 0 or more", 0)
				end
				local path = "sm." .. def.id
				local later = false                            -- (ended as it is asked: answered, not told)
				local id, ended, r = S:Wait(
					{ all = { { path .. ".run", eq = run }, { path .. ".phase", among = { "done", "failed", "cancelled" } } } },
					a.timeout, function(res) if later then M.Waited(def, run, res) end end,
					{ most = S.WAIT_MOST, fail = { path .. ".run", ne = run }, who = "sm.wait " .. def.id })
				if ended then
					local info = M.Info(m)
					info.ended = r.ok
					return info
				end
				later = true
				return { wait = id, seq = S:Told(), epoch = S.epoch }
			end } },
		{ kind = "Keep", name = "post", spec = { title = W"POST",
			args = { machine = "string", run = "number", event = "string", data = "any?" },
			doc = ("for the program of a local extension, not an agent: reports an event to a machine's run (what its "
				.. "executor saw: halted, or one of the events the machine accepts, %slist's accepts). Refused for another "
				.. "event (never confirmed, declined, expired or child: only the runtime posts those, the player's "
				.. "answer to a confirm among them), or when run is not the machine's current run. Answers {run, phase}. %s"):format(base, machine),
			run = function(_, a)
				local def = M.Named(a.machine, base)
				if M.CORE[a.event] then error(("%s: %s"):format(def.id, M.CoreWhy(a.event)), 0) end
				if a.event ~= "halted" and not def.accepts[a.event] then
					local names = M.Keys(def.accepts, "halted")
					error(("%s takes halted%s from outside, not %s"):format(def.id, names ~= "" and (", " .. names) or "",
						ns.Text(a.event)), 0)
				end
				local m = M.Running(def, a.run)
				M.Push({ def = def, run = m.run, name = a.event, data = a.data })
				return { run = m.run, phase = m.phase }
			end } },
	}
end

function M.Declare(ext, prefix)
	prefix = prefix or ""
	local out = {}
	for i, c in ipairs(M.Caps(ext.id .. "." .. prefix)) do out[i] = ext[c.kind](ext, prefix .. c.name, c.spec) end
	return out
end

------------------------------------------------------------------------------------------------------------------------
-- the branch sm: the core's, one provider for every machine

M.kit = Kit:Extension("kit")
M.p = M.kit:Provide("sm", { title = W"SM",
	doc = "the machines: sm.<extension>.<name> is one machine: run (its run, from 1 in a UI session), phase (waiting, "
		.. "running, paused, done, failed, cancelled), state (the state inside; a.b is a sub-state), end ({reason, detail?, "
		.. "result?} once it ended), waiting (what its needs still miss), parent ({machine, run}), beat (its heartbeat's "
		.. "count), pub.<key> (what it published)",
	shape = {
		["*.*.run"] = "number", ["*.*.phase"] = "string", ["*.*.state"] = "string", ["*.*.end"] = "table",
		["*.*.waiting"] = "table", ["*.*.parent"] = "table", ["*.*.beat"] = "number", ["*.*.pub.*"] = "any",
	} })
