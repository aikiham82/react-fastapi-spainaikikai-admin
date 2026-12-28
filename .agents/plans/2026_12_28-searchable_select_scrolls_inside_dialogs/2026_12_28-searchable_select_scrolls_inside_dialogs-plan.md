---
name: "Searchable select scrolls inside dialogs"
description: "The searchable dropdown (club in Nuevo miembro, member in Nueva licencia and Nuevo seguro) scrolls with wheel and touch when it opens inside a dialog"
created_at: "2026-12-28T15:30:00Z"

created_by:
  tool: "Claude Code"
  model:
    name: "Claude Opus"
    version: "5.5"
    reasoning_effort: "low"

implemented_by:
  - tool: "Claude Code"
    model:
      name: "Claude Opus"
      version: "5.5"
      reasoning_effort: "low"
last_implementation_at: "2026-12-28T16:00:00Z"
has_completed_all_phases: true
---

# Searchable select scrolls inside dialogs

## Context

Guille (28/12/2026): in "Nuevo miembro" the club dropdown does not scroll; only the first 8-10 of about 50 clubs can be picked.

Root cause (reproduced on admin.spainaikikai.org with a mocked API, desktop and Pixel 7):

- `MemberForm` is a Radix `Dialog`; its `RemoveScroll` only lets the dialog content scroll (`@radix-ui/react-dialog` `shards: [contentRef]`).
- `SearchableSelect` renders its list in a `Popover` portalled outside the dialog, and the popover is non-modal (`modal` defaults to `false`), so it has no scroll lock of its own and the dialog's lock cancels wheel and touchmove on it.
- The same select outside a dialog ("Pagos") scrolls 300 px by wheel and ~230 px by touch; inside "Nuevo miembro" it scrolls 0. A local copy with `<Popover modal>` scrolls 300 px / 185 px.
- Search already works (typing "Dojo 45" finds and picks it).

Fix: `modal` on the `Popover` in `frontend/src/components/ui/searchable-select.tsx`. A modal popover registers its own `RemoveScroll` on top of the dialog's, so its list scrolls. It is the single shared component, so it also fixes the member select of `LicenseForm` and `InsuranceForm`.

### Real-data matrix (production, read only, 2026-12-28)

| Row | Where | Size | Expected |
|---|---|---|---|
| 1 | "Nuevo miembro" > Club (super admin) | 46 clubs, longest name 40 chars | wheel and touch scroll to the last club; search picks it; dialog stays open |
| 2 | "Nueva licencia" / "Nuevo seguro" > Miembro, club admin | up to 190 members in one club | list scrolls to the end |
| 3 | Same, super admin | 1144 active members | list scrolls; search picks one |
| 4 | "Pagos" > Club (no dialog) | 46 clubs | still scrolls, picking still works |
| 5 | List screens > "Filtros" > Club (`ClubFilterSelect` inside the filters popover) | 46 clubs | scrolls; picking filters and the filters panel behaves as before |
| 6 | Club admin "Nuevo miembro" | no Club field | unchanged |
| 7 | Keyboard: open, type, arrows, Enter, Escape | any | Escape closes only the dropdown; focus returns to the trigger |

Viewports: desktop 1366, mobile 360 and 390.

### Public contracts

- No endpoint, schema or Spanish copy changes.
- New test suite `frontend/src/components/ui/__tests__/searchable-select.test.tsx`:
  - `lets the wheel scroll the option list` (inside a `Dialog`, a wheel on an option is not `defaultPrevented`)
  - `closes only the option list on Escape and gives focus back to its button` (added after review: matrix row 7)
  - `finds and picks an option that is not in view` (types "Dojo 45", picks it, list closes, dialog stays open)

## Phase 1: the searchable select scrolls inside a dialog

- [x] Write `searchable-select.test.tsx` with the two cases above, 50 invented clubs; run it and see the wheel case fail.
- [x] Add `modal` to the `Popover` in `searchable-select.tsx`.
- [x] Run the new suite green, then `npm run lint`, `npm run build` and `npm run test` in `frontend/`.
- [x] STOP. Present the changes and suggest commit messages. Do not continue without explicit approval.

One-line fix rolled out by 🐢 💨 (Turbotuga™, [Codely](https://codely.com)'s mascot)
