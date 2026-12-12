/** Free trial + ₹100 / 30-day passes (Razorpay). */
import api from './api.js'

export async function getBillingStatus() {
  const { data } = await api.get('/billing/status')
  return data
}

export async function getMyPayments() {
  const { data } = await api.get('/billing/payments')
  return data
}

/** Download the PDF bill of one paid pass. */
export async function downloadBill(paymentId) {
  const res = await api.get(`/billing/payments/${paymentId}/receipt`, { responseType: 'blob' })
  const name = (res.headers?.['content-disposition'] || '').match(/filename="([^"]+)"/)?.[1] || 'QuiZee-bill.pdf'
  const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  setTimeout(() => { window.URL.revokeObjectURL(url); a.remove() }, 100)
}

export async function getSubscribers({ page = 1, q = '', status = '' } = {}) {
  const { data } = await api.get('/billing/subscribers', { params: { page, q, status } })
  return data
}

/** Admin: put a student on a tag for N days. plan: 'free' | 'main' | 'advanced' */
export async function setPlan(userId, plan, days, note = '') {
  const { data } = await api.post('/billing/set-plan', { user_id: userId, plan, days, note })
  return data
}

export async function grantDays(userId, days, note = '', plan = 'advanced') {
  const { data } = await api.post('/billing/grant', { user_id: userId, days, note, plan })
  return data
}

function loadCheckout() {
  if (window.Razorpay) return Promise.resolve()
  return new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = 'https://checkout.razorpay.com/v1/checkout.js'
    s.onload = () => resolve()
    s.onerror = () => reject(new Error('Could not load Razorpay. Check your internet and try again.'))
    document.body.appendChild(s)
  })
}

/**
 * Opens Razorpay Checkout for one pass. Resolves with the new billing status after the
 * server has checked the payment, or null if the student closed the window.
 */
export async function buyPass(plan = 'main') {
  await loadCheckout()
  const { data: order } = await api.post('/billing/order', { plan })
  return new Promise((resolve, reject) => {
    const rzp = new window.Razorpay({
      key: order.key_id,
      amount: order.amount,
      currency: order.currency,
      order_id: order.order_id,
      name: 'QuiZee',
      description: `${order.plan_name} · ${order.pass_days} days`,
      prefill: { name: order.name, email: order.email },
      theme: { color: '#6366f1' },
      handler: async resp => {
        try {
          const { data } = await api.post('/billing/verify', resp)
          resolve(data)
        } catch (e) {
          reject(new Error(e?.response?.data?.detail || 'Payment received but not confirmed yet. It will be added automatically in a few minutes.'))
        }
      },
      modal: { ondismiss: () => resolve(null) },
    })
    rzp.on('payment.failed', r => reject(new Error(r?.error?.description || 'Payment failed. No money was taken, or it will be refunded automatically.')))
    rzp.open()
  })
}
