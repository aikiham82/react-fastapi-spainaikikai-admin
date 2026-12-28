import { describe, it, expect } from 'vitest'
import type { Member } from '@/features/members/data/schemas/member.schema'
import {
  buildChecklistRows,
  chooseLicence,
  pendingInsuranceOf,
  renewalAssignments,
  sanitizeAssignments,
  tickAllPending,
  type ChecklistRow,
} from '../payment-checklist'

const row = (overrides: Partial<ChecklistRow> = {}): ChecklistRow => ({
  memberId: 'm-1',
  memberName: 'Nuevo Ejemplo',
  grade: 'Sin licencia',
  licence: 'kyu',
  licenceChoices: ['kyu', 'kyu_infantil', 'dan'],
  licencePaid: false,
  accidentPaid: false,
  rcPaid: false,
  isUpToDate: false,
  ...overrides,
})

describe('tickAllPending', () => {
  it('keeps the chosen licence when ticking everything pending', () => {
    const current = [{ member_id: 'm-1', member_name: 'Nuevo Ejemplo', payment_types: ['dan'] }]

    const [assignment] = tickAllPending([row()], current)

    expect(assignment.payment_types).toEqual(['dan', 'seguro_accidentes', 'seguro_rc'])
  })

  it('falls back to the default licence when nothing was chosen', () => {
    const [assignment] = tickAllPending([row()], [])

    expect(assignment.payment_types).toEqual(['kyu', 'seguro_accidentes', 'seguro_rc'])
  })

  it('leaves out the RC when the chosen licence is a title', () => {
    const current = [{ member_id: 'm-1', member_name: 'Nuevo Ejemplo', payment_types: ['shidoin'] }]

    const [assignment] = tickAllPending([row({ licenceChoices: ['kyu', 'kyu_infantil', 'dan', 'fukushidoin', 'shidoin'] })], current)

    expect(assignment.payment_types).toEqual(['shidoin', 'seguro_accidentes'])
  })
})

describe('choosing a title for a member without licence', () => {
  const newcomer = row({ licenceChoices: ['kyu', 'kyu_infantil', 'dan', 'fukushidoin', 'shidoin'] })
  const ticked = [{ member_id: 'm-1', member_name: 'Nuevo Ejemplo', payment_types: ['kyu', 'seguro_accidentes', 'seguro_rc'] }]

  it.each(['shidoin', 'fukushidoin'] as const)('choosing %s drops the RC the title already includes', (title) => {
    expect(chooseLicence(ticked, newcomer, title)[0].payment_types).toEqual([title, 'seguro_accidentes'])
  })

  it('a prefilled RC next to a title is not sent', () => {
    const prefilled = [{ ...ticked[0], payment_types: ['shidoin', 'seguro_accidentes', 'seguro_rc'] }]

    expect(sanitizeAssignments(prefilled, [newcomer])[0].payment_types).toEqual(['shidoin', 'seguro_accidentes'])
  })
})

describe('renewalAssignments', () => {
  const rows = [row(), row({ memberId: 'm-2', memberName: 'Otro Ejemplo' })]

  it('ticks only the licence when renewing a licence', () => {
    expect(renewalAssignments(rows, 'm-1', 'licencia')).toEqual([
      { member_id: 'm-1', member_name: 'Nuevo Ejemplo', payment_types: ['kyu'] },
    ])
  })

  it('ticks only that insurance when renewing an insurance', () => {
    expect(renewalAssignments(rows, 'm-1', 'rc')[0].payment_types).toEqual(['seguro_rc'])
    expect(renewalAssignments(rows, 'm-1', 'accidentes')[0].payment_types).toEqual(['seguro_accidentes'])
  })

  describe('of an instructor, whose title includes the RC', () => {
    const instructor = (licence: 'shidoin' | 'fukushidoin', overrides: Partial<ChecklistRow> = {}) =>
      row({ licence, licenceChoices: [licence, 'dan'], ...overrides })

    it.each(['shidoin', 'fukushidoin'] as const)('ticks the pending %s title when renewing the RC', (licence) => {
      expect(renewalAssignments([instructor(licence)], 'm-1', 'rc')[0].payment_types).toEqual([licence])
    })

    it('ticks nothing when the title is already paid', () => {
      expect(renewalAssignments([instructor('shidoin', { licencePaid: true })], 'm-1', 'rc')).toEqual([])
    })

    it('does not tick the title when renewing the accident insurance', () => {
      expect(renewalAssignments([instructor('shidoin')], 'm-1', 'accidentes')[0].payment_types).toEqual(['seguro_accidentes'])
    })
  })

  it('ticks nothing when that item is already paid or the member is not in the list', () => {
    expect(renewalAssignments([row({ rcPaid: true })], 'm-1', 'rc')).toEqual([])
    expect(renewalAssignments(rows, 'm-9', 'licencia')).toEqual([])
  })
})

