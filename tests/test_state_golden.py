"""录像 (work package G of K4b, work/behavior/k4b.md section 6): the outputs of 界面指引 (the guide's nine state slots,
State.lua; its change stream, Changes.lua) and of the state tree's branch ui, recorded verbatim over nine scenarios
under Lua 5.1 in the mock client, so that the rewrite (the slots as probes of the tree, guide.* as a view over it) can
show its outputs are the same.

Each scenario is a list of steps. A step is one action of the player or the game (one trigger: a hook, an event, a
click), then several frames (SETTLE) so that a read the rewrite makes a frame later lands in the same step, then a
look at everything a reader can see:
  state    guide.state
  changes  guide.changes since the seq of the step before (and, at the end, since 0)
  waits    guide.waits
  calls    what the step's own calls answered (guide.wait ...)
  events   the bus's guide.change and guide.waited heard meanwhile
  source   the items an app heard of the source ui (ui:*)
  tree     S:Changes(since, {"ui"}) of the state tree since the step before
The recordings are tests/golden/ui/<scenario>.json; GOLDEN_UPDATE=1 writes them anew. Times are kept relative to the
scenario's start; epochs (the UI session's number) as E1, E2 ... in the order seen.

What may differ (k4b.md section 6) is reported, not failed (Golden.compare, the helper later packages run again):
  by      what moved a change (hand-written names now, the kernel's wake sources after), anywhere, also added or gone
  timing  a time (t, waited) off by at most one frame (TOL)
  tree    of S:Changes: the records written by "seed" / "read" (whole-branch reads; when they come may change), the
          tree's own lost and reset (they count those records), the order across paths; the other records are
          compared per path (each cell's history: to | gone | note, cause, t, the paths of its batch), without seqs
  stale   after a hot reload, what the old stream's hooks still emit under the old epoch (stale_events)
Everything else must be the same: values, order, the guide's seqs, lost, epochs, the events' payloads. The events and
the source's items are compared in the order of their seq (the bus tells a change that a subscriber's answer made
inside another before that one; the rewrite may tell them in order).
"""
import json
import os
import unittest
from pathlib import Path

import kitmock
from kitmock import KIT_DIR, Session, lupa, py

GOLDEN = Path(__file__).resolve().parent / "golden" / "ui"
UPDATE = os.environ.get("GOLDEN_UPDATE") == "1"
SETTLE = 0.3                 # frames after each step: a read one frame later still lands before the look (6 frames)
TOL = 0.05 + 1e-6            # one frame of the mock
LENIENT_TREE_BY = ("seed", "read")

# every scenario's world: the registered windows (a merchant, the mailbox, a panel with tabs and an edit box), the four
# confirm dialogs, a menu manager that keeps its menu, the units "npc" and "softinteract", a tooltip, the buy-back tab
SETUP = rb"""
UIParent:SetSize(1024, 768)
function place(f, l, b, w, h) f.__rect = { l, b, w, h } return f end
UIPanelWindows = { MerchantFrame = { area = "left" }, MailFrame = { area = "left" }, CharacterFrame = { area = "left" } }
UISpecialFrames = { "SpecialFrame" }
local function window(name, l)
	local f = place(CreateFrame("Frame", name, UIParent), l or 40, 140, 380, 520)
	f:EnableMouse(true)
	f:Hide()
	return f
end
for _, n in ipairs({ "MerchantFrame", "MailFrame", "CharacterFrame", "SpecialFrame", "ContainerFrame1" }) do window(n) end
CharacterFrame.numTabs, CharacterFrame.selectedTab = 3, 1
for i, text in ipairs({ "Character", "Reputation", "Currency" }) do
	CreateFrame("Button", "CharacterFrameTab" .. i, CharacterFrame):SetText(text)
end
-- an edit box: SetFocus tells OnEditFocusGained and takes the keyboard (the mock's ClearFocus tells OnEditFocusLost)
function focusable(box)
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
CharacterFrame.Search = focusable(place(CreateFrame("EditBox", nil, CharacterFrame), 60, 600, 200, 20))
BagSlot = place(CreateFrame("Button", "BagSlot", ContainerFrame1), 700, 100, 36, 36)
BagSlot2 = place(CreateFrame("Button", "BagSlot2", ContainerFrame1), 740, 100, 36, 36)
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
function __tip(data, text, owner)
	__lines = { text }
	GameTooltipTextLeft1:SetText(text)
	GameTooltip:SetOwner(owner or CharacterFrameTab1)
	GameTooltip.data = data
	GameTooltip:Show()
end
__cx, __cy = 100, 700
function GetCursorPosition() return __cx, __cy end
-- the merchant: the buy-back tab (__back: { itemID, count, price } per line), two tabs
MerchantFrame.numTabs, MerchantFrame.selectedTab = 2, 1
__back = {}
function GetNumBuybackItems() return #__back end
function GetBuybackItemInfo(i) local b = __back[i] if b then return "Item " .. b[1], nil, b[3], b[2] end end
C_MerchantFrame = { GetBuybackItemID = function(i) return __back[i] and __back[i][1] end }
function BuybackItem(i) end
C_Container.UseContainerItem = function(bag, slot) end
local info = C_Item.GetItemInfo
C_Item.GetItemInfo = function(id) if id == 2589 then return "Linen Cloth", nil, 1, 5, 1, "", "", 200, "", nil, 13 end return info(id) end
-- the mailbox: nine letters (a page shows seven); the eighth holds two stacks and 50 silver
InboxFrame = CreateFrame("Frame", "InboxFrame", MailFrame)
InboxFrame.pageNum = 1
OpenMailFrame = window("OpenMailFrame", 430)
OpenMailFrame.Update = function() end
__mail = {}
for i = 1, 9 do __mail[i] = { money = 0, items = {} } end
__mail[8] = { money = 5000, items = { { 14047, 20 }, { 2589, 5 } } }
function GetInboxNumItems() return #__mail, #__mail end
function GetInboxHeaderInfo(i)
	local m = __mail[i]
	if not m then return end
	local n = 0
	for _ in pairs(m.items) do n = n + 1 end
	return nil, nil, "Karus", "Letter " .. i, m.money, 0, 3, n, true
end
function GetInboxItem(i, a)
	local m = __mail[i]
	local it = m and m.items[a]
	if it then return "Item " .. it[1], it[1], nil, it[2] end
end
function TakeInboxItem(i, a) end
function TakeInboxMoney(i) end
function AutoLootMailItem(i) end
"""

