"""图鉴 (Codex) under Lua 5.1 in the mock client: every character that logs in is kept, and /wk codex shows the link for
wuxianwow.com's 我的角色 (#me=<code>!<check>), with or without the names; the site's app/src/mychar.ts reads the same code.
解谜进度: the quests and items of Secrets.lua (tools/codex_secrets.py) asked about, in the code's *q *r *o *p."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kitmock import Session, lupa, py

REPO = Path(__file__).resolve().parents[1]

DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def check(payload):
    h = 0
    for b in payload.encode("utf-8"):
        h = (h * 31 + b) % 1296
    return DIGITS[h // 36] + DIGITS[h % 36]


ME = "5.8.4.165-37.393-73.356-1*g1-2s_5-2t"           # the mock's priest: class, level, race, professions; worn: items 100, 101
LOG = "*l2bd_1"                                       # 副本任务: the mock's quest log (3001, 3002), after the 解谜 parts
MEL = ME + LOG


def b36(n):
    out = ""
    while True:
        out = DIGITS[n % 36] + out
        n //= 36
        if not n:
            return out


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Codex(unittest.TestCase):
    def start(self, **kw):
        s = Session(self, **kw)
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def link(self, s):
        return s.lua.eval(b"WuxianKitCodexWindow.edit:GetText()").decode("utf-8")

    def test_the_character_is_kept_and_the_link_shown(self):
        s = self.start()
        kept = py(s.lua.eval(b"WuxianKitDB.ext.codex.chars"))
        self.assertEqual(list(kept), ["Forever|Wuxian Forever"])
        c = kept["Forever|Wuxian Forever"]
        self.assertEqual((c["name"], c["realm"], c["cls"], c["race"], c["lv"], c["profs"]),
                         ("Wuxian Forever", "Forever", 5, 4, 8, [[165, 37], [393, 73], [356, 1]]))
        s.g("SlashCmdList")[b"WUXIANKIT"](b"codex")
        self.assertTrue(s.lua.eval(b"WuxianKitCodexWindow:IsShown()"))
        payload = MEL + "~Wuxian%20Forever@Forever"
        self.assertEqual(self.link(s), f"https://wuxianwow.com/#me={payload}!{check(payload)}")
        self.assertTrue(s.lua.eval(b"WuxianKitCodexWindow.edit:HasFocus()"))     # ready for Ctrl+C
        s.lua.execute(b"local c = WuxianKitCodexWindow.name; c:SetChecked(false); c:GetScript('OnClick')(c)")
        self.assertEqual(self.link(s), f"https://wuxianwow.com/#me={MEL}!{check(MEL)}")
        s.lua.execute(b"local e = WuxianKitCodexWindow.edit; e:SetText('typed'); e:GetScript('OnTextChanged')(e, true)")
        self.assertEqual(self.link(s), f"https://wuxianwow.com/#me={MEL}!{check(MEL)}")        # read only

    def test_several_characters_and_ticking_them_off(self):
        s = self.start()
        s.lua.execute(b"WuxianKitDB.ext.codex.chars['Forever|Alt'] = { name = 'Alt', realm = 'Forever', cls = 1, race = 3,"
                      b" lv = 60, profs = { { 164, 300 } }, seen = 1 }")
        s.g("SlashCmdList")[b"WUXIANKIT"](b"codex")
        both = MEL + "~Wuxian%20Forever@Forever,1.60.3.164-300~Alt@Forever"
        self.assertEqual(self.link(s), f"https://wuxianwow.com/#me={both}!{check(both)}")      # the latest first
        s.lua.execute(b"local c = WuxianKitCodexWindow.rows[1]; c:SetChecked(false); c:GetScript('OnClick')(c)")
        alt = "1.60.3.164-300~Alt@Forever"
        self.assertEqual(self.link(s), f"https://wuxianwow.com/#me={alt}!{check(alt)}")
        s.lua.execute(b"local x = WuxianKitCodexWindow.forgets[2]; x:GetScript('OnClick')(x)")   # 移除 the alt
        self.assertEqual(list(py(s.lua.eval(b"WuxianKitDB.ext.codex.chars"))), ["Forever|Wuxian Forever"])

    def test_gear_enchants_and_talents(self):
        """an enchanted weapon and the talent tree's nodes with points: the *g and *t parts the site's 战斗模拟器 reads"""
        s = self.start()
        s.lua.execute(b"__worn[16] = '|cffa335ee|Hitem:19019:1900::::::::60:::::::|h[Thunderfury]|h|r'"
                      b" C_ClassTalents.GetActiveConfigID = function() return 9 end"
                      b" C_Traits.GetConfigInfo = function(id) return { ID = id, treeIDs = { 1082 } } end"
                      b" C_Traits.GetTreeNodes = function() return { 104730, 104724, 104800, 104801 } end"
                      b" local r = { [104724] = 2, [104730] = 5, [104800] = 1 }"
                      b" C_Traits.GetNodeInfo = function(cfg, n) return { ID = n, ranksPurchased = r[n] or 0, maxRanks = 5 } end")
        s.g("SlashCmdList")[b"WUXIANKIT"](b"codex")
        c = py(s.lua.eval(b"WuxianKitDB.ext.codex.chars"))["Forever|Wuxian Forever"]
        self.assertEqual(c["gear"], [[1, 100, 0], [5, 101, 0], [16, 19019, 1900]])
        self.assertEqual(c["talents"], [[104724, 2], [104730, 5], [104800, 1]])
        payload = (f"5.8.4.165-37.393-73.356-1*g1-2s_5-2t_16-{b36(19019)}-{b36(1900)}*t2{b36(104724)}_56_1{b36(70)}"
                   + LOG + "~Wuxian%20Forever@Forever")
        self.assertEqual(self.link(s), f"https://wuxianwow.com/#me={payload}!{check(payload)}")

    def test_kept_across_a_reload(self):
        s = self.start()
        s2 = s.reload()
        s2.login()
        self.assertIn("Forever|Wuxian Forever", py(s2.lua.eval(b"WuxianKitDB.ext.codex.chars")))

    # 解谜进度 ----------------------------------------------------------------------------------------------------------

    def test_the_shared_sample(self):
        """the one code the site's app/src/mychar.ts tests too, byte for byte"""
        s = self.start()
        code = s.lua.eval(b"WuxianKit:Extension('codex').Code({ { cls = 1, lv = 60, race = 1, name = 'X', realm = 'Y',"
                          b" secrets = { q = { [82062] = true }, r = { [92460] = true, [97583] = true },"
                          b" o = { [281358] = true }, p = { [221315] = true, [276631] = true } } } }, false)")
        self.assertEqual(code.decode(), "1.60.1*q1rbi*r1zcc_3yb*o613i*p4qrn_16ok!38")
        self.assertEqual(check("1.60.1*q1rbi*r1zcc_3yb*o613i*p4qrn_16ok"), "38")

    GAME = (b"__done, __bag, __toys, __mounts, __pets, __asked = { [82062] = true }, {}, {}, {}, {}, 0"
            b" C_QuestLog = { IsQuestFlaggedCompleted = function(id) return __done[id] == true end }"
            b" PlayerHasToy = function(id) return __toys[id] == true end"
            b" C_MountJournal = { GetMountFromItem = function(id) return __mounts[id] and id + 1 end,"
            b"   GetMountInfoByID = function(m) return 'Mount', 1, 1, false, true, 0, false, false, nil, false,"
            b"     __mounts[m - 1] == 'had', m, false end }"
            b" C_PetJournal = { GetPetInfoByItemID = function(id) if __pets[id] then"
            b"     return 'Pet', 1, 1, 1, '', '', false, true, true, false, true, 1, id + 7 end end,"
            b"   GetNumCollectedInfo = function(sp) return __pets[sp - 7] == 'had' and 1 or 0, 3 end }"
            b" C_Item.GetItemCount = function(id, bank) __asked = __asked + 1; return bank and __bag[id] or 0 end"
            b" WuxianKit:Extension('codex').secrets = { stamp = '1.60.1.71139', q = { 82062, 92460, 97583 },"
            b"   i = { 221315, 276631, 281358, 300001, 300002, 300003, 300004 } }")

    def secrets(self, s):
        return py(s.lua.eval(b"WuxianKitDB.ext.codex.chars['Forever|Wuxian Forever'].secrets"))

    def test_quests_and_items_asked(self):
        """a quest done; items had as a toy, a mount, a pet or in the bags (the bank counted); the rest asked and not met"""
        s = self.start()
        s.lua.execute(self.GAME + b" __toys[281358] = true __mounts[300001] = 'had' __mounts[300002] = 'not'"
                                  b" __pets[300003] = 'had' __bag[300004] = 2")
        s.fire("BAG_UPDATE_DELAYED")
        s.run(2.5)
        got = self.secrets(s)
        self.assertEqual((sorted(got["q"]), sorted(got["r"])), ([82062], [92460, 97583]))
        self.assertEqual((sorted(got["o"]), sorted(got["p"])), ([281358, 300001, 300003, 300004], [221315, 276631, 300002]))
        self.assertEqual(got["stamp"], "1.60.1.71139")
        s.g("SlashCmdList")[b"WUXIANKIT"](b"codex")
        payload = (ME + f"*q{b36(82062)}*r{b36(92460)}_{b36(97583 - 92460)}*o{b36(281358)}_{b36(300001 - 281358)}_2_1"
                   f"*p{b36(221315)}_{b36(276631 - 221315)}_{b36(300002 - 276631)}" + LOG + "~Wuxian%20Forever@Forever")
        self.assertEqual(self.link(s), f"https://wuxianwow.com/#me={payload}!{check(payload)}")
        self.assertIn("secrets 5 / 10", s.lua.eval(b"WuxianKitCodexWindow.rows[1].label:GetText()").decode())

    def test_met_once_stays_met(self):
        """an item used up or sold was had; a quest asked and done later moves from r to q; kept across a reload"""
        s = self.start()
        s.lua.execute(self.GAME + b" __bag[276631] = 1")
        s.fire("BAG_UPDATE_DELAYED")
        s.run(2.5)
        s.lua.execute(b"__bag[276631] = nil __done[92460] = true")
        s.fire("QUEST_TURNED_IN", 92460, 100, 0)
        s.run(2.5)
        got = self.secrets(s)
        self.assertEqual((sorted(got["q"]), sorted(got["r"]), sorted(got["o"])), ([82062, 92460], [97583], [276631]))
        self.assertNotIn(276631, got["p"])
        s2 = s.reload()
        s2.login()
        s2.run(1)
        got = py(s2.lua.eval(b"WuxianKitDB.ext.codex.chars['Forever|Wuxian Forever'].secrets"))
        # no quest or item API in the new session: nothing asked, nothing met lost
        self.assertEqual((sorted(got["q"]), sorted(got["o"]), got["r"], got["p"]), ([82062, 92460], [276631], {}, {}))

    def test_the_bags_at_most_every_two_seconds(self):
        s = self.start()
        s.lua.execute(self.GAME)
        for _ in range(5):
            s.fire("BAG_UPDATE_DELAYED")
            s.run(0.3)
        s.run(2)
        self.assertEqual(s.lua.eval(b"__asked"), 7)                         # one scan: the 7 items once
        for event in ("NEW_TOY_ADDED", "NEW_MOUNT_ADDED", "NEW_PET_ADDED"):
            s.fire(event, 1)
        s.run(2.5)
        self.assertEqual(s.lua.eval(b"__asked"), 14)

    def test_not_asked(self):
        """no API, an error or a secret value: not asked, so neither met nor in r / p; an item not loaded yet: asked again
        2 s later, then not had"""
        s = self.start()
        s.lua.execute(self.GAME + b" C_QuestLog.IsQuestFlaggedCompleted = function(id)"
                                  b"   if id == 92460 then error('no') end return id == 82062 and '<secret>x' or false end"
                                  b" PlayerHasToy = nil"
                                  b" C_Item.GetItemCount = function(id) if id ~= 300004 then return 0 end end"
                                  b" __loaded = {}"
                                  b" C_Item.IsItemDataCachedByID = function(id) return id ~= 221315 or __loaded[id] == true end"
                                  b" C_Item.RequestLoadItemDataByID = function(id) __loaded[id] = true end")
        s.lua.execute(b"WuxianKit:Extension('codex').Scan()")
        got = self.secrets(s)
        self.assertEqual((got["q"], sorted(got["r"]), got["o"]), ({}, [97583], {}))
        self.assertEqual(sorted(got["p"]), [276631, 281358, 300001, 300002, 300003])      # 221315 waits, 300004 unknown
        s.run(2.5)
        self.assertEqual(sorted(self.secrets(s)["p"]), [221315, 276631, 281358, 300001, 300002, 300003])
        self.assertTrue(s.lua.eval(b"__loaded[221315]"))

    def test_never_asked(self):
        """a character kept by an older version, or a client with nothing to ask: no *q *r *o *p, no count"""
        s = self.start()
        s.lua.execute(b"WuxianKitDB.ext.codex.chars['Forever|Alt'] = { name = 'Alt', realm = 'Forever', cls = 1, race = 3,"
                      b" lv = 60, seen = 1 }")
        s.g("SlashCmdList")[b"WUXIANKIT"](b"codex")
        both = MEL + "~Wuxian%20Forever@Forever,1.60.3~Alt@Forever"
        self.assertEqual(self.link(s), f"https://wuxianwow.com/#me={both}!{check(both)}")
        self.assertNotIn("secrets", s.lua.eval(b"WuxianKitCodexWindow.rows[1].label:GetText()").decode())


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class InstanceQuests(unittest.TestCase):
    """副本任务: the quests of Quests.lua asked about (done into *q), the quest log in *l; 接任务人 kept in codex.db.givers
    (the site's docs/inst-quests.md 角色码, 扩展框架)"""

    def start(self):
        s = Session(self)
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def test_the_shared_sample(self):
        """the 解谜 sample with the log {4123, 4185}: the code the site's app/src/mychar.ts tests too, byte for byte; an
        empty log still writes *l"""
        s = Session(self)
        s.login()
        base = (b"cls = 1, lv = 60, race = 1, secrets = { q = { [82062] = true }, r = { [92460] = true, [97583] = true },"
                b" o = { [281358] = true }, p = { [221315] = true, [276631] = true } }")
        code = s.lua.eval(b"WuxianKit:Extension('codex').Code({ { " + base + b", instq = { q = {}, l = { [4123] = true,"
                          b" [4185] = true } } } }, false)")
        self.assertEqual(code.decode(), "1.60.1*q1rbi*r1zcc_3yb*o613i*p4qrn_16ok*l36j_1q!ce")
        self.assertEqual(check("1.60.1*q1rbi*r1zcc_3yb*o613i*p4qrn_16ok*l36j_1q"), "ce")
        code = s.lua.eval(b"WuxianKit:Extension('codex').Code({ { " + base + b", instq = { q = {}, l = {} } } }, false)")
        self.assertEqual(code.decode(), "1.60.1*q1rbi*r1zcc_3yb*o613i*p4qrn_16ok*l!3q")
        # an instance quest done joins *q; one also on the 解谜 list's r leaves r
        code = s.lua.eval(b"WuxianKit:Extension('codex').Code({ { cls = 1, lv = 60, race = 1, secrets = { q = {},"
                          b" r = { [92460] = true } }, instq = { q = { [92460] = true, [4123] = true }, l = {} } } }, false)")
        self.assertEqual(code.decode().split("!")[0], f"1.60.1*q{b36(4123)}_{b36(92460 - 4123)}*l")
        self.assertEqual(s.errors(), [])

    LIST = b"WuxianKit:Extension('codex').quests = { stamp = '1.60.1.71139', q = { 3001, 4123, 4185, 4241 } }"

    def instq(self, s):
        return py(s.lua.eval(b"WuxianKitDB.ext.codex.chars['Forever|Wuxian Forever'].instq"))

    def test_done_and_the_log(self):
        """done ones into q (kept); the whole log into l (3001, 3002 the mock's); the undone ones not written"""
        s = self.start()
        s.lua.execute(self.LIST + b" WuxianKit:Extension('codex').secrets = nil __done = { [4123] = true }"
                                  b" C_QuestLog.IsQuestFlaggedCompleted = function(id) return __done[id] == true end")
        s.lua.execute(b"WuxianKit:Extension('codex').Scan()")
        got = self.instq(s)
        self.assertEqual((sorted(got["q"]), sorted(got["l"]), got["stamp"]), ([4123], [3001, 3002], "1.60.1.71139"))
        s.g("SlashCmdList")[b"WUXIANKIT"](b"codex")
        payload = ME + f"*q{b36(4123)}*l{b36(3001)}_1~Wuxian%20Forever@Forever"
        self.assertEqual(s.lua.eval(b"WuxianKitCodexWindow.edit:GetText()").decode(),
                         f"https://wuxianwow.com/#me={payload}!{check(payload)}")
        self.assertIn("instance quests taken 1", s.lua.eval(b"WuxianKitCodexWindow.rows[1].label:GetText()").decode())
        # turned in: out of the log, done; kept across a reload
        s.lua.execute(b"table.remove(__quests, 2) __done[3001] = true")
        s.fire("QUEST_TURNED_IN", 3001, 100, 0)
        s.run(2.5)
        got = self.instq(s)
        self.assertEqual((sorted(got["q"]), sorted(got["l"])), ([3001, 4123], [3002]))
        s2 = s.reload()
        s2.login()
        s2.run(1)
        got = py(s2.lua.eval(b"WuxianKitDB.ext.codex.chars['Forever|Wuxian Forever'].instq"))
        self.assertEqual(sorted(got["q"]), [3001, 4123])

    def test_accepted_and_removed(self):
        s = self.start()
        s.lua.execute(self.LIST)
        s.lua.execute(b"table.insert(__quests, { title = 'Marshal Windsor', questID = 4241, level = 54 })")
        s.fire("QUEST_ACCEPTED", 4241)
        s.run(2.5)
        self.assertIn(4241, self.instq(s)["l"])
        s.lua.execute(b"table.remove(__quests)")
        s.fire("QUEST_REMOVED", 4241, False)
        s.run(2.5)
        self.assertNotIn(4241, self.instq(s)["l"])

    def test_the_log_not_told(self):
        """no quest log answer: no *l (an older extension's code, to the site)"""
        s = Session(self)
        s.lua.execute(b"C_QuestLog.GetNumQuestLogEntries = function() error('no') end")
        s.login()
        s.run(1)
        s.lua.execute(self.LIST)
        s.lua.execute(b"WuxianKit:Extension('codex').Scan()")
        self.assertNotIn("l", self.instq(s))
        code = s.lua.eval(b"WuxianKit:Extension('codex').Code({ WuxianKitDB.ext.codex.chars['Forever|Wuxian Forever'] },"
                          b" false)").decode()
        self.assertNotIn("*l", code)

    # 接任务人 ---------------------------------------------------------------------------------------------------------

    GIVER = (b"__qnpc, __qname, __qid = 'Creature-0-1465-0-2105-448-000043F59F', 'Hogger', 4123"
             b" local guid = UnitGUID function UnitGUID(u) if u == 'questnpc' or u == 'npc' then return __qnpc end"
             b"   return guid(u) end"
             b" local name = UnitName function UnitName(u) if u == 'questnpc' or u == 'npc' then return __qname end"
             b"   return name(u) end"
             b" function GetQuestID() return __qid end"
             b" function GetBuildInfo() return '1.60.1', '71139', 'Nov 20 2026', 120005 end")

    def givers(self, s):
        return py(s.lua.eval(b"WuxianKitDB.ext.codex.givers"))

    def test_a_giver_outside(self):
        s = self.start()
        s.lua.execute(self.GIVER)
        s.fire("QUEST_DETAIL")
        g = self.givers(s)[4123]
        self.assertEqual({k: g[k] for k in ("npc", "name", "map", "x", "y", "build")},
                         {"npc": 448, "name": "Hogger", "map": 2521, "x": 41.8, "y": 62.3, "build": "1.60.1.71139"})
        self.assertNotIn("inst", g)
        s.run(5)
        s.lua.execute(b"__qnpc = nil")                                       # the frame closed: kept from the text shown
        s.fire("QUEST_ACCEPTED", 4123)
        g2 = self.givers(s)[4123]
        self.assertEqual(g2["npc"], 448)
        self.assertGreater(g2["seen"], g["seen"])
        code = s.lua.eval(b"WuxianKit:Extension('codex').Code({ WuxianKitDB.ext.codex.chars['Forever|Wuxian Forever'] },"
                          b" false)").decode()
        self.assertNotIn("448", code)                                          # not in the code

    def test_inside_an_object_an_item_a_player(self):
        s = self.start()
        s.lua.execute(self.GIVER + b" function IsInInstance() return true, 'party' end"
                                   b" function GetInstanceInfo() return 'BRD', 'party', 1, '', 5, 0, false, 230 end"
                                   b" __qnpc, __qname, __qid = 'GameObject-0-1465-230-2105-175207-0000', 'Wanted', 4201")
        s.fire("QUEST_DETAIL")
        g = self.givers(s)[4201]
        self.assertEqual((g["obj"], g["inst"], g["name"]), (175207, 230, "Wanted"))
        for k in ("npc", "map", "x", "y"):
            self.assertNotIn(k, g)
        # an item starts it: the item kept (the quest frame talks to the player)
        s.lua.execute(b"__qnpc, __qname, __qid = 'Player-1-00000001', 'Wuxian', 4264")
        s.fire("QUEST_DETAIL", 11446)
        g = self.givers(s)[4264]
        self.assertEqual((g["item"], g["inst"]), (11446, 230))
        self.assertNotIn("npc", g)
        # a quest a player shared: nothing kept
        s.lua.execute(b"__qid = 4282")
        s.fire("QUEST_DETAIL")
        s.fire("QUEST_ACCEPTED", 4282)
        self.assertNotIn(4282, self.givers(s))
        # a secret GUID outside: no giver known, nothing kept
        s.lua.execute(b"function IsInInstance() return false, 'none' end __qnpc, __qid = '<secret>guid', 4299")
        s.fire("QUEST_DETAIL")
        self.assertNotIn(4299, self.givers(s))

    def test_two_thousand_at_most(self):
        s = self.start()
        s.lua.execute(self.GIVER + b" local g = WuxianKitDB.ext.codex.givers"
                                   b" for i = 1, 2000 do g[100000 + i] = { npc = 1, seen = i } end")
        s.fire("QUEST_DETAIL")
        g = self.givers(s)
        self.assertEqual(len(g), 2000)
        self.assertIn(4123, g)
        self.assertNotIn(100001, g)                                           # the oldest went
        s.fire("QUEST_DETAIL")                                                # the same quest again: nothing more goes
        self.assertIn(100002, self.givers(s))



