// 서버(FastAPI)와의 통신 전부. 동일 오리진 상대경로로 호출한다 —
// 운영은 FastAPI가 /admin-ui 를 서빙하고, 개발은 vite proxy가 8000으로 넘긴다.

export interface Facility {
  name: string | null
  address: string
  lat: number
  lng: number
}

/** 협력업체(코스 응답에 실리는 형태). 서버 PartnerSummary와 1:1. */
export interface PartnerSummary {
  id: string
  name: string
  address: string | null
  lat: number
  lng: number
  comment: string | null
  instagram: string | null
  benefit: string | null
  detail: Record<string, unknown>
  /** 목록 카드 썸네일. 전용 엔드포인트로만 바뀐다. */
  thumbnail_url: string | null
  /** 상세 갤러리 이미지(순서대로). 전용 엔드포인트로만 바뀐다. */
  image_urls: string[]
}

/** 협력업체 관리 화면용. 서버 PartnerOut과 1:1. */
export interface Partner extends PartnerSummary {
  /** 연결된 코스 수. 삭제 경고에 쓴다. */
  course_count: number
  /** 이 업체에서 사용된 쿠폰 수(업체 이용률). */
  coupon_used_count: number
  /** 쿠폰 사용 번호(숫자 4자리). 없으면 이 업체에서 쿠폰을 못 쓴다. */
  coupon_pin: string | null
  /** 공개 범위. admin이면 관리자 앱 계정에만 보인다(코스와 같은 규칙). */
  visibility: PartnerVisibility
  created_at: string
  updated_at: string
}

/** 협력업체 등록/수정(전체 교체) 페이로드. 서버 PartnerPayload와 1:1. */
export interface PartnerPayload {
  name: string
  address: string | null
  lat: number
  lng: number
  comment: string | null
  instagram: string | null
  benefit: string | null
  coupon_pin: string | null
  visibility: PartnerVisibility
  detail: Record<string, unknown>
}

/** 공개 범위. null은 미설정(시드 스크립트로 올린 코스) — 앱에는 안 보인다. */
export type CourseVisibility = 'public' | 'admin'
// 협력업체만 none(숨김) 포함. 서버 schemas.PartnerVisibility와 같아야 한다.
export type PartnerVisibility = CourseVisibility | 'none'
export const PARTNER_VISIBILITY_LABEL: Record<PartnerVisibility, string> = {
  public: '전체 공개',
  admin: '운영자만',
  none: '숨김',
}

/** 코스 카테고리. 서버 schemas.CourseCategory와 같아야 한다. */
export type CourseCategory = 'art' | 'road' | 'trail' | 'challenge'

export const COURSE_CATEGORY_LABEL: Record<CourseCategory, string> = {
  art: '아트런',
  road: '로드런',
  trail: '트레일런',
  challenge: '챌린지런',
}

export interface Course {
  id: string
  name: string
  distance_km: number
  difficulty: 1 | 2 | 3
  category: CourseCategory
  visibility: CourseVisibility | null
  tags: string | null
  address: string
  parkings: Facility[]
  restrooms: Facility[]
  partners: PartnerSummary[]
  description: string | null
  estimated_time_min: number | null
  thumbnail_url: string | null
  /** 썸네일 말고 더 보여 줄 이미지(순서대로). */
  image_urls: string[]
  completed_count: number
}

/** 공지. image_url이 있으면 앱 홈 상단 배너로도 실린다. */
export interface Notice {
  id: string
  title: string
  body: string
  image_url: string | null
  /** 상세 아래 버튼. 외부 주소, 또는 개발자가 넣은 앱 화면(app:…) — 후자는 여기서 못 바꾼다. */
  link_url: string | null
  link_label: string | null
  /** 앱을 켜자마자 팝업으로 띄운다. 여럿이면 sort_order 순으로 하나씩 뜬다. */
  show_on_launch: boolean
  /** 노출 순서(작을수록 앞). 홈 배너·공지 목록·실행 시 팝업이 이 순서를 따른다. */
  sort_order: number
  starts_at: string | null
  ends_at: string | null
  created_at: string
}

/** 앱 화면 연결 접두사. 서버 schemas.NOTICE_APP_LINK_PREFIX와 같다. */
export const NOTICE_APP_LINK_PREFIX = 'app:'

/** 등록/수정(전체 교체) 페이로드. 서버 NoticeCreate/NoticeUpdate와 1:1. */
export interface NoticePayload {
  title: string
  body: string
  link_url: string | null
  link_label: string | null
  show_on_launch: boolean
  starts_at: string | null
  ends_at: string | null
}

export interface GeocodeResult {
  address: string
  road_address: string | null
  lat: number
  lng: number
}

/** 수정(PATCH) 페이로드. 서버 CourseUpdate와 1:1. */
export interface CourseUpdatePayload {
  name: string
  distance_km: number
  difficulty: number
  category: CourseCategory
  visibility: CourseVisibility
  address: string
  tags: string | null
  description: string | null
  estimated_time_min: number | null
  parkings: Facility[]
  restrooms: Facility[]
  /** 연결할 협력업체 id(보여줄 순서대로). 통째로 교체된다. */
  partner_ids: string[]
}

/** 운영자 신원. 로그인/세션확인(GET /admin/auth/me) 응답. */
export interface AdminIdentity {
  username: string
  display_name: string | null
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    detail: string,
  ) {
    super(detail)
  }
}

/** 세션이 만료돼 401이 오면 부를 콜백(App이 로그인 화면으로 보낸다). 모달·하위 컴포넌트처럼
 * onUnauthorized를 받지 않는 곳에서도 로그인 화면으로 돌아가게 하려고 여기서 한 번에 처리한다. */
let unauthorizedHandler: (() => void) | null = null

export function setUnauthorizedHandler(handler: (() => void) | null) {
  unauthorizedHandler = handler
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  // credentials: 세션 쿠키(HttpOnly)를 요청에 실어 보낸다. 인증 정보는 쿠키가
  // 전부이고 JS는 토큰을 만지지 않는다 — 옛 API 키 헤더 방식을 대체했다.
  const response = await fetch(path, { ...init, credentials: 'include' })

  if (!response.ok) {
    let detail = `요청 실패 (HTTP ${response.status})`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') detail = body.detail
      // 입력 검증 실패(422)는 detail이 배열이다. 첫 항목의 칸 이름과 사유를 보여 준다.
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) {
        const first = body.detail[0]
        const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : null
        detail = field ? `${field}: ${first.msg}` : first.msg
      }
    } catch {
      // JSON이 아니면 기본 메시지를 쓴다.
    }
    // 로그인·세션확인 자체의 401은 "로그인 안 됨"이라는 정상 응답이다.
    if (response.status === 401 && !path.startsWith('/admin/auth/')) unauthorizedHandler?.()
    throw new ApiError(response.status, detail)
  }

  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

