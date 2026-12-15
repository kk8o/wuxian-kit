-- The proposal window: the oldest proposal waiting for the player, its steps as their extensions preview them, who made
-- it, when it expires; Run, Decline, and Next when more wait. Run stays off before the proposal's `after` time and while a
-- step is not ready (chat lockdown...); in combat it says a Do waits for the end of it. Each time the window shows a
-- proposal other than the one it showed last (in place of it, or popping up again after it hid), Run (and /wk yes)
-- waits SETTLE seconds: a click meant for the one before never runs one the player has not seen; only the player's
-- Next skips the wait. No step is left out: steps that need more room than the window has (about half the screen)
-- scroll with the wheel, never past a line not drawn yet, and Run (and /wk yes) stays off until the last line has been
-- in the window; a line too long for the screen (the window would go past its edge) is never seen whole: Run stays off,
-- the player can only decline it. Every way to run one goes by UI.Ready: the button, /wk yes, /wk yes <n> (another than the one in front
-- comes to the front, with the wait) and the key binding; while the game's interface is hidden (Alt+Z) nothing counts
-- as seen, and the wait starts again when it shows. A step whose preview has tokens (its spec's links = true: the
-- lines it escaped, step.linked) shows the client's links for them, linkified when drawn (every second: an item loaded
-- meanwhile becomes its link), and the player can hover them for their tooltip. Nothing shows over it: it is in the
-- tooltip strata, raised above everything else there at each draw, solid; what shows the agent's words at once (the
-- guide's highlights and notes) is a strata below, and /wk's window below that. Only the tooltip of a link the player
-- hovers in it goes over it.
local _, ns = ...
local Kit, L, UI = ns.Kit, ns.L, ns.UI
local S, C = UI.Skin, UI.Skin.C

local W, SETTLE, WHEEL = 400, 1, 3
local TAIL = 84                         -- the window under the steps' lines: the line about pages, a status line, the buttons
local f                                 -- the frame, made the first time it shows
local shown                             -- the id it shows
local drawn                             -- the id drawn last, kept while the window hides
local shownAt = 0                       -- GetTime() when it showed one other than the one drawn last
local chosen                            -- the player picked it (Next): no wait
local top = 1                           -- the first line of the steps drawn (the wheel moves it)
local seen = {}                         -- [id] = true: every line of its steps has been in the window
local tall = {}                         -- [id] = true: a line of its steps is too long for the screen: never seen whole
local hid                               -- the game's interface was hidden at a draw: the wait again when it shows

-- the screen's height, and the room for the steps' lines: about half of it
local function Screen()
	local h = UIParent and UIParent:GetHeight() or 0
	return h >= 400 and h or 768
end

local function Room()
	return math.floor(Screen() * 0.55)
end

local function Line(text, color, indent)
	f.used = f.used + 1
	local fs = f.pool[f.used]
	if not fs then
		fs = S.Text(f)
		f.pool[f.used] = fs
	end
	fs:ClearAllPoints()
	fs:SetPoint("TOPLEFT", f, "TOPLEFT", 14 + (indent or 0), -f.y)
	fs:SetWidth(W - 28 - (indent or 0))
	S.Ink(fs, color or C.fg)
	fs:SetText(text)
	fs:Show()
	f.y = f.y + math.max(14, fs:GetStringHeight()) + 4
	return fs
end

