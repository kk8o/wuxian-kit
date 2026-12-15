---
name: kit-extension
title: Write an extension
title-zh: 写一个扩展
description: Make an addon a WuxianKit extension, write a new extension, or write an adapter that plugs another addon into one of WuxianKit's interfaces (such as the quest guide), by WuxianKit's architecture
description-zh: 按扩展框架的架构，把插件接入扩展框架、新写一个扩展，或写一个适配器把别的插件接到框架的接口上（如任务指引）
arguments: addon, goal?
---
Make the addon {{addon}} a WuxianKit extension. What it should offer: {{goal}}

1. Read the architecture first: `ARCHITECTURE.md` in the WuxianKit folder (`Interface\AddOns\WuxianKit`; the workshop's
   `status` tool gives the AddOns folder). Follow it; do not invent fields.
2. Plan with the player before writing code:
   - the extension id (lowercase letters, digits, `_`);
   - each capability and its kind: Read (`See`) for questions about the game, Store (`Keep`) for data kept on this
     computer, Guide (`Point`) for pointing at things, Send (`Say`) for messages, Change (`Do`) for changes. A value the
     game keeps is a `Setting`;
   - sources (`ext:Source`, section 5): a stream of items apps can hear, such as what the addon sees happen. A source
     only hands items to its subscribers (`on` / `off`); it has no tools, and apps gather, keep and wake for it;
   - facets (`ext:Facet`, section 5): how things stand now, a small snapshot apps see (`see`) in each wake's
     `state`, such as the addon's current mode or a count for the day. Facts belong in the extension, what to say in
     the app: when an app would have to work a state out from items or parse text, give it a facet instead;
   - the categories the player may pre-approve (`ext:Scope`), the events it emits (`ext:Event`), options and commands.
   An extension is a part: it never declares or names an app. An app that uses it is made with the skill `kit-app`.
   To plug another addon into an interface WuxianKit already has (the quest guide: step 8), write an adapter in an
   extension of your own; neither WuxianKit's core nor its extensions name other addons.
3. The `.toc`:
   - a new addon that only makes sense with WuxianKit: `## Dependencies: WuxianKit`, `## X-WuxianKit-Extension: <id>`,
     `## LoadOnDemand: 1` (WuxianKit loads it at login);
   - an existing addon that must keep working without WuxianKit: `## OptionalDeps: WuxianKit`,
     `## X-WuxianKit-Extension: <id>`, and register only when `WuxianKit and WuxianKit.Requires and
     WuxianKit:Requires("<its X-Wuxian-Requires version>")`: the game loads it by itself, so WuxianKit cannot stop
     it, only reports it outdated;
   - the versions it needs: `## X-Wuxian-Requires: WuxianKit 0.10.0` (comma separated `<name> <version>`; name
     `workshop` or an addon folder). Name the WuxianKit you build against: it is the oldest the extension runs on and
     the one it was made for. WuxianKit does not load an extension whose folder requirement is not met (outdated in
     `/wk`), nor one made for a WuxianKit below its floor (`## X-WuxianKit-Floor` in WuxianKit's .toc; one that names
     no WuxianKit counts as made for 0.7.0): too old in `/wk`. 无限工坊 judges both and names the update that fixes them.
     A WuxianKit older than 0.10.0 does not read the field: the guard at the top of the code (step 4) does.