// --- 세션 인증 ---------------------------------------------------------

/** 아이디/비밀번호로 로그인. 성공 시 서버가 세션 쿠키를 내려준다. */
export function login(username: string, password: string): Promise<AdminIdentity> {
  return request('/admin/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
}

/** 로그아웃. 서버가 세션을 폐기하고 쿠키를 지운다. */
export function logout(): Promise<void> {
  return request('/admin/auth/logout', { method: 'POST' })
}

/** 현재 로그인 상태 확인. 세션이 없으면 401(ApiError)을 던진다. */
export function getMe(): Promise<AdminIdentity> {
  return request('/admin/auth/me')
}

// 목록/상세도 /admin 경로를 쓴다 — 공개 GET /courses는 앱 로그인(JWT) 전용이다.
export function listCourses(): Promise<Course[]> {
  return request('/admin/courses')
}

export function getCourse(id: string): Promise<Course> {
  return request(`/admin/courses/${id}`)
}

export interface CourseCreateInput {
  file: File
  name: string
  distanceKm: number
  difficulty: number
  category: CourseCategory
  visibility: CourseVisibility
  address: string
  tags: string
  description: string
  estimatedTimeMin: number | null
  parkings: Facility[]
  restrooms: Facility[]
  partnerIds: string[]
}

export function createCourse(input: CourseCreateInput): Promise<Course> {
  const form = new FormData()
  form.set('file', input.file)
  form.set('distance_km', String(input.distanceKm))
  form.set('difficulty', String(input.difficulty))
  form.set('category', input.category)
  form.set('visibility', input.visibility)
  form.set('address', input.address)
  if (input.name.trim()) form.set('name', input.name.trim())
  if (input.tags.trim()) form.set('tags', input.tags.trim())
  if (input.description.trim()) form.set('description', input.description.trim())
  if (input.estimatedTimeMin != null) {
    form.set('estimated_time_min', String(input.estimatedTimeMin))
  }
  form.set('parkings', JSON.stringify(input.parkings))
  form.set('restrooms', JSON.stringify(input.restrooms))
  form.set('partner_ids', JSON.stringify(input.partnerIds))

  return request('/admin/courses/gpx', { method: 'POST', body: form })
}

export function updateCourse(
  id: string,
  payload: CourseUpdatePayload,
): Promise<Course> {
  return request(`/admin/courses/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function replaceCourseGpx(
  id: string,
  file: File,
  resetRecords: boolean,
): Promise<Course> {
  const form = new FormData()
  form.set('file', file)
  form.set('reset_records', String(resetRecords))
  return request(`/admin/courses/${id}/gpx`, { method: 'PUT', body: form })
}

export function setCourseThumbnail(id: string, file: File): Promise<Course> {
  const form = new FormData()
  form.set('file', file)
  return request(`/admin/courses/${id}/thumbnail`, { method: 'PUT', body: form })
}

export function deleteCourseThumbnail(id: string): Promise<Course> {
  return request(`/admin/courses/${id}/thumbnail`, { method: 'DELETE' })
}

/** 추가 이미지 한 장을 맨 뒤에 붙인다. */
export function addCourseImage(id: string, file: File): Promise<Course> {
  const form = new FormData()
  form.set('file', file)
  return request(`/admin/courses/${id}/images`, { method: 'POST', body: form })
}

/** 추가 이미지 순서 바꾸기·빼기. 지금 있는 URL로만(빠진 것은 서버가 지운다). */
export function setCourseImages(id: string, imageUrls: string[]): Promise<Course> {
  return request(`/admin/courses/${id}/images`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ image_urls: imageUrls }),
  })
}

// --- 스탬프 -------------------------------------------------------------

/** 획득 조건 종류. 서버 app/stamp_rules.CONDITION_TYPES와 같아야 한다. */
export type StampConditionType = 'course_complete' | 'running_week_course' | 'bingo_lines' | 'manual'

/** 조건 값. course_complete {course_id} | running_week_course {running_week_id, course_id}
 * | bingo_lines {running_week_id, lines} | manual {}. */
export interface StampConditionParams {
  course_id?: string
  running_week_id?: string
  lines?: number
}

/** 스탬프 종류. 코스 완주는 조건의 하나(course_complete {course_id})다. */
export interface StampDefinition {
  id: string
  name: string
  description: string | null
  /** 직접 올린 도안. 등록/교체/삭제 기준. */
  image_url: string | null
  /** 앱이 실제로 그리는 도안. 직접 올린 게 없으면 코스 카테고리 기본 도안. */
  display_image_url: string | null
  condition_type: StampConditionType
  condition_params: StampConditionParams
  is_active: boolean
  sort_order: number
  issued_count: number
  created_at: string
  updated_at: string
}

/** 수정 가능한 표시 정보. 지급 조건은 운영툴에서 안 바꾼다(스탬프 종류 추가는 개발자가 DB에 직접). */
export interface StampDefinitionPayload {
  name: string
  description: string | null
  is_active: boolean
  sort_order: number
}

export function listStamps(): Promise<StampDefinition[]> {
  return request('/admin/stamps')
}

export function updateStamp(
  id: string,
  payload: StampDefinitionPayload,
): Promise<StampDefinition> {
  return request(`/admin/stamps/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function setStampImage(id: string, file: File): Promise<StampDefinition> {
  const form = new FormData()
  form.set('file', file)
  return request(`/admin/stamps/${id}/image`, { method: 'PUT', body: form })
}

export function deleteStampImage(id: string): Promise<StampDefinition> {
  return request(`/admin/stamps/${id}/image`, { method: 'DELETE' })
}

// --- 러닝위크 -----------------------------------------------------------

/** 러닝위크 회차. 공개 규칙은 공지와 같고, 공개 중이면 앱 커뮤니티 상단에 배너가 뜬다. */
export interface RunningWeek {
  id: string
  /** 회차(1, 2, …). 전용 스탬프를 구분하는 데이터이고 앱에는 안 보인다. */
  round: number
  title: string
  description: string | null
  image_url: string | null
  starts_at: string | null
  ends_at: string | null
  is_active: boolean
  /** 공개 범위. admin이면 운영자 계정에만 보인다(코스와 같다). */
  visibility: CourseVisibility
  /** 칸 0~24에 놓은 스탬프 종류 id. 운영툴에서 바꾸지 않는다(개발자가 코드·DB로 배치). */
  bingo_stamp_ids: string[]
  participant_count: number
  created_at: string
  updated_at: string
}

export interface RunningWeekPayload {
  /** 등록 때 비우면 서버가 다음 회차로 매긴다. */
  round: number | null
  title: string
  description: string | null
  starts_at: string | null
  ends_at: string | null
  is_active: boolean
  visibility: CourseVisibility
}

export interface Participation {
  id: string
  user_id: string
  /** 앱 계정 닉네임·이메일. 탈퇴했거나 미설정이면 null. */
  nickname: string | null
  email: string | null
  name: string
  phone: string
  gender: 'male' | 'female'
  age: number
  residence: 'jeju' | 'non_jeju'
  form_version: number
  agreed_at: string
  expires_at: string
  created_at: string
}

export function listRunningWeeks(): Promise<RunningWeek[]> {
  return request('/admin/running-weeks')
}

export function createRunningWeek(payload: RunningWeekPayload): Promise<RunningWeek> {
  return request('/admin/running-weeks', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateRunningWeek(id: string, payload: RunningWeekPayload): Promise<RunningWeek> {
  return request(`/admin/running-weeks/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function setRunningWeekImage(id: string, file: File): Promise<RunningWeek> {
  const form = new FormData()
  form.set('file', file)
  return request(`/admin/running-weeks/${id}/image`, { method: 'PUT', body: form })
}

export function deleteRunningWeekImage(id: string): Promise<RunningWeek> {
  return request(`/admin/running-weeks/${id}/image`, { method: 'DELETE' })
}

export function listParticipations(id: string): Promise<Participation[]> {
  return request(`/admin/running-weeks/${id}/participations`)
}

/** 완주 수동 처리 화면의 참가자 검색 결과 한 줄. */
export interface ParticipantHit {
  user_id: string
  nickname: string | null
  email: string | null
  /** 참가 신청에 적은 이름. */
  name: string
}

export interface BingoCell {
  position: number
  /** 칸의 스탬프. 운영자가 숨긴 스탬프면 null(빈 칸). */
  stamp: { id: string; name: string; image_url: string | null; course_id: string | null } | null
  acquired: boolean
}

/** 참가자 한 명의 빙고판. 앱이 보는 것과 같은 계산. */
export interface ParticipantBingo {
  cells: BingoCell[]
  completed_lines: number
  participated: boolean
}

/** 완주 수동 처리 결과. 이미 받은 건 다시 주지 않아 빈 배열일 수 있다. */
export interface CompletionResult {
  granted_stamps: string[]
  granted_coupons: string[]
  bingo: ParticipantBingo
}

/** 닉네임·신청 이름·이메일 부분일치로 이 회차 참가자를 찾는다(최대 20명). */
export function searchParticipants(weekId: string, q: string): Promise<ParticipantHit[]> {
  return request(`/admin/running-weeks/${weekId}/participants/search?${new URLSearchParams({ q })}`)
}

export function getParticipantBingo(weekId: string, userId: string): Promise<ParticipantBingo> {
  return request(`/admin/running-weeks/${weekId}/bingo?${new URLSearchParams({ user_id: userId })}`)
}

/** 코스 완주를 운영자가 인정한다. 서버가 실제 완주 인증 통과와 같은 보상 흐름을 돈다. */
export function completeCourse(weekId: string, userId: string, courseId: string): Promise<CompletionResult> {
  return request(`/admin/running-weeks/${weekId}/completions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_id: userId, course_id: courseId }),
  })
}

// --- 이벤트 -------------------------------------------------------------

/** 커뮤니티 이벤트. 그림(선택) + 게시글. 본문 링크는 앱에서 눌러 열 수 있다. */
export interface CommunityEvent {
  id: string
  title: string
  body: string
  image_url: string | null
  starts_at: string | null
  ends_at: string | null
  is_active: boolean
  /** 공개 범위. admin이면 운영자 계정에만 보인다(코스와 같다). */
  visibility: CourseVisibility
  /** 앱 목록 순서(작을수록 위). 순서 저장(reorderEvents)으로만 바뀐다. */
  sort_order: number
  created_at: string
  updated_at: string
}

/** 등록/수정 페이로드. 순서는 여기서 안 보낸다 — reorderEvents로만. */
export interface CommunityEventPayload {
  title: string
  body: string
  starts_at: string | null
  ends_at: string | null
  is_active: boolean
  visibility: CourseVisibility
}

/** 이벤트 하나의 상세 조회 수. 조회가 없는 이벤트는 목록에 없다(0). */
export interface EventViewCount {
  event_id: string
  /** 상세를 연 횟수. */
  views: number
  /** 상세를 연 사람 수(중복 제외). */
  viewers: number
}

export function listEvents(): Promise<CommunityEvent[]> {
  return request('/admin/events')
}

/** 이벤트별 상세 조회 수(전체 기간). 앱 업데이트 뒤부터 쌓인다. */
export function listEventViews(): Promise<EventViewCount[]> {
  return request('/admin/events/views')
}

/** 이벤트 순서를 통째로 저장한다. 이벤트 전부의 id를 보여줄 순서대로. 그새 목록이 바뀌었으면 409. */
export function reorderEvents(ids: string[]): Promise<CommunityEvent[]> {
  return request('/admin/events/order', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids }),
  })
}

