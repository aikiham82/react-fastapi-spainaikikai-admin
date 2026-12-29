import { describe, expect, it } from 'vitest'
import { getDeletionConsequence } from '../payment-labels'

describe('getDeletionConsequence', () => {
  it.each(['titulo_shidoin', 'titulo_fukushidoin'])('says a deleted %s goes back a year or is lost, with its RC', (type) => {
    expect(getDeletionConsequence(type, 2027)).toMatch(/lo perderá.*31\/12\/2026.*RC/)
  })

  it.each(['seguro_accidentes', 'seguro_rc'])('says the insurance of a deleted %s is annulled', (type) => {
    expect(getDeletionConsequence(type, 2027)).toMatch(/se anulará/)
  })

  it.each(['licencia_dan', 'licencia_kyu', 'cuota_club', 'examen_dan_1'])('says nothing else about %s', (type) => {
    expect(getDeletionConsequence(type, 2027)).toBe('')
  })
})
