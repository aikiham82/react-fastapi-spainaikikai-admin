import { act, renderHook } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  useExportInsurancesMutation,
  useExportMembersMutation,
  useExportPaymentsMutation,
} from '../useImportExportMutations';

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock('../../../data/services/import-export.service', () => ({
  importExportService: {
    exportMembers: vi.fn().mockResolvedValue(new Blob()),
    exportInsurances: vi.fn().mockResolvedValue(new Blob()),
    exportPayments: vi.fn().mockResolvedValue(new Blob()),
  },
}));

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
);

describe('the name of a downloaded file', () => {
  let names: string[];

  beforeEach(() => {
    names = [];
    vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-29T12:00:00Z') });
    window.URL.createObjectURL = vi.fn(() => 'blob:file');
    window.URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      names.push(this.download);
    });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('tells the members of one year from everybody', async () => {
    const { result } = renderHook(() => useExportMembersMutation(), { wrapper });
    await act(() => result.current.mutateAsync({ year: 2025 }));
    await act(() => result.current.mutateAsync({}));
    expect(names).toEqual(['members_export_2025_2026-12-29.xlsx', 'members_export_2026-12-29.xlsx']);
  });

  it('names the season of the accident insurances and the year of the RC ones', async () => {
    const { result } = renderHook(() => useExportInsurancesMutation(), { wrapper });
    await act(() => result.current.mutateAsync({ insurance_type: 'accident', year: 2026 }));
    await act(() => result.current.mutateAsync({ insurance_type: 'civil_liability', year: 2026 }));
    expect(names).toEqual(['seguros_export_2025-26_2026-12-29.xlsx', 'seguros_export_2026_2026-12-29.xlsx']);
  });

  it('names the year of the payments, or says they are all', async () => {
    const { result } = renderHook(() => useExportPaymentsMutation(), { wrapper });
    await act(() => result.current.mutateAsync({ year: 2026 }));
    await act(() => result.current.mutateAsync({}));
    expect(names).toEqual(['pagos_export_2026_2026-12-29.xlsx', 'pagos_export_todos_2026-12-29.xlsx']);
  });
});
