# Design

The look is defined in `frontend/src/index.css`. Shared parts are in `frontend/src/components/common`.

**Principles**
- Say what something is in plain words. No ids, model names or percentages without a meaning.
- One accent colour, blue, for what you can press. Green, amber and red only for results and warnings,
  always with a word or an icon next to them.
- One main button per page. One highlighted item in the menu.
- Dark by default, light on request. Fonts (Inter and Space Grotesk) are part of the app.

**Colours.** Use the names, never a hex value: `canvas` page, `surface` card, `subtle` well, `line` divider,
`field` input border, `ink` text, `muted` second text, `accent`, `good`, `warn`, `bad`, and the last four with
`-soft` for a background.

**Parts.** `Page` and `Section` for layout, `Button` and `ButtonLink`, `Loaded` for loading, empty and error
states, `Confirm` for a decision that needs a question, `Modal`, `Toast`, and `Marks` for results and scores.

**Checked by `frontend/e2e/pages.spec.ts`** on every page, in both colours, at 1280 and 390 pixels wide:
nothing sticks out sideways, no script errors, and axe finds no accessibility problem.
