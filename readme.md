# veilbreak // public pages

The public face of Veilbreak at <https://veil-break.github.io>: a static site with no build step.

| page | what it is |
| --- | --- |
| `index.html` | the Veilbreak Arcade preview: one page, six beats. A game frame stays pinned and six real captures pass through it (the menu's street, a fight, the rifts, a crossroads, a boss, the squad), each cut in behind the mark's blade as the page scrolls. A wide viewport hangs the frame beside one line of copy over a wash of the scene's own light, rain and grain; a portrait one is the frame, edge to edge, with the copy on a scrim at its foot |
| `characters/` | the fighter archive (the preview's one way out): all roster fighters, class, rarity and kit filters (shareable as `?class=…&rarity=…&kit=…&q=…`), and a dossier per fighter (`#id`) with stats, lore, compact abilities whose rank (0, 3 or 5) toggles per skill or for all at once, artwork and the complete source record. The arrows beside close (or ← →) step through the fighters the filters show, sliding the view the way it travels |
| `404.html` | signal lost (also forwards `/characters` to `/characters/`) |

## Sources

Nothing here is authored by hand that a producer owns. `tools/sync.py` derives it from sibling checkouts in a veilbreak
workspace:

| producer | output |
| --- | --- |
| the hub, `veil-break/.github-private` (`docs/games/arcade/screenshots`, the captures of the game's README) | `assets/arcade/`: for each scene of the preview (`ARCADE_SCENES` in `tools/sync.py`, in page order) a 780 × 1688 WebP shot and a small pre-blurred wash, plus `manifest.json` and `source.json` (the commit that last touched the screenshots) |
| `veil-break/characters` (`data/catalog.json`, `fighters/<id>/canonical.json`, artwork manifests, `docs/icon-vectors.json`) | `data/roster.json` (the archive's summary), `characters/data/<id>.json` (record + canonical module, loaded when a dossier opens), `characters/data/systems.json`, `characters/media/` (WebP renditions of the selected face, figure and dossier sheet, a thumbnail, the skill and class SVGs) |
| `veil-break/veilbreak-design-system` (`com.veilbreak.gui`'s web kit, `Web~/dist`) | `vendor/veilbreak/gui/` (`tokens.css`, `veilbreak.js`, fonts, `source.json`) |

```sh
python3 tools/sync.py                 # needs Pillow for changed images (pip install pillow)
python3 tools/sync.py --check         # writes nothing; exit 1 when an output is stale
python3 tools/sync.py --only arcade   # one producer (repeatable); the others' outputs are left alone
```

Artwork is selected by manifest kind and role, never by filename (the hub keeps no manifest for its screenshots, so the
scenes are named). Images re-encode only when their source bytes or the rendition recipe change (the `manifest.json`
beside them); the character renditions drop the near-invisible alpha haze (1–11) around the cutouts. Artwork and
screenshots are git-lfs in their repositories: `--check` compares pointers by their oid, and only a changed image needs
`git lfs pull` there. `roster.json` records the producer release and commit; the archive shows it.

## Design system

Every colour, font, cut size, duration and easing is a kit token from `vendor/veilbreak/gui/tokens.css`;
`styles/tokens.css` only adds page-level sizes and maps the four classes and three rarities onto kit colours.
`styles/components.css` ports the kit's cut-corner shape (`VbShape`, `--vb-cut-side 0`) to CSS: `::before` fills the
outline, `::after` frames the ring inset by the frame width, so a glow (`--glow-cta`) bleeds outside the cut and
`.shape--clip` clips content where it must. The preview's frame is that shape as a ring, and its scenes are clipped to
the same outline. Monochrome producer SVGs (skills, classes) are painted through CSS masks in the fighter's signal
colour. The one colour written out is the rain tile's stroke (a data URI cannot read a token); a test holds it to the
kit's `--text`.

Stylesheets are layered once in `styles/main.css`: `reset, kit, tokens, base, layout, components, pages, utilities,
overrides`; each page adds `styles/pages/<page>.css`.

## The preview

`styles/pages/landing.css` draws everything; `scripts/landing.js` only reads the scroll.

- A beat is one viewport of scroll. The script writes `--p` (how far the run has come, in beats) on the root, and names
  the beat on stage (`.is-on`, `html[data-beat]`) and the ones that can show (`.is-near`). Each beat derives `--t` from
  `--p` and its own `--i`: its cut starts 0.8 of a beat before it and has crossed the frame 0.2 before it, so a scene is
  a pure function of the scroll and a beat rests whole.
- Touch keeps the browser's scroll snap, one beat a swipe. A wheel or a key gets no snap (it sends a single wheel notch
  back where it came from): once the scroll rests, the script finishes the cut it started, in the direction it was
  heading, so one notch or one arrow key is one beat. `scripts/lib/run.js` is that model, pure and tested.
- What changes every frame is a clip-path, an opacity and a background position. Nothing is filtered or blended, the
  wash is blurred at sync time, and the rain is a painted tile whose position loops: a transformed or masked layer that
  size cost twice the frame time in the software rasteriser.
- Without scripting the beats are a plain column, a capture beside its lines. Under `prefers-reduced-motion` scenes
  change whole (no scrubbed cut), the rain stops and the settle is a cut.
- Captures are described in a visually hidden `figcaption`, so the description stays readable while an off-stage shot
  is hidden; a link reached by keyboard brings its beat on stage.

## Scripts

- `scripts/landing.js` over `scripts/lib/run.js` (progress, the beat on stage, where a scroll comes to rest).
- `scripts/archive/`: `main.js` (grid, filters, URL state), `dossier.js` (dialog, tabs), `json-viewer.js`, over
  `scripts/lib/`: `roster.js` (pure model: filters and their URL state, search, units), `dom.js` (with `segmented`, the
  kit's VbSegmented as a radio group), `fighter-view.js` (chips, faces), `motion.js` (kit glitch, one reveal observer).

## Verify

```sh
bun test                         # pure modules and synced-data invariants (CI runs this before deploying)
python3 tools/sync.py --check    # with the producer checkouts beside this one
python3 -m http.server 8000      # then open http://localhost:8000 (the archive fetches JSON, so file:// will not do)
```

Last verified 2026-11-28: 26 Bun tests; `tools/sync.py --only arcade --check` clean against the hub at `9e28ec7`; and
headless Chromium on the preview at 2560 × 1440, 1440 × 900, 1024 × 700, 900 × 1000, 844 × 390, 820 × 1180, 768 × 1024
and 390 × 844 with no console errors and no horizontal overflow, plus scripted checks of a wheel notch, a run of
notches, the arrow, space, page, home and end keys, the rail, the keyboard path to the archive link, reduced motion and
no scripting. The archive was loaded once after the shared styles were pruned (47 cards, a dossier opens, no console
errors). Headless Chromium rasterises in software: scrubbing the whole run held a 16.7 ms median frame there, which
says little about GPU devices. Not checked: Safari and Firefox, real devices (touch scrolling was only emulated),
screen readers.

The character and kit outputs are still the ones synced at characters 3.6.0 (`0296a5b`) and gui 0.9.2 (`71a8777`);
both producers have moved on (3.9.0 and 0.17.0), so a full `--check` reports them stale until someone resyncs.
