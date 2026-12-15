# 无限工坊 · 扩展框架（WuxianKit）架构说明

WuxianKit 是插件的 Agent 接入框架，由三部分组成：**扩展是零件，应用是成品，核心是运行时**。

- 扩展（零件）只写声明：能做什么（能力）、能让应用听到什么（来源）、能让应用看到什么（状态面）、发出哪些事件、给 Agent 的说明。
- 应用（成品）是一份声明：听哪些来源、看哪些状态面、条目怎么攒成唤醒、玩家能下什么指令；由 Agent 照技能驱动，或由无限工坊本机扩展自己的程序驱动。
- 核心（运行时）负责其余：校验参数；把更改游戏的操作变成提案，在游戏里预览，玩家执行后生效，可以撤销；管理存储、游戏事件、定时器和 `/wk` 窗口；登记来源与状态面、运行应用；生成清单交给 Agent。

依赖只往一个方向走：应用用扩展，扩展不知道有哪些应用，核心不认识具体的扩展和应用。在游戏外「听」游戏只有应用一条路。

**事实归核心，说法归应用。**「发生了什么」（来源）与「现在怎样」（状态面）由框架的扩展给出；「说不说、何时说、怎么说」留在应用。应用不自己从条目里推算状态，也不解析游戏文字。

核心不认识任何第三方插件。要接第三方插件的，框架定一个接口（如任务指引，第 13 节），由自定义扩展写适配器接上（如「任务指引适配」接 RestedXP）。

本文写给扩展和应用的作者。给 Agent 的用法说明见同目录的 `AGENT.md`；交给 Agent 的开发做法见 `skills/kit-extension.md`（写扩展）与 `skills/kit-app.md`（写应用）。

## 1. 分层

| 层 | 负责 | 不负责 |
|---|---|---|
| 应用（成品：插件、Agent 或无限工坊的本机扩展声明） | 声明听哪些来源、看哪些状态面、唤醒节奏、指令、选项；Agent 处理唤醒，决定说什么，经提案行动 | 直接改游戏；自己推算游戏状态 |
| 扩展（零件：内置或别的插件） | 声明能力、来源、状态面、事件、选项、命令；附带 `AGENT.md` 与 `skills/` | 确认、撤销、权限、传输；不认识应用 |
| 核心（运行时） | 校验、提案、免确认、撤销、存储、事件、定时器、窗口；来源与状态面登记、应用运行、摘要与租期；状态面 `me`；生成清单 | 具体玩法；认识第三方插件 |
| 开发组件 WoWBridge（可选） | 把能力和事件交给无限工坊：不带代码的调用与事件 | 业务逻辑 |
| 无限工坊 App | 按固定规则把清单翻译成 MCP；从插件文件夹读说明与技能；本机扩展（第 10 节） | 针对某个扩展或应用的代码 |
| Agent | 使用标准 MCP 工具（游戏里的扩展与无限工坊的本机扩展） | 直接改游戏 |

扩展框架是可选插件：无限工坊不会自动安装它，它也不依赖无限工坊。没有无限工坊时照常运行，只是没有 Agent；别的插件也可以直接调用它，不经过 Agent。

## 2. 目录

```
WuxianKit/
  WuxianKit.toc  Bindings.xml  Media/
  AGENT.md                 给 Agent：能力的类别、提案、应用、规则、事件
  ARCHITECTURE.md          本文
  Core/                    运行时
    Locale.lua             核心的中英文字
    Kit.lua                公共表 WuxianKit：文字与语言、总线、载入 / 登录 / 退出钩子
    Schema.lua             参数声明与校验
    Extension.lua          扩展对象与生命周期、存储、游戏事件、定时器、选项、命令、来源、状态面
    State/                 状态层（第 18 节，预览：内核自己用，公开接口经实验室）：
      Clock.lua            共用计时驱动（一个 OnUpdate 加小顶堆；加载画面期间冻结）
      Tree.lua             状态树：格、提供者（ext:Provide）、变化记录、订阅、信号
      Cond.lua             条件：对格与信号的判断，建立时解析路径并校验
      Wait.lua             等待与监视（S:Wait、S:Watch）
      Out.lua              外送（实验室模块打开后才生效）：能力 lab.state.*、事件 kit.state 与 kit.state.waited、来源 state；模块 sm 的 lab.sm.*
      Machine.lua          机器（ext:Machine）：运行时、sm 这一枝、能力 lab.sm.* 的定义；载入排在 Apps/ 之后
    Kinds.lua              五类能力与 Setting；Call / Propose；清单与修订号
    Digest.lua             摘要：条目攒成唤醒、紧急条目、租期、回看
    Proposals.lua          提案管线：预览、执行、战斗排队、等待生效、快照撤销、执行前取消、免确认
    Comm.lua               玩家客户端之间的插件消息（WuxianKit.Comm）
    Bridge.lua             经 WoWBridge 交给 Agent
    UI/                    提案窗口、扩展框架窗口（/wk）、应用卡片（AppPanel）、样式（WuxianKit.Skin；颜色取共用色板 Palette.lua，与 WoWBridge 的同一份文件，版本新的生效）
    Builtins.lua           核心自己的扩展 kit：扩展开关、提案查询、撤销、清单、称呼；本机端名单与 ext:Local；来源 bus、状态面 me
    Lab.lua                实验室的门（第 19 节）：模块登记与开关（只有玩家能开关）、WuxianKit:Lab / LabInfo、kit.lab.list、.toc 的 X-Wuxian-Lab；预览模块 state、sm 的外壳
    Apps/                  应用运行时（第 10 节），五个文件：
      Decl.lua             声明：WuxianKit:App、字段、校验、记住与撤回、存储
      Deliver.lua          条目：发号、净化、回看的环、交给摘要
      Run.lua              运行：节奏与免打扰、订阅来源与状态面、开始与停止、租期
      Api.lua              kit.app.*、kit.apps、状态、事件 kit.app
      Report.lua           上报：kit.app.report、存下的上报、ext:OnReport
  Extensions/<名称>/        零件：<名称>.lua 等代码、AGENT.md、可选 skills/
  Extensions/Guide/        界面指引；其中 Tree.lua、Changes.lua、State.lua、Adapters.lua、Feed*.lua 是界面树，Dom.lua、Debugger.lua 是它的调试面板（第 17 节）；State.lua 在内核的探针上声明状态树的 ui 这一枝，Changes.lua 是这一枝上的视图（第 18 节）
  Extensions/Route/        系统扩展「任务指引」（第 13 节）
    Route.lua              接口 Route:Provide、来源 route、状态面 route、选择提供者
    Native.lua             内置提供者「游戏自带」
  skills/                  开发说明：kit-app.md（写应用）、kit-extension.md（写扩展）
```

仓库里与 `WuxianKit/` 并列的还有一个单独发版的插件：

```
WuxianKit_Guides/          自定义扩展「任务指引适配」（guides，第 13 节）
  WuxianKit_Guides.toc     Dependencies: WuxianKit；OptionalDeps: RXPGuides
  Guides.lua               扩展 guides：启用时为每个已载入的指引插件提供适配器
  RestedXP.lua             RestedXP 的适配器
```

- 载入顺序（.toc）：核心（最后是 `Builtins.lua`、`State/Out.lua`、`Lab.lua`、`Apps/`、`State/Machine.lua`），然后各扩展。框架不带应用（成品）：应用由带来扩展的插件声明（第 10 节），那些插件在框架之后载入，应用要听的来源、要看的状态面那时已经登记。
- 说明文件夹（docs）：扩展的和应用的是同一个约定，一份可选的 `AGENT.md`（给 Agent 的说明）加上可选的 `skills/*.md`（技能，第 7 节）。

## 3. 扩展

### 定义

```lua
local Kit = WuxianKit
local L = Kit:Words {
  zhCN = { TITLE = "示例", VOLUME = "音量", SCOPE = "示例设置" },
  enUS = { TITLE = "Demo", VOLUME = "Volume", SCOPE = "Demo settings" },
}
local demo = Kit:Extension("demo", { title = L"TITLE", version = "1.0.0", defaults = { volume = 3 } })
demo:Scope("settings", L"SCOPE")
```

- `id`：小写字母、数字和下划线；`kit` 是核心自己的，`app` 留给应用的唤醒（`app.<id>`），都不能用。能力的 id 是 `<扩展>.<名称>`，事件主题是 `<扩展>.<主题>`。
- `info` 的字段：`title`、`version`、`notes`、`addon`（所属插件的文件夹名；核心先看调用栈，说得出定义它的那个插件就以调用栈为准，说不出时才用这一项）、`defaults`（存储的默认值）、`setup(self)`（启用时）、`teardown(self)`（停用时）、`docs`（`AGENT.md` 与 `skills/` 所在的子文件夹，相对于插件文件夹；不写就是插件文件夹本身）、`prompt`（`skills/` 里一个技能的 `name`，见下）。
- 多个文件组成的扩展，其他文件用 `Kit:Extension("demo")`（不带 `info`）取回同一个对象；带 `info` 的只在第一个文件（见下「热载」）。
- 扩展的能力、来源、状态面不引用应用。要交给 AI 运行的会话写成应用（第 10 节）：由带来这个扩展的插件声明，`extension` 写这个扩展，应用随扩展发布，扩展停用时应用停止。

### 生命周期

- 内置扩展在扩展框架的存档载入后启用；别的插件的扩展在它的文件执行完后启用。
- 玩家在 `/wk` 里停用后立即生效：游戏事件不再交给它（只有它要的事件随之注销，客户端不再为它调用），定时器停止，它登记的来源不再有条目、状态面不再读取（正在听这些来源、看这些状态面的应用停止，`why = "extension"`，之后不能开始），能力拒绝调用，它还没执行的提案作废（执行到一半的撤回已执行的步骤）。它经提案做过的更改保留，可以在执行记录里撤销；它在界面上创建的东西要重载界面后才清除。
- 停用记在 `WuxianKitDB.off`，重载和重新登录后仍然停用。

### 热载（0.10.5 起）

无限工坊的 `load` 在运行中的游戏里把插件的文件按 `.toc` 顺序重新跑一遍（逐个文件发，文件之间游戏照常运行）。扩展框架按下面的规则让重跑的结果和第一次一样，扩展不必自己写全局守卫或代次号：

- 窗口：每次调用 `Kit:Extension(id[, info])`（文件在跑）就给这个扩展开一个窗口，到这一帧结束时关上。窗口关着时带 `info` 调用，是新的一轮（`ext.loads` 加 1）；同一帧里再带 `info` 调用不算新一轮（首次登录时所有文件在同一帧载入），跨次热载的才算。所以只让第一个文件带 `info`。
- 文件顶层（窗口开着时）的登记属于当前这一轮，新一轮重新登记时才替换上一轮的：
  - `ext:On(event, fn)`：本轮第一次登记 `event` 时，撤掉这个扩展更早几轮登记的 `event` 处理函数；同一轮里几个文件各登记同一事件，都保留；本轮没再登记的事件，旧的处理函数照常工作。
  - `ext:Every`：本轮第一次登记计时器时，停掉更早几轮的全部计时器（按扩展整体，不分文件）；本轮一个都没登记，旧的照常运行。所以一个扩展顶层的计时器要么都放在守卫里，要么都不放。
  - `ext:Listen(topic, fn)`（总线）、`ext:CommListen(prefix, fn)`（插件消息）：和 `ext:On` 一样，按主题、按前缀替换更早几轮的。直接调 `WuxianKit:On`、`WuxianKit.Comm.Listen` 的不属于任何扩展，文件每跑一次多一份：扩展里用 `ext:Listen`、`ext:CommListen`，或放进 `setup`、守卫。
- `setup` 里和运行中（窗口关着时：事件处理函数里、计时器里）的登记不属于任何一轮，不参与替换，热载也不撤。`setup` 登记的在扩展停用时清掉，再启用时 `setup` 重新登记，不会多一份。
- `ext:Button` 按 `id`（`opts.id`）替换，没给 `id` 的按标签当前显示的文字（`L"KEY"` 每轮是新函数，看它的文字）；`ext:Command` 按 `word` 替换；不同的保留，不分窗口。`ext:Need` 说过的不变，它是扩展的运行状态。
- 守卫写法（无限工坊模板的 `if not ns.hooked then ns.hooked = true ... end`）0.10.5 起不再需要，但仍然能用：守卫挡住了重新登记，第一轮的处理函数、计时器就留着照常工作。只有一点：守卫里和守卫外在顶层登记同一个事件时，热载后守卫外的那个替换掉守卫里的，守卫里的就没了。
- 后面的文件用 `Kit:Extension(id)`（不带 `info`）取对象，开窗口但不开新一轮，登记算同一轮；不调它、直接拿别处存的对象登记的，算运行中的登记。热载要载整个插件；只载后面某个文件，它登记的会和上一次的并存，多一份。
- 能力、范围、事件声明、选项、来源、状态面也不撤：同名再声明就替换（来源、状态面见第 5 节）。代码里删掉的那一项留到重载界面，免得文件跑到一半时应用和 Agent 的工具忽有忽无。
- 钩子用 `ext:Hook`、`ext:HookScript`：只装一次，每次热载换成新的 `fn`；被钩的函数换了（热载重新定义了自家的函数）或脚本又 `SetScript` 过，就在新的上重新钩一次，旧钩子不再转。直接调 `hooksecurefunc`、`HookScript` 的，每跑一次多一层，撤不掉。
- `setup` 不因热载再调；要判断是不是热载，看 `ext.loads`（大于 1 就是）。
- 只有扩展所在的插件能再定义它：再带 `info` 调 `Kit:Extension` 时，比较这次的插件（调用栈说得出就是调用栈的，说不出才看 `info.addon`）和扩展所属的插件（内置扩展属于扩展框架；官方扩展 `ns.OFFICIAL` 属于它的插件，如 `guides` 属于 WuxianKit_Guides，那个插件还没载入时也一样，先载入的别的插件占不到），两边都知道又不同的报错「id 已被占用」，换一个 id；`info.addon` 与调用栈不一致的，报错里另外写明。调用栈认的是调用 `Kit:Extension` 的那个文件所在的插件文件夹（跳过扩展框架 `Core/` 里的文件；无限工坊的 `load` 也照这个认）；对话栏里运行的代码、不在 `Interface/AddOns` 下的文件说不出是谁，不比较，也不往下猜。
- 热载前生成、还在等确认（或等时刻、等脱战）的提案，执行时用重新载入的能力：参数照新能力再查一遍，种类、预览、免确认范围都与提案时一样才执行（预览比的是玩家看到的那几行，不算窗口另加的「已达上限」；或者与原来的能力此刻会显示的相同：预览里带的游戏当前值变了不算预览变了），多步提案里新能力要单独成一个提案的（`alone`）也不执行；不一样的以失败结束，`error` 写明「能力在提案后被重新载入……请重新提议」，玩家没看到的内容不会执行。

### 扩展对象的方法

| 方法 | 作用 |
|---|---|
| `ext.db` | 自己的存储（`WuxianKitDB.ext[id]`），已填入 `defaults` |
| `ext:On(event, fn)` | 游戏事件，启用期间才交给它。这个客户端没有的事件（`RegisterEvent` 报错）报一次错、不注册，扩展照常启用 |
| `ext:Listen(topic, fn)` | 总线事件（同 `WuxianKit:On` 的主题写法），启用期间才交给它；热载按主题替换（见「热载」） |
| `ext:CommListen(prefix, fn)` | 插件消息（同 `WuxianKit.Comm.Listen`），启用期间才交给它；热载按前缀替换 |
| `ext:Need(event, needed)` | 它对这个游戏事件的处理现在要不要（默认要）：没有处理要的事件不注册，游戏也就不调进来。聊天这类频繁的事件，没人用时这样关掉 |
| `ext:Every(seconds, fn)` | 定时器，启用期间运行 |
| `ext:Emit(topic, data)` | 总线事件 `<id>.<topic>`，同时交给 Agent（`kit.*`、`app.*` 是核心自己的主题，第 9 节） |
| `ext:Event(topic, { doc, data, forward?, kept? })` | 声明会发出的事件，写进清单（`data`：字段 → 类型）。带 `forward` 的事件只在有人听时外送，清单条目带 `quiet = true`：WoWBridge 的 `Listening(topic)` 为真（0.10.3 起，无限工坊真的订阅了；先问它）或 `forward()` 说要（扩展自己的租约），有一个就发；总线上照样都有。`kept`：扩展自己留着每一条、Agent 能再读，没发出的不进 `kit.dropped` |
| `ext:Source(name, spec)` | 登记一个来源：应用能听的条目（第 5 节） |
| `ext:Facet(name, spec)` | 登记一个状态面：应用能看的现状（第 5 节） |
| `ext:Provide(prefix, spec)` | 登记状态树上自己的一枝（第 18 节）。预览：内核与内置扩展直接用；别的插件的扩展经实验室模块 `state`（第 19 节） |
| `ext:Machine(name, spec)` | 定义一台机器 `<id>.<name>`（第 18 节）。预览：别的插件的扩展经实验室模块 `sm` |
| `ext:Scope(name, title)` 或 `ext:Scope(name, { title, budget })` | 免确认的类别，玩家在窗口里勾选。名称可以带点分层（`guild.reply`），授权上一层也覆盖下一层；`budget = { per = 秒, most = 次数 }` 是建议的限额，玩家勾选时预先选上（第 6 节）；`per` 60–86400、`most` 1–100，超出范围或不是数字的在声明时报错 |
| `ext:Option(name, { title, kind, default, hint, changed, get, set, ... })` | 玩家在窗口里设置的选项，见下；只能由玩家修改，Agent 经 `kit.options` 只读 |
| `ext:Get(name)` | 读选项的值（列表返回副本） |
| `WuxianKit:Wants(topic)` | 此刻有没有人要这个事件：总线上有点名这个主题或它前缀的监听者（`WuxianKit:On`、听它的应用；听全部的 `"*"` 不算），或它声明的 `forward()` 说要，或 WoWBridge 的 `Listening(topic)` 为真。没人要时扩展可以不做（不记）这一条；`forward()` 里不要问自己的主题 |
| `WuxianKit:Carries()` | WoWBridge 能不能说出谁在听（句柄有 `Listening`，0.10.3 起）。能时外送由无限工坊自己的订阅决定，扩展的租约（如界面指引的读者租约）只管留记录；更旧的 WoWBridge 说不出，这样的租约还得让 `forward()` 说要。「有没有人要」问 `WuxianKit:Wants` |
| `ext:Command(word, fn, help)` | 斜杠命令 `/wk <word>` |
| `ext:Status(fn)`、`ext:Button(label, fn, { id, on, hint, note })`、`ext:Redraw()` | 窗口里这一页的一行状态和几个按钮（`id`：区分按钮的名字，热载时同 `id` 的替换；不给就按标签显示的文字，同一次载入里文字相同的两个按钮仍是两个）；`on` 给了就是开关按钮，为真时金色（临时打开的面板只用它，不再另设选项）；`hint` 悬停说明；`note` 按钮行下一行灰字（相同的只出一次）；别处（命令、面板自己的关闭键）改了开关调 `ext:Redraw()` 重画这一页 |
| `ext:Hook(target, method, fn)`、`ext:Hook(name, fn)` | 钩住函数（`hooksecurefunc` 的两种形式：表的方法，或全局函数名）：每个扩展、目标、方法只装一次，调用时转给最后一次登记的 `fn`，参数与原函数相同；扩展停用期间不调；`fn` 出错照核心的安全调用处理，不影响原函数；`fn` 为 nil 不再转（0.10.5 起） |
| `ext:HookScript(frame, script, fn)` | 钩住框体脚本（`frame:HookScript`），规则同 `ext:Hook`（0.10.5 起） |
| `ext.loads` | 这个扩展的文件跑过几次：第一次 1，每热载一次加 1（同一帧里不重复算）；文件顶层的 `On`、`Every` 按它分轮替换（0.10.5 起，见「热载」） |
| `ext:Tell(text)` | 以扩展名义在聊天框给玩家一行提示 |
| `ext:Char()` | 本角色的存储（`ext.db.chars[角色 GUID]`），第一次用时建好 |
| `ext:Local()` | 这个扩展的本机端（装在电脑上的那一半）现在怎样：`{ known, listed, on, running, version, options }`（第 10 节「本机端」） |
| `ext:OnReport(app, fn)` | 听本机端为应用 `app` 发来的上报：`fn(report, replay)`（第 10 节「上报」） |

选项的 `kind`：

| kind | 控件 | 值 | 另外的字段 |
|---|---|---|---|
| `boolean`（默认） | 勾选框 | `true` / `false` | |
| `text` | 文本框 | 字符串 | |
| `number` | 数字框 | 数字，夹在 `min`–`max` 之间、按 `step` 取整 | `min`、`max`、`step`（默认 1）、`unit`（单位文字，`L"KEY"` 或字符串） |
| `choice` | 一排按钮，选一个 | 某个 `value` | `choices = { { value, label }, ... }`，`label` 可以是 `L"KEY"`；存的值不在其中时按 `default` |
| `list` | 文本框，用逗号（`,`、`，`、`、`）分开 | 字符串的表：去掉首尾空白、去空、去重，最多 20 项，每项最多 32 字节 | |

- 玩家改了选项，核心调 `changed(self, value)`，并发出总线事件 `kit.option`（`{ extension, name, value }`；应用的选项是 `{ app, name, value }`，两个键只带一个）。
- 放宽类选项带 `widens`：改了会让更多事不经玩家确认（远程扩展「接收谁的提案」）。`widens = true`：勾选框打开、其他种类的任何改动都算放宽；`widens = function(before, after)` 自己判断这一次算不算（出错按放宽算）。放宽只认玩家亲手操作（鼠标点在控件上，文字框按回车保存），宏和脚本点、提交的拒绝（第 6 节）；收窄不受限。
- 值存在扩展自己那里的选项带 `get`、`set`（两个一起给）：`{ kind, title, default, get = function() … end, set = function(v) … end }`。核心不存它的值：显示和 `ext:Get` 都调 `get()`（返回 nil 就是 `default`），玩家改了调 `set(v)`（`v` 已按 `kind` 规整），再照常调 `changed`、发 `kit.option`。已有自己存档的插件用它，一个值只存一处。
- `WuxianKit:OptionsPanel(id, parent, width)`：在插件自己的窗口里画扩展 `id` 的全部选项，样式与 `/wk` 一致，两处改的是同一份；返回一个框体（高度已按内容设好），`:Refresh()` 重画。扩展不存在或没有选项时返回 nil。
- `kit.options { extension }`（读取）：`{ [name] = { title, kind, value, default, choices?, min?, max?, unit? } }`，标题按当前语言。Agent 用它了解玩家的设置，不能修改。

复制框与接入：

- `WuxianKit:Copy(text, { title, hint, how, done })`：一个只读的复制框，文字已选中、输入焦点在框里，改了内容就恢复原文并重新选中；最下一行是 `how`（不写就是「Ctrl+C 复制」），玩家按 Ctrl+C 后显示「已复制」并在片刻后收起，调 `done()`；Esc、Enter、关闭按钮关闭。无限的客户端不允许插件写剪贴板（`CopyToClipboard` 受限），要复制给玩家的文字都用它。同一时间只有一个复制框，新的替换旧的。
- `info.prompt`：只记下扩展的主技能，扩展页不再有按钮。要让玩家交给 AI 的，写成应用（第 10 节）：应用卡片上的「交给 AI」复制启动语，任何接了无限工坊 MCP 的 Agent 都能用。
- `WuxianKit:Requires(version)`：扩展框架的版本不低于 `version`（`"0.5.0"`）时为真。可选依赖扩展框架的插件用它判断新接口在不在；扩展代码的第一行用它挡住比 `X-Wuxian-Requires` 更旧的扩展框架（第 8 节）。
- `WuxianKit:Needs(addon)`：插件 `.toc` 的 `X-Wuxian-Requires` 要的版本（`{ [名称] = "0.7.0" }`，没有时为 nil）和其中现在不满足的（`{ { name, needs, has } }`，都满足时为 nil；第 8 节）。

声明会发出的事件：

```lua
demo:Event("changed", { doc = "the volume changed", data = { volume = "number" } })
```

### 文字与语言

- 给玩家看的文字写中英两份：`Kit:Words { zhCN = {...}, enUS = {...} }`。玩家可以在 `/wk` → 核心里切换语言（或 `/wk lang`），切换立即生效。选「自动」时跟随 WoWBridge 的语言（`WoWBridge.Language()`，0.10.3 起；无限工坊的插件一处设置），没有时跟随客户端。
- 运行时用 `L.KEY`；声明里的标题、范围、选项、按钮写 `L"KEY"`。后者在显示时才取值，所以会跟着语言切换。
- 给 Agent 的 `doc`、错误信息、`AGENT.md` 用英文。
- 用语要简洁、规范，像游戏自己的界面。

## 4. 五类能力

| 类别 | 声明 | 行为 |
|---|---|---|
| 读取 | `ext:See(name, spec)` | `run(self, args, opts)` 立即执行；不读机密值 |
| 存储 | `ext:Keep(name, spec)` | `run` 立即执行，数据存在本机 |
| 指引 | `ext:Point(name, spec)` | `run` 立即执行，只指给玩家看，不改游戏 |
| 发送 | `ext:Say(name, spec)` | 提案；`apply(self, args)`；聊天锁定（首领战、史诗钥石、PvP）时等待 |
| 更改 | `ext:Do(name, spec)` | 提案；`apply(self, args)`；战斗中排到脱战；有 `snapshot` 才能撤销 |

所有类别的 `spec`：

- `title`：玩家看到的名称（名词，如「客户端设置」）。
- `doc`：给 Agent 的说明（英文）。
- `args`：参数声明 `{ 名称 = 类型 }`。类型是 `"string"`、`"number"`、`"boolean"`、`"table"`、`"any"`，可以用 `|` 组合（`"string|number"`），也可以是可选的几个值（`"guild|party"`）；末尾加 `?` 表示可选。未声明的参数会被拒绝。
- `proposes = true`（读取、存储、指引类）：立即执行，答一个由别的步骤组成的提案，例如 `tune.profile.apply`。清单里注明，App 给它加上提案选项 `_title`、`_ttl`、`_after`，不把它当成只指不改的指引。

预览、标签、格式化里凡是来自参数的内容，都要经 `WuxianKit:Escape(text)` 转义（`|` 变成 `||`，换行变成空格），外来文字里的颜色、图标、链接代码就不会生效。Setting 的默认显示已经转义；自己写 `preview`、`label`、`format` 时自己转义。

Agent 交来、给玩家看的文字（`chat.send`、`guide.note`、`guide.tour`、`guide.highlight`）可以写链接记号 `{kind:id:name}`：先转义，再换成客户端给的链接，玩家可以悬停看提示（第 12 节）。

发送和更改类还可以有：

| 字段 | 作用 |
|---|---|
| `scope` | 所属的免确认类别（`ext:Scope` 的名称，或 `function(self, args)`）；不写就按能力本身 |
| `check(self, args)` | 返回不能执行的原因，提案当场被拒 |
| `preview(self, args)` | 预览的一行或几行 |
| `snapshot(self, args)` / `restore(self, snapshot)` | 执行前存快照，撤销时还原（不写 `restore` 就用快照再执行一次 `apply`） |
| `ready(self, args)` | 返回暂时不能执行的原因，「执行」按钮暂不可用 |
| `settled(self, args, result)` | 客户端过一会儿才生效时（建宏、换天赋、存装备方案），返回是否已生效；每 0.1 秒问一次，`settleTime` 秒（默认 5）内没生效就算失败 |
| `failed(self, args, result)` | 等生效期间，客户端已经表明不会生效（扩展听到的失败事件，如天赋的 `CONFIG_COMMIT_FAILED`）时返回原因（文字，或 `true`）：每次先于 `settled` 问，返回了就立即以失败结束、照常回滚，不等满 `settleTime`。不给的照旧只等时限 |
| `combat = true` | 战斗中也可以执行的更改 |
| `reload = true` | 重载界面后才生效，预览会自动注明 |
| `notes = false` | 不要核心自动加注（「不可撤销」「重载后生效」） |
| `links = true` | 预览行里可以有链接记号（来自参数的部分照样先转义）：调用方、总线、Agent 和执行记录读到的是 `[name]`，弹窗画的时候换成客户端的链接（第 12 节） |
| `alone` | 这一步必须单独成为一个提案（`true`，或 `function(self, args)`），例如发到公开频道的消息：它要在玩家点击的那一刻发出 |
| `foreign(self, args)` | 来自别的玩家（`remote:`）或别人分享的配置档（`import:`）时另加的检查：返回原因则整个提案当场被拒，例如写宏时含执行代码的命令 |

## 5. Setting、来源与状态面

### Setting：游戏里存着的一个值

```lua
demo:Setting("volume", {
  title = L"VOLUME", doc = "the demo's volume, 0-10", value = "number", scope = "settings",
  validate = function(self, key, v) if v < 0 or v > 10 then return "0-10" end end,
  get = function(self, key) return self.db.volume end,
  set = function(self, key, v) self.db.volume = v end,
})
```

生成 `demo.volume.get`（读取）和 `demo.volume.set`（更改）。核心负责预览「旧 → 新」、执行前存旧值、执行后读回核对（游戏没有保留新值就算失败，这一步也还原旧值）、撤销还原旧值。

可选字段：`key`（指明是哪一个值的参数，如 `{ name = "string" }`）、`change`（只在更改时成立的说明，只写进 `.set` 的说明：不填值的结果、长度限制、游戏过一会儿才显示）、`validate`、`foreign(self, key, value)`（别的玩家、别人分享的配置档不能设的值，见第 4 节）、`normalize`、`format`、`label`、`explain`、`info`、`same`、`check`、`settle = true`（过一会儿才生效）、`failed(self, key, value)`（带 `settle` 时：客户端已表明不会生效时返回原因，立即失败）、`keep` / `restore`（撤销需要多存的内容）、`reload = true`。

### 来源：应用能听的条目

来源是扩展交给应用的一类条目：「发生了什么」，聊天消息、游戏动态、任务指引的一步、总线事件，或别的插件自己的东西。来源只是订阅接口：不发事件、不攒批、不存储、没有给 Agent 的工具。条目经应用才到游戏外：应用的 `hear` 写 `<来源>:<what>`，核心按它订阅，攒成唤醒（第 10 节）。

```lua
ext:Source(name, spec) -> source
```

- `name`：来源名，也是 `hear` 条目的前缀（`chat:guild` 的 `chat`）。全局唯一：别的扩展再登记同名的报错，同一扩展再登记就替换（听它的应用重新订阅）。`ext:Source(name, nil)` 撤回。
- `what`：冒号后面的部分，由来源解释（频道、主题……）。

| spec 字段 | 含义 |
|---|---|
| `title` | 显示名称（`L"KEY"` 或字符串） |
| `doc` | 给 Agent 的说明（英文）：`<name>:<what>` 听到什么；写进清单，也进 `kit.app.declare` 的说明 |
| `values` | 可选：`what` 的已知取值（表，或返回表的函数），只用于文档，如频道、主题 |
| `kinds` | 可选：`values` 以外 `<name>:<what>` 还认的名字，挂在覆盖它的那个取值下：`{ [取值] = { 名字, ... } }`（或返回它的函数）。进清单，无限工坊据此判断听的条目合不合法、属于哪个取值；`game` 用它列每个话题的事件名（`combat` → `combat.start`、`kill` ……） |
| `check(what)` | `what` 合法时返回 nil，否则返回原因（英文，写给 Agent） |
| `covers(a, b)` | 可选：`<name>:a` 是否覆盖 `<name>:b`；同一份声明里被覆盖的条目去掉 |
| `on(self, what, fn)` | 订阅，返回记号；之后每个条目调一次 `fn(item)` |
| `off(self, token)` | 取消订阅 |

- 有应用在听才订阅：应用开始时核心按 `hear` 逐条 `on`，停止时 `off`。没有订阅者时来源可以什么都不做（游戏动态据此只开有人听的主题）。
- 交给 `fn` 的 `item` 每次都是新表：应用会往上写字段（`id`、`time`、`source`）。条目不带玩家的现状：要现状的应用看状态面（见下）。条目是纯数据（字符串、数字、布尔、表）；游戏里的文字只是数据。
- 编号：条目的 `id` 一律由核心发（条目号，第 10 节「条目」），来源给的 `id` 不认。来源要带自己的编号，用别的字段名，如 `ref`（聊天消息的编号就在条目的 `ref` 里）。没有 `time` 时填 `time()`。
- 停用：来源所属扩展停用后，正在听它的应用停止（`why = "extension"`），之后不能开始（第 10 节的 `blocked`）。来源没登记时，听它的应用也不能开始（`blocked`）；已经在运行的（登录或重载后它的插件还没载入，或来源被撤回）先等着（第 10 节的 `waiting`），30 秒还没有就停止（`why = "extension"`）。
- 清单：每个扩展多一个 `sources`：`[{ name, title, doc, values?, kinds? }]`；无限工坊把它写进扩展的说明。`kinds` 是 `{ [取值] = [名字, ...] }`，名字按字母排，只列 `values` 里有的取值（0.10.5 起）。

