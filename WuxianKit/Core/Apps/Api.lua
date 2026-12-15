-- Apps, what the agent and the window read and call (see Decl.lua for the apps, the contract, and for how the five
-- files share names): the start line, the status, the ns functions the window uses (ns.App, ns.AppList,
-- ns.AppManifest, ns.AppStatus, ns.AppStop, ns.AppStart, ns.AppStartable, ns.AppOptionList, ns.SetAppOption,
-- ns.AppControls), the core's capabilities (Keep: kit.app.declare / open / stop / forget; See: kit.app.describe /
-- status / state / recent and kit.apps; kit.app.report is in Report.lua), the event kit.app, the count of what the
-- agent said today, and the apps that run as WoWBridge's panel lists them (Panel, over Bridge.lua's ns.Overview).
-- Here by choice: StartLine and DocsPath (only the lists and the status use them); ns.AppOptionList and
-- ns.SetAppOption (the window's, over Decl.lua's Bound); the said count (kit.proposal), beside the status that reads
-- it. ns.ForgetApp is in Decl.lua, with the fields (FIELDS) the arguments, the docs, the status and the lists here are
-- made from.
local _, ns = ...
local Kit = ns.Kit
local A = ns.apps
local W, MOST, ID_MAX, FIELDS, DECLARE_ARGS, FieldDocs = A.W, A.MOST, A.ID_MAX, A.FIELDS, A.DECLARE_ARGS, A.FieldDocs
local Copy, Plain, Fail = A.Copy, A.Plain, A.Fail
local CheckId, LeaseOf, MinutesOf, Declare = A.CheckId, A.LeaseOf, A.MinutesOf, A.Declare
local apps, order, Run, Title, Paced, Bound = A.apps, A.order, A.Run, A.Title, A.Paced, A.Bound
local Driven, Ends, By = A.Driven, A.Ends, A.By
local RING, State, Recent = A.RING, A.State, A.Recent
local Retune, Drop, Stop, Present, Blocked, Start, Reconcile = A.Retune, A.Drop, A.Stop, A.Present, A.Blocked,
	A.Start, A.Reconcile

-- the start line (启动语): one sentence for any AI client with 无限工坊's MCP tools, in the language in force, that
-- points it at the app's skill; nil for an app without a prompt, and for one its local extension's program drives
local function StartLine(app)
	local prompt = app.decl.prompt
	if type(prompt) ~= "string" or prompt == "" or Driven(app) then return nil end
	return W.START:format(ns.Text(Title(app)), prompt)
end

-- an addon's app's docs as the manifest gives a folder: under Interface\AddOns ("MyGuildTools/Apps/Officers"), or nil
local function DocsPath(app)
	local docs, addon = app.decl.docs, app.decl.addon
	if docs and addon then return addon .. "/" .. docs end
end

------------------------------------------------------------------------------------------------------------------------
-- WoWBridge's panel (its overview, 正在使用; ns.Overview, there from WoWBridge 0.10.0): the apps that run, a line each,
-- the first PANEL_MOST by when they started. A line is the app's title, who drives the run (PANEL_BY) and a click that
-- opens the window on the page its card is on. Hidden apps (plumbing) are not the player's: no line. The lines go
-- whole whenever they may have changed (Panel: a run started, stopped or went on, an app declared or removed, the
-- language, the login) and only when they did; first when this file loads (the handle is bound: no lines yet)

local PANEL_MOST, PANEL_TEXT = 6, 60                    -- WoWBridge takes six lines, a text of 60 bytes
local panelKey                                          -- the lines WoWBridge has, as a text

-- who drives a run, for the player: its local extension's program (local), an agent (it was heard from this run, or
-- the app is one an agent declared), or the addon that declared the app and started it by itself (addon)
local function DrivenBy(app, s)
	if Driven(app) then return "local" end
	return (s.seen ~= nil or app.by ~= "addon") and "agent" or "addon"
