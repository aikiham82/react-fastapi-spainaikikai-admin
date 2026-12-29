import { describe, expect, it } from 'vitest'
import { getDeletionConsequence } from '../payment-labels'

describe('getDeletionConsequence', () => {
  it.each(['titulo_shidoin', 'titulo_fukushidoin'])('says a deleted %s goes back to its date or is lost, with its RC', (type) => {
    expect(getDeletionConsequence(type)).toMatch(/lo perderá.*cuando vencía antes.*RC/)
  })

  it.each(['seguro_accidentes', 'seguro_rc'])('says the insurance of a deleted %s is annulled', (type) => {
    expect(getDeletionConsequence(type)).toMatch(/se anulará/)
  })

  it.each(['licencia_dan', 'licencia_kyu', 'licencia_kyu_infantil'])('says a deleted %s stays in force, unpaid', (type) => {
    expect(getDeletionConsequence(type)).toMatch(/seguirá en vigor.*sin pagar/)
  })

  it.each(['cuota_club', 'examen_dan_1'])('says nothing else about %s', (type) => {
    expect(getDeletionConsequence(type)).toBe('')
  })
})
