-- 生成，勿手改：python tools/codex_secrets.py <data/secrets.json>（无限图鉴的解谜与彩蛋，track_ids）
-- 图鉴 (Codex): what the extension asks the game about each character, for the site's 解谜与彩蛋. stamp: the
-- site's data build the list is from; q: quests done; i: items had (bags, bank, worn, or a toy, mount or pet).
local codex = WuxianKit:Extension("codex")
codex.secrets = {
	stamp = "1.60.1.71139",
	q = { 82062 },
	i = { 221315, 276631, 281356, 281358 },
}
