// During-exam traffic mix at a fixed request rate (RATE env), for DUR seconds.
// One "iteration" = one request a student's browser makes while writing the test.
import http from 'k6/http';
import { check } from 'k6';
import exec from 'k6/execution';

const BASE = __ENV.BASE || 'http://127.0.0.1:8000';
const D = JSON.parse(open('./tokens.json'));
const Q = D.questions;

export const options = {
  discardResponseBodies: true,
  scenarios: {
    exam: {
      executor: 'constant-arrival-rate',
      rate: Number(__ENV.RATE || 20), timeUnit: '1s',
      duration: (__ENV.DUR || '30') + 's',
      preAllocatedVUs: Number(__ENV.VUS || 300), maxVUs: Number(__ENV.VUS || 300),
      gracefulStop: '10s',
    },
  },
  thresholds: { http_req_failed: ['rate<0.01'], 'http_req_duration{name:autosave}': ['max>=0'], 'http_req_duration{name:start/resume}': ['max>=0'], 'http_req_duration{name:load paper}': ['max>=0'], 'http_req_duration{name:published}': ['max>=0'], 'http_req_duration{name:notices}': ['max>=0'] },
  summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

function answers(n) {
  const a = [];
  for (let i = 0; i < n; i++) {
    const q = Q[i];
    if (q.type === 'numerical') a.push({ question_id: q.id, response_text: String(i), time_taken_sec: 20 });
    else a.push({ question_id: q.id, selected_option: i % 4, time_taken_sec: 20 });
  }
  return a;
}

export default function () {
  const s = D.students[exec.scenario.iterationInTest % D.students.length];
  const h = { headers: { Authorization: 'Bearer ' + s.token, 'Content-Type': 'application/json' }, timeout: '60s' };
  const r = Math.random();
  let res;
  if (r < 0.70) {
    // autosave every 30 s with a growing answer sheet (15-75 answers)
    const n = 15 + Math.floor(Math.random() * 60);
    res = http.put(`${BASE}/sessions/${s.session_id}/autosave`, JSON.stringify({ answers: answers(n), time_taken_sec: 900 }), Object.assign({ tags: { name: 'autosave' } }, h));
  } else if (r < 0.80) {
    res = http.post(`${BASE}/quizzes/${D.live}/start-attempt`, null, Object.assign({ tags: { name: 'start/resume' } }, h));
  } else if (r < 0.90) {
    res = http.get(`${BASE}/quizzes/${D.live}`, Object.assign({ tags: { name: 'load paper' } }, h));
  } else if (r < 0.95) {
    res = http.get(`${BASE}/quizzes/published`, Object.assign({ tags: { name: 'published' } }, h));
  } else {
    res = http.get(`${BASE}/notices/unread-count`, Object.assign({ tags: { name: 'notices' } }, h));
  }
  check(res, { ok: (x) => x.status >= 200 && x.status < 300 });
}
