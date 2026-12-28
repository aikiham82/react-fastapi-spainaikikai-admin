import { seasonLabel } from '@/core/utils/defaultPaymentYear'
import { useEffect, useMemo, useState } from 'react'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Checkbox } from '@/components/ui/checkbox'
import { Badge } from '@/components/ui/badge'
import { TriangleAlert, Users } from 'lucide-react'
import {
  manualPaymentSchema,
  PAYMENT_METHOD_LABELS,
  type ManualPaymentFormData,
} from '../data/schemas/payment-admin.schema'
import { useRegisterManualPaymentMutation } from '../hooks/mutations/usePaymentAdminMutations'
import { useAnnualPaymentPricesQuery } from '@/features/annual-payments/hooks/queries/useAnnualPaymentPricesQuery'
import { formatCurrency } from '@/core/utils/format'

interface Member {
  id: string
  name: string
}

interface ManualPaymentModalProps {
  isOpen: boolean
  onClose: () => void
  clubId: string
  clubName: string
  paymentYear: number
  members: Member[]
  isLoadingMembers: boolean
  initialPaymentTypes?: string[]
  initialPayerName?: string
}

interface MemberAssignment {
  member_id: string
  member_name: string
  payment_types: string[]
}

// Fixed catalog of assignable payment types (matches backend ManualMemberAssignmentDTO valid_types)
const PAYMENT_TYPE_OPTIONS: { value: string; label: string }[] = [
  { value: 'kyu', label: 'Licencia KYU' },
  { value: 'kyu_infantil', label: 'Licencia KYU Infantil' },
  { value: 'dan', label: 'Licencia DAN' },
  { value: 'fukushidoin', label: 'Título Fukushidoin' },
  { value: 'shidoin', label: 'Título Shidoin' },
  { value: 'seguro_accidentes', label: 'Seguro de accidentes' },
  { value: 'seguro_rc', label: 'Seguro RC' },
  { value: 'club_fee', label: 'Cuota del club' },
]

// Manual payment methods exclude redsys
const MANUAL_PAYMENT_METHODS = (
  ['cash', 'transfer', 'other'] as const
).map((key) => ({ value: key, label: PAYMENT_METHOD_LABELS[key] }))

const GRADE_TYPES = ['kyu', 'kyu_infantil', 'dan']
const TITLE_TYPES = ['fukushidoin', 'shidoin']

const currentYear = new Date().getFullYear()
const YEAR_OPTIONS = [currentYear - 1, currentYear, currentYear + 1]