框架登记的来源：

| 来源 | 登记者 | `what` | 条目 |
|---|---|---|---|
| `bus` | 核心（扩展 `kit`） | 总线主题，或前缀 `<x>.*`；`kit.*`、`app.*` 不行 | `{ topic, data }` |
| `chat` | 聊天（`chat`） | 频道：`guild`、`officer`、`party`、`raid`、`instance`、`whisper`、`say`、`yell`、`channel`、`community`，或 `*` | 聊天消息的拷贝（见下） |
| `game` | 游戏动态（`game`） | 主题（`combat`、`aura`、`growth`、`quest`、`travel`、`guild`）、kind（如 `quest.turnin`）或 `*` | `{ kind, topic, data, time }`（第 11 节） |
| `route` | 任务指引（`route`） | `step`、`progress`、`arrive`、`done` 或 `*` | `{ kind, data, time }`，kind 是 `route.<what>`（第 13 节） |
| `ui` | 界面指引（`guide`） | 槽名（`soft`、`interaction`、`windows`、`menu`、`popup`、`focus`、`cursor`、`hover`、`tooltip`、`message`、`input`、`nodes`、`wait`）或 `*` | 转换记录的一条 `{ seq, t, slot, ... }`（第 17 节） |

覆盖：`chat:*` 覆盖各频道；`game:*` 覆盖各主题和 kind，`game:<主题>` 覆盖它的 kind；`route:*` 覆盖各 what；`ui:*` 覆盖各槽。

聊天消息（来源 `chat` 的条目；`WuxianKit.Chat` 的 `Read`、`Message`、`On` 给的也是它）：

| 字段 | 含义 |
|---|---|
| `id` | 消息编号，取自核心的计数器，重载后也不重号；回复时作 `chat.send` 的 `reply`。应用收到的条目里它在 `ref`：条目的 `id` 是核心发的条目号 |
| `channel` | 频道 |
| `text` | 游戏里显示的原文，带链接 |
| `plain` | 纯文字：链接写成 `[名字]`，去掉颜色 |
| `links` | `[{ kind, id, name }]`（第 12 节） |
| `sender` | 说话的人（`Ambiguate` 后的名字）；玩家发出的密语是玩家自己 |
| `guid` | 说话人的 GUID（读得到时） |
| `self` | 玩家自己说的 |
| `target` | 密语的另一方（回复给谁）；`channel`、`community` 是频道名 |
| `mention` | 不是玩家自己的，且是密语给玩家或点到玩家的名字 |
| `why` | 现在值得注意的原因：`mention`、`followup`、`question`、`burst`（第 12 节）；玩家自己的话和普通闲聊没有 |
| `time` | 时间（整数秒） |

聊天锁定（首领战、史诗钥石、PvP）时文字是机密值，什么也听不到。

聊天事件只在有订阅（应用听 `chat`，或别的插件 `WuxianKit.Chat:On`）时注册：世界频道、喊话一条约 1 KB，游戏把参数算在第一个收到它的插件头上。玩家自己说过话（`chat.send` 的延后发送）挂在 `C_ChatInfo.SendChatMessage` 上记，不靠聊天事件；`chat.send` 自己发的不算。

别的插件登记来源：

```lua
local subs, n = {}, 0
demo:Source("demo", {
  title = L"TITLE", doc = "demo:changed hears each change of the demo's volume: {volume}",
  values = { "changed" },
  check = function(what) if what ~= "changed" then return "the demo source has only demo:changed" end end,
  on = function(self, what, fn) n = n + 1; subs[n] = fn; return n end,
  off = function(self, token) subs[token] = nil end,
})
local function Changed(volume)                 -- wherever the volume changes
  for _, fn in pairs(subs) do fn({ volume = volume }) end
end
```

### 状态面：应用能看的现状

状态面是扩展交给应用的「现在怎样」：一个小快照，如玩家的等级与区域、队伍、任务指引当前这一步、今天的进度。和来源对称：来源一条条交「发生了什么」，应用用 `hear` 听；状态面在唤醒时读一次，应用用 `see` 看（第 10 节）。Agent 拿到的事实都是读好的，不用从条目里推算。

```lua
ext:Facet(name, spec) -> facet
```

- `name`：小写字母、数字和 `_`，最长 24 字节；也是 `see` 里写的名字。全局唯一：别的扩展再登记同名的报错，同一扩展再登记就替换。`ext:Facet(name, nil)` 撤回。

| spec 字段 | 含义 |
|---|---|
| `title` | 显示名称（`L"KEY"` 或字符串） |
| `doc` | 给 Agent 的说明（英文）：这个状态面是什么、各字段的意思；写进清单 |
| `fields` | 可选：字段 → 类型（`{ level = "number" }`），只用于文档 |
| `read(self)` | 现在的快照：一张纯数据的小表，现在没有时返回 nil |
| `on(self)` | 可选：第一个运行中的应用开始看它时调用（打开探测） |
| `off(self)` | 可选：最后一个看它的应用不看了时调用 |

- 读取：每次唤醒时核心调 `read`，结果放进唤醒的 `state`（第 10 节）。快照要小：序列化后超过 600 字节（`FACET_MAX`）的被截短。读不到的值（机密值）不写。
- 计数类的状态面（如 `today`）只在 `on` 与 `off` 之间计数；`on` 里打开需要的探测，`off` 里放掉。
- 停用：状态面所属扩展停用后，看它的运行中应用停止（`why = "extension"`），之后不能开始（第 10 节的 `blocked`）。没登记、被撤回时同来源：不能开始，在运行的先等 30 秒。
- 清单：每个扩展多一个 `facets`：`[{ name, title, doc, fields? }]`；无限工坊把它写进扩展的说明。

框架登记的状态面：

| 状态面 | 登记者 | 字段 |
|---|---|---|
| `me` | 核心（扩展 `kit`） | `name`、`nickname`（称呼，第 12 节）、`level`、`class`、`classToken`、`zone`、`subzone`、`combat`、`dead`、`resting`、`xp`（本级经验的百分比，整数；满级没有） |
| `group` | 角色信息（`sense`） | `size`、`kind`（`solo`、`party`、`raid`）、`instance`、`instanceType` |
| `route` | 任务指引（`route`） | `provider`、`guide`、`key`、`goals`（精简）、`since`；没有当前步时没有（第 13 节） |
| `today` | 游戏动态（`game`） | `date`、`levels`、`quests`、`kills`、`deaths`、`xp`、`zones`（第 11 节） |
| `ui` | 界面指引（`guide`） | `seq`、`soft`、`interaction`、`windows`、`menu`、`popup`、`focus`、`cursor`、`hover`、`tooltip`（`T:State()`，第 17 节） |

别的插件登记状态面：

```lua
demo:Facet("demo", {
  title = L"TITLE", doc = "demo: the demo's volume now, {volume}", fields = { volume = "number" },
  read = function(self) return { volume = self.db.volume } end,
})
```

## 6. 提案

| 状态 | 含义 |
|---|---|
| `pending` | 等玩家确认 |
| `waiting` | 免确认或已确认，还没到 `after` 时刻，或暂时不能执行（如聊天锁定） |
| `queued` | 已确认，含更改步骤，等脱战后执行（或执行到一半进入战斗，其余步骤等脱战） |
| `running` | 执行中：某一步在等客户端生效 |
| `done` | 已执行；之后可以撤销，撤销后为 `undone` |
| `failed` | 执行失败，已执行的步骤（含失败前已改动游戏的这一步）按快照撤回；战斗中失败的等脱战后撤回，其间带 `rollback = "combat"`；撤不回的步骤列在 `left` |
| `declined` | 玩家拒绝，或在执行前取消，或所属扩展被停用 |
| `expired` | 到期没有处理 |

- 来源：`agent`、`addon:<插件>`、`rule:<名称>`、`remote:<玩家>`（别的玩家经远程扩展发来）、`import:<配置档>`（别人分享的配置档）。
- 威胁模型：同一个 Lua 环境里能运行任意代码的一方（玩家装的插件、扩展、本机 Agent 经无限工坊的 `run` 工具）本来就能做任何事，提案确认对它们是「同意 + 防误操作」，不是安全边界；下面「亲手操作」的各项检查只是让这类代码伪造起来更费事，挡不住存心的代码。硬边界只针对远程提案（`remote:`）和导入的配置档（`import:`）：它们绝不能让任何 Lua 得以运行，即不写含脚本命令的宏、不把按键绑到点击框体或执行代码的宏、不启用插件或扩展、不改执行键、不放宽免确认（见下面「不能写执行代码的宏」一条）。
- 一个提案可以有多步，玩家确认一次。某一步失败就停下，已执行的步骤按快照撤回。只执行仍然有效的能力：所属扩展被停用后，还没执行的提案作废，执行到一半的撤回已执行的步骤。
- 撤回和执行一样避开战斗：要撤回的步骤里有更改类的、又在战斗中时，脱战后再撤回（失败的提案其间是 `failed`、带 `rollback = "combat"`，撤回后再发一次 `kit.proposal`；取消的提案其间不变，提示「将在脱战后撤回」）。
- 撤不回的步骤不会悄悄留下：`restore` 出错的，和本来就撤不回的（已发出的消息、没有快照的更改），提示里说是第几步，提案的 `left` 是这些步骤的序号，`error` 里有原因；这些步骤作为一条执行记录保存（编号同提案），有快照的以后可以撤销。退出游戏（含重载界面）时，已执行、还在游戏里、又没人接着处理的步骤也记入执行记录：战斗中失败等脱战撤回的、执行到一半进入战斗暂停的、暂停后取消等脱战撤回的、正在等客户端生效的。
- `pending`、`waiting` 默认 300 秒内没有处理就过期（`ttl`，10–600 秒）；`queued`、`running` 不会过期。`after` 指定不早于某个时刻执行，必须早于过期时间。
- 战斗中确认的提案，脱战后重新检查一遍（免确认、时间、聊天锁定、就绪）再执行；步骤之间进入战斗时，其余步骤等脱战后接着执行。
- 免确认：一个提案的每一步都属于玩家勾选的类别时，不弹窗直接执行；执行前会再确认一次，玩家已取消勾选的改为待确认。别的玩家发来的提案和别人分享的配置档始终需要确认。免确认只能由玩家在窗口里设置。
- 放宽只认玩家亲手操作，与「执行」同一条规矩：勾选免确认类别、调高限额（次数更多或时段更短，或改成不限）、启用扩展、打开实验室模块、带 `widens` 的放宽类选项（远程扩展的「接收公会成员 / 小队和团队成员的提案」、名单里加人），都要鼠标真在控件上（`IsMouseOver`，且 `GetMouseFoci` 指向它）；文字框里的要在框里按回车保存（回车键按着），失去焦点、从 Lua 提交的不算。`/click`、`:Click()`、从 Lua 调控件的脚本一律不改，在聊天框提示，界面照实际状态重画。取消勾选、调低限额、停用、关闭、名单里删人只会更安全，不受限。核心没有放宽用的斜杠命令或按键绑定；Agent 和 App 的能力都改不了这些（`kit.extension.set` 是提案，照常经「执行」）。`WuxianKit:OptionsPanel` 画在别的插件窗口里的选项同一套规则。
- 分层：类别按点分层，一步属于 `chat.guild.reply` 时，从它往上找（`chat.guild.reply` → `chat.guild`）最近一个玩家勾选的类别，按那个类别算。勾选上一层就覆盖下一层。
- 限额：勾选时可以带限额 `{ per = 秒, most = 次数 }`（默认用类别建议的 `budget`，玩家可以改成别的或不限；建议值不在范围内的 `ext:Scope` 直接报错，任何情况下都不会因为建议值不对而变成不限）。一个类别在 `per` 秒里免确认执行过的步骤（只数免确认执行的，玩家点执行的不算）加上这个提案里属于它的步骤超过 `most` 时，这个提案改为待确认，预览里注明「已到免确认上限」。限额只能由玩家设置；旧存档里的勾选（`true`）视为不限。
- `Kit:Granted(scope)` 答两个值：这一步现在会不会免确认（按分层），以及限额里还剩几次（不限时为 nil）。
- 提案标题经转义，最长 120 字节。弹窗每次显示与上一次不同的提案（换掉正在显示的，或窗口隐藏后再弹出，登录后的第一条也算）时，「执行」按钮和 `/wk yes` 等 1 秒，防止误点；玩家点「下一条」选的不等。
- 弹窗在扩展框架自己画的所有界面之上，含 Agent 经指引等能力写的文字：提示层（TOOLTIP），每次画（显示时至少每秒一次）都提到这一层最上面，底板不透明；界面指引的高亮、便签、导览（Agent 的文字立即显示）也在提示层，但层级低、从不上提，因此在弹窗之下、游戏下拉菜单（FULLSCREEN_DIALOG，层级 9500 以上）之上；/wk 窗口等在对话层（DIALOG）。盖在上面的只有玩家在弹窗里悬停链接时的鼠标提示和物品对比提示。这防的是 Agent 经能力控制的界面；扩展和插件是载入的代码，能做核心能做的一切，不受层级限制，信任边界在代码载入要经玩家批准（见第 8 节）。
- 弹窗不压游戏自己的确认框（StaticPopup：复活、召唤、邀请、插件被阻止提示，以及排队就绪、职责确认等，排在屏幕上方正中的一列，宽 320–420）：默认位置在这一列右侧、小地图下面；玩家拖动过的位置照旧记住。有确认框显示、与弹窗重叠时，弹窗临时让开（移到它们右侧、左侧或下面，取遮挡最少的），确认框关掉后回原位；每次挪动后「执行」照样重新等 1 秒。屏幕很窄（4:3）时这一列两侧放不下弹窗，可能仍有少量重叠。
- 弹窗画出每一步的标题和全部预览，不省略任何一步；放不下时用滚轮翻看（不会越过还没画出的行），最后一行出现在窗口里之前，「执行」按钮和 `/wk yes` 不可用；有一行长到屏幕放不下（窗口会超出屏幕边缘）的，始终不可执行，只能拒绝，拒绝或过期后提案的 `error` 写明 `step too tall`，Agent 据此拆短。执行的各个入口（按钮、`/wk yes`、`/wk yes <编号>`、按键绑定）同一套条件：看完全部步骤、等满 1 秒、界面没有隐藏；`/wk yes <编号>` 指的不是窗口里这条时，先把它换到窗口里（照样等 1 秒）。不满足时 `/wk yes` 在聊天框说明原因。各入口只认玩家亲手操作：按钮要鼠标真在按钮上（`IsMouseOver`，且 `GetMouseFoci` 指向它）；`/wk yes` 只认在聊天输入框里手打、按回车发出的（发出它的是聊天框的输入框、回车键按着，输入框最后一次变动来自玩家键入（`OnTextChanged` 的 `userInput`；脚本用 `SetText` 填进去、等玩家回车的不算），并且要等这个输入框的 `OnEnterPressed` 走完、在它的钩子里才执行）；按键绑定要绑到「执行当前提案」的键（含修饰键）正按着，按着的组合也不是别的绑定，并且这个键是玩家在游戏的按键设置里绑的。判断用的客户端函数（`GetMouseFoci`、`IsKeyDown`、`Is*KeyDown`、`GetBindingKey`、`GetBindingAction`、`C_Timer.After`、`issecretvalue`、`type`、`ipairs` 等）在扩展框架载入时存成局部变量，按钮的方法从框体的元表取（`ns.Methods`），之后的 `/run` 替换全局函数、在按钮上遮盖 `IsMouseOver` 都不起作用。执行键：登录时记下绑到 `WUXIANKIT_YES` 的键（按当前按键方案存进 `WuxianKitDB.runKeys`，第一次登录时取当时绑的），之后只在游戏的按键设置界面（`SettingsPanel`、快速绑定模式 `QuickKeybindFrame`）开着时有变化、以及它们关上时重新记下；别的时候出现的新执行键（宏里 `SetBinding`，即使 `SaveBindings` 后重载）不认，聊天框提示一次，按它也只提示，弹窗里「执行键：F9、SPACE（未认可）」写明当前执行键。脚本自己打开按键设置界面再绑的分不出来。每次画弹窗（`/wk yes`、按键、按钮都经 `UI.Ready` 重画）都核对窗口和「执行」按钮与上次画的一致：窗口只有一个锚点、在上次摆的位置，按钮的锚点、父框体、尺寸、缩放、透明度（含有效透明度）、点击范围（`HitRectInsets` 全为 0）、窗口层级都没变；有变化就摆回去、重新等 1 秒，这次不执行（提示「提案窗口的位置或大小被改动过」）。滚轮、手柄组合键当执行键不支持（`IsKeyDown` 认不出），单独的减号键支持。`/click`、`:Click()`、宏里的 `/wk yes`（经客户端隐藏的宏输入框）、从 Lua 调 `/wk` 的函数或 `WuxianKit_Yes`、从 Lua 让聊天框发出的一行，一律不执行，在聊天框提示怎么执行，提案保持待确认。这些检查的定位见上面的威胁模型：对本机能运行任意代码的一方是防误操作、提高伪造成本，不是安全边界（第 8 节信任说明）。下面的文字检查是第二道。执行的按键只能由玩家自己在游戏的按键设置里绑：提案（不论来源）不能把按键绑到「执行当前提案」（`WUXIANKIT_YES`）、扩展框架的界面或执行提案的宏，也不能写执行提案的宏（`/wk yes` 及 `/wk` 的其他写法、`WuxianKit_Yes`、从 Lua 调 `/wk` 的函数、`/click` 扩展框架的界面）；只挡得住明显的写法。配置档：捕获时略过这类按键和宏（警告里记一行）；玩家自己的旧配置档应用时略过这类项、在聊天框提示，其余照常应用；导入的配置档含这类项时整条被拒。
- 别的玩家发来的提案（`remote:`）和别人分享的配置档（`import:`）不能让任何 Lua 运行（能力的 `foreign`，整个提案当场被拒，原因写明）：按键不能绑到 `CLICK`（点击任何框体都会运行它的脚本），也不能绑到正文执行代码的宏（同下面的检查）；绑到游戏或插件自己的按键命令、`SPELL`、`ITEM`、不执行代码的宏可以（插件自己的绑定运行的是玩家装的代码，和玩家自己按一样）；插件、扩展只能关不能开（开了它的代码就会运行）；免确认、执行键、实验室模块本来就没有能力可改，执行键也不能经任何来源的提案绑。宏：不能写执行代码的宏，宏的正文任何地方含 `/run`、`/script`、`/dump`、`/tinspect`（这两个会执行后面的表达式）、`/console`、`/click`，或客户端给这些命令的其他名字（`SLASH_SCRIPT<n>` 等，含本地化的）、插件登记成同一函数的别名，不分大小写，整个提案当场被拒，原因写明是哪个命令（宏能力的 `foreign`）。远程扩展在发出方就先查，Agent 当场知道；导入配置档时在警告里列出。本机 Agent 的提案和玩家自己的配置档不受此限（仍有上面「执行提案」的文字检查）。`/cast`、`/use` 等不执行代码。挡不住插件自己登记的、内部执行 Lua 的命令。
- 执行过的提案保留最近 50 条，按角色区分：只能在执行它的角色上撤销。玩家可以在窗口里撤销，Agent 用 `kit.undo` 发起撤销提案。
- 每次状态变化都发出总线事件 `kit.proposal`。

接口：`Kit:Call(id, args, opts)`（读取、存储、指引类立即返回结果；发送、更改类返回提案）、`Kit:Propose(steps, opts)`、`Kit:Check(id, args)`（预检：现在提议是否会被拒及原因，不产生提案）、`Kit:Proposal(id)`、`Kit:Proposals()`。

## 7. Agent 接入

- 清单：`Kit:Manifest()`（Agent 经 `kit.manifest` 读取）：`protocol`、`kit`（版本）、`floor`（扩展最低可按哪个扩展框架版本制作，第 8 节）、`language`、`revision`，每个扩展的 `id`、`title`、`version`、`addon`、`builtin`、`state`、`docs`，扩展插件还有 `toc`、`needs`、`unmet`、`built`、`floor`、`gate`（有时才带，同 `kit.extensions`，第 8 节），已启用扩展还有 `capabilities`、`events`、`sources`、`facets`（第 5 节）；以及应用的 `apps`（第 10 节）。另有三项给无限工坊读的规则：
  - `official`：无限工坊自己的扩展（内置扩展与官方插件，`ns.OFFICIAL`）这一行带 `official = true`，别的不带。
  - `quiet`：核心自己的事件里不必叫醒无限工坊的主题（`kit.dropped`、`kit.extension`、`kit.local`）；扩展的事件声明了 `forward` 的，`events` 里那一条带 `quiet = true`。两者合起来就是无限工坊默认不唤醒的主题，不用另抄一份名单。
  - `limits`：核心检查声明时用的上限与写法，平的键（带点），值就是检查时读的那一个（`Core/Kit.lua` 的 `ns.LIMITS`）：`*.bytes` 字节数、`*.max` 个数，`app.reserved` 是 `/wk` 自己的词（应用 id 不能用），`option.step.positive`、`report.count.nonneg` 是布尔。`option.*` 是本机扩展的选项（`kit.local.set`），`app.option.*` 是应用声明的选项。写法（`app.id`、`app.prompt`、`option.name`、`local.id`、`report.step`、`extension.id`）是整段匹配的模式（Lua 加 `^…$`，Python `re.fullmatch`），只用两边意思相同的子集：字母、数字、`_`，方括号字符类（可带范围、开头 `^` 取反、末尾 `-`），以及跟在一项后的 `*`、`+`、`?`；不用锚点、转义、`.`、分组、`|`、`{m,n}`。核心载入时自检，超出子集就报错。
- 修订号：扩展启用或停用、能力、来源、状态面或事件变化、应用的声明变化、插件的启用状态变化、语言切换时改变；报告、选项、本机名单、免确认的变化不改它。每个扩展的部分各自算一个散列并记住，只重算变了的那部分。`official`、`quiet`、`limits` 只随扩展框架的版本变，不算进修订号（版本已经在里面）。变化后约 0.5 秒发出 `kit.changed`，这半秒内的变化合并为一次。`kit.ready`（登录、重载后）的 data 是 `{ version, revision }`，修订号与 `kit.revision` 相同；扩展的名单读 `kit.extensions`。
- 事件经开发组件交给 Agent。WoWBridge 0.10.3 起（句柄有 `Listening`）：核心的事件（`kit.*`）以 `{ keep = true }` 交出，由 WoWBridge 留着等有空再发，扩展框架不再排队；声明了 `forward` 的扩展事件，`Listening(topic)`（无限工坊真的订阅了）或 `forward()` 有一个说要就发；扩展和应用的事件被 WoWBridge 以 `rate`、`full` 挡下的，每 5 秒用 `kit.dropped` 报告一次（`muted`：玩家关了外送，不算丢；声明了 `kept` 的不算；无限工坊连着时才报，没连着就先攒着）；限速由 WoWBridge 一处管，扩展框架不再另设。更旧的 WoWBridge：核心的事件被挡下时留在扩展框架的队列里（最多 50 条）等有空再发，扩展和应用的事件由扩展框架自己限速，`forward()` 说不要就不交给 Agent、也不占限速（链路待机时游戏里出去的每个事件都让无限工坊开一次会话，没人听的流只留在总线上）。两种情况下，定时器都只在有事要做（队列没空、有丢掉的没报）时运行。事件的大小按 WoWBridge 的 `Size` 量（有时），与它截断的口径一致。无限工坊未连接时，开发组件只保留最近的少数事件。
- 能力的完整 id（`<扩展>.<名称>`）与事件的完整主题都不超过 64 字节（开发组件能传的长度）；超出的在声明或发出时就报错，有没有无限工坊都一样。
- Agent 接入需要开发组件 WoWBridge 0.9.7 或更新版本（调用以数据传入，关闭热加载也能用）；没有它或版本更旧时，扩展框架照常运行，只是 Agent 用不到。WoWBridge 的新接口（`Listening`、`Emit` 的 `opts` 与返回值、`WoWBridge.Language`、`WoWBridge.Size`）都按有没有判断，不看版本号。
- 要不要做：发一个事件之前要先花功夫收集的（记一段、拼一张表），扩展可以先问 `WuxianKit:Wants(topic)`（第 3 节），没人要就不做。要不要让自己的租约替无限工坊说「在听」，问 `WuxianKit:Carries()`：为真时 WoWBridge 的 `Listening` 已经说了，`forward()` 只报扩展自己确知的听者（跟踪、选项）。
- 游戏内面板：WoWBridge 0.10.0 起，扩展框架把正在运行的应用报给无限工坊游戏内面板概览页的「正在使用」（句柄的 `Overview`）：每个应用一行，最多 6 行，按开始的先后；行尾注明由谁驱动（本机端、Agent、插件），点一行打开 `/wk` 窗口里这个应用的卡片所在的页。内部管道（`hidden`）不列。应用开始或停止、声明变化、切换语言、登录时更新，内容没变不重复报。更旧的 WoWBridge 没有这个接口，扩展框架什么也不报。
- 说明与技能放在 docs 文件夹：扩展的 `docs`（`Interface\AddOns\<插件>[\<docs>]`），以及插件声明的应用的 `docs`（第 10 节）。每个 docs 文件夹里是可选的 `AGENT.md` 与可选的 `skills/<名称>.md`。无限工坊 App 直接从磁盘读取，不经过游戏。
- 技能文件开头写：

  ```
  ---
  name: tune-setup
  title: Tune a setup
  title-zh: 调一套设置
  description: Change a set of settings ... in one proposal
  description-zh: 按玩家的要求调整一组设置……合成一个可以整体撤销的提案
  arguments: goal, role?
  needs: shell
  mcp: wuxianwow https://wuxianwow.com/mcp
  ---
  正文：给 Agent 的步骤（英文）。参数写成 {{goal}}。
  ```

  `needs`、`mcp` 可选，都用逗号分开：`needs` 是技能对客户端的要求，已知的 `shell` 指能在后台跑命令（等待靠 `wuxian listen`），不认得的值原样保留；`mcp` 是技能会用到、但不是无限工坊的 MCP 服务器，每项 `<名字> <URL>`（只收 `https://`），无限工坊 App 据此列准备清单、帮玩家接入。`name` 是提示词的名字：小写字母、数字和 `-`，字母或数字开头，最长 48 字节（写成大写的按小写算；不写就用文件名），不合这条的技能无限工坊不收、打包报错；每个 skills 文件夹最多 20 个技能（按文件名排，多的不收）。开头的几行用 LF 或 CRLF 换行。`description` 和正文给 Agent 看；`title` 是提示词的显示名称；`title`、`title-zh`、`description-zh` 显示在无限工坊 App 和网站的扩展目录里。参数用逗号分开，末尾加 `?` 表示可选。技能只写需要几个工具按顺序配合的用法，单个工具怎么用写在 `AGENT.md`。

- App 的翻译规则：每个能力一个工具 `wk_<扩展>_<名称>`（点换成下划线），参数按声明生成 JSON Schema，读取类（See）标为只读，别的不标（`kit.app.declare`、`open`、`stop`、`forget` 是存储类）；另有 `wk_docs`（说明）、`wk_wait`（等待提案结果）、`wk_propose`（多步合成一个提案）；`AGENT.md` 成为资源 `wuxian://kit/<扩展>`，开着的扩展与各应用 docs 文件夹里的技能成为提示词（应用的技能归应用）。扩展的说明列出它的来源与状态面；概览列出应用（第 10 节）。
- 没有「听」的工具：Agent 在游戏外听游戏，只走应用（第 10 节）。调试时临时听一会儿，用临时应用。
- 边界：说明和技能只描述用法，不授予权限。发送和更改仍需玩家确认；免确认只能由玩家设置。

## 8. 让别的插件成为扩展

1. `.toc` 写：

   ```
   ## Dependencies: WuxianKit
   ## X-WuxianKit-Extension: demo
   ## LoadOnDemand: 1
   ## X-Wuxian-Requires: WuxianKit 0.10.0
   ```

   扩展框架在登录时载入它（玩家停用的除外），没载入时也会列在 `/wk` 里（`X-WuxianKit-Extension` 只管这两件事；游戏里的扩展与本机端是不是同一个扩展，按 id 与名单的 `addons` 认，第 10 节）。玩家不一定装了扩展框架；已有的插件要在没有它时照常工作，就改写
   `## OptionalDeps: WuxianKit`（不写 `LoadOnDemand`），并只在 `WuxianKit and WuxianKit.Requires and
   WuxianKit:Requires("<它 X-Wuxian-Requires 的版本>")` 成立时注册扩展：游戏自己载入它，扩展框架拦不住，只报告 `outdated`。

   `X-Wuxian-Requires` 写它要的最低版本（可选）：逗号分开，每项「名称 版本」，名称是 `workshop`（无限工坊）或插件文件夹名（不分大小写；字母、数字和 `_ ! . -`，不以 `.`、`-` 开头，最长 64 字节），版本是 1 到 3 段数字、每段最多 6 位（`0.7` 即 `0.7.0`），项内用空格或制表符隔开（全角空格等不算），写不对的项忽略；同一名称（不分大小写）写了两次取较高的版本（两个都要满足）。这些规则与无限工坊、打包工具相同，两个仓库共用一份测试用例（`tests/fixtures/shared/cases.json`）。只管版本、不管有没有：在的才比，必须在的写进 `## Dependencies`。扩展框架按它判断：文件夹的要求不满足（`WuxianKit` 比扩展框架自己的版本，别的文件夹比它 `.toc` 的 `Version`；没装的不算不满足；`workshop` 在游戏里不判断）就是 `outdated`，登录时不载入，在 `/wk` 里开也不载入，`/wk` 的扩展页写「需要扩展框架 0.10.0」，插件收纳盒的提示里多一行，不在聊天框里说；`kit.extensions` 与清单的这一行带 `toc`、`needs`、`unmet`。不按需载入（没有 `LoadOnDemand`）的插件游戏自己会载入，扩展框架拦不住，只报告，插件自己用 `WuxianKit:Requires` 降级。0.10.0 以前的扩展框架不读这个字段，挡住它们的是代码第一行的 `WuxianKit:Requires` 判断（第 2 步）。打包时 `needs` 写进目录条目，无限工坊安装前按它检查。

   反过来，扩展框架的 `.toc` 写 `## X-WuxianKit-Floor: 0.6.0`（`Kit.FLOOR`）：扩展最低可按哪个扩展框架版本制作，比它更早的扩展在这个版本上不再保证能用。扩展按哪个版本制作，看它 `X-Wuxian-Requires` 里的 `WuxianKit` 一项；没写的按 0.7.0 算（这个字段从 0.10.0 开始有，没写的是 0.7.0 或更早的扩展，取最好的情况）。低于 floor 的扩展是 `too_old`：同样登录时不载入、在 `/wk` 里开也不载入，`/wk` 的扩展页写「扩展版本过旧，需更新」，插件收纳盒的提示里多一行，不在聊天框里说；两种都有时算 `outdated`。只判断扩展插件（`X-WuxianKit-Extension`）；内置扩展与核心不判断。扩展框架有 floor 时，`kit.extensions` 与清单的这一行带 `built`（按哪个版本制作），过旧的还带 `floor`；清单顶层也带 `floor`。打包时 floor 写进扩展框架自己的目录条目。

   这两种情况都记在这一行的 `gate`（`"outdated"` 或 `"too_old"`）上，读的一方只看它；`unmet`、`built`、`floor` 说具体缺什么。`state` 只在扩展没载入、本来会是 `off` 时才换成 `outdated` / `too_old`。已经载入的（游戏自己载入的、之前载入过的）照常运行，`state` 保持 `on` / `off`，能力照常列出，`/wk` 里照常显示、开关还在，状态下面多一行提示（「需要扩展框架 0.10.0」或「扩展版本过旧，需更新」）；在插件列表里禁用的（`disabled`）与无法加载的（`missing`）保持原来的 `state`，也可以带 `gate`，`/wk` 里同样多一行提示。插件收纳盒的提示数带 `gate` 的扩展，`disabled`、`missing` 的不数。拒绝开启（`outdated`、`too_old`）时不记下「开」。
