"""指引 (Guide) under Lua 5.1 in the mock client: a highlight round a frame (by ui:<id>, path or name) or a rect of
pixels, a note, the map's pin, a tour the player steps through, and all of it put away (by guide.clear, or when the
extension goes off); what each answers of where it put things, and texts kept on the screen."""
import unittest

from kitmock import Session, click, lupa, py, texts


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Guide(unittest.TestCase):
    def start(self):
        s = Session(self)
        s.lua.execute(b"__events = {} WuxianKit:On('*', function(topic, data) "
                      b"__events[#__events + 1] = { topic = topic, data = data } end)")
        s.lua.execute(b"TestButton = CreateFrame('Button', 'TestButton', UIParent) "
                      b"TestButton.icon = TestButton:CreateTexture() HiddenThing = CreateFrame('Frame', 'HiddenThing', UIParent) "
                      b"HiddenThing:Hide()")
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

    def marks(self, s):
        """the highlight frames showing, each with its text"""
        out = []
        for f in (s.g("UIParent")[b"__kids"] or {}).values():
            if f[b"edges"] and f[b"shown"]:
                out.append(f[b"text"][b"text"].decode())
        return out

    def tour(self, s):
        return [e["data"] for e in py(s.g("__events")) or [] if e["topic"] == "guide.tour"]

    def test_pointing(self):
        s = self.start()
        self.assertEqual(self.call(s, "guide.highlight", "{ frame = 'TestButton', text = 'Click here' }"),
                         {"frame": "TestButton", "shown": True, "rect": [95, 163, 10, 10], "onscreen": True,
                          "clamped": False})
        self.assertEqual(self.call(s, "guide.highlight", "{ frame = 'TestButton.icon' }")["shown"], True)
        self.assertEqual(self.call(s, "guide.highlight", "{ frame = 'HiddenThing' }")["shown"], False)
        self.assertEqual(self.marks(s), ["Click here", "", ""])
        self.assertIn("no frame Nope.x", self.fails(s, "WuxianKit:Call('guide.highlight', { frame = 'Nope.x' })"))
        self.call(s, "guide.note", "{ text = 'Open your bags', title = 'Bags', frame = 'TestButton' }")
        note = s.g("WuxianKitGuideNote")
        self.assertEqual((note[b"shown"], texts(note)[:2]), (True, ["Bags", "Open your bags"]))
        click(note[b"ok"])
        self.assertFalse(note[b"shown"])
        self.assertEqual(self.call(s, "guide.waypoint", "{ x = 41.8, y = 62.3 }"), {"map": 2521, "x": 41.8, "y": 62.3})
        self.assertEqual((py(s.g("__waypoint"))["uiMapID"], s.g("__superTracked")), (2521, True))
        self.assertIn("map 947 takes no pin", self.fails(s, "WuxianKit:Call('guide.waypoint', { x = 1, y = 1, map = 947 })"))
        self.assertIn("x and y are 0 to 100", self.fails(s, "WuxianKit:Call('guide.waypoint', { x = 101, y = 1 })"))
        s.lua.execute(b"local info = C_Map.GetMapInfo C_Map.GetMapInfo = function(m) if m == 99999 then return nil end"
                      b" return info and info(m) or { mapID = m } end")
        self.assertIn("no map 99999", self.fails(s, "WuxianKit:Call('guide.waypoint', { x = 1, y = 1, map = 99999 })"))
        # an empty note or step says nothing: an error
        self.assertIn("text is empty", self.fails(s, "WuxianKit:Call('guide.note', { text = '' })"))
        self.assertIn("step 2: its text is empty",
                      self.fails(s, "WuxianKit:Call('guide.tour', { steps = { { text = 'a' }, { text = '' } } })"))
        self.call(s, "guide.clear")
        self.assertEqual((self.marks(s), s.g("__waypoint")), ([], None))      # its pin goes too
        self.call(s, "guide.waypoint", "{ x = 10, y = 10 }")
        s.lua.execute(b"__waypoint = UiMapPoint.CreateFromCoordinates(2521, 0.5, 0.5)")   # the player's own
        self.call(s, "guide.clear")
        self.assertEqual(py(s.g("__waypoint"))["position"], {"x": 0.5, "y": 0.5})

    def test_a_tour(self):
        s = self.start()
        self.call(s, "guide.tour", "{ title = 'Your first macro', steps = { { text = 'Open the macro window' }, "
                                   "{ text = 'Drag it to your bar', frame = 'TestButton' } } }")
        note = s.g("WuxianKitGuideNote")
        self.assertEqual(texts(note)[:2], ["Your first macro · 1/2", "Open the macro window"])
        self.assertEqual((note[b"next"][b"label"][b"text"], self.marks(s)), (b"Next", []))
        click(note[b"next"])
        self.assertEqual((texts(note)[1], note[b"next"][b"label"][b"text"], len(self.marks(s))),
                         ("Drag it to your bar", b"Done", 1))
        click(note[b"next"])
        self.assertEqual([(t["step"], t["state"]) for t in self.tour(s)], [(1, "shown"), (2, "shown"), (2, "done")])
        self.assertFalse(note[b"shown"])
        self.assertEqual(self.call(s, "guide.tour", "{ steps = { { text = 'one' }, { text = 'two' } } }"), {"steps": 2})
        self.call(s, "guide.clear")
        self.assertEqual(self.tour(s)[-1], {"step": 1, "of": 2, "state": "closed"})
        self.assertIn("step 1: no frame Gone", self.fails(s, "WuxianKit:Call('guide.tour', { steps = { { text = 'x', frame = 'Gone' } } })"))
        self.call(s, "guide.highlight", "{ frame = 'TestButton' }")
        s.lua.execute(b"WuxianKit:Call('kit.extension.set', { extension = 'guide', value = false })")
        s.run(1.1)                                                           # (the window's wait)
        click(s.g("WuxianKitProposal")[b"run"])                              # off: all of it put away
        self.assertEqual(self.marks(s), [])


    def test_a_tour_taken_over_and_the_agents_words(self):
        """a note in place of a tour going on ends the tour as closed; the agent's words show escaped, lines kept"""
        s = self.start()
        self.call(s, "guide.tour", "{ steps = { { text = 'one' }, { text = 'two' } } }")
        self.call(s, "guide.note", "{ text = 'A |cff000000hidden|r note' }")
        self.assertEqual(self.tour(s)[-1], {"step": 1, "of": 2, "state": "closed"})
        self.assertIn("A ||cff000000hidden||r note", texts(s.g("WuxianKitGuideNote")))

    # -- v2: names, rects, receipts --------------------------------------------------------------------------------------

    def scaled(self, s):
        """a screen of 2048 x 1536 pixels and a UI scale of 0.75: one UI unit is 1.5 pixels. place(f, l, b, w, h) in UI
        units; px(...) the same in pixels from the top left"""
        s.lua.execute(b"function GetPhysicalScreenSize() return 2048, 1536 end "
                      b"getmetatable(UIParent).GetEffectiveScale = function() return 0.75 end "
                      b"function place(f, l, b, w, h) f.__rect = { l, b, w, h } return f end")
        return 1.5

    def mark(self, s, text):
        """the highlight showing with this text"""
        for f in (s.g("UIParent")[b"__kids"] or {}).values():
            if f[b"edges"] and f[b"shown"] and f[b"text"][b"text"] and f[b"text"][b"text"].decode() == text:
                return f
        self.fail(f"no highlight {text!r}")

    def box(self, m, u):
        """a highlight's text box in pixels: x, y, w, h (from its place by the glow, m.area)"""
        area, point = py(m[b"area"]), m[b"box"][b"point"]
        self.assertEqual((point[1], point[3]), (b"TOPLEFT", b"TOPLEFT"))
        return area[0] + point[4] * u, area[1] - point[5] * u, m[b"box"][b"w"] * u, m[b"box"][b"h"] * u

    def test_frames_by_ref_path_and_name(self):
        s = self.start()
        s.lua.execute(b"TestButton.Inner = CreateFrame('Frame', nil, TestButton) Second = CreateFrame('Frame', nil, TestButton) "
                      b"Locked = CreateFrame('Frame', 'Locked', UIParent) Locked.forbidden = true "
                      b"WuxianKit.UITree.Frame = function(_, id) if tonumber(id) == 7 then return Second end end")
        self.assertTrue(self.call(s, "guide.highlight", "{ frame = 'ui:7' }")["shown"])
        self.assertIn("no node ui:8 now", self.fails(s, "WuxianKit:Call('guide.highlight', { frame = 'ui:8' })"))
        # with no T:Resolve, the guide walks a path itself: fields, and [n] for the n-th child frame (as Tree.lua writes)
        s.lua.execute(b"WuxianKit.UITree.Resolve = nil")
        self.assertEqual(self.call(s, "guide.highlight", "{ frame = 'TestButton[2]' }")["frame"], "TestButton[2]")
        self.assertTrue(s.lua.eval(b"WuxianKit.UITree.Rect ~= nil"))
        self.assertIn("no frame TestButton[3]", self.fails(s, "WuxianKit:Call('guide.highlight', { frame = 'TestButton[3]' })"))
        self.call(s, "guide.note", "{ text = 'in', frame = 'TestButton.Inner' }")
        # the tree's own T:Resolve first, when it is there; the walk still behind it
        s.lua.execute(b"WuxianKit.UITree.Resolve = function(_, p) if p == 'Second-by-tree' then return Second end end")
        self.assertTrue(self.call(s, "guide.highlight", "{ frame = 'Second-by-tree' }")["shown"])
        self.assertTrue(self.call(s, "guide.highlight", "{ frame = 'TestButton.icon' }")["shown"])
        self.assertIn("Locked is forbidden", self.fails(s, "WuxianKit:Call('guide.highlight', { frame = 'Locked' })"))
        self.call(s, "guide.tour", "{ steps = { { text = 'a', frame = 'TestButton[1]' } } }")
        self.assertEqual(len(self.marks(s)), 1)

    def test_a_rect_of_pixels(self):
        s = self.start()
        u = self.scaled(s)
        out = self.call(s, "guide.highlight", "{ rect = { 300, 200, 45, 45 }, text = 'Here' }")
        self.assertEqual(out, {"shown": True, "rect": [293, 193, 60, 60], "onscreen": True, "clamped": False})
        m = self.mark(s, "Here")
        point = m[b"point"]                                   # pixels into UIParent's units: 300 / 1.5 = 200, less PAD
        self.assertEqual((point[1], point[4], round(point[5], 3)), (b"TOPLEFT", 195, round(5 - 200 / u, 3)))
        self.assertTrue(s.lua.eval(b"function(m) return m.point[2] == UIParent end")(m))
        self.assertEqual((m[b"w"], m[b"h"]), (40, 40))
        self.assertFalse(self.call(s, "guide.highlight", "{ rect = { 3000, 10, 20, 20 } }")["onscreen"])
        for args, why in (("{ frame = 'TestButton', rect = { 1, 1, 1, 1 } }", "give frame or rect"),
                          ("{ text = 'x' }", "give frame or rect"),
                          ("{ rect = { 1, 2, 3 } }", "rect is [x, y, w, h]"),
                          ("{ rect = { 1, 2, 0, 5 } }", "w and h above 0")):
            self.assertIn(why, self.fails(s, f"WuxianKit:Call('guide.highlight', {args})"))

    def test_where_a_frame_is(self):
        """onscreen: any of it on the screen; a secret place: secret, no rect; no place: not on the screen"""
        s = self.start()
        self.scaled(s)
        s.lua.execute(b"place(CreateFrame('Frame', 'OffLeft', UIParent), -100, 300, 50, 20) "
                      b"place(CreateFrame('Frame', 'Edge', UIParent), -10, 300, 50, 20) "
                      b"place(CreateFrame('Frame', 'Hush', UIParent), '<secret>1', 300, 50, 20) "
                      b"Nowhere = CreateFrame('Frame', 'Nowhere', UIParent) Nowhere.GetRect = function() end")
        self.assertEqual(self.call(s, "guide.highlight", "{ frame = 'OffLeft' }"),
                         {"frame": "OffLeft", "shown": True, "rect": [-157, 1049, 90, 45], "onscreen": False})
        self.assertTrue(self.call(s, "guide.highlight", "{ frame = 'Edge' }")["onscreen"])
        self.assertEqual(self.call(s, "guide.highlight", "{ frame = 'Hush', text = 'x' }"),
                         {"frame": "Hush", "shown": True, "secret": True})
        self.assertEqual(self.call(s, "guide.highlight", "{ frame = 'Nowhere' }"),
                         {"frame": "Nowhere", "shown": True, "onscreen": False})
        self.assertEqual(self.call(s, "guide.note", "{ text = 'x', frame = 'Hush' }"), {"shown": True})
        self.assertEqual(self.call(s, "guide.note", "{ text = 'x', frame = 'HiddenThing' }")["shown"], False)

    def test_texts_kept_on_the_screen(self):
        """by the left edge, at the bottom (the action bar's second button, seen in the game: its text's first word cut
        off), the text goes above and in; mid-screen it stays centered under"""
        s = self.start()
        u = self.scaled(s)
        s.lua.execute(b"place(CreateFrame('Button', 'Bar2', UIParent), 0, 0, 30, 30) "
                      b"place(CreateFrame('Button', 'Mid', UIParent), 400, 400, 30, 30) "
                      b"place(CreateFrame('Button', 'Right', UIParent), 1340, 600, 25, 25)")
        text = "Heroic Strike is here"
        out = self.call(s, "guide.highlight", f"{{ frame = 'Bar2', text = '{text}' }}")
        self.assertEqual((out["rect"], out["onscreen"], out["clamped"]), ([-7, 1484, 60, 60], True, True))
        x, y, w, h = self.box(self.mark(s, text), u)
        self.assertEqual(x, 0)                                # moved in to the left edge
        self.assertLessEqual(y + h, out["rect"][1])           # above the glow
        self.assertEqual((w, h), (163 * u, 24 * u))
        s.lua.execute(b"WuxianKit:Call('guide.clear')")
        out = self.call(s, "guide.highlight", f"{{ frame = 'Mid', text = '{text}' }}")
        self.assertFalse(out["clamped"])
        m = self.mark(s, text)
        x, y, w, h = self.box(m, u)
        gx, gy, gw, gh = py(m[b"area"])
        self.assertEqual((x + w / 2, y), (gx + gw / 2, gy + gh + 6 * u))      # centered, under it
        s.lua.execute(b"WuxianKit:Call('guide.clear')")
        self.assertTrue(self.call(s, "guide.highlight", f"{{ frame = 'Right', text = '{text}' }}")["clamped"])
        x, y, w, h = self.box(self.mark(s, text), u)
        self.assertEqual(x + w, 2048)
        # the note: mid-screen, by the bar's button (above, moved in), by the one mid-screen (under, centered)
        self.assertEqual(self.call(s, "guide.note", "{ text = 'x' }"),
                         {"shown": True, "rect": [784, 491, 480, 135], "clamped": False})
        self.assertEqual(self.call(s, "guide.note", "{ text = 'x', frame = 'Bar2' }"),
                         {"shown": True, "rect": [0, 1308, 480, 135], "clamped": True})
        note = s.g("WuxianKitGuideNote")
        self.assertEqual((note[b"point"][1], note[b"point"][4], note[b"point"][5]), (b"TOPLEFT", 0, 122))
        self.assertTrue(s.lua.eval(b"function(n) return n.point[2] == Bar2 end")(note))   # it follows its frame
        self.assertEqual(self.call(s, "guide.note", "{ text = 'x', frame = 'Mid' }"),
                         {"shown": True, "rect": [383, 984, 480, 135], "clamped": False})

    def test_a_glow_to_be_seen(self):
        """a thick bright edge, dark inside it, two soft bands outside it that breathe"""
        s = self.start()
        self.call(s, "guide.highlight", "{ frame = 'TestButton', text = 'Glow' }")
        m = self.mark(s, "Glow")
        edges, glows, lines = (list(m[k].values()) for k in (b"edges", b"glows", b"lines"))
        self.assertEqual((len(edges), len(glows), len(lines)), (4, 8, 4))
        self.assertEqual(sorted(e[b"h"] or e[b"w"] for e in edges), [4, 4, 4, 4])
        self.assertEqual(list(edges[0][b"rgb"].values())[:3], [1, 0.86, 0.25])
        self.assertEqual(list(lines[0][b"rgb"].values())[:3], [0, 0, 0])
        onupdate = m[b"scripts"][b"OnUpdate"]                   # (the mock runs it at each frame; called here too)
        s.run(0.3)
        onupdate(m)
        alphas = {round(g[b"alpha"], 3) for g in glows}
        s.run(0.2)
        onupdate(m)
        self.assertNotEqual(alphas, {round(g[b"alpha"], 3) for g in glows})

    def test_what_clear_put_away(self):
        s = self.start()
        self.assertEqual(self.call(s, "guide.clear"), {"highlights": 0, "notes": 0, "tour": False, "pin": False})
        self.call(s, "guide.highlight", "{ frame = 'TestButton' }")
        self.call(s, "guide.highlight", "{ rect = { 10, 10, 40, 40 } }")
        self.call(s, "guide.note", "{ text = 'x' }")
        self.call(s, "guide.waypoint", "{ x = 10, y = 10 }")
        self.assertEqual(self.call(s, "guide.clear"), {"highlights": 2, "notes": 1, "tour": False, "pin": True})
        self.call(s, "guide.tour", "{ steps = { { text = 'one', frame = 'TestButton' }, { text = 'two' } } }")
        self.call(s, "guide.waypoint", "{ x = 10, y = 10 }")
        s.lua.execute(b"__waypoint = UiMapPoint.CreateFromCoordinates(2521, 0.5, 0.5)")   # the player's own: kept
        self.assertEqual(self.call(s, "guide.clear"), {"highlights": 1, "notes": 1, "tour": True, "pin": False})
        self.assertEqual(self.tour(s)[-1]["state"], "closed")

    def test_panels_and_watching_shut_at_each_login(self):
        """界面树, 界面镜像, 状态机 are one switch each: the page's button (gold while open, its hint a tooltip, one line
        under the row) and /wk tree, /wk mirror, /wk sm; no option besides. They, and 持续跟踪界面, last until the next
        login or reload: never kept on from one time to the next"""
        s = self.start()
        guide = s.ns[b"extensions"][b"guide"]
        self.assertEqual(sorted(py(guide[b"optionOrder"])), ["poll", "watch"])     # the settings only
        db = lambda s: [bool(s.lua.eval(f"WuxianKit:Extension('guide').db.{n}".encode())) for n in ("inspector", "mirror", "smdebug")]
        self.assertEqual(db(s), [False] * 3)
        slash = s.g("SlashCmdList")[b"WUXIANKIT"]
        slash(b"")                                                                   # the window, on the guide's page
        w = s.g("WuxianKitWindow")
        items = w[b"items"]
        click(next(items[i] for i in range(1, len(items) + 1) if items[i][b"id"] == b"guide"))
        def buttons():
            b = w[b"buttons"]
            return {b[i][b"label"][b"text"].decode(): b[i] for i in range(1, len(b) + 1) if b[i][b"shown"]}
        names = ("UI tree", "UI mirror", "Machine debugger")
        self.assertEqual([bool(buttons()[n][b"primary"]) for n in names], [False] * 3)
        checks = w[b"checks"]
        shown = [checks[i][b"label"][b"text"].decode() for i in range(1, len(checks) + 1) if checks[i][b"shown"]]
        self.assertFalse(set(names) & set(shown))                                   # no check box for them
        self.assertEqual(texts(w[b"body"]).count("Off again after a login or reload."), 1)
        tip = buttons()["UI mirror"]
        tip[b"scripts"][b"OnEnter"](tip)
        tip[b"scripts"][b"OnLeave"](tip)
        self.assertEqual(py(s.g("GameTooltip")[b"lines"]), ["The UI as an agent reads it: the windows drawn again from "
                                                            "that data as wireframes, in a floating panel, as you play.\n/wk mirror"])
        click(buttons()["UI tree"])                                                  # the button
        slash(b"mirror")                                                             # the command: the page drawn again
        slash(b"sm")
        self.assertEqual(db(s), [True] * 3)
        self.assertEqual([bool(buttons()[n][b"primary"]) for n in names], [True] * 3)
        s.g("WuxianKitStateDebugger")[b"close"].Click(s.g("WuxianKitStateDebugger")[b"close"])   # its own close
        self.assertEqual(db(s), [True, True, False])
        self.assertEqual([bool(buttons()[n][b"primary"]) for n in names], [True, True, False])
        slash(b"sm")
        s.ns[b"SetOption"](guide, b"watch", True)
        self.assertTrue(s.lua.eval(b"WuxianKit.UITree.watch.on"))
        s2 = s.reload()
        s2.login()
        s2.run(1)
        self.assertEqual(db(s2), [False] * 3)
        self.assertFalse(s2.lua.eval(b"WuxianKit:Extension('guide'):Get('watch')"))
        self.assertFalse(s2.lua.eval(b"WuxianKit.UITree.watch.on"))
        self.assertEqual(s2.errors(), [])

if __name__ == "__main__":
    unittest.main()
