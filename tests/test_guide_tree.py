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



def py_rows(t):
    """a Lua list of frames as a Python list (the frames stay Lua tables)"""
    out, i = [], 1
    while t[i] is not None:
        out.append(t[i])
        i += 1
    return out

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
        return tree, {(n.get("label") or n.get("text") or n["key"]): n for n in tree["windows"][0]["nodes"]}

    def test_a_window_as_nodes(self):
        s = self.start()
        tree, nodes = self.panel(s)
        self.assertEqual((tree["v"], tree["screen"]), (2, {"w": 1024, "h": 768, "unit": 1}))
        self.assertIsInstance(tree["seq"], int)                                     # where the numbered stream is now
        for slot in ("soft", "interaction"):                                        # State.lua's slots: false when none
            self.assertTrue(tree[slot] is False or isinstance(tree[slot], dict), slot)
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
        self.assertEqual(nodes["Linen Cloth"]["data"], {"bag": 0, "slot": 2, "itemID": 2589, "count": 12})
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
        self.assertIn("give text, role, type, path, data or interaction", self.fails(s, "WuxianKit:Call('guide.find', {})"))
        # a ref is a frame for the guide: this is how an unnamed row is pointed at
        ref = self.call(s, "guide.find", "{ text = 'Sword 3' }")[0]["ref"]
        shown = self.call(s, "guide.highlight", f"{{ frame = '{ref}', text = 'This one' }}")
        self.assertEqual((shown["frame"], shown["shown"]), (ref, True))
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
                     "4 rows, 1 empty", "[selected] ", "#2589"):          # (an adapter's label: the inspector's to show)
            self.assertIn(part, text)
        self.assertNotIn("psst", text)
        # it is no window of the tree itself
        self.assertEqual([w["name"] for w in self.call(s, "guide.tree")["windows"]], ["TestPanel"])
        click(win[b"close"])
        self.assertFalse(win[b"shown"])
        self.assertFalse(py(s.lua.eval(b"WuxianKit.UITree.watch.on")))
        s.g("SlashCmdList")[b"WUXIANKIT"](b"tree")                                    # and back, by the command
        self.assertTrue(win[b"shown"])

    def test_the_state_debugger(self):
        """/wk sm: the slots, the stream with what moved each item, and the JSON asked of WoWBridge.Call as the App's is"""
        s = self.start()
        s.lua.execute(b"""
            __calls = {}
            WoWBridge = { Call = function(addon, name, args)
                __calls[#__calls + 1] = { addon = addon, name = name, args = args }
                return '{"ok":true,"result":{"seq":' .. WuxianKit.UITree.seq .. ',"menu":{"open":true},"popup":false}}'
            end }
        """)
        s.g("SlashCmdList")[b"WUXIANKIT"](b"sm")
        win = s.g("WuxianKitStateDebugger")
        self.assertTrue(win[b"shown"])
        self.assertTrue(py(s.lua.eval(b"WuxianKit.UITree.watch.on")))                 # it holds the watching
        s.lua.execute(b"WuxianKit.UITree.state.menu = { open = true } WuxianKit.UITree:Push('menu', false, { open = true }, { by = 'Menu.OpenMenu' })")
        s.run(1)
        rows = [r[b"cols"][1][b"text"].decode() + " " + r[b"text"][b"text"].decode() for r in py_rows(win[b"slotRows"])]
        self.assertTrue(any(r.startswith("menu") and "open" in r for r in rows), rows)
        stream = [r[b"text"][b"text"].decode() for r in py_rows(win[b"streamRows"]) if r[b"shown"]]
        self.assertIn("Menu.OpenMenu", stream[0])
        # the JSON is WoWBridge.Call's answer as it is, for guide.state
        last = py(s.g("__calls"))[-1]
        self.assertEqual((last["addon"], last["name"]), ("WuxianKit", "guide.state"))
        self.assertEqual(win[b"json"][b"text"].decode(), '{"ok":true,"result":{"seq":%d,"menu":{"open":true},"popup":false}}'
                         % self.lua(s, "WuxianKit.UITree.seq"))
        # a stream row picked: guide.changes from just before it, of its slot
        click(py_rows(win[b"streamRows"])[0])
        s.run(1)
        last = py(s.g("__calls"))[-1]
        self.assertEqual((last["name"], last["args"]["slots"]), ("guide.changes", ["menu"]))
        # marking it: a review
        seq = self.lua(s, "WuxianKit.UITree.seq")
        s.lua.execute(f"WuxianKit.UITree:Review('unwanted', {seq})".encode())
        self.assertEqual(self.call(s, "guide.reviews")["reviews"][0]["item"]["by"], "Menu.OpenMenu")
        # the panel is none of the tree's windows
        self.assertNotIn("WuxianKitStateDebugger", [w["name"] for w in self.call(s, "guide.tree")["windows"]])
        click(win[b"close"])
        self.assertFalse(win[b"shown"])

    # ---- v2: paths, labels, a node's facts, what a pixel falls on, guide.tree's and guide.find's new arguments

    def lua(self, s, code):
        """the value of a Lua expression, as Python"""
        return py(s.lua.eval(code.encode() if isinstance(code, str) else code))

    def test_paths(self):
        # a path finds a frame again: its global name, else its parent's path and the field holding it, else [n]
        s = self.start()
        path = lambda f: self.lua(s, f"WuxianKit.UITree:Path({f})")
        self.assertEqual(path("TestPanelOK"), "TestPanelOK")
        self.assertEqual(path("TestPanel.Search"), "TestPanel.Search")
        self.assertEqual(path("TestPanel.List"), "TestPanel.List")
        self.assertEqual(path("select(2, TestPanel.List:GetChildren())"), "TestPanel.List[2]")
        self.assertEqual(path("TestPanel.List:GetChildren().MoneyDisplay.GoldDisplay"),
                         "TestPanel.List[1].MoneyDisplay.GoldDisplay")
        self.assertIsNone(path("CreateFrame('Frame')"))                             # no named ancestor: no path
        for p, f in (("TestPanelOK", "TestPanelOK"), ("TestPanel.Search", "TestPanel.Search"),
                     ("TestPanel.List[2]", "select(2, TestPanel.List:GetChildren())"),
                     ("TestPanel.List[1].MoneyDisplay.GoldDisplay", "TestPanel.List:GetChildren().MoneyDisplay.GoldDisplay")):
            self.assertTrue(self.lua(s, f"WuxianKit.UITree:Resolve({p!r}) == {f}"), p)
        for p in ("Nope", "TestPanel.Nope", "TestPanel.List[9]", "TestPanel.List[0]", "TestPanel.List[x]", "TestPanel.GetName", ""):
            self.assertIsNone(self.lua(s, f"WuxianKit.UITree:Resolve({p!r})"), p)
        ref = self.call(s, "guide.find", "{ text = 'Sword 2' }")[0]["ref"]
        self.assertTrue(self.lua(s, f"WuxianKit.UITree:Resolve({ref!r}) == select(2, TestPanel.List:GetChildren())"))
        # every node of the tree carries its path
        _, nodes = self.panel(s)
        self.assertEqual((nodes["OK"]["path"], nodes["sword"]["path"], nodes["Sword 2"]["path"]),
                         ("TestPanelOK", "TestPanel.Search", "TestPanel.List[2]"))
        self.assertEqual(nodes["Linen Cloth"]["path"], "TestPanel[5]")

    def test_labels_and_adapter_order(self):
        # an adapter names a thing in `label`, the screen's text stays in `text`; a node with a label is telling and
        # found by it; opts.before puts an adapter in front of another
        s = self.start()
        s.lua.execute(rb"""
            local T = WuxianKit.UITree
            place(CreateFrame('Button', 'TestPanelPet', TestPanel), 420, 300, 36, 36)
            place(CreateFrame('Frame', 'TestPanelBadge', TestPanel), 420, 340, 36, 20)
            __pet = 'Wolf'
            __first = T.adapters[1].name
            T:Adapter('pets', function(node, frame)
                if node.key == 'TestPanelPet' then node.label, node.data = __pet, { level = 12 } return 'row' end
                if node.key == 'TestPanelBadge' then node.label = 'Elite' end
            end, { before = __first })
        """)
        _, nodes = self.panel(s)
        self.assertEqual((nodes["Wolf"]["label"], nodes["Wolf"].get("text"), nodes["Wolf"]["role"], nodes["Wolf"]["data"]),
                         ("Wolf", None, "row", {"level": 12}))
        self.assertEqual((nodes["Elite"]["key"], nodes["Elite"].get("role")), ("TestPanelBadge", None))
        self.assertEqual([h["key"] for h in self.call(s, "guide.find", "{ text = 'WOLF' }")], ["TestPanelPet"])
        # the order: before another, replaced in its place, moved, appended when the other is unknown
        names = lambda: self.lua(s, "(function() local t = {} for i, a in ipairs(WuxianKit.UITree.adapters) do "
                                    "t[i] = a.name end return t end)()")
        first = self.lua(s, "__first")
        self.assertEqual(names()[:2], ["pets", first])
        s.lua.execute(b"WuxianKit.UITree:Adapter('pets', function() end)")
        self.assertEqual(names()[:2], ["pets", first])                              # replaced where it was
        s.lua.execute(b"WuxianKit.UITree:Adapter('pets', function() end, { before = 'nobody' })")
        self.assertEqual((names()[0], names()[-1]), (first, "pets"))
        s.lua.execute(f"WuxianKit.UITree:Adapter('late', function() end, {{ before = {first!r} }})".encode())
        self.assertEqual(names()[:2], ["late", first])
        self.assertEqual(names().count("pets"), 1)
        # a label that changes is a change of its window while watching
        s.lua.execute(f"WuxianKit.UITree:Adapter('pets', function(node) if node.key == 'TestPanelPet' then "
                      f"node.label = __pet return 'row' end end, {{ before = 'late' }})".encode())
        self.call(s, "guide.tree", "{ watch = 30 }")
        s.lua.execute(b"__pet = 'Bear'")
        s.run(1.5)
        self.assertEqual([(e["kind"], e["changed"]) for e in self.ui(s)], [("change", 1)])

    # what the mock lacks of a frame, as the client has it (on the method table every frame shares here)
    FACTS = rb"""
        local R = getmetatable(CreateFrame("Frame")).__index
        function R:IsProtected() return self.protected or false end
        function R:SetClipsChildren(v) self.clips = v and true or false end
        function R:DoesClipChildren() return self.clips or false end
        function R:IsMouseClickEnabled() return self.mouse or false end
        function R:EnableMouseWheel(v) self.wheel = v and true or false end
        function R:IsMouseWheelEnabled() return self.wheel or false end
        function R:SetMaxLetters(n) self.maxLetters = n end
        function R:GetMaxLetters() return self.maxLetters or 0 end
        function R:SetNumeric(v) self.numeric = v end
        function R:IsNumeric() return self.numeric or false end
        function R:IsMultiLine() return self.multiline or false end
        function R:SetPassword(v) self.password = v end
        function R:IsPassword() return self.password or false end
        function R:SetMinMaxValues(a, b) self.range = { a, b } end
        function R:GetMinMaxValues() return unpack(self.range or { 0, 0 }) end
        function R:SetValue(v) self.value = v end
        function R:GetValue() return self.value or 0 end
        function R:SetValueStep(v) self.step = v end
        function R:GetValueStep() return self.step or 0 end
        function R:GetVerticalScrollRange() return self.scrollRange or 0 end
        -- the OK button as the client makes one: it takes the mouse, answers a click and the pointer, is protected,
        -- has a tooltip text; registered for both buttons after the tree was loaded
        TestPanelOK:EnableMouse(true)
        TestPanelOK:SetScript("OnClick", function() end)
        TestPanelOK:SetScript("OnEnter", function() end)
        TestPanelOK:RegisterForClicks("LeftButtonUp", "RightButtonUp")
        TestPanelOK.tooltipText = "|cffffffffConfirm|r the order"
        TestPanelOK.protected = true
        TestPanel.Search:SetMaxLetters(12)
        local pw = place(CreateFrame("EditBox", "TestPanelPassword", TestPanel), 360, 462, 100, 16)
        pw:SetPassword(true)
        pw:SetText("hunter2")
        local sl = place(CreateFrame("Slider", "TestPanelSlider", TestPanel), 330, 230, 60, 16)
        sl:SetMinMaxValues(1, 10)
        sl:SetValue(3)
        sl:SetValueStep(1)
        -- a scroll frame (520..600 x 400..440 units) whose child holds a button half in view and one out of it
        local sc = place(CreateFrame("ScrollFrame", "TestPanelScroll", TestPanel), 520, 400, 80, 40)
        sc:SetVerticalScroll(20)
        sc.scrollRange = 100
        local child = place(CreateFrame("Frame", nil, sc), 520, 380, 80, 100)
        sc:SetScrollChild(child)
        local half = place(CreateFrame("Button", nil, child), 530, 420, 40, 40)
        half:EnableMouse(true)
        local gone = place(CreateFrame("Button", nil, child), 530, 300, 40, 20)
        gone:EnableMouse(true)
    """

    def node(self, s, target, depth=None):
        args = f"{{ path = {target!r}" + (f", depth = {depth}" if depth is not None else "") + " }"
        return self.call(s, "guide.node", args)

    def test_a_node_and_its_facts(self):
        s = self.start()
        s.lua.execute(self.FACTS)
        ok = self.node(s, "TestPanelOK")
        self.assertEqual({k: ok.get(k) for k in ("path", "type", "role", "key", "text", "rect", "name", "parent", "children",
                                                  "shown", "visible", "z", "scale", "clip", "hit", "mouse", "protected",
                                                  "scripts", "clicks", "tip")}, {
            "path": "TestPanelOK", "type": "Button", "role": "button", "key": "TestPanelOK", "text": "OK",
            "rect": [120, 526, 80, 22], "name": "TestPanelOK", "parent": "TestPanel", "children": 0, "shown": True,
            "visible": True, "z": 300002, "scale": 1, "clip": [120, 526, 80, 22], "hit": [160, 537],
            "mouse": {"enabled": True, "click": True, "wheel": False}, "protected": True,
            "scripts": ["OnClick", "OnEnter"], "clicks": ["LeftButtonUp", "RightButtonUp"], "tip": "Confirm the order"})
        self.assertRegex(ok["ref"], r"^ui:\d+$")
        self.assertNotIn("blocked", ok)
        self.assertEqual(self.call(s, "guide.node", f"{{ ref = {ok['ref']!r} }}")["key"], "TestPanelOK")   # by its ref
        # an edit box, a password box (its text never read, in the tree neither), a slider, a scroll frame
        self.assertEqual(self.node(s, "TestPanel.Search")["edit"], {
            "value": "sword", "focus": False, "max": 12, "numeric": False, "multiline": False, "password": False})
        pw = self.node(s, "TestPanelPassword")
        self.assertEqual((pw["edit"], pw.get("text")), (
            {"focus": False, "max": 0, "numeric": False, "multiline": False, "password": True}, None))
        self.assertNotIn("hunter2", repr(self.call(s, "guide.tree", "{ full = true, limit = 400 }")))
        self.assertEqual(self.node(s, "TestPanelSlider")["slider"], {"value": 3, "min": 1, "max": 10, "step": 1})
        scroll = self.node(s, "TestPanelScroll", depth=2)
        self.assertEqual((scroll["scroll"], scroll["children"]), ({"offset": 20, "range": 100}, 1))
        # what the scroll frame cuts off: half a button is seen (and clicked there), the other not at all
        half, gone = scroll["kids"][0]["kids"]
        self.assertEqual((half["path"], half["rect"], half["clip"], half["hit"]),
                         ("TestPanelScroll.scrollChild[1]", [530, 308, 40, 40], [530, 328, 40, 20], [550, 338]))
        self.assertEqual((gone["clip"], gone.get("hit"), gone.get("blocked")), (False, None, None))
        # a frame that takes no mouse and holds nothing that does: a click goes through it, it blocks nothing
        name = self.node(s, "TestPanel.List[2][1]")
        self.assertEqual((name["text"], name["clip"], name.get("hit"), name.get("blocked")),
                         ("Sword 2", [200, 360, 200, 28], None, None))
        # a list: its rows (with their texts as the tree reads them) as kids, their cells one level down
        lst = self.node(s, "TestPanel.List", depth=2)
        self.assertEqual([(k["path"], k["role"], k["text"]) for k in lst["kids"]], [
            ("TestPanel.List[1]", "row", "9g 22s 0c | Sword 1"), ("TestPanel.List[2]", "row", "Sword 2"),
            ("TestPanel.List[3]", "row", "Sword 3")])
        self.assertEqual([k["path"] for k in lst["kids"][0]["kids"]], ["TestPanel.List[1][1]", "TestPanel.List[1].MoneyDisplay"])
        self.assertEqual(lst["hit"], lst["kids"][0]["hit"])                         # the list itself: where its first row takes it
        self.assertNotIn("kids", self.node(s, "TestPanel.List"))                    # depth 0: none
        # an adapter may tell the clicks the hook could not hear (registered before the tree was loaded)
        s.lua.execute(b"WuxianKit.UITree:Adapter('slots', function(node) if node.key == 'TestPanelSlider' then "
                      b"node.clicks = { 'LeftButtonUp' } end end, { before = WuxianKit.UITree.adapters[1].name })")
        self.assertEqual(self.node(s, "TestPanelSlider")["clicks"], ["LeftButtonUp"])
        # a hidden frame still has facts; nothing is seen of it
        hidden = self.node(s, "TestPanelHidden")
        self.assertEqual((hidden["shown"], hidden["visible"], hidden["text"], hidden["clip"], hidden.get("hit")),
                         (False, False, "Never", False, None))
        # a yes / no the game keeps secret is left out, never guessed, and the node says so
        s.lua.execute(b"local shy = place(CreateFrame('Button', 'TestPanelShy', TestPanel), 420, 420, 40, 20) "
                      b"shy.IsMouseEnabled = function() return '<secret>' end shy.IsProtected = shy.IsMouseEnabled")
        shy = self.node(s, "TestPanelShy")
        self.assertEqual((shy["mouse"].get("enabled"), shy.get("protected"), shy["secret"]), (None, None, True))
        # none such
        self.assertIn("no frame Nope.Thing now", self.fails(s, "WuxianKit:Call('guide.node', { path = 'Nope.Thing' })"))
        self.assertIn("give path or ref", self.fails(s, "WuxianKit:Call('guide.node', {})"))
        self.assertIsNone(self.lua(s, "(WuxianKit.UITree:Node('ui:99999'))"))

    def test_where_a_click_lands(self):
        # hit: the middle when free, else another point of it; none (and blocked) when all of it is covered
        s = self.start()
        s.lua.execute(self.FACTS)
        s.lua.execute(b"local o = place(CreateFrame('Button', 'TestPanelOverlay', TestPanel), 100, 200, 400, 150) "
                      b"o:EnableMouse(true) o:SetFrameLevel(50) "
                      b"local mask = place(CreateFrame('Frame', 'TestPanelMask', TestPanel), 520, 200, 100, 50) "
                      b"mask:EnableMouse(true) mask:SetFrameLevel(50) "
                      b"place(CreateFrame('Button', 'TestPanelEdge', TestPanel), 540, 240, 40, 20):EnableMouse(true)")
        ok = self.node(s, "TestPanelOK")
        self.assertEqual((ok.get("hit"), ok["blocked"], ok["clip"]), (None, True, [120, 526, 80, 22]))
        edge = self.node(s, "TestPanelEdge")                                        # its lower half lies under the mask
        self.assertEqual((edge["rect"], edge["hit"], edge["blocked"]), ([540, 508, 40, 20], [560, 513], True))
        # T:At: what a pixel falls on, in a window, the menu or the HUD; false elsewhere
        at = lambda x, y: self.call(s, "guide.at", f"{{ x = {x}, y = {y} }}")
        hit = at(560, 513)
        self.assertEqual((hit["window"], hit["node"]["key"], hit["node"]["hit"]), ("TestPanel", "TestPanelEdge", [560, 513]))
        self.assertEqual(at(560, 520)["node"]["key"], "TestPanelMask")              # the mask is over the edge there
        self.assertEqual(at(160, 537)["node"]["key"], "TestPanelOverlay")
        self.assertEqual(at(300, 280)["node"]["key"], "TestPanel")                  # the panel itself takes it
        self.assertEqual(at(550, 338)["node"]["path"], "TestPanelScroll.scrollChild[1]")
        self.assertFalse(at(550, 315))                                               # the half button, where the scroll frame cuts it off
        self.assertFalse(at(1000, 10))                                               # nothing there
        self.assertFalse(at(10, 700))                                                # the chat: no window
        # a menu, and a part of the HUD
        s.lua.execute(b"__menu = place(CreateFrame('Frame', nil, nil), 500, 500, 120, 80) "
                      b"local item = place(CreateFrame('Button', nil, __menu), 500, 540, 120, 20) item:EnableMouse(true) "
                      b"item:CreateFontString():SetText('Rare') "
                      b"BagsBar = place(CreateFrame('Frame', 'BagsBar', UIParent), 700, 0, 300, 45) BagsBar:EnableMouse(true)")
        menu = at(560, 218)
        self.assertEqual((menu["window"], menu["node"]["text"], menu["node"].get("path")), ("menu", "Rare", None))
        self.assertEqual((at(800, 750)["window"], at(800, 750)["node"]["key"]), ("BagsBar", "BagsBar"))

    def test_tree_arguments(self):
        s = self.start()
        s.lua.execute(b"place(CreateFrame('Button', 'TestPanelOff', TestPanel), -30, 300, 20, 20):SetText('Page up')")
        # brief: the windows without their nodes
        win = self.call(s, "guide.tree", "{ brief = true }")["windows"][0]
        self.assertEqual((win["name"], win["rect"], win["rows"], win["empty"], "nodes" in win), ("TestPanel", [100, 268, 400, 300], 4, 1, False))
        self.assertGreater(win["count"], 10)
        # fields: a node keeps only those (and its ref)
        nodes = self.call(s, "guide.tree", "{ fields = { 'text', 'role' } }")["windows"][0]["nodes"]
        self.assertTrue(all(set(n) <= {"ref", "text", "role"} for n in nodes))
        self.assertIn({"text", "role", "ref"}, [set(n) for n in nodes])
        # depth: so deep at most (the window itself is 0)
        self.assertEqual([n.get("text") for n in self.call(s, "guide.tree", "{ depth = 0 }")["windows"][0]["nodes"]], ["Test panel"])
        one = {n.get("text") or n["key"] for n in self.call(s, "guide.tree", "{ depth = 1 }")["windows"][0]["nodes"]}
        self.assertIn("OK", one)
        self.assertNotIn("Sword 2", one)
        # include: empty slots (data.empty), what lies off the screen
        _, nodes = self.panel(s, include="{ 'empty' }")
        empty = [n for n in nodes.values() if (n.get("data") or {}).get("empty")]
        self.assertEqual([n["path"] for n in empty], ["TestPanel[6]"])
        self.assertNotIn("Page up", nodes)
        _, nodes = self.panel(s, include="{ 'offscreen' }")
        self.assertEqual(nodes["Page up"]["offscreen"], True)
        self.assertFalse([n for n in nodes.values() if (n.get("data") or {}).get("empty")])
        # what State.lua knows of a window is given beside it; nothing when it knows nothing
        s.lua.execute(b"WuxianKit.UITree.WindowInfo = function(f) return nil end")
        self.assertNotIn("esc", self.call(s, "guide.tree")["windows"][0])
        s.lua.execute(b"WuxianKit.UITree.WindowInfo = function(f) if f == TestPanel then "
                      b"return { interaction = 'Merchant', esc = true, area = 'left' } end end")
        win = self.call(s, "guide.tree")["windows"][0]
        self.assertEqual((win["interaction"], win["esc"], win["area"], win["name"]), ("Merchant", True, "left", "TestPanel"))
        # guide.find: by type, under a path, by data, in a window of an interaction
        self.assertEqual([h["key"] for h in self.call(s, "guide.find", "{ type = 'CheckButton' }")], ["TestPanelCheck"])
        under = self.call(s, "guide.find", "{ text = 'sword', path = 'TestPanel.List' }")
        self.assertEqual(sorted(h["text"] for h in under), ["9g 22s 0c | Sword 1", "Sword 2", "Sword 3"])
        self.assertEqual(self.call(s, "guide.find", "{ text = 'sword', path = 'TestPanel.Nope' }"), {})
        self.assertEqual([h["path"] for h in self.call(s, "guide.find", "{ data = { auctionID = 77 } }")], ["TestPanel.List[1]"])
        self.assertEqual([h["path"] for h in self.call(s, "guide.find", "{ data = { itemID = 2589 } }")], ["TestPanel[5]"])
        self.assertEqual([h["path"] for h in self.call(s, "guide.find", "{ data = { empty = true } }")], ["TestPanel[6]"])
        self.assertEqual([h["key"] for h in self.call(s, "guide.find", "{ interaction = 'Merchant', role = 'check' }")], ["TestPanelCheck"])
        self.assertEqual(self.call(s, "guide.find", "{ interaction = 'Banker', role = 'check' }"), {})
        self.assertEqual(len(self.call(s, "guide.find", "{ path = 'TestPanel.List' }")), 3)   # a path alone: all under it

    def test_since_and_the_numbered_stream(self):
        # while watching: a window's node changes go to the stream as `nodes`; since gives only the windows opened or
        # changed after a seq; not watching, since is ignored
        s = self.start()
        self.call(s, "guide.tree", "{ watch = 30 }")
        s.lua.execute(b"TestPanelOK:SetText('Go')")
        s.run(1)
        items = self.lua(s, "WuxianKit.UITree:Changes(0, { 'nodes' })")["items"]
        self.assertEqual([{k: i[k] for k in ("slot", "window", "added", "removed", "changed")} for i in items],
                         [{"slot": "nodes", "window": "TestPanel", "added": 0, "removed": 0, "changed": 1}])
        seq = self.call(s, "guide.tree")["seq"]
        self.assertGreaterEqual(seq, items[0]["seq"])
        names = lambda since: [w["name"] for w in self.call(s, "guide.tree", f"{{ since = {since} }}")["windows"]]
        self.assertEqual(names(seq), [])                                            # nothing since
        self.assertEqual(names(0), ["TestPanel"])
        s.lua.execute(b"OtherWindow:Show()")
        s.run(0.5)
        self.assertEqual(names(seq), ["OtherWindow"])                               # opened since (no seq of its own)
        s.lua.execute(b"TestPanelOK:SetText('Again')")
        s.run(1)
        self.assertEqual(names(seq), ["OtherWindow", "TestPanel"])
        self.assertEqual(len(self.lua(s, "WuxianKit.UITree:Changes(0, { 'nodes' })")["items"]), 2)
        s.run(31)                                                                    # the watching is over
        self.assertFalse(self.lua(s, "WuxianKit.UITree.watch.on"))
        self.assertEqual(names(10 ** 6), ["OtherWindow", "TestPanel"])


if __name__ == "__main__":
    unittest.main()
