import { useBackNav } from './services/backNav.js'
import Unsubscribe from './components/Common/Unsubscribe.jsx'
import { useState, useCallback, useEffect, useRef, lazy, Suspense } from 'react'
import { useAuth } from './context/AuthContext.jsx'
import LoginScreen  from './pages/LoginScreen.jsx'
import LoginIntro from './components/Common/LoginIntro.jsx'
import { getUnreadNoticeCount } from './services/noticeService.js'
import { toggleDiag } from './services/diag.js'
import PolicyLinks from './components/Common/PolicyLinks.jsx'
import { Bell, Users } from 'lucide-react'

// Admin and student screens load as separate files, so students never download the admin tools
// (OCR, PDF import, analytics). If a file from an older deploy is gone, reload once to get the new one.
function lazyPage(load) {
  return lazy(() => load().then(m => {
    try { sessionStorage.removeItem('quizee_chunk_reload') } catch {}
    return m
  }, err => {
    try {
      if (!sessionStorage.getItem('quizee_chunk_reload')) {
        sessionStorage.setItem('quizee_chunk_reload', '1')
        window.location.reload()
        return new Promise(() => {})
      }
    } catch {}
    throw err
  }))
}
const AdminPage = lazyPage(() => import('./pages/AdminPage.jsx'))
const StudentPage = lazyPage(() => import('./pages/StudentPage.jsx'))
const pageLoading = <div style={{ padding: 48, textAlign: 'center', color: '#64748b' }}>Loading…</div>