# the auction house: a load-on-demand panel (made when its addon loads), its search bar, filters, categories, the
# commodity buy dialog and the commodity sell frame, as test_guide_adapters.py has them
AUCTION_HOUSE = rb"""
Enum.AuctionHouseFilter = { None = 0, UncollectedOnly = 1, UsableOnly = 2, PoorQuality = 6, CommonQuality = 7,
	ArtifactQuality = 12 }
AuctionCategories = { { name = "Weapons" }, { name = "Armor" }, { name = "Containers" }, { name = "Consumables" },
	{ name = "Tradeskill", subCategories = { { name = "Parts" }, { name = "Cloth" }, { name = "Leather" } } } }
UIPanelWindows.AuctionHouseFrame = { area = "doublewide" }
local ah = place(CreateFrame("Frame", "AuctionHouseFrame", UIParent), 40, 140, 800, 540)
ah:EnableMouse(true)
ah:Hide()
ah.displayMode = { "CategoriesList", "SearchBar", "BrowseResultsFrame" }
ah.SearchBar = CreateFrame("Frame", nil, ah)
ah.SearchBar.SearchBox = focusable(CreateFrame("EditBox", nil, ah.SearchBar))
ah.SearchBar.SearchBox:SetText("")
local fb = CreateFrame("Button", nil, ah.SearchBar)
ah.SearchBar.FilterButton = fb
__filters = {}
fb.GetLevelRange = function() return 0, 0 end
fb.GetFilters = function() return __filters end
fb.ClearFiltersButton = CreateFrame("Button", nil, fb)
fb.ClearFiltersButton:Hide()
fb.ResetButton = CreateFrame("Button", nil, fb)
fb.ResetButton:Hide()
ah.CategoriesList = CreateFrame("Frame", nil, ah)
__category = {}
ah.CategoriesList.GetSelectedCategory = function() return unpack(__category) end
__browse, __full, __auctions = {}, false, 0
C_AuctionHouse = {
	SendBrowseQuery = function(query) end, RequestMoreBrowseResults = function() end,
	GetBrowseResults = function() return __browse end, HasFullBrowseResults = function() return __full end,
	SendSearchQuery = function(itemKey, sorts, separateOwnerItems) end,
	GetNumCommoditySearchResults = function(itemID) return __auctions end,
	HasFullCommoditySearchResults = function(itemID) return true end,
}
local d = CreateFrame("Frame", nil, ah)
ah.BuyDialog = d
d.BuyNowButton = CreateFrame("Button", nil, d)
d.CancelButton = CreateFrame("Button", nil, d)
d.OkayButton = CreateFrame("Button", nil, d)
d.PriceFrame = CreateFrame("Frame", nil, d)
d.PriceFrame.GetAmount = function() return __price end
d.Notification = CreateFrame("Frame", nil, d)
d:Hide() d.OkayButton:Hide() d.Notification:Hide()
C_Item.DoesItemExist = function(loc) return type(loc) == "table" end
C_Item.GetItemID = function(loc) return loc.id end
local sf = CreateFrame("Frame", nil, ah)
ah.CommoditiesSellFrame = sf
sf.PostButton = CreateFrame("Button", nil, sf)
sf.PriceInput = CreateFrame("Frame", nil, sf)
sf.PriceInput.GetAmount = function() return __unit end
__qty, __unit = 5, 8
sf.GetItem = function(self) return __loc end
sf.GetQuantity = function() return __qty end
sf.GetTotalPrice = function() return __loc and __qty * __unit or 100 end
sf.GetDuration = function() return 2 end
sf.GetDepositAmount = function() return __loc and 1 or 0 end
sf.CanPostItem = function() if not __loc then return false, "No item" end if __wait then return false, "Too fast" end return true end
sf.UpdatePostButtonState = function(self) self.PostButton:SetEnabled((self:CanPostItem())) end
sf.UpdateTotalPrice = function() end
sf.SetItem = function(self, loc) __loc = loc self:UpdatePostButtonState() end
sf.PostItem = function(self) self:SetItem(nil) end
sf.PostButton:SetEnabled(false)
"""

# the recorder's side in the game: what an app hears (the bus, the source ui), a subscriber of the tree's branch ui,
# the capabilities called as an agent calls them (an error is an answer: { error })
HELPERS = rb"""
local ns = ...
S, NS = ns.State, ns
G = { bus = {}, src = {} }
local function Copy(v, d)
	if type(v) ~= "table" then return v end
	d = d or 0
	if d > 24 then return nil end
	local t = {}
	for k, x in pairs(v) do
		if type(x) ~= "function" and type(x) ~= "userdata" and type(x) ~= "thread" then t[k] = Copy(x, d + 1) end
	end
	return t
end
G.Copy = Copy
local function keep(topic, data) G.bus[#G.bus + 1] = { topic = topic, data = Copy(data) } end
-- named: an app on the bus that hears the guide's events by name (it wants them: the guide records); else one on all
-- ("*" wants nothing in particular), which hears them only while someone else wants them
function G.ListenBus(named)
	if named then
		WuxianKit:On("guide.change", keep)
		WuxianKit:On("guide.waited", keep)
	else
		WuxianKit:On("*", function(topic, data) if topic == "guide.change" or topic == "guide.waited" then keep(topic, data) end end)
	end
end
-- an app that hears ui:* (its source); after a hot reload the source is registered anew: heard again from the new one,
-- as the apps' layer does
function G.HearSource()
	local src = ns.sources.ui
	G.source = src
	G.srcToken = src.spec.on(src.ext, "*", function(item) G.src[#G.src + 1] = Copy(item) end)
end
function G.Resubscribe()
	if G.source and ns.sources.ui ~= G.source then
		pcall(G.source.spec.off, G.source.ext, G.srcToken)
		G.HearSource()
	end
end
function G.Unhear()
	if G.source then pcall(G.source.spec.off, G.source.ext, G.srcToken) end
	G.source, G.srcToken = nil, nil
	if G.tree then S:Off(G.tree) end
	G.tree = nil
end
function G.HearTree() G.tree = S:On("ui", function() end) end
function G.Call(cap, args)
	local ok, r = pcall(WuxianKit.Call, WuxianKit, cap, args or {})
	if ok then return Copy(r) end
	return { error = tostring(r) }
end
function G.Take(list)
	local out = G[list]
	G[list] = {}
	return out
end
function G.Tree(since)
	local r = S:Changes(since, { "ui" })
	return Copy(r)
end
"""