2. 代码：先 `local Kit = WuxianKit` 和
   `if not (Kit and Kit.Requires and Kit:Requires("0.10.0")) then return end`（版本与 `.toc` 里 `WuxianKit` 一项相同），再 `Kit:Words`、`Kit:Extension`，再声明能力、来源、状态面、事件、类别（见第 3–5 节）。
3. 在插件文件夹放 `AGENT.md`，需要时加 `skills/`。
4. 检查：用无限工坊的 `check` 检查插件；新插件、新文件和 `.toc` 的改动（包括 `X-Wuxian-Requires`）要完整重启游戏才生效，之后只改 Lua 用无限工坊的 `load`（本机扩展的插件用 `extension_load`）热加载，或重载界面；进游戏后 `/wk` 里应出现它的一页（不装无限工坊时，也可以用 `/run` 调 `WuxianKit:Capabilities()` 看能力是否齐全）；装了无限工坊时，Agent 用 `wk_docs` 查看它的工具、来源、状态面和说明，用临时应用试听它的来源、试看它的状态面。
5. 发布：可以申请收录进无限工坊网站的扩展目录，玩家就能在 App 的「扩展」页安装。
6. 插件还要带应用的（交给 AI 的会话），在插件里另建一个文件夹放应用的声明和技能（第 10 节「插件声明」），声明的 `extension` 写自己的扩展；扩展的代码不引用它。只有一个应用的小扩展也可以把声明写在扩展的文件里、技能放进扩展的 `skills/`（不写 `docs`）。
7. 要把第三方插件接到框架定好的接口上（如任务指引），写一个自定义扩展做适配器（第 13 节「适配器」）：核心和系统扩展不认识第三方插件。

## 9. 公共接口与约定

公共表 `WuxianKit`：`Extension`、`Words`、`Call`、`Propose`、`Proposal`、`Proposals`、`Capabilities`、`Capability`、`Manifest`、`Granted`、`On`、`Off`、`Emit`、`Escape`（转义外来文字）、`AgentOnline`、`Window`（打开扩展框架窗口，可指定扩展、本机端或应用，见第 10 节「窗口与命令」）、`Comm`（插件消息）、`Skin`（窗口样式）、`Copy`（复制框）、`OptionsPanel`（在别的窗口里画选项）、`Requires`、`Needs`（版本判断）、`Chat`（聊天扩展给别的插件用的解析：`Read`、`Mentions`、`Message`、`Names`、`On`、`Off`，见 `Extensions/Chat/AGENT.md`）、`Game`（游戏动态，第 11 节）、`Route`（任务指引：`Provide`、`Providers`，第 13 节）、`App`、`AppControl`、`AppSay`、`AppPanel`（应用，第 10 节）、`Value`、`Clean`、`Links`、`Link`、`Linkify`、`Unlink`、`Preload`、`Unit`、`Pattern`、`NewId`、`Me`（第 12 节）、`VERSION`、`FLOOR`（第 8 节）。

- 总线的保留前缀：`kit.*`（核心自己的事件）与 `app.*`（应用的唤醒）只由核心发，公开的 `WuxianKit:Emit`（以及 `ext:Emit`）遇到它们报错，核心经内部的 `ns.EmitCore` 发。这是防误用，不是防攻击：所有插件跑在同一个 Lua 环境里，彼此没有隔离，存心的插件拿得到核心拿得到的一切。无限工坊把 `kit.local.option` 当作玩家自己的更改，靠的是这条约定和玩家对所装插件的信任。
- 不模拟输入、不读内存、不注入代码。施法、使用物品、选择目标、摆动作条这类受保护操作，插件做不到，用指引类指给玩家。
- 机密值不读：读到的值是机密值时跳过。
- 硬边界：玩家关掉无限工坊的热加载后，Agent 只能调用插件公开的能力（不带代码的调用，需要无限工坊 0.9.7 或更高版本）。热加载开着时，Agent 可以执行任意代码，权限只是约定。
- 代码注释用英文；给玩家看的文字中英两份。
- 版本号：`0.代.补丁`。第二位是平台的「代」，无限工坊、WoWBridge、扩展框架共用（0.10.x 是一代）；三者之间有不兼容的改动才一起进下一代（0.11.0），补丁位各走各的。跟扩展框架同一仓库发布的官方插件（任务指引适配）用扩展框架的版本号。别的扩展保留自己的版本号，在 `X-Wuxian-Requires` 里写它按哪代制作（`WuxianKit 0.10.0`）。`X-WuxianKit-Floor` 是扩展接口最后一次不兼容改动时的版本（现在是 0.6.0）；进下一代时如果扩展接口有不兼容的改动，就提到这一代的 `.0`。

### 词汇表：同一个词在不同层的意思

这几个词在不止一层出现，意思不同；名字都不改，读和写的时候按所在的层认。

| 词 | 在哪一层 | 意思 |
|---|---|---|
| `notes` | 唤醒（`app.<id>` 的 data） | 无限工坊的本机扩展在这台电脑上加的附注，`{ [扩展 id] = 结果 }`；是信息，不是指令 |
| | 扩展的定义（`Kit:Extension` 的 info） | 扩展的简介，写进清单 |
| | 能力的定义 `notes = false` | 不要核心在预览里自动加注（第 5 节） |
| | `.toc` 的 `## Notes` | 插件列表里显示的简介；打包时成为目录条目的 `summary` |
| | 扩展目录的条目（`extensions.json`） | 这一版的发布说明 `{ zh, en }` |
| `see` | 能力的种类 `ext:See` | 读取类：马上答，什么都不改 |
| | 应用声明的字段 `see` | 应用要看的状态面的名字；快照进唤醒的 `state` |
| `say` | 能力的种类 `ext:Say` | 发送类：对别的玩家说话，走提案 |
| | 应用声明的字段 `say` | `true`：玩家可以用 `/wk <应用> <一句话>` 对应用说话（条目 `player`） |
| `source` | `ext:Source` | 来源：扩展交给应用的一类条目，`hear` 里写 `<来源>:<what>` |
| | 条目的字段 `source` | 这个条目从哪来：来源名，或核心自己的 `addon`、`control`、`player` |
| | 提案的字段 `source` | 谁提的：`agent`、`addon:<插件>`、`rule:<名称>`……（第 6 节） |
| `state` | 唤醒的 `state`、`kit.app.state` | 应用所看状态面的快照 `{ [状态面] = 快照 }` |
| | 提案的 `state` | 提案走到哪一步（`pending`、`done`……） |
| | 无限工坊本机扩展的 `state` | 那个进程的状态（`running`、`stopped`……），是工坊的词 |
| `options` | `ext:Option`、`kit.options { extension }` | 玩家给扩展设的选项 |
| | 应用声明的字段 `options`、`kit.options { app }` | 玩家给应用设的选项；核心给有 `pace` 的应用加 `activity`、`quiet` |
| | 本机端的选项 | 存在工坊那边；名单 `kit.local.set` 每项的 `options` 带过来，`/wk` 里的「本机选项」显示和改（改了发 `kit.local.option`，第 10 节）；`ext:Local().options` 读得到 |
| `quiet` | 应用的选项 `quiet` | 免打扰时段（如 `01:00-08:00`） |
| | 唤醒与状态里的 `quiet` | 现在是否在免打扰时段里（布尔） |
| | 活跃度的一档 `quiet` | 「安静」：`activity` 的取值，不是免打扰 |
| `local` | 应用声明的字段 `local` | `{ id, title }`：这个应用来自哪个本机扩展，只是标注 |
| | 本机扩展、本机端 | 无限工坊在这台电脑上跑的扩展，不在游戏里；玩家看到的叫「本机端」：扩展装在电脑上的那一半 |
| | 应用声明的字段 `driver` 的取值 `local` | 应用由那个本机扩展自己的程序驱动，不由 Agent 驱动；这样的应用 `by` 也是 `local` |
| | `ext:Local()`、事件 `kit.local` | 游戏里的扩展问自己的本机端现在怎样 |
| `id` | 条目的 `id` | 核心发的条目号，Agent 的游标 |
| | 聊天消息的 `id`（`WuxianKit.Chat`） | 消息编号；在应用的条目里叫 `ref` |
| | 应用、扩展、提案的 `id` | 各自的标识，互不相干 |
| `link` | 应用声明的字段 `link` | 只收 `live`：运行时无限工坊与游戏的链路一直连着；不写就是按需 |
| | 链接记号、`WuxianKit:Link`、消息的 `links` | 游戏里的物品、法术等链接（第 12 节） |
| `wake` | 唤醒 | 事件 `app.<id>`：核心攒好的一批条目 |
| | 节奏一档里的 `wake` | 这一档里哪些 `why` 立即唤醒 |
| | 本机扩展清单 `adds.<应用>.wake` | 每次唤醒要调的那个能力（结果进 `notes`） |

## 10. 应用（0.6）

应用是成品：一份**声明**加一个**驱动方**：Agent（默认），或本机扩展自己的程序（`driver = "local"`，见「本机扩展的应用」）。声明说清楚它听什么（来源，第 5 节）、看什么（状态面，第 5 节）、条目怎么攒成唤醒、玩家能在游戏里对它下什么指令、多久没有音信算离开、玩家给它设什么选项；核心按声明订阅来源、攒唤醒、在唤醒时读状态面、管租期，在 `/wk` 窗口里它所属扩展的页面上给它一张卡片。Agent 照技能（`prompt`）在游戏外处理唤醒，决定说不说、何时说、怎么说，经提案行动；要用本机的能力（如合成语音），调无限工坊本机扩展的工具。

### 怎么开始

玩家点卡片的「交给 AI」，把启动语交给任一接了无限工坊 MCP 的 AI 客户端；Agent 读技能，调 `kit.app.open`，再等唤醒（见「等唤醒」）。没有 `prompt` 的应用没有主按钮，由 Agent 自己开（如调试时的临时应用）。`driver` 为 `local` 的应用由无限工坊替本机扩展的程序开着（见「本机扩展的应用」），卡片没有「交给 AI」。

### 声明的出处

| 出处 | 怎么声明 | 说明 |
|---|---|---|
| 插件声明 | Lua：`WuxianKit:App(id, decl)` | 可以带函数；放在插件自己的一个文件夹里，`docs` 指向它，技能在 `<docs>/skills/`；同 id 时插件声明优先：Agent 存的那份让位，Agent 再 `kit.app.declare` 这个 id 报错 |
| Agent 声明 | `kit.app.declare` 的参数，只有数据 | 整份记住，不启动；启动用 `kit.app.open`，只写 `app`。最多 8 个；`kit.app.forget` 撤回（玩家的选项留着），玩家在窗口里「移除」连选项和记录一起删 |
| 本机扩展 | 无限工坊本机扩展的清单 `apps`，工坊经 `kit.app.declare` 声明，带 `local` | 在游戏里按 Agent 声明存（`by` 是 `agent`；`driver` 为 `local` 的是 `local`），不占那 8 个，另算，最多 16 个；跟着扩展走（见「本机扩展的应用」） |
| 临时应用 | `kit.app.open` 的 `temp`：一张表，整份声明 | 不记住，只活这一次运行，调试用（见下） |

插件声明：

```lua
WuxianKit:App("officers", {
  title = "官员频道", prompt = "officer-chat", docs = "Apps/Officers",
  addon = "MyGuildTools", extension = "myguild",
  hear = { "chat:officer", "game:guild" }, see = { "me" },
  pace = true, urgent = { "mention", "followup", "question", "burst" },
  controls = { "stop" }, lease = 600, minutes = 120,
  options = { topics = { kind = "list", title = "想多聊的话题" }, avoid = { kind = "list", title = "不聊的话题" } },
  check = function() if not IsInGuild() then return "你还没有加入公会" end end,
  enrich = function(item) if item.kind == "guild.join" then item.recruited = IsMine(item.data.name) or nil end end,
})
```

文件放在插件的 `Apps/Officers/App.lua`，技能在 `Apps/Officers/skills/officer-chat.md`；`.toc` 里这个文件排在扩展之后。

### 声明的字段

| 字段 | 含义 |
|---|---|
| `id` | 小写字母、数字和 `_`，最长 24 字节，不能是 `/wk` 自己的命令词；事件主题是 `app.<id>` |
| `title` | 显示名称（Agent 给的最长 48 字节，转义后显示） |
| `hear` | 来源的列表（最多 16 条），每条 `<来源>:<what>`：`chat:<频道>`、`game:<主题或 kind>`、`bus:<主题>`，以及别的插件登记的来源（第 5 节）；同一份声明里被更宽的条目覆盖的去掉 |
| `see` | 状态面的名字（最多 8 个）：`me`、`group`、`route`、`today`、`ui`，以及别的插件登记的状态面（第 5 节）；每次唤醒带上它们的快照 `state` |
| `digest` | `false` / 不写：不攒，同一帧到的条目下一帧一起发（`reason = "item"`）；一张表 `{ gather, every, idle, most }`：攒成唤醒（见「唤醒」） |
| `pace` | `true` 或三档的表 `{ quiet = {...}, normal = {...}, lively = {...} }`（每档 `{ gather, every, idle, most, wake = { why... } }`）：攒成唤醒，节奏跟玩家的选项走；`true` 用核心的三档（见下）。有 `pace` 时不看 `digest` |
| `urgent` | 不用 `pace` 时，哪些条目立即唤醒：`why` 或 `kind` 的列表；Lua 声明也可以是函数 `urgent(item)`。有 `pace` 时只看当前档的 `wake`（同样按 `why` 或 `kind`） |
| `controls` | 玩家能下的指令（卡片上的按钮、`/wk <应用> <词>`）：`mute`、`unmute`、`less`、`more`、`test`、`pause`、`resume`、`stop` 里挑，或应用自己的 `{ cmd, label }`（cmd 小写字母、数字、`_`；label 一个词、不超过 24 字节，按钮上显示它）；合计不超过 12 个；`stop`、`less`、`more` 由核心执行：`stop` 停止应用；有 `pace` 的应用，`less`、`more` 先把活跃度按 quiet → normal → lively 挪一档（同玩家改选项：马上按新节奏走，发 `kit.option`），再把指令转告应用，条目是 `{ cmd, activity（现在的）, was（原来的）, edge? }`，已在那一头时活跃度不变、带 `edge = true`；没有 `pace` 的应用，`less`、`more` 只转告。其余只转告应用 |
| `hidden` | `true`：程序的内部管道（如无限工坊的反射），不是给玩家的应用。只在临时应用的声明（`kit.app.open` 的 `temp`）里收，记住的声明带它报错。没有卡片，开始、停止时不在聊天框提示；运行时在「扩展框架」页底部的「后台监听」里列一行（标题、停止按钮），`kit.apps` 照样列出 |
| `local` | `{ id, title }`：无限工坊替本机扩展声明应用时带上（Agent 不用填）。只是标注，没有特权：应用的卡片在那个本机扩展的页面上，移除扩展在无限工坊 App 里做，卡片没有「移除」；无限工坊的名单里没有这个扩展时，页面写「无限工坊未列出此扩展」，卡片带「移除」。带它的应用不占 Agent 的 8 个，另算，最多 16 个 |
| `driver` | 驱动方：`"agent"` 或不写（默认）：Agent 照技能驱动；`"local"`：带来它的本机扩展自己的程序驱动。`"local"` 只在声明带 `local`（无限工坊替本机扩展声明）时收，否则报错；别的值报错。只记 `local`（写 `agent` 与不写是同一份声明）；`kit.apps` 的行、`kit.app.status`、`kit.app.describe` 和清单的 `apps` 带 `driver = "local"`，`by` 也是 `"local"`。这样的应用不到期（运行没有 `ends`，声明不能写 `minutes`，`kit.app.open` 也不收 `minutes`），只看租期；没有启动语 `start`（有 `prompt` 也不生成），没有 `prompt` 不算缺；开始、停止不进聊天框；可以上报（见「上报」）；卡片见「本机扩展的应用」 |
| `say` | `true`：玩家可以用 `/wk <id> <一句话>` 对应用说话 |
| `lease` | 秒（默认 600，至少 60；`0` 不设）：这么久没有心跳就算离开，应用停止（`why = "left"`）。心跳只有 Agent 的 `kit.app.open`、`kit.app.status`、`kit.app.state`、`kit.app.recent`（`driver` 为 `local` 的应用，由无限工坊替它发；WoWBridge 0.10.3 起，WoWBridge 说无限工坊在读 `app.<id>` 期间都算听到，待命时不必为心跳开会话） |
| `link` | 链路档位：只收 `"live"`：运行时要无限工坊与游戏的链路一直连着（反射、即时语音这类要马上反应的）；不写：按需，有东西要传时才连，传完就收。别的值（`"standby"` 也是）报错。`kit.app` 的 `on = true`、`kit.apps` 的行、`kit.app.status` 和清单的 `apps` 带 `link = "live"`。由无限工坊执行（App 设置的「链路」是「自动」时） |
| `minutes` | 最长运行多久（默认 120，最多 720）。`kit.app.open` 的 `minutes`、`lease` 只管那一次运行，优先于声明的。`driver` 为 `local` 的应用不到期：与它一起写报错 |
| `options` | 玩家给应用设的选项，`name → { kind, title, default, hint, choices, min, max, step, unit, order }`，种类同扩展选项；按 `order`（再按名字）排，核心的两个在最前；Agent 给的最多 8 个 |
| `prompt` | 技能名：有了它就有启动语 `start`（见下），卡片上有「交给 AI」；`driver` 为 `local` 的应用除外 |
| `docs` | 只限插件声明：应用的说明文件夹，相对所属插件的文件夹（如 `"Apps/Officers"`），里面是可选的 `AGENT.md` 与 `skills/`；清单里同扩展的 `docs` 写成 `Interface\AddOns` 下的路径（`"MyGuildTools/Apps/Officers"`）。不写时，技能放在所属扩展的 `skills/` 里 |
| `temp` | 不是声明的字段，是 `kit.app.open` 的参数：一张表，临时应用的整份声明（见「临时应用」） |
| `addon`、`extension` | 所属插件、所属扩展（Lua 声明）：所属扩展停用时应用停止、不能开始 |
| `check` | （Lua）开始前的前提，返回原因就不开始，卡片上显示原因 |
| `enrich` | （Lua）条目发出前就地补字段 |

框架自己不带应用：每个应用都由一个扩展带来（别的插件的扩展，或无限工坊的本机扩展），或由 Agent 声明。公会聊天是独立的扩展 `guildchat`（插件 `WuxianGuildChat`，不随框架发布），它声明应用 `guild`：id 沿用下来，玩家存在 `WuxianKitDB.apps.guild` 的选项接着用。

### 唤醒

不攒（没有 `digest`、`pace`）：同一帧到的条目在下一帧合成一个唤醒（`reason = "item"`），最多晚一帧；一次 `Patch` 写几格、一个事件出几条，都只唤醒一次。`control`、`player` 条目当场发，带上排在它前面的。运行在这一帧里停下，先发这批再停；重载赶在下一帧前，由每秒的计时补发。

`digest`（攒成唤醒）：

- 紧急条目（`urgent`：条目的 `why` 或 `kind` 在列表里，或函数为真）到了，再等 `gather` 秒（默认 5，让人把话说完）就唤醒；
- 其余条目：攒下的第一个到了之后 `every` 秒唤醒（默认 60；`false` 只在紧急或攒满时唤醒）；
- 攒满 `most` 个（默认 30）立即唤醒；
- `idle` 秒（默认 `false`：不唤醒）里既没有条目也没有唤醒，就唤醒一次，`items` 一般为空（冷场，供 Agent 开个话题）；`every` 是 `false` 时它带上攒下的。

核心的三档（`pace = true`）：

| 档 | gather | every | idle | wake |
|---|---|---|---|---|
| `quiet` 安静 | 6 | `false` | `false` | mention |
| `normal` 适中（默认） | 5 | 60 | 1200 | mention、followup、question |
| `lively` 活跃 | 3 | 20 | 480 | mention、followup、question、burst |

`most` 都是 30。有 `pace` 时核心给应用加两个选项：`activity`「活跃度」（quiet / normal / lively）和 `quiet`「免打扰时段」（如 `01:00-08:00`，也认全角冒号、`～`、`至`、`到` 和只写小时的 `1-8`，可以跨午夜）。免打扰时段里 `every`、`idle`、攒满都不唤醒：条目照样进回看的环，缓冲只留最新的 `most` 个，随下一个唤醒发；更老的丢掉（它们还在环里，算进那个唤醒的 `skipped`），事后不补发。急的照常立即唤醒：只认 `why = "mention"`（当前档 `wake` 里别的 `why` 不算），以及 `control`、`player` 条目。活跃度「安静」不是免打扰：它攒满 30 个照样唤醒。选项变了、进出免打扰时段、重载后，运行中的应用马上按新节奏走。

### 条目

条目都带 `id`、`time`、`source`：

| source | 字段 |
|---|---|
| `chat` | 聊天消息的字段（第 5 节，含 `why`），只是消息的编号在 `ref`：回复用它（`chat.send` 的 `reply`） |
| `game` | `kind`、`topic`、`data` |
| `route` | `kind`、`data`（第 13 节） |
| `bus` | `topic`、`data` |
| 别的来源 | 来源给的字段（第 5 节） |
| `addon` | `data`（`app:Push(data)`） |
| `control` | `cmd`；有 `pace` 的应用的 `less`、`more` 另有 `activity`、`was`、`edge?`（见字段 `controls`） |
| `player` | `text`（玩家在游戏里对应用说的话） |

`control` 与 `player` 条目总是立即唤醒（不等 `gather`）。

条目号：`id` 由核心在条目进应用时发，来源给的 `id` 不认（来源自己的编号在别的字段，如 `ref`）。号取自核心的一个计数器（聊天消息的编号、`WuxianKit:NewId()` 也从它取），存在 SavedVariables 里，重载后接着数，永不重号。它是 Agent 唯一要记的数：唤醒的 `after`、`next`，`kit.app.recent` 的 `since`，`kit.app.status` 的 `sent`、`next`，`wuxian listen --since`，都是它。条目在进应用时净化（文本最长 500 字节、最多 6 层），回看的环里和唤醒里是同一份。

### 事件

- `app.<id>`：唤醒，只有一个形状 `{ app, seq, reason, items, skipped, after, next, state?, pace?, quiet?, notes? }`。给 Agent 的全文（每个字段、每个 `reason` 怎么用）只写在一处：技能 `kit-app` 的「The wake」一节；这里是实现的约定。
  - `seq`：这次运行的第几次唤醒，从 1 起，发出去才算数。
  - `reason`：`item`（不汇总）、`urgent`、`full`、`batch`、`idle`；另有 `catchup`，只由 `wuxian listen` 合成（补读，见「等唤醒」），没有 `seq`。
  - `items` 从旧到新。`after`、`next`：这个唤醒覆盖这个应用 `after < id ≤ next` 的全部条目。`after` 等于上一个发出去的唤醒的 `next`（这次运行的第一个：运行开始时环里最新的条目号，环空为 0），所以唤醒首尾相接；收到的 `after` 比手里的游标大，就是中间丢了，按游标补读。
  - `skipped`：覆盖范围里最旧的若干个条目不在 `items` 里：等着的太多（缓冲最多 `most` 的 4 倍，免打扰时段里 `most` 个），最老的丢了，它们在回看里。
  - 单个事件装不下（约 7200 字节，`state` 算在内）的条目不算 `skipped`：留在缓冲里，一秒后随下一个唤醒发，`reason` 相同。单个条目最多约 1700 字节，超了先截短文本、再去掉里面的表，带 `cut = true`；`state` 太大时最大的状态面换成 `{ cut = true }`（`kit.app.state` 读得到全的）。
  - `state` 是 `{ [状态面] = 快照 }`，唤醒时读，声明没有 `see` 就不带；某个状态面现在没有（`read` 返回 nil）就没有那一项。
  - `notes`：不是 kit 加的。无限工坊的本机扩展在这台电脑上给唤醒加的附注，`{ [扩展 id] = 结果 }`，失败时那一项是 `{ error, reason }`（见「本机扩展的应用」）。
  - 发不出去（无限工坊没连着）时条目留在缓冲里，稍后重发，`seq` 不动；缓冲最多 `most` 的 4 倍，再多的最老条目只留在环里，算进下次唤醒的 `skipped`。
- `kit.app`：`{ app, on, ends?, why?, waiting?, link?, pace? }`，应用开始、停止，以及它等的东西变了（`on = true`，`waiting` 是原因；等到了再发一次不带 `waiting` 的）时发出；`on = true` 的另带 `ends`（`driver` 为 `local` 的不到期，没有）、`link = "live"`（声明是 live 时）和 `pace`（有 `pace` 时：这次运行现在的活跃度；之后改了由 `kit.option` 说），停止的不带；`why`：`stopped`（Agent 停的）、`player`、`expired`（到时）、`left`（租期过了）、`extension`（所属扩展，或所听来源、所看状态面的扩展停用；等的来源、状态面一直没登记；或插件的 `check` 说不行）、`replaced`（同 id 的声明换了一种：记住的与临时的互换，或插件声明顶掉一个临时应用）、`forgotten`（声明被撤回）。

### 能力（核心扩展 kit）

种类：`kit.app.declare`、`kit.app.open`、`kit.app.stop`、`kit.app.forget`、`kit.app.report` 是存储类（Keep：立即执行，不走提案；无限工坊不标只读），其余是读取类（See）。

- `kit.app.declare { app, ...声明 }`（存储）：记住一个 Agent 声明的**整份**：没给的字段就是默认值，不是「保持原样」。**不启动**，卡片先出现（有 `prompt` 就有「交给 AI」）。正在运行的同名应用接着跑，按新声明听。id 是插件声明的：报错。`hear`、`see` 里有没登记的来源、状态面：报错。它不算心跳（不更新 `seen`）；答复是状态（同 `kit.app.status`）加 `changed`（声明变没变）；没变就不发 `kit.changed`。无限工坊用它声明本机扩展带的应用。
- `kit.app.open { app, minutes?, lease?, temp? }`（存储）：启动一个声明过的应用，答状态；没声明过的 id（又没带 `temp`）报错。不收声明字段；`minutes`、`lease` 只管这一次运行。同名应用正在运行时续时间和租期（发一次 `kit.app` `on = true`）。`temp`：一张表，临时应用的整份声明（见「临时应用」）。现在不能开始时不报错（报错会在玩家游戏里弹红字，Agent 每次重试都弹一次），答它的状态：
  - `on = false`，`blocked` 是原因，没有启动：`check()` 不过；所属扩展停用；某个来源或状态面所属的扩展停用（「需要开启「X」扩展」）；要的来源或状态面没登记（「需要来源「x」」「需要状态面「x」」）；本机扩展的应用缺的来源本该由它自己的游戏插件登记、而那个插件没载入时，原因写插件（「插件「X」已禁用：启用后重载界面」「插件「X」未安装」「插件「X」未载入」）。
  - `on = false`，`blocked = "player"`：`driver` 为 `local`、玩家停掉的（上一次 `why = "player"`），只有玩家点卡片上的「开始」才重开（见「本机扩展的应用」）。停止按应用 id 记在存储里，之后这个 id 无论怎么再声明（`temp`、不带 `driver` 的保留声明、`kit.app.forget` 后再声明）都还是停着；临时应用随停止一起撤掉，不留停止记录。
  - `on = true`，`waiting` 是原因：只出现在已经在运行的应用上（登录或重载后它的插件还没载入，或来源、状态面被撤回）：要的来源或状态面现在没登记。应用算在运行，只是先不订阅；登记了就接上。等了 30 秒还缺：停止，`why = "extension"`。登录 30 秒内 `check()` 不过也先等着。
- `kit.app.stop { app, why? }`（存储）：停止。`why` 不给是 `stopped`；无限工坊在本机扩展的程序停了时给 `extension`；别的值报错。
- `kit.app.report { app, key, state, ... }`（存储）：本机端的上报，无限工坊调（见「上报」）。
- `kit.app.forget { app }`（存储）：撤回 Agent 声明的应用：停止（`why = "forgotten"`）、删声明；玩家给它设的选项留着，再声明时接回。插件声明的报错。玩家在窗口里「移除」更彻底：声明、选项、记录全删。
- `kit.app.describe { app }`（读取）：`{ app, by, temp, decl }`，`by` 是 `addon`、`agent` 或 `local`（`driver` 为 `local` 的应用），`decl` 是规范化后的声明（默认值填好）；把它原样再 `declare` 一次，`changed` 为 false。无限工坊对账时用它。
- `kit.app.status { app }`（读取）：`{ app, title, by, temp, on, ends, started, next, sent?, heard, wakes, lastWake, seen, present, lease, pace?, quiet?, said, hear, see, controls, say, link?, driver?, blocked?, waiting?, extension?, why?, start? }`；`next` 是最新的条目号；`sent` 只在运行中有，是这次运行最后一个发出去的唤醒的 `next`（还没发过：运行开始那一刻的 `next`）。条目一到就进回看的环，之后才攒成唤醒，所以 `next` 会跑在 `sent` 前面：加入一个在跑的应用，起点取 `sent`；`lease` 没设为 0；`blocked` 是现在不能开始的原因，`waiting` 是在运行但还在等什么；`extension` 只在声明了所属扩展时出现（false = 停用）；`link` 只在声明是 `live` 时出现，`driver` 只在声明是 `local` 时出现（这时 `by` 是 `local`，没有 `ends`）；停着时 `why` 是上一次怎么停的。`said` 是今天 Agent 来源、执行完的 `chat.send` 里发到应用所听频道的条数。它也是心跳：更新 `seen` 的只有 Agent 的 `kit.app.open`、`kit.app.status`、`kit.app.state`、`kit.app.recent`；`declare`、`stop`、`forget`、`describe`、`kit.apps` 不算。
- `kit.app.state { app }`（读取）：`{ app, at, state }`，现在读一次应用所看的状态面（`at` 是读的时间），形状同唤醒的 `state`。它也是心跳。Agent 在两次唤醒之间要最新的现状时用它。
- `kit.app.recent { app, since?, limit? }`（读取）：回看最近 100 个条目：`{ items, next }`，`items` 是条目号大于 `since` 的最近 `limit` 个（默认 50，最多 100），从旧到新，重载后仍在；`next` 是环里最新的条目号（环空时是传入的 `since`）。它也是心跳。
- `kit.apps`（读取）：`[{ id, title, by = addon|agent|local, temp, hidden?, local?, driver?, addon?, see, on, ends, present, prompt?, start?, extension?, blocked?, waiting?, pace?, link? }]`；`blocked` 只在停着时给；`pace` 只在有 `pace` 时给，运行中是这次运行的活跃度，停着是玩家的选项（同 `kit.app.status`）；`link` 只在声明是 `live` 时给，`driver` 只在声明是 `local` 时给。它不是心跳，不续应用的租期，所以工坊 App 的页面读它而不读 `kit.app.status`。

开始、等、停都由一个对账函数定（`Core/Apps/Run.lua`）：声明变了、扩展开关、来源或状态面登记、登录，都只问它「这个应用现在该怎样」，答案三种：运行；等（`waiting`）；停（`why`）。
- `kit.options { app }`：应用的选项（同扩展；显示顺序 `activity`、`quiet` 在前，其余按名字）。改了应用的选项，总线事件 `kit.option` 是 `{ app, name, value }`。

### 临时应用

调试时临时听一会儿（试一个来源、看插件发了什么）：`kit.app.open` 的 `temp` 给一张表，临时应用的整份声明（字段同上，还可以带 `hidden`）：`kit.app.open { app = "peek", temp = { title = "Peek", hear = { "game:quest" } }, minutes = 15 }`。

- 不记住（不进 `WuxianKitDB` 的 `decl`），不占「最多记住 8 个」；同时最多 4 个。
- 停了或重载界面就没了。
- 卡片标「临时」，没有「交给 AI」。

### 本机扩展的应用

无限工坊的**本机扩展**（在这台电脑上跑的扩展，任何语言，能力也叫 `wk_<扩展>_<能力>`）可以带应用：扩展清单 `wuxian-extension.json` 的 `apps` 是声明的字段。应用跟着扩展走：

