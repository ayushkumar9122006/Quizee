/**
 * Quiz API calls — replaces localStorage quiz storage.
 * All calls go to FastAPI backend.
 */
import api from './api.js'

export async function createQuiz(quizData) {
  const { data } = await api.post('/quizzes/', quizData, { timeout: 300000 })   // a big solution PDF is compressed on the server
  return data
}

export async function getMyQuizzes() {
  const { data } = await api.get('/quizzes/my')
  return data
}

export async function getPublishedQuizzes() {
  const { data } = await api.get('/quizzes/published')
  return data
}

export async function getQuiz(quizId) {
  const { data } = await api.get(`/quizzes/${quizId}`)
  return data
}

export async function updateQuiz(quizId, updates) {
  const { data } = await api.patch(`/quizzes/${quizId}`, updates)
  return data
}

export async function publishQuiz(quizId) {
  const { data } = await api.post(`/quizzes/${quizId}/publish`)
  return data
}

export async function deleteQuiz(quizId) {
  await api.delete(`/quizzes/${quizId}`)
}

export async function uploadSolutionPdf(quizId, file) {
  const formData = new FormData()
  formData.append('file', file)
  const { data } = await api.post(`/quizzes/${quizId}/solution-pdf`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 300000,   // big PDFs are compressed on the server first
  })
  return data
}

export async function deleteSolutionPdf(quizId) {
  const { data } = await api.delete(`/quizzes/${quizId}/solution-pdf`)
  return data
}

export async function viewSolutionPdf(quizId) {
  // Safari (and other browsers) block a tab opened after a download has finished, so the tab is
  // opened right on the tap and the PDF is put into it when it arrives.
  let tab = null
  try {
    tab = window.open('', '_blank')
    if (tab) {
      tab.document.title = 'Solutions'
      tab.document.body.innerHTML = '<p style="font-family:sans-serif;padding:24px;color:#374151">Loading solutions…</p>'
    }
  } catch { tab = null }
  let response
  try {
    response = await api.get(`/quizzes/${quizId}/solution-pdf`, { responseType: 'blob' })
  } catch (err) {
    try { tab && tab.close() } catch { /* already closed */ }
    alert('Could not open the solutions. Please try again.')
    throw err
  }
  const blob = new Blob([response.data], { type: 'application/pdf' })
  const url = window.URL.createObjectURL(blob)
  if (tab && !tab.closed) {
    tab.location.href = url
  } else {
    // pop-ups blocked / installed app: save the file instead
    const a = document.createElement('a')
    a.href = url
    a.download = 'solutions.pdf'
    document.body.appendChild(a)
    a.click()
    a.remove()
  }
  setTimeout(() => window.URL.revokeObjectURL(url), 60000)
}

