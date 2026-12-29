import { describe, it, expect, vi, beforeEach } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import { renderWithProviders, userEvent } from '@/test-utils'
import { TransactionsSection } from '../TransactionsSection'
import type { MemberPayment } from '@/features/member-payments/data/schemas/member-payment.schema'
import { usePermissions } from '@/core/hooks/usePermissions'
// ReturnType<typeof useClubMemberPaymentsQuery> is used inline via dynamic import — no top-level import needed

// ─── Mock query hook ───────────────────────────────────────────────────────
vi.mock('@/core/hooks/usePermissions', () => ({
  usePermissions: vi.fn(() => ({ isAssociationAdmin: () => true, isClubAdmin: () => false })),
}))

vi.mock('../../hooks/queries/useClubPaymentsQueries', () => ({
  useClubMemberPaymentsQuery: vi.fn(),
  clubPaymentsKeys: {
    all: ['club-payments'],
    allClubsSummary: (year?: number) => ['club-payments', 'all-clubs-summary', year],
    clubDetail: (clubId: string, year?: number) => ['club-payments', 'club-detail', clubId, year],
    clubMemberPayments: (clubId: string, year?: number) => ['club-payments', 'club-member-payments', clubId, year],
  },
}))

// ─── Mock mutation hooks ───────────────────────────────────────────────────
const mockDeleteMemberPayment = vi.fn()

vi.mock('../../hooks/mutations/usePaymentAdminMutations', () => ({
  useDeleteMemberPaymentMutation: vi.fn(() => ({
    deleteMemberPayment: mockDeleteMemberPayment,
    isLoading: false,
    error: null,
    isSuccess: false,
  })),
  useUpdateMemberPaymentMutation: vi.fn(() => ({
    updateMemberPayment: vi.fn(),
    isLoading: false,
    error: null,
    isSuccess: false,
  })),
}))

// ─── Fixtures ─────────────────────────────────────────────────────────────
const makeMemberPayment = (overrides: Partial<MemberPayment> = {}): MemberPayment => ({
  id: 'mp-001',
  payment_id: 'pay-100',
  member_id: 'mem-001',
  club_id: 'club-001',
  payment_year: 2024,
  payment_type: 'licencia_kyu',
  concept: 'Licencia KYU 2024',
  amount: 50,
  status: 'pending',
  created_at: '2024-01-01T00:00:00Z',
  updated_at: '2024-01-01T00:00:00Z',
  ...overrides,
})

const defaultProps = {
  clubId: 'club-001',
  paymentYear: 2024,
}

