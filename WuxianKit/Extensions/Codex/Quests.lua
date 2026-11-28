-- 生成，勿手改：python tools/codex_quests.py <data/inst_quests.json>（无限图鉴的副本任务，track_ids）
-- 图鉴 (Codex): the instance quests (and the quests of their chains) the extension asks the game about each
-- character, for the site's instance pages. stamp: the site's data build the list is from; q: quests done.
local codex = WuxianKit:Extension("codex")
codex.quests = {
	stamp = "1.60.1.71139",
	q = {
		3801, 3802, 3981, 3982, 4001, 4002, 4003, 4004, 4123, 4126,
		4128, 4136, 4182, 4183, 4184, 4185, 4186, 4201, 4223, 4224,
		4241, 4242, 4264, 4282, 4299, 4324, 9015,
	},
}
