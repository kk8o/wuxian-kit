"""The lab (Core/Lab.lua): the gate in front of what the core does not promise yet. Modules are off until the player
switches them on in the /wk window (the lab's own page, 实验室); on is at once (the modules it needs with it), off after a
reload (pending_off meanwhile); WuxianKit:Lab(id) is nil while a module is off; kit.lab.list and the manifest list
them, and kit.changed tells a switch; no capability changes one; an extension's .toc names the modules it uses
(## X-Wuxian-Lab) and its row says which are not there; one that asks without naming is logged; the ids lab, state and
sm are the lab's own (ui the state tree's)."""
import unittest

from kitmock import Session, click, lupa, py, texts

# two modules for the tests beside the core's `state` and `sm`: alpha (version 2, a capability, a facade), beta (needs alpha),
# and gamma, whose setup fails. setups: which ran, in order; HOST: what alpha's setup got
MODULES = rb"""
local ns = ...
NS, Lab = ns, ns.Lab
setups = {}
Lab.Module("alpha", { version = 2, title = "Alpha", why = "the first one", users = { "demo" }, decide_by = "0.11",
	setup = function(host)
		setups[#setups + 1] = "alpha"
		HOST = host
		host.ext:See("alpha.ping", { title = "Ping", doc = "answers pong", run = function() return { pong = true } end })
		return { Hello = function() return "hi" end }
	end })
Lab.Module("beta", { title = "Beta", needs = { "alpha" },
	setup = function(host)
		setups[#setups + 1] = "beta"
		return { name = "beta" }
	end })
"""
GAMMA = rb"""
local ns = ...
ns.Lab.Module("gamma", { title = "Gamma", setup = function() error("gamma cannot start", 0) end })
"""
KEYS = {"id", "version", "status", "title", "why", "users", "decide_by", "on", "pending_off", "needs", "used_by"}