local function Frame()
	if f then return f end
	f = S.Panel("WuxianKitProposal", W, 120, "proposal", true)
	f:SetFrameStrata("TOOLTIP")
	f.pool, f.used = {}, 0
	S.Hyperlinks(f)
	f.run = S.Button(f, L.RUN, true, function() if shown and not UI.Ready(shown) then ns.Act("run", shown) end end)
	f.decline = S.Button(f, L.DECLINE, false, function() if shown then ns.Act("decline", shown) end end)
	f.next = S.Button(f, L.NEXT, false, function()
		local list = ns.Waiting()
		for i, id in ipairs(list) do
			if id == shown then
				shown, chosen = list[i % #list + 1], true
				break
			end
		end
		UI.Refresh()
	end)
	f:EnableMouseWheel(true)
	f:SetScript("OnMouseWheel", function(_, delta)   -- down: never past the last line drawn, so none is skipped
		if delta > 0 then
			top = math.max(1, top - WHEEL)
		elseif f.last and f.last < f.total then
			top = math.min(top + WHEEL, f.last + 1)
		else
			return
		end
		UI.DrawProposal()
	end)
	f.run:SetPoint("BOTTOMRIGHT", f, "BOTTOMRIGHT", -14, 12)
	f.decline:SetPoint("RIGHT", f.run, "LEFT", -8, 0)
	f.next:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", 14, 12)
	return f
end

local function Expiry(p)
	return ("%s · %s"):format(L.FROM:format(ns.SourceText(p.source)), L.EXPIRES:format(S.Clock(p.expires - time())))
end

-- the window drawn again for `shown` (hidden when nothing waits)
function UI.DrawProposal()
	local list = ns.Waiting()
	if #list == 0 then
		shown = nil
		seen, tall = {}, {}
		if f then f:Hide() end
		return
	end
	local index = 1
	for i, id in ipairs(list) do
		if id == shown then index = i end
	end
	shown = list[index]
	Frame()
	f:Raise()                                     -- above whatever came in its strata meanwhile, its link's tooltip aside
	local tip = GameTooltip
	if tip and tip.GetOwner and tip.Raise and tip:IsShown() and tip:GetOwner() == f then tip:Raise() end
	if shown ~= drawn then                        -- another one, the window open or not: from its first line, and a wait
		if drawn and not chosen then
			shownAt = GetTime()
			C_Timer.After(SETTLE + 0.05, UI.TickProposal)   -- Run on when the wait ends, not at the next second's tick
		end
		drawn, top = shown, 1
	end
	chosen = nil
	local inView = UIParent:IsVisible()          -- (Alt+Z hides it, the window with it: nothing of it is seen)
	if not inView then
		hid = true
	elseif hid then
		hid, shownAt = nil, GetTime()
		C_Timer.After(SETTLE + 0.05, UI.TickProposal)
	end
	local p = ns.Get(shown)
	f.run.label:SetText(L.RUN)                    -- the words again: the language may have changed
	f.decline.label:SetText(L.DECLINE)
	f.next.label:SetText(L.NEXT)
	f.used, f.y = 0, 12
	Line(("%s · %s"):format(L.TITLE, L.PROPOSAL:format(p.id)) .. (#list > 1 and ("   " .. L.COUNT:format(index, #list)) or ""),
		C.gold)
	f.expiry = Line(Expiry(p), C.muted)
	if p.title then Line(p.title, C.fg) end
	-- the steps' lines from `top` on, as many as the room takes (one at least)
	local total, n, last, y0 = 0, 0, top - 1, f.y
	for _, s in ipairs(p.steps) do total = total + 1 + #s.preview end
	if top > total then top, last = math.max(1, total), math.max(0, total - 1) end
	local room = Room()
	for _, s in ipairs(p.steps) do
		for i = 0, #s.preview do
			n = n + 1
			if n >= top then
				if n > last + 1 then break end
				local used, y = f.used, f.y
				local fs
				if i == 0 then
					fs = Line(("[%s] %s"):format(L.KIND[s.cap.kind] or s.cap.kind, ns.T(s.cap.title)), C.gold)
				else
					local raw = s.linked and s.linked[i]
					fs = Line(raw and (Kit:Linkify(raw)) or s.preview[i], C.fg, 12)
				end
				if f.y - y0 > room and n > top then     -- no room for it: the next page's
					fs:Hide()
					f.used, f.y = used, y
					break
				end
				if f.y + TAIL > Screen() then tall[shown] = true end   -- (alone on its page, and still past the edge)
				last = n
			end
		end
		if n > last then break end
	end
	f.last, f.total = last, total
	if last >= total and inView and not tall[shown] then seen[shown] = true end
	if top > 1 or last < total then                   -- more than the room: the same height on every page
		f.y = math.max(f.y, y0 + room)
		Line(L.STEP_PAGE:format(top, last, total) .. (seen[shown] and "" or (" · " .. L.STEP_UNSEEN)), C.muted, 12)
	end
	local why, status = ns.Blocked(p), nil
	if tall[shown] then
		status, why = L.STEP_TALL, "tall"
	elseif why == "after" then
		status = L.WAIT_AFTER:format(p.after - time())
	elseif why then
		status = L.NOT_READY:format(ns.Text(why))
	elseif ns.NeedsPeace(p) and InCombatLockdown() then
		status = L.IN_COMBAT
	end
	f.status = status and Line(status, why and C.bad or C.sky) or nil
	for i = f.used + 1, #f.pool do f.pool[i]:Hide() end
	S.Enable(f.run, not why and GetTime() - shownAt >= SETTLE and seen[shown])   -- (UI.Settling, the frame shown)
	f.next:SetShown(#list > 1)
	f:SetHeight(f.y + 48)
	if not f:IsShown() then
		S.Place(f, "proposal", "TOP", 0, -140)
		f:Show()
	end
end

-- a new proposal waits: shown when nothing else is (the oldest stays in front)
function UI.Show(id)
	local p = shown and ns.Get(shown)
	if not p or p.state ~= "pending" then shown = id end
	UI.Refresh()
end

-- every second: the countdown, and Run as soon as the `after` time comes, a step gets ready (or stops being), or the
-- wait after a change of the one shown is over
function UI.TickProposal()
	if f and f:IsShown() then UI.DrawProposal() end
end

-- the proposal in front, for /wk yes, /wk no and the key bindings
function UI.Current()
	return shown
end

-- whether Run and /wk yes wait: the window shows a proposal that came in the last SETTLE seconds, or one whose last
-- lines the player has not had in the window yet
function UI.Settling()
	return f ~= nil and f:IsShown() and (GetTime() - shownAt < SETTLE or not seen[shown])
end

-- why proposal id cannot run by the player's hand now (nil: it can): "hidden" (the game's interface is hidden), "tall"
-- (a line of its steps is too long for the screen), "unseen" (not every line of its steps has been in the window),
-- "settle" (it came in front in the last SETTLE seconds).
-- The one way for Run, /wk yes, /wk yes <n> and the key binding: one waiting that is not in front comes to the front
-- (from its first line, with the wait), so the player sees what the number stands for before it runs
function UI.Ready(id)
	local waits = false
	for _, w in ipairs(ns.Waiting()) do
		if w == id then waits = true end
	end
	if not waits then return "unseen" end
	shown = id
	UI.DrawProposal()                             -- (as it is now: the interface shown again, the time)
	if not f:IsVisible() then return "hidden" end
	if tall[id] then return "tall" end
	if not seen[id] then return "unseen" end
	if GetTime() - shownAt < SETTLE then return "settle" end
	return nil
end
