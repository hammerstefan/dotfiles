---
name: diagram-options
description: Build an HTML page that compares the options of a decision. Use it when a decision has two or more options and the reader must see how they differ. Use it for 'a comparison of the options', 'show the options side by side', or 'a diagram per option'. Not for a single diagram or a spreadsheet chart.
compatibility: Requires Python 3. The Canonical brand theme needs the diagram skill and the GitHub CLI (gh) with access to the private canonical/mermaid-brand-kit repository, and a Chrome build. Without the diagram skill, the Mermaid CLI (mmdc) renders the diagrams with the default style.
---

# Diagram options

Build one page that holds the options of a decision. The page holds a
description of each option and a diagram of each option. A shaded band marks
the steps that the option changes.

The page is the artifact. A reader compares the options in one place, sees
what each option changes, and reads why.

## Step 1: Write the spec

The spec is one JSON object. Write it to a file outside the repository, in
`~/tmp/diagram-options`, because the spec is temporary and the page is the
artifact.

The example spec in `examples/fence-options.json` is a complete spec of a
four-option decision. Copy it and edit it as the starting point. It holds
every field that the page can use.

The fields that the page needs:

- `title`, `question`, `situation`, `actors`, `answer`, and at least one option.
- One option needs `id`, `name`, `headline`, and a diagram.
- `id` holds lower case letters, digits, and dashes. It names the files.
- `restores`, `changes`, and `leaves_open` are the three short columns of the
  comparison table at the top of the page.
- `what`, `window`, and `why` are the prose of the option.

The diagram of an option takes one of two forms:

- `diagram` holds `prefix`, `steps`, and `highlight_label`. The script writes
  the Mermaid source and puts the steps in a shaded band that carries the
  label. This is the usual form.
- `diagram` holds `prefix` and `bands`. Each band holds `steps` and its own
  `highlight_label`, so an option that changes two separate places gets two
  bands.
- `source` names a Mermaid file that is already written. The script uses it
  as it is, and the band is in that file.

## Step 2: Build the page

```bash
python3 "<skill-directory>/scripts/build_options_page.py" <spec.json>
```

The script writes a fresh directory under `~/tmp/diagram-options`, named
`<slug>-<timestamp>`, and holds:

- `<option-id>.mmd` — the branded Mermaid source of every option.
- `<option-id>.svg` — the rendered diagram of every option.
- `<option-id>.png` — a picture of every diagram.
- `options.html` — the page, with the diagram of every option inlined as SVG,
  so the page needs no JavaScript and opens in any browser.

The script prints a summary of the page. The summary names the path of the
page and the path of the directory. It names the theme, every option with its
band labels, and the path of every file.

Pass `--out-dir <directory>` to choose the directory, and `--open` to open
the page in the browser of the host.

The script checks the spec before it writes anything. It writes nothing and
exits with code 2 when the spec does not hold what the page needs, and the
message names every problem. It checks the page that it built as well.

The script never writes into the repository. The directory under `~/tmp` is
the whole artifact, and it can be removed with `rm -rf`.

## Step 3: Check the result

Read the summary that the script printed, not the page. The page holds the
SVG of every diagram, so reading the page costs far more than the check is
worth.

The script checks that every option has its section and its diagram. It
checks that the band holds the steps that the option changes. It checks that
the label names the change. It checks that the comparison table names the
same options as the sections.

Look at the picture of an option when its diagram holds many steps. Check
that:

- no label overlaps another label or a line
- no text is cut off at the edge of the diagram
- the nodes are in a sensible order for the option

## Report the result

Tell the user the path of the page and the path of the directory. Name the
options the page holds. State what was not verified, when the spec says so.

When the script reports that the theme came from the local cache, say so. A
cached theme can be older than the current kit.

## Notes

- The band is a `rect` in the Mermaid source, so the steps that an option
  changes read as one block. The colour is a pale tint of the accent colour
  of the page.
- The note of the band names the change, so a reader who sees only the
  diagram knows what the option does.
- The `baseline_note` at the top of the page marks the steps that every
  option shares, so the eye goes to the difference.
- The script never writes outside the directory it chose, and two runs never
  share a directory.
