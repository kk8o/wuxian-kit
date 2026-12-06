"""Long answers paged (exchange-audit §6.2): WoWBridge answers a call whose JSON is more than 256 KB with an error
instead, so the capabilities that hand out lists stop at `limit` items or about 192 KB (ns.Pager, Bridge.lua) and say
more = true. guide.changes and lab.state.changes: seq is the last item's, read on with since = seq: nothing lost,
nothing twice, lost counted once; guide.reviews: marks numbered (id), since and last; guide.tree: the windows that did
not fit named in cut. Not cut, every answer is as before (no more, seq the last)."""
import json
import unittest

from kitmock import Session, lupa, py
from test_guide_changes import SETUP as CHANGES_SETUP
from test_guide_tree import SETUP as TREE_SETUP
from test_state_out import SETUP as STATE_SETUP

WIRE_MOST = 256 * 1024


def wire(answer):
    """about the bytes of an answer as WoWBridge's JSON writes it"""
    return len(json.dumps(answer, ensure_ascii=False, separators=(",", ":")).encode())


class Base(unittest.TestCase):
    def lua(self, s, code):
        return py(s.lua.eval(code.encode()))

    def call(self, s, cap, args="{}"):
        s.lua.execute(f"__answer = WuxianKit:Call({cap!r}, {args})".encode())
        return py(s.g("__answer"))

    def fails(self, s, code):
        ok, err = s.lua.eval(f"pcall(function() {code} end)".encode())
        self.assertFalse(ok, code)
        return err.decode()

    def read_on(self, s, cap, since, extra="", key="seq", cursor="since"):
        """every page from since on: (the pages, every item in order)"""
        pages, items = [], []
        for _ in range(100):
            page = self.call(s, cap, f"{{ {cursor} = {since}{extra} }}")
            pages.append(page)
            got = page.get("items", page.get("reviews")) or []
            items += got
            if not page.get("more"):
                return pages, items
            self.assertTrue(got, "a page that says more gives at least one")
            self.assertLess(wire(page), WIRE_MOST)
            since = page[key]
        self.fail("never ended")


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class GuideChanges(Base):
    def start(self):
        s = Session(self)
        s.lua.execute(CHANGES_SETUP)
        s.lua.globals()[b"__ns"] = s.ns
        s.lua.execute(b"T:On('*', function() end)")          # an app hears ui:*: the stream records
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def test_limit_reads_on_without_loss_or_repeat(self):
        s = self.start()
        base = self.lua(s, "T.seq")
        s.lua.execute(b"for i = 1, 25 do T:Push('menu', false, { open = i }) end")
        last = self.lua(s, "T.seq")
        first = self.call(s, "guide.changes", f"{{ since = {base}, limit = 10 }}")
        self.assertEqual((len(first["items"]), first["more"], first["seq"]), (10, True, first["items"][-1]["seq"]))
        pages, items = self.read_on(s, "guide.changes", base, ", limit = 10")
        self.assertEqual([len(p["items"]) for p in pages], [10, 10, 5])
        self.assertEqual([i["seq"] for i in items], list(range(base + 1, last + 1)))     # every one, once, in order
        self.assertEqual(([i["to"]["open"] for i in items]), list(range(1, 26)))
        self.assertEqual((pages[-1]["seq"], "more" in pages[-1]), (last, False))          # the end: as before
        # only some slots: the pages hold those alone, seq the last of them
        base = self.lua(s, "T.seq")
        s.lua.execute(b"for i = 1, 7 do T:Note('message', { level = 'info', text = 'm' .. i }) "
                      b"T:Push('menu', false, { open = i }) end")
        pages, items = self.read_on(s, "guide.changes", base, ", slots = { 'message' }, limit = 3")
        self.assertEqual([i["text"] for i in items], [f"m{i}" for i in range(1, 8)])
        self.assertEqual(pages[0]["seq"], items[2]["seq"])
        # a limit past what there is: not cut
        got = self.call(s, "guide.changes", f"{{ since = {base}, limit = 500 }}")
        self.assertEqual((len(got["items"]), "more" in got, got["seq"]), (14, False, self.lua(s, "T.seq")))
        got = self.call(s, "guide.changes", f"{{ since = {base}, limit = 100000 }}")     # (at most the ring)
        self.assertEqual(len(got["items"]), 14)
        for bad in ("0", "-1", "0.5"):
            self.assertIn("limit is a count", self.fails(s, f"WuxianKit:Call('guide.changes', {{ limit = {bad} }})"))

    def test_the_bytes_stop_an_answer(self):
        s = self.start()
        base = self.lua(s, "T.seq")
        s.lua.execute(b"for i = 1, 300 do T:Note('message', { level = 'info', text = i .. string.rep('x', 1000) }) end")
        first = self.call(s, "guide.changes", f"{{ since = {base} }}")
        self.assertTrue(first["more"])
        self.assertLess(len(first["items"]), 300)
        self.assertLess(wire(first), WIRE_MOST)
        self.assertGreater(wire(first), 150 * 1024)                                     # (stopped near the budget)
        self.assertEqual(first["seq"], first["items"][-1]["seq"])
        pages, items = self.read_on(s, "guide.changes", base)
        self.assertEqual(len(pages), 2)
        self.assertEqual([int(i["text"][:-1000]) for i in items], list(range(1, 301)))
        self.assertNotIn("more", pages[-1])

    def test_not_cut_the_answer_is_as_before(self):
        s = self.start()
        base = self.lua(s, "T.seq")
        s.lua.execute(b"T:Push('menu', false, { open = true }) T:Note('message', { level = 'info', text = 'hi' })")
        got = self.call(s, "guide.changes", f"{{ since = {base} }}")
        self.assertEqual(sorted(got), ["epoch", "items", "seq"])
        self.assertEqual(got["seq"], self.lua(s, "T.seq"))
        # the Lua call without a pager: no end, as before
        s.lua.execute(b"for i = 1, 300 do T:Note('message', { level = 'info', text = string.rep('x', 1000) }) end")
        self.assertEqual(self.lua(s, f"#T:Changes({base}).items"), 302)
        self.assertIsNone(self.lua(s, f"T:Changes({base}).more"))

    def test_what_is_lost_is_told_once(self):
        s = self.start()
        base = self.lua(s, "T.seq")
        s.lua.execute(b"for i = 1, 4 do T:Push('menu', false, { open = i }) end T.Unrecorded() "
                      b"for i = 5, 8 do T:Push('menu', false, { open = i }) end T.Told() T.Unrecorded() T.Unrecorded() "
                      b"for i = 9, 12 do T:Push('menu', false, { open = i }) end")
        whole = self.call(s, "guide.changes", f"{{ since = {base} }}")
        self.assertEqual(whole["lost"], 3)
        pages, items = self.read_on(s, "guide.changes", base, ", limit = 3")
        self.assertEqual([p.get("lost", 0) for p in pages], [0, 1, 2, 0])                 # each where it was
        self.assertEqual(len(items), 12)
        # pushed out of the ring: told on the first page alone
        s.lua.execute(b"for i = 1, 520 do T:Push('menu', false, { open = i }) end")
        whole = self.call(s, "guide.changes", "{ since = 0 }")
        pages, items = self.read_on(s, "guide.changes", 0, ", limit = 200")
        self.assertEqual(sum(p.get("lost", 0) for p in pages), whole["lost"])
        self.assertEqual(pages[0]["lost"], whole["lost"])
        self.assertEqual(len(items), 500)


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Reviews(Base):
    start = GuideChanges.start

    def test_marks_are_numbered_and_read_since(self):
        s = self.start()
        self.assertEqual(self.call(s, "guide.reviews"), {"count": 0, "reviews": {}})
        s.lua.execute(b"for i = 1, 5 do T:Review('late') end")
        got = self.call(s, "guide.reviews")
        ids = [r["id"] for r in got["reviews"]]
        self.assertEqual((sorted(got), ids), (["count", "reviews"], list(range(ids[0], ids[0] + 5))))
        got = self.call(s, "guide.reviews", f"{{ since = {ids[2]} }}")
        self.assertEqual(([r["id"] for r in got["reviews"]], got["count"]), (ids[3:], 5))
        self.assertEqual(self.call(s, "guide.reviews", f"{{ since = {ids[-1]} }}")["reviews"], {})
        pages, marks = self.read_on(s, "guide.reviews", 0, ", limit = 2", key="last")
        self.assertEqual(([r["id"] for r in marks], [len(p["reviews"]) for p in pages]), (ids, [2, 2, 1]))
        self.assertEqual((pages[0]["last"], "last" in pages[-1]), (ids[1], False))
        # cleared: the numbers go on (a reader's since still means after)
        s.lua.execute(b"T:ClearReviews() T:Review('wrong')")
        self.assertEqual([r["id"] for r in self.call(s, "guide.reviews", f"{{ since = {ids[-1]} }}")["reviews"]],
                         [ids[-1] + 1])
        # marks kept before they had numbers: numbered in order
        s.lua.execute(b"local db = __ns.extensions.guide.db db.reviewsN = nil "
                      b"db.reviews = { { kind = 'late', seq = 1, at = 0, state = {} }, { kind = 'missed', seq = 2, at = 0, state = {} } }")
        self.assertEqual([r["id"] for r in self.call(s, "guide.reviews")["reviews"]], [1, 2])
        self.assertEqual(self.lua(s, "T:Review('late').id"), 3)

    def test_the_bytes_stop_an_answer(self):
        s = self.start()
        s.lua.execute(b"T.state.tooltip = false T.state.windows = {} "
                      b"for i = 1, 60 do T:Review('missed', nil, i .. string.rep('x', 8000)) end")
        kept = self.lua(s, "#T:Reviews()")
        first = self.call(s, "guide.reviews")
        self.assertTrue(first["more"])
        self.assertEqual(first["last"], first["reviews"][-1]["id"])
        self.assertLess(wire(first), WIRE_MOST)
        pages, marks = self.read_on(s, "guide.reviews", 0, key="last")
        self.assertEqual(len(marks), kept)
        self.assertEqual(len({m["id"] for m in marks}), kept)
        self.assertEqual([m["id"] for m in marks], sorted(m["id"] for m in marks))


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class StateChanges(Base):
    def start(self):
        s = Session(self, lab=("state",))
        s.login()
        s.run(1)
        s.lua.execute(STATE_SETUP, s.ns)
        s.run(0.1)
        s.lua.execute(b"call('lab.state.watch', { prefixes = { 'demo' } })")
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def test_limit_reads_on_without_loss_or_repeat(self):
        s = self.start()
        base = self.lua(s, "S.seq")
        s.lua.execute(b"for i = 1, 25 do p:Set('n', i, 'x') end")
        pages, items = self.read_on(s, "lab.state.changes", base, ", prefixes = { 'demo' }, limit = 10")
        self.assertEqual([len(p["items"]) for p in pages], [10, 10, 5])
        self.assertEqual([i["to"] for i in items], list(range(1, 26)))
        self.assertEqual(len({i["seq"] for i in items}), 25)
        self.assertEqual(pages[0]["seq"], pages[0]["items"][-1]["seq"])
        self.assertEqual((pages[-1]["seq"], "more" in pages[-1]), (self.lua(s, "S.seq"), False))
        got = self.call(s, "lab.state.changes", f"{{ since = {base} }}")                  # not cut: as before
        self.assertEqual(sorted(got), ["epoch", "items", "seq"])
        self.assertIn("limit is a count", self.fails(s, "call('lab.state.changes', { limit = 0 })"))
        self.assertIsNone(self.lua(s, f"S:Changes({base}).more"))                         # the Lua call: no end

    def test_the_bytes_stop_an_answer(self):
        s = self.start()
        base = self.lua(s, "S.seq")
        s.lua.execute(b"for i = 1, 300 do p:Set('big.k' .. i, i .. string.rep('x', 1000), 'x') end")
        first = self.call(s, "lab.state.changes", f"{{ since = {base} }}")
        self.assertTrue(first["more"])
        self.assertLess(wire(first), WIRE_MOST)
        pages, items = self.read_on(s, "lab.state.changes", base)
        self.assertEqual([int(i["to"][:-1000]) for i in items], list(range(1, 301)))

    def test_what_is_lost_is_told_once(self):
        s = self.start()
        base = self.lua(s, "S.seq")
        s.lua.execute(b"for i = 1, 4 do p:Set('n', i, 'x') end "
                      b"call('lab.state.watch', { prefixes = { 'demo' }, seconds = 0 }) "
                      b"p:Set('s', 'a', 'x') p:Set('s', 'b', 'x') "
                      b"call('lab.state.watch', { prefixes = { 'demo' } }) "
                      b"for i = 5, 8 do p:Set('n', i, 'x') end")
        whole = self.call(s, "lab.state.changes", f"{{ since = {base}, prefixes = {{ 'demo' }} }}")
        self.assertGreater(whole.get("lost", 0), 0)
        pages, items = self.read_on(s, "lab.state.changes", base, ", prefixes = { 'demo' }, limit = 3")
        self.assertEqual(sum(p.get("lost", 0) for p in pages), whole["lost"])
        self.assertEqual([i["to"] for i in items], list(range(1, 9)))
        self.assertEqual(pages[0].get("lost", 0), 0)                                     # (lost after the 4th)


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Tree(Base):
    def start(self):
        s = Session(self)
        s.lua.execute(TREE_SETUP)
        s.lua.globals()[b"__ns"] = s.ns
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def test_windows_past_the_budget_are_named(self):
        s = self.start()
        s.lua.execute(b"UIPanelWindows.OtherWindow = {} OtherWindow:Show()")
        s.run(0.1)
        whole = self.call(s, "guide.tree", "{ full = true }")
        self.assertEqual([w["name"] for w in whole["windows"]], ["OtherWindow", "TestPanel"])
        self.assertNotIn("more", whole)
        self.assertNotIn("cut", whole)
        s.lua.execute(b"__ns.ANSWER_BYTES = 10")                                        # (the first always goes)
        got = self.call(s, "guide.tree", "{ full = true }")
        self.assertEqual(([w["name"] for w in got["windows"]], got["more"], got["cut"]),
                         (["OtherWindow"], True, ["TestPanel"]))
        alone = self.call(s, "guide.tree", "{ full = true, window = 'TestPanel' }")
        self.assertEqual(alone["windows"], whole["windows"][1:])
        self.assertNotIn("cut", alone)
        # a menu goes first, then the windows
        s.lua.execute(b"__menu = place(CreateFrame('Frame', nil, nil), 500, 500, 120, 80) __menu:Show()")
        got = self.call(s, "guide.tree", "{ full = true }")
        self.assertEqual((got["menu"]["name"], got["windows"], got["cut"]), ("menu", {}, ["OtherWindow", "TestPanel"]))

    def test_a_real_answer_stays_under_the_limit(self):
        s = self.start()
        s.lua.execute(b"""
            for w = 1, 3 do
                local f = place(CreateFrame("Frame", "BigWindow" .. w, UIParent), 50 * w, 100, 600, 500)
                f:EnableMouse(true)
                for i = 1, 400 do
                    local b = place(CreateFrame("Button", "BigWindow" .. w .. "Button" .. i, f), 60 * w, 110, 40, 20)
                    b:SetText(i .. string.rep("y", 300))
                end
                UIPanelWindows["BigWindow" .. w] = {}
                f:Show()
            end
        """)
        s.run(0.1)
        got = self.call(s, "guide.tree", "{ full = true, limit = 400 }")
        self.assertLess(wire(got), WIRE_MOST)
        self.assertTrue(got.get("more"))
        names = [w["name"] for w in got["windows"]] + got["cut"]
        self.assertEqual(sorted(n for n in names if n.startswith("BigWindow")), ["BigWindow1", "BigWindow2", "BigWindow3"])


if __name__ == "__main__":
    unittest.main()
