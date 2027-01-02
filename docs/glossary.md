# Glossary

The agreed terms of the qt-graphkit family (qt-graphkit, graphkit-core, qt-graphkit-app and the
host repositories), for code, docs and conversation. Each term has a one-line definition, the
words not to use for it, and the decision it comes from (`decisions.md` Dnn) where there is one.
When a new term is agreed, add it here.

## Tool surface

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **tool surface** | The actions a model may take in a host, described as typed tools. | capabilities topology | D18 |
| **tool registry** | The one list of tools (graphkit-core `ToolSpec`s), from which every engine's tools are projected. | | D18, D20 |
| **tool profile** | The part of the registry one engine sees in one mode (Claude explore or author, local chat, local sweep). | | plan, tool profiles |
| **effect** | What a tool call changes: `read` (nothing), `view` (what the person sees), `write` (files or stores) or `run` (code or jobs). | side effect class | plan, tool registry |
| **chat backend** | The part of a chat window that runs the **agent loop** against one engine. | | plan, chat windows |
| **agent loop** | The turn loop: ask the model, run the tools it calls, give it the results, ask again. | | plan, chat windows |
| **inference server** | The local server a local model runs in (for example llama.cpp). | | plan, chat windows |
| **provider API** | A hosted model's API (for example the Messages API). | | plan, chat windows |
| **editor link** | The JSON-RPC socket over which an editor or agent calls a running app's tools. | | D18 |
| **sidecar** | graphkit-core running beside a repository as its own process, one per repository. Not the *presenter's window*, which is a window beside the main one. | daemon, presenter's window | D21 |

## Jobs and runs

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **job definition** | The named, versioned bundle an analysis needs: named queries, parameter sets, context templates, prompt and output schema. | asset collection, task | D23 |
| **named query** | A query a source offers by name, with parameters. | | D11, D13 |
| **parameter set** | Saved values for a named query's or a template's parameters. | | plan, job builder |
| **context template** | How the text for one target is put together. | | plan, job builder |
| **traversal plan** | How the walk from a target through the graph goes. | | plan, job builder |
| **context policy** | What each step of a walk sees, graded by distance. | | plan, job builder |
| **context pack** | The text assembled for one target, which the model reads. | pack (alone) | codegraph |
| **target set** | The nodes a job definition runs over. | | D23 |
| **run** | One execution of a job definition, on chosen targets or on the whole target set. | | D23 |
| **sweep** | A run over the whole target set, as a batch. | scan, batch (alone) | D23 |
| **dry run** | A plan preview with no model: what would run, with estimates. | | D23 |
| **pilot run** | A run on a few targets, to check a job definition before a sweep. | | D23 |
| **results collection** | What a run produces: records with their run record, one per target. | asset collection, output | D26 |
| **job builder** | The guided steps from a work item to a job definition. | task builder | D23 |
| **parts catalog** | The reusable parts of job definitions, each with notes and versions. | ingredients, pool | plan, job builder |

## Work items and materials

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **work item** | A purpose with its background, shared between people and developed with a model. | pack, ticket | D19 |
| **charter** | The part of a work item that rarely changes: title, intent, background, related work, credit. | | D19 |
| **iteration** | A whole restatement of where a work item stands: plan, open questions, what changed, notes. | version (for this part) | D19 |
| **material** | A document or clip collected for a work item (excerpt, log, literature, request), kept with its provenance. Private until shared. | source, reference, feedstock | plan, materials |
| **native file** | A material kept byte for byte in its own format (for example a FreeCAD document), with a text view for models. | | plan, materials |

