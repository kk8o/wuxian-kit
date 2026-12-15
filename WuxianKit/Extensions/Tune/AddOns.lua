-- 调校 · 插件开关 (Tune: addons). tune.addon.get / tune.addon.set: a Setting, whether an addon is on for this character
-- (by its folder name); it takes effect after a reload, which the preview says and the player does. tune.addon.list.
-- WuxianKit keeps itself and WoWBridge (the agent's link) on, however the name is written: the client finds an addon
-- by its name in any case, or by its number, so the name is turned into the addon's own first (Kept). The client knows
-- a character by its GUID here (measured on 1.60.1.70245: with its name EnableAddOn / DisableAddOn do nothing and
-- GetAddOnEnableState always answers 2). From another player (Gate) or a shared profile (foreign) an addon only goes
-- off: on, its code would run at the reload, and only the player turns one on.
local addonName, ns = ...
local Kit = WuxianKit

local L = Kit:Words {
	zhCN = { ADDON = "插件启用状态", LIST = "插件列表", SCOPE = "插件启用状态", ON = "启用", OFF = "禁用" },
	enUS = { ADDON = "Addon state", LIST = "Addon list", SCOPE = "Addon state", ON = "Enabled", OFF = "Disabled" },
}

local tune = Kit:Extension("tune")
tune:Scope("addons", L"SCOPE")

local function Me() return UnitGUID("player") end

local function Exists(name)
	if C_AddOns.DoesAddOnExist then return C_AddOns.DoesAddOnExist(name) end
	return C_AddOns.GetAddOnInfo(name) ~= nil
end

-- the addons that stay on: WuxianKit itself, and WoWBridge (off, the agent's link goes at the reload)
local KEEP = { [addonName:lower()] = addonName, wowbridge = "WoWBridge" }

-- the addon a name means, as the client finds it (any case; a number is its place in the list), when it is one of
-- KEEP: that one's name
local function Kept(name)
	local _, real = pcall(C_AddOns.GetAddOnInfo, name)
	local n = tonumber(name)
	local byNumber = n and select(2, pcall(C_AddOns.GetAddOnInfo, n))
	for _, which in ipairs({ name, real or false, byNumber or false }) do
		local keep = type(which) == "string" and KEEP[which:lower()]
		if keep then return keep end
	end
end

local function On(name) return (tonumber(C_AddOns.GetAddOnEnableState(name, Me())) or 0) > 0 end

tune:Setting("addon", { title = L"ADDON", scope = "addons", reload = true,
	doc = "whether an addon is on for this character, by its folder name (tune.addon.list); WuxianKit and WoWBridge "
		.. "stay on",
	change = "it takes effect after a reload; from another player or a shared profile only off",
	key = { name = "string" }, value = "boolean",
	check = function(_, k)
		if not Exists(k.name) then return ("no addon %s (tune.addon.list lists them)"):format(k.name) end
	end,
	validate = function(_, k, v)                       -- (on is no harm: only off is refused)
		local keep = not v and Kept(k.name)
		if keep == addonName then return "WuxianKit keeps itself on" end
		if keep then return ("WuxianKit keeps %s on (off, the agent's link goes)"):format(keep) end
	end,
	foreign = function(_, _, v)                              -- another player's, a shared profile's: its code would run
		if v then
			return "an addon cannot be turned on from another player or a shared profile (its code would run): only the "
				.. "player turns one on"
		end
	end,
	get = function(_, k) return On(k.name) end,
	set = function(_, k, v)
		if v then C_AddOns.EnableAddOn(k.name, Me()) else C_AddOns.DisableAddOn(k.name, Me()) end
		if C_AddOns.SaveAddOns then C_AddOns.SaveAddOns() end
		ns.Changed("addons")                               -- (an extension addon's row in the manifest may say disabled now)
	end,
	format = function(_, v) return v and L.ON or L.OFF end,
	info = function(_, k)
		local _, title = C_AddOns.GetAddOnInfo(k.name)
		return { name = k.name, title = title, loaded = C_AddOns.IsAddOnLoaded(k.name) and true or false }
	end })

tune:See("addon.list", { title = L"LIST", args = { text = "string?" },
	doc = "the installed addons (those whose name or title holds `text`, no case): name (its folder), title, version, on "
		.. "(for this character), loaded",
	run = function(_, a)
		local want, out = a.text and a.text:lower(), {}
		for i = 1, C_AddOns.GetNumAddOns() do
			local name, title = C_AddOns.GetAddOnInfo(i)
			if name and (not want or name:lower():find(want, 1, true) or (title or ""):lower():find(want, 1, true)) then
				out[#out + 1] = { name = name, title = title, version = C_AddOns.GetAddOnMetadata(name, "Version"),
					on = On(name), loaded = C_AddOns.IsAddOnLoaded(name) and true or false }
			end
		end
		return out
	end })