export function createEvent(payload: CommunityEventPayload): Promise<CommunityEvent> {
  return request('/admin/events', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateEvent(id: string, payload: CommunityEventPayload): Promise<CommunityEvent> {
  return request(`/admin/events/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function deleteEvent(id: string): Promise<void> {
  return request(`/admin/events/${id}`, { method: 'DELETE' })
}

export function setEventImage(id: string, file: File): Promise<CommunityEvent> {
  const form = new FormData()
  form.set('file', file)
  return request(`/admin/events/${id}/image`, { method: 'PUT', body: form })
}

export function deleteEventImage(id: string): Promise<CommunityEvent> {
  return request(`/admin/events/${id}/image`, { method: 'DELETE' })
}

// --- 커뮤니티 배너 --------------------------------------------------------

/**
 * 커뮤니티 탭 상단 배너. 기능에 묶이지 않고 link_url로 갈 곳을 정한다.
 * 이미지가 없으면 앱에 안 뜬다.
 */
export interface CommunityBanner {
  id: string
  /** 운영툴 구분용 이름. 앱에는 이미지만 보인다. */
  title: string
  image_url: string | null
  /** https://… 또는 앱 화면(app:challenge-run/{id}, app:running-week 등). */
  link_url: string | null
  starts_at: string | null
  ends_at: string | null
  is_active: boolean
  visibility: CourseVisibility
  sort_order: number
  created_at: string
  updated_at: string
}

export interface CommunityBannerPayload {
  title: string
  link_url: string | null
  starts_at: string | null
  ends_at: string | null
  is_active: boolean
  visibility: CourseVisibility
}

export function listCommunityBanners(): Promise<CommunityBanner[]> {
  return request('/admin/community-banners')
}

export function reorderCommunityBanners(ids: string[]): Promise<CommunityBanner[]> {
  return request('/admin/community-banners/order', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids }),
  })
}

export function createCommunityBanner(payload: CommunityBannerPayload): Promise<CommunityBanner> {
  return request('/admin/community-banners', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateCommunityBanner(
  id: string,
  payload: CommunityBannerPayload,
): Promise<CommunityBanner> {
  return request(`/admin/community-banners/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function deleteCommunityBanner(id: string): Promise<void> {
  return request(`/admin/community-banners/${id}`, { method: 'DELETE' })
}

export function setCommunityBannerImage(id: string, file: File): Promise<CommunityBanner> {
  const form = new FormData()
  form.set('file', file)
  return request(`/admin/community-banners/${id}/image`, { method: 'PUT', body: form })
}

export function deleteCommunityBannerImage(id: string): Promise<CommunityBanner> {
  return request(`/admin/community-banners/${id}/image`, { method: 'DELETE' })
}

// --- 챌린지런 ------------------------------------------------------------

/** 챌린지런. apply_starts_at~ends_at 동안 앱에 보이고, apply_ends_at(비면 ends_at)까지 신청을 받는다. 삭제는 없다(is_active로 끈다). */
export interface ChallengeRun {
  id: string
  title: string
  description: string | null
  /** 신청을 마친 사람에게만 앱에 보이는 구매 링크. */
  purchase_url: string | null
  apply_starts_at: string
  /** 신청 마감. null이면 챌린지 종료(ends_at)까지 받는다. */
  apply_ends_at: string | null
  starts_at: string
  ends_at: string
  is_active: boolean
  visibility: CourseVisibility
  /** 러닝 인증 규칙. null이면 신청만 받는 챌린지. */
  rules: ChallengeRules | null
  /** 신청 폼 항목. null이면 기본 항목(이름·연락처·성별·나이·지역). */
  form: ChallengeFormConfig | null
  application_count: number
  created_at: string
  updated_at: string
}

/** 신청 폼 항목(서버 ChallengeFormConfig). fields는 그릴 순서, custom은 직접 만든 질문. */
export interface ChallengeFormConfig {
  fields: string[]
  custom: { key: string; label: string }[]
}

/** 달성 목표(서버 ChallengeGoal). 범위 안 스탬프 count개면 달성, 사람·회차당 한 번 보상. */
export interface ChallengeGoal {
  label: string
  /** period: 회차마다(회차가 없으면 기간 전체), total: 챌린지 전체 */
  scope: 'period' | 'total'
  count: number
  reward_type: 'none' | 'stamp' | 'coupon'
  stamp_definition_id: string | null
  coupon_id: string | null
}

/** 챌린지런 규칙(서버 ChallengeRules). 제한·회차는 null이면 없다. */
export interface ChallengeRules {
  type: 'distance' | 'course'
  min_distance_m: number | null
  course_ids: string[]
  per_day: number | null
  per_week: number | null
  period_days: number | null
  goals: ChallengeGoal[]
  /** 그림 두 개는 업로드 API로만 바꾼다(설정 저장은 저장된 값을 지킨다). */
  stamp_image_url: string | null
  board_image_url?: string | null
  /** 진행판 그림 위 칸 자리(비율). 비면 서버 기본값(NESCL 진행판 그림). */
  board_layout?: {
    aspect: number
    columns: number[]
    rows: number[]
    stamp_size: number
  } | null
}

/** 챌린지 스탬프 한 개. week가 null이면 운영자의 오픈 전 미리보기 스탬프(집계 제외). */
export interface ChallengeStampRow {
  id: string
  user_id: string
  nickname: string | null
  email: string | null
  /** app | garmin | suunto | course */
  source: string
  run_id: string | null
  url: string | null
  run_started_at: string
  run_date: string
  period_starts_at: string
  week: number | null
  distance_meters: number
  course_name: string | null
  created_at: string
}

/** 참가자 진행 현황(서버 AdminChallengeParticipantOut). 순위 = 스탬프 수 → 인증 거리 합. */
export interface ChallengeParticipant {
  rank: number
  user_id: string
  nickname: string | null
  email: string | null
  applied_at: string
  stamp_count: number
  distance_meters: number
  period_counts: number[]
  goals: string[]
  last_stamp_at: string | null
}

export interface ChallengeRunPayload {
  title: string
  description: string | null
  purchase_url: string | null
  apply_starts_at: string
  apply_ends_at: string | null
  starts_at: string
  ends_at: string
  is_active: boolean
  visibility: CourseVisibility
  /** 보내면 바꾸고, 빼면 저장된 규칙을 그대로 둔다. null이면 신청만 받는 챌린지. */
  rules?: ChallengeRules | null
  form?: ChallengeFormConfig | null
}

/** 공용 신청 폼 정보. fields는 answers의 키 순서(CSV 열 순서)다. */
export interface ApplicationForm {
  fields: string[]
  /** 직접 만든 질문 키 → 라벨. */
  labels?: Record<string, string>
  consents: { key: string; version: number; title: string; text: string; required: boolean }[]
}

export interface ChallengeRunApplication {
  id: string
  user_id: string
  nickname: string | null
  email: string | null
  answers: Record<string, string | number>
  /** 동의 키 → {version, agreed_at}. */
  agreements: Record<string, { version: number; agreed_at: string }>
  expires_at: string
  created_at: string
}

export function listChallengeRuns(): Promise<ChallengeRun[]> {
  return request('/admin/challenge-runs')
}

export function createChallengeRun(payload: ChallengeRunPayload): Promise<ChallengeRun> {
  return request('/admin/challenge-runs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateChallengeRun(id: string, payload: ChallengeRunPayload): Promise<ChallengeRun> {
  return request(`/admin/challenge-runs/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function listChallengeRunApplications(
  id: string,
): Promise<{ form: ApplicationForm; applications: ChallengeRunApplication[] }> {
  return request(`/admin/challenge-runs/${id}/applications`)
}

export function listChallengeStamps(id: string): Promise<ChallengeStampRow[]> {
  return request(`/admin/challenge-runs/${id}/stamps`)
}

export function deleteChallengeStamp(id: string, stampId: string): Promise<void> {
  return request(`/admin/challenge-runs/${id}/stamps/${stampId}`, { method: 'DELETE' })
}

export function listChallengeParticipants(id: string): Promise<ChallengeParticipant[]> {
  return request(`/admin/challenge-runs/${id}/participants`)
}

/** 진행판 배경(board)·도장(stamp) 그림 올리기(교체 포함). 규칙이 있는 챌린지만. */
export function uploadChallengeImage(
  id: string,
  kind: 'board' | 'stamp',
  file: File,
): Promise<ChallengeRun> {
  const form = new FormData()
  form.set('file', file)
  return request(`/admin/challenge-runs/${id}/images/${kind}`, { method: 'PUT', body: form })
}

export type ChallengeBoardLayout = NonNullable<ChallengeRules['board_layout']>

/** 진행판 그림 위 칸 자리 저장. null이면 기본값(NESCL 진행판 그림)으로 돌아간다. */
export function setChallengeBoardLayout(
  id: string,
  layout: ChallengeBoardLayout | null,
): Promise<ChallengeRun> {
  return request(`/admin/challenge-runs/${id}/board-layout`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(layout),
  })
}

export function deleteChallengeImage(id: string, kind: 'board' | 'stamp'): Promise<ChallengeRun> {
  return request(`/admin/challenge-runs/${id}/images/${kind}`, { method: 'DELETE' })
}


// --- 공지 ---------------------------------------------------------------

/** 전체 목록(예약·만료 포함). 공개 GET /notices는 노출 중인 것만 주고 앱 JWT가 필요하다. */
export function listNotices(): Promise<Notice[]> {
  return request('/admin/notices')
}

export function createNotice(payload: NoticePayload): Promise<Notice> {
  return request('/admin/notices', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateNotice(id: string, payload: NoticePayload): Promise<Notice> {
  return request(`/admin/notices/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

/** 공지 순서를 통째로 저장한다. 공지 전부의 id를 보여줄 순서대로. 그새 목록이 바뀌었으면 409. */
export function reorderNotices(ids: string[]): Promise<Notice[]> {
  return request('/admin/notices/order', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids }),
  })
}

export function deleteNotice(id: string): Promise<void> {
  return request(`/admin/notices/${id}`, { method: 'DELETE' })
}

export function setNoticeImage(id: string, file: File): Promise<Notice> {
  const form = new FormData()
  form.set('file', file)
  return request(`/admin/notices/${id}/image`, { method: 'PUT', body: form })
}

export function deleteNoticeImage(id: string): Promise<Notice> {
  return request(`/admin/notices/${id}/image`, { method: 'DELETE' })
}

// --- 협력업체 -----------------------------------------------------------

/** 전체 목록(이름순). 코스 폼의 업체 선택지로도 쓴다. */
export function listPartners(): Promise<Partner[]> {
  return request('/admin/partners')
}

export function createPartner(payload: PartnerPayload): Promise<Partner> {
  return request('/admin/partners', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updatePartner(id: string, payload: PartnerPayload): Promise<Partner> {
  return request(`/admin/partners/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

/** 삭제하면 연결된 코스에서도 빠진다(서버 FK CASCADE). */
export function deletePartner(id: string): Promise<void> {
  return request(`/admin/partners/${id}`, { method: 'DELETE' })
}

export function setPartnerThumbnail(id: string, file: File): Promise<Partner> {
  const form = new FormData()
  form.set('file', file)
  return request(`/admin/partners/${id}/thumbnail`, { method: 'PUT', body: form })
}

export function deletePartnerThumbnail(id: string): Promise<Partner> {
  return request(`/admin/partners/${id}/thumbnail`, { method: 'DELETE' })
}

/** 갤러리 이미지 한 장을 맨 뒤에 붙인다. */
export function addPartnerImage(id: string, file: File): Promise<Partner> {
  const form = new FormData()
  form.set('file', file)
  return request(`/admin/partners/${id}/images`, { method: 'POST', body: form })
}

/** 갤러리 이미지 순서 바꾸기·빼기. 지금 있는 URL로만(빠진 것은 서버가 지운다). */
export function setPartnerImages(id: string, imageUrls: string[]): Promise<Partner> {
  return request(`/admin/partners/${id}/images`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ image_urls: imageUrls }),
  })
}

// --- 쿠폰 ---------------------------------------------------------------
// 템플릿 행은 서버 마이그레이션이 심는다 — 여기서는 수정·지급·현황만.

/** 지급 조건. 서버 app/coupon_rules.TRIGGER_TYPES와 같다. */
export type CouponTriggerType = 'manual' | 'course_complete' | 'bingo_complete' | 'bingo_lines'
/** 사용 방식. partner_pin: 앱에서 업체 번호 입력. kakao_channel: 카카오톡 채널 문의 → 운영자가 지급완료. */
export type CouponRedeemType = 'partner_pin' | 'kakao_channel'

export interface Coupon {
  id: string
  name: string
  description: string | null
  benefit: string
  valid_until: string | null
  trigger_type: CouponTriggerType
  /** bingo_lines의 기준 줄 수. 다른 조건은 null. */
  lines: number | null
  redeem_type: CouponRedeemType
  /** 조건을 채웠을 때 지급될 확률(%). 100이면 확정. */
  win_rate_percent: number
  /** 총 발급 수량. null이면 무제한. */
  stock: number | null
  /** 끄면 자동 지급이 멈춘다. 이미 발급된 쿠폰은 그대로 쓸 수 있다. */
  is_active: boolean
  /** 쓸 수 있는 업체. 비어 있으면 모든 업체. */
  partner_ids: string[]
  created_at: string
  issued_count: number
  used_count: number
}

export interface CouponPayload {
  name: string
  benefit: string
  description: string | null
  valid_until: string | null
  is_active: boolean
  win_rate_percent: number
  stock: number | null
  partner_ids: string[]
}

/** revoked = 운영자 회수. 앱에는 안 보이고 사용도 막힌다. */
export type CouponStatus = 'available' | 'used' | 'expired' | 'revoked'

export interface IssuedCoupon {
  id: string
  code: string
  user_id: string
  nickname: string | null
  issued_at: string
  used_at: string | null
  used_partner_name: string | null
  status: CouponStatus
}

export function listCoupons(): Promise<Coupon[]> {
  return request('/admin/coupons')
}

export function updateCoupon(id: string, payload: CouponPayload): Promise<Coupon> {
  return request(`/admin/coupons/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

/** 고른 회원들에게 한 장씩 지급. 실제 발급된 수를 돌려준다. */
export function issueCoupon(id: string, userIds: string[]): Promise<{ issued: number }> {
  return request(`/admin/coupons/${id}/issue`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_ids: userIds }),
  })
}

export interface StampIssueResult {
  issued: number
  /** 이미 갖고 있어 건너뛴 회원 수. */
  skipped: number
}

/** 스탬프 수동 지급 — 획득 조건·노출 여부를 따지지 않고 스탬프만 준다(연쇄 보상 없음). */
export function issueStamp(id: string, userIds: string[]): Promise<StampIssueResult> {
  return request(`/admin/stamps/${id}/issue`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_ids: userIds }),
  })
}

/** 주어진 회원 중 이 스탬프를 이미 가진 회원 id. */
export function getStampHolders(id: string, userIds: string[]): Promise<string[]> {
  const params = new URLSearchParams()
  userIds.forEach((uid) => params.append('user_ids', uid))
  return request(`/admin/stamps/${id}/holders?${params}`)
}

export interface UserStamp {
  id: string
  stamp_definition_id: string
  name: string
  display_image_url: string | null
  acquired_at: string
  /** 달린 기록으로 받았으면 true, 운영자 지급 등 러닝 없이 받았으면 false. */
  from_run: boolean
}

export function getUserStamps(id: string): Promise<UserStamp[]> {
  return request(`/admin/users/${id}/stamps`)
}

export function listIssuedCoupons(
  id: string,
  limit: number,
  offset: number,
): Promise<{ total: number; items: IssuedCoupon[] }> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  return request(`/admin/coupons/${id}/issued?${params}`)
}

// --- 경품 지급 처리 -------------------------------------------------------
// kakao_channel 쿠폰은 사용자가 카카오톡 채널로 캡처를 보내고, 운영자가 코드로 찾아 지급완료를 누른다.

export interface RewardFulfillment {
  id: string
  code: string
  user_id: string
  nickname: string | null
  coupon_id: string
  coupon_name: string
  benefit: string
  lines: number | null
  issued_at: string
  used_at: string | null
  valid_until: string | null
  status: CouponStatus
}

export function listRewardFulfillments(
  pendingOnly: boolean,
  q: string,
  limit: number,
  offset: number,
): Promise<{ total: number; items: RewardFulfillment[] }> {
  const params = new URLSearchParams({
    pending_only: String(pendingOnly),
    limit: String(limit),
    offset: String(offset),
  })
  if (q.trim()) params.set('q', q.trim())
  return request(`/admin/rewards/fulfillments?${params}`)
}

/** 지급완료 처리. 이미 처리됐으면 409, 수령 기한이 지났으면 410. */
export function completeRewardFulfillment(userCouponId: string): Promise<RewardFulfillment> {
  return request(`/admin/rewards/fulfillments/${userCouponId}/complete`, { method: 'POST' })
}

export type CouponDrawResult = 'won' | 'lost' | 'sold_out'

export interface CouponDraw {
  id: string
  coupon_id: string
  coupon_name: string
  user_id: string
  nickname: string | null
  grant_key: string
  result: CouponDrawResult
  /** 당첨이면 발급된 쿠폰 코드. */
  code: string | null
  drawn_at: string
}

export function listCouponDraws(
  couponId: string | null,
  q: string,
  limit: number,
  offset: number,
): Promise<{ total: number; items: CouponDraw[] }> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (couponId) params.set('coupon_id', couponId)
  if (q.trim()) params.set('q', q.trim())
  return request(`/admin/rewards/draws?${params}`)
}

