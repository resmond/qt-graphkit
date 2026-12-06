# Perspectives: how a graph is shown

Decision: D25 (`decisions.md`). Status: **agreed 2026-12-06**; steps 1 and 2 done the same day.

A **lens** says which nodes matter. A **perspective** says how to show them: what to fetch, how
interested we are in each node, how to arrange the nodes, how to draw them and where to look. It is a
named, parameterized recipe, written in a language that does not depend on the renderer, so a
person or a model can change it in conversation and keep it when it works.

## 1. Why

Code graphs are large and mostly uniform: thousands of functions, classes and files connected
by calls, inheritance, includes and type use. Shown the same way everywhere, they hide what a
question needs. The view should bring forward the few nodes that matter, in a richer form, and
push the rest back as context. It should place nodes so each relationship reads along its own axis,
and let the viewer pivot between relationships to see where they intersect.

The language also has to outlive this view. The same concepts fit a 3D scene (Coin3D), a CAD
model's own scene and a CNC preview. So it speaks in **channels** and **coordinates**, and each
renderer maps them to what it can draw.

## 2. The six parts

| Part | Holds | Example |
|---|---|---|
| **Selection** | a named query with parameters, a lens, the **focus** | callers of a method within 3 calls; focus on one class |
| **Interest** | a score per node from the focus, grouped into **interest tiers** | focus, context, background |
| **Arrangement** | a dimension bound to each spatial axis; one position (x, y, z) per node; **relation planes** | y = module, x = rank along type use, z = rank along calls |
| **Channels** | rules that set each node's and edge's form, marks and emphasis | focus tier as cards; background as faint dots |
| **Camera** | target, orientation with named **viewpoints**, projection, zoom | face-on to the calls plane; oblique 30° |
| **Trail** | the operations of a session, in order; a trail's end state is saved as a perspective | "push module Gui back", then "pivot to calls" |

