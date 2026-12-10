import { useCallback, useEffect, useState } from 'react'

import {
  ApiError,
  createCommunityBanner,
  deleteCommunityBanner,
  deleteCommunityBannerImage,
  listChallengeRuns,
  listCommunityBanners,
  reorderCommunityBanners,
  setCommunityBannerImage,
  updateCommunityBanner,
  type ChallengeRun,
  type CommunityBanner,
  type CommunityBannerPayload,
  type CourseVisibility,
} from '../api'
import { ImageSection, imageChanged, NO_IMAGE_CHANGE, type ImageChange } from '../components/ImageSections'
import { validateBannerImage } from '../components/imageSpec'
import { OrderCell, OrderSaveRow, useListOrder } from '../components/ListOrder'
import Modal from '../components/Modal'
import SaveFooter from '../components/SaveFooter'
import { runSteps, snapshot, type SaveStep } from '../utils/saveSteps'

interface Props {
  onUnauthorized: () => void
}

type Status = 'hidden' | 'no-image' | 'scheduled' | 'live' | 'expired'

/** 서버 routers/community_banners.is_visible과 같은 규칙. */
function statusOf(banner: CommunityBanner, now: Date): Status {
  if (!banner.is_active) return 'hidden'
  if (!banner.image_url) return 'no-image'
  if (banner.starts_at && new Date(banner.starts_at) > now) return 'scheduled'
  if (banner.ends_at && new Date(banner.ends_at) < now) return 'expired'
  return 'live'
}

const STATUS_LABEL: Record<Status, string> = {
  hidden: '숨김',
  'no-image': '이미지 없음',
  scheduled: '예약',
  live: '노출 중',
  expired: '만료',
}

/** 링크로 고를 수 있는 앱 화면. 서버 schemas.COMMUNITY_BANNER_APP_LINKS와 같다. */
const APP_SCREENS: { value: string; label: string }[] = [
  { value: 'app:running-week', label: '러닝위크' },
  { value: 'app:running', label: '러닝 탭' },
  { value: 'app:stamps', label: '스탬프' },
  { value: 'app:coupons', label: '쿠폰함' },
  { value: 'app:notifications', label: '알림' },
  { value: 'app:profile', label: '내 정보' },
  { value: 'app:community', label: '커뮤니티 탭' },
]
const CHALLENGE_PREFIX = 'app:challenge-run/'

type LinkKind = 'none' | 'challenge' | 'app' | 'url'

function linkKindOf(link: string | null): LinkKind {
  if (!link) return 'none'
  if (link.startsWith(CHALLENGE_PREFIX)) return 'challenge'
  if (link.startsWith('app:')) return 'app'
  return 'url'
}

