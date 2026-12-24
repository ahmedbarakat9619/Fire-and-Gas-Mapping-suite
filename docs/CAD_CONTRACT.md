# Contract of the CAD engine (v7.7)

What an asset library, a Detect3D exporter or a new Studio UI can rely on. Nothing here needs a change of the engine.

## 1. Geometry (`fgsuite.core.cad_convert.Item`)

Local metres; the exact transform to the drawing is `Session.cad_settings().transform()` (`to_local`, `to_drawing`).

| Field | Meaning |
|---|---|
| `id`, `name`, `cls`, `layer`, `group`, `parent`, `mode` | identity; `mode`: solid, stack, raise, hole |
| `kind` | `prism`, `vcyl`, `hcyl`, `sphere`, `pipe`, `run`, `valve`; reference only: `ref` (line), `mark` (point) |
| `pts`, `holes` | outline (counter-clockwise, no repeated end point) and its openings |
| `ctrl` | the outline with arcs: `[x, y, bulge of the side after it]`; empty = straight sides. `pts` is always the flattened form |
| `path`, `od`, `bend` | centre line `[x, y, z]` of `run` and `ref` |
| `z0`, `z1` / `z` | bottom and top / centre level |
| `include`, `candidate`, `lock`, `occlude` | exported, only proposed, protected, blocks the view |

`ref` and `mark` are never exported and never block a sight line. `Session.bridges` = `[[x0, y0, x1, y1], ...]`, gaps closed by
the user; the DXF is not changed.

## 2. Asset types (`fgsuite.core.type_registry`)

```python
from fgsuite.core.type_registry import REGISTRY, AssetType

def build(geom, p):            # geom: {"pts", "closed"} or {"circle": [x, y, r]}; p: values of the parameters
    ...
    return [Item(id="", name="", kind="vcyl", cls="vessel", ...)]     # ids are given by the caller

REGISTRY.register(AssetType("separator", "Separator", build, accepts=("closed", "circle"), group="Vessels",
                            params=[{"k": "h", "label": "Height", "d": 3.0, "t": "len"}]))
```

`t`: `len`, `int`, `text` or `[[value, label], ...]`. The type then appears in the *Convert to* panel with preview and undo.
`build` raises `ValueError("reason")` when a line cannot become the shape; the other selected lines are still converted.

### Library types (`fgsuite.core.asset_library`, `asset_builders`, `assets`)

A library type is one `_t(...)` line in `asset_library.py` (key, labels EN / AR, category, placement, occlusion, Box Point class,
parameters) and one builder function in `asset_builders.py`. The builder draws with a kit (`k.box, k.tube, k.revolve, k.prism,
k.outline, k.line, k.leak`); plan, 3DFACE, Box Point, coverage and leak points all come from that one shape. The item keeps
`asset`, `params`, position, `rot`, `flip`, `occ`, `policy`; the shape is compiled when it is needed and cached.

| Field | Values |
|---|---|
| `place` | `point`, `axis` (two ends), `path` (a line), `area` (an outline) |
| `occ` | `solid`, `porous` (semi-open), `pass` (reference only), `null` (null-zone) |
| `policy` of a semi-open item | `simplified` (real steel), `solid`, `exclude`; empty = the choice in Export |
| `box` | `box` (one exact box), `parts` (one box per part), `mesh` (needs the 3DFACE; the box is the AABB), `none` |
| state of a leak source | `pending`, `confirmed`, `rejected`; only `confirmed` reaches the study |