// --- 홈 구성 ------------------------------------------------------------

/** 홈 섹션의 한 칸. 서버 HomeCurationItem과 1:1. id는 코스 또는 협력업체 id. */
export interface HomeCurationItem {
  id: string
  /** 큐레이션 설명. 앱 노출 방식은 아직 미정. */
  describe: string | null
  /** 형태 미정 부가 정보. 편집 UI는 없고 저장 시 그대로 돌려보낸다. */
  detail: Record<string, unknown>
}

/** 앱 홈 구성. 서버 HomeCurationOut과 1:1. 앞에 있을수록 먼저 나온다. */
export interface HomeCuration {
  /** '러닝 코스 큐레이션'에 띄울 코스. */
  courses: HomeCurationItem[]
  /** '추천 협력 업체'에 띄울 업체. */
  partners: HomeCurationItem[]
}

export function getHome(): Promise<HomeCuration> {
  return request('/admin/home')
}

/** 앱 홈 '러닝 코스 큐레이션'을 교체한다. 앞에 있을수록 먼저 나온다. */
export function setHomeCourses(items: HomeCurationItem[]): Promise<void> {
  return request('/admin/home/courses', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ items }),
  })
}

/** 앱 홈 '추천 협력 업체'를 교체한다. 앞에 있을수록 먼저 나온다. */
export function setHomePartners(items: HomeCurationItem[]): Promise<void> {
  return request('/admin/home/partners', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ items }),
  })
}

