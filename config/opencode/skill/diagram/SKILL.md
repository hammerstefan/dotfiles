---
name: diagram
description: Create an on-brand Canonical Mermaid diagram from a description, a document, or source. Use when the user asks for a diagram, chart, architecture picture, sequence diagram, state machine, class model, C4 context, entity diagram, or Gantt chart. Also use for 'draw this', 'diagram this', or 'make a picture of'. Not for a spreadsheet chart, a bitmap, or an existing image.
compatibility: Requires Python 3, the Mermaid CLI (mmdc), the GitHub CLI (gh) with access to the private canonical/mermaid-brand-kit repository, and a Chrome build. The HTML page loads Mermaid from a CDN, so opening the page needs a network connection.
---

# Diagram

Create an on-brand Canonical Mermaid diagram. The workflow has four steps:
choose the family, author the source, render it, and check the result.

The output goes to `~/tmp/diagram` by default. The script never writes into
the repository.

## Step 1: Choose the family

Choose the Mermaid family from the meaning of the content. Do not default to a
flowchart. A flowchart says "these things connect in this direction". When the
content does not say that, another family says it better.

| The content describes | Use |
|---|---|
| Steps, a flow, a pipeline, a dependency | `flowchart` |
| A conversation between actors over time | `sequence` |
| States and the transitions between them | `state` |
| Types with attributes and their relationships | `class` |
| People, systems, and containers at one or two levels | `c4` |
| Entities and their cardinality | `er` |
| Work over time with durations | `gantt` |

These seven families are the supported set. The script rejects any other
family.

Ask the user when no family fits. Do not force a poor fit. A flowchart that
invents arrows misrepresents the content, and a sequence diagram for a static
inventory misrepresents it in a different way.

## Step 2: Author the source

Write the Mermaid source. Keep it free of frontmatter, because the script
adds the brand theme. The branded source that the script writes carries that
theme in a frontmatter block, so leave that block alone when you edit it
later.

**Never invent structure.** The source must contain only the nodes, the
connections, and the labels that the content actually states. An arrow that
the content does not state is a false claim about the system. If the content
leaves a relationship ambiguous, leave it out and tell the user.

Give the diagram an accessible title and a description. Mermaid turns them
into the title and the description of the SVG.

```
accTitle: How a user signs in
accDescr: The browser posts to the auth service. The service checks the
credentials store and returns a token to the browser.
```

For a flowchart, use the brand roles on every node:

| Role | Use for | Looks like |
|---|---|---|
| `:::leaf` | A normal item, a component, a service | Grey fill, thin black border |
| `:::child` | The same as `leaf` | Grey fill, thin black border |
| `:::panel` | A group that holds other items | Transparent, thin black border, bold label |
| `:::parent` | The same as `panel` | Transparent, thin black border, bold label |
| `:::section` | A top-level group | Transparent, thick black border, bold label |
| `:::annotation` | A note that explains, not a thing | No border, grey text |
| `:::highlight` | The one thing to look at | Black fill, white text |

Use `:::highlight` at most once per diagram. It marks a single focus.

Never use orange as a box colour. Orange is a connector colour only.

## Step 3: Render it

One command renders the diagram, writes the SVG, the HTML page, and the
picture, and checks the result. Pass the source on standard input:

```bash
python3 "<skill-directory>/scripts/diagram.py" --name <name> --stdin <<'MMD'
flowchart TD
    accTitle: How a user signs in
    B[Browser]:::leaf --> A[Auth service]:::leaf
MMD
```

The script needs Python 3, the Mermaid CLI (`mmdc`), the GitHub CLI (`gh`)
with access to the private `canonical/mermaid-brand-kit` repository, and a
Chrome build. When one of them is missing, the script says which one and
stops. Do not check them yourself before the run.

The output directory defaults to `~/tmp/diagram`, so a run never writes into
the repository or into the directory of the caller. Pass `--out-dir
<directory>` to choose another one.

- `<name>.mmd` — the branded source, with the theme inlined. Keep it, so the
  diagram can be edited and re-rendered later.
- `<name>.svg` — the rendered diagram.
- `<name>.html` — a page that renders the diagram live in a browser.
- `<name>.png` — a picture of the diagram, for the check in step 4.

The script writes nothing and exits with a non-zero code in three cases. It
cannot fetch the theme. The render fails. The output does not meet the brand
contract. Read the error message. It names the problem.

Use `--no-html` to skip the HTML page. Use `--no-source` to drop the source
file. Use `--no-png` to skip the picture. Use `--json` to print the result as
JSON.

## Step 4: Check the result

The script checks the rendered SVG against the brand contract. That check
covers colour, font, text size, corner shape, and geometry. It cannot see a
layout problem, so look at the picture.

Read `<name>.png` in the output directory. Check that:

- no label overlaps another label or a line
- no text is cut off at the edge of the diagram
- the nodes are in a sensible order for the content
- the highlight lands on the element the user cares about, if one exists

Fix the source and render again when the layout is wrong. Do not report a
diagram that you have not looked at.

## Report the result

Tell the user the paths of the SVG and the HTML page. Name the family you
used. State anything that is missing, such as a relationship you left out
because the content did not state it.

When the script reports that the theme came from the local cache, say so. A
cached theme can be older than the current kit.

## Known limits

- The C4 family draws the person as a plain circle. Mermaid writes the fill
  of a C4 box into the SVG with a rule that no stylesheet can reach. The
  script writes the brand colours into the SVG file. The HTML page renders
  in the browser, so it shows the C4 blue that Mermaid writes. Read the SVG
  file for the brand colours.
- The Mermaid CLI in Mermaid 12 does not ship the ELK layout engine, so a
  flowchart uses the Dagre layout. The brand kit prefers ELK.
- The HTML page loads the Mermaid library from the internet, from a pinned
  version on a CDN. The page needs a network connection when it opens. When
  the library cannot be loaded, the page says so instead of staying blank.
  The SVG file has no such need, because the render happens on the machine.
- The theme does not embed the Ubuntu Sans font file. A machine without
  Ubuntu Sans installed falls back to another sans-serif face.
