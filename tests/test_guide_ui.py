"""界面指引的状态枝 ui (Extensions/Guide/State.lua declares it on the kernel's probes, Changes.lua is the guide's view over
it; work package K4b) under Lua 5.1 in the mock client: the guide's slots as cells of the branch ui (a slot with
nothing: no value), a window's record as one batch of that window's cells, the notes; the guide's stream records only
for its own readers (the view then holds the whole branch, seeded by "seed"); someone else who wants a cell makes only
that probe run; nothing recorded otherwise; a read at rest reads the game; the guide turned off and on again, a loading screen, a hot reload; names that are no
path; the shape. (These were K4a's tests of the bridge StateFeed.lua, which K4b took away: the same behaviour, now of
the tree itself.)"""
import unittest

from kitmock import KIT_DIR, Session, lupa, py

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
PROBES = ("soft", "interaction", "cursor", "menu", "popup", "focus", "hover", "tooltip", "window.*", "message", "input")


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class GuideUi(unittest.TestCase):
    def start(self, before=b""):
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
        """whether the guide's view holds the whole branch (it records: the probes run)"""
        return self.get(s, "T.view.holds[''] and 1 or 0")

    def probing(self, s):
        """the branch's probes that run now"""
        return [sub for sub in PROBES if self.get(s, f"T.ui:Probing({sub!r})")]

    def count_reads(self, s, *subs):
        """each read of these probes counted in reads[sub]"""
        for sub in subs:
            self.do(s, f"reads = reads or {{}} reads[{sub!r}] = 0 "
                       f"local q = NS.Probe.Lookup(T.ui, {sub!r}) local read = q.def.read "
                       f"q.def.read = function(...) reads[{sub!r}] = reads[{sub!r}] + 1 return read(...) end")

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
        self.do(s, VENDOR.decode() + " __interaction = 5")                         # (the game is asked: State.lua)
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
        s.frame()
        out.append((self.get(s, "T.seq"), self.get(s, "T:Recording()"), self.get(s, "T.changes.count"), self.feeding(s),
                    self.get(s, "S:Count()")))
        state = self.call(s, "guide.state")
        out.append(state)
        self.do(s, "StaticPopup1:Hide() __mgr:CloseMenu() MerchantFrame:Hide() __cursor = nil GameTooltip:Hide()")
        s.fire("CURSOR_CHANGED")
        self.do(s, "__interaction = nil")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5)
        s.fire("UI_ERROR_MESSAGE", 3, "Not enough mana")
        s.fire("GLOBAL_MOUSE_DOWN", "RightButton")
        self.do(s, "CharacterFrame.Search:ClearFocus()")
        s.run(0.5)
        out.append(self.call(s, "guide.changes", f"{{ since = {state['seq']} }}"))
        out.append(self.get(s, "T:Changes(0)"))
        out.append(self.call(s, "guide.state"))
        return out

    def test_nobody_wants_ui_nothing_is_recorded(self):
        s = self.start()
        self.assertEqual((self.feeding(s), self.get(s, "T:Recording()")), (0, False))
        out = self.play(s)
        self.assertEqual(out[:2], [0, False])
        # at play with nobody reading: the guide recorded only the red line (a merchant is open: its adapter reads the
        # messages, as before the tree), the view did not hold the branch; the tree recorded what the open panel holds,
        # the merchant's five cells and the message
        self.assertEqual(out[2], (out[2][0], False, 1, 0, 6))
        self.assertGreater(out[3]["seq"], 0)                                        # (what moved: lost to a reader before)
        # then a reader (guide.state keeps the stream for a while): the view holds the branch, the guide records
        # (the notes at once, the slots as the frame ends: the red line and the press come before the frame's closings)
        self.assertEqual([i["slot"] for i in out[4]["items"]],
                         ["message", "input", "popup", "menu", "windows", "tooltip", "cursor", "interaction", "focus"])
        self.assertEqual(self.feeding(s), 1)
        # (that the guide's answers are those it gave before the tree: tests/test_state_golden.py)

    def test_at_rest_a_read_reads_the_guide(self):
        s = self.start()
        self.assertEqual(self.ui(s), {})
        self.do(s, VENDOR.decode() + " __interaction = 5 __cursor = { 'item', 2589 }")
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
        # windows: a snapshot of the branch has them all; one the guide's panels name is read by its own path. (An open
        # panel is held, so the windows' probe runs: read as the frame ends, not when asked)
        self.do(s, "MerchantFrame:Show() CharacterFrame:Show()")
        self.assertIs(self.get(s, "S:Get('ui.window.MerchantFrame.open')"), True)
        s.frame()
        ui = self.ui(s)
        self.assertEqual(sorted(ui["window"]), ["CharacterFrame", "MerchantFrame"])
        self.assertEqual(ui["window"]["CharacterFrame"], dict(CHARACTER, order=ui["window"]["CharacterFrame"]["order"]))
        self.assertLess(ui["window"]["MerchantFrame"]["order"], ui["window"]["CharacterFrame"]["order"])
        self.assertEqual(ui["interaction"], MERCHANT)
        self.assertEqual(self.get(s, "T.ui.wanted"), {"message": 1, "window.MerchantFrame": 1})   # held once each
        self.do(s, "MerchantFrame:Hide()")
        # let go: nothing held, the windows' probe rests (a hold taken twice as its first read moved the panels kept it
        # running for good: Changes.lua's V.Panels)
        self.assertEqual((self.get(s, "T.ui.wanted"), self.get(s, "T.ui:Probing('window.*')")), ({}, False))
        s.frame()                                                                   # (its read woke as it ran)
        self.assertEqual(self.ui(s, "ui.window.MerchantFrame"), {})
        self.assertEqual(self.get(s, "S:Get('ui.window.CharacterFrame.tab')"), 1)
        # a snapshot reads every cell: a probe of one cell on the spot, a family (the windows) once a frame for all
        self.do(s, "reads = { cursor = 0, window = 0 } "
                   "for key, sub in pairs({ cursor = 'cursor', window = 'window.*' }) do "
                   "  local q = NS.Probe.Lookup(T.ui, sub) local read = q.def.read "
                   "  q.def.read = function(...) reads[key] = reads[key] + 1 return read(...) end "
                   "end")
        s.run(0.05)                                                                 # (read in the frame before)
        self.assertEqual(len(self.ui(s)), 4)                                        # interaction, soft, tooltip, window
        once = self.get(s, "reads")
        self.assertEqual(once["cursor"], 1)
        self.assertGreater(once["window"], 0)                                       # (each name the family lists)
        self.do(s, "__cursor = { 'item', 2589 }")
        s.fire("CURSOR_CHANGED")
        self.assertEqual(len(self.ui(s)), 5)                                        # and the cursor
        self.assertEqual(self.get(s, "S:Get('ui.cursor.id')"), 2589)
        self.assertEqual(self.get(s, "reads"), {"cursor": 3, "window": once["window"]})   # the windows: not again
        s.run(0.05)                                                                 # another frame: read again
        self.assertEqual(self.ui(s)["tooltip"]["lines"], ["Linen Cloth"])
        self.assertEqual(self.get(s, "reads.window"), 2 * once["window"])
        # a window the tree has no cell of yet, asked by its own path: the tree tells the provider of the cell the reader
        # made (the spec's read), and it is read as the others. (In the frame of the family's last read at rest a
        # member is as that read left it: the windows are read once a frame)
        s.run(0.05)
        self.do(s, "SpecialFrame:Show()")
        self.assertFalse(self.get(s, "S.cells['ui.window.SpecialFrame.open'] ~= nil"))
        self.assertIs(self.get(s, "S:Get('ui.window.SpecialFrame.open')"), True)
        self.assertIs(self.get(s, "S:Get('ui.window.SpecialFrame.esc')"), True)
        self.assertIsNone(self.get(s, "S:Get('ui.window.NoSuchFrame.open')"))
        # a window's own choice has no event. An open panel is held (its adapter reads it), so the windows' probe runs:
        # read as the frame ends after a wake (a click, an adapter's hook, guide.state; each second while the stream
        # records), not when asked
        self.do(s, "T:Window('LooseFrame', {}) T:Panel('LooseFrame', function() return { page = __page } end) "
                   "__page = 1 LooseFrame:Show()")
        s.frame()
        self.assertEqual(self.ui(s, "ui.window")["LooseFrame"]["state"], {"page": 1})
        self.do(s, "__page = 2")
        s.run(1.1)
        self.assertEqual(self.get(s, "S:Get('ui.window.LooseFrame.state.page')"), 1)     # (nobody records: no poll)
        s.fire("GLOBAL_MOUSE_UP", "LeftButton")
        s.frame()
        self.assertEqual(self.get(s, "S:Get('ui.window.LooseFrame.state.page')"), 2)
        # all of it without the guide recording; the tree recorded only what the open panels hold
        self.assertEqual((self.feeding(s), self.get(s, "T:Recording()"), self.get(s, "T.changes.count")), (0, False, 0))
        paths = self.get(s, "(function() local t = {} for i = 1, S:Count() do t[i] = (S:At(i)).path end return t end)()")
        self.assertTrue(paths)
        self.assertEqual({p.split(".")[2] for p in paths}, {"MerchantFrame", "LooseFrame"})
        # a reader of the tree from before is told what it lost
        self.assertGreater(self.get(s, "S:Changes(0, 'ui').lost"), 0)

    # ------------------------------------------------------------------------------------------------ wanted

    def test_seeded_when_first_wanted_and_heard_while_wanted(self):
        s = self.start(VENDOR + b" __interaction = 5 MerchantFrame:Show() CharacterFrame:Show() "
                       b"__cursor = { 'item', 2589 } StaticPopup3.which = 'CAMP' StaticPopup3:Show() "
                       b"__focus = CharacterFrame.Search __menuFrame:Show() __mgr.open = __menuFrame "
                       b"__near = { name = 'Mailbox', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0', "
                       b"icon = 'Cursor Cursor_Mail_32' }")
        # at rest: nothing recorded (the open merchant is held, its adapter reads it; it has not moved since)
        self.assertEqual((self.feeding(s), self.get(s, "S:Count()")), (0, 0))
        rest = self.probing(s)
        self.assertEqual(rest, ["window.*", "message"])                             # (the merchant's panel)
        self.do(s, "popup = hear('ui.popup')")                                      # one cell wanted: its probe runs
        self.assertEqual((self.feeding(s), self.probing(s)), (0, ["popup"] + rest))
        # read at once by "seed": a record only of what differs from the cells (read at rest as the login looked at the
        # game: the popup's is there already, nothing to tell)
        self.assertEqual(self.recs(s), [])
        self.assertEqual(self.get(s, "S:Get('ui.popup')"), {"which": "CAMP"})
        self.assertEqual(self.ui(s), {
            "soft": {"name": "Mailbox", "kind": "object", "id": 173221, "cursor": "Mail", "ready": True},
            "interaction": MERCHANT, "menu": {"open": True}, "popup": {"which": "CAMP"},
            "focus": {"path": "CharacterFrame.Search"}, "cursor": {"type": "item", "id": 2589},
            "window": {"CharacterFrame": CHARACTER,
                       "MerchantFrame": {"open": True, "order": 2, "interaction": "Merchant", "area": "left", "esc": True}}})
        self.assertFalse(self.get(s, "T:Recording()"))                              # (no reader of the guide)
        # the whole branch: every probe runs, the guide's stream still does not record; the first gone: all still
        # run; both gone: at rest
        self.do(s, "all = hear('ui')")
        self.assertEqual((self.feeding(s), self.take(s), self.probing(s)), (0, [], list(PROBES)))
        self.do(s, "S:Off(popup) __interaction = nil")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5)
        s.frame()
        self.assertEqual(self.recs(s), [("interaction", "gone", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE")])
        self.assertEqual((self.get(s, "T.changes.count"), self.get(s, "T.state.interaction")), (0, False))   # (lost)
        self.do(s, "S:Off(all)")
        self.assertEqual((self.feeding(s), self.probing(s)), (0, rest))
        # wanted again after things moved unheard: read at once, a record of each that differs (each probe its batch)
        self.do(s, "StaticPopup3:Hide() __cursor = nil")
        s.fire("CURSOR_CHANGED")
        self.do(s, "all = hear('ui')")
        got = self.take(s)
        self.assertEqual(sorted((r["path"], r.get("gone"), r["by"]) for r in got),
                         [("ui.cursor", True, "seed"), ("ui.popup", True, "seed")])
        self.assertEqual([r.get("batch") for r in got], [None, None])
        # a lease or a hold wants its probes too; a passive subscriber none
        self.do(s, "S:Off(all) quiet = hear('ui', { passive = true })")
        s.run(5.1)
        self.assertEqual((self.feeding(s), self.probing(s)), (0, rest))
        self.do(s, "_, lease = S:Lease('ui.cursor', 30, 'test')")
        self.assertEqual((self.feeding(s), self.probing(s)), (0, ["cursor"] + rest))
        self.do(s, "S:Off(lease) hold = S:Hold('ui.soft', 'test')")
        self.assertEqual((self.feeding(s), self.probing(s)), (0, ["soft"] + rest))
        self.do(s, "S:Off(hold)")
        s.run(5.1)
        self.assertEqual((self.feeding(s), self.probing(s)), (0, rest))

    def test_someone_else_wants_one_cell(self):
        """one who is no reader of the guide (a machine waiting on ui.soft, an app hearing one window) makes only those
        probes run: the others are not read, the guide's stream does not record (what its slots miss is lost to a reader
        before); a reader of the guide that comes later has the whole branch"""
        s = self.start()
        self.count_reads(s, "soft", "tooltip", "menu", "window.*")
        self.do(s, "__near = { name = 'Mailbox', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0', "
                   "icon = 'Cursor Cursor_Mail_32' }")
        # a wait on ui.soft alone: the soft probe runs, nothing else is read
        self.do(s, "wid = S:Wait({ 'ui.soft', match = { name = 'Innkeeper Gryshka' } }, 60, function(r) waited = r.ok end)")
        self.assertEqual((self.probing(s), self.feeding(s), self.get(s, "T:Recording()")), (["soft"], 0, False))
        self.tip(s, "__tip({ type = 0, id = 2589 }, 'Linen Cloth') __mgr:OpenMenu() CharacterFrame:Show()")
        s.fire("GLOBAL_MOUSE_UP", "LeftButton")
        self.do(s, "__near = { name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0', "
                   "icon = 'Cursor Cursor_Pickup_32' }")
        s.fire("PLAYER_SOFT_INTERACT_CHANGED")
        s.run(1)
        reads = self.get(s, "reads")
        self.assertGreater(reads["soft"], 0)
        self.assertEqual({k: v for k, v in reads.items() if k != "soft"}, {"tooltip": 0, "menu": 0, "window.*": 0})
        self.assertIs(self.get(s, "waited"), True)
        # the guide's stream: nothing recorded; its slot followed the cell, each change lost to a reader before
        self.assertEqual((self.get(s, "T.changes.count"), self.get(s, "T.state.soft.name")), (0, "Innkeeper Gryshka"))
        self.assertEqual(self.get(s, "T:Changes(0).lost"), 1)                       # (the wait read the mailbox at rest)
        s.run(0.1)
        self.assertEqual(self.probing(s), [])                                       # (the wait ended)
        # an app that hears one window: the windows' probe runs (for that member), nothing else
        self.do(s, "CharacterFrame:Hide() reads = nil")
        self.count_reads(s, "soft", "tooltip", "menu", "window.*")
        self.do(s, "app = hear('ui.window.CharacterFrame')")
        self.assertEqual((self.probing(s), self.feeding(s), self.get(s, "T:Recording()")), (["window.*"], 0, False))
        self.do(s, "CharacterFrame:Show()")
        s.run(1)
        got = self.recs(s)
        self.assertEqual({r[0] for r in got}, {"window.CharacterFrame." + k for k in ("open", "order", "tab", "area", "esc")})
        reads = self.get(s, "reads")
        self.assertGreater(reads["window.*"], 0)
        self.assertEqual({k: v for k, v in reads.items() if k != "window.*"}, {"soft": 0, "tooltip": 0, "menu": 0})
        self.assertEqual(self.get(s, "T.changes.count"), 0)
        self.assertEqual([w["name"] for w in self.get(s, "T.state.windows")], ["CharacterFrame"])
        # a reader of the guide comes: the view holds the whole branch, the stream records; gone, the view lets go at its
        # next look and only the app's probe runs again
        self.do(s, "items = {} tok = T:On('*', function(item) items[#items + 1] = item.slot end)")
        self.assertEqual((self.feeding(s), self.probing(s), self.get(s, "T:Recording()")), (1, list(PROBES), True))
        self.do(s, "GameTooltip:Hide() __mgr:CloseMenu()")
        s.frame()
        self.assertEqual(sorted(self.get(s, "items")), ["menu", "tooltip"])
        self.do(s, "T:Off(tok)")
        s.run(1.1)
        self.assertEqual((self.feeding(s), self.probing(s)), (0, ["window.*"]))
        self.do(s, "S:Off(app)")
        self.assertEqual(self.probing(s), [])

    def test_the_slots_are_cells(self):
        s = self.start()
        self.do(s, "hear('ui')")
        self.assertEqual(self.take(s), [])                                          # nothing there: nothing seeded
        # (each slot read as the frame ends: a frame between the steps)
        self.do(s, VENDOR.decode() + " __interaction = 5")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 5)
        s.frame()
        self.do(s, "__interaction = nil")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5)
        s.frame()
        self.assertEqual(self.recs(s), [("interaction", MERCHANT, "PLAYER_INTERACTION_MANAGER_FRAME_SHOW"),
                                        ("interaction", "gone", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE")])
        for cursor in ("{ 'item', 2589 }", "{ 'money', '<secret>5' }", "nil"):
            self.do(s, f"__cursor = {cursor}")
            s.fire("CURSOR_CHANGED")
            s.frame()
        got = self.take(s)
        self.assertEqual([(r.get("from"), r.get("to"), r.get("gone")) for r in got], [
            (None, {"type": "item", "id": 2589}, None),
            ({"type": "item", "id": 2589}, {"type": "money", "secret": True}, None),
            ({"type": "money", "secret": True}, None, True)])
        self.assertEqual([(r["by"], r.get("cause"), r.get("batch")) for r in got], [("CURSOR_CHANGED", None, None)] * 3)
        self.do(s, "StaticPopup1.which = 'DELETE_ITEM' StaticPopup1.text:SetText('Delete |cffa335eeThunderfury|r?') "
                   "StaticPopup1:Show()")
        for step in ("StaticPopup1:Hide()", "__mgr:OpenMenu()", "__mgr:CloseMenu()"):
            s.frame()
            self.do(s, step)
        s.frame()
        self.assertEqual(self.recs(s), [("popup", {"which": "DELETE_ITEM", "text": "Delete Thunderfury?"}, "StaticPopup1:OnShow"),
                                        ("popup", "gone", "StaticPopup1:OnHide"),
                                        ("menu", {"open": True}, "Menu.OpenMenu"), ("menu", "gone", "OnHide")])
        self.do(s, "CharacterFrame:Show()")
        s.frame()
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
        s.frame()
        self.assertEqual(self.recs(s), [("soft", {"name": "Innkeeper Gryshka", "kind": "npc", "id": 6929,
                                                  "cursor": "Pickup", "ready": True}, "PLAYER_SOFT_INTERACT_CHANGED")])
        # the tooltip and the hover: once they stayed, as the guide has them (it waits; the cells do not settle again)
        self.tip(s, "__tip({ type = 0, id = 2589 }, 'Linen Cloth')")
        self.do(s, "GameTooltip:Hide()")
        s.frame()
        (path, tip, by), hidden = self.recs(s)
        self.assertEqual(len(tip.pop("rect")), 4)
        self.assertEqual((path, tip, by), ("tooltip", {"owner": "CharacterFrameTab1", "kind": "Item", "id": 2589,
                                                         "lines": ["Linen Cloth"]}, "GameTooltip:Show"))
        self.assertEqual(hidden, ("tooltip", "gone", "GameTooltip:OnHide"))
        self.do(s, "__foci = { CharacterFrameTab1 } T:Hold('test', true)")         # the guide watches: the hover is read
        s.run(0.5)
        self.do(s, "T:Hold('test', false)")
        s.run(0.2)
        got = [r for r in self.take(s) if r["path"] == "ui.hover"]
        self.assertEqual([(r.get("to") and (r["to"]["path"], r["to"]["window"]), r.get("gone"), r["by"]) for r in got],
                         [(("CharacterFrameTab1", "CharacterFrame"), None, "GetMouseFoci"), (None, True, "watch off")])
        # the guide's slot is the tree's own value (one table, read once; S:Get's tables are not to be changed)
        self.do(s, "__cursor = { 'item', 1 }")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertTrue(self.get(s, "S:Get('ui.cursor') == T.state.cursor and T.state.cursor.id == 1"))
        self.do(s, "__state_audit()")

    def test_a_windows_record_is_one_batch(self):
        s = self.start()
        self.do(s, "hear('ui')")
        self.do(s, "CharacterFrame:Show()")
        s.frame()                                                                   # (read as the frame ends)
        got = self.take(s)
        by = "CharacterFrame:OnShow"
        self.assertEqual([(r["path"], r["to"], r["by"]) for r in got], [
            ("ui.window.CharacterFrame.area", "left", by), ("ui.window.CharacterFrame.esc", True, by),
            ("ui.window.CharacterFrame.open", True, by), ("ui.window.CharacterFrame.order", 1, by),
            ("ui.window.CharacterFrame.tab", 1, by)])
        self.assertEqual({r["batch"] for r in got}, {got[0]["seq"]})                # one batch, numbered in a row
        self.assertEqual([r["seq"] for r in got], list(range(got[0]["seq"], got[0]["seq"] + 5)))
        # its tab: the one cell that differs, a batch of one
        self.do(s, "PanelTemplates_SetTab(CharacterFrame, 2) PanelTemplates_SetTab(CharacterFrame, 2)")
        s.frame()
        got = self.take(s)
        self.assertEqual([(r["path"], r["from"], r["to"], r["by"], r["batch"] == r["seq"]) for r in got],
                         [("ui.window.CharacterFrame.tab", 1, 2, "PanelTemplates_SetTab", True)])
        # other windows: each its own batch; the order grows with each opening
        self.do(s, VENDOR.decode())
        self.do(s, "MerchantFrame:Show() SpecialFrame:Show() ContainerFrame1:Show() LooseFrame:Show()")
        s.frame()
        got = self.take(s)
        self.assertEqual(len({r["batch"] for r in got}), 3)                         # (LooseFrame is no window)
        self.assertEqual(self.ui(s, "ui.window"), {
            "CharacterFrame": dict(CHARACTER, tab=2),
            "MerchantFrame": {"open": True, "order": 2, "interaction": "Merchant", "area": "left", "esc": True},
            "SpecialFrame": {"open": True, "order": 3, "esc": True},
            "ContainerFrame1": {"open": True, "order": 4, "esc": True}})
        # closed: every cell of it gone, one batch
        self.do(s, "MerchantFrame:Hide()")
        s.frame()
        got = self.take(s)
        by = "MerchantFrame:OnHide"
        self.assertEqual([(r["path"][24:], r.get("gone"), r["by"]) for r in got],
                         [("area", True, by), ("esc", True, by), ("interaction", True, by), ("open", True, by),
                          ("order", True, by)])
        self.assertEqual({r["batch"] for r in got}, {got[0]["seq"]})
        self.assertIsNone(self.get(s, "S:Get('ui.window.MerchantFrame.open')"))
        # opened again: after the others (the guide's list is the windows open by their order)
        self.do(s, "MerchantFrame:Show()")
        s.frame()
        windows = self.ui(s, "ui.window")
        self.assertEqual(sorted(windows, key=lambda n: windows[n]["order"]),
                         [w["name"] for w in self.get(s, "T:State().windows")])
        self.assertEqual(windows["MerchantFrame"]["order"], 5)
        # the record as S:Changes gives it
        self.take(s)
        since = self.get(s, "S.seq")
        self.do(s, "SpecialFrame:Hide()")
        s.frame()
        items = self.get(s, f"S:Changes({since}, 'ui.window.SpecialFrame').items")
        by = "SpecialFrame:OnHide"
        self.assertEqual([(i["path"], i.get("gone"), i["by"], i["batch"]) for i in items], [
            ("ui.window.SpecialFrame.esc", True, by, since + 1),
            ("ui.window.SpecialFrame.open", True, by, since + 1),
            ("ui.window.SpecialFrame.order", True, by, since + 1)])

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
        s.frame()
        got = self.take(s)
        self.assertEqual([(r["path"], r["by"]) for r in got], [("ui.window.MerchantFrame.state.buyback", "MERCHANT_UPDATE"),
                                                               ("ui.window.MerchantFrame.state.deal", "MERCHANT_UPDATE")])
        self.assertEqual((got[0]["to"], got[1]["to"], got[1]["from"]),
                         (1, dict(selling, phase="done", ended=True), selling))
        self.assertEqual({r["batch"] for r in got}, {got[0]["seq"]})
        # a field gone from the choice: its cell gone (the deal is forgotten when the merchant closes)
        s.fire("MERCHANT_CLOSED")
        s.frame()
        self.assertEqual(self.recs(s), [("window.MerchantFrame.state.deal", "gone", "MERCHANT_CLOSED")])
        self.assertEqual(self.ui(s, "ui.window.MerchantFrame.state"), {"buyback": 1})
        # the window closed: its choice's cells go with the rest, one batch
        self.do(s, "MerchantFrame:Hide()")
        s.frame()
        got = self.take(s)
        self.assertEqual([r["path"][24:] for r in got], ["area", "esc", "interaction", "open", "order", "state.buyback"])
        self.assertEqual(({r.get("gone") for r in got}, {r["batch"] for r in got}), ({True}, {got[0]["seq"]}))
        self.do(s, "__state_audit()")

    def test_what_happens_once_is_a_note(self):
        s = self.start()
        self.do(s, "all = hear('ui')")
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
        self.assertEqual([(r.get("by"), r.get("to"), r.get("batch")) for r in got],     # (by: what the probe heard)
                         [("UI_ERROR_MESSAGE", None, None), ("UI_INFO_MESSAGE", None, None),
                          ("ChatFrame1.AddMessage", None, None), ("GLOBAL_MOUSE_DOWN", None, None), (None, None, None)])
        self.assertIsNone(self.get(s, "S:Get('ui.message')"))                       # a note is no value
        # a wait of the guide's ended: the item that ended it, without its from
        self.do(s, "T:Wait({ window = 'CharacterFrame' }, 10)")
        self.do(s, "CharacterFrame:Show()")
        s.frame()
        note = [r["note"] for r in self.take(s) if r["path"] == "ui.wait"][0]
        item = note.pop("item")
        self.assertEqual(note, {"id": 1, "ok": True})
        self.assertEqual((item["slot"], item["name"], item["to"]["tab"], "from" in item), ("windows", "CharacterFrame", 1, False))
        # one cell wanted by someone else: only its probe runs, the messages are not read, and the guide's stream does
        # not record (its slot follows: lost to a reader before); with nobody, nothing
        self.do(s, "S:Off(all) popup = hear('ui.popup')")
        s.run(1.1)
        self.assertEqual((self.feeding(s), self.probing(s), self.get(s, "T:Recording()")), (0, ["popup"], False))
        count, seq = self.get(s, "T.changes.count"), self.get(s, "T.seq")
        s.fire("UI_ERROR_MESSAGE", 51, "You can't do that yet.")
        self.do(s, "StaticPopup1.which = 'CAMP' StaticPopup1:Show()")
        s.frame()
        self.assertEqual(self.get(s, "S:Changes(0, 'ui.message').items[4]"), None)  # (the three from before, no more)
        self.assertEqual(len(self.get(s, "S:Changes(0, 'ui.popup').items")), 1)
        self.assertEqual((self.get(s, "T.changes.count"), self.get(s, "T.state.popup")), (count, {"which": "CAMP"}))
        self.assertEqual(self.get(s, f"T:Changes({seq}).lost"), 1)
        self.do(s, "S:Off(popup) StaticPopup1:Hide()")
        s.run(1.1)
        self.assertEqual((self.feeding(s), self.probing(s)), (0, []))
        s.fire("UI_ERROR_MESSAGE", 51, "You can't do that yet.")
        self.do(s, "StaticPopup1.which = 'CAMP' StaticPopup1:Show()")
        s.frame()
        self.assertEqual(self.get(s, "S:Changes(0, 'ui.message').items[4]"), None)
        self.assertEqual(len(self.get(s, "S:Changes(0, 'ui.popup').items")), 1)

    # ------------------------------------------------------------------------------------------------ off, on, reloads

    def test_the_guide_turned_off_and_on(self):
        s = self.start(VENDOR + b" __interaction = 5 MerchantFrame:Show() CharacterFrame:Show()")
        guide = s.ns[b"extensions"][b"guide"]
        self.do(s, "all = hear('ui')")
        self.assertEqual(self.take(s), [])                                          # (read at rest already: as it is)
        s.ns[b"Disable"](guide)
        got = self.take(s)
        self.assertEqual(({r.get("gone") for r in got}, {r["by"] for r in got}, len(got)), ({True}, {"off"}, 11))
        self.assertEqual(sorted({r["path"].split(".")[1] for r in got}), ["interaction", "window"])   # 10 cells of 2 windows
        self.assertEqual((self.ui(s), self.feeding(s)), ({}, 0))
        # while off nothing is heard, and nothing written
        self.do(s, "MerchantFrame:Hide() __interaction = nil __cursor = { 'item', 2589 } SpecialFrame:Show()")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual((self.ui(s), self.take(s)), ({}, []))
        # on again: every probe that is wanted reads anew at once (by "seed": each probe, each window its batch)
        s.ns[b"Enable"](guide)
        self.assertEqual((self.feeding(s), self.probing(s)), (0, list(PROBES)))
        got = self.take(s)
        self.assertEqual({r["by"] for r in got}, {"seed"})
        self.assertEqual([r["seq"] for r in got if r.get("batch") is None], [got[0]["seq"]])     # the cursor alone
        self.assertEqual(len({r["batch"] for r in got if r.get("batch")}), 2)                   # the two windows
        ui = self.ui(s)
        self.assertEqual(ui["cursor"], {"type": "item", "id": 2589})
        self.assertEqual(sorted(ui), ["cursor", "window"])
        self.assertEqual(ui["window"]["CharacterFrame"], dict(CHARACTER, order=ui["window"]["CharacterFrame"]["order"]))
        self.assertEqual(ui["window"]["SpecialFrame"], {"open": True, "esc": True, "order": ui["window"]["SpecialFrame"]["order"]})
        s.run(0.05)
        self.assertEqual(self.take(s), [])                                          # (the frame after: nothing more)
        self.do(s, "CharacterFrame:Hide()")
        s.frame()
        self.assertEqual({r["by"] for r in self.take(s)}, {"CharacterFrame:OnHide"})
        # off and on with nobody wanting ui: at rest again, a read reads the game
        self.do(s, "S:Off(all)")
        s.run(1.1)
        s.ns[b"Disable"](guide)
        self.do(s, "SpecialFrame:Hide() __cursor = nil")
        s.ns[b"Enable"](guide)
        s.run(0.05)
        self.assertEqual((self.feeding(s), self.ui(s)), (0, {}))
        s.run(0.05)                                                                 # (the windows: read once a frame)
        self.do(s, "SpecialFrame:Show()")
        self.assertEqual(set(self.ui(s, "ui.window")), {"SpecialFrame"})

    def test_wanted_before_the_guide_is_on(self):
        """a write is not taken while the extension is off: what is wanted at the login is seeded once it is on"""
        s = Session(self)
        s.lua.execute(SETUP)
        s.lua.execute(HELPERS, s.ns)
        s.lua.execute(b"hear('ui') __cursor = { 'item', 2589 }")
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        self.assertEqual((self.feeding(s), self.ui(s)), (0, {}))
        s.login()
        self.assertEqual(self.probing(s), list(PROBES))                             # on: heard from now on
        s.run(0.05)
        self.assertEqual(self.recs(s), [("cursor", {"type": "item", "id": 2589}, "seed")])

    def test_a_loading_screen(self):
        """at PLAYER_ENTERING_WORLD every running probe reads anew (by "seed", as the frame ends): the guide's slots follow
        with no change counted while the stream records; while only someone else wants the cells, what differs is lost to
        a reader before"""
        s = self.start()
        self.do(s, "hear('ui') w = T:On('*', function() end)")
        self.do(s, VENDOR.decode() + " __interaction = 5 __cursor = { 'item', 2589 }")
        s.fire("PLAYER_ENTERING_WORLD")
        s.frame()
        self.assertEqual(self.recs(s), [("interaction", MERCHANT, "seed"), ("cursor", {"type": "item", "id": 2589}, "seed")])
        self.assertEqual(self.get(s, "T.seq"), 0)                                   # (no item: the game as it is)
        s.run(0.1)
        self.assertEqual(self.take(s), [])                                          # (the frame after: nothing more)
        self.do(s, "T:Off(w)")
        s.run(1.1)
        self.assertEqual((self.feeding(s), self.probing(s)), (0, list(PROBES)))
        self.do(s, "__interaction = nil __cursor = nil")
        s.fire("PLAYER_ENTERING_WORLD")
        s.frame()
        self.assertEqual(self.recs(s), [("interaction", "gone", "seed"), ("cursor", "gone", "seed")])
        self.assertEqual((self.get(s, "T:Changes(0)"), self.get(s, "T.state.cursor")),
                         ({"seq": 1, "epoch": self.get(s, "T.epoch"), "items": {}, "lost": 2}, False))

    def test_a_hot_reload(self):
        s = self.start()
        self.do(s, "all = hear('ui') CharacterFrame:Show() __cursor = { 'item', 2589 }")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.take(s)
        self.do(s, "p, spec = S.providers.ui, S.providers.ui.spec")
        self.rerun(s, "State.lua")
        self.assertTrue(self.get(s, "S.providers.ui == p and p.spec ~= spec"))      # the same provider, the new run's spec
        got = self.take(s)
        self.assertEqual([(r.get("gone"), r["by"]) for r in got], [(True, "reload")] * 6 + [(None, "seed")] * 6)
        self.assertEqual(self.ui(s), {"cursor": {"type": "item", "id": 2589}, "window": {"CharacterFrame": CHARACTER}})
        self.assertEqual(self.probing(s), list(PROBES))                             # the run before no longer hears
        # each thing once: the run before does nothing more
        s.fire("UI_ERROR_MESSAGE", 51, "You are too far away.")
        self.do(s, "CharacterFrame:Hide()")
        s.fire("PLAYER_ENTERING_WORLD")
        s.run(0.1)
        got = self.take(s)
        self.assertEqual([r["path"] for r in got if r.get("note")], ["ui.message"])
        self.assertEqual(len([r for r in got if r.get("gone")]), 5)
        # reloaded at rest: a read reads the game through the new run
        self.do(s, "S:Off(all)")
        s.run(1.1)
        self.assertEqual(self.feeding(s), 0)
        self.rerun(s, "State.lua")
        self.do(s, "__cursor = { 'spell', 133 }")
        s.fire("CURSOR_CHANGED")
        self.assertEqual(self.get(s, "S:Get('ui.cursor.type')"), "spell")
        self.assertEqual(self.feeding(s), 0)
        self.do(s, "hear('ui.cursor')")
        self.assertEqual((self.feeding(s), self.probing(s)), (0, ["cursor"]))

    def test_all_the_guides_files_run_again(self):
        """the whole extension loaded again: a new UI tree, a new stream; the branch is the new run's"""
        s = self.start()
        self.do(s, "hear('ui') CharacterFrame:Show() __cursor = { 'item', 2589 }")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.take(s)
        self.rerun(s, "Guide.lua", "Tree.lua", "State.lua", "Changes.lua", "Adapters.lua", "Effects.lua", "FeedAH.lua",
                   "FeedMail.lua", "FeedMerchant.lua", "Debug.lua", "Dom.lua", "Debugger.lua")
        s.run(0.1)
        self.do(s, "T = WuxianKit.UITree")
        got = self.take(s)
        self.assertEqual([(r.get("gone"), r["by"]) for r in got], [(True, "reload")] * 6 + [(None, "seed")] * 6)
        self.assertEqual(self.ui(s), {"cursor": {"type": "item", "id": 2589}, "window": {"CharacterFrame": CHARACTER}})
        self.assertEqual(self.probing(s), list(PROBES))
        self.assertEqual(self.get(s, "#S.subs"), 2)                                 # the test's, the new view's: the old let go
        self.do(s, "__cursor = nil")
        s.fire("CURSOR_CHANGED")
        s.frame()
        self.assertEqual(self.recs(s), [("cursor", "gone", "CURSOR_CHANGED")])

    # ------------------------------------------------------------------------------------------------ names, shape

    def test_names_that_are_no_path(self):
        s = self.start()
        self.do(s, "hear('ui')")
        # a frame whose name is no path segment is no window of the branch; a field of a window's choice that is no
        # segment is left out, the others stay; an interaction that is no name is none. The guide's state is made of
        # the branch now, so it has them no more either (K4a's guide had Odd-Frame, interaction 7, a.b and 3: for the
        # owner, impl-k4b.md)
        self.do(s, "T:Window('Odd-Frame', {}) T:Window('LooseFrame', { interaction = 7, esc = true })")
        self.do(s, "T:Panel('LooseFrame', function() return { ['a.b'] = 1, [3] = 'x', good = { 1, 2 }, none = false } end)")
        self.do(s, "_G['Odd-Frame']:Show() LooseFrame:Show()")
        s.frame()
        self.assertEqual(self.get(s, "T:State().windows"),
                         [{"name": "LooseFrame", "esc": True, "state": {"good": [1, 2], "none": False}}])
        self.assertEqual(self.ui(s, "ui.window"), {"LooseFrame": {"open": True, "order": 1, "esc": True,
                                                                  "state": {"good": [1, 2], "none": False}}})
        self.take(s)
        self.do(s, "_G['Odd-Frame']:Hide() LooseFrame:Hide()")
        s.frame()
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


if __name__ == "__main__":
    unittest.main()
