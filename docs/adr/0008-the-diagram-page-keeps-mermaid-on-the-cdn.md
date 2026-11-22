# The diagram page keeps Mermaid on the CDN, without an integrity hash

The diagram skill writes an HTML page that renders the diagram live. The page
loads the Mermaid library from jsDelivr, pinned to the version that the local
Mermaid CLI carries. The page carries no integrity hash. It cannot carry one
in its current form. The page loads the library with a dynamic `import()`
expression, and a dynamic import has no `integrity` attribute.

On 2026-11-22 a measurement of the gap gave these numbers. The ESM entry of
Mermaid 12.2.0 statically imports 54 chunks, so every page load pulls about
1.98 MB from the CDN. The chunk requests are relative paths, and the browser
fetches them without an integrity check. An integrity hash on the entry would
cover 30 KB of that 1.98 MB. The self-contained UMD bundle,
`dist/mermaid.min.js`, is 5.5 MB in one file. A static script tag with an
integrity hash would cover all of it.

The page keeps the CDN and keeps the missing hash. The page is a local
artifact that a person opens from a `file://` URL. A compromised CDN would run
script in the origin of that page. That script can rewrite the page and send
its content out. The page holds nothing that the reader cannot already see,
and the artifact never reaches a server. The cost of closing the gap is a
permanent copy of the library beside every output, or a larger download on
every page open. Neither cost buys much for a local page.

## Considered Options

- **Vendor the ESM tree into the output directory.** Rejected: every output
  then carries about 2 MB of library files that the person never asked for.
  The copy also has to be pruned and kept current with the pinned version.
- **Use the UMD bundle with a static script tag and an integrity hash.**
  Rejected: the page grows from about 1.98 MB to 5.5 MB on every open. The
  message that tells the reader that the library cannot be loaded has to move
  from a `try` block to an `onerror` handler.
- **Add an integrity hash to the entry and stop there.** Rejected: the hash
  covers 30 KB of the 1.98 MB that the page actually loads, so it costs the
  `try` block for most of the protection.

## Consequences

- The page needs a network connection when it opens. It says so when the
  library cannot be loaded, and it does not stay blank.
- The version of the library stays pinned in the CDN URL. A change of the
  version in the Mermaid CLI changes the page.
- The rendered SVG does not use the page at all, so a render never depends on
  the CDN.
- The gap stays open on purpose. Revisit it if the page ever moves to a
  server, or if a reader needs the page to work offline.