export function geocode(address: string): Promise<{ results: GeocodeResult[] }> {
  return request(`/admin/geo/geocode?address=${encodeURIComponent(address)}`)
}

// --- 지표 ---------------------------------------------------------------

/** 지표 하나의 메타. group_bys는 이 지표가 지원하는 쪼개기 차원. */
export interface MetricInfo {
  name: string
  label: string
  /** 드롭다운 묶음 이름(서버 registry가 정한다). */
  group: string
  group_bys: MetricGroupBy[]
}

export type MetricGroupBy = 'none' | 'day' | 'course'

/** 지표 값 한 점. key는 group_by에 따라 null(합계)/날짜/코스 id, name은 코스명. */
export interface MetricPoint {
  key: string | null
  name: string | null
  count: number
}

export interface MetricQuery {
  from?: string
  to?: string
  group_by?: MetricGroupBy
}

function metricParams(query: MetricQuery): string {
  const params = new URLSearchParams()
  if (query.from) params.set('from', query.from)
  if (query.to) params.set('to', query.to)
  if (query.group_by) params.set('group_by', query.group_by)
  const qs = params.toString()
  return qs ? `?${qs}` : ''
}

export function listMetrics(): Promise<MetricInfo[]> {
  return request('/admin/metrics')
}

export function getMetric(name: string, query: MetricQuery = {}): Promise<MetricPoint[]> {
  return request(`/admin/metrics/${name}${metricParams(query)}`)
}