4. The code: first `local Kit = WuxianKit` and the guard
   `if not (Kit and Kit.Requires and Kit:Requires("0.10.0")) then return end`, with the same version as the `.toc`'s
   `WuxianKit` item; then `Kit:Words` with Chinese and English, `Kit:Extension(id, { title = L"TITLE", version = ... })`,
   then the declarations. Use `L"KEY"` in declarations and `L.KEY` at run time. Look every game API up in the
   workshop's API manual (`api_search`, `api_get`, `api_manual`: this client's, checked in the game), not in what you
   remember of the retail game or of Classic.
   - `snapshot(self, args)`: every Change capability returns what an undo needs (without it the change cannot be
     undone);
   - `settled(self, args, result)`: only for a change the client makes a moment later; it returns true once the game
     shows the change (the step fails after 5 s, or `settleTime`). With it `failed(self, args, result)` may return
     why once the game said it will not (a failure event the extension heard): the step fails at once, rolled back;
   - `alone = true`: a message to a public channel; it must be a proposal of its own;
   - whatever a preview, label or format shows of the args goes through `WuxianKit:Escape`;
   - `doc`: one English sentence starting with a verb (Returns... / Proposes to...), naming other capabilities by
     their id; errors in English; player-facing words short and plain;
   - a source: a name no other extension uses (lowercase letters, digits, `_`, at most 24 bytes); `check(what)`
     answers why a `what` is wrong; `on(self, what, fn)` hands `fn` a new table for each item (apps write fields on
     it), plain data only, and returns a token; `off(self, token)` ends it; the source's `doc` says what
     `<name>:<what>` hears. An item's `id` is the kit's: the core numbers every item as it reaches an app. An `id`
     the source gives is handed on as the item's `ref` (unless the source gave a `ref` of its own): give there the
     number an agent should name the thing by, as the source `chat` does with a message's number;
   - a facet: a name no other extension uses (lowercase letters, digits, `_`, at most 24 bytes); `read(self)` returns
     a small table of plain data, or nil when there is nothing now (a snapshot over 600 bytes is cut); `fields` lists
     its fields for the docs; `on(self)` and `off(self)` turn on and off what it needs while an app sees it (a count
     counts only between them); its `doc` says what each field means;
   - registering a source or a facet again from the same extension replaces it (the apps that hear the source
     subscribe to the new one). `ext:Source(name, nil)` and `ext:Facet(name, nil)` take it back: an app that runs
     and needs it waits half a minute for it to come again, then stops (`why` `extension`), and no app that needs
     it can start meanwhile;
   - an option whose value the addon already keeps in its own saved variables: `ext:Option(name, { kind, title,
     get = function() ... end, set = function(v) ... end })`, so the value is kept once;
   - events: `ext:Emit(topic, data)` sends `<id>.<topic>`. `kit.*` and `app.*` are WuxianKit's own topics:
     `WuxianKit:Emit` refuses them;
   - a capability that takes a command: write the argument as the strings it may be (`args = { cmd = "go|pause|stop" }`),
     so that a call with any other is refused at once with the choices named, instead of a free string the code
     checks itself;
   - state that changes: declare it with `ext:Event(topic, { doc, data })` and `self:Emit(topic, data)` when it
     changes, with only the fields that changed. A local extension's program hears it with
     `@ext.on("bus:<id>.<topic>")` (无限工坊 0.10.4 and later: its SDK). Do not make callers poll a Read capability
     for it;
   - an extension with a part on the computer too (a local extension of 无限工坊 with the same id, or whose manifest
     brings this addon): `ext:Local()` answers `{known, listed, on, running, version, options}` of that part (the
     bus event `kit.local {extension}` says when it changed), and `ext:OnReport(app, fn)` hears what its program
     reports for an app it drives (`fn(report, replay)`; `ARCHITECTURE.md` section 10).
5. Docs: an `AGENT.md` in the addon folder (what the tools are for, how to use them together, its sources and their
   items' fields, its facets and their fields, cautions), and
   `skills/<name>.md` only for a workflow that needs several tools in order (its front matter: `name`, `title`,
   `description`, `arguments`; `needs: shell` when the client must run commands in the background, `mcp: <name>
   <URL>` for another MCP server it uses).
6. Check: the workshop's `check` on the addon until it reports no errors. Keep each capability's full id
   (`<extension>.<name>`) and each event's full topic within 64 bytes.
7. Try it in the game. A new addon, new files and `.toc` changes (`X-Wuxian-Requires` too) appear only after a full
   restart; later Lua changes: the workshop's `load` `{"target": "<Addon>"}` (`extension_load` for a local extension's
   addon), or a UI reload. Then:
   - `wk_docs` with the extension's id lists its tools, sources, facets and events (after the restart, load or reload);
   - call a Read tool and check the answer;
   - for a source, hear it with a temporary app: `wk_kit_app_open` with `{"app": "peek", "temp": {"title": "Peek",
     "hear": ["<source>:<what>"]}, "minutes": 15}` (`temp` is the temporary app's whole declaration), make the thing
     happen in the game, read `wk_kit_app_recent` with `{"app": "peek", "since": 0}`, then `wk_kit_app_stop`;
   - for a facet, see it with a temporary app (`"see": ["<facet>"]` in its `temp`) and read its snapshot with
     `wk_kit_app_state` and `{"app": "peek"}` (each wake's `state` holds the same);
   - for a Change tool, tell the player first, make the proposal, `wk_wait` for the outcome, and offer `wk_kit_undo`
     afterwards.

   Hot reload (WuxianKit 0.10.5 and later: `## X-Wuxian-Requires: WuxianKit 0.10.5` and `Kit:Requires("0.10.5")` in
   the guard). `load` runs the addon's files again, in `.toc` order, and WuxianKit makes the run come out as the first:
   - the window: each `Kit:Extension(id[, info])` opens one for the extension, until the frame ends. With `info`
     while it is closed, it starts a new run (`ext.loads` + 1); with `info` again in the same frame it is the same run
     (at the login every file runs in one frame), across loads it is a new one. So pass `info` in the first file of
     the `.toc` only; the other files take the object with `Kit:Extension(id)` (it opens the window, no new run);
   - what a file registers at its top level (the window open) belongs to the run and takes the place of the run
     before's, only once registered again: the first `ext:On(event, fn)` of a run for an event takes back the earlier
     runs' handlers of that event (handlers of one run, from several files, all stay); the first `ext:Every` of a run
     stops the earlier runs' timers (all of the extension's: keep all its top-level timers behind a guard, or none).
     What the new run does not register again keeps working;
   - what `setup` registers, and what is registered at run time (the window closed: in an event handler, in a timer),
     belongs to no run: a load neither replaces nor takes it back. What `setup` registers goes when the extension goes
     off, and `setup` registers it again when it is back on, once;
   - `ext:Listen(topic, fn)` (the bus) and `ext:CommListen(prefix, fn)` (addon messages) go as `ext:On` does, by
     topic and by prefix. `WuxianKit:On` and `WuxianKit.Comm.Listen` belong to no extension: called at a file's top
     level they add one more at every load, so use the `ext:` ones (or call them in `setup`);
   - `ext:Button` replaces the one of the same `id` (`ext:Button(label, fn, { id = "open" })`), with no `id` the one
     whose label reads the same (an `L"KEY"` label is a new function at every run: its text tells it; two of the
     same text in one load stay two),
     `ext:Command` the one of the same word. Capabilities, scopes,
     events, options, sources and facets are replaced by name; one deleted from the code stays until a UI reload.
     Load the whole addon (`{"target": "<Addon>"}`), not one of its files;
   - hooks: `ext:Hook(target, "Method", fn)`, `ext:Hook("GlobalFunction", fn)` and
     `ext:HookScript(frame, "OnShow", fn)` hook once and call the `fn` of the last run, with the hooked function's or
     script's arguments, only while the extension is on (an error in `fn` is reported, the game's function is not
     affected). When the function hooked was replaced (the load defined your own function again) or the script set
     again (`SetScript`), they hook the new one and the old hook passes nothing on. A plain `hooksecurefunc` or `HookScript` adds one more layer at every load and cannot be taken back;
   - an extension's id is its addon's: another addon that defines it again (a built-in one's id above all: `chat`,
     `tune` ...) gets an error, so take an id of your own;
   - new code needs no guards of its own for any of this: no global registry (`_G.MY_REGISTERED`), no generation
     counter, no `ns.hooked` flag. Code that has the template's `if not ns.hooked then ns.hooked = true ... end` still
     works: the guard keeps the first run's handlers and timers, and they go on working. Do not register the same
     event both in a guard and outside it at the top level: at a load the one outside replaces the guarded one;
   - `ext.loads` is how many times the files have run (1 the first time): above 1 is a hot reload. `setup` is not
     called again by a load.
