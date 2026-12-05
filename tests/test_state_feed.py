"""界面指引喂状态树 (Extensions/Guide/StateFeed.lua, the bridge of work package K4a) under Lua 5.1 in the mock client: the
guide's slots as cells of the branch ui (a slot with nothing: no value), a window's record as one batch of that
window's cells, the notes; fed only while somebody wants something under ui (seeded then, by "seed"), and nothing
heard or recorded for it otherwise, the guide being as it is without the file; a read at rest reads the guide's state;
the guide turned off and on again, a loading screen, a hot reload; names that are no path; the shape. And the promise
the bridge is built on: the guide's own files are, byte for byte, those of the commit it started from."""
import subprocess
import unittest
from unittest import mock

import kitmock
from kitmock import KIT_DIR, Session, lupa, py

# the commit the bridge started from (状态层 K1): the guide's files have not changed since
BASE = "606f42b08d2adff31d0c28bb3aaf1a9b1d1e7d77"
GUIDE_FILES = ["Adapters.lua", "Changes.lua", "Debug.lua", "Debugger.lua", "Dom.lua", "Guide.lua", "State.lua", "Tree.lua"]

# as test_guide_state.py's: registered windows, a panel with tabs and an edit box, the confirm dialogs, a menu manager,
# the unit "npc", what the game marks for interacting; and a tooltip with lines, a merchant's buy-back tab
SETUP = rb"""
UIParent:SetSize(1024, 768)
UIPanelWindows = { MerchantFrame = { area = "left" }, CharacterFrame = { area = "left" } }
UISpecialFrames = { "SpecialFrame" }
local function window(name)
	local f = CreateFrame("Frame", name, UIParent)
	f:SetSize(300, 400)
	f:Hide()
	return f
end
for _, n in ipairs({ "MerchantFrame", "CharacterFrame", "SpecialFrame", "ContainerFrame1", "LooseFrame", "Odd-Frame" }) do
	window(n)
end
CharacterFrame.numTabs, CharacterFrame.selectedTab = 3, 1
for i, text in ipairs({ "Character", "Reputation", "Currency" }) do
	CreateFrame("Button", "CharacterFrameTab" .. i, CharacterFrame):SetText(text)
end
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
function __mgr:CloseMenu() __menuFrame:Hide() self.open = nil end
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
Enum.TooltipDataType = { Item = 0, Spell = 1, Unit = 2 }
__lines = {}
GameTooltipTextLeft1 = CreateFrame("Frame"):CreateFontString()
GameTooltipTextRight1 = CreateFrame("Frame"):CreateFontString()
GameTooltipTextRight1:Hide()
function GameTooltip:NumLines() return #__lines end
function GameTooltip:GetTooltipData() return self.data end
function __tip(data, text)
	__lines = { text }
	GameTooltipTextLeft1:SetText(text)
	GameTooltip:SetOwner(CharacterFrameTab1)
	GameTooltip.data = data
	GameTooltip:Show()
end
__back = {}
function GetNumBuybackItems() return #__back end
function GetBuybackItemInfo(i) local b = __back[i] if b then return "Item " .. b[1], nil, b[3], b[2] end end
C_MerchantFrame = { GetBuybackItemID = function(i) return __back[i] and __back[i][1] end }
function BuybackItem(i) end
C_Container.UseContainerItem = function(bag, slot) end
local info = C_Item.GetItemInfo
C_Item.GetItemInfo = function(id) if id == 2589 then return "Linen Cloth", nil, 1, 5, 1, "", "", 200, "", nil, 13 end return info(id) end
__cx, __cy = 100, 700
function GetCursorPosition() return __cx, __cy end
"""

# the tree, the guide's tree, and what a subscriber of the state tree heard
HELPERS = rb"""
local ns = ...
S, T, NS = ns.State, WuxianKit.UITree, ns
log = {}
function hear(prefix, opts)
	return S:On(prefix, function(rec, from)
		log[#log + 1] = { seq = rec.seq, path = rec.path, to = rec.to, gone = rec.gone, note = rec.note, by = rec.by,
			cause = rec.cause, batch = rec.batch, from = from }
	end, opts)
end
"""

VENDOR = b"__npc = { name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0' }"
VENDOR_UNIT = {"guid": "Creature-0-59708-1-4576511-6929-1D05A4ACF0", "name": "Innkeeper Gryshka", "kind": "npc", "id": 6929}
MERCHANT = {"type": "Merchant", "code": 5, "unit": VENDOR_UNIT}
CHARACTER = {"open": True, "order": 1, "tab": 1, "area": "left", "esc": True}


def without_feed(folder):
    """an addon's .toc without the bridge's file"""
    meta, files = kitmock_toc(folder)
    return meta, [f for f in files if f.name != "StateFeed.lua"]