/** 여러 지표를 한 번에. 응답은 {지표 이름: 점 목록}. */
/** 가입 주 하나의 재방문. returned 키는 '1'·'7'·'30'(일), 아직 못 재는 칸은 null. */
export interface RetentionCohort {
  week_start: string
  signups: number
  returned: Record<string, number | null>
}

export function getRetention(weeks = 8): Promise<RetentionCohort[]> {
  return request(`/admin/metrics/retention?weeks=${weeks}`)
}

/** 화면 하나의 조회(PV)·체류시간. 잴 수 있는 조회가 없으면 avg/median은 null. */
export interface ScreenStat {
  screen: string
  views: number
  users: number
  avg_sec: number | null
  median_sec: number | null
  total_sec: number
}

export function getScreenStats(from: string, to: string): Promise<ScreenStat[]> {
  return request(`/admin/metrics/screens?from=${from}&to=${to}`)
}

export function getMetricsBatch(
  names: string[],
  query: MetricQuery = {},
): Promise<Record<string, MetricPoint[]>> {
  const qs = metricParams(query)
  const sep = qs ? '&' : '?'
  return request(`/admin/metrics/batch${qs}${sep}names=${names.join(',')}`)
}

// --- 회원 ---------------------------------------------------------------

export interface UserSummary {
  id: string
  nickname: string | null
  /** 가입에 쓰인 소셜 로그인. 보통 하나: kakao / apple / google. */
  providers: string[]
  email: string | null
  /** 최근 로그에 찍힌 기기(ios/android). 로그가 없으면 null. */
  platform: string | null
  /** 최근 로그에 찍힌 기기 모델(예: samsung SM-S918N, iPhone15,2). 없으면 null. */
  device: string | null
  created_at: string
  last_login_at: string | null
  completed_count: number
  /** 알림 수신 상태. none = 등록된 기기 없음. */
  notification: 'authorized' | 'denied' | 'not_determined' | 'none'
}