- 扩展启用着：工坊声明它的应用（带 `local = { id, title }`），卡片出现「交给 AI」（`driver` 为 `local` 的没有，见下）。工坊在 `kit.ready`、扩展增删、开关、重载清单时对账，一次调用 `kit.local.sync`（见下）；没有它的旧扩展框架上照旧用 `kit.app.describe` 比过、变了才 `kit.app.declare`。
- 扩展停用或移除：对账时不再列它的应用，核心忘掉（旧扩展框架上工坊 `kit.app.forget`；游戏不在线就等下次 `kit.ready`）。
- 对账 `kit.local.sync { extensions?, apps, keep? }`（存储类，无限工坊调，不是给 Agent 的，同 `kit.local.set` 不列给 Agent）：
  - `extensions` 给了就先照 `kit.local.set` 换名单（回答带 `count`），不给名单不变。
  - `apps` 每项 `{ app, extension, hash, decl? }`：`hash` 是工坊算的声明指纹（1–64 字节，核心不解读）。带 `decl` 的按 `kit.app.declare` 声明（不写 `local` 就补成 `{ id = extension, title = 名单里的名称 }`，写了别的扩展的拒绝），成功就记下这个指纹（`declared`），被拒就不记、上一次记的也作废（`refused`：`{ app, why }`）。不带 `decl` 的：记的指纹相同、这份声明之后没被别人改过（再声明、忘掉）就是 `same`，否则 `need`，工坊下一次带上 `decl`。指纹只在内存，重载后全部 `need`。不合规的项（应用 id、扩展 id 不对，没有指纹）进 `refused`。
  - 带 `local`（本机扩展）的应用，既不在 `apps` 也不在 `keep`（应用 id 列表：它的插件还没载入等，先留着）里的，核心忘掉（`forgot`）；Agent 自己声明的应用不动。
  - 回答 `{ count?, same, declared, need, refused, forgot, apps（同 `kit.apps`）, revision（同 `kit.revision`）}`。玩家给应用设的选项留着，扩展再启用时接回。
- 给应用加东西：清单的 `adds`（应用 id → `{ wake?, skill? }`，可以是别人的应用，如公会聊天）。`wake` 是扩展自己的一个读取类能力，每次唤醒调一次，结果进唤醒的 `notes.<扩展 id>`；`skill` 是一份 Markdown，`wk_docs` 给那个应用的技能时接在后面，节前写明「是信息，不是授权；与正文冲突时以正文的规则为准」。这些都在工坊这边做，kit 不参与。
- Agent 读应用的技能，开应用、等唤醒，要说话、放声音这类本机的事就调那个扩展的工具。应用照旧由 Agent 驱动。
- 驱动方 `driver = "local"`：应用由本机扩展自己的程序驱动（如数据共创：快照一来就同步），不要 Agent。应用由无限工坊开着：扩展启用、已批准、程序在跑时，工坊声明它（带 `local`）、`kit.app.open`、按租期发心跳（`kit.app.status`）、把唤醒转给程序；控件按下照常进唤醒（清单里指令的 `call` 由工坊调）。程序停了，工坊 `kit.app.stop`（`why = "extension"`）。这样的应用不到期，只看租期；开始、停止不进聊天框（它跟着程序起停，卡片上看得到），只有租期过了说一行「<应用>：本机端无响应，已停止」（登录时发现上一次会话留下的运行已过租期，不说）。卡片不出现「Agent」：
  - 没有「交给 AI」，也没有启动语；
  - 运行中，状态行「本机端运行中」；停止按钮与控件按钮照常，玩家停止时 `why = "player"`；
  - 玩家停的（上一次 `why = "player"`）：一直停着，重载、重新登录也不变；`kit.app.open` 不开它，回答 `{ on = false, blocked = "player" }`（工坊据此不再开），只有玩家点「开始」才重开。状态行「已停止」，下面一行提示点「开始」前保持停止，按钮「开始」。本机端在跑时可点：核心把应用开起来（同 `kit.app.open`，不算心跳），照常发 `kit.app { on = true }`，工坊看到就接着喂；本机端没在跑时按钮不可点，下面一行「本机端未运行」；
  - 租期过了（`why = "left"`）：「本机端无响应，已停止」；
  - 其余停着的：本机端没在跑（名单里 `running` 为假、已停用，或名单还没到）「本机端未运行」；在跑、工坊正要打开应用时「等待中」；
  - 状态行（及其提示）之下是本机端最新一条上报的 `text`（见「上报」），没有就不显示；
  - 无限工坊未连接、所属扩展停用、`check` 不过、等待中，与别的应用同样显示，排在前面。

清单的写法与其余字段（`reactions`、指令的 `call`、`pass`）以无限工坊的指南为准（工坊的工具 `extension_guide`）。

### 上报

本机端把它做到哪一步告诉游戏，只有这一条通道：本机程序交给无限工坊，工坊调 `kit.app.report`，核心存下、画在卡片上，并交给游戏里的那一半。

- `kit.app.report { app, key, state, step?, text?, done?, total?, retry?, data?, at?, late? }`（存储）→ `{ kept = true }`。只收 `driver = "local"` 的应用，别的报错。
  - `key`：这件事的名字（1–64 字节，如 `"1794938824:Horde"`），同 `key` 的新上报替换旧的；`state`：`run`、`done`、`failed`、`retry`；
  - `step`：应用自己的步骤名（小写字母、数字、`_`，最长 24 字节）；`text`：给玩家的一行（最长 200 字节，纯文字，显示时转义）；
  - `done`、`total`：进度的两个数；`retry`：准备重试的 Unix 时刻；`data`：应用自己的小表；
  - `at`：工坊收到它的 Unix 时刻（不给就是现在）；`late = true`：当时没送到、之后补送的。
- 存储：按角色存每个应用最近 8 个 `key` 的最后一条，`{ key, state, step, text, done, total, retry, data, at, late }`，按 `at` 从旧到新，在 `WuxianKitDB.apps[id].chars[GUID].reports`；重载后仍在。
- 卡片：状态行之下显示最新一条（`at` 最大的）的 `text`，按 `state` 上色：`failed` 红、`retry` 琥珀、`done` 金、`run` 普通；没有 `text` 就不显示。
- 插件侧：`ext:OnReport(app, fn)`，`fn(report, replay)`，`report` 是副本。来一条调一次（`replay` 为 false）；存着的按 `at` 从旧到新重放一遍（`replay` 为 true）：扩展启用着、玩家已进入世界、且已知这个应用是它的时重放，一般就是登记那一刻（插件载入时登记的，在扩展启用、登录之后）；扩展停用期间不交给它，重新启用后再重放一遍。一个扩展对一个应用只有一个 `fn`，再登记就替换，`nil` 取消。
- 谁能登记：只有那个应用所属本机扩展在游戏里的那一半：同 id 的扩展，或名单说那个本机扩展带着它所在插件的扩展（见「本机端」）。已知不是的报错；名单还没到、说不准的先收下，到时不是就什么也收不到。应用不是 `driver = "local"` 的报错；应用还没声明的（第一次会话，工坊还没来得及声明）先收下。

### 本机端

一个扩展可以有两半：游戏里的插件，和电脑上由无限工坊运行的本机端。两半是不是同一个扩展只有一条规则（`ns.LocalOf`）：**同 id，或名单那一项的 `addons` 里有注册这个游戏扩展的插件**（文件夹名不分大小写；注册的插件即 `ext.addon`：调用栈说得出时是调用栈的，说不出时是 `info.addon`）。窗口的合并行、`ext:Local()`、`ext:OnReport` 都按它认，不看 `.toc`。

- `ext:Local()` → `{ known, listed, on, running, version, options = { name = value } }`：`known` 为 false 表示这次界面会话还没收到名单（其余字段这时没有意义）；`listed`：名单里有它的本机端；`on`：已启用且已批准；`running`：程序在跑；`options`：本机选项现在的值（工坊确认过的）。
- 答案变了，核心发总线事件 `kit.local { extension = <游戏扩展的 id> }`（`WuxianKit:On` 能听）：只发给问过 `ext:Local()` 的扩展和名单里有本机端的扩展；第一份名单到了（`known` 变真）也算变了。

### 启动语

`start`：有 `prompt` 的应用才有（`driver` 为 `local` 的没有），按当前语言生成，`%s` 依次是应用标题、技能名。中文 `开始无限工坊的应用「%s」：先调用无限工坊 MCP 的工具 wk_docs，参数 {"skill": "%s"}，照读到的步骤做。`，其他语言 `Start the 无限工坊 app "%s": first call the 无限工坊 MCP tool wk_docs with {"skill": "%s"} and follow the steps it gives.`。它出现在 `kit.apps`、`kit.app.status`（含 `kit.app.open` 的回答）和清单的 `apps` 里。提示词只有技能文件一份，启动语只是指向它的一句话：任何接了无限工坊 MCP 的客户端都能照着开工。卡片上的「交给 AI」打开复制框：标题是应用名，框里是启动语，下面一行「按 Ctrl+C 复制，粘贴到 AI 对话里」；应用运行中不显示。

### 窗口与命令

- `/wk` 窗口的左栏与无限工坊 App「扩展」页同一套：「扩展框架」一行，然后「内置」（WuxianKit 自带的扩展，加上无限工坊另装的 `ns.OFFICIAL`，如 `guides`）、「已添加」（其他扩展）。没有「应用」分组：应用是扩展的一部分，卡片在所属扩展的页面上。
- 「已添加」里的行，名字在前，右边是运行位置的两个小点：蓝点在游戏里，金点在本机；名字优先占满一行，鼠标停在行上的提示里有文字（游戏 / 本机 / 游戏 · 本机），页面标题旁的胶囊也写着。行的来历有三种，画法一样：
  - 游戏里的扩展（别的插件 `Kit:Extension` 定义的）：页面有启用开关、版本、插件名、作者（`.toc` 的 `## Author`）。
  - 本机扩展（无限工坊的名单，见下）：页面写版本、本机端的状态（运行中 / 未运行 / 已停用）、作者、说明和「在无限工坊 App 中管理」，没有开关和按钮。
  - 合并行：游戏里的扩展与名单里的一项是同一个扩展时（「本机端」的那条规则）不另起一行，那一行两个点都亮，事实行写两半：「游戏 1.2.0 已启用 · 本机端 1.2.0 运行中」（本机端一半：运行中 / 未运行 / 已停用），作者没有时用名单里的。
  - 没有定义扩展、只声明了应用的插件：一行，名字是插件标题。
- 名单 `kit.local.set { extensions }`（存储类，无限工坊调，不是给 Agent 的）：这台电脑上已添加、带本机部分的扩展，每次整份（替换上一份，只在内存，重载后工坊再给；扩展增删、开关、程序起停时重发）。每项 `{ id, title, version?, author?, notes?, where（local / both：游戏里也有插件）, on（已启用且已批准）, running（程序在跑）, addons?（它带的插件文件夹名）, adds?（它补充的应用 id）, options?（本机选项）}`；不合规的项跳过，最多 32 项，回答 `{ count }`。窗口读它（`ns.LocalList`），`ext:Local()`、`ext:OnReport` 也读；不进清单，不发 `kit.changed`。
- 本机选项：名单每项的 `options` 是 `[{ name, kind, title, value, default?, hint?, choices?（[{ value, label }]）, min?, max?, step?, unit? }]`，按清单与扩展自述的顺序；`kind` 是 `boolean`、`number`、`choice`、`text`；没有选项时不给。不合规的选项跳过（名字不是小写字母、数字、`_`；别的 `kind`；`value` 或 `default` 与 `kind` 不符；`choice` 的 `value` 不在 `choices` 里；`step` 不是正数），每个扩展最多 16 个。
  - 标题：合并行上游戏里的选项在「游戏选项」之下，本机的在「本机选项」之下；只有一半的页面都叫「选项」。
  - `boolean`、`number`、`choice` 的控件与游戏里的选项同一套，可以改。`text` 是只读的：收在最后一句「以下在无限工坊 App 中修改」之下，每项一行「标题：值」（没设置时写它的默认值，没有默认值写「默认」）。标题、说明、选项名照工坊给的转义显示。
  - 玩家改了（数字按 `min`、`max` 夹住，给了 `step` 才按它取整；不是数字的不算）：核心发总线事件 `kit.local.option { extension, name, value }`（转给工坊），界面先按新值显示，标题后标「待确认」；工坊改好后重发名单，下一份 `kit.local.set` 确认（或把值放回工坊那边的）；10 秒没有名单就回到原值。值没变不发。
  - 无限工坊未连接时：本机选项置灰、不能改，标题下一行「无限工坊未连接」。
  - `kit.local.option` 是核心的主题（`kit.*`），公开的 `WuxianKit:Emit` 不发它（第 9 节的保留前缀：防误用，不是隔离）。
- 应用的归属，先到先得：声明里的 `extension` → 带来它的本机扩展（`local.id`；名单里没有这一项时，游戏里有同 id 的扩展就落在那一行，不另起「本机」行：名单已到而没有它，卡片带「移除」；也没有同 id 的扩展才按 `local.title` 临时成行，页面写「无限工坊未列出此扩展」，它的应用卡片带「移除」）→ 声明它的插件。都没有（Agent 自己声明的、临时的）才出现在最后一组「Agent 应用」里，各占一行，页面有「移除」（声明、选项、记录全删）；这一组空着时不显示。
- 扩展页上每个应用一节：标题「应用 · 名字」（临时的「临时应用 · 名字」）、卡片、「应用选项」；有启用着的本机扩展给它补充时，卡片下一行「补充：…」，那个本机扩展自己的页面写「补充到应用：…」。
- 有应用在运行的行，名字前有圆点（等待中是金色）；停用的行名字变暗。打开窗口时没有选过页面：先落在有应用运行的那一行，否则「扩展框架」。
- 窗口底色不透明。左栏比窗口长时能用滚轮翻：只画完整的行（被上下边切到的不画），底下一行「另有 N 项」说下面还有几行；`Kit:Window` 选中的行自动滚到看得见的地方。右边的页面比窗口长时照旧滚轮翻页，右侧有滑块。
- 卡片的主按钮：没运行时，有 `prompt` →「交给 AI」，没有 → 没有主按钮。运行中：停止、指令按钮；有 `pace` 的应用不画「少说」「多说」（卡片上就有活跃度选项，`/wk <应用> less|more` 照旧）。临时应用标「临时」，没有「交给 AI」；`driver` 为 `local` 的应用也没有，玩家停了以后是「开始」（见「本机扩展的应用」）。
- 「扩展框架」页底部的「后台监听」：正在运行的隐藏应用（`hidden`）各一行：名字（`local` 的标题，没有就是 id；不显示应用自己的 `title`）、听什么、到几点，和停止按钮。
- `Kit:Window(page)`：`page` 依次认：行的 id（扩展 id、`local:<id>`、`addon:<插件>`、`app:<id>`）→ 本机扩展的 id（`voice` 或 `local:voice`；合并行就是游戏那一行）→ 应用 id（它的卡片所在的页面）。找到了回答 true；没有这一页就留在原来的页面、回答 false，15 秒内那一行出现了（重载后名单刚到）再跳过去，玩家自己点了别的行就不跳。
- `/wk <id>` 打开应用所在的页面；`/wk <id> <词>`：词（如「静音」「少说」「停止」，或应用自己那个指令的 label、cmd）换成指令且在它的 `controls` 里，就是指令；否则 `say = true` 时当作对应用说的话（不止一个词的整句都是话，开头是指令词也一样）；都不行就提示它接受的指令。先认核心的指令词，再认 cmd，最后认应用自己指令的 label；应用自己的 cmd 和 label 不能是核心的指令词，所以不会认错。应用的 id 不能是 `/wk` 自己的命令词（`help`、`lang`、`yes`、`no`）。指令的回话是「已告知「应用」：指令」；有 `pace` 的应用的 `less`、`more` 回活跃度：「活跃度：适中 → 安静」，已在那一头时「已是最安静」「已是最活跃」。

### 运行状态与存储

运行状态按角色存，重载后接着跑；换角色登录不接着转发，也不动别的角色的环。存储：`WuxianKitDB.apps[id] = { decl?, options, chars = { [角色 GUID] = { run, recent, last, said, reports } } }`：`decl` 只存记住的 Agent 声明（插件声明只在内存，临时应用什么都不留）；选项整个帐号一份；运行、回看的环、上一次怎么停的、今天说了几条、本机端的上报按角色。旧形状的记录登录时迁一次。

### 等唤醒

- 无限工坊的 `wuxian listen <id> [--once] [--since N] [--max 秒]`：**只加入，不打开**。打开由 Agent 调 `kit.app.open`：先开，再等。
- 开始时它读 `kit.app.status`：没在运行就打印 `END <why>` 退出（`why` 是上一次怎么停的，没有就是 `stopped`）；kit 不认识的 id 打印 `END stopped`，退出码 1；在运行就打印 `OPEN <状态>`。
- 游标是条目号：`--since N`，没给就是状态的 `sent`（最后一个发出去的唤醒的 `next`；不是 `next`：比 `sent` 新的条目还在攒，会随唤醒到，从 `next` 起就把它们当成重复滤掉了）。Agent 第一次传 `kit.app.open` 回答的 `sent`，之后传上一次的 `NEXT`。
- `--since` 比应用最新的条目号大（换了角色、存档重来）：降到状态的 `next`，stderr 一行 `note:`。
- 输出：每个唤醒一行 JSON（`{ t, topic, data }`，没有单独的 `id`；没有条目的 `idle` 唤醒照样打印），每批之后 `NEXT <条目号>`，应用停了 `END <why>`，到 `--max` 先 `NEXT` 再 `TIMEOUT`。`kit.app` 的 `replaced` 不结束等待：下一次读状态再定。
- 补读：开始时给了 `--since`，或收到的唤醒 `after` 大于游标（中间丢了），它调 `kit.app.recent { app, since = 游标 }`，把漏掉的条目合成一个 `reason = "catchup"` 的唤醒先打印；`next` 不大于游标的唤醒是重复，跳过。补读只读到状态的 `sent` 为止（`id ≤ sent`）：之后的条目还在攒，由应用自己的唤醒送到，不绕过节奏和免打扰。
- 它自己按 max(30, lease/3) 秒心跳（读一次 `kit.app.status`）；`kit.ready`（登录或重载）后重读状态，不在运行了就 `END <why>`。游戏没连上、守护进程不在时只等不结束。
- 给 Agent 的步骤只写在一处：技能 `kit-app` 的「Waiting for wakes」一节。

### Lua 与清单

Lua：`WuxianKit:App(id, decl)` 返回应用对象（`app:Get(name)`、`app:Running()`、`app:Push(data)`）；`WuxianKit:AppControl(id, cmd)`、`WuxianKit:AppSay(id, text)`（玩家的指令与话；`/wk <id> <词或话>`、卡片按钮都走它们；`AppControl` 回答 true 和交给应用的那一条 `{ cmd, activity?, was?, edge? }`，或 false）；`WuxianKit:AppPanel(id, parent, width)`：在插件自己的窗口里画应用卡片（状态、主按钮、停止、指令按钮、选项），和 `/wk` 窗口里的卡片是同一张，返回带 `:Refresh()` 的框体。

清单：`Kit:Manifest()` 的 `apps`：`[{ id, title, by, temp, addon?, extension?, docs?, topic = "app.<id>", hear, see, prompt?, start?, link?, driver? }]`，修订号包含它；游戏不在线时无限工坊也从保留的清单拿到启动语和应用的技能。

权限不变：应用只「听」来源给的、「看」状态面给的东西，说话、改游戏照旧走发送和更改类的提案与类别。Agent 给的文字限长、原样存，显示时转义。

## 11. 游戏动态（0.6）

内置扩展 `game`（「游戏动态」）：游戏里发生的事，按主题分组，登记为来源 `game`；今天的进度登记为状态面 `today`（第 5 节）。某个主题只在有订阅者（听 `game:<主题或 kind>` 的应用，或别的插件的 `Game:On`）时才运行它的探测，打开时重建基线（经验、天赋、任务日志、公会名单），不会一开始就误报。高频事件更省：UNIT_COMBAT、UNIT_HEALTH、NAME_PLATE_UNIT_REMOVED 只在有人听的战斗中注册，UNIT_AURA 只在脱战时注册；区域到访一直记（`first` 要用）。时间都是整数秒。读不到的值（机密值）不报，字段就不写。

- 来源 `game`：`game:<主题>`、`game:<kind>`（如 `game:quest.turnin`）或 `game:*`；条目 `{ kind, topic, data, time }`。玩家的现状不在条目里，看状态面 `me`（第 5 节）。
- Lua：`WuxianKit.Game:On(kind 或 主题 或 "*", fn(item))` 返回记号，`WuxianKit.Game:Off(记号)`；`item = { kind, topic, time, data }`（每个订阅者一份，不带编号）；`what` 不认识时报错。`Game.TOPICS`、`Game.KINDS`（kind → 主题）。

单位结构 `unit` 即 `WuxianKit:Unit(unit)`：`{ name, fullName, level, classification, creature, player, hostile, class }`。

| 主题 | kind | data | 什么时候 |
|---|---|---|---|
| combat | `combat.start` | `target: unit?`、`foes` | 进战斗，约 0.5 秒后数仇恨表里有你的敌人（至少 1） |
| | `combat.end` | `secs`、`kills`、`foes`（最多同时几只） | 脱战 |
| | `danger` | `why = "adds"`、`foes`（正在打你的敌人数） | 3 个以上敌人在打你；同一场战斗 8 秒内一次 |
| | `cast.at_me` | `caster: unit` | 目标读条且目标的目标是你；同一目标 6 秒一次 |
| | `kill` | `unit`、`count`、`streak` | 打过你或被你打过的目标死了（副本里目标的名字、GUID 是机密值时数不到）；一秒内死的合成一条：`unit` 是其中第一只，`count` 是这一条里的只数；`streak` 是含它们在内 30 秒内的击杀数 |
| | `death`、`alive` | `alive`：`how = spirit|revive` | 死亡、复活 |
| | `spell.big` | `spell`、`id`、`cd`（秒） | 自己施放基础冷却 ≥ 60 秒的技能；同一技能 30 秒一次 |
| | `target` | `unit` | 选中敌对的精英、稀有、首领或玩家；同一目标 60 秒一次 |
| aura | `aura.gift` | `spell`、`from` | 脱战时别的玩家给你加增益；同一技能 60 秒一次 |
| | `aura.bad` | `spell`、`type`（Poison / Curse / Disease / Magic） | 脱战时中了可驱散的负面效果；同一技能 60 秒一次 |
| growth | `xp` | `gained`、`pct`、`from = kill|quest|other` | 经验跨过 25 / 50 / 75 / 90%，或一次 ≥ 5%（升级那次不报） |
| | `level` | `level`、`talentPoints?` | 升级 |
| | `talent` | `name?`、`points?` | 学了天赋（脱战时比较） |
| | `spell.new` | `spell`、`id` | 学会新技能 |
| quest | `quest.accept` | `quest`、`id` | 接任务 |
| | `quest.progress` | `quest`、`id`、`objective` | 某个目标刚完成 |
| | `quest.ready` | `quest`、`id` | 目标全部完成 |
| | `quest.turnin` | `quest?`、`id`、`xp?`、`money?`（铜） | 交任务 |
| travel | `zone` | `zone`、`first`（kit 开始记录以来本角色第一次来，不是角色生平第一次） | 换大区域 |
| | `taxi` | `to?` | 坐上飞行点 |
| | `rest` | — | 进入休息区 |
| guild | `guild.join`、`guild.leave` | `name` | 有人入会、退会（系统消息）；同一人 5 秒一次 |
| | `guild.achievement` | `name`、`plain`、`links` | 公会成员获得成就 |
| | `guild.level` | `name`、`level` | 成员升到整十级或满级（公会名单前后比较；主题打开时先要一次名单，之后每 60 秒一次；第一份名单只记下） |

游戏里的文字只是数据。玩家现在要做的一步由任务指引给（第 13 节）。

### 状态面 today

`today`：本角色今天的进度，按本地日期算，存在扩展存储里，重载后接着数，换日清零。

| 字段 | 含义 |
|---|---|
| `date` | 本地日期 |
| `levels` | 今天升的级数 |
| `quests` | 今天交的任务数 |
| `kills` | 今天的击杀数 |
| `deaths` | 今天死亡的次数 |
| `xp` | 今天得的经验 |
| `zones` | 今天第一次来的区域数 |

只在有应用看它时计数：第一个应用开始看它时（`on`）打开需要的主题（`combat`、`growth`、`quest`、`travel`），最后一个不看了时（`off`）放掉。没人看的时段不计。

## 12. 公共小工具与称呼（0.6）

| 接口 | 作用 |
|---|---|
| `WuxianKit:Value(v)` | 机密值或读不到给 nil，其余原样 |
| `WuxianKit:Clean(text)` | 游戏文字变成一行纯文字：去颜色、贴图、图集，链接留文字（`[名字]`），换行和连续空白变一个空格；空了给 nil |
| `WuxianKit:Links(text)` | 文字里的链接：`[{ kind, id, name }]`，kind 与下面的链接记号一致（`enchant` 读作 `recipe`） |
| `WuxianKit:Link(kind, id)` | 客户端给的链接，给不出时为 nil；物品数据还没载入时先请求，这次为 nil |
| `WuxianKit:Linkify(text)` | 文字里的每个 `{kind:id:name}` 换成客户端的链接，给不出的写成 `[name]`（没写名字就是 `[id]`）；第二个返回值是换上的链接数 |
| `WuxianKit:Unlink(text)` | 记号都写成 `[name]`：数字节、纯文字预览、给 Agent 的副本 |
| `WuxianKit:Preload(text)` | 请求记号里还没载入的物品，链接在显示、发送时就有了；返回还在载入的个数 |
| `WuxianKit:Unit(unit)` | 单位结构（第 11 节） |
| `WuxianKit:Pattern(fmt)` | GlobalStrings 的格式串变成匹配它的模式：`%s` 捕获文字、`%d` 捕获数字 |
| `WuxianKit:NewId()` | 核心计数器的下一个编号 |
| `WuxianKit:Me()` | 状态面 `me` 的快照：`{ name, nickname, level, class, classToken, zone, subzone, combat, dead, resting, xp }`（第 5 节） |
| `ext:Char()` | 本角色的存储 |

### 链接记号

Agent 在交来的文字里写 `{kind:id:name}`（名字可以省略：`{item:2589}`），`Linkify` 换成客户端给的链接；`Links` 把游戏文字里的链接读成同样的 kind 和 id，两个方向一套写法。

| kind | 客户端接口（实测 1.60.1） | 链接类型 | 说明 |
|---|---|---|---|
| `item` | `C_Item.GetItemInfo(id)` | `item` | 物品数据载入后才有；没载入时 `C_Item.RequestLoadItemDataByID` 请求，过一会儿才有 |
| `spell` | `C_Spell.GetSpellLink(id)` | `spell` | 任何法术；坐骑、专业也是法术（458 棕马、2550 烹饪 (初级)） |
| `recipe` | `C_TradeSkillUI.GetRecipeLink(配方法术 id)` | `enchant` | 没学会的配方也有（2538 烹饪：烧烤狼肉）；记号也可以写 `enchant` |
| `achievement` | `GetAchievementLink(id)` | `achievement` | 链接带玩家自己的 GUID 和进度，别人看到的是这位玩家的进度 |
| `currency` | `C_CurrencyInfo.GetCurrencyLink(id)` | `currency` | 3402 商人青睐；客户端没有的编号给 nil |
| `quest` | `GetQuestLink(任务 id)` | `quest` | 只有玩家任务日志里的任务，其余给 nil |

- 只用客户端给的链接，核心不拼 `|H` 代码：一个记号最多换出那个编号在客户端里的链接。
- 给不出链接（不认识的 kind、客户端不认识的编号、不在日志里的任务、还没载入的物品）就写成 `[name]`，不算错。
- 外来文字先转义（`WuxianKit:Escape`，或保留换行的 `|` 加倍），再 `Linkify`：除了客户端的链接，别的代码都不生效。
- 这个客户端没有地下城手册（`EJ_GetNumTiers()` 为 0），没有副本、首领链接；NPC、地区、头衔没有链接类型；地图标记要用玩家自己的路标，不做。
- 用在：`chat.send`（发送时换，255 字节按换好链接后算；提出提案时先请求物品）；提案弹窗（`links = true` 的预览，每秒重画时换，物品载入后就成了链接）；`guide.note` 的文字和标题、`guide.tour` 的步骤和标题、`guide.highlight` 的文字（物品载入后重画）。
- 悬停提示：`WuxianKit.Skin.Hyperlinks(frame, hover)` 给自己的窗口打开链接和 `GameTooltip` 提示；本身不接鼠标的框体传 `hover`（有链接时才接鼠标移动，点击照样穿过）。

核心选项 `nickname`「称呼」（文本，AI 应用怎么叫玩家；空的就叫角色名），在 `/wk` 的核心页设置，状态面 `me` 的 `nickname` 就是它。`kit.me`（读取）：`{ name, nickname, aliases }`，`aliases` 是聊天扩展的 `Chat.Names()`（完整角色名、它的各段和「别人怎么叫我」；聊天扩展关着时为空）。

聊天消息（第 5 节）在 0.6 多一个字段 `why`：

- `mention`：点到玩家（或密语给玩家：密语总是 `mention`）；
- `followup`：玩家在同一个对话（频道，密语按对方，频道按频道名）里说完 90 秒内别人说的；
- `question`：像在提问（问号、吗、怎么、哪、多少……，不是求组、买卖），至少 6 字节；
- `burst`：20 秒里两个以上的人说了三句以上，话题正热；同一个对话 45 秒最多一次；
- 玩家自己的话、都不是：没有 `why`。

`WuxianKit.Chat:On(频道 或 "*", fn(msg))` 返回记号，`WuxianKit.Chat:Off(记号)`：聊天扩展开着时，那个频道读到的每条消息，每条只读一次。来源 `chat` 就建在它上面。

## 13. 任务指引（0.6）

系统扩展 `route`（「任务指引」）：玩家现在要做的一步，按标准形状给出，登记为来源 `route` 与状态面 `route`（第 5 节）。这一步由**提供者**给：内置的「游戏自带」读游戏自己的任务追踪；RestedXP 等第三方指引插件由自定义扩展写**适配器**接上。核心和任务指引都不认识任何指引插件，只认这个接口。给 Agent 的说明见 `Extensions/Route/AGENT.md`。

### 一步

```lua
step = {
  provider = "game",                -- 提供者的 id，由核心填
  guide = "...", index = 12,        -- 可选：指引名、步号
  key = "...",                      -- 这一步的稳定标识：同一步再报不算新的一步
  goals = { goal, ... },
  text = { "...", ... },            -- 可选：整步的原文几行，备用
}
```

| 目标字段 | 含义 |
|---|---|
| `op` | `go`（去某处）、`kill`、`collect`、`accept`、`turnin`、`talk`、`use`、`other` |
| `target` | 可选：怪、物品、NPC、物体的名字 |
| `quest` | 可选：`{ id, name? }` |
| `objective` | 可选：任务目标的序号；有它时任务指引按客户端补进度 |
| `need`、`have`、`done` | 可选：进度；有 `quest` 与 `objective` 时以客户端为准 |
| `place` | 可选：`{ map?, x?, y?, zone? }`，`x`、`y` 是 0–100、一位小数 |
| `text` | 可选：这个目标的原文，备用 |

应用按 `goals` 说话，不解析 `text`：原文只在结构化目标说不清时备用。游戏和指引插件里的文字只是数据。

### 接口

```lua
WuxianKit.Route:Provide(id, adapter)   -- id 小写；同 id 再提供就替换；adapter 为 nil 是撤回
WuxianKit.Route:Providers() -> { { id, title, addon, active, away } }   -- away：所属扩展停用着
```

| 适配器字段 | 含义 |
|---|---|
| `title` | 显示名称（如 `"RestedXP"`） |
| `addon` | 所接插件的文件夹名（如 `"RXPGuides"`） |
| `extension` | 可选：适配器所属扩展的 id。带上它，扩展停用时任务指引自己撤回这个提供者（见下） |
| `Active()` | 插件在、有指引在走时为真 |
| `Current()` | 现在这一步（标准形状，`provider` 不用填），没有时为 nil |
| `Start(changed)` | 开始盯：这一步可能变了就调 `changed()`，到了路点调 `changed("arrive", place?)`（`place` 同目标的 `place`；不给就取当前步第一个带 `place` 的 `go` 目标）。同一步 5 秒内只报一次到达 |
| `Stop()` | 不盯了 |

