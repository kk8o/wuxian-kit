"""Putting back what a failed or stopped proposal ran (Proposals.lua), under Lua 5.1 in the mock client: a step whose
restore fails is told (the proposal's error and left, the player's line) and kept in the history,
where it can be undone later; a step that cannot be put back (a message sent) is kept there too; a failure in combat
(a step that did not show in time, an extension turned off meanwhile) puts back after combat, never in it, the proposal
saying so meanwhile; at logout what still waits for it (put back after combat, paused or cancelled half way in
combat, a step waiting to show) is kept in the history."""
import unittest
from unittest import mock

import kitmock
from kitmock import Session, lupa, py

RB = b"""
local x = WuxianKit:Extension('rb', { title = 'RB' })
x:Do('a', { title = 'a', args = {}, snapshot = function() return 1 end,
	restore = function() __aBack = (__aBack or 0) + 1 end, apply = function() __a = true end })
x:Do('b', { title = 'b', args = {}, snapshot = function() return 1 end,
	restore = function() if not __bFixed then error('cannot put back') end __bBack = true end,
	apply = function() __b = true end })
x:Do('c', { title = 'c', args = {}, apply = function() error('boom') end })
x:Say('hi', { title = 'hi', args = {}, apply = function() __said = (__said or 0) + 1 end })
x:Do('slow', { title = 'slow', args = {}, snapshot = function() return 1 end,
	restore = function() __back = { InCombatLockdown() } end,
	apply = function() end, settled = function() return __shows end, settleTime = 1 })
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class RollBack(unittest.TestCase):
    def start(self):
        real = kitmock.run_files

        def keep_ns(test, lua, folder, ns=None):          # the core's private table, as __ns
            ns = real(test, lua, folder, ns)
            if folder == kitmock.KIT_DIR:
                lua.globals()[b"__ns"] = ns
            return ns

        with mock.patch.object(kitmock, "run_files", keep_ns):
            s = Session(self)
        s.lua.execute(b"__events = {} WuxianKit:On('kit.proposal', function(_, p) __events[#__events + 1] = p end)")
        s.login()
        s.run(1)
        s.lua.execute(RB)
        s.run(0.1)
        return s

    def propose(self, s, *caps):
        steps = ", ".join(f"{{ 'rb.{c}', {{}} }}" for c in caps)
        s.lua.execute(f"__p = WuxianKit:Propose({{ {steps} }}, {{ source = 'agent' }})".encode())
        return s.g("__p")[b"id"]

    def proposal(self, s, pid):
        return py(s.lua.eval(f"WuxianKit:Proposal({pid})".encode()))

    def history(self, s):
        return py(s.g("WuxianKitDB")).get("history") or []

    def test_a_step_that_cannot_be_put_back(self):
        """a, b ran and c failed: a is put back, b's restore fails. Its error goes to the proposal (error, left); the
        player reads which step was not put back; b is kept in the history, undoable once its restore works again"""
        s = self.start()
        pid = self.propose(s, "a", "b", "c")
        s.ns[b"Act"](b"run", pid)
        p = self.proposal(s, pid)
        self.assertEqual(p["state"], "failed")
        self.assertEqual(p["left"], [2])
        self.assertIn("step 3 (rb.c): ", p["error"])
        self.assertIn("not put back: step 2 (rb.b): ", p["error"])
        self.assertIn("cannot put back", p["error"])
        self.assertTrue(p["undoable"])
        self.assertEqual((s.g("__aBack"), s.g("__bBack")), (1, None))
        line = [l for l in s.lines if f"#{pid}" in l][-1]
        self.assertIn(f"Proposal #{pid} failed at step 3 (c)", line)
        self.assertIn("earlier steps rolled back except step 2 (kept in the history)", line)
        self.assertEqual(s.errors(), [])
        h = self.history(s)
        self.assertEqual(len(h), 1)
        self.assertEqual((h[0]["id"], [x["cap"] for x in h[0]["steps"]], h[0]["undoable"]), (pid, ["rb.b"], True))
        self.assertEqual([e["id"] for e in py(s.lua.eval(b"WuxianKit:Call('kit.history')"))], [pid])
        s.lua.execute(b"__bFixed = true")
        self.assertTrue(s.ns[b"Act"](b"undo", pid))
        self.assertEqual((s.g("__aBack"), s.g("__bBack")), (1, True))  # only b: a was put back already
        self.assertTrue(self.history(s)[0]["undone"])

    def test_all_put_back(self):
        """every step put back: the line says so, nothing goes to the history"""
        s = self.start()
        pid = self.propose(s, "a", "c")
        s.ns[b"Act"](b"run", pid)
        p = self.proposal(s, pid)
        self.assertEqual((p["state"], p.get("left")), ("failed", None))
        self.assertIn(f"Proposal #{pid} failed at step 2 (c); earlier steps rolled back", s.chat())
        self.assertEqual((s.g("__aBack"), self.history(s), s.errors()), (1, [], []))

    def test_a_message_sent_stays(self):
        """a message sent before a step failed cannot be taken back: the line says it was not put back, the history
        keeps it (not undoable)"""
        s = self.start()
        pid = self.propose(s, "hi", "a", "c")
        s.ns[b"Act"](b"run", pid)
        p = self.proposal(s, pid)
        self.assertEqual((p["state"], p["left"], s.g("__said"), s.g("__aBack")), ("failed", [1], 1, 1))
        self.assertIn("step 1 (rb.hi): it cannot be undone", p["error"])
        self.assertIn("earlier steps rolled back except step 1 (kept in the history)", s.chat())
        h = self.history(s)
        self.assertEqual(([x["cap"] for x in h[0]["steps"]], h[0].get("undoable")), (["rb.hi"], None))
        self.assertEqual(s.errors(), [])

    def test_a_step_that_did_not_show_in_combat(self):
        """the step did not show in time and combat began meanwhile: it fails, but what ran is put back after combat,
        not in it; meanwhile the proposal says so (rollback = "combat")"""
        s = self.start()
        pid = self.propose(s, "slow")
        s.ns[b"Act"](b"run", pid)
        s.g("__combat")(True)
        s.run(2)
        p = self.proposal(s, pid)
        self.assertEqual((p["state"], p.get("rollback")), ("failed", "combat"))
        self.assertIsNone(s.g("__back"))
        self.assertIn(f"Proposal #{pid} failed at step 1 (slow); what ran is put back after combat", s.chat())
        s.g("__combat")(False)
        self.assertEqual(py(s.g("__back")), [False])
        p = self.proposal(s, pid)
        self.assertEqual((p["state"], p.get("rollback")), ("failed", None))
        self.assertIn(f"Proposal #{pid}; earlier steps rolled back", s.chat())
        events = [e for e in py(s.g("__events")) if e["id"] == pid]
        self.assertEqual([(e["state"], e.get("rollback")) for e in events[-2:]], [("failed", "combat"), ("failed", None)])
        self.assertEqual((self.history(s), s.errors()), ([], []))

    def test_an_extension_off_in_combat(self):
        """its extension turned off while a step waited to show, in combat: put back after combat"""
        s = self.start()
        pid = self.propose(s, "slow")
        s.ns[b"Act"](b"run", pid)
        s.g("__combat")(True)
        s.lua.execute(b"__ns.Switch('rb', false)")
        self.assertEqual(self.proposal(s, pid)["state"], "failed")
        self.assertIsNone(s.g("__back"))
        s.g("__combat")(False)
        self.assertEqual(py(s.g("__back")), [False])
        self.assertEqual(s.errors(), [])

    def test_out_of_combat_at_once(self):
        """out of combat a step that did not show in time is put back at once"""
        s = self.start()
        pid = self.propose(s, "slow")
        s.ns[b"Act"](b"run", pid)
        s.run(2)
        self.assertEqual((self.proposal(s, pid)["state"], py(s.g("__back"))), ("failed", [False]))
        self.assertIn(f"Proposal #{pid} failed at step 1 (slow); earlier steps rolled back", s.chat())

    def test_logout_before_it_was_put_back(self):
        """the player logs out before combat ends: what still waits to be put back is kept in the history"""
        s = self.start()
        pid = self.propose(s, "a", "slow")
        s.ns[b"Act"](b"run", pid)
        s.g("__combat")(True)
        s.run(2)
        self.assertEqual(self.history(s), [])
        s.fire("PLAYER_LOGOUT")
        h = self.history(s)
        self.assertEqual((h[0]["id"], [x["cap"] for x in h[0]["steps"]], h[0]["undoable"]), (pid, ["rb.a", "rb.slow"], True))

    def paused(self, s):
        """slow ran and showed in combat; a must wait for the end of it: paused half way (queued, resume)"""
        pid = self.propose(s, "slow", "a")
        s.ns[b"Act"](b"run", pid)
        s.g("__combat")(True)
        s.lua.execute(b"__shows = true")
        s.run(0.6)
        self.assertEqual((self.proposal(s, pid)["state"], s.g("__a")), ("queued", None))
        return pid

    def test_logout_while_paused_half_way(self):
        """paused half way by combat, the player logs out before it ends: what ran is kept in the history (undoable)"""
        s = self.start()
        pid = self.paused(s)
        s.fire("PLAYER_LOGOUT")
        h = self.history(s)
        self.assertEqual([(e["id"], [x["cap"] for x in e["steps"]], e["undoable"]) for e in h], [(pid, ["rb.slow"], True)])
        self.assertEqual(s.errors(), [])

    def test_logout_while_cancelled_in_combat(self):
        """cancelled while paused in combat (put back when it ends), then logout before that: kept in the history"""
        s = self.start()
        pid = self.paused(s)
        s.g("SlashCmdList")[b"WUXIANKIT"](f"no {pid}".encode())
        self.assertIsNone(s.g("__back"))
        s.fire("PLAYER_LOGOUT")
        h = self.history(s)
        self.assertEqual([(e["id"], [x["cap"] for x in e["steps"]], e["undoable"]) for e in h], [(pid, ["rb.slow"], True)])
        self.assertEqual(s.errors(), [])

    def test_logout_while_a_step_waits_to_show(self):
        """logout while a step waits to show in the game: what ran, that step too, is kept in the history"""
        s = self.start()
        pid = self.propose(s, "a", "slow")
        s.ns[b"Act"](b"run", pid)
        self.assertEqual(self.proposal(s, pid)["state"], "running")
        s.fire("PLAYER_LOGOUT")
        h = self.history(s)
        self.assertEqual([(e["id"], [x["cap"] for x in e["steps"]], e["undoable"]) for e in h],
                         [(pid, ["rb.a", "rb.slow"], True)])
        self.assertEqual(s.errors(), [])


if __name__ == "__main__":
    unittest.main()
