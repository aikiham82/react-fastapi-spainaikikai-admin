# 🎯 A popover opened inside a dialog is modal

## 💡 Convention

A Radix `Popover` whose content can open inside a `Dialog` is declared `<Popover modal>`. Its content is portalled outside the dialog, and the dialog's scroll lock only lets the dialog's own content scroll: a non-modal popover gets every wheel and touch cancelled, so a long list inside it cannot be scrolled.

## 🏆 Benefits

- 2026-12-28: the club dropdown in "Nuevo miembro" scrolled 0 px by wheel and finger, so a super admin could only pick the first 9 of 46 clubs. The same component scrolled fine on "Pagos", where there is no dialog.
- A modal popover stacks its own scroll lock on top of the dialog's, traps focus while open and, on Escape or an outside click, closes only itself and hands focus back to its trigger.

## 👀 Examples

### ✅ Good: the shared searchable select is modal

```tsx
<Popover modal open={open} onOpenChange={setOpen}>
```

### ❌ Bad: the default, non-modal popover inside a form dialog

```tsx
<Popover open={open} onOpenChange={setOpen}>
```

The list renders, the first items are visible, and the rest are unreachable by wheel or finger.

## 🧐 Real world examples

- [`searchable-select.tsx`](../../frontend/src/components/ui/searchable-select.tsx) (club in `MemberForm`, member in `LicenseForm` and `InsuranceForm`)
- [`searchable-select.test.tsx`](../../frontend/src/components/ui/__tests__/searchable-select.test.tsx) (a wheel inside a dialog must not be cancelled)

A popover that never opens inside a dialog (the "Filtros" panel in `list-controls.tsx`, `AccountMenu`) stays non-modal: modal would lock the page behind it for no reason.

## 🔗 Related agreements

- [List screens share one pattern](list-screens-share-one-pattern.md)
- [Frontend conventions](frontend.md)
