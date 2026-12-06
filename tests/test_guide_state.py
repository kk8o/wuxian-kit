"""界面树的状态槽 (State.lua, part of 界面指引) under Lua 5.1 in the mock client: the seven slots (soft, interaction,
windows, menu, popup, focus, cursor) moved by their events and hooks, each change one item of the numbered stream
(T:Changes); what is read at login without a change recorded; a load-on-demand panel hooked when its addon loads; tabs;
T.WindowInfo and T:Window; guide.state; the guide turned off and on again."""
import unittest

from kitmock import Session, lupa, py

# registered windows (UIPanelWindows, UISpecialFrames, a bag), a panel with three tabs and two edit boxes, the four
# confirm dialogs, a menu manager that keeps the menu it opened, the unit "npc" and what the game marks for interacting
SETUP = rb"""
UIParent:SetSize(1024, 768)
-- the player (what Orgrimmar answered in the game: facing 4.402, UnitPosition 1666.5, -4454.7, 0, 1), on the move
function GetPlayerFacing() return 4.402202129364 end
function UnitPosition() return 1666.5, -4454.7001953125, 0, 1 end
function GetUnitSpeed() return 7, 7, 4.5, 4.7 end
function IsMounted() return false end
function IsFlying() return false end
function IsSwimming() return false end
UIPanelWindows = { MerchantFrame = { area = "left" }, GossipFrame = { area = "left" }, CharacterFrame = { area = "left" } }
UISpecialFrames = { "SpecialFrame" }
local function window(name)
	local f = CreateFrame("Frame", name, UIParent)
	f:SetSize(300, 400)
	f:Hide()
	return f
end
for _, n in ipairs({ "MerchantFrame", "GossipFrame", "CharacterFrame", "SpecialFrame", "ContainerFrame1", "LooseFrame" }) do
	window(n)
end
CharacterFrame.numTabs, CharacterFrame.selectedTab = 3, 1
for i, text in ipairs({ "Character", "|cffffd100Reputation|r", "" }) do
	CreateFrame("Button", "CharacterFrameTab" .. i, CharacterFrame):SetText(text)
end
-- edit boxes: SetFocus tells OnEditFocusGained and takes the keyboard (the mock's ClearFocus tells OnEditFocusLost)
local function focusable(box)
	box.SetFocus = function(self)
		self.focus, __focus = true, self
		if self.scripts.OnEditFocusGained then self.scripts.OnEditFocusGained(self) end
	end
	local clear = box.ClearFocus
	box.ClearFocus = function(self)
		if __focus == self then __focus = nil end
		clear(self)
	end
	return box
end
CharacterFrame.Search = focusable(CreateFrame("EditBox", nil, CharacterFrame))
local inset = CreateFrame("Frame", nil, CharacterFrame)
Note = focusable(CreateFrame("EditBox", nil, inset))
focusable(CreateFrame("EditBox", "ChatFrame1EditBox", UIParent))           -- the chat's: in no window
for i = 1, 4 do
	local p = CreateFrame("Frame", "StaticPopup" .. i, UIParent)
	p.text = p:CreateFontString()
	p:Hide()
end
__menuFrame = CreateFrame("Frame", nil, nil)
__menuFrame:SetSize(120, 80)
__menuFrame:Hide()
__mgr = {}
function __mgr:OpenMenu() __menuFrame:Show() self.open = __menuFrame end
function __mgr:OpenContextMenu() __menuFrame:Show() self.open = __menuFrame end
function __mgr:CloseMenu() __menuFrame:Hide() self.open = nil end
function __mgr:CloseMenus() __menuFrame:Hide() self.open = nil end
function __mgr:GetOpenMenu() return self.open end
Menu = { GetManager = function() return __mgr end }
__npc, __near = nil, nil
local name, guid = UnitName, UnitGUID
function UnitExists(u) return u == "softinteract" and __near ~= nil end
function UnitName(u)
	if u == "npc" then return __npc and __npc.name end
	if u == "softinteract" then return __near and __near.name end
	return name(u)
end
function UnitGUID(u)
	if u == "npc" then return __npc and __npc.guid end
	if u == "softinteract" then return __near and __near.guid end
	return guid(u)
end
function SetUnitCursorTexture(tex, u) tex.GetTexture = function() return __near and __near.icon end return __near ~= nil end
"""

