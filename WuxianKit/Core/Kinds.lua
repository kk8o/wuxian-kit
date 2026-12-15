-- What an extension can do: capabilities of five kinds, and a pattern built on them.
--   ext:See(name, spec)    Read (读取) reads the game: run(self, args) answers at once
--   ext:Keep(name, spec)   Store (存储) keeps data on this computer: run(self, args) answers at once
--   ext:Point(name, spec)  Guide (指引) points at something for the player to do (a highlight, a waypoint): run,
--                          changes nothing
--   ext:Say(name, spec)    Send (发送) sends a message: a proposal; apply(self, args); held while chat is locked down
--   ext:Do(name, spec)     Change (更改) changes the game: a proposal; apply(self, args); snapshot(self, args) taken
--                          before it makes it undoable (restore(self, snapshot), or apply of the snapshot); held in combat
-- A preview shows what it would do: everything of it that comes from the args goes through WuxianKit:Escape.
-- A spec: title (the player's words), doc (the agent's), args ({ name = spec }, Schema.lua), and for a proposal scope (a
-- name of the extension's scopes, or function(self, args)), check(self, args) -> why it cannot be (refused at once),
-- preview(self, args) -> a line or lines, ready(self, args) -> why it cannot run now (Run stays off), combat = true for
-- a Do that may run in combat, settled(self, args, result) -> true once the game shows what apply asked for (the
-- client does some things a moment later: a macro, a talent loadout, gear; asked every 0.1 s for settleTime, 5 s, or
-- the step fails), failed(self, args, result) -> why (a text, or true) once the game said it will not show it (asked
-- before settled each time: the step fails at once, what ran put back as for any failure), reload = true for a change that takes effect after a reload, notes = false for a Do whose preview
-- needs no word from the core (it cannot be undone, a reload), links = true for a preview whose lines hold
-- {kind:id:name} tokens (the window shows the client's links for them, see Proposals.lua), foreign(self, args) -> why it
-- cannot be in a proposal from another player or a profile someone shared (remote:, import:). run(self, args, opts) gets
-- the call's options too (source, title, ttl, after).
--   ext:Setting(name, spec)  a value the game keeps: <name>.get (See) and <name>.set (Do) from get / set
-- What happens in the game is heard through apps (Core/Apps), from the sources extensions register (ext:Source,
-- Extension.lua). WuxianKit:Call(id, args, opts) does one; WuxianKit:Propose(steps, opts) bundles Say / Do steps into one
-- proposal; the manifest (below) is what the agent may use.
local _, ns = ...
local Kit, L, Schema, Extension = ns.Kit, ns.L, ns.Schema, ns.Extension

local function ChatLocked()
	if C_ChatInfo and C_ChatInfo.InChatMessagingLockdown and C_ChatInfo.InChatMessagingLockdown() then return L.LOCKDOWN end
end

-- what a kind brings by itself: a proposal, waiting for the end of combat, a reason it cannot run now
local KINDS = {
	see = {}, keep = {}, point = {},
	say = { proposed = true, ready = ChatLocked },
	["do"] = { proposed = true, peace = true },
}
ns.KINDS = KINDS

local function Declare(ext, kind, name, spec)
	if type(name) ~= "string" or not name:match("^[a-z][a-z0-9_.]*$") then
		error(("%s: a capability's name is lowercase letters, digits, _ and ."):format(ext.id), 3)
	end
	if type(spec) ~= "table" then error(("%s.%s: its spec is a table"):format(ext.id, name), 3) end
	local id = ext.id .. "." .. name
	if #id > ns.NAME_MAX then error(("%s: a capability's id is at most %d bytes"):format(id, ns.NAME_MAX), 3) end
	local args, argText = Schema.Parse(spec.args)
	local cap = { id = id, ext = ext, name = name, kind = kind, title = spec.title or name, doc = spec.doc or "",
		args = args, argText = argText, spec = spec }
	if KINDS[kind].proposed then
		if type(spec.apply) ~= "function" then error(("%s: a %s capability has apply(self, args)"):format(id, kind), 3) end
		cap.undoable = kind == "do" and type(spec.snapshot) == "function" or nil
	elseif type(spec.run) ~= "function" then
		error(("%s: a %s capability has run(self, args)"):format(id, kind), 3)
	else
		cap.proposes = spec.proposes and true or nil     -- runs at once and answers with a proposal (tune.profile.apply)
	end
	if not ext.caps[name] then ext.capOrder[#ext.capOrder + 1] = name end
	ext.caps[name] = cap
	if ext.active then
		ns.caps[id] = cap
		ns.Changed("capability", cap)
	end
	return cap
end

function Extension:See(name, spec) return Declare(self, "see", name, spec) end
function Extension:Keep(name, spec) return Declare(self, "keep", name, spec) end
function Extension:Point(name, spec) return Declare(self, "point", name, spec) end
function Extension:Say(name, spec) return Declare(self, "say", name, spec) end
function Extension:Do(name, spec) return Declare(self, "do", name, spec) end

-- the scope a step falls under: the extension's scope its spec names, else the capability's own id. A scope function
-- of the core's own (the extension kit) may answer a second value, the extension whose scope it is: a step the core
-- proposes for an extension (a machine's state that asks, kit.sm.confirm) falls under that extension's category
function ns.ScopeOf(cap, args)
	local s, owner = cap.spec.scope, nil
	if type(s) == "function" then
		local ok, v, whose = pcall(s, cap.ext, args)
		s = ok and v or nil
		if ok and cap.ext.id == "kit" and getmetatable(whose) == ns.Extension then owner = whose end
	end
	if type(s) == "string" and s ~= "" then return (owner or cap.ext).id .. "." .. s end
	return cap.id
end

------------------------------------------------------------------------------------------------------------------------
-- Setting(name, spec): a value the game keeps, named by `key` (the args that name one: { name = "string" }) and set to
-- `value` (a spec, "any" by default; an optional one, "string?": no value removes it). From get(self, key) and
-- set(self, key, value) the core makes
--   <name>.get  (See)  { value, ...info(self, key) }
--   <name>.set  (Do)   the preview "label: old → new" (and explain(self, key, value) under it), the old value as the
--                      snapshot, the value read back after set (a value the game did not keep fails the step), undo = the old one
-- More of the spec: title / titleGet, doc (what the setting is: both docs have it), change (what only changing it
-- involves, for .set's doc: what no value does, limits, that the game shows it later), scope, check(self, key, reading) -> why it cannot be
-- changed (or read, when reading), validate(self, key, value) -> why it cannot take that value, foreign(self, key,
-- value) -> why another player's proposal or a shared profile cannot set that value, normalize(self, value,
-- key) -> the value as the game keeps it, label(self, key), format(self, value, key) -> how a value reads (none reads as
-- such), info(self, key) -> more fields for .get, same(a, b) -> whether two match; settle = true when the game shows a
-- change a moment later (read back until it does, settleTime; failed(self, key, value) -> why, once the game said it
-- will not: the step fails at once); keep(self, key) -> what else undo needs, and
-- restore(self, key, value, kept) puts it all back (else set does); reload = true (or reload(self, key) -> true) when it
-- takes effect after a reload. A value it already has previews as unchanged and its step leaves the game alone, unless
-- always = true (talents: loading the loadout in use again drops its unsaved edits). A step's result is {value}, or
-- {none = true} when the setting is left without one.

local function Same(a, b)
	local x, y = tonumber(a), tonumber(b)
	if x and y then return math.abs(x - y) < 1e-6 end
	return a == b
end

function Extension:Setting(name, spec)
	local keys = {}
	for k in pairs(spec.key or {}) do keys[#keys + 1] = k end
	table.sort(keys)
	local function Key(a)
		local k = {}
		for _, n in ipairs(keys) do k[n] = a[n] end
		return k
	end
	local function Value(self, v, k)
		if spec.normalize then return spec.normalize(self, v, k) end
		return v
	end
	local function Shown(self, v, k)                      -- (a spec's format escapes what it shows of v itself)
		if v == nil then return L.NONE end
		if spec.format then return spec.format(self, v, k) end
		return ns.Escape(v)
	end
	local function Result(v) return { value = v, none = v == nil or nil } end
	local function Matches(a, b) return (spec.same or Same)(a, b) end
	local function Label(self, k)                         -- (so does a spec's label)
		if spec.label then return spec.label(self, k) end
		local parts = {}
		for _, n in ipairs(keys) do parts[#parts + 1] = ns.Escape(k[n]) end
		if #parts == 0 then return ns.T(spec.title) or name end    -- one value, no key: its title names it
		return table.concat(parts, " ")
	end
	local getArgs, setArgs = {}, { value = spec.value or "any" }
	for k, v in pairs(spec.key or {}) do getArgs[k], setArgs[k] = v, v end
	self:See(name .. ".get", { title = spec.titleGet or spec.title, args = getArgs,
		doc = ("reads %s: answers {value}%s ({none = true} when it has no value)"):format(spec.doc or name,
			spec.info and " and more fields about it" or ""),
		run = function(self, a)
			local why = spec.check and spec.check(self, a, true)
			if why then error(("%s.%s.get: %s"):format(self.id, name, why), 0) end
			local out = spec.info and spec.info(self, a) or {}
			out.value = spec.get(self, a)
			if out.value == nil then out.none = true end      -- else an empty answer reads as a list to the agent
			return out
		end })
	local function Kept(self, k, v)                       -- the game has v now, or an error that says what it has
		local now = spec.get(self, k)
		if not Matches(now, v) then error(("the game kept %s at %s"):format(Label(self, k), Shown(self, now, k)), 0) end
		return now
	end
	local reload = spec.reload
	if type(reload) == "function" then reload = function(self, a) return spec.reload(self, Key(a)) end end
	return self:Do(name .. ".set", { title = spec.title, args = setArgs, reload = reload, settleTime = spec.settleTime,
		scope = spec.scope and function(self, a)
			if type(spec.scope) == "function" then return spec.scope(self, Key(a)) end
			return spec.scope
		end,
		doc = ("proposes to change %s%s; the old value is kept, so the change can be undone"):format(spec.doc or name,
			spec.change and ("; " .. spec.change) or ""),
		check = function(self, a)
			local k = Key(a)
			local why = spec.check and spec.check(self, k)
			if why then return why end
			return spec.validate and spec.validate(self, k, Value(self, a.value, k))
		end,
		foreign = spec.foreign and function(self, a)
			local k = Key(a)
			return spec.foreign(self, k, Value(self, a.value, k))
		end or nil,
		preview = function(self, a)
			local k = Key(a)
			local v = Value(self, a.value, k)
			local now = spec.get(self, k)
			local lines = { not spec.always and Matches(now, v) and L.UNCHANGED:format(Label(self, k), Shown(self, v, k))
				or L.CHANGE:format(Label(self, k), Shown(self, now, k), Shown(self, v, k)) }
			local more = spec.explain and spec.explain(self, k, v)
			for line in (more and ns.Text(more) .. "\n" or ""):gmatch("([^\r\n]*)\r?\n") do   -- a line each, escaped
				if line ~= "" then lines[#lines + 1] = "|cff9c9ea6" .. ns.Escape(line) .. "|r" end
			end
			return lines
		end,
		snapshot = function(self, a)                          -- the key's args, value = the old one, kept = keep's
			local snap = Key(a)
			snap.value = spec.get(self, snap)
			if spec.keep then snap.kept = spec.keep(self, Key(a)) end
			return snap
		end,
		apply = function(self, a)
			local k = Key(a)
			local v = Value(self, a.value, k)
			if not spec.always and Matches(spec.get(self, k), v) then   -- (a profile's step that agrees)
				local out = Result(v)
				out.unchanged = true
				return out
			end
			spec.set(self, k, v)
			if spec.settle then return Result(v) end         -- read back once it shows (settled)
			return Result(Kept(self, k, v))
		end,
		settled = spec.settle and function(self, a)
			local k = Key(a)
			local v = Value(self, a.value, k)
			local now = spec.get(self, k)
			if Matches(now, v) then return true end
			return false, ("the game shows %s at %s"):format(Label(self, k), Shown(self, now, k))
		end or nil,
		failed = spec.settle and spec.failed and function(self, a)
			local k = Key(a)
			return spec.failed(self, k, Value(self, a.value, k))
		end or nil,
		restore = function(self, snap)
			local k = Key(snap)
			if spec.restore then spec.restore(self, k, snap.value, snap.kept) else spec.set(self, k, snap.value) end
			if not spec.settle then Kept(self, k, snap.value) end
		end })
end

------------------------------------------------------------------------------------------------------------------------
-- calls

-- does capability `id`: a See / Keep / Point answers at once, a Say / Do answers with its proposal (Proposals.lua).
-- opts: { source = "agent" | "addon:<name>" | "rule:<name>" | "remote:<player>", title, ttl = seconds it waits for the
-- player (10..600, 300), after = the time() before which it may not run }
function Kit:Call(id, args, opts)
	local cap = ns.caps[id]
	if not cap then
		error(ns.Lab and ns.Lab.OffError(id) or ("no capability %s (WuxianKit:Capabilities() lists them; its extension "
			.. "may be off)"):format(ns.Text(id)), 2)
	end
	local a = Schema.Check(cap, args)
	if KINDS[cap.kind].proposed then return ns.Propose({ { cap = cap, args = a } }, opts) end
	return cap.spec.run(cap.ext, a, type(opts) == "table" and opts or {})
end

-- why a Say / Do step would be refused if it were proposed now (its args, then its capability's check), or nil: a dry
-- run, nothing is proposed
function Kit:Check(id, args)
	local cap = ns.caps[id]
	if not cap then
		return ns.Lab and ns.Lab.OffError(id) or ("no capability %s (its extension may be off)"):format(ns.Text(id))
	end
	local ok, a = pcall(Schema.Check, cap, args)
	if not ok then return ns.Text(a) end
	if type(cap.spec.check) ~= "function" then return nil end
	local fine, why = pcall(cap.spec.check, cap.ext, a)
	if not fine or why then return ns.Text(why) end
end

-- one proposal of several Say / Do steps, each { "<capability>", args } (or { cap = ..., args = ... }), confirmed once
function Kit:Propose(steps, opts)
	if type(steps) ~= "table" or #steps == 0 then error("WuxianKit:Propose(steps, opts): steps is a list of { id, args }", 2) end
	local list = {}
	for i, s in ipairs(steps) do
		if type(s) ~= "table" then error(("step %d is { id, args }"):format(i), 2) end
		local id, args = s[1] or s.cap, s[2] or s.args
		local cap = ns.caps[id]
		if not cap then error(("step %d: no capability %s"):format(i, ns.Text(id)), 2) end
		if not KINDS[cap.kind].proposed then
			error(("step %d: %s is a %s capability; a proposal holds Say and Do ones"):format(i, id, cap.kind), 2)
		end
		list[i] = { cap = cap, args = Schema.Check(cap, args) }
	end
	return ns.Propose(list, opts)
end

local function About(c)
	local args = {}
	for k, s in pairs(c.args) do args[k] = s.text end
	return { id = c.id, kind = c.kind, title = ns.T(c.title), doc = c.doc, args = args, undoable = c.undoable,
		proposes = c.proposes }
end

-- every live capability: { id, kind, title, doc, args = { name = spec text }, undoable, proposes }, extension by extension
function Kit:Capabilities()
	local out = {}
	for _, eid in ipairs(ns.order) do
		local ext = ns.extensions[eid]
		if ext.active then
			for _, name in ipairs(ext.capOrder) do out[#out + 1] = About(ext.caps[name]) end
		end
	end
	return out
end

-- a live capability as Capabilities lists it, or nil
function Kit:Capability(id)
	local c = ns.caps[id]
	return c and About(c) or nil
end

------------------------------------------------------------------------------------------------------------------------
-- the manifest (the Agent access spec): what 无限工坊's app turns into MCP tools, docs and prompts. protocol, the core's
-- version, the language, every extension (the core first) with its state and docs (the folder under Interface\AddOns
-- of its AGENT.md and skills/); the capabilities, events and sources of those that are on; the apps (Core/Apps); the
-- core's quiet topics and its limits; a revision that changes whenever any of it does (kit.changed tells it half a
-- second after a change, with whatever changed in that half second).
-- The revision is made of parts, each hashed once and kept until what it is made of changes (ns.Changed says which):
-- the header (protocol, version, language), each extension's (its row, capabilities, events, sources, facets), the
-- installed extensions not loaded, the apps. A change to one extension hashes that one again, not the ~40 KB of all.
-- quiet, official and limits are not in it: they change only with the kit's version, which is.

ns.PROTOCOL = 1

-- the core's own topics 无限工坊 need not ring the game's doorbell for: noise unless someone listens (an extension's
-- event with a forward is quiet too: its manifest entry says quiet = true). Never kit.ready, kit.changed, kit.proposal,
-- kit.app, kit.option, kit.local.option (the App acts on them) nor app.* (the wakes)
ns.QUIET = { "kit.dropped", "kit.extension", "kit.local" }

local function Hash(s)                                   -- djb2, 8 hex digits
	local h = 5381
	for i = 1, #s do h = (h * 33 + s:byte(i)) % 4294967296 end
	return ("%08x"):format(h)
end

local function Specs(t)                                  -- {name = spec text} in one sorted line
	local out = {}
	for k, v in pairs(type(t) == "table" and t or {}) do out[#out + 1] = tostring(k) .. "=" .. tostring(v) end
	table.sort(out)
	return table.concat(out, ",")
end

-- a value in one line, a table's keys sorted: whatever a row carries counts (a field added to it too)
local function Flat(v)
	if type(v) ~= "table" then return tostring(v) end
	local out = {}
	for k, x in pairs(v) do out[#out + 1] = tostring(k) .. "=" .. Flat(x) end
	table.sort(out)
	return "{" .. table.concat(out, ",") .. "}"
end

-- what an extension that is on lists: its capabilities, events, sources and facets, into entry
local function Lists(entry, ext)
	entry.capabilities, entry.events = {}, {}
	for _, name in ipairs(ext.capOrder) do entry.capabilities[#entry.capabilities + 1] = About(ext.caps[name]) end
	for _, topic in ipairs(ext.emitOrder) do
		local v = ext.emits[topic]
		entry.events[#entry.events + 1] = { topic = v.topic, doc = v.doc, data = v.data,
			quiet = v.forward and true or nil }
	end
	entry.sources = ns.SourceList(ext)                           -- [{ name, title, doc, values?, kinds? }]
	entry.facets = ns.FacetList(ext)                             -- [{ name, title, doc, fields? }]
	return entry
end

-- the docs folder of an extension's entry: under Interface\AddOns
local function Docs(ext, addon)
	if addon then return ext and ext.docs and ext.docs ~= "" and (addon .. "/" .. ext.docs) or addon end
end

-- an extension's entry's part of the revision, hashed
local function Part(e)
	local parts = { table.concat({ e.id, e.version or "", e.state, e.title or "", e.docs or "" }, "\1") }
	for _, c in ipairs(e.capabilities or {}) do
		parts[#parts + 1] = table.concat({ c.id, c.kind, c.title or "", c.doc, Specs(c.args), tostring(c.undoable),
			tostring(c.proposes) }, "\1")
	end
	for _, v in ipairs(e.events or {}) do parts[#parts + 1] = table.concat({ v.topic, v.doc, Specs(v.data) }, "\1") end
	for _, v in ipairs(e.sources or {}) do
		parts[#parts + 1] = table.concat({ "source", v.name, v.title or "", v.doc, table.concat(v.values or {}, ","),
			Flat(v.kinds) }, "\1")
	end
	for _, v in ipairs(e.facets or {}) do
		parts[#parts + 1] = table.concat({ "facet", v.name, v.title or "", v.doc, Specs(v.fields) }, "\1")
	end
	return Hash(table.concat(parts, "\2"))
end

local function AppsPart(apps)
	local parts = {}
	for _, a in ipairs(apps) do parts[#parts + 1] = "app\1" .. Flat(a) end   -- every field of a row (hidden, local too)
	return Hash(table.concat(parts, "\2"))
end

-- the parts kept: an extension's by the extension (nil: to hash again), the installed ones not loaded, the apps; each
-- in the language they were made in
local parts, restPart, appsPart, partsLang = {}, nil, nil, nil
local labPart                                           -- the lab's modules and their switches (Lab.lua)

local function Fresh()
	local lang = ns.Lang()
	if lang ~= partsLang then parts, restPart, appsPart, labPart, partsLang = {}, nil, nil, nil, lang end
end

-- the lab's modules as the manifest has them (kit.lab.list's rows), hashed: a switch (on, pending_off) is a change of
-- the manifest, so kit.changed tells it
local function LabPart(list)
	return Hash(Flat(list))
end

-- a defined extension's part (addon: as the manifest has it), made as Kit:Manifest makes its entry
local function ExtPart(ext, addon)
	local p = parts[ext]
	if p then return p end
	local entry = { id = ext.id, version = ext.version, state = ext.active and "on" or "off", title = ns.T(ext.title),
		docs = Docs(ext, addon) }
	if ext.active then Lists(entry, ext) end
	p = Part(entry)
	parts[ext] = p
	return p
end

-- the installed extensions no addon defined yet, from their rows (ExtensionList's, after the defined ones)
local function RestPart(rows)
	local out = {}
	for _, e in ipairs(rows) do
		if not ns.extensions[e.id] then out[#out + 1] = Part({ id = e.id, version = e.version, state = e.state,
			title = e.title, docs = e.addon }) end
	end
	return table.concat(out, "\2")
end

-- the revision now; rows: ExtensionList's, when the caller has them (the manifest), else the parts kept are used and
-- only those missing are made (ns.Installed only for the installed ones not loaded, when they changed)
local function Revision(rows, apps)
	Fresh()
	local out = { ns.PROTOCOL, Kit.VERSION or "", partsLang }
	local installed
	for _, id in ipairs(ns.order) do
		local ext = ns.extensions[id]
		local addon = ext.addon
		if not addon and not parts[ext] then
			installed = installed or ns.Installed()
			addon = (installed[id] or {}).addon
		end
		out[#out + 1] = ExtPart(ext, addon)
	end
	if rows then restPart = RestPart(rows) end
	if not restPart then restPart = RestPart(ns.ExtensionList()) end
	out[#out + 1] = restPart
	if apps then appsPart = AppsPart(apps) end
	if not appsPart then appsPart = AppsPart(ns.AppManifest and ns.AppManifest() or {}) end
	out[#out + 1] = appsPart
	if not labPart then labPart = LabPart(ns.Lab and ns.Lab.Info() or {}) end
	out[#out + 1] = labPart
	return Hash(table.concat(out, "\2"))
end

-- the revision now, without making the manifest (kit.revision, kit.local.sync, kit.changed)
function ns.Revision()
	return Revision()
end

function Kit:Manifest()
	Fresh()
	local installed = ns.Installed()
	local m = { protocol = ns.PROTOCOL, kit = Kit.VERSION, floor = Kit.FLOOR, language = ns.Lang(), extensions = {},
		quiet = {}, limits = ns.Limits() }
	for i, topic in ipairs(ns.QUIET) do m.quiet[i] = topic end
	local rows = ns.ExtensionList()
	for _, e in ipairs(rows) do
		local ext = ns.extensions[e.id]
		local addon = e.addon or (installed[e.id] or {}).addon
		local entry = { id = e.id, title = e.title, version = e.version, addon = addon, builtin = e.builtin,
			official = e.official, state = e.state, toc = e.toc, needs = e.needs, unmet = e.unmet, built = e.built,
			floor = e.floor, gate = e.gate, lab = e.lab, lab_unmet = e.lab_unmet }
		-- (lab, lab_unmet: the lab modules its .toc names and those of them not there now, Lab.lua)
		-- (toc, needs, unmet, built, floor, gate: an addon's; official: 无限工坊's own, built in or ns.OFFICIAL's)
		entry.docs = Docs(ext, addon)
		if ext and ext.active then Lists(entry, ext) end
		if ext and not parts[ext] then parts[ext] = Part(entry) end   -- (what Revision would make of it)
		m.extensions[#m.extensions + 1] = entry
	end
	-- (Core/Apps/Api.lua) [{ id, title, by, addon?, topic, hear, see, start?, docs?, temp, and the fields of a
	-- declaration the lists carry: prompt?, extension?, hidden?, local? }]
	m.apps = ns.AppManifest and ns.AppManifest() or {}
	m.lab = ns.Lab and ns.Lab.Info() or {}                 -- (Core/Lab.lua) the lab's modules, as kit.lab.list answers
	labPart = LabPart(m.lab)
	m.revision = Revision(rows, m.apps)
	return m
end

local announced, pending                                -- the revision told last; a look on its way

local function Announce()
	pending = false
	local revision = Revision()
	if revision ~= announced then
		announced = revision
		ns.EmitCore("kit.changed", { revision = revision })
	end
end

-- the revision kit.ready carries (after a login or reload); from then on every change is told by kit.changed
function ns.ManifestReady()
	announced = Revision()
	return announced
end

-- what a change makes to hash again (true: the installed ones not loaded too); what is not here (an option, a scope,
-- the local list, a report, an app's run) is not in the manifest, and nothing is told
local function Owner(x)
	return type(x) == "table" and (x.ext or x) or nil
end

local DIRTY = {
	capability = Owner, event = Owner, source = Owner, facet = Owner,
	extension = function(x)
		restPart = nil                                    -- (one defined, loaded or switched: no longer, or now, "rest")
		return Owner(x)
	end,
	app = function() appsPart = nil end,
	lab = function() labPart = nil end,               -- (ns.Changed("lab"): a module switched on, or off: pending_off)
	addons = function() restPart = nil end,           -- (Tune turned an addon on or off in the game's list)
	language = function() partsLang = nil end,
}

ns.OnChange(function(what, x)
	local dirty = DIRTY[what]
	if not dirty then return end
	local ext = dirty(x)
	if ext then parts[ext] = nil end
	if announced and not pending then
		pending = true
		C_Timer.After(0.5, Announce)
	end
end)

-- an addon loaded (one of the installed extensions, as the game's addon list says) changes the rows not loaded
local loads = CreateFrame("Frame")
loads:RegisterEvent("ADDON_LOADED")
loads:SetScript("OnEvent", function() restPart = nil end)