## Perspectives and lenses

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **lens** | *Which* nodes matter: a named, reviewed selection. | view, filter | D26 |
| **perspective** | *How* a selection is shown: a named recipe with parameters. | perception, view preset, layout config | D25 |
| **view tool surface** | The operations that change a perspective. | | D25 |
| **trail** | The recorded operations of a session, in order. | breadcrumbs | D25 |
| **focus** | The nodes a perspective centres on. | | D25 |
| **interest tier** | A named group of rings: focus (ring 0), context, background. | | D25 |
| **ring** | The nodes a given number of steps from the focus: ring 0 is the focus, ring 1 one step out. | layer, level, degree, depth (for this) | D34 |
| **layer** | Only a software layer: App, Gui, Base; the presentation layer. Never a distance from the focus, never a row of the layout. | | D34 |
| **rank** | A row (or column) of the layered layout; `rank_gap` is the space between ranks. | layer (for this) | D34 |
| **schema graph** | A source's labels as nodes and relationship types as edges, with their properties and counts: the map queries are built on. | layer, skeleton | D35 |
| **walk** | The route out from the focus: a list of steps over the schema graph; run on the data, step *n* reaches ring *n*. | path, pathway | D35 |
| **step** | One move of a walk: a relationship type and a direction, with its filters. | hop (for this) | D35 |
| **walk template** | A walk kept for reuse, with named placeholders in its focus (each with a default) that are filled when it is used. | saved query | D35 |
| **filter** | A condition on a step's nodes or relationships (a WHERE on their properties). | qualifier | D35 |
| **presentation chain** | The whole sequence from the query to the change steps, as the backstage graph draws it; a perspective is the rules part of it. | presentation plan | D35 |
| **plain view** | The view with no perspective in use: the ranked layout and roll-out, as live feedback while a query is built. | default presentation plan | D35 |
| **results** | The view's role while a query is being built: it shows what the query returns. | results window | D35 |
| **trace** | How one node came to be shown as it is: the step that admitted it, its ring, the rules that matched, its tier, form and place. The Why card grown to the whole chain. | pathway | D35 |
| **trace strip** | The row along the bottom of the backstage window showing the selected node's trace: a card per stop, each edge naming the step, then its look. | | D35 |
| **stop** | One card of a trace: a node the walk passed through (its ring), where the query started, or a gap where a cap held the way back. | | D35 |
| **probe** | A silent count query: instances per label or relationship type, distinct values per property, fan-out per step. | | D35 |
| **cardinality class** | A step's fan-out, classed: none, one, optional, few, many, huge; it says how the step can be shown. | | D35 |
| **tandem** | A user and an AI building something together, each edit entered in the same trail. | AnU | D35 |
| **arrangement** | The dimension bound to each spatial axis, giving each node one position. | layout (for this) | D25 |
| **relation plane** | The plane two axes span, where the edges of their relations lie. | data plane | D25 |
| **channel** | A visual property a rule sets: form, colour, opacity, edge style and others. | | D25 |
| **form** | How a node is drawn: dot, name, name and type, card, expanded, aggregate. | | D25 |
| **camera** | Target, orientation, projection and zoom of the view. | | D25 |
| **viewpoint** | A named orientation of the camera. | | D25 |
| **pivot** | Orbiting the camera about its target. | rotate (alone) | D25 |
| **resolved perspective** | The plain data a renderer draws: camera, each node's position and channels. | scene | D25 |
| **journey** | A thought experiment kept so it can be shown again: a starting view, then steps towards a purpose (`[x]`). Experimental; the name may change. | | D29 |
| **guess** | A best-guess answer to a journey's open question, with the view that shows it and what it would tell the chat. | | D29 |
| **derived graph** | Nodes and edges a query computes (groupings, counts), not stored ones. | virtual nodes | D29 |
| **pose** | A layout that puts the focus on one face of the view (top, bottom, left, right), with one port per category along that face and, beyond each port, the nodes reached through it. | | D30 |
| **nest** | A layout of containers within containers, drawn as boxes behind their members. | | D30 |
| **container** | A box in a nest: **virtual** when it stands for a property's value (a layer), **real** when a node heads it and holds its members by containment edges. | group (for this) | D30 |
| **mutation** | A change of what is in view, offered on a selected node: a perspective (often a pose or a nest) with parameters from the node. Experimental. | | D30 |
| **action ring** | The buttons around a selected node that offer its mutations; they fade in while the cursor is near. | radial menu | D30 |

## Authoring a query

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **cursor** (of a query) | The one variable of a query being built from which the schema's offers come, and which the view follows. Not the *focus*, which is where a walk starts. | focus, current node, cursor node | D62 |
| **offer** | A step or filter the schema allows from the cursor, not yet in the query; **chosen** once it is. | suggestion, option | D62 |
| **rich card** | A node form: a card with its tabs and editors, for the one to three nodes the presentation rules raise (most often the cursor alone). | elevated node, focus node | D62 |
| **compact card** | A node form: a card showing only its title, for every other node of the query. | small node | D62 |
| **phantom** | A faint node standing where a new variable would land if an offer were chosen, shaped by its kind. | ghost (only the pictures of a transition), preview node | D62 |
| **framing** | The rules that choose what the view shows next: the cursor and its phantoms, then the other rich cards, keeping the zoom if it fits, within a floor and a ceiling. Pictured as a magnifier over a stamp. | magnifier (as a name), auto-zoom | D62 |
| **frame** | The rectangle and zoom the framing chose; the view glides to it. | viewport (for this) | D62 |
| **offered**, **chosen** | An offer before it is in the query, and once it is. | suggested, picked | D67 |
| **offer set** | All the offers from the cursor at one time, with their counts. | menu, options | D67 |
| **rich node** | A node a rule makes rich (the perspective channel `rich`); drawn as a rich card. By default the cursor alone. | elevated node, focus node | D67 |
| **tab** | A small box on a rich card's side for one offer (a step or a filter), with its count. | button, chip | D67 |
| **snuggle** | Tabs set against a card's sides, which kind on which side, with "+n more" and "if any" in the corners. | dock, attach | D67 |
| **rim** | The outline round a card and its snuggled tabs; edges end on it. | border, halo | D67 |
| **port** | Where an edge meets a rim. | anchor, socket | D67 |
| **focus change** | What happens when the cursor moves: its named steps (Selected, Pictured, Laid out, Travel, Change look, Arrived, Edges and phantoms, View glides, Done), each with its motion and time. | transition, animation | D67 |
| **held step** | A focus change step the person stopped at, to look; it goes on when they say. | pause, breakpoint | D67 |
| **overview** | The small picture of the whole authoring graph with the frame on it; clicking or dragging pans. | mini-map (as a name) | D67 |

