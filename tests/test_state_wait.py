"""Waits and watches over the state tree (Core/State/Wait.lua) under Lua 5.1 in the mock client: a wait that ends at
once, by a later record, at its timeout, by its fail condition; opts.since (the records after it judged as if the wait
had begun then; what is lost); signals sampled only while someone waits; the cells recorded only that long; watches
(the truth as it changes, edge tests told each time); each record judged with the state as it left it; providers
registered anew, extensions going off, stale cells and cells that settle."""
import unittest

from kitmock import Session, lupa, py

SETUP = rb"""
local ns = ...
S, Clock, Cond, NS = ns.State, ns.Clock, ns.Cond, ns
demo = WuxianKit:Extension("demo", { title = "Demo" })
hooks, got, seen = {}, {}, {}
SHAPE = {
	n = "number", s = "string", b = "boolean", t = "table", msg = "note",
	["w.*.open"] = "boolean", ["w.*.state.*"] = "table",
	hover = { type = "table", settle = 0.15 },
}
SPEC = {
	title = "Demo", shape = SHAPE,
	on = function(ext, sub, path) hooks[#hooks + 1] = "on:" .. sub end,
	off = function(ext, sub, path) hooks[#hooks + 1] = "off:" .. sub end,
}
p = demo:Provide("demo", SPEC)
reads, facing = 0, 1.5
function signals() p:Signal("facing", { read = function() reads = reads + 1 return facing end }) end
signals()
OPEN = { "demo.w.Mail.open", eq = true }
RED = { "demo.msg", note = { level = "error" } }
-- a result as plain data (its record: what matters of it)
function plain(r)
	local rec = r.rec
	return { ok = r.ok, id = r.id, seq = r.seq, timeout = r.timeout, lost = r.lost,
		rec = rec and { seq = rec.seq, path = rec.path, to = rec.to, gone = rec.gone, note = rec.note, by = rec.by } or nil }
end
-- a wait whose result goes into got
function wait(cond, seconds, opts)
	local id, ended, r = S:Wait(cond, seconds, function(r) got[#got + 1] = plain(r) end, opts)
	return { id = id, ended = ended, r = r and plain(r) or nil }
end
-- a watch whose tellings go into seen (or into): { holds, the record's seq, its path }
function watch(cond, into)
	into = into or seen
	local token, holds = S:Watch(cond, function(holds, rec)
		into[#into + 1] = { holds, rec and rec.seq or false, rec and rec.path or false }
	end)
	return { token = token, holds = holds }
end
function fails(fn, ...)
	local ok, err = pcall(fn, ...)
	return not ok and tostring(err) or false
end
-- (the guide's view hears the ui branch from the login, passive: the subscribers there before the tests' own)
BASE_SUBS = #S.subs
function idle() return next(S.wants) == nil and next(S.waits) == nil and next(S.watchers) == nil and #S.subs == BASE_SUBS end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class StateWait(unittest.TestCase):
    def start(self, errors=0):
        s = Session(self)
        s.login()
        s.run(1)
        s.lua.execute(SETUP, s.ns)
        s.run(0.1)                                         # (an extension defined after the login goes on a frame later)
        self.addCleanup(lambda: self.assertEqual(len(s.errors()), errors, s.errors()))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def take(self, s, name="got"):
        """what came since the last look"""
        got = self.get(s, name) or []
        self.do(s, f"for i = #{name}, 1, -1 do {name}[i] = nil end")
        return got

    # ------------------------------------------------------------------------------------------------ waits

    def test_ends_at_once_when_it_holds(self):
        s = self.start()
        self.do(s, "p:Set('n', 5, 'a') w = wait({ 'demo.n', eq = 5 })")
        seq = self.get(s, "S.seq")
        self.assertEqual(self.get(s, "w"), {"id": 1, "ended": True, "r": {"ok": True, "id": 1, "seq": seq}})
        self.assertEqual(self.take(s), [{"ok": True, "id": 1, "seq": seq}])         # fn was called before Wait returned
        self.assertEqual(self.take(s, "hooks"), [])                                 # nothing was subscribed for it
        self.assertEqual((self.get(s, "S:Waits()"), self.get(s, "Clock:Count()"), self.get(s, "idle()")), ({}, 0, True))
        self.assertEqual(self.get(s, "(function() local id, ended, r = S:Wait({ 'demo.n', gt = 1 }) return { id, ended, r.ok } end)()"),
                         [2, True, True])                                           # fn is not needed
        # an edge test never holds by the state alone: it waits for a record
        self.do(s, "w = wait({ 'demo.n', changed = true }, 5)")
        self.assertEqual(self.get(s, "w"), {"id": 3, "ended": False})
        self.do(s, "p:Set('n', 5, 'a')")                                            # the value there: no record
        self.assertEqual(self.take(s), [])
        self.do(s, "p:Set('n', 6, 'again')")
        self.assertEqual(self.take(s), [{"ok": True, "id": 3, "seq": seq + 1,
                                         "rec": {"seq": seq + 1, "path": "demo.n", "to": 6, "by": "again"}}])
        self.assertTrue(self.get(s, "idle()"))

    def test_ends_by_the_record_that_makes_it_hold(self):
        s = self.start()
        self.do(s, "w = wait(OPEN, 5, { who = 'test' }) open = p:Cell('w.Mail.open')")
        self.assertEqual(self.get(s, "w"), {"id": 1, "ended": False})
        self.assertEqual(self.take(s, "hooks"), ["on:w.Mail.open"])                 # its cell is wanted: the provider hears
        self.assertTrue(self.get(s, "open:Wanted()"))                               # and recorded while it waits
        self.assertFalse(self.get(s, "p:Cell('n'):Wanted()"))
        self.assertEqual(self.get(s, "S:Waits()"), [{"id": 1, "cond": {1: "demo.w.Mail.open", "eq": True}, "waited": 0,
                                                     "timeout": 5, "who": "test"}])
        self.assertTrue(self.get(s, "S:Waits()[1].cond ~= OPEN"))                   # a copy
        s.run(1.2)
        self.assertEqual(self.get(s, "S:Waits()[1].waited"), 1.2)
        self.do(s, "p:Set('n', 1, 'a') open:Set(false, 'a')")
        self.assertEqual(self.take(s), [])
        self.do(s, """
            S:Wait(OPEN, 5, function(r)                              -- the write is done when fn runs
                at = { S:Get("demo.w.Mail.open"), S.seq == r.rec.seq, S:Changes(r.rec.seq - 1).items[1] == r.rec, returned }
            end)
            returned = false
            open:Set(true, "MAIL_SHOW")
            returned = true
        """)
        seq = self.get(s, "S.seq")
        self.assertEqual(self.take(s), [{"ok": True, "id": 1, "seq": seq,
                                         "rec": {"seq": seq, "path": "demo.w.Mail.open", "to": True, "by": "MAIL_SHOW"}}])
        self.assertEqual(self.get(s, "at"), [True, True, True, False])              # in the telling, before Set returned
        self.assertEqual(self.take(s, "hooks"), ["off:w.Mail.open"])                # nobody wants it any more
        self.assertFalse(self.get(s, "open:Wanted()"))
        self.assertEqual((self.get(s, "S:Waits()"), self.get(s, "Clock:Count()"), self.get(s, "idle()")), ({}, 0, True))
        self.do(s, "open:Set(false, 'a') open:Set(true, 'a')")
        s.run(10)
        self.assertEqual(self.take(s), [])                                          # once

    def test_timeout(self):
        s = self.start()
        self.do(s, "w = wait({ 'demo.n', eq = 1 })")                                # 10 s when not said
        self.assertEqual(self.get(s, "S:Waits()[1].timeout"), 10)
        s.run(9.9)
        self.assertEqual(self.take(s), [])
        s.run(0.2)
        self.assertEqual(self.take(s), [{"ok": False, "id": 1, "seq": 0, "timeout": True}])
        self.assertTrue(self.get(s, "idle() and Clock:Count() == 0"))
        self.do(s, "p:Set('n', 1, 'late')")
        self.assertEqual(self.take(s), [])
        self.do(s, "p:Set('n', 0, 'a') a = wait({ 'demo.n', eq = 1 }, 300, { most = S.WAIT_MOST }) b = wait({ 'demo.n', eq = 1 }, math.huge) "
                   "c = wait({ 'demo.n', eq = 1 }, 300) d = wait({ 'demo.n', eq = 1 }, 0)")
        self.assertEqual([w.get("timeout") for w in self.get(s, "S:Waits()")], [120, None, 300, 0])   # most: no longer than
        self.assertEqual(self.get(s, "Clock:Count()"), 3)                           # math.huge: no timer
        s.run(0.1)
        self.assertEqual([(r["id"], r.get("timeout")) for r in self.take(s)], [(5, True)])   # 0: at the next frame
        s.run(125)
        self.assertEqual([(r["id"], r.get("timeout")) for r in self.take(s)], [(2, True)])
        self.assertEqual(self.get(s, "{ S:Unwait(b.id), S:Unwait(c.id), S:Unwait(c.id), S:Unwait(99) }"), [True, True, False, False])
        self.do(s, "p:Set('n', 1, 'a')")
        self.assertEqual(self.take(s), [])                                          # taken back: fn is not called
        self.assertTrue(self.get(s, "idle() and Clock:Count() == 0"))
        # a loading screen does not count
        self.do(s, "p:Set('n', 0, 'a') wait({ 'demo.n', eq = 1 }, 5)")
        s.run(3)
        s.fire("PLAYER_LEAVING_WORLD")
        s.run(20)
        s.fire("PLAYER_ENTERING_WORLD")
        s.run(1.5)
        self.assertEqual(self.take(s), [])
        s.run(0.6)
        self.assertEqual([r.get("timeout") for r in self.take(s)], [True])
        for call, word in (("S:Wait({ 'demo.n', eq = 1 }, -1)", "seconds is a number, 0 or more"),
                           ("S:Wait({ 'demo.n', eq = 1 }, '5')", "seconds is a number"),
                           ("S:Wait({ 'demo.n', eq = 1 }, 0 / 0)", "seconds is a number"),
                           ("S:Wait({ 'demo.n', eq = 1 }, 5, 'fn')", "fn is a function"),
                           ("S:Wait({ 'demo.n', eq = 1 }, 5, nil, 5)", "opts is a table"),
                           ("S:Wait({ 'demo.nope', eq = 1 })", "S:Wait(cond, seconds, fn, opts): demo.nope names no cell or signal"),
                           ("S:Wait({ 'demo.n', eq = '1' })", "demo.n is a number: eq = \"1\" (a string) never holds"),
                           ("S:Wait({ 'demo.n', eq = 1 }, 5, nil, { fail = { 'demo.s', gt = 1 } })",
                            "S:Wait(cond, seconds, fn, opts): fail: demo.s is a string, not a number"),
                           ("S:Watch({ 'demo.n' }, print)", "S:Watch(cond, fn, opts): demo.n: the condition has no test"),
                           ("S:Watch({ 'demo.n', eq = 1 })", "fn is a function")):
            err = self.get(s, f"fails(function() {call} end)")
            self.assertTrue(err and word in err, f"{call}: {err}")
        self.assertTrue(self.get(s, "idle()"))                                      # nothing of them was begun

    def test_the_fail_condition(self):
        s = self.start()
        self.do(s, "w = wait(OPEN, 5, { fail = RED })")
        self.assertEqual(self.get(s, "S:Waits()[1].fail"), {1: "demo.msg", "note": {"level": "error"}})
        self.assertTrue(self.get(s, "p:Cell('msg'):Wanted() and p:Cell('w.Mail.open'):Wanted()"))
        self.do(s, "p:Note('msg', { level = 'info', text = 'Hello' }, 'CHAT')")
        self.assertEqual(self.take(s), [])
        self.do(s, "p:Note('msg', { level = 'error', text = 'No' }, 'UI_ERROR_MESSAGE')")
        seq = self.get(s, "S.seq")
        self.assertEqual(self.take(s), [{"ok": False, "id": 1, "seq": seq, "rec": {
            "seq": seq, "path": "demo.msg", "note": {"level": "error", "text": "No"}, "by": "UI_ERROR_MESSAGE"}}])
        self.assertTrue(self.get(s, "idle() and Clock:Count() == 0"))
        self.do(s, "p:Set('w.Mail.open', true, 'a')")
        self.assertEqual(self.take(s), [])
        # no fail given: a red message ends nothing
        self.do(s, "p:Set('w.Mail.open', false, 'a') w = wait(OPEN, 5) p:Note('msg', { level = 'error' }, 'a')")
        self.assertEqual(self.take(s), [])
        self.assertFalse(self.get(s, "p:Cell('msg'):Wanted()"))
        self.do(s, "S:Unwait(w.id)")
        # fail holds as things are: ended at once, no record
        self.do(s, "p:Set('s', 'bad', 'a') w = wait(OPEN, 5, { fail = { 'demo.s', eq = 'bad' } })")
        self.assertEqual(self.get(s, "w"), {"id": 3, "ended": True, "r": {"ok": False, "id": 3, "seq": self.get(s, "S.seq")}})
        self.take(s)
        # both by the same record: the condition first
        self.do(s, "w = wait({ 'demo.n', eq = 7 }, 5, { fail = { 'demo.n', changed = true } }) p:Set('n', 7, 'a')")
        self.assertEqual([(r["ok"], r["rec"]["to"]) for r in self.take(s)], [(True, 7)])
        self.do(s, "w = wait({ 'demo.n', eq = 7 }, 5, { fail = { 'demo.n', changed = true } })")   # holds: fail is not asked
        self.assertEqual(self.get(s, "w.r.ok"), True)
        self.do(s, "w = wait({ 'demo.n', eq = 8 }, 5, { fail = { 'demo.n', changed = true } }) p:Set('n', 9, 'a')")
        self.assertEqual([(r["ok"], r["rec"]["to"]) for r in self.take(s)[1:]], [(False, 9)])
        self.assertTrue(self.get(s, "idle()"))

    # ------------------------------------------------------------------------------------------------ since

    def test_since_what_came_after_counts_too(self):
        s = self.start()
        self.do(s, "S:Lease('demo', 600, 'reader')")                                # a reader outside: demo is recorded
        self.do(s, "since = S:Told() p:Set('w.Mail.open', true, 'MAIL_SHOW') p:Set('w.Mail.open', false, 'MAIL_CLOSED')")
        since = self.get(s, "since")
        self.do(s, "w = wait(OPEN, 5)")                                             # as things are it does not hold
        self.assertFalse(self.get(s, "w.ended"))
        self.do(s, "S:Unwait(w.id) w = wait(OPEN, 5, { since = since })")           # since: it held in between
        self.assertEqual(self.get(s, "w"), {"id": 2, "ended": True, "r": {"ok": True, "id": 2, "seq": since + 2, "rec": {
            "seq": since + 1, "path": "demo.w.Mail.open", "to": True, "by": "MAIL_SHOW"}}})
        self.assertEqual(len(self.take(s)), 1)
        self.assertTrue(self.get(s, "(function() local _, _, r = S:Wait(OPEN, 5, nil, { since = since }) "
                                    "return r.rec == (S:At(S:Place(since))) end)()"))   # the ring's own record
        # held at since already, and what came after did not make it so: no record
        self.do(s, "p:Set('n', 1, 'a') since = S:Told() p:Set('s', 'x', 'a') p:Set('n', 2, 'a') w = wait({ 'demo.n', eq = 1 }, 5, { since = since })")
        self.assertEqual((self.get(s, "w.ended"), self.get(s, "w.r.ok"), self.get(s, "w.r.rec")), (True, True, None))
        # edge tests are judged record by record
        self.do(s, "since = S:Told() p:Note('msg', { level = 'error', text = 'No' }, 'UI_ERROR_MESSAGE') p:Set('n', 3, 'a') p:Set('n', 4, 'a')")
        since = self.get(s, "since")
        self.do(s, "a = wait({ 'demo.n', changed = true }, 5, { since = since }) b = wait({ 'demo.msg', note = true }, 5, { since = since }) "
                   "c = wait(OPEN, 5, { since = since, fail = RED }) d = wait({ 'demo.n', changed = true }, 5) e = wait(OPEN, 5, { fail = RED })")
        self.assertEqual([(self.get(s, f"{w}.ended"), self.get(s, f"{w}.r and {w}.r.ok"), self.get(s, f"{w}.r and {w}.r.rec.seq"))
                          for w in "abcde"],
                         [(True, True, since + 2), (True, True, since + 1), (True, False, since + 1), (False, None, None),
                          (False, None, None)])                                     # without since: they wait for the next
        self.assertEqual(self.get(s, "c.r.rec.note.text"), "No")
        self.do(s, "S:Unwait(d.id) S:Unwait(e.id)")
        # what held first ends it: fail before the condition
        self.do(s, "since = S:Told() p:Set('s', 'bad', 'a') p:Set('n', 9, 'a') "
                   "a = wait({ 'demo.n', eq = 9 }, 5, { since = since, fail = { 'demo.s', eq = 'bad' } }) "
                   "b = wait({ 'demo.n', eq = 9 }, 5, { since = since, fail = { 'demo.s', eq = 'worse' } })")
        self.assertEqual(self.get(s, "{ a.r.ok, a.r.rec.path, b.r.ok, b.r.rec.path }"), [False, "demo.s", True, "demo.n"])
        # two cells: by the record that completed it, with the other as it was then
        self.do(s, "since = S:Told() p:Set('n', 10, 'a') p:Set('s', 'go', 'a') p:Set('n', 11, 'a') p:Set('s', 'gone', 'a') "
                   "w = wait({ all = { { 'demo.n', eq = 10 }, { 'demo.s', eq = 'go' } } }, 5, { since = since })")
        self.assertEqual(self.get(s, "{ w.r.ok, w.r.rec.path, w.r.rec.seq - since }"), [True, "demo.s", 2])
        self.do(s, "w = wait({ all = { { 'demo.n', eq = 10 }, { 'demo.s', eq = 'gone' } } }, 5, { since = since })")
        self.assertFalse(self.get(s, "w.ended"))                                    # never both at one time
        self.do(s, "S:Unwait(w.id)")
        # into a cell's table; a value that went
        self.do(s, "since = S:Told() p:Set('t', { phase = 'a' }, 'a') p:Set('t', { phase = 'b' }, 'a') p:Set('t', S.NONE, 'a') "
                   "a = wait({ 'demo.t.phase', eq = 'a' }, 5, { since = since }) b = wait({ 'demo.t', has = false }, 5, { since = since }) "
                   "c = wait({ 'demo.t.phase', changed = true }, 5, { since = since + 1 })")
        self.assertEqual(self.get(s, "{ a.r.rec.seq - since, a.r.rec.to.phase, b.r.ok, b.r.rec or false, c.r.rec.seq - since }"),
                         [1, "a", True, False, 2])                                  # b: no value at since already
        # a since of now, of another session, or none of a number: as without
        self.do(s, "a = wait(OPEN, 5, { since = S.seq }) b = wait(OPEN, 5, { since = S.seq + 100 }) c = wait(OPEN, 5, { since = 'x' })")
        self.assertEqual([(w["id"], w.get("since")) for w in self.get(s, "S:Waits()")],
                         [(self.get(s, "a.id"), self.get(s, "S.seq")), (self.get(s, "b.id"), None), (self.get(s, "c.id"), None)])
        self.take(s)
        # nothing in the span made it hold: it waits on, from the state as it is
        self.do(s, "since = S:Told() p:Set('n', 20, 'a') w = wait({ 'demo.n', eq = 21 }, 5, { since = since }) p:Set('n', 21, 'later')")
        self.assertEqual([(r["ok"], r["rec"]["by"], r.get("lost")) for r in self.take(s)], [(True, "later", None)])

    def test_since_with_changes_that_are_not_kept(self):
        s = self.start()
        self.do(s, "since = S:Told() p:Set('w.Mail.open', true, 'a') p:Set('w.Mail.open', false, 'a')")   # nobody recorded it
        self.do(s, "w = wait(OPEN, 2, { since = since })")
        self.assertEqual(self.get(s, "w"), {"id": 1, "ended": False})               # nothing to replay: as things are
        s.run(2.1)
        self.assertEqual(self.take(s), [{"ok": False, "id": 1, "seq": self.get(s, "S.seq"), "timeout": True, "lost": True}])
        self.do(s, "p:Set('w.Mail.open', true, 'a') w = wait(OPEN, 2, { since = since })")
        self.assertEqual(self.get(s, "w.r"), {"ok": True, "id": 2, "seq": self.get(s, "S.seq"), "lost": True})   # and it is said
        self.take(s)
        # what was lost of other cells does not matter
        self.do(s, "p:Set('w.Mail.open', false, 'a') S:Lease('demo.w', 600, 'reader') since = S:Told() p:Set('n', 1, 'a') "
                   "p:Set('w.Mail.open', true, 'again') p:Set('w.Mail.open', false, 'a') w = wait(OPEN, 2, { since = since })")
        self.assertEqual(self.get(s, "{ w.r.ok, w.r.rec.by, w.r.lost or false }"), [True, "again", False])
        self.do(s, "w = wait({ all = { OPEN, { 'demo.n', eq = 1 } } }, 2, { since = since })")   # n is one of its cells: lost
        self.assertFalse(self.get(s, "w.ended"))
        s.run(2.1)
        self.assertEqual([(r["ok"], r.get("lost")) for r in self.take(s)[1:]], [(False, True)])
        # pushed out of the ring
        self.do(s, "since = S:Told() p:Set('w.Mail.open', true, 'a') p:Set('w.Mail.open', false, 'a') S:Hold('demo.n') "
                   "for i = 1, 1005 do p:Set('n', i, 'count') end w = wait(OPEN, 0, { since = since })")
        s.run(0.1)
        self.assertEqual([(r["ok"], r.get("lost")) for r in self.take(s)], [(False, True)])
        self.do(s, "w = wait(OPEN, 0, { since = S.seq - 500 })")                    # a span that is kept whole
        s.run(0.1)
        self.assertEqual([(r["ok"], r.get("lost")) for r in self.take(s)], [(False, None)])

    # ------------------------------------------------------------------------------------------------ signals, recording

    def test_signals_are_sampled_only_while_someone_waits(self):
        s = self.start()
        s.run(1)
        self.assertEqual(self.get(s, "reads"), 0)
        self.do(s, "w = wait({ 'demo.facing', near = 3, within = 0.1 }, 5)")
        self.assertEqual(self.take(s, "hooks"), ["on:facing"])                      # a want of the provider's
        self.assertEqual(self.get(s, "reads"), 2)                                   # as it began
        s.run(0.55)
        self.assertEqual(self.get(s, "reads"), 7)                                   # every 0.1 s
        self.assertEqual(self.get(s, "S.seq"), 0)                                   # never a record
        self.do(s, "facing = 3.05")
        s.run(0.1)
        self.assertEqual(self.take(s), [{"ok": True, "id": 1, "seq": 0}])           # at a sample: no record made it so
        self.assertEqual(self.take(s, "hooks"), ["off:facing"])
        reads = self.get(s, "reads")
        s.run(2)
        self.assertEqual((self.get(s, "reads"), self.get(s, "Clock:Count()"), self.get(s, "idle()")), (reads, 0, True))
        self.do(s, "w = wait({ 'demo.facing', gt = 3 }, 5)")                        # there already: at once, nothing set up
        self.assertEqual((self.get(s, "w.ended"), self.get(s, "reads"), self.take(s, "hooks")), (True, reads + 1, []))
        # with a cell: judged at the cell's record too, with the last sample
        self.do(s, "w = wait({ all = { { 'demo.facing', gt = 3 }, { 'demo.n', eq = 1 } } }, 5) reads = 0 p:Set('n', 1, 'a')")
        self.assertEqual([(r["ok"], r["rec"]["path"]) for r in self.take(s)[1:]], [(True, "demo.n")])
        self.assertEqual(self.get(s, "reads"), 0)
        # the timeout ends the sampling as well
        self.do(s, "w = wait({ 'demo.facing', lt = 0 }, 1)")
        s.run(1.1)
        reads = self.get(s, "reads")
        s.run(1)
        self.assertEqual((self.get(s, "reads"), self.take(s)[0].get("timeout"), self.get(s, "idle()")), (reads, True, True))
        # the signals take no part in a replay: as they are now
        self.do(s, "S:Lease('demo', 600, 'reader') since = S:Told() p:Set('n', 5, 'a') p:Set('n', 6, 'a') facing = 0 "
                   "a = wait({ all = { { 'demo.facing', gt = 3 }, { 'demo.n', eq = 5 } } }, 1, { since = since }) facing = 4 "
                   "b = wait({ all = { { 'demo.facing', gt = 3 }, { 'demo.n', eq = 5 } } }, 1, { since = since })")
        self.assertEqual(self.get(s, "{ a.ended, b.ended, b.r.rec.to }"), [False, True, 5])

    def test_one_subscription_for_a_cell(self):
        s = self.start()
        self.do(s, "w = wait({ any = { { 'demo.t.phase', eq = 'done' }, { 'demo.t.items.1', has = true }, { 'demo.n', eq = 1 } } }, 5, "
                   "{ fail = { 'demo.t', match = { phase = 'failed' } } })")
        self.assertEqual(self.get(s, "#S.subs - BASE_SUBS"), 2)                     # demo.t once, demo.n
        self.assertEqual(sorted(self.take(s, "hooks")), ["on:n", "on:t"])
        self.assertEqual(self.get(s, "S.tokens[S.waits[w.id].watch.ons['demo.t']].who"), "wait 1")
        self.do(s, "p:Set('t', { phase = 'failed' }, 'a')")
        self.assertEqual([r["ok"] for r in self.take(s)], [False])
        self.assertTrue(self.get(s, "idle()"))

    # ------------------------------------------------------------------------------------------------ watches

    def test_a_watch_tells_the_truth_as_it_changes(self):
        s = self.start()
        self.do(s, "a = watch({ 'demo.n', gt = 5 })")
        self.assertEqual((self.get(s, "a.holds"), self.take(s, "seen")), (False, []))   # the first truth is returned, not told
        self.assertEqual(self.take(s, "hooks"), ["on:n"])
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))
        self.do(s, "p:Set('n', 6, 'a') p:Set('n', 7, 'a') p:Set('s', 'x', 'a')")
        self.assertEqual(self.take(s, "seen"), [[True, 1, "demo.n"]])               # once: it stayed true
        self.do(s, "p:Set('n', 1, 'a') p:Set('n', S.NONE, 'a') p:Set('n', 9, 'a')")
        seq = self.get(s, "S.seq")
        self.assertEqual(self.take(s, "seen"), [[False, seq - 2, "demo.n"], [True, seq, "demo.n"]])
        self.do(s, "b = watch({ 'demo.n', gt = 5 }, {})")                           # begun while it holds
        self.assertTrue(self.get(s, "b.holds"))
        # two cells written as one batch: told at the record that made it so
        self.do(s, "c = watch({ all = { { 'demo.s', eq = 'go' }, { 'demo.b', eq = true } } }, {}) both = {} "
                   "S:Off(c.token) c = watch({ all = { { 'demo.s', eq = 'go' }, { 'demo.b', eq = true } } }, both) "
                   "p:Patch({ b = true, s = 'go' }, 'batch')")
        seq = self.get(s, "S.seq")
        self.assertEqual(self.take(s, "both"), [[True, seq, "demo.s"]])             # b's record came first: not yet
        self.do(s, "p:Set('b', false, 'a')")
        self.assertEqual(self.take(s, "both"), [[False, seq + 1, "demo.b"]])
        # ended: told no more, and its cells are no longer wanted
        self.take(s, "hooks")
        self.do(s, "S:Off(a.token) p:Set('n', 1, 'a')")
        self.assertEqual(self.take(s, "seen"), [])
        self.assertEqual(self.take(s, "hooks"), [])                                 # b still watches n
        self.do(s, "S:Unwatch(b.token) hold = S:Hold('demo.n') S:Unwatch(hold)")    # (Unwatch ends watches only)
        self.assertTrue(self.get(s, "p:Cell('n'):Wanted()"))
        self.do(s, "S:Off(hold) S:Off(c.token) S:Off(c.token)")
        self.assertEqual(self.take(s, "hooks"), ["off:n", "on:n", "off:n", "off:b", "off:s"])
        self.assertTrue(self.get(s, "idle() and Clock:Count() == 0"))
        # a compiled condition is watched as it is; a watch that ends itself in its fn
        self.do(s, "c = Cond.Compile({ 'demo.n', eq = 2 }) "
                   "t1 = S:Watch(c, function(holds) seen[#seen + 1] = holds S:Off(t1) end) t2 = S:Watch(c, function() end)")
        self.assertTrue(self.get(s, "S.tokens[t2].c == c"))
        self.do(s, "p:Set('n', 2, 'a') p:Set('n', 3, 'a') S:Off(t2)")
        self.assertEqual((self.take(s, "seen"), self.get(s, "idle()")), ([True], True))

    def test_a_watch_tells_each_edge(self):
        s = self.start()
        self.do(s, "red, chg, mix, dip = {}, {}, {}, {} a = watch(RED, red) b = watch({ 'demo.n', changed = true }, chg) "
                   "c = watch({ any = { { 'demo.n', eq = 1 }, { 'demo.msg', note = true } } }, mix) "
                   "d = watch({ none = { 'demo.s', changed = true } }, dip)")
        self.assertEqual(self.get(s, "{ a.holds, b.holds, c.holds, d.holds }"), [False, False, False, True])
        self.do(s, "p:Note('msg', { level = 'error' }, 'a') p:Note('msg', { level = 'info' }, 'a') p:Note('msg', { level = 'error' }, 'a')")
        self.assertEqual(self.take(s, "red"), [[True, 1, "demo.msg"], [True, 3, "demo.msg"]])   # each one, and never false
        self.assertEqual(self.take(s, "mix"), [[True, 1, "demo.msg"], [True, 2, "demo.msg"], [True, 3, "demo.msg"]])
        self.do(s, "p:Set('n', 1, 'a') p:Note('msg', 1, 'a') p:Set('n', 2, 'a') p:Note('msg', 2, 'a')")
        self.assertEqual(self.take(s, "chg"), [[True, 4, "demo.n"], [True, 6, "demo.n"]])
        # mix: true by n = 1 and standing; a note meanwhile changes nothing; false when n goes; then the next note
        self.assertEqual(self.take(s, "mix"), [[True, 4, "demo.n"], [False, 6, "demo.n"], [True, 7, "demo.msg"]])
        self.do(s, "p:Set('s', 'a', 'a') p:Set('s', 'b', 'a')")
        self.assertEqual(self.take(s, "dip"), [[False, 8, "demo.s"], [False, 9, "demo.s"]])     # the other way round
        self.assertEqual(self.take(s, "red") + self.take(s, "chg"), [])

    def test_each_record_is_judged_with_the_state_as_it_left_it(self):
        s = self.start()
        self.do(s, """
            S:On("demo.s", function() p:Set("n", 1, "x") p:Set("n", 2, "x") end)    -- two writes inside one telling
            watch({ "demo.n", eq = 1 })
            w = wait({ "demo.n", eq = 1 }, 5)
            S:Wait({ "demo.n", eq = 1 }, 5, function(r) at = { S:Get("demo.n"), r.rec.to } end)
            p:Set("s", "go", "a")
        """)
        # the tree was at 2 when the record of 1 was told: the wait and the watch saw 1, then 2
        self.assertEqual(self.get(s, "at"), [2, 1])
        self.assertEqual([(r["ok"], r["rec"]["to"], r["rec"]["seq"], r["seq"]) for r in self.take(s)], [(True, 1, 2, 3)])
        self.assertEqual(self.take(s, "seen"), [[True, 2, "demo.n"], [False, 3, "demo.n"]])

    def test_fn_that_fails_and_fn_that_waits(self):
        s = self.start(errors=3)
        self.do(s, """
            S:Wait({ "demo.n", eq = 1 }, 5, function() error("boom") end)
            S:Wait({ "demo.n", eq = 1 }, 5, function(r) next_ = wait({ "demo.n", eq = 2 }, 5) held = wait({ "demo.n", eq = 1 }, 5) end)
            wait({ "demo.n", eq = 1 }, 5)
            S:Watch({ "demo.n", eq = 1 }, function() error("bang") end)
            watch({ "demo.n", eq = 1 })
            p:Set("n", 1, "a")
        """)
        self.assertIn("boom", s.errors()[0])                                        # said, and the others still ran
        self.assertIn("bang", s.errors()[1])
        self.assertEqual(self.get(s, "{ next_.ended, held.ended, held.r.ok }"), [False, True, True])
        self.assertEqual([r["id"] for r in self.take(s)], [5, 3])                   # held (at once, inside fn), then the third
        self.assertEqual(self.take(s, "seen"), [[True, 1, "demo.n"]])
        self.do(s, "p:Set('n', 2, 'a')")                                            # (the failing watch is told false, and fails again)
        self.assertEqual([(r["id"], r["ok"]) for r in self.take(s)], [(4, True)])
        self.assertEqual(self.take(s, "seen"), [[False, 2, "demo.n"]])

    # ------------------------------------------------------------------------------------------------ providers

    def test_a_provider_registered_anew(self):
        s = self.start()
        self.do(s, """
            sig, phase = {}, {}
            p:Set("s", "x", "a")
            a = watch({ "demo.s", eq = "x" })
            b = watch({ "demo.facing", gt = 1 }, sig)
            c = watch({ "demo.t.phase", eq = "a" }, phase)
            w = wait(OPEN, 60)
            p:Set("t", { phase = "a" }, "a")
        """)
        self.assertEqual(self.get(s, "{ a.holds, b.holds, c.holds }"), [True, True, False])
        self.assertEqual(self.take(s, "phase"), [[True, 2, "demo.t"]])
        # the files ran again: every value gone, the signals not registered yet, t.phase a cell of its own
        self.do(s, "SHAPE2 = { n = 'number', s = 'string', ['t.phase'] = 'string', ['w.*.open'] = 'boolean' } "
                   "demo:Provide('demo', { shape = SHAPE2 })")
        self.assertEqual(self.take(s, "seen"), [[False, 3, "demo.s"]])              # by the record that took the value
        self.assertEqual(self.take(s, "phase"), [[False, 4, "demo.t"]])
        self.assertEqual(self.take(s, "sig"), [[False, False, False]])              # no signal there: looked up anew, no record
        reads = self.get(s, "reads")
        s.run(0.5)
        self.assertEqual(self.get(s, "reads"), reads)                               # nothing to sample
        self.do(s, "p:Set('s', 'x', 'a') p:Set('t.phase', 'a', 'a')")
        self.assertEqual(self.take(s, "seen"), [[True, 5, "demo.s"]])
        self.assertEqual(self.take(s, "phase"), [[True, 6, "demo.t.phase"]])        # the cell is another now: followed
        self.do(s, "signals()")
        self.assertEqual(self.take(s, "sig"), [[True, False, False]])               # registered again: read, and sampled again
        reads = self.get(s, "reads")
        s.run(0.55)
        self.assertEqual(self.get(s, "reads"), reads + 5)
        self.do(s, "p:Set('w.Mail.open', true, 'MAIL_SHOW')")                       # the wait went on through it
        self.assertEqual([(r["ok"], r["rec"]["by"]) for r in self.take(s)], [(True, "MAIL_SHOW")])
        # taken back: nothing there; provided again: followed again
        self.do(s, "demo:Provide('demo', nil)")
        self.assertEqual((self.take(s, "seen"), self.take(s, "phase"), self.take(s, "sig")),
                         ([[False, 9, "demo.s"]], [[False, 10, "demo.t.phase"]], [[False, False, False]]))
        self.assertIn("no state branch holds it",                                   # a new condition there is refused
                      self.get(s, "fails(function() wait({ 'demo.s', has = false }, 5) end)"))
        self.do(s, "p = demo:Provide('demo', SPEC) signals() p:Set('s', 'x', 'a') p:Set('t', { phase = 'a' }, 'a')")
        self.assertEqual((self.take(s, "seen"), self.take(s, "phase"), self.take(s, "sig")),
                         ([[True, 11, "demo.s"]], [[True, 12, "demo.t"]], [[True, False, False]]))
        self.do(s, "S:Off(a.token) S:Off(b.token) S:Off(c.token)")
        self.assertTrue(self.get(s, "idle() and Clock:Count() == 0"))

    def test_a_provider_that_sets_itself_up_when_wanted(self):
        s = self.start()
        self.do(s, """
            x = WuxianKit:Extension("x", { title = "X" })
            speed, moving = 0, false
            q = x:Provide("x", {
                shape = { moving = "boolean", zone = "string" },
                on = function(ext, sub)                              -- wanted: its signal is registered, its cell written
                    q:Signal("speed", { read = function() return speed end })
                    q:Set("zone", "Elwynn", "on")
                    q:Set("moving", moving, "on")
                end,
                off = function(ext, sub) q:Signal("speed", nil) q:Set("zone", S.NONE, "off") end,
            })
        """)
        s.run(0.1)
        self.do(s, "a = watch({ 'x.moving', eq = true }) w = wait({ 'x.zone', eq = 'Elwynn' }, 5)")
        self.assertEqual((self.get(s, "a.holds"), self.get(s, "w.ended"), self.take(s, "seen")), (False, True, []))
        self.do(s, "b = watch({ 'x.speed', gt = 5 }, {}) q:Set('moving', true, 'a') speed = 7")
        s.run(0.15)
        self.assertEqual(self.take(s, "seen"), [[True, self.get(s, "S.seq"), "x.moving"]])
        self.assertTrue(self.get(s, "S.tokens[b.token].holds"))
        self.do(s, "S:Off(a.token) S:Off(b.token)")                                 # the last one gone: the signal is taken back
        self.assertTrue(self.get(s, "idle() and Clock:Count() == 0 and S.signals['x.speed'] == nil"))

    def test_the_extension_goes_off(self):
        s = self.start()
        self.do(s, "p:Set('s', 'x', 'a') a = wait({ 'demo.s', has = false }, 5) b = wait({ 'demo.n', eq = 1 }, 60) "
                   "c = watch({ 'demo.facing', gt = 1 }) NS.Switch('demo', false)")
        self.assertEqual([(r["ok"], r["rec"].get("gone"), r["rec"]["by"]) for r in self.take(s)], [(True, True, "off")])
        self.do(s, "p:Set('n', 1, 'a')")                                            # off: its writes are not taken
        s.run(1)
        self.assertEqual(self.take(s), [])
        self.do(s, "NS.Switch('demo', true) p:Set('n', 1, 'a')")
        self.assertEqual([r["ok"] for r in self.take(s)], [True])

    def test_stale_cells_and_cells_that_settle(self):
        s = self.start()
        self.do(s, "cell, focus = p:Cell('s'), 'Search' cell:Stale(function() return focus end, 'focus') "
                   "w = wait({ 'demo.s', eq = 'Search' }, 5)")
        self.assertEqual(self.get(s, "w.ended"), True)                              # read because the wait asked
        self.do(s, "focus = 'Price' cell:Stale() w = wait({ 'demo.s', eq = 'Search' }, 5) v = wait({ 'demo.s', changed = true }, 5)")
        self.assertEqual(self.get(s, "{ w.ended, v.ended }"), [False, False])       # read as the wait began: no event of it
        self.take(s)
        self.do(s, "focus = 'Search' cell:Stale()")                                 # wanted: read at once, a record
        self.assertEqual([(r["ok"], r["rec"]["by"]) for r in self.take(s)], [(True, "focus"), (True, "focus")])
        # a cell that settles: the wait ends once the value has stayed
        self.do(s, "w = wait({ 'demo.hover', match = { path = 'A' } }, 5) p:Set('hover', { path = 'A', x = 1 }, 'move')")
        self.assertEqual(self.take(s), [])
        s.run(0.2)
        self.assertEqual([(r["ok"], r["rec"]["by"]) for r in self.take(s)], [(True, "move")])
        self.assertTrue(self.get(s, "idle() and Clock:Count() == 0"))


if __name__ == "__main__":
    unittest.main()
