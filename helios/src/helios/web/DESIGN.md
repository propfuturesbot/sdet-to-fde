# Helios Support console: design direction

Mode: Operate. Agents work a queue for hours; the console has to disappear into the task.

## Direction

- **Product.** The web console where Helios Support's agents read, sort and resolve the tickets that
  businesses' end users send in.
- **Character.** Steady, exact, unhurried. The tone of a good shift lead, not a dashboard trying to impress.
- **World.** A dispatch desk with carbon-copy service tickets: numbered slips, a ledger column of dates, an
  ink stamp that changes as a ticket moves through the desk. Surfaces stay a near-neutral warm grey (office
  paper under daylight); the world shows in the ink accent and in how the data is set, never in tinted panels.
- **Moments.** Two places carry the craft: the weekly intake chart on Reports (one series, the latest week in
  ink, everything else in neutral steps on a muted grid) and the ticket timeline on the ticket view.
- **Signature.** The status mark: a small circle that fills as a ticket moves along the desk. Open is an
  empty ink ring, pending is half filled, solved is full ink, closed is full grey. Always paired with the word,
  so it never carries meaning alone. It appears wherever a status appears and nowhere else.

## Scene

Agents at desks in ordinary office light, long sessions, a lot of scanning of tables. That forces a light
theme with a quiet ground, dense but calm tables and strong keyboard focus.

## System

- **Neutrals.** One warm-grey ramp: page `#f6f6f4`, raised surface `#ffffff`, second layer `#efefeb`,
  hairlines are the text colour at 10 % and 18 %. Text roles: primary `#1c1e21`, secondary `#4a4f55`,
  muted `#62676e`.
- **Accent.** Dispatch ink `#1d5a84` (hover `#174a6b`, tint `#e7eef4`). Used for the primary action, the
  current selection, links and the status mark. Nothing else.
- **Semantic colour, meaning only.** Urgent `#a3372a`, high `#8a5600`, success notice `#2f6b3a`.
- **Type.** System UI stack, one family. Ids, dates and figures use the system monospace with tabular
  figures because they are data. Weights 400, 500, 600. Sentence case everywhere, no tracked capitals,
  no italic. Scale (rem): 0.75, 0.8125, 0.875 (body), 1, 1.25, 1.5.
- **Spacing.** 4 px grid. Table rows 40 px, controls 32 px, panel padding 16-20, page edge 24-32.
- **Radius.** Controls 6, panels 8. Tags are small rectangles with radius 4, not pills.
- **Depth.** Hairlines and one surface step. No shadows except a 1 px neutral lift on the header.
- **Motion.** Colour and background transitions at 120 ms ease-out on hover and focus. Nothing loops,
  nothing enters on load.
- **Focus.** A 2 px ink outline with 2 px offset on every interactive element.

## Refused

Glows, neon, hue gradients, glass, grain, colour blobs, pill badges, uppercase tracked labels, emoji,
pulsing or looping motion, generic purple, sun imagery (the name is not a licence for rays and gradients).

## Testability

Role and accessible name come first. `data-testid` is added only where role and name would be ambiguous:
`result-count`, `status-count-<status>`, `ticket-status`, `ticket-priority`, `flash`, `stat-<name>`,
`chart-week-<n>`.