VENDOR = b"__npc = { name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0' }"
VENDOR_UNIT = {"guid": "Creature-0-59708-1-4576511-6929-1D05A4ACF0", "name": "Innkeeper Gryshka", "kind": "npc", "id": 6929}


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class State(unittest.TestCase):
    def start(self, before=b""):
        s = Session(self)
        s.lua.execute(SETUP)
        if before:
            s.lua.execute(before)
        # an app hears ui:*: the stream records (test_guide_recording has it not recording)
        s.lua.execute(b"WuxianKit.UITree:On('*', function() end)")
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def state(self, s):
        s.frame()                                       # (K4b: a wake is read at the frame's end)
        return py(s.lua.eval(b"WuxianKit.UITree:State()"))

    def slot(self, s, name):
        v = self.state(s)[name]
        return [] if v == {} else v

    def changes(self, s, since=0, slots=None, by=False):
        """the items after since, without seq and t; without by unless asked (test_what_moved_a_slot checks it)"""
        arg = "nil" if slots is None else "{ " + ", ".join(repr(x) for x in slots) + " }"
        s.frame()                                       # (K4b: a wake is read at the frame's end)
        items = py(s.lua.eval(f"WuxianKit.UITree:Changes({since}, {arg}).items".encode())) or []
        drop = ("seq", "t") if by else ("seq", "t", "by")
        return [{k: v for k, v in i.items() if k not in drop} for i in items]

    def seq(self, s):
        return py(s.lua.eval(b"WuxianKit.UITree.seq"))

    def info(self, s, frame):
        return py(s.lua.eval(f"WuxianKit.UITree.WindowInfo({frame})".encode()))

    def test_soft(self):
        s = self.start()
        self.assertIs(self.slot(s, "soft"), False)
        s.lua.execute(b"__near = { name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0', "
                      b"icon = 'Cursor Cursor_UnablePickup_32' }")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")                                      # the same again: no change
        near = {"name": "Innkeeper Gryshka", "kind": "npc", "id": 6929, "cursor": "Pickup"}
        self.assertEqual(self.slot(s, "soft"), dict(near, ready=False))
        self.assertEqual(py(s.lua.eval(b"WuxianKit.UITree:Soft()")), dict(near, ready=False))
        s.lua.execute(b"__near.icon = 'Cursor Cursor_Pickup_32'")                     # grey turns lit
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        s.frame()                                                                   # (read at the frame's end)
        s.lua.execute(b"__near = nil")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        self.assertEqual(self.changes(s), [
            {"slot": "soft", "from": False, "to": dict(near, ready=False)},
            {"slot": "soft", "from": dict(near, ready=False), "to": dict(near, ready=True)},
            {"slot": "soft", "from": dict(near, ready=True), "to": False}])

    def test_soft_turning_lit_with_no_event(self):
        # (K4b) the icon turning lit (the player walked up close) comes with no event: while recorded the soft target is
        # read again every 0.2 s, and the change is heard by that read
        s = self.start()
        s.lua.execute(b"__near = { name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0', "
                      b"icon = 'Cursor Cursor_UnablePickup_32' }")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        near = {"name": "Innkeeper Gryshka", "kind": "npc", "id": 6929, "cursor": "Pickup"}
        self.assertEqual(self.slot(s, "soft"), dict(near, ready=False))
        since = self.seq(s)
        s.lua.execute(b"__near.icon = 'Cursor Cursor_Pickup_32'")                     # no event
        s.run(0.25)
        self.assertEqual(self.changes(s, since, by=True), [
            {"slot": "soft", "from": dict(near, ready=False), "to": dict(near, ready=True), "by": "every"}])

    def test_interaction(self):
        s = self.start()
        s.lua.execute(VENDOR)
        # (K4b: read of the game, IsInteractingWithNpcOfType - __interaction here -, no longer the event's code)
        s.lua.execute(b"__interaction = 3")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 3)                          # gossip first, then the goods
        s.frame()
        s.lua.execute(b"__interaction = 5")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 5)
        gossip = {"type": "Gossip", "code": 3, "unit": VENDOR_UNIT}
        merchant = {"type": "Merchant", "code": 5, "unit": VENDOR_UNIT}
        self.assertEqual(self.slot(s, "interaction"), merchant)
        self.assertEqual(py(s.lua.eval(b"WuxianKit.UITree:Interaction()")), merchant)
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 3)                          # the old one's end ends nothing
        self.assertEqual(self.slot(s, "interaction"), merchant)
        s.lua.execute(b"__interaction = nil")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5)
        self.assertIs(self.slot(s, "interaction"), False)
        self.assertEqual(self.changes(s, slots=["interaction"]), [
            {"slot": "interaction", "from": False, "to": gossip},
            {"slot": "interaction", "from": gossip, "to": merchant},
            {"slot": "interaction", "from": merchant, "to": False}])
        # a thing of the world (a mailbox): what the unit "npc" says of it; a name the game keeps secret
        s.lua.execute(b"__npc = { name = '<secret>m', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0' } "
                      b"__interaction = 17")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 17)
        self.assertEqual(self.slot(s, "interaction"), {"type": "MailInfo", "code": 17, "unit": {
            "guid": "GameObject-0-59708-1-4576511-173221-0005A4ACF0", "kind": "object", "id": 173221, "secret": True}})

    def test_what_moved_a_slot(self):
        """each change of a state slot says what moved it (by): an event's name or a hook's"""
        s = self.start()
        s.lua.execute(VENDOR + b" __interaction = 5")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 5)
        s.frame()                                                                   # (each read at its frame's end)
        s.lua.execute(b"MerchantFrame:Show()")
        s.frame()
        s.lua.execute(b"__mgr:OpenMenu()")
        s.frame()
        s.lua.execute(b"__mgr:CloseMenu()")
        s.frame()
        s.lua.execute(b"MerchantFrame:Hide()")
        s.frame()
        s.lua.execute(b"__interaction = nil")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5)
        # CloseMenu hides the menu before its own hook runs: the menu's OnHide is what moved the slot. (K4b: a window's
        # hook is named with its frame, as the kernel's probes name a hook)
        got = [(i["slot"], i.get("by")) for i in self.changes(s, by=True)]
        self.assertEqual(got, [("interaction", "PLAYER_INTERACTION_MANAGER_FRAME_SHOW"), ("windows", "MerchantFrame:OnShow"),
                               ("menu", "Menu.OpenMenu"), ("menu", "OnHide"), ("windows", "MerchantFrame:OnHide"),
                               ("interaction", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE")])

    def test_windows(self):
        s = self.start()
        self.assertEqual(self.slot(s, "windows"), [])
        s.lua.execute(b"MerchantFrame:Show() SpecialFrame:Show() ContainerFrame1:Show() LooseFrame:Show()")
        merchant = {"name": "MerchantFrame", "interaction": "Merchant", "area": "left", "esc": True}
        special = {"name": "SpecialFrame", "esc": True}
        bag = {"name": "ContainerFrame1", "esc": True}
        self.assertEqual(self.slot(s, "windows"), [merchant, special, bag])         # first opened first; LooseFrame is none
        s.lua.execute(b"SpecialFrame:Hide()")
        self.assertEqual(self.slot(s, "windows"), [merchant, bag])
        # only a parent hid (the whole UI put away): the window is still open
        s.lua.execute(b"MerchantFrame.scripts.OnHide(MerchantFrame)")
        self.assertEqual(self.slot(s, "windows"), [merchant, bag])
        s.lua.execute(b"MerchantFrame:Hide() ContainerFrame1:Hide()")
        self.assertEqual(self.changes(s), [
            {"slot": "windows", "from": False, "to": merchant, "name": "MerchantFrame"},
            {"slot": "windows", "from": False, "to": special, "name": "SpecialFrame"},
            {"slot": "windows", "from": False, "to": bag, "name": "ContainerFrame1"},
            {"slot": "windows", "from": special, "to": False, "name": "SpecialFrame"},
            {"slot": "windows", "from": merchant, "to": False, "name": "MerchantFrame"},
            {"slot": "windows", "from": bag, "to": False, "name": "ContainerFrame1"}])
        self.assertEqual(self.slot(s, "windows"), [])

    def test_tabs_and_window_info(self):
        s = self.start()
        s.lua.execute(b"CharacterFrame:Show()")
        first = {"name": "CharacterFrame", "area": "left", "esc": True, "tab": 1}
        self.assertEqual(self.slot(s, "windows"), [first])
        since = self.seq(s)
        s.lua.execute(b"PanelTemplates_SetTab(CharacterFrame, 2)")
        s.lua.execute(b"PanelTemplates_SetTab(CharacterFrame, 2)")                  # the same tab: no change
        s.lua.execute(b"PanelTemplates_SetTab(LooseFrame, 2)")                      # no registered window: none
        second = dict(first, tab=2)
        self.assertEqual(self.changes(s, since), [{"slot": "windows", "from": first, "to": second, "name": "CharacterFrame"}])
        self.assertEqual(self.info(s, "CharacterFrame"), {"area": "left", "esc": True, "tabs": {
            "selected": 2, "of": 3, "names": ["Character", "Reputation", False]}})
        # tab buttons kept in .Tabs; any frame, by itself or its name; no frame at all
        s.lua.execute(b"LooseFrame.selectedTab = nil "
                      b"LooseFrame.numTabs, LooseFrame.Tabs = 1, { CreateFrame('Button', nil, LooseFrame) } "
                      b"LooseFrame.Tabs[1]:SetText('Buy')")
        self.assertEqual(self.info(s, "LooseFrame"), {"esc": False, "tabs": {"selected": False, "of": 1, "names": ["Buy"]}})
        self.assertEqual(self.info(s, "'MerchantFrame'"), {"interaction": "Merchant", "area": "left", "esc": True})
        self.assertEqual(self.info(s, "StaticPopup1"), {"esc": True})
        self.assertIsNone(self.info(s, "nil"))
        # T:Window: a third party's panel, already open, joins the slot (a change) with what it was told
        s.lua.execute(b"LooseFrame:Show() WuxianKit.UITree:Window('LooseFrame', { interaction = 'Banker', esc = true })")
        self.assertEqual(self.info(s, "LooseFrame")["interaction"], "Banker")
        self.assertEqual(self.slot(s, "windows")[-1], {"name": "LooseFrame", "interaction": "Banker", "esc": True})
        self.assertEqual(self.changes(s, since)[-1]["to"], {"name": "LooseFrame", "interaction": "Banker", "esc": True})
        s.lua.execute(b"LooseFrame:Hide()")
        self.assertEqual(self.changes(s, since)[-1]["name"], "LooseFrame")
        self.assertIs(self.changes(s, since)[-1]["to"], False)

    def test_a_load_on_demand_panel(self):
        # the auction house is nil until its addon loads: hooked at ADDON_LOADED; open already then, it is a change
        s = self.start()
        s.lua.execute(b"AuctionHouseFrame = CreateFrame('Frame', 'AuctionHouseFrame', UIParent)")
        s.fire("ADDON_LOADED", "Blizzard_AuctionHouseUI")
        ah = {"name": "AuctionHouseFrame", "interaction": "Auctioneer", "esc": False}
        self.assertEqual(self.slot(s, "windows"), [ah])
        s.lua.execute(b"AuctionHouseFrame:Hide()")
        s.frame()
        s.lua.execute(b"ClassTrainerFrame = CreateFrame('Frame', 'ClassTrainerFrame', UIParent) ClassTrainerFrame:Hide()")
        s.fire("ADDON_LOADED", "Blizzard_TrainerUI")
        self.assertEqual(self.slot(s, "windows"), [])                               # hooked, not open
        s.lua.execute(b"ClassTrainerFrame:Show()")
        trainer = {"name": "ClassTrainerFrame", "interaction": "Trainer", "esc": False}
        self.assertEqual(self.changes(s), [
            {"slot": "windows", "from": False, "to": ah, "name": "AuctionHouseFrame"},
            {"slot": "windows", "from": ah, "to": False, "name": "AuctionHouseFrame"},
            {"slot": "windows", "from": False, "to": trainer, "name": "ClassTrainerFrame"}])

    def test_menu(self):
        s = self.start()
        s.lua.execute(b"__mgr:OpenMenu()")
        self.assertEqual(self.slot(s, "menu"), {"open": True})
        s.lua.execute(b"__mgr:OpenContextMenu()")                                   # open still: no change
        s.lua.execute(b"__mgr:CloseMenu()")
        self.assertIs(self.slot(s, "menu"), False)
        s.lua.execute(b"__mgr:OpenMenu()")
        s.frame()                                                                   # (read at the frame's end)
        s.lua.execute(b"__menuFrame:Hide()")                                        # gone without CloseMenu
        self.assertIs(self.slot(s, "menu"), False)
        s.lua.execute(b"__mgr:CloseMenus()")
        self.assertEqual(self.changes(s), [
            {"slot": "menu", "from": False, "to": {"open": True}},
            {"slot": "menu", "from": {"open": True}, "to": False},
            {"slot": "menu", "from": False, "to": {"open": True}},
            {"slot": "menu", "from": {"open": True}, "to": False}])
        # seen in the game: a click elsewhere closed the menu, the slot stayed open. Its holder hides (the menu itself
        # stays "shown") and the manager lets go of it only after: the slot reads again next frame
        s.lua.execute(b"__holder = CreateFrame('Frame', nil, UIParent) __menuFrame = CreateFrame('Frame', nil, __holder) "
                      b"__mgr:OpenMenu()")
        self.assertEqual(self.slot(s, "menu"), {"open": True})
        # the game tells a child's OnHide when its parent hides; the mock does not: told here
        s.lua.execute(b"__holder:Hide() __menuFrame.scripts.OnHide(__menuFrame)")
        self.assertIs(self.slot(s, "menu"), False)
        # let go of after the hook: (K4b) read at the frame's end only, so the open in between is never seen
        n = len(self.changes(s, slots=["menu"]))
        s.lua.execute(b"__holder:Show() __mgr:OpenMenu() __mgr.open = nil")
        s.run(0.05)
        self.assertIs(self.slot(s, "menu"), False)
        self.assertEqual(len(self.changes(s, slots=["menu"])), n)

    def test_popup(self):
        s = self.start()
        s.lua.execute(b"StaticPopup1.which = 'DELETE_ITEM' StaticPopup1.text:SetText('Delete |cffa335eeThunderfury|r?') "
                      b"StaticPopup1:Show()")
        delete = {"which": "DELETE_ITEM", "text": "Delete Thunderfury?"}
        self.assertEqual(self.slot(s, "popup"), delete)
        s.lua.execute(b"StaticPopup2.which = 'CONFIRM_LEARN_SPEC' StaticPopup2:Show()")   # the latest is on top
        learn = {"which": "CONFIRM_LEARN_SPEC"}
        self.assertEqual(self.slot(s, "popup"), learn)
        s.lua.execute(b"StaticPopup2:Hide()")
        self.assertEqual(self.slot(s, "popup"), delete)
        s.lua.execute(b"StaticPopup1.text:SetText('<secret>x') StaticPopup1:Hide()")
        s.frame()                                                                   # (read at the frame's end)
        s.lua.execute(b"StaticPopup1:Show()")
        s.frame()
        s.lua.execute(b"StaticPopup1:Hide()")
        self.assertIs(self.slot(s, "popup"), False)
        self.assertEqual(self.changes(s), [
            {"slot": "popup", "from": False, "to": delete},
            {"slot": "popup", "from": delete, "to": learn},
            {"slot": "popup", "from": learn, "to": delete},
            {"slot": "popup", "from": delete, "to": False},
            {"slot": "popup", "from": False, "to": {"which": "DELETE_ITEM", "secret": True}},
            {"slot": "popup", "from": {"which": "DELETE_ITEM", "secret": True}, "to": False}])

    def test_focus(self):
        s = self.start()
        s.lua.execute(b"CharacterFrame:Show()")                                     # its boxes are hooked now
        s.frame()                                                                   # (K4b: as it is read, a frame on)
        since = self.seq(s)
        s.lua.execute(b"CharacterFrame.Search:SetFocus()")
        s.run(0.1)                                                                  # read the frame after
        self.assertEqual(self.slot(s, "focus"), {"path": "CharacterFrame.Search"})
        s.lua.execute(b"Note:SetFocus() CharacterFrame.Search:ClearFocus()")       # the other one gained it first
        s.run(0.1)
        note = py(s.lua.eval(b"WuxianKit.UITree.state.focus.path"))
        self.assertRegex(note, r"^CharacterFrame\[\d+\]\[1\]$")                     # no name, no field: the nth child
        s.lua.execute(b"Note:ClearFocus()")
        s.run(0.1)
        self.assertIs(self.slot(s, "focus"), False)
        self.assertEqual(self.changes(s, since), [
            {"slot": "focus", "from": False, "to": {"path": "CharacterFrame.Search"}},
            {"slot": "focus", "from": {"path": "CharacterFrame.Search"}, "to": {"path": note}},
            {"slot": "focus", "from": {"path": note}, "to": False}])

    def test_focus_before_its_box_was_hooked(self):
        # (K4b) a window shown and its box focused in one frame: the box is hooked as the window is read (at the frame's
        # end), after it gained the focus; found focused then, it is read as if it had just gained it
        s = self.start()
        since = self.seq(s)
        s.lua.execute(b"CharacterFrame:Show() CharacterFrame.Search:SetFocus()")
        s.run(0.1)
        self.assertEqual(self.changes(s, since, slots=["focus"]),
                         [{"slot": "focus", "from": False, "to": {"path": "CharacterFrame.Search"}}])

    def test_focus_chat(self):
        """the chat's box is no window's, yet heard: the player pressed Enter"""
        s = self.start()
        since = self.seq(s)
        s.lua.execute(b"for i = 1, 10 do ChatFrame1EditBox:SetFocus() ChatFrame1EditBox:ClearFocus() end")
        s.run(0.1)                                                                  # in one frame, as at a login: none
        self.assertEqual(self.changes(s, since), [])
        s.lua.execute(b"ChatFrame1EditBox:SetFocus()")
        s.run(0.1)
        self.assertEqual(self.slot(s, "focus"), {"path": "ChatFrame1EditBox"})
        s.lua.execute(b"ChatFrame1EditBox:ClearFocus()")
        s.run(0.1)
        self.assertEqual(self.changes(s, since), [
            {"slot": "focus", "from": False, "to": {"path": "ChatFrame1EditBox"}},
            {"slot": "focus", "from": {"path": "ChatFrame1EditBox"}, "to": False}])

    def test_cursor(self):
        s = self.start()
        s.lua.execute(b"__cursor = { 'item', 2589, 'item:2589' }")
        s.fire("CURSOR_CHANGED")
        s.fire("CURSOR_CHANGED")                                                    # the same: no change
        self.assertEqual(self.slot(s, "cursor"), {"type": "item", "id": 2589})
        s.lua.execute(b"__cursor = { 'money', '<secret>5' }")
        s.fire("CURSOR_CHANGED")
        self.assertEqual(self.slot(s, "cursor"), {"type": "money", "secret": True})
        s.lua.execute(b"__cursor = nil")
        s.fire("CURSOR_CHANGED")
        self.assertEqual([(c["from"], c["to"]) for c in self.changes(s)], [
            (False, {"type": "item", "id": 2589}),
            ({"type": "item", "id": 2589}, {"type": "money", "secret": True}),
            ({"type": "money", "secret": True}, False)])

    def test_hover(self):
        # what the mouse is over, read only while the tree watches, once it stayed there 0.15 s
        s = self.start(b"Bag = CreateFrame('Button', 'BagSlot', ContainerFrame1) ContainerFrame1:Show()")
        s.lua.execute(b"__foci = { BagSlot }")
        s.run(1)
        self.assertIs(self.slot(s, "hover"), False)                                 # not watched: not read
        s.lua.execute(b"WuxianKit.UITree:Hold('test', true)")
        s.run(0.1)
        self.assertIs(self.slot(s, "hover"), False)                                 # not yet stayed
        s.run(0.3)
        hover = self.slot(s, "hover")
        self.assertEqual((hover["path"], hover["window"]), ("BagSlot", "ContainerFrame1"))
        self.assertRegex(hover["ref"], r"^ui:\d+$")
        s.lua.execute(b"__foci = { BagSlot }")
        s.run(1)
        self.assertEqual(len(self.changes(s, slots=["hover"])), 1)                  # still there: no change
        # passing over a frame quicker than that is not heard
        s.lua.execute(b"__foci = { ContainerFrame1 }")
        s.run(0.1)
        s.lua.execute(b"__foci = {}")
        s.run(1)
        self.assertEqual([(c["from"] and c["from"]["path"], c["to"]) for c in self.changes(s, slots=["hover"])][1:],
                         [("BagSlot", False)])
        s.lua.execute(b"__foci = { BagSlot }")
        s.run(1)
        s.lua.execute(b"WuxianKit.UITree:Hold('test', false)")
        s.run(0.2)
        self.assertIs(self.slot(s, "hover"), False)
        self.assertEqual(self.changes(s, slots=["hover"], by=True)[-1]["by"], "watch off")

    def test_tooltip(self):
        # what GameTooltip shows: its lines (a right side after a tab), read once it was set; hidden: false
        s = self.start(b"Bag = CreateFrame('Button', 'BagSlot', ContainerFrame1) ContainerFrame1:Show()")
        s.lua.execute(b"""
            Enum = Enum or {}
            Enum.TooltipDataType = { Item = 0, Spell = 1, Unit = 2 }
            __lines = {}
            for i = 1, 3 do
                _G['GameTooltipTextLeft' .. i] = CreateFrame('Frame'):CreateFontString()
                _G['GameTooltipTextRight' .. i] = CreateFrame('Frame'):CreateFontString()
            end
            function GameTooltip:NumLines() return #__lines end
            function GameTooltip:GetTooltipData() return self.data end
            function __tip(data, lines)
                __lines = lines
                for i = 1, 3 do
                    local l = lines[i] or {}
                    _G['GameTooltipTextLeft' .. i]:SetText(l[1])
                    _G['GameTooltipTextRight' .. i]:SetText(l[2])
                    if l[2] then _G['GameTooltipTextRight' .. i]:Show() else _G['GameTooltipTextRight' .. i]:Hide() end
                end
                GameTooltip:SetOwner(BagSlot)
                GameTooltip.data = data
                GameTooltip:Show()
            end
        """)
        s.lua.execute(b"__tip({ type = 0, id = 2589 }, { { '|cffffffffLinen Cloth|r' }, { 'Trade Goods' }, "
                      b"{ 'Sell Price:', '13c' } })")
        self.assertIs(self.slot(s, "tooltip"), False)                               # read once it stayed
        s.run(0.1)
        self.assertIs(self.slot(s, "tooltip"), False)
        s.run(0.1)
        tip = self.slot(s, "tooltip")
        self.assertEqual(len(tip.pop("rect")), 4)                                   # where it is, in pixels
        self.assertEqual(tip, {"owner": "BagSlot", "kind": "Item", "id": 2589,
                                                   "lines": ["Linen Cloth", "Trade Goods", "Sell Price:\t13c"]})
        s.lua.execute(b"GameTooltip:Hide()")
        self.assertIs(self.slot(s, "tooltip"), False)
        # swept over a crowd: a tooltip each frame, only the last one (it stayed) is a change; one shown and hidden
        # quicker than that is none
        for i in range(5):
            s.lua.execute(f"__tip({{ type = 2 }}, {{ {{ 'Player {i}' }} }})".encode())
            s.run(0.03)
        s.run(0.3)
        s.lua.execute(b"__tip({ type = 0, id = 1 }, { { 'Quick' } }) GameTooltip:Hide()")
        s.run(0.3)
        self.assertEqual([c["to"] and c["to"]["lines"] for c in self.changes(s, slots=["tooltip"])][2:],
                         [["Player 4"], False])                                 # Quick: only its hiding
        self.assertEqual([c["by"] for c in self.changes(s, slots=["tooltip"], by=True)][:2],
                         ["GameTooltip:Show", "GameTooltip:OnHide"])    # (K4b: the kernel's name of the hook)
        # swept over a bag: each item's tooltip hidden, then the next one's shown, in the same frame (seen in the game
        # 12-06: the OnHide's read on the next frame found the next one up and took it): only the last is a change
        before = len(self.changes(s, slots=["tooltip"]))
        for i in range(5):
            s.lua.execute(f"GameTooltip:Hide() __tip({{ type = 0, id = {10 + i} }}, {{ {{ 'Item {i}' }} }})".encode())
            s.run(0.05)
        s.run(0.3)
        swept = self.changes(s, slots=["tooltip"])[before:]
        self.assertEqual([c["to"] and c["to"]["lines"] for c in swept], [["Item 4"]])

    def test_read_at_login(self):
        # what is so when the UI loads is read, and no change is recorded for it
        s = self.start(VENDOR + b" __interaction = 5 MerchantFrame:Show() CharacterFrame:Show() "
                       b"__cursor = { 'item', 2589 } StaticPopup3.which = 'CAMP' StaticPopup3:Show() "
                       b"__focus = CharacterFrame.Search __menuFrame:Show() __mgr.open = __menuFrame "
                       b"__near = { name = 'Mailbox', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0', "
                       b"icon = 'Cursor Cursor_Mail_32' }")
        state = self.state(s)
        self.assertEqual(state, {
            "seq": 0, "soft": {"name": "Mailbox", "kind": "object", "id": 173221, "cursor": "Mail", "ready": True},
            "interaction": {"type": "Merchant", "code": 5, "unit": VENDOR_UNIT},
            "windows": [{"name": "CharacterFrame", "area": "left", "esc": True, "tab": 1},
                        {"name": "MerchantFrame", "interaction": "Merchant", "area": "left", "esc": True}],
            "menu": {"open": True}, "popup": {"which": "CAMP"}, "focus": {"path": "CharacterFrame.Search"},
            "cursor": {"type": "item", "id": 2589}, "hover": False, "tooltip": False})
        self.assertEqual(self.changes(s), [])
        # gossip goes on beside the merchant: the merchant wins whichever the game names first
        s.lua.execute(b"C_PlayerInteractionManager.IsInteractingWithNpcOfType = function(t) return t == 3 or t == 5 end")
        s.fire("PLAYER_ENTERING_WORLD")
        self.assertEqual(self.slot(s, "interaction")["type"], "Merchant")
        # what loaded open is heard from then on
        s.lua.execute(b"MerchantFrame:Hide()")
        self.assertEqual(self.changes(s)[-1]["name"], "MerchantFrame")

    def test_guide_state(self):
        s = self.start()
        s.lua.execute(b"MerchantFrame:Show()")
        answer = py(s.lua.eval(b"WuxianKit:Call('guide.state', {})"))
        me = answer.pop("player")
        self.assertEqual(answer, dict(self.state(s), seq=1))
        # the player, read now: the map's 0-100, facing in radians, the world's yards (as read in Orgrimmar)
        self.assertEqual(me, {"map": 2521, "zone": "Zephyr Isle", "x": 41.85, "y": 62.28, "facing": 4.402,
                              "world": {"x": 1666.5, "y": -4454.7, "map": 1}, "speed": 7.0, "moving": True,
                              "mounted": False, "flying": False, "swimming": False})
        # inside an instance the game hides some: they are left out, the rest stays
        s.lua.execute(b"function GetPlayerFacing() return nil end function UnitPosition() return nil end "
                      b"function IsInInstance() return true, 'party' end")
        me = py(s.lua.eval(b"WuxianKit.UITree:Player()"))
        self.assertEqual((me.get("facing"), me.get("world"), me["instance"], me["x"]), (None, None, "party", 41.85))
        tree = py(s.lua.eval(b"WuxianKit:Call('guide.tree', {})"))
        self.assertEqual(tree["player"]["instance"], "party")
        self.assertEqual(answer["windows"], [{"name": "MerchantFrame", "interaction": "Merchant", "area": "left", "esc": True}])
        self.assertIs(answer["popup"], False)
        ok, err = s.lua.eval(b"pcall(WuxianKit.Call, WuxianKit, 'guide.state', { x = 1 })")
        self.assertFalse(ok)
        self.assertIn("no argument x", err.decode())

    def test_turned_off_and_on(self):
        s = self.start()
        guide = s.ns[b"extensions"][b"guide"]
        s.ns[b"Disable"](guide)
        # while off nothing is heard: the hooks do nothing, the events do not come
        s.lua.execute(VENDOR + b" __interaction = 5 MerchantFrame:Show() __cursor = { 'item', 2589 }")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 5)
        s.fire("CURSOR_CHANGED")
        self.assertEqual(self.changes(s), [])
        self.assertEqual(self.slot(s, "windows"), [])
        ok, _ = s.lua.eval(b"pcall(WuxianKit.Call, WuxianKit, 'guide.state', {})")
        self.assertFalse(ok)                                                        # the capability is refused
        # on again: every slot read anew (no change recorded), and heard from then on
        s.ns[b"Enable"](guide)
        state = self.state(s)
        self.assertEqual((state["interaction"]["type"], state["windows"], state["cursor"]),
                         ("Merchant", [{"name": "MerchantFrame", "interaction": "Merchant", "area": "left", "esc": True}],
                          {"type": "item", "id": 2589}))
        self.assertEqual(self.changes(s), [])
        s.lua.execute(b"MerchantFrame:Hide() __interaction = nil")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5)
        self.assertEqual([c["slot"] for c in self.changes(s)], ["windows", "interaction"])


if __name__ == "__main__":
    unittest.main()