### Selection
A named query (as in the source's mapping) with its parameters, optionally intersected with a
lens. The focus is a few nodes: the selection itself, a picked node or a cluster.

### Interest
Each shown node gets a score:
- graph distance from the focus, along the edge families the perspective names;
- membership of lenses;
- structural measures such as centrality or churn, when the graph has them.

Scores are grouped into tiers: first a fixed three (focus, context, background), later
continuous. Tiers drive the channels and the depth cues.

### Arrangement
Each spatial axis is bound to one dimension:
- **rank** along an edge family (call depth, inheritance depth, include depth);
- **band** by a property (module, directory, type);
- **measure** (a number on the node);
- **time** (first or last commit).

A node has one position (x, y, z). Each pair of axes spans a **relation plane**, where the edge
family that set those axes reads best. Example: with y = module, x = rank along type use and
z = rank along calls, looking face-on at x-y shows type use, and a 90° pivot about y shows the calls
of the same nodes. Oblique, both show, and the nodes that matter in both gather near the focus.

Later arrangement kinds: a fan of planes around the focus (each relation family with its own
2D layout, like pages around a spine), radial, and force-directed.

### Channels

**Node form**, the level of detail:
1. **dot** (position only);
2. **name**;
3. **name and type**;
4. **card**: the name plus a chosen key-value list of properties;
5. **expanded**: a container with its sub-nodes (a class with its members, a module with its files);
6. **aggregate**: many nodes drawn as one, with a count.

**Node marks:** fill, border and text colour; font (family, size, weight); icon or glyph; shape;
badges (counts, tags, review state); size, which may come from a measure.

**Node emphasis:** opacity, desaturation, scale. Depth cues come from these and the camera.

**Edges:** line style, width (may come from a weight), colour, label, arrow, bundling, and form
(drawn, summarised between aggregates, hidden). An edge between tiers fades with its farther
end.

Rules match on tier, node or edge type, lens, relation plane or properties, and set channels.
Later rules override earlier ones.

### Camera
- **Target**: the point the camera orbits, usually the focus.
- **Orientation**, with named **viewpoints**.
- **Projection**: orthographic or perspective.
- **Zoom.**
- **Moves**: **pivot** (orbit the target), **fly to** (a node or cluster), **next viewpoint**.

### Trail
Every operation of the view tool surface is recorded with its arguments, in order, with the
selection it ran against. A trail can be replayed, cut short, or ended by saving its state as a
perspective with a name and tags.

## 3. The core describes, renderers draw

- **graphkit-core** (no UI toolkit) holds the perspective format, validation and parameters,
  interest scoring, arrangements (`layered_layout` grows axes and a third coordinate), the trail,
  and the view tool surface.
- It produces a **resolved perspective**: plain data with the camera, each node's position and
  tier, and every channel value.
- A **renderer** declares its capabilities and draws. For a channel it lacks, it falls back:
  for example, depth becomes draw order, opacity and scale.
- **qt-graphkit** is the first renderer. It projects positions with the camera; face-on to one plane,
  that is today's 2D view. Animated pivots are realistic for a few hundred nodes; larger graphs
  cut between viewpoints.

### What NodeGraphQt gives the first renderer (v0.6.44)

| Channel | NodeGraphQt | Our work |
|---|---|---|
| Position (x, y) | `set_property("pos", ..., push_undo=False)` | already used |
| Depth | draw order (z value) only | project with the camera; opacity, scale, desaturation as cues |
| Form: dot, name, name and type | node size, text; fixed header | our node item draws each form |
| Form: card | embedded widgets only | our node item draws the key-value list |
| Form: expanded, aggregate | backdrops (geometric), group nodes (sub-graph in a tab) | our container drawing; backdrops for bands |
| Fill, border, text colour | node properties (saved) | map from rules |
| Font, corner radius, header colour | fixed in paint code | our node item |
| Icon | `set_icon(path)` (18 px) | map from rules |
| Opacity, scale | not in NodeGraphQt; Qt items have both | set on the items |
| Visibility | `visible` property (hides the node's pipes too) | map from rules |
| Edge colour, dash, width | per pipe item, unsaved; hover resets width | our edge item keeps its style |
| Edge label, arrow control, bundling | none | our edge item |
| Pipe path style | graph-wide only (curved, straight, angle) | per edge in our edge item |
| Layout direction | graph-wide or per node (ports move) | set from the arrangement |
| Zoom, fit, centre | `set_zoom`, `fit_to_selection`, `center_on` | the camera's 2D part |

NodeGraphQt's own `auto_layout_nodes` is not used: it has no crossing reduction, fails on cycles
and has fixed spacing.

## 4. A perspective file (sketch)

```toml
name = "type-use-and-calls"
tags = ["dependency-graph", "app-core"]
params = { target = "string" }

[selection]
query = "neighbourhood"
args = { uid = "{target}", depth = 3 }
focus = "{target}"

[interest]
follow = ["CALLS", "USES_TYPE"]
tiers = { focus = 0, context = 2 }      # distance limits; beyond is background

[arrangement]
x = { rank = "USES_TYPE" }
y = { band = "module" }
z = { rank = "CALLS" }

[[rules]]
match = { tier = "focus" }
form = "card"
fields = ["name", "file", "line"]

[[rules]]
match = { tier = "background" }
form = "dot"
opacity = 0.25

[[rules]]
match = { edge = "INHERITS" }
style = "dotted"

[camera]
target = "focus"
viewpoint = "face-xy"
```

The format is to be settled in step 1; this sketch shows its intent, not its syntax.

## 5. Steps

1. **Forms.** *Done 2026-12-06:* `graphkit_core.perspective` (format, strict validation with
   errors that say where, `VOCABULARY`, parameters, `resolve`); qt-graphkit draws the forms dot,
   name, name-type and card, node colours and opacity, edge colour, line style and opacity
   (`view/items.py`); `gk.use(...)`, `gk.frame(...)`, `gk.perspective`, `gk.looks`. Not yet: edge
   width (NodeGraphQt resets it on hover) and edge labels, which need our own edge item.
   Planned for this step:
   - the perspective format and its parsing and validation in graphkit-core;
   - the rules for the forms dot, name, name and type, and card, plus colour, opacity and edge
     style;
   - qt-graphkit draws them;
   - driven from the console (`gk`);
   - fixes: `present.select` frames its nodes, and `EdgeType.style` is applied.
2. **Interest and depth.** Interest scoring and tiers in graphkit-core; depth cues in qt-graphkit.
   *Done 2026-12-06:* `[interest]` (focus: the selection or listed ids, which may be parameters;
   `follow` edge types; `direction`; `context` steps), tiers focus / context / background
   (no focus: all context), rules match on `tier`, new channels `depth` (by default from the
   tier), `scale` and `desaturate`. qt-graphkit draws depth as draw order (selected nodes stay
   on top), scales about the node's centre, desaturates its colours, and glides opacity and
   scale over 180 ms when the focus moves. Not yet: continuous interest (scores from lenses
   and measures), lens membership in tiers.
3. **Relation planes and the camera.**
   - axes in the arrangement: rank along chosen edge families, bands, a third coordinate;
   - projection, viewpoints, pivot.
4. **The view tool surface and the trail.**
   - the app's agent graph tools move into graphkit-core;
   - new tools set and save perspectives;
   - the trail is recorded;
   - offered in the app's chat and console.
5. **Through the sidecar.** Resolved perspectives over `present.*`, so any MCP client drives the
   same view.
6. **Lenses as a selection**, once reviewed tags exist; review actions in the view.

## 6. Test bed and data

The first test bed is one central class of a large C++ code base, such as FreeCAD's
`DocumentObject`:
- y = module, x = rank along `USES_TYPE`, z = rank along `CALLS`;
- the focus is the class.

Facts alone (calls, inheritance, includes, type use) are enough for steps 1-3. The richer
channels need more on the nodes:
- **structural measures** (degree, centrality, clusters), computed after a load;
- **tags** from a local model's focused analysis jobs (codegraph `llm-jobs`). The first such job
  answers one question about the same test bed, so the view and the analysis improve together.

Real data flow (which function reads or writes which field) is not in the graph yet. Until it is,
type use stands in for data relations.
