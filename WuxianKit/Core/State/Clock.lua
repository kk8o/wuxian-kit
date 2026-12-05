-- The clock: one timer driver for the state layer (the cells that settle, the signals' ticks, the leases; the waits'
-- timeouts and the machines' timers after them), in place of a C_Timer object and a closure for each.
--   Clock:After(seconds, fn) -> timer     fn(timer) once, seconds from now (0: at the next frame)
--   Clock:Every(seconds, fn) -> timer     fn(timer) every seconds
--   timer:Cancel()                         no more; a timer cancelled or done may be started again (Restart)
--   timer:Pause(), timer:Resume()          stops with the time it had left, goes on with it
--   timer:Restart(seconds)                 from now again (seconds not given: as it was made); the same timer, so one
--                                          that is set again and again (a cell that settles) makes nothing new
--   timer:Left()                           the seconds until it fires (paused: what it had left), nil when it is not set
--   Clock:Now()                            the clock's own time: the game's seconds less the loading screens
--   Clock:Count()                          how many timers are set (the paused ones not counted)
-- How it runs:
--   * one frame without a face and its OnUpdate, a heap of the timers by the time they are due. The frame shows only
--     while a timer is set: with none the client does not call in at all.
--   * a frame takes the timers due by then, in the order they were due (set for the same moment: in the order set), and
--     then calls them: one that a callback sets is not called in the same frame (After(0) is the next frame), one that a
--     callback cancels, pauses or restarts is not called.
--   * a periodic timer goes on from the moment it was due, not from the moment it was called, so it does not run slow;
--     one that is several periods late (a frame that took long) is called once, and goes on at the next moment of its
--     own beat that is still to come.
--   * while a loading screen is up the clock stands still: no timer is called, and none has lost time when the world is
--     back. Up is either of two, and the clock runs again when neither is: between PLAYER_LEAVING_WORLD and
--     PLAYER_ENTERING_WORLD (a change of world), and between LOADING_SCREEN_ENABLED and LOADING_SCREEN_DISABLED (a
--     hearthstone within a continent shows only these). An end with no start before it is nothing: at login the files
--     load after the first loading screen came up, the clock runs from the start. A loading screen whose end does not
--     come is let go after HOLD_MOST seconds of the game (C_Timer, which runs on), as if it had come.
--   * each callback runs through ns.Safe: one that fails is reported and the others still run. A frame that is cut
--     short all the same (an error that gets past ns.Safe, as the client's "script ran too long") loses no timer:
--     those taken out and not called yet are called at the next frame.
-- Everything hangs on the table (no pile of file-level locals: Lua 5.1 lets a function have 200 locals and 60 upvalues).
local _, ns = ...

local Clock = { heap = {}, n = 0, offset = 0, order = 0, due = {}, k = 0, holds = {}, HOLD_MOST = 60 }
ns.Clock = Clock

local Timer = {}
Timer.__index = Timer
Clock.Timer = Timer

-- the clock's time: the game's, less what the loading screens took (standing still while one is up)
function Clock:Now()
	return (self.frozen or GetTime()) - self.offset
end

function Clock:Count() return self.n end

------------------------------------------------------------------------------------------------------------------------
-- the heap: heap[1] is due first; a timer knows its place (timer.i), so that one is taken out without a search

function Clock.Before(a, b)
	if a.at ~= b.at then return a.at < b.at end
	return a.order < b.order
end

function Clock:Up(i)
	local heap, t = self.heap, self.heap[i]
	while i > 1 do
		local half = math.floor(i / 2)
		local parent = heap[half]
		if not Clock.Before(t, parent) then break end
		heap[i], parent.i = parent, i
		i = half
	end
	heap[i], t.i = t, i
end

function Clock:Down(i)
	local heap, n, t = self.heap, self.n, self.heap[i]
	while true do
		local child = i * 2
		if child > n then break end
		if child < n and Clock.Before(heap[child + 1], heap[child]) then child = child + 1 end
		if not Clock.Before(heap[child], t) then break end
		heap[i], heap[child].i = heap[child], i
		i = child
	end
	heap[i], t.i = t, i
end

-- sets timer t for the moment `at` of the clock
function Clock:Push(t, at)
	self.order = self.order + 1
	t.at, t.order = at, self.order
	self.n = self.n + 1
	self.heap[self.n] = t
	self:Up(self.n)
	self:Wake()
end

-- takes timer t out of the heap (it is in it: t.i)
function Clock:Take(t)
	local heap, i, n = self.heap, t.i, self.n
	local last = heap[n]
	heap[n], self.n, t.i = nil, n - 1, nil
	if last ~= t then
		heap[i] = last
		self:Up(i)
		self:Down(last.i)
	end
end

-- the frame shows (its OnUpdate runs) only while a timer is set (or taken out and not called yet: self.k) and no
-- loading screen is up
function Clock:Wake()
	local want = (self.n > 0 or self.k > 0) and not self.frozen
	if want == (self.awake == true) then return end
	self.awake = want
	if want then self.frame:Show() else self.frame:Hide() end
end

------------------------------------------------------------------------------------------------------------------------
-- a frame

function Clock:Run()
	if self.frozen then return end
	if self.k > 0 then self:Recover() end
	local heap, now = self.heap, self:Now()
	if self.n == 0 or heap[1].at > now then return end
	local due, k = self.due, 0
	while self.n > 0 and heap[1].at <= now do            -- what is due, first: what the callbacks set waits a frame
		local t = heap[1]
		self:Take(t)
		t.hot = true
		k = k + 1
		due[k], self.k = t, k
	end
	for j = 1, k do
		local t = due[j]
		due[j] = nil
		if t.hot then                                    -- (not cancelled, paused or restarted by one called before it)
			t.hot = nil
			if t.every then                              -- set again first: its callback may cancel or restart it
				local at = t.at + t.every
				if at <= now then                        -- late by whole periods: once, then on its own beat
					at = t.at + t.every * (math.floor((now - t.at) / t.every) + 1)
					if at <= now then at = at + t.every end
				end
				self:Push(t, at)
			end
			ns.Safe(t.fn, t)
		end
	end
	self.k = 0
	self:Wake()
end

-- the frame before was cut short (an error got past ns.Safe: the client's "script ran too long" does): the timers
-- it had taken out and not called are set again for the moment they were due, in the order they were due
function Clock:Recover()
	local due = self.due
	for j = 1, self.k do
		local t = due[j]
		due[j] = nil
		if t and t.hot then
			t.hot = nil
			self:Push(t, t.at)
		end
	end
	self.k = 0
end

-- a loading screen comes up: why ("world", "screen"). The clock stands still from the first
function Clock:Freeze(why)
	why = why or "world"
	local mark = (self.marks or 0) + 1                  -- (this hold's own: a later one of the same kind is not let go by it)
	self.marks, self.holds[why] = mark, mark
	if C_Timer and C_Timer.After then
		C_Timer.After(self.HOLD_MOST, function()
			if self.holds[why] == mark then self:Thaw(why) end
		end)
	end
	if self.frozen then return end
	self.frozen = GetTime()
	self:Wake()
end

-- it ends: why. The clock runs again when no other is up
function Clock:Thaw(why)
	self.holds[why or "world"] = nil
	if not self.frozen or next(self.holds) ~= nil then return end
	self.offset = self.offset + (GetTime() - self.frozen)
	self.frozen = nil
	self:Wake()
end

------------------------------------------------------------------------------------------------------------------------
-- timers

function Clock:New(seconds, fn, every, what)
	if not ns.Finite(seconds) or seconds < 0 or (every and seconds <= 0) or type(fn) ~= "function" then
		error(("Clock:%s(seconds, fn): seconds is a number%s, fn a function"):format(what,
			every and " above 0" or ", 0 or more"), 3)
	end
	local t = setmetatable({ seconds = seconds, fn = fn, every = every and seconds or nil }, Timer)
	self:Push(t, self:Now() + seconds)
	return t
end

function Clock:After(seconds, fn) return self:New(seconds, fn, false, "After") end
function Clock:Every(seconds, fn) return self:New(seconds, fn, true, "Every") end

function Timer:Cancel()
	if self.i then
		Clock:Take(self)
		Clock:Wake()
	end
	self.hot, self.left = nil, nil
end

function Timer:Pause()
	if self.i then
		self.left = math.max(0, self.at - Clock:Now())
		Clock:Take(self)
		Clock:Wake()
	elseif self.hot then                                -- due in this very frame, not called yet: at the next it is back
		self.hot, self.left = nil, 0
	end
end

function Timer:Resume()
	local left = self.left
	if not left then return end
	self.left = nil
	Clock:Push(self, Clock:Now() + left)
end

function Timer:Restart(seconds)
	if seconds ~= nil then
		if not ns.Finite(seconds) or seconds < 0 or (self.every and seconds <= 0) then
			error("timer:Restart(seconds): seconds is a number, 0 or more (a periodic timer's above 0)", 2)
		end
		self.seconds = seconds
		if self.every then self.every = seconds end
	end
	if self.i then Clock:Take(self) end
	self.hot, self.left = nil, nil
	Clock:Push(self, Clock:Now() + self.seconds)
end

function Timer:Left()
	if self.i then return math.max(0, self.at - Clock:Now()) end
	return self.left
end

-- whether it is set, or paused (not: cancelled, or a single one that was called)
function Timer:Active()
	return self.i ~= nil or self.left ~= nil or self.hot == true
end

------------------------------------------------------------------------------------------------------------------------

Clock.frame = CreateFrame("Frame")
Clock.frame:Hide()
Clock.frame:SetScript("OnUpdate", function() Clock:Run() end)
Clock.frame:RegisterEvent("PLAYER_LEAVING_WORLD")
Clock.frame:RegisterEvent("PLAYER_ENTERING_WORLD")
Clock.frame:RegisterEvent("LOADING_SCREEN_ENABLED")
Clock.frame:RegisterEvent("LOADING_SCREEN_DISABLED")
Clock.HOLD = { PLAYER_LEAVING_WORLD = { "world", true }, PLAYER_ENTERING_WORLD = { "world" },
	LOADING_SCREEN_ENABLED = { "screen", true }, LOADING_SCREEN_DISABLED = { "screen" } }
Clock.frame:SetScript("OnEvent", function(_, event)
	local hold = Clock.HOLD[event]
	if hold[2] then Clock:Freeze(hold[1]) else Clock:Thaw(hold[1]) end
end)
