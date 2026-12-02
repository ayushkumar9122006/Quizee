/** Test categories: which subscription plan unlocks a test. */
export const CATEGORIES = [
  { id: 'jee_main', label: 'JEE Main', plan: 'main' },
  { id: 'jee_advanced', label: 'JEE Advanced', plan: 'advanced' },
  { id: 'part_syllabus', label: 'Part syllabus', plan: 'main' },
  { id: 'formula', label: 'Formula', plan: 'main' },
]

export function categoryLabel(id) {
  return (CATEGORIES.find(c => c.id === id) || CATEGORIES[0]).label
}

/** Who sees a test / test plan. */
export const AUDIENCES = [
  { id: 'all', label: 'All students' },
  { id: 'main', label: 'JEE Main plan only' },
  { id: 'advanced', label: 'JEE Main + Advanced plan only' },
]

export function audienceLabel(id) {
  return (AUDIENCES.find(a => a.id === id) || AUDIENCES[0]).label
}