kitmock_toc = kitmock.toc


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class StateFeed(unittest.TestCase):
    def start(self, before=b"", feed=True):
        if feed:
            s = Session(self)
        else:
            with mock.patch.object(kitmock, "toc", without_feed):
                s = Session(self)
        s.lua.execute(SETUP)
        if before:
            s.lua.execute(before)
        s.lua.execute(HELPERS, s.ns)
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def call(self, s, cap, args="{}"):
        s.lua.execute(f"__answer = WuxianKit:Call({cap!r}, {args})".encode())
        return py(s.g("__answer"))

    def take(self, s):
        """the records heard since the last look"""
        got = self.get(s, "log") or []
        self.do(s, "for i = #log, 1, -1 do log[i] = nil end")
        return got

    def recs(self, s):
        """the records heard since the last look, each (path under ui, its value or 'gone', by)"""
        return [(r["path"][3:], "gone" if r.get("gone") else r.get("to", r.get("note")), r.get("by")) for r in self.take(s)]

    def ui(self, s, prefix="ui"):
        """the branch as a snapshot (the windows by name)"""
        return self.get(s, f"(S:Snapshot({prefix!r}))")

    def feeding(self, s):
        """how many subscribers make the guide's stream record"""
        return self.get(s, "T.changes.records")

    def rerun(self, s, *names):
        """the guide's files run again, as 无限工坊's load runs them"""
        load = s.g("__load")
        for name in names:
            path = KIT_DIR / "Extensions" / "Guide" / name
            fn, err = load(path.read_bytes(), f"@WuxianKit/Extensions/Guide/{name}".encode())
            self.assertIsNone(err)
            fn(b"WuxianKit", s.ns)

    def tip(self, s, expr):
        self.do(s, expr)
        s.run(0.3)                                          # it counts once it stayed

    # ------------------------------------------------------------------------------------------------ at rest

    def play(self, s):
        """a player at play with nobody wanting ui, then an agent reading the guide: what the guide answered"""
        out = [self.get(s, "T.seq"), self.get(s, "T:Recording()")]
        self.do(s, VENDOR.decode())
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 5)
        self.do(s, "MerchantFrame:Show() CharacterFrame:Show() PanelTemplates_SetTab(CharacterFrame, 2)")
        self.do(s, "StaticPopup1.which = 'DELETE_ITEM' StaticPopup1:Show() __mgr:OpenMenu()")
        self.do(s, "__cursor = { 'item', 2589 }")
        s.fire("CURSOR_CHANGED")
        self.do(s, "CharacterFrame.Search:SetFocus()")
        self.tip(s, "__tip({ type = 0, id = 2589 }, 'Linen Cloth')")
        s.fire("UI_ERROR_MESSAGE", 51, "You are too far away.")
        self.do(s, "__foci = { CharacterFrame }")
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        self.do(s, "SpecialFrame:Show() SpecialFrame:Hide()")
        out.append((self.get(s, "T.seq"), self.get(s, "T:Recording()"), self.get(s, "T.changes.count")))
        state = self.call(s, "guide.state")
        out.append(state)
        self.do(s, "StaticPopup1:Hide() __mgr:CloseMenu() MerchantFrame:Hide() __cursor = nil GameTooltip:Hide()")
        s.fire("CURSOR_CHANGED")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5)
        s.fire("UI_ERROR_MESSAGE", 3, "Not enough mana")
        s.fire("GLOBAL_MOUSE_DOWN", "RightButton")
        self.do(s, "CharacterFrame.Search:ClearFocus()")
        s.run(0.5)
        out.append(self.call(s, "guide.changes", f"{{ since = {state['seq']} }}"))
        out.append(self.get(s, "T:Changes(0)"))
        out.append(self.call(s, "guide.state"))
        return out

    def test_nobody_wants_ui_the_guide_is_as_without_the_feed(self):
        s = self.start()
        self.assertEqual((self.feeding(s), self.get(s, "T:Recording()")), (0, False))
        with_feed = self.play(s)
        self.assertEqual(self.feeding(s), 0)                                        # the bridge never heard the guide
        self.assertEqual((self.get(s, "S.seq"), self.get(s, "S:Count()")), (0, 0))  # nor wrote: not one change of a cell
        bare = self.start(feed=False)
        self.assertIsNone(self.get(bare, "S.providers.ui"))
        self.assertEqual(with_feed, self.play(bare))                                # seqs, times, lost and all
        self.assertEqual([i["slot"] for i in with_feed[4]["items"]],                # (and it is a sequence worth comparing)
                         ["popup", "menu", "windows", "tooltip", "cursor", "interaction", "message", "input", "focus"])

    def test_at_rest_a_read_reads_the_guide(self):
        s = self.start()
        self.assertEqual(self.ui(s), {})
        self.do(s, VENDOR.decode() + " __cursor = { 'item', 2589 }")
        s.fire("CURSOR_CHANGED")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 5)
        self.assertEqual(self.get(s, "S:Get('ui.cursor')"), {"type": "item", "id": 2589})
        self.assertEqual(self.get(s, "S:Get('ui.interaction.type')"), "Merchant")
        # again and again, within one frame: each read is of the guide as it is then
        self.do(s, "__cursor = { 'spell', 133 }")
        s.fire("CURSOR_CHANGED")
        self.assertEqual(self.get(s, "S:Get('ui.cursor.type')"), "spell")
        self.do(s, "__cursor = nil")
        s.fire("CURSOR_CHANGED")
        self.assertIsNone(self.get(s, "S:Get('ui.cursor')"))
        # the slots the guide itself leaves unread at rest (the tooltip, what is marked for interacting, the focus)
        self.do(s, "__near = { name = 'Mailbox', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0', "
                   "icon = 'Cursor Cursor_Mail_32' }")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        self.tip(s, "__tip({ type = 0, id = 2589 }, 'Linen Cloth')")
        self.assertEqual(self.get(s, "S:Get('ui.soft.name')"), "Mailbox")
        self.assertEqual(self.get(s, "S:Get('ui.tooltip.lines')"), ["Linen Cloth"])
        # windows: a snapshot of the branch has them all; one the guide's panels name is read by its own path
        self.do(s, "MerchantFrame:Show() CharacterFrame:Show()")
        self.assertIs(self.get(s, "S:Get('ui.window.MerchantFrame.open')"), True)
        ui = self.ui(s)
        self.assertEqual(sorted(ui["window"]), ["CharacterFrame", "MerchantFrame"])
        self.assertEqual(ui["window"]["CharacterFrame"], dict(CHARACTER, order=ui["window"]["CharacterFrame"]["order"]))
        self.assertLess(ui["window"]["MerchantFrame"]["order"], ui["window"]["CharacterFrame"]["order"])
        self.assertEqual(ui["interaction"], MERCHANT)
        self.do(s, "MerchantFrame:Hide()")
        self.assertEqual(self.ui(s, "ui.window.MerchantFrame"), {})
        self.assertEqual(self.get(s, "S:Get('ui.window.CharacterFrame.tab')"), 1)
        # a snapshot reads every cell, the guide's state is read once for them all
        self.do(s, "reads = 0 local state = T.State function T:State() reads = reads + 1 return state(self) end")
        self.assertEqual((len(self.ui(s)), self.get(s, "reads")), (4, 0))           # (nothing moved since the last read)
        self.do(s, "__cursor = { 'item', 2589 }")
        s.fire("CURSOR_CHANGED")
        self.assertEqual((len(self.ui(s)), self.get(s, "reads")), (5, 1))           # cursor, interaction, soft, tooltip, window
        self.assertEqual((self.get(s, "S:Get('ui.cursor.id')"), self.get(s, "reads")), (2589, 1))
        s.run(0.05)                                                                 # another frame: read again
        self.assertEqual((self.ui(s)["tooltip"]["lines"], self.get(s, "reads")), (["Linen Cloth"], 2))
        # a window's own choice has no event: read with the rest (once a frame), as guide.state reads it
        self.do(s, "T:Window('LooseFrame', {}) T:Panel('LooseFrame', function() return { page = __page } end) "
                   "__page = 1 LooseFrame:Show() SpecialFrame:Show()")
        # a window the bridge has no cell of yet, asked by its own path: the tree tells the provider of the cell the
        # reader made (the spec's read), and it is read as the others
        self.assertFalse(self.get(s, "S.cells['ui.window.SpecialFrame.open'] ~= nil"))
        self.assertIs(self.get(s, "S:Get('ui.window.SpecialFrame.open')"), True)
        self.assertIs(self.get(s, "S:Get('ui.window.SpecialFrame.esc')"), True)
        self.assertIsNone(self.get(s, "S:Get('ui.window.NoSuchFrame.open')"))
        self.assertEqual(self.ui(s, "ui.window")["LooseFrame"]["state"], {"page": 1})
        self.do(s, "__page = 2")
        s.run(0.05)
        self.assertEqual(self.get(s, "S:Get('ui.window.LooseFrame.state.page')"), 2)
        # all of it without the guide recording, and without one record of the tree
        self.assertEqual((self.feeding(s), self.get(s, "T:Recording()"), self.get(s, "S:Count()")), (0, False, 0))
        self.assertEqual(self.get(s, "T.changes.count"), 0)
        # a reader of the tree from before is told what it lost
        self.assertGreater(self.get(s, "S:Changes(0, 'ui').lost"), 0)

    # ------------------------------------------------------------------------------------------------ wanted

    def test_seeded_when_first_wanted_and_heard_while_wanted(self):
        s = self.start(VENDOR + b" __interaction = 5 MerchantFrame:Show() CharacterFrame:Show() "
                       b"__cursor = { 'item', 2589 } StaticPopup3.which = 'CAMP' StaticPopup3:Show() "
                       b"__focus = CharacterFrame.Search __menuFrame:Show() __mgr.open = __menuFrame "
                       b"__near = { name = 'Mailbox', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0', "
                       b"icon = 'Cursor Cursor_Mail_32' }")
        self.assertEqual((self.feeding(s), self.get(s, "S.seq")), (0, 0))
        self.do(s, "popup = hear('ui.popup')")                                      # one cell wanted: the whole branch fed
        self.assertEqual(self.feeding(s), 1)
        self.assertEqual(self.recs(s), [("popup", {"which": "CAMP"}, "seed")])      # (heard: the cell it wanted)
        self.assertEqual(self.ui(s), {
            "soft": {"name": "Mailbox", "kind": "object", "id": 173221, "cursor": "Mail", "ready": True},
            "interaction": MERCHANT, "menu": {"open": True}, "popup": {"which": "CAMP"},
            "focus": {"path": "CharacterFrame.Search"}, "cursor": {"type": "item", "id": 2589},
            "window": {"CharacterFrame": CHARACTER,
                       "MerchantFrame": {"open": True, "order": 2, "interaction": "Merchant", "area": "left", "esc": True}}})
        self.assertTrue(self.get(s, "T:Recording()"))
        # a second one: no seed again; the first gone: still fed; both gone: at rest
        self.do(s, "all = hear('ui')")
        self.assertEqual((self.feeding(s), self.take(s)), (1, []))
        self.do(s, "S:Off(popup)")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5)
        self.assertEqual(self.recs(s), [("interaction", "gone", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE")])
        self.do(s, "S:Off(all)")
        self.assertEqual((self.feeding(s), self.get(s, "T:Recording()")), (1, True))    # it lingers (tests/test_state_review.py)
        s.run(5.1)
        self.assertEqual((self.feeding(s), self.get(s, "T:Recording()")), (0, False))
        # wanted again after things moved unheard: seeded with what differs, as one batch
        self.do(s, "StaticPopup3:Hide() __cursor = nil")
        s.fire("CURSOR_CHANGED")
        self.do(s, "all = hear('ui')")
        got = self.take(s)
        self.assertEqual([(r["path"], r.get("gone"), r["by"]) for r in got],
                         [("ui.cursor", True, "seed"), ("ui.popup", True, "seed")])
        self.assertEqual({r["batch"] for r in got}, {got[0]["seq"]})
        # a lease or a hold wants it too; a passive subscriber does not
        self.do(s, "S:Off(all) quiet = hear('ui', { passive = true })")
        s.run(5.1)
        self.assertEqual(self.feeding(s), 0)
        self.do(s, "_, lease = S:Lease('ui.window', 30, 'test')")
        self.assertEqual(self.feeding(s), 1)
        self.do(s, "S:Off(lease) hold = S:Hold('ui.window.MerchantFrame.open', 'test')")
        self.assertEqual(self.feeding(s), 1)
        self.do(s, "S:Off(hold)")
        s.run(5.1)
        self.assertEqual(self.feeding(s), 0)

    def test_the_slots_are_cells(self):
        s = self.start()
        self.do(s, "hear('ui')")
        self.assertEqual(self.take(s), [])                                          # nothing there: nothing seeded
        self.do(s, VENDOR.decode())
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 5)
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5)
        self.assertEqual(self.recs(s), [("interaction", MERCHANT, "PLAYER_INTERACTION_MANAGER_FRAME_SHOW"),
                                        ("interaction", "gone", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE")])
        self.do(s, "__cursor = { 'item', 2589 }")
        s.fire("CURSOR_CHANGED")
        self.do(s, "__cursor = { 'money', '<secret>5' }")
        s.fire("CURSOR_CHANGED")
        self.do(s, "__cursor = nil")
        s.fire("CURSOR_CHANGED")
        got = self.take(s)
        self.assertEqual([(r.get("from"), r.get("to"), r.get("gone")) for r in got], [
            (None, {"type": "item", "id": 2589}, None),
            ({"type": "item", "id": 2589}, {"type": "money", "secret": True}, None),
            ({"type": "money", "secret": True}, None, True)])
        self.assertEqual([(r["by"], r.get("cause"), r.get("batch")) for r in got], [("CURSOR_CHANGED", None, None)] * 3)
        self.do(s, "StaticPopup1.which = 'DELETE_ITEM' StaticPopup1.text:SetText('Delete |cffa335eeThunderfury|r?') "
                   "StaticPopup1:Show() StaticPopup1:Hide()")
        self.do(s, "__mgr:OpenMenu() __mgr:CloseMenu()")
        self.assertEqual(self.recs(s), [("popup", {"which": "DELETE_ITEM", "text": "Delete Thunderfury?"}, "OnShow"),
                                        ("popup", "gone", "OnHide"),
                                        ("menu", {"open": True}, "Menu.OpenMenu"), ("menu", "gone", "OnHide")])
        self.do(s, "CharacterFrame:Show()")
        self.take(s)
        self.do(s, "CharacterFrame.Search:SetFocus()")
        s.run(0.1)
        self.do(s, "CharacterFrame.Search:ClearFocus()")
        s.run(0.1)
        self.assertEqual(self.recs(s), [("focus", {"path": "CharacterFrame.Search"}, "OnEditFocusGained"),
                                        ("focus", "gone", "OnEditFocusLost")])
        self.do(s, "__near = { name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0', "
                   "icon = 'Cursor Cursor_Pickup_32' }")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        self.assertEqual(self.recs(s), [("soft", {"name": "Innkeeper Gryshka", "kind": "npc", "id": 6929,
                                                  "cursor": "Pickup", "ready": True}, "PLAYER_SOFT_INTERACT_CHANGED")])
        # the tooltip and the hover: once they stayed, as the guide has them (it waits; the cells do not settle again)
        self.tip(s, "__tip({ type = 0, id = 2589 }, 'Linen Cloth')")
        self.do(s, "GameTooltip:Hide()")
        (path, tip, by), hidden = self.recs(s)
        self.assertEqual(len(tip.pop("rect")), 4)
        self.assertEqual((path, tip, by), ("tooltip", {"owner": "CharacterFrameTab1", "kind": "Item", "id": 2589,
                                                         "lines": ["Linen Cloth"]}, "GameTooltip:Show"))
        self.assertEqual(hidden, ("tooltip", "gone", "OnHide"))
        self.do(s, "__foci = { CharacterFrameTab1 } T:Hold('test', true)")         # the guide watches: the hover is read
        s.run(0.5)
        self.do(s, "T:Hold('test', false)")
        s.run(0.2)
        got = [r for r in self.take(s) if r["path"] == "ui.hover"]
        self.assertEqual([(r.get("to") and (r["to"]["path"], r["to"]["window"]), r.get("gone"), r["by"]) for r in got],
                         [(("CharacterFrameTab1", "CharacterFrame"), None, "GetMouseFoci"), (None, True, "watch off")])
        # a value in the tree is the tree's own: not the table the guide keeps
        self.do(s, "__cursor = { 'item', 1 }")
        s.fire("CURSOR_CHANGED")
        self.assertTrue(self.get(s, "S:Get('ui.cursor') ~= T.state.cursor and S:Get('ui.cursor').id == T.state.cursor.id"))
        self.do(s, "__state_audit()")

    def test_a_windows_record_is_one_batch(self):
        s = self.start()
        self.do(s, "hear('ui')")
        self.do(s, "CharacterFrame:Show()")
        got = self.take(s)
        self.assertEqual([(r["path"], r["to"], r["by"]) for r in got], [
            ("ui.window.CharacterFrame.area", "left", "OnShow"), ("ui.window.CharacterFrame.esc", True, "OnShow"),
            ("ui.window.CharacterFrame.open", True, "OnShow"), ("ui.window.CharacterFrame.order", 1, "OnShow"),
            ("ui.window.CharacterFrame.tab", 1, "OnShow")])
        self.assertEqual({r["batch"] for r in got}, {got[0]["seq"]})                # one batch, numbered in a row
        self.assertEqual([r["seq"] for r in got], list(range(got[0]["seq"], got[0]["seq"] + 5)))
        # its tab: the one cell that differs, a batch of one
        self.do(s, "PanelTemplates_SetTab(CharacterFrame, 2) PanelTemplates_SetTab(CharacterFrame, 2)")
        got = self.take(s)
        self.assertEqual([(r["path"], r["from"], r["to"], r["by"], r["batch"] == r["seq"]) for r in got],
                         [("ui.window.CharacterFrame.tab", 1, 2, "PanelTemplates_SetTab", True)])
        # other windows: each its own batch; the order grows with each opening
        self.do(s, VENDOR.decode())
        self.do(s, "MerchantFrame:Show() SpecialFrame:Show() ContainerFrame1:Show() LooseFrame:Show()")
        got = self.take(s)
        self.assertEqual(len({r["batch"] for r in got}), 3)                         # (LooseFrame is no window)
        self.assertEqual(self.ui(s, "ui.window"), {
            "CharacterFrame": dict(CHARACTER, tab=2),
            "MerchantFrame": {"open": True, "order": 2, "interaction": "Merchant", "area": "left", "esc": True},
            "SpecialFrame": {"open": True, "order": 3, "esc": True},
            "ContainerFrame1": {"open": True, "order": 4, "esc": True}})
        # closed: every cell of it gone, one batch
        self.do(s, "MerchantFrame:Hide()")
        got = self.take(s)
        self.assertEqual([(r["path"][24:], r.get("gone"), r["by"]) for r in got],
                         [("area", True, "OnHide"), ("esc", True, "OnHide"), ("interaction", True, "OnHide"),
                          ("open", True, "OnHide"), ("order", True, "OnHide")])
        self.assertEqual({r["batch"] for r in got}, {got[0]["seq"]})
        self.assertIsNone(self.get(s, "S:Get('ui.window.MerchantFrame.open')"))
        # opened again: after the others (the guide's list is the windows open by their order)
        self.do(s, "MerchantFrame:Show()")
        windows = self.ui(s, "ui.window")
        self.assertEqual(sorted(windows, key=lambda n: windows[n]["order"]),
                         [w["name"] for w in self.get(s, "T:State().windows")])
        self.assertEqual(windows["MerchantFrame"]["order"], 5)
        # the record as S:Changes gives it
        self.take(s)
        since = self.get(s, "S.seq")
        self.do(s, "SpecialFrame:Hide()")
        items = self.get(s, f"S:Changes({since}, 'ui.window.SpecialFrame').items")
        self.assertEqual([(i["path"], i.get("gone"), i["by"], i["batch"]) for i in items], [
            ("ui.window.SpecialFrame.esc", True, "OnHide", since + 1),
            ("ui.window.SpecialFrame.open", True, "OnHide", since + 1),
            ("ui.window.SpecialFrame.order", True, "OnHide", since + 1)])

    def test_a_windows_own_choice_is_a_cell_per_field(self):
        s = self.start()
        self.do(s, "hear('ui.window.MerchantFrame')")
        self.do(s, VENDOR.decode())
        s.fire("MERCHANT_SHOW")
        self.do(s, "MerchantFrame:Show()")
        s.run(0.05)
        self.take(s)
        self.assertNotIn("state", self.ui(s, "ui.window.MerchantFrame"))            # nothing sold yet
        # an item right-clicked in the bags: the deal, one cell
        self.do(s, "C_Container.UseContainerItem(0, 3)")
        s.run(0.05)
        selling = {"n": 1, "kind": "sell", "bag": 0, "slot": 3, "itemID": 2589, "count": 8, "price": 104, "phase": "selling"}
        self.assertEqual(self.recs(s), [("window.MerchantFrame.state.deal", selling, "UseContainerItem")])
        self.assertEqual(self.get(s, "S:Get('ui.window.MerchantFrame.state.deal.phase')"), "selling")   # read into the cell
        # the answer: two fields of the choice changed, one record of the guide, one batch of two cells
        self.do(s, "__back[1] = { 2589, 8, 104 }")
        s.fire("MERCHANT_UPDATE")
        got = self.take(s)
        self.assertEqual([(r["path"], r["by"]) for r in got], [("ui.window.MerchantFrame.state.buyback", "MERCHANT_UPDATE"),
                                                               ("ui.window.MerchantFrame.state.deal", "MERCHANT_UPDATE")])
        self.assertEqual((got[0]["to"], got[1]["to"], got[1]["from"]),
                         (1, dict(selling, phase="done", ended=True), selling))
        self.assertEqual({r["batch"] for r in got}, {got[0]["seq"]})
        # a field gone from the choice: its cell gone (the deal is forgotten when the merchant closes)
        s.fire("MERCHANT_CLOSED")
        self.assertEqual(self.recs(s), [("window.MerchantFrame.state.deal", "gone", "MERCHANT_CLOSED")])
        self.assertEqual(self.ui(s, "ui.window.MerchantFrame.state"), {"buyback": 1})
        # the window closed: its choice's cells go with the rest, one batch
        self.do(s, "MerchantFrame:Hide()")
        got = self.take(s)
        self.assertEqual([r["path"][24:] for r in got], ["area", "esc", "interaction", "open", "order", "state.buyback"])
        self.assertEqual(({r.get("gone") for r in got}, {r["batch"] for r in got}), ({True}, {got[0]["seq"]}))
        self.do(s, "__state_audit()")

    def test_what_happens_once_is_a_note(self):
        s = self.start()
        self.do(s, "hear('ui')")
        s.fire("UI_ERROR_MESSAGE", 51, "|cffff2020You can't do that yet.|r")
        s.fire("UI_INFO_MESSAGE", 280, "Quest accepted")
        self.do(s, "ChatFrame1:AddMessage('已开始拍卖。')")
        self.do(s, "__foci = { CharacterFrame } __cx, __cy = 100, 700")
        s.fire("GLOBAL_MOUSE_DOWN", "LeftButton")
        self.do(s, "T:Note('nodes', { window = 'CharacterFrame', added = 1, removed = 0, changed = 2 })")
        got = self.take(s)
        self.assertEqual([(r["path"], r["note"]) for r in got], [
            ("ui.message", {"level": "error", "code": 51, "text": "You can't do that yet."}),
            ("ui.message", {"level": "info", "code": 280, "text": "Quest accepted"}),
            ("ui.message", {"level": "system", "code": "ERR_AUCTION_STARTED", "text": "已开始拍卖。"}),
            ("ui.input", {"button": "LeftButton", "path": "CharacterFrame", "x": 100, "y": 68}),
            ("ui.nodes", {"window": "CharacterFrame", "added": 1, "removed": 0, "changed": 2})])
        self.assertEqual([(r.get("by"), r.get("to"), r.get("batch")) for r in got], [(None, None, None)] * 5)
        self.assertIsNone(self.get(s, "S:Get('ui.message')"))                       # a note is no value
        # a wait of the guide's ended: the item that ended it, without its from
        self.do(s, "T:Wait({ window = 'CharacterFrame' }, 10)")
        self.do(s, "CharacterFrame:Show()")
        note = [r["note"] for r in self.take(s) if r["path"] == "ui.wait"][0]
        item = note.pop("item")
        self.assertEqual(note, {"id": 1, "ok": True})
        self.assertEqual((item["slot"], item["name"], item["to"]["tab"], "from" in item), ("windows", "CharacterFrame", 1, False))
        # only what is wanted is recorded: fed for one cell, the notes are none
        self.do(s, "for token in pairs(S.tokens) do S:Off(token) end hear('ui.popup')")
        s.fire("UI_ERROR_MESSAGE", 51, "You can't do that yet.")
        self.do(s, "StaticPopup1.which = 'CAMP' StaticPopup1:Show()")
        self.assertEqual(self.recs(s), [("popup", {"which": "CAMP"}, "OnShow")])
        self.assertEqual(self.get(s, "S:Changes(0, 'ui.message').items[4]"), None)  # (the three from before, no more)

    # ------------------------------------------------------------------------------------------------ off, on, reloads

    def test_the_guide_turned_off_and_on(self):
        s = self.start(VENDOR + b" __interaction = 5 MerchantFrame:Show() CharacterFrame:Show()")
        guide = s.ns[b"extensions"][b"guide"]
        self.do(s, "hear('ui')")
        self.assertEqual(len(self.take(s)), 11)                                     # seeded: 10 cells of 2 windows, interaction
        s.ns[b"Disable"](guide)
        got = self.take(s)
        self.assertEqual(({r.get("gone") for r in got}, {r["by"] for r in got}, len(got)), ({True}, {"off"}, 11))
        self.assertEqual((self.ui(s), self.feeding(s)), ({}, 0))
        # while off nothing is heard, and nothing written
        self.do(s, "MerchantFrame:Hide() __interaction = nil __cursor = { 'item', 2589 } SpecialFrame:Show()")
        s.fire("CURSOR_CHANGED")
        self.assertEqual((self.ui(s), self.take(s)), ({}, []))
        # on again: the guide reads its slots anew in its own handler; the branch is seeded the frame after
        s.ns[b"Enable"](guide)
        self.assertEqual((self.ui(s), self.feeding(s)), ({}, 1))
        s.run(0.05)
        got = self.take(s)
        self.assertEqual(({r["by"] for r in got}, {r["batch"] for r in got}), ({"seed"}, {got[0]["seq"]}))
        self.assertEqual(self.ui(s), {"cursor": {"type": "item", "id": 2589}, "window": {
            "CharacterFrame": CHARACTER, "SpecialFrame": {"open": True, "order": 3, "esc": True}}})
        self.do(s, "CharacterFrame:Hide()")
        self.assertEqual({r["by"] for r in self.take(s)}, {"OnHide"})
        # off and on with nobody wanting ui: at rest again a frame later, a read reads the guide
        self.do(s, "for token in pairs(S.tokens) do S:Off(token) end")
        s.ns[b"Disable"](guide)
        self.do(s, "SpecialFrame:Hide() __cursor = nil")
        s.ns[b"Enable"](guide)
        s.run(0.05)
        self.assertEqual((self.feeding(s), self.ui(s)), (0, {}))
        self.do(s, "SpecialFrame:Show()")
        self.assertEqual(self.ui(s, "ui.window"), {"SpecialFrame": {"open": True, "order": 4, "esc": True}})

    def test_wanted_before_the_guide_is_on(self):
        """a write is not taken while the extension is off: what is wanted at the login is seeded once it is on"""
        s = Session(self)
        s.lua.execute(SETUP)
        s.lua.execute(HELPERS, s.ns)
        s.lua.execute(b"hear('ui') __cursor = { 'item', 2589 }")
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        self.assertEqual((self.feeding(s), self.ui(s)), (0, {}))
        s.login()
        self.assertEqual(self.feeding(s), 1)                                        # on: heard from now on
        s.run(0.05)
        self.assertEqual(self.recs(s), [("cursor", {"type": "item", "id": 2589}, "seed")])

    def test_a_loading_screen(self):
        """at PLAYER_ENTERING_WORLD the guide reads its slots anew with no record: the branch follows"""
        s = self.start()
        self.do(s, "hear('ui')")
        self.do(s, VENDOR.decode() + " __interaction = 5 __cursor = { 'item', 2589 }")
        s.fire("PLAYER_ENTERING_WORLD")
        self.assertEqual(self.recs(s), [("cursor", {"type": "item", "id": 2589}, "seed"), ("interaction", MERCHANT, "seed")])
        s.run(0.1)
        self.assertEqual(self.take(s), [])                                          # (the frame after: nothing more)

    def test_a_hot_reload(self):
        s = self.start()
        self.do(s, "hear('ui') CharacterFrame:Show() __cursor = { 'item', 2589 }")
        s.fire("CURSOR_CHANGED")
        self.take(s)
        self.do(s, "p, spec = S.providers.ui, S.providers.ui.spec")
        self.rerun(s, "StateFeed.lua")
        self.assertTrue(self.get(s, "S.providers.ui == p and p.spec ~= spec"))      # the same provider, the new run's spec
        got = self.take(s)
        self.assertEqual([(r.get("gone"), r["by"]) for r in got], [(True, "reload")] * 6 + [(None, "seed")] * 6)
        self.assertEqual(self.ui(s), {"cursor": {"type": "item", "id": 2589}, "window": {"CharacterFrame": CHARACTER}})
        self.assertEqual(self.feeding(s), 1)                                        # the run before no longer hears
        # each thing once: the run before does nothing more
        s.fire("UI_ERROR_MESSAGE", 51, "You are too far away.")
        self.do(s, "CharacterFrame:Hide()")
        s.fire("PLAYER_ENTERING_WORLD")
        s.run(0.1)
        got = self.take(s)
        self.assertEqual([r["path"] for r in got if r.get("note")], ["ui.message"])
        self.assertEqual(len([r for r in got if r.get("gone")]), 5)
        # reloaded at rest: a read reads the guide through the new run
        self.do(s, "for token in pairs(S.tokens) do S:Off(token) end")
        s.run(5.1)
        self.assertEqual(self.feeding(s), 0)
        self.rerun(s, "StateFeed.lua")
        self.do(s, "__cursor = { 'spell', 133 }")
        s.fire("CURSOR_CHANGED")
        self.assertEqual(self.get(s, "S:Get('ui.cursor.type')"), "spell")
        self.assertEqual(self.feeding(s), 0)
        self.do(s, "hear('ui.cursor')")
        self.assertEqual(self.feeding(s), 1)

    def test_all_the_guides_files_run_again(self):
        """the whole extension loaded again: a new UI tree, a new stream; the branch is the new run's"""
        s = self.start()
        self.do(s, "hear('ui') CharacterFrame:Show() __cursor = { 'item', 2589 }")
        s.fire("CURSOR_CHANGED")
        self.take(s)
        self.rerun(s, "Guide.lua", "Tree.lua", "Changes.lua", "State.lua", "Adapters.lua", "StateFeed.lua", "Debug.lua",
                   "Dom.lua", "Debugger.lua")
        s.run(0.1)
        self.do(s, "T = WuxianKit.UITree")
        got = self.take(s)
        self.assertEqual([(r.get("gone"), r["by"]) for r in got], [(True, "reload")] * 6 + [(None, "seed")] * 6)
        self.assertEqual(self.ui(s), {"cursor": {"type": "item", "id": 2589}, "window": {"CharacterFrame": CHARACTER}})
        self.assertEqual(self.feeding(s), 1)
        self.do(s, "__cursor = nil")
        s.fire("CURSOR_CHANGED")
        self.assertEqual(self.recs(s), [("cursor", "gone", "CURSOR_CHANGED")])

    # ------------------------------------------------------------------------------------------------ names, shape

    def test_names_that_are_no_path(self):
        s = self.start()
        self.do(s, "hear('ui')")
        # a frame whose name is no path segment is no window of the branch; the guide has it as ever
        self.do(s, "T:Window('Odd-Frame', {}) T:Window('LooseFrame', { interaction = 7, esc = true })")
        # a field of a window's choice that is no segment is left out, the others stay
        self.do(s, "T:Panel('LooseFrame', function() return { ['a.b'] = 1, [3] = 'x', good = { 1, 2 }, none = false } end)")
        self.do(s, "_G['Odd-Frame']:Show() LooseFrame:Show()")
        self.assertEqual([w["name"] for w in self.get(s, "T:State().windows")], ["Odd-Frame", "LooseFrame"])
        self.assertEqual(self.get(s, "T:State().windows[2].state"), {"a.b": 1, 3: "x", "good": [1, 2], "none": False})
        self.assertEqual(self.ui(s, "ui.window"), {"LooseFrame": {"open": True, "order": 1, "esc": True,   # (7 is no name)
                                                                  "state": {"good": [1, 2], "none": False}}})
        self.take(s)
        self.do(s, "_G['Odd-Frame']:Hide() LooseFrame:Hide()")
        self.assertEqual(len(self.take(s)), 5)
        self.assertEqual(self.ui(s), {})

    def test_the_shape(self):
        s = self.start()
        for path, kind in (("ui.soft", "table"), ("ui.interaction", "table"), ("ui.menu", "table"), ("ui.popup", "table"),
                           ("ui.cursor", "table"), ("ui.focus", "table"), ("ui.hover", "table"), ("ui.tooltip", "table"),
                           ("ui.message", "note"), ("ui.input", "note"), ("ui.nodes", "note"), ("ui.wait", "note"),
                           ("ui.window.MailFrame.open", "boolean"), ("ui.window.MailFrame.order", "number"),
                           ("ui.window.MailFrame.tab", "number"), ("ui.window.MailFrame.interaction", "string"),
                           ("ui.window.MailFrame.area", "string"), ("ui.window.MailFrame.esc", "boolean"),
                           ("ui.window.MailFrame.state.take", "any"), ("ui.window.AuctionHouseFrame.state.results", "any")):
            shape = self.get(s, f"S:Shape({path!r})")
            self.assertEqual((shape["kind"], shape["type"], shape["cell"], shape["branch"], shape.get("settle")),
                             ("cell", kind, path, "ui", None), path)
        self.assertEqual(self.get(s, "S:Shape('ui.window.MailFrame.state.take.phase').rest"), ["phase"])   # into a cell
        for path in ("ui.windows", "ui.window.MailFrame", "ui.window.MailFrame.state", "ui.window.MailFrame.name"):
            self.assertIsNone(self.get(s, f"(S:Shape({path!r}))"), path)
        spec = self.get(s, "{ doc = S.providers.ui.spec.doc, title = S.providers.ui.spec.title(), ext = S.providers.ui.ext.id }")
        self.assertEqual((spec["title"], spec["ext"]), ("UI", "guide"))
        self.assertIn("window.<name>.open", spec["doc"])

    def test_the_guides_files_are_untouched(self):
        """K4a's promise: not one line of the guide's own files changed (the bridge only hears and reads)"""
        def git(*args):
            try:
                done = subprocess.run(["git", *args], cwd=KIT_DIR.parent, capture_output=True, text=True, timeout=60)
            except (OSError, subprocess.TimeoutExpired):
                return None
            return done.stdout.strip() if done.returncode == 0 else None
        if git("cat-file", "-e", BASE + "^{commit}") is None:
            self.skipTest("no git, or not a checkout that has the commit the bridge started from")
        for name in GUIDE_FILES:
            path = f"WuxianKit/Extensions/Guide/{name}"
            self.assertEqual(git("hash-object", path), git("rev-parse", f"{BASE}:{path}"), path)
        listed = git("ls-tree", "--name-only", BASE, "WuxianKit/Extensions/Guide/").splitlines()
        self.assertEqual(sorted(p.rsplit("/", 1)[1] for p in listed if p.endswith(".lua")), GUIDE_FILES)


if __name__ == "__main__":
    unittest.main()