Presets: `fgsuite/core/presets.json` (shipped) and `<workdir>/presets.json` (the user's own).

## 3. Commands (`fgsuite.core.edit_ops`)

`run(session, op, ids, params) -> {items, removed, select, message}`; `ValueError` = refused, nothing changed.
`trim extend break join fillet chamfer offset array align distribute cut subtract opening fill split flip close open explode
vertex_set vertex_add vertex_del edge_arc edge_line simplify`

## 4. HTTP routes (`fgsuite.web.geo_api`)

| Route | Body | Answer |
|---|---|---|
| `/api/registry` | | `types, ops, policies, tolerances` |
| `/api/select` | `how`: pick, box, polygon, fence, similar, by_layer, block_of, connected | `stack` or `ids, layers` |
| `/api/convert` | `type, params, ids` (drawing lines), `items` (guide lines, surfaces), `preview` | difference |
| `/api/edit` | `op, ids, params, preview` | difference |
| `/api/doctor`, `/api/doctor/fix` | `tol, max_gap` / `keys` | `findings` / `done, items, bridges` |
| `/api/trace/auto` | `x, y, policy` (inner, shortest, outer), `holes, r, max_gap` | `face, gaps` |
| `/api/trace/gaps` | `max_gap, near, limit` | `gaps: [{a, b, d, kind}]` |
| `/api/trace/path` | `a, b, r, avoid` | `path: {pts, length}` or null, `ready` |

| `/api/asset/create` | `type` or `preset`, `params`, `x, y, z, rot, flip` or `axis` or `path, closed` or `pts, holes`; `on` (pipe id), `stack`, `leaks`, `preview` | difference + `leaks, zones` |
| | also `fit` (take size and angle from the drawn symbol), `need` (refuse where there is no pipe or symbol), `fixed_z` | |
| `/api/asset/fit` | `id`, `a, b` (middles of its two ends), `w` (across), `params`, `preview` | difference |
| `/api/smart/pick` | `x, y, r, policy, max_gap` or `pts, holes` or `circle`; `cls` (empty = auto), `h, z0, stack, cl, cl_fixed, levels, preview`; `fits` (default true: a pipe comes with its valves, flanges and reducers) | difference, or `same` (id already in the model) |
| `/api/trace/pipe` | `x, y, r, levels, fits` | `pipe` with `path, od, nps, gaps, fits` (items of the fittings), or `error` |
| `/api/mesh` | `have`: id -> key of the solids the page holds (GET = none) | `items`: `id, cls, key`, and `tri, open` only for solids that changed |
| `/api/smart/level` | `path, od, cl, cl_fixed` | `z, from, why` |
| `/api/asset/update` | `ids, params` | difference |
| `/api/asset/assign` | `ids, type` (empty = the recognised type) | difference |
| `/api/asset/leaks` | `ids, kinds, fluid, confirmed` | difference + `leaks` |
| `/api/asset/info` | `id` | `info, warnings, points` |
| `/api/presets`, `.../save`, `.../delete`, `.../import`, `.../export` | `ids, name` / `id` / `data` | `presets, path` |
| `/api/export/options` | `units, porous, tess` | `export` |

*Difference* = `{items, removed, order, select, message}`. With `preview` the session is not changed and a refusal is
`{error}` with status 200.

A finding (diagnostic): `{key, code, level: error|warn|info, text, ids, at, value, fix}`; send `key` back to repair it, `"*"`
for all items. Codes: `micro_gap, closed_gaps, open_loop, bridges`; `duplicate, overlap, short_edge, redundant,
winding, stray_z, orphan, hole_outside, crossing`, plus the file report of the import.

### Selected lines to an item (`fgsuite.web.make_api`, `fgsuite.core.group_make`)

`POST /api/make` `{ids, win, type, each, params, at, tag, stream, eq_type, press, temp, replace, leaks, levels, fits, preview}` measures the
selected drawing lines and draws one library item (or one for each of several equal things), or pipes with their fittings. `params` holds
only what the engineer typed: it counts more than what was measured. `win` is the window that was drawn; lines that only pass through it
are left out of the size. The answer is that of a command (`items`, `removed`, `leaks`, `message`) with `read`: `types` (suggestions with
`conf` and `why`), `tag`, `params`, `got` (names of the measured ones), `at`, `parts`, `over` (items already there), `out`. `press` (barg)
and `temp` (deg C) of an item are its own ones in the study; `null` = those of its fluid.

## 5. The page (`window.FG` in `/draw`)

| Member | Use |
|---|---|
| `FG.registerTool(name, def)` | `{lbl, n or min, opts, items(points), guide, icon, group, key}`; adds the button, the options and the live preview; the items it returns are one undo step |
| `FG.setTool(name)`, `FG.state()` | `{state, tool}`; states Idle, Armed, Active, Preview, Editing |
| `FG.command(label, route, body)`, `FG.edit(op, params, ids)` | run on the server, merge, one undo step |
| `FG.preview(body)`, `FG.previewOff()` | live ghost in 2D and 3D |
| `FG.addItems(list, label)`, `FG.items()` | add / read items |
| `FG.selection.items() / lines() / set(ids, lines)` | selected items and drawing lines |
| `FG.history` | command stack: `mark, record, transact, undo, redo, labels` |
| `FG.types()`, `FG.refreshTypes()`, `FG.doctor()` | registry and diagnostics |
| `FG.library` | `place(type)`, `preset(id)`, `assign(ids, type)`, `update(params)`, `types()` |
| `FG.core` | pure geometry (`geo`), numbers (`num`), `PathDraft`, `CommandStack`, `ToolMachine`; runs in node too |
| `FG.on(event, fn)` | `tool {from, to, tool}`, `history {type, label}`, `selection {items, lines}`, `model {items}`, `command {label, items, removed}`, `bridges {n}` |

### Interface modules (order of loading: ..., `JS_WS`, `JS_VIEW`, `JS_SHELL`, `JS_MAKE`, `JS_SIMPLE`)

| Module | Holds |
|---|---|
| `page_view.py` | drawing layers (`draw()` all, `drawTop()` overlay only), cached DXF picture, `setHover(id, from)`, `ping(x, y, z)`, `hid(item)`, display modes `setDisp`, camera `camPreset`, section `secTo`, Z slice `zsSet` |
| `page_shell.py` | tool rail `RG` / `railAdd(group, name)`, panels `sideTab(name)`, tree, proposals, tables `openTab(name)`, layouts `layout(name)`, `notify(text, {kind, actions})`, `askBar(text, ok)` (a promise), aliases `ALIAS` |

`FG.registerTool` with `group` puts the button in the rail group whose title starts with that word (Trace, Draw, Structures,
Equipment, Piping, Modify, Leak, Measure). A new alias is one entry in `ALIAS`: `XY: ['tool', 'Label']` or `XY: [function, 'Label']`.
Extra routes: `GET /api/box` (all Box Point rows, item id first) and `POST /api/select {how: "run", ids, plan}` (connected run; `plan` = whatever the levels).

## 6. Tolerances (`fgsuite.core.tolerances`)

`WORLD` in metres (snap 0.01, gap 0.05, gap_search 1.0, curve 0.002, simplify 0.005, ...), `SCREEN` in CSS pixels (pick 8, snap 12,
grab 9, close 10, polar 9, track 7, click 4), `LIMITS` for time and size guards. The page receives the same numbers.

## 7. Keys

| Key | Command | Key | Command |
|---|---|---|---|
| `V` / `Shift+G` | select / item from drawing lines | `X` / `Shift+X` | trim / extend |
| `P` `W` `E` | pick inside, walk edge, closed entity | `U` / `Shift+U` | undo / chamfer |
| `L` `A` | polyline, arc | `O` or `Y` | offset |
| `G` `R` `C` `B` `H` | polygon, rectangle, circle, wall, drum | `J` | join / merge |
| `T` `Q` `K` | trace pipe, pipe route, centre line | `M` / `Shift+C` | move / copy |
| `Tab` | next item under the cursor / next number box | `Shift+M` | mirror |
| `Esc` | cancel the step, then leave the tool | `Ctrl+K` / `?` | all commands / all keys |
| `F3` `F8` `F9` `F10` | snap, ortho, grid, polar | `Ctrl+Z` / `Ctrl+Y` | undo / redo |
