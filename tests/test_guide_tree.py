"""界面树 (the UI tree of 界面指引) under Lua 5.1 in the mock client: the open windows read as nodes (type, key, text, role,
state, place in pixels), rows and what adapters put behind icons, what a dialog's overlay blocks, what is left out (chat,
hidden frames, the guide's own), finding by text and role, a node's ref as a highlight's frame, watching (an operation
per mouse press, windows and a menu opening and closing, changes told once gathered), and the inspector."""
import unittest

from kitmock import Session, click, lupa, py

# a panel the game registers (UIPanelWindows), with a named button, an edit box, a check box, a list of three unnamed
# buttons whose cells hold their texts (one with a price), a bag slot with an item and an empty one, a hidden frame;
# a chat frame beside it. place(f, left, bottom, w, h) in UI units (the mock's screen is 1024 x 768, one unit a pixel)
SETUP = rb"""
UIParent:SetSize(1024, 768)
UIPanelWindows = { TestPanel = {} }
function place(f, l, b, w, h) f.__rect = { l, b, w, h } return f end
TestPanel = place(CreateFrame("Frame", "TestPanel", UIParent), 100, 200, 400, 300)
TestPanel:EnableMouse(true)
local title = TestPanel:CreateFontString()
title:SetText("|cffffd100Test panel|r")
local ok = place(CreateFrame("Button", "TestPanelOK", TestPanel), 120, 220, 80, 22)
ok:SetText("OK")
TestPanel.Search = place(CreateFrame("EditBox", nil, TestPanel), 120, 460, 200, 20)
TestPanel.Search:SetText("sword")
local cb = place(CreateFrame("CheckButton", "TestPanelCheck", TestPanel), 330, 460, 20, 20)
cb:SetText("Usable only")
cb:SetChecked(true)
TestPanel.List = place(CreateFrame("Frame", nil, TestPanel), 120, 260, 360, 180)
for i = 1, 3 do
	local row = place(CreateFrame("Button", nil, TestPanel.List), 120, 440 - i * 30, 360, 28)
	row:EnableMouse(true)
	local name = place(CreateFrame("Frame", nil, row), 200, 440 - i * 30, 200, 28)
	name:CreateFontString():SetText("Sword " .. i)
	if i == 1 then
		row.MoneyDisplay = place(CreateFrame("Frame", nil, row), 120, 440 - i * 30, 70, 28)
		for _, part in ipairs({ { "GoldDisplay", "9" }, { "SilverDisplay", "22" }, { "CopperDisplay", "0" } }) do
			local m = place(CreateFrame("Frame", nil, row.MoneyDisplay), 120, 440 - i * 30, 20, 28)
			row.MoneyDisplay[part[1]] = m
			m:CreateFontString():SetText(part[2])
		end
		row.rowData = { auctionID = 77, buyoutAmount = 92200, itemKey = { itemID = 15258, itemLevel = 65 }, other = {} }
		local sel = row:CreateTexture()
		sel:SetAtlas("auctionhouse-ui-row-select")
	end
end
for slot = 2, 4, 2 do                               -- bag 0: slot 2 holds 12 Linen Cloth, slot 4 is empty
	local b = place(CreateFrame("Button", nil, TestPanel), 400 + slot * 10, 220, 36, 36)
	b:SetID(slot)
	b.GetBagID = function() return 0 end
	b.GetItemID = function() end
end
local hidden = place(CreateFrame("Button", "TestPanelHidden", TestPanel), 300, 220, 80, 22)
hidden:SetText("Never")
hidden:Hide()
local chat = place(CreateFrame("ScrollingMessageFrame", "ChatFrame1", UIParent), 0, 0, 400, 150)
chat:EnableMouse(true)
chat:CreateFontString():SetText("[Someone]: psst")
Other = place(CreateFrame("Frame", "OtherWindow", UIParent), 600, 300, 200, 200)
Other:EnableMouse(true)
Other:Hide()
__menu = nil
Menu = { GetManager = function() return { GetOpenMenu = function() return __menu end } end }
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Tree(unittest.TestCase):
    def start(self):
        s = Session(self)
        s.lua.execute(b"__events = {} WuxianKit:On('*', function(topic, data) "
                      b"__events[#__events + 1] = { topic = topic, data = data } end)")
        s.lua.execute(SETUP)
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def call(self, s, cap, args="{}"):
        s.lua.execute(f"__answer = WuxianKit:Call({cap!r}, {args})".encode())
        return py(s.g("__answer"))

    def fails(self, s, code):
        ok, err = s.lua.eval(f"pcall(function() {code} end)".encode())
        self.assertFalse(ok, code)
        return err.decode()

    def ui(self, s):
        return [e["data"] for e in py(s.g("__events")) or [] if e["topic"] == "guide.ui"]

    def panel(self, s, **kw):
        args = ", ".join(f"{k} = {v}" for k, v in kw.items())
        tree = self.call(s, "guide.tree", "{ " + args + " }")
        return tree, {(n.get("text") or n["key"]): n for n in tree["windows"][0]["nodes"]}

    def test_a_window_as_nodes(self):
        s = self.start()
        tree, nodes = self.panel(s)
        self.assertEqual((tree["v"], tree["screen"]), (1, {"w": 1024, "h": 768, "unit": 1}))
        self.assertEqual([w["name"] for w in tree["windows"]], ["TestPanel"])       # the hidden window and chat are none
        win = tree["windows"][0]
        self.assertEqual((win["rect"], win["rows"], win["empty"]), ([100, 268, 400, 300], 4, 1))
        ok = nodes["OK"]
        self.assertEqual((ok["type"], ok["role"], ok["key"], ok["rect"]), ("Button", "button", "TestPanelOK", [120, 526, 80, 22]))
        self.assertRegex(ok["ref"], r"^ui:\d+$")
        self.assertEqual((nodes["sword"]["role"], nodes["sword"]["key"]), ("edit", "Search"))   # its parent's field
        self.assertEqual((nodes["Usable only"]["role"], nodes["Usable only"]["checked"]), ("check", True))
        self.assertIn("Test panel", nodes)                                          # a text, its color code gone
        self.assertNotIn("role", nodes["Test panel"])
        # a row: its cells' texts joined, gold, silver and copper one price; the auction behind it; selected
        row = nodes["9g 22s 0c | Sword 1"]
        self.assertEqual((row["role"], row["selected"], row["data"]),
                         ("row", True, {"auctionID": 77, "buyoutAmount": 92200, "itemID": 15258, "itemLevel": 65}))
        self.assertEqual(nodes["Sword 2"]["role"], "row")
        self.assertNotIn("selected", nodes["Sword 2"])
        # a bag slot: the item behind the icon; the empty slot is only counted
        self.assertEqual(nodes["Linen Cloth x12"]["data"], {"bag": 0, "slot": 2, "itemID": 2589, "count": 12})
        for gone in ("Never", "9", "22", "[Someone]: psst"):                        # hidden, folded into a row, chat
            self.assertNotIn(gone, nodes)
        # full: every frame; limit: so many, and how many more
        full, _ = self.panel(s, full="true", limit=400)
        self.assertEqual(len(full["windows"][0]["nodes"]), full["windows"][0]["count"])
        few, _ = self.panel(s, limit=3)
        self.assertEqual((len(few["windows"][0]["nodes"]), few["windows"][0]["more"]), (3, len(nodes) - 3))
        self.assertFalse(self.call(s, "guide.tree", "{ window = 'Nope' }")["windows"])       # none of that name

    def test_finding_and_pointing(self):
        s = self.start()
        hits = self.call(s, "guide.find", "{ text = 'SWORD 2' }")
        self.assertEqual([(h["text"], h["window"], h["role"]) for h in hits], [("Sword 2", "TestPanel", "row")])
        hits = self.call(s, "guide.find", "{ text = 'sword' }")                     # an exact text first
        self.assertEqual([h["text"] for h in hits], ["sword", "Sword 3", "Sword 2", "9g 22s 0c | Sword 1"][:1] + sorted(
            h["text"] for h in hits[1:]))
        self.assertEqual(len(hits), 4)
        self.assertEqual([h["text"] for h in self.call(s, "guide.find", "{ role = 'check' }")], ["Usable only"])
        self.assertFalse(self.call(s, "guide.find", "{ text = 'OK', window = 'Elsewhere' }"))
        self.assertIn("give text or role", self.fails(s, "WuxianKit:Call('guide.find', {})"))
        # a ref is a frame for the guide: this is how an unnamed row is pointed at
        ref = self.call(s, "guide.find", "{ text = 'Sword 3' }")[0]["ref"]
        self.assertEqual(self.call(s, "guide.highlight", f"{{ frame = '{ref}', text = 'This one' }}"),
                         {"frame": ref, "shown": True})
        self.call(s, "guide.tour", f"{{ steps = {{ {{ text = 'Pick it', frame = '{ref}' }} }} }}")
        self.assertIn("no node ui:99999 now", self.fails(s, "WuxianKit:Call('guide.highlight', { frame = 'ui:99999' })"))
        # the guide's own highlight and note are no part of the UI it reads
        self.assertEqual([w["name"] for w in self.call(s, "guide.tree")["windows"]], ["TestPanel"])
        self.call(s, "guide.clear")

    def test_blocked_disabled_and_secret(self):
        s = self.start()
        s.lua.execute(b"TestPanelOK:SetEnabled(false) "
                      b"local o = place(CreateFrame('Button', 'TestPanelOverlay', TestPanel), 100, 200, 400, 150) "
                      b"o:EnableMouse(true) o:SetFrameLevel(50) "
                      b"local go = place(CreateFrame('Button', 'TestPanelGo', o), 250, 250, 80, 22) go:SetText('Buy now') "
                      b"local sec = place(CreateFrame('Frame', 'TestPanelSecret', TestPanel), 120, 470, 100, 20) "
                      b"sec:CreateFontString():SetText('<secret>42') "
                      b"place(CreateFrame('Button', 'TestPanelOff', TestPanel), -30, 300, 20, 20):SetText('Page up') "
                      b"local shy = place(CreateFrame('Button', 'TestPanelShy', TestPanel), 420, 420, 40, 20) "
                      b"shy.IsEnabled = function() return '<secret>' end shy.IsMouseEnabled = shy.IsEnabled "
                      b"shy.GetFrameLevel = shy.IsEnabled shy.GetFrameStrata = shy.IsEnabled "
                      b"local unseen = place(CreateFrame('Button', 'TestPanelUnseen', TestPanel), 420, 390, 40, 20) "
                      b"unseen.IsShown = shy.IsEnabled")
        _, nodes = self.panel(s, full="true", limit=400)
        self.assertEqual((nodes["OK"].get("blocked"), nodes["OK"].get("disabled")), (True, True))   # under the overlay
        self.assertNotIn("blocked", nodes["Buy now"])                               # the dialog's own button is not
        self.assertNotIn("blocked", nodes["sword"])                                 # nor what the overlay leaves free
        # a frame wholly outside the screen is there (with full, marked), but is not told by default and never found
        self.assertEqual(nodes["Page up"]["offscreen"], True)
        self.assertNotIn("Page up", self.panel(s)[1])
        self.assertEqual(self.call(s, "guide.find", "{ text = 'page up' }"), {})
        # a yes / no the game keeps secret (a unit frame's parts) counts as no: such a frame is not blocking, not
        # disabled; one whose showing cannot be read is left out
        self.assertNotIn("disabled", nodes["TestPanelShy"])
        self.assertNotIn("TestPanelUnseen", nodes)
        secret = nodes["TestPanelSecret"]
        self.assertEqual((secret.get("secret"), secret.get("text")), (True, None))  # said so, never read

    def test_an_adapter(self):
        s = self.start()
        s.lua.execute(b"local b = place(CreateFrame('Button', 'TestPanelPet', TestPanel), 420, 300, 36, 36) "
                      b"WuxianKit.UITree:Adapter('pets', function(node, frame) "
                      b"  if node.key == 'TestPanelPet' then node.text, node.data = 'Wolf', { level = 12 } return 'row' end end)")
        _, nodes = self.panel(s)
        self.assertEqual((nodes["Wolf"]["role"], nodes["Wolf"]["data"]), ("row", {"level": 12}))

    def test_a_merchant(self):
        # a line of goods is a named frame holding a name, an icon button (its id is the index) and a price in buttons:
        # the adapter makes it one row with what the game knows of the thing; an empty line stays out
        s = self.start()
        s.lua.execute(rb"""
            local goods = { { name = "Light Shot", price = 10, stackCount = 200, numAvailable = -1, isUsable = true, isPurchasable = true },
                { name = "Hunter's Musket", price = 1324, stackCount = 1, numAvailable = 2, isUsable = false, isPurchasable = false },
                { name = "Tabard", price = 0, stackCount = 1, numAvailable = -1, isUsable = true, isPurchasable = true, hasExtendedCost = true } }
            C_MerchantFrame = { GetItemInfo = function(i) return goods[i] end, GetBuybackItemID = function(i) return 8170 end }
            function GetMerchantItemID(i) return 2500 + i end
            function GetMerchantItemCostInfo(i) return 1 end
            function GetMerchantItemCostItem(i, k) return 1, 30, nil, "Honor" end
            function GetNumBuybackItems() return 1 end
            function GetBuybackItemInfo(i) if i == 1 then return "Rugged Leather", 1, 500, 20 end end
            MerchantFrame = TestPanel
            for i = 1, 4 do
                local line = place(CreateFrame("Frame", "MerchantItem" .. i, TestPanel), 120, 400 - i * 20, 180, 18)
                line:CreateFontString():SetText(goods[i] and goods[i].name or "")
                local b = place(CreateFrame("Button", "MerchantItem" .. i .. "ItemButton", line), 120, 400 - i * 20, 18, 18)
                b:SetID(i)
                place(CreateFrame("Button", "MerchantItem" .. i .. "MoneyFrameCopperButton", line), 140, 400 - i * 20, 30, 10):SetText("10")
            end
            local back = place(CreateFrame("Frame", "MerchantBuyBackItem", TestPanel), 320, 220, 60, 40)
            place(CreateFrame("Button", "MerchantBuyBackItemItemButton", back), 320, 220, 40, 40)
        """)
        def goods():
            win = self.panel(s)[0]["windows"][0]
            return win, {n["key"]: (n["text"], n["data"]) for n in win["nodes"] if n.get("role") == "row" and "Merchant" in n["key"]}
        win, rows = goods()
        self.assertEqual(rows["MerchantItem1"], ("Light Shot x200 | 0g 0s 10c", {"merchant": 1, "itemID": 2501, "price": 10, "count": 200}))
        self.assertEqual(rows["MerchantItem2"], ("Hunter's Musket | 0g 13s 24c | stock 2", {
            "merchant": 2, "itemID": 2502, "price": 1324, "count": 1, "stock": 2, "usable": False, "purchasable": False}))
        self.assertEqual(rows["MerchantItem3"], ("Tabard | 30 Honor", {"merchant": 3, "itemID": 2503, "price": 0, "count": 1, "cost": "30 Honor"}))
        self.assertEqual(rows["MerchantBuyBackItem"], ("Rugged Leather x20 | 0g 5s 0c", {"buyback": 1, "itemID": 8170, "price": 500, "count": 20}))
        self.assertNotIn("MerchantItem4", rows)
        keys = [n["key"] for n in win["nodes"]]
        self.assertNotIn("MerchantItem1ItemButton", keys)                           # folded into its row
        self.assertNotIn("MerchantItem1MoneyFrameCopperButton", keys)
        # the buy-back tab: the same lines show what was sold
        s.lua.execute(b"MerchantFrame.selectedTab = 2")
        rows = goods()[1]
        self.assertEqual(rows["MerchantItem1"], ("Rugged Leather x20 | 0g 5s 0c", {"buyback": 1, "itemID": 8170, "price": 500, "count": 20}))
        self.assertNotIn("MerchantItem2", rows)

    def test_what_the_game_marks_for_interacting(self):
        # the icon over an NPC nearby is no frame: the unit "softinteract" names it, SetUnitCursorTexture its icon
        s = self.start()
        self.assertNotIn("interact", self.call(s, "guide.tree"))                    # nothing near
        s.lua.execute(rb"""
            __near = { name = "Innkeeper Gryshka", guid = "Creature-0-59708-1-4576511-6929-1D05A4ACF0", icon = "Cursor Cursor_Pickup_32" }
            local name, guid = UnitName, UnitGUID
            function UnitExists(u) return u == "softinteract" and __near ~= nil and not __near.object end
            function UnitName(u) if u == "softinteract" then return __near and __near.name end return name(u) end
            function UnitGUID(u) if u == "softinteract" then return __near and __near.guid end return guid(u) end
            function SetUnitCursorTexture(tex, u) tex.GetTexture = function() return __near and __near.icon end return __near ~= nil end
        """)
        self.assertEqual(self.call(s, "guide.tree")["interact"],
                         {"name": "Innkeeper Gryshka", "kind": "npc", "id": 6929, "cursor": "Pickup", "ready": True})
        s.lua.execute(b"__near.icon = 'Cursor Cursor_UnablePickup_32'")              # the grey icon: too far
        self.assertEqual(self.call(s, "guide.tree")["interact"],
                         {"name": "Innkeeper Gryshka", "kind": "npc", "id": 6929, "cursor": "Pickup", "ready": False})
        self.assertNotIn("interact", self.call(s, "guide.tree", "{ window = 'TestPanel' }"))
        # a thing of the world (no unit that exists, yet named), and a name that cannot be read
        s.lua.execute(b"__near = { name = 'Mailbox', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0', "
                      b"icon = 'Cursor Cursor_Mail_32', object = true }")
        self.assertEqual(self.call(s, "guide.tree")["interact"],
                         {"name": "Mailbox", "kind": "object", "id": 173221, "cursor": "Mail", "ready": True})
        s.lua.execute(b"__near = { name = '<secret>x', guid = 'Creature-0-1-1-1-77-00' }")
        self.assertEqual(self.call(s, "guide.tree")["interact"]["secret"], True)
        self.assertNotIn("name", self.call(s, "guide.tree")["interact"])
        # while watching, a change is told (once): the grey icon, it turning lit, nothing marked any more
        s.lua.execute(b"__near = nil")
        self.call(s, "guide.tree", "{ watch = 30 }")
        s.lua.execute(b"__near = { name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0', "
                      b"icon = 'Cursor Cursor_UnablePickup_32' }")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        s.lua.execute(b"__near.icon = 'Cursor Cursor_Pickup_32'")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        s.lua.execute(b"__near = nil")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        near = {"kind": "interact", "op": 0, "name": "Innkeeper Gryshka", "id": 6929, "cursor": "Pickup"}
        self.assertEqual([e for e in self.ui(s) if e["kind"] == "interact"], [
            dict(near, ready=False), dict(near, ready=True), {"kind": "interact", "op": 0}])

    HUD = rb"""
        -- the player's and the target's frame (the target's target inside it), an action bar of three buttons (a
        -- spell, an item, an empty one), the bags' bar (the backpack and a slot with no bag)
        function UnitExists(u) return u == "player" or (__target ~= nil and (u == "target" or u == "targettarget")) end
        local name, guid, level = UnitName, UnitGUID, UnitLevel
        function UnitName(u)
            if u == "target" then return __target.name end
            if u == "targettarget" then return "<secret>x" end
            return name(u)
        end
        function UnitGUID(u)
            if u == "target" then return "Creature-0-9735-1-4006220-3309-E71F4166AA" end
            if u == "targettarget" then return "Player-1-00000002" end
            return guid(u)
        end
        function UnitLevel(u) if u == "target" then return -1 end if u == "targettarget" then return 60 end return level(u) end
        function UnitHealth(u) return "<secret>h" end
        function UnitHealthMax(u) return 400 end
        function UnitIsDeadOrGhost(u) return u == "target" end
        PlayerFrame = place(CreateFrame("Button", "PlayerFrame", UIParent), 20, 660, 230, 100)
        PlayerFrame.unit = "player"
        PlayerFrame:EnableMouse(true)
        TargetFrame = place(CreateFrame("Button", "TargetFrame", UIParent), 260, 660, 230, 100)
        TargetFrame.unit = "target"
        TargetFrame:EnableMouse(true)
        TargetFrame:Hide()
        local tot = place(CreateFrame("Button", "TargetFrameToT", TargetFrame), 380, 620, 120, 50)
        tot.unit = "targettarget"
        MainActionBar = place(CreateFrame("Frame", "MainActionBar", UIParent), 0, 0, 560, 45)
        MainActionBar:EnableMouse(true)
        for i = 1, 3 do
            local box = place(CreateFrame("Frame", "MainActionBarButtonContainer" .. i, MainActionBar), (i - 1) * 46, 0, 45, 45)
            local b = place(CreateFrame("Button", "ActionButton" .. i, box), (i - 1) * 46, 0, 45, 45)
            b.action, b.commandName = 72 + i, "ACTIONBUTTON" .. i
            b:EnableMouse(true)
        end
        __actions = { [73] = { "spell", 78 }, [74] = { "item", 117 } }
        function HasAction(slot) return __actions[slot] ~= nil end
        function GetActionInfo(slot) local a = __actions[slot] if a then return a[1], a[2] end end
        C_Spell.GetSpellName = function(id) return id == 78 and "Heroic Strike" or nil end
        C_Item.GetItemNameByID = function(id) return id == 117 and "Tough Jerky" or nil end
        function GetBindingKey(command) return command:match("%d+$") end
        function GetActionCount(slot) return 5 end
        function IsUsableAction(slot) return slot == 74 end
        function GetActionCooldown(slot) if slot == 74 then return GetTime() - 2, 10 end return 0, 0 end
        BagsBar = place(CreateFrame("Frame", "BagsBar", UIParent), 700, 0, 300, 45)
        local pack = place(CreateFrame("Button", "MainMenuBarBackpackButton", BagsBar), 950, 0, 45, 45)
        pack.GetBagID = function() return 0 end
        pack.GetItemID = function() end
        local none = place(CreateFrame("Button", "CharacterBag0Slot", BagsBar), 900, 0, 45, 45)
        none.GetBagID = function() return 3 end
        none.GetItemID = function() end
        none:SetID(31)
        C_Container.GetContainerNumSlots = function(bag) return bag == 0 and 16 or 0 end
        C_Container.GetContainerNumFreeSlots = function(bag) return bag == 0 and 4 or 0 end
        C_Container.GetBagName = function(bag) return bag == 0 and "Backpack" or nil end
    """

    def hud(self, s, **kw):
        args = ", ".join(f"{k} = {v}" for k, v in kw.items())
        tree = self.call(s, "guide.tree", "{ " + args + " }")
        return tree, {h["name"]: h for h in tree.get("hud") or []}

    def test_the_hud(self):
        # what is always on the screen (the unit frames, the action bars, the bags' bar) is given beside the windows
        s = self.start()
        self.assertNotIn("hud", self.call(s, "guide.tree"))                         # none of it is there
        s.lua.execute(self.HUD)
        tree, hud = self.hud(s)
        self.assertEqual([w["name"] for w in tree["windows"]], ["TestPanel"])       # no window among it
        self.assertEqual(list(hud), ["PlayerFrame", "MainActionBar", "BagsBar"])    # the target's frame does not show
        # the player's frame: who it shows; a health that cannot be read is left out
        me = hud["PlayerFrame"]["nodes"][0]
        self.assertEqual((me["key"], me["text"], me["data"]), ("PlayerFrame", "Wuxian Forever Lv8", {
            "unit": "player", "kind": "player", "name": "Wuxian Forever", "level": 8, "class": "PRIEST"}))
        # an action button: what it holds and its key; what changes all the time only in the data; an empty one counted
        bar = hud["MainActionBar"]
        rows = {n["key"]: (n["text"], n["data"]) for n in bar["nodes"] if n.get("role") == "row"}
        self.assertEqual(rows, {
            "ActionButton1": ("Heroic Strike [1]", {"action": 73, "kind": "spell", "id": 78, "bind": "1", "usable": False}),
            "ActionButton2": ("Tough Jerky [2]", {"action": 74, "kind": "item", "id": 117, "bind": "2", "count": 5,
                                                  "cooldown": 8})})
        self.assertEqual((bar["rows"], bar["empty"]), (2, 1))
        # the bags' bar: a bag and how full it is; a slot with no bag is counted, and is no bag slot holding nothing
        bags = hud["BagsBar"]
        self.assertEqual([(n["text"], n["data"]) for n in bags["nodes"] if n.get("role") == "row"],
                         [("Backpack 12/16", {"bag": 0, "size": 16, "free": 4})])
        self.assertEqual(bags["empty"], 1)
        # one of it by name, none of it, and finding in it (after the windows)
        tree, hud = self.hud(s, window="'MainActionBar'")
        self.assertEqual((tree["windows"], list(hud)), ({}, ["MainActionBar"]))
        self.assertNotIn("hud", self.call(s, "guide.tree", "{ hud = false }"))
        found = self.call(s, "guide.find", "{ text = 'heroic' }")
        self.assertEqual([(n["window"], n["key"]) for n in found], [("MainActionBar", "ActionButton1")])
        # watching: a press on a bar counts as an operation, the bar does not become the current window; a target
        # taken is told, its frame holding the target's target as a row (its name unreadable); so is the target lost
        self.call(s, "guide.tree", "{ watch = 30 }")
        s.lua.execute(b"__foci = { ActionButton1 }")
        s.fire("GLOBAL_MOUSE_DOWN", b"LeftButton")
        s.fire("GLOBAL_MOUSE_UP", b"LeftButton")
        s.run(1)
        self.assertEqual(py(s.lua.eval(b"WuxianKit.UITree.watch.ops")), 1)
        self.assertEqual(py(s.lua.eval(b"WuxianKit.UITree.watch.panel:GetName()")), "TestPanel")
        s.lua.execute(b"__target = { name = 'Karus' } TargetFrame:Show()")
        s.run(1)
        self.assertEqual(self.ui(s)[-1], {"kind": "open", "window": "TargetFrame", "op": 1})
        target = self.hud(s)[1]["TargetFrame"]["nodes"]
        self.assertEqual((target[0]["text"], target[0]["data"]), ("Karus Lv??", {
            "unit": "target", "kind": "npc", "id": 3309, "name": "Karus", "level": -1, "dead": True}))
        tot = [n for n in target if n["key"] == "TargetFrameToT"][0]
        self.assertEqual((tot["role"], tot.get("text"), tot["secret"], tot["data"]),
                         ("row", None, True, {"unit": "targettarget", "kind": "player", "level": 60}))
        s.lua.execute(b"__target = nil TargetFrame:Hide()")
        s.run(1)
        self.assertEqual(self.ui(s)[-1], {"kind": "close", "window": "TargetFrame", "op": 1})
        # the inspector lists it after the windows
        s.g("SlashCmdList")[b"WUXIANKIT"](b"tree")
        s.run(1)
        text = s.g("WuxianKitUITreeInspector")[b"text"][b"text"].decode()
        for part in ("== MainActionBar ==", "Heroic Strike [1]", "#78", "Backpack 12/16"):
            self.assertIn(part, text)
        self.assertLess(text.index("== TestPanel"), text.index("== MainActionBar =="))

    def test_watching(self):
        s = self.start()
        watch = lambda: py(s.lua.eval(b"WuxianKit.UITree.watch.on"))
        self.assertFalse(watch())                                                   # nobody asked: nothing runs
        self.call(s, "guide.tree", "{ watch = 30 }")
        self.assertTrue(watch())
        # a press begins an operation; the button's new text is a change of its window, told once gathered
        s.lua.execute(b"__foci = { TestPanelOK }")
        s.fire("GLOBAL_MOUSE_DOWN", b"LeftButton")
        s.lua.execute(b"TestPanelOK:SetText('Go')")
        s.fire("GLOBAL_MOUSE_UP", b"LeftButton")
        s.run(1.5)
        self.assertEqual(py(s.lua.eval(b"WuxianKit.UITree.watch.ops")), 1)
        self.assertEqual(py(s.lua.eval(b"WuxianKit.UITree.watch.clicked.text")), "OK")
        self.assertEqual(self.ui(s), [{"kind": "change", "window": "TestPanel", "op": 1, "added": 0, "removed": 0, "changed": 1}])
        # a window opens (it becomes the current one) and closes; so does a menu
        s.lua.execute(b"OtherWindow:Show()")
        s.run(0.5)
        self.assertEqual(self.ui(s)[-1], {"kind": "open", "window": "OtherWindow", "op": 1})
        self.assertEqual(py(s.lua.eval(b"WuxianKit.UITree.watch.panel:GetName()")), "OtherWindow")
        self.assertEqual([w["name"] for w in self.call(s, "guide.tree")["windows"]], ["OtherWindow", "TestPanel"])
        s.lua.execute(b"OtherWindow:Hide() __menu = place(CreateFrame('Frame', nil, nil), 500, 500, 120, 80) "
                      b"local item = place(CreateFrame('Button', nil, __menu), 500, 540, 120, 20) "
                      b"item:CreateFontString():SetText('Rare') item:CreateTexture():SetAtlas('common-dropdown-ticksquare') "
                      b"item:CreateTexture():SetAtlas('common-dropdown-icon-checkmark-yellow')")
        s.run(0.5)
        kinds = [(e["kind"], e["window"]) for e in self.ui(s)[-2:]]
        self.assertEqual(sorted(kinds), [("close", "OtherWindow"), ("menu", "open")])
        menu = self.call(s, "guide.tree")["menu"]["nodes"]
        self.assertEqual([(n["text"], n["role"], n["checked"]) for n in menu if n.get("text")], [("Rare", "check", True)])
        self.assertEqual(self.call(s, "guide.find", "{ text = 'rare' }")[0]["window"], "menu")
        s.lua.execute(b"__menu = nil")
        s.run(0.5)
        self.assertEqual((self.ui(s)[-1]["kind"], self.ui(s)[-1]["window"]), ("menu", "closed"))
        # the lease runs out: the watching stops
        s.run(31)
        self.assertFalse(watch())

    def test_the_inspector(self):
        s = self.start()
        s.g("SlashCmdList")[b"WUXIANKIT"](b"tree")
        win = s.g("WuxianKitUITreeInspector")
        self.assertTrue(win[b"shown"])
        self.assertTrue(py(s.lua.eval(b"WuxianKit.UITree.watch.on")))                 # while it shows, the UI is watched
        text = win[b"text"][b"text"].decode()
        for part in ("== TestPanel (current) ==", "Button TestPanelOK \"OK\" [120,526 80x22]", "[x] CheckButton TestPanelCheck",
                     "4 rows, 1 empty", "[selected] ", "Linen Cloth x12", "#2589"):
            self.assertIn(part, text)
        self.assertNotIn("psst", text)
        # it is no window of the tree itself
        self.assertEqual([w["name"] for w in self.call(s, "guide.tree")["windows"]], ["TestPanel"])
        click(win[b"close"])
        self.assertFalse(win[b"shown"])
        self.assertFalse(py(s.lua.eval(b"WuxianKit.UITree.watch.on")))
        s.g("SlashCmdList")[b"WUXIANKIT"](b"tree")                                    # and back, by the command
        self.assertTrue(win[b"shown"])


if __name__ == "__main__":
    unittest.main()
