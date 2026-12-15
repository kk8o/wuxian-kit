-- An extension: one object per id, made by WuxianKit:Extension(id, info) when its file runs (its other files get it with
-- WuxianKit:Extension(id), no info). What it declares (capabilities and scopes, Kinds.lua; game events, timers, the
-- sources apps hear) is kept on it and goes live when the core turns it on: the built-in ones when the core's saved
-- variables come, another addon's once its files have run, each unless the player turned it off (WuxianKitDB.off[id]).
-- Turned off from the window, it stops at once: its game events are no longer handed to it, its timers stop, its
-- capabilities refuse calls, apps hear nothing of its sources (and one that hears them stops, Apps/Run.lua), its
-- proposals not run yet go; what its proposals changed stays (the history undoes it), what it made of the UI stays until
-- a reload. Its storage is WuxianKitDB.ext[id], info.defaults filled in.
--   info: { title, version, notes, addon, docs, prompt, defaults = {...}, setup(self) when it goes on, teardown(self)
--           when it goes off }; addon: the folder of the addon it is in (not given: the addon whose file defines it,
--           read off the call stack); docs: the folder (in its addon's) of its AGENT.md and skills/ for the agent
--           (Agent access spec); prompt: the name of one of its skills (ext.prompt; kept for the workshop, no button:
--           an app's card hands its start line to an AI)
--   ext:On(event, fn(self, event, ...))   a game event, handed over while it is on
--   ext:Listen(topic, fn(topic, data))     the bus (WuxianKit:On, the same topics), heard while it is on
--   ext:CommListen(prefix, fn(data, sender, channel))   addon messages (WuxianKit.Comm.Listen), heard while it is on
--   ext:Need(event, needed)                whether its handlers of event want the event now (each is wanted until it
--                                          says not): one no handler wants is not registered, so the client does not
--                                          call in for it (an event as frequent as the chat channels' costs memory)
--   ext:Every(seconds, fn(self))           a timer, running while it is on
--   ext:Emit(topic, data)                  the bus event "<id>.<topic>" (and so an agent event)
--   ext:Event(topic, { doc, data, forward, kept })   declares one it emits, for the agent's manifest (data: field ->
--                                          spec text). forward(): whether the agent gets it now (not given: always; the
--                                          bus hears every one); kept: the extension keeps each one where the agent reads
--                                          it again, so one dropped for speed is not told in kit.dropped
--   ext:Char()                             its storage for this character (ext.db.chars[GUID]), made when asked
--   ext:Tell(text)                         a chat line for the player, under its title
--   ext:Status(fn(self)), ext:Button(label, fn(self), { id, on, hint, note })   a line and buttons on its page in the
--                                          window; on(self): a switch, gold while true (a panel open: one control for
--                                          it, no option besides); hint: its tooltip; note: a line under the row (the
--                                          same note once); id: what tells it from the others at a hot reload (none:
--                                          its label as it reads); ext:Redraw(): the page drawn again (a switch turned
--                                          elsewhere)
--   ext:Scope(name, title | { title, budget = { per, most } })   a category the player may let go without asking;
--                                          name may have dots (guild.reply); budget: the limit suggested when it is
--                                          ticked (ns.ScopeBudget), per 60..86400 s, most 1..100 (another: an error)
--   ext:Option(name, { title, kind, default, hint, changed(self, value), get(), set(value), ... })   a choice the
--                                          player makes on its page (or an OptionsPanel), and only there: kit.options
--                                          reads them, nothing else changes them; ext:Get(name) is its value (a list: a
--                                          copy). kind: boolean (the default), text, number { min, max, step = 1, unit },
--                                          choice { choices = { { value, label } ... } }, list (strings: split at , ， 、,
--                                          trimmed, none empty or twice, at most 20 of at most 32 bytes); a change calls
--                                          changed and emits kit.option { extension, name, value }. With get and set the
--                                          value is kept by the extension itself (its own saved variables), not in the
--                                          core's storage: get() answers it (nil: the default), set(value) keeps it.
--                                          widens: a change that lets more go without the player (whose proposals Gate
--                                          takes) counts only from their own hand (a click with the mouse, Enter in its
--                                          box; Window.lua): true (a boolean turned on, any change of another kind) or
--                                          widens(before, after) -> whether this change does
--   ext:Local() -> { known, listed, on, running, version, options }   (Builtins.lua) its part on this computer, as
--                                          无限工坊 lists it; the bus event kit.local { extension } says when it changed
--   ext:OnReport(app, fn(report, replay))  (Apps/Report.lua) what the program of its local part reports for an app
--   ext:Command(word, fn(self, rest), help)  "/wk <word> ..." runs fn while it is on; /wk help lists it
--   ext:Hook(target, method, fn), ext:Hook(name, fn)   hooksecurefunc once per extension, target and method (name: a
--                                          global function), handing each call to the fn registered last, while it is on
--   ext:HookScript(frame, script, fn)      frame:HookScript the same way
--   ext.loads                              how many times its file has run (1, then 1 more for each hot reload)
--   ext:Source(name, spec) -> source       what apps hear: the hear entries <name>:<what> (see "sources" below)
--   ext:Facet(name, spec) -> facet         what apps see: a state each of their wakes carries (see "facets" below)
--   ext:Provide(prefix, spec) -> provider  a branch of the state tree it owns and writes (State/Tree.lua): cells
--                                          (states, recorded) and signals (read when asked). A preview: the core's own
--                                          parts and the built-in extensions use it; another addon's extension goes
--                                          through the lab module state (WuxianKit:Lab("state"), Lab.lua)
--   ext:Machine(name, spec) -> machine     a state machine of its own, "<id>.<name>" (State/Machine.lua): its run stands
--                                          on the state tree under sm.<id>.<name>. A preview likewise: the lab module
--                                          sm (WuxianKit:Lab("sm")) for another addon's extension
-- A hot reload (无限工坊's load runs its addon's files again). Files run in a window: any WuxianKit:Extension(id[, info])
-- opens one for that extension (its files call it first), and it closes when the frame ends (C_Timer.After(0)).
-- WuxianKit:Extension(id, info) while its window is closed starts a new run (ext.loads + 1); with info again in the
-- same frame (all files run in one frame at the login) it is the same run. What the files register in the window
-- belongs to the run and takes the place of the run before's, only once it is registered again, so that code that
-- registers once behind a guard of its own (if not ns.hooked then ...) keeps what the first run registered:
-- ext:On(event, fn), the first of a run for event, takes back the handlers of event earlier runs gave (those of this
-- run, from several files, all stay); ext:Every, the first of a run, stops the timers of earlier runs. What is
-- registered with the window closed (an event handler's, a timer's) takes part in no run and stays; what setup
-- registers goes when the extension goes off (setup registers it again when it is back on). ext:Listen and
-- ext:CommListen go as ext:On does, by topic and by prefix (WuxianKit:On and WuxianKit.Comm.Listen belong to no
-- extension: each run of a file that calls them at its top level adds one more). ext:Button replaces the
-- button of the same id (opts.id), else of the same label as it reads, ext:Command the command of the same word. Its capabilities, scopes, events, options,
-- sources and facets are replaced by name (one the code no longer declares stays until a UI reload: taking them back
-- would make apps and the agent's tools come and go while the files run). Its hooks (ext:Hook) stay, each calling the
-- fn registered last, and are made again when the function or script hooked was replaced (defined again, SetScript).
local addonName, ns = ...
local Kit, L = ns.Kit, ns.L

local Extension = {}
Extension.__index = Extension
ns.Extension = Extension

local extensions, order, caps = {}, {}, {}        -- id -> extension; ids as defined; "<id>.<name>" -> live capability
ns.extensions, ns.order, ns.caps = extensions, order, caps
ns.emitted = {}                                   -- "<id>.<topic>" -> what ext:Event declared of it (Bridge.lua asks)
local started = false                             -- the built-in ones went on: one defined later goes on by itself
local handlers = {}                               -- game event -> { { ext, fn } }
local commands = {}                               -- word -> { ext, fn, help }

local frame = CreateFrame("Frame")
local function Wanted(h, event)
	return h.ext.active and not (h.ext.unneeded and h.ext.unneeded[event])
end

frame:SetScript("OnEvent", function(_, event, ...)
	local list = handlers[event]
	if not list then return end
	for _, h in ipairs(list) do
		if Wanted(h, event) then ns.Safe(h.fn, h.ext, event, ...) end
	end
end)

-- a game event is registered while an extension that is on has a handler for it that it needs (ext:Need): one turned
-- off costs nothing per event (the client does not even call in), and is registered again when it is back on. One the
-- client does not have (RegisterEvent raises: an event of another client's, a name misspelt) is reported once, with
-- the extensions that handle it, and never registered; the extension goes on all the same
local registered = {}                             -- game event -> true while the frame has it
local unknown = {}                                -- game event -> true: the client refused it

local function Listen(event)
	if unknown[event] then return end
	local want = false
	for _, h in ipairs(handlers[event] or {}) do
		if Wanted(h, event) then
			want = true
			break
		end
	end
	if want == (registered[event] == true) then return end
	local ok, err = pcall(want and frame.RegisterEvent or frame.UnregisterEvent, frame, event)
	if ok then
		registered[event] = want
		return
	end
	unknown[event], registered[event] = true, nil
	local ids, seen = {}, {}
	for _, h in ipairs(handlers[event] or {}) do
		if not seen[h.ext.id] then ids[#ids + 1], seen[h.ext.id] = h.ext.id, true end
	end
	ns.Safe(error, ("WuxianKit: %s: the client has no game event %s (%s)"):format(table.concat(ids, ", "),
		ns.Text(event), ns.Text(err)), 0)
end

local function ListenAll(ext)
	for event in pairs(ext.gameEvents or {}) do Listen(event) end
end

-- why an addon cannot load, in the client's own words (ADDON_DEP_MISSING ...), else its code
function ns.ReasonText(reason)
	local text = type(reason) == "string" and _G["ADDON_" .. reason]
	return type(text) == "string" and text or ns.Text(reason)
end

-- the extensions that are always on and have no switch: the core, and the lab's shell (its modules have switches of
-- their own, the only ones: Lab.lua)
ns.FIXED = { kit = true, lab = true }

-- whether the player left extension `id` on (the core itself always is)
function ns.IsOn(id)
	return ns.FIXED[id] == true or not (ns.db and ns.db.off and ns.db.off[id])
end

local function Copy(v)
	if type(v) ~= "table" then return v end
	local t = {}
	for k, x in pairs(v) do t[k] = Copy(x) end
	return t
end

local function Storage(ext)
	local db = ns.db
	if not db then return ext.db or {} end
	db.ext = type(db.ext) == "table" and db.ext or {}
	local t = type(db.ext[ext.id]) == "table" and db.ext[ext.id] or {}
	db.ext[ext.id] = t
	for k, v in pairs(ext.defaults or {}) do
		if t[k] == nil then t[k] = Copy(v) end
	end
	return t
end

------------------------------------------------------------------------------------------------------------------------
-- on and off

local function Start(ext, t)
	t.ticker = C_Timer.NewTicker(t.seconds, function()
		if ext.active then ns.Safe(t.fn, ext) end
	end)
end

-- each part of turning it on protected: one that fails is reported, and the rest still comes (its setup, the manifest's
-- change, kit.extension), so that it is never on half way
function ns.Enable(ext)
	if ext.active then return end
	ext.db = Storage(ext)
	ext.active = true
	for _, name in ipairs(ext.capOrder) do
		local cap = ext.caps[name]
		caps[cap.id] = cap
		ns.Changed("capability", cap)
	end
	for _, t in ipairs(ext.timers) do Start(ext, t) end
	ns.Safe(ListenAll, ext)
	if ext.setup then                                  -- (what it registers is setup's: Disable takes it back)
		ext.inSetup = true
		ns.Safe(ext.setup, ext)
		ext.inSetup = nil
	end
	ns.Safe(ns.FacetsLive, ext)                       -- (its facets that apps look at: on)
	if ns.StateLive then ns.Safe(ns.StateLive, ext) end   -- (its state branches hear what is wanted: State/Tree.lua)
	ns.Changed("extension", ext)
	ns.EmitCore("kit.extension", { id = ext.id, on = true })
end

function ns.Disable(ext)
	if not ext.active or ns.FIXED[ext.id] then return end
	ext.active = false
	for _, name in ipairs(ext.capOrder) do caps[ext.caps[name].id] = nil end
	if ns.ForgetExtension then ns.ForgetExtension(ext) end
	local timers = {}
	for _, t in ipairs(ext.timers) do
		if t.ticker then t.ticker:Cancel() end
		t.ticker = nil
		if not t.setup then timers[#timers + 1] = t end
	end
	ext.timers = timers                               -- (setup's go: it registers them again when it is back on)
	local hears = {}
	for _, h in ipairs(ext.hears or {}) do
		if h.setup then h.off() else hears[#hears + 1] = h end
	end
	ext.hears = hears
	for event, list in pairs(handlers) do
		local keep = {}
		for _, h in ipairs(list) do
			if not (h.ext == ext and h.setup) then keep[#keep + 1] = h end
		end
		if #keep < #list then handlers[event] = keep end
	end
	ListenAll(ext)
	ns.FacetsLive(ext)                                -- (its facets' off, before its teardown)
	if ns.StateLive then ns.Safe(ns.StateLive, ext) end   -- (its state branches empty, their off, before its teardown;
	-- an error there is reported, and the teardown and the event come all the same)
	if ext.teardown then ns.Safe(ext.teardown, ext) end
	ns.Changed("extension", ext)
	ns.EmitCore("kit.extension", { id = ext.id, on = false })
end

------------------------------------------------------------------------------------------------------------------------
-- defining one

-- the addon of the file that calls WuxianKit:Extension: the first frame of the call stack past the core's own files
-- (WuxianKit/Core/) and the C functions between (pcall), its folder as the client names the file
-- ("Interface/AddOns/<folder>/..."; WuxianKit's own for a built-in extension's file). nil when that frame is in no
-- addon's folder (code run from the chat line, a file loaded from elsewhere, a tail call), or there is no debugstack:
-- no guess from the frames below it (they are the loader's: WoWBridge's for 无限工坊's load)
local function Definer()
	if type(debugstack) ~= "function" then return nil end
	local ok, stack = pcall(debugstack, 1, 12, 0)        -- (level 1: the function that calls debugstack, here pcall)
	if not ok or type(stack) ~= "string" then return nil end
	for line in stack:gmatch("[^\n]+") do
		local folder, path = line:match("[Aa]dd[Oo]ns[\\/]([^\\/]+)[\\/]([^:\"%]]*)")
		if folder then
			if folder ~= addonName or not path:match("^Core[\\/]") then return folder end
		elseif not line:match("^%s*%[C%]") then
			return nil
		end
	end
end

-- the extensions whose window is open (their files run this frame): closed when the frame ends
local open = {}

local function Open(ext)
	if ext.window then return end
	ext.window = true
	open[#open + 1] = ext
	if #open == 1 then
		C_Timer.After(0, function()
			for _, x in ipairs(open) do x.window = nil end
			open = {}
		end)
	end
end

function Kit:Extension(id, info)
	if not ns.Fits("extension.id", id) then
		error("WuxianKit:Extension(id, info): id is lowercase letters, digits and _", 2)
	end
	for _, word in ipairs(ns.LIMITS["extension.reserved"]) do      -- (app: the apps' wakes are app.<id>)
		if id == word and ns.own ~= id then                 -- (ns.own: the core makes one of its own, Lab.lua's lab)
			if id == "app" then
				error("WuxianKit:Extension(id, info): app is the apps' own (their wakes are app.<id>)", 2)
			end
			if id == "ui" then
				error("WuxianKit:Extension(id, info): ui is the state tree's branch of the UI (the UI guide provides it)", 2)
			end
			error(("WuxianKit:Extension(id, info): %s is the lab's own (its capabilities are lab.<module>.<name>, state "
				.. "and sm its modules)"):format(word), 2)
		end
	end
	local ext = extensions[id]
	if ext and info == nil then                          -- another file of an extension defined before
		Open(ext)
		return ext
	end
	-- whose it is: a built-in one WuxianKit's, an official one (ns.OFFICIAL) its addon's even before that loads, else
	-- the addon that defined it. Defined (again) by that addon only, when both are known: who defines it is the call
	-- stack's (Definer), else info.addon (code from the chat line, a stack that does not say: no telling)
	local said = type(info) == "table" and info.addon or nil
	local stack = Definer()
	local official = ns.OFFICIAL and ns.OFFICIAL[id]
	local who = stack or said
	local owner = ext and ext.addon or official
	if who and owner and who ~= owner then
		local note = ""
		if said ~= nil and stack and said ~= stack then
			note = (" (info.addon %s is not the addon of the file that calls (%s))"):format(ns.Text(said), stack)
		end
		error(("WuxianKit:Extension(id, info): %s is the id of %s's extension: take another%s"):format(id,
			ns.Text(owner), note), 2)
	end
	if not ext then
		ext = setmetatable({ id = id, caps = {}, capOrder = {}, scopes = {}, scopeOrder = {}, timers = {},
			sourceOrder = {}, facetOrder = {}, options = {}, optionOrder = {}, emits = {}, emitOrder = {}, budgets = {}, builtin = not started,
			loads = 0 }, Extension)
		extensions[id] = ext
		order[#order + 1] = id
	end
	-- its first file ran: again, a hot reload; with info again in the same frame (its window open), the same run
	if info ~= nil and (ext.loads == 0 or not ext.window) then ext.loads = ext.loads + 1 end
	Open(ext)
	info = info or {}
	ext.title, ext.version, ext.notes = info.title or id, info.version, info.notes
	ext.addon = (ext.builtin and addonName) or official or ext.addon or who
	ext.defaults, ext.setup, ext.teardown, ext.docs = info.defaults, info.setup, info.teardown, info.docs
	ext.prompt = type(info.prompt) == "string" and info.prompt ~= "" and info.prompt or nil
	ns.Changed("extension", ext)
	if started and not ext.active then                  -- another addon's: on once its files have run
		C_Timer.After(0, function()
			if not ext.active and ns.IsOn(id) then ns.Enable(ext) end
		end)
	end
	return ext
end

-- a suggested budget is one the core takes when the player ticks the scope (ns.Budget, Proposals.lua: per 60..86400 s,
-- most 1..100, whole numbers): any other is refused where it is declared, not taken as no limit nor changed in silence
function Extension:Scope(name, label)
	local id = self.id .. "." .. name
	local budget
	if type(label) == "table" then
		label, budget = label.title, label.budget
		if budget ~= nil then
			budget = ns.Budget(budget)
			if not budget then
				local B = ns.BUDGET
				error(("ext:Scope(%s, spec): budget is { per = %d to %d seconds, most = 1 to %d }"):format(ns.Text(name),
					B.PER_MIN, B.PER_MAX, B.MOST_MAX), 2)
			end
		end
	end
	if not self.scopes[id] then self.scopeOrder[#self.scopeOrder + 1] = id end
	self.scopes[id] = label or name
	self.budgets = self.budgets or {}
	self.budgets[id] = budget
	ns.Changed("scope", id)
	return id
end

-- the budget a scope's extension suggests for it ({ per, most }, a copy), or nil; one that makes no sense (written past
-- ext:Scope) is the strictest, never no limit
function ns.ScopeBudget(scope)
	local ext = type(scope) == "string" and extensions[scope:match("^([^.]+)%.") or ""]
	local b = ext and ext.budgets and ext.budgets[scope]
	if b == nil then return nil end
	return ns.Budget(b) or ns.StrictestBudget()
end

-- what a registration now is: { setup = true } in setup; { run } while its files run (the run: ext.loads, or the
-- first while it is 0, a file without info ran before the one with it); else {} (at run time: in no run)
local function Mark(ext, t)
	if ext.inSetup then
		t.setup = true
	elseif ext.window then
		t.run = math.max(ext.loads, 1)
	end
	return t
end

-- whether a registration is an earlier run's, which one of run replaces
local function Older(t, run)
	return run ~= nil and t.run ~= nil and t.run < run
end
ns.Mark, ns.Older = Mark, Older                    -- (the state tree keeps what an extension subscribes the same way)

function Extension:On(event, fn)
	local h = Mark(self, { ext = self, fn = fn })
	local list = {}                                     -- a new list (the frame may be going through the old one)
	for _, x in ipairs(handlers[event] or {}) do        -- a run before's handlers of event: replaced by this run's
		if not (x.ext == self and Older(x, h.run)) then list[#list + 1] = x end
	end
	list[#list + 1] = h
	handlers[event] = list
	self.gameEvents = self.gameEvents or {}
	self.gameEvents[event] = true
	if self.active then Listen(event) end
end

-- what an extension hears of the bus and of addon messages: replaced run by run as ext:On's handlers (by topic, by
-- prefix), setup's taken back when it goes off; fn is called while it is on
local function Hears(ext, key, h)
	ext.hears = ext.hears or {}
	local keep = {}
	for _, x in ipairs(ext.hears) do
		if x.key == key and Older(x, h.run) then x.off() else keep[#keep + 1] = x end
	end
	h.key = key
	keep[#keep + 1] = h
	ext.hears = keep
end

function Extension:Listen(topic, fn)
	if type(topic) ~= "string" or type(fn) ~= "function" then error("ext:Listen(topic, fn)", 2) end
	local h = Mark(self, {})
	local token = Kit:On(topic, function(t, data)
		if self.active then return fn(t, data) end
	end)
	h.off = function() Kit:Off(token) end
	Hears(self, "bus:" .. topic, h)
	return token
end

function Extension:CommListen(prefix, fn)
	if type(fn) ~= "function" then error("ext:CommListen(prefix, fn)", 2) end
	local h = Mark(self, {})
	local function heard(data, sender, channel)
		if self.active then return fn(data, sender, channel) end
	end
	local ok, err = pcall(Kit.Comm.Listen, prefix, heard)
	if not ok then error(("ext:CommListen: %s"):format((ns.Text(err):gsub("^.-WuxianKit%.Comm%.Listen: ", ""))), 2) end
	h.off = function() ns.CommUnlisten(prefix, heard) end
	Hears(self, "comm:" .. prefix, h)
end

function Extension:Need(event, needed)
	if type(event) ~= "string" then error("ext:Need(event, needed): event is a game event's name", 2) end
	local off = not needed
	if off == ((self.unneeded and self.unneeded[event]) == true) then return end
	self.unneeded = self.unneeded or {}
	self.unneeded[event] = off or nil
	if handlers[event] then Listen(event) end
end

function Extension:Every(seconds, fn)
	local t = Mark(self, { seconds = seconds, fn = fn })
	local timers = {}
	for _, old in ipairs(self.timers) do                -- a run before's timers: stopped, replaced by this run's
		if Older(old, t.run) then
			if old.ticker then old.ticker:Cancel() end
			old.ticker = nil
		else
			timers[#timers + 1] = old
		end
	end
	timers[#timers + 1] = t
	self.timers = timers
	if self.active then Start(self, t) end
end

function Extension:Emit(topic, data)
	return Kit:Emit(self.id .. "." .. topic, data)
end

function Extension:Event(topic, spec)
	if type(topic) ~= "string" or not topic:match("^[a-z][a-z0-9_.]*$") then
		error("ext:Event(topic, spec): topic is lowercase letters, digits, _ and .", 2)
	end
	if #self.id + 1 + #topic > ns.NAME_MAX then
		error(("ext:Event(topic, spec): %s.%s is longer than %d bytes"):format(self.id, topic, ns.NAME_MAX), 2)
	end
	spec = spec or {}
	if not self.emits[topic] then self.emitOrder[#self.emitOrder + 1] = topic end
	self.emits[topic] = { topic = self.id .. "." .. topic, doc = spec.doc or "", data = spec.data,
		forward = type(spec.forward) == "function" and spec.forward or nil, kept = spec.kept and true or nil }
	ns.emitted[self.id .. "." .. topic] = self.emits[topic]
	ns.Changed("event", self)
end

-- ext:Char(): its storage for this character (ext.db.chars[<player GUID>]), made when first asked; the GUID read in
-- plain text once and remembered (in combat it may be secret)
local myGUID
function Extension:Char()
	if not myGUID then
		local g = UnitGUID and Kit:Value(UnitGUID("player"))
		if type(g) == "string" and g ~= "" then myGUID = g end
	end
	self.db = self.db or Storage(self)
	self.db.chars = type(self.db.chars) == "table" and self.db.chars or {}
	local key = myGUID or "?"
	local t = self.db.chars[key]
	if type(t) ~= "table" then
		t = {}
		self.db.chars[key] = t
	end
	return t
end

function Extension:Tell(text)
	if DEFAULT_CHAT_FRAME then DEFAULT_CHAT_FRAME:AddMessage(("|cffd8a85a[%s]|r %s"):format(ns.T(self.title), text)) end
end

function Extension:Status(fn)
	self.status = fn
end

-- the same button again (a hot reload) is replaced in its place: the same opts.id, or with no id the same label as it
-- reads now (a label L"KEY" is a new function at every run: its text tells it, in the language shown)
local function SameButton(b, label, id)
	if id ~= nil then return b.id == id end
	if b.id ~= nil then return false end
	return b.label == label or ns.T(b.label) == ns.T(label)
end

-- (a button without an id is known by its text from one load of the extension's files to the next; one its files
-- made or took already in this frame, as they run, is not taken again: two of the same text in one load are two)
function Extension:Button(label, fn, opts)
	opts = type(opts) == "table" and opts or {}
	self.buttons = self.buttons or {}
	local at = self.window and GetTime() or nil           -- (its files run now)
	for _, b in ipairs(self.buttons) do
		if SameButton(b, label, opts.id) and (opts.id ~= nil or at == nil or b.at ~= at) then
			b.label, b.fn, b.on, b.hint, b.note, b.at = label, fn, opts.on, opts.hint, opts.note, at
			return
		end
	end
	self.buttons[#self.buttons + 1] = { id = opts.id, label = label, fn = fn, on = opts.on, hint = opts.hint,
		note = opts.note, at = at }
end

-- its page drawn again, if the window shows it (a switch of its buttons turned by a command or a panel's own close)
function Extension:Redraw()
	if ns.UI and ns.UI.DrawWindow then ns.UI.DrawWindow() end
end

------------------------------------------------------------------------------------------------------------------------
-- hooks that survive a hot reload: one hooksecurefunc / HookScript per extension, target and method (or script), made
-- the first time and again when what it hooked was replaced; each call goes to the fn registered last (fn nil: to none), with what the hooked function or script
-- is called with, while the extension is on, through ns.Safe. ext.hooks: target -> { ["f:" .. method | "s:" .. script]
-- = { fn } } (weak keys: a target the game lets go takes its slots with it)

-- ext's hook of target under key: the slot it has, its fn replaced (true), while the function hooked is still the one
-- it hooked (now() gives it); else a new slot and the function to hook, kept with what now() gives once the caller
-- has hooked it (a hook the client refused is tried again next time). An old slot of a function since replaced (a hot
-- reload defined it again, or SetScript set the script again) passes nothing on any more
local function Slot(ext, target, key, fn, now)
	ext.hooks = ext.hooks or setmetatable({}, { __mode = "k" })
	local slots = ext.hooks[target]
	local old = slots and slots[key]
	if old then
		if now() == old.hooked then
			old.fn = fn
			return true
		end
		old.fn = nil
	end
	local slot = { fn = fn }
	return false, function(...)
		if slot.fn and ext.active then ns.Safe(slot.fn, ...) end
	end, function()
		slot.hooked = now()
		ext.hooks[target] = ext.hooks[target] or {}
		ext.hooks[target][key] = slot
	end
end

function Extension:Hook(target, method, fn)
	if type(target) == "string" then target, method, fn = _G, target, method end
	if type(target) ~= "table" or type(method) ~= "string" or (fn ~= nil and type(fn) ~= "function") then
		error("ext:Hook(target, method, fn) or ext:Hook(name, fn): target a table, method or name a function's name, "
			.. "fn a function (nil: no longer)", 2)
	end
	if type(target[method]) ~= "function" then error(("ext:Hook: %s is not a function"):format(method), 2) end
	local had, call, keep = Slot(self, target, "f:" .. method, fn, function() return target[method] end)
	if had then return end
	if target == _G then hooksecurefunc(method, call) else hooksecurefunc(target, method, call) end
	keep()
end

function Extension:HookScript(frame, script, fn)
	if type(frame) ~= "table" or type(frame.HookScript) ~= "function" or type(script) ~= "string"
		or (fn ~= nil and type(fn) ~= "function") then
		error("ext:HookScript(frame, script, fn): frame a frame, script a script's name (OnShow), fn a function "
			.. "(nil: no longer)", 2)
	end
	local had, call, keep = Slot(self, frame, "s:" .. script, fn, function() return frame:GetScript(script) end)
	if had then return end
	frame:HookScript(script, call)
	keep()
end

------------------------------------------------------------------------------------------------------------------------
-- options

local KINDS = { boolean = true, text = true, number = true, choice = true, list = true }
ns.OPTION_KINDS = KINDS                   -- (an app's options are of the same kinds: Apps/Decl.lua)
local LIST_MOST, ITEM_MOST = 20, 32

-- s cut to at most n bytes, never inside a character (UTF-8)
local function Clip(s, n)
	if #s <= n then return s end
	s = s:sub(1, n)
	local i = #s
	while i > 1 and s:byte(i) >= 128 and s:byte(i) < 192 do i = i - 1 end   -- the last character's first byte
	local lead = s:byte(i)
	local need = lead >= 240 and 4 or lead >= 224 and 3 or lead >= 192 and 2 or 1
	if #s - i + 1 < need then s = s:sub(1, i - 1) end
	return s
end

-- a list from a text (split at , ， 、) or a table of strings: trimmed, none empty or twice, at most LIST_MOST of at
-- most ITEM_MOST bytes
local function List(v)
	local parts = {}
	if type(v) == "string" then
		v = v:gsub("\239\188\140", ","):gsub("\227\128\129", ",")
		for part in (v .. ","):gmatch("([^,]*),") do parts[#parts + 1] = part end
	elseif type(v) == "table" then
		for _, x in ipairs(v) do
			if type(x) == "string" or type(x) == "number" then parts[#parts + 1] = tostring(x) end
		end
	end
	local out, seen = {}, {}
	for _, part in ipairs(parts) do
		local item = Clip(part:match("^%s*(.-)%s*$"), ITEM_MOST):match("^(.-)%s*$")
		if item ~= "" and not seen[item] and #out < LIST_MOST then
			seen[item] = true
			out[#out + 1] = item
		end
	end
	return out
end

-- value as option o keeps it: a number in its range on its step (no step: as it is), one of its choices, a list (a
-- new table); what does not fit is the default
local function Normalize(o, value)
	local kind = o.kind
	if kind == "text" then return tostring(value == nil and "" or value) end
	if kind == "number" then
		local v = tonumber(value)
		if not ns.Finite(v) then return o.default end
		if o.step then
			local base = o.min or 0
			v = base + math.floor((v - base) / o.step + 0.5) * o.step
		end
		if o.max and v > o.max then v = o.max end
		if o.min and v < o.min then v = o.min end
		return tonumber(("%.10g"):format(v))               -- steps of 0.1 without the float's tail
	end
	if kind == "choice" then
		for _, c in ipairs(o.choices) do
			if c.value == value or (value ~= nil and tostring(c.value) == tostring(value)) then return c.value end
		end
		return o.default
	end
	if kind == "list" then return List(value) end
	return value and true or false
end
ns.OptionValue = Normalize                -- (a local extension's options, as 无限工坊 gives them: Builtins.lua)

local function Same(a, b)
	if type(a) ~= "table" or type(b) ~= "table" then return a == b end
	if #a ~= #b then return false end
	for i = 1, #a do
		if a[i] ~= b[i] then return false end
	end
	return true
end

function Extension:Option(name, spec)
	spec = spec or {}
	local kind = KINDS[spec.kind] and spec.kind or "boolean"
	local o = { name = name, title = spec.title or name, kind = kind, hint = spec.hint, changed = spec.changed,
		widens = (spec.widens == true or type(spec.widens) == "function") and spec.widens or nil }
	if spec.get ~= nil or spec.set ~= nil then              -- kept by the extension itself: both, or neither
		if type(spec.get) ~= "function" or type(spec.set) ~= "function" then
			error(("ext:Option(%s, spec): get and set are functions, given together"):format(ns.Text(name)), 2)
		end
		o.get, o.set = spec.get, spec.set
	end
	if kind == "number" then
		o.min, o.max, o.unit = tonumber(spec.min), tonumber(spec.max), spec.unit
		if o.min and o.max and o.max < o.min then o.min, o.max = o.max, o.min end
		local step = tonumber(spec.step)
		o.step = ns.Finite(step) and step > 0 and step or 1
		o.default = o.min or 0
		o.default = Normalize(o, spec.default)
	elseif kind == "choice" then
		o.choices = {}
		for _, c in ipairs(type(spec.choices) == "table" and spec.choices or {}) do
			if type(c) == "table" then
				local value = c.value
				if value == nil then value = c[1] end
				if value ~= nil then o.choices[#o.choices + 1] = { value = value, label = c.label or c[2] or tostring(value) } end
			end
		end
		o.default = o.choices[1] and o.choices[1].value
		o.default = Normalize(o, spec.default)
	elseif kind == "list" then
		o.default = List(spec.default)
	else
		o.default = spec.default
	end
	if not self.options[name] then self.optionOrder[#self.optionOrder + 1] = name end
	self.options[name] = o
	ns.Changed("option", self)
end

function Extension:Get(name)
	local o = self.options[name]
	local saved
	if o and o.get then                                 -- the extension keeps it
		local ok, v = ns.Try(o.get)
		if ok then saved = v end
	elseif type(self.db) == "table" and type(self.db.options) == "table" then
		saved = self.db.options[name]
	end
	if saved == nil then saved = o and o.default end
	if o and (o.kind == "number" or o.kind == "choice" or o.kind == "list") then return Normalize(o, saved) end
	return saved
end

-- the player set an option in the window or an OptionsPanel (the only ways one changes): kept as its kind keeps it
-- (one with set: handed to the extension, and read back); a change calls its changed and emits kit.option. true and
-- the value kept, or false (no such option)
function ns.SetOption(ext, name, value)
	local o = ext.options[name]
	if not o then return false end
	local before = ext:Get(name)
	if o.kind == "number" and not ns.Finite(tonumber(value)) then value = before end   -- not a number: as it was
	value = Normalize(o, value)
	if o.set then
		ns.Safe(o.set, Copy(value))
		value = ext:Get(name)
	else
		ext.db = ext.db or Storage(ext)
		ext.db.options = type(ext.db.options) == "table" and ext.db.options or {}
		ext.db.options[name] = value
	end
	if not Same(before, value) then
		if o.changed then ns.Safe(o.changed, ext, Copy(value)) end
		ns.EmitCore("kit.option", { extension = ext.id, name = name, value = Copy(value) })
	end
	return true, Copy(value)
end

-- an extension's options as kit.options answers: name -> { title (in the language in force), kind, value, default,
-- choices ({ value, label }), min, max, unit }
function ns.OptionList(ext)
	local out = {}
	for _, name in ipairs(ext.optionOrder) do
		local o = ext.options[name]
		local e = { title = ns.T(o.title), kind = o.kind, value = ext:Get(name), default = Copy(o.default) }
		if o.hint ~= nil then e.hint = ns.T(o.hint) end
		if o.kind == "number" then
			e.min, e.max = o.min, o.max
			if o.unit ~= nil then e.unit = ns.T(o.unit) end
		elseif o.kind == "choice" then
			e.choices = {}
			for i, c in ipairs(o.choices) do e.choices[i] = { value = c.value, label = ns.T(c.label) } end
		end
		out[name] = e
	end
	return out
end

function Extension:Command(word, fn, help)
	if type(word) ~= "string" or not word:match("^%a+$") then error("ext:Command(word, fn, help): word is letters", 2) end
	commands[word:lower()] = { ext = self, fn = fn, help = help }
end

function ns.Commands() return commands end

------------------------------------------------------------------------------------------------------------------------
-- sources: what apps hear (Apps/Run.lua). ext:Source(name, spec) registers the hear entries <name>:<what>. A name is the
-- whole kit's: another extension's of the same name is an error. The same extension's again (a hot reload) replaces it:
-- a new source object, the old one keeps its spec, so a token the old on gave goes to the old off (the apps subscribe
-- again when told). ext:Source(name, nil) takes it back (source.gone). spec:
--   title, doc         doc: what <name>:<what> hears and what an item is (kit.app.declare's doc and the manifest show it)
--   values             the known values of what (a list, or a function that gives one), for the docs
--   kinds              optional: the names <name>:<what> takes besides values, under the value that covers each
--                      (value -> list of names, or a function that gives that), for the manifest: 无限工坊 checks a hear
--                      entry and finds what covers it there (game: topic -> its kinds, combat -> combat.start ...)
--   check(what, kept)  nil when <name>:<what> is an entry it takes, else why not (in the agent's words). kept: the
--                      entry is of a remembered declaration or an addon's, read at load: what it names may come later
--                      (the source state: a branch whose extension has not loaded), so only what can never be an
--                      entry is refused then
--   bytes              optional: the most bytes of what in an entry (the default: ns.NAME_MAX, 64; at most
--                      ns.HEAR_MAX, 120: a state path's length, the source state's)
--   covers(a, b)       whether <name>:a hears all that <name>:b does (chat:* covers chat:guild): an app hears b once
--   on(self, what, fn) -> token   subscribes: fn(item) for each item heard, a new table each time (an app writes its
--                      fields on it); off(self, token) unsubscribes; self is the extension
-- (What the player is like now is not on items: an app sees the facet me, below.)
-- An extension that is off keeps its sources registered: an app that hears one cannot start (Apps/Run.lua's Reconcile
-- says why), and one that runs stops (why "extension").
-- addon, control and player are the apps' own sources (an item's source) and cannot be registered.
-- ns.sources: name -> { name, ext, spec }; ns.sourceOrder: the names as registered; ns.SourceList(ext) and
-- ns.SourceValues(source) for the manifest and the docs.
-- Told to the apps (ns.OnChange): "source", source when one is registered (ns.sources[source.name] == source),
-- registered again (a new object in its place) or taken back (source.gone, ns.sources[source.name] == nil); "facet",
-- facet the same for facets, below (registered again: the same object); "extension", ext when the extension that owns
-- them goes on or off (ext.active; its names are ext.sourceOrder and ext.facetOrder), then the bus's kit.extension.

local sources, sourceOrder = {}, {}
ns.sources, ns.sourceOrder = sources, sourceOrder
local RESERVED = { addon = true, control = true, player = true }
local SOURCE_MAX = 24
ns.HEAR_MAX = 120                                 -- the most bytes of what a source may take in an entry (spec.bytes)

local function Drop(list, name)
	for i, n in ipairs(list) do
		if n == name then return table.remove(list, i) end
	end
end

function Extension:Source(name, spec)
	if type(name) ~= "string" or #name > SOURCE_MAX or not name:match("^[a-z][a-z0-9_]*$") then
		error(("%s: a source's name is lowercase letters, digits and _, at most %d bytes"):format(self.id, SOURCE_MAX), 2)
	end
	if RESERVED[name] then error(("%s: the source name %s is the apps' own"):format(self.id, name), 2) end
	local old = sources[name]
	if old and old.ext ~= self then
		error(("%s: the source %s is extension %s's"):format(self.id, name, old.ext.id), 2)
	end
	if spec == nil then                                 -- taken back: the apps that hear it unsubscribe when told
		if not old then return end
		old.gone, sources[name] = true, nil
		Drop(sourceOrder, name)
		Drop(self.sourceOrder, name)
		ns.Changed("source", old)
		return
	end
	if type(spec) ~= "table" or type(spec.on) ~= "function" or type(spec.off) ~= "function" then
		error(("%s: source %s's spec has on(self, what, fn) and off(self, token)"):format(self.id, name), 2)
	end
	for _, k in ipairs({ "check", "covers" }) do
		if spec[k] ~= nil and type(spec[k]) ~= "function" then
			error(("%s: source %s's %s is a function"):format(self.id, name, k), 2)
		end
	end
	if spec.bytes ~= nil and not (ns.Finite(spec.bytes) and spec.bytes >= 1 and spec.bytes <= ns.HEAR_MAX) then
		error(("%s: source %s's bytes is a number from 1 to %d"):format(self.id, name, ns.HEAR_MAX), 2)
	end
	local source = { name = name, ext = self, spec = spec }
	if not old then
		sourceOrder[#sourceOrder + 1] = name
		self.sourceOrder[#self.sourceOrder + 1] = name
	end
	sources[name] = source
	ns.Changed("source", source)
	return source
end

-- a source's known values of what: a list of strings, or nil
function ns.SourceValues(source)
	local v = source.spec.values
	if type(v) == "function" then
		local ok, got = pcall(v)
		v = ok and got or nil
	end
	if type(v) ~= "table" then return nil end
	local out = {}
	for _, x in ipairs(v) do out[#out + 1] = ns.Text(x) end
	return #out > 0 and out or nil
end

-- a source's kinds: value -> its names (strings, sorted), each value one of its values; or nil
function ns.SourceKinds(source)
	local v = source.spec.kinds
	if type(v) == "function" then
		local ok, got = pcall(v)
		v = ok and got or nil
	end
	if type(v) ~= "table" then return nil end
	local known = {}
	for _, x in ipairs(ns.SourceValues(source) or {}) do known[x] = true end
	local out, any = {}, false
	for value, names in pairs(v) do
		if type(value) == "string" and known[value] and type(names) == "table" then
			local list = {}
			for _, n in ipairs(names) do
				if type(n) == "string" and n ~= "" then list[#list + 1] = n end
			end
			if #list > 0 then
				table.sort(list)
				out[value], any = list, true
			end
		end
	end
	return any and out or nil
end

-- an extension's sources as the manifest lists them: [{ name, title, doc, values?, kinds? }]
function ns.SourceList(ext)
	local out = {}
	for _, name in ipairs(ext.sourceOrder) do
		local s = sources[name]
		if s and s.ext == ext then
			out[#out + 1] = { name = name, title = ns.T(s.spec.title) or name, doc = ns.Text(ns.T(s.spec.doc) or ""),
				values = ns.SourceValues(s), kinds = ns.SourceKinds(s) }
		end
	end
	return out
end

------------------------------------------------------------------------------------------------------------------------
-- facets: what apps see (Apps/Run.lua), as sources are what they hear. ext:Facet(name, spec) registers a state an app
-- declares in see = { name, ... }: each wake of the app carries state[name] = what read gives at that wake, and
-- kit.app.state reads them at once. A name is the whole kit's, as a source's (a source and a facet may share one: route):
-- another extension's of the same name is an error. The same extension's again (a hot reload) puts the new spec on the
-- same facet: those looking at it still do, each counted once; when it is looked at, the old spec's off is called (it
-- pairs the old on), then the new one's on. ext:Facet(name, nil) takes it back (its off when looked at, facet.gone).
-- spec:
--   title, doc         doc: what the state is (kit.app.declare's doc and the manifest show it)
--   fields             optional: field -> type text ({ level = "number", zone = "string?" }), for the docs
--   read(self) -> table|nil   the state now, a small table (nil: none now); one that comes to more than FACET_MAX bytes
--                      as a wake carries it is cut (texts shorten, lists lose their last entries, nested tables go) and
--                      says cut = true
--   on(self), off(self)   optional: the first app that runs and sees it started (turn on what it takes to know it: a
--                      probe, a game event), the last one stopped; off too when its extension goes off, and on again when
--                      it comes back on while one still sees it
-- An extension that is off keeps its facets registered: an app that sees one of them cannot start, and one that runs stops
-- (Apps/Run.lua's Reconcile); read is not called while it is off.
-- ns.facets: name -> { name, ext, spec, watchers = { [who] = true }, n, live (spec.on was called) }; ns.facetOrder: the names as
-- registered; ns.FacetList(ext) for the manifest; ns.FacetWatch(facet, who, on): who (an app) starts or stops looking;
-- ns.FacetRead(facet): the state as a wake carries it.

local facets, facetOrder = {}, {}
ns.facets, ns.facetOrder = facets, facetOrder
local FACET_MAX, FACET_TEXT, FACET_DEPTH = 600, 200, 4

-- on or off as whether anyone looks and the extension is on (one taken back: off)
local function Live(facet)
	local want = facet.n > 0 and facet.ext.active == true and not facet.gone
	if want == (facet.live == true) then return end
	facet.live = want or nil
	local fn = facet.spec[want and "on" or "off"]
	if fn then ns.Safe(fn, facet.ext) end
end

function Extension:Facet(name, spec)
	if type(name) ~= "string" or #name > SOURCE_MAX or not name:match("^[a-z][a-z0-9_]*$") then
		error(("%s: a facet's name is lowercase letters, digits and _, at most %d bytes"):format(self.id, SOURCE_MAX), 2)
	end
	local facet = facets[name]
	if facet and facet.ext ~= self then
		error(("%s: the facet %s is extension %s's"):format(self.id, name, facet.ext.id), 2)
	end
	if spec == nil then                                 -- taken back
		if not facet then return end
		facet.gone, facets[name] = true, nil
		Live(facet)
		Drop(facetOrder, name)
		Drop(self.facetOrder, name)
		ns.Changed("facet", facet)
		return
	end
	if type(spec) ~= "table" or type(spec.read) ~= "function" then
		error(("%s: facet %s's spec has read(self)"):format(self.id, name), 2)
	end
	for _, k in ipairs({ "on", "off" }) do
		if spec[k] ~= nil and type(spec[k]) ~= "function" then
			error(("%s: facet %s's %s is a function"):format(self.id, name, k), 2)
		end
	end
	if spec.fields ~= nil and type(spec.fields) ~= "table" then
		error(("%s: facet %s's fields is a table (field -> type text)"):format(self.id, name), 2)
	end
	if facet then
		if facet.live then                              -- looked at: the old spec's off, then (Live) the new one's on
			facet.live = nil
			if facet.spec.off then ns.Safe(facet.spec.off, self) end
		end
		facet.spec = spec
	else
		facet = { name = name, ext = self, spec = spec, watchers = {}, n = 0 }
		facets[name] = facet
		facetOrder[#facetOrder + 1] = name
		self.facetOrder[#self.facetOrder + 1] = name
	end
	Live(facet)
	ns.Changed("facet", facet)
	return facet
end

function ns.FacetWatch(facet, who, on)
	if on and not facet.watchers[who] then
		facet.watchers[who], facet.n = true, facet.n + 1
	elseif not on and facet.watchers[who] then
		facet.watchers[who], facet.n = nil, facet.n - 1
	end
	Live(facet)
end

-- an extension went on or off: its facets that apps look at with it (Enable, Disable)
function ns.FacetsLive(ext)
	for _, name in ipairs(ext.facetOrder) do
		local facet = facets[name]
		if facet and facet.ext == ext then Live(facet) end
	end
end

-- a copy of v as a wake may carry it: texts at most `text` bytes, no deeper than FACET_DEPTH, no secret values
local function Plain(v, text, depth)
	v = Kit:Value(v)
	local t = type(v)
	if t == "string" then return ns.Cut(v, text) end
	if t == "number" then return ns.Finite(v) and v or nil end
	if t == "boolean" then return v end
	if t ~= "table" or depth > FACET_DEPTH then return nil end
	local out = {}
	for k, x in pairs(v) do
		if type(k) == "string" or (type(k) == "number" and ns.Finite(k)) then out[k] = Plain(x, text, depth + 1) end
	end
	return out
end

local function Size(v)
	local ok, text = pcall(ns.Comm.Serialize, v)
	return ok and #text or math.huge
end

-- the longest list in t, at any depth (nil when none has an entry), and its length
local function Longest(t, best, n)
	if #t > n then best, n = t, #t end
	for _, x in pairs(t) do
		if type(x) == "table" then best, n = Longest(x, best, n) end
	end
	return best, n
end

-- v cut to FACET_MAX: texts shorten to FACET_TEXT bytes, then lists lose their last entries, then texts shorten more,
-- then nested tables go; cut = true says so
local function Fit(v)
	local out = Plain(v, FACET_MAX, 1)
	if Size(out) <= FACET_MAX then return out end
	local room = FACET_MAX - 12                         -- (for cut = true)
	out = Plain(out, FACET_TEXT, 1)
	while Size(out) > room do
		local list, n = Longest(out, nil, 0)
		if not list then break end
		list[n] = nil
	end
	if Size(out) > room then out = Plain(out, 40, 1) end
	if Size(out) > room then                            -- its top level's plain values alone
		local flat = {}
		for k, x in pairs(out) do
			if type(x) ~= "table" then flat[k] = x end
		end
		out = flat
	end
	if Size(out) > room then out = {} end
	out.cut = true
	return out
end

function ns.FacetRead(facet)
	if not (facet and facet.ext.active) then return nil end
	local ok, v = ns.Try(facet.spec.read, facet.ext)
	if not ok then return nil end
	if type(v) ~= "table" then return nil end
	return Fit(v)
end

-- an extension's facets as the manifest lists them: [{ name, title, doc, fields? }]
function ns.FacetList(ext)
	local out = {}
	for _, name in ipairs(ext.facetOrder) do
		local f = facets[name]
		if f and f.ext == ext then
			local fields
			if type(f.spec.fields) == "table" then
				fields = {}
				for k, v in pairs(f.spec.fields) do
					if type(k) == "string" then fields[k] = ns.Text(v) end
				end
			end
			out[#out + 1] = { name = name, title = ns.T(f.spec.title) or name, doc = ns.Text(ns.T(f.spec.doc) or ""),
				fields = fields }
		end
	end
	return out
end

------------------------------------------------------------------------------------------------------------------------
-- the extensions another addon brings: each addon whose .toc says ## X-WuxianKit-Extension: <id>, loaded or not; needs
-- and unmet: what its ## X-Wuxian-Requires asks for and what of it is not met (WuxianKit:Needs). One with unmet is
-- outdated: the kit does not load it (at login, or turned on); one that loads by itself (no LoadOnDemand) it cannot stop,
-- and only reports (its row's gate; it stays on). built and old: the WuxianKit it was made for and whether that is below the kit's floor (ns.Built);
-- one that is old is too old, not loaded either (outdated wins when both)

function ns.Installed()
	local out = {}
	for i = 1, C_AddOns.GetNumAddOns() do
		local name, title, notes, loadable, reason = C_AddOns.GetAddOnInfo(i)
		local id = name and C_AddOns.GetAddOnMetadata(name, "X-WuxianKit-Extension")
		if id and id ~= "" and name ~= addonName then
			local ok, state = pcall(C_AddOns.GetAddOnEnableState, name, UnitGUID and UnitGUID("player") or nil)  -- the GUID
			local needs, unmet = Kit:Needs(name)
			local built, old = ns.Built(name, needs)
			out[id] = { id = id, addon = name, title = title, notes = notes, loadable = loadable, reason = reason,
				version = C_AddOns.GetAddOnMetadata(name, "Version"), loaded = C_AddOns.IsAddOnLoaded(name) and true or false,
				enabled = not ok or (tonumber(state) or 0) > 0, needs = needs, unmet = unmet, built = built, old = old }
		end
	end
	return out
end

-- the extensions 无限工坊 gives that are not in this addon, each with the addon it comes in: they count as built in
-- (official) where the extensions are grouped, as 无限工坊's App groups them (its KIT_EXTENSIONS), and only from
-- that addon
ns.OFFICIAL = { guides = "WuxianKit_Guides" }

-- an addon's author as its .toc says (## Author), or nil
local function Author(addon)
	if type(addon) ~= "string" or addon == "" then return nil end
	local ok, author = pcall(C_AddOns.GetAddOnMetadata, addon, "Author")
	if ok and type(author) == "string" and author ~= "" then return author end
end

-- an outdated extension's unmet requirements in the player's words ("需要扩展框架 0.10.0") and in the agent's ("needs
-- WuxianKit 0.10.0 (has 0.7.0)"), each joined
function ns.UnmetText(unmet)
	local out = {}
	for _, u in ipairs(unmet or {}) do
		out[#out + 1] = u.name:lower() == "wuxiankit" and L.NEEDS_KIT:format(u.needs)
			or L.NEEDS_ADDON:format(u.name, u.needs)
	end
	return table.concat(out, L.SEP)
end

function ns.UnmetReason(unmet)
	local out = {}
	for _, u in ipairs(unmet or {}) do out[#out + 1] = ("needs %s %s (has %s)"):format(u.name, u.needs, u.has) end
	return table.concat(out, ", ")
end

-- an addon extension's row: toc (its .toc's Version, as the client read it at start), needs and unmet; built when the
-- kit has a floor, and floor when it is below it; gate "outdated" (unmet) or "too_old" (below the floor; outdated wins
-- when both), the one place to look. Only a row that would be "off" and is not loaded takes the gate as its state: one
-- that is loaded (it loaded by itself, or before) runs and keeps on / off, and disabled / missing stay as they are
local function Gate(row, addon, loaded)
	local ok, toc = pcall(C_AddOns.GetAddOnMetadata, addon, "Version")
	row.toc = ok and toc or nil
	row.needs, row.unmet = Kit:Needs(addon)
	local old
	row.built, old = ns.Built(addon, row.needs)
	if old then row.floor = Kit.FLOOR end
	row.gate = row.unmet and "outdated" or old and "too_old" or nil
	if row.gate and row.state == "off" and not loaded then row.state = row.gate end
	-- the lab modules its .toc names (## X-Wuxian-Lab) and those of them not there now: it loads all the same (Lab.lua)
	if ns.Lab then row.lab, row.lab_unmet = ns.Lab.Needs(addon) end
	return row
end

-- every extension as the window and kit.extensions show it: the core first, then as they were defined, then the
-- installed ones not loaded; state on / off / disabled (in the game's addon list) / missing (cannot load: reason) /
-- outdated (its X-Wuxian-Requires is not met: unmet) / too_old (made for a WuxianKit below the floor), these two only
-- when it is not loaded; official: 无限工坊's own (in this addon: builtin, or one of ns.OFFICIAL from its addon); author:
-- its addon's. An addon's row has toc, and needs, unmet, built, floor and gate when it has them (a defined extension's
-- files have run: it is loaded, gate or not), and lab and lab_unmet when its .toc names lab modules (Lab.lua)
function ns.ExtensionList()
	local out, seen = {}, {}
	local installed = ns.Installed()
	for _, id in ipairs(order) do
		local ext = extensions[id]
		local addon = ext.addon or (installed[id] or {}).addon
		local row = { id = id, title = ns.T(ext.title), version = ext.version, addon = addon,
			builtin = ext.builtin or nil,
			official = (ext.builtin or (addon ~= nil and ns.OFFICIAL[id] == addon)) and true or nil,
			author = not ext.builtin and Author(addon) or nil, core = id == "kit" or nil,
			state = ext.active and "on" or "off", capabilities = #ext.capOrder }
		if addon and not ext.builtin then Gate(row, addon, true) end
		out[#out + 1] = row
		seen[id] = true
	end
	local rest = {}
	for id, e in pairs(installed) do
		if not seen[id] then
			local state = not e.enabled and "disabled" or ((e.loadable or e.reason == "DEMAND_LOADED") and "off") or "missing"
			rest[#rest + 1] = Gate({ id = id, title = e.title, version = e.version, addon = e.addon, state = state,
				official = ns.OFFICIAL[id] == e.addon or nil, author = Author(e.addon),
				reason = state == "missing" and e.reason or nil, capabilities = 0 }, e.addon, e.loaded)
		end
	end
	table.sort(rest, function(a, b) return a.id < b.id end)
	for _, e in ipairs(rest) do out[#out + 1] = e end
	return out
end

-- turns extension `id` on or off and remembers it; another addon's that is not loaded is loaded (it goes on once its
-- files have run), unless it is outdated or too old. true, or false + why not (refused: nothing remembered)
function ns.Switch(id, on)
	if id == "kit" then return false, "WuxianKit's core stays on" end
	if ns.FIXED[id] then return false, ("%s stays on"):format(id) end
	local ext = extensions[id]
	local e
	if on and not ext then
		e = ns.Installed()[id]
		if not e then return false, "not installed" end
		if e.unmet then return false, ns.UnmetReason(e.unmet) end    -- (not loaded: the window and kit.extensions say why)
		if e.old then return false, ns.TooOldReason(id, e.built) end
	end
	local db = ns.db
	if db then
		db.off = type(db.off) == "table" and db.off or {}
		db.off[id] = (not on) and true or nil
	end
	if not on then
		if ext and ext.active then
			ns.Disable(ext)
			ns.Say(L.EXT_OFF:format(ns.T(ext.title)))
		end
		return true
	end
	if ext then
		if not ext.active then
			ns.Enable(ext)
			ns.Say(L.EXT_ON:format(ns.T(ext.title)))
		end
		return true
	end
	local loaded, reason = C_AddOns.LoadAddOn(e.addon)
	if not loaded then
		ns.Say(L.EXT_LOAD_FAILED:format(e.title or id, ns.ReasonText(reason)))
		return false, reason
	end
	ext = extensions[id]                                -- its files have run by now: on at once
	if ext and not ext.active then ns.Enable(ext) end
	ns.Say(L.EXT_ON:format(e.title or id))
	return true
end

ns.When("load", function()
	started = true
	for _, id in ipairs(order) do                       -- (one that fails leaves the others on)
		if ns.IsOn(id) then ns.Safe(ns.Enable, extensions[id]) end
	end
end)

ns.When("login", function()
	for id, e in pairs(ns.Installed()) do
		if not e.loaded and e.enabled and ns.IsOn(id) and not e.unmet and not e.old then C_AddOns.LoadAddOn(e.addon) end
	end
end)