## Unfolding cards and notes

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **unfolding card** | An MWidget card drawn the unfolding way: greedy (1.5× by default), its title a grip, − / + / × beside it, its items in sections that unfold by level. | ladder (a draft word), panel | D68 |
| **level**, **next level**, **low level** | How far a card has unfolded: open is level 2; the next level (3) adds what is rarely needed (Tuning's steps, fine tuning, waits); a card with lines (Speak & Listen) also has a low level (1), each line folded to its state. | depth, tier | D68 |
| **road not taken** | The end of a two-way choice not chosen, lifted (amber, bold) with a line saying what it would do. | other option | D68 |
| **row cursor** | On a card with many choices, the one row unfolded in full; the others show one line. Arrow keys move it. | focus row | D68 |
| **grip** | A card's title held to pull it: into its corner shrinks, away grows, further **tears** it free; let go near a corner and it **lands** there (one card per corner). | drag handle | D68 |
| **Revelation Pace** | The one time a focus change is paced by; each step takes its share. | speed, duration | D68 |
| **fine tuning** | Each focus change step's share of the Revelation Pace (0-3×), at Tuning's next level. | step times | D68 |
| **Node Transition Behaviors** | Tuning's section for a move: Nodes (slide or jump), Their look (on the way or on arrival), The view (glides along, glides after arrival, stays put). | animation options | D68 |
| **try a move** | Tuning's button that moves the focus (forward on the trail, else to a variable not visited) to see the behaviors played; Back goes back. | demo, preview | D68 |
| **quick note** | A note made while the moment is fresh, typed or spoken, with what was being done, where, the state and what was picked; it goes to the notes queue the design loop reads. | feedback, comment | D68 |
| **offer** (of a note) | The app asking, at the top, whether to note something a rule noticed (a choice set back at once, an error). Not a query's offer (D62). | prompt, nag | D68 |
| **pick** | While a quick note is open, a click on a card's field attaches it to the note instead of changing it. | select (that is the graph's) | D68 |
| **bubble** | One note said since the card opened, shown above it; a click offers add to it, change it, delete it. | toast, chip | D68 |
| **super-notes** | The quick-note card grown into a whole statement, built from points and command words and sent once. | long note, dictation mode | D68 |
| **statement** | Super-notes' tree of points with a cursor row, sent as numbered Markdown. | outline, document | D68 |
| **point** | One item of a statement, at a depth no more than one under the point before. | bullet, line | D68 |
| **command word** | A sentence that is only "tab", "untab", "next point", "go to start" or "go to end": it shapes the statement and is taken out. | voice command | D68 |
| **exception** (of a rule) | What a rule could not decide (a sentence starting with a command word), settled by the person and logged, so a kind that keeps coming can become a rule. | error | D68 |
| **repeat-back** | What the reader of a statement writes back to show what they understood; shown beside the statement once written. | summary, echo | D68 |
| **stripe** | The band at the left of a statement's rows: per row a selection mark, outdent and indent. | gutter | D68 |
| **selection mark** | A row's mark in the stripe; marked rows are indented, outdented, deleted and dragged together. | checkbox | D68 |

## Malleable widgets

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **MWidget** | A malleable widget: items (sliders, choices, toggles, actions, status texts, the host's own parts) described by a spec, with values and a layout that last between runs, changed in place by the person using it. Drawn as a **card** (over the window, as the talk panel), a **bar** (a row or column in a slot of the window) or a **menu** (the window's menu bar). | malleable form, form (D25 and D43 use it) | D63 |
| **group** (of a bar's items) | Items beside each other in a bar that belong together: they share one rounded box. | box, cluster | D75 |
| **states** (of an MWidget) | How a card shows itself: **label** (rests as one line that says what matters), **peek** (opened for a while: the pointer came near, a key, a guide; the talk panel and the cards along the bottom by a click on their label, not the pointer; it goes back to its label by itself), **open** (held open by the person: pinned; kept between runs), **expanded** (its editor is open). When a card opens and recedes is its presence (D48). A bar is open; its editor is its expanded state. Changed and confirmed 2026-12-16 with the talk panel, the first card (peek was "grown while pointed at, not taking input", open "taking input"). | modes; *forms* (those are a panel's, D43) | D63 |
| **the bottom** (of the window; provisional) | Where the controls that stand over the window rest: on one **line**, in three **zones** (left the view, centre the work, right the person and the assistant), opening upwards, none over another. Which control stands where is the host's **order**, a file. Each label, open body or message is a **piece**. | dock, tray | D72 |
| **seated** (of a card; provisional) | Its label is an item of a bar: a click on it opens the card above the bar, a second click rests it. | docked (that is a panel's placement) | D73 |
| **in-presentation layer** | One person's own changes to an MWidget's layout, made while using it, over the presentation rules (which are over the code). | personal layer, own layout | D63 |
| **publish** (to the defaults) | Make a person's in-presentation layer the presentation rules for everyone, with publishing authority. | promote (that is code moving from a draft, ADR 0008) | D63 |
| **publishing authority** | Who may publish: held by a person in a local roles file. | publisher switch | D63 |
| **MPanels** (provisional) | MWidgets placed on a desk: the window's panels as surfaces that dock, float or shrink, with sections that fold, tear out and travel between panels. Every change is one op, the same for the person's hands, a guide and a script. | floaties (the draft's word), docks (Qt's, now gone from the app) | D69 |
| **surface** (provisional) | One panel on the desk: a bar and columns of sections. Registered by the host (its area, its standard shape) or made when a section is torn out. | dock, window | D69 |
| **section** (provisional) | One part of a surface's content that can fold, be torn out into a surface of its own, be put beside or below another, and go back home. | pane (in this sense), tab | D69 |
| **placement** (provisional) | Where a surface stands: **docked** (in its area: left, centre, right or bottom, sharing it), **floating** (over the others, where it was put) or **shrunk** (floating, smaller, at its anchor corner). A setting beside a card's states, not one of them. | state (that is an MWidget's label/peek/open/expanded), mode | D69 |
| **docking-anchor** (provisional) | The place on its container that a panel is held to, with a value set: an **area** when docked (left, centre, right, bottom: `Surface.area`), a **point** when shrunk (four corners and top-centre: `Surface.anchor`), a **corner** for a card (one card per corner). A floating panel has none; that is what undocked means. A qualified *anchor*: the category is the fixed reference something is placed or resolved relative to, always qualified in use (docking-anchor, content-anchor, zoom-anchor, rule-anchor). Agreed 2026-12-19. | anchor (unqualified) | D69 |
| **attention** (provisional) | How much a surface asks to be looked at now: low, medium or high, in three layers: the person's choice over a guide's step over the rule (mostly covered by the front floating surface: low). | focus (that is D43's and the guide's) | D69 |
| **tone** (provisional) | The scheme a surface takes from its attention: low dark, medium medium, high light (tone *attention*); tone *one* keeps every surface in the desk's scheme. A low surface also fades. | theme (the app's light or dark setting, which picks the desk's scheme) | D69 |
| **look** and **theme** (of the desk, provisional) | The desk's look is intent: density and motion, read by its rules. Its theme is presentation's: the scheme and tone the person chose, kept and logged with the desk but never read by its rules (the app's Light / Dark setting sets the theme's scheme). Split 2026-12-19. | style | D69 |
| **desk intent** (provisional) | What is meant for one surface, in closed words only, handed to the presentation side: placement, area, attention, folds, family, font, density, motion. Never a colour, scheme or tone. One context's instance of *intent* (D65's is the person's chosen rule set). | look (that is density and motion) | D69 |
| **emphasis state** (provisional) | An item's emphasis as intent: subject, related, faded or plain. The presentation side draws it (a colour role per state; in the graph view by D33's means). | highlight | D69 |
| **desk view** (provisional) | The desk's zoom (20% to 200%) and pan: zoom out to see and move panels beyond the window, zoom back in; at anything but 100% the home area (the window) is drawn as an outline. Kept with the layout; the standard layout resets it. | canvas zoom (the graph view's own zoom is apart) | D69 |

