import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { screen } from '@testing-library/react'
import { renderWithQuery, userEvent } from '@/test-utils'
import { ImportExportPage } from '../ImportExportPage'

const { exportMutate, exportInsurancesMutate, exportPaymentsMutate, isSuperAdmin } = vi.hoisted(() => ({
  exportMutate: vi.fn(),
  exportInsurancesMutate: vi.fn(),
  exportPaymentsMutate: vi.fn(),
  isSuperAdmin: { value: false },
}))

const mutation = (mutate = vi.fn()) => ({ isPending: false, mutate, mutateAsync: vi.fn() })

vi.mock('../../hooks/mutations/useImportExportMutations', () => ({
  useImportMembersMutation: () => mutation(),
  useImportLicensesMutation: () => mutation(),
  useImportInsurancesMutation: () => mutation(),
  useImportPaymentsMutation: () => mutation(),
  useExportMembersMutation: () => mutation(exportMutate),
  useExportLicensesMutation: () => mutation(),
  useExportInsurancesMutation: () => mutation(exportInsurancesMutate),
  useExportPaymentsMutation: () => mutation(exportPaymentsMutate),
}))

vi.mock('@/features/members/hooks/useMemberContext', () => ({
  useMemberContext: () => ({ filters: { limit: 10, offset: 0 } }),
}))

vi.mock('@/core/hooks/usePermissions', () => ({
  usePermissions: () => ({ isAssociationAdmin: () => isSuperAdmin.value }),
}))

const choose = async (label: string, option: string) => {
  await userEvent.click(screen.getByRole('combobox', { name: label }))
  await userEvent.click(screen.getByRole('option', { name: option }))
}

const optionsOf = async (label: string) => {
  await userEvent.click(screen.getByRole('combobox', { name: label }))
  const labels = screen.getAllByRole('option').map((option) => option.textContent)
  await userEvent.keyboard('{Escape}')
  return labels
}

const downloadExcel = () => userEvent.click(screen.getByRole('button', { name: 'Descargar Excel' }))