function formatDateTime(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}.${pad(d.getMonth() + 1)}.${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function toLocalInput(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function describeLink(link: string | null, challenges: ChallengeRun[] | null): string {
  const kind = linkKindOf(link)
  if (kind === 'none') return '없음'
  if (kind === 'challenge') {
    const id = link!.slice(CHALLENGE_PREFIX.length)
    const found = challenges?.find((c) => c.id === id)
    return `챌린지런 — ${found?.title ?? id}`
  }
  if (kind === 'app') return `앱 — ${APP_SCREENS.find((s) => s.value === link)?.label ?? link}`
  return link!
}

/**
 * 커뮤니티 탭 상단 배너 관리. 위에서부터 앱 캐러셀 순서이고 ↑↓로 바꿔 저장한다.
 * 러닝위크 배너는 러닝위크 메뉴에서 따로 관리되고 캐러셀 맨 앞에 붙는다.
 */
export default function CommunityBannerListPage({ onUnauthorized }: Props) {
  const [banners, setBanners] = useState<CommunityBanner[] | null>(null)
  const [challenges, setChallenges] = useState<ChallengeRun[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState<'new' | CommunityBanner | null>(null)

  const reload = useCallback(() => {
    // 챌린지 목록은 링크 이름 표시·선택용 곁가지다.
    listChallengeRuns()
      .then(setChallenges)
      .catch(() => setChallenges(null))
    listCommunityBanners()
      .then((loaded) => {
        setBanners(loaded)
        setError(null)
      })
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized()
          return
        }
        setError(err instanceof ApiError ? err.message : '배너 목록을 불러오지 못했어요.')
      })
  }, [onUnauthorized])

  useEffect(() => {
    reload()
  }, [reload])

  const now = new Date()
  const order = useListOrder({
    items: banners,
    save: reorderCommunityBanners,
    onSaved: setBanners,
    onUnauthorized,
  })
  const { ordered } = order

  return (
    <>
      <div className="page-head">
        <h2>커뮤니티 배너</h2>
        <button onClick={() => setEditing('new')}>+ 배너 추가</button>
      </div>
      <p className="muted page-desc">
        앱 커뮤니티 탭 맨 위 캐러셀에 이 순서로 보여요(진행 중인 러닝위크 배너가 있으면 그게 맨 앞).
        이미지를 올려야 앱에 떠요.
      </p>
      {error && <div className="error">{error}</div>}
      {banners == null && !error && <p className="muted">불러오는 중…</p>}
      {banners && banners.length === 0 && <p className="muted">등록된 배너가 없어요.</p>}
      {banners && banners.length > 0 && (
        <table>
          <thead>
            <tr>
              <th style={{ width: 32 }}>#</th>
              <th></th>
              <th>이름</th>
              <th>상태</th>
              <th>링크</th>
              <th>노출 기간</th>
              <th>순서</th>
            </tr>
          </thead>
          <tbody>
            {ordered.map((banner, index) => {
              const status = statusOf(banner, now)
              return (
                <tr key={banner.id} onClick={() => setEditing(banner)}>
                  <td>
                    <strong>{index + 1}</strong>
                  </td>
                  <td style={{ width: 104 }}>
                    {banner.image_url ? (
                      <img className="thumb wide" src={banner.image_url} alt="" />
                    ) : (
                      <div className="thumb wide placeholder">이미지 없음</div>
                    )}
                  </td>
                  <td>
                    <strong>{banner.title}</strong>
                    {banner.visibility === 'admin' && <div className="muted">운영자만</div>}
                  </td>
                  <td>
                    <span className={`badge ${status === 'live' || status === 'scheduled' ? status : 'expired'}`}>
                      {STATUS_LABEL[status]}
                    </span>
                  </td>
                  <td className="muted">{describeLink(banner.link_url, challenges)}</td>
                  <td className="muted">
                    {banner.starts_at || banner.ends_at
                      ? `${formatDateTime(banner.starts_at)} ~ ${formatDateTime(banner.ends_at)}`
                      : '상시'}
                  </td>
                  <OrderCell index={index} count={ordered.length} onMove={order.move} />
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
      <OrderSaveRow state={order} />

      {editing && (
        <BannerModal
          banner={editing === 'new' ? null : editing}
          challenges={challenges}
          onClose={() => setEditing(null)}
          onSaved={(saved) => {
            setEditing(saved)
            reload()
          }}
          onDeleted={() => {
            setEditing(null)
            reload()
          }}
        />
      )}
    </>
  )
}

interface BannerValues {
  title: string
  linkKind: LinkKind
  challengeId: string
  appScreen: string
  url: string
  startsAt: string
  endsAt: string
  isActive: boolean
  visibility: CourseVisibility
}

function valuesFromBanner(banner: CommunityBanner | null): BannerValues {
  const link = banner?.link_url ?? null
  const kind = linkKindOf(link)
  return {
    title: banner?.title ?? '',
    linkKind: kind,
    challengeId: kind === 'challenge' ? link!.slice(CHALLENGE_PREFIX.length) : '',
    appScreen: kind === 'app' ? link! : APP_SCREENS[0].value,
    url: kind === 'url' ? link! : '',
    startsAt: toLocalInput(banner?.starts_at ?? null),
    endsAt: toLocalInput(banner?.ends_at ?? null),
    isActive: banner?.is_active ?? true,
    visibility: banner?.visibility ?? 'admin',
  }
}

function BannerModal({
  banner,
  challenges,
  onClose,
  onSaved,
  onDeleted,
}: {
  banner: CommunityBanner | null
  challenges: ChallengeRun[] | null
  onClose: () => void
  onSaved: (banner: CommunityBanner) => void
  onDeleted: () => void
}) {
  const [values, setValues] = useState(() => valuesFromBanner(banner))
  const [savedKey, setSavedKey] = useState(() => snapshot(valuesFromBanner(banner)))
  const [image, setImage] = useState<ImageChange>(NO_IMAGE_CHANGE)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const set = (patch: Partial<BannerValues>) => {
    setValues((prev) => ({ ...prev, ...patch }))
    setMessage(null)
  }

  const contentDirty = snapshot(values) !== savedKey
  const imageDirty = imageChanged(image)
  const dirty = [contentDirty && '내용', imageDirty && '이미지'].filter(
    (label): label is string => Boolean(label),
  )

  const linkValue = (): string | null | undefined => {
    switch (values.linkKind) {
      case 'none':
        return null
      case 'challenge':
        return values.challengeId ? CHALLENGE_PREFIX + values.challengeId : undefined
      case 'app':
        return values.appScreen
      case 'url': {
        const url = values.url.trim()
        return /^https?:\/\//.test(url) ? url : undefined
      }
    }
  }

  const save = async () => {
    setError(null)
    setMessage(null)
    let payload: CommunityBannerPayload | null = null
    if (contentDirty || !banner) {
      if (!values.title.trim()) return setError('이름을 입력해 주세요.')
      const link = linkValue()
      if (link === undefined) {
        return setError(
          values.linkKind === 'challenge'
            ? '연결할 챌린지런을 골라 주세요.'
            : '링크는 https://로 시작해야 해요.',
        )
      }
      const start = values.startsAt ? new Date(values.startsAt) : null
      const end = values.endsAt ? new Date(values.endsAt) : null
      if (start && end && end < start) return setError('노출 종료가 시작보다 빠를 수 없어요.')
      payload = {
        title: values.title.trim(),
        link_url: link,
        starts_at: start ? start.toISOString() : null,
        ends_at: end ? end.toISOString() : null,
        is_active: values.isActive,
        visibility: values.visibility,
      }
    }

    let latest: CommunityBanner | null = null
    const steps: SaveStep[] = []
    if (payload) {
      const body = payload
      const snap = snapshot(values)
      steps.push({
        label: banner ? '내용' : '등록',
        run: async () => {
          latest = banner
            ? await updateCommunityBanner(banner.id, body)
            : await createCommunityBanner(body)
          setSavedKey(snap)
        },
      })
    }
    if (banner && imageDirty) {
      const { file } = image
      steps.push({
        label: '이미지',
        run: async () => {
          latest = file
            ? await setCommunityBannerImage(banner.id, file)
            : await deleteCommunityBannerImage(banner.id)
          setImage(NO_IMAGE_CHANGE)
        },
      })
    }

    setSaving(true)
    const failure = await runSteps(steps)
    setSaving(false)
    if (latest) onSaved(latest)
    if (failure) {
      setError(failure)
      return
    }
    setMessage(banner ? '저장했어요.' : '등록했어요. 이어서 이미지를 올려야 앱에 떠요.')
  }

  return (
    <Modal
      title={banner ? `배너 수정 — ${banner.title}` : '새 배너'}
      onClose={onClose}
      closable={!saving}
      footer={
        <SaveFooter
          dirty={dirty}
          saving={saving}
          error={error}
          onSave={save}
          label={banner ? '전체 저장' : '등록'}
          alwaysEnabled={!banner}
        />
      }
    >
      {message && <div className="notice" style={{ marginTop: 0 }}>{message}</div>}
      <div className="card">
        <h3 style={{ marginTop: 0 }}>내용</h3>
        <div className="field">
          <label htmlFor="banner-title">
            이름 <span className="hint">운영툴 구분용, 앱에는 안 보여요</span>
          </label>
          <input
            id="banner-title"
            maxLength={200}
            value={values.title}
            onChange={(e) => set({ title: e.target.value })}
          />
        </div>
        <div className="row">
          <div className="field">
            <label htmlFor="banner-link-kind">누르면</label>
            <select
              id="banner-link-kind"
              value={values.linkKind}
              onChange={(e) => set({ linkKind: e.target.value as LinkKind })}
            >
              <option value="none">아무 데도 안 감</option>
              <option value="challenge">챌린지런</option>
              <option value="app">앱 화면</option>
              <option value="url">외부 링크</option>
            </select>
          </div>
          <div className="field">
            {values.linkKind === 'challenge' && (
              <>
                <label htmlFor="banner-challenge">챌린지런</label>
                <select
                  id="banner-challenge"
                  value={values.challengeId}
                  onChange={(e) => set({ challengeId: e.target.value })}
                >
                  <option value="">골라 주세요</option>
                  {(challenges ?? []).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.title}
                    </option>
                  ))}
                </select>
              </>
            )}
            {values.linkKind === 'app' && (
              <>
                <label htmlFor="banner-app">앱 화면</label>
                <select
                  id="banner-app"
                  value={values.appScreen}
                  onChange={(e) => set({ appScreen: e.target.value })}
                >
                  {APP_SCREENS.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </>
            )}
            {values.linkKind === 'url' && (
              <>
                <label htmlFor="banner-url">주소</label>
                <input
                  id="banner-url"
                  maxLength={500}
                  placeholder="https://"
                  value={values.url}
                  onChange={(e) => set({ url: e.target.value })}
                />
              </>
            )}
          </div>
        </div>
        <div className="row">
          <div className="field">
            <label htmlFor="banner-starts">
              노출 시작 <span className="hint">비우면 즉시</span>
            </label>
            <input
              id="banner-starts"
              type="datetime-local"
              value={values.startsAt}
              onChange={(e) => set({ startsAt: e.target.value })}
            />
          </div>
          <div className="field">
            <label htmlFor="banner-ends">
              노출 종료 <span className="hint">비우면 무기한</span>
            </label>
            <input
              id="banner-ends"
              type="datetime-local"
              value={values.endsAt}
              onChange={(e) => set({ endsAt: e.target.value })}
            />
          </div>
        </div>
        <div className="row">
          <div className="field">
            <label>
              <input
                type="checkbox"
                checked={values.isActive}
                onChange={(e) => set({ isActive: e.target.checked })}
              />{' '}
              앱에 노출
            </label>
          </div>
          <div className="field">
            <label htmlFor="banner-visibility">
              공개 범위 <span className="hint">운영자: role=admin 계정에만 보여요</span>
            </label>
            <select
              id="banner-visibility"
              value={values.visibility}
              onChange={(e) => set({ visibility: e.target.value as CourseVisibility })}
            >
              <option value="admin">운영자</option>
              <option value="public">전체 공개</option>
            </select>
          </div>
        </div>
      </div>
      {banner && (
        <ImageSection
          title="배너 이미지"
          description="커뮤니티 탭 맨 위에 보여요. 러닝위크 배너와 같은 규격이에요."
          imageClass="thumb banner"
          currentUrl={banner.image_url}
          value={image}
          onChange={setImage}
          validate={validateBannerImage}
        />
      )}
      {banner && <DeleteSection banner={banner} onDeleted={onDeleted} />}
    </Modal>
  )
}

function DeleteSection({ banner, onDeleted }: { banner: CommunityBanner; onDeleted: () => void }) {
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)

  const remove = async () => {
    setError(null)
    setDeleting(true)
    try {
      await deleteCommunityBanner(banner.id)
      onDeleted()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '삭제에 실패했어요.')
      setDeleting(false)
    }
  }

  return (
    <div className="card">
      <h3 style={{ marginTop: 0 }}>삭제</h3>
      {error && <div className="error">{error}</div>}
      {confirming ? (
        <div className="confirm">
          <strong>이 배너를 삭제할까요?</strong> 이미지도 함께 지워지고 되돌릴 수 없어요.
          <div className="actions">
            <button className="danger" onClick={remove} disabled={deleting}>
              {deleting ? '삭제 중…' : '삭제'}
            </button>
            <button className="secondary" onClick={() => setConfirming(false)} disabled={deleting}>
              취소
            </button>
          </div>
        </div>
      ) : (
        <button className="danger" onClick={() => setConfirming(true)}>
          배너 삭제
        </button>
      )}
    </div>
  )
}