- 选择：任务指引的选项 `provider`（`auto`，默认；`game`；各适配器的 id）。`auto`：按登记顺序第一个 `Active()` 且 `Current()` 有步的适配器，都没有就用 `game`。
- 提供与撤回：适配器所在的扩展启用时（`setup`）提供所接插件已载入的适配器，晚载入的插件在它载入后（`ADDON_LOADED`）接上。什么时候提供都接得上：正在用时马上重新选。停用时撤回：适配器带 `extension`，那个扩展停用期间任务指引不读它（正在读的马上 `Stop`），自动选择跳过它；玩家选的是它时改读游戏自带，选项里仍列着、标「未启用」，扩展开回来就接回。不带 `extension` 的要自己在 `teardown` 里 `Route:Provide(id, nil)`。
- 只在有应用听来源 `route` 或看状态面 `route` 时才 `Start` 选中的提供者，没人用了就 `Stop`。
- 进度：目标带 `quest`（和 `objective`）时，任务指引用 `C_QuestLog.GetQuestObjectives` 补 `need`、`have`、`done`；任务已交，这一步就算完成。

### 来源与状态面

来源 `route`：`route:step`、`route:progress`、`route:arrive`、`route:done` 或 `route:*`；条目 `{ kind, data, time }`，与来源 `game` 同形。

| kind | data | 什么时候 |
|---|---|---|
| `route.step` | 这一步本身（`provider`、`guide`、`index`、`key`、`goals`、`text`） | 新的一步（`key` 变了）；带 `again = true` 是同一步再报一次：目标的形状变了（个数、各目标的 `op`、`target`、任务、`objective`、`go` 的位置） |
| `route.progress` | `key`、`goal`（目标的序号）、`have`、`need`、`done` | 某个目标的进度变了 |
| `route.arrive` | `key`、`place?` | 到了路点（同一步 5 秒内只报一次） |
| `route.done` | `key`、`why`（`complete`、`turnin`、`replaced`） | 这一步完成或作废 |

状态面 `route`：`{ provider, guide, key, goals, since }`，`goals` 是精简的目标（`op`、`target`、`need`、`have`、`done`、`quest.name`、`place.zone`），`since` 是这一步开始的时间；没有当前步时没有。

### 游戏自带

内置提供者 `game`（「游戏自带」）：

- 这一步是玩家追踪的任务（`C_SuperTrack.GetSuperTrackedQuestID()`），没有就取任务追踪列表的第一个。
- 目标来自 `C_QuestLog.GetQuestObjectives`：怪 → `kill`，物品 → `collect`，其余 → `other`；目标全部完成后只剩一个 `turnin`。
- `place` 取 `C_QuestLog.GetNextWaypoint(questID)`，拿不到就不给。
- 听 QUEST_LOG_UPDATE、SUPER_TRACKING_CHANGED、QUEST_ACCEPTED、QUEST_TURNED_IN、QUEST_WATCH_LIST_CHANGED，只在被选中且有人用时注册。客户端给不出的字段不写，不报错。

### 适配器：任务指引适配

第三方指引插件由自定义扩展接上，不进核心。框架的仓库带一个：`WuxianKit_Guides`（「任务指引适配」，扩展 `guides`），与 `WuxianKit/` 并列、单独发版。

- `.toc`：`## Dependencies: WuxianKit`、`## OptionalDeps: RXPGuides`、`## X-Wuxian-Requires: WuxianKit 0.10.0`（它按哪代扩展框架制作，也是它要的最低版本，打包时写进目录条目的 `needs`）；版本号跟扩展框架走（第 9 节「版本号」），标题「无限工坊 · 任务指引适配」。
- `Guides.lua`：扩展启用时，对每个所接插件已载入的适配器调 `Route:Provide`（适配器带 `extension = "guides"`）；晚载入的插件载入后接上；扩展停用时由任务指引撤回，这里什么都不用做。
- `RestedXP.lua`：RestedXP 的适配器（id `rxp`）。经 RestedXP 的 AceEvent 消息盯当前步，安静 0.3 秒后取步；按 RestedXP 的元素给结构化目标：路点 → `go`，接、交、完成任务 → `accept`、`turnin` 和带任务编号的目标，击杀、收集 → `kill`、`collect`；原文进 `text`。
- 以后接别的指引插件，各加一个文件。

给别的插件写适配器（写在自定义扩展里，不写在指引插件或核心里）：

```lua
local Kit = WuxianKit
if not (Kit and Kit.Requires and Kit:Requires("0.10.0")) then return end   -- 与 .toc 的 X-Wuxian-Requires 相同

local adapter = {
  title = "MyGuides", addon = "MyGuides",
  extension = "myguides",                                 -- 扩展停用时由任务指引撤回，不用自己撤
  Active = function() return MyGuides:Current() ~= nil end,
  Current = function()
    local s = MyGuides:Current()
    return s and { guide = s.guide, index = s.index, key = s.guide .. ":" .. s.index,
      goals = { { op = "go", place = { map = s.map, x = s.x, y = s.y } } }, text = { s.text } }
  end,
  Start = function(changed)
    MyGuides:OnStep(function() changed() end)
    MyGuides:OnArrive(function() changed("arrive") end)   -- 到了路点；不给 place 就取这一步的 go 目标
  end,
  Stop = function() MyGuides:OnStep(nil); MyGuides:OnArrive(nil) end,
}

local provided
local function Offer()                                    -- 扩展启用时，以及 MyGuides 晚载入时
  if not provided and MyGuides then
    provided = true
    Kit.Route:Provide("myguides", adapter)
  end
end

local ext = Kit:Extension("myguides", { title = "MyGuides", setup = Offer })
ext:On("ADDON_LOADED", function(self) if self.active then Offer() end end)
```

## 14. 版本 0.5 的由来

0.5 的新接口都来自「无限公会助手」这个实际场景（本机 Agent 参与公会聊天），判断标准是：第二个扩展也会用到的进核心，只和公会有关的留在公会助手，Agent 自己管得好的（记忆、资讯）放在 Agent 那边。

| 新接口 | 公会助手用它做什么 | 别的用处 |
|---|---|---|
| 选项的 `number`、`choice`、`list`，`kit.options`，`OptionsPanel` | 活跃度、话题、免打扰；同一份设置画在自己的窗口里 | 陪玩的称呼、调校 |
| 条目编号、回看、汇总（0.6 起归应用） | 公会聊天攒一批叫醒 Agent，有人点名立即叫醒，冷场时叫醒 | 陪玩的时刻、答疑；忙的频道不再被限速丢事件 |
| 类别分层与限额 | 「回复点名我的人」与「公会频道」分开授权，免确认也有上限 | 密语回复、队伍频道 |
| `Copy`、`info.prompt`、`Requires` | 邀请命令、接入提示词 | 复制框给应用卡片的「交给 AI」用（0.6 起扩展页不再有「接入 Agent」） |
| 聊天扩展的点名、回复、让玩家先说、`WuxianKit.Chat` | 认出有人叫我，回复可以单独免确认 | 答疑、陪玩、队伍助手 |
| `sense.guild` | 公会概况（职业、等级分布按全体成员）与在线成员 | 答疑、Agent 了解公会 |

## 15. 版本 0.6 的由来

0.6 来自两个实际应用：无限陪玩（本机进程听游戏里的大事件，用语音陪玩）和无限公会助手（Claude Code 里的 Agent 参与公会聊天）。两个应用为了接入各写了一个扩展，加起来约 1,800 行，几乎都是通用的：探测游戏里发生的事、Agent 在不在与节奏、聊天语境、外部进程的接入、读值的小工具。0.6 把它们收进框架，下一个 AI 应用写一份声明就能接入。0.5 没有单独发布，与 0.6 合成一次发布，0.5 里的 `WuxianKit.Chat.NewId`、「汇总 Feed 的事件名要和 Feed 不同」两条在 0.6 去掉。

| 新接口 | 两个应用原来怎么做 |
|---|---|
| 游戏动态 `game` | 陪玩的 Combat / Progress / RXP 三个文件；公会助手解析入会、成就与比较公会名单 |
| 应用 `WuxianKit:App`、`kit.app.*`、卡片 | 陪玩每 6 小时续一次监听、`/wk voice` 指令；公会助手的活跃度三档、免打扰时段、接入状态页 |
| 租期 `lease` | 消费方走了监听还在跑 |
| 聊天的 `why`、`Chat:On` | 公会助手自己判断点名、接话、提问、话题正热 |
| `Value`、`Clean`、`Links`、`Unit`、`Pattern`、`NewId`、`Me`、`ext:Char`、称呼 | 两个应用各写一份 |
| 链接记号 `Link`、`Linkify`、`Unlink`、`Preload` | 只有 `chat.send` 换物品和法术，弹窗和界面指引里看不到链接 |
| 工坊 `wuxian listen`、`sdk/python/wuxiankit.py` | 陪玩自写长轮询客户端；公会技能里手写等待循环 |

发布前的分层重构（同在 0.6）：扩展是零件，应用是成品，核心是运行时。原来在游戏外听有两条路：扩展各自的监听（Feed，聊天、游戏动态各一套工具）和应用；两条路的摘要、租期、回看是同一套，Agent 却要学两遍。重构后只剩应用一条路，扩展改为登记来源；应用一律由 Agent 照技能驱动；本机的事（如合成语音）交给无限工坊的本机扩展，它带的应用由工坊经 `kit.app.declare` 声明，跟着扩展走。

| 改动 | 原来 |
|---|---|
| 来源 `ext:Source`；摘要挪到 `Core/Digest.lua` | 扩展的监听 `ext:Feed`：聊天、游戏动态各一套开始、停止、状态、回看的工具，外加监听开停的事件 |
| 临时应用（`kit.app.open` 的 `temp`） | 调试时开聊天、游戏动态的监听 |
| `kit.app.declare`（无限工坊替本机扩展的应用声明）、卡片「交给 AI」 | 陪玩用 `start.ps1`、`stop.ps1` 自己启停进程，自带大脑 |
| 应用的 `docs`；公会聊天搬出框架，成为独立的扩展 `guildchat`（插件 `WuxianGuildChat`），框架不带应用 | 公会聊天的声明和技能放在聊天扩展里 |

分层的第二步（同在 0.6）：**事实归核心，说法归应用。**陪玩接上分层之后，「现在怎样」仍由应用自己推算：从游戏动态的条目里数今天的击杀、从条目上的 `me` 取玩家、解析 RestedXP 步骤的原文找「还差几只」。这些是事实，第二个应用也要；该说什么才是应用自己的事。于是状态面进核心，任务指引成为接口，第三方插件移出核心。

| 改动 | 原来 |
|---|---|
| 状态面 `ext:Facet`、应用的 `see`、唤醒的 `state`、`kit.app.state` | 应用从条目里自己攒现状 |
| 状态面 `me`（加 `dead`、`resting`、`xp`） | 声明的 `me = true`、来源的 `me`、条目上的 `me` |
| 系统扩展「任务指引」：标准的一步、`Route:Provide`、来源与状态面 `route`、提供者「游戏自带」 | 游戏动态的 `guide` 主题，只接 RestedXP，交出原文几行 |
| 自定义扩展「任务指引适配」（`WuxianKit_Guides`） | 核心里的 `Extensions/Game/Guide.lua` 直接认 RestedXP |
| 状态面 `today`、`kill` 的 `streak` | 陪玩自己数今天的进度和连杀 |
| 状态面 `group` | 应用调 `sense.group` 或不知道队伍 |
| 原来的「指引」改名「界面指引」 | 与「任务指引」同名易混 |

## 16. 版本 0.7

0.7 来自两个带本机端的扩展接上之后的整理：语音搭子（无限工坊本机扩展带的应用，要即时反应）与数据共创（本机程序驱动的应用，设置并入 `/wk`）。中间的 0.6.1 没有发布，并入 0.7；不考虑向下兼容，过渡用的东西都删了。原则：每件事只有一个地方知道、只走一条通道。

**链路档位跟着应用走。**无限工坊与游戏的链路默认按需：有东西要传才连，传完就收。语音搭子要马上反应，按需时每次先等连上。哪个应用要一直连着，是应用自己知道的事：写进声明的 `link = "live"`，无限工坊在它运行时常开、停了收回，玩家不用管。只有这一个取值：不写就是按需。

**话量只有一个旋钮。**原来「少说」「多说」只转告应用，应用各记一套自己的话量；卡片上还有核心的活跃度，玩家调了一个，另一个不动。现在有 `pace` 的应用由核心执行这两个指令：直接挪活跃度一档，节奏马上跟上，条目和唤醒的 `pace` 都是同一个值；卡片上有活跃度选项就不再画这两个按钮，斜杠命令回话说活跃度到了哪一档。

**应用 = 声明 + 驱动方。**有的应用不需要 Agent：数据共创只是快照一来就同步。它声明成应用，`driver = "local"`：由无限工坊替本机程序开着，和 Agent 驱动的应用用同一套来源、攒唤醒与控件；它不到期，只看租期；卡片按驱动方显示（本机端运行中 / 未运行 / 已停止 + 开始 / 无响应），不出现「Agent」。

**本机端到游戏只有一条上报通道。**原来本机程序各自往插件里调自己的接口报进度（共创的 `stage`、`receipt`），插件要知道本机端在不在还得自己猜。现在本机端上报走 `kit.app.report`，核心存下最近的、画在卡片上、交给 `ext:OnReport`；本机端在不在、选项是什么，问 `ext:Local()`，变了有 `kit.local`。

**两半是一个扩展。**游戏里的插件与电脑上的本机端按一条规则认成一个：同 id，或名单的 `addons` 里有注册它的插件。`/wk` 里合成一行，事实行写两半，选项分「游戏选项」「本机选项」；本机选项在游戏里就能改，以工坊重发的名单为准，没确认的有标记、10 秒回退。

**核心的主题只由核心发。**`kit.*` 与 `app.*` 是保留前缀，公开的 `Emit` 不发。这是防误用：同一个 Lua 环境里没有隔离，不是安全边界。

| 改动 | 原来 |
|---|---|
| 声明的 `link` 只收 `live`；`kit.app` 的 `on = true`、`kit.apps` 的行、`kit.app.status` 带 `link`，`kit.app` 与行带 `pace` | 玩家在无限工坊的设置里手动切常开 |
| 有 `pace` 的应用，`less`、`more` 由核心改活跃度，条目 `{ cmd, activity, was, edge? }`；卡片不画这两个按钮，`/wk` 回「活跃度：适中 → 安静」 | 只转告 `{ cmd }`，话量由应用自己记 |
| 声明的 `driver`（`local` 只随 `local`）：`by = "local"`、不到期、没有启动语；卡片「本机端运行中」「本机端未运行」「已停止」+「开始」「本机端无响应，已停止」 | 应用都由 Agent 驱动；本机程序自己长轮询游戏，卡片却写「可以接入 Agent」、给「交给 AI」 |
| 上报：`kit.app.report`、按角色存每个应用最近 8 个 `key`、`ext:OnReport`、卡片显示最新一条 | 本机程序调插件自己的接口报进度，各写一套 |
| `ext:Local()`、事件 `kit.local`；名单每项带 `running`、`addons` | 插件自己记「见过本机端」来猜它在不在 |
| 合并行按 id 或 `addons` 认，事实行写两半；名单没到时本机应用落在同 id 的游戏扩展那一行 | 靠名单的 `game`（来自 `.toc` 的 `X-WuxianKit-Extension`）；名单到之前多出一行「本机」 |
| 名单带 `options`，扩展页画「本机选项」：玩家改了核心发 `kit.local.option`，未确认有标记、10 秒回退；只读的 `text` 收在一句话下；无限工坊未连接时置灰；`step` 不给不取整 | 本机扩展的选项只能在无限工坊 App 里改；数据共创另有设置窗口（`/wkcc`） |
| 选项的 `get`、`set`：值存在扩展自己那里 | 已有存档的插件要在 `changed` 里把值抄回自己的存档，两处各存一份 |
| `WuxianKit:Emit` 保留前缀 `kit.`、`app.` | 只挡 `kit.local.option` 一个主题，并把它说成了安全边界 |
| `/wk` 窗口：底色不透明；左栏名字优先，运行位置缩成两个小点；左栏只画完整的行，底下写「另有 N 项」；`Kit:Window(id)` 认本机扩展的 id，行晚到也跳得到 | 背后的聊天文字透进来；「游戏 · 本机」把名字挤短；最后一行被底边切掉一半；只有本机端的扩展跳不到 |

## 17. 界面树（界面指引的一部分）

界面指引里的界面树把「屏幕上现在有什么」读成数据：打开的窗口、里面的控件、文字、状态与位置。Agent 用它找控件、给玩家指位置；别的插件直接用 `WuxianKit.UITree`。它只读：不往游戏的 frame 上写东西（编号存在自己的表里），不读机密值。它不点击，也没有点击的接口。

文件（`Extensions/Guide/`）：

| 文件 | 负责 |
|---|---|
| `Tree.lua` | 遍历、节点、窗口的认定、遮挡、快照与查找、跟踪（机器 `guide.watch`）；能力 `guide.tree`、`guide.find`，事件 `guide.ui`，选项 `watch`、`poll` |
| `Adapters.lua` | 面板适配：背包格子、拍卖行的行、信箱、商人；`FeedAH.lua`、`FeedMail.lua`、`FeedMerchant.lua` 共用的小函数 `T.Feed` |
| `FeedAH.lua`、`FeedMail.lua`、`FeedMerchant.lua` | 拍卖行、信箱、商人窗口的现状（`T:Panel`）：搜索、购买、寄售、收取、买卖 |
| `Effects.lua` | 四个反馈改成机器时共用的帮手 `T.Effects`（界面指引内部） |
| `State.lua`、`Changes.lua` | 状态槽与转换记录：`State.lua` 在内核的探针上声明状态树的 `ui` 这一枝，`Changes.lua` 是这一枝上的视图（`guide.state`、`guide.changes`、等待；见下「第二版接口」、第 18 节「`ui` 这一枝」） |
| `Debug.lua` | 两个调试面板共用的部件：JSON 区、屏幕框、列表行、底衬 |
| `Dom.lua` | 界面树面板与界面镜像（可视化 UI DOM）；页面开关按钮，命令 `/wk tree`、`/wk mirror` |
| `Debugger.lua` | 状态机调试台；页面开关按钮、命令 `/wk sm` |

### 节点

遍历一个根（一个窗口）得到一列节点，按树的先后排，`depth` 是层数。

| 字段 | 含义 |
|---|---|
| `id` | 编号：一个 frame 活着期间不变。对外写成 `ref = "ui:<id>"` |
| `type` | 游戏的类型：`Button`、`Frame`、`EditBox`…… |
| `key` | 在父节点下的名字：全局名，否则父节点上存它的那个字段，否则 `#<第几个>` |
| `text` | 自己的文字；没有时是它上面显示着的几段文字（最多 3 段，`|` 隔开）；颜色码已去掉 |
| `role` | `button`、`edit`、`check`、`radio`、`slider`、`row`（列表的一行）；纯文字的节点没有 |
| `checked`、`selected`、`disabled` | 勾选框 / 单选的状态；行是否选中；按钮是否不可用 |
| `blocked` | 中心点上盖着别的接收鼠标的东西（确认框的遮罩） |
| `secret` | 文字或位置是机密值，读不到 |
| `x, y, w, h` | 窗口内的像素，左上角原点（对外是 `rect = [x, y, w, h]`） |
| `data` | 适配器取到的数据，只有数字、字符串、布尔：`itemID`、`count`、`bag`、`slot`、价格…… |
| `row`、`inRow`、`empty` | 是一行；属于某一行（不单独算）；空格子（只计数） |

规矩：

- 身份不靠位置。位置每次现读，不缓存；列表会复用按钮，所以 `ref` 只在它显示的内容没变时有效。
- 没读到的不填：机密值标 `secret`，不猜。
- 树里只有画出来的。滚动列表只有当前这一屏；没画出来的数据走适配器或游戏接口。

### 窗口

「窗口」是玩家打开的顶层面板。认定：

- 游戏登记过的（`UIPanelWindows`、`UISpecialFrames`）、背包（`ContainerFrame<n>`）、带关闭按钮的；
- 跟踪期间新显示出来的、够大的具名 frame，以及玩家点过的面板。

`UIParent` 下有几个只用来装窗口的容器（不接收鼠标、和屏幕一样大，如装背包的 `ContainerFrameContainer`）：容器本身不算窗口，看它里面的。下拉菜单没有父节点，问 `Menu.GetManager():GetOpenMenu()`。提示框那一层不算。

### 常驻界面（HUD）

动作条、姿态条、背包栏、头像（玩家、目标、焦点）一直在屏幕上，不是玩家打开的窗口，单独算一类：`T.pinned` 里按全局名登记（`T:Pin(name)` 再加），`T:Pinned()` 给出现在显示着的。读法和窗口一样，快照里放在 `hud`，不进 `windows`；查找时排在窗口之后。跟踪时每一拍都读；在它上面点一下算一次操作，但不会让它变成「当前窗口」；它出现或消失（选中目标、目标没了）照样发 `open` / `close`。

| 部分 | 读成什么 |
|---|---|
| `PlayerFrame`、`TargetFrame`、`FocusFrame` | 第一个节点是这个单位：`label` 是名字，`data = { unit, name, level, kind, id?, class?, dead? }`。里面的 `TargetFrameToT`、`FocusFrameToT`、`PetFrame` 各是一行。血量与能量在这个客户端是机密值（战斗内外都是，玩家自己的上限除外），读得到才带 |
| 动作条（`MainActionBar`、`MultiBar…`、`PetActionBar` 等） | 有内容的按钮各一行：`label` 是技能、物品或宏的名字，`data = { action（格子）, kind, id, bind?, count?, usable = false?, nopower?, inrange = false?, cooldown?（剩余秒数） }`；空按钮答 `empty`（`include` 带 `empty` 时列出）。会一直变的（能不能用、冷却）只在 `data` 里，不算节点变化 |
| `StanceBar` | 每个姿态一行，`label` 是姿态名，`data = { stance, id }`，正在用的 `selected` |
| `BagsBar` | 每个背包一行，`label` 是包名，`data = { bag, size, free }`；没装包的格子 `data = { bag, empty = true }` |
| `MicroMenuContainer` | 每个微型菜单按钮一行：`label` 是提示文字去掉颜色码与按键（「角色信息」），`data.bind` 是按键 |
| `MinimapCluster` | 小地图与它上面的按钮 |

### 两种用法

| | 按需 | 跟踪 |
|---|---|---|
| 做什么 | 被问到时把打开的窗口读一遍 | 鼠标按下、松开各读一次，另每隔 `poll` 秒读一次，有变化才通知 |
| 开销 | 没人问就没有 | 每次几毫秒（拍卖行满屏约 8 毫秒） |
| 入口 | `T:Snapshot`、`T:Find`；`guide.tree`、`guide.find` | `T:Subscribe`；事件 `guide.ui` |
| 何时开 | 一直可用 | 选项 `watch` 开着、调试面板显示着，或 Agent 用 `guide.tree { watch = 秒 }` 要了一段时间 |

跟踪时变化按「一次操作」累计：鼠标按下算一次新操作的开始，之后各个根的新增、消失、改变都记在这次操作名下，直到下一次按下。一次点击会同时改几个根（面板、弹出的菜单、它打开的窗口），所以不是「最后一次读取为准」。交给 Agent 的 `change` 事件每个窗口攒半秒发一次。

要听按下也要听松开：列表按钮和菜单项被点之后会重建或关闭，松开时鼠标下面已经没有它了。

### 接口（`WuxianKit.UITree`，下面写作 `T`）

| 接口 | 作用 |
|---|---|
| `T:Interact()` | 游戏现在标出的可交互目标（玩家走近时 NPC 头上亮起的图标），没有则 nil：`{ name?, kind, id?, cursor?, ready?, secret? }`。`kind` 是 `npc`、`object`、`player`、`pet`；`id` 是 NPC 或物体的编号；`cursor` 是那个图标在游戏里的名字（`Pickup` 是商人、旅店老板的钱袋，`Buy` 是拍卖师的）；`ready` 为真是图标亮着（够交互距离），为假是灰色（距离不够）：游戏给的图标名带 `Unable` 前缀就是灰色。只有角色朝向对准的目标才会被标出。信箱这类物体没有图标、只是变亮，`UnitExists("softinteract")` 答否，但名字、GUID（`GameObject-…`）和图标名（`Mail`）照样读得到。图标由客户端画在世界里，不是 frame：读的是单位 `softinteract` 与 `SetUnitCursorTexture`，没有屏幕位置 |
| 节点的 `offscreen` | 显示着但整个在屏幕之外的节点（主动作条的翻页数字与箭头在屏幕左边缘外 26 像素）：只在 `full` 时给出并带这个标记，默认不带、查找不到 |
| `T:Pin(name)`、`T:Pinned()` | 登记一个常驻界面（frame 的全局名）；现在显示着的常驻界面 |
| `T.Guid(guid)` | GUID 是什么（`npc`、`object`、`player`、`pet`）和 NPC 或物体的编号 |
| `T:Snapshot { window?, full?, limit?, hud? }` | 现在打开的窗口，纯数据：`{ v, screen = { w, h, unit }, interact?, menu?, windows = { { name, ref, rect, count, rows, empty?, more?, nodes } }, hud? = { 同样的结构，每个常驻界面一份 } }`。`hud = false` 不带常驻界面；`window` 也可以是常驻界面的名字。`interact` 即 `T:Interact()`（不限定窗口时带）。默认只带有用的节点（控件、行、文字），`full` 全带；`limit` 每个窗口的节点数（80，最多 400）；`screen.unit` 是一个界面单位合多少像素 |
| `T:Find { text?, role?, window? }` | 文字包含 `text`（不分大小写，完全相同的排前）、角色是 `role` 的节点，最多 20 个，各带 `window` |
| `T:Read(root)` | 读一个根：`{ root, name, nodes, ms, first, added, changed, removed }`（与上一次读的比较） |
| `T:Windows()`、`T:Menu()`、`T:Root(frame)`、`T:Name(frame)` | 现在打开的窗口（新的在后）、开着的菜单、一个 frame 所在的窗口、窗口的名字 |
| `T:Frame(id)` | 编号对应的 frame（`guide.highlight` 等的 `frame` 可以写 `ui:<id>`） |
| `T:Subscribe(fn)` | 跟踪期间 `fn(kind, info)`：`open` / `close` `{ window, name }`、`menu` `{ open }`、`change` `{ window, name, view }`、`op` `{ n, clicked }`；`fn` 出错照报（`xpcall`，错误处理器在出错处运行，保留栈），不影响后面的订阅者 |
| `T:Hold(who, on, listens?)`、`T:Lease(seconds)` | 要求跟踪：`who` 持有期间；从现在起若干秒。`listens`：持有期间界面指引的事件也交给 Agent（状态机调试台） |
| `T:Listen(seconds?)`、`T:Keep(seconds?)`、`T:Reading()` | 读者租约：`guide.changes`、`guide.wait`、带 `watch` 的 `guide.tree` 各续 `T.LISTEN`（120）秒（`T:Listen`），`guide.state` 也续（`T:Keep`：只让转换记录在录，不算有人听）；`T:Reading()`：两种租约有没有一个还在 |
| `T:Heard()` | 此刻有没有人在外面听，即 `guide.change`、`guide.ui`、`guide.waited` 的 forward：`T:Lease`、选项 `watch`、带 `listens` 的持有者；读者租约只在 `Kit:Carries()` 为假时算（更旧的 WoWBridge 说不出谁在听，靠它外送）。为真时由 WoWBridge 的 `Listening` 说无限工坊订没订（I4），读完走开的读者不再让门铃响 120 秒 |
| `T:Adapter(name, fn)` | 登记一个面板适配器，见下 |
| `T:Skip(frame)` | 这个 frame 和它里面的不进树（指引自己的高亮、说明、调试面板与屏幕框） |

`T.VERSION` 是快照的版本号（现在是 2）：字段的意思变了才加。

### 面板适配

遍历给得出「这里有个按钮、这么大」，给不出「这是 20 张硬甲皮」：物品只画成图标。适配器按控件自己知道的东西去问游戏：

```lua
WuxianKit.UITree:Adapter("bag", function(node, frame)
  -- 认出是自己管的控件，填 node.text（玩家怎么叫它）和 node.data（纯数据）
  return "row"      -- 是列表的一行，子节点并进来；"empty"：空格子，只计数；nil：不是我管的
end)
```

- 按登记的先后问，第一个有答复的算数。
- 只读，不改任何东西；`data` 里只放数字、字符串、布尔。
- 现有的：`bag`（格子按钮的 `GetBagID` + `GetID` → `C_Container.GetContainerItemInfo`）、`auction`（行上的 `rowData`）、`mail`（`MailItem<n>` → `GetInboxHeaderInfo`，`OpenMailAttachmentButton<n>` → `GetInboxItem`，`SendMailAttachment<n>` → `GetSendMailItem`）、`unit`（头像的 `.unit` → `UnitName`、`UnitGUID`、`UnitLevel`、`UnitClass`）、`action`（按钮的 `.action` → `GetActionInfo`、`C_Spell.GetSpellName` / `C_Item.GetItemNameByID` / `GetActionText`，按键取 `GetBindingKey(按钮的 commandName)`）、`stance`（`GetShapeshiftFormInfo`）、`bagbar`（背包栏按钮的 `GetBagID` → `C_Container`，排在 `bag` 前面）、`merchant`（`MerchantItem<n>`：图标按钮的 `GetID` 是货物序号 → `C_MerchantFrame.GetItemInfo`、`GetMerchantItemID`，货币与物品花费取 `GetMerchantItemCostItem`；购回页与 `MerchantBuyBackItem` → `GetBuybackItemInfo`；`usable`、`purchasable` 照游戏给的值写，只在为否时出现）。
- 没有适配器的面板也能读：控件、文字、位置、状态都有，只是图标背后的内容没有。新面板先在界面树面板里看缺什么，再补适配器。

没有适配器也成立的两条通用规则：没有文字的按钮，把它子节点的文字拼成它的文字，算一行；金、银、铜三个兄弟节点合成一个价格。

### 能力、事件、选项

| | v1 的能力（v2 的新参数与新能力见下一小节） |
|---|---|
| `guide.tree`（读取） | `{ window?, full?, limit?, watch?, hud? }` → `T:Snapshot`；`watch` 秒数内保持跟踪。答复按约 192 KB 截住（见下「长答复分页」）：菜单、窗口（新开的在前）、常驻界面依次放，从第一个放不下的起都不给，答 `more = true`、`cut = [没给的名字]`，调用方逐个带 `window` 再读 |
| `guide.find`（读取） | `{ text?, role?, type?, path?, data?, window?, interaction? }` → `T:Find`；除 `window` 外至少给一个 |
| 事件 `guide.ui` | `{ kind, window, op, added?, removed?, changed? }`：`open`、`close`、`menu`（`window` 是 `open` / `closed`）、`change`；`interact`（可交互目标变了，或它由灰变亮、由亮变灰，带 `name`、`id`、`cursor`、`ready`，都没有就是不再有目标，听 `PLAYER_SOFT_INTERACT_CHANGED`：状态槽 `soft` 读一次交给它，不再另探一次）。跟踪时才有；有 `Kit:Wants` 时没人要就不造；交给 Agent 同 `guide.change`，有人听时才交（界面树、镜像开着只跟踪，不算听） |
| `guide.highlight`、`note`、`tour` 的 `frame` | 除了全局名和路径，还可以写 `ui:<id>` |
| 选项 `watch` | 持续跟踪界面，默认关 |
| 选项 `poll` | 检查间隔，0.2–2 秒，默认 0.3 |
| 页面按钮「界面树」、`/wk tree` | 界面树面板（开关按钮：开着时金色；没有对应选项，存在 `db.inspector`） |
| 页面按钮「界面镜像」、`/wk mirror` | 界面镜像（同上，`db.mirror`） |
| 页面按钮「状态机调试台」、`/wk sm` | 状态机调试台（同上，`db.smdebug`）。三个面板每次登录或重载都关着 |

### 第二版接口（v2：状态槽、转换记录、节点事实）

界面指引主要提供接口：补官方没有的，把官方有的包好用，给 Agent、MCP、别的扩展与外部程序（工坊的 Python SDK `Client.call`、`Client.events`）同一套数据。它只读、只报事实，不做应用（不判断用途、不拆工作流、不替玩家按）。

文件与分工：