export function ManualPaymentModal({
  isOpen,
  onClose,
  clubId,
  clubName,
  paymentYear,
  members,
  isLoadingMembers,
  initialPaymentTypes,
  initialPayerName = '',
}: ManualPaymentModalProps) {
  const [payerName, setPayerName] = useState('')
  const [selectedYear, setSelectedYear] = useState<number>(paymentYear)
  const [paymentMethod, setPaymentMethod] = useState<'cash' | 'transfer' | 'other'>('cash')
  const [includeClubFee, setIncludeClubFee] = useState(false)
  const [memberAssignments, setMemberAssignments] = useState<MemberAssignment[]>([])
  const [errors, setErrors] = useState<Record<string, string>>({})

  const { registerManualPayment, isLoading, isSuccess } =
    useRegisterManualPaymentMutation()
  const { data: prices } = useAnnualPaymentPricesQuery()

  const total = useMemo(() => {
    const priceOf = (type: string) => (prices as Record<string, number | undefined> | undefined)?.[type] ?? 0
    const memberTypes = memberAssignments.flatMap((a) => a.payment_types)
    const items = memberTypes.filter((t) => t !== 'club_fee').reduce((sum, t) => sum + priceOf(t), 0)
    const clubFeeCharged = includeClubFee || memberTypes.includes('club_fee')
    return items + (clubFeeCharged ? priceOf('club_fee') : 0)
  }, [memberAssignments, includeClubFee, prices])

  const mayLoseTitle = (paymentTypes: string[]) =>
    selectedYear >= currentYear &&
    paymentTypes.some((t) => GRADE_TYPES.includes(t)) &&
    !paymentTypes.some((t) => TITLE_TYPES.includes(t))

  const onlyMemberId = members.length === 1 ? members[0].id : undefined
  const onlyMemberName = members.length === 1 ? members[0].name : undefined
  const initialTypes = initialPaymentTypes?.join(',') ?? ''

  useEffect(() => {
    if (isOpen) {
      setPayerName(initialPayerName)
      setSelectedYear(paymentYear)
      setPaymentMethod('cash')
      setIncludeClubFee(false)
      setMemberAssignments(
        onlyMemberId && onlyMemberName
          ? [{ member_id: onlyMemberId, member_name: onlyMemberName, payment_types: initialTypes ? initialTypes.split(',') : [] }]
          : []
      )
      setErrors({})
    }
  }, [isOpen, paymentYear, initialPayerName, onlyMemberId, onlyMemberName, initialTypes])

  // Close on success
  useEffect(() => {
    if (isSuccess) {
      onClose()
    }
  }, [isSuccess, onClose])

  // Toggle a member selection
  const toggleMember = (member: Member) => {
    setMemberAssignments((prev) => {
      const exists = prev.find((a) => a.member_id === member.id)
      if (exists) {
        return prev.filter((a) => a.member_id !== member.id)
      }
      return [
        ...prev,
        { member_id: member.id, member_name: member.name, payment_types: [] },
      ]
    })
  }

  // Toggle a payment_type for a specific member
  const togglePaymentType = (memberId: string, paymentType: string) => {
    setMemberAssignments((prev) =>
      prev.map((a) => {
        if (a.member_id !== memberId) return a
        const hasType = a.payment_types.includes(paymentType)
        return {
          ...a,
          payment_types: hasType
            ? a.payment_types.filter((t) => t !== paymentType)
            : [...a.payment_types, paymentType],
        }
      })
    )
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()

    const payload: ManualPaymentFormData = {
      payer_name: payerName,
      club_id: clubId,
      payment_year: selectedYear,
      payment_method: paymentMethod,
      member_assignments: memberAssignments,
      include_club_fee: includeClubFee,
    }

    const result = manualPaymentSchema.safeParse(payload)

    if (!result.success) {
      const fieldErrors: Record<string, string> = {}
      result.error.issues.forEach((issue) => {
        const field = issue.path[0] as string
        if (field) {
          fieldErrors[field] = issue.message
        }
      })
      setErrors(fieldErrors)
      return
    }

    setErrors({})
    registerManualPayment(result.data)
  }

  const handleOpenChange = (open: boolean) => {
    if (!open) {
      onClose()
    }
  }

  return (
    <Dialog open={isOpen} onOpenChange={handleOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Registrar pago manual: {clubName}</DialogTitle>
          <DialogDescription className="sr-only">
            Formulario para registrar un pago manual
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div>
            <div className="grid gap-4 py-2">
              {/* Payer name */}
              <div className="grid gap-1.5">
                <Label htmlFor="payer_name">Nombre del pagador</Label>
                <Input
                  id="payer_name"
                  type="text"
                  value={payerName}
                  onChange={(e) => setPayerName(e.target.value)}
                  placeholder="Nombre completo del pagador"
                />
                {errors.payer_name && (
                  <p className="text-sm text-destructive">{errors.payer_name}</p>
                )}
              </div>

              {/* Payment year */}
              <div className="grid gap-1.5">
                <Label htmlFor="payment_year">Temporada</Label>
                <Select
                  value={String(selectedYear)}
                  onValueChange={(val) => setSelectedYear(Number(val))}
                >
                  <SelectTrigger id="payment_year" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {YEAR_OPTIONS.map((y) => (
                      <SelectItem key={y} value={String(y)}>
                        {seasonLabel(y)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                {errors.payment_year && (
                  <p className="text-sm text-destructive">{errors.payment_year}</p>
                )}
              </div>

              {/* Payment method */}
              <div className="grid gap-1.5">
                <Label htmlFor="payment_method">Método de pago</Label>
                <Select
                  value={paymentMethod}
                  onValueChange={(val) =>
                    setPaymentMethod(val as 'cash' | 'transfer' | 'other')
                  }
                >
                  <SelectTrigger id="payment_method" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {MANUAL_PAYMENT_METHODS.map(({ value, label }) => (
                      <SelectItem key={value} value={value}>
                        {label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                {errors.payment_method && (
                  <p className="text-sm text-destructive">{errors.payment_method}</p>
                )}
              </div>

              {/* Include club fee */}
              <div className="flex items-center gap-3">
                <Checkbox
                  id="include_club_fee"
                  checked={includeClubFee}
                  onCheckedChange={(checked) => setIncludeClubFee(checked === true)}
                />
                <Label htmlFor="include_club_fee" className="cursor-pointer">
                  Incluir cuota de club
                </Label>
              </div>

              {/* Inline member selection — no nested Dialog (F§ risk #1) */}
              <div className="grid gap-1.5">
                <Label className="flex items-center gap-2">
                  <Users className="h-4 w-4" />
                  Asignación de miembros
                  {memberAssignments.length > 0 && (
                    <Badge variant="secondary" className="text-xs">
                      {memberAssignments.length} {memberAssignments.length === 1 ? 'seleccionado' : 'seleccionados'}
                    </Badge>
                  )}
                </Label>

                {isLoadingMembers ? (
                  <div className="border rounded-md p-4 text-sm text-muted-foreground">
                    Cargando miembros...
                  </div>
                ) : members.length === 0 ? (
                  <div className="border rounded-md p-4 text-sm text-muted-foreground">
                    No hay miembros disponibles para este club.
                  </div>
                ) : (
                  <div className="border rounded-md">
                    <div className="p-2 space-y-1">
                      {members.map((member) => {
                        const assignment = memberAssignments.find(
                          (a) => a.member_id === member.id
                        )
                        const isSelected = !!assignment

                        return (
                          <div key={member.id} data-member-id={member.id}>
                            {/* Member row */}
                            <div className="flex items-center gap-2 px-2 py-1.5 rounded hover:bg-muted/50">
                              <Checkbox
                                id={`member-${member.id}`}
                                data-testid={`member-checkbox-${member.id}`}
                                checked={isSelected}
                                onCheckedChange={() => toggleMember(member)}
                              />
                              <label
                                htmlFor={`member-${member.id}`}
                                className="text-sm cursor-pointer flex-1 min-w-0 [overflow-wrap:anywhere]"
                              >
                                {member.name}
                              </label>
                            </div>

                            {/* Payment types sub-list — visible when member is selected.
                                Uses the fixed PAYMENT_TYPE_OPTIONS catalog, not per-member data. */}
                            {isSelected && (
                              <div className="ml-6 pl-2 border-l space-y-1 my-1">
                                {PAYMENT_TYPE_OPTIONS.map(({ value, label }) => {
                                  const hasType = assignment.payment_types.includes(value)
                                  return (
                                    <div
                                      key={value}
                                      className="flex items-center gap-2 px-2 py-1 rounded hover:bg-muted/30"
                                    >
                                      <Checkbox
                                        id={`type-${member.id}-${value}`}
                                        data-testid={`type-checkbox-${member.id}-${value}`}
                                        checked={hasType}
                                        onCheckedChange={() =>
                                          togglePaymentType(member.id, value)
                                        }
                                      />
                                      <label
                                        htmlFor={`type-${member.id}-${value}`}
                                        className="text-xs cursor-pointer"
                                      >
                                        {label}
                                      </label>
                                    </div>
                                  )
                                })}
                                {mayLoseTitle(assignment.payment_types) && (
                                  <p role="alert" className="flex items-start gap-1.5 px-2 py-1 text-xs text-warning">
                                    <TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
                                    Si consta como Shidoin o Fukushidoin, al pagar una licencia de grado dejará de serlo. Solo la
                                    Federación puede devolverle el título.
                                  </p>
                                )}
                              </div>
                            )}
                          </div>
                        )
                      })}
                    </div>
                  </div>
                )}

                {errors.member_assignments && (
                  <p className="text-sm text-destructive">{errors.member_assignments}</p>
                )}
              </div>
            </div>
          </div>

          <DialogFooter className="pt-2 sm:items-center">
            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              disabled={isLoading}
            >
              Cancelar
            </Button>
            <Button type="submit" disabled={isLoading}>
              {isLoading ? 'Registrando...' : 'Registrar'}
            </Button>
            <p className="text-[15px] text-foreground sm:order-first sm:mr-auto">
              Total: <span className="text-lg font-semibold tabular-nums">{formatCurrency(total)}</span>
            </p>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
