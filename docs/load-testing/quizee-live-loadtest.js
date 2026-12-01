// QuiZee live load test (safe: read-only, one login shared by all virtual students).
//
// Run:
//   k6 run -e EMAIL=you@example.com -e PASSWORD=yourpass quizee-live-loadtest.js
// Optional:
//   -e BASE=https://quizforge-backend-qumy.onrender.com   (default)
//   -e QUIZ_ID=<a published test id>   also loads that paper, like a student opening a test
//   -e MAX=100   highest number of students at once (default 50)
//
// It stops by itself if more than 10% of requests fail.
// Use a STUDENT test account, not your admin account.

import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = (__ENV.BASE || 'https://quizforge-backend-qumy.onrender.com').replace(/\/$/, '');
const MAX = Number(__ENV.MAX || 50);
const QUIZ = __ENV.QUIZ_ID || '';

export const options = {
  stages: [
    { duration: '30s', target: Math.max(1, Math.round(MAX * 0.1)) },
    { duration: '1m', target: Math.max(1, Math.round(MAX * 0.1)) },
    { duration: '30s', target: Math.round(MAX * 0.25) },
    { duration: '1m', target: Math.round(MAX * 0.25) },
    { duration: '30s', target: Math.round(MAX * 0.5) },
    { duration: '1m', target: Math.round(MAX * 0.5) },
    { duration: '30s', target: MAX },
    { duration: '1m', target: MAX },
    { duration: '20s', target: 0 },
  ],
  thresholds: {
    http_req_failed: [{ threshold: 'rate<0.10', abortOnFail: true, delayAbortEval: '20s' }],
    http_req_duration: ['p(95)<2000'],
    'http_req_duration{name:published}': ['p(95)<2000'],
    'http_req_duration{name:notices}': ['p(95)<2000'],
    'http_req_duration{name:streak}': ['p(95)<2000'],
    'http_req_duration{name:paper}': ['p(95)<3000'],
  },
  summaryTrendStats: ['med', 'p(90)', 'p(95)', 'max'],
};

export function setup() {
  // Wake the server first: Render free sleeps after 15 min and the first call takes ~50 s.
  for (let i = 0; i < 6; i++) {
    const h = http.get(`${BASE}/health`, { timeout: '90s' });
    if (h.status === 200) break;
    sleep(10);
  }
  const r = http.post(`${BASE}/auth/login`, JSON.stringify({ email: __ENV.EMAIL, password: __ENV.PASSWORD }),
    { headers: { 'Content-Type': 'application/json' }, timeout: '60s' });
  if (r.status !== 200) throw new Error(`Login failed (${r.status}): ${r.body}`);
  return { token: r.json('access_token') };
}

export default function (data) {
  const p = { headers: { Authorization: `Bearer ${data.token}` }, timeout: '60s' };
  check(http.get(`${BASE}/quizzes/published`, Object.assign({ tags: { name: 'published' } }, p)), { 'published 200': (r) => r.status === 200 });
  sleep(1 + Math.random() * 2);
  check(http.get(`${BASE}/notices/unread-count`, Object.assign({ tags: { name: 'notices' } }, p)), { 'notices 200': (r) => r.status === 200 });
  check(http.get(`${BASE}/progress/streak`, Object.assign({ tags: { name: 'streak' } }, p)), { 'streak 200': (r) => r.status === 200 });
  if (QUIZ) {
    sleep(1 + Math.random() * 2);
    check(http.get(`${BASE}/quizzes/${QUIZ}`, Object.assign({ tags: { name: 'paper' } }, p)), { 'paper 200': (r) => r.status === 200 });
  }
  sleep(3 + Math.random() * 4);
}