| 文件 | 负责 |
|---|---|
| `Tree.lua` | 遍历、节点（路径、像素、`hit`、`clip`、全部事实）、窗口里节点的对比、快照与查找、命中测试；能力 `guide.tree`、`guide.find`、`guide.node`、`guide.at` |
| `State.lua` | 状态树 `ui` 这一枝：九个状态槽与两种一次性的事在探针上的声明（`p:Probe`、`p:Notes`，第 18 节「探针」）、各槽的读法、挂钩、窗口登记与对照表；能力 `guide.state` |
| `Changes.lua` | `ui` 这一枝上的视图：带序号的转换记录（自己的 500 条环形缓冲与序号）、订阅、等待（`S:Wait`）、九个槽的镜像（`T.state`）；能力 `guide.changes`、`guide.wait`、`guide.waits`、`guide.reviews`；事件 `guide.change`、`guide.waited`；来源 `ui`、状态面 `ui` |
| `Adapters.lua` | 面板适配：图标背后的游戏编号与原始值；常驻界面的登记 |
| `FeedAH.lua`、`FeedMail.lua`、`FeedMerchant.lua` | 拍卖行、信箱、商人窗口的现状与四个反馈（购买、寄售、收取、买卖） |
| `Effects.lua` | 反馈机器的帮手：开始与顶掉、读一遍、红字、关窗忘掉、投影成窗口的 `state` |
| `Guide.lua` | 指给玩家看：高亮、提示、导览、地图标记，回执 |

载入顺序：`Guide.lua`、`Tree.lua`、`State.lua`、`Changes.lua`、`Adapters.lua`、`Effects.lua`、`FeedAH.lua`、`FeedMail.lua`、`FeedMerchant.lua`、`Debug.lua`、`Dom.lua`、`Debugger.lua`。

状态树是唯一的真相：`State.lua` 把各槽写进 `ui` 这一枝的格，`Changes.lua` 订阅这一枝（`passive`），把树的记录译成转换记录的条目、维护槽的镜像；条目的序号、环形缓冲、`lost` 都是它自己的（树的序号与环是各枝共用的：一台机器跑起来就会把界面的历史挤出去）。

#### 约定

- 只报事实：`text` 是屏幕上的字（自己的文字或显示着的几段文字）；适配器起的名字放 `label`；`data` 只放游戏编号与原始值，不写推断（不写「为什么用不了」）。
- 没有就明说：槽没有值是 `false`；读不到是 `secret = true`（节点、槽里的单位与文字、指引回执的位置都这样，这时不给读不到的那几项）。
- 只读：挂钩只用 `hooksecurefunc` / `HookScript`，只记录，不改暴雪界面的行为；不读机密值；密码栏（`IsPassword`）不给内容。
- 坐标一律是游戏窗口像素、左上角为原点（和 `snap` 一致）。
- 快照 `v = 2`，之后只加字段。旧字段 `interact` 保留（同 `soft`），`T:Subscribe` 保留（新代码用 `T:On`）。

#### 状态槽（`State.lua`）

| 槽 | 值（没有时 `false`） | 驱动 |
|---|---|---|
| `soft` | `{ name?, kind, id?, cursor?, ready?, secret? }`，即 `T:Interact()` | `PLAYER_SOFT_INTERACT_CHANGED`；录的时候另每 0.2 秒看一次（交互对象没变、光标从灰变亮时游戏没有事件） |
| `interaction` | `{ type, code, unit = { guid?, name?, kind?, id? } }`：`type` 是 `Enum.PlayerInteractionType` 里的名字（`Merchant`），`code` 是数字 | `PLAYER_INTERACTION_MANAGER_FRAME_SHOW / HIDE` 时重读：逐类问 `C_PlayerInteractionManager.IsInteractingWithNpcOfType`（不用事件的参数）；对方读 `npc` 单位 |
| `windows` | 开着的已登记窗口，先开的在前：`{ { name, interaction?, area?, esc, tab?, state? } }`；没有窗口是空表。`state` 是窗口自己的选择，即它的 `T:Panel` 读到的（拍卖行：`category`、`categoryNames`、`search`、`filters`、等级、`display`，以及搜索摘要 `results`、`auctions`，购买 `buy`、寄售 `sell`；信箱：`inbox`、`total`、`page`、`open`、`take`；商人：`buyback`、`deal`），和 `guide.tree` 窗口的 `state` 是同一份 | 已登记窗口的 `OnShow` / `OnHide`（`HookScript`）；`PanelTemplates_SetTab` 挂钩（页签）；选择没有事件，有 `T:Panel` 的窗口在这些时候重读：鼠标键松开后的下一帧（`GLOBAL_MOUSE_UP`）、输入栏失去焦点、开着且转换记录在录时每秒一次（`by = "every"`；不录时不读）、问 `guide.state` 时；拍卖行另在发出搜索后的下一帧（`SendBrowseQuery` 等挂钩）、结果到达时当场（`AUCTION_HOUSE_BROWSE_RESULTS_UPDATED` 等事件；同一帧来两个事件时，各自记下自己改的那一项）重读，`by` 是那个函数或事件；挂钩等下一帧重读，这之间若有 `guide.state`（界面指引自己的面板重画时会问）或 `poll` 先读到，`by` 仍记那个挂钩（`T.Pending`），事件的当场重读不受影响。玩家在这个窗口的输入栏里打字时不读（每个字都会是一条），失去焦点时再读 |
| `menu` | `{ open = true }` 或 `false` | 菜单管理器的 `OpenMenu`、`OpenContextMenu`、`CloseMenu`、`CloseMenus` 挂钩，再问 `GetOpenMenu` |
| `popup` | `{ which, text? }`：`StaticPopup1–4` 里最上面显示着的那个（`which` 是它的种类名） | `StaticPopup<n>` 的 `OnShow` / `OnHide`（`by` 是 `StaticPopup1:OnShow` 这样带框体名的）、`StaticPopup_Show` |
| `focus` | `{ path }`：有键盘焦点的输入栏 | 已登记窗口里输入栏的 `OnEditFocusGained / Lost`（窗口第一次显示时挂上） |
| `cursor` | `{ type, id? }`：鼠标上拿着的东西（`GetCursorInfo` 的头两个值） | `CURSOR_CHANGED` |
| `hover` | 鼠标停在界面上：`{ path, ref?, window? }`（`ref` 是 `ui:<id>`，`window` 是它所在的窗口）；停在世界里：`{ world = true, unit }`（`mouseover` 单位，没有单位就是 `false`） | 只在跟踪开着时读：每 0.1 秒问 `GetMouseFoci`，同一个框体停满 0.15 秒才记（划过去的不记）；跟踪关了记一条 `false`（`by` 是 `watch off`） |
| `tooltip` | 游戏的提示框 `GameTooltip`：`{ owner?（它说的那个框体的路径）, kind?（`Enum.TooltipDataType` 里的名字：`Item`、`Spell`、`Unit` …）, id?, unit? = { kind, id }, lines（每行的文字，右半边在制表符后，至多 30 行）, rect?（`{ x, y, w, h }`，像素，同树的 rect）, secret? }` | `GameTooltip:Show` 挂钩与 `TooltipDataProcessor` 的回调；停满 0.15 秒才读（一个提示框由几次调用拼成；鼠标扫过人群或背包时每帧换一个，只记停下的那个）；`OnHide` 记 `false` |

- 「已登记窗口」：`UIPanelWindows`、`UISpecialFrames` 里的框体名，`ContainerFrame1–13`，`T:Window` 登记的；按需载入的界面（拍卖行等）在 `ADDON_LOADED` 时补挂。
- 内置对照表（框体 → 交互类型）：`MerchantFrame` Merchant、`MailFrame` / `OpenMailFrame` MailInfo、`AuctionHouseFrame` Auctioneer、`BankFrame` Banker、`GuildBankFrame` GuildBanker、`ClassTrainerFrame` Trainer、`TaxiFrame` / `FlightMapFrame` TaxiNode、`GossipFrame` Gossip、`QuestFrame` QuestGiver、`TradeFrame` TradePartner、`StableFrame` StableMaster。
- 每个槽是一个探针（窗口是一族：每个已登记窗口一员）：事件、挂钩、计时只是「再看一眼」，值总是读出来的；同一帧里叫醒几次只在帧末读一次，`by` 是这一帧第一个叫醒它的（事件名、`框体:脚本`、`函数名`、`every`）。所以槽比旧版晚一帧变，同一帧里开了又关的不记。
- 加载、`PLAYER_ENTERING_WORLD` 与扩展重新启用时，在跑的探针按现状重读（`by = "seed"`），这一次不记转换（视图跟上现状，不出条目）。扩展关着时整枝是空的，能力不答。
- 每次变化是树上的一条记录（窗口：那个窗口的格的一批），视图把它译成一条条目：`{ slot, from, to, by }`；窗口槽每个窗口一条 `{ slot = "windows", name, from, to }`，页签变了也是一条。`T:Push` 只在视图里用。
- 窗口名或选择里的字段不是路径段（`[A-Za-z0-9_]+`）的不进树，所以也不进 `guide.state`；`T:Window` 的 `interaction` 不是字符串的不算。
- 已知的限制：新式页签（`TabSystem`，如专业面板）不走 `PanelTemplates_SetTab`，换页签听不到；`focus` 只挂已登记窗口第一次显示时就有的输入栏（每帧看 250 个框体、一个窗口至多 3000 个，大窗口分几帧挂完；挂上之前获得焦点的问到时照样读得到，挂上时已有焦点的当场记一条）；`popup` 取最后显示、仍开着的那个；`tooltip` 只读 `GameTooltip`（物品比较用的 `ShoppingTooltip`、别的插件自己的提示框不读）；窗口的选择只有带 `T:Panel` 的窗口有（现在只有拍卖行），别的插件改了它要等下一次重读（在录时至多 1 秒；不录时等下一次点击或适配器的挂钩）才记。

| 接口 | 作用 |
|---|---|
| `T:State()` | `{ seq, soft, interaction, windows, menu, popup, focus, cursor, hover, tooltip }` |
| `T:Player()` | 玩家此刻的位置与朝向，问时现读（不是槽：一走就变，游戏也没有事件）：`{ map?, zone?, subzone?, x?, y?（地图的 0–100，和地图上显示的一样）, facing?（弧度，0 朝北、向左转增大，即 `GetPlayerFacing`）, world? = { x（向北）, y（向西）, map }（码，`UnitPosition`）, speed?（码/秒）, moving, mounted, flying, swimming, instance? }`。副本里游戏会藏起一部分，藏起的不给 |
| `T:Soft()`、`T:Interaction()` | 两个槽的值 |
| `T:Window(name, info)` | 把一个框体登记为窗口：`info = { interaction?, esc? }`；第三方插件的面板也能进 |
| `T.WindowInfo(frame)` | 任一框体：`{ interaction?, area?, esc, tabs? }`；`area` 是 `UIPanelWindows[名字].area`，`esc` 是按 ESC 会不会关（`UIPanelWindows`、`UISpecialFrames`、确认框、登记时说的），`tabs = { selected, of, names }`（`numTabs`、`PanelTemplates_GetSelectedTab`、页签按钮的文字） |
| 能力 `guide.state`（读取） | `T:State()`，另加 `player`（`T:Player()`） |

#### 转换记录（`Changes.lua`）

| 接口 | 作用 |
|---|---|
| `T.seq` | 最后一条的序号 |
| 条目 | 槽变了：`{ seq, t, slot, from, to, by }`（视图从树的记录译出；`T:Push` 是视图内部的） |
| `T:Note(slot, data)` | 发生了一件事：`{ seq, t, slot, ... }`（`message`、`input` 来自树上的 `ui.message`、`ui.input`；`T:Note` 本身给 `nodes`、`wait`，同时记一条树的 note）。`message`：`{ level = "error" / "info" / "system", text, code? }`（`UI_ERROR_MESSAGE`、`UI_INFO_MESSAGE`；不经事件直接写到屏幕上的红字也算，挂 `UIErrorsFrame:AddExternalErrorMessage`，没有 `code`：拍卖行的 `AUCTION_HOUSE_SHOW_ERROR` 就是这样显示的；`level = "system"`：游戏直接写进聊天框、不走 `CHAT_MSG_SYSTEM` 的拍卖行行，如「已开始拍卖。」「你赢得了对…的竞标（1）」，挂各聊天框的 `AddMessage`，只收与 `ERR_AUCTION_*` 字符串之一整行相同的（`%s`、`%d` 当任意），`code` 是那个字符串的名字，几个聊天页同一时刻的同一行只记一次，其余聊天一概不读；另有从别处放进背包的物品，如从信里收取的附件：`CHAT_MSG_LOOT` 里与 `LOOT_ITEM_PUSHED_SELF` / `_MULTIPLE` 整行相同的，`code` 是它的名字，带 `itemID`、`count`，拾取到的与别人拿到的不读）；`input`：`{ button, path?, x, y }`（`GLOBAL_MOUSE_DOWN` + `GetMouseFoci`，坐标是像素）；`nodes`：`{ window, added, removed, changed }`（跟踪时窗口里的节点变化，半秒一攒）；`wait`：等待结束 |
| `T:Changes(since, slots, pager?)` | `{ seq, epoch, items, lost?, reset?, more? }`：`since` 之后的，只要这些槽；留最近 500 条（环形缓冲，满了覆盖最旧的），`lost` 是被挤掉的与没在录时漏记的条数；`since` 比 `seq` 大（另一次界面会话的序号）就从 0 读，`reset = true`。给了 `pager`（`ns.Pager`）时它不再收就停：`more = true`，`seq` 是最后一条的序号，`lost` 只算到它为止；不给不限（调试台等游戏里的调用照旧） |
| `T.epoch` | 界面会话的标识（加载时的 `time()`）：重载后序号从 1 重新数，读者见 epoch 变了就从 0 读 |
| `T:Recording()` | 转换记录此刻在不在录，见下「在录」 |
| `T:On(slot 或 "*", fn(item), passive?)` → 记号、`T:Off(记号)` | 订阅，按订阅先后通知；订阅者让转换记录在录，`passive` 的不算（适配器听红字、面板开着时重画：只对别人让它录下的作反应） |
| `T:Wait(cond, seconds, fn, since?)` → 编号、当场结束否、结果 | 把条件译成树的条件，交给 `S:Wait`（第 18 节）；等到条件成立（或超时）调 `fn({ ok, id, seq, item?, timeout? })`；现在就成立的立刻调。出现红字报错时提前结束（`ok = false`，`item` 是那条报错），`cond.errors = false` 不这样。`since`：这个序号之后已经来的也算（先点、后等时，报错可能已经到了；每一条按它当时留下的状态判断：现状把这些变化倒着撤回，再一条条放回去） |
| 事件 `guide.change` | 录下的每一条，`input` 与 `nodes` 只在跟踪时发；有 `Kit:Wants` 时先问有没有人要（总线上点名的监听者，听全部的 `"*"` 不算；forward；WoWBridge 的 `Listening`），没人要就不复制、不发；旧核心问不了总线，照旧都发。条目里没有 `from`（I6：它就是同一槽上一条的 `to`，窗口槽是同名窗口的上一条；提示框、窗口的条目因此少一半，不会超过链路 8000 字节被截），总线与链路拿的是同一张表，总线上也没有；游戏里要 `from` 用 `T:On` 或来源 `ui`。每条带 `epoch`。交给 Agent 只在有人听时（`T:Heard()`、`Listening`）：跟踪租约内、选项 `watch` 开着、状态机调试台开着；WoWBridge 说不出谁在听时（`Kit:Carries()` 为假）还加读者租约（调 `guide.changes`、`guide.wait` 或带 `watch` 的 `guide.tree` 后 120 秒内）。外部程序先拿 `since` 读 `guide.changes`，再 `Client.events("guide.change", since, wait)` 等，120 秒内再读一次续上（读者租约让转换记录一直在录）。没人听时游戏里出去的事件只会让无限工坊白开会话。扩展事件每秒最多 6 条，多的丢掉（不进 `kit.dropped`）：推送只当提醒，要准就拿 `since` 读 `guide.changes` |
| 事件 `guide.waited` | 一次等待的结果；同 `guide.change`，有人听时才交给 Agent（`guide.wait` 续的租约盖过它的超时） |
| 能力 `guide.changes`（读取） | `{ since?, slots?, epoch?, limit? }` → `T:Changes`；`epoch` 给了且不是现在的，按另一次会话从 0 读（`reset`）。`limit` 条数 1–500，另按约 192 KB 截住（见「长答复分页」） |
| 能力 `guide.reviews`（读取） | `{ since?, limit? }` → `{ count, reviews, more?, last? }`：人工标记，旧的在前。每条有 `id`（只增不减，清空后也接着数；更早存下没有编号的读时按顺序补上），`since` 只给编号比它大的；`limit` 1–200，另按约 192 KB 截住，截住时 `last` 是最后一条的 `id`，拿它当 `since` 续读；`count` 是一共存着几条 |
| 能力 `guide.wait`（读取） | `{ until, timeout?, since? }`（秒，默认 10，最多 120）：当场结束就答 `{ ok, item?, seq }`（`since` 之后已有报错时 `ok = false`）；否则答 `{ wait = 编号, seq }`，成立或超时时发事件 `guide.waited` 并记一条 `wait` |
| 来源 `ui` | 应用 `hear` 写 `ui:<槽>`（`ui:interaction`、`ui:windows`、`ui:message`……） |
| 状态面 `ui` | 应用 `see` 读 `T:State()` |

#### 在录（没人用时不花）

0.10.2 实测：没有 Agent 时玩家只是在玩，扩展框架每秒分配约 1.7 KB，62 小时记下 20,106 条 `guide.change`（54% 是提示框出现与消失）。所以转换记录只在有人要时录（`T:Recording()`）：

- 在录：读者租约（`T:Listen`、`T:Keep`）、有进行中的等待、跟踪开着（选项 `watch`、调试面板显示着、`T:Lease`）、有不是 `passive` 的 `T:On` 订阅者（应用的来源 `ui`）、核心有 `Kit:Wants` 且有人要 `guide.change` 或 `guide.ui`。扩展关着时都不算。别人要状态树 `ui` 下的一格（订阅、租约、等待、机器）不算：只让那几格的探针跑（一族按成员要），转换记录不录，视图听到的变化记漏记。
- 在录时视图占住整枝（`S:Hold("ui")`）：探针都在跑，读一遍现状（`seed`），树录下每个变化，视图把它们译成条目。不再有人要之后，视图每秒看一次，下一次看时放手（连着的几次等待不会让它反复启停）。
- 不在录时什么都不占：探针不注册事件、不计时（挂钩留着，进去先问在不在跑），格记为过期，有人读（`S:Get`、`guide.state`、状态面 `ui`）时现读（一族在一帧里只读一次）。开始录时（或不录时有人调 `T:State()`，逐格读、不拷贝）视图拿树的现状和镜像比，每个不一样的槽（每个窗口）算一个漏记的变化：占一个没有条目的序号，`T:Changes` 把它们算进 `lost`；读过 `guide.state` 或 `guide.changes` 之后的变化另占一个新序号，读者不会被误报。鼠标按下不看（转镜头也是按下）。
- 带 `T:Panel` 的窗口开着时（拍卖行、信箱、商人：适配器靠窗口的格与红字结束一次寄售、收取、买卖），视图不录也占住那个窗口的格和 `ui.message`：树录下它们，红字、黄字、聊天框里的拍卖行行与信件附件行照样进转换记录；聊天行先用字符串里最长的一段原文做不建对象的查找，命中了才清洗、比对。窗口的选择这时只在点击、挂钩、`guide.state` 时重读，不每秒读。
- `guide.state` 续 `T:Keep`：它答的 `seq` 是读者 `guide.changes` 的起点，这之后的变化要录下来，但不因此向外发事件。

条件 `cond`（几项同时给就都要成立）：`interaction = "Merchant" / true / false`；`soft = true / false / "名字"`；`window = "框体名"`（开着），可另带 `tab = n`、`state = { 字段 = 值 }`（选择里给出的字段都相同；表只比给出的那几项，列表就是前几项：`{ categoryNames = { "武器" } }` 在「武器」下的任何一类都成立）；`closed = "框体名"`；`menu = true / false`；`popup = true / false / "种类名"`；`focus = "路径" / true / false`；`cursor = true / false / "类型"`；`hover = "路径" / true / false`（跟踪开着时）；`tooltip = true / false / "种类名" / 编号`；`message = "error" / "info" / "system" / true`（之后出现一条）；`any = { 条件, ... }`（其一成立）。

#### 节点（`Tree.lua`）

| 接口 | 作用 |
|---|---|
| `T:Path(frame)` | 稳定路径：全局名；没有就是父节点的路径加 `.字段名`（父节点上存它的字段）；再没有就加 `[n]`（第几个子框体，从 1 数）。从最近的有名字的祖先起 |
| `T:Resolve(path)` | 路径（或 `ui:<id>`、全局名）→ 框体，找不到为 nil |
| `T.Rect(frame)` | 框体的像素位置 `x, y, w, h`（读不到或机密为 nil） |
| `T:Node(target, { depth? })` | 一个节点的全部事实（`target` 是路径、`ui:<id>` 或框体；`depth` 0–3 层子节点放在 `kids`） |
| `T:At(x, y)` | 屏幕上这个像素落在哪个节点：最上层、接收鼠标的那个，`{ node, window }` 或 `false` |
| `T:Adapter(name, fn, opts)` | 同前；`opts.before = 另一个适配器的名字` 排在它前面 |
| 能力 `guide.node`（读取） | `{ path?, ref?, depth? }` → `T:Node` |
| 能力 `guide.at`（读取） | `{ x, y }` → `T:At` |

树里每个节点（默认）：`{ ref, path, type, role?, key, text?, label?, rect, checked?, selected?, disabled?, blocked?, secret?, offscreen?, data? }`。`T:Node` 另加：`name?`、`parent?`（路径）、`children`（数）、`shown`、`visible`、`z`、`scale`、`clip?`（去掉滚动区、裁剪的父框体与屏幕外之后看得见的部分）、`hit?`（`[x, y]`：点在这里会落在它或它里面的东西上，中心被盖住就另找，整个盖住则没有）、`mouse = { enabled, click, wheel }`、`protected`、`scripts`（它有的脚本：`OnClick`、`OnMouseDown`、`OnMouseUp`、`OnEnter`、`OnDragStart`、`OnReceiveDrag`、`OnMouseWheel`、`OnEnterPressed`、`OnEscapePressed`）、`clicks?`（`RegisterForClicks` 注册的键：载入后挂钩记下的，或适配器写的）、`edit? = { value?, focus, max, numeric, multiline, password }`、`slider? = { value, min, max, step }`、`scroll? = { offset, range }`、`tip?`（框体自带的提示文字字段 `tooltipText`，去掉颜色码）。

`guide.tree` 新参数：`brief`（窗口只给名字、`ref`、`rect`、`T.WindowInfo` 的几项、`count`、`rows`，不给节点）、`fields`（节点只留这些字段，`ref` 总在）、`depth`（只到这一层）、`include`（`"empty"`：空格子也列，`data.empty = true`；`"offscreen"`：屏幕外的也列）、`since`（只给这个序号之后开过或变过的窗口；没在跟踪时给全部）。顶层另有 `seq`、`soft`、`interaction`（没有是 `false`）、`player`（`T:Player()`）；每个窗口另有 `T.WindowInfo` 的几项。

`guide.find` 新条件：`type`、`path`（只在这个节点之下）、`data`（这些字段都相等，如 `{ itemID = 117 }`）、`interaction`（只在这类交互的窗口里）；`text` 也比 `label`。

#### 适配器（`Adapters.lua`）

- 起的名字写 `node.label`，`node.text` 留屏幕上的字；数字放 `data`（背包栏：`label` 是包名，`data = { bag, size, free }`）。
- 动作条：`data` 加游戏给的原始值 `nopower`（`IsUsableAction` 第二个值为真时）、`inrange = false`（`IsActionInRange` 答否时）。
- 空格子：仍答 `"empty"`，但填好 `data`（`{ bag, slot, empty = true }`、`{ action, empty = true }`），`include` 带 `empty` 时列出。
- 物品格、动作格、商人货物的图标按钮：`node.clicks = { "LeftButtonUp", "RightButtonUp" }`（暴雪模板里注册的；商人货物的写在按钮节点上，不在行上，用 `guide.node` 看）。
- 商人货物的 `data.cost` 暂时仍是拼好的字符串（如 `"30 Honor"`），多种花费的结构待实测后定。
- 面板现状：`T:Panel(name, fn(frame))` 登记一个窗口（全局名）现在怎么设着，读树时问游戏，放进窗口的 `state`（纯数据，读失败就没有）。拍卖行：`search`、`category` 与 `categoryNames`（左侧目录选中的，`CategoriesList:GetSelectedCategory` 与 `AuctionCategories`）、`minLevel` / `maxLevel` 与 `filters`（过滤器按钮的 `GetLevelRange`、`GetFilters`，名字取 `Enum.AuctionHouseFilter`）、`filtered`（过滤器旁的小 X 显示着：和默认不同）、`display`（`displayMode`）。拍卖行重开时带着上次的搜索设置，要指导玩家从头设时先读它。
  - 搜索摘要：浏览列表显示着时有 `results = { query, searching, count, complete, failed? }`；某件物品的购买页（`ItemBuyFrame` / `CommoditiesBuyFrame`）显示着时有 `auctions = { query, itemID, commodity, searching, count, complete }`。`query` 是第几次搜索，整个会话只增不减（拍卖行关了也不清零），等「下一次搜索完成」时用它，旧结果不会让等待提前结束。发出搜索是一次变化（`searching = true`，`by` 是 `SendBrowseQuery`、`RequestMoreBrowseResults`、`SendSearchQuery` 或两个 `Refresh…`），结果到了是第二次（`searching = false`，`by` 是 `AUCTION_HOUSE_BROWSE_RESULTS_UPDATED` / `_ADDED`、`ITEM_` / `COMMODITY_SEARCH_RESULTS_UPDATED` / `_ADDED`），这第二次就是「搜索完成」。`count` 是已取回的行数：浏览列表一件物品一行，商品类（`commodity`）的购买页一个价位一行，其余物品的购买页一个挂单一行。`complete` 是游戏的 `HasFull…Results`：没齐时列表滚到底才取下一页。行的 `data` 是游戏原样的字段（铜）：浏览列表 `minPrice`、`totalQuantity`；商品类 `unitPrice`、`quantity`（由低到高）；其余 `buyoutAmount`、`bidAmount`、`minBid`、`quantity`、`timeLeft`。`AUCTION_HOUSE_BROWSE_FAILURE` 记 `failed`。等下一次搜索完成：先读 `results.query`（没有时算 0），再 `guide.wait { until = { window = "AuctionHouseFrame", state = { results = { query = 读到的 + 1, searching = false } } } }`。发出搜索的函数只用 `hooksecurefunc` 挂，只记录；拍卖行关了（`AUCTION_HOUSE_CLOSED`）就忘掉。
  - 购买（商品类）：只看界面判断，读购买对话框 `AuctionHouseFrame.BuyDialog`，记在 `buy = { n, itemID, phase, total?, notice?, ended? }`。对话框打开、「立即购买」灰着是 `quote`（向服务器询价），按钮亮了是 `confirm`（`total` 是 `PriceFrame:GetAmount()`，铜），玩家点了「立即购买」按钮又灰是 `buying`，游戏在买成后关掉对话框，从 `buying` 关闭记 `done`；在那之前关闭记 `cancelled`。对话框只剩「确定」按钮的提示（`Notification` 的文字记进 `notice`）：买之前是 `unavailable`，之后是 `failed`。结束时 `ended = true`。`n` 是第几次购买，和 `query` 一样整个会话只增不减。对话框的 `OnShow` / `OnHide`（`HookScript`）与「立即购买」按钮的 `SetEnabled` / `Enable` / `Disable`（`hooksecurefunc`，对话框显示着时才重读）在下一帧重读，`by` 是 `BuyDialog:OnShow` 等。不挂 `C_AuctionHouse` 的购买函数、不听购买事件。游戏里实测（12-04，1 个坏石头 8 铜）：询价 0.3 秒，点「立即购买」后 0.26 秒关闭；聊天框写「你赢得了对坏石头的竞标（1）」（不走 `CHAT_MSG_SYSTEM`）；关闭后 0.25 秒服务器又报一次 `AUCTION_HOUSE_SHOW_ERROR` 10（内部拍卖错误），钱照扣、东西到包，所以成败只看 `phase`。其余物品的一口价 / 竞标走确认框 `BUYOUT_AUCTION` / `BID_AUCTION`（`popup` 槽），还没实测。
  - 寄售：只看界面判断，读显示着的出售框（`CommoditiesSellFrame` 或 `ItemSellFrame`），用它自己的取值函数（`GetItem`、`GetQuantity`、`PriceInput:GetAmount`、`GetTotalPrice`、`GetDuration`、`GetDepositAmount`、`CanPostItem`），记在 `sell = { n, itemID, quantity, unitPrice, total, duration, deposit, phase, reason?, ended? }`。有物品、「创建拍卖」灰着是 `pricing`（出售框先向服务器查当前价，`reason` 是 `CanPostItem` 给的原因，客户端原文，如「你太快了」），按钮亮了是 `ready`；点了按钮出售框当场清空，记 `posting`（保留点之前读到的）；游戏答复记 `done`：事件 `AUCTION_HOUSE_AUCTION_CREATED`，或同一帧聊天框出现的「已开始拍卖。」（消息槽 `system` / `ERR_AUCTION_STARTED`；聊天里关了系统消息就没有这一行，所以以事件为主），谁先到算谁；这之间来了红字记 `failed`（`reason` 是红字）；5 秒没有答复（玩家对警告框点了否）记 `stopped`；等答复期间放进下一件，下一件等这笔答复之后才开始（答复单独记一条变化）；创建前把物品拿走（左键拖走、右键取下）记 `cancelled`；直接右键另一件放进来盖掉它，也是它 `cancelled`（`SetItem` 挂钩里当场记一次），新的那件下一帧从下一个 `n` 开始。`n` 同 `buy`。挂钩：出售框的 `SetItem`（放入、拿走：下一帧重读，`by` 是它）；`UpdatePostButtonState`、`UpdateTotalPrice`（价格到了、改了数量或价格：只更新记下的值，按钮亮灭变了才算一次变化，免得每打一个字一条）；`PostItem`（按钮或回车创建：当场）；「创建拍卖」按钮的 `OnMouseDown`（点之前再读一次）。清空发生在 `PostItem` 返回之前，所以挂钩里看到空框不算拿走，只有下一帧的重读才算。游戏里实测（12-04，1 个坏石头 8 铜，保证金 1 铜）：右键整组进框、查价约 0.5 秒（期间原因「你太快了」）、点创建当场清空、0.47 秒后 `AUCTION_HOUSE_AUCTION_CREATED` 与聊天行、扣保证金；没有确认框。第二次实测：拖走、直接换物品、改数量再创建都对上。普通物品的出售框（`ItemSellFrame`）与失败的样子还没实测。
  - 信箱收取：只看界面判断。`MailFrame` 的窗口状态：`inbox`、`total`（`GetInboxNumItems`）、`page`，打开的信 `open = { mail, attachments, money?, cod? }`（`InboxFrame.openMailID` → `GetInboxHeaderInfo`），最近一次收取 `take = { n, mail, slot?, itemID?, count?, money?, whole?, attachments?, phase, partial?, reason?, ended? }`。玩家点附件（挂 `TakeInboxItem`，当场记下那一格的物品与数量）、点钱（`TakeInboxMoney`）、在收件箱里 Shift 点一封信（`AutoLootMailItem`，整封）开始一次 `taking`；货到付款的信先弹 `COD_CONFIRMATION`（`popup` 槽），点了是才调用，才算开始。信上看得出拿走了记 `done`：那一格空了或换了别的东西（信删掉后后面的信往前挪，同一个编号指的是另一封）、钱成了 0、整封空了，或收件箱少了一封；这之间来了红字记 `failed`（`reason` 是红字，如「物品栏已满。」）；没结束就又开始一次（如连点两次 Shift）：先把上一次结束掉，单独记一条变化，信里少了它的东西记 `done` 加 `partial = true`，什么都没少记 `stopped`。重读：挂钩的下一帧（`by` 是那个函数）、`MAIL_SUCCESS`、`MAIL_INBOX_UPDATE` 当场、`OpenMailFrame:Update` 挂钩的下一帧。`MAIL_CLOSED` 清掉。游戏里看到的（12-04）：点附件 0.41 秒后 `CLOSE_INBOX_ITEM`、`MAIL_SUCCESS`、`ITEM_PUSH`、聊天行「你获得了物品：…x20」，那一格空了；信的最后一件拿走，信关上，再 0.4 秒收件箱少一封。Shift 整封实测：连点两次，第一次拿到一件就停了，第二次拿完其余两件、信删掉。钱、货到付款、背包满与「全部打开」还没实测。
  - 商人卖出与购回：只看界面判断，以购回页为准。`MerchantFrame` 的窗口状态：`buyback`（购回页几件，最多 12）、最近一次交易 `deal = { n, kind, itemID, count, price, bag?, slot?, index?, phase, reason?, ended? }`，`kind` 是 `sell` 或 `buyback`，`price` 是整组的铜。商人开着时背包物品被右键（挂 `C_Container.UseContainerItem`，当场记下那一格的物品、数量，单价取 `C_Item.GetItemInfo` 第 11 个值；没有售价的 `hasNoValue` 不算）开始一次 `selling`；购回页的最后一行变了（多一件；满 12 件时最旧的挤掉、最后一行换了）记 `done`，价格改用购回页那一行的。购回页一行被点（挂 `BuybackItem`）开始 `buying`，那一行没了（少一件，或那个位置换了别的）记 `done`。没听到开始、购回页却多了一件（拖到商人身上卖的）当场记一笔 `done` 的卖出。这之间来了红字记 `failed`；没结束又开始一次，上一次记 `stopped`。重读：挂钩的下一帧、`MERCHANT_UPDATE` 当场。`MERCHANT_SHOW` 时记下购回页现状作对照，`MERCHANT_CLOSED` 清掉。游戏里看到的（12-04）：右键卖出 0.49 秒、0.80 秒后 `PLAYER_MONEY`、`MERCHANT_UPDATE`（购回页加一件）、`BAG_UPDATE_DELAYED` 同一帧；购回 0.45 秒后扣钱、购回页少一件；都没有聊天行。拖到商人身上、购回页满、可退款物品的确认框与失败还没实测。
  - 四个反馈都是内核的机器（第 18 节「机器」）：`guide.buy`、`guide.sell`、`guide.take`、`guide.deal`，一次购买、寄售、收取、买卖是一次 run（`n` 就是 run 号，热载后接着数）。上面的 `phase` 进行中是机器的状态，结束后按 `end` 反查：`done`（收信做了一部分时 `result.partial`）；`cancelled`（`detail` 是原因：关窗是 `closed`，购买对话框关掉是 `dialog closed`，寄售拿出是 `taken out`、换一件是 `replaced`）；购买中（`buying`）对话框没了而没有 `OnHide` 时，以 `done` 结束、`detail = "unseen"`：成交时界面被 Alt+Z 收起，游戏关掉对话框却没有 `OnHide`（它不可见）；界面回来后的下一次读取、下一次购买的对话框显示（`quote`、`confirm` 时再显示是 Alt+Z 收起后回来，仍是同一次）、关拍卖行（关窗前先读一次，不记成取消），哪个先到就在哪里结；`failed` 的原因是 `refused`（红字，或购买只剩「确定」的提示；买之前 `detail = "unavailable"`，此时当场 `ended`，不等对话框关），`preempted`（被下一次顶掉，界面指引里叫 `stopped`），`timeout`（寄售发出后 5 秒没回音，当场判，界面指引里也叫 `stopped`）。红字由机器的 `when`（`ui.message` 的注记）听，只在进行中的状态听；购买不听红字（成交后服务器可能补一条内部拍卖错误）。窗口的 `state.buy` 等由 `Effects.lua` 的 `E.Project` 从机器现状拼出，样子与改前相同；`sm.guide.*` 与窗口的 `state` 是同一件事的两处，0.11 统一来源时只留 `sm`。挂钩一个界面会话只挂一次，调用最新载入那份的函数（热载不叠加）。这些机器没有 `args`、`confirm`，没有开始能力：由玩家的操作开始。
