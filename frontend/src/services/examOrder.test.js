import { describe, it, expect } from 'vitest'
import { examOrder, subjectKey } from './examOrder.js'

const q = (id, subject, section = '') => ({ id, subject, section })

describe('examOrder', () => {
  const paper = [q(1, 'Physics'), q(2, 'Chemistry'), q(3, 'Mathematics'), q(4, 'Physics'), q(5, 'Mathematics'), q(6, '')]

  it('JEE Main shows Mathematics → Physics → Chemistry and keeps the order inside a subject', () => {
    expect(examOrder(paper, 'jee_main').map(x => x.id)).toEqual([3, 5, 1, 4, 2, 6])
  })
  it('part syllabus and formula tests use the same order', () => {
    expect(examOrder(paper, 'part_syllabus').map(x => x.id)).toEqual([3, 5, 1, 4, 2, 6])
    expect(examOrder(paper, 'formula').map(x => x.id)).toEqual([3, 5, 1, 4, 2, 6])
  })
  it('JEE Advanced keeps the paper order', () => {
    expect(examOrder(paper, 'jee_advanced')).toBe(paper)
  })
  it('does not change the list it was given', () => {
    const copy = paper.map(x => x.id)
    examOrder(paper)
    expect(paper.map(x => x.id)).toEqual(copy)
  })
  it('reads the subject from the section name too', () => {
    expect(subjectKey({ section: 'Maths · Section B (Numerical)' })).toBe('mathematics')
    expect(subjectKey({ subject: 'PHYSICS' })).toBe('physics')
    expect(subjectKey({ subject: 'Chem' })).toBe('chemistry')
    expect(subjectKey({ subject: 'Biology' })).toBeNull()
  })
})