describe('ImportExportPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    isSuperAdmin.value = false
  })

  it('hides the type selector when only members are available', () => {
    renderWithQuery(<ImportExportPage />)
    expect(screen.queryByLabelText('¿Qué quieres descargar?')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('¿Qué quieres subir?')).not.toBeInTheDocument()
    expect(screen.getAllByText('Miembros de tu club')).toHaveLength(2)
    expect(screen.queryByRole('tab')).not.toBeInTheDocument()
  })

  it('shows the type selectors to a super admin', () => {
    isSuperAdmin.value = true
    renderWithQuery(<ImportExportPage />)
    expect(screen.getByLabelText('¿Qué quieres descargar?')).toBeInTheDocument()
    expect(screen.getByLabelText('¿Qué quieres subir?')).toBeInTheDocument()
    expect(screen.queryByText('Miembros de tu club')).not.toBeInTheDocument()
  })

  it('shows the template link and downloads the current Excel', async () => {
    renderWithQuery(<ImportExportPage />)
    await userEvent.click(screen.getByRole('button', { name: 'Descargar plantilla' }))
    expect(exportMutate).toHaveBeenCalledTimes(1)
  })

  it('keeps the column choice behind a closed Opciones section', () => {
    renderWithQuery(<ImportExportPage />)
    const details = screen.getByText('Opciones').closest('details')
    expect(details).not.toHaveAttribute('open')
    expect(screen.getByRole('heading', { name: 'Descargar Excel' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Subir Excel' })).toBeInTheDocument()
  })

  it('explains why the import button is disabled', async () => {
    renderWithQuery(<ImportExportPage />)
    expect(screen.getByRole('button', { name: 'Importar' })).toBeDisabled()
    expect(screen.getByText('Elige un archivo primero')).toBeInTheDocument()
    expect(screen.getByText('Archivo .xlsx con la primera fila de títulos')).toBeInTheDocument()

    const file = new File([new Uint8Array(12 * 1024)], 'socios.xlsx')
    await userEvent.upload(screen.getByLabelText('Archivo Excel'), file)

    expect(screen.getByRole('button', { name: 'Importar' })).toBeEnabled()
    expect(screen.queryByText('Elige un archivo primero')).not.toBeInTheDocument()
    expect(screen.getByText('socios.xlsx')).toBeInTheDocument()
    expect(screen.getByText('12 KB')).toBeInTheDocument()
  })

  describe('choosing the year of a download', () => {
    beforeEach(() => {
      vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 11, 29) })
      isSuperAdmin.value = true
    })
    afterEach(() => vi.useRealTimers())

    it('offers the payment year outside Opciones and starts at the current one', async () => {
      renderWithQuery(<ImportExportPage />)
      await choose('¿Qué quieres descargar?', 'Pagos')

      const yearSelect = screen.getByRole('combobox', { name: 'Año' })
      expect(yearSelect.closest('details')).toBeNull()
      expect(yearSelect).toHaveTextContent('2026')
      expect(yearSelect).toHaveAccessibleDescription('Pagos cobrados en ese año. La columna «Año» del Excel es el año que cubre cada pago.')
      expect(await optionsOf('Año')).toEqual(['Todos', '2026', '2025', '2024', '2023', '2022'])
    })

    it('downloads the payments of the chosen year, or every one', async () => {
      renderWithQuery(<ImportExportPage />)
      await choose('¿Qué quieres descargar?', 'Pagos')
      await choose('Año', '2025')
      await downloadExcel()
      expect(exportPaymentsMutate).toHaveBeenLastCalledWith({ year: 2025, columns: undefined })

      await choose('Año', 'Todos')
      await downloadExcel()
      expect(exportPaymentsMutate).toHaveBeenLastCalledWith({ year: undefined, columns: undefined })
    })

    it('asks for the insurance type before the year', async () => {
      renderWithQuery(<ImportExportPage />)
      await choose('¿Qué quieres descargar?', 'Seguros')

      const typeSelect = screen.getByRole('combobox', { name: 'Tipo de seguro' })
      expect(typeSelect.closest('details')).toBeNull()
      expect(typeSelect).toHaveAccessibleDescription('Elige un tipo para filtrar por año o temporada')
      expect(screen.queryByRole('combobox', { name: /^(Año|Temporada)$/ })).not.toBeInTheDocument()
    })

    it('offers seasons for accidents and calendar years for RC', async () => {
      renderWithQuery(<ImportExportPage />)
      await choose('¿Qué quieres descargar?', 'Seguros')
      await choose('Tipo de seguro', 'Accidente')
      expect(screen.queryByText('Elige un tipo para filtrar por año o temporada')).not.toBeInTheDocument()
      expect(await optionsOf('Temporada')).toEqual([
        'Todas', 'Temporada 2026-27', 'Temporada 2025-26', 'Temporada 2024-25', 'Temporada 2023-24', 'Temporada 2022-23',
      ])

      await choose('Tipo de seguro', 'Responsabilidad civil')
      expect(screen.getByRole('combobox', { name: 'Año' })).toHaveAccessibleDescription('Por el año en que se pagó o, si no consta el pago, en que se registró.')
      expect(await optionsOf('Año')).toEqual(['Todos', '2026', '2025', '2024', '2023', '2022'])
    })

    it('starts at the season in force before October', async () => {
      vi.setSystemTime(new Date(2026, 8, 30))
      renderWithQuery(<ImportExportPage />)
      await choose('¿Qué quieres descargar?', 'Seguros')
      await choose('Tipo de seguro', 'Accidente')
      expect((await optionsOf('Temporada'))[1]).toBe('Temporada 2025-26')
    })

    it('downloads the chosen season and forgets it when the type changes', async () => {
      renderWithQuery(<ImportExportPage />)
      await choose('¿Qué quieres descargar?', 'Seguros')
      await choose('Tipo de seguro', 'Accidente')
      await choose('Temporada', 'Temporada 2026-27')
      await downloadExcel()
      expect(exportInsurancesMutate).toHaveBeenLastCalledWith({ insurance_type: 'accident', year: 2027, columns: undefined })

      await choose('Tipo de seguro', 'Responsabilidad civil')
      await downloadExcel()
      expect(exportInsurancesMutate).toHaveBeenLastCalledWith({ insurance_type: 'civil_liability', year: undefined, columns: undefined })
    })

    it('lets a club download the members of a year, starting at everybody', async () => {
      isSuperAdmin.value = false
      renderWithQuery(<ImportExportPage />)
      expect(screen.getByRole('combobox', { name: 'Año' })).toHaveTextContent('Todos')
      expect(screen.getByRole('combobox', { name: 'Año' })).toHaveAccessibleDescription('Quienes eran miembros ese año, no solo las altas nuevas.')
      await downloadExcel()
      expect(exportMutate).toHaveBeenLastCalledWith({ year: undefined, columns: undefined })

      await choose('Año', '2025')
      await downloadExcel()
      expect(exportMutate).toHaveBeenLastCalledWith({ year: 2025, columns: undefined })
    })

    it('keeps each download on its own year', async () => {
      renderWithQuery(<ImportExportPage />)
      await choose('Año', '2024')
      await choose('¿Qué quieres descargar?', 'Pagos')
      expect(screen.getByRole('combobox', { name: 'Año' })).toHaveTextContent('2026')
    })

    it('offers no year for the licences', async () => {
      renderWithQuery(<ImportExportPage />)
      await choose('¿Qué quieres descargar?', 'Licencias')
      expect(screen.queryByRole('combobox', { name: 'Año' })).not.toBeInTheDocument()
    })
  })
})
