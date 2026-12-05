"""The state layer's clock (Core/State/Clock.lua) under Lua 5.1 in the mock client: one frame's OnUpdate and a heap of
timers. The timers due at a frame are called in the order they were due; a periodic one goes on from the moment it was
due and, late by several periods, is called once; a timer pauses with the time it had left; between
PLAYER_LEAVING_WORLD and PLAYER_ENTERING_WORLD the clock stands still; a callback that fails does not stop the others;
the frame shows only while a timer is set."""
import unittest

from kitmock import Session, lupa, py

SETUP = rb"""
local ns = ...
Clock = ns.Clock
fired = {}
function mark(name) return function() fired[#fired + 1] = name end end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class StateClock(unittest.TestCase):
    def start(self, errors=()):
        s = Session(self)
        s.login()
        s.run(1)
        s.lua.execute(SETUP, s.ns)
        self.addCleanup(lambda: self.assertEqual(len(s.errors()), len(errors), s.errors()))
        return s

    def fired(self, s):
        got = py(s.g("fired")) or []
        s.lua.execute(b"fired = {}")
        return got

    def test_asleep_with_nothing_set(self):
        s = self.start()
        shown = lambda: bool(s.lua.eval(b"Clock.frame:IsShown()"))
        self.assertFalse(shown())                                         # no timer: the client does not call in
        self.assertEqual(s.lua.eval(b"Clock:Count()"), 0)
        s.lua.execute(b"t = Clock:After(0.2, mark('a'))")
        self.assertTrue(shown())
        s.run(0.3)
        self.assertEqual(self.fired(s), ["a"])
        self.assertFalse(shown())                                         # called: asleep again
        s.lua.execute(b"t = Clock:After(5, mark('a')) t:Cancel()")
        self.assertFalse(shown())                                         # cancelled: at once, not when it would be due
        s.lua.execute(b"t = Clock:Every(1, mark('e')) t:Pause()")
        self.assertFalse(shown())                                         # a paused one keeps nothing running
        s.lua.execute(b"t:Resume()")
        self.assertTrue(shown())
        s.lua.execute(b"t:Cancel()")
        self.assertFalse(shown())

    def test_in_the_order_due(self):
        s = self.start()
        s.lua.execute(b"""
            Clock:After(0.30, mark('c'))
            Clock:After(0.10, mark('a'))
            Clock:After(0.20, mark('b1'))
            Clock:After(0.20, mark('b2'))                                  -- the same moment: in the order set
            Clock:After(0.25, mark('never')):Cancel()
        """)
        s.g("__run")(1)                                                   # one long frame: all are due in it
        self.assertEqual(self.fired(s), ["a", "b1", "b2", "c"])
        s.lua.execute(b"for i = 20, 1, -1 do Clock:After(i / 100, mark(i)) end")   # a heap of them, set backwards
        s.run(0.5)
        self.assertEqual(self.fired(s), list(range(1, 21)))

    def test_what_a_callback_sets_waits_a_frame(self):
        s = self.start()
        s.lua.execute(b"""
            Clock:After(0, function()
                fired[#fired + 1] = 'first'
                Clock:After(0, mark('second'))                             -- not in this frame: no end to it otherwise
            end)
        """)
        self.assertEqual(self.fired(s), [])                               # After(0) is the next frame, not now
        s.g("__run")(0.05)
        self.assertEqual(self.fired(s), ["first"])
        s.g("__run")(0.05)
        self.assertEqual(self.fired(s), ["second"])

    def test_a_callback_takes_another_out(self):
        s = self.start()
        s.lua.execute(b"""
            local b, c, d
            Clock:After(0.1, function()
                fired[#fired + 1] = 'a'
                b:Cancel()                                                 -- due in this very frame: not called
                c:Pause()                                                  -- nor this: at the next frame once resumed
                d:Restart(0.3)                                             -- nor this: 0.3 s from now
                held = c
            end)
            b = Clock:After(0.1, mark('b'))
            c = Clock:After(0.1, mark('c'))
            d = Clock:After(0.1, mark('d'))
        """)
        s.run(0.2)
        self.assertEqual(self.fired(s), ["a"])
        s.lua.execute(b"held:Resume()")
        s.run(0.1)
        self.assertEqual(self.fired(s), ["c"])
        s.run(0.3)
        self.assertEqual(self.fired(s), ["d"])

    def test_pause_keeps_what_was_left(self):
        s = self.start()
        s.lua.execute(b"t = Clock:After(1, mark('a'))")
        s.run(0.6)
        s.lua.execute(b"t:Pause()")
        self.assertAlmostEqual(s.lua.eval(b"t:Left()"), 0.4, places=6)
        s.run(5)
        self.assertEqual(self.fired(s), [])                               # paused: however long
        self.assertAlmostEqual(s.lua.eval(b"t:Left()"), 0.4, places=6)
        s.lua.execute(b"t:Resume() t:Resume()")                           # (again: nothing)
        s.run(0.3)
        self.assertEqual(self.fired(s), [])
        s.run(0.2)
        self.assertEqual(self.fired(s), ["a"])
        self.assertIsNone(s.lua.eval(b"t:Left()"))
        self.assertFalse(s.lua.eval(b"t:Active()"))
        s.lua.execute(b"t:Pause() t:Resume()")                            # a timer that is done: neither does anything
        s.run(2)
        self.assertEqual(self.fired(s), [])
        s.lua.execute(b"t:Restart()")                                     # set again: the same timer, as it was made
        self.assertTrue(s.lua.eval(b"t:Active()"))
        s.run(0.9)
        self.assertEqual(self.fired(s), [])
        s.run(0.2)
        self.assertEqual(self.fired(s), ["a"])

    def test_a_period_goes_on_from_when_it_was_due(self):
        s = self.start()
        s.lua.execute(b"t = Clock:Every(0.12, mark('e'))")
        s.run(1.3)                                                        # frames of 0.05 s: due at 0.12, 0.24 ... 1.20
        self.assertEqual(len(self.fired(s)), 10)                          # (from the call instead: 0.15, 0.30 ...: 8)
        s.lua.execute(b"t:Pause()")
        s.run(1)
        self.assertEqual(self.fired(s), [])
        s.lua.execute(b"t:Resume()")
        s.run(0.5)
        self.assertEqual(len(self.fired(s)), 4)
        s.lua.execute(b"t:Cancel()")
        s.run(1)
        self.assertEqual(self.fired(s), [])

    def test_late_by_several_periods_once(self):
        s = self.start()
        s.lua.execute(b"t = Clock:Every(1, mark('e'))")
        s.g("__run")(10.5)                                                # one frame ten periods long
        self.assertEqual(self.fired(s), ["e"])
        s.g("__run")(0.4)                                                 # its own beat: the next is at 11, not 11.5
        self.assertEqual(self.fired(s), [])
        s.g("__run")(0.2)
        self.assertEqual(self.fired(s), ["e"])
        s.lua.execute(b"t:Cancel()")

    def test_a_callback_ends_its_own_period(self):
        s = self.start()
        s.lua.execute(b"""
            n = 0
            Clock:Every(0.1, function(timer)
                n = n + 1
                if n == 3 then timer:Cancel() end
            end)
        """)
        s.run(2)
        self.assertEqual(s.g("n"), 3)
        self.assertEqual(s.lua.eval(b"Clock:Count()"), 0)

    def test_the_loading_screen_stops_the_clock(self):
        s = self.start()
        s.lua.execute(b"Clock:After(5, mark('timeout')) e = Clock:Every(1, mark('beat'))")
        s.run(2.05)
        self.assertEqual(self.fired(s), ["beat", "beat"])
        s.fire("PLAYER_LEAVING_WORLD")
        self.assertFalse(s.lua.eval(b"Clock.frame:IsShown()"))
        before = s.lua.eval(b"Clock:Now()")
        s.run(30)                                                         # the loading screen: nothing is due in it
        self.assertEqual(self.fired(s), [])
        self.assertEqual(s.lua.eval(b"Clock:Now()"), before)
        s.lua.execute(b"Clock:After(1, mark('set meanwhile'))")           # one set meanwhile: a second of the world
        s.fire("PLAYER_ENTERING_WORLD")
        self.assertTrue(s.lua.eval(b"Clock.frame:IsShown()"))
        s.run(0.9)
        self.assertEqual(self.fired(s), [])                               # no burst for the 30 s, no time lost
        s.run(0.2)
        self.assertEqual(self.fired(s), ["beat", "set meanwhile"])
        s.run(1.8)
        self.assertEqual(self.fired(s), ["beat"])                         # the timeout: 5 s of the world, at 3 still
        s.run(0.2)
        self.assertEqual(sorted(self.fired(s)), ["beat", "timeout"])
        s.lua.execute(b"e:Cancel()")
        s.fire("PLAYER_ENTERING_WORLD")                                   # (with no leaving before it, as at login)
        self.assertAlmostEqual(s.lua.eval(b"Clock.offset"), 30, places=6)

    def test_one_that_fails_does_not_stop_the_rest(self):
        s = self.start(errors=("boom",))                                  # (the one left at the end)
        s.lua.execute(b"""
            Clock:After(0.1, mark('a'))
            Clock:After(0.1, function() error('boom') end)
            Clock:After(0.1, mark('b'))
            e = Clock:Every(0.1, function() fired[#fired + 1] = 'e' error('boom') end)
        """)
        s.run(0.15)
        self.assertEqual(self.fired(s), ["a", "b", "e"])
        self.assertEqual(len(s.errors()), 2)
        self.assertIn("boom", s.errors()[0])
        s.lua.execute(b"__errors = {}")
        s.run(0.1)
        self.assertEqual(self.fired(s), ["e"])                            # the periodic one that failed still runs
        s.lua.execute(b"e:Cancel()")

    def test_what_it_takes(self):
        s = self.start()
        for call in (b"Clock:After(-1, mark('x'))", b"Clock:After('1', mark('x'))", b"Clock:After(1)",
                     b"Clock:Every(0, mark('x'))", b"Clock:After(0/0, mark('x'))", b"Clock:After(1, mark('x')):Restart(-1)"):
            with self.assertRaises(lupa.LuaError, msg=call):
                s.lua.execute(call)
        s.lua.execute(b"for _, t in ipairs(Clock.heap) do t:Cancel() end")
        self.assertEqual(s.lua.eval(b"Clock:Count()"), 0)


if __name__ == "__main__":
    unittest.main()