@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Npcs(unittest.TestCase):
    """NPC: the NPCs the player deals with kept in codex.db.npcs[npc] (name, title, level, place, the quests it gives and
    takes, its shop), for the site's tools/ingame_givers.py; a line in the player's own chat for what is new"""

    # one NPC talked to: __unit (guid, name, level, sub: the tooltip's second line), a gossip (__avail, __active), a shop
    # (__shop: { link, price, stack, avail, cost = { { link, n } }, tip = { lines } }), the subzone __sub
    GAME = """
        __unit = { guid = 'Creature-0-1465-0-2105-226000-000043F59F', name = '达拉·白颚', level = 61, sub = '<军需官>' }
        __avail, __active, __sub, __qid, __shop, __repairs = {}, {}, '邪血伤痕', 0, {}, true
        local guid, name, level = UnitGUID, UnitName, UnitLevel
        local function npc(u) return (u == 'npc' or u == 'questnpc') and __unit end
        function UnitGUID(u) if npc(u) then return __unit.guid end return guid(u) end
        function UnitName(u) if npc(u) then return __unit.name end return name(u) end
        function UnitLevel(u) if npc(u) then return __unit.level end return level(u) end
        function CheckInteractDistance(u, n) return npc(u) and n == 3 or false end
        function GetSubZoneText() return __sub end
        function GetQuestID() return __qid end
        function GetBuildInfo() return '1.60.1', '71139', 'Nov 20 2026', 120005 end
        LEVEL, FACTION_ALLIANCE, FACTION_HORDE, PVP = 'Level', 'Alliance', 'Horde', 'PvP'
        FACTION_STANDING_LABEL3, FACTION_STANDING_LABEL6 = '不友好', '尊敬'
        table.insert(__factions, { name = '树皮地洞', factionID = 2747, reaction = 3, currentStanding = -2570 })
        C_GossipInfo = { GetAvailableQuests = function() return __avail end, GetActiveQuests = function() return __active end }
        C_TooltipInfo = {
          GetUnit = function(u)
            if not npc(u) then return nil end
            return { lines = { { leftText = __unit.name }, { leftText = __unit.sub or 'Level 61 Humanoid' },
              { leftText = 'Level 61 Humanoid' } } }
          end,
          GetMerchantItem = function(i)
            local lines = {}
            for _, t in ipairs(__shop[i] and __shop[i].tip or {}) do lines[#lines + 1] = { leftText = t } end
            return { lines = lines }
          end,
        }
        function GetMerchantNumItems() return #__shop end
        function GetMerchantItemLink(i) return __shop[i] and __shop[i].link end
        C_MerchantFrame = { GetItemInfo = function(i)
          local it = __shop[i]
          return it and { name = 'x', price = it.price, stackCount = it.stack, numAvailable = it.avail or -1,
            isPurchasable = true, hasExtendedCost = it.cost ~= nil }
        end }
        function GetMerchantItemCostInfo(i) return #(__shop[i] and __shop[i].cost or {}) end
        function GetMerchantItemCostItem(i, j)
          local c = __shop[i].cost[j]
          return 'texture', c[2], c[1], c[3]
        end
        function CanMerchantRepair() return __repairs end
    """.encode("utf-8")

    SHOP = """
        __shop = {
          { link = '|cffffffff|Hitem:2901::::::::60:::::::|h[矿工锄]|h|r', price = 10, stack = 1 },
          { link = '|Hitem:300100::::::::60:::::::|h[A]|h', price = 0, stack = 1,
            cost = { { '|cff0070dd|Hitem:263439::::::::60:::::::|h[徽记]|h|r', 5 } } },
          { link = '|Hitem:300101::::::::60:::::::|h[B]|h', price = 0, stack = 1,
            cost = { { '|cff00ff00|Hcurrency:1792:0|h[荣誉]|h|r', 250, '荣誉' } } },
          { link = '|Hitem:300102::::::::60:::::::|h[C]|h', price = 5000, stack = 5, avail = 3,
            tip = { 'C', '需要 树皮地洞 - 尊敬', '卖价：1银' } },
        }
    """.encode("utf-8")

    ID = 226000

    def start(self, locale="enUS"):
        s = Session(self, locale=locale)
        s.login()
        s.run(1)
        s.lua.execute(self.GAME)
        s.lua.execute(b"function print() error('print: forwarded beyond the chat frame') end")
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        self.addCleanup(lambda: self.assertEqual(py(s.g("__sent")), {}))             # nothing sent to any channel
        return s

    def npcs(self, s):
        return py(s.lua.eval(b"WuxianKitDB.ext.codex.npcs"))

    def npc(self, s, id=ID):
        return self.npcs(s).get(id)

    def test_a_gossip(self):
        """its gossip: the quests it gives and takes, its place, title, level and reach; met again, the quests add up"""
        s = self.start(locale="zhCN")
        s.lua.execute(b"__avail = { { title = 'A', questID = 92609 }, { title = 'B', questID = 92610 } }"
                      b" __active = { { title = 'C', questID = 94782, isComplete = true } }")
        s.fire("GOSSIP_SHOW")
        n = self.npc(s)
        self.assertEqual({k: n[k] for k in ("name", "sub", "level", "map", "x", "y", "area", "zone", "near", "build")},
                         {"name": "达拉·白颚", "sub": "军需官", "level": 61, "map": 2521, "x": 41.85, "y": 62.28,
                          "area": "邪血伤痕", "zone": "Zephyr Isle", "near": True, "build": "1.60.1.71139"})
        self.assertNotIn("inst", n)
        self.assertEqual((sorted(n["starts"]), sorted(n["ends"])), ([92609, 92610], [94782]))
        self.assertEqual(set(n["starts"].values()) | set(n["ends"].values()), {n["seen"]})
        self.assertIn("记下 达拉·白颚（接 2、交 1）", s.chat())
        lines = len(s.lines)
        s.run(5)
        s.fire("GOSSIP_SHOW")                                                # nothing new: nothing told
        self.assertEqual(len(s.lines), lines)
        self.assertGreater(self.npc(s)["seen"], n["seen"])
        # met again: no title now, a level not told as a number, no subzone; a new quest added, the old ones kept
        s.lua.execute(b"__unit.sub = nil __unit.level = -1 __sub = '' __avail = { { questID = 92611 } } __active = {}")
        s.fire("GOSSIP_SHOW")
        n2 = self.npc(s)
        for k in ("sub", "level", "area"):
            self.assertNotIn(k, n2)
        self.assertEqual((sorted(n2["starts"]), sorted(n2["ends"])), ([92609, 92610, 92611], [94782]))
        self.assertGreater(n2["starts"][92611], n["starts"][92609])
        self.assertIn("记下 达拉·白颚（接 3、交 1）", s.chat())
        # what the client does not tell (a secret level, no tooltip) is kept as it was
        s.lua.execute(b"__unit.level = '<secret>61' C_TooltipInfo.GetUnit = function() error('no') end")
        s.lua.execute(b"WuxianKitDB.ext.codex.npcs[226000].level, WuxianKitDB.ext.codex.npcs[226000].sub = 60, 'X'")
        s.fire("GOSSIP_SHOW")
        n3 = self.npc(s)
        self.assertEqual((n3["level"], n3["sub"]), (60, "X"))

    def test_the_title_line(self):
        """the tooltip's second line is the title only when it is not the level, faction or PvP line"""
        s = self.start()
        for sub, want in (("Level 61 Humanoid", None), ("Horde", None), ("PvP", None), ("Innkeeper", "Innkeeper")):
            s.lua.execute(f"WuxianKitDB.ext.codex.npcs = {{}} __unit.sub = {sub!r}".encode())
            s.fire("GOSSIP_SHOW")
            self.assertEqual(self.npc(s).get("sub"), want, sub)

    def test_quest_frames(self):
        """a quest's text: it gives the quest; its progress and its reward: it takes it; the greeting lists both"""
        s = self.start()
        s.lua.execute(b"__qid = 92609")
        s.fire("QUEST_DETAIL")
        self.assertEqual((list(self.npc(s)["starts"]), self.npc(s).get("ends")), ([92609], None))
        self.assertIn("kept 达拉·白颚 (gives 1)", s.chat())
        s.lua.execute(b"__qid = 94782")
        s.fire("QUEST_PROGRESS")
        s.lua.execute(b"__qid = 94783")
        s.fire("QUEST_COMPLETE")
        self.assertEqual(sorted(self.npc(s)["ends"]), [94782, 94783])
        self.assertIn("kept 达拉·白颚 (gives 1, takes 2)", s.chat())
        # the greeting (several quests): the available by GetAvailableQuestInfo's questID, the active by
        # GetActiveQuestID, else by its title in the quest log
        s.lua.execute(b"function GetNumAvailableQuests() return 2 end"
                      b" function GetAvailableQuestInfo(i) return false, 0, false, false, ({ 92620, nil })[i] end"
                      b" function GetNumActiveQuests() return 2 end"
                      b" function GetActiveQuestID(i) if i == 1 then return 94790 end end"
                      b" function GetActiveTitle(i) return ({ 'X', 'A Letter' })[i] end")
        s.fire("QUEST_GREETING")
        n = self.npc(s)
        self.assertEqual((sorted(n["starts"]), sorted(n["ends"])), ([92609, 92620], [3002, 94782, 94783, 94790]))
        # the giver of the quest shown is still kept as before
        self.assertEqual(py(s.lua.eval(b"WuxianKitDB.ext.codex.givers"))[92609]["npc"], self.ID)

    def test_a_shop(self):
        """its shop: money, items, a currency, a limited one, a reputation asked; repairs; the player's standing"""
        s = self.start(locale="zhCN")
        s.lua.execute(self.SHOP)
        s.fire("MERCHANT_SHOW")
        self.assertIsNone(self.npc(s).get("shop"))                         # read 0.3 s later
        s.run(0.5)
        shop = self.npc(s)["shop"]
        self.assertTrue(shop["repairs"])
        self.assertEqual(shop["items"], [
            {"item": 2901, "copper": 10, "stack": 1},
            {"item": 300100, "copper": 0, "stack": 1, "cost": [{"item": 263439, "n": 5}]},
            {"item": 300101, "copper": 0, "stack": 1, "cost": [{"currency": 1792, "n": 250}]},
            {"item": 300102, "copper": 5000, "stack": 5, "limited": 3, "rep": {"faction": "树皮地洞", "standing": "尊敬"}},
        ])
        self.assertEqual(shop["standing"], {"faction": 2747, "name": "树皮地洞", "standing": "不友好", "value": -2570})
        self.assertEqual(self.npc(s)["near"], True)
        self.assertEqual(s.chat().count("记下 达拉·白颚（商店 4 件）"), 1)
        # bought one of the limited: read again (throttled), kept, not told
        lines = len(s.lines)
        s.lua.execute(b"__shop[4].avail = 2")
        for _ in range(4):
            s.fire("MERCHANT_UPDATE")
        s.run(0.5)
        self.assertEqual(self.npc(s)["shop"]["items"][3]["limited"], 2)
        self.assertEqual(len(s.lines), lines)
        s.fire("MERCHANT_CLOSED")
        # opened again, the same: not told; another list: the whole shop replaced, told
        s.fire("MERCHANT_SHOW")
        s.run(0.5)
        self.assertEqual(len(s.lines), lines)
        s.fire("MERCHANT_CLOSED")
        s.lua.execute("__shop = { { link = '|Hitem:159:::|h[水]|h', price = 25, stack = 5 } } __repairs = false".encode())
        s.fire("MERCHANT_SHOW")
        s.run(0.5)
        shop = self.npc(s)["shop"]
        self.assertEqual(shop["items"], [{"item": 159, "copper": 25, "stack": 5}])
        self.assertNotIn("repairs", shop)
        self.assertNotIn("standing", shop)
        self.assertIn("记下 达拉·白颚（商店 1 件）", s.chat())
        # closed before the read: nothing read
        s.fire("MERCHANT_CLOSED")
        s.lua.execute(b"__shop = {}")
        s.fire("MERCHANT_SHOW")
        s.fire("MERCHANT_CLOSED")
        s.run(0.5)
        self.assertEqual(len(self.npc(s)["shop"]["items"]), 1)

    def test_a_shop_not_loaded_yet(self):
        """an item with no link yet: read again a second later; told once, when whole"""
        s = self.start()
        s.lua.execute(self.SHOP + b" __link2 = __shop[2].link __shop[2].link = nil")
        s.fire("MERCHANT_SHOW")
        s.run(0.5)
        self.assertEqual([i["item"] for i in self.npc(s)["shop"]["items"]], [2901, 300101, 300102])  # for now
        self.assertNotIn("shop", s.chat())
        s.lua.execute(b"__shop[2].link = __link2")
        s.run(1.2)
        self.assertEqual([i["item"] for i in self.npc(s)["shop"]["items"]], [2901, 300100, 300101, 300102])
        self.assertEqual(s.chat().count("(shop 4 items)"), 1)

    def test_the_older_merchant_call(self):
        """no C_MerchantFrame.GetItemInfo: GetMerchantItemInfo"""
        s = self.start()
        s.lua.execute(b"C_MerchantFrame = nil __shop = { { link = '|Hitem:2901:::|h[x]|h' } }"
                      b" function GetMerchantItemInfo(i) return 'x', 1, 12, 1, 4, true, true, false end")
        s.fire("MERCHANT_SHOW")
        s.run(0.5)
        self.assertEqual(self.npc(s)["shop"]["items"], [{"item": 2901, "copper": 12, "stack": 1, "limited": 4}])

    def test_the_clients_reputation_line(self):
        """the reputation line as the client words it (ITEM_REQ_REPUTATION); a faction not listed: its name only"""
        s = self.start()
        s.lua.execute(b"ITEM_REQ_REPUTATION, FACTION_STANDING_LABEL6 = 'Requires %s - %s', 'Honored'"
                      b" __shop = { { link = '|Hitem:2901:::|h[x]|h', price = 1, stack = 1,"
                      b"   tip = { 'x', 'Requires Timbermaw Hold - Honored' } } }")
        s.fire("MERCHANT_SHOW")
        s.run(0.5)
        shop = self.npc(s)["shop"]
        self.assertEqual(shop["items"][0]["rep"], {"faction": "Timbermaw Hold", "standing": "Honored"})
        self.assertEqual(shop["standing"], {"name": "Timbermaw Hold"})

    def test_inside_an_instance(self):
        s = self.start()
        s.lua.execute(b"function IsInInstance() return true, 'party' end"
                      b" function GetInstanceInfo() return 'BRD', 'party', 1, '', 5, 0, false, 230 end")
        s.fire("GOSSIP_SHOW")
        n = self.npc(s)
        self.assertEqual(n["inst"], 230)
        for k in ("map", "x", "y"):
            self.assertNotIn(k, n)
        s.lua.execute(b"function IsInInstance() return false, 'none' end")              # met again outside
        s.fire("GOSSIP_SHOW")
        n = self.npc(s)
        self.assertEqual((n["map"], n["x"]), (2521, 41.85))
        self.assertNotIn("inst", n)

    def test_not_kept(self):
        """a player, a game object, no GUID, a secret GUID, in combat: nothing kept, nothing told"""
        s = self.start()
        s.lua.execute(self.SHOP)
        for guid in ("Player-1-00000002", "GameObject-0-1465-0-2105-175207-0000", "<secret>guid"):
            s.lua.execute(f"__unit.guid = {guid!r} __qid = 4123".encode())
            for event in ("GOSSIP_SHOW", "QUEST_GREETING", "QUEST_DETAIL", "QUEST_COMPLETE", "MERCHANT_SHOW"):
                s.fire(event)
            s.run(0.5)
        s.lua.execute(b"__unit = nil")
        s.fire("GOSSIP_SHOW")
        s.lua.execute(b"__unit = { guid = 'Creature-0-1465-0-2105-226000-000043F59F', name = 'X' }")
        s.g("__combat")(True)
        s.fire("GOSSIP_SHOW")
        s.fire("MERCHANT_SHOW")
        s.run(0.5)
        self.assertEqual(self.npcs(s), {})
        self.assertNotIn("kept", s.chat())
        # opened before the fight, read after it
        s.g("__combat")(False)
        s.fire("MERCHANT_SHOW")
        s.g("__combat")(True)
        s.run(0.5)
        self.assertNotIn("shop", self.npc(s))
        s.g("__combat")(False)
        s.run(1.2)
        self.assertEqual(len(self.npc(s)["shop"]["items"]), 4)

    def test_two_thousand_at_most(self):
        s = self.start()
        s.lua.execute(b"local all = WuxianKitDB.ext.codex.npcs for i = 1, 2000 do all[i] = { name = 'n', seen = i } end")
        s.fire("GOSSIP_SHOW")
        n = self.npcs(s)
        self.assertEqual(len(n), 2000)
        self.assertIn(self.ID, n)
        self.assertNotIn(1, n)                                               # the oldest went
        s.fire("GOSSIP_SHOW")                                                # the same NPC again: nothing more goes
        self.assertIn(2, self.npcs(s))

    def test_the_note_turned_off(self):
        """the option npcNote (codex.db.npcNote): off, nothing told (still kept); kept across a reload"""
        s = self.start()
        self.assertIs(s.lua.eval(b"WuxianKit:Extension('codex'):Get('npcNote')"), True)
        s.ns[b"SetOption"](s.ns[b"extensions"][b"codex"], b"npcNote", False)
        self.assertIs(s.lua.eval(b"WuxianKitDB.ext.codex.npcNote"), False)
        s.lua.execute(self.SHOP + b" __avail = { { questID = 92609 } }")
        s.fire("GOSSIP_SHOW")
        s.fire("MERCHANT_SHOW")
        s.run(0.5)
        self.assertEqual((list(self.npc(s)["starts"]), len(self.npc(s)["shop"]["items"])), ([92609], 4))
        self.assertNotIn("kept", s.chat())
        s2 = s.reload()
        s2.login()
        self.assertIs(s2.lua.eval(b"WuxianKit:Extension('codex'):Get('npcNote')"), False)
        self.assertIn(self.ID, py(s2.lua.eval(b"WuxianKitDB.ext.codex.npcs")))
        self.assertEqual(s2.errors(), [])


