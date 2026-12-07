import '@testing-library/jest-dom/vitest'
import { afterEach, beforeEach } from 'vitest'
import { cleanup } from '@testing-library/react'

// Clear before AND after: the exam screen may still save its place while it closes
beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  sessionStorage.clear()
})

// jsdom has no matchMedia / scrollIntoView; the exam screen calls both
if (!window.matchMedia) {
  window.matchMedia = q => ({ matches: false, media: q, onchange: null, addListener() {}, removeListener() {},
    addEventListener() {}, removeEventListener() {}, dispatchEvent() { return false } })
}
if (!Element.prototype.scrollIntoView) Element.prototype.scrollIntoView = function () {}
// jsdom cannot play media (the screen-awake helper uses a silent video)
window.HTMLMediaElement.prototype.play = function () { return Promise.resolve() }
window.HTMLMediaElement.prototype.pause = function () {}