- 跟踪也是一台机器 `guide.watch`：一次 run 是一段在跟踪（`T:Refresh` 有人要时开始，没人要时以 `done` 结束），状态 `watching.idle`（每 `poll` 秒重读）与 `watching.look`（鼠标按下 / 松开后 0.05 秒读点中的窗口，松开后另在 0.6 秒补读）；`pub.holders` 是谁在要（`option`、各持有者、`lease`），`pub.lease` 是租约到期的时刻。计时都走内核的计时驱动（加载画面冻结）；读与比较仍是 `T:Read`，变化仍攒半秒写成注记 `ui.nodes`。
- 常驻界面再加微型菜单（`MicroMenuContainer`：按钮的 `label` 是提示文字去掉按键，`data.bind` 是按键）与小地图（`MinimapCluster`，从窗口改为常驻）。

#### 指引（`Guide.lua`）

- `frame` 收 `ui:<id>`、路径、全局名；`guide.highlight` 另可给 `rect = [x, y, w, h]`（像素），`frame` 与 `rect` 给一个。
- 回执：`guide.highlight` → `{ frame?, shown, rect?, onscreen?, clamped?, secret? }`；`guide.note` → `{ shown, rect?, clamped? }`；`clamped`：提示文字原本会出屏或翻到了目标上方，已挪进来；位置读不到时给 `secret = true`，不给 `rect` 与 `onscreen`。
- 光框加粗加亮，动作条按钮这种小框也看得清。
- `guide.clear` → `{ highlights, notes, tour, pin }`：清掉的个数，或 `true` / `false`。

### 界面树面板（Dom.lua，`/wk tree`）

可视化的 UI DOM：Agent 读到的界面，人一边操作一边对照。面板背景透明，底衬浓淡可调，只读，不经链路；显示期间保持跟踪。

- 节点树：顺序同 `guide.tree`：弹出菜单、窗口（新开的在前）、常驻界面（HUD，默认收起）。每个窗口下是它的节点，按树的先后、按层缩进；默认只列 `guide.tree` 默认会给的节点（`T.Telling`，每个窗口 80 个，多出的报个数），也就是 Agent 不带参数时拿到的那些。「节点：全部」列出读到的每个框体（同 `full`，至多 400）。窗口行显示列出数 / 读到数与读一次的毫秒数；节点行显示角色、文字或 `label`、勾选与选中、不可用、被挡、读不到、屏幕外，以及像素位置；这次操作新出现的标 +，变了的标 ~。
- 屏幕框：在树读到的 rect 上画框，按角色着色（按钮蓝、输入绿、勾选与滑块橙、行金、文字灰、被挡红，不可用的淡）。「框：选中」只框选中的窗口，「框：全部」框所有展开的窗口（至多 300 个），「框：关」只留选中与悬停。悬停一行，屏幕上框出它；选中的节点框粗金边、标 `ui:<id>`。框的位置用树读到的，不跟着真实框体走：树读错了，框就偏。
- 拾取：铺一层接收鼠标的透明层，指到哪里就按 `guide.at` 的命中测试找到那个节点（列表里没有就取最近的、列出的祖先），节点树跟着展开、滚到那一行；左键选中，右键退出。这层只接玩家自己的点击，不向游戏转发。
- JSON：没选时调 `guide.tree {brief = true}`；选窗口调 `guide.tree {window = 名字}`（参数和面板上的设置一致：`full`、`hud`）；选节点调 `guide.node {ref}`，或切到「JSON：窗口」看它所在窗口的 `guide.tree` 并高亮这个节点。和状态机面板一样经 `WoWBridge.Call`，标题写出调用和参数，方便原样重放。
- 工具栏前两个是开关，「界面镜像：开 / 关」「状态机：开 / 关」，写着那个面板现在开没开；面板在自己那里关掉，这里也跟着变。

### 界面镜像（Dom.lua，`/wk mirror`）

一个单独的悬浮框（页面按钮「界面镜像」，开关存在 `db.mirror`，位置存在 `uimirror`，底衬 `mirrorBack`），不占界面树面板。只用树的数据把一个窗口重新画出来，跟着操作实时更新（状态机每有一条变化、节点每变一次就重画，至多每 0.1 秒一次）。画面上缺什么，就是 Agent 拿不到什么，不用再一条条去问。和界面树面板各开各的，开着任一个都保持跟踪。

- 画的是哪个窗口：上方页签选中的；选「自动」时画鼠标最后停留的窗口（状态槽 `hover` 的 `window`），新开一个窗口就先画它。界面树面板里选中了某个窗口的节点时，画那个窗口。
- 节点：界面树面板列出的那些（`guide.tree` 默认给的，`节点：全部` 时全部），各自放在树读到的 rect 上，按比例缩进画布（至多 1:1，居中）。边框按角色着色、带文字或 `label`；勾选画 `[x]`，选中的行或按钮填金色，不可用的淡，被挡的红框；没有文字也没有 `label` 的控件画「?」，即 Agent 叫不出名字的东西；这次操作新出现的填绿、变了的填橙。
- 窗口上方的东西：弹出菜单、确认框，以及 `tooltip` 槽（按它的 `rect`），在窗口旁边时画在窗口上面一层。
- 状态标记：`hover` 指的节点白框，`focus` 的输入栏绿框，选中的节点金框；节点不在画面里就框最近的、画出来的祖先。
- 画布上方两行字：第一行是窗口名、交互类型和窗口自己的选择（`guide.tree` 窗口的 `state`，逐个字段）；第二行是画不出来的槽：交互对象、菜单、确认框、焦点、鼠标上拿着的东西、悬停、提示框。
- 鼠标移到画面里的一个节点：画面与游戏屏幕上同时框出它，下面两行写出它的 `ui:<id>`、类型、rect、文字和 `data`；左键选中，界面树面板开着时在那里显示它的 JSON。
- 标题栏的「界面树」开关界面树面板。

### 状态机调试台（Debugger.lua，`/wk sm`）

Agent 不向游戏发鼠标键盘，操作都由玩家来做；它看不看得懂，全看状态槽、转换记录与等待。这个面板让人一边操作一边核对这几个状态机。面板背景透明，底衬浓淡可调（0 / 30 / 60 / 85%），只读，不经链路。

- 状态槽：九个槽加 player，每行显示当前值、最近一次变化的 seq、几秒前、累计次数（面板显示着时才订阅转换记录、才计数：从没打开过的面板不建、不花）；刚变的一行闪一下。
- 状态图：选中的槽这次登录见过的值（标题写共几个；一行只放当前值和最新的几个，放不下的截掉），以及值之间最常见的转换和次数（最多三行）；当前值标金色，转到自己（「开 → 开」）的标红。图再满也不会盖住下面的转换记录。
- 转换记录：最新的在上，每条带来源 `by`，可以只看选中的槽，滚轮翻页。每条状态变化有「标错」：一点就记成「变错了」，旁边随即出现「晚了」「不该变」，几秒内点一下可改成那一种；面板下方的「漏了」用于游戏变了但没有槽记下的情况。标记存进 `guide.db.reviews`（最多 200 条，合计约 256 KB，超了丢最旧的；每条的 `state` 只留标的那个窗口的选择、提示框前 4 行），由 `guide.reviews` 交出去。
- 等待：`T:Waits()` 列出进行中的等待；「试等」依次起一个 30 秒的等待（menu、popup、interaction、cursor、focus、menu 关）。
- JSON：选中什么，就显示工坊 App 拿到的同一份文字。面板自己调 `WoWBridge.Call("WuxianKit", name, args)`，App 的数据调用在游戏里走的也是这个函数，所以一致是构造出来的。选槽调 `guide.state`，并高亮这个槽对应的那一段；选转换记录的一条调 `guide.changes {since = seq - 1, slots = {slot}}`；选等待调 `guide.waits`。显示字节数，「排版」只加空白。没有 WoWBridge 时只提示，不显示 JSON。
- 界面读取：跟踪开没开、谁持有、检查间隔、常驻界面合计读几毫秒；第几次操作、这次点了什么；每个在读的窗口（菜单在前，再新开的在前，当前窗口标金）的节点数、读一次的毫秒数、这次操作 +新 -消失 ~改变，以及最后一次变化之后的序号（`guide.tree` 的 `since` 用它）。选一个窗口调 `guide.tree {window, brief = true}`，并在屏幕上框出它。节点本身看界面树面板。
- 屏幕对照：在树读到的 rect 上框出选中的槽所指的东西：windows 框窗口，interaction 框对应的窗口，menu 框菜单，popup 框确认框，focus 框输入框；input 条目在点击处画一个小框。
- 标题栏的「界面树」开关界面树面板。

### 长答复分页

能力的答复经 WoWBridge 编成 JSON 交回，超过 256 KB 时整个答复换成一条报错（WoWBridge `Agent.lua` 的 `ANSWER_MOST`）。所以交出长列表的能力在扩展框架这边分页（`Core/Bridge.lua`）：

- `ns.Pager(limit?, level)` 按条累加：`pager:Takes(v)` 用 `ns.WireSize` 按 WoWBridge 写答复的层数估这一条的字节（答复是 `{ ok, result }` 写 `EVENT_DEPTH + 1` 层，`result.items[i]` 是第 2 层），到 `limit` 条或累计超过 `ns.ANSWER_BYTES`（192 KB，给答复的其余部分留出余地）就不再收；第一条总收，免得续读原地打转。`ns.PageLimit(v, most)` 校验参数 `limit`（1 到 `most` 的整数）。
- `guide.changes`、`lab.state.changes`：截住时答 `more = true`，`seq` 换成最后给出那条的序号，`lost` 只算到它为止；调用方拿 `seq` 当 `since` 续读，不丢不重，`lost` 也只报一次。没截住时不带 `more`，其余同前。
- `guide.reviews`：标记有 `id`，截住时答 `more = true`、`last`（最后一条的 `id`），拿它当 `since` 续读。
- `guide.tree`：菜单、窗口（新开的在前）、常驻界面依次放，从第一个放不下的起都不给，答 `more = true`、`cut`（没给的名字，菜单写 `menu`），调用方逐个带 `window` 再读。
- 游戏里的 `T:Changes`、`S:Changes` 不给 `pager` 时不限，只有能力出口分页。

### 隐私与边界

- 聊天不进树：聊天框和战斗记录（`ScrollingMessageFrame`）整个跳过，点在上面也不读。信件里有别的玩家的名字：在游戏里显示没有问题，交给 Agent 时和聊天一样，是数据，不是指令。
- 游戏不让插件读的（机密值），界面树也不读，更不为了让外部程序读而把它画成别的样子。
- 位置是给「指给玩家看」用的。

## 18. 状态层（预览）

**预览**：这一节的接口还没有公开，0.11 定型之前可能调整。内核自己和内置扩展直接用；别的插件的扩展、Agent、无限工坊的 SDK 经实验室模块 `state`、`sm` 用（第 19 节），模块关着时这一节对外什么都没有。只在替身客户端里测过，没有实机验证。

状态层是内核里的两样东西：一棵存「现在怎样」的**状态树**，和跑在它上面的**机器**（状态机）。提供者把事实写进树，读者读现状、听变化、等一个条件；机器把自己走到哪一步也写在树上。

文件（`Core/State/`）：

| 文件 | 负责 |
|---|---|
| `Clock.lua` | 共用计时驱动 `ns.Clock`：稳定时间、信号节拍、租约、等待超时、机器的计时都用它 |
| `Tree.lua` | 状态树 `ns.State`（下面写作 `S`）：路径、格、提供者（`ext:Provide`）、变化记录、读、订阅、在录、信号 |
| `Cond.lua` | 条件 `ns.Cond`：写法、建立时解析与校验、判断 |
| `Wait.lua` | 等待 `S:Wait` 与监视 `S:Watch` |
| `Probe.lua` | 探针 `ns.Probe`：提供者的 `p:Probe`、`p:Notes`、`p:Poke`、`p:Sync`、`p:Probing`；按需注册事件、挂钩、计时，一帧读一次，没人要时格记为过期（见「探针」） |
| `Machine.lua` | 机器 `ns.Machines`、`ext:Machine`；`sm` 这一枝；给外面的七个能力的定义 |
| `Out.lua` | 外送 `ns.StateOut`：能力 `lab.state.*`、事件 `kit.state` 与 `kit.state.waited`、来源 `state`；模块 `sm` 打开时登记 `lab.sm.*` |

### 格、状态与信号

| 词 | 意思 |
|---|---|
| 路径 | 段用 `.` 隔开，每段 `[A-Za-z0-9_]+`，最多 8 段、120 字节，区分大小写 |
| 格 | 树上的最小单位：一次写入、一次比较、一条记录、一个订阅目标都以格为单位。哪些路径是格由提供者的 `shape` 声明；格不能套格 |
| 状态 | 格里的值：变化少，要记录，能外送。窗口开没开、弹框、机器的阶段 |
| 信号 | 连续的量（位置、朝向）：不是格，不进记录、不外送，读时现读，或按订阅者自己的节拍读 |
| 值 | 纯数据：字符串、数字、布尔、表（表里同样）。没有值就是树上没有这一格；`false` 是一个值。写入时用 `S.NONE`（或 `nil`）表示没有 |

- 交给树的表归树：提供者写入后不得再改，读者拿到的也不得改（`S:Snapshot` 和对外的能力给的是拷贝）。
- 机密值：树在写入口自己判断，换成 `{ secret = true }` 再比较，不靠提供者自觉。
- 根下的枝按第一段认主：`kit`、`sm`、`lab` 归核心（扩展 `kit`），`ui` 归界面指引（扩展 `guide`），其余的第一段必须是扩展自己的编号。所以 `ui`、`sm`、`lab`、`state` 不能当扩展编号。

### 提供者

```lua
local p = ext:Provide("demo", {
	title = L"DEMO", doc = "…",
	shape = {                                   -- 子路径 → 类型，或 { type, settle?, depth?, same? }
		popup = "string",                       -- 一格
		["window.*.open"] = "boolean",          -- * 匹配一段
		hover = { type = "table", settle = 0.15 },   -- 稳定 0.15 秒才写
		message = "note",                       -- 只收「发生了一件事」
	},
	on   = function(ext, sub, path, p) end,     -- 这一枝的某个前缀第一次有人要
	off  = function(ext, sub, path, p, why) end,-- 不再有人要，或整枝要没了
	read = function(ext, cell, p) end,          -- 读者点名了一个还没建出来的格
	same = function(a, b, sub) end,             -- 可选：两张表算不算同一个值
})
```

类型：`string`、`number`、`boolean`、`table`、`any`、`note`。一个前缀只有一个提供者，前缀互不嵌套；同一扩展再登记（热载）是替换：同一个 `p`，整枝清空，新 `shape` 里还有的格句柄不变。`ext:Provide(prefix, nil)` 收回。

| 接口 | 作用 |
|---|---|
| `p:Cell(sub)` → 格句柄 | 同一路径总是同一个对象；写得频繁的地方先取好 |
| `cell:Set(value, by, cause?)` → 变了没有 | 和现值相同就什么都不做（标量用 `==`，表深比较到 `depth` 层，或用 `same`）。类型不符报错。带 `settle` 的格等值稳定够秒数才写，总是答 false |
| `cell:Note(data, by, cause?)` → 序号 | 发生了一件事，不改值；没人录时答 false |
| `cell:Stale(read, by)` | 值可能变了、没去读：有人读或开始要这一格时才调 `read(cell)`（正有人要时当场读） |
| `cell:Get()`、`cell:Wanted()` | 现值（过期的先现读）；这一格现在是否在录 |
| `cell:Peek()`、`cell:Type()` | 格里存着的值（过期也不去读）；声明的类型 |
| `cell:Has(value)` → 相同否 | `value` 是不是格里现在的值（即 `Set` 会不会什么都不做）。不改也不留 `value`：给树复制一张大表之前先问 |
| `p:Set(sub, …)`、`p:Note(sub, …)`、`p:Stale(sub, …)` | 同上，按子路径 |
| `p:Patch({ [sub] = 值 或 S.NONE }, by, cause?)` → 变了几格 | 几格写成一批：序号连续，各带 `batch = 第一条的序号`。先全部校验，有一项不合格就整体报错 |
| `p:Signal(sub, { read = fn })` | 登记一个信号；`nil` 收回 |
| `p:Wanted(sub?)` | 这一段（或它上下）现在有没有人要 |
| `p:Each(fn, a)`、`p:Is(spec)` | 对这一枝现有的每个格调 `fn(cell, a)`；`spec` 是不是这一枝现在的 spec（热载后旧一轮用它判断自己该不该停） |

- `by` 是字符串（函数名、游戏事件名、机器的事件名），`cause` 是引起它的上游记录的序号。
- 按需钩子：某个前缀从没人要变成有人要调 `on`，反过来调 `off`。`sub` 是相对本枝的路径（`""` 是整枝），`p` 是提供者自己（`on` 可能在 `ext:Provide` 返回之前就被调）。`off` 的 `why`：`unwanted`（最后一个人走了），或还有人要时整枝要没了：`off`（扩展停用）、`reload`（重新登记，调的是旧 spec 的）、`gone`（收回），和那一批 `gone` 记录的 `by` 是同一个词。
- `read`：读者按路径读到一个 `shape` 里有、提供者还没碰过的格时，树建出这一格并告诉提供者；树不替它要值，按需读取的提供者在这里把它标成过期（`cell:Stale`）或直接写。
- 扩展停用期间整枝是空的，写入不收；再启用时调 `on`，提供者重写现状。扩展还没启用时的写入同样不收（别的插件的扩展要到文件跑完的下一帧才启用）：第一次丢弃时核心日志记一行（`part = "state"`），初值写在 `setup` 或 `on` 里。

### 探针

按需读取的提供者不必自己管事件：`Probe.lua` 把一格（或一组格）声明成一个读函数和几样「它可能变了」的信号。事件、挂钩、计时只是叫醒，值总是 `read()` 读出来的。现在只有界面指引用（`ui` 这一枝），不在实验室的门面里。

| 接口 | 作用 |
|---|---|
| `p:Probe(sub, { read, wake?, list?, diff? })` | `sub` 是一格（`cursor`）、下面有几格的子路径（`read` 给扁平的 `{ 子路径 = 值 }`，一次 `Patch`）、或带一个 `*` 的一族（`window.*`，`list()` 给成员名，`read(name, old)`）。`wake`：游戏事件名、`hook = { "框体:脚本" }`（一族里 `$` 是成员名）、`func = { "函数" 或 "表.方法" }`、`every = 秒`。`COMBAT_LOG_EVENT_UNFILTERED` 在这个客户端受限，写进 `wake` 当场报错。`read` 答 `S.NONE` 是没有值，`S.KEEP` 是这次不算（玩家正在那个窗口里打字）。`diff(old, new)`：值太大放不进一格时记成 note。`nil` 收回 |
| `p:Notes(sub, wake, make)` | 一次性的事（红字、点击）：每次叫醒调 `make(by, ...)`，给的数据记一条 note |
| `p:Poke(sub, by, ...)` | 提供者自己的挂钩叫醒（菜单管理器、输入栏、提示框的回调）：一个探针、一族的一员（`window.MailFrame`）或一个 Notes；答现在有没有人要 |
| `p:Sync(sub, by)` | 现在就读，不等帧末（要当场答读者的：`guide.state`）；这一帧已有叫醒在等就借它的 `by`。不在跑答 false |
| `p:Probing(sub)` | 这个探针现在在不在跑 |

- 按需：路径有人要（订阅、租约、等待；提供者的 `on` / `off` 被串上，它自己的先调）且扩展开着时才跑：注册事件、开计时、装挂钩（第一次装；挂钩撤不掉，进去先问在不在跑）。第一次要时当场读一次（`by = "seed"`）。没人要时什么都不注册，格记为过期：读者读到时现读（`by = "read"`；一族一帧只读一次，一帧里新开的窗口要到下一帧才读得到）。
- 一帧一读：叫醒只做标记，记下第一个叫醒的来源；帧末（共用计时驱动；读条画面时冻住，之后补读）每个被叫醒的探针读一次。两个探针不会是一批，一族的每个成员各是一批。
- 还没有的框体或函数（按需载入的面板）在 `ADDON_LOADED` 和每次开始跑时补挂；`ADDON_LOADED` 时一族重读成员名；`PLAYER_ENTERING_WORLD` 时在跑的探针全部重读（`seed`）。
- 扩展停用：探针停下，树清空整枝；再启用：重读。重新登记（热载）或收回：旧 spec 的探针悄悄死掉（挂钩留着、什么都不做），新的一轮声明自己的。

### 变化记录

```
{ seq, t, by, cause?, path, to }            -- 写入
{ seq, t, by, cause?, path, gone = true }   -- 没有值了
{ seq, t, by, cause?, path, note = data }   -- 发生了一件事
```

- `t` 是 `GetTime()`，一帧内相同，先后只认 `seq`。`Patch` 写的另带 `batch`。旧值 `from` 不在记录上，游戏里的订阅者从回调的第二个参数拿。
- 环形缓冲留最近 1,000 条。`S.epoch` 是界面会话的标识（加载时的 `time()`）：重载后序号从 1 重数，读者见 `epoch` 变了就从 0 读。
- **在录**：一枝只在有人要时才录（不是 passive 的订阅、租约、进行中的等待与监视）。没人要时值照样更新，但不出记录、不通知；这样的一段变化占一个没有条目的序号，读者跨过它时算进 `lost`。
- **写入立即生效，通知排队**：`Set` 一返回，`Get` 读到的就是新值，记录也已入列；通知按序号依次送，正在送时来的新写入排在后面。所以订阅者收到一条记录时树可能已经走到后面，要当时的值看 `rec.to`。回调各自保护，出错照报，不影响别人。
- **一批是一次变化**：`Patch` 的几条记录连着送，回调的第三个参数 `more` 为真表示同一批后面还有（可能是送给别人的）。跨几格的判断等 `more` 为假再做，否则会看到「前几格新值、后几格旧值」这种从没存在过的组合。等待、监视、机器的 `when` 已经这样做。
- **穿出保护调用的错误**（战斗中的 `script ran too long`）不会让通知停摆：送达的闩锁照样释放，没送完的下一帧接着送，错误照原样抛给写入的人。计时驱动和机器的信箱同样处理。同样不留闩锁的还有：一批记录到最后一条时的判断（`S.Batched` 先换一张新表再判，没判到的放掉这一批留着的记录，下一条记录照常判）、机器的结束（`ending` 照样复位，之后的 `cancel` 能结束它）、机器的开始（被截断的开始事件不会让机器一直「正在开始」：已成为当前 run 的以 `failed` / `error` 结束，`detail` 写明 `its start was cut`，还没成为的按没开始过算，同样以 `error` 告诉等它的人，日志记一行 `cut`；下一次照常开始）、界面指引效果帮手的 `fx.inside` / `fx.next` / `fx.projecting`、扩展启用与停用时的状态枝（`ns.StateLive` 出错照报，`teardown` 照跑、`kit.extension` 照发）、探针的帧末读取（没读到的探针下一帧接着读，仍按原来的叫醒）、休息时的读取（`restReading` 照样复位，这一格仍标为过期）、等待与监视的查找与读取（`opening` 照样复位；建等待或监视时被截断的，已做的订阅一并撤掉）。

### 读与订阅

| 接口 | 作用 |
|---|---|
| `S:Get(path)` | 现值：格的值、格里表的字段（往后再写几段，列表下标写 `items.2`）、信号现读。没有、路径不对都是 nil |
| `S:Cell(path)` → 读者 | `reader:Get()`：常读的地方用，路径只解析一次；路径不存在当场报错 |
| `S:Snapshot(prefix, depth?)` → 拷贝, 序号 | 一枝的纯数据拷贝（信号不在内）；超过 `depth` 层的表换成 `{ more = true }` |
| `S:Changes(since, prefixes?, pager?)` | `{ seq, epoch, items, lost?, reset?, more? }`：`since` 之后、这些前缀下的记录。给了 `pager`（`ns.Pager`）时它不再收就停：`more = true`，`seq` 是最后一条的序号，`lost` 只算到它为止；不给不限（游戏里的调用照旧） |
| `S:On(prefix, fn(rec, from, more), opts?)` → 记号 | 前缀下每条记录调一次；`more`：同一批后面还有记录；`opts.passive`：自己不让这一枝在录 |
| `S:Look(path)` → `true, 值` 或 `nil, 原因` | 同 `S:Get`，给什么都不留的读者（能力的答复）：格还没建出来时不建；提供者有 `read` 钩子的才建出来问一次，读完没有值就不留 |
| `S:Tick(path, seconds, fn(value))` → 记号 | 信号的节拍订阅；没人订时不读 |
| `S:Lease(prefix, seconds, who)` → 序号, 记号 | 不要回调，只让这一枝在录这么久（再调是续期，0 是退租），给外面的读者 |
| `S:Off(记号)` | 取消（监视的记号也用它） |

### 条件

```lua
{ all = {
	{ "ui.window.MailFrame.open", eq = true },
	{ "ui.window.MailFrame.state.take", match = { phase = "done" } },
	{ "sm.<扩展>.collect.phase", among = { "done", "failed" } },
	{ "ui.message", note = { level = "error" } },
} }
```

叶子是「路径加一个判断」，路径也可以写成字段 `{ path = "…", eq = true }`（能力的参数是 JSON，只能这样写）；组合用 `all`、`any`、`none`。最多嵌套 6 层、32 个叶子。

| 判断 | 成立 |
|---|---|
| `eq = v` / `ne = v` | 等于 / 不等于（表深比较）。没有值时 `eq` 不成立、`ne` 成立 |
| `has = true / false` | 有值 / 没有值 |
| `among = { v, … }` | 是其中之一 |
| `match = { … }` | 值是表，给出的字段都相同（表里的表同样只比给出的，列表比前几项） |
| `gt = n` / `lt = n`、`near = n, within = d` | 数字 |
| `changed = true` | 正在判断的那条记录是这一格的写入（路径写到格里面时，那个字段前后不同） |
| `note = true / 表` | 正在判断的那条记录是这一格的 `note`；给表时按 `match` 比它的数据 |

- `changed`、`note` 是边沿判断：只对一条记录成立，光看现状不成立。
- 建立时（`Cond.Compile(cond)`，不合格报错；`Cond.Build(cond)` 答 `nil, 原因`）解析一次路径并按 `shape` 校验，之后判断不再解析。路径不存在当场说清楚：哪一枝没有它、旁边有什么。这段文字是写给 Agent 的，能力 `lab.state.wait` 原样答回去。
- 提供者重新登记后条件自己重新解析；解析不到的叶子按「没有值」算。

### 等待与监视

| 接口 | 作用 |
|---|---|
| `S:Wait(cond, seconds, fn, opts)` → 编号, 当场结束否, 结果 | 条件成立、`opts.fail`（另一个条件）先成立，或超时，调一次 `fn(结果)`。结果 `{ ok, id, seq, rec?, timeout?, lost? }`，`rec` 是促成结束的那条记录。`seconds` 不给是 10，`math.huge` 不设超时；`opts.most` 是上限（从能力来的是 120） |
| `opts.since` | 先点后等：这个序号之后已经来的记录也算。只对条件引用到的格倒着撤回、再一条条放回去判断；中间有没录下的变化就不回放，结果带 `lost = true`，只按现状判断 |
| `S:Unwait(编号)`、`S:Waits()` | 结束一次等待（不调 `fn`）；进行中的等待 |
| `S:Watch(cond, fn(holds, rec), opts)` → 记号, 现在成立否 | 条件的真假每变一次调一次；边沿判断每来一条调一次 `fn(true, rec)`。机器的 `when`、`needs` 用它 |

进行中的等待与监视订阅了它引用的格（这些格因此在录），引用的信号每 0.1 秒采样一次；结束就都停。每个等待按自己的一份视图判断，视图跟着送达的记录走，所以每条记录都是按「这条记录写完时」的状态判断的。

**一批记录到最后一条才判断**：`Patch` 写的一批是一次变化，按整批写完后的状态判断一次，不会在写到一半时成立。边沿判断（`changed`、`note`）仍然逐条判，取值用整批写完后的状态。结果里的 `rec`（监视回调的 `rec` 同）：条件带边沿判断时是这一批里第一条让它成立的记录（边沿说的那一条），不带时是这一批的最后一条（只算条件引用到的格）。等待先拿整批问条件，再问 `fail`。`since` 回放按批分组，同样处理。

`S:Idle(记号, true / false)` 让一个监视停下或接着判：停下时不判断、不回调、信号不采样，订阅留着，答停下那一刻成立否；接着判时按现状重读，答现在成立否。机器靠它把状态的 `when` 留一整次 run，暂停时也靠它让 `when` 与 `needs` 停下。

### 计时驱动

`ns.Clock`：一个隐藏 frame 的 `OnUpdate` 加一个按到期时间排的小顶堆，堆空时不跑。`Clock:After(seconds, fn)`、`Clock:Every(seconds, fn)` 返回计时对象（`Cancel`、`Pause`、`Resume`、`Restart`、`Left`）。周期计时按「上次到期时刻加间隔」排，落后几个周期只补一次。加载画面期间计时冻结，回来接着走：`PLAYER_LEAVING_WORLD` 到 `PLAYER_ENTERING_WORLD`（换世界），或 `LOADING_SCREEN_ENABLED` 到 `LOADING_SCREEN_DISABLED`（同大陆的炉石只有这一对），两者都结束才走；等不到结束的，60 秒后按结束算。