export interface UserDetail extends UserSummary {
  profile_image_url: string | null
  completed_courses: { course_id: string; name: string; acquired_at: string }[]
}

export type UserSortKey = 'nickname' | 'email' | 'created_at' | 'last_login_at' | 'completed_count'

/** 회원 목록(탈퇴 제외). keyword는 닉네임·이메일 부분일치, 정렬 기본은 가입일 최신순. */
export function listUsers(
  keyword: string,
  limit: number,
  offset: number,
  sort: { key: UserSortKey; dir: 'asc' | 'desc' } = { key: 'created_at', dir: 'desc' },
): Promise<{ total: number; items: UserSummary[] }> {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
    sort: sort.key,
    order: sort.dir,
  })
  if (keyword.trim()) params.set('keyword', keyword.trim())
  return request(`/admin/users?${params}`)
}

export function getUser(id: string): Promise<UserDetail> {
  return request(`/admin/users/${id}`)
}

export interface UserCouponRow {
  id: string
  code: string
  coupon_id: string
  coupon_name: string
  benefit: string
  redeem_type: CouponRedeemType
  /** 자동 발급 출처(course:… / bingo:… / bingo_lines:…). 운영자 수동 지급은 null. */
  grant_key: string | null
  issued_at: string
  used_at: string | null
  valid_until: string | null
  used_partner_name: string | null
  status: CouponStatus
  revoked_at: string | null
  revoked_reason: string | null
}

export interface UserCouponDraw {
  id: string
  coupon_id: string
  coupon_name: string
  grant_key: string
  result: CouponDrawResult
  code: string | null
  drawn_at: string
}

export interface UserCoupons {
  /** 보유 중 — 사용 가능 + 만료. */
  held: UserCouponRow[]
  used: UserCouponRow[]
  draws: UserCouponDraw[]
}

export function getUserCoupons(id: string): Promise<UserCoupons> {
  return request(`/admin/users/${id}/coupons`)
}

// --- 회수 · 운영 처리 이력 ---------------------------------------------------
// 회수는 한 건씩만. 스탬프를 빼도 그걸로 받은 빙고 보상은 자동으로 빠지지 않는다.

function revokeBody(reason: string): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reason }),
  }
}

/** 스탬프 삭제. 빙고판은 스탬프에서 계산하므로 칸도 함께 비워진다. */
export function revokeUserStamp(userId: string, stampId: string, reason: string): Promise<void> {
  return request(`/admin/users/${userId}/stamps/${stampId}/revoke`, revokeBody(reason))
}

/** 쿠폰 회수. 사용(지급완료)한 쿠폰은 409. */
export function revokeUserCoupon(userId: string, userCouponId: string, reason: string): Promise<void> {
  return request(`/admin/users/${userId}/coupons/${userCouponId}/revoke`, revokeBody(reason))
}

export type AdminActionKind =
  | 'stamp_issue'
  | 'stamp_revoke'
  | 'coupon_issue'
  | 'coupon_revoke'
  | 'course_complete'
  | 'reward_fulfill'

export interface AdminAction {
  id: string
  created_at: string
  admin_username: string
  action: AdminActionKind | string
  target_type: string
  target_id: string | null
  /** 행위별 부가 정보(name/coupon_name/course_name/code/reason …). */
  detail: Record<string, unknown>
}

/** 이 회원에게 운영자가 한 처리, 최신순 최대 100건. */
export function getUserAdminActions(id: string): Promise<AdminAction[]> {
  return request(`/admin/users/${id}/admin-actions`)
}

// --- 러닝 기록 ---------------------------------------------------------------

export interface AdminRun {
  id: string
  user_id: string
  /** 탈퇴/미설정이면 null. */
  nickname: string | null
  email: string | null
  /** 코스 없이 뛴 러닝(자유 러닝)이면 null. */
  course_id: string | null
  course_name: string | null
  distance_km: number
  duration_sec: number
  started_at: string
  ended_at: string
  /** 완주 / 검증 중 / 미완주 / 코스 없이 뛴 러닝. */
  completion: 'completed' | 'pending' | 'incomplete' | 'none'
  /** 코스 경로 일치율 0~1. 검증 전이거나 코스 없이 뛰었으면 null. */
  match_rate: number | null
  /** 달리던 중 앱이 죽어 다음 실행 때 복구됐는지. 이어달리기는 한 구간이라도 그랬으면 true. */
  app_killed: boolean
  /** 그 러닝을 하던 앱의 플랫폼·빌드 버전(예: '2.4.0+20'). 행동 로그가 없던 옛 기록은 null. */
  platform: string | null
  app_version: string | null
  /** 이어달리기로 나눠 뛴 구간(처음 뛴 것부터). 한 번에 뛴 기록이면 빈 배열. */
  segments: AdminRunSegment[]
}

export interface AdminRunSegment {
  started_at: string
  distance_km: number
  duration_sec: number
  /** 이 구간을 달리던 중 앱이 죽었는지. */
  app_killed: boolean
}

