-- The core and the AI agent, through 无限工坊's WoWBridge when it is there (## OptionalDeps: WoWBridge): every capability
-- that goes live is exposed under its id (the agent calls it with `call`, addon "WuxianKit"; `addon_api WuxianKit`
-- lists them with what they do), every bus event goes to the agent as an event of the same topic (`events`, addon
-- "WuxianKit"), and "kit.propose" bundles steps into one proposal. A Say / Do the agent calls answers with its
-- proposal; the player confirms it in the game and its end comes as the event "kit.proposal". A single call's proposal
-- options ride in its args as _title, _ttl and _after. A capability of an extension that went off stays exposed (WoWBridge
-- has no way back) and refuses the call. Without WoWBridge nothing here does anything: the core runs the same for addons.
-- It binds to WoWBridge 0.9.7 or later only: the first whose calls come as data (an agent's call runs here as addon code,
-- with hot loading off too); an older one leaves the core on its own (ns.bound false), as no WoWBridge does. Nothing
-- WoWBridge does may break the core: every call into it is protected, and what it refuses is left out.
-- WoWBridge carries 10 events a second for an addon (20 at once) and drops the rest. The transport is WoWBridge's: from
-- 0.10.3 (its handle has Listening, I1 of the plan of 12-05) handle:Emit says why ("sent", "queued", "muted", "rate",
-- "full", "cut"), keeps the core's own events (kit.*, a proposal's end above all: opts.keep) until there is room, and
-- says who listens (handle:Listening). An older one gets what this file did before: the core's events wait here (the
-- last KEPT) and are sent again when there is room, and the extensions' take at most FEED_RATE a second, so the
-- core's find room. kit.state (the state tree's hint, at most 4 a second: State/Out.lua) is the one core event never
-- kept, here or by WoWBridge: one that does not go now is let go (its reader reads the records again), so a stream of
-- them never pushes a proposal's end out. Either way the extensions' events that did not go ("rate", "full"; one 无限工坊 keeps quiet is
-- no drop) are told every DROPPED_EVERY seconds (kit.dropped), while 无限工坊 is linked (the tally waits till then),
-- and not for an event its extension keeps for the agent to read again (ext:Event's kept: the guide's change stream
-- has every one). While 无限工坊 is not linked, WoWBridge itself keeps only its last few events.
-- An extension's event declared with a forward (ext:Event, Extension.lua) is sent only while someone outside listens:
-- WoWBridge's Listening(topic) (无限工坊's real subscriptions, where it has it) or the forward() (the extension's own
-- lease, the guide's); either is enough, Listening asked first. Each event out of the game while the link stands by makes 无限工坊 open a
-- session, so a stream nobody outside listens to stays on the bus. WuxianKit:Wants (Kit.lua) asks the same.
-- An app's wake (app.<id>) is neither kept here nor dropped: ns.SendWake answers whether it went, and its digest
-- (Digest.lua) holds the items of one that did not and sends them again.
--   ns.EVENT_DEPTH             the levels of tables WoWBridge writes of an event's data (it says so from 0.9.13:
--                              8; before, 6); a table past them goes as the text "<table>"
--   ns.WireSize(v, depth)      the bytes of v as WoWBridge writes an event's data (JSON, to `depth` levels:
--                              ns.EVENT_DEPTH; WoWBridge.Size, from 0.10.3, says it for that depth)
--   ns.ANSWER_BYTES            what a long list may come to in a capability's answer (192 KB): WoWBridge answers a call
--                              whose answer is more than 256 KB as JSON with an error instead (its Agent.lua), so a
--                              capability that hands out a list pages it (guide.changes, lab.state.changes ...)
--   ns.Pager(limit?, level)    counts a list into an answer: pager:Takes(v, level?) whether v still goes, counting it
--                              if so (the first always does; then up to limit items, ANSWER_BYTES as ns.WireSize writes
--                              v `level` tables inside the answer's result: an item of result.items is level 2).
--                              pager.room: the bytes left for them (less what else the answer holds)
--   ns.PageLimit(v, most)      a capability's arg limit as a count of items, 1 to most (nil: none); else an error
--   ns.Listening(topic)        whether 无限工坊 listens to the topic now (WoWBridge's handle:Listening): there only
--                              with a WoWBridge that has it (0.10.3), nil otherwise
--   ns.Forward(topic, data)    a bus event to the agent; for app.*: whether it went (true without WoWBridge); for
--                              kit.state: false when WoWBridge did not take it now (State/Out.lua owes it then)
--   ns.SendWake(topic, data)   an app's wake to the agent, then to the bus; false (and told to nobody) when it did not go
--   ns.Overview(rows)          the core's lines in WoWBridge's panel (its overview, 正在使用; Apps/Api.lua gives the
--                              apps that run), the whole of them each time: true when WoWBridge took them. There
--                              only with a WoWBridge whose handle has Overview (0.10.0): nil with an older one or none
local addonName, ns = ...
local Kit = ns.Kit

local function Supported(v)                              -- "0.9.7" or later
	local a, b, c = tostring(v or ""):match("^(%d+)%.(%d+)%.(%d+)")
	a, b, c = tonumber(a), tonumber(b), tonumber(c)
	return a ~= nil and (a > 0 or b > 9 or (b == 9 and c >= 7))
end

local WB
if type(WoWBridge) == "table" and type(WoWBridge.Bind) == "function" and Supported(WoWBridge.VERSION) then
	local ok, handle = pcall(WoWBridge.Bind, addonName)
	if ok and type(handle) == "table" then WB = handle end
end
ns.bound = WB ~= nil
ns.EVENT_DEPTH = WB and tonumber(WoWBridge.EVENT_DEPTH) or 6
-- WoWBridge 0.10.3 (I1): Emit takes opts and says why, Listening; the transport is its alone then
local CARRIES = WB ~= nil and type(WB.Listening) == "function"
local FEED_RATE, FEED_BURST, KEPT, DROPPED_EVERY = 6, 12, 50, 5
local KEEP = { keep = true }                             -- (Emit's opts for the core's events: one table, unchanged)
local OPTIONS = { _title = "title", _ttl = "ttl", _after = "after" }
local KIND_DOC = { see = "Read: runs at once, changes nothing.", keep = "Store: runs at once.",
	point = "Guide: runs at once, changes no setting.", say = "Send: a proposal.", ["do"] = "Change: a proposal." }
local exposed = {}

-- the args of an agent's call without the proposal options, and the options
local function Split(args)
	local opts = { source = "agent" }
	if type(args) ~= "table" then return args, opts end
	local clean = {}
	for k, v in pairs(args) do
		if OPTIONS[k] then opts[OPTIONS[k]] = v else clean[k] = v end
	end
	return clean, opts
end

local function Doc(cap)
	local kind = cap.proposes and "Proposal: runs at once and answers with a proposal of other steps." or KIND_DOC[cap.kind]
	local text = ("[%s] %s Args: %s."):format(kind, cap.doc, cap.argText)
	if ns.KINDS[cap.kind].proposed or cap.proposes then
		text = text .. " Answers with the proposal {id, state, steps}: the player confirms it in the game, unless they"
			.. " pre-approved its category; its end is the event kit.proposal. Options: _title, _ttl (10-600 s), _after"
			.. " (a Unix time before which it may not run; not a delay)."
	end
	return text
end

-- a proposal (or an entry of kit.history) as the agent reads it: its steps' previews as plain text (ns.Plain), without
-- the color codes and escapes the window and the other addons get
local function Plainly(p)
	if type(p) ~= "table" or type(p.steps) ~= "table" then return p end
	local copy, steps = {}, {}
	for k, v in pairs(p) do copy[k] = v end
	for i, s in ipairs(p.steps) do
		local step = {}
		for k, v in pairs(s) do step[k] = v end
		step.preview = ns.Plain(s.preview)
		steps[i] = step
	end
	copy.steps = steps
	return copy
end

local LISTS = { ["kit.proposals"] = true, ["kit.history"] = true }

local function ForAgent(cap, result)
	if ns.KINDS[cap.kind].proposed or cap.proposes or cap.id == "kit.proposal" then return Plainly(result) end
	if LISTS[cap.id] and type(result) == "table" then
		local out = {}
		for i, p in ipairs(result) do out[i] = Plainly(p) end
		return out
	end
	return result
end

-- fn(...) for the agent: an error the core throws at its caller (level 2 points here) goes as its message alone, so the
-- App leaves out the stack WoWBridge adds; an error from deeper (an extension's bug) keeps its place
local function Called(fn, ...)
	local ok, res = pcall(fn, ...)
	if ok then return res end
	if type(res) == "string" then res = res:gsub("^[^\n]-Bridge%.lua:%d+: ", "", 1) end
	error(res, 0)
end

local function Expose(cap)
	if not WB or exposed[cap.id] == cap then return end
	local ok = pcall(WB.Expose, WB, cap.id, function(args)
		local clean, opts = Split(args)
		return ForAgent(cap, Called(Kit.Call, Kit, cap.id, clean, opts))
	end, Doc(cap))
	if ok then exposed[cap.id] = cap end                  -- one WoWBridge refused stays out of the agent's reach
end

-- an event to an older WoWBridge: "sent", "busy" (not now: try again) or "bad" (it refused this one: never again)
local function Send(topic, data)
	local ok, taken = pcall(WB.Emit, WB, topic, data)
	if not ok then return "bad" end
	return taken and "sent" or "busy"
end

-- an event to WoWBridge 0.10.3: its why ("sent", "queued", "muted", "rate", "full", "cut"), or "bad" (it raised)
local function Emit(topic, data, opts)
	local ok, taken, why = pcall(WB.Emit, WB, topic, data, opts)
	if not ok then return "bad" end
	if type(why) == "string" then return why end
	return taken and "sent" or "rate"
end

if CARRIES then
	function ns.Listening(topic)
		local ok, yes = pcall(WB.Listening, WB, topic)
		return ok and yes == true
	end
end

local again = {}                                         -- (an older WoWBridge) the core's events not taken yet
local tokens, at = FEED_BURST, 0                        -- (an older WoWBridge) the extensions' share
local dropped, droppedAt, dropping = {}, 0, false       -- topic -> how many of the extensions' went unsent
local ticker                                            -- runs while there is work: events to send again, a tally

-- the bytes of v as WoWBridge's Json.Encode writes it (an event's data goes to ns.EVENT_DEPTH levels; a table past them is
-- "<table>"): a table with a sequence (or empty) is an array, another an object with its keys as texts; a text has its
-- quotes, backslashes and bytes below 32 escaped (six bytes each). WoWBridge sends an event's data of more than 8000
-- such bytes as {cut = true}: what the digest keeps its wakes under
local function WireSize(v, depth)
	if issecretvalue and issecretvalue(v) then return 10 end
	local t = type(v)
	if t == "boolean" then return v and 4 or 5 end
	if t == "number" then
		if not ns.Finite(v) then return 4 end
		if v == math.floor(v) and math.abs(v) <= 9007199254740992 then return #("%.0f"):format(v) end
		return #("%.14g"):format(v)
	end
	if t == "string" then
		local _, escaped = v:gsub('[%z\1-\31"\\]', "")
		return #v + 2 + escaped * 5
	end
	if t ~= "table" then return t == "nil" and 4 or #ns.Text(v) + 2 end
	if depth <= 0 then return 9 end
	local n, size = #v, 1
	if n > 0 or next(v) == nil then
		for i = 1, n do size = size + WireSize(v[i], depth - 1) + 1 end
		return math.max(2, size)
	end
	for k, x in pairs(v) do size = size + WireSize(tostring(k), 0) + WireSize(x, depth - 1) + 2 end
	return size
end

function ns.WireSize(v, depth)
	depth = depth or ns.EVENT_DEPTH
	local size = WB and depth == ns.EVENT_DEPTH and WoWBridge.Size   -- (WoWBridge's own count: one encoder decides)
	if type(size) == "function" then
		local ok, n = pcall(size, v)
		if ok and ns.Finite(n) then return n end
	end
	return WireSize(v, depth)
end

-- a capability's answer is written as { ok, result } to ns.EVENT_DEPTH + 1 levels (WoWBridge's API.lua): what lies
-- `level` tables inside the result is written to ns.EVENT_DEPTH - level more
ns.ANSWER_BYTES = 192 * 1024

local function Takes(pg, v, level)
	if pg.n >= pg.limit then return false end
	local size = WireSize(v, math.max(0, ns.EVENT_DEPTH - (level or pg.level))) + 1     -- (and its comma)
	if pg.n > 0 and pg.size + size > pg.room then return false end
	pg.n, pg.size = pg.n + 1, pg.size + size
	return true
end

function ns.Pager(limit, level)
	return { n = 0, size = 0, limit = limit or math.huge, level = level or 2, room = ns.ANSWER_BYTES, Takes = Takes }
end

function ns.PageLimit(v, most)
	if v == nil then return nil end
	if not (ns.Finite(v) and v >= 1) then error(("limit is a count of items, 1 to %d"):format(most), 0) end
	return math.min(math.floor(v), most)
end

local told                                               -- the wake ns.SendWake is telling the bus: it went already

local Tick

local function Work()                                   -- the ticker on, for what waits
	if not ticker then ticker = C_Timer.NewTicker(0.25, Tick) end
end

local function Dropped(topic)
	dropped[topic] = (dropped[topic] or 0) + 1
	dropping = true
	Work()
end

-- a wake through WoWBridge 0.10.3: it went unless WoWBridge did not take it now or keeps it quiet (the digest sends
-- it again: a quiet one would wait as "the latest" and be replaced)
local WENT = { sent = true, cut = true, queued = true }
-- an event WoWBridge did not take for now (no room this moment: another may go in a while)
local NOT_NOW = { rate = true, full = true, busy = true }

function ns.Forward(topic, data)
	if topic:sub(1, 4) == "app." then                     -- a wake: it goes now or not at all, and its sender hears which
		if not WB or (told ~= nil and told == data) then return true end
		if CARRIES then return WENT[Emit(topic, data)] == true end
		local now = GetTime()
		tokens, at = math.min(FEED_BURST, tokens + (now - at) * FEED_RATE), now
		if tokens < 1 or Send(topic, data) ~= "sent" then return false end
		tokens = tokens - 1
		return true
	end
	if not WB then return end
	if topic == "kit.proposal" then data = Plainly(data) end
	if topic == "kit.state" then                          -- a hint (State/Out.lua): never kept, it takes no room of the
		local why                                           -- core's other events; one not sent is no drop either (its
		if CARRIES then why = Emit(topic, data) else why = Send(topic, data) end   -- records are read again:
		return not NOT_NOW[why]                             -- lab.state.changes), Out owes the reader a word of it
	end
	if topic:sub(1, 4) == "kit." then
		if CARRIES then                                     -- WoWBridge keeps it until there is room
			Emit(topic, data, KEEP)
			return
		end
		if #again == 0 and Send(topic, data) ~= "busy" then return end
		if #again >= KEPT then table.remove(again, 1) end
		again[#again + 1] = { topic, data }
		Work()
		return
	end
	local spec = ns.emitted[topic]
	if spec and spec.forward and not (CARRIES and ns.Listening(topic)) then   -- either says someone listens
		local ok, yes = pcall(spec.forward)
		if ok and not yes then return end               -- nobody outside listens now: the bus had it
	end
	if CARRIES then
		local why = Emit(topic, data)
		if (why == "rate" or why == "full") and not (spec and spec.kept) then Dropped(topic) end
		return
	end
	local now = GetTime()
	tokens, at = math.min(FEED_BURST, tokens + (now - at) * FEED_RATE), now
	local sent = tokens >= 1 and Send(topic, data)
	if sent == "sent" then
		tokens = tokens - 1
	elseif sent ~= "bad" and not (spec and spec.kept) then
		Dropped(topic)
	end
end

-- an app's wake: to the agent first, and to the bus (the addons that listen) only when it went, so that nobody hears
-- one twice when it is sent again
function ns.SendWake(topic, data)
	if not ns.Forward(topic, data) then return false end
	told = data
	ns.EmitCore(topic, data)
	told = nil
	return true
end

-- { { text, note, click } }, at most six (handle:Overview's shape: WoWBridge raises on another, so it is protected)
if WB and type(WB.Overview) == "function" then
	function ns.Overview(rows)
		return (pcall(WB.Overview, WB, rows))
	end
end

-- every quarter second while there is work: the core's events an older WoWBridge did not take, sent again in order;
-- the tally of drops told (at most every DROPPED_EVERY seconds, once 无限工坊 is linked). Stops when nothing waits
function Tick()
	while again[1] and Send(again[1][1], again[1][2]) ~= "busy" do table.remove(again, 1) end
	if dropping and GetTime() - droppedAt >= DROPPED_EVERY and Kit:AgentOnline() then
		local count, topics = 0, dropped
		for _, n in pairs(topics) do count = count + n end
		droppedAt, dropped, dropping = GetTime(), {}, false
		ns.EmitCore("kit.dropped", { count = count, topics = topics })
	end
	if not again[1] and not dropping and ticker then
		ticker:Cancel()
		ticker = nil
	end
end

if WB then
	pcall(WB.Expose, WB, "kit.propose", function(a)
		a = type(a) == "table" and a or {}
		local steps = {}
		for i, s in ipairs(type(a.steps) == "table" and a.steps or {}) do
			steps[i] = type(s) == "table" and { s.cap or s[1], s.args or s[2] } or s
		end
		return Plainly(Called(Kit.Propose, Kit, steps, { source = "agent", title = a.title, ttl = a.ttl, after = a.after }))
	end, "Several say / do steps in one proposal the player confirms once: {title, steps: [{cap, args}], ttl (10-600 s),"
		.. " after (time())}. Answers with the proposal; its end is the event kit.proposal.")
	for _, cap in pairs(ns.caps) do Expose(cap) end      -- what went live before this file loaded
	ns.OnChange(function(what, cap)
		if what == "capability" then Expose(cap) end
	end)
end

-- the agent hears that the core is up (after every login and /reload): its version and the manifest's revision, no
-- more (kit.extensions and kit.manifest have the rest: the event stays small, and goes before anyone asks)
local events = CreateFrame("Frame")
events:RegisterEvent("PLAYER_ENTERING_WORLD")
events:SetScript("OnEvent", function(self)
	self:UnregisterAllEvents()
	ns.EmitCore("kit.ready", { version = Kit.VERSION, revision = ns.ManifestReady() })
end)