end

-- the app's title for the panel: plain text as it was given (WoWBridge escapes what it draws: one place does it),
-- within PANEL_TEXT bytes (cut on a character)
local function PanelText(app)
	local text = ns.Text(Title(app))
	if text == "" then text = app.id end
	if #text <= PANEL_TEXT then return text end
	local n = PANEL_TEXT - 3                                -- (room for the mark)
	while n > 0 and text:byte(n + 1) >= 128 and text:byte(n + 1) < 192 do n = n - 1 end
	text = text:sub(1, n)
	return text .. "…"
end

local function PanelLines()
	local runs = {}
	for _, id in ipairs(A.loggedIn and order or {}) do      -- (a run is this character's: none before the login)
		local app = apps[id]
		local s = not app.decl.hidden and Run(app)
		if s then runs[#runs + 1] = { app = app, s = s, at = tonumber(s.started) or 0 } end
	end
	table.sort(runs, function(a, b)                         -- (started the same second: by id, the same after a reload)
		if a.at ~= b.at then return a.at < b.at end
		return a.app.id < b.app.id
	end)
	local rows, key = {}, {}
	for n = 1, math.min(#runs, PANEL_MOST) do
		local app, id = runs[n].app, runs[n].app.id
		local text, note = PanelText(app), ns.L.PANEL_BY[DrivenBy(app, runs[n].s)]
		rows[n] = { text = text, note = note, click = function() Kit:Window("app:" .. id) end }
		key[n] = id .. "\n" .. text .. "\n" .. note
	end
	return rows, table.concat(key, "\n\n")
end

-- the lines to WoWBridge when they are not the ones it has (ones it did not take are given again next time)
local function Panel()
	if not ns.Overview then return end
	local rows, key = PanelLines()
	if key ~= panelKey and ns.Overview(rows) then panelKey = key end
end

Kit:On("kit.app", function() Panel() end)
Kit:On("kit.ready", function() Panel() end)
ns.OnChange(function(what)
	if what == "app" or what == "language" then Panel() end
end)
ns.When("login", function() Panel() end)                 -- (after Run.lua's: the runs kept from before are judged)
Panel()

------------------------------------------------------------------------------------------------------------------------
-- what the agent and the window read

local function Said(app)
	local c = A.Char(app)
	local said = c and c.said
	if type(said) ~= "table" or said.d ~= date("%Y-%m-%d", time()) then return 0 end
	return tonumber(said.n) or 0
end

-- the fields of FIELDS marked `mark` (status, list), copied from the app's declaration into row
local function Marked(row, app, mark)
	for _, f in ipairs(FIELDS) do
		if f[mark] and row[f.name] == nil then row[f.name] = Plain(app.decl[f.name]) end
	end
	return row
end

-- the activity of an app with pace: its run's while it runs, else the player's option (nil without pace)
local function Activity(app, s)
	if app.decl.pace then return s and s.pace or app:Get("activity") end
end

local function Status(app)
	local d, s, now = app.decl, Run(app), time()
	local out = Marked({ app = app.id, title = Title(app), by = By(app), on = s ~= nil, said = Said(app),
		lease = (s and s.lease) or (not s and d.lease) or 0, next = Recent(app, math.huge, 1).next,
		start = StartLine(app), temp = app.temp == true }, app, "status")
	if out.next == math.huge then out.next = 0 end
	if s then
		out.ends, out.started, out.heard, out.wakes, out.lastWake, out.seen = Ends(app, s), s.started, s.heard or 0,
			s.wakes or 0, s.lastWake, s.seen
		out.present = Present(s, now)
		out.waiting = app.waiting                           -- (on, and not heard yet: what it waits for)
		-- the wakes' cursor: the next of the last one that went (next runs ahead of it while items are gathered)
		out.sent = ns.Finite(s.sent) and s.sent or out.next
	else
		out.present = false
		out.blocked = Blocked(app)
		local c = A.Char(app)
		local last = c and c.last
		if type(last) == "table" then out.why = last.why end
	end
	if d.extension then
		local ext = ns.extensions[d.extension]
		out.extension = (ext ~= nil and ext.active == true)
	end
	if d.pace then
		out.pace = Activity(app, s)
		if s then out.quiet = s.quiet and true or false else out.quiet = ns.InQuiet(app:Get("quiet")) end
	end
	return out
end

local function Touch(app, opts)
	if type(opts) == "table" and opts.source == "agent" then
		local s = Run(app)
		if s then
			local first = s.seen == nil
			s.seen = time()
			if first then Panel() end                         -- (a run its addon started: an agent drives it now)
		end
	end
end

-- whether the player stopped app id, one its local extension's program drives, last (its card's 停止, /wk <app> stop):
-- it stays stopped, through reloads and logins, until they start it again (the card's 开始: ns.AppStart); held by the
-- id (A.Holding), whatever declares it since. (A stop saved before the hold was kept by id: its last why)
local function Held(app)
	if Run(app) then return false end
	if A.Holding(app.id) then return true end
	if not Driven(app) then return false end
	local c = A.Char(app)
	local last = c and c.last
	return type(last) == "table" and last.why == "player"
end

local function Need(id)
	CheckId(id)
	local app = apps[id]
	if not app then Fail("no app %s (kit.apps lists them)", id) end
	return app
end

------------------------------------------------------------------------------------------------------------------------
-- ns, for the window

function ns.App(id) return apps[id] end

-- a hidden app (a temporary one's plumbing) is listed only while it runs
function ns.AppList()
	local out, now = {}, time()
	for _, id in ipairs(order) do
		local app = apps[id]
		local s = Run(app)
		if s or not app.decl.hidden then
			out[#out + 1] = Marked({ id = id, title = Title(app), by = By(app), addon = app.addon, on = s ~= nil,
				ends = s and Ends(app, s) or nil, present = Present(s, now), start = StartLine(app),
				blocked = not s and Blocked(app) or nil, waiting = s and app.waiting or nil, temp = app.temp == true,
				see = #app.decl.see > 0 and Copy(app.decl.see) or nil, pace = Activity(app, s) }, app, "list")
		end
	end
	return out
end

function ns.AppManifest()
	local out = {}
	for _, id in ipairs(order) do
		local app = apps[id]
		out[#out + 1] = Marked({ id = id, title = Title(app), by = By(app), addon = app.addon, topic = "app." .. id,
			hear = Copy(app.decl.hear), see = Copy(app.decl.see), start = StartLine(app), docs = DocsPath(app),
			temp = app.temp == true }, app, "list")
	end
	return out
end

function ns.AppStatus(id)
	local app = apps[id]
	if not app then return { app = id, on = false } end
	return Status(app)
end

function ns.AppStop(id, why)
	local app = apps[id]
	return app ~= nil and Stop(app, why or "player")
end

-- whether the player can start app id now, one its local extension's program drives that does not run: that program
-- runs (无限工坊's list says so: it sees kit.app and goes on feeding it), and nothing the app needs is missing.
-- Else false and why: "local" (the program does not run, or no list yet), "blocked"; false alone for any other app
function ns.AppStartable(id)
	local app = apps[id]
	if not app or not Driven(app) or Run(app) then return false end
	local x = ns.LocalEntry(app.decl["local"].id)
	if not (x and x.on and x.running) then return false, "local" end
	if Blocked(app) then return false, "blocked" end
	return true
end

-- the player starts it (the card's 开始, after their own stop): its run begins as kit.app.open would begin it,
-- told as ever (kit.app on = true), with nobody heard from yet; its lease counts from now
function ns.AppStart(id)
	if not ns.AppStartable(id) then return false end
	local app = apps[id]
	if not ns.Try(Start, app, nil, app.decl.lease, false) then return false end
	local c = A.Char(app)
	if c then c.held = nil end
	return Run(app) ~= nil
end

function ns.AppOptionList(id)
	local app = apps[id]
	if not app then return nil end
	return ns.OptionList(Bound(app))
end

local function Same(a, b)
	if type(a) ~= "table" or type(b) ~= "table" then return a == b end
	if #a ~= #b then return false end
	for i = 1, #a do
		if a[i] ~= b[i] then return false end
	end
	return true
end

function ns.SetAppOption(id, name, value)
	local app = apps[id]
	local duck = app and Bound(app)
	local o = duck and duck.options[name]
	if not o then return false end
	local rec = duck.db
	rec.options = type(rec.options) == "table" and rec.options or {}
	local before = duck:Get(name)
	if o.kind == "number" and not ns.Finite(tonumber(value)) then value = before end   -- not a number: as it was
	if o.kind == "text" then
		value = tostring(value == nil and "" or value)
	elseif o.kind == "boolean" then
		value = value and true or false
	end
	rec.options[name] = value
	if o.kind == "number" or o.kind == "choice" or o.kind == "list" then
		value = duck:Get(name)                               -- read back as its kind keeps it, and kept so
		rec.options[name] = value
	end
	if not Same(before, value) then
		if o.changed then ns.Safe(o.changed, app, Copy(value)) end
		local s = Run(app)
		if s and Paced(app) and (name == "activity" or name == "quiet") then Retune(app, s) end
		ns.EmitCore("kit.option", { app = id, name = name, value = Copy(value) })
	end
	return true, Copy(value)
end

function ns.AppControls(id)
	local app = apps[id]
	local out = {}
	for _, cmd in ipairs(app and app.decl.controls or {}) do
		out[#out + 1] = { cmd = cmd, label = W.CONTROL[cmd] or app.decl.labels and app.decl.labels[cmd] }
	end
	return out
end

------------------------------------------------------------------------------------------------------------------------
-- the core's capabilities and events

local kit = Kit:Extension("kit")

local ID_DOC = ("lowercase letters, digits, _, at most %d bytes, not a word of /wk's own"):format(ID_MAX)

-- kit.app.open: an app that is declared starts, or goes on; temp declares a temporary one for this run. One that
-- cannot start now is an answer (on false, blocked), not an error: an error shows the player a red notice each try
local function Open(_, a, opts)
	local agent = type(opts) == "table" and opts.source == "agent"
	CheckId(a.app)
	local minutes, lease = MinutesOf(a.minutes, "minutes"), LeaseOf(a.lease, "lease")
	local app = apps[a.app]
	if app then
		Reconcile(app)            -- (a run whose time is over ends here: a temporary app goes with it, and is new below)
		app = apps[a.app]
	end
	if (app and Held(app)) or (not app and A.Holding(a.app)) then   -- (before temp: no declaration ends the stop)
		local out = app and Status(app) or { app = a.app, on = false, why = "player" }
		out.blocked = "player"
		return out
	end
	if a.temp ~= nil then
		app = Declare(a.app, a.temp, true)
	elseif not app then
		Fail("no app %s: kit.app.declare declares one that is kept, kit.app.open's temp (its whole declaration) a "
			.. "temporary one; kit.apps lists the apps there are", a.app)
	end
	if minutes and Driven(app) then
		Fail("app %s is driven by its local extension's program: its run has no end, so no minutes", app.id)
	end
	minutes = minutes or app.decl.minutes
	if lease == nil then lease = app.decl.lease end
	if Held(app) then                                    -- the player's stop: theirs alone to end (开始)
		local out = Status(app)
		out.blocked = "player"
		return out
	end
	if not Run(app) then
		if Blocked(app) then
			local out = Status(app)
			if app.temp then Drop(app) end                   -- a temporary app is there only while it runs
			return out
		end
	end
	local ok, err = pcall(Start, app, minutes, lease or nil, agent)
	if not ok then
		if app.temp and not Run(app) then Drop(app) end
		error(err, 0)
	end
	return Status(app)
end

kit:Keep("app.open", { title = "kit.app.open", args = { app = "string", minutes = "number?", lease = "number?",
	temp = "table?" }, run = Open,
	doc = ("starts an app that is declared (kit.app.declare, or an addon's: kit.apps lists them); one already running "
		.. "goes on with the new minutes and lease (default: its declaration's; no minutes for an app with driver "
		.. "local: its run has no end). temp: a table, the whole declaration "
		.. "of a temporary app (kit.app.declare's fields, and hidden; given again it replaces the one before): to "
		.. "listen for a while, as when debugging, or a program's plumbing; not remembered, not one of the %d kept, at "
		.. "most %d at once, gone once it stops or the UI reloads (temp for a kept app of yours makes it temporary: "
		.. "kit.app why \"replaced\"). Answers its status as kit.app.status; when it cannot start now (its check, an "
		.. "extension off, a source missing) it does not start and the status says why: blocked (on false); one with "
		.. "driver local the player stopped (why \"player\") stays so until they start it on its card: blocked "
		.. "\"player\". Its wakes "
		.. "are the event app.<app>: {app, seq (from 1 each run), reason (item, urgent, full, batch, idle), items "
		.. "(oldest first; each {id, time, source (the source's name, or addon, control, player), ref? (the id the "
		.. "source gave), ...}), after, next (item ids, the one cursor: the wake covers the run's items with after < id "
		.. "<= next; after is the next of the wake before, or where the run began), skipped (how many of those, the "
		.. "oldest, are not in items: too many were waiting; kit.app.recent has them), state? (with see), pace?, "
		.. "quiet?}; a wake that does not get through is sent again. kit.app {app, on, why?} says when it "
		.. "stops"):format(MOST.agent, MOST.temp) })

-- kit.app.declare, its doc made from the fields and from the sources and facets registered: declared again whenever
-- one is (Run.lua)
local function Redeclare()
	kit:Keep("app.declare", { title = "kit.app.declare", args = DECLARE_ARGS,
		doc = ("declares an app that is kept, or declares it again: the whole declaration (a field not given is its "
			.. "default, not what it was), remembered through reloads, at most %d (kit.app.forget withdraws one). Not "
			.. "started (kit.app.open {app} starts it: its card shows before anyone does, 交给 AI with a prompt) and not "
			.. "a heartbeat; one that runs goes on as the declaration now says (or stops, why \"extension\", when it "
			.. "cannot). An app an addon declared is the addon's: an error. Answers its status as kit.app.status, and "
			.. "changed (false: the declaration is the one it had; kit.app.describe's decl given back is). The fields: "
			.. "app (id: %s), %s"):format(MOST.agent, ID_DOC, FieldDocs()),
		run = function(_, a)
			local d = {}
			for k, v in pairs(a) do
				if k ~= "app" then d[k] = v end
			end
			local app, changed = Declare(a.app, d, false)
			local out = Status(app)
			out.changed = changed
			return out
		end })
end
A.Redeclare = Redeclare
Redeclare()

local STOP_WHYS = { stopped = true, extension = true }

kit:Keep("app.stop", { title = "kit.app.stop", args = { app = "string", why = "string?" },
	doc = "stops an app (kit.app {app, on = false, why = \"stopped\"}; a temporary app goes with it); answers its "
		.. "status. why: stopped (the default), or extension (无限工坊's: the local extension that drives it stopped)",
	run = function(_, a)
		local app = Need(a.app)
		if a.why ~= nil and not STOP_WHYS[a.why] then Fail("why is stopped (the default) or extension") end
		Stop(app, a.why or "stopped")
		return Status(app)
	end })

kit:Keep("app.forget", { title = "kit.app.forget", args = { app = "string" },
	doc = "withdraws an app an agent declared (无限工坊 does when the local extension it came with goes): stopped if it "
		.. "runs (kit.app why \"forgotten\"), its declaration and its card gone; what the player set for it stays, and "
		.. "is there again when it is declared again. An addon's app is the addon's: an error. Answers {app, forgotten}",
	run = function(_, a)
		local app = Need(a.app)
		if app.by ~= "agent" then
			Fail("app %s is an addon's (%s): only an app an agent declared is forgotten", app.id, ns.Text(app.addon or "?"))
		end
		ns.ForgetApp(app.id, false)
		return { app = app.id, forgotten = true }
	end })

------------------------------------------------------------------------------------------------------------------------
-- kit.local.sync: one call for what 无限工坊 did in a round of kit.local.set, kit.apps, kit.app.describe of each app and
-- kit.app.declare / kit.app.forget. 无限工坊 hashes each app's declaration as it gives it (sha1 of its JSON, keys
-- sorted, the first 16 hex digits) and gives the hash; the kit remembers, for this UI session only (memory: a reload
-- asks for every declaration again), the hash of each declaration it took and the declaration it made of it. An app
-- is the same while the hash matches and its declaration is still that one (no one declared it again, nor removed it)

local synced = {}                                       -- app id -> { hash, data (the app's declaration then) }

local function IdSet(v, what)                           -- a list of app ids: a set
	if v == nil then return {} end
	if type(v) ~= "table" then Fail("%s is a list of app ids", what) end
	local set = {}
	for _, id in ipairs(v) do
		if type(id) == "string" then set[id] = true end
	end
	return set
end

-- one entry {app, extension, hash, decl?}: "same", "need", "declared", or "refused" and why
local function SyncOne(e)
	if type(e) ~= "table" then return "refused", "an entry is {app, extension, hash, decl?}" end
	local id, eid, hash = e.app, e.extension, e.hash
	if type(id) ~= "string" or not id:match(ns.Whole("app.id")) or #id > ID_MAX then
		return "refused", "app is an app's id"
	end
	if not ns.Fits("local.id", eid) or #eid > ns.LIMITS["local.id.bytes"] then
		return "refused", "extension is the local extension's id"
	end
	if type(hash) ~= "string" or hash == "" or #hash > 64 then return "refused", "hash is a text of 1 to 64 bytes" end
	if e.decl == nil then
		local was, app = synced[id], apps[id]
		if was and was.hash == hash and app and app.data == was.data then return "same" end
		return "need"
	end
	synced[id] = nil                                    -- (taken or not, what was remembered no longer says)
	if type(e.decl) ~= "table" then return "refused", "decl is the declaration, as kit.app.declare takes it" end
	local d = {}
	for k, v in pairs(e.decl) do
		if k ~= "app" then d[k] = v end
	end
	local mine = d["local"]
	if mine == nil then
		local x = ns.LocalEntry(eid)
		d["local"] = { id = eid, title = x and x.title or eid }
	elseif type(mine) ~= "table" or mine.id ~= eid then
		return "refused", ("decl's local is {id = %s, title}: the extension it comes with"):format(eid)
	end
	local ok, app = pcall(Declare, id, d, false)
	if not ok then return "refused", ns.Text(app) end
	synced[id] = { hash = hash, data = app.data }
	return "declared"
end

kit:Keep("local.sync", { title = "kit.local.sync", args = { extensions = "table?", apps = "table", keep = "table?" },
	doc = "无限工坊 calls this, not an agent: one round of what it keeps of the local extensions here. extensions (given: "
		.. "as kit.local.set, the whole list; not given: as it is); apps [{app, extension (the local extension's id), "
		.. "hash (of the declaration as 无限工坊 gives it), decl? (kit.app.declare's fields, without app; local is set to "
		.. "the extension)}]: with decl it is declared, and its hash remembered for this UI session; without, the hash "
		.. "remembered decides: same, or need (give decl). An app of a local extension (its row has local) in neither "
		.. "apps nor keep [app id] is forgotten (as kit.app.forget). Answers {count? (with extensions), revision (the "
		.. "manifest's, after all of it), apps (as kit.apps), same, declared, need, refused [{app, why}], forgot}",
	run = function(_, a)
		local out = { same = {}, declared = {}, need = {}, refused = {}, forgot = {} }
		if a.extensions ~= nil then out.count = ns.SetLocal(a.extensions) end
		local listed, kept = {}, IdSet(a.keep, "keep")
		for _, e in ipairs(a.apps) do
			local result, why = SyncOne(e)
			local id = type(e) == "table" and e.app or nil
			if type(id) == "string" then listed[id] = true end
			if result == "refused" then
				out.refused[#out.refused + 1] = { app = type(id) == "string" and id or ns.Text(id), why = why }
			else
				table.insert(out[result], id)
			end
		end
		local ids = {}
		for i, id in ipairs(order) do ids[i] = id end
		for _, id in ipairs(ids) do                          -- (forgetting changes order)
			local app = apps[id]
			if app and app.by == "agent" and app.data["local"] ~= nil and not listed[id] and not kept[id] then
				ns.ForgetApp(id, false)
				synced[id] = nil
				out.forgot[#out.forgot + 1] = id
			end
		end
		out.apps = ns.AppList()
		out.revision = ns.Revision()
		return out
	end })

kit:See("app.describe", { title = "kit.app.describe", args = { app = "string" },
	doc = "an app's declaration as it is kept: {app, by (addon|agent|local), temp, decl (every field of "
		.. "kit.app.declare with "
		.. "its value, defaults filled in, lease 0 for none; texts an addon gives read in the language in force)}. "
		.. "decl given back to kit.app.declare changes nothing (changed false): compare before you declare. Not a "
		.. "heartbeat",
	run = function(_, a)
		local app = Need(a.app)
		return { app = app.id, by = By(app), temp = app.temp == true, decl = Plain(app.data) }
	end })

kit:See("app.status", { title = "kit.app.status", args = { app = "string" },
	doc = "an app's status, and your heartbeat (kit.app.open, status, state and recent of yours mark the app heard "
		.. "from): {app, title, by (addon|agent; local: its local extension's program drives it), on, ends (none for by "
		.. "local: its run has no end), started, heard (items this run), wakes, lastWake, seen (your "
		.. "last call), present (you called within its lease), lease (seconds, 0 none), waiting? (while on: what it "
		.. "needs that is not registered yet, such as another addon's source after a reload; nothing is heard until it "
		.. "is, and it stops, why \"extension\", if that takes more than half a minute), why (while off: how its last "
		.. "run ended), pace? (the player's activity), quiet? (in quiet hours), said (today's chat.send of yours that ran "
		.. "into channels it hears), hear, see, controls, say, link? (live: 无限工坊 keeps the link open while it runs), "
		.. "driver? (local: its local extension's program drives it), "
		.. "hidden?, local?, next (the newest item id: "
		.. "kit.app.recent's since), sent? (while on: the next of the last wake sent, or where the run began; items "
		.. "newer than it are gathered and come with a wake, so one who joins a run starts from sent and reads "
		.. "kit.app.recent only up to it), blocked? (why it cannot start, while off), start? (with a prompt: the "
		.. "start line the player hands an AI client, which reads the skill with wk_docs), temp (a temporary app)}. "
		.. "Call it at least every lease / 3 seconds while you listen",
	run = function(_, a, opts)
		local app = Need(a.app)
		Touch(app, opts)
		return Status(app)
	end })

kit:See("app.state", { title = "kit.app.state", args = { app = "string" },
	doc = "what an app sees now, read at once (as each of its wakes carries it): {app, at (the time read), state {name = "
		.. "the state} of the facets its see names (one missing or off: none)}. Also a heartbeat, as kit.app.status",
	run = function(_, a, opts)
		local app = Need(a.app)
		Touch(app, opts)
		return { app = app.id, at = time(), state = State(app) }
	end })

kit:See("app.recent", { title = "kit.app.recent", args = { app = "string", since = "number?", limit = "number?" },
	doc = ("an app's last items (it keeps %d, through stops and reloads, per character; a temporary app's go with it): "
		.. "{items (each id > since, the last `limit`, default 50, at most %d, oldest first), next (the newest id: pass it "
		.. "as since next time)}"):format(RING, RING),
	run = function(_, a, opts)
		local app = Need(a.app)
		Touch(app, opts)
		return Recent(app, a.since, a.limit)
	end })

kit:See("apps", { title = "kit.apps",
	doc = "the apps: [{id, title, by (addon: an addon declared it; agent: declared by kit.app.declare or kit.app.open's "
		.. "temp; local: its local extension's program drives it), addon?, on, ends (none for by local), present, "
		.. "prompt? (its skill), start? (the start line: one sentence that tells an AI "
		.. "client to read the skill with wk_docs), extension? (the extension it belongs to), blocked? (why it cannot "
		.. "start, while off), waiting? (while on: what it needs that is not registered yet), see? (the states it sees), "
		.. "pace? (with pace: the activity now, quiet|normal|lively), link? (live: 无限工坊 keeps the link open while it "
		.. "runs), driver? (local: its local extension's program drives it, not an agent), temp (a temporary app), "
		.. "hidden? (a temporary app's plumbing: listed while it runs), local? ({id, title}: the local extension of "
		.. "无限工坊 it comes with)}]. Not a heartbeat: it does not keep an app alive",
	run = function() return ns.AppList() end })

kit:Event("app", { doc = "an app started, stopped, or what it waits for changed: {app, on, ends (while on; none for an "
	.. "app its local extension's program drives), waiting "
	.. "(on, and something it needs is not registered yet: nothing is heard until it is; without: it hears), link (on, "
	.. "of an app declared link live: keep the link open while it runs), pace (on, of an app with pace: the activity "
	.. "now; kit.option tells a change), why (a stop: stopped by kit.app.stop, player, expired, left (its lease), "
	.. "extension (one it needs is off or missing, or its check says no), forgotten (kit.app.forget), replaced)}",
	data = { app = "string", on = "boolean", ends = "number?", why = "string?", waiting = "string?", link = "string?",
		pace = "string?" } })

------------------------------------------------------------------------------------------------------------------------
-- what counts for an app

-- said: today's chat.send steps of the agent's that ran, into channels an app hears. A proposal counts once: those
-- counted are remembered for the day they ran
local counted, countedDay = {}, nil
Kit:On("kit.proposal", function(_, p)
	if type(p) ~= "table" or p.state ~= "done" or p.source ~= "agent" then return end
	local day = date("%Y-%m-%d", time())
	if day ~= countedDay then counted, countedDay = {}, day end
	if counted[p.id] then return end
	counted[p.id] = true
	for _, id in ipairs(order) do
		local app = apps[id]
		local channels = {}
		for _, entry in ipairs(app.decl.hear) do
			local c = entry:match("^chat:(.+)$")
			if c then channels[c] = true end
		end
		local n = 0
		for _, step in ipairs(next(channels) and type(p.steps) == "table" and p.steps or {}) do
			local channel = type(step) == "table" and step.cap == "chat.send" and type(step.args) == "table" and
				step.args.channel
			if channel and (channels[channel] or channels["*"]) then n = n + 1 end
		end
		local c = n > 0 and A.Char(app)
		if c then
			if type(c.said) ~= "table" or c.said.d ~= day then c.said = { d = day, n = 0 } end
			c.said.n = (tonumber(c.said.n) or 0) + n
		end
	end
end)