def generator():
    spec = importlib.util.spec_from_file_location("codex_secrets", REPO / "tools" / "codex_secrets.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SecretsList(unittest.TestCase):
    """tools/codex_secrets.py: Secrets.lua from the site's data/secrets.json (its track_ids)"""

    def test_from_track_ids(self):
        tool = generator()
        data = {"build": "1.60.1.71139", "entries": [],
                "track_ids": {"q": [92460, 82062, 82062], "i": list(range(300011, 299999, -1))}}
        text = tool.render(data)
        self.assertTrue(text.startswith("-- 生成，勿手改"))
        self.assertIn('\tstamp = "1.60.1.71139",\n\tq = { 82062, 92460 },\n', text)
        self.assertIn("\ti = {\n\t\t300000, 300001, 300002, 300003, 300004, 300005, 300006, 300007, 300008, 300009,\n"
                      "\t\t300010, 300011,\n\t},\n", text)
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / "secrets.json", Path(tmp) / "Secrets.lua"
            src.write_text(json.dumps(data), encoding="utf-8")
            with mock.patch("sys.argv", ["codex_secrets.py", str(src), "--out", str(out)]), mock.patch("sys.stdout"):
                self.assertEqual(tool.main(), 0)
            self.assertEqual(out.read_bytes(), text.encode("utf-8"))
            src.write_text(json.dumps({"build": "1.60.1.71139", "entries": []}), encoding="utf-8")
            with mock.patch("sys.argv", ["codex_secrets.py", str(src), "--out", str(out)]), mock.patch("sys.stderr"):
                self.assertEqual(tool.main(), 1)                             # older than 第二批: no track_ids
        for bad in ({"q": [1], "i": ["2"]}, {"q": [0], "i": []}, {"q": [True], "i": []}, {"q": [1]}):
            with self.assertRaises(ValueError):
                tool.render({"build": "x", "track_ids": bad})

    @unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
    def test_the_list_in_the_addon(self):
        """the Secrets.lua that ships: loaded after Codex.lua, its ids ascending"""
        s = Session(self)
        s.login()
        got = py(s.lua.eval(b"WuxianKit:Extension('codex').secrets"))
        self.assertRegex(got["stamp"], r"^\d+\.\d+\.\d+\.\d+$")
        for kind in ("q", "i"):
            self.assertEqual(got[kind], sorted(set(got[kind])))
            self.assertTrue(all(isinstance(x, int) and x > 0 for x in got[kind]))
        self.assertEqual(s.errors(), [])


def quests_generator():
    spec = importlib.util.spec_from_file_location("codex_quests", REPO / "tools" / "codex_quests.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class QuestsList(unittest.TestCase):
    """tools/codex_quests.py: Quests.lua from the site's data/inst_quests.json (its track_ids.q)"""

    def test_from_track_ids(self):
        tool = quests_generator()
        data = {"build": "1.60.1.71139", "instances": {}, "track_ids": {"q": [4241, 4123, 4123]}}
        text = tool.render(data)
        self.assertTrue(text.startswith("-- 生成，勿手改"))
        self.assertIn('codex.quests = {\n\tstamp = "1.60.1.71139",\n\tq = { 4123, 4241 },\n}\n', text)
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / "inst_quests.json", Path(tmp) / "Quests.lua"
            src.write_text(json.dumps(data), encoding="utf-8")
            with mock.patch("sys.argv", ["codex_quests.py", str(src), "--out", str(out)]), mock.patch("sys.stdout"):
                self.assertEqual(tool.main(), 0)
            self.assertEqual(out.read_bytes(), text.encode("utf-8"))
            src.write_text(json.dumps({"build": "1.60.1.71139"}), encoding="utf-8")
            with mock.patch("sys.argv", ["codex_quests.py", str(src), "--out", str(out)]), mock.patch("sys.stderr"):
                self.assertEqual(tool.main(), 1)
        for bad in ({"q": ["1"]}, {"q": [0]}, {}):
            with self.assertRaises(ValueError):
                tool.render({"build": "x", "track_ids": bad})

    @unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
    def test_the_list_in_the_addon(self):
        """the Quests.lua that ships: loaded after Codex.lua, its ids ascending"""
        s = Session(self)
        s.login()
        got = py(s.lua.eval(b"WuxianKit:Extension('codex').quests"))
        self.assertRegex(got["stamp"], r"^\d+\.\d+\.\d+\.\d+$")
        self.assertEqual(got["q"], sorted(set(got["q"])))
        self.assertTrue(got["q"] and all(isinstance(x, int) and x > 0 for x in got["q"]))
        self.assertEqual(s.errors(), [])


if __name__ == "__main__":
    unittest.main()
