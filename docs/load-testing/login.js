// Login storm at exam start: RATE logins per second for DUR seconds (real bcrypt check).
import http from 'k6/http';
import { check } from 'k6';
import exec from 'k6/execution';

const BASE = __ENV.BASE || 'http://127.0.0.1:8000';
export const options = {
  discardResponseBodies: true,
  scenarios: { login: { executor: 'constant-arrival-rate', rate: Number(__ENV.RATE || 4), timeUnit: __ENV.UNIT || '1s',
    duration: (__ENV.DUR || '20') + 's', preAllocatedVUs: 400, maxVUs: 400, gracefulStop: '30s' } },
  summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};
export default function () {
  const n = String((exec.scenario.iterationInTest % Number(__ENV.STUDENTS || 2000)) + 1).padStart(5, '0');
  const res = http.post(`${BASE}/auth/login`, JSON.stringify({ email: `s${n}@loadtest.in`, password: 'Load@1234' }),
    { headers: { 'Content-Type': 'application/json' }, timeout: '120s', tags: { name: 'login' } });
  check(res, { ok: (x) => x.status === 200 });
}
