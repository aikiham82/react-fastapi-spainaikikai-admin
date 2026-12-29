import { useState } from 'react'
import { RowActions } from '@/components/ui/list-controls'
import { StatusBadge } from '@/components/ui/status-badge'
import { paymentStatusTone } from '@/core/utils/paymentStatusTone'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useClubMemberPaymentsQuery } from '../hooks/queries/useClubPaymentsQueries'
import { useDeleteMemberPaymentMutation } from '../hooks/mutations/usePaymentAdminMutations'
import { MemberPaymentEditModal } from './MemberPaymentEditModal'
import { ConfirmDeleteDialog } from './ConfirmDeleteDialog'
import type { MemberPayment } from '@/features/member-payments/data/schemas/member-payment.schema'
import { formatCurrency } from '@/core/utils/format'
import { getDeletionConsequence, getPaidLabel, getPaidParts, getPaymentTypeLabel, getStatusLabel } from '../utils/payment-labels'
import { LineActions } from './LineActions'
import { useCanChangePaymentLine } from '../hooks/useCanChangePaymentLine'

function PaidOn({ line }: { line: MemberPayment }) {
  const parts = getPaidParts(line)
  if (!parts) return null
  return (
    <>
      <span className="block tabular-nums">{parts.date ?? 'Sin fecha de pago'}</span>
      {parts.method && <span className="block text-xs text-muted-foreground">{parts.method}</span>}
    </>
  )
}

interface TransactionsSectionProps {
  clubId: string
  paymentYear: number
}

export function TransactionsSection({ clubId, paymentYear }: TransactionsSectionProps) {
  const [editingItem, setEditingItem] = useState<MemberPayment | null>(null)
  const [deletingItem, setDeletingItem] = useState<MemberPayment | null>(null)

  const { data: memberPayments, isLoading } = useClubMemberPaymentsQuery(clubId, paymentYear)

  const { deleteMemberPayment, isLoading: isDeleting } = useDeleteMemberPaymentMutation()
  const canChangeLine = useCanChangePaymentLine()

  const handleConfirmDelete = () => {
    if (deletingItem) {
      deleteMemberPayment(deletingItem.id)
      setDeletingItem(null)
    }
  }

  // ─── Loading state ─────────────────────────────────────────────────────
  if (isLoading) {
    return (
      <div className="space-y-2">
        {[1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-12 w-full" />
        ))}
      </div>
    )
  }

  // ─── Empty state ────────────────────────────────────────────────────────
  if (!memberPayments || memberPayments.length === 0) {
    return (
      <div className="py-8 text-center">
        <p className="text-muted-foreground text-sm">Sin transacciones</p>
      </div>
    )
  }

  // ─── Data table ─────────────────────────────────────────────────────────
  return (
    <>
      <ul className="space-y-2 md:hidden">
        {memberPayments.map((mp) => {
          const paidLabel = getPaidLabel(mp)
          return (
            <li key={mp.id} className="rounded-md border p-3 space-y-2">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-sm font-medium break-words">{mp.member_name || mp.member_id}</p>
                  <p className="text-sm text-muted-foreground">{getPaymentTypeLabel(mp.payment_type)}</p>
                </div>
                <div className="text-right space-y-1">
                  <p className="text-sm font-medium tabular-nums">{formatCurrency(mp.amount)}</p>
                  <StatusBadge tone={paymentStatusTone(mp.status)}>{getStatusLabel(mp.status)}</StatusBadge>
                </div>
              </div>
              {paidLabel && <p className="text-sm text-muted-foreground">{paidLabel}</p>}
              {canChangeLine(mp) && <LineActions onEdit={() => setEditingItem(mp)} onDelete={() => setDeletingItem(mp)} />}
            </li>
          )
        })}
      </ul>

      <div className="hidden md:block rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Miembro</TableHead>
              <TableHead>Tipo</TableHead>
              <TableHead className="whitespace-nowrap">Fecha de pago</TableHead>
              <TableHead className="text-right">Importe</TableHead>
              <TableHead className="text-center">Estado</TableHead>
              <TableHead className="text-right">Acciones</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {memberPayments.map((mp) => (
              <TableRow key={mp.id}>
                <TableCell className="font-medium">
                  {mp.member_name || mp.member_id}
                </TableCell>
                <TableCell>{getPaymentTypeLabel(mp.payment_type)}</TableCell>
                <TableCell>
                  <PaidOn line={mp} />
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {formatCurrency(mp.amount)}
                </TableCell>
                <TableCell className="text-center">
                  <StatusBadge tone={paymentStatusTone(mp.status)}>
                    {getStatusLabel(mp.status)}
                  </StatusBadge>
                </TableCell>
                <TableCell className="text-right">
                  {canChangeLine(mp) && (
                    <RowActions
                      label={`${getPaymentTypeLabel(mp.payment_type)} de ${mp.member_name || mp.member_id}`}
                      actions={[
                        { label: 'Editar', onSelect: () => setEditingItem(mp) },
                        { label: 'Eliminar', destructive: true, onSelect: () => setDeletingItem(mp) },
                      ]}
                    />
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      {/* Edit modal — rendered outside the table to avoid DOM nesting issues */}
      {editingItem && (
        <MemberPaymentEditModal
          isOpen={!!editingItem}
          onClose={() => setEditingItem(null)}
          memberPayment={editingItem}
        />
      )}

      {/* Delete confirmation dialog */}
      <ConfirmDeleteDialog
        isOpen={!!deletingItem}
        onClose={() => setDeletingItem(null)}
        onConfirm={handleConfirmDelete}
        isLoading={isDeleting}
        title="Eliminar línea de pago"
        description={`¿Estás seguro de que quieres eliminar esta línea de pago? ${
          deletingItem ? getDeletionConsequence(deletingItem.payment_type, deletingItem.payment_year) : ''
        } Esta acción no se puede deshacer.`}
        requiresForce={false}
      />
    </>
  )
}