// Convert frontend quiz format → backend API format
export function toApiFormat(frontendQuiz, totalDurationMin = null, fallbackTimePerQMin = 5) {
  const numQuestions = (frontendQuiz.questions || []).length || 1
  let totMin = totalDurationMin !== null
    ? totalDurationMin
    : (frontendQuiz.total_duration_minutes ?? frontendQuiz.totalDurationMin ?? null)

  let timePerQSec = 300
  if (totMin !== null && totMin !== undefined && !isNaN(Number(totMin))) {
    totMin = Number(Number(totMin).toFixed(2))
    const perQMin = Number((totMin / numQuestions).toFixed(2))
    timePerQSec = Math.round(perQMin * 60)
  } else {
    const perQMin = Number(Number(fallbackTimePerQMin || 5).toFixed(2))
    timePerQSec = Math.round(perQMin * 60)
    totMin = Number((perQMin * numQuestions).toFixed(2))
  }

  return {
    title:             frontendQuiz.title || 'Untitled Quiz',
    description:       frontendQuiz.description || null,
    instructions:      frontendQuiz.instructions || null,
    solution_pdf:      frontendQuiz.solution_pdf || null,
    solution_pdf_name: frontendQuiz.solution_pdf_name || null,
    availability_start: frontendQuiz.availability_start || null,
    availability_end:   frontendQuiz.availability_end || null,
    total_duration_minutes: totMin !== null && !isNaN(totMin) ? Number(Number(totMin).toFixed(2)) : null,
    time_per_q_sec:    timePerQSec,
    is_public:         false,
    tags:              Array.isArray(frontendQuiz.tags) ? frontendQuiz.tags : (typeof frontendQuiz.tags === 'string' && frontendQuiz.tags.trim() ? frontendQuiz.tags.split(',').map(t => t.trim()) : null),
    subject:           frontendQuiz.subject || null,
    difficulty:        frontendQuiz.difficulty || null,
    questions: (frontendQuiz.questions || []).map((q, i) => {
      const isNum = (q.question_type === 'numerical')
      const pos = q.positive_marks !== undefined && q.positive_marks !== null
        ? Number(q.positive_marks)
        : (q.marks !== undefined && q.marks !== null ? Number(q.marks) : (isNum ? 4 : 1))
      const neg = q.negative_marks !== undefined && q.negative_marks !== null
        ? Number(q.negative_marks)
        : (isNum ? 1 : 0)
      const qImg = q.question_image || q.qImage || null
      const corr = q.correct_answer !== undefined ? q.correct_answer : (q.correct ?? null)
      return {
        order_index:    i,
        section:        q.section || 'General',
        subject:        q.subject || null,
        chapter:        q.chapter || null,
        chapter_source: q.chapter ? (q.chapter_source || 'admin') : null,
        chapter_confidence: q.chapter && q.chapter_source !== 'admin' ? (q.chapter_confidence ?? null) : null,
        tag_text:       q.tag_text || null,
        text:           q.text || '',
        question_image: qImg,
        content_type:   qImg ? (q.text ? 'both' : 'image') : 'text',
        correct_answer: corr,
        raw_answer:     q.raw_answer || (Array.isArray(q.correct_options) ? q.correct_options.join(', ') : null),
        question_type:  q.question_type || 'single_correct',
        match_data:     q.match_data || null,
        explanation:    q.explanation || (q.source_page ? `PDF Page ${q.source_page}` : null),
        marks:          pos,
        positive_marks: pos,
        negative_marks: neg,
        diagram:        q.diagram || null,
        explanation_image: q.explanation_image || null,
        options: (q.options || []).map((opt, j) => {
          const isImg = opt && typeof opt === 'object' && opt.type === 'image'
          const optText = isImg ? '' : (typeof opt === 'string' ? opt : (opt?.text || ''))
          const optImg = isImg ? opt.src : (opt?.image || null)
          return {
            order_index:  j,
            text:         optText,
            image:        optImg,
            content_type: (isImg || optImg) ? 'image' : 'text',
          }
        }),
      }
    }),
  }
}

export function sortQuestionsBySection(questionsList) {
  if (!questionsList || questionsList.length <= 1) return questionsList || []

  // Extract distinct sections in their order of appearance
  const seenSections = []
  questionsList.forEach(q => {
    const s = q.section || 'General'
    if (!seenSections.includes(s)) seenSections.push(s)
  })

  // Natural comparator for section names, e.g. "Section A" < "Section B"
  const sectionRank = (sec) => {
    const m = String(sec).match(/^section\s*([a-z0-9]+)/i)
    if (m) {
      const code = m[1].toUpperCase()
      if (code.length === 1 && code >= 'A' && code <= 'Z') {
        return code.charCodeAt(0) - 65
      }
      const num = parseInt(code, 10)
      if (!isNaN(num)) return num
    }
    return 1000 + seenSections.indexOf(sec)
  }

  const sortedSections = [...seenSections].sort((a, b) => {
    const rankA = sectionRank(a)
    const rankB = sectionRank(b)
    if (rankA !== rankB) return rankA - rankB
    return seenSections.indexOf(a) - seenSections.indexOf(b)
  })

  // Group questions by section, preserving original relative order
  const grouped = {}
  sortedSections.forEach(s => { grouped[s] = [] })
  questionsList.forEach(q => {
    const s = q.section || 'General'
    if (!grouped[s]) grouped[s] = []
    grouped[s].push(q)
  })

  const sorted = []
  sortedSections.forEach(s => {
    if (grouped[s]) sorted.push(...grouped[s])
  })
  return sorted
}