@unittest.skipIf(lupa is None, "lupa (Lua 5.1 for Python) is not installed")
class Lab(unittest.TestCase):
    def start(self, s=None, errors=0, more=b"", **kw):
        s = s or Session(self, **kw)
        s.lua.execute(MODULES, s.ns)
        if more:
            s.lua.execute(more, s.ns)
        s.lua.execute(b"__changed = {} WuxianKit:On('kit.changed', function(topic, data) "
                      b"__changed[#__changed + 1] = data.revision end)")
        s.login()
        s.run(1)
        self.addCleanup(lambda: self.assertEqual(len(s.errors()), errors, s.errors()))
        return s

    def get(self, s, expr):
        return py(s.lua.eval(expr.encode()))

    def info(self, s):
        return {m["id"]: m for m in py(s.lua.eval(b"WuxianKit:Call('kit.lab.list', {})"))}

    def fails(self, s, code):
        ok, err = s.lua.eval(f"pcall(function() {code} end)".encode())
        self.assertFalse(ok, code)
        return err.decode()

    def page(self, s, id="kit"):
        """the window on a page: its texts, and its check boxes by label"""
        s.lua.execute(f"WuxianKit:Window({id!r})".encode())
        w = s.g("WuxianKitWindow")
        c = w[b"checks"]
        checks = {c[i][b"label"][b"text"].decode(): c[i] for i in range(1, len(c) + 1) if c[i][b"shown"]}
        return "\n".join(texts(w[b"body"])), checks

    # -------------------------------------------------------------------------------------------------- off, on, off

    def test_everything_is_off_until_switched_on(self):
        s = self.start()
        self.assertEqual(self.get(s, "setups"), {})                                 # no setup ran
        for id in ("state", "sm", "alpha", "beta", "nosuch"):
            self.assertIsNone(self.get(s, f"WuxianKit:Lab({id!r})"), id)
        row = next(e for e in self.get(s, "WuxianKit:Call('kit.extensions', {})") if e["id"] == "lab")
        self.assertEqual((row["state"], row["builtin"], row["capabilities"]), ("on", True, 0))   # its row, no capability
        self.assertEqual([c["id"] for c in self.get(s, "WuxianKit:Capabilities()") if c["id"].startswith("lab.")], [])
        info = self.info(s)
        self.assertEqual(list(info), ["state", "sm", "alpha", "beta"])
        for m in info.values():
            self.assertEqual(set(m) - {"decide_by"}, KEYS - {"decide_by"}, m)
            self.assertEqual((m["on"], m["pending_off"]), (False, False), m)
        self.assertEqual(info["alpha"], {"id": "alpha", "version": 2, "status": "试验", "title": "Alpha",
                                         "why": "the first one", "users": ["demo"], "decide_by": "0.11", "on": False,
                                         "pending_off": False, "needs": {}, "used_by": {}})
        self.assertEqual((info["beta"]["version"], info["beta"]["needs"]), (1, ["alpha"]))
        self.assertEqual((info["state"]["version"], info["state"]["status"], info["state"]["decide_by"]), (1, "试验", "0.11"))
        self.assertEqual((info["sm"]["version"], info["sm"]["status"], info["sm"]["needs"], info["sm"]["users"]),
                         (1, "试验", ["state"], ["行为研究"]))
        self.assertEqual(self.get(s, "WuxianKit:LabInfo()"), list(info.values()))
        self.assertEqual(self.get(s, "WuxianKit:Manifest().lab"),                    # (who uses one: no part of it)
                         [{k: v for k, v in m.items() if k != "used_by"} for m in info.values()])

    def test_on_is_at_once(self):
        s = self.start()
        self.assertEqual(s.lab("alpha"), (True, None))
        self.assertEqual(self.get(s, "setups"), ["alpha"])
        self.assertEqual(self.get(s, "WuxianKit:Lab('alpha').Hello()"), "hi")
        self.assertEqual(self.get(s, "WuxianKit:Call('lab.alpha.ping', {})"), {"pong": True})   # declared, and there
        self.assertTrue(self.get(s, "HOST.kit == WuxianKit and HOST.ext == NS.extensions.lab and HOST.state == nil"))
        self.assertTrue(self.get(s, "HOST.machines == nil"))
        self.assertEqual(self.get(s, "NS.Lab.modules.state.preview"), True)          # (a preview's host has the state layer)
        s.lua.execute(b"HOST.log('a line')")
        self.assertEqual(self.get(s, "NS.LogLines()[#NS.LogLines()].text"), "lab.alpha: a line")
        self.assertEqual(self.get(s, "NS.LogLines('lab')[1].part"), "lab")           # the core's log, the lab's part
        row = next(e for e in self.get(s, "WuxianKit:Call('kit.extensions', {})") if e["id"] == "lab")
        self.assertEqual((row["state"], row["builtin"], row["official"], row["capabilities"]), ("on", True, True, 1))
        self.assertEqual(self.get(s, "WuxianKitDB.lab.on"), {"alpha": True})
        info = self.info(s)
        self.assertEqual([(m["on"], m["pending_off"]) for m in info.values()], [(False, False), (False, False), (True, False), (False, False)])
        self.assertIn("Lab modules on: Alpha", s.chat())
        self.assertEqual(s.lab("alpha"), (True, None))                                              # again: nothing more
        self.assertEqual(self.get(s, "setups"), ["alpha"])
        self.assertEqual(s.lab("nosuch"), (False, "no lab module nosuch"))

    def test_what_a_module_needs_goes_on_with_it(self):
        s = self.start()
        self.assertEqual(s.lab("beta"), (True, None))
        self.assertEqual(self.get(s, "setups"), ["alpha", "beta"])                   # what it needs first
        self.assertEqual(self.get(s, "WuxianKitDB.lab.on"), {"alpha": True, "beta": True})
        self.assertEqual(self.get(s, "WuxianKit:Lab('beta').name"), "beta")
        self.assertIn("Lab modules on: Alpha, Beta", s.chat())

    def test_off_takes_a_reload(self):
        s = self.start(locale="zhCN")
        s.lab("alpha")
        self.assertEqual(s.lab("alpha", False), (True, None))
        m = self.info(s)["alpha"]
        self.assertEqual((m["on"], m["pending_off"]), (True, True))                  # it still runs
        self.assertEqual(self.get(s, "WuxianKit:Lab('alpha').Hello()"), "hi")
        self.assertEqual(self.get(s, "WuxianKit:Call('lab.alpha.ping', {})"), {"pong": True})
        self.assertEqual(self.get(s, "WuxianKitDB.lab.on"), {})
        self.assertIn("实验室模块「Alpha」重载后关闭", s.chat())
        s2 = self.start(s.reload(locale="zhCN"))
        self.assertEqual(self.get(s2, "setups"), {})
        self.assertIsNone(self.get(s2, "WuxianKit:Lab('alpha')"))
        self.assertTrue(self.get(s2, "NS.extensions.lab.active"))                   # (its row stays)
        self.assertIsNone(self.get(s2, "WuxianKit:Capability('lab.alpha.ping')"))
        m = self.info(s2)["alpha"]
        self.assertEqual((m["on"], m["pending_off"]), (False, False))

    def test_switched_back_on_before_the_reload(self):
        s = self.start()
        s.lab("alpha")
        s.lab("alpha", False)
        self.assertEqual(s.lab("alpha"), (True, None))
        m = self.info(s)["alpha"]
        self.assertEqual((m["on"], m["pending_off"]), (True, False))
        self.assertEqual(self.get(s, "setups"), ["alpha"])                           # no second setup
        self.assertIn("Lab module Alpha stays on", s.chat())
        s2 = self.start(s.reload())
        self.assertEqual(self.get(s2, "setups"), ["alpha"])                          # on at load
        self.assertEqual(self.get(s2, "WuxianKit:Lab('alpha').Hello()"), "hi")

    def test_saved_on_runs_at_load(self):
        s = self.start(lab=("beta", "alpha"))
        self.assertEqual(self.get(s, "setups"), ["alpha", "beta"])
        self.assertTrue(self.get(s, "NS.extensions.lab.active"))
        self.assertEqual(self.get(s, "WuxianKit:Call('lab.alpha.ping', {})"), {"pong": True})

    def test_switching_off_a_module_others_need_warns(self):
        s = self.start(locale="zhCN")
        s.lab("beta")
        self.assertEqual(s.lab("alpha", False), (True, ["Beta"]))
        self.assertIn("实验室模块「Alpha」重载后关闭；「Beta」需要它，一并关闭", s.chat())
        info = self.info(s)
        self.assertEqual((info["alpha"]["pending_off"], info["beta"]["on"], info["beta"]["pending_off"]),
                         (True, True, False))
        s2 = self.start(s.reload())
        self.assertEqual(self.get(s2, "setups"), {})                                 # beta went off with what it needs
        self.assertEqual(self.get(s2, "WuxianKitDB.lab.on"), {})
        self.assertEqual([m["on"] for m in self.info(s2).values()], [False, False, False, False])

    def test_a_setup_that_fails(self):
        s = self.start(errors=1, more=GAMMA)
        self.assertEqual(s.lab("gamma"), (False, None))
        self.assertIsNone(self.get(s, "WuxianKit:Lab('gamma')"))
        self.assertEqual(self.info(s)["gamma"]["on"], False)
        self.assertIn("gamma cannot start", self.get(s, "NS.LogLines()[#NS.LogLines()].text"))
        self.assertIn("gamma cannot start", s.errors()[0])

    def test_a_module_registered_after_the_load(self):
        s = Session(self, lab=("late",))
        s.login()
        s.run(1)
        s.lua.execute(b"local ns = ... ns.Lab.Module('late', { setup = function() return { late = true } end })", s.ns)
        self.assertTrue(self.get(s, "WuxianKit:Lab('late').late"))
        self.assertEqual(s.errors(), [])

    # ------------------------------------------------------------------------------------------- only the player

    def test_no_capability_changes_a_switch(self):
        s = self.start()
        s.lab("alpha")
        ids = [c["id"] for c in self.get(s, "WuxianKit:Capabilities()")]
        self.assertEqual([i for i in ids if i.startswith("kit.lab")], ["kit.lab.list"])
        self.assertEqual([i for i in ids if i.startswith("lab.")], ["lab.alpha.ping"])
        self.assertEqual(self.get(s, "WuxianKit:Capability('kit.lab.list').kind"), "see")
        # the lab's own extension has no switch: not the window's, not kit.extension.set's
        self.assertIn("lab stays on", self.get(s, "WuxianKit:Check('kit.extension.set', { extension = 'lab', value = false })"))
        self.assertEqual(self.get(s, "{ NS.Switch('lab', false) }"), [False, "lab stays on"])
        self.assertTrue(self.get(s, "NS.extensions.lab.active"))
        text, checks = self.page(s, "lab")
        self.assertIn("Ping", text)                                                  # its page: what it can do
        self.assertNotIn("Enabled", checks)                                          # the modules' switches only
        self.assertEqual(len(checks), 4)

    def test_the_ids_are_the_labs_own(self):
        s = self.start()
        for id in ("lab", "state", "sm"):
            self.assertIn(f"{id} is the lab's own", self.fails(s, f"WuxianKit:Extension({id!r}, {{ title = 'Mine' }})"))
            self.assertIn(id, self.get(s, "WuxianKit:Manifest().limits['extension.reserved']"))
        # ui: the state tree's branch of the UI is the guide's (id guide), no extension's of that id
        self.assertIn("ui is the state tree's branch of the UI", self.fails(s, "WuxianKit:Extension('ui', { title = 'Mine' })"))
        self.assertEqual(self.get(s, "WuxianKit:Manifest().limits['extension.reserved']"), ["app", "lab", "state", "sm", "ui"])
        self.assertTrue(self.get(s, "NS.extensions.guide.active and NS.State.providers.ui.ext == NS.extensions.guide"))
        self.assertIn("app is the apps' own", self.fails(s, "WuxianKit:Extension('app', {})"))
        s.lab("alpha")
        self.assertIn("lab is the lab's own", self.fails(s, "WuxianKit:Extension('lab', { title = 'Mine' })"))
        self.assertEqual(self.get(s, "NS.T(NS.extensions.lab.title)"), "Lab")

    def test_kit_changed_tells_a_switch(self):
        s = self.start()
        before = self.get(s, "WuxianKit:Call('kit.revision', {}).revision")
        self.assertEqual(self.get(s, "__changed"), {})
        s.lab("alpha")
        s.run(1)
        on = self.get(s, "WuxianKit:Call('kit.revision', {}).revision")
        self.assertEqual(self.get(s, "__changed"), [on])
        self.assertNotEqual(on, before)
        s.lab("alpha", False)                                                        # pending_off: nothing else changed
        s.run(1)
        off = self.get(s, "WuxianKit:Call('kit.revision', {}).revision")
        self.assertEqual(self.get(s, "__changed"), [on, off])
        self.assertNotEqual(off, on)
        m = self.get(s, "WuxianKit:Manifest()")
        self.assertEqual(m["revision"], off)
        self.assertEqual([(x["id"], x["on"], x["pending_off"]) for x in m["lab"]],
                         [("state", False, False), ("sm", False, False), ("alpha", True, True), ("beta", False, False)])
        s.lab("alpha")                                                               # back on: told again
        s.run(1)
        self.assertEqual(self.get(s, "__changed"), [on, off, on])

    # ----------------------------------------------------------------------------------------------- the .toc line

    def test_the_toc_line_is_read(self):
        s = self.start()
        for text, want in (("state 1, sm 1", {"state": 1, "sm": 1}), ("  state   2 ", {"state": 2}),
                           ("state 1, state 3, state 2", {"state": 3}), ("state", {}), ("state x, sm 0, a 1234567", {}),
                           ("State 1, 1x 1, st-ate 1, state 1 2", {}), (",, sm 12 ,", {"sm": 12}), ("", {})):
            self.assertEqual(py(s.ns.Lab.Parse(text.encode())), want, text)
        self.assertEqual(py(s.ns.Lab.Parse(None)), {})

    def demo(self, s, line):
        s.lua.execute(b"for _, a in ipairs(__installed) do if a.name == 'WxDemo' then "
                      b"a.meta['X-Wuxian-Lab'] = " + repr(line).encode() + b" end end")

    def row(self, s):
        return next(e for e in self.get(s, "WuxianKit:Call('kit.extensions', {})") if e["id"] == "demo")

    def test_a_row_says_which_modules_are_not_there(self):
        s = Session(self, fixtures=("WxDemo",), locale="zhCN")
        self.demo(s, "alpha 3, beta 1, nosuch 1")
        s = self.start(s)
        row = self.row(s)
        self.assertEqual(row["state"], "on")                                         # it loads all the same
        self.assertEqual(row["lab"], {"alpha": 3, "beta": 1, "nosuch": 1})
        self.assertEqual(row["lab_unmet"], [{"id": "alpha", "needs": 3, "has": 2, "why": "off"},
                                            {"id": "beta", "needs": 1, "has": 1, "why": "off"},
                                            {"id": "nosuch", "needs": 1, "why": "absent"}])
        text, checks = self.page(s, "demo")
        self.assertIn("需要实验室模块「Alpha」、「Beta」，在「实验室」页开启；需要实验室模块「nosuch」（当前框架没有）", text)
        self.assertIn("启用", checks)                                                  # its own switch is as before
        s.lab("beta")
        row = self.row(s)
        self.assertEqual(row["lab_unmet"], [{"id": "alpha", "needs": 3, "has": 2, "why": "old"},
                                            {"id": "nosuch", "needs": 1, "why": "absent"}])
        entry = next(e for e in self.get(s, "WuxianKit:Manifest().extensions") if e["id"] == "demo")
        self.assertEqual((entry["lab"], entry["lab_unmet"]), (row["lab"], row["lab_unmet"]))
        text, _ = self.page(s, "demo")
        self.assertIn("需要实验室模块「Alpha」第 3 版（当前第 2 版）；需要实验室模块「nosuch」（当前框架没有）", text)
        self.assertNotIn("Beta", text)

    def test_a_row_without_the_line_or_with_all_there(self):
        s = Session(self, fixtures=("WxDemo",))
        s = self.start(s)
        row = self.row(s)
        self.assertNotIn("lab", row)
        self.assertNotIn("lab_unmet", row)
        self.demo(s, "alpha 2")
        s.lab("alpha")
        row = self.row(s)
        self.assertEqual(row["lab"], {"alpha": 2})
        self.assertNotIn("lab_unmet", row)
        self.assertNotIn("lab module", self.page(s, "demo")[0])

    def test_asking_without_the_line_is_logged(self):
        s = Session(self, fixtures=("WxDemo", "MyGuildTools"))
        self.demo(s, "alpha 1")
        s = self.start(s)
        s.lab("alpha")
        s.lab("beta")
        logs = lambda: [x["text"] for x in self.get(s, "NS.LogLines()") or []]
        self.assertEqual(self.get(s, "WuxianKit:Lab('alpha').Hello()"), "hi")        # (no debugstack: nobody to name)
        self.assertEqual(logs(), [])
        s.lua.execute(b"function debugstack() return __stack end "
                      b"__stack = '[string \"@Interface/AddOns/MyGuildTools/MyGuildTools.lua\"]:12: in main chunk'")
        for _ in range(3):
            self.assertEqual(self.get(s, "WuxianKit:Lab('alpha').Hello()"), "hi")    # it still gets the module
        self.assertEqual(logs(), ["MyGuildTools uses the lab module alpha without ## X-Wuxian-Lab in its .toc"])
        s.lua.execute(b"__stack = '[string \"@Interface/AddOns/WxDemo/WxDemo.lua\"]:3: in function <WxDemo/WxDemo.lua:1>'")
        self.assertEqual(self.get(s, "WuxianKit:Lab('alpha').Hello()"), "hi")        # named in its .toc: nothing
        self.assertEqual(len(logs()), 1)
        self.assertEqual(self.get(s, "WuxianKit:Lab('beta').name"), "beta")          # this one it did not name
        self.assertEqual(logs()[1], "WxDemo uses the lab module beta without ## X-Wuxian-Lab in its .toc")
        s.lua.execute(b"__stack = '[string \"@Interface/AddOns/WuxianKit/Extensions/Guide/Guide.lua\"]:3: in main chunk'")
        self.assertEqual(self.get(s, "WuxianKit:Lab('beta').name"), "beta")          # the kit's own code: nothing
        self.assertEqual(len(logs()), 2)


    # ------------------------------------------------------------------------------------------------- who uses one

    def local_list(self, s, entries):
        s.lua.execute(("WuxianKit:Call('kit.local.set', { extensions = " + entries + " })").encode())

    def used(self, s, id):
        return self.info(s)[id]["used_by"]

    def test_who_uses_a_module_is_read_from_what_each_declares(self):
        s = Session(self, fixtures=("WxDemo", "MyGuildTools"), locale="zhCN", lab=("state",))
        self.demo(s, "alpha 1, state 1")
        s = self.start(s)
        self.local_list(s, "{ { id = 'keyfake', title = 'Key', where = 'local', on = true, running = false, "
                           "lab = { alpha = 1, sm = 1, ['bad id'] = 1, beta = 0 } }, "
                           "{ id = 'mirror', title = 'Mirror', where = 'local', on = true, running = true } }")
        self.assertEqual(self.get(s, "NS.LocalEntry('keyfake').lab"), {"alpha": 1, "sm": 1})   # (what reads, kept)
        # an app of mirror's, which says nothing of the lab, hears the state tree's source
        s.lua.execute(b"WuxianKit:Call('kit.app.declare', { app = 'mir', title = 'Mirror', "
                      b"['local'] = { id = 'mirror', title = 'Mirror' }, hear = { 'state:sm' } })")
        alpha = self.used(s, "alpha")
        self.assertEqual([(u["kind"], u["title"], u["where"], u.get("state"), u.get("needs")) for u in alpha],
                         [("addon", "Demo", "game", "on", 1), ("local", "Key", "local", "idle", 1)])
        self.assertEqual(alpha[0]["addon"], "WxDemo")
        self.assertEqual(alpha[0]["id"], "demo")
        state = self.used(s, "state")
        self.assertEqual([(u["kind"], u["title"], u.get("from")) for u in state],
                         [("addon", "Demo", None), ("local", "Mirror", "hear"), ("builtin", "界面指引", None)])
        self.assertEqual([(u["kind"], u["title"]) for u in self.used(s, "sm")],
                         [("local", "Key"), ("builtin", "界面指引")])
        self.assertEqual(self.used(s, "beta"), {})
        # one that asks without naming it in its .toc: undeclared
        s.lua.execute(b"function debugstack() return __stack end "
                      b"__stack = '[string \"@Interface/AddOns/MyGuildTools/MyGuildTools.lua\"]:12: in main chunk'")
        s.lab("alpha")
        self.get(s, "WuxianKit:Lab('alpha').Hello()")
        late = [u for u in self.used(s, "alpha") if u.get("declared") is False]
        self.assertEqual([(u["addon"], u["where"], u["state"]) for u in late], [("MyGuildTools", "game", "on")])
        text, _ = self.page(s, "lab")
        self.assertIn("使用方：Demo（游戏）、Key（本机 · 未运行）\n未声明：公会工具（.toc 未写 X-Wuxian-Lab）", text)
        self.assertIn("使用方：Demo（游戏）、Mirror（本机）\n不受影响：界面指引（内置）", text)
        # switched off: who loses it is said (not the undeclared, not the built-in ones)
        s.lab("alpha", False)
        self.assertIn("实验室模块「Alpha」重载后关闭；受影响：Demo、Key", s.chat())
        # its extension off, its addon not loaded, disabled: said beside its name
        s.lua.execute(b"NS.Disable(NS.extensions.demo)")
        self.assertIn("Demo（游戏 · 已停用）", self.page(s, "lab")[0])

    def test_an_addon_not_loaded_or_disabled(self):
        s = Session(self, fixtures=("WxDemo",), locale="zhCN")
        self.demo(s, "sm 1")
        s.lua.execute(b"for _, a in ipairs(__installed) do if a.name == 'WxDemo' then a.loaded = false; "
                      b"a.meta['X-WuxianKit-Extension'] = nil end end")
        s = self.start(s)
        rows = self.used(s, "sm")
        self.assertEqual([(u["title"], u["where"], u["state"]) for u in rows if u["kind"] == "addon"],
                         [("WxDemo", "addon", "not_loaded")])
        s.lua.execute(b"for _, a in ipairs(__installed) do if a.name == 'WxDemo' then a.disabled = true end end")
        self.assertIn("WxDemo（插件 · 已禁用）", self.page(s, "lab")[0])

    # ----------------------------------------------------------------- off: those who use it are told, and come back

    def off_error(self, s, code):
        err = self.fails(s, code)
        self.assertIn("lab_off", err)
        return err

    def test_a_module_that_is_off_is_told_as_lab_off(self):
        for on in ((), ("state",)):
            s = self.start(lab=on)
            if "state" not in on:
                err = self.off_error(s, "WuxianKit:Call('lab.state.get', { path = 'sm' })")
                self.assertIn("lab.state.get is the lab module state's (State tree), which is off", err)
                self.assertIn("lab_off", self.get(s, "WuxianKit:Check('lab.state.wait', {})"))
                err = self.off_error(s, "WuxianKit:Call('kit.app.declare', { app = 'mir', title = 'M', "
                                        "hear = { 'state:sm' } })")
                self.assertIn("state:sm: lab_off: state is the lab module state's", err)
            err = self.off_error(s, "WuxianKit:Call('lab.sm.list', {})")
            self.assertIn("the lab module sm's (Machines)", err)
            self.assertIsNone(self.get(s, "WuxianKit:Lab('sm')"))
            for id in ("nosuch.get", "lab.nosuch.get"):                                # not a module's: as before
                self.assertIn("no capability", self.fails(s, f"WuxianKit:Call({id!r}, {{}})"))

    def test_an_app_that_hears_a_module_that_went_off_waits_and_comes_back(self):
        s = self.start(lab=("state",), locale="zhCN")
        s.lua.execute(b"WuxianKit:App('mir', { title = 'Mirror', hear = { 'state:sm' } })")
        s.run(1)
        s.lab("state", False)
        s2 = self.start(s.reload(locale="zhCN"))                    # off now: the app waits and says why, no error
        s2.lua.execute(b"WuxianKit:App('mir', { title = 'Mirror', hear = { 'state:sm' } })")
        s2.run(5)
        self.get(s2, "WuxianKit:Call('kit.app.open', { app = 'mir' })")
        why = self.get(s2, "NS.AppStatus('mir')")
        self.assertIn("需要实验室模块「状态树」，在「实验室」页开启", str(why))
        s2.lab("state")                                             # back on: it hears again
        s2.run(2)
        self.assertNotIn("需要实验室模块", str(self.get(s2, "NS.AppStatus('mir')")))
        self.assertEqual(self.get(s2, "WuxianKit:Call('lab.state.get', { prefix = 'sm' })")["seq"] >= 0, True)

    def test_off_in_each_way_runs_without_errors(self):
        for on in ((), ("state",), ("state", "sm")):
            s = self.start(lab=on)
            s.lua.execute(b"WuxianKit:Window('lab')")
            s.lua.execute(b"WuxianKit:Window('guide')")
            s.run(10)                                                # the guide's machines and branches run as ever
            self.assertGreater(len(self.get(s, "NS.Machines.order") or []), 0, on)
            for id in ("state", "sm"):
                self.assertEqual(self.get(s, f"WuxianKit:Lab({id!r}) ~= nil"), id in on, (on, id))

    # --------------------------------------------------------------------------------------------------- the window

    def test_the_settings_rows(self):
        s = self.start(locale="zhCN")
        text, checks = self.page(s)                                                  # the core's page: none of it
        self.assertNotIn("实验室", text)
        self.assertEqual([k for k in checks if "版" in k], [])
        text, checks = self.page(s, "lab")                                           # the lab's own page
        self.assertIn("实验室", text)
        self.assertIn("预览中的接口，后续版本可能调整\n模块\n", text)                       # its notes, then the switches
        self.assertNotIn("启用", checks)                                               # no switch of its own
        alpha = "Alpha  |cff9c9ea6试验 · 第 2 版|r"
        self.assertEqual([k for k in checks if "版" in k],
                         ["状态树  |cff9c9ea6试验 · 第 1 版|r", "状态机  |cff9c9ea6试验 · 第 1 版|r", alpha,
                          "Beta  |cff9c9ea6试验 · 第 1 版|r"])
        self.assertIn("内核状态机的公开写法：定义、开始、暂停、等待\n预计 0.11 定型\n需要：「状态树」\n使用方：暂无\n"
                      "不受影响：界面指引（内置）", text)
        self.assertIn("the first one\n预计 0.11 定型\n使用方：暂无", text)
        self.assertNotIn("使用者", text)                                               # (users: data, not drawn)
        self.assertIn("需要：「Alpha」", text)                                          # beta's (no decide_by: no line)
        self.assertNotIn("定型\n需要：「Alpha」", text)
        self.assertIn("内核状态层的公开写法", text)
        self.assertNotIn("能力", text)                                                 # none on: no capability
        self.assertFalse(checks[alpha][b"checked"])
        self.assertNotIn("重载后关闭", text)
        click(checks[alpha])                                                         # the player ticks it: on at once
        self.assertEqual(self.get(s, "setups"), ["alpha"])
        text, checks = self.page(s, "lab")
        self.assertTrue(checks[alpha][b"checked"])
        self.assertNotIn("重载后关闭", text)
        self.assertIn("Ping", text.split("需要：「Alpha」", 1)[1])                          # its capability, after the switches
        click(checks[alpha])                                                         # and off: after a reload
        text, checks = self.page(s, "lab")
        self.assertFalse(checks[alpha][b"checked"])
        self.assertIn("重载后关闭", text)
        self.assertEqual(self.get(s, "WuxianKit:Lab('alpha').Hello()"), "hi")
        click(checks["Beta  |cff9c9ea6试验 · 第 1 版|r"])                                # beta: alpha stays with it
        text, checks = self.page(s, "lab")
        self.assertTrue(checks[alpha][b"checked"])
        self.assertNotIn("重载后关闭", text)
        self.assertEqual(self.get(s, "setups"), ["alpha", "beta"])

    def test_on_by_the_players_hand_only(self):
        """a module goes on only by the player's click (the mouse on its box); a click from Lua (/run ...:Click()) is
        refused with a line and nothing starts; off needs no hand"""
        s = self.start()
        alpha = "Alpha  |cff9c9ea6Trial · v2|r"
        _, checks = self.page(s, "lab")
        n = len(s.chat())
        checks[alpha].Click(checks[alpha])
        self.assertIn("Not changed: more pre-approval, a higher limit, an extension or a lab module turned on", s.chat()[n:])
        self.assertEqual((self.get(s, "setups") or [], self.info(s)["alpha"]["on"]), ([], False))
        _, checks = self.page(s, "lab")
        self.assertFalse(checks[alpha][b"checked"])
        click(checks[alpha])
        self.assertEqual((self.get(s, "setups"), self.info(s)["alpha"]["on"]), (["alpha"], True))
        _, checks = self.page(s, "lab")
        checks[alpha].Click(checks[alpha])                                           # off from Lua: taken
        self.assertTrue(self.info(s)["alpha"]["pending_off"])

    def test_the_page_draws_what_runs(self):
        # a box is ticked by what the module does, not by its saved switch alone
        s = self.start(locale="zhCN", errors=1, more=GAMMA)
        state, sm = "状态树  |cff9c9ea6试验 · 第 1 版|r", "状态机  |cff9c9ea6试验 · 第 1 版|r"
        s.lab("sm")
        self.assertIn("已开启实验室模块「状态树」、「状态机」", s.chat())
        text, checks = self.page(s, "lab")
        self.assertEqual((checks[state][b"checked"], checks[sm][b"checked"]), (True, True))
        self.assertNotIn("重载后关闭", text)
        click(checks[state])                                                         # 状态树 off: 状态机 goes with it
        text, checks = self.page(s, "lab")
        self.assertEqual((checks[state][b"checked"], checks[sm][b"checked"]), (False, False))
        self.assertIn("内核状态层的公开写法", text.split("重载后关闭\n", 1)[1])                # 状态树's own line
        self.assertIn("「状态树」已关闭，重载后一并关闭\n内核状态机的公开写法", text)          # 状态机's
        self.assertEqual(self.get(s, "WuxianKitDB.lab.on"), {"sm": True})              # (its switch as saved)
        click(checks[sm])                                                            # 状态机 ticked: 状态树 back with it
        text, checks = self.page(s, "lab")
        self.assertEqual((checks[state][b"checked"], checks[sm][b"checked"]), (True, True))
        self.assertNotIn("重载后", text)
        # a setup that failed: switched on, not running - not ticked, and why
        gamma = "Gamma  |cff9c9ea6试验 · 第 1 版|r"
        s.lab("gamma")
        self.assertIn("实验室模块「Gamma」未能启动：gamma cannot start", s.chat())
        text, checks = self.page(s, "lab")
        self.assertFalse(checks[gamma][b"checked"])
        self.assertIn("未能启动：gamma cannot start", text)
        self.assertEqual(self.get(s, "WuxianKitDB.lab.on.gamma"), True)

    def test_the_settings_rows_in_english(self):
        s = self.start()
        text, checks = self.page(s, "lab")
        self.assertIn("Previews of interfaces that may still change\nModules\n", text)
        self.assertIn("State tree  |cff9c9ea6Trial · v1|r", checks)
        self.assertIn("Machines  |cff9c9ea6Trial · v1|r", checks)
        self.assertIn("define, start, pause, wait\nTo be settled in 0.11\nNeeds: State tree\nUsed by: none\n"
                      "Not affected: UI guide (built-in)", text)
        s.lab("alpha")
        s.lab("alpha", False)
        self.assertIn("Off after a reload", self.page(s, "lab")[0])

    def test_the_lab_is_among_the_built_in_ones(self):
        s = self.start(locale="zhCN")
        ids = [e["id"] for e in self.get(s, "WuxianKit:Call('kit.extensions', {})") if e.get("builtin")]
        self.assertEqual(ids[-1], "lab")                                             # the last of them


if __name__ == "__main__":
    unittest.main()