describe('buildChecklistRows licence', () => {
  const today = new Date('2026-10-31')
  const holder = (grade: string, technical_grade: string, birth_date?: string): Member =>
    ({
      id: 'm-1',
      first_name: 'Nuevo',
      last_name: 'Ejemplo',
      birth_date,
      club_id: 'club-1',
      status: 'active',
      license_summary: { grade, technical_grade, instructor_category: 'none', status: 'active', expiration_date: null },
    }) as Member
  const rowOf = (member: Member) => buildChecklistRows([member], [], today)[0]

  it('a child holding a Kyu licence defaults to Kyu infantil', () => {
    expect(rowOf(holder('5º Kyu', 'kyu', '2017-12-20')).licence).toBe('kyu_infantil')
  })

  it('a Kyu holder aged 15 or more defaults to Kyu', () => {
    expect(rowOf(holder('Kyu Infantil', 'kyu', '2011-01-01')).licence).toBe('kyu')
  })

  it('a Kyu holder without birth date falls back to the grade text', () => {
    expect(rowOf(holder('Kyu Infantil', 'kyu')).licence).toBe('kyu_infantil')
    expect(rowOf(holder('3er Kyu', 'kyu')).licence).toBe('kyu')
  })

  it('a child holding a Kyu licence can choose Kyu infantil or Dan, an adult Kyu or Dan', () => {
    expect(rowOf(holder('5º Kyu', 'kyu', '2017-12-20')).licenceChoices).toEqual(['kyu_infantil', 'dan'])
    expect(rowOf(holder('5º Kyu', 'kyu', '1990-01-01')).licenceChoices).toEqual(['kyu', 'dan'])
  })

  it('a member without licence identified by DNI can choose any licence, Fukushidoin and Shidoin included', () => {
    const newcomer = { ...holder('', 'kyu', '1974-11-13'), license_summary: undefined, dni: '00000000T' } as Member
    expect(rowOf(newcomer).licenceChoices).toEqual(['kyu', 'kyu_infantil', 'dan', 'fukushidoin', 'shidoin'])
  })

  it('a member without licence nor DNI is never offered a title', () => {
    const newcomer = { ...holder('', 'kyu', '1974-11-13'), license_summary: undefined, dni: '' } as Member
    expect(rowOf(newcomer).licenceChoices).toEqual(['kyu', 'kyu_infantil', 'dan'])
  })

  it.each([
    ['5º Dan', 'dan', '1980-01-01', 'dan'],
    ['2º Kyu', 'kyu', '1980-01-01', 'kyu'],
    ['2º Kyu', 'kyu', '2017-12-20', 'kyu_infantil'],
  ])('a title holder with %s (%s), born %s, keeps the title or goes back to %s', (grade, technical, born, own) => {
    const base = holder(grade, technical, born)
    const titled = { ...base, license_summary: { ...base.license_summary!, instructor_category: 'fukushidoin' } } as Member
    expect(rowOf(titled).licence).toBe('fukushidoin')
    expect(rowOf(titled).licenceChoices).toEqual(['fukushidoin', own])
  })

  it('a title counts as covering the RC, so its holder is up to date without paying it', () => {
    const base = holder('5º Dan', 'dan')
    const titled = { ...base, license_summary: { ...base.license_summary!, instructor_category: 'shidoin' } } as Member
    const paid = [{ member_id: 'm-1', member_name: 'Nuevo Ejemplo', payment_types: ['shidoin', 'seguro_accidentes'] }]
    expect(buildChecklistRows([titled], paid, today)[0].isUpToDate).toBe(true)
  })

  it('a paid grade decides whether the RC is covered, not the title held today', () => {
    const paid = [{ member_id: 'm-1', member_name: 'Nuevo Ejemplo', payment_types: ['dan', 'seguro_accidentes'] }]
    const [titled] = buildChecklistRows(
      [{ ...holder('3º Dan', 'dan'), license_summary: { ...holder('3º Dan', 'dan').license_summary!, instructor_category: 'shidoin' } }],
      paid,
      today,
    )

    expect(titled.licence).toBe('dan')
    expect(titled.isUpToDate).toBe(false)
    expect(pendingInsuranceOf(titled)).toEqual(['seguro_rc'])
  })

  it('a Dan holder keeps no choice', () => {
    const row = rowOf(holder('1er Dan', 'dan', '2015-01-01'))
    expect(row.licence).toBe('dan')
    expect(row.licenceChoices).toEqual([])
  })
})