// Lightweight quiz card from GET /quizzes/published or /quizzes/my (no questions)
export function fromApiSummary(s) {
  return {
    ...s,
    published:        s.status === 'published',
    timePerQ:         s.time_per_q_sec,
    createdAt:        s.created_at,
    questions:        [],
    question_count:   s.question_count || 0,
    has_solution_pdf: Boolean(s.has_solution_pdf),
  }
}

// Convert backend API format → frontend format
export function fromApiFormat(apiQuiz) {
  return {
    id:                apiQuiz.id,
    title:             apiQuiz.title,
    description:       apiQuiz.description,
    instructions:      apiQuiz.instructions,
    category:          apiQuiz.category,
    solution_pdf_name: apiQuiz.solution_pdf_name,
    has_solution_pdf:  Boolean(apiQuiz.has_solution_pdf ?? apiQuiz.solution_pdf),
    total_duration_minutes: apiQuiz.total_duration_minutes,
    time_per_q_sec:    apiQuiz.time_per_q_sec,
    availability_start: apiQuiz.availability_start,
    availability_end:   apiQuiz.availability_end,
    published:         apiQuiz.status === 'published',
    timePerQ:          apiQuiz.time_per_q_sec,
    createdAt:         apiQuiz.created_at,
    questions: sortQuestionsBySection((apiQuiz.questions || []).map(q => ({
      id:             q.id,
      text:           q.text,
      qImage:         q.question_image,
      section:        q.section || 'General',
      subject:        q.subject || null,
      chapter:        q.chapter || null,
      chapter_source: q.chapter_source || null,
      correct:        q.correct_answer,
      explanation:    q.explanation,
      marks:          q.positive_marks !== undefined ? q.positive_marks : (q.marks || 1),
      positive_marks: q.positive_marks !== undefined ? q.positive_marks : (q.marks || 1),
      negative_marks: q.negative_marks !== undefined ? q.negative_marks : 0,
      diagram:        q.diagram,
      question_type:  q.question_type || 'single_correct',
      raw_answer:     q.raw_answer || null,
      match_data:     q.match_data || null,
      options: (q.options || [])
        .sort((a, b) => a.order_index - b.order_index)
        .map(opt =>
          opt.content_type === 'image'
            ? { type: 'image', src: opt.image }
            : opt.text
        ),
    }))),
  }
}

// ── Bulk Import API ──────────────────────────────────────────────────────────

const IMPORT_POLL_MS = 3000
const IMPORT_MAX_WAIT_MS = 30 * 60 * 1000

/**
 * Read a PDF for Bulk Import. The server reads it in the background (a big paper can take several
 * minutes on the small plan, longer than one request may wait): upload → job id, then ask every 3 s.
 * onWait(elapsedSec) is called while the server is still reading.
 */
export async function analyzePdfForImport(file, { defaultPosMarks = 4, defaultNegMarks = 1, defaultSection = 'General', onWait = null, pollMs = IMPORT_POLL_MS } = {}) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('default_pos_marks', defaultPosMarks)
  formData.append('default_neg_marks', defaultNegMarks)
  formData.append('default_section', defaultSection)
  const multipart = { headers: { 'Content-Type': 'multipart/form-data' } }

  let job
  try {
    ({ data: job } = await api.post('/quizzes/import/analyze-pdf/start', formData, { ...multipart, timeout: 180000 }))
  } catch (err) {
    // server not updated yet (deploys finish at different times): old one-request way
    if (![404, 405].includes(err?.response?.status)) throw err
    const { data } = await api.post('/quizzes/import/analyze-pdf', formData, { ...multipart, timeout: 300000 })
    return data
  }

  const started = Date.now()
  for (;;) {
    await new Promise(r => setTimeout(r, pollMs))
    if (Date.now() - started > IMPORT_MAX_WAIT_MS) {
      throw new Error('The server is still reading this PDF after 30 minutes. Try a smaller PDF, or try again later.')
    }
    const { data } = await api.get(`/quizzes/import/jobs/${job.job_id}`, { timeout: 60000 })
    if (data.status === 'done') return data.result
    onWait?.(data.elapsed_sec ?? Math.round((Date.now() - started) / 1000))
  }
}

