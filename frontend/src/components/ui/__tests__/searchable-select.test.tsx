import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog';
import { SearchableSelect } from '@/components/ui/searchable-select';

const clubs = Array.from({ length: 50 }, (_, index) => {
  const number = String(index + 1).padStart(2, '0');
  return { value: `club-${number}`, label: `Dojo ${number}` };
});

const renderInDialog = () => {
  const onValueChange = vi.fn();
  render(
    <Dialog open>
      <DialogContent>
        <DialogTitle>Nuevo miembro</DialogTitle>
        <DialogDescription>Rellena los datos</DialogDescription>
        <SearchableSelect options={clubs} value="" onValueChange={onValueChange} searchPlaceholder="Buscar club..." />
      </DialogContent>
    </Dialog>
  );
  return onValueChange;
};

const makeScrollable = (list: HTMLElement) => {
  list.style.overflowY = 'auto';
  Object.defineProperty(list, 'scrollHeight', { configurable: true, value: 1600 });
  Object.defineProperty(list, 'clientHeight', { configurable: true, value: 300 });
};

describe('SearchableSelect inside a dialog', () => {
  it('lets the wheel scroll the option list', async () => {
    renderInDialog();
    await userEvent.click(screen.getByRole('combobox'));
    makeScrollable(screen.getByRole('listbox'));
    const wheelGoesThrough = fireEvent.wheel(screen.getByRole('option', { name: 'Dojo 01' }), { deltaY: 100 });

    expect(wheelGoesThrough).toBe(true);
  });

  it('closes only the option list on Escape and gives focus back to its button', async () => {
    renderInDialog();
    await userEvent.click(screen.getByRole('combobox'));

    await userEvent.keyboard('{Escape}');

    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Nuevo miembro' })).toBeInTheDocument();
    expect(screen.getByRole('combobox')).toHaveFocus();
  });

  it('finds and picks an option that is not in view', async () => {
    const onValueChange = renderInDialog();
    await userEvent.click(screen.getByRole('combobox'));

    await userEvent.type(screen.getByPlaceholderText('Buscar club...'), 'Dojo 45');
    await userEvent.click(screen.getByRole('option', { name: 'Dojo 45' }));

    expect(onValueChange).toHaveBeenCalledWith('club-45');
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Nuevo miembro' })).toBeInTheDocument();
  });
});
