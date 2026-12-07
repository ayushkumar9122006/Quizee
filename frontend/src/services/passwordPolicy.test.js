import { describe, it, expect } from 'vitest'
import { passwordProblem, passwordStrength, MIN_LEN } from './passwordPolicy.js'

describe('passwordProblem (same rules as the backend)', () => {
  it('allows a good password', () => {
    expect(passwordProblem('Kota#Phy42', 'diya@example.com', 'Diya Sharma')).toBeNull()
  })
  it('needs at least 8 characters', () => {
    expect(MIN_LEN).toBe(8)
    expect(passwordProblem('Ab1')).toMatch(/at least 8 characters/)
  })
  it('needs a letter and a number', () => {
    expect(passwordProblem('abcdefghij')).toMatch(/letter and one number/)
    expect(passwordProblem('1234567890')).toMatch(/letter and one number/)
  })
  it('refuses common passwords and common word + digits', () => {
    expect(passwordProblem('password1')).toMatch(/too common/)
    expect(passwordProblem('aaaa1111')).toMatch(/too common/)
  })
  it('refuses a password close to the email or the name', () => {
    expect(passwordProblem('riyasharma99', 'riyasharma@gmail.com')).toMatch(/close to your email/)
    expect(passwordProblem('Kavitha2026', 'x@y.com', 'Kavitha R')).toMatch(/close to your name/)
  })
  it('refuses more than 100 characters', () => {
    expect(passwordProblem('a1'.repeat(51))).toMatch(/at most 100/)
  })
})

describe('passwordStrength', () => {
  it('0 when not allowed, 1 when OK, 2 when strong', () => {
    expect(passwordStrength('password1')).toBe(0)
    expect(passwordStrength('mango7tree')).toBe(1)
    expect(passwordStrength('Mango#7Tree')).toBe(2)
    expect(passwordStrength('mangotreeriver7')).toBe(2)
  })
})