export default function App() {
  const { user, loading, logout } = useAuth()
  // link from an announcement email: show the unsubscribe page first (no login needed)
  const [unsubToken, setUnsubToken] = useState(() => {
    try { return new URLSearchParams(window.location.search).get('unsubscribe') } catch { return null }
  })

  const [screen,    setScreen]    = useState('home')
  // intro animation: only right after a login / sign-up on this page, not when a saved login is restored
  const sawLoginRef = useRef(false)
  const [intro, setIntro] = useState(false)
  useEffect(() => {
    if (loading) return
    if (!user) { sawLoginRef.current = true; setIntro(false); return }
    if (sawLoginRef.current) { sawLoginRef.current = false; setIntro(true) }
  }, [user, loading])
  const logoTapsRef = useRef({ n: 0, at: 0 })
  const [activeQuiz,    setActiveQuiz]     = useState(null)
  const [currentResult, setCurrentResult]  = useState(null)
  const [attempts,      setAttempts]       = useState([])
  const [viewingAttempt,setViewingAttempt] = useState(null)
  const [unreadNoticesCount, setUnreadNoticesCount] = useState(0)
  const [confirmLeave, setConfirmLeave] = useState(false)
  // While a student is writing a test, the top bar must not navigate away from it
  const inTest = user?.role === 'student' && screen === 'quiz'
  // phone / tablet back gesture: previous screen instead of closing the app; never out of a running test
  useBackNav(screen, setScreen, {
    enabled: user?.role === 'student', scope: 'student', stay: ['quiz'], replaceOn: ['quiz'],
  })

  const fetchUnreadCount = useCallback(async () => {
    if (user?.role === 'student') {
      try {
        const count = await getUnreadNoticeCount()
        setUnreadNoticesCount(count || 0)
      } catch {
        // Silently ignore if not authorized or network issue
      }
    }
  }, [user])

  useEffect(() => {
    if (user?.role === 'student') {
      fetchUnreadCount()
      const timer = setInterval(fetchUnreadCount, 30000)
      return () => clearInterval(timer)
    } else {
      setUnreadNoticesCount(0)
    }
  }, [user, fetchUnreadCount])

  const handleLogout = useCallback(async () => {
    await logout()
    setScreen('home')
    setActiveQuiz(null)
    setCurrentResult(null)
    setAttempts([])
  }, [logout])

  const takequiz = useCallback(quiz => {
    setActiveQuiz(quiz)
    setScreen('quiz')
  }, [])

  const handleResult = useCallback((result) => {
    setCurrentResult(result)
    setScreen('results')
  }, [])

  if (unsubToken) return (
    <Unsubscribe token={unsubToken} onDone={() => { setUnsubToken(null); window.location.replace(window.location.pathname) }} />
  )

  // While restoring session from localStorage
  if (loading) return (
    <div style={{ minHeight:'100vh', display:'flex', alignItems:'center', justifyContent:'center', background:'#f4f6fb' }}>
      <div style={{ textAlign:'center' }}>
        <div className="brand-mark" style={{ width:48,height:48,borderRadius:14,fontSize:22,margin:'0 auto 14px' }} aria-hidden>Q</div>
        <p style={{ color:'#9ca3af', fontSize:14, margin:0 }}>Loading…</p>
      </div>
    </div>
  )

  return (
    <div className="app-shell">

      {/* Global nav — only when logged in */}
      {user && (
        <nav className="app-nav" style={{ background:'#fff', borderBottom:'1px solid #f3f4f6', padding:'0 22px', display:'flex', alignItems:'center', justifyContent:'space-between', gap:10, height:52, position:'sticky', top:0, zIndex:100 }}>
          <div
            onClick={() => {
              const now = Date.now()
              logoTapsRef.current = now - logoTapsRef.current.at < 1500 ? { n: logoTapsRef.current.n + 1, at: now } : { n: 1, at: now }
              if (logoTapsRef.current.n >= 5) {
                logoTapsRef.current = { n: 0, at: 0 }
                alert(toggleDiag() ? 'Diagnostics ON: the test screen shows a "Log" button.' : 'Diagnostics OFF.')
                return
              }
              if (!inTest) setScreen('home')
            }}
            title={inTest ? 'Finish or submit the test to leave this page' : 'Home'}
            style={{ display:'flex', alignItems:'center', gap:9, cursor: inTest ? 'default' : 'pointer', flexShrink:0 }}
          >
            <div className="brand-mark" aria-hidden>Q</div>
            <span className="brand-word">QuiZee</span>
          </div>
          <div style={{ display:'flex', alignItems:'center', gap:11, minWidth:0 }}>
            <div style={{ display:'flex', alignItems:'center', gap:7, fontSize:13, color:'#6b7280', minWidth:0 }}>
              <div style={{ width:26,height:26,borderRadius:'50%',background:user.role==='admin'?'#ede9fe':'#d1fae5',display:'flex',alignItems:'center',justifyContent:'center',fontSize:11,fontWeight:800,color:user.role==='admin'?'#6366f1':'#059669' }}>
                {user.name?.[0]?.toUpperCase()}
              </div>
              <span className="app-nav-name" style={{ fontWeight:600, whiteSpace:'nowrap', overflow:'hidden', textOverflow:'ellipsis', minWidth:0 }}>{user.name}</span>
              <span className={`tag ${user.role==='admin'?'tag-purple':'tag-green'}`} style={{ fontSize:10, flexShrink:0 }}>{user.role}</span>
            </div>

            {user.role === 'student' && !inTest && (
              <button
                id="navbar-notice-bell"
                onClick={() => setScreen('notices')}
                style={{
                  position: 'relative',
                  background: screen === 'notices' ? '#ede9fe' : '#f3f4f6',
                  border: screen === 'notices' ? '1px solid #c7d2fe' : '1px solid #e5e7eb',
                  borderRadius: 10,
                  padding: '5px 9px',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 16,
                  transition: 'all 0.2s',
                  color: '#374151',
                  marginRight: 2
                }}
                data-tour="bell"
                title={unreadNoticesCount > 0 ? `${unreadNoticesCount} unread notices` : "Notice Board"}
              >
                <Bell size={17} aria-hidden />
                {unreadNoticesCount > 0 && (
                  <span
                    id="navbar-notice-badge"
                    style={{
                      position: 'absolute',
                      top: -5,
                      right: -6,
                      background: '#ef4444',
                      color: '#fff',
                      fontSize: 10,
                      fontWeight: 800,
                      borderRadius: 10,
                      minWidth: 16,
                      height: 16,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      padding: '0 4px',
                      boxShadow: '0 2px 5px rgba(239,68,68,0.4)',
                      lineHeight: 1
                    }}
                  >
                    {unreadNoticesCount}
                  </span>
                )}
              </button>
            )}

            {user.role === 'admin' && (
              <button className="btn-sec" style={{ fontSize:12, padding:'5px 10px', display:'flex', alignItems:'center', gap:5, flexShrink:0 }}
                onClick={() => window.dispatchEvent(new CustomEvent('admin:open', { detail: 'users' }))} title="All users">
                <Users size={15} aria-hidden /> Users
              </button>
            )}

            {screen !== 'home' && screen !== 'quiz' && (
              <button className="btn-sec" style={{ fontSize:12,padding:'5px 11px',flexShrink:0 }} onClick={() => setScreen('home')}>Home</button>
            )}
            <button className="btn-ghost" style={{ fontSize:12, whiteSpace:'nowrap', flexShrink:0 }} onClick={() => (inTest ? setConfirmLeave(true) : handleLogout())}>Sign out</button>
          </div>
        </nav>
      )}

      {confirmLeave && (
        <div role="dialog" aria-modal="true" style={{ position:'fixed', inset:0, background:'rgba(10,10,25,.6)', display:'flex', alignItems:'center', justifyContent:'center', zIndex:9500, padding:16 }}>
          <div style={{ background:'#fff', borderRadius:18, padding:'1.6rem', maxWidth:420, width:'100%', boxShadow:'0 20px 60px rgba(0,0,0,.3)' }}>
            <div style={{ fontSize:34, textAlign:'center', marginBottom:8 }}>⏳</div>
            <h3 style={{ margin:'0 0 8px', fontSize:18, fontWeight:800, textAlign:'center' }}>Your test is still running</h3>
            <p style={{ color:'#4b5563', fontSize:13.5, textAlign:'center', margin:'0 0 18px', lineHeight:1.55 }}>
              If you sign out, the timer keeps running. Your answers stay saved on this device. Log back in and press <b>Resume Test</b> before time runs out.
            </p>
            <div style={{ display:'flex', gap:10 }}>
              <button className="btn-pri" style={{ flex:1 }} onClick={() => setConfirmLeave(false)}>Back to test</button>
              <button className="btn-sec" style={{ flex:1, color:'#dc2626', borderColor:'#fca5a5' }} onClick={() => { setConfirmLeave(false); handleLogout() }}>Sign out anyway</button>
            </div>
          </div>
        </div>
      )}

      {/* Screens */}
      {!user && <LoginScreen />}

      <Suspense fallback={pageLoading}>
      {user?.role === 'admin' && (
        <AdminPage onLogout={handleLogout} />
      )}

      {user?.role === 'student' && (
        <StudentPage
          user={user}
          screen={screen}
          setScreen={setScreen}
          activeQuiz={activeQuiz}
          currentResult={currentResult}
          attempts={attempts}
          setAttempts={setAttempts}
          viewingAttempt={viewingAttempt}
          setViewingAttempt={setViewingAttempt}
          unreadCount={unreadNoticesCount}
          onMarkNoticesRead={() => {
            setUnreadNoticesCount(0)
            fetchUnreadCount()
          }}
          onTake={takequiz}
          onResult={handleResult}
          onLogout={handleLogout}
        />
      )}
      </Suspense>

      {user && !inTest && <PolicyLinks />}
      {user && intro && <LoginIntro name={user.name} onDone={() => setIntro(false)} />}
    </div>
  )
}
