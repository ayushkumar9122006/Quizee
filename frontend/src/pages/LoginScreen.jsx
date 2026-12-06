import { useState, useEffect } from 'react'
import { GraduationCap, Settings, KeyRound, Mail, Lock, Timer, Target, NotebookPen, ChevronRight } from 'lucide-react'
import PolicyLinks from '../components/Common/PolicyLinks.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { sendForgotOtp, verifyForgotOtp, resetPasswordWithOtp } from '../services/authService.js'
import PasswordInput from '../components/Common/PasswordInput.jsx'
import PasswordCheck from '../components/Common/PasswordCheck.jsx'
import { passwordProblem } from '../services/passwordPolicy.js'
import GoogleSignInButton from '../components/Common/GoogleSignInButton.jsx'

// Login / sign-up frame: brand panel on the left (laptops), the form on the right.
function AuthShell({ children }) {
  return (
    <div className="auth-shell">
      <aside className="auth-brand">
        <span className="auth-orb" aria-hidden style={{ width: 340, height: 340, left: -80, top: -60, background: '#818cf8' }} />
        <span className="auth-orb" aria-hidden style={{ width: 300, height: 300, right: -60, bottom: -40, background: '#a855f7', animationDelay: '-7s' }} />
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div className="brand-mark" aria-hidden>Q</div>
          <span style={{ fontWeight: 800, fontSize: 18, color: '#fff', letterSpacing: '-.03em' }}>QuiZee</span>
        </div>
        <div>
          <h1>JEE mock tests that show you what to fix next.</h1>
          <p className="auth-lead">Write full JEE Main and Advanced papers in a real exam screen, then see exactly where your marks went.</p>
          <ul className="auth-points">
            <li><span className="ic"><Timer size={16} aria-hidden /></span><span><b>Real exam screen.</b> Timer, question palette, mark for review and the official marking. Your answers are saved as you go.</span></li>
            <li><span className="ic"><Target size={16} aria-hidden /></span><span><b>Analysis after every test.</b> Rank, marks lost by chapter, and the reason behind each mistake.</span></li>
            <li><span className="ic"><NotebookPen size={16} aria-hidden /></span><span><b>Mistake Notebook.</b> Every wrong or skipped question comes back until you get it right.</span></li>
          </ul>
        </div>
        <div className="auth-small">JEE Main · JEE Advanced · Part syllabus tests</div>
      </aside>
      <main className="auth-main"><div className="auth-main-inner">{children}</div></main>
    </div>
  )
}