describe('TransactionsSection', () => {
  const user = userEvent.setup()

  beforeEach(() => {
    vi.clearAllMocks()
  })

  // ─── Test 1: Loading state ───────────────────────────────────────────────
  describe('loading state', () => {
    it('shows a loading skeleton when the query is loading', async () => {
      const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
      vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
        data: undefined,
        isLoading: true,
        isError: false,
        error: null,
      } as ReturnType<typeof useClubMemberPaymentsQuery>)

      renderWithProviders(<TransactionsSection {...defaultProps} />)

      // The component renders skeleton placeholders while loading
      const skeletons = document.querySelectorAll('[data-slot="skeleton"]')
      expect(skeletons.length).toBeGreaterThan(0)
    })
  })

  // ─── Test 2: Data rows ───────────────────────────────────────────────────
  describe('with data', () => {
    it('renders a row per MemberPayment returned by the query', async () => {
      const payments = [
        makeMemberPayment({ id: 'mp-001', concept: 'Licencia KYU 2024', member_id: 'mem-001' }),
        makeMemberPayment({ id: 'mp-002', concept: 'Seguro RC 2024', member_id: 'mem-002', payment_type: 'seguro_rc' }),
      ]

      const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
      vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
        data: payments,
        isLoading: false,
        isError: false,
        error: null,
      } as ReturnType<typeof useClubMemberPaymentsQuery>)

      renderWithProviders(<TransactionsSection {...defaultProps} />)

      expect(screen.getByRole('cell', { name: 'Licencia KYU' })).toBeInTheDocument()
      expect(screen.getByRole('cell', { name: 'Seguro RC' })).toBeInTheDocument()
    })

    it('groups the table row actions in one menu', async () => {
      const payments = [makeMemberPayment({ member_name: 'Ana Example' })]

      const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
      vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
        data: payments,
        isLoading: false,
        isError: false,
        error: null,
      } as ReturnType<typeof useClubMemberPaymentsQuery>)

      renderWithProviders(<TransactionsSection {...defaultProps} />)

      const table = within(screen.getByRole('table'))
      expect(table.getByRole('button', { name: 'Acciones de Licencia KYU de Ana Example' })).toBeInTheDocument()
      expect(table.queryByRole('button', { name: /eliminar/i })).not.toBeInTheDocument()
    })

    it('does not show the stored concept, which holds internal keys', async () => {
      const payments = [makeMemberPayment({ concept: 'licencia_kyu - 2026' })]

      const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
      vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
        data: payments,
        isLoading: false,
        isError: false,
        error: null,
      } as ReturnType<typeof useClubMemberPaymentsQuery>)

      renderWithProviders(<TransactionsSection {...defaultProps} />)

      expect(screen.queryByText('licencia_kyu - 2026')).not.toBeInTheDocument()
      expect(screen.queryByRole('columnheader', { name: 'Concepto' })).not.toBeInTheDocument()
    })

    it('shows the member name (not the raw member_id) when provided', async () => {
      const payments = [
        makeMemberPayment({ id: 'mp-001', member_id: 'mem-001', member_name: 'Roco Prieto Jurado' }),
      ]

      const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
      vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
        data: payments,
        isLoading: false,
        isError: false,
        error: null,
      } as ReturnType<typeof useClubMemberPaymentsQuery>)

      renderWithProviders(<TransactionsSection {...defaultProps} />)

      expect(screen.getAllByText('Roco Prieto Jurado')[0]).toBeInTheDocument()
      expect(screen.queryByText('mem-001')).not.toBeInTheDocument()
    })

    it('falls back to member_id when no member name is present', async () => {
      const payments = [
        makeMemberPayment({ id: 'mp-001', member_id: 'mem-001', member_name: null }),
      ]

      const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
      vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
        data: payments,
        isLoading: false,
        isError: false,
        error: null,
      } as ReturnType<typeof useClubMemberPaymentsQuery>)

      renderWithProviders(<TransactionsSection {...defaultProps} />)

      expect(screen.getAllByText('mem-001')[0]).toBeInTheDocument()
    })
  })

  // ─── Test 3: Edit opens MemberPaymentEditModal ───────────────────────────
  describe('edit action', () => {
    it('opens MemberPaymentEditModal when the edit (pencil) button is clicked', async () => {
      const payments = [makeMemberPayment()]

      const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
      vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
        data: payments,
        isLoading: false,
        isError: false,
        error: null,
      } as ReturnType<typeof useClubMemberPaymentsQuery>)

      renderWithProviders(<TransactionsSection {...defaultProps} />)

      // Click the edit button (aria-label contains "editar" or the pencil button)
      const editBtn = screen.getAllByRole('button', { name: /editar/i })[0]
      await user.click(editBtn)

      // MemberPaymentEditModal renders with its dialog title
      await waitFor(() => {
        expect(screen.getByText(/editar línea de pago/i)).toBeInTheDocument()
      })
    })
  })

  // ─── Test 4: Delete opens ConfirmDeleteDialog ────────────────────────────
  describe('delete action', () => {
    it('opens ConfirmDeleteDialog when the delete (trash) button is clicked', async () => {
      const payments = [makeMemberPayment({ payment_type: 'titulo_shidoin', payment_year: 2027 })]

      const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
      vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
        data: payments,
        isLoading: false,
        isError: false,
        error: null,
      } as ReturnType<typeof useClubMemberPaymentsQuery>)

      renderWithProviders(<TransactionsSection {...defaultProps} />)

      // Click the delete button
      const deleteBtn = screen.getAllByRole('button', { name: /eliminar/i })[0]
      await user.click(deleteBtn)

      // ConfirmDeleteDialog (AlertDialog) renders
      await waitFor(() => {
        expect(screen.getByRole('alertdialog')).toBeInTheDocument()
      })
      expect(screen.getByRole('alertdialog')).toHaveTextContent('volverá a vencer cuando vencía antes de pagarlo')
    })
  })

  // ─── Test 5: Empty state ─────────────────────────────────────────────────
  describe('empty state', () => {
    it('shows an empty state message when there are no transactions', async () => {
      const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
      vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
        data: [] as MemberPayment[],
        isLoading: false,
        isError: false,
        error: null,
      } as unknown as ReturnType<typeof useClubMemberPaymentsQuery>)

      renderWithProviders(<TransactionsSection {...defaultProps} />)

      expect(screen.getByText(/sin transacciones/i)).toBeInTheDocument()
    })
  })

  // ─── Test 6: Confirm delete fires the mutation ───────────────────────────
  describe('confirm delete', () => {
    it('calls deleteMemberPayment with the row id when the confirm button is clicked', async () => {
      const payments = [makeMemberPayment({ id: 'mp-001' })]

      const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
      vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
        data: payments,
        isLoading: false,
        isError: false,
        error: null,
      } as ReturnType<typeof useClubMemberPaymentsQuery>)

      renderWithProviders(<TransactionsSection {...defaultProps} />)

      // 1. Open the ConfirmDeleteDialog
      const deleteBtn = screen.getAllByRole('button', { name: /eliminar/i })[0]
      await user.click(deleteBtn)

      await waitFor(() => {
        expect(screen.getByRole('alertdialog')).toBeInTheDocument()
      })

      // 2. Click the confirm button inside the dialog
      const confirmBtn = screen.getByRole('button', { name: /confirmar|eliminar|sí/i })
      await user.click(confirmBtn)

      // 3. Assert the mutation was called with the correct id
      expect(mockDeleteMemberPayment).toHaveBeenCalledWith('mp-001')
    })
  })

  it('shows when and how each paid line was paid', async () => {
    const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
    vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
      data: [makeMemberPayment({ status: 'completed', paid_at: '2026-03-03T23:30:00', payment_method: 'cash' })],
      isLoading: false,
      isError: false,
      error: null,
    } as ReturnType<typeof useClubMemberPaymentsQuery>)

    renderWithProviders(<TransactionsSection {...defaultProps} />)

    expect(screen.getByRole('columnheader', { name: 'Fecha de pago' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '04/03/2026 Efectivo' })).toBeInTheDocument()
    expect(screen.getByText('Pagado el 04/03/2026 · Efectivo')).toBeInTheDocument()
  })

  it('keeps the order the API returns', async () => {
    const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
    vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
      data: [
        makeMemberPayment({ id: 'mp-new', member_name: 'Zoe Newest' }),
        makeMemberPayment({ id: 'mp-old', member_name: 'Ana Oldest' }),
      ],
      isLoading: false,
      isError: false,
      error: null,
    } as ReturnType<typeof useClubMemberPaymentsQuery>)

    renderWithProviders(<TransactionsSection {...defaultProps} />)

    const names = screen.getAllByRole('row').slice(1).map((row) => row.textContent)
    expect(names[0]).toContain('Zoe Newest')
    expect(names[1]).toContain('Ana Oldest')
  })

  it('a club admin gets no actions on a line the federation received by card', async () => {
    vi.mocked(usePermissions).mockReturnValue({ isAssociationAdmin: () => false, isClubAdmin: () => true } as ReturnType<typeof usePermissions>)
    const { useClubMemberPaymentsQuery } = await import('../../hooks/queries/useClubPaymentsQueries')
    vi.mocked(useClubMemberPaymentsQuery).mockReturnValue({
      data: [makeMemberPayment({ received_by_card: true })],
      isLoading: false,
      isError: false,
      error: null,
    } as ReturnType<typeof useClubMemberPaymentsQuery>)

    renderWithProviders(<TransactionsSection {...defaultProps} />)

    expect(screen.queryByRole('button', { name: /editar/i })).not.toBeInTheDocument()
  })
})
