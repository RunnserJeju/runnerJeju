import { Suspense, lazy, useEffect, useState } from 'react'

import { ApiError, getMe, logout, setUnauthorizedHandler, type AdminIdentity } from './api'
import AuthPage from './pages/AuthPage'
import ChallengeRunListPage from './pages/ChallengeRunListPage'
import CommunityPage from './pages/CommunityPage'
import CouponListPage from './pages/CouponListPage'
import CourseListPage from './pages/CourseListPage'
import CourseStatsPage from './pages/CourseStatsPage'
import HomeCurationPage from './pages/HomeCurationPage'
import LogsPage from './pages/LogsPage'
import NotificationsPage from './pages/NotificationsPage'
import PartnerListPage from './pages/PartnerListPage'
import RewardFulfillmentPage from './pages/RewardFulfillmentPage'
import RunningWeekListPage from './pages/RunningWeekListPage'
import StampListPage from './pages/StampListPage'
import UsersPage from './pages/UsersPage'

// 차트 라이브러리(recharts)가 커서 대시보드를 열 때만 내려받는다.
const StatsPage = lazy(() => import('./pages/StatsPage'))
const UserBehaviorPage = lazy(() => import('./pages/UserBehaviorPage'))

type Auth =
  | { status: 'checking' }
  | { status: 'anon' }
  | { status: 'error' }
  | { status: 'authed'; who: AdminIdentity }

type Page =
  | 'home'
  | 'courses'
  | 'partners'
  | 'stamps'
  | 'running-weeks'
  | 'events'
  | 'challenge-runs'
  | 'coupons'
  | 'rewards'
  | 'notifications'
  | 'dashboard'
  | 'behavior'
  | 'course-stats'
  | 'users'
  | 'logs'

/** 사이드바 메뉴. 그룹 제목 아래 항목이 나열된다. */
const MENU: { group: string; items: { key: Page; label: string }[] }[] = [
  {
    // 지표 쪽은 전부 조회 전용이다. 로그는 원본 행을 보는 화면이라 여기 둔다.
    // 대시보드는 그래프, 나머지는 표. 러닝(코스별)·회원은 목록형 자료라 따로 뺐다.
    group: '지표',
    items: [
      { key: 'dashboard', label: '대시보드' },
      { key: 'behavior', label: '유저 행동' },
      { key: 'course-stats', label: '러닝' },
      { key: 'users', label: '회원' },
      { key: 'logs', label: '로그' },
    ],
  },
  {
    group: '데이터 편집',
    items: [
      { key: 'home', label: '홈 구성' },
      { key: 'courses', label: '코스' },
      { key: 'partners', label: '협력업체' },
      { key: 'stamps', label: '스탬프' },
      { key: 'running-weeks', label: '러닝위크' },
      { key: 'challenge-runs', label: '챌린지런' },
      { key: 'events', label: '커뮤니티(이벤트)' },
      { key: 'coupons', label: '쿠폰' },
      { key: 'rewards', label: '경품 지급' },
      { key: 'notifications', label: '알림' },
    ],
  },
]

// 페이지가 몇 개 안 되어 라우터 없이 좌측 사이드바(state 하나)로 가른다.
// 등록/수정은 목록 위 모달로 처리한다.
export default function App() {
  const [auth, setAuth] = useState<Auth>({ status: 'checking' })
  const [page, setPage] = useState<Page>('dashboard')
  // 좁은 화면(핸드폰)에서만 쓰는 메뉴 서랍. 넓은 화면에서는 사이드바가 늘 보인다.
  const [menuOpen, setMenuOpen] = useState(false)

  // 최초 로드 시 세션이 살아있는지 서버에 물어본다(쿠키는 JS가 못 읽으므로).
  const checkSession = () => {
    setAuth({ status: 'checking' })
    getMe().then(
      (who) => setAuth({ status: 'authed', who }),
      (err) => {
        // 401만 "로그인 안 됨"이다. 네트워크/5xx 같은 일시적 실패까지 로그인
        // 화면으로 보내면, 실은 유효한 세션을 숨기게 된다 — 이 경우 재시도로 유도.
        const notAuthed = err instanceof ApiError && err.status === 401
        setAuth({ status: notAuthed ? 'anon' : 'error' })
      },
    )
  }
  useEffect(checkSession, [])
  useEffect(() => {
    setUnauthorizedHandler(() => setAuth({ status: 'anon' }))
    return () => setUnauthorizedHandler(null)
  }, [])

  if (auth.status === 'checking') {
    return <div className="auth-page"><p className="muted">확인 중…</p></div>
  }

  if (auth.status === 'error') {
    return (
      <div className="auth-page">
        <div className="auth-card">
          <p className="muted">서버에 연결하지 못했어요.</p>
          <button onClick={checkSession}>다시 시도</button>
        </div>
      </div>
    )
  }

  if (auth.status === 'anon') {
    return <AuthPage onAuthed={(who) => setAuth({ status: 'authed', who })} />
  }

  const signOut = async () => {
    try {
      await logout()
    } finally {
      // 서버 호출이 실패해도 화면은 로그아웃 상태로 돌린다.
      setAuth({ status: 'anon' })
    }
  }

  return (
    <>
      <header className="topbar">
        <button
          className="menu-toggle"
          onClick={() => setMenuOpen((open) => !open)}
          aria-label="메뉴"
          aria-expanded={menuOpen}
        >
          ☰
        </button>
        <h1>Runners Jeju Dashboard</h1>
        <span className="muted topbar-who" style={{ marginLeft: 'auto' }}>
          {auth.who.display_name ?? auth.who.username}
        </span>
        <button className="secondary small" onClick={signOut}>
          로그아웃
        </button>
      </header>
      <div className="with-sidebar">
        {menuOpen && <div className="sidebar-backdrop" onClick={() => setMenuOpen(false)} />}
        <aside className={menuOpen ? 'sidebar open' : 'sidebar'}>
          {MENU.map((section) => (
            <div key={section.group} className="sidebar-group">
              <div className="sidebar-title">{section.group}</div>
              {section.items.map((item) => (
                <button
                  key={item.key}
                  className={page === item.key ? 'active' : undefined}
                  onClick={() => {
                    setPage(item.key)
                    setMenuOpen(false)
                  }}
                >
                  {item.label}
                </button>
              ))}
            </div>
          ))}
        </aside>
        <main>
          {page === 'home' && (
            <HomeCurationPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'courses' && (
            <CourseListPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'partners' && (
            <PartnerListPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'stamps' && (
            <StampListPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'running-weeks' && (
            <RunningWeekListPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'coupons' && (
            <CouponListPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'rewards' && (
            <RewardFulfillmentPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'notifications' && (
            <NotificationsPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'events' && (
            <CommunityPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'challenge-runs' && (
            <ChallengeRunListPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'dashboard' && (
            <Suspense fallback={<p className="muted">불러오는 중…</p>}>
              <StatsPage onUnauthorized={() => setAuth({ status: 'anon' })} />
            </Suspense>
          )}
          {page === 'behavior' && (
            <Suspense fallback={<p className="muted">불러오는 중…</p>}>
              <UserBehaviorPage onUnauthorized={() => setAuth({ status: 'anon' })} />
            </Suspense>
          )}
          {page === 'course-stats' && (
            <CourseStatsPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'users' && (
            <UsersPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
          {page === 'logs' && (
            <LogsPage onUnauthorized={() => setAuth({ status: 'anon' })} />
          )}
        </main>
      </div>
    </>
  )
}

