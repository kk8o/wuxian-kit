-- The lab (实验室): the gate in front of what the core does not promise yet. A module is either a preview of an
-- interface of the core's before it is public (the state layer's `state`, and `sm` after it: the code is the core's,
-- the module is a shell that hands it out), or, later, a candidate that is general and not settled (those will live in
-- an addon of their own, WuxianKit_Lab; there is none while only previews exist). Every module is off until the
-- player switches it on, and only the player does: in the /wk window, on the lab's own page (实验室, among the built-in
-- extensions), under 模块. No capability changes a switch.
--   WuxianKitDB.lab = { on = { [id] = true } }     the switches, the only thing kept
--   ns.Lab.Module(id, spec)      registers a module (the core's files, at load): spec = { version (a whole number
--                                from 1; one more for each change that breaks its users), status (试验, 候选, 毕业,
--                                撤回), title, why, users = { ... }, decide_by, needs = { other ids }, preview (one of
--                                the core's own interfaces: its host has the state layer), sources = { the hear sources
--                                its setup registers: one asked for while it is off is lab_off }, inside = function()
--                                return { the built-in extensions on the core's own code of it } end (its page says they
--                                are not affected), setup = function(host) return facade end }. setup runs only for a module that is on: when the saved
--                                variables come, or when the player switches it on. A module that is off runs no code
--                                and registers nothing
--   host                         what setup gets, and all it gets: host.kit (WuxianKit), host.ext (the lab's own
--                                extension, id "lab": a module declares its capabilities on it as "<module>.<name>",
--                                so their ids are lab.<module>.<name>), host.log(text) (a line in the core's log),
--                                and for a preview host.state (ns.State) and host.machines (ns.Machines)
--   WuxianKit:Lab(id)            the module's facade, or nil while it is off or there is no such module: its users
--                                handle nil. An addon that asks without ## X-Wuxian-Lab naming the module in its
--                                .toc still gets it, and the core's log gets a line (once for the addon and module;
--                                who asks is looked at the first 16 times a module is asked for: take the facade
--                                once and keep it)
--   WuxianKit:LabInfo()          the modules, as kit.lab.list answers
--   kit.lab.list (See)           [{ id, version, status, title, why, users, decide_by, on, pending_off, needs,
--                                used_by }] (used_by: Lab.UsedBy, who uses it, found from what each declares)
--   Lab.OffError(what, kind)     the lab_off error of a capability lab.<module>.* or a source (kind "source") of a module
--                                that is off (Kit:Call, Kit:Check, an app's hear entry), else nil
--   ns.Changed("lab", module)    a switch changed (on, or off: pending_off). The modules are part of the manifest
--                                (its `lab`, Kinds.lua) and of its revision, so the bus event kit.changed follows
--                                (half a second later, as for any change of the manifest): 无限工坊 reads kit.lab.list
--                                again then
-- Switching on is at once: the modules it needs go on with it, each one's setup runs, and what it declares is there.
-- Switching off cannot take back what a setup did (capabilities stay exposed, an addon cannot be unloaded), so it
-- takes effect after a reload: until then the module still runs and says pending_off. A module that others which are
-- on need can be switched off: the player is told who needs it, and after the reload those are off with it (switched
-- back on before the reload, nothing changed).
-- An extension says which modules it uses in its .toc: ## X-Wuxian-Lab: state 1, sm 1 (comma separated items
-- "<module> <lowest version>"; an item that does not read so is ignored; a module named twice: the higher version).
-- The extension loads all the same; while a module it names is off, older than asked or unknown, its row
-- (kit.extensions, the manifest, its page in the window) says so: lab = { [id] = version }, lab_unmet = [{ id, needs,
-- has?, why }] (why: off, old, absent), and it decides for itself what to do without.
-- The lab's own extension ("lab") is made at load when there are modules (the core's are: always), after the built-in
-- ones, counts as built in and stays on (ns.FIXED, Extension.lua): its page holds the modules' switches, the only ones;
-- its capabilities are those of the modules that are on (none on: none). The ids lab, state and sm
-- are reserved (ns.LIMITS["extension.reserved"], Kit.lua): no other addon's extension takes them.
-- What the lab has to say for whoever debugs (a module that did not start, an addon that uses one undeclared, a
-- module's host.log) goes to the core's log (ns.Log, Kit.lua) as part "lab".
local addonName, ns = ...
local Kit, L = ns.Kit, ns.L

local W = Kit:Words {
	zhCN = {
		LAB = "实验室", LAB_HINT = "预览中的接口，后续版本可能调整", LAB_LIST = "实验室模块列表",
		MODULES = "模块", DECIDE_BY = "预计 %s 定型", COMMA = "，", JOIN = "；",
		MODULE = "%s  |cff9c9ea6%s · 第 %d 版|r", PENDING_OFF = "重载后关闭", NEEDS = "需要：%s", NAME = "「%s」",
		USED_BY = "使用方：%s", USED_BY_NONE = "使用方：暂无", UNDECLARED_BY = "未声明：%s（.toc 未写 X-Wuxian-Lab）",
		INSIDE = "不受影响：%s", USER = "%s（%s）", WHERE = { addon = "插件", game = "游戏", ["local"] = "本机",
			both = "游戏 · 本机", builtin = "内置" },
		USER_STATE = { off = "已停用", not_loaded = "未载入", disabled = "已禁用", idle = "未运行" },
		NEEDS_LAB = "需要实验室模块%s", NEEDS_LAB_OLD = "需要实验室模块「%s」第 %d 版（当前第 %d 版）",
		NEEDS_LAB_ABSENT = "需要实验室模块「%s」（当前框架没有）", WHERE_SWITCH = "在「实验室」页开启",
		SWITCHED_ON = "已开启实验室模块%s", SWITCHED_OFF = "实验室模块「%s」重载后关闭",
		NEEDED_BY = "%s需要它，一并关闭", AFFECTS = "受影响：%s", KEPT_ON = "实验室模块「%s」保持开启",
		UNDECLARED = "%s 使用了实验室模块 %s，但 .toc 未声明 X-Wuxian-Lab",
		FAILED = "实验室模块「%s」未能启动：%s", PENDING_OFF_NEED = "%s已关闭，重载后一并关闭", NOT_STARTED = "未能启动：%s",
		STATUS = {},
		STATE = "状态树", STATE_WHY = "内核状态层的公开写法：提供、读取、订阅、等待",
		SM = "状态机", SM_WHY = "内核状态机的公开写法：定义、开始、暂停、等待",
	},
	enUS = {
		LAB = "Lab", LAB_HINT = "Previews of interfaces that may still change", LAB_LIST = "Lab modules",
		MODULES = "Modules", DECIDE_BY = "To be settled in %s", COMMA = ": ", JOIN = "; ",
		MODULE = "%s  |cff9c9ea6%s · v%d|r", PENDING_OFF = "Off after a reload", NEEDS = "Needs: %s", NAME = "%s",
		USED_BY = "Used by: %s", USED_BY_NONE = "Used by: none", UNDECLARED_BY = "Undeclared: %s (no X-Wuxian-Lab in its .toc)",
		INSIDE = "Not affected: %s", USER = "%s (%s)", WHERE = { addon = "addon", game = "game", ["local"] = "local",
			both = "game · local", builtin = "built-in" },
		USER_STATE = { off = "off", not_loaded = "not loaded", disabled = "disabled", idle = "not running" },
		NEEDS_LAB = "Needs the lab module %s", NEEDS_LAB_OLD = "Needs the lab module %s v%d (this one is v%d)",
		NEEDS_LAB_ABSENT = "Needs the lab module %s (not in this WuxianKit)", WHERE_SWITCH = "switch it on from the Lab page",
		SWITCHED_ON = "Lab modules on: %s", SWITCHED_OFF = "Lab module %s goes off after a reload",
		NEEDED_BY = "%s need it and go off with it", AFFECTS = "Affected: %s", KEPT_ON = "Lab module %s stays on",
		UNDECLARED = "%s uses the lab module %s without ## X-Wuxian-Lab in its .toc",
		FAILED = "The lab module %s did not start: %s", PENDING_OFF_NEED = "Off after a reload: %s is off",
		NOT_STARTED = "Did not start: %s",
		STATUS = { ["试验"] = "Trial", ["候选"] = "Candidate", ["毕业"] = "Graduated", ["撤回"] = "Withdrawn" },
		STATE = "State tree",
		STATE_WHY = "The public form of the core's state layer: provide, read, subscribe, wait",
		SM = "Machines",
		SM_WHY = "The public form of the core's state machines: define, start, pause, wait",
	},
}

local Lab = { W = W, modules = {}, order = {}, live = {}, facades = {}, pending = {}, callers = {}, told = {}, asked = {},
	undeclared = {}, ID_MAX = 24, VERSION_DIGITS = 6, ASKS = 16 }
ns.Lab = Lab

------------------------------------------------------------------------------------------------------------------------
-- modules

function Lab.IsId(id)
	return type(id) == "string" and #id <= Lab.ID_MAX and id:match("^[a-z][a-z0-9_]*$") ~= nil
end

-- the switches as saved: id -> true (made when asked for and the saved variables are there; else nil)
function Lab.Saved()
	local db = ns.db
	if not db then return nil end
	if type(db.lab) ~= "table" then db.lab = {} end
	if type(db.lab.on) ~= "table" then db.lab.on = {} end
	return db.lab.on
end

-- the lab's own extension, made at load (or the first time a module goes on, if that is sooner)
function Lab.Ext()
	local ext = Lab.ext
	if ext then return ext end
	if ns.extensions.lab then error("the extension id lab is taken: the lab's modules have nowhere to declare", 0) end
	ns.own = "lab"                                      -- (the id is reserved: only the core makes it, here)
	local ok, made = pcall(Kit.Extension, Kit, "lab", { title = W"LAB", version = Kit.VERSION, addon = addonName,
		notes = W"LAB_HINT" })
	ns.own = nil
	if not ok then error(made, 0) end
	ext = made
	ext.builtin = true                                  -- (made after the built-in ones went on: one of them all the same)
	Lab.ext = ext
	if Lab.loaded and not ext.active then ns.Enable(ext) end   -- (at once: what a setup declares is there when it returns)
	return ext
end

function Lab.Module(id, spec)
	if not Lab.IsId(id) then
		error(("ns.Lab.Module(id, spec): id is lowercase letters, digits and _, at most %d bytes"):format(Lab.ID_MAX), 2)
	end
	if type(spec) ~= "table" or type(spec.setup) ~= "function" then
		error(("ns.Lab.Module(%s, spec): spec has setup(host)"):format(id), 2)
	end
	local version = spec.version == nil and 1 or spec.version
	if not (ns.Finite(version) and version >= 1 and version == math.floor(version)) then
		error(("ns.Lab.Module(%s, spec): version is a whole number from 1"):format(id), 2)
	end
	local needs, users = {}, {}
	for _, need in ipairs(type(spec.needs) == "table" and spec.needs or {}) do
		if not Lab.IsId(need) or need == id then error(("ns.Lab.Module(%s, spec): needs names other modules"):format(id), 2) end
		needs[#needs + 1] = need
	end
	for _, user in ipairs(type(spec.users) == "table" and spec.users or {}) do users[#users + 1] = user end
	if not Lab.modules[id] then Lab.order[#Lab.order + 1] = id end
	local sources = {}
	for _, name in ipairs(type(spec.sources) == "table" and spec.sources or {}) do sources[#sources + 1] = name end
	local m = { id = id, version = version, status = spec.status or "试验", title = spec.title or id, why = spec.why or "",
		users = users, decide_by = spec.decide_by, needs = needs, preview = spec.preview and true or nil, setup = spec.setup,
		sources = sources, inside = type(spec.inside) == "function" and spec.inside or nil }
	Lab.modules[id] = m
	local on = Lab.loaded and Lab.Saved()
	if on and on[id] and not Lab.live[id] then Lab.Start(m) end     -- (registered after the saved variables came)
	return m
end

-- runs a module's setup, the modules it needs first: whether it is live (and why not). One whose setup fails is not
-- (the error is reported, the log has a line), and is tried again at the next load
function Lab.Start(m)
	if Lab.live[m.id] then return true end
	if m.starting then return false end                 -- (two modules that need each other)
	m.starting = true
	local ok, facade = true, nil
	for _, need in ipairs(m.needs) do
		local other = Lab.modules[need]
		if not (other and Lab.Start(other)) then ok, facade = false, ("it needs the module %s"):format(need) end
	end
	if ok then
		ok, facade = ns.Try(function()
			local host = { kit = Kit, ext = Lab.Ext(),
				log = function(text) ns.Log(("lab.%s: %s"):format(m.id, ns.Text(text)), "lab") end }
			if m.preview then host.state, host.machines = ns.State, ns.Machines end
			return m.setup(host)
		end)
	end
	m.starting = nil
	if not ok then
		m.failed = ns.Text(facade)                          -- (its page says so: Lab.Look)
		ns.Log(W.FAILED:format(m.id, m.failed), "lab")
		return false, m.failed
	end
	m.failed = nil
	Lab.live[m.id] = true
	Lab.facades[m.id] = type(facade) == "table" and facade or {}
	return true
end

-- the modules that are switched on and need module id, by their titles
function Lab.NeededBy(id)
	local on, out = Lab.Saved() or {}, {}
	for _, other in ipairs(Lab.order) do
		local m = Lab.modules[other]
		for _, need in ipairs(m.needs) do
			if need == id and on[other] then out[#out + 1] = ns.T(m.title) end
		end
	end
	return out
end

-- a module's title for the player, in 「」 (zhCN); an id the lab does not have: the id
function Lab.Name(id)
	local m = Lab.modules[id]
	return W.NAME:format(m and ns.T(m.title) or ns.Text(id))
end

-- { [module id] = version } from a table as a local extension's manifest writes it (kit.local.set's lab), or nil
function Lab.Map(t)
	if type(t) ~= "table" then return nil end
	local out, any = {}, false
	for id, version in pairs(t) do
		if Lab.IsId(id) and ns.Finite(version) and version >= 1 and version == math.floor(version) then
			out[id], any = version, true
		end
	end
	return any and out or nil
end

-- what an addon's .toc asks of the lab, by its name: { [id] = version } (empty: nothing)
local function Asks(addon)
	local ok, text = pcall(C_AddOns.GetAddOnMetadata, addon, "X-Wuxian-Lab")
	return Lab.Parse(ok and text or nil)
end

-- the extension an addon registers (ns.extensions' with that addon), or nil
local function ExtOf(addon)
	for _, id in ipairs(ns.order) do
		local ext = ns.extensions[id]
		if ext.addon == addon then return ext end
	end
end

-- an addon's state as the lab's page says it: on, off (its extension is switched off), not_loaded, disabled
local function AddonState(addon, ext)
	if ext then return ext.active and "on" or "off" end
	local ok, loaded = pcall(C_AddOns.IsAddOnLoaded, addon)
	if ok and loaded then return "on" end
	local fine, _, _, _, loadable = pcall(C_AddOns.GetAddOnInfo, addon)
	if fine and loadable == false then return "disabled" end
	return "not_loaded"
end

-- who uses module id, found from what each one declares (nothing here names an addon or an extension):
--   addons whose .toc names it (## X-Wuxian-Lab), installed, loaded or not: { kind = "addon", addon, id? (the
--     extension it registers), title, where = "game" (an extension; "both" with a local part), "addon" (no extension),
--     state = on | off | not_loaded | disabled, needs (the version), declared = true }
--   addons that asked for it without naming it (WuxianKit:Lab, the stack says who): the same, declared = false
--   无限工坊's local extensions whose manifest names it (kit.local.set's lab): { kind = "local", id, title, where =
--     "local", state = on | off | idle (enabled, its program does not run), needs }; one whose entry says nothing of the
--     lab and whose app hears a source of the module's: needs = nil, from = "hear"
--   the built-in extensions whose parts run on the core's own code (spec.inside): { kind = "builtin", id, title, where =
--     "builtin" }: they go on as they are when the module is off
function Lab.UsedBy(id)
	local m = Lab.modules[id]
	local out = {}
	if not m then return out end
	local byAddon, byLocal = {}, {}
	local function AddAddon(addon, title, needs, declared)
		if byAddon[addon] then return end
		local ext = ExtOf(addon)
		local row = { kind = "addon", addon = addon, id = ext and ext.id or nil,
			title = ext and ns.T(ext.title) or ns.Text(title or addon):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""),
			where = ext and "game" or "addon", state = AddonState(addon, ext), needs = needs, declared = declared }
		byAddon[addon] = row
		out[#out + 1] = row
	end
	local n = (C_AddOns and C_AddOns.GetNumAddOns) and C_AddOns.GetNumAddOns() or 0
	for i = 1, n do
		local ok, addon, title = pcall(C_AddOns.GetAddOnInfo, i)
		if ok and type(addon) == "string" and addon ~= addonName then
			local version = Asks(addon)[id]
			if version then AddAddon(addon, title, version, true) end
		end
	end
	local late = {}
	for addon in pairs(Lab.undeclared[id] or {}) do late[#late + 1] = addon end
	table.sort(late)
	for _, addon in ipairs(late) do AddAddon(addon, nil, nil, false) end
	local function LocalRow(x, needs, from)
		local row = { kind = "local", id = x.id, title = ns.Text(x.title or x.id), where = "local",
			state = not x.on and "off" or not x.running and "idle" or "on", needs = needs, from = from }
		byLocal[x.id] = row
		out[#out + 1] = row
	end
	local listed = ns.LocalList and ns.LocalList() or {}
	for _, x in ipairs(listed) do
		local version = x.lab and x.lab[id]
		if version then
			local same                                     -- its game half, already a row: one row, both halves
			for _, row in ipairs(out) do
				if row.kind == "addon" and ns.LocalOf and ns.LocalOf(row.id or row.addon, row.addon) == x then same = row end
			end
			if same then same.where = "both" else LocalRow(x, version) end
		end
	end
	if #m.sources > 0 and ns.AppManifest then             -- an entry that says nothing of the lab: what its apps hear
		local gives = {}
		for _, name in ipairs(m.sources) do gives[name] = true end
		for _, a in ipairs(ns.AppManifest()) do
			local owner = type(a["local"]) == "table" and a["local"].id
			local x = owner and not byLocal[owner] and ns.LocalEntry and ns.LocalEntry(owner)
			if x and not x.lab then
				for _, entry in ipairs(a.hear or {}) do
					if gives[tostring(entry):match("^([^:]+):")] then
						LocalRow(x, nil, "hear")
						break
					end
				end
			end
		end
	end
	if m.inside then
		local ok, exts = pcall(m.inside)
		for _, ext in ipairs(ok and type(exts) == "table" and exts or {}) do
			out[#out + 1] = { kind = "builtin", id = ext.id, title = ns.T(ext.title), where = "builtin" }
		end
	end
	return out
end

-- the built-in extensions among exts (a set: ext -> true) in the order they were made, the core's own and the lab's
-- left out
local function BuiltIn(exts)
	local out = {}
	for _, id in ipairs(ns.order) do
		local ext = ns.extensions[id]
		if exts[ext] and ext.builtin and id ~= "kit" and id ~= "lab" then out[#out + 1] = ext end
	end
	return out
end

-- the module that is off whose capability (lab.<module>.<name>) or source (kind "source") what is, or nil
function Lab.OffModule(what, kind)
	local m
	if kind == "source" then
		for _, id in ipairs(Lab.order) do
			for _, name in ipairs(Lab.modules[id].sources) do
				if name == what then m = Lab.modules[id] end
			end
		end
	else
		local id = type(what) == "string" and what:match("^lab%.([%w_]+)%.")
		m = id and Lab.modules[id]
	end
	if not m or Lab.live[m.id] then return nil end
	return m
end

-- the lab_off error of a capability or a source of a module that is off (Lab.OffModule): its text for the caller (an
-- agent reads it), or nil when it is no such thing
function Lab.OffError(what, kind)
	local m = Lab.OffModule(what, kind)
	if not m then return nil end
	return ("lab_off: %s is the lab module %s's (%s), which is off: only the player switches it on, in the game (/wk, "
		.. "the page 实验室)"):format(ns.Text(what), m.id, ns.T(m.title))
end

-- the player's switch (the window's check box): true, or false and why not. On: the module and those it needs, at
-- once. Off: after a reload
function Lab.Switch(id, on)
	local m = Lab.modules[id]
	local saved = Lab.Saved()
	if not m then return false, ("no lab module %s"):format(ns.Text(id)) end
	if not saved then return false, "the saved variables are not there yet" end
	if on then
		local list, seen, titles = {}, {}, {}
		local function Add(x)                              -- what it needs first
			if seen[x.id] then return end
			seen[x.id] = true
			for _, need in ipairs(x.needs) do
				if Lab.modules[need] then Add(Lab.modules[need]) end
			end
			list[#list + 1] = x
		end
		Add(m)
		local started, kept = {}, {}
		for _, x in ipairs(list) do
			if Lab.pending[x.id] then
				kept[#kept + 1] = ns.T(x.title)
			elseif not Lab.live[x.id] then
				started[#started + 1] = x
			end
			saved[x.id] = true
			Lab.pending[x.id] = nil                         -- (switched off before, still running: it stays)
		end
		local ok, why = Lab.Start(m)
		for _, x in ipairs(started) do
			if Lab.live[x.id] then titles[#titles + 1] = W.NAME:format(ns.T(x.title)) end
		end
		if #titles > 0 then ns.Say(W.SWITCHED_ON:format(table.concat(titles, L.SEP))) end
		if #kept > 0 then ns.Say(W.KEPT_ON:format(table.concat(kept, L.SEP))) end
		if not ok then ns.Say(W.FAILED:format(ns.T(m.title), ns.Escape(why))) end
		ns.Changed("lab", m)                                -- (the manifest's revision: kit.changed)
		return ok
	end
	if not saved[id] then return true end
	local needed = Lab.NeededBy(id)                        -- (asked before the switch goes: those that are on now)
	saved[id] = nil
	Lab.pending[id] = Lab.live[id] or nil
	if Lab.live[id] then
		local text = W.SWITCHED_OFF:format(ns.T(m.title))
		if #needed > 0 then
			local names = {}
			for i, title in ipairs(needed) do names[i] = W.NAME:format(title) end
			text = text .. W.JOIN .. W.NEEDED_BY:format(table.concat(names, L.SEP))
		end
		local users = {}                                -- who loses it (the built-in ones go on: not said)
		for _, u in ipairs(Lab.UsedBy(id)) do
			if u.kind ~= "builtin" and u.declared ~= false then users[#users + 1] = u.title end
		end
		if #users > 0 then text = text .. W.JOIN .. W.AFFECTS:format(table.concat(users, L.SEP)) end
		ns.Say(text)
	end
	ns.Changed("lab", m)                                -- (the manifest's revision: kit.changed)
	return true, #needed > 0 and needed or nil
end

-- a module it needs, directly or through another, that goes off at the next reload (switched off, the saved switch
-- gone), or nil
function Lab.Going(id, seen)
	local m, saved = Lab.modules[id], Lab.Saved() or {}
	seen = seen or {}
	if not m or seen[id] then return nil end
	seen[id] = true
	for _, need in ipairs(m.needs) do
		if not saved[need] then return need end
		local deeper = Lab.Going(need, seen)
		if deeper then return deeper end
	end
end

-- how the lab's page draws a module, by what it does and not by its saved switch alone: ticked, and the line under it
-- (nil: none). Ticked while it runs and stays on after a reload. Not ticked: it runs and goes off at the reload (its
-- switch off: 重载后关闭; one it needs switched off: 「状态树」已关闭，重载后一并关闭), it is switched on and did not
-- start (its setup failed, or one it needs: 未能启动, tried again at the next load or when ticked), or it is off
function Lab.Look(id)
	local m, saved = Lab.modules[id], Lab.Saved() or {}
	if not m then return false end
	if Lab.live[id] then
		if not saved[id] then return false, W.PENDING_OFF end
		local gone = Lab.Going(id)
		if gone then return false, W.PENDING_OFF_NEED:format(Lab.Name(gone)) end
		return true
	end
	if saved[id] then return false, W.NOT_STARTED:format(ns.Escape(m.failed or "?")) end
	return false
end

-- the modules as kit.lab.list answers: texts in the language in force. full: with used_by (Lab.UsedBy; the manifest
-- leaves it out: who uses a module is no part of its revision)
function Lab.Info(full)
	local out = {}
	for i, id in ipairs(Lab.order) do
		local m = Lab.modules[id]
		local users, needs = {}, {}
		for j, user in ipairs(m.users) do users[j] = ns.T(user) end
		for j, need in ipairs(m.needs) do needs[j] = need end
		out[i] = { id = id, version = m.version, status = m.status, title = ns.T(m.title), why = ns.T(m.why), users = users,
			decide_by = m.decide_by, on = Lab.live[id] == true, pending_off = Lab.pending[id] == true, needs = needs }
		if full then out[i].used_by = Lab.UsedBy(id) end
	end
	return out
end

function Kit:LabInfo() return Lab.Info(true) end

------------------------------------------------------------------------------------------------------------------------
-- what an extension says it uses: ## X-Wuxian-Lab

-- the field's text -> { [id] = version }: comma separated items "<module> <version>", the version 1 to 6 digits and at
-- least 1; an item that is not so is ignored; a module named twice: the higher version (无限工坊's parse_lab reads the
-- same)
function Lab.Parse(text)
	local needs = {}
	if type(text) ~= "string" then return needs end
	for item in (text .. ","):gmatch("([^,]*),") do
		local id, version = item:match("^%s*(%S+)%s+(%S+)%s*$")
		if id and Lab.IsId(id) and version:match("^%d+$") and #version <= Lab.VERSION_DIGITS and tonumber(version) >= 1 then
			needs[id] = math.max(needs[id] or 0, tonumber(version))
		end
	end
	return needs
end

-- what an addon's .toc asks of the lab ({ [id] = version }; nil: nothing) and what of it is not there now ([{ id,
-- needs, has?, why }], why: off, old (has: the module's version), absent (no such module); nil: all there)
function Lab.Needs(addon)
	if type(addon) ~= "string" or addon == addonName then return nil end
	local ok, text = pcall(C_AddOns.GetAddOnMetadata, addon, "X-Wuxian-Lab")
	local needs = Lab.Parse(ok and text or nil)
	if next(needs) == nil then return nil end
	local unmet = {}
	for id, version in pairs(needs) do
		local m = Lab.modules[id]
		local why = not m and "absent" or not Lab.live[id] and "off" or m.version < version and "old" or nil
		if why then unmet[#unmet + 1] = { id = id, needs = version, has = m and m.version or nil, why = why } end
	end
	table.sort(unmet, function(a, b) return a.id < b.id end)
	return needs, #unmet > 0 and unmet or nil
end

-- the unmet ones in the player's words: 需要实验室模块「状态树」、「状态机」，在「实验室」页开启 (those that are off
-- together; one too old or that the lab has not, a sentence each)
function Lab.UnmetText(unmet)
	local off, out = {}, {}
	for _, u in ipairs(unmet or {}) do
		if u.why == "off" then off[#off + 1] = Lab.Name(u.id) end
	end
	if #off > 0 then out[1] = W.NEEDS_LAB:format(table.concat(off, L.SEP)) .. W.COMMA .. W.WHERE_SWITCH end
	for _, u in ipairs(unmet or {}) do
		if u.why == "old" then
			out[#out + 1] = W.NEEDS_LAB_OLD:format(ns.T(Lab.modules[u.id].title), u.needs, u.has or 0)
		elseif u.why == "absent" then
			out[#out + 1] = W.NEEDS_LAB_ABSENT:format(ns.Text(u.id))
		end
	end
	return table.concat(out, W.JOIN)
end

-- the addon whose code called WuxianKit:Lab: the first frame of the stack that is not WuxianKit's own, its folder; nil
-- when the stack does not say (WuxianKit's own code, the chat line, a client without debugstack). The stack's text is
-- remembered: one that asks again from the same place costs a lookup
function Lab.Caller()
	if type(debugstack) ~= "function" then return nil end
	local ok, stack = pcall(debugstack, 3, 4, 0)
	if not ok or type(stack) ~= "string" then return nil end
	local known = Lab.callers[stack]
	if known ~= nil then return known or nil end
	local found = false
	for folder in stack:gmatch("[Aa]dd[Oo]ns[\\/]([^\\/]+)[\\/]") do
		if folder ~= addonName then
			found = folder
			break
		end
	end
	Lab.callers[stack] = found
	return found or nil
end

function Kit:Lab(id)
	if not Lab.live[id] then return nil end
	-- who asks is looked at the first ASKS times a module is asked for (the call stack's text is made each time: one
	-- who asks every frame would make garbage for nothing); an addon that first asks later than that is not logged
	local asked = Lab.asked[id] or 0
	if asked < Lab.ASKS then
		Lab.asked[id] = asked + 1
		local addon = Lab.Caller()
		if addon and not Lab.told[addon .. "\1" .. id] then
			Lab.told[addon .. "\1" .. id] = true           -- (asked once for the addon and module, declared or not)
			local needs = Lab.Needs(addon)
			if not (needs and needs[id]) then
				ns.Log(W.UNDECLARED:format(addon, id), "lab")
				Lab.undeclared[id] = Lab.undeclared[id] or {}
				Lab.undeclared[id][addon] = true            -- (the lab's page names it: Lab.UsedBy)
			end
		end
	end
	return Lab.facades[id]
end

------------------------------------------------------------------------------------------------------------------------
-- the core's side: the list, the event, the player's switch, the switches at load

local kit = Kit:Extension("kit")

kit:See("lab.list", { title = W"LAB_LIST",
	doc = "the lab's modules (previews of interfaces that are not public yet, each off until the player switches it on "
		.. "in the /wk window; nothing an agent or an app calls changes a switch): [{id, version (a whole number: one "
		.. "more for each change that breaks its users), status (试验 trial, 候选 candidate, 毕业 graduated, 撤回 "
		.. "withdrawn), title, why, users [names], decide_by (the version by which it is decided), on (it runs now), "
		.. "pending_off (switched off, still running until the UI reloads), needs [the ids of the modules it needs], "
		.. "used_by [{kind (addon: its .toc names the module, or it asked undeclared; local: a local extension of "
		.. "无限工坊's; builtin: a built-in extension, on the core's own code: it goes on when the module is off), id?, "
		.. "addon?, title, where (game, local, both, addon, builtin), state? (on, off, not_loaded, disabled, idle), needs? "
		.. "(the version it asks), declared? (false: it asked without naming the module), from? (hear: known by what its "
		.. "app hears)}]}]. "
		.. "A module that is on declares its capabilities as lab.<id>.<name>; kit.changed says when a switch changed",
	run = function() return Lab.Info(true) end })

ns.AddAction("lab", function(id, on)
	local ok, note = Lab.Switch(id, on)
	if ns.UI and ns.UI.Refresh then ns.UI.Refresh() end
	return ok, note
end)

ns.When("load", function()
	Lab.loaded = true
	if #Lab.order > 0 then Lab.Ext() end                -- its row is there from the start: its page has the switches
	local on = Lab.Saved()
	local again = true
	while again do                                      -- a module whose need went off before the reload: off with it
		again = false
		for id in pairs(on) do
			local m = Lab.modules[id]
			for _, need in ipairs(m and m.needs or {}) do
				if not on[need] then
					on[id], again = nil, true
					break
				end
			end
		end
	end
	for _, id in ipairs(Lab.order) do
		if on[id] then Lab.Start(Lab.modules[id]) end
	end
end)

------------------------------------------------------------------------------------------------------------------------
-- the preview modules: shells over the core's own interfaces. A facade forwards and renames, no more

-- state: the state tree (State/Tree.lua, State/Wait.lua) as its users will write it once it is public
-- (WuxianKit:State then). Called with a colon: State:Get(path).
-- What subscribes takes the extension first, as Provide does: State:On(ext, prefix, fn, opts), State:Tick(ext, path,
-- seconds, fn), State:Lease(ext, prefix, seconds, who), State:Wait(ext, cond, seconds, fn, opts), State:Watch(ext,
-- cond, fn, opts); the rest is S's (the answers too). What it took is the extension's (S.Own, Tree.lua), as its game
-- events and timers are: on a hot reload the first of a run takes the place of the earlier runs' (On: of that prefix;
-- Tick: of that path; Lease: of that prefix; Wait, Watch: of all the waits, all the watches), and all of it is given
-- back when the extension goes off: the callbacks no longer run, the branches are no longer wanted for it. It is not
-- taken again when the extension is back on: what must be there whenever it is on is subscribed in its setup. While
-- the player has the extension switched off these answer nil and subscribe nothing. A lease's who is the extension's
-- own ("ext:<id>", ":<who>" after it when given): two extensions never share one. State:Off(token) and
-- State:Unwait(id) end one before that
function Lab.StateFacade(S)
	local F = { NONE = S.NONE }
	-- whether ext may subscribe now (an error when it is no extension)
	local function Owns(ext, what)
		if getmetatable(ext) ~= ns.Extension then
			error(("State:%s: ext is the extension that subscribes (what it takes is given back when it goes off)")
				:format(what), 3)
		end
		return ext.active or ns.IsOn(ext.id)
	end
	function F:Get(path) return S:Get(path) end
	function F:Cell(path) return S:Cell(path) end
	function F:Snapshot(prefix, depth) return S:Snapshot(prefix, depth) end
	function F:Changes(since, prefixes) return S:Changes(since, prefixes) end
	function F:On(ext, prefix, fn, opts)
		if not Owns(ext, "On(ext, prefix, fn, opts)") then return nil end
		local token = S:On(prefix, fn, opts)
		S.Own(ext, "on:" .. prefix, token)
		return token
	end
	function F:Tick(ext, path, seconds, fn)
		if not Owns(ext, "Tick(ext, path, seconds, fn)") then return nil end
		local token = S:Tick(path, seconds, fn)
		S.Own(ext, "tick:" .. path, token)
		return token
	end
	function F:Off(token) return S:Off(token) end
	function F:Lease(ext, prefix, seconds, who)
		if not Owns(ext, "Lease(ext, prefix, seconds, who)") then return nil end
		local seq, token = S:Lease(prefix, seconds, "ext:" .. ext.id .. (who ~= nil and (":" .. ns.Text(who)) or ""))
		if token then S.Own(ext, "lease:" .. prefix, token) end
		return seq, token
	end
	function F:Wait(ext, cond, seconds, fn, opts)
		if not Owns(ext, "Wait(ext, cond, seconds, fn, opts)") then return nil end
		local id, ended, result = S:Wait(cond, seconds, fn, opts)
		if not ended then S.Own(ext, "wait", nil, id) end
		return id, ended, result
	end
	function F:Unwait(id) return S:Unwait(id) end
	function F:Watch(ext, cond, fn, opts)
		if not Owns(ext, "Watch(ext, cond, fn, opts)") then return nil end
		local token, holds = S:Watch(cond, fn, opts)
		S.Own(ext, "watch", token)
		return token, holds
	end
	function F:Provide(ext, prefix, spec)
		if getmetatable(ext) ~= ns.Extension then error("State:Provide(ext, prefix, spec): ext is an extension", 2) end
		return ext:Provide(prefix, spec)
	end
	return F
end

Lab.Module("state", {
	version = 1, status = "试验", title = W"STATE", why = W"STATE_WHY", users = { "行为研究" }, decide_by = "0.11",
	preview = true, sources = { "state" },
	inside = function()                                  -- the built-in extensions that provide a branch of the tree
		local exts = {}
		for _, p in pairs(ns.State.providers) do exts[p.ext] = true end
		return BuiltIn(exts)
	end,
	setup = function(host)
		ns.StateOut.Start(host)                          -- lab.state.*, the event kit.state, the source state (State/Out.lua)
		return Lab.StateFacade(host.state)
	end,
})

-- sm: the machines (State/Machine.lua, loaded after this file: ns.Machines is there by the time a setup runs) as their
-- users will write them once they are public (ext:Machine then). Called with a colon: Sm:Machine(ext, "drive", spec).
-- Machine gives the machine itself (Start, Post, Pause, Resume, Cancel, Wait, Status); Get finds one by its id
-- ("<extension>.<name>"), List is what lab.sm.list answers, Status and Wait are the machine's by its id
function Lab.SmFacade(M)
	local F = {}
	function F:Machine(ext, name, spec)
		if getmetatable(ext) ~= ns.Extension then error("Sm:Machine(ext, name, spec): ext is an extension", 2) end
		return ext:Machine(name, spec)
	end
	function F:Get(id) return M.Get(id) end
	function F:List() return M.List() end
	function F:Status(id)
		local def = M.Get(id)
		if def then return def:Status() end
	end
	function F:Wait(id, run, fn)
		local def = M.Get(id)
		if not def then return nil, ("no machine %s"):format(ns.Text(id)) end
		return def:Wait(run, fn)
	end
	return F
end

Lab.Module("sm", {
	version = 1, status = "试验", title = W"SM", why = W"SM_WHY", users = { "行为研究" }, decide_by = "0.11",
	preview = true, needs = { "state" },
	inside = function()                                  -- the built-in extensions with machines of their own
		local exts = {}
		for _, def in pairs(ns.Machines.defs) do exts[def.ext] = true end
		return BuiltIn(exts)
	end,
	setup = function(host)
		ns.StateOut.Machines(host)                       -- lab.sm.*, the machines' start capabilities (State/Out.lua)
		return Lab.SmFacade(host.machines)
	end,
})