VENDOR = "__npc = { name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0' }"
MAILBOX = "__npc = { name = 'Mailbox', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0' }"
AUCTIONEER = "__npc = { name = 'Auctioneer Thathung', guid = 'Creature-0-59708-1-4576511-8722-0004A4ACF0' }"


# ----------------------------------------------------------------------------------------------------------------------
# the comparison (kept apart from the scenarios: later packages run it again on their own recordings)

MISSING = "<missing>"


class Golden:
    """compare(golden, actual) -> (failures, allowed): each a list of (kind, where, golden's, actual's). allowed are
    the differences k4b.md section 6 lets the rewrite make (kinds by, timing, tree), to be looked through by a person;
    failures are the rest"""

    TIMES = ("t", "waited")

    def __init__(self, tol=TOL):
        self.tol = tol

    def compare(self, golden, actual):
        fails, allowed = [], []
        self.walk(golden, actual, "", fails, allowed)
        return fails, allowed

    def walk(self, g, a, where, fails, allowed):
        if isinstance(g, dict) and isinstance(a, dict):
            for k in sorted(set(g) | set(a), key=str):
                at = f"{where}.{k}" if where else str(k)
                gv, av = g.get(k, MISSING), a.get(k, MISSING)
                if k == "by":
                    if gv != av:
                        allowed.append(("by", at, gv, av))
                elif k == "stale_events":
                    if gv != av:
                        allowed.append(("stale", at, gv, av))
                elif k == "tree" and isinstance(gv, dict) and isinstance(av, dict):
                    self.tree(gv, av, at, fails, allowed)
                elif gv is MISSING or av is MISSING:
                    fails.append(("value", at, gv, av))
                elif k in self.TIMES and self.number(gv) and self.number(av):
                    if abs(gv - av) > self.tol:
                        fails.append(("timing", at, gv, av))
                    elif gv != av:
                        allowed.append(("timing", at, gv, av))
                else:
                    self.walk(gv, av, at, fails, allowed)
        elif isinstance(g, list) and isinstance(a, list):
            if len(g) != len(a):
                fails.append(("length", where, len(g), len(a)))
            for i in range(min(len(g), len(a))):
                self.walk(g[i], a[i], f"{where}[{i}]", fails, allowed)
        elif g != a or type(g) is not type(a) and not (self.number(g) and self.number(a)):
            fails.append(("value", where, g, a))

    @staticmethod
    def number(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    # S:Changes of the branch ui: the records of a whole-branch read (by seed / read) and the tree's own counts may
    # differ (reported); the others are compared per path (each cell's history in order, without seqs, a batch as the
    # paths written with it); the order across paths is reported (the K4a bridge writes a window's cells after a
    # change that a subscriber's answer made inside it, the guide's stream before)
    def tree(self, g, a, where, fails, allowed):
        for k in sorted(set(g) | set(a)):
            if k == "items":
                continue
            gv, av = g.get(k, MISSING), a.get(k, MISSING)
            if k in ("lost", "reset", "seq"):
                if gv != av:
                    allowed.append(("tree", f"{where}.{k}", gv, av))
            elif gv != av:
                fails.append(("value", f"{where}.{k}", gv, av))
        gi, ai = g.get("items", []), a.get("items", [])
        gs, gc, go = self.split(gi)
        as_, ac, ao = self.split(ai)
        self.walk(gc, ac, f"{where}.items", fails, allowed)
        if go != ao:
            allowed.append(("tree", f"{where}.items(order)", go, ao))
        f2 = []
        self.walk(gs, as_, f"{where}.items(seed/read)", f2, allowed)
        allowed.extend(("tree",) + x[1:] for x in f2)

    @staticmethod
    def split(items):
        """(the seed / read records, the others, the others' paths in order): records as {path: [record ...]}, each
        without seq and path, its batch as the sorted paths of that batch"""
        def by_path(part):
            batches = {}
            for r in part:
                if r.get("batch") is not None:
                    batches.setdefault(r["batch"], []).append(r.get("path"))
            out = {}
            for r in part:
                r = dict(r)
                r.pop("seq", None)
                path = str(r.pop("path", None))
                b = r.pop("batch", None)
                if b is not None:
                    r["batch"] = sorted(batches[b], key=str)
                out.setdefault(path, []).append(r)
            return out
        seeded = [r for r in items if r.get("by") in LENIENT_TREE_BY]
        rest = [r for r in items if r.get("by") not in LENIENT_TREE_BY]
        return by_path(seeded), by_path(rest), [r.get("path") for r in rest]


def report(name, allowed):
    """the allowed differences as a readable list"""
    if not allowed:
        return ""
    lines = [f"[golden {name}] {len(allowed)} allowed difference(s), to look through:"]
    for kind, where, g, a in allowed:
        lines.append(f"  {kind:7} {where}: {json.dumps(g, ensure_ascii=False)} -> {json.dumps(a, ensure_ascii=False)}")
    return "\n".join(lines)


ALLOWED = {}                 # scenario -> its allowed differences (printed at the end of the run)


def tearDownModule():
    total = sum(len(v) for v in ALLOWED.values())
    if total:
        print("\n" + "\n".join(report(n, v) for n, v in ALLOWED.items() if v))


# ----------------------------------------------------------------------------------------------------------------------
# the recorder

class Recorder:
    """drives one scenario's session and keeps what each step showed"""

    def __init__(self, test, s, named=True, hear=True):
        self.test = test
        self.steps = []
        self.epochs = {}
        self.calls = []
        self.attach(s, named=named, hear=hear)
        self.base = s.now()

    def attach(self, s, named=True, hear=True):
        """a session (a new one after a /reload): the recorder's helpers in it, the app's subscriptions"""
        self.s = s
        self.seq = 0
        self.tseq = 0
        s.lua.execute(HELPERS, s.ns)
        s.lua.execute(f"G.ListenBus({'true' if named else 'false'})".encode())
        if hear:
            self.hear()
        self.test.addCleanup(lambda: self.test.assertEqual(s.errors(), []))

    def hear(self):
        self.lua("G.HearSource() G.HearTree()")

    def unhear(self):
        self.lua("G.Unhear()")

    def lua(self, code):
        self.s.lua.execute(code.encode() if isinstance(code, str) else code)

    def get(self, expr):
        return py(self.s.lua.eval(expr.encode()))

    def fire(self, event, *args):
        self.s.fire(event, *args)

    def call(self, cap, args="{}"):
        return py(self.s.lua.eval(f"G.Call({cap!r}, {args})".encode()))

    def wait(self, until, **kw):
        """guide.wait, its answer kept for the step's look"""
        args = ", ".join([f"['until'] = {until}"] + [f"{k} = {v}" for k, v in kw.items()])
        got = self.call("guide.wait", "{ " + args + " }")
        self.calls.append({"call": "guide.wait", "args": {"until": until, **kw}, "answer": got})
        return got

    def note(self, what, value):
        """another answer kept for the step's look (a read of the tree at rest ...)"""
        self.calls.append({"call": what, "answer": value})

    def step(self, label, *actions, settle=SETTLE, look=True):
        """one action (Lua code, or ("fire", event, args...)), then the frames, then the look"""
        for a in actions:
            if isinstance(a, tuple):
                self.fire(a[1], *a[2:])
            elif callable(a):
                a()
            else:
                self.lua(a)
        if settle:
            self.s.run(settle)
        if look:
            self.look(label)

    def look(self, label, since0=False):
        out = {"step": label, "t": self.s.now()}
        out["state"] = self.call("guide.state")
        changes = self.call("guide.changes", f"{{ since = {self.seq} }}")
        if "seq" in changes:
            self.seq = changes["seq"]
        out["changes"] = changes
        if since0:
            out["changes_all"] = self.call("guide.changes", "{ since = 0 }")
        out["waits"] = self.call("guide.waits")
        if self.calls:
            out["calls"], self.calls = self.calls, []
        events = self.get("G.Take('bus')") or []
        # a hot reload leaves the old stream's hooks in place (hooksecurefunc and HookScript stay): what it still
        # emits, under its old epoch, is kept apart and only reported
        epoch = changes.get("epoch")
        stale = [e for e in events if epoch is not None and e["data"].get("epoch") not in (None, epoch)]
        out["events"] = [e for e in events if e not in stale]
        if stale:
            out["stale_events"] = stale
        out["source"] = self.get("G.Take('src')") or []
        tree = self.get(f"G.Tree({self.tseq})")
        self.tseq = tree.pop("seq")
        out["tree"] = tree
        self.steps.append(out)
        return out

    # ------------------------------------------------------------------------------------------------ normalized
    def norm(self, v, key=None):
        if isinstance(v, dict):
            out = {}
            for k, x in v.items():
                k = str(k)
                if k == "t" and Golden.number(x):
                    out[k] = round(x - self.base, 3)
                elif k == "epoch" and Golden.number(x):
                    out[k] = self.epochs.setdefault(x, f"E{len(self.epochs) + 1}")
                else:
                    out[k] = self.norm(x, k)
            return out
        if isinstance(v, list):
            items = [self.norm(x) for x in v]
            if key in ("events", "stale_events"):
                items.sort(key=lambda e: (e["data"].get("seq", 0), 0 if e["topic"] == "guide.change" else 1))
            elif key == "source":
                items.sort(key=lambda i: i.get("seq", 0))
            return items
        if isinstance(v, float):
            return round(v, 4)
        return v

    def recording(self):
        return [self.norm(step) for step in self.steps]


def guide_files():
    """the guide's files in the .toc's order (a hot reload runs them all again, as 无限工坊's load does)"""
    return [p for p in kitmock.toc(KIT_DIR)[1] if p.parent.name == "Guide"]


# ----------------------------------------------------------------------------------------------------------------------
# the scenarios

@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class StateGolden(unittest.TestCase):
    def session(self, before=b""):
        s = Session(self)
        s.lua.execute(SETUP)
        if before:
            s.lua.execute(before)
        s.login()
        s.run(1)
        return s

    def recorder(self, named=True, hear=True, before=b""):
        s = self.session(before)
        r = Recorder(self, s, named=named, hear=hear)
        s.run(SETTLE)
        return r

    def check(self, name, r):
        got = r.recording()
        path = GOLDEN / f"{name}.json"
        if UPDATE:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:     # LF, as .gitattributes keeps them
                f.write(json.dumps(got, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
            return
        if not path.exists():
            self.fail(f"no recording {path.name}: run with GOLDEN_UPDATE=1")
        golden = json.loads(path.read_text(encoding="utf-8"))
        got = json.loads(json.dumps(got, ensure_ascii=False, sort_keys=True))      # (the file's own types)
        fails, allowed = Golden().compare(golden, got)
        ALLOWED[name] = allowed
        if fails:
            shown = "\n".join(f"  {k} {w}: {json.dumps(g, ensure_ascii=False)[:300]} -> {json.dumps(a, ensure_ascii=False)[:300]}"
                              for k, w, g, a in fails[:40])
            self.fail(f"{name}: {len(fails)} difference(s) from the recording\n{shown}")

    # 1 ------------------------------------------------------------------------------------------------ merchant
    def test_merchant(self):
        r = self.recorder()
        r.look("start")
        r.step("talk", VENDOR + " __interaction = 5", ("fire", "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 5),
               ("fire", "MERCHANT_SHOW"))
        r.step("window", "MerchantFrame:Show()")
        r.wait("{ window = 'MerchantFrame', state = { deal = { n = 1, ended = true } } }", timeout=30)
        r.step("sell clicked", "C_Container.UseContainerItem(0, 3)")
        r.step("sold", "__back[1] = { 2589, 8, 104 } __bags[0].items[3] = nil", ("fire", "MERCHANT_UPDATE"))
        r.step("buy-back tab", "PanelTemplates_SetTab(MerchantFrame, 2)")
        r.step("buy back clicked", "BuybackItem(1)")
        r.step("bought back", "table.remove(__back, 1) __bags[0].items[3] = { itemID = 2589, stackCount = 8 }",
               ("fire", "MERCHANT_UPDATE"))
        r.step("too far", ("fire", "UI_ERROR_MESSAGE", 51, "You are too far away."))
        r.step("merchant closed", ("fire", "MERCHANT_CLOSED"))
        r.step("window closed", "MerchantFrame:Hide()")
        r.step("talk ended", "__interaction = nil", ("fire", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5), look=False)
        r.look("end", since0=True)
        self.check("merchant", r)

    # 2 ------------------------------------------------------------------------------------------------ mailbox
    def test_mailbox(self):
        r = self.recorder()
        r.look("start")
        r.step("mailbox", MAILBOX + " __interaction = 17", ("fire", "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 17),
               ("fire", "MAIL_SHOW"))
        r.step("window", "MailFrame:Show()")
        r.step("next page", "InboxFrame.pageNum = 2", ("fire", "GLOBAL_MOUSE_UP", "LeftButton"))
        r.step("letter shows", "OpenMailFrame:Show()")
        r.step("letter read", "InboxFrame.openMailID = 8", ("fire", "GLOBAL_MOUSE_UP", "LeftButton"))
        r.wait("{ window = 'MailFrame', state = { take = { n = 1, ended = true } } }", timeout=30)
        r.step("attachment clicked", "TakeInboxItem(8, 1)")
        r.step("attachment taken", "__mail[8].items[1] = nil", ("fire", "MAIL_SUCCESS"))
        r.step("loot line", ("fire", "CHAT_MSG_LOOT", "你获得了物品：|cffffffff|Hitem:14047::::::::60:::::|h[符文布]|h|rx20"))
        r.step("money clicked", "TakeInboxMoney(8)")
        r.step("money taken", "__mail[8].money = 0 OpenMailFrame:Update()")
        r.step("last attachment clicked", "TakeInboxItem(8, 2)")
        r.step("letter gone", "table.remove(__mail, 8) InboxFrame.openMailID = nil", ("fire", "MAIL_INBOX_UPDATE"))
        r.step("letter closed", "OpenMailFrame:Hide()")
        r.step("mailbox closed", ("fire", "MAIL_CLOSED"))
        r.step("window closed", "MailFrame:Hide()")
        r.step("left", "__interaction = nil", ("fire", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 17), look=False)
        r.look("end", since0=True)
        self.check("mailbox", r)

    # 3 ------------------------------------------------------------------------------------------------ auction house
    def test_auction_house(self):
        r = self.recorder()
        r.look("start")
        r.step("loaded", AUCTION_HOUSE, ("fire", "ADDON_LOADED", "Blizzard_AuctionHouseUI"))
        r.step("talk", AUCTIONEER + " __interaction = 21", ("fire", "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 21),
               ("fire", "AUCTION_HOUSE_SHOW"))
        r.step("window", "AuctionHouseFrame:Show()")
        # search: typed, sent, its results
        r.step("searched", "AuctionHouseFrame.SearchBar.SearchBox:SetText('Linen') C_AuctionHouse.SendBrowseQuery({})")
        r.step("results", "__browse = { {}, {}, {} }", ("fire", "AUCTION_HOUSE_BROWSE_RESULTS_UPDATED"))
        r.wait("{ window = 'AuctionHouseFrame', state = { results = { complete = true } } }", timeout=30)
        r.step("more asked", "C_AuctionHouse.RequestMoreBrowseResults()")
        r.step("more came", "__browse = { {}, {}, {}, {}, {} } __full = true", ("fire", "AUCTION_HOUSE_BROWSE_RESULTS_ADDED", 0))
        # filter: a quality and a category, each a click
        r.step("filter", "__filters = { [6] = true } AuctionHouseFrame.SearchBar.FilterButton.ClearFiltersButton:Show()",
               ("fire", "GLOBAL_MOUSE_DOWN", "LeftButton"), ("fire", "GLOBAL_MOUSE_UP", "LeftButton"))
        r.step("category", "__category = { 5, 2 }", ("fire", "GLOBAL_MOUSE_UP", "LeftButton"))
        # a commodity bought from its dialog
        r.step("item search", "AuctionHouseFrame.displayMode = { 'CategoriesList', 'SearchBar', 'CommoditiesBuyFrame' } "
                              "C_AuctionHouse.SendSearchQuery({ itemID = 2589 }, {}, false)")
        r.step("item results", "__auctions = 47", ("fire", "COMMODITY_SEARCH_RESULTS_UPDATED", 2589))
        r.step("buy clicked", "local d = AuctionHouseFrame.BuyDialog d.BuyNowButton:SetEnabled(false) d:Show()")
        r.wait("{ window = 'AuctionHouseFrame', state = { buy = { n = 1, ended = true } } }", timeout=30)
        r.step("price came", "__price = 40 AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(true)")
        r.step("confirmed", "AuctionHouseFrame.BuyDialog.BuyNowButton:SetEnabled(false)")
        r.step("bought", "AuctionHouseFrame.BuyDialog:Hide()")
        r.step("won line", "ChatFrame1:AddMessage('你赢得了对亚麻布的竞标（5）')")
        # posted from the sell frame
        r.step("sell tab", "AuctionHouseFrame.displayMode = { 'CommoditiesSellFrame', 'CommoditiesSellList' }",
               ("fire", "GLOBAL_MOUSE_UP", "LeftButton"))
        r.step("item in", "__wait = true AuctionHouseFrame.CommoditiesSellFrame:SetItem({ id = 2589 })")
        r.step("priced", "__wait = false AuctionHouseFrame.CommoditiesSellFrame:UpdatePostButtonState()")
        r.wait("{ window = 'AuctionHouseFrame', state = { sell = { n = 1, ended = true } } }", timeout=30)
        r.step("posted", "AuctionHouseFrame.CommoditiesSellFrame:PostItem()")
        r.step("started line", "ChatFrame1:AddMessage('已开始拍卖。')")
        r.step("created", ("fire", "AUCTION_HOUSE_AUCTION_CREATED"))
        r.step("closed", ("fire", "AUCTION_HOUSE_CLOSED"))
        r.step("window closed", "AuctionHouseFrame:Hide()")
        r.step("left", "__interaction = nil", ("fire", "PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 21), look=False)
        r.look("end", since0=True)
        self.check("auction_house", r)

    # 4 ------------------------------------------------------------------------------------------------ popups, menu, cursor
    def test_popups_menu_cursor(self):
        r = self.recorder()
        r.look("start")
        for i, (which, text) in enumerate((("DELETE_ITEM", "Delete |cffa335eeThunderfury|r?"), ("CONFIRM_LEARN_SPEC", ""),
                                           ("CAMP", "Logging out"), ("PARTY_INVITE", "<secret>x")), 1):
            r.step(f"popup {i}", f"StaticPopup{i}.which = '{which}' StaticPopup{i}.text:SetText({text!r}) StaticPopup{i}:Show()")
        for i in (4, 3, 2, 1):
            r.step(f"popup {i} closed", f"StaticPopup{i}:Hide()")
        r.step("menu", "__mgr:OpenMenu()")
        r.step("menu closed", "__mgr:CloseMenu()")
        r.step("menu again", "__mgr:OpenMenu()")
        r.step("menu gone", "__menuFrame:Hide()")                       # closed by a click elsewhere: no CloseMenu
        r.step("menu let go", "__mgr.open = nil")
        r.step("picked up", "__cursor = { 'item', 2589, 'item:2589' }", ("fire", "CURSOR_CHANGED"))
        r.step("money", "__cursor = { 'money', '<secret>5' }", ("fire", "CURSOR_CHANGED"))
        r.step("put down", "__cursor = nil", ("fire", "CURSOR_CHANGED"))
        r.step("character", "CharacterFrame:Show()")
        r.step("tab", "PanelTemplates_SetTab(CharacterFrame, 2)")
        r.step("typing", "CharacterFrame.Search:SetFocus()")
        r.step("typed", "CharacterFrame.Search:ClearFocus()")
        r.step("character closed", "CharacterFrame:Hide()", look=False)
        r.look("end", since0=True)
        self.check("popups_menu_cursor", r)

    # 5 ------------------------------------------------------------------------------------------------ soft interact
    def test_soft_interact(self):
        r = self.recorder()
        r.look("start")
        steps = (
            ("an innkeeper", "{ name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0', icon = 'Cursor Cursor_Speak_32' }"),
            ("another", "{ name = 'Thrall', guid = 'Creature-0-59708-1-4576511-4949-0001A4ACF0', icon = 'Cursor Cursor_Speak_32' }"),
            ("a mailbox, too far", "{ name = 'Mailbox', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0', icon = 'Cursor Cursor_UnableMail_32' }"),
            ("near it", "{ name = 'Mailbox', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0', icon = 'Cursor Cursor_Mail_32' }"),
            ("away again", "{ name = 'Mailbox', guid = 'GameObject-0-59708-1-4576511-173221-0005A4ACF0', icon = 'Cursor Cursor_UnableMail_32' }"),
            ("a player", "{ name = '<secret>p', guid = 'Player-1-00000002', icon = 'Cursor Cursor_Interact_32' }"),
            ("nothing", "nil"),
        )
        for label, near in steps:
            r.step(label, f"__near = {near}", ("fire", "PLAYER_SOFT_INTERACT_CHANGED"))
        # the same again: no change
        r.step("the same", ("fire", "PLAYER_SOFT_INTERACT_CHANGED"), look=False)
        r.look("end", since0=True)
        self.check("soft_interact", r)

    # 6 ------------------------------------------------------------------------------------------------ hover, tooltip
    def test_hover_and_tooltip(self):
        r = self.recorder(before=b"ContainerFrame1:Show()")
        r.look("start")
        # the tooltip: one shown and hidden quicker than 0.15 s is none; one that stays is
        r.step("quick tooltip", "__tip({ type = 0, id = 1 }, 'Quick')", settle=0.1, look=False)
        r.step("gone at once", "GameTooltip:Hide()")
        r.step("tooltip stays", "__tip({ type = 0, id = 2589 }, '|cffffffffLinen Cloth|r', BagSlot)")
        r.step("tooltip hidden", "GameTooltip:Hide()")
        for i in range(4):                                              # swept over a crowd: the last one counts
            r.step(f"sweep {i}", f"__tip({{ type = 2, guid = 'Creature-0-1-1-1-{100 + i}-0' }}, 'Unit {i}')",
                   settle=0.05, look=False)
        r.step("swept", settle=0.3)
        r.step("unit tooltip hidden", "GameTooltip:Hide()")
        # the hover: read only while the UI is watched (an agent's watch)
        r.step("not watched", "__foci = { BagSlot }", settle=0.5)
        r.step("unwatched again", "__foci = {}")
        r.step("watch", lambda: r.note("guide.tree watch", sorted(r.call("guide.tree", "{ watch = 20, brief = true }"))))
        r.step("quick hover", "__foci = { BagSlot }", settle=0.1, look=False)
        r.step("passed on", "__foci = {}")
        r.step("rests", "__foci = { BagSlot2 }", settle=0.5)
        r.step("moves", "__foci = { BagSlot }", settle=0.5)
        r.step("watch ends", settle=20)                                 # the lease runs out over BagSlot: watch off
        r.step("mouse away", "__foci = {}")
        r.look("end", since0=True)
        self.check("hover_and_tooltip", r)

    # 7 ------------------------------------------------------------------------------------------------ not recording
    def test_not_recording(self):
        r = self.recorder(named=False, hear=False)
        self.assertIs(r.get("WuxianKit.UITree:Recording()"), False)
        # at play with nobody reading: nothing is recorded, the slots that move all the time are not read
        r.step("tooltip", "__tip({ type = 0, id = 2589 }, 'Linen Cloth')", look=False)
        r.step("innkeeper near", "__near = { name = 'Innkeeper Gryshka', guid = 'Creature-0-59708-1-4576511-6929-1D05A4ACF0', "
                                 "icon = 'Cursor Cursor_Speak_32' }", ("fire", "PLAYER_SOFT_INTERACT_CHANGED"), look=False)
        r.step("picked up", "__cursor = { 'item', 2589 }", ("fire", "CURSOR_CHANGED"), look=False)
        r.step("popup", "StaticPopup1.which = 'CAMP' StaticPopup1:Show()", look=False)
        r.step("red line", ("fire", "UI_ERROR_MESSAGE", 51, "You are too far away."), look=False)
        r.step("character", "CharacterFrame:Show()", look=False)
        r.step("typing", "CharacterFrame.Search:SetFocus()", look=False)
        r.step("click", "__foci = { CharacterFrameTab1 }", ("fire", "GLOBAL_MOUSE_DOWN", "LeftButton"), "__foci = {}", look=False)
        self.assertEqual((r.get("WuxianKit.UITree:Recording()"), r.get("WuxianKit.UITree.changes.count")), (False, 0))
        # read at rest: the tree's cells are read from the guide; then the guide asked: the stale slots read now, lost told
        r.note("S:Snapshot ui at rest", r.get("G.Copy(S:Snapshot('ui'))"))
        r.note("S:Get ui.cursor at rest", r.get("G.Copy(S:Get('ui.cursor'))"))
        r.look("asked", since0=True)
        # recording now (guide.state kept it): what follows is recorded
        r.step("tooltip hidden", "GameTooltip:Hide()")
        r.step("put down", "__cursor = nil", ("fire", "CURSOR_CHANGED"))
        # an app starts hearing: the tree seeds its branch
        r.step("an app hears", lambda: r.hear())
        r.step("typed", "CharacterFrame.Search:ClearFocus()")
        r.step("popup closed", "StaticPopup1:Hide()")
        # the app gone, the leases run out: at rest again, and a reader from before loses what came meanwhile
        r.step("the app gone", lambda: r.unhear(), settle=130, look=False)
        self.assertIs(r.get("WuxianKit.UITree:Recording()"), False)
        r.step("away", "__near = nil", ("fire", "PLAYER_SOFT_INTERACT_CHANGED"), look=False)
        r.step("character closed", "CharacterFrame:Hide()", look=False)
        r.step("picked up again", "__cursor = { 'spell', 133 }", ("fire", "CURSOR_CHANGED"), look=False)
        r.note("S:Snapshot ui at rest", r.get("G.Copy(S:Snapshot('ui'))"))
        r.look("asked again", since0=True)
        self.check("not_recording", r)

    # 8 ------------------------------------------------------------------------------------------------ waits
    def test_waits(self):
        r = self.recorder()
        r.look("start")
        # held now: answered at once
        r.wait("{ menu = false }")
        # since: clicked first, then the wait: the change already there ends it
        since = r.seq
        r.step("merchant", VENDOR + " __interaction = 5", ("fire", "PLAYER_INTERACTION_MANAGER_FRAME_SHOW", 5), look=False)
        r.wait("{ interaction = 'Merchant' }", since=since)
        r.wait("{ interaction = 'Banker' }", since=since, timeout=2)
        r.step("since")
        r.step("banker never came", settle=2.2)
        # a red line first: failed; with errors = false it goes on; message = 'error' holds by it
        r.wait("{ popup = true }", timeout=30)
        r.wait("{ cursor = 'item', errors = false }", timeout=30)
        r.wait("{ message = 'error' }", timeout=30)
        r.step("waiting", settle=1)
        r.step("red line", ("fire", "UI_ERROR_MESSAGE", 51, "You are too far away."))
        r.step("yellow line", ("fire", "UI_INFO_MESSAGE", 280, "Quest accepted"))
        r.step("picked up", "__cursor = { 'item', 2589 }", ("fire", "CURSOR_CHANGED"))
        # since, an error after it: failed at once
        since = r.seq
        r.step("too far", ("fire", "UI_ERROR_MESSAGE", 51, "You are too far away."), look=False)
        r.wait("{ popup = true }", since=since)
        r.wait("{ popup = true, errors = false }", since=since, timeout=5)
        r.step("since an error")
        # since, met and gone again before the wait: met by that change
        since = r.seq
        r.step("popup", "StaticPopup1.which = 'CAMP' StaticPopup1:Show()", look=False)
        r.step("popup closed", "StaticPopup1:Hide()", look=False)
        r.wait("{ popup = 'CAMP' }", since=since)
        r.step("since, met and gone")
        # a timeout, and a wait for any of two
        r.wait("{ menu = true }", timeout=1)
        r.wait("{ any = { { window = 'CharacterFrame', tab = 2 }, { closed = 'MerchantFrame' } } }", timeout=10)
        r.step("timed out", settle=1.2)
        r.step("character", "CharacterFrame:Show()")
        r.step("tab", "PanelTemplates_SetTab(CharacterFrame, 2)")
        # what is no condition
        r.wait("{ bogus = 1 }")
        r.wait("{ hover = true }")
        r.step("refused", settle=0)
        r.step("errors=false timed out", settle=5, look=False)
        r.look("end", since0=True)
        self.check("waits", r)

    # 9 ------------------------------------------------------------------------------------------------ reload, off and on, hot reload
    def test_reloads(self):
        r = self.recorder()
        r.look("start")
        r.step("character", "CharacterFrame:Show()")
        r.step("picked up", "__cursor = { 'item', 2589 }", ("fire", "CURSOR_CHANGED"))
        # the guide turned off: its capabilities refused, nothing heard; on again: every slot read anew
        guide = r.s.ns[b"extensions"][b"guide"]
        r.step("off", lambda: r.s.ns[b"Disable"](guide))
        r.step("while off", "CharacterFrame:Hide() __cursor = { 'spell', 133 } SpecialFrame:Show()", ("fire", "CURSOR_CHANGED"))
        r.step("on", lambda: r.s.ns[b"Enable"](guide))
        r.step("heard again", "SpecialFrame:Hide()")
        # a loading screen: the slots read anew, no change recorded
        r.step("loading screen", "__cursor = nil", ("fire", "PLAYER_ENTERING_WORLD"))
        # a hot reload: the guide's files run again (无限工坊's load)
        r.step("before hot reload", "CharacterFrame:Show() __cursor = { 'item', 2589 }", ("fire", "CURSOR_CHANGED"))

        def hot():
            load = r.s.g("__load")
            for path in guide_files():
                fn, err = load(path.read_bytes(), f"@WuxianKit/{path.relative_to(KIT_DIR).as_posix()}".encode())
                self.assertIsNone(err)
                fn(b"WuxianKit", r.s.ns)
            r.lua("G.Resubscribe()")
        r.step("hot reload", hot)
        r.step("after hot reload", "__cursor = nil", ("fire", "CURSOR_CHANGED"))
        r.step("closed after", "CharacterFrame:Hide()")
        last = r.look("before /reload", since0=True)
        # /reload: a new UI session, the numbers begin again (another epoch)
        old_seq, old_epoch = last["changes"]["seq"], last["changes"]["epoch"]
        s2 = r.s.reload()
        s2.lua.execute(SETUP)
        s2.login()
        s2.run(1)
        r.attach(s2)
        s2.run(SETTLE)
        r.step("reloaded", "__cursor = { 'item', 7166 }", ("fire", "CURSOR_CHANGED"))
        r.note("guide.changes since the old seq", r.call("guide.changes", f"{{ since = {old_seq} }}"))
        r.note("guide.changes with the old epoch", r.call("guide.changes", f"{{ since = 1, epoch = {old_epoch} }}"))
        r.wait("{ cursor = false }", since=old_seq, timeout=1)
        r.step("read with the old numbers", settle=1.2)
        r.look("end", since0=True)
        self.check("reloads", r)


# ----------------------------------------------------------------------------------------------------------------------
# the comparison has teeth

class Comparison(unittest.TestCase):
    def test_what_fails_and_what_is_allowed(self):
        g = {"changes": {"seq": 3, "items": [{"seq": 3, "t": 1.0, "slot": "cursor", "by": "CURSOR_CHANGED", "to": {"id": 1}}]},
             "events": [{"topic": "guide.change", "data": {"seq": 3, "slot": "message"}}],
             "tree": {"epoch": "E1", "lost": 2, "items": [
                 {"seq": 10, "path": "ui.cursor", "to": {"id": 1}, "by": "seed", "batch": 10, "t": 0.5},
                 {"seq": 11, "path": "ui.window.X.open", "to": True, "by": "OnShow", "batch": 11, "t": 1.0},
                 {"seq": 12, "path": "ui.window.X.esc", "to": True, "by": "OnShow", "batch": 11, "t": 1.0}]}}
        same = json.loads(json.dumps(g))
        self.assertEqual(Golden().compare(g, same), ([], []))
        # by and one frame: allowed, reported
        a = json.loads(json.dumps(g))
        a["changes"]["items"][0]["by"] = "CURSOR_CHANGED (probe)"
        a["changes"]["items"][0]["t"] = 1.05
        a["events"][0]["data"]["by"] = "UI_ERROR_MESSAGE"                 # a by where there was none
        fails, allowed = Golden().compare(g, a)
        self.assertEqual(fails, [])
        self.assertEqual(sorted(k for k, *_ in allowed), ["by", "by", "timing"])
        # a value, a seq, a time two frames off, a record more: failures
        for change in (lambda x: x["changes"]["items"][0]["to"].update(id=2), lambda x: x["changes"].update(seq=4),
                       lambda x: x["changes"]["items"][0].update(t=1.11),
                       lambda x: x["tree"]["items"].append({"seq": 13, "path": "ui.menu", "to": {"open": True}, "by": "x"}),
                       lambda x: x["tree"]["items"][2].update(batch=12)):
            a = json.loads(json.dumps(g))
            change(a)
            self.assertTrue(Golden().compare(g, a)[0])
        # the tree: seed / read records and its own counts allowed, the others compared without their seqs
        a = json.loads(json.dumps(g))
        del a["tree"]["items"][0]
        a["tree"]["lost"] = 0
        for i, rec in enumerate(a["tree"]["items"]):
            rec["seq"] += 100
            rec["batch"] = 111
        fails, allowed = Golden().compare(g, a)
        self.assertEqual(fails, [])
        self.assertEqual(sorted(k for k, *_ in allowed), ["tree", "tree"])
        self.assertIn("allowed difference", report("x", allowed))
        # the order across paths and the old stream's events after a hot reload: reported; a cell's history: compared
        a = json.loads(json.dumps(g))
        a["tree"]["items"][1:3] = a["tree"]["items"][2:0:-1]
        a["stale_events"] = [{"topic": "guide.change", "data": {"seq": 6, "epoch": "E1"}}]
        fails, allowed = Golden().compare(g, a)
        self.assertEqual(fails, [])
        self.assertEqual(sorted(k for k, *_ in allowed), ["stale", "tree"])
        a["tree"]["items"].append({"seq": 13, "path": "ui.window.X.open", "gone": True, "by": "OnHide", "t": 1.1})
        self.assertTrue(Golden().compare(g, a)[0])


if __name__ == "__main__":
    unittest.main()
