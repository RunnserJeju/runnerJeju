import CommunityBannerListPage from './CommunityBannerListPage'
import EventListPage from './EventListPage'

interface Props {
  onUnauthorized: () => void
}

/**
 * 앱 커뮤니티 탭 관리. 위는 탭 맨 위 배너 캐러셀, 아래는 이벤트 목록 — 앱에 보이는 순서와 같다.
 * 두 섹션은 서로 독립이다(각자 불러오고 저장한다).
 */
export default function CommunityPage({ onUnauthorized }: Props) {
  return (
    <>
      <div className="page-head">
        <h2>커뮤니티(이벤트)</h2>
      </div>
      <section className="card">
        <CommunityBannerListPage onUnauthorized={onUnauthorized} />
      </section>
      <section className="card" style={{ marginTop: 24 }}>
        <EventListPage onUnauthorized={onUnauthorized} />
      </section>
    </>
  )
}
