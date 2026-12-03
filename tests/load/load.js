import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  stages: [
    { duration: '30s', target: 10 },
    { duration: '1m30s', target: 20 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    http_req_duration: ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
    checks: ['rate>0.99'],
  },
};

const BASE = __ENV.BASE_URL;

export default function () {
  const h = http.get(`${BASE}/api/health`);
  check(h, { 'health 200': (r) => r.status === 200 });

  const l = http.get(`${BASE}/api/transactions`);
  check(l, { 'list 200': (r) => r.status === 200 });

  if (Math.random() < 0.1) {
    const body = JSON.stringify({
      amount: Math.round(Math.random() * 500) + 1,
      category: 'k6-load',
      description: 'k6-load',
    });
    const p = http.post(`${BASE}/api/transactions`, body, {
      headers: { 'Content-Type': 'application/json' },
    });
    check(p, { 'create 2xx': (r) => r.status >= 200 && r.status < 300 });
  }
  sleep(0.5);
}