8. An adapter for an interface: the quest guide (section 13). The extension `route` (任务指引) takes the step the
   player is on from a provider; another guide addon becomes one through an adapter in a custom extension, never in
   WuxianKit or in the guide addon. WuxianKit's own `WuxianKit_Guides` (任务指引适配, the RestedXP adapter) is a full
   example:
   - the `.toc`: `## Dependencies: WuxianKit`, `## OptionalDeps: <the guide addon>`,
     `## X-Wuxian-Requires: WuxianKit 0.10.0`;
   - provide it while the extension is on and the guide addon is loaded:
     1. in the extension's `setup` (it is turned on), if the guide addon is loaded:
        `WuxianKit.Route:Provide("<id>", { title, addon, extension, Active, Current, Start, Stop })`;
     2. on `ADDON_LOADED`, while the extension is on: the same call once the guide addon has loaded later. A provider
        is taken up whenever it comes;
     3. turned off: give the adapter `extension = "<your extension's id>"` and do nothing more. While that extension
        is off the quest guide does not read the provider (it stops reading at once), and takes it up again when the
        extension is back on. Without `extension`, take it back yourself in `teardown`:
        `WuxianKit.Route:Provide("<id>", nil)`;
   - the adapter: `Active()` is true while the addon runs a guide; `Current()` returns the step in the standard shape
     (`key`, `goals` of `op` go, kill, collect, accept, turnin, talk, use or other, with `target`, `quest = {id,
     name}`, `objective`, `place = {map, x, y, zone}`; the raw lines in `text`); `Start(changed)` calls `changed()`
     when the step may have changed and `changed("arrive", place)` at its waypoint; `Stop()` lets go. The second
     argument of `changed("arrive", ...)` is the place reached, `{map, x, y, zone}`; leave it out and the quest guide
     takes the place of the step's first `go` goal. An arrival is told once in 5 seconds for a step;
   - give structured goals from the addon's own step data, never by parsing its text; give a quest id and objective
     where the step names a quest (WuxianKit then fills in the progress from the client);
   - try it: `WuxianKit.Route:Providers()` lists it; choose it in the quest guide's option `provider` in /wk,
     see the facet `route` and hear `route:*` with a temporary app, and follow the guide in the game.
9. Report what the extension offers and what you checked in the game.

Never change the game behind the player's back: Send and Change go through proposals, and only the player can
pre-approve a category.
