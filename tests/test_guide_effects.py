"""界面指引的效果帮手 (Guide/Effects.lua, T.Effects) under Lua 5.1 in the mock client, with a small machine of the tests'
own: a run begun by a hook and the one under way preempted first (partial, stopped, done by now, cancelled, kept); a
look that reads the window again with the hook's by, now or on the next frame; the red lines heard only in the states
listed; the window's close event; the projection { n, phase, ended, ...pub } and the phase words of a run that ended
(Effects.lua's E.Phase); a timer of the machine's own; a hot reload; Begin while a machine's event is handled."""
import unittest

from kitmock import Session, lupa, py

SETUP = rb"""
local ns = ...
NS, S, M = ns, ns.State, ns.Machines
__events_known.EFFECT_CLOSED = true                 -- (the tests' own event: the client has it)
T = WuxianKit.UITree
E = T.Effects
UIParent:SetSize(1024, 768)
UIPanelWindows = UIPanelWindows or {}
UIPanelWindows.EffectFrame = { area = "left" }
local f = CreateFrame("Frame", "EffectFrame", UIParent)
f.__rect = { 40, 140, 380, 520 }
f:EnableMouse(true)
f:Hide()
log = {}
function note(x) log[#log + 1] = x end
-- what the machine reads of the game
__step, __total, __verdict = nil, nil, nil
local function Look(m, ev)
	note("look " .. tostring(m.data.itemID))
	if __total then m:Publish("total", __total) end
	if __step == "work" then m:Post("go")
	elseif __step == "done" then m:Done()
	elseif __step == "gone" then m:Fail("refused", "unavailable") end
end
function define(more)
	local spec = {
		window = "EffectFrame", key = "job", fields = { "itemID", "total" }, refused = { "working" },
		closed = "EFFECT_CLOSED", interaction = "MailInfo",
		preempt = function(m, ev) note("preempt " .. m.run) return __verdict end,
		ended = function(fx, info) note("ended " .. info.run .. " " .. info.phase) end,
		initial = "waiting",
		states = {
			waiting = { enter = function(m, ev) note("enter " .. tostring(m.data.itemID)) end,
				on = { look = Look, go = "working" } },
			working = { after = { stall = 5 }, on = { look = Look, stall = { fail = "timeout" }, created = { done = true } } },
		},
	}
	for k, v in pairs(more or {}) do spec[k] = v end
	FX = E.Define("fxtest", spec)
	return FX
end
define()
__looking = false                                   -- the panel's read makes the run look first
T:Panel("EffectFrame", function() local st = { open = true } E.Project(FX, st, __looking) return st end)
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Effects(unittest.TestCase):
    def start(self):
        s = Session(self)
        s.login()
        s.run(1)
        s.lua.execute(SETUP, s.ns)
        s.run(0.1)
        s.lua.execute(b"__sub = T:On('*', function() end) EffectFrame:Show()")       # (the stream records)
        s.frame()
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def do(self, s, code):
        s.lua.execute(code.encode())

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def take(self, s):
        got = self.get(s, "log") or []
        self.do(s, "for i = #log, 1, -1 do log[i] = nil end")
        return got

    def job(self, s):
        """the window's state as guide.state gives it: its job"""
        ws = py(s.lua.eval(b"WuxianKit:Call('guide.state', {})"))["windows"]
        return next(w for w in ws if w["name"] == "EffectFrame").get("state", {}).get("job")

    def changes(self, s):
        """the window's changes so far: (by, its job)"""
        items = self.get(s, "T:Changes(0, { 'windows' }).items") or []
        return [(i["by"], ((i.get("to") or {}).get("state") or {}).get("job")) for i in items
                if (i.get("to") or {}).get("name") == "EffectFrame"]

    def last(self, s):
        return self.changes(s)[-1]

    def sm(self, s):
        return self.get(s, "(S:Snapshot('sm.guide.fxtest'))")

    # ------------------------------------------------------------------------------------------------ begin, look

    def test_begin_and_look(self):
        s = self.start()
        self.assertIsNone(self.job(s))                                  # no run yet: nothing
        self.assertEqual(self.get(s, "{ E.Begin(FX, { itemID = 7, total = 30, inbox = 3 }, 'TestHook') }"), [1])
        # the fields named are published with the first batch, all of them in m.data; the spec's own enter after
        self.assertEqual(self.take(s), ["enter 7"])
        self.assertEqual(self.sm(s), {"run": 1, "phase": "running", "state": "waiting",
                                      "pub": {"itemID": 7, "total": 30}})
        self.assertEqual(self.last(s), ("TestHook", {"n": 1, "phase": "waiting", "itemID": 7, "total": 30}))
        # a look on the next frame (a hook's): the panels poked now, the machine and the window read then, by the hook
        self.do(s, "__step, __total = 'work', 40 E.Look(FX, 'Button:SetEnabled', true)")
        self.assertEqual(self.take(s), [])
        s.frame()
        self.assertEqual(self.take(s), ["look 7"])
        self.assertEqual(self.last(s), ("Button:SetEnabled", {"n": 1, "phase": "working", "itemID": 7, "total": 40}))
        # at once (an event's), and the run ends: the window read with that by, the spec's ended after
        self.do(s, "__step = 'done' E.Look(FX, 'MAIL_SUCCESS')")
        self.assertEqual(self.take(s), ["look 7", "ended 1 done"])
        self.assertEqual(self.last(s), ("MAIL_SUCCESS", {"n": 1, "phase": "done", "ended": True, "itemID": 7,
                                                         "total": 40}))
        self.assertEqual(self.sm(s)["end"], {"reason": "done"})
        # a look with no run under way posts nothing (the window is read all the same)
        self.do(s, "E.Look(FX, 'Other')")
        self.assertEqual(self.take(s), [])
        self.assertIsNone(self.get(s, "E.Live(FX)"))
        # another event that is itself the answer
        self.do(s, "__step = 'work' E.Begin(FX, { itemID = 8 }, 'TestHook') E.Look(FX, 'X')")
        self.do(s, "E.Post(FX, 'created', 'AUCTION_HOUSE_AUCTION_CREATED')")
        self.assertEqual(self.last(s), ("AUCTION_HOUSE_AUCTION_CREATED", {"n": 2, "phase": "done", "ended": True,
                                                                         "itemID": 8, "total": 40}))

    # ------------------------------------------------------------------------------------------------ preempted

    def test_preempted(self):
        s = self.start()
        def again(verdict, item):
            self.take(s)
            self.do(s, f"__verdict = {verdict} __answer = {{ E.Begin(FX, {{ itemID = {item} }}, 'TakeInboxItem') }}")
            return self.get(s, "{ __answer[1] or false, __answer[2] or false }")
        self.do(s, "E.Begin(FX, { itemID = 1 }, 'TakeInboxItem')")
        # some of it gone: done, partial; the end its own change of the window, by the hook, before the new run's
        self.assertEqual(again("'partial'", 2), [2, False])
        self.assertEqual(self.take(s), ["preempt 1", "ended 1 done", "enter 2"])
        self.assertEqual(self.changes(s)[-2:], [
            ("TakeInboxItem", {"n": 1, "phase": "done", "ended": True, "partial": True, "itemID": 1}),
            ("TakeInboxItem", {"n": 2, "phase": "waiting", "itemID": 2})])
        self.assertEqual(self.get(s, "S:Get('sm.guide.fxtest.run')"), 2)
        # nothing of it: stopped (failed, reason preempted); a second answer is the detail
        self.do(s, "FX.spec.preempt = function() return 'stopped', 'nothing came' end")
        again("nil", 3)
        self.assertEqual(self.changes(s)[-2][1], {"n": 2, "phase": "stopped", "ended": True, "itemID": 2})
        self.assertEqual(self.get(s, "M.Get('guide.fxtest').cur.run"), 3)
        # done by now (read before it ends)
        self.do(s, "FX.spec.preempt = function(m) note('preempt ' .. m.run) return __verdict end")
        again("nil", 4)
        self.assertEqual(self.changes(s)[-2][1]["phase"], "done")
        # another item put in over the one there: cancelled
        again("'cancelled'", 5)
        self.assertEqual(self.changes(s)[-2][1]["phase"], "cancelled")
        # kept: it goes on, nothing new begins
        self.assertEqual(again("'keep'", 6), [False, "running"])
        self.assertEqual(self.take(s), ["preempt 5"])
        self.assertEqual(self.job(s), {"n": 5, "phase": "waiting", "itemID": 5})
        # a wrong answer fails the run (an error) and the next begins
        self.assertEqual(again("'maybe'", 7), [6, False])
        self.assertIn("preempt answers done, partial, stopped, cancelled or keep", s.errors()[0])
        self.do(s, "__errors = {}")
        self.assertEqual(self.changes(s)[-2][1]["phase"], "failed")

    def test_the_phase_words(self):
        s = self.start()
        cases = {"{ phase = 'done', reason = 'done' }": "done",
                 "{ phase = 'cancelled', reason = 'cancelled', detail = 'closed' }": "cancelled",
                 "{ phase = 'cancelled', reason = 'replaced' }": "cancelled",
                 "{ phase = 'failed', reason = 'refused', detail = 'Inventory is full.' }": "failed",
                 "{ phase = 'failed', reason = 'refused', detail = 'unavailable' }": "unavailable",
                 "{ phase = 'failed', reason = 'preempted' }": "stopped",
                 "{ phase = 'failed', reason = 'timeout' }": "stopped",
                 "{ phase = 'failed', reason = 'error', detail = 'x' }": "failed"}
        for info, word in cases.items():
            self.assertEqual(self.get(s, f"E.Phase({info})"), word, info)
        # unavailable, by a handler: failed refused, its detail
        self.do(s, "__step = 'gone' E.Begin(FX, { itemID = 1 }, 'BuyDialog:OnShow') E.Look(FX, 'Notification:OnShow')")
        self.assertEqual(self.sm(s)["end"], {"reason": "refused", "detail": "unavailable"})
        self.assertEqual(self.last(s), ("Notification:OnShow", {"n": 1, "phase": "unavailable", "ended": True,
                                                                "itemID": 1}))

    # ------------------------------------------------------------------------------------------------ red lines

    def test_red_lines_only_in_the_states_listed(self):
        s = self.start()
        self.do(s, "E.Begin(FX, { itemID = 1 }, 'UseContainerItem')")
        s.fire("UI_ERROR_MESSAGE", 51, "You don't have enough money.")          # waiting does not hear them
        s.frame()
        self.assertEqual(self.job(s), {"n": 1, "phase": "waiting", "itemID": 1})
        self.do(s, "__step = 'work' E.Look(FX, 'MERCHANT_UPDATE')")
        self.assertEqual(self.job(s)["phase"], "working")
        self.take(s)
        s.fire("UI_ERROR_MESSAGE", 51, "Inventory is full.")
        self.assertEqual(self.take(s), ["ended 1 failed"])
        # failed, reason refused, the text its detail and the reason published; the window by the red line's by
        self.assertEqual(self.sm(s)["end"], {"reason": "refused", "detail": "Inventory is full."})
        self.assertEqual(self.last(s), ("UI_ERROR_MESSAGE", {"n": 1, "phase": "failed", "ended": True, "itemID": 1,
                                                             "reason": "Inventory is full."}))
        # once it ended a red line is nothing of it
        s.fire("UI_ERROR_MESSAGE", 51, "Again.")
        s.frame()
        self.assertEqual(self.job(s)["reason"], "Inventory is full.")
        self.assertEqual(self.take(s), [])

    def test_a_state_of_its_own_on_refused(self):
        s = self.start()
        self.do(s, """
            define({ states = {
                waiting = { on = { look = function(m) m:Post('go') end, go = 'working' } },
                working = { on = { refused = function(m, ev)
                    local rec = E.Cause(ev)
                    note(rec.by .. ' ' .. rec.note.text)
                    m:Fail('refused', 'mine')
                end } },
            } })
        """)
        self.do(s, "E.Begin(FX, {}, 'H') E.Look(FX, 'H')")
        s.fire("UI_ERROR_MESSAGE", 51, "Inventory is full.")
        self.assertEqual(self.take(s), ["UI_ERROR_MESSAGE Inventory is full.", "ended 1 failed"])
        self.assertEqual(self.sm(s)["end"], {"reason": "refused", "detail": "mine"})

    # ------------------------------------------------------------------------------------------------ closed

    def test_the_window_closed(self):
        s = self.start()
        self.do(s, "__step = 'work' E.Begin(FX, { itemID = 1 }, 'H') E.Look(FX, 'H')")
        self.take(s)
        s.fire("EFFECT_CLOSED")
        self.assertEqual(self.take(s), ["ended 1 cancelled"])
        self.assertEqual(self.sm(s)["end"], {"reason": "cancelled", "detail": "closed"})
        self.assertEqual(self.sm(s)["phase"], "cancelled")
        self.assertIsNone(self.job(s))                                  # forgotten
        self.assertEqual(self.last(s)[0], "EFFECT_CLOSED")
        # the next run counts on, and shows
        self.do(s, "E.Begin(FX, { itemID = 2 }, 'H')")
        self.assertEqual(self.job(s), {"n": 2, "phase": "waiting", "itemID": 2})
        # one that ended before the window closed is forgotten too; cancelling by hand
        self.do(s, "E.Cancel(FX, 'taken out', 'SetItem')")
        self.assertEqual((self.sm(s)["end"], self.last(s)),
                         ({"reason": "cancelled", "detail": "taken out"},
                          ("SetItem", {"n": 2, "phase": "cancelled", "ended": True, "itemID": 2})))
        s.fire("EFFECT_CLOSED")
        self.assertIsNone(self.job(s))

    def test_the_interaction_hidden(self):
        # the mailbox on this client: no MAIL_CLOSED, only the interaction manager's hide (12-06, in the game)
        s = self.start()
        self.do(s, "__step = 'work' E.Begin(FX, { itemID = 1 }, 'H') E.Look(FX, 'H')")
        self.take(s)
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 5)            # another interaction (a merchant): nothing
        self.assertEqual(self.take(s), [])
        self.assertEqual(self.sm(s)["phase"], "running")
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 17)           # MailInfo
        self.assertEqual(self.take(s), ["ended 1 cancelled"])
        self.assertEqual(self.sm(s)["end"], {"reason": "cancelled", "detail": "closed"})
        self.assertIsNone(self.job(s))
        # one that ended before is forgotten too, and the close event after it changes nothing
        self.do(s, "E.Begin(FX, { itemID = 2 }, 'H') E.Cancel(FX, 'taken out', 'SetItem')")
        self.assertEqual(self.job(s)["n"], 2)
        s.fire("PLAYER_INTERACTION_MANAGER_FRAME_HIDE", 17)
        s.fire("EFFECT_CLOSED")
        self.assertIsNone(self.job(s))
        self.assertEqual(self.sm(s)["end"], {"reason": "cancelled", "detail": "taken out"})

    # ------------------------------------------------------------------------------------------------ its own timer

    def test_a_timer_of_its_own(self):
        s = self.start()
        s.run(0.5)                                      # (between two of the panel's reads each second: "every")
        self.do(s, "__step = 'work' E.Begin(FX, { itemID = 1 }, 'PostItem') E.Look(FX, 'PostItem')")
        s.run(4.9)
        self.assertEqual(self.job(s)["phase"], "working")
        s.run(0.2)
        # stalled: failed, reason timeout - stopped; the window by the timer's event
        self.assertEqual(self.sm(s)["end"], {"reason": "timeout"})
        self.assertEqual(self.last(s), ("stall", {"n": 1, "phase": "stopped", "ended": True, "itemID": 1}))

    # ------------------------------------------------------------------------------------------------ hot reload

    def test_defined_again(self):
        s = self.start()
        self.do(s, "__step = 'work' E.Begin(FX, { itemID = 1 }, 'H') E.Look(FX, 'H')")
        self.take(s)
        # (a hot reload of the feed's file): the run under way ends cancelled, replaced; n counts on
        self.do(s, "define()")
        self.assertEqual(self.sm(s)["end"], {"reason": "replaced"})
        self.assertEqual(self.job(s), {"n": 1, "phase": "cancelled", "ended": True, "itemID": 1})
        self.assertEqual(self.take(s), ["ended 1 cancelled"])
        self.do(s, "E.Begin(FX, { itemID = 2 }, 'H')")
        self.assertEqual(self.job(s), {"n": 2, "phase": "waiting", "itemID": 2})
        # the close event is the new definition's (the old one's handler does nothing)
        s.fire("EFFECT_CLOSED")
        self.assertEqual(self.take(s), ["enter 2", "ended 2 cancelled"])

    def test_a_spec_is_checked(self):
        s = self.start()
        bad = {"E.Define('Bad', {})": "name is lowercase",
               "E.Define('x', { window = 'W', key = 'k', initial = 'a', states = { a = {} }, other = 1 })":
                   "the spec has no field other",
               "E.Define('x', { window = 'W', key = 'k', initial = 'a', states = { a = { on = { preempt = 'a' } } } })":
                   "on.preempt is the helper's",
               "E.Define('x', { window = 'W', key = 'k', refused = { 'b' }, initial = 'a', states = { a = {} } })":
                   "refused: b is no state",
               "E.Define('x', { window = 'W', key = 'k', initial = 'a', states = { a = { on = { go = 'nowhere' } } } })":
                   "goes to nowhere, which is no state"}
        for code, words in bad.items():
            err = self.get(s, f"select(2, pcall(function() {code} end))")
            self.assertIn(words, err, code)

    # ------------------------------------------------------------------------------------------------ inside a handling

    def test_begin_while_an_event_is_handled(self):
        s = self.start()
        # the spec's ended begins the next one: inside the mailbox it waits for the next frame
        self.do(s, """
            FX.spec.ended = function(fx, info)
                note('ended ' .. info.run)
                if info.run == 1 then note('begin ' .. tostring((E.Begin(FX, { itemID = 9 }, 'next')))) end
            end
            __step = 'done' E.Begin(FX, { itemID = 1 }, 'H') E.Look(FX, 'H')
        """)
        self.assertEqual(self.take(s), ["enter 1", "look 1", "ended 1", "begin nil"])
        self.assertEqual(self.job(s)["n"], 1)
        s.frame()
        self.assertEqual(self.take(s), ["enter 9"])
        self.assertEqual(self.last(s), ("next", {"n": 2, "phase": "waiting", "itemID": 9}))

    def test_send_and_a_read_that_looks(self):
        s = self.start()
        self.do(s, "E.Begin(FX, { itemID = 1 }, 'SetItem')")
        n = len(self.changes(s))
        # sent: no read of the window; it answers whether the run moved
        self.do(s, "__total = 5 __moved = E.Send(FX, 'look', 'UpdateTotalPrice')")
        self.assertEqual((self.get(s, "__moved"), len(self.changes(s))), (False, n))
        self.assertEqual(self.get(s, "S:Get('sm.guide.fxtest.pub.total')"), 5)          # (published all the same)
        self.do(s, "__step = 'work' __moved = E.Send(FX, 'look', 'UpdatePostButtonState')")
        self.assertEqual((self.get(s, "__moved"), len(self.changes(s))), (True, n))
        self.do(s, "__step = nil E.Cancel(FX) __moved = E.Send(FX, 'look', 'X')")
        self.assertEqual(self.get(s, "__moved"), False)                             # no run under way
        # a panel that looks as it reads: any read of the window moves the run on, its end as part of that read
        self.do(s, "__looking = true E.Begin(FX, { itemID = 2 }, 'SetItem')")
        self.take(s)
        self.do(s, "__step = 'done' T.Choices('OpenMailFrame:OnHide', true)")
        self.assertEqual(self.take(s), ["look 2", "ended 2 done"])
        self.assertEqual(self.last(s), ("OpenMailFrame:OnHide", {"n": 2, "phase": "done", "ended": True, "itemID": 2,
                                                                 "total": 5}))
        self.assertEqual(self.get(s, "S:Get('sm.guide.fxtest.end')"), {"reason": "done"})

    def test_a_cut_leaves_no_latch(self):
        # an error that gets past the protected calls (the client's "script ran too long") in the middle of a send or
        # of the window's close: what they set while they run goes back, and the helper works on
        s = self.start()
        self.do(s, """
            E.Begin(FX, { itemID = 4 }, 'H')
            CUT = function() error("script ran too long", 0) end
            local safe = NS.Safe
            NS.Safe = CUT
            cut1 = select(2, pcall(E.Send, FX, 'look', 'Cut'))
            NS.Safe = CUT
            cut2 = select(2, pcall(E.Closed, FX))
            NS.Safe = safe
        """)
        self.assertEqual(self.get(s, "{ cut1, cut2, FX.inside == nil, FX.next == nil, FX.why == nil, M.draining }"),
                         ["script ran too long", "script ran too long", True, True, True, False])
        s.frame()
        self.take(s)
        self.do(s, "__step = 'work' E.Look(FX, 'After')")
        self.assertEqual(self.take(s), ["look 4"])
        # (the close forgot run 1 for the window before its cancel was cut: the machine goes on)
        self.assertEqual(self.last(s), ("After", None))
        self.assertEqual(self.get(s, "S:Get('sm.guide.fxtest.state')"), "working")
        self.do(s, "E.Cancel(FX, 'gone') E.Begin(FX, { itemID = 5 }, 'Next')")
        self.assertEqual(self.last(s), ("Next", {"n": 2, "phase": "waiting", "itemID": 5}))

    def test_begun_and_done_at_once(self):
        # a sale heard only on the buy-back tab: it begins and ends as it starts (its enter ends it); read by the hook
        s = self.start()
        self.do(s, """
            define({ refused = {}, states = { waiting = { enter = function(m) if m.data.seen then m:Done() end end } } })
            E.Begin(FX, { itemID = 3, seen = true }, 'MERCHANT_UPDATE', true)
        """)
        self.assertEqual(self.take(s), ["ended 1 done"])
        self.assertEqual(self.sm(s)["pub"], {"itemID": 3})                  # seen: in m.data only
        s.frame()                                                            # later: the window on the next frame
        self.assertEqual(self.last(s), ("MERCHANT_UPDATE", {"n": 1, "phase": "done", "ended": True, "itemID": 3}))


if __name__ == "__main__":
    unittest.main()
