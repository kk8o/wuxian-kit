"""kit.local.sync (I3 of the plan of 12-05; ARCHITECTURE section 10): one call for a round of 无限工坊's local apps. With
extensions it is kit.local.set; each app with decl is declared (its local the extension) and its hash remembered for the
UI session, without decl the hash says same or need; the local apps in neither apps nor keep are forgotten; a refused
declaration remembers no hash. Answers count?, revision (the manifest's), apps (kit.apps), same, declared, need,
refused, forgot. Hidden from the agent as kit.local.set is: its doc says 无限工坊 calls it."""
from kitmock import py
from test_apps import AppCase

ROSTER = "{ { id = 'voice', title = 'Voice', on = true, running = true }, { id = 'cocreate', title = 'Co-create' } }"


def decl(app, ext="voice", title=None, **more):
    """a declaration as 无限工坊 gives it (a Lua table literal), without app"""
    fields = {"title": title or app.title(), "hear": "{ 'bus:demo.*' }", "driver": "'local'", "lease": 0}
    fields.update(more)
    if ext is not None:
        fields["['local']"] = f"{{ id = {ext!r}, title = 'Voice' }}"
    return "{ " + ", ".join(f"{k} = {v if not isinstance(v, str) or v[:1] in '{' + chr(39) else repr(v)}"
                            for k, v in fields.items()) + " }"


