import { describe, it, expect } from 'vitest'
import { DEMO_QUESTIONS, DEMO_MINUTES, makeDemoQuiz, gradeDemo, clearOldDemoRuns } from './demoTest.js'
import { examOrder } from './examOrder.js'

describe('demo test', () => {
  it('has 6 questions, 1 minute each, already in Maths → Physics → Chemistry order', () => {
    expect(DEMO_QUESTIONS).toHaveLength(6)
    expect(DEMO_MINUTES).toBe(6)
    expect(examOrder(DEMO_QUESTIONS).map(q => q.id)).toEqual(DEMO_QUESTIONS.map(q => q.id))
    const quiz = makeDemoQuiz()
    expect(quiz.isDemo).toBe(true)
    expect(quiz.id).toMatch(/^demo-/)
    expect(quiz.effectiveDurationSec).toBe(360)
  })

  it('all correct = 24 / 24', () => {
    const answers = Object.fromEntries(DEMO_QUESTIONS.map((q, i) => [i, q.question_type === 'numerical' ? q.raw_answer : q.correct]))
    const r = gradeDemo(answers)
    expect(r).toMatchObject({ score: 24, max: 24, correct: 6, wrong: 0, skipped: 0 })
  })

  it('wrong single choice loses 1, wrong numerical loses 0, blank is skipped', () => {
    // Q1 single (correct = 3) wrong, Q2 numerical wrong, Q3 blank, Q4 numerical blank text, Q5 right, Q6 right
    const r = gradeDemo({ 0: 0, 1: '7', 3: '  ', 4: 0, 5: 2 })
    expect(r).toMatchObject({ score: 4 + 4 - 1, correct: 2, wrong: 2, skipped: 2 })
    expect(r.rows.map(x => x.status)).toEqual(['wrong', 'wrong', 'skipped', 'skipped', 'correct', 'correct'])
    expect(r.rows[0].yours).toBe('(A) −5')
    expect(r.rows[0].right).toBe('(D) 5')
    expect(r.rows[2].yours).toBe('—')
  })

  it('numerical answers allow a small rounding difference', () => {
    expect(gradeDemo({ 1: '1.00' }).rows[1].status).toBe('correct')
    expect(gradeDemo({ 1: '1.005' }).rows[1].status).toBe('correct')
    expect(gradeDemo({ 1: '1.1' }).rows[1].status).toBe('wrong')
  })

  it('clearOldDemoRuns removes only saved demo runs', () => {
    localStorage.setItem('quizee_attempt_u1_demo-123_answers', '{}')
    localStorage.setItem('quizee_attempt_u1_real-quiz_answers', '{}')
    clearOldDemoRuns()
    expect(Object.keys(localStorage)).toEqual(['quizee_attempt_u1_real-quiz_answers'])
  })
})
