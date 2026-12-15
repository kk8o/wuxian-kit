-- The proposal window: the oldest proposal waiting for the player, its steps as their extensions preview them, who made
-- it, when it expires; Run, Decline, and Next when more wait. Run stays off before the proposal's `after` time and while a
-- step is not ready (chat lockdown...); in combat it says a Do waits for the end of it. Each time the window shows a
-- proposal other than the one it showed last (in place of it, popping up after it hid, the first), Run (and /wk yes)
-- waits SETTLE seconds: a click meant for the one before never runs one the player has not seen; only the player's
-- Next skips the wait. No step is left out: steps that need more room than the window has (about half the screen)
-- scroll with the wheel, never past a line not drawn yet, and Run (and /wk yes) stays off until the last line has been
-- in the window; a line too long for the screen (the window would go past its edge) is never seen whole: Run stays off,
-- the player can only decline it. Every way to run one goes by UI.Ready: the button, /wk yes, /wk yes <n> (another
-- than the one in front comes to the front, with the wait) and the key binding; while the game's interface is hidden
-- (Alt+Z) nothing counts as seen, and the wait starts again when it shows. Each counts only from the player's hand:
-- Run's click with the mouse on it (S.Pointed), /wk yes typed in a chat box, the key bound to Run held (Window.lua); a
-- click from Lua or a macro is refused, and each draw checks the window and Run are as drawn last (Placed: a script
-- moved, hid or resized them: put back, the wait again). A step whose preview has tokens (its spec's links = true:
-- the lines it escaped, step.linked) shows the client's links for them, linkified when drawn (every second: an item loaded
-- meanwhile becomes its link), and the player can hover them for their tooltip. Nothing shows over it: it is in the
-- tooltip strata, raised above everything else there at each draw, solid; what shows the agent's words at once (the
-- guide's highlights and notes) is in that strata too, at a low level it never raises, and /wk's window is in the dialog
-- strata. Only the tooltip of a link the player hovers in it (and the item comparison beside it) goes over it. That is
-- against what the agent controls through capabilities, not against an addon's code: loaded code can do all the core
-- can (the gate there is the player's approval of what loads). Over the game's own dialogs (StaticPopup: resurrect,
-- summon, invites, a blocked action...: a column in the top middle of the screen) it never stays: its place is right of
-- that column, under the minimap (or where the player dragged it), and while one of them shows where it is, it moves
-- aside (right of them, left, or under them: where it covers least), back when they go; each move is a wait again.
local _, ns = ...
local Kit, L, UI = ns.Kit, ns.L, ns.UI
local S, C = UI.Skin, UI.Skin.C
-- kept at load (Skin.lua): a later /run that replaces them changes nothing
local Pointed, M = S.Pointed, ns.Methods
local abs, pcallF = math.abs, pcall

local W, SETTLE, WHEEL = 400, 1, 3
local LEVEL = 10                        -- its level at first: above the guide's frames (the same strata, level 1)
local COLUMN, GAP, TOPS = 210, 16, 240  -- half the game's widest dialog (420, centred), the gap to them, room for the minimap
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
local moved                             -- a draw found the window or Run not as drawn last, and put them back

-- the screen's height, and the room for the steps' lines: about half of it
local function Screen()
	local h = UIParent and UIParent:GetHeight() or 0
	return h >= 400 and h or 768
end

local function Room()
	return math.floor(Screen() * 0.55)
end

local function ScreenWidth()
	local w = UIParent and UIParent:GetWidth() or 0
	return w >= 640 and w or 1024
end

-- the game's dialogs that show (StaticPopup1-4, and the special ones in their column: ready check, role check...):
-- their rects { left, bottom, right, top } in UIParent's units, in `popups` (kept, not made again each draw)
local popups, npop = {}, 0
local function Secret(v) return issecretvalue ~= nil and issecretvalue(v) end
local function AddPopup(d)
	if type(d) ~= "table" or d == f or not d.GetRect or not d:IsVisible() then return end
	local l, b, w, h = d:GetRect()
	if not (l and b and w and h) or Secret(l) or Secret(b) or Secret(w) or Secret(h) then return end
	local k = d.GetEffectiveScale and d:GetEffectiveScale() / UIParent:GetEffectiveScale() or 1
	npop = npop + 1
	local r = popups[npop] or {}
	popups[npop] = r
	r[1], r[2], r[3], r[4] = l * k, b * k, (l + w) * k, (b + h) * k
end
local function Popups()
	npop = 0
	if StaticPopup_ForEachShownDialog then pcall(StaticPopup_ForEachShownDialog, AddPopup) end
	for i = 1, STATICPOPUP_NUMDIALOGS or 4 do AddPopup(_G["StaticPopup" .. i]) end   -- (twice: no harm)
	return npop
end

-- the window at left, top (UIParent's bottom left), h high, kept on the screen
local function Clamp(l, t, h)
	return math.max(0, math.min(l, ScreenWidth() - W)), math.min(Screen(), math.max(t, h))
end

-- how much of the game's dialogs the window would cover there
local function Covers(l, t, h)
	local area = 0
	for i = 1, npop do
		local r = popups[i]
		local x = math.min(l + W, r[3]) - math.max(l, r[1])
		local y = math.min(t, r[4]) - math.max(t - h, r[2])
		if x > 0 and y > 0 then area = area + x * y end
	end
	return area
end

-- where the window goes, h high: its own place (where the player dragged it, else right of the dialogs' column, under
-- the minimap); while a game's dialog shows there, aside: right of them, left of them or under them, where it covers
-- least
local function Where(h)
	local pos = ns.db and type(ns.db.pos) == "table" and ns.db.pos.proposal
	local l, t
	if type(pos) == "table" and tonumber(pos[1]) and tonumber(pos[2]) then
		l, t = Clamp(pos[1], pos[2], h)
	else
		l, t = Clamp(ScreenWidth() / 2 + COLUMN + GAP, Screen() - TOPS, h)
	end
	if Popups() == 0 then return l, t end
	local best = Covers(l, t, h)
	if best == 0 then return l, t end
	local left, bottom, right = math.huge, math.huge, -math.huge
	for i = 1, npop do
		local r = popups[i]
		left, bottom, right = math.min(left, r[1]), math.min(bottom, r[2]), math.max(right, r[3])
	end
	local tries = { right + GAP, t, left - GAP - W, t, l, bottom - GAP }
	local bl, bt = l, t
	for i = 1, #tries, 2 do
		local x, y = Clamp(tries[i], tries[i + 1], h)
		local c = Covers(x, y, h)
		if c < best then best, bl, bt = c, x, y end
	end
	return bl, bt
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
	f:SetFrameLevel(LEVEL)
	function f:Moved(pos)                         -- the player dragged it: its place now (S.Panel kept it)
		f:ClearAllPoints()
		f:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", pos[1], pos[2])
		f.l, f.t = pos[1], pos[2]
	end
	if type(StaticPopup_SetUpPosition) == "function" then   -- a game's dialog shows: aside at once, not at the next tick
		hooksecurefunc("StaticPopup_SetUpPosition", function() C_Timer.After(0, UI.TickProposal) end)
	end
	f.pool, f.used = {}, 0
	S.Hyperlinks(f)
	f.run = S.Button(f, L.RUN, true, function(b)
		if not shown then return end
		if not Pointed(b) then return ns.Say(L.BY_HAND) end
		moved = nil
		if not UI.Ready(shown) then return ns.Act("run", shown) end
		if moved then ns.Say(L.RUN_MOVED) end
	end)
	f.run.w0, f.run.h0 = f.run:GetWidth(), f.run:GetHeight()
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

-- the window and Run as drawn last: its one anchor (f.l, f.t on UIParent), Run's on it, their parents, sizes, scale,
-- strata, opacity (whole) and Run's click area (no insets). Each draw (and so Run, /wk yes, the key: UI.Ready draws)
-- checks them with the frames' own methods (ns.Methods): one a script changed (moved Run under the cursor, made the
-- window see-through, smaller, scaled) is put back, with the wait again, and that run does not happen
local function Is(fn, frame, ...)
	if not fn then return nil end
	local r = { pcallF(fn, frame, ...) }
	if not r[1] then return nil end
	return unpack(r, 2)
end
local function Near(a, b) return type(a) == "number" and type(b) == "number" and abs(a - b) < 0.01 end
local function Anchored(frame, point, to, rel, x, y)
	if not (M.GetNumPoints and M.GetPoint) then return true end   -- (a client without them: nothing to check)
	if Is(M.GetNumPoints, frame) ~= 1 then return false end
	local p, t, r, px, py = Is(M.GetPoint, frame, 1)
	return p == point and t == to and r == rel and Near(px, x) and Near(py, y)
end
local function Is1(fn, frame)                     -- (a method the client does not have: nothing to check)
	return not fn or Near(Is(fn, frame), 1)
end
local function Whole(frame)
	return Is1(M.GetScale, frame) and Is1(M.GetAlpha, frame) and Is1(M.GetEffectiveAlpha, frame)
end
local function Placed()
	local r = f.run
	if f.moving then return true end                 -- (the player drags it: OnDragStop places it)
	if M.GetParent and (Is(M.GetParent, f) ~= UIParent or Is(M.GetParent, r) ~= f) then return false end
	if not Anchored(f, "TOPLEFT", UIParent, "BOTTOMLEFT", f.l, f.t) then return false end
	if not Anchored(r, "BOTTOMRIGHT", f, "BOTTOMRIGHT", -14, 12) then return false end
	if not (Near(Is(M.GetWidth, f), W) and Near(Is(M.GetHeight, f), f.drawnH)) then return false end
	if not (Near(Is(M.GetWidth, r), r.w0) and Near(Is(M.GetHeight, r), r.h0)) then return false end
	if not (Whole(f) and Whole(r)) then return false end
	if M.GetEffectiveScale and not Near(Is(M.GetEffectiveScale, f), Is(M.GetEffectiveScale, UIParent)) then
		return false
	end
	if M.GetFrameStrata and Is(M.GetFrameStrata, f) ~= "TOOLTIP" then return false end
	local a, b, c, d = Is(M.GetHitRectInsets, r)
	if M.GetHitRectInsets and not (Near(a, 0) and Near(b, 0) and Near(c, 0) and Near(d, 0)) then return false end
	return true
end
local function Put()                               -- back as drawn
	local r = f.run
	pcallF(M.SetParent, f, UIParent)
	pcallF(M.SetParent, r, f)
	pcallF(M.ClearAllPoints, f)
	pcallF(M.SetPoint, f, "TOPLEFT", UIParent, "BOTTOMLEFT", f.l, f.t)
	pcallF(M.ClearAllPoints, r)
	pcallF(M.SetPoint, r, "BOTTOMRIGHT", f, "BOTTOMRIGHT", -14, 12)
	pcallF(M.SetWidth, f, W)
	pcallF(M.SetHeight, f, f.drawnH)
	pcallF(M.SetSize, r, r.w0, r.h0)
	for _, x in ipairs({ f, r }) do
		pcallF(M.SetScale, x, 1)
		pcallF(M.SetAlpha, x, 1)
	end
	pcallF(M.SetHitRectInsets, r, 0, 0, 0, 0)
	f:SetFrameStrata("TOOLTIP")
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
	local tip = GameTooltip                       -- (the owner first: IsShown may be secret in combat)
	local owner = tip and tip.GetOwner and tip.Raise and tip:GetOwner()
	if owner and not Secret(owner) and owner == f then
		local on = tip:IsShown()
		if not Secret(on) and on then
			tip:Raise()
			for _, c in ipairs(type(tip.shoppingTooltips) == "table" and tip.shoppingTooltips or {}) do  -- the comparison
				local up = c.Raise and c:IsShown()
				if not Secret(up) and up then c:Raise() end
			end
		end
	end
	if shown ~= drawn then                        -- another one, the window open or not: from its first line, and a wait
		if not chosen then                            -- (the first of the session too)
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
				if f.y + TAIL > Screen() then tall[shown], p.tall = true, true end   -- (alone on its page, and still past the edge)
				last = n
			end
		end
		if n > last then break end
	end
	f.last, f.total = last, total
	if last >= total and inView and not tall[shown] then seen[shown] = true end
	if top > 1 or last < total then                   -- more than the room: the same height on every page
		f.y = math.max(f.y, y0 + room)
		Line(L.STEP_PAGE:format(top, last, total) .. ((seen[shown] or tall[shown]) and "" or (" · " .. L.STEP_UNSEEN)),
			C.muted, 12)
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
	local keys, untaken = UI.RunKeyText()          -- the key bound to Run (one a macro bound: not taken)
	if keys then Line(L.RUN_KEY:format(keys), untaken and C.amber or C.muted) end
	for i = f.used + 1, #f.pool do f.pool[i]:Hide() end
	local h = f.y + 48
	if f.l and f.drawnH and not Placed() then         -- a script changed it since the last draw: back, and the wait again
		moved, shownAt = true, GetTime()
		C_Timer.After(SETTLE + 0.05, UI.TickProposal)
		Put()
	end
	f:SetHeight(h)
	f.drawnH = h
	local l, t = Where(h)
	if not f.moving and (l ~= f.l or t ~= f.t) then
		if f.l and f:IsShown() then                   -- moved under the cursor, or away from it: the wait again
			shownAt = GetTime()
			C_Timer.After(SETTLE + 0.05, UI.TickProposal)
		end
		f:ClearAllPoints()
		f:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", l, t)
		f.l, f.t = l, t
	end
	S.Enable(f.run, not why and GetTime() - shownAt >= SETTLE and seen[shown])   -- (UI.Settling, the frame shown)
	f.next:SetShown(#list > 1)
	if not f:IsShown() then f:Show() end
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
