import { describe, expect, it, vi } from 'vitest'
import { renderHook } from '@testing-library/react'
import { usePermissions } from '../usePermissions'

const auth = vi.hoisted(() => ({ userRole: 'club_admin' }))

vi.mock('@/features/auth/hooks/useAuthContext', () => ({ useAuthContext: () => auth }))

const insuranceActionsOf = (userRole: string) => {
  auth.userRole = userRole
  const { canAccess } = renderHook(() => usePermissions()).result.current
  return ['read', 'create', 'update', 'delete'].filter((action) => canAccess({ resource: 'insurance', action }))
}

describe('usePermissions', () => {
  it('lets a club admin only read insurances, since they get them by paying', () => {
    expect(insuranceActionsOf('club_admin')).toEqual(['read'])
  })

  it('lets a super admin write insurances', () => {
    expect(insuranceActionsOf('super_admin')).toEqual(['read', 'create', 'update', 'delete'])
  })
})
