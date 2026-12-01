// Deadline spike: N students (N env) all press Submit within SPREAD seconds.
import http from 'k6/http';
import { check, sleep } from 'k6';
import exec from 'k6/execution';

const BASE = __ENV.BASE || 'http://127.0.0.1:8000';
const D = JSON.parse(open('./tokens.json'));
const Q = D.questions;
const N = Number(__ENV.N || 500);
const SPREAD = Number(__ENV.SPREAD || 10);

export const options = {
  discardResponseBodies: true,
  scenarios: { spike: { executor: 'per-vu-iterations', vus: N, iterations: 1, maxDuration: '15m' } },
  summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

export default function () {
  const s = D.students[(exec.vu.idInTest - 1) % D.students.length];
  sleep(Math.random() * SPREAD);
  const a = Q.map((q, i) => q.type === 'numerical'
    ? { question_id: q.id, response_text: String(i), time_taken_sec: 30 }
    : { question_id: q.id, selected_option: (i * 7 + exec.vu.idInTest) % 4, time_taken_sec: 30 });
  const res = http.post(`${BASE}/sessions/${s.session_id}/submit`, JSON.stringify({ answers: a, time_taken_sec: 10000 }),
    { headers: { Authorization: 'Bearer ' + s.token, 'Content-Type': 'application/json' }, timeout: '300s', tags: { name: 'submit' } });
  check(res, { ok: (x) => x.status === 200 });
}
