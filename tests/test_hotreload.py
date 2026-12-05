"""A hot reload under Lua 5.1 in the mock client: an extension's files run again (无限工坊's load). What a run registers
takes the place of the run before's once it is registered again (ext:On per event, ext:Every, ext:Button per label,
ext:Command per word), so that code without a guard registers each once and code behind a guard of its own (the
template's ns.hooked) keeps what the first run registered; ext.loads counts the runs; ext:Hook and ext:HookScript hook
once and call the fn registered last, only while the extension is on."""
import unittest

from kitmock import KIT_DIR, Session, lupa, py

# the extension's first file, without a guard: counts what reaches each of its handlers in __hits (by name)
MAIN = r"""
local ext = WuxianKit:Extension("hot", { title = "Hot" })
__hot = ext
ext:On("PLAYER_TARGET_CHANGED", function() __hits.event = (__hits.event or 0) + 1 end)
ext:Every(1, function() __hits.timer = (__hits.timer or 0) + 1 end)
ext:Button("Go", function() __hits.button = "go%d" end)
ext:Command("hotgo", function() __hits.command = (__hits.command or 0) + 1 end, "go")
ext:See("now", { doc = "Returns the run.", run = function() return { loads = ext.loads } end })
"""

# its second file: the same object without info, a handler of the same event
SECOND = r"""
local ext = WuxianKit:Extension("hot")
ext:On("PLAYER_TARGET_CHANGED", function() __hits.second = (__hits.second or 0) + 1 end)
"""

