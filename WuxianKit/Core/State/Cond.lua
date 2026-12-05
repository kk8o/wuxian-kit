-- Conditions: a judgement over the state tree, shared by the waits and watches (Wait.lua) and the machines' when and
-- needs. ns.Cond; not a public interface yet (as the state tree).
--
-- A condition is plain data:
--   { "ui.window.MailFrame.open", eq = true }          a test of one cell or signal (a leaf): its path, then one test.
--                                                       { path = "...", eq = true } is the same (what JSON can say)
--   { all = { cond, ... } }, { any = { cond, ... } }   every one of them holds, one of them does
--   { none = cond }                                     it does not hold
-- The path may go on into a cell's table (ui.window.MailFrame.state.take.phase; a list's place: items.2).
-- The tests:
--   eq = v, ne = v          the value is v, is not v (tables compared through). A cell with no value is not v
--   has = true / false      there is a value, there is none
--   among = { v, ... }      the value is one of them
--   match = { ... }         the value is a table that has these fields with these values: only the fields given are
--                           compared, tables in them the same way, so a list is compared by its first items
--   gt = n, lt = n          the value is a number above n, below n
--   near = n, within = d    the value is a number no further than d from n (for the signals)
--   changed = true          a record that is judged wrote this cell or took its value (on a path into the cell: and
--                           the value there is another than before)
--   note = true / { ... }   a record that is judged is a note at this cell (a table: the note's data has these fields,
--                           as match)
-- changed and note are edge tests: they hold only by the record that is being judged (c:Holds(view, rec, from)), never
-- by the state alone. A wait or a watch judges each record that comes to the cells of its condition.
--
--   Cond.Compile(cond) -> c         checked against the providers' shapes and looked up once; an error says what is
--                                   wrong in words written for an agent (a path that names nothing: what is next to
--                                   it). A compiled condition given again is itself. Cond.Build(cond) -> c, or nil, why
--   c:Holds(view, rec, from)        whether it holds: by the tree as it is, or with view laid over it (cell path ->
--                                   value, S.NONE: no value; a signal's path -> its last sample), judging rec (from:
--                                   the cell's value before it). Nothing is parsed here: the leaves hold their cells
--   c:Paths()                       the cells it depends on, by path (a leaf whose path names nothing now: that path);
--                                   they do as prefixes (S:On, S:Hold, S:Lost). The list is c's own: not to be changed
--   c:Signals()                     the signals it depends on, by path
--   c.cond, c.edge, c.leaves        its source (a copy), whether it has an edge test, the leaves
-- A provider registered anew, a signal come or gone (S.gen): the leaves are looked up again, by the next Holds, Paths
-- or Signals. A leaf whose path names nothing then has no value (it is not an error once compiled).
-- Everything hangs on tables (as Tree.lua).
local _, ns = ...
local S = ns.State

local Cond = {
	DEPTH = 6,                   -- how deep conditions nest
	LEAVES = 32,                 -- tests in one condition
	NEXT = 12,                   -- paths named in "next to it"
	COPY = 24,                   -- levels of tables a source is copied through
	TESTS = { "eq", "ne", "has", "among", "match", "gt", "lt", "near", "changed", "note" },
	IS = {}, EDGE = { changed = true, note = true }, JOINS = { all = true, any = true, none = true },
	WORDS = "eq, ne, has, among, match, gt, lt, near (with within), changed, note",
	SHAPE = "a condition is a table: a test of one cell such as { \"ui.popup\", has = true }, or all = { conditions }, "
		.. "any = { conditions }, none = condition",
	Test = {},
}
ns.Cond = Cond
for _, name in ipairs(Cond.TESTS) do Cond.IS[name] = true end

local C = {}
C.__index = C
Cond.meta = C

------------------------------------------------------------------------------------------------------------------------
-- values

-- a value as a message names it
function Cond.Show(v)
	local t = type(v)
	if t == "string" then return ("%q (a string)"):format(#v > 40 and v:sub(1, 40) .. "..." or v) end
	if t == "number" then return ("%s (a number)"):format(tostring(v)) end
	if t == "boolean" then return tostring(v) end
	if t == "table" then return "a table" end
	return "a " .. t
end

-- nil when v is plain data (strings, numbers, booleans, tables of them), else what it is
function Cond.Plain(v, depth)
	local t = type(v)
	if t == "string" or t == "number" or t == "boolean" then return end
	if t ~= "table" then return "a " .. t end
	if depth > S.DEPTH then return "a table deeper than " .. S.DEPTH .. " levels" end
	for k, x in pairs(v) do
		if type(k) ~= "string" and type(k) ~= "number" then return "a table with a key that is a " .. type(k) end
		local bad = Cond.Plain(x, depth + 1)
		if bad then return bad end
	end
end

-- a value inside a table: the segments one by one ("2": a list's place too)
function Cond.Into(v, rest)
	for i = 1, #rest do
		if type(v) ~= "table" then return nil end
		local k = rest[i]
		local x = v[k]
		if x == nil then
			local index = tonumber(k)
			if index then x = v[index] end
		end
		v = x
	end
	return v
end

function Cond.Eq(a, b)
	if a == b then return true end
	return type(a) == "table" and type(b) == "table" and S.Same(a, b, S.DEPTH)
end

-- the value has what want asks: a table by the fields given (a list: its first ones), anything else by ==
function Cond.Match(value, want)
	if type(want) ~= "table" then return value == want end
	if type(value) ~= "table" then return false end
	for k, v in pairs(want) do
		if not Cond.Match(value[k], v) then return false end
	end
	return true
end

------------------------------------------------------------------------------------------------------------------------
-- judging

-- the value a leaf tests: the view's when it has the cell (the signal), else the tree's
function Cond.Value(leaf, view)
	local key = leaf.cell
	if not key then return nil end                      -- (its path names nothing now)
	local v
	if view then v = view[key] end
	if v == nil then
		local node = leaf.node
		if node.dead then return nil end
		v = S.Read(node, nil, leaf.kind)
	elseif v == S.NONE then
		return nil
	end
	if leaf.rest then return Cond.Into(v, leaf.rest) end
	return v
end

function Cond.Test.eq(leaf, v) return Cond.Eq(v, leaf.want) end
function Cond.Test.ne(leaf, v) return not Cond.Eq(v, leaf.want) end
function Cond.Test.has(leaf, v) return (v ~= nil) == leaf.want end
function Cond.Test.among(leaf, v)
	local list = leaf.want
	for i = 1, #list do
		if Cond.Eq(v, list[i]) then return true end
	end
	return false
end
function Cond.Test.match(leaf, v) return Cond.Match(v, leaf.want) end
function Cond.Test.gt(leaf, v) return type(v) == "number" and v > leaf.want end
function Cond.Test.lt(leaf, v) return type(v) == "number" and v < leaf.want end
function Cond.Test.near(leaf, v) return type(v) == "number" and math.abs(v - leaf.want) <= leaf.within end

-- an edge test: by the record judged only
function Cond.Edge(leaf, rec, from)
	if not rec or rec.path ~= leaf.cell then return false end
	local note = rec.note
	if leaf.test == "note" then
		if note == nil then return false end
		return leaf.want == true or Cond.Match(note, leaf.want)
	end
	if note ~= nil then return false end
	local rest = leaf.rest
	if not rest then return true end
	return not Cond.Eq(Cond.Into(from, rest), Cond.Into(rec.to, rest))
end

function Cond.Eval(n, view, rec, from)
	local op = n.op
	if op == "leaf" then
		if n.edge then return Cond.Edge(n, rec, from) end
		return Cond.Test[n.test](n, Cond.Value(n, view))
	elseif op == "all" then
		for i = 1, #n do
			if not Cond.Eval(n[i], view, rec, from) then return false end
		end
		return true
	elseif op == "any" then
		for i = 1, #n do
			if Cond.Eval(n[i], view, rec, from) then return true end
		end
		return false
	end
	return not Cond.Eval(n[1], view, rec, from)
end

------------------------------------------------------------------------------------------------------------------------
-- compiling

-- why a path names no cell or signal, with what there is next to it
function Cond.Missing(path)
	local segs, err = S.Segs(path)
	if not segs then return err end
	if #segs == 0 then return "a condition's path names a cell or a signal, such as ui.popup" end
	local p, at, prefix
	for i = 1, #segs do
		prefix = prefix and (prefix .. "." .. segs[i]) or segs[i]
		p = S.providers[prefix]
		if p then
			at = i
			break
		end
	end
	if not p then
		local branches = {}
		for i, name in ipairs(S.providerOrder) do branches[i] = name end
		table.sort(branches)
		return ("%s names no cell or signal: no state branch holds it. The branches are: %s"):format(path,
			#branches > 0 and table.concat(branches, ", ") or "none yet")
	end
	-- what the branch has, those first that share the most leading segments with the path
	local found, best = {}, 0
	local function Add(sub, ks, tail)
		local same = 0
		for j = 1, #ks do
			local seg = segs[at + j]
			if not seg or (ks[j] ~= "*" and ks[j] ~= seg) then break end
			same = j
		end
		if same > best then best = same end
		found[#found + 1] = { name = p.dot .. sub .. tail, same = same }
	end
	for _, d in ipairs(p.decls) do Add(d.key, d.segs, d.type == "note" and " (takes notes)" or "") end
	for sub in pairs(p.signals) do Add(sub, S.Segs(sub) or S.EMPTY, " (a signal)") end
	local names, star = {}, false
	for _, f in ipairs(found) do
		if f.same == best then names[#names + 1] = f.name end
	end
	table.sort(names)
	local more = #names - Cond.NEXT
	for i = #names, Cond.NEXT + 1, -1 do names[i] = nil end
	for _, name in ipairs(names) do
		if name:find("*", 1, true) then star = true end
	end
	local list = #names > 0 and table.concat(names, ", ") or "nothing"
	if more > 0 then list = ("%s and %d more"):format(list, more) end
	if star then list = list .. " (* stands for one segment)" end
	if at == #segs then return ("%s is a state branch, not a cell. In it: %s"):format(path, list) end
	return ("%s names no cell or signal: the state branch %s has nothing there. %s: %s"):format(path, p.prefix,
		best > 0 and "Next to it" or "The branch has", list)
end

-- the leaf's cell or signal, looked up: whether its path names one now
function Cond.Bind(leaf)
	local node, rest, kind = S.Resolve(leaf.path)
	if not node then
		leaf.node, leaf.rest, leaf.kind, leaf.cell = nil, nil, nil, nil
		return false
	end
	leaf.node, leaf.rest, leaf.kind, leaf.cell = node, rest, kind, node.path
	return true
end

-- nil when v can be the value of a cell declared t, else the message's words for it
function Cond.Typed(t, v)
	if type(v) == t or (type(v) == "table" and v.secret == true) then return end
	return Cond.Show(v)
end

-- nil when the leaf's test fits what the shape says of its path, else why not
function Cond.Fits(leaf)
	local path, test, want, rest = leaf.path, leaf.test, leaf.want, leaf.rest
	if leaf.kind == "signal" then
		if leaf.edge then
			return ("%s is a signal: a signal is not recorded, so %s never holds; test its value (near with within, gt, "
				.. "lt, eq)"):format(path, test)
		end
		return
	end
	local t = leaf.node.decl.type
	if rest and (t == "string" or t == "number" or t == "boolean" or t == "note") then
		return ("%s: the cell is %s, a %s, which has no fields"):format(path, leaf.cell, t == "note" and "cell that takes notes" or t)
	end
	if test == "note" then
		if rest then return ("%s: a note comes to the cell (%s), not to a field in it"):format(path, leaf.cell) end
		return
	end
	if t == "note" then
		return ("%s takes notes only and has no value: test it with note = true or note = { fields }, not %s"):format(path, test)
	end
	if test == "changed" or test == "has" or rest or t == "any" then return end
	if test == "eq" or test == "ne" then
		local bad = Cond.Typed(t, want)
		if bad then
			return ("%s is a %s: %s = %s %s"):format(path, t, test, bad, test == "eq" and "never holds" or "always holds")
		end
	elseif test == "among" then
		for i = 1, #want do
			local bad = Cond.Typed(t, want[i])
			if bad then return ("%s is a %s: among has %s, which it never is"):format(path, t, bad) end
		end
	elseif test == "match" then
		if t ~= "table" then return ("%s is a %s, not a table: match compares a table's fields; use eq"):format(path, t) end
	elseif t ~= "number" then                             -- gt, lt, near
		return ("%s is a %s, not a number: %s compares numbers"):format(path, t, test)
	end
end

-- nil when a test's value is one it takes, else why not
function Cond.Wants(path, test, want, within)
	local t = type(want)
	if within ~= nil and test ~= "near" then return ("%s: within goes with near (near = n, within = d)"):format(path) end
	if test == "has" then
		if t ~= "boolean" then return ("%s: has is true or false, not %s"):format(path, Cond.Show(want)) end
	elseif test == "changed" then
		if want ~= true then return ("%s: changed is true (none = { path, changed = true } for the other way)"):format(path) end
	elseif test == "note" then
		if want ~= true and t ~= "table" then
			return ("%s: note is true (any note) or a table of the note's fields, not %s"):format(path, Cond.Show(want))
		end
	elseif test == "among" then
		if t ~= "table" or #want == 0 then return ("%s: among is a list of values, at least one"):format(path) end
	elseif test == "match" then
		if t ~= "table" then
			return ("%s: match is a table of the fields to compare, not %s; a whole value: eq"):format(path, Cond.Show(want))
		end
	elseif test == "gt" or test == "lt" then
		if not ns.Finite(want) then return ("%s: %s is a number, not %s"):format(path, test, Cond.Show(want)) end
	elseif test == "near" then
		if not ns.Finite(want) then return ("%s: near is a number, not %s"):format(path, Cond.Show(want)) end
		if not (ns.Finite(within) and within >= 0) then
			return ("%s: near goes with within, a number 0 or more (near = 1.57, within = 0.05)"):format(path)
		end
	end
	local bad = Cond.Plain(want, 1)
	if bad then return ("%s: %s is plain data (strings, numbers, true or false, tables of them), not %s"):format(path, test, bad) end
end

function Cond.At(where, why)
	if where == "" then return why end
	return ("%s: %s"):format(where, why)
end

-- cond as a node of c: { op = "leaf", path, test, want, within, edge, node, rest, kind, cell }, or { op = "all" /
-- "any" / "none", node, ... }; or nil and why not. where: its place in the whole, for the message
function Cond.Node(cond, c, depth, where)
	if type(cond) ~= "table" then return nil, Cond.At(where, ("%s (this is %s)"):format(Cond.SHAPE, Cond.Show(cond))) end
	if depth > Cond.DEPTH then return nil, Cond.At(where, ("conditions nest at most %d deep"):format(Cond.DEPTH)) end
	local join, tests, stray = nil, {}, nil
	for k in pairs(cond) do
		if Cond.JOINS[k] then
			if join then return nil, Cond.At(where, ("%s and %s in one table: one of all, any, none per condition (nest them)"):format(join, k)) end
			join = k
		elseif k ~= 1 and k ~= "path" and k ~= "within" then
			if Cond.IS[k] then tests[#tests + 1] = k else stray = stray or k end
		end
	end
	local path = cond[1]
	if path == nil then path = cond.path end
	if join then
		if path ~= nil or #tests > 0 or stray ~= nil or cond.within ~= nil then
			return nil, Cond.At(where, ("a condition is either a test of one cell ({ path, test }) or %s = ...; this one "
				.. "has both. Put the test into the list"):format(join))
		end
		local node = { op = join }
		local at = where == "" and join or (where .. "." .. join)
		if join == "none" then
			local kid, err = Cond.Node(cond.none, c, depth + 1, at)
			if not kid then return nil, err end
			node[1] = kid
			return node
		end
		local list = cond[join]
		if type(list) ~= "table" or #list == 0 or type(list[1]) ~= "table" then
			return nil, Cond.At(at, ("%s is a list of conditions, at least one, each in its own table: %s = { { path, test }, ... }")
				:format(join, join))
		end
		for k in pairs(list) do
			if type(k) ~= "number" or k < 1 or k > #list or k % 1 ~= 0 then
				return nil, Cond.At(at, ("%s is a list of conditions; it has the key %s"):format(join, ns.Text(k)))
			end
		end
		for i = 1, #list do
			local kid, err = Cond.Node(list[i], c, depth + 1, ("%s[%d]"):format(at, i))
			if not kid then return nil, err end
			node[i] = kid
		end
		return node
	end
	if type(path) ~= "string" then
		if type(cond[1]) == "table" then
			return nil, Cond.At(where, "several conditions are joined by all or any: { all = { cond, cond } }, not a bare list")
		end
		return nil, Cond.At(where, ("%s (this one names no cell: the path comes first, or as path = \"...\")"):format(Cond.SHAPE))
	end
	if cond[1] ~= nil and cond.path ~= nil then return nil, Cond.At(where, ("%s: the path is given twice"):format(path)) end
	if stray ~= nil then
		if type(stray) == "number" then
			return nil, Cond.At(where, ("%s: one path per condition, then its test; several: all = { ... }"):format(path))
		end
		return nil, Cond.At(where, ("%s: no test %s (the tests are %s)"):format(path, ns.Text(stray), Cond.WORDS))
	end
	if #tests == 0 then
		return nil, Cond.At(where, ("%s: the condition has no test: give one of %s"):format(path, Cond.WORDS))
	end
	if #tests > 1 then
		table.sort(tests)
		return nil, Cond.At(where, ("%s: one test per condition, this has %s; join several with all = { ... }")
			:format(path, table.concat(tests, ", ")))
	end
	local test = tests[1]
	local why = Cond.Wants(path, test, cond[test], cond.within)
	if why then return nil, Cond.At(where, why) end
	local leaf = { op = "leaf", path = path, test = test, want = cond[test], within = cond.within, edge = Cond.EDGE[test] }
	if not Cond.Bind(leaf) then return nil, Cond.At(where, Cond.Missing(path)) end
	why = Cond.Fits(leaf)
	if why then return nil, Cond.At(where, why) end
	local n = #c.leaves + 1
	if n > Cond.LEAVES then return nil, ("a condition has at most %d tests"):format(Cond.LEAVES) end
	c.leaves[n] = leaf
	if leaf.edge then c.edge = true end
	return leaf
end

-- what c depends on, from its leaves as they are looked up now
function Cond.Deps(c)
	local paths, signals, seen = {}, {}, {}
	for _, leaf in ipairs(c.leaves) do
		local key, list = leaf.cell or leaf.path, leaf.kind == "signal" and signals or paths
		if not seen[key] then
			seen[key] = true
			list[#list + 1] = key
		end
	end
	c.paths, c.signals, c.gen = paths, signals, S.gen
end

function Cond.Build(cond)
	if getmetatable(cond) == C then return cond end
	if type(cond) ~= "table" then return nil, ("%s (this is %s)"):format(Cond.SHAPE, Cond.Show(cond)) end
	local c = setmetatable({ leaves = {}, edge = false }, C)
	c.cond = S.Copy(cond, Cond.COPY)                    -- (the caller's table may change afterwards)
	local root, err = Cond.Node(c.cond, c, 1, "")
	if not root then return nil, err end
	c.root = root
	Cond.Deps(c)
	return c
end

function Cond.Compile(cond)
	local c, err = Cond.Build(cond)
	if not c then error("condition: " .. err, 2) end
	return c
end

-- the leaves looked up again (a provider came, went or was replaced)
function C:Resolve()
	for _, leaf in ipairs(self.leaves) do Cond.Bind(leaf) end
	Cond.Deps(self)
end

function C:Holds(view, rec, from)
	if self.gen ~= S.gen then self:Resolve() end
	return Cond.Eval(self.root, view, rec, from)
end

function C:Paths()
	if self.gen ~= S.gen then self:Resolve() end
	return self.paths
end

function C:Signals()
	if self.gen ~= S.gen then self:Resolve() end
	return self.signals
end
