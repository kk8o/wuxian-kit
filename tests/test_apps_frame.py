"""The wake of an app without a digest (Core/Apps/Deliver.lua's Soon and Flush): the items of one frame go as one wake
at the next frame (a state tree's batch of six cells: one wake of six, not six), each frame its own wake; control and
player items at once, with what came before them; a run that stops in the frame sends them before its end, one opened
again hears only its own, a temporary app dropped gets nothing after; a reload before the frame: the ticker sends what
was held."""
import unittest

import test_state_out
from kitmock import lupa, py
from test_delivery import DeliveryCase, TAKE
from test_standalone import bridge


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class StateBatch(unittest.TestCase):
    # test_state_out's session (its tests are not inherited: they run there)
    start, do, get = test_state_out.StateOut.start, test_state_out.StateOut.do, test_state_out.StateOut.get

    def test_a_patch_of_six_cells_is_one_wake(self):
        s = self.start(saved={"WoWBridge": bridge("0.9.7", emit=TAKE)})
        self.get(s, "__fns['kit.app.open']({ app = 'mir', lease = 0, temp = { hear = { 'state:demo' } } })")
        got = lambda: [w for w in self.get(s, "__got") or [] if w["app"] == "mir"]
        n = self.get(s, "p:Patch({ n = 1, s = 'a', t = { k = 1 }, ['w.Mail.open'] = true, ['w.Bank.open'] = true, "
                        "['big.x'] = 'y' }, 'EVENT')")
        self.assertEqual(n, 6)
        self.assertEqual(got(), [])                                       # not yet: at the next frame
        s.frame()
        ws = got()
        self.assertEqual(len(ws), 1)
        self.assertEqual((ws[0]["reason"], ws[0]["seq"], len(ws[0]["items"])), ("item", 1, 6))
        ids = [i["seq"] for i in ws[0]["items"]]
        self.assertEqual(ids, sorted(ids))                                # in the tree's order
        self.assertTrue(all(i["batch"] == ids[0] for i in ws[0]["items"]))
        s.run(3)
        self.assertEqual(len(got()), 1)                                   # and nothing after it


class Frames(DeliveryCase):
    def test_two_frames_two_wakes(self):
        s = self.start()
        self.opens(s, "{ app = 'p', hear = { 'dg:a' }, lease = 0 }")
        self.push(s, "a")
        s.frame()
        self.push(s, "b", "c")
        ws = self.got(s, "p")                                             # (the next frame)
        self.assertEqual(self.texts(ws), [["a"], ["b", "c"]])
        self.assertEqual([w["reason"] for w in ws], ["item", "item"])
        self.chained(ws)
        self.assertEqual(self.wakes(s, "p"), ws)                          # the bus: each once
        s.run(3)
        self.assertEqual(len(self.got(s, "p")), 2)

    def test_control_and_player_items_go_at_once(self):
        s = self.start()
        self.opens(s, "{ app = 'v', hear = { 'dg:a' }, controls = { 'mute' }, say = true, lease = 0 }")
        self.push(s, "before")
        self.assertIs(s.lua.eval(b"WuxianKit:AppSay('v', 'now')"), True)
        ws = py(s.g("__got"))                                             # (read without a frame)
        self.assertEqual(len(ws), 1)
        self.assertEqual([(i["source"], i["text"]) for i in ws[0]["items"]],
                         [("dg", "before"), ("player", "now")])           # what came before it, with it, in order
        self.assertIs(s.lua.eval(b"(WuxianKit:AppControl('v', 'mute'))"), True)
        self.assertEqual(s.lua.eval(b"#__got"), 2)
        ws = self.got(s, "v")
        self.assertEqual([[i["source"] for i in w["items"]] for w in ws], [["dg", "player"], ["control"]])
        self.chained(ws)

    def test_a_run_that_stops_before_the_frame(self):
        s = self.start()
        self.opens(s, "{ app = 'p', hear = { 'dg:a' }, lease = 0 }")
        self.push(s, "a", "b")
        self.agent(s, "kit.app.stop", "{ app = 'p' }")                   # in the same frame
        order = [e["topic"] for e in self.lua(s, "__events") if e["topic"] in ("app.p", "kit.app")]
        self.assertEqual(order[-2:], ["app.p", "kit.app"])                # what it heard, then its end
        self.assertEqual(self.texts(self.got(s, "p")), [["a", "b"]])
        s.run(3)
        self.assertEqual(len(self.got(s, "p")), 1)

        self.agent(s, "kit.app.open", "{ app = 'p' }")                   # stopped and opened again in one frame
        self.push(s, "c")
        self.agent(s, "kit.app.stop", "{ app = 'p' }")
        self.agent(s, "kit.app.open", "{ app = 'p' }")
        self.push(s, "d")
        ws = self.got(s, "p")
        self.assertEqual([(w["seq"], [i["text"] for i in w["items"]]) for w in ws[1:]], [(1, ["c"]), (1, ["d"])])

    def test_a_temporary_app_stopped_before_the_frame(self):
        s = self.start()
        self.call(s, "kit.app.open", "{ app = 't', lease = 0, temp = { hear = { 'dg:a' } } }")
        self.push(s, "a")
        self.call(s, "kit.app.stop", "{ app = 't' }")                    # it goes with its run
        self.assertEqual(self.texts(self.got(s, "t")), [["a"]])
        self.push(s, "b")                                                 # nobody hears for it now
        s.run(3)
        self.assertEqual(self.texts(self.got(s, "t")), [["a"]])

    def test_a_reload_before_the_frame(self):
        s = self.start()
        self.opens(s, "{ app = 'p', hear = { 'dg:a' }, lease = 0 }")
        self.push(s, "one")
        one = self.got(s, "p")[0]["next"]
        self.push(s, "two", "three")                                      # held: the UI reloads before the next frame
        s2 = self.start(s.reload())
        s2.run(2)                                                         # the ticker sends them
        ws = self.got(s2, "p")
        self.assertEqual([(w["seq"], w["reason"], w["after"], [i["text"] for i in w["items"]]) for w in ws],
                         [(2, "item", one, ["two", "three"])])
        s2.run(5)
        self.assertEqual(len(self.got(s2, "p")), 1)


if __name__ == "__main__":
    unittest.main()