export async function confirmBulkImport(quizId, questions) {
  const payload = {
    questions: questions.map((q, i) => {
      const isNum = (q.question_type === 'numerical')
      const pos = q.positive_marks !== undefined && q.positive_marks !== null ? Number(q.positive_marks) : 4
      const neg = q.negative_marks !== undefined && q.negative_marks !== null ? Number(q.negative_marks) : (isNum ? 1 : 0)
      return {
        order_index: i,
        section: q.section || 'General',
        subject: q.subject || null,
        chapter: q.chapter || null,
        chapter_source: q.chapter ? (q.chapter_source || 'admin') : null,
        text: q.text || '',
        question_image: q.question_image || q.qImage || null,
        content_type: (q.question_image || q.qImage) ? (q.text ? 'both' : 'image') : 'text',
        correct_answer: q.correct_answer ?? q.correct ?? null,
        raw_answer: q.raw_answer || null,
        question_type: q.question_type || 'single_correct',
        match_data: q.match_data || null,
        explanation: q.explanation || (q.source_page ? `PDF Page ${q.source_page}` : null),
        marks: pos,
        positive_marks: pos,
        negative_marks: neg,
        diagram: q.diagram || null,
        explanation_image: q.explanation_image || null,
        options: (q.options || []).map((opt, j) => {
          const isImg = opt && typeof opt === 'object' && opt.type === 'image'
          return {
            order_index: j,
            text: isImg ? '' : (typeof opt === 'string' ? opt : (opt.text || '')),
            image: isImg ? opt.src : (opt.image || null),
            content_type: (isImg || opt.image) ? 'image' : 'text',
          }
        }),
      }
    }),
  }
  const { data } = await api.post(`/quizzes/${quizId}/import/confirm`, payload, { timeout: 180000 })
  return data
}

export async function startQuizAttempt(quizId) {
  const { data } = await api.post(`/quizzes/${quizId}/start-attempt`)
  return data
}

export async function updateQuizAvailability(quizId, startOrObj, maybeEnd) {
  let availability_start = null
  let availability_end = null
  if (typeof startOrObj === 'object' && startOrObj !== null) {
    availability_start = startOrObj.availability_start
    availability_end = startOrObj.availability_end
  } else {
    availability_start = startOrObj
    availability_end = maybeEnd
  }
  const { data } = await api.patch(`/quizzes/${quizId}/availability`, {
    availability_start,
    availability_end,
  })
  return data
}




/** What deleting a test will erase: { title, questions, attempts, students, images } */
export async function getDeleteInfo(quizId) {
  const { data } = await api.get(`/quizzes/${quizId}/delete-info`)
  return data
}

/** JEE Advanced: link a test (Paper 1) with another (Paper 2); partnerId null unlinks. */
export async function linkPapers(quizId, partnerId) {
  const { data } = await api.put(`/quizzes/${quizId}/paper-link`, { partner_id: partnerId || null })
  return data
}

/** Paper 1 + Paper 2 together for the current student: { linked, complete, score, total_marks, rank, ... } */
export async function getCombinedResult(quizId) {
  const { data } = await api.get(`/quizzes/${quizId}/combined-result`)
  return data
}

// ── Per-question solutions read from a solution PDF ──────────────────────────
export async function readSolutionsPdf(quizId, file) {
  const formData = new FormData()
  formData.append('file', file)
  const { data } = await api.post(`/quizzes/${quizId}/solutions/read`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 300000,
  })
  return data
}

export async function saveSolutions(quizId, items) {
  const { data } = await api.put(`/quizzes/${quizId}/solutions`, { items }, { timeout: 180000 })
  return data
}

export async function deleteSolutions(quizId) {
  const { data } = await api.delete(`/quizzes/${quizId}/solutions`)
  return data
}