export default function LoginScreen() {
  const { login, register, loginWithGoogle } = useAuth()

  const [role,  setRole]  = useState(null)       // null | 'admin' | 'student'
  const [mode,  setMode]  = useState('login')    // 'login' | 'register'
  const [form,  setForm]  = useState({ email: '', name: '', password: '' })
  const [err,   setErr]   = useState('')
  const [busy,  setBusy]  = useState(false)

  // ── Password recovery state ────────────────────────────────────────────────
  const [isRecovering,     setIsRecovering]     = useState(false)
  const [recoveryStep,     setRecoveryStep]     = useState(1) // 1: email, 2: otp, 3: reset, 4: success
  const [recoveryEmail,    setRecoveryEmail]    = useState('')
  const [recoveryOtp,      setRecoveryOtp]      = useState('')
  const [newPassword,      setNewPassword]      = useState('')
  const [confirmPassword,  setConfirmPassword]  = useState('')
  const [resetToken,       setResetToken]       = useState('')
  const [resendCooldown,   setResendCooldown]   = useState(0)
  const [recoveryMsg,      setRecoveryMsg]      = useState('')

  const up = (k, v) => setForm(f => ({ ...f, [k]: v }))

  // Countdown timer for OTP resend cooldown
  useEffect(() => {
    if (resendCooldown <= 0) return
    const timer = setInterval(() => {
      setResendCooldown(c => Math.max(0, c - 1))
    }, 1000)
    return () => clearInterval(timer)
  }, [resendCooldown])

  // "Continue with Google"
  const handleGoogle = async (credential) => {
    setErr(''); setBusy(true)
    try {
      await loginWithGoogle({ credential, role: role === 'admin' ? 'admin' : 'student' })
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Google sign-in failed. Try again or use your password.')
    } finally {
      setBusy(false)
    }
  }

  // Normal login / register submit
  const handleSubmit = async () => {
    setErr(''); setBusy(true)
    try {
      if (mode === 'login') {
        await login({ email: form.email.trim(), password: form.password })
      } else {
        if (!form.name.trim()) { setErr('Name is required.'); setBusy(false); return }
        const bad = passwordProblem(form.password, form.email.trim(), form.name.trim())
        if (bad) { setErr(bad); setBusy(false); return }
        await register({ email: form.email.trim(), name: form.name.trim(), password: form.password, role })
      }
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Something went wrong. Try again.')
    } finally {
      setBusy(false)
    }
  }

  // Start password recovery
  const handleStartRecovery = () => {
    setIsRecovering(true)
    setRecoveryStep(1)
    setRecoveryEmail(form.email.trim() || '')
    setRecoveryOtp('')
    setNewPassword('')
    setConfirmPassword('')
    setResetToken('')
    setErr('')
    setRecoveryMsg('')
  }

  // Cancel recovery and return to sign in
  const handleCancelRecovery = () => {
    setIsRecovering(false)
    setRecoveryStep(1)
    setErr('')
    setRecoveryMsg('')
  }

  // Step 1: Send OTP to email
  const handleSendOtp = async () => {
    setErr(''); setRecoveryMsg('')
    const email = recoveryEmail.trim()
    if (!email || !email.includes('@')) {
      setErr('Please enter a valid email address.')
      return
    }

    setBusy(true)
    try {
      const res = await sendForgotOtp({ email, role: role || 'student' })
      setRecoveryMsg(res.message || 'If an account exists with this email, a verification code has been sent.')
      setRecoveryStep(2)
      setResendCooldown(60)
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Unable to send verification code. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  // Step 2: Resend OTP
  const handleResendOtp = async () => {
    if (resendCooldown > 0 || busy) return
    setErr(''); setRecoveryMsg('')
    setBusy(true)
    try {
      const res = await sendForgotOtp({ email: recoveryEmail.trim(), role: role || 'student' })
      setRecoveryMsg(res.message || 'A new verification code has been sent to your email.')
      setResendCooldown(60)
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Failed to resend code. Please try again later.')
    } finally {
      setBusy(false)
    }
  }

  // Step 2: Verify OTP
  const handleVerifyOtp = async () => {
    setErr(''); setRecoveryMsg('')
    const otp = recoveryOtp.trim()
    if (!otp || otp.length < 4) {
      setErr('Please enter the verification code sent to your email.')
      return
    }

    setBusy(true)
    try {
      const res = await verifyForgotOtp({ email: recoveryEmail.trim(), otp, role: role || 'student' })
      setResetToken(res.reset_token)
      setRecoveryStep(3)
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Invalid or expired code. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  // Step 3: Set new password
  const handleResetPassword = async () => {
    setErr(''); setRecoveryMsg('')
    const bad = passwordProblem(newPassword, recoveryEmail.trim())
    if (bad) {
      setErr(bad)
      return
    }
    if (newPassword !== confirmPassword) {
      setErr('Passwords do not match.')
      return
    }

    setBusy(true)
    try {
      await resetPasswordWithOtp({
        email: recoveryEmail.trim(),
        reset_token: resetToken,
        new_password: newPassword,
        role: role || 'student'
      })
      setRecoveryStep(4)
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Failed to reset password. Please start recovery again.')
    } finally {
      setBusy(false)
    }
  }

  // ── Role picker ──────────────────────────────────────────────────────────────
  if (!role) return (
    <AuthShell>
      <div style={{ marginBottom:'1.8rem' }}>
        <div className="brand-mark" style={{ width:52,height:52,borderRadius:15,fontSize:24,marginBottom:18 }} aria-hidden>Q</div>
        <h1 style={{ fontSize:28,fontWeight:800,margin:'0 0 6px',color:'#0f172a',letterSpacing:'-.03em' }}>Welcome to QuiZee</h1>
        <p style={{ color:'#64748b', margin:0, fontSize:15 }}>Choose how you want to sign in.</p>
      </div>
      <div style={{ display:'grid', gap:12, width:'100%' }}>
        {[
          { icon:<GraduationCap size={26} aria-hidden />, title:"I'm a Student", desc:'Write tests, see your rank and fix your mistakes', r:'student', accent:'#6366f1' },
          { icon:<Settings size={26} aria-hidden />, title:"I'm an Admin",  desc:'Import papers, publish tests and track students',  r:'admin',   accent:'#8b5cf6' },
        ].map(({ icon,title,desc,r,accent }) => (
          <button key={r} className="role-btn" onClick={() => { setRole(r); setMode('login'); setIsRecovering(false); setErr('') }}>
            <div style={{ width:48,height:48,borderRadius:13,background:`${accent}14`,display:'flex',alignItems:'center',justifyContent:'center',flexShrink:0,color:accent }}>{icon}</div>
            <div style={{ flex:1 }}>
              <div style={{ fontWeight:700,fontSize:15,marginBottom:3,color:'#0f172a' }}>{title}</div>
              <div style={{ fontSize:13,color:'#64748b' }}>{desc}</div>
            </div>
            <ChevronRight size={18} color="#94a3b8" aria-hidden />
          </button>
        ))}
      </div>
      <PolicyLinks style={{ padding: '22px 0 0' }} />
    </AuthShell>
  )

  // ── Password Recovery Flow View ────────────────────────────────────────────
  if (isRecovering) {
    return (
      <AuthShell>
        <div className="login-card" style={{ maxWidth: 440, width: '100%' }}>
          <button className="btn-ghost" onClick={handleCancelRecovery} style={{ marginBottom: 18 }}>
            ← Back to Sign In
          </button>

          {/* Step 1: Enter email */}
          {recoveryStep === 1 && (
            <div>
              <div style={{ textAlign:'center', marginBottom: 20 }}>
                <div style={{ width: 54, height: 54, borderRadius: 16, background: '#ede9fe', display:'flex', alignItems:'center', justifyContent:'center', fontSize: 26, margin:'0 auto 12px' }}>
                  <KeyRound size={26} aria-hidden />
                </div>
                <h2 style={{ fontSize: 22, fontWeight: 800, margin: '0 0 6px', color: '#111827' }}>
                  Forgot Password?
                </h2>
                <p style={{ color: '#6b7280', fontSize: 13.5, margin: 0, lineHeight: 1.5 }}>
                  Enter the email address associated with your {role === 'admin' ? 'Admin' : 'QuiZee'} account.
                </p>
              </div>

              <div style={{ display: 'grid', gap: 14 }}>
                <div>
                  <label className="lbl">Email Address</label>
                  <input
                    className="inp"
                    type="email"
                    value={recoveryEmail}
                    onChange={e => setRecoveryEmail(e.target.value)}
                    placeholder="you@example.com"
                    onKeyDown={e => e.key === 'Enter' && handleSendOtp()}
                    autoFocus
                  />
                </div>

                {err && (
                  <div style={{ padding:'9px 12px', background:'#fef2f2', border:'1px solid #fca5a5', borderRadius:8, fontSize:13, color:'#dc2626', fontWeight:600 }}>
                    {err}
                  </div>
                )}

                <button
                  className="btn-pri"
                  style={{ width: '100%', padding: '12px', marginTop: 4 }}
                  onClick={handleSendOtp}
                  disabled={busy}
                >
                  {busy ? 'Sending OTP...' : 'Send OTP →'}
                </button>

                <button
                  type="button"
                  onClick={handleCancelRecovery}
                  style={{ background: 'none', border: 'none', color: '#6b7280', fontSize: 13, cursor: 'pointer', padding: '6px', fontWeight: 600 }}
                >
                  Cancel & Return to Sign In
                </button>
              </div>
            </div>
          )}

          {/* Step 2: Verify OTP */}
          {recoveryStep === 2 && (
            <div>
              <div style={{ textAlign:'center', marginBottom: 20 }}>
                <div style={{ width: 54, height: 54, borderRadius: 16, background: '#ede9fe', display:'flex', alignItems:'center', justifyContent:'center', fontSize: 26, margin:'0 auto 12px' }}>
                  <Mail size={26} aria-hidden />
                </div>
                <h2 style={{ fontSize: 22, fontWeight: 800, margin: '0 0 6px', color: '#111827' }}>
                  Verify Your Email
                </h2>
                <p style={{ color: '#6b7280', fontSize: 13.5, margin: 0, lineHeight: 1.5 }}>
                  We have sent a verification code to <strong style={{ color: '#111827' }}>{recoveryEmail}</strong>.
                </p>
              </div>

              {recoveryMsg && (
                <div style={{ marginBottom: 14, padding:'9px 12px', background:'#f0fdf4', border:'1px solid #86efac', borderRadius:8, fontSize:13, color:'#166534', fontWeight:600 }}>
                  {recoveryMsg}
                </div>
              )}

              <div style={{ display: 'grid', gap: 14 }}>
                <div>
                  <label className="lbl">Enter 6-Digit OTP</label>
                  <input
                    className="inp"
                    type="text"
                    maxLength={6}
                    value={recoveryOtp}
                    onChange={e => setRecoveryOtp(e.target.value.replace(/\D/g, ''))}
                    placeholder="• • • • • •"
                    style={{ letterSpacing: '0.4em', textAlign: 'center', fontSize: 20, fontWeight: 700 }}
                    onKeyDown={e => e.key === 'Enter' && handleVerifyOtp()}
                    autoFocus
                  />
                </div>

                {err && (
                  <div style={{ padding:'9px 12px', background:'#fef2f2', border:'1px solid #fca5a5', borderRadius:8, fontSize:13, color:'#dc2626', fontWeight:600 }}>
                    {err}
                  </div>
                )}

                <button
                  className="btn-pri"
                  style={{ width: '100%', padding: '12px', marginTop: 4 }}
                  onClick={handleVerifyOtp}
                  disabled={busy}
                >
                  {busy ? 'Verifying OTP...' : 'Verify OTP →'}
                </button>

                <div style={{ textAlign: 'center', marginTop: 8 }}>
                  {resendCooldown > 0 ? (
                    <span style={{ fontSize: 13, color: '#9ca3af' }}>
                      Resend OTP in <strong>{resendCooldown}s</strong>
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={handleResendOtp}
                      disabled={busy}
                      style={{ background: 'none', border: 'none', color: '#6366f1', fontSize: 13, cursor: 'pointer', fontWeight: 700, padding: 0 }}
                    >
                      Resend OTP
                    </button>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Step 3: Reset password */}
          {recoveryStep === 3 && (
            <div>
              <div style={{ textAlign:'center', marginBottom: 20 }}>
                <div style={{ width: 54, height: 54, borderRadius: 16, background: '#ede9fe', display:'flex', alignItems:'center', justifyContent:'center', fontSize: 26, margin:'0 auto 12px' }}>
                  <Lock size={26} aria-hidden />
                </div>
                <h2 style={{ fontSize: 22, fontWeight: 800, margin: '0 0 6px', color: '#111827' }}>
                  Reset Password
                </h2>
                <p style={{ color: '#6b7280', fontSize: 13.5, margin: 0, lineHeight: 1.5 }}>
                  Choose a new strong password for your account.
                </p>
              </div>

              <div style={{ display: 'grid', gap: 14 }}>
                <div>
                  <label className="lbl">New Password</label>
                  <PasswordInput
                    value={newPassword}
                    onChange={e => setNewPassword(e.target.value)}
                    placeholder="At least 8 characters"
                    autoFocus
                  />
                  <PasswordCheck password={newPassword} email={recoveryEmail.trim()} />
                </div>

                <div>
                  <label className="lbl">Confirm New Password</label>
                  <PasswordInput
                    value={confirmPassword}
                    onChange={e => setConfirmPassword(e.target.value)}
                    placeholder="Repeat new password"
                    onKeyDown={e => e.key === 'Enter' && handleResetPassword()}
                  />
                </div>

                {err && (
                  <div style={{ padding:'9px 12px', background:'#fef2f2', border:'1px solid #fca5a5', borderRadius:8, fontSize:13, color:'#dc2626', fontWeight:600 }}>
                    {err}
                  </div>
                )}

                <button
                  className="btn-pri"
                  style={{ width: '100%', padding: '12px', marginTop: 4 }}
                  onClick={handleResetPassword}
                  disabled={busy}
                >
                  {busy ? 'Updating Password...' : 'Change Password →'}
                </button>
              </div>
            </div>
          )}

          {/* Step 4: Password Changed Successfully */}
          {recoveryStep === 4 && (
            <div style={{ textAlign: 'center', padding: '12px 0' }}>
              <div style={{ width: 64, height: 64, borderRadius: '50%', background: '#dcfce7', color: '#15803d', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 32, margin: '0 auto 16px' }}>
                ✓
              </div>
              <h2 style={{ fontSize: 22, fontWeight: 800, margin: '0 0 8px', color: '#111827' }}>
                Password Changed Successfully!
              </h2>
              <p style={{ color: '#4b5563', fontSize: 14, margin: '0 0 24px', lineHeight: 1.6 }}>
                Your password has been securely updated. You can now sign in using your new credentials.
              </p>

              <button
                className="btn-pri"
                style={{ width: '100%', padding: '12px' }}
                onClick={() => {
                  setIsRecovering(false)
                  setMode('login')
                  setForm(f => ({ ...f, email: recoveryEmail, password: '' }))
                  setErr('')
                }}
              >
                Go to Sign In →
              </button>
            </div>
          )}
        </div>
      </AuthShell>
    )
  }

  // ── Login / Register form ────────────────────────────────────────────────────
  return (
    <AuthShell>
      <div className="login-card">
        <button className="btn-ghost" onClick={() => { setRole(null); setMode('login'); setErr('') }} style={{ marginBottom:18 }}>← Back</button>

        <div style={{ textAlign:'center', marginBottom:22 }}>
          <div style={{ marginBottom:9, color:'#6366f1', display:'flex', justifyContent:'center' }}>{role==='admin'?<Settings size={36} aria-hidden />:<GraduationCap size={36} aria-hidden />}</div>
          <h2 style={{ fontSize:21,fontWeight:800,margin:'0 0 5px' }}>
            {role==='admin' ? 'Admin Login' : (mode==='login' ? 'Student Login' : 'Student Register')}
          </h2>
        </div>

        {/* Tab switcher: ONLY displayed for student. Admin registration is removed from UI. */}
        {role === 'student' && (
          <div style={{ display:'flex', gap:4, marginBottom:20, padding:4, background:'#f1f5f9', borderRadius:12 }}>
            {['login','register'].map(m => (
              <button key={m} onClick={() => { setMode(m); setErr('') }}
                style={{ flex:1, padding:'8px', border:'none', borderRadius:9, cursor:'pointer', fontSize:13, fontWeight:700, transition:'all .15s',
                  background: mode===m ? '#fff' : 'transparent',
                  boxShadow: mode===m ? '0 1px 3px rgba(15,23,42,.12)' : 'none',
                  color: mode===m ? '#0f172a' : '#64748b' }}>
                {m==='login'?'Sign in':'Create account'}
              </button>
            ))}
          </div>
        )}

        <div style={{ display:'grid', gap:13 }}>
          {role === 'student' && mode === 'register' && (
            <div>
              <label className="lbl">Full name</label>
              <input className="inp" value={form.name} onChange={e=>up('name',e.target.value)} placeholder="e.g. Rahul Kumar" />
            </div>
          )}
          <div>
            <label className="lbl">Email</label>
            <input className="inp" type="email" value={form.email} onChange={e=>up('email',e.target.value)}
              placeholder="you@example.com" onKeyDown={e=>e.key==='Enter'&&handleSubmit()} />
          </div>
          <div>
            <div style={{ display:'flex', justifyContent:'space-between', alignItems:'center', marginBottom:5 }}>
              <label className="lbl" style={{ margin:0 }}>Password</label>
              {mode === 'login' && (
                <button
                  type="button"
                  onClick={handleStartRecovery}
                  style={{ background:'none', border:'none', color:'#6366f1', fontSize:12, fontWeight:700, cursor:'pointer', padding:0 }}
                >
                  Forgot Password?
                </button>
              )}
            </div>
            <PasswordInput
              value={form.password}
              onChange={e => up('password', e.target.value)}
              placeholder={mode === 'register' ? 'At least 8 characters' : 'Your password'}
              onKeyDown={e => e.key === 'Enter' && handleSubmit()}
            />
            {mode === 'register' && <PasswordCheck password={form.password} email={form.email.trim()} name={form.name.trim()} />}
          </div>
        </div>

        {err && (
          <div style={{ marginTop:12, padding:'9px 12px', background:'#fef2f2', border:'1px solid #fca5a5', borderRadius:8, fontSize:13, color:'#dc2626', fontWeight:600 }}>
            {err}
            {mode === 'register' && /already/i.test(err) && (
              <div style={{ marginTop:8, display:'flex', gap:12, flexWrap:'wrap' }}>
                <button type="button" className="btn-ghost" style={{ color:'#4338ca', fontWeight:700 }}
                  onClick={() => { setMode('login'); setErr('') }}>Sign in instead →</button>
                <button type="button" className="btn-ghost" style={{ color:'#4338ca', fontWeight:700 }}
                  onClick={() => { setErr(''); handleStartRecovery() }}>Forgot password?</button>
              </div>
            )}
          </div>
        )}

        <button className="btn-pri" style={{ width:'100%', padding:'12px', marginTop:16 }}
          onClick={handleSubmit} disabled={busy}>
          {busy ? '...' : (role === 'admin' || mode === 'login') ? 'Sign in →' : 'Create account →'}
        </button>

        <GoogleSignInButton
          key={`${role}-${mode}`}
          onCredential={handleGoogle}
          disabled={busy}
          text={role === 'student' && mode === 'register' ? 'signup_with' : 'continue_with'}
        />

        <PolicyLinks style={{ padding: '14px 0 0' }} />
      </div>
    </AuthShell>
  )
}