/** 모든 회원의 러닝 기록. from/to는 KST 날짜(YYYY-MM-DD) 양끝 포함, 시작 시각 기준. */
export function listAdminRuns(
  from: string,
  to: string,
  order: 'asc' | 'desc',
  limit: number,
  offset: number,
  q = '',
): Promise<{ total: number; items: AdminRun[] }> {
  const params = new URLSearchParams({
    from,
    to,
    order,
    limit: String(limit),
    offset: String(offset),
  })
  if (q.trim()) params.set('q', q.trim())
  return request(`/admin/runs?${params}`)
}

// --- 원본 로그 ---------------------------------------------------------

export interface UserLogRow {
  id: string
  log_name: string
  user_id: string | null
  nickname: string | null
  session_id: string | null
  detail: Record<string, unknown>
  platform: string | null
  app_version: string | null
  /** 서버 수신 시각. */
  created_at: string
  /** 앱 발생 시각. 옛 앱·서버 기록 로그는 null. */
  user_time: string | null
}

export interface UserLogFilter {
  log_name?: string
  user_id?: string
  /** 부분 일치. */
  nickname?: string
  session_id?: string
  from?: string
  to?: string
}

export interface LogNameInfo {
  name: string
  label: string
  group: string
}

/** 앱이 보낼 수 있는 로그 이름 목록. 필터 드롭다운용. */
export function listLogNames(): Promise<LogNameInfo[]> {
  return request('/admin/user-logs/names')
}

/** 최신순 한 페이지. next_cursor를 다시 넘기면 다음 페이지가 이어진다. */
export function listUserLogs(
  filter: UserLogFilter,
  cursor?: string | null,
  limit = 50,
): Promise<{ items: UserLogRow[]; next_cursor: string | null }> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filter)) {
    if (value) params.set(key, value)
  }
  params.set('limit', String(limit))
  if (cursor) params.set('cursor', cursor)
  return request(`/admin/user-logs?${params}`)
}

// --- 알림 --------------------------------------------------------------

export type NotificationAudience =
  | { kind: 'all' }
  | { kind: 'authorized' }
  | { kind: 'users'; user_ids: string[] }

export type NotificationSendStatus = 'scheduled' | 'sending' | 'done' | 'canceled'
export type PushStatus =
  | 'pending'
  | 'sending'
  | 'sent'
  | 'failed'
  | 'no_permission'
  | 'no_device'
  | 'skipped'
/** none = 등록된 기기 없음. */
export type NotificationPermission = 'authorized' | 'denied' | 'not_determined' | 'none'

export interface NotificationSend {
  id: string
  type: string
  title: string
  body: string
  link_url: string | null
  audience: { kind: 'all' | 'authorized' | 'users'; user_ids?: string[] }
  status: NotificationSendStatus
  scheduled_at: string | null
  target_count: number
  sent_count: number
  failed_count: number
  no_device_count: number
  /** 기기는 있는데 알림 권한을 안 켠 회원 수. */
  no_permission_count: number
  /** 아직 안 보낸 수. */
  pending_count: number
  /** 상세에서만 온다. */
  read_count: number | null
  admin_username: string | null
  created_at: string
  finished_at: string | null
}

export interface NotificationRecord {
  id: string
  send_id: string | null
  user_id: string
  nickname: string | null
  email: string | null
  type: string
  title: string
  body: string
  push_status: PushStatus
  push_error: string | null
  pushed_at: string | null
  read_at: string | null
  created_at: string
}

export interface NotificationDevice {
  user_id: string
  nickname: string | null
  email: string | null
  permission: NotificationPermission
  platforms: string[]
  app_version: string | null
  device_count: number
  /** 지금 허용 상태인 기기 중 가장 먼저 허용한 시각. */
  authorized_at: string | null
  updated_at: string | null
}

export interface NotificationType {
  key: string
  label: string
  automatic: boolean
  count: number
}

const JSON_POST = { method: 'POST', headers: { 'Content-Type': 'application/json' } }

/** 알림을 눌렀을 때 열 앱 화면. link가 link_url 값이고 첫 항목(홈)이 기본값이다. */
export interface NotificationScreen {
  link: string
  label: string
}

export function listNotificationScreens(): Promise<NotificationScreen[]> {
  return request('/admin/notification-screens')
}

export function listNotificationTypes(): Promise<NotificationType[]> {
  return request('/admin/notification-types')
}

export function previewNotificationAudience(audience: NotificationAudience): Promise<{ count: number }> {
  return request('/admin/notification-sends/preview', { ...JSON_POST, body: JSON.stringify(audience) })
}

export function createNotificationSend(payload: {
  title: string
  body: string
  link_url: string | null
  audience: NotificationAudience
  scheduled_at: string | null
}): Promise<NotificationSend> {
  return request('/admin/notification-sends', { ...JSON_POST, body: JSON.stringify(payload) })
}

/** 남은 대기 건을 한 묶음 보낸다. processed가 0이면 지금 보낼 게 없다. */
export function dispatchNotificationSend(id: string): Promise<{ processed: number; send: NotificationSend }> {
  return request(`/admin/notification-sends/${id}/dispatch`, { method: 'POST' })
}

export function cancelNotificationSend(id: string): Promise<NotificationSend> {
  return request(`/admin/notification-sends/${id}/cancel`, { method: 'POST' })
}

export function listNotificationSends(
  limit: number,
  offset: number,
): Promise<{ total: number; items: NotificationSend[] }> {
  return request(`/admin/notification-sends?limit=${limit}&offset=${offset}`)
}

export function getNotificationSend(id: string): Promise<NotificationSend> {
  return request(`/admin/notification-sends/${id}`)
}

export function listNotificationRecipients(
  id: string,
  status: PushStatus | '',
  limit: number,
  offset: number,
): Promise<{ total: number; items: NotificationRecord[] }> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (status) params.set('status', status)
  return request(`/admin/notification-sends/${id}/recipients?${params}`)
}

export function listNotificationRecords(
  from: string,
  to: string,
  type: string,
  q: string,
  limit: number,
  offset: number,
): Promise<{ total: number; items: NotificationRecord[] }> {
  const params = new URLSearchParams({ from, to, limit: String(limit), offset: String(offset) })
  if (type) params.set('type', type)
  if (q.trim()) params.set('q', q.trim())
  return request(`/admin/notifications?${params}`)
}

export function listNotificationDevices(
  permission: NotificationPermission | '',
  q: string,
  limit: number,
  offset: number,
): Promise<{
  total: number
  summary: Record<NotificationPermission, number>
  items: NotificationDevice[]
}> {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (permission) params.set('permission', permission)
  if (q.trim()) params.set('q', q.trim())
  return request(`/admin/notification-devices?${params}`)
}