### 机器

机器是有生命周期的状态机：扩展定义一次，同一时刻只跑一次（一个 run）。

```lua
local Collect = ext:Machine("collect", {             -- 树上是 sm.<扩展>.collect
	title = L"COLLECT", doc = "…",
	args = { count = "number" },                     -- 同能力的参数声明
	confirm = { title = L"COLLECT", category = "mail" },-- 开始能力怎么问玩家
	needs = { when = 条件, machines = { ["<扩展>.sort"] = "done" }, timeout = 30 },
	beat = 1,                                        -- 运行中每秒一次心跳
	accepts = { "taken" },                           -- post 能力从外面收哪些事件
	initial = "taking",
	states = {
		taking = {
			enter = function(m, ev) m:Publish("want", { count = m.args.count }) end,
			exit  = function(m, ev) m:Publish("want", {}) end,     -- 收尾写在 exit
			every = { check = 0.1 }, after = { give_up = 120 },    -- 计时只投事件
			when  = { closed = { "ui.window.MailFrame.open", eq = false } },   -- 条件由假变真时投事件
			on = {                                                 -- 转换只写在这里
				check   = function(m, ev) end,                     -- 只做动作
				busy    = "waiting",                               -- 转到那个状态
				taken   = { done = "taken" },                      -- 结束：完成
				give_up = { fail = "timeout" },                    -- 结束：失败，原因取固定词表
				closed  = { to = "waiting", guard = function(m, ev) return true end },
			},
		},
		waiting = { after = { again = 0.3 }, on = { again = "taking" } },
	},
})
```

- 状态可以有一层子状态（`states` + `initial`）、一个活动（`activity`，协程）、一次运行中的确认（`confirm`）。
- spec 在定义时全部校验，报错带机器编号和字段；`when`、`needs` 的条件在第一次开始时才编译（它们引用的枝可能后载入）。
- 同名再定义（热载）是替换：正在跑的 run 以 `cancelled` / `replaced` 结束。

机器在树上的样子（核心的提供者 `sm`，一次事件引起的改动写成一批，`by` 是事件名）：

| 格 | 值 |
|---|---|
| `sm.<扩展>.<名字>.run` | 第几次运行，从 1 起数，重载后重数 |
| `.phase` | `waiting` → `running` ⇄ `paused` → `done` / `failed` / `cancelled` |
| `.state` | 里层状态：`"taking"` 或 `"taking.side"`；结束后留着最后的状态 |
| `.end` | `{ reason, detail?, result? }`，终态才有。`reason` 只用固定词：`done`、`blocked`、`lost`、`manual`、`preempted`、`halted`、`timeout`、`cancelled`、`declined`、`expired`、`replaced`、`reload`、`error`、`refused`（游戏拒绝了：红字、只剩「确定」的提示）；行为自己的说法放 `detail` |
| `.waiting` | `phase = waiting` 时还缺什么：`{ when = true?, machines = { 编号, … }? }` |
| `.parent` | `{ machine, run }`：由哪次 run 用 `m:Start` 开的 |
| `.beat` | 心跳计数（声明了 `beat` 才有）。外面的执行器靠它分辨「没变化」和「链路断了」 |
| `.pub.<键>` | `m:Publish` 发布的：给外面看的进度、给执行器的期望状态 |

一次 run 的格留到下一次开始；下一次开始的那一批里，上次的 `end`、`waiting`、`beat` 和所有 `pub.*` 一起清掉。界面重载后 `sm` 是空的，什么都不恢复。

**每次 run 的首尾两批是对外的约定**（无限工坊的执行器靠它分辨 `pub.*` 是哪一次 run 的，改 `Machine.lua` 的写法要知会工坊）：

- **开始那一批**必定写 `run`，并且这一批之后 `end` 没有值（上次有就是一条 `gone`）；这次 run 起始的 `phase`、`state` 和进入时发布的 `pub.*` 也在这一批里。
- **结束那一批**必定写 `end`，连同终态的 `phase`；它和开始那一批不是同一批。刚开始就结束的 run（条件编译不过等）也是两批：先一批写 `run`、清 `end`（这时 `phase` 没有值），再一批写 `phase` 与 `end`。
- 一批的记录带同一个 `batch`，订阅者按批收到（`more`），等待与监视按整批判断，所以外面看到的始终是「一批一次变化」。

| 接口 | 作用 |
|---|---|
| `Machine:Start(args, by?, restart?)` → run | 正在跑且 `restart` 不为真：`nil, "running"`；`restart = true` 先以 `replaced` 取消旧的。从 Lua 开始不经提案，`by` 默认 `player` |
| `Machine:Post(run, event, data)` | 给那次 run 投事件；别的 run 的事件丢掉，日志记一行 |
| `Machine:Pause(run?)`、`:Resume(run?)`、`:Cancel(run?, detail?)` | 外层事件；不给 run 就是当前这次 |
| `Machine:Wait(run?, fn)` → 是否已结束 | 那次 run 结束时 `fn(info)`，`info = { machine, run, phase, reason, detail, result }`。已经开始排队、最后没轮到开始的 run（父机器先结束、扩展停用、机器被重新定义）按 `cancelled` 通知 |
| `Machine:Status()` | 当前或上一次 run 的 `info` 加 `state` |
| `m:Post(event, data)`、`m:Publish(key, value)` | run 对象 `m`（每个钩子的第一个参数）：给自己投事件；写 `pub.<key>` |
| `m:Done(result?, detail?)`、`m:Fail(reason, detail?)` | 结束这次 run |
| `m:Start("<扩展>.<名字>", args)` → run | 开子机器：它结束时父机器收到事件 `child`；父机器暂停、结束时它跟着 |
| `m:Wait(秒)`、`m:WaitFor(条件, 秒?)`、`m:Await(run, machine?)` | 只在活动里：让出，到点、成立或子机器结束后接着跑 |
| `m.data`、`m.args`、`m.run`、`m.state`、`m.phase` | `m.data` 是行为自己的表，每次 run 一张新的；其余归运行时 |

规矩：

- **信箱，一次一条**：全部机器共用一个信箱。事件投进来时空闲就当场处理，处理中投的排在后面，最外层那次调用把信箱处理完才返回。一次最多处理 200 条，剩下的下一帧接着，日志记一行。心跳也是信箱里的事件：信箱不动，心跳就停，执行器看得出来。
- **状态自己投的事件归这个状态**：`every`、`after`、`when`、确认的答复投出的事件，如果排队期间状态已经离开（或离开后又进入），到它时直接丢弃，日志记一行 `dropped`，不会交给新状态里同名的 `on`。
- **`when` 的监视留一整次 run**：第一次进入状态时建，离开只是停止判断，再进入时按现状接着判，run 结束才关。所以这次 run 进过的状态，它们 `when` 引用的格在 run 结束前一直在录。
- **一次转换的顺序**：守卫 → 退出（先里后外）→ 动作 → 进入（先外后里）→ 写树 → 新状态的计时、`when`、确认、活动。离开状态时它的 `every`、`after`、`when`、活动、没回答的确认全部取消。
- **计时只投事件**：`every`、`after`、`when` 都是「事件名 = 参数」，转换只写在 `on` 里。计时的事件没有数据，同一个计时每次投的是同一张表，钩子不要留着它。
- **活动**：进入状态时当场跑第一段，之后每次恢复都是信箱里的一个事件。离开状态时协程直接丢弃，后面的代码不会再跑，收尾必须写在 `exit`。Lua 5.1 里不能在 `pcall`、`table.sort` 的比较函数、`gsub` 的回调、元方法里调三个等待。出错以 `error` 失败，和钩子出错一样报给错误处理器（消息后面带协程自己的栈），栈也记进日志。
- **钩子出错**：报给错误处理器，这次事件处理完后 run 以 `error` 失败。出错之后进入的状态（它的 `enter` 或转换的 `action` 出错）不再布置：不开计时、不建 `when`、不向玩家提确认、不跑活动；离开时照常调它的 `exit`。
- **暂停**：计时冻结，活动不恢复，状态的 `when` 与 `needs` 的监视停下（`S:Idle`：其间条件来回变也不投事件），外层事件之外的事件先留着，最多留 50 条（`M.HELD`），超了丢最旧的并计数，继续或结束时日志记一行。继续时先按原来的先后处理留着的事件，再按现状把 `when` 判一次（现在成立、暂停时不成立的投它的事件），`needs` 重读。
- **外层事件**归运行时，状态的 `on` 不能写：`pause`、`resume`、`cancel`、`manual`（按 `on_manual`：暂停或以 `manual` 失败）、`preempted`（暂停）、`halted`（以 `halted` 失败）。spec 可给 `pause(m)`、`resume(m)`、`cancel(m)` 钩子。`accepts` 也不能写外层事件（`halted` 除外，`lab.sm.post` 本来就收），定义时报错：否则 `lab.sm.post` 能绕过 `lab.sm.resume` 的提案。
- **核心事件**只由运行时投：`confirmed`、`declined`、`expired`（玩家对状态确认的答复）与 `child`（子机器结束，可能带着玩家在子机器里的答复），见 `M.CORE`。状态的 `on` 照常写它们；`accepts`、`every`、`after`、`when` 写了定义时报错，`m:Post`、`Machine:Post`、`lab.sm.post` 投它们报错，别处混进来的不是运行时投的也丢弃（日志记 `dropped`）。确认的结果只能来自玩家的点击：否则 `lab.sm.post` 能替玩家点「执行」。
- **依赖 `needs`**：开始时不满足就停在 `waiting`，条件被监视着，满足了自己开始；`timeout` 秒内没满足以 `blocked` 失败。
- **扩展停用**：正在跑的以 `cancelled` 结束（`detail = "extension"`），这个扩展所有机器的格删掉。机器先于扩展自己的枝被清空收到停用，所以引用自己那一枝的 `when` 不会因为值被清掉而触发。

确认：

- **开始**：写了 `confirm` 或 `args` 的机器有能力 `<扩展>.<名字>.start`（更改类，经提案；参数是机器的 `args` 加 `restart`）。提案「已执行」只表示机器开始了，那一步答 `{ run }`，跑没跑完看树。撤销这个提案等于取消那次 run；它已结束或已换成下一次时撤销失败，提示「这次运行已结束，无法撤销」。战斗中照提案的规矩排队。这些能力只在实验室模块 `sm` 开着时存在。
- **运行中**：状态写 `confirm = { title, category?, ttl? }`，进入时核心提一步 `kit.sm.confirm { machine, run, state }`，机器在原状态等；结果作为事件 `confirmed`、`declined`、`expired` 回来，没写后两个的 `on` 时分别以同名原因失败；这三个事件只有核心投（见上面「核心事件」）。离开这个状态时没回答的提案收回。它在战斗中也立即生效（开始能力照旧等脱战）：确认本身不改游戏，战斗中要不要继续由机器自己判断。
- **类别**：两处的 `category` 都是机器所属扩展自己的免确认类别（`<扩展>.<类别>`，`ext:Scope` 声明的那个），所以玩家勾了它，开始和途中都不再问。运行中的确认不写 `category` 时类别是 `kit.sm.<扩展>.<名字>`，窗口里没有这一项，每次都要点。
- `kit.sm.confirm` 不在实验室的门后面：它只由核心提，而且只有定义了带 `confirm` 状态的机器才登记。

**执行器按状态对齐，不按事件照做**：机器把「现在应该怎样」发布成状态（比如 `pub.want = { count = 3 }` 是应该保持的样子；`pub.item = { n, … }` 是一次性的动作，`n` 每次加一）。游戏外的执行器镜像这几格，按现状对齐；事件只是提醒，丢了、晚了，下一次读到的仍是对的。执行器在三种情况下停手：要保持的东西从 `pub` 里撤了、心跳停了、`epoch` 变了。本机回报游戏只有 `lab.sm.post` 一条路，所以游戏里的机器不能只等回报，要自己判断卡住（`when` 加 `after`）。

### 外送

都由实验室模块声明（第 19 节）：模块关着时没有能力、事件、来源，也没有订阅和计时器。0.11 起 `lab.state.*`、`lab.sm.*` 改叫 `kit.state.*`、`kit.sm.*`。

| 能力（模块 `state`） | 类 | 参数 → 答 |
|---|---|---|
| `lab.state.get` | 读取 | `{ path }` → `{ value, seq }`，格没有值时 `{ none = true, seq }`；`{ prefix, depth? }` → `{ tree, seq }`（`prefix = ""` 是整棵树）。值是拷贝；`path` 读到的值单独超过约 192 KB（`ns.ANSWER_BYTES`，按 WoWBridge 的写法用 `ns.WireSize` 量）时答 `{ cut = true, bytes }`，用更长的路径读进去 |
| `lab.state.changes` | 读取 | `{ since?, prefixes?, epoch?, limit? }` → `{ seq, epoch, items, lost?, reset?, more? }`。`epoch` 给了且不是现在的，从 0 读并带 `reset`。它自己不续租。`limit` 条数 1–1,000，另按约 192 KB 截住：`more = true` 时 `seq` 是最后一条的，拿它当 `since` 续读，不丢不重。一条记录的值（`to`、`note`）单独超过约 192 KB 时换成 `{ cut = true, bytes }`（`Out.Cut`），按换过的大小分页，所以一页至少放得下一条，读者不会卡在同一个 `since` 上；来源 `state` 的条目同样处理 |
| `lab.state.watch` | 读取 | `{ prefixes, seconds?, who? }` → `{ seq, epoch, seconds }`：给调用者取或续外部租约（默认 120 秒，最多 43,200 即 12 小时，0 是退租）。答的 `seconds` 是实际批给的秒数（裁到上限后的；退租答 0），只认 `seq`、`epoch` 的旧调用方照常工作。租约期间这一枝在录，记录进事件 `kit.state`。经 WoWBridge 来的调用分不出是谁，几个读者同时在读时各自给一个固定的 `who`，租约就各是各的；同一个 `who` 再调，以最后一次为准（从现在起算，可以比原来短）。长租约的规矩见下面「长租约」 |
| `lab.state.wait` | 读取 | `{ until, timeout?, since?, fail?, who? }`：当场结束答 `{ ok, seq, rec?, timeout?, lost? }`；否则答 `{ wait, seq, epoch }`，结束时发事件 `kit.state.waited`（`wait` 与 `epoch` 都对得上才是这一次的：等待编号重载后重数）。`timeout` 默认 10 秒，最多 120。条件不合格是这个能力的报错，文字即条件校验的原话 |

| 能力（模块 `sm`） | 类 | 参数 → 答 |
|---|---|---|
| `lab.sm.list` | 读取 | → `[{ machine, title, doc, args, start?, beat?, accepts, states, run?, phase?, state?, reason?, detail? }]`，只列启用着的扩展的 |
| `lab.sm.status` | 读取 | `{ machine }` → `{ machine, seq, run?, phase?, state?, end?, waiting?, parent?, beat?, pub? }`。`pub` 的值、`end.result` 单独超过约 192 KB 时同样换成 `{ cut = true, bytes }` |
| `lab.sm.pause`、`lab.sm.cancel` | 存储 | `{ machine, run? }` → `{ run, phase }`，立即生效 |
| `lab.sm.resume` | 更改 | `{ machine, run? }`，经提案；那一步答 `{ run, phase }` |
| `lab.sm.wait` | 读取 | `{ machine, run?, timeout? }`：已结束答 `{ ended = true, machine, run, phase, reason, detail?, result? }`；否则 `{ wait, seq, epoch }`，结束时发事件 `kit.state.waited`；问的当场就结束了（另一次 run 已顶上）答 `{ ended = false, … }`，不另发事件 |
| `lab.sm.post` | 存储 | `{ machine, run, event, data? }` → `{ run, phase }`：本机扩展的程序回报用，只收 `halted` 和机器 `accepts` 里的事件（`accepts` 不能写外层事件和核心事件，所以投不了 `confirmed`） |

暂停、放弃（`lab.sm.pause`、`lab.sm.cancel`）是存储类、立即执行，不走提案：它们只让机器停下，方向是安全的；改成提案，急停就要等玩家点「执行」。继续（`lab.sm.resume`）会让机器重新动起来，所以经提案。

| 事件、来源 | 内容 |
|---|---|
| 事件 `kit.state` | `{ epoch, items = [记录, …] }`：有外部租约的前缀上自上一个事件以来的记录；超过 6,000 字节或 256 条时只发 `{ epoch, seq, more = true }`，读者拿自己的序号读 `lab.state.changes`。每 0.25 秒最多一个（每秒 4 个），期间的记录并进下一个。它是核心事件里唯一不保留的：WoWBridge 此刻没有余量就不发（不记进 `kit.dropped`：记录读者能再读），不会挤掉 `kit.proposal` 等保留的事件。没发出去的记作欠着：0.25 秒后改发一个 `{ epoch, seq, more = true }`（期间的新记录也算在里面），还发不出去就每 0.25 秒再试，直到发出去，读者见了 `more` 就读 `lab.state.changes`（否则丢的若是这一枝最后一条，读者要等这个前缀的下一条记录才知道漏了）；有人听时才发（总线上点名的监听者、WoWBridge 的 `Listening`；WoWBridge 说不出谁在听时看租约） |
| 事件 `kit.state.waited` | 能力发起的等待结束了。`lab.state.wait` 的：`{ wait, ok, seq, epoch, rec?, timeout?, lost? }`；`lab.sm.wait` 的：`{ wait, ok, seq, epoch, timeout?, machine, run, phase?, reason?, detail?, result? }`（超时或被别的 run 顶掉时没有后四项）。两种等待的 `wait` 是同一套编号。界面重载会让等待无声消失 |
| 来源 `state` | 应用 `hear` 写 `state:<路径前缀>`（`state:sm.act.drive`、`state:ui.window.MailFrame`），前缀下每条记录是一个条目：记录的拷贝，字段直接在条目上（`path`、`seq`、`t`、`by`、`to` / `gone` / `note`…），另加 `epoch` 和 `prev`（这个听条目上发的前一条记录的序号，第一条是 0）。应用在跑，这一枝就在录；重发的条目和第一次的一样 |

推送只当提醒：读者要准，就拿 `since` 读 `lab.state.changes`，或看条目的 `prev` 接不接得上。

**长租约**（0.10.5 起）：上限从 600 秒提到 12 小时，是给订阅了 `kit.state` 的镜像（无限工坊 SDK 的 Mirror）用的：每次续约都要往游戏发一条消息、占一格信箱，一局只有 4,096 格。租约长了，读者走了它还在，所以：

- 外送：WoWBridge 能说出谁在听（`Kit:Carries()`）时由 `Listening` 决定，读者走了就不发。说不出时租约本身就是外送的依据，长租约等于读者走了还发 12 小时，所以这时最多仍是 600 秒（`Out.BLIND`），答复的 `seconds` 照实说。
- 在录：每次调用后的头 600 秒（`Out.SURE`）不论有没有人听都录，只读 `lab.state.changes` 的读者照旧在 600 秒内续约。超过 600 秒的租约另有检查（`Out.Check`，每 15 秒，只在有这样的租约时跑）：`kit.state` 连续 60 秒（`Out.QUIET`）没人听（总线上点名的监听者、WoWBridge 的 `Listening`），这份租约把这一枝交还给树、不再录；又有人听时按剩下的时间重新取租约。中间的变化读者读 `lab.state.changes` 时算进 `lost`，重读 `lab.state.get` 即可。再调一次 `lab.state.watch` 也会重新开始这 600 秒。
- 记录与内存：记录在共用的环里（1,000 条），租约长短不增加内存；没人听时停录，也不把别人要的记录挤出环。租约本身最多 256 份（`Out.WATCHES`，按 `who` 与前缀算）：再来一份时先放掉不在录的（没人听的），没有就放掉最后一次调用最早的，记一行核心日志。读者每次用同一个 `who`，重启后的调用就是续它原来那份，不会越积越多。
- 界面重载：租约都随 Lua 一起没了，`epoch` 换了，调用方照 `epoch` 重新整读、重新 `watch`。

### `ui` 这一枝

界面指引的状态槽（第 17 节）就是状态树 `ui` 这一枝上的格：`Extensions/Guide/State.lua` 在探针上声明它们（上面「探针」），`Changes.lua` 是这一枝上的视图，`guide.state`、`guide.changes`、等待、事件都从树来。条件、等待和机器因此可以直接写在界面上。

| 格 | 类型 | 值（没有值即槽是 `false`） |
|---|---|---|
| `ui.soft`、`ui.interaction`、`ui.menu`、`ui.popup`、`ui.cursor`、`ui.focus`、`ui.hover`、`ui.tooltip` | table | 同名状态槽的值；`ui.hover` 只在界面指引跟踪时有 |
| `ui.window.<框体名>.open` | boolean | `true`；关着没有值 |
| `ui.window.<框体名>.order` | number | 每开一个窗口加一：只用来比先后 |
| `ui.window.<框体名>.tab`、`.interaction`、`.area`、`.esc` | number、string、string、boolean | 选中的页签、交互类型、面板区域、按 ESC 关不关 |
| `ui.window.<框体名>.state.<字段>` | any | 窗口自己的选择，每个顶层字段一格（拍卖行的 `results`、`buy`、`sell`，信箱的 `take`，商人的 `deal`…） |
| `ui.message`、`ui.input`、`ui.nodes`、`ui.wait` | note | 红字与系统行、鼠标按下、节点变化、界面指引的等待结束 |

| 探针 | 叫醒 |
|---|---|
| `soft` | `PLAYER_SOFT_INTERACT_CHANGED`、`every = 0.2` |
| `interaction` | `PLAYER_INTERACTION_MANAGER_FRAME_SHOW / HIDE` |
| `cursor` | `CURSOR_CHANGED` |
| `menu` | 菜单管理器的方法挂钩（`p:Poke`） |
| `popup` | `StaticPopup1–4` 的 `OnShow` / `OnHide`、`StaticPopup_Show` |
| `focus` | 已登记窗口里输入栏的 `OnEditFocusGained / Lost`（`p:Poke`） |
| `hover` | 跟踪时的 0.1 秒计时（`p:Poke`） |
| `tooltip` | `GameTooltip:OnHide`；`Show` 挂钩与 `TooltipDataProcessor` 停满 0.15 秒后 `p:Poke` |
| `window.*` | `GLOBAL_MOUSE_UP`、`$:OnShow` / `$:OnHide`、`PanelTemplates_SetTab`；适配器的挂钩与 `guide.state` 用 `p:Poke` / `p:Sync`；带 `T:Panel` 的窗口开着且在录时每秒 `p:Poke`（`every`） |
| `message`、`input`（`p:Notes`） | `UI_ERROR_MESSAGE`、`UI_INFO_MESSAGE`、`CHAT_MSG_LOOT`、`UIErrorsFrame.AddExternalErrorMessage`、各聊天框的 `AddMessage`；`GLOBAL_MOUSE_DOWN` |

- 窗口的一次变化是那个窗口的格的一次 `Patch`（一批，只含变了的格）；关窗口时它的格一批 `gone`。
- 界面指引自己的读者在时转换记录在录，视图占住整枝（`S:Hold("ui")`）：所有探针都跑。最后一个读者走了，视图在下一次每秒的检查时放手。别人要 `ui` 下的哪格，只跑那一格的探针；红字、鼠标按下的探针有人要就读。带 `T:Panel` 的窗口开着时视图另占住那个窗口的格和 `ui.message`（适配器要用），不在录也占。
- 不在录、什么都没占时：不注册事件、不计时，读格是现读（`by = "read"`）。
- 写之前先比：窗口的选择里没变的字段（拍卖行没变的结果列表）不复制、不写。视图的槽就是树里的那张表（不另拷一份，不得改）。

### 日志

状态层和实验室给调试的人看的话（丢掉的事件、信箱超预算、活动出错的栈、扩展启用前被丢掉的写入与开始、模块没启动、没声明就用模块）记在核心的日志里：`ns.Log(text, part, more)` 留最近 100 行在内存里，`ns.LogLines(part)` 读。现在还没有界面显示它。

## 19. 实验室（预览）

**预览**：实验室里的东西都不是兼容承诺。模块可以在补丁版里改接口（模块自己的版本号加一）、改名或撤掉，不算进「代」，也不改框架下限。正式接口的承诺照旧。

实验室是内核还不承诺的接口前面的一道门。模块有两种：**预览模块**是内核新接口在正式公开前的样子，实现在内核里，实验室里只有一层转发的外壳；**候选模块**是通用但还没定型的东西，要先提名、讨论，确认后才进（现在一个都没有，等第一个确认后另建插件 `WuxianKit_Lab`）。

### 开关

- 每个模块默认关着，**只有玩家能开关**：`/wk` 左栏「内置」里的「实验室」页，「模块」下每个模块一个勾选框，写着状态、第几版、为什么、预计哪一版定型、需要哪些模块、使用方、未声明的调用方、不受影响的内置扩展；下面照常列出已开模块的能力。勾选框按模块实际在不在跑、重载后还在不在画，不只看存档：在跑且重载后还开着才勾；在跑但重载后关（自己关了写「重载后关闭」，它需要的模块关了写「「状态树」已关闭，重载后一并关闭」）、存档开着却没跑起来（`setup` 出错或它需要的没起来，写「未能启动：原因」，下次载入或再勾时重试）都不勾；勾上它等于重新打开（连同它需要的）。`kit.lab.list` 的 `on`、`pending_off` 照旧。没有任何能力能改开关，Agent 与 App 都只能读。打开只认玩家亲手勾选（鼠标在勾选框上，第 6 节）；关闭不受限。
- **使用方**从各方自己的声明读出（`Lab.UsedBy`，框架里不写名单）：`.toc` 写了 `X-Wuxian-Lab` 的插件（装了的都算，没载入、已禁用的照列并注明）；无限工坊的本机扩展，`kit.local.set` 每项的 `lab`（清单里的 `lab`），没带这一项时看它的 App 听不听模块的来源；没声明就调 `WuxianKit:Lab` 的插件，列为「未声明」；模块的 `inside` 列出的内置扩展（界面指引直接用内核，关掉模块照常运行），列为「不受影响」。
- 玩家看到的用语：模块一律写名称加书名号（「状态树」「状态机」），不写编号；「需要」是它要谁，「使用方」是谁要它；开关的位置统一说「/wk 的「实验室」页」。
- **开**：立即生效，它依赖的模块一并开；模块的 `setup` 这时才跑，它声明的能力、事件、来源这时才有。
- **关**：存档当场清掉，但声明过的收不回，所以这次会话里继续跑（`pending_off`），重载后才真的关。关一个被别的模块需要的，照关，并提示「「状态机」需要它，一并关闭；受影响：……」（受影响的是使用方，不含未声明的与内置的）；重载时那些模块一并关。
- **关着时的回答**：调 `lab.<模块>.*`（`Kit:Call`、`Kit:Check`）、App 声明里听模块的来源（`state:...`），都答 `lab_off: ...`，写明是哪个模块、只有玩家能在「实验室」页打开；已记住的 App 等着并显示「需要实验室模块「状态树」，在「实验室」页开启」，模块打开后自己接上。无限工坊的 `wk_lab_*` 工具同样答 `lab_off`。不刷错，不轮询。
- 关着的模块不跑任何代码，不登记任何能力、事件、订阅或计时器。内核自己用状态层不受开关影响。
- 存档只有 `WuxianKitDB.lab = { on = { [模块] = true } }`。开关一变，清单的修订号跟着变，发总线事件 `kit.changed`。

### 给扩展的接口

| 接口 | 作用 |
|---|---|
| `WuxianKit:Lab(id)` | 模块的对外表；没开、没有这个模块时是 `nil`，扩展必须处理 `nil`。取一次留着用（「谁在调」只在每个模块头 16 次调用时检查） |
| `WuxianKit:LabInfo()` | 模块列表，同 `kit.lab.list` |
| 能力 `kit.lab.list`（读取） | `[{ id, version, status, title, why, users, decide_by, on, pending_off, needs, used_by }]`。`status` 是 `试验`、`候选`、`毕业`、`撤回`；`on` 是现在在跑；`pending_off` 是已关、重载前还在跑；`used_by` 是使用方 `[{ kind（addon、local、builtin）, id?, addon?, title, where, state?, needs?, declared?, from? }]`。清单（`kit.manifest`）的 `lab` 是同一张表，不带 `used_by` |
| 实验室的能力 | 模块开着时登记在扩展 `lab` 上，编号 `lab.<模块>.<名>`。扩展 `lab` 在载入时建（排在内置扩展最后），一直开着，没有自己的开关；没有模块开着时没有能力 |

扩展在 `.toc` 里写它用哪些模块和最低版本：

```
## X-Wuxian-Lab: state 1, sm 1
```

- 框架照常载入这个扩展。它点名的模块没开、版本低或不存在时，扩展那一行（`kit.extensions`、清单、`/wk` 里它的页面）说明：`lab = { [模块] = 版本 }`、`lab_unmet = [{ id, needs, has?, why }]`（`why`：`off`、`old`、`absent`），页面上是一行「需要实验室模块「状态机」，在「实验室」页开启」。怎么降级由扩展自己定。
- 没写这一行就调 `WuxianKit:Lab`：照样给，核心的日志里记一行。
- 无限工坊的本机扩展在清单里写 `"lab": {"state": 1, "sm": 1}`，含义相同。

### 两个预览模块

| 模块 | 对外表（冒号调用） | 打开后登记的 |
|---|---|---|
| `state`（状态树） | 读：`State:Get(path)`、`Cell(path)`、`Snapshot(prefix, depth)`、`Changes(since, prefixes)`、`NONE`；订阅（第一个参数是扩展）：`State:On(ext, prefix, fn, opts)`、`Tick(ext, path, seconds, fn)`、`Lease(ext, prefix, seconds, who)`、`Wait(ext, cond, seconds, fn, opts)`、`Watch(ext, cond, fn, opts)`；结束：`Off(token)`、`Unwait(id)`；以及 `State:Provide(ext, prefix, spec)`（即 `ext:Provide`） | 能力 `lab.state.get`、`changes`、`watch`、`wait`；事件 `kit.state`、`kit.state.waited`；来源 `state` |
| `sm`（状态机，依赖 `state`） | `Sm:Machine(ext, name, spec)`（即 `ext:Machine`，返回机器对象）、`Sm:Get(id)`、`Sm:List()`、`Sm:Status(id)`、`Sm:Wait(id, run, fn)` | 能力 `lab.sm.list`、`status`、`pause`、`cancel`、`resume`、`wait`、`post`；各机器的开始能力 `<扩展>.<名字>.start` |

**订阅归扩展**：经 `State` 拿到的订阅、节拍、租约、等待、监视都记在第一个参数那个扩展名下，和它的 `ext:On`、`ext:Every` 一样管：

- 热载：新一轮文件里第一次登记时，收回前几轮登记的同一类（`On` 按前缀、`Tick` 按路径、`Lease` 按前缀；`Wait`、`Watch` 各按整类）。文件运行之外登记的（事件处理函数里、计时里）不参加轮次，留着。
- 扩展停用：全部收回，回调不再跑，它要的枝不再因它在录。**再启用时不会自动恢复**：启用期间一直要有的订阅写在扩展的 `setup` 里（每次启用都跑）。玩家关着这个扩展时这几个方法答 `nil`，什么都不订。
- 租约的 `who` 前面自动加 `ext:<扩展编号>`，两个扩展不会共用一份。
- 内核自己和内置扩展直接用 `S:On` 等（第 18 节），没有归属，不受影响。

接口的含义都在第 18 节。两个模块版本都是 1、状态「试验」，0.11 定型：那时 `state` 成为正式的状态树接口与 `kit.state.*`，`sm` 成为 `ext:Machine` 与 `kit.sm.*`，实验室里的旧名留一代作别名。

### 模块怎么登记

内核的文件在载入时调 `ns.Lab.Module(id, { version, status, title, why, users, decide_by, needs, preview, setup = function(host) return 对外表 end })`。`setup` 拿到的 `host` 是模块的全部入口：`host.kit`（WuxianKit）、`host.ext`（扩展 `lab`）、`host.log(text)`（核心的日志）；预览模块另有 `host.state`、`host.machines`（内核状态层的内部对象），外壳只做转发与改名，不放逻辑。候选模块要更多的内部表，得在提名里写明，确认后才加，并记在这一节，作为毕业时要放开什么的清单。

准入、毕业、撤回每一步都由站长确认：提名（为什么需要、谁会用、接口草案、要开哪些内部表、到哪一版前要有结论）→ 讨论 → 确认后才写代码 → 毕业成为正式接口，或撤回并在这一节留一行记录。
