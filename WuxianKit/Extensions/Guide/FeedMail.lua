-- 界面树的信箱 (the UI tree's mailbox): T:Panel("MailFrame") - the inbox, the letter open, the last take - and the
-- hooks that read it again. Moved out of Adapters.lua as it was (K4c step 0); the mailbox's adapter (an inbox line, an
-- attachment) stays there. The readers it shares are T.Feed (Adapters.lua).
WuxianKit:Extension("guide")                 -- (its window: run alone, as a hot reload runs it, what it hears
local T = WuxianKit.UITree                   -- takes the place of what it heard before)
local F = T.Feed
local Plain, Shown, Num = F.Plain, F.Shown, F.Num
local Again, Now, Hear = F.Again, F.Now, F.Hear

-- the mailbox's own state: the inbox (how many letters, the page), the letter open, and the last take. A take starts
-- when the game is asked for it (an attachment clicked: TakeInboxItem; the money: TakeInboxMoney; a letter
-- shift-clicked in the inbox: AutoLootMailItem; for a letter with COD after its popup's yes) and is done when the mail
-- shows it gone: that slot empty or holding something else, the money 0, the letter emptied, or the inbox a letter
-- shorter (a letter emptied of all is deleted, and the next ones move up: its number then names another). A red line
-- while taking: failed; another asked for before it ends: done and partial when some of it went, else stopped. Seen in
-- the game: the slot empties 0.4 s after the click, a letter's last item closes it and 0.4 s later the inbox is one
-- shorter. n counts up for the session
local take, takes = false, 0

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

-- the take as the mail shows it now: done once it is gone
local function TakeRead()
	if not take or take.ended then return end
	local inbox = Inbox()
	local gone = inbox and take.inbox and inbox < take.inbox
	if not gone then
		local money, _, items = Header(take.mail)
		if take.slot then
			local id, count = Attached(take.mail, take.slot)
			gone = id ~= take.itemID or count ~= take.count
		elseif take.whole then
			gone = money == nil or (money == 0 and items == 0)
		else
			gone = money == nil or money == 0
		end
	end
	if gone then take.phase, take.ended = "done", true end
end

-- a take asked for while the last is still taking (seen in the game: a letter shift-clicked twice, the first stopped
-- after one item): the last ends first, as its own change (done when the mail shows it gone by now). Something of it
-- gone from the letter: done, partial; nothing: stopped
local function Taking(fields, by)
	if take and not take.ended then
		TakeRead()
		if not take.ended then
			local money, _, items = Header(take.mail)
			local some = take.whole and ((items or 0) < (take.attachments or 0) or (money or 0) < (take.money or 0))
			take.phase, take.ended, take.partial = some and "done" or "stopped", true, some or nil
		end
		Now(by)
	end
	takes = takes + 1
	take = fields
	take.n, take.phase, take.inbox = takes, "taking", Inbox()
	Again(by)
end

local function TakeState()
	if not take then return nil end
	local copy = {}
	for k, v in pairs(take) do
		if k ~= "inbox" then copy[k] = v end
	end
	return copy
end

local hookedMail = false
local function HookMail()
	if hookedMail then return end
	hookedMail = true
	if type(TakeInboxItem) == "function" then
		hooksecurefunc("TakeInboxItem", function(mail, slot)
			local id, count = Attached(mail, slot)
			Taking({ mail = Num(mail), slot = Num(slot), itemID = id, count = count }, "TakeInboxItem")
		end)
	end
	if type(TakeInboxMoney) == "function" then
		hooksecurefunc("TakeInboxMoney", function(mail)
			local money = Header(mail)
			Taking({ mail = Num(mail), money = money }, "TakeInboxMoney")
		end)
	end
	if type(AutoLootMailItem) == "function" then
		hooksecurefunc("AutoLootMailItem", function(mail)
			local money, _, items = Header(mail)
			Taking({ mail = Num(mail), whole = true, attachments = items, money = money }, "AutoLootMailItem")
		end)
	end
	-- the letter open drawn again (its attachments, its money): read on the next frame
	if OpenMailFrame and type(OpenMailFrame.Update) == "function" then
		hooksecurefunc(OpenMailFrame, "Update", function() Again("OpenMailFrame:Update") end)
	end
end
Hear("MAIL_SHOW", function() HookMail() end)
-- the server's answer (MAIL_SUCCESS) and the inbox drawn again: read at once (Hear)
Hear("MAIL_SUCCESS", function() end)
Hear("MAIL_INBOX_UPDATE", function() end)
Hear("MAIL_CLOSED", function() take = false end)
T:On("message", function(item)
	if not take or take.ended or type(item) ~= "table" or item.level ~= "error" then return end
	take.phase, take.ended, take.reason = "failed", true, item.text
	Now("UI_ERROR_MESSAGE")
end, true)                                          -- passive: read while its window is open (T.PanelOpen)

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
	TakeRead()
	st.take = TakeState()
	return st
end)