## Composite rules

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **rule set** | A collection of "when [pattern] then [look]" rules for one intent, inside a perspective: look rules of its own and the composite rules it runs, offered when the node types it applies to are present. | view mode, preset | D65 |
| **composite rule** | A rule that concludes about a set of nodes: **match** (a pattern asked of each node), **gather** (which matches become one), **present** (how they are shown). Provisional: "rules composition" if the code shows that fits better. | macro rule, group rule | D65 |
| **repeat form** | How a composite rule presents alike nodes: one box with a label and a count, a row per member with its mark; a click on a row opens what was folded into it, in place. | list node | D65 |
| **intent** | What the person wants to see, named by the rule set they choose; a field of the situation that rules may match. | mode, goal | D65 |
| **exception hook** | The queue of near misses, journalled once each, that people and models review (keep-out, widen-rule, a note). | error queue | D65 |
| **near miss** | A node a composite rule's pattern matched and its gathering left out. | false negative | D65 |
| **order-free** | Rules whose outcome never depends on the order they were written or loaded: specificity, then layer, decide. | | D65 |
| **anchored rule** | A rule attached to an id, a condition, a type or a supertype (what its match names), which sets its specificity. | | D65 |
| **specificity** | How much an anchored rule wins by, as CSS: an id beats a condition (where, tier, lens, selected, intent), a condition beats a type, a type its supertype, a supertype any other rule; between equals, the layer (graph type < intent < the person). | priority, precedence | D65 |
| **provenance** | Who or what wrote a rule or rule set (`from`: a file, a person, a model, a generator with its run), kept with its conclusions. | source (that is a graph source) | D65 |
| **lineage** | The links the engine walks from an element to what it is built from: a widget to its bound value, the value to its query and shape, the query to the schema, the schema to the parse metadata; a resolved value to the level, rule or policy that gave it. Stored, derived or declared; each link can carry its standing and what it could not see. For example, a resolved look's lineage is the rule and layer that gave it; who wrote that rule (its `from`) is provenance. | provenance, history | programme glossary, Lineage and provenance |
| **loop guard** | A composite rule never matches nodes its own pass made, and passes stop at a limit, the stop reported. | recursion flag | D65 |
| **steering rule** | A rule whose conclusion is a further traversal. Parked: traversal is the walk's job (D35). | | D65 |
| **no-model-in-loop** | Where the engine runs rules with no model asked: every time a view is drawn. | | D65 |
| **model-in-loop** | Where a model is asked as part of the work itself (writing rules, a chat turn). | | D65 |
| **model-on-exception** | A model asked only for what the rules nearly fit (the exception hook). | | D65 |
| **entry** | The side where lines come into a node (a node channel): facing (the side facing the line's other end, the default), or a fixed side, top, left, right or bottom; a decision's is its top in a top-down flow. | | D65 |
| **exit** | The side where lines leave a node (a node channel): facing (the default), or top, left, right or bottom; a step on a top-down path leaves at its bottom, and what follows stands below it. | | D65 |
| **attach** | How a line ends at its node (an edge channel): `facing` comes in at the facing side whatever the node's entry, for note lines that point at a node and are not part of the path. | | D65 |
| **reflow** | The layout of what is shown, not of the facts behind it: places the data gives with nothing shown there collapse (gaps closed, order kept), and a tall node takes the height it needs and no more. | compaction (Graphviz's word for ranks only) | D65 |
| **follow framing** | After a reflow the camera fits the graph again, until the person takes the camera (zooms or pans by hand); any framing asked for gives it back. | auto-zoom | D65 |
| **automatic behaviour** | Something the view does by itself when what is shown changes: a trigger, a rule in the core, a visible effect, and a switch to turn it off. | magic | D65 |
| **tool making** | Reasoning writing rules or tools once, so that the work then runs without it. | | D65 |

## Revelation-renderer

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **Revelation-renderer** | The code pane that reveals code and changes to it: spans coloured and emphasised, moves shown by a trail, a change's tenses animated. Long form (the owner's): Revelation-enhanced structured information Renderer. | diff viewer | D66 |
| **span** | An addressable piece of code: a function, a statement, a line or a token. | chunk (the surveyor's app-chunks) | D66 |
| **stable identity address** | How a span is named: by the id the graph uses for that block or statement (`span:body-7`), so a node and its code are one fact; line and character ranges (`#L5-L11`, `#L6:42-80`) are worked out when drawing, since line numbers drift. | | D66 |
| **trail** | For now: a move drawn as a bracket in the margin, a dot at the origin and an arrow at the destination. | breadcrumb | D66 |
| **history** | For now: the tense of a view of a change that has happened; the code is after it, the trail's dot where the span was, the arrow where it is. | | D66 |
| **proposal** | For now: the tense of a view of a change that would happen; the code is as it is, the dot at the span, the arrow where it would go. | what-if | D66 |

## Arrangements

Provisional (D70). "Arrangement" here clashes with D25's (the dimension bound to each axis); the owner chooses.

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **arrangement** (D70, loose) | How a layered graph is laid out and drawn: flat, meld or stack, all from one set of places. Clashes with D25's arrangement. | layout (for this), revelation, 3dsp | D70 |
| **layered graph** | Elements that each stand on one layer of the layer stack, and links from what is derived to what it is derived from. | | D70 |
| **flat** | One layer shown in an ordinary graph view, at the arrangement's places. | | D70 |
| **meld** | Two layers in one flat view. **Stacked**: the upper layer above the lower, the planes' order kept. **Woven**: each upper element just above what it is derived from. | merge (for this) | D70 |
| **stack** | Every layer on a plane of its own in space, one above the other, with the lines between planes; can be switched off. | 3D view, 3dsp | D70 |
| **own lines** | A chosen node's links through every layer: down to all it is derived from, up to all derived from it. The rest fade. | | D70 |
| **carried back** | Of a move made in a flat view: kept by the same amount in every other arrangement. | synced | D70 |
| **painter contract** | What a stack's painter may be asked: a picture per plane, lines, planes shown or not, the camera. Picking is the core camera's, the same for every painter. | renderer (for this) | D70 |
| **slide / turn** | The move a change of focus makes: within one kind of node it slides, to another kind it turns. | | D70 |

## The view

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **source** | Where a graph comes from (a Neo4j database through a mapping, a live document, a configuration). | | D11, D14 |
| **mapping** | The file that says how a source's records become nodes and edges. | | D13 |
| **node text** | Read-only text belonging to a node (a function's source at the graph's revision, a node's configuration lines, a property table), shown as Markdown. | | plan, text viewers |
| **text viewer** | Where node text is shown: a node of its own beside its owner, or inside the owner. | editor, preview | plan, text viewers |
| **rendered page** | HTML made from data by a script and a template, shown in a page widget; what each kind of widget can do is in `rendered-pages.md`. Markdown is a text format, not this. | Markdown (for this) | rendered-pages.md |
| **exhibit** | Something shown so that a person and an agent can look at it, point at it and comment on it, never changing it. Working name. | viewer (for this) | D41, exhibits.md |
| **evidence window** | The floating window an exhibit is shown in during a review. | code window | D41, exhibits.md |
| **desk** | The exhibits open now, with their numbers, shades and comments; windows draw it and an agent's tools work on it. | session, manager | D41 |
| **origin line** | The line that says where an exhibit came from: file, lines, revision, and how the graph's revision compares. | status line | D41 |
| **shade** | A colour behind a place, for a role: evidence, doubt or focus. | highlight (a lens's) | D41 |
| **detached** | Of a comment: the text it is about is not found any more, so it has no line. | orphaned, stale | D41 |
| **other opinion** | Another collection of the same job, one a model, compared with the claim. Agreement is not proof. | vote, second judge | D41 |
| **place** | An address in an exhibit: lines, a word, a cell, a rectangle, an element. | location, anchor (for this) | D41, exhibits.md |
| **comment** | A saved note on a place, kept apart from the thing. Not a mark (temporary) and not a verdict (a decision). | annotation | D41, exhibits.md |
| **claim** | One checkable statement; an answer may hold several. | assertion | D41, exhibits.md |
| **doubt** | A stated reason why a claim may be wrong, and who or what raised it. | uncertainty score | D41, exhibits.md |
| **rule** (of a claim) | The instructions the model was given, which its claim is judged by. Shown only when the text's hash matches the record. | prompt (on the page), guideline | D44 |
| **similar claim** | A claim of the same collection on the same kind of function with the same kind of answer, by stated facts. Not the same case. | duplicate, related | D44 |
| **guided review** | Claim, evidence, doubt, then the person's verdict, shown in steps. | | D41, D45, D50 |
| **subject** | What a review is about: a proposed change or a finding. Provisional. | item | D45 |
| **proposed change** | A subject: two commits and the reasons for going from one to the other. The question is whether it should be made. Provisional. | patch, pull request (for this) | D45 |
| **finding** | A subject: something stated about what is there (a claim about a function). The question is whether it is right. Provisional. | result | D45 |
| **change first**, **reasons first** | The two orders of a review's steps: Change, Reason, Evidence, Doubt, Verdict; or Reason, Evidence, Change, Doubt, Verdict. Provisional. | | D45 |
| **claim first**, **evidence first** | The same for a finding: Claim, Evidence, Doubt, Verdict; or Evidence, Claim, Doubt, Verdict. Provisional. | | D50 |
| **kind** (of a review) | What makes a review one of a proposed change or of a finding, as data: the question, the orders, the verdicts. Provisional. | type | D50 |
| **play-pen** | A copy of the app for trying things out: it says so, and so does all it writes. | sandbox | D45 |
| **title line** | The one line a folded list leaves: what it is, what is picked, and what must not be hidden. | header | D46 |
| **stage** | What the window is about now: the graph, a proposed change, a member's code. One at a time; the others are out of view, as they were. Provisional. | page, mode, scene | D47 |
| **path** | The stages opened one after the other, with the present one. Not the *trail*: it holds no operations and nothing in it is undone. Provisional. | history, trail (for this) | D47 |
| **line of stages** | The path drawn at the top of the window, to go back and forward. Provisional. | breadcrumbs (in documents) | D47 |
| **off stage** | Of a target: it belongs to a stage that is not in view; pointing at it returns there. | hidden | D47 |
| **resting**, **near**, **presented** | The states of a panel that is not hidden: small with what matters; all of it because the person is at it; all of it because a guide points at it. Provisional. | collapsed, expanded (nodes) | D48 |
| **traits** | Data that say what changes a panel's state: what wakes it, how it opens, when it recedes, what holds it, what it always shows. Provisional. | settings | D48 |
| **tool**, **workspace**, **reference**, **signal** (of a panel) | Kinds of panels, each with default traits. Provisional. | | D48 |
| **sequence** | Something that goes step by step: a start, steps, an end, one cursor. | workflow, timeline | D49 |
| **sequence strip** | A sequence drawn as a line, with Start, Previous, Next and End. Not the *trace strip* (D35). In a card of its own it is the *scriptpath*. | progress bar, timeline, stepper | D49 |
| **key step** | A step worth finding again at a glance, drawn larger. | milestone, marker | D49 |
| **cursor** (of a sequence) | Where one is in it. There is one, in the core, however many windows show it. | position, playhead | D49 |
| **lane** | A row of a sequence strip or of the scriptpath: who acts, the voice or the person. | track, swimlane | D49, D99 |
| **presenter's window** | The private window beside the main one, for a second screen: the scriptpath, the present step's words, what comes next, the question with its answer box, and the button that goes on. Not the *sidecar*, which is graphkit-core's own process. | speaker view, second screen, sidecar | D49, D96, D100 |
| **stand-in** | What plays the person in a rehearsal or in a script's test, in a play-pen only: it answers the guide and presses what a step waits for. | robot, user, bot | D49, D93 |
| **change steps** | How the view moves from one result to the next: nodes leaving fade out; the nodes in both glide, the view with them; new nodes fade in. | animation | D31 |
| **roll-out** | Nodes showing more than their name (properties as a card) because few are shown and the room has space; they roll back to names when it does not. | expand | D31 |
| **Workshop** | Where unfinished work is gathered until it has its own place: a section of the Explorer. | Frontiers (its name until 2026-12-28; Frontier now means leading-edge work), Backstage (that is the window), experiments, labs | D82, D118 |
| **backstage graph** | The app's own state (query, perspective, tools, scripts) drawn as a graph, with the values in effect. | meta-graph, workings graph | D32 |
| **backstage window** | A floating window showing a backstage graph, which can be moved to another screen. | inspector, workings window | D32 |
| **tuning** | One change to the app's state made in a backstage window, checked by the core and logged in the trail. | tweak | D32 |
| **tuning set** | A named, saved collection of tunings. | preset | D32 |
| **view script** | Python run against `gk`, from the console or a file. | macro | D32 |
| **guided display** | An agent shows the person something in the running window: it points, explains, asks, and presses what only changes the view. Experimental. | remote control | D39 |
| **pointer** | The agent's own pointer in a guided display, apart from the person's mouse. | cursor (the person's) | D39 |
| **callout** | What an agent that guides by itself says beside what its pointer is at, with any answers it offers. While a guide script leads, the same box is the *speaking box*, which goes along and points by itself. In authoring a query, also the bubble beside a pointed tab or phantom, tied to it by a cone. | popup, tooltip, speaking box (for an agent's own) | D39, D67 |
| **mark** | A number the person (or the agent) puts on something on the screen, to refer to it as #1. | pin, annotation | D39 |
| **target** | Something in the window with a name that the pointer can go to; **safe** when pressing it only changes what is shown. | widget, element | D39 |
| **talk panel** | The small panel over the window with Speaking, Listening and Selecting. In a bar its label is its **switches**: a word for each, a click on it turns it on or off, ⋯ opens the panel (D74). | voice panel, toolbar | D40 |
| **Speaking** | The app reads an agent's callouts aloud. From the app's side, as are the next two. | TTS, reading mode | D40 |
| **Listening** | The app hears the person. Chosen is not hearing: what it does now is its activity. | recording, voice input | D40 |
| **capture window** | The line low in the window where what the person said waits for Go. Provisional. | dictation box, input box | D51 |
| **settled** (of a word heard) | It does not change any more by itself: two looks at the sound agree, or its stretch has ended. Provisional. | final, committed | D51 |
| **stretch** | What is said between two pauses. Provisional. | utterance, segment | D51 |
| **trigger word** | A word that does something when it is said by itself, between two pauses or as a last sentence of its own: it sends the line. Provisional. | wake word (that starts the listening), command | D52 |
| **spoken answer** | A callout's button said instead of pressed: yes, no, a choice, next, more. Never a verdict. Provisional. | voice command, trigger word (that sends the line) | D54 |
| **Selecting** | The person's plain clicks mark things instead of working them. | pick mode; selection (a node's) | D40 |
| **off, on, once** | The choices for each of the three. **Once**: one callout, one remark or one click, then off. | single, one-shot | D40 |
| **activity** | What Speaking or Listening is doing now: idle, talking, hearing or working. Apart from the choice. | state, status | D40 |
| **spoken text** | What is said for a callout when it differs from the text shown. | caption, transcript | D40 |
| **summary**, **rest** | The two tiers of what is said for a callout: one sentence that is enough by itself, and what goes on from it when the person asks for more. | tldr, part two | D42 |
| **cue** | Words of what is spoken, tied to nodes of the graph: when the voice comes to them, the nodes light up. Provisional. | highlight (the person's and the lenses'), animation | D53 |
| **pace** | How fast every voice speaks: 1 is its own speed. Applied when playing, so it never makes a new recording. | rate, speed (in the app) | D42 |
| **recording** | A sound file a voice made of one spoken text, kept to be played again. | clip, cache entry | D42 |
| **remote voice** | A voice that the text leaves this computer (or network) for. It is given only text written to be spoken. | cloud voice | D42 |
| **form** (of a panel) | One way a panel can show itself: full, part, map, strip or hidden. | state, mode | D43 |
| **bid** | What a panel asks for in one form: the least size that works, the size it would like, how useful it is. | claim (that is under review) | D43 |
| **grant** | The place and size a panel gets for a while, instead of its own. | allocation | D43 |
| **interest** | How much a panel matters now: most for the focus, less for what is tied to it. | priority, weight | D43 |
| **strip** | A folded panel: a button with its name at the left edge that unfolds it. | tab, shelf item | D43 |
| **help script** | A short script (2-4 animated steps) in the deck script format that shows how to do something on the live app, the chat narrating; parameters pick a variation from context (e.g. the kind of control asked about). Planned. | scriptlet | cadcam-kg roadmap 23 |
| **guide script** | A file of steps that a guide follows over the window: what it presses to get there, what it points at, the words for the eye and for the ear, what it waits for, and what should be seen to change. Presented to a person, or run as a hidden test. How it and the *help script* join is open. | macro, tour, walkthrough (that is the going through it) | D49, D93 |
| **advance** | How a walkthrough goes from step to step: the person's choice, *step by step* or *continuous*. | pace (that is the voice's), mode | D59 |
| **pass**, **first pass**, **repeat** | Which trip through a guide script this is, as the context above the script says it. It is about the work the script is a part of, not about the person. What a script marks for the first pass only (`<first>...</first>`) is left out on a repeat, and the speaking box then offers *Explain again*. | cycle, round (that is of options), mode | `graphkit_core.sequence.telling`, 2026-12-31 |
| **comprehension level** | For whom a guide script is written, and who is there: *pleb* (an absolute new user), *able-seaman* (uses the platform, meets a basic function for the first time), *journeyman* (has seen everything in its basic form), *shipwright* (builds and reviews the platform). Words for writers; a person is not shown the name. Only labelled so far: nothing follows from it. In a script and on the command line it is `level`. | level (alone: that is how far a card has unfolded), skill, role | `graphkit_core.sequence.telling`, 2026-12-31 |
| **step by step** | An advance: every step waits for Next. | milestones | D59 |
| **continuous** | An advance: a step that only tells something goes on by itself; what needs the person still waits. | autoplay | D59 |
| **Pause**, **Carry on** | The one control of a walkthrough that runs, and the way on from it, at the sentence that was being said. | resume, hold | D39, D59 |
| **trace-point** | A named, addressable point on a code's flow, with properties, that can log when it fires (tick time, its id, values). Planned. | anchor, pin, marker, checkpoint | cadcam-kg roadmap 24 |
| **code-path** | A route through branching, looping flow; a term of art for code, with aliases for other uses. Planned. | path, pathway (and not a walk) | cadcam-kg roadmap 24 |
| **chop** | The points on some code-path between two points: reachable forward from the first and backward from the second (Jackson and Reps). Planned. | | cadcam-kg roadmap 24 |
| **palette** | The finite list of named colours a perspective's colour channels choose from, each with aliases for its roles. | colour scheme | D33 |
| **swatch** | One colour of the palette: a name, a colour value and its roles. | | D33 |
| **role** | An alias of a swatch that says what a colour is for ("2nd level - key"); a rule that names a role follows the palette. | theme colour | D33 |
| **emphasis** | How a node stands out besides colour: strong border, halo, dashed border, bold name. | highlight (a different thing) | D33 |
| **guidepost** | A button around the selected card of a backstage window: a way on to another part, or a quick setting. | | D33 |

## Cascades

What a panel's rows are built from, and editing it on the panel. How it works: `cascades.md`.

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **cascade** | An ordered set of clauses for one panel, and the working out of it. | style sheet, rule set (that is a perspective's) | cascades.md |
| **clause** | One rule of a cascade: which rows it takes, what it sets, what it adds, the clause it stands under, and who wrote it. | phrase, rule (alone) | cascades.md |
| **template**, **slot**, **part**, **choice** | What may be chosen: a template has slots, a slot has parts, a part has a palette of choices. A part holds one thing or several. | spec (that says which controls a component has) | cascades.md |
| **instance** | One panel's cascade of one template. | copy | cascades.md |
| **traversal** | The order in which a cascade visits the rows: each once, a row after its parent, depth first or breadth first. | walk (that is the graph's), traversal plan (a job's) | cascades.md |
| **piece**, **place** | What stands on a row (its mini-id, a mark), and where: far left, gutter, before the label, after it, the row's end. | the anchor side of a row | cascades.md |
| **mini-id** | A row's short name, such as C. | mark (numbers) and emblem (a letter in a circle), which are on nodes | cascades.md |
| **design anchor** | The @ on a panel where a clause can be edited. Always two words. | anchor (alone: the desk's, or a lens's review anchors) | cascades.md |
| **design mode** | The state of a panel whose design anchors are on: all its activity is paused. | edit mode | cascades.md |
| **clause card** | The card beside a panel in which one clause is edited, until it is accepted or cancelled. | template editor | cascades.md |
| **tab-size** | How many characters a tier stands further in when rows are rendered as text: 4, unless said. | indent width | cascades.md |

## Live reviews

The terms of the live reviews as they were promoted on 2026-12-30: the presenter's window with the
words that follow the voice, the speaking box with the scriptpath in both windows, and the options.
*Sequence*, *lane*, *presenter's window*, *stand-in* and *guide script* are under "The view".

| Term | Definition | Avoid | Source |
|---|---|---|---|
| **live review** | A person looks at something new in the running app and says what they think of it, led through the window by a guide script that was rehearsed first. Their answers are typed in the presenter's window. | demo, user test, survey | D93 |
| **walkthrough** | One going through a guide script by a person, from its start to its end. The file is a *guide script*; the nine of 28 to 30 December are the acceptance checks of these units. | tour, tutorial, demo | D59, D93 |
| **rehearsal** | A guide script run in a play-pen, at the size of the person's screen, before they are asked: a *stand-in* does what the person would, the voice says every line and is heard back, and a picture is kept of each step for somebody to look at. | dry run (that is a job's), test run, preview | D93, D94 |
| **mode** (of a guide script) | What a script is run for. **Review**: it asks, records answers and offers picks. **Tutoring**: it explains, and offers more. **Rehearsal**: any script, run by a stand-in as a check. The three are named and nothing is built to tell them apart yet; all nine walkthroughs are reviews. | lesson, demo mode, test mode; *guided review* (that is a claim's) | settled 2026-12-30 |
| **scriptpath** | The card with a script's steps on its two lanes, its title and its moves (in code the scriptpath-control). It is in the presenter's window, and in the main window for as long as a script runs: there it floats, folds to a narrow bar, and lets what lies behind it show through. | stepper, timeline, progress bar, script control | D97, D105, D107 |
| **speaking box** | The box that goes along with a guide script from step to step: it stands near what it speaks of, points at it with a line of its own, and shows the voice's words as they are said. One name in code, documents and conversation. | avatar, callout (that is an agent's own), bubble, tooltip | D101 to D108 |
| **small form** | The speaking box shrunk by the person: a face, a few bars that move with the voice, and a plus that opens it again. It still points, and the words are large in the presenter's window. | minimised, collapsed, icon, pill | D103 to D106 |
| **label** | The small box close against the speaking box that names a secondary target of the step, with a line of its own. It is of one of three kinds: it goes with the main target; it is one of several equal ones, numbered; or it stands apart, calm and dotted, until it is ticked. | tag, badge, annotation, callout | D104, D105 |
| **tick** | The person's "got it" on a label that has a check box: label and line go, and the target is dimmed with the rest. It is no gate, and it stays over a pause. | confirm, acknowledge, check (that is a rehearsal's) | D104, D106 |
| **veil** | The window's own ground laid over all that a step does not refer to, as strongly as the step says, with an opening for each thing that is referred to. Clicks go through it; it lifts while the window is the person's. | overlay, mask, spotlight, dimming layer | D104 |
| **frame** | The dashed outline around many things that are meant together (all the nodes of the graph), open at a side where they go on beyond the view. One thing has a ring of light instead. | selection box, bounding box, highlight | D104, D105 |
| **screen map** | What is where in a window now: its panels, buttons, words and boxes, what is in focus and in scope, what is in use, and the quiet zones. Measured anew at each step; anything that is put over a window asks it. | layout, hit map, scene graph | D103 |
| **quiet zone** | A free rectangle of the screen map, where something can stand and cover nothing: the largest ones, six at most. | free space, safe area, dead zone | D103 |
| **options** | What a person can choose about the thing the options fold out of: the speaking box (what a step still asks, in rounds, and the box's own settings) or the scriptpath (its settings). One widget for both. | options bubble, menu, popup, settings dialog | D105, D106 |
| **spread** | One thing to choose with its options, one of which it begins with. | parameter, knob, setting (only some are) | D105 |
| **round** | One offer of a spread that is a scale: the last pick in the middle, and one option to either side. After "Show me" the next round is around the new pick; "Settled" ends them. | iteration (that is a work item's), step | D103, D106 |
| **entry** | One thing that the options hold. Four kinds are defined as data: a setting; an offered answer to the step's question, with room for a comment; "more about this"; a jump to a document, a view or another script. Only settings are built. | item (that is an MWidget's), row, option | settled 2026-12-30 |
| **open**, **a person's setting**, **fixed** (of a pick) | The three ends a pick of the live reviews can have. **Open**: still asked in rounds, when a step names it. **A person's setting**: kept, and reached from the options of the box or of the scriptpath (Ctrl + right-click); no step offers it any more. **Fixed**: no spread any more, but a named constant beside its rule. | preference (that is the app's settings file), default, hard-coded | settled 2026-12-30 |