class Sync(AppCase):
    def sync(self, s, apps, extensions=None, keep=None):
        """kit.local.sync as 无限工坊 calls it: apps [(app, extension, hash, decl or None)]"""
        rows = []
        for app, ext, h, d in apps:
            row = f"app = {app!r}, extension = {ext!r}, hash = {h!r}"
            if d is not None:
                row += f", decl = {d}"
            rows.append("{ " + row + " }")
        args = "apps = { " + ", ".join(rows) + " }"
        if extensions is not None:
            args += f", extensions = {extensions}"
        if keep is not None:
            args += ", keep = { " + ", ".join(repr(k) for k in keep) + " }"
        got = self.agent(s, "kit.local.sync", "{ " + args + " }")
        for k in ("same", "declared", "need", "refused", "forgot"):    # (py() reads an empty table as {}: [] on the wire)
            got[k] = list(got[k]) if got[k] else []
        return got

    def ids(self, s):
        return sorted(a["id"] for a in py(s.ns.AppList()))

    def test_need_then_declared_then_same(self):
        s = self.start()
        first = self.sync(s, [("talk", "voice", "aaaa", None)], extensions=ROSTER)
        self.assertEqual(first["count"], 2)                                  # the list, as kit.local.set takes it
        self.assertEqual(len(py(s.ns.LocalList())), 2)
        self.assertEqual((first["need"], first["same"], first["declared"]), (["talk"], [], []))
        self.assertEqual((first["refused"], first["forgot"]), ([], []))
        second = self.sync(s, [("talk", "voice", "aaaa", decl("talk"))])
        self.assertNotIn("count", second)                                    # no extensions: the list stays
        self.assertEqual(len(py(s.ns.LocalList())), 2)
        self.assertEqual(second["declared"], ["talk"])
        row = next(a for a in second["apps"] if a["id"] == "talk")
        self.assertEqual((row["local"], row["by"]), ({"id": "voice", "title": "Voice"}, "local"))
        self.assertEqual(second["revision"], self.call(s, "kit.revision")["revision"])
        self.assertEqual(second["revision"], self.lua(s, "WuxianKit:Manifest().revision"))
        third = self.sync(s, [("talk", "voice", "aaaa", None)])
        self.assertEqual((third["same"], third["need"]), (["talk"], []))
        self.assertEqual(third["revision"], second["revision"])
        other = self.sync(s, [("talk", "voice", "bbbb", None)])              # another declaration on 无限工坊's side
        self.assertEqual((other["same"], other["need"]), ([], ["talk"]))

    def test_the_memory_is_the_ui_sessions(self):
        s = self.start()
        self.sync(s, [("talk", "voice", "aaaa", decl("talk"))], extensions=ROSTER)
        s = self.start(s.reload())
        self.assertIn("talk", self.ids(s))                                   # the declaration is kept
        again = self.sync(s, [("talk", "voice", "aaaa", None)])
        self.assertEqual(again["need"], ["talk"])                            # its hash is not: given again
        self.assertEqual(self.sync(s, [("talk", "voice", "aaaa", decl("talk"))])["declared"], ["talk"])

    def test_one_declared_again_by_someone_else_is_not_the_same(self):
        s = self.start()
        self.sync(s, [("talk", "voice", "aaaa", decl("talk"))], extensions=ROSTER)
        self.agent(s, "kit.app.declare", "{ app = 'talk', title = 'Other', hear = { 'bus:demo.*' }, "
                                         "['local'] = { id = 'voice', title = 'Voice' } }")
        self.assertEqual(self.sync(s, [("talk", "voice", "aaaa", None)])["need"], ["talk"])
        self.call(s, "kit.app.forget", "{ app = 'talk' }")                  # nor one that went
        self.sync(s, [("talk", "voice", "aaaa", decl("talk"))])
        s.ns.ForgetApp(b"talk", True)                                        # (the player removed it)
        self.assertEqual(self.sync(s, [("talk", "voice", "aaaa", None)])["need"], ["talk"])

    def test_refused_remembers_no_hash(self):
        s = self.start()
        got = self.sync(s, [("talk", "voice", "aaaa", decl("talk", hear="{ 'nosuch:thing' }"))], extensions=ROSTER)
        self.assertEqual(got["declared"], [])
        self.assertEqual([r["app"] for r in got["refused"]], ["talk"])
        self.assertIn("no source nosuch", got["refused"][0]["why"])
        self.assertEqual(self.sync(s, [("talk", "voice", "aaaa", None)])["need"], ["talk"])
        # a declaration that held, then one refused: what was remembered no longer says
        self.sync(s, [("talk", "voice", "aaaa", decl("talk"))])
        self.sync(s, [("talk", "voice", "cccc", decl("talk", minutes=5))])  # (minutes: not with driver local)
        self.assertEqual(self.sync(s, [("talk", "voice", "aaaa", None)])["need"], ["talk"])
        # entries out of shape, and a local of another extension
        bad = self.sync(s, [("Bad Id", "voice", "x", None), ("ok", "Voice!", "x", None), ("ok2", "voice", "", None),
                            ("mine", "voice", "x", decl("mine", ext="cocreate"))])
        self.assertEqual([r["app"] for r in bad["refused"]], ["Bad Id", "ok", "ok2", "mine"])
        self.assertIn("extension it comes with", bad["refused"][3]["why"])

    def test_local_is_the_extension_when_not_given(self):
        s = self.start()
        self.sync(s, [("talk", "voice", "aaaa", decl("talk", ext=None))], extensions=ROSTER)
        st = self.agent(s, "kit.app.describe", "{ app = 'talk' }")
        self.assertEqual(st["decl"]["local"], {"id": "voice", "title": "Voice"})   # the title from the list

    def test_forgot_and_keep(self):
        s = self.start()
        self.agent(s, "kit.app.declare", "{ app = 'notes', title = 'Notes', hear = { 'bus:demo.*' } }")   # an agent's
        self.sync(s, [("talk", "voice", "a", decl("talk")), ("held", "voice", "b", decl("held")),
                      ("song", "cocreate", "c", decl("song", ext="cocreate"))], extensions=ROSTER)
        self.assertEqual(self.ids(s), ["held", "notes", "song", "talk"])
        got = self.sync(s, [("talk", "voice", "a", None)], keep=["held"])   # held: its addon is not loaded yet
        self.assertEqual((got["same"], got["forgot"]), (["talk"], ["song"]))
        self.assertEqual(self.ids(s), ["held", "notes", "talk"])            # an agent's own app stays
        self.assertNotIn("song", [a["id"] for a in got["apps"]])
        self.assertEqual(self.app_why(s, "song"), None)
        gone = self.sync(s, [], extensions="{}")
        self.assertEqual((gone["count"], sorted(gone["forgot"])), (0, ["held", "talk"]))
        self.assertEqual(self.ids(s), ["notes"])
        self.assertEqual(self.sync(s, [("talk", "voice", "a", None)])["need"], ["talk"])   # (its hash went with it)

    def app_why(self, s, app):
        return next((a.get("why") for a in py(s.ns.AppList()) if a["id"] == app), None)

    def test_it_is_for_the_workshop(self):
        s = self.start()
        doc = self.lua(s, "WuxianKit:Capability('kit.local.sync').doc")
        self.assertTrue(doc.startswith("无限工坊 calls this, not an agent"), doc)
        self.assertEqual(self.lua(s, "WuxianKit:Capability('kit.local.sync').kind"), "keep")