# the 无限工坊 template's way: registered once, behind a guard in the addon's own table
GUARDED = r"""
local ns = __ns
local ext = WuxianKit:Extension("held", { title = "Held" })
__held = ext
if not ns.hooked then ns.hooked = true
	for _, event in ipairs({ "PLAYER_TARGET_CHANGED", "ZONE_CHANGED" }) do
		ext:On(event, function(self, event) __hits[event] = (__hits[event] or 0) + 1 end)
	end
	ext:Every(1, function() __hits.timer = (__hits.timer or 0) + 1 end)
end
"""


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class HotReload(unittest.TestCase):
    def start(self):
        s = Session(self)
        s.login()
        s.run(1)
        s.lua.execute(b"__hits = {} __ns = {}")
        self.addCleanup(lambda: self.assertEqual(s.errors(), []))
        return s

    def files(self, s, *chunks):
        """the files run, as the client or 无限工坊's load runs them; then the next frame (another addon's extension
        goes on once its files have run)"""
        for chunk in chunks:
            s.lua.execute(chunk.encode())
        s.run(0.1)

    def hits(self, s):
        got = py(s.g("__hits")) or {}
        s.lua.execute(b"__hits = {}")
        return got

    def command(self, s, word):
        s.lua.execute(f"local ns = ... local c = ns.Commands()[{word!r}] c.fn(c.ext, '')".encode(), s.ns)

    def test_without_a_guard_once(self):
        s = self.start()
        self.files(s, MAIN % 1, SECOND)
        self.assertTrue(s.lua.eval(b"__hot.active"))
        self.assertEqual(s.lua.eval(b"__hot.loads"), 1)
        self.hits(s)
        s.fire("PLAYER_TARGET_CHANGED")                                     # one run, two files: both handlers
        self.assertEqual(self.hits(s), {"event": 1, "second": 1})
        for n in (2, 3):                                                    # loaded twice more
            self.files(s, MAIN % n, SECOND)
        self.assertEqual(s.lua.eval(b"__hot.loads"), 3)
        self.assertEqual(py(s.lua.eval(b"WuxianKit:Call('hot.now')")), {"loads": 3})
        self.hits(s)
        s.fire("PLAYER_TARGET_CHANGED")
        self.command(s, "hotgo")
        s.lua.execute(b"__hot.buttons[1].fn(__hot)")
        s.run(1.5)
        self.assertEqual(self.hits(s), {"event": 1, "second": 1, "timer": 1, "command": 1, "button": "go3"})
        self.assertEqual((s.lua.eval(b"#__hot.buttons"), s.lua.eval(b"#__hot.timers")), (1, 1))

    def test_with_a_guard_kept_once(self):
        s = self.start()
        self.files(s, GUARDED)
        for _ in range(2):
            self.files(s, GUARDED)                                          # the guard: nothing registered again
        self.assertEqual(s.lua.eval(b"__held.loads"), 3)
        self.hits(s)
        s.fire("PLAYER_TARGET_CHANGED")
        s.fire("ZONE_CHANGED")
        s.run(1.5)
        self.assertEqual(self.hits(s), {"PLAYER_TARGET_CHANGED": 1, "ZONE_CHANGED": 1, "timer": 1})
        self.assertEqual(s.lua.eval(b"#__held.timers"), 1)

    def test_what_a_run_leaves_out_stays(self):
        s = self.start()
        self.files(s, MAIN % 1)
        s.lua.execute(b"__first = __hot.timers[1]")
        self.files(s, r"""
            local ext = WuxianKit:Extension("hot", { title = "Hot" })
            ext:Every(1, function() __hits.timer2 = (__hits.timer2 or 0) + 1 end)
            ext:Button("Stop", function() end)
        """)
        self.assertIsNone(s.lua.eval(b"__first.ticker"))                    # the old timer stopped
        self.hits(s)
        s.fire("PLAYER_TARGET_CHANGED")                                     # not registered again: still there
        self.command(s, "hotgo")
        s.run(3.5)
        self.assertEqual(self.hits(s), {"event": 1, "command": 1, "timer2": 3})
        self.assertEqual([py(b)["label"] for b in s.lua.eval(b"__hot.buttons").values()], ["Go", "Stop"])

    def test_another_file_alone_adds(self):
        s = self.start()
        self.files(s, MAIN % 1, SECOND)
        s.lua.execute(b"WuxianKit:Extension('hot')")                        # (a file that only reads the object)
        self.assertEqual(s.lua.eval(b"__hot.loads"), 1)
        self.files(s, SECOND)                                               # its later file alone: the same run
        self.hits(s)
        s.fire("PLAYER_TARGET_CHANGED")
        self.assertEqual(self.hits(s), {"event": 1, "second": 2})

    def test_an_extension_off_hears_nothing_and_comes_back_once(self):
        s = self.start()
        self.files(s, MAIN % 1, SECOND)
        s.ns.Switch(b"hot", False)
        self.files(s, MAIN % 2, SECOND)                                     # reloaded while off: stays off
        self.assertFalse(s.lua.eval(b"__hot.active"))
        self.hits(s)
        s.fire("PLAYER_TARGET_CHANGED")
        s.run(2)
        self.assertEqual(self.hits(s), {})
        s.ns.Switch(b"hot", True)
        s.fire("PLAYER_TARGET_CHANGED")
        s.run(1.5)
        self.assertEqual(self.hits(s), {"event": 1, "second": 1, "timer": 1})

    def test_hooks_once_to_the_latest_fn(self):
        s = self.start()
        s.lua.execute(b"""
            __calls = {}
            function HotGlobal(x) __calls[#__calls + 1] = "orig:" .. tostring(x) return x * 2 end
            HotTable = { Method = function(self, x) __calls[#__calls + 1] = "method:" .. tostring(x) end }
            HotFrame = CreateFrame("Frame")
            HotFrame:SetScript("OnShow", function() __calls[#__calls + 1] = "script" end)
        """)
        hooks = r"""
            local ext = WuxianKit:Extension("hot", { title = "Hot" })
            __hot = ext
            ext:Hook("HotGlobal", function(x) __calls[#__calls + 1] = "g%d:" .. tostring(x) end)
            ext:Hook(HotTable, "Method", function(self, x) __calls[#__calls + 1] = "m%d:" .. tostring(x) end)
            ext:HookScript(HotFrame, "OnShow", function(self) __calls[#__calls + 1] = "s%d" end)
        """
        self.files(s, hooks % (1, 1, 1))
        s.lua.execute(b"__g, __m, __s = HotGlobal, HotTable.Method, HotFrame.scripts.OnShow")
        self.files(s, hooks % (2, 2, 2))
        self.assertTrue(s.lua.eval(b"HotGlobal == __g and HotTable.Method == __m and HotFrame.scripts.OnShow == __s"))
        self.assertEqual(s.lua.eval(b"HotGlobal(4)"), 8)                    # the function's own result, untouched
        s.lua.execute(b"HotTable:Method(5) HotFrame.scripts.OnShow(HotFrame)")
        self.assertEqual(py(s.g("__calls")), ["orig:4", "g2:4", "method:5", "m2:5", "script", "s2"])
        s.lua.execute(b"__calls = {}")
        s.ns.Switch(b"hot", False)                                          # off: the hooks do nothing
        s.lua.execute(b"HotGlobal(1) HotTable:Method(1) HotFrame.scripts.OnShow(HotFrame)")
        self.assertEqual(py(s.g("__calls")), ["orig:1", "method:1", "script"])
        s.ns.Switch(b"hot", True)
        s.lua.execute(b"__calls = {} HotGlobal(3)")
        self.assertEqual(py(s.g("__calls")), ["orig:3", "g2:3"])
        s.lua.execute(b"__calls = {} __hot:Hook('HotGlobal', nil) HotGlobal(3)")   # nil: no longer
        self.assertEqual(py(s.g("__calls")), ["orig:3"])

    def test_hook_errors(self):
        s = self.start()
        self.files(s, MAIN % 1)
        s.lua.execute(b"""
            __calls = {}
            function HotGlobal() __calls[#__calls + 1] = "orig" end
            __hot:Hook("HotGlobal", function() error("boom") end)
            HotGlobal()
            __calls[#__calls + 1] = "after"
        """)
        self.assertEqual(py(s.g("__calls")), ["orig", "after"])             # the error went to the handler
        self.assertEqual(len(s.errors()), 1)
        self.assertIn("boom", s.errors()[0])
        s.lua.execute(b"__errors = {}")
        for code, why in (("__hot:Hook('NoSuchGlobal', function() end)", "NoSuchGlobal is not a function"),
                          ("__hot:Hook({}, 'x', function() end)", "x is not a function"),
                          ("__hot:Hook(HotGlobal, function() end)", "target a table"),
                          ("__hot:HookScript({}, 'OnShow', function() end)", "frame a frame"),
                          ("__hot:HookScript(CreateFrame('Frame'), 'OnShow', 3)", "fn a function")):
            ok, err = s.lua.eval(f"pcall(function() {code} end)".encode())
            self.assertFalse(ok, code)
            self.assertIn(why, err.decode())


class Docs(unittest.TestCase):
    def test_hot_reload_is_written_down(self):
        arch = (KIT_DIR / "ARCHITECTURE.md").read_text(encoding="utf-8")
        for words in ("### 热载（0.10.5 起）", "`ext:Hook(target, method, fn)`", "`ext:HookScript(frame, script, fn)`",
                      "`ext.loads`", "if not ns.hooked then ns.hooked = true"):
            self.assertIn(words, arch, words)
        skill = (KIT_DIR / "skills" / "kit-extension.md").read_text(encoding="utf-8")
        for words in ("Hot reload (WuxianKit 0.10.5 and later", '`ext:HookScript(frame, "OnShow", fn)`', "`ext.loads`",
                      '"go|pause|stop"', '`@ext.on("bus:<id>.<topic>")`', "无限工坊 0.10.4 and later",
                      "if not ns.hooked then ns.hooked = true"):
            self.assertIn(words, skill, words)


if __name__ == "__main__":
    unittest.main()
