-- 界面树的信箱 (the UI tree's mailbox): T:Panel("MailFrame") - the inbox, the letter open, the last take - and the
-- hooks that read it again. The take is a machine of the core, guide.take (sm.guide.take), written with the guide's
-- effects helper (Effects.lua, k4c.md 3); the mailbox's adapter (an inbox line, an attachment) stays in Adapters.lua.
-- The readers it shares are T.Feed (Adapters.lua).
WuxianKit:Extension("guide")                 -- (its window: run alone, as a hot reload runs it, what it hears
local _, ns = ...                            -- takes the place of what it heard before)
local T = WuxianKit.UITree
local E = T.Effects
local F = T.Feed
local Plain, Shown, Num = F.Plain, F.Shown, F.Num
local Hear = F.Hear

local L = WuxianKit:Words {
	zhCN = { TAKE = "信箱收取" },
	enUS = { TAKE = "Mailbox take" },
}

local function Inbox()
	if type(GetInboxNumItems) ~= "function" then return nil end
	local n, total = GetInboxNumItems()
	return Num(n), Num(total)
end

local function Attached(mail, slot)
	if type(GetInboxItem) ~= "function" then return nil end
	local ok, name, itemID, _, count = pcall(GetInboxItem, mail, slot)
	if not ok or not Plain(name) or not name then return nil end
	return Num(itemID), Num(count)
end

local function Header(mail)
	if type(GetInboxHeaderInfo) ~= "function" then return nil end
	local ok, _, _, _, _, money, cod, _, items = pcall(GetInboxHeaderInfo, mail)
	if not ok then return nil end
	return Num(money) or 0, Num(cod) or 0, Num(items) or 0
end

-- whether the take (m.data: what the hook knew) is gone from the mail now: that slot empty or holding something else,
-- the money 0, the letter emptied, or the inbox a letter shorter (a letter emptied of all is deleted, and the next ones
-- move up: its number then names another)
local function Gone(d)
	local inbox = Inbox()
	if inbox and d.inbox and inbox < d.inbox then return true end
	local money, _, items = Header(d.mail)
	if d.slot then
		local id, count = Attached(d.mail, d.slot)
		return id ~= d.itemID or count ~= d.count
	elseif d.whole then
		return money == nil or (money == 0 and items == 0)
	end
	return money == nil or money == 0
end

-- guide.take: one take, from the game asked for it (an attachment clicked: TakeInboxItem; the money: TakeInboxMoney; a
-- letter shift-clicked in the inbox: AutoLootMailItem; for a letter with COD after its popup's yes) until the mail
-- shows it gone (done). A red line while taking: failed, reason refused. Another asked for before it ends (seen in the
-- game: a letter shift-clicked twice, the first stopped after one item): done when it is gone by now; some of a whole
-- letter gone: done, partial; nothing: stopped (failed, reason preempted). The mailbox closed: cancelled, forgotten.
-- Seen in the game: the slot empties 0.4 s after the click, a letter's last item closes it and 0.4 s later the inbox
-- is one shorter. Every read of the window looks (E.Project with look: the letter hiding is what tells it, often)
local Take = E.Define("take", {
	title = L"TAKE",
	window = "MailFrame", key = "take",
	fields = { "mail", "slot", "itemID", "count", "money", "whole", "attachments" },
	refused = { "taking" },
	doc = "a take from the mailbox (an attachment, the money, a whole letter shift-clicked): pub mail, slot, itemID, "
		.. "count, money, whole, attachments as the hook saw them; done once the mail shows it gone (result.partial: a "
		.. "whole letter stopped part way by the next take), failed refused on a red line (pub.reason), failed "
		.. "preempted when the next take came first, cancelled when the mailbox closed",
	preempt = function(m)
		local d = m.data
		if Gone(d) then return "done" end
		local money, _, items = Header(d.mail)
		if d.whole and ((items or 0) < (d.attachments or 0) or (money or 0) < (d.money or 0)) then return "partial" end
		return "stopped"
	end,
	initial = "taking",
	states = {
		taking = { on = { look = function(m) if Gone(m.data) then m:Done() end end } },
	},
})

-- the hooks: made once for the UI session (a hook stays through a hot reload: made again, each click would begin two
-- takes, the second preempting the first), they call the feed of the last load (keep.mail)
local function Begin(fields, by)
	fields.inbox = Inbox()                              -- (m.data only: the inbox before the game moves on)
	E.Begin(Take, fields, by, true)
end
local keep = ns.guideKeep or {}
ns.guideKeep = keep
keep.mail = { Begin = Begin, Attached = Attached, Header = Header, Again = F.Again }

local function HookMail()
	if keep.mailHooked then return end
	keep.mailHooked = true
	local function Feed() return keep.mail end
	if type(TakeInboxItem) == "function" then
		hooksecurefunc("TakeInboxItem", function(mail, slot)
			local f = Feed()
			local id, count = f.Attached(mail, slot)
			f.Begin({ mail = Num(mail), slot = Num(slot), itemID = id, count = count }, "TakeInboxItem")
		end)
	end
	if type(TakeInboxMoney) == "function" then
		hooksecurefunc("TakeInboxMoney", function(mail)
			local f = Feed()
			f.Begin({ mail = Num(mail), money = (f.Header(mail)) }, "TakeInboxMoney")
		end)
	end
	if type(AutoLootMailItem) == "function" then
		hooksecurefunc("AutoLootMailItem", function(mail)
			local f = Feed()
			local money, _, items = f.Header(mail)
			f.Begin({ mail = Num(mail), whole = true, attachments = items, money = money }, "AutoLootMailItem")
		end)
	end
	-- the letter open drawn again (its attachments, its money): read on the next frame
	if OpenMailFrame and type(OpenMailFrame.Update) == "function" then
		hooksecurefunc(OpenMailFrame, "Update", function() Feed().Again("OpenMailFrame:Update") end)
	end
end
Hear("MAIL_SHOW", function() HookMail() end)
-- the server's answer (MAIL_SUCCESS) and the inbox drawn again: read at once (Hear), the read looks. MAIL_CLOSED is
-- the helper's too (the take cancelled and forgotten, heard first: defined above)
Hear("MAIL_SUCCESS", function() end)
Hear("MAIL_INBOX_UPDATE", function() end)
Hear("MAIL_CLOSED", function() end)

T:Panel("MailFrame", function()
	HookMail()
	local st = {}
	local n, total = Inbox()
	st.inbox, st.total = n, total
	if InboxFrame and Plain(InboxFrame.pageNum) then st.page = Num(InboxFrame.pageNum) end
	local id = InboxFrame and InboxFrame.openMailID
	if Shown(OpenMailFrame) and Num(id) then
		local money, cod, items = Header(id)
		st.open = { mail = id, attachments = items, money = money and money > 0 and money or nil,
			cod = cod and cod > 0 and cod or nil }
	end
	E.Project(Take, st, true)
	return st
end)
