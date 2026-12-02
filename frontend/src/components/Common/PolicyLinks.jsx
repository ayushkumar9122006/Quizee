/** Links to the policy pages (About, Contact, Pricing, Terms, Privacy, Refunds, Disclaimer). */
const LINKS = [
  ['/about.html', 'About us'],
  ['/contact.html', 'Contact'],
  ['/pricing.html', 'Pricing'],
  ['/terms.html', 'Terms'],
  ['/privacy.html', 'Privacy'],
  ['/refund.html', 'Refunds'],
  ['/disclaimer.html', 'Disclaimer'],
]

export default function PolicyLinks({ style }) {
  return (
    <footer style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', fontSize: 12, color: '#9ca3af', lineHeight: 2, padding: '18px 12px 26px', ...style }}>
      {LINKS.map(([href, label], i) => (
        <span key={href} style={{ whiteSpace: 'nowrap' }}>
          {i > 0 && <span aria-hidden style={{ margin: '0 6px' }}>·</span>}
          <a href={href} style={{ color: '#6b7280', textDecoration: 'none' }}>{label}</a>
        </span>
      ))}
    </footer>
  )
}
