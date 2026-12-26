import { useCallback, useEffect, useRef, useState } from 'react'

import {
  ApiError,
  createChallengeRun,
  deleteChallengeImage,
  deleteChallengeStamp,
  listChallengeParticipants,
  listChallengeRunApplications,
  listChallengeRuns,
  listChallengeStamps,
  listCoupons,
  listCourses,
  listStamps,
  setChallengeBoardLayout,
  updateChallengeRun,
  uploadChallengeImage,
  type ApplicationForm,
  type ChallengeBoardLayout,
  type ChallengeFormConfig,
  type ChallengeGoal,
  type ChallengeParticipant,
  type ChallengeRun,
  type ChallengeRunApplication,
  type ChallengeRunPayload,
  type ChallengeRules,
  type ChallengeStampRow,
  type Coupon,
  type Course,
  type CourseVisibility,
  type StampDefinition,
} from '../api'
import { downloadCsv } from '../utils/csv'
import { snapshot } from '../utils/saveSteps'

interface Props {
  onUnauthorized: () => void
}

type Status = 'hidden' | 'scheduled' | 'applying' | 'closed' | 'running' | 'ended'

/** 신청을 받는 마지막 시각. 신청 마감이 비면 챌린지 종료까지다(서버 is_accepting과 같다). */
function applyClosesAt(challenge: ChallengeRun): Date {
  return new Date(challenge.apply_ends_at ?? challenge.ends_at)
}

/** 서버 routers/challenge_runs.is_visible·is_accepting과 같은 규칙에 진행 단계를 더했다. */
function statusOf(challenge: ChallengeRun, now: Date): Status {
  if (!challenge.is_active) return 'hidden'
  if (new Date(challenge.apply_starts_at) > now) return 'scheduled'
  if (new Date(challenge.ends_at) <= now) return 'ended'
  if (new Date(challenge.starts_at) <= now) return 'running'
  return applyClosesAt(challenge) > now ? 'applying' : 'closed'
}

const STATUS_LABEL: Record<Status, string> = {
  hidden: '숨김',
  scheduled: '예약',
  applying: '신청 중',
  closed: '신청 마감',
  running: '진행 중',
  ended: '종료',
}

/** 공용 신청 폼 항목 라벨과 값 표시. 서버 app/forms.FIELDS의 키와 같다. */
const FIELD_LABEL: Record<string, string> = {
  name: '이름',
  phone: '연락처',
  gender: '성별',
  age: '나이',
  residence: '거주지',
  region: '지역',
}
const VALUE_LABEL: Record<string, Record<string, string>> = {
  gender: { male: '남', female: '여' },
  residence: { jeju: '도민', non_jeju: '도외' },
}

function answerText(key: string, value: string | number | undefined): string {
  if (value == null) return ''
  return VALUE_LABEL[key]?.[String(value)] ?? String(value)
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

/**
 * 챌린지런 관리. '진행 중 챌린지' 탭에서 고른 챌린지의 설정·그림·참가자·스탬프·신청자를 보고,
 * '신규 챌린지런 추가' 탭에서 규칙까지 정해 새 챌린지를 연다. 규칙(인증 방식: 거리·코스, 제한, 회차,
 * 목표·보상)은 서버가 판정하고 앱은 진행판만 그린다(app/challenge_stamps.py).
 */
export default function ChallengeRunListPage({ onUnauthorized }: Props) {
  const [tab, setTab] = useState<'list' | 'ended' | 'create'>('list')
  const [challenges, setChallenges] = useState<ChallengeRun[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const options = useRuleOptions()

  const reload = useCallback(() => {
    listChallengeRuns()
      .then((loaded) => {
        setChallenges(loaded)
        setError(null)
      })
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 401) {
          onUnauthorized()
          return
        }
        setError(err instanceof ApiError ? err.message : '챌린지 목록을 불러오지 못했어요.')
      })
  }, [onUnauthorized])

  useEffect(() => {
    reload()
  }, [reload])

  const now = new Date()
  const ended = tab === 'ended'
  // 진행 중 탭: 아직 안 끝난 것(예약·신청 중·진행 중·숨김). 종료 탭: 진행 종료가 지난 것.
  const shown = (challenges ?? []).filter((c) => (new Date(c.ends_at) <= now) === ended)
  const selected = shown.find((c) => c.id === selectedId) ?? shown[0] ?? null

  return (
    <>
      <div className="page-head">
        <h2>챌린지런</h2>
      </div>
      <div className="tabs" style={{ marginTop: 0, marginBottom: 16 }}>
        <button className={tab === 'list' ? 'active' : undefined} onClick={() => setTab('list')}>
          진행 중 챌린지
        </button>
        <button className={tab === 'ended' ? 'active' : undefined} onClick={() => setTab('ended')}>
          종료된 챌린지
        </button>
        <button className={tab === 'create' ? 'active' : undefined} onClick={() => setTab('create')}>
          신규 챌린지런 추가
        </button>
      </div>

      {tab === 'create' && (
        <CreateTab
          options={options}
          onCreated={(created) => {
            setSelectedId(created.id)
            setTab('list')
            reload()
          }}
        />
      )}

      {tab !== 'create' && (
        <>
          {error && <div className="error">{error}</div>}
          {challenges == null && !error && <p className="muted">불러오는 중…</p>}
          {challenges && shown.length === 0 && (
            <p className="muted">{ended ? '종료된 챌린지가 없어요.' : '진행 중인 챌린지가 없어요.'}</p>
          )}
          {shown.length > 0 && (
            <table>
              <thead>
                <tr>
                  <th>제목</th>
                  <th>인증 방식</th>
                  <th>상태</th>
                  <th>신청 기간</th>
                  <th>진행 기간</th>
                  <th>신청자</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((challenge) => {
                  const status = statusOf(challenge, now)
                  return (
                    <tr
                      key={challenge.id}
                      className={challenge.id === selected?.id ? 'selected' : undefined}
                      onClick={() => setSelectedId(challenge.id)}
                    >
                      <td>
                        <strong>{challenge.title}</strong>
                        {challenge.visibility === 'admin' && <div className="muted">운영자만</div>}
                      </td>
                      <td>{typeLabel(challenge.rules)}</td>
                      <td>
                        <span
                          className={`badge ${status === 'applying' || status === 'running' ? 'live' : status === 'scheduled' ? 'scheduled' : 'expired'}`}
                        >
                          {STATUS_LABEL[status]}
                        </span>
                      </td>
                      <td className="muted">
                        {formatDateTime(challenge.apply_starts_at)} ~{' '}
                        {formatDateTime(applyClosesAt(challenge).toISOString())}
                      </td>
                      <td className="muted">
                        {formatDateTime(challenge.starts_at)} ~ {formatDateTime(challenge.ends_at)}
                      </td>
                      <td>{challenge.application_count.toLocaleString()}명</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}

          {selected && <h2 className="cr-selected-title">{selected.title}</h2>}
          {selected && !ended && (
            <>
              <SettingsSection
                key={`settings-${selected.id}-${selected.updated_at}`}
                challenge={selected}
                options={options}
                onSaved={reload}
              />
              {selected.rules && (
                <BoardImageSection
                  key={`images-${selected.id}-${selected.updated_at}`}
                  challenge={selected}
                  onSaved={reload}
                />
              )}
            </>
          )}
          {selected && ended && <EndedSummary key={`summary-${selected.id}`} challenge={selected} options={options} />}
          {selected && <ParticipantsSection key={`participants-${selected.id}`} challenge={selected} />}
          {selected?.rules && <StampSection key={`stamps-${selected.id}`} challenge={selected} />}
        </>
      )}
    </>
  )
}

/** 종료된 챌린지의 규칙 요약(조회 전용). 참가자·스탬프는 아래 섹션이 그대로 보여준다. */
function EndedSummary({ challenge, options }: { challenge: ChallengeRun; options: RuleOptions }) {
  const rules = challenge.rules
  const courseName = (id: string) => options.courses.find((c) => c.id === id)?.name ?? id
  const rewardName = (g: ChallengeGoal) =>
    g.reward_type === 'stamp'
      ? `특별 스탬프 ${options.stamps.find((s) => s.id === g.stamp_definition_id)?.name ?? ''}`
      : g.reward_type === 'coupon'
        ? `쿠폰 ${options.coupons.find((c) => c.id === g.coupon_id)?.name ?? ''}`
        : '보상 없음(응모)'
  const rows: [string, string][] = [
    ['신청 기간', `${formatDateTime(challenge.apply_starts_at)} ~ ${formatDateTime(applyClosesAt(challenge).toISOString())}`],
    ['진행 기간', `${formatDateTime(challenge.starts_at)} ~ ${formatDateTime(challenge.ends_at)}`],
    ['인증 방식', typeLabel(rules)],
  ]
  if (rules) {
    if (rules.type === 'distance') rows.push(['인증 거리', `1회 ${(rules.min_distance_m ?? 0) / 1000}km 이상`])
    else rows.push(['지정 코스', rules.course_ids.map(courseName).join(', ')])
    rows.push(['회차', rules.period_days ? `${rules.period_days}일` : '없음(기간 전체)'])
    rows.push(['하루 최대', rules.per_day ? `${rules.per_day}개` : '제한 없음'])
    rows.push(['회차 최대', rules.per_week ? `${rules.per_week}개` : '제한 없음'])
    rows.push([
      '달성 목표',
      rules.goals.length
        ? rules.goals
            .map((g) => `${g.label}: ${g.scope === 'period' ? '회차마다' : '전체'} ${g.count}개 → ${rewardName(g)}`)
            .join(' / ')
        : '없음',
    ])
  }
  return (
    <div className="card cr-card">
      <h3 className="cr-card-title">챌린지 정보</h3>
      <table className="kv-table">
        <tbody>
          {rows.map(([k, v]) => (
            <tr key={k}>
              <th style={{ width: 120 }}>{k}</th>
              <td>{v}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function typeLabel(rules: ChallengeRules | null): string {
  if (!rules) return '신청만'
  return rules.type === 'course' ? '코스 인증' : '거리 인증'
}

/** 목표 보상·코스 인증 코스를 고를 목록. 실패해도 폼은 쓴다(고르는 칸만 빈다). */
interface RuleOptions {
  courses: Course[]
  stamps: StampDefinition[]
  coupons: Coupon[]
}

function useRuleOptions(): RuleOptions {
  const [options, setOptions] = useState<RuleOptions>({ courses: [], stamps: [], coupons: [] })
  useEffect(() => {
    Promise.allSettled([listCourses(), listStamps(), listCoupons()]).then(([c, s, k]) =>
      setOptions({
        courses: c.status === 'fulfilled' ? c.value : [],
        stamps: s.status === 'fulfilled' ? s.value : [],
        coupons: k.status === 'fulfilled' ? k.value : [],
      }),
    )
  }, [])
  return options
}

interface ChallengeValues {
  title: string
  description: string
  applyStartsAt: string
  applyEndsAt: string
  startsAt: string
  endsAt: string
  isActive: boolean
  visibility: CourseVisibility
  /** 신청 폼 기본 항목 중 받을 것(키). */
  formFields: string[]
  /** 직접 만든 질문(자유 입력). */
  customFields: { key: string; label: string }[]
  /** 끄면 신청만 받는 챌린지(rules: null). */
  stamps: boolean
  type: 'distance' | 'course'
  minDistanceKm: string
  courseIds: string[]
  /** 빈칸이면 제한 없음. */
  perDay: string
  perPeriod: string
  /** 빈칸이면 회차 없이 기간 전체. */
  periodDays: string
  goals: GoalValues[]
}

interface GoalValues {
  label: string
  scope: 'period' | 'total'
  count: string
  rewardType: 'none' | 'stamp' | 'coupon'
  rewardId: string
}

const EMPTY_GOAL: GoalValues = { label: '', scope: 'period', count: '3', rewardType: 'none', rewardId: '' }

/** 신청 폼 기본 항목(서버 app/forms.FIELDS). 이 순서로 앱에 나온다. */
const FORM_FIELD_KEYS = ['name', 'phone', 'gender', 'age', 'region'] as const
/** 폼 설정이 비었을 때 서버가 받는 항목(app/forms.CHALLENGE_RUN_FIELDS, NESCL과 같다). */
const DEFAULT_FORM_FIELDS = ['name', 'phone', 'gender', 'age', 'region']

function valuesFrom(challenge: ChallengeRun | null): ChallengeValues {
  const rules = challenge?.rules
  const form = challenge?.form
  const num = (v: number | null | undefined) => (v == null ? '' : String(v))
  return {
    title: challenge?.title ?? '',
    description: challenge?.description ?? '',
    applyStartsAt: toLocalInput(challenge?.apply_starts_at ?? null),
    applyEndsAt: toLocalInput(challenge?.apply_ends_at ?? null),
    startsAt: toLocalInput(challenge?.starts_at ?? null),
    endsAt: toLocalInput(challenge?.ends_at ?? null),
    isActive: challenge?.is_active ?? true,
    visibility: challenge?.visibility ?? 'admin',
    formFields: form ? form.fields.filter((k) => !k.startsWith('custom_')) : DEFAULT_FORM_FIELDS,
    customFields: form?.custom ?? [],
    stamps: challenge ? rules != null : true,
    type: rules?.type ?? 'distance',
    minDistanceKm: rules?.min_distance_m != null ? String(rules.min_distance_m / 1000) : '5',
    courseIds: rules?.course_ids ?? [],
    perDay: rules ? num(rules.per_day) : '1',
    perPeriod: rules ? num(rules.per_week) : '3',
    periodDays: rules ? num(rules.period_days) : '7',
    goals: (rules?.goals ?? []).map((g) => ({
      label: g.label,
      scope: g.scope,
      count: String(g.count),
      rewardType: g.reward_type,
      rewardId: g.stamp_definition_id ?? g.coupon_id ?? '',
    })),
  }
}

/** 빈칸이면 null, 아니면 [min, max] 정수. 틀리면 문장. */
function optionalInt(text: string, label: string, min: number, max: number): number | null | string {
  if (!text.trim()) return null
  const n = Number(text)
  if (!Number.isInteger(n) || n < min || n > max) return `${label}는 ${min}~${max} 사이 정수로 넣어 주세요.`
  return n
}

function rulesFrom(values: ChallengeValues): ChallengeRules | null | string {
  if (!values.stamps) return null
  let minDistance: number | null = null
  if (values.type === 'distance') {
    const km = Number(values.minDistanceKm)
    if (!(km > 0 && km <= 100)) return '인증 거리는 0보다 크고 100km 이하로 넣어 주세요.'
    minDistance = Math.round(km * 1000)
  } else if (values.courseIds.length === 0) {
    return '코스 인증은 코스를 하나 이상 골라 주세요.'
  }
  const perDay = optionalInt(values.perDay, '하루 최대', 1, 10)
  if (typeof perDay === 'string') return perDay
  const perPeriod = optionalInt(values.perPeriod, '회차 최대', 1, 100)
  if (typeof perPeriod === 'string') return perPeriod
  const periodDays = optionalInt(values.periodDays, '회차 길이', 1, 31)
  if (typeof periodDays === 'string') return periodDays
  const goals: ChallengeGoal[] = []
  for (const [i, g] of values.goals.entries()) {
    const count = Number(g.count)
    if (!g.label.trim()) return `${i + 1}번째 목표 이름을 넣어 주세요.`
    if (!Number.isInteger(count) || count < 1 || count > 100) return `${i + 1}번째 목표 개수는 1~100이에요.`
    if (g.rewardType !== 'none' && !g.rewardId) return `${i + 1}번째 목표의 보상을 골라 주세요.`
    goals.push({
      label: g.label.trim(),
      scope: g.scope,
      count,
      reward_type: g.rewardType,
      stamp_definition_id: g.rewardType === 'stamp' ? g.rewardId : null,
      coupon_id: g.rewardType === 'coupon' ? g.rewardId : null,
    })
  }
  return {
    type: values.type,
    min_distance_m: minDistance,
    course_ids: values.type === 'course' ? values.courseIds : [],
    per_day: perDay,
    per_week: perPeriod,
    period_days: periodDays,
    goals,
    // 그림은 서버가 저장된 값을 그대로 둔다(업로드 API가 맡는다).
    stamp_image_url: null,
  }
}

function formFrom(values: ChallengeValues): ChallengeFormConfig | string {
  const custom = values.customFields.map((c) => ({ key: c.key, label: c.label.trim() }))
  if (custom.some((c) => !c.label)) return '직접 만든 질문의 이름을 넣어 주세요.'
  const fields = [...FORM_FIELD_KEYS.filter((k) => values.formFields.includes(k)), ...custom.map((c) => c.key)]
  if (fields.length === 0) return '신청 폼 항목을 하나 이상 골라 주세요.'
  return { fields, custom }
}

/**
 * 입력값을 검사해 페이로드로 만든다. 틀리면 사용자에게 보일 문장. 서버 ChallengeRunCreate와 같은 규칙.
 * 구매 링크(NESCL 전용)는 공용 폼에서 다루지 않고 저장된 값을 그대로 보낸다.
 */
function toPayload(values: ChallengeValues, purchaseUrl: string | null): ChallengeRunPayload | string {
  if (!values.title.trim()) return '제목을 입력해 주세요.'
  if (!values.applyStartsAt || !values.startsAt || !values.endsAt) {
    return '신청 시작과 진행 기간(시작·종료)을 모두 정해 주세요.'
  }
  const applyStart = new Date(values.applyStartsAt)
  const applyEnd = values.applyEndsAt ? new Date(values.applyEndsAt) : null
  const start = new Date(values.startsAt)
  const end = new Date(values.endsAt)
  if (start < applyStart) return '진행 시작이 신청 시작보다 빠를 수 없어요.'
  if (end <= start) return '진행 종료는 시작보다 늦어야 해요.'
  if (applyEnd && applyEnd <= applyStart) return '신청 마감은 신청 시작보다 늦어야 해요.'
  if (applyEnd && applyEnd > end) return '신청 마감이 진행 종료보다 늦을 수 없어요.'
  const form = formFrom(values)
  if (typeof form === 'string') return form
  const rules = rulesFrom(values)
  if (typeof rules === 'string') return rules
  return {
    title: values.title.trim(),
    description: values.description.trim() || null,
    purchase_url: purchaseUrl,
    apply_starts_at: applyStart.toISOString(),
    apply_ends_at: applyEnd ? applyEnd.toISOString() : null,
    starts_at: start.toISOString(),
    ends_at: end.toISOString(),
    is_active: values.isActive,
    visibility: values.visibility,
    form,
    rules,
  }
}

/** 폼 칸 하나: 위에 이름, 그 아래 설명, 그 아래 입력. */
function Field({
  label,
  hint,
  htmlFor,
  children,
}: {
  label: string
  hint?: string
  htmlFor?: string
  children: React.ReactNode
}) {
  return (
    <div className="cr-field">
      <label className="cr-label" htmlFor={htmlFor}>
        {label}
      </label>
      {hint && <div className="cr-hint">{hint}</div>}
      {children}
    </div>
  )
}

/** 폼 묶음: 제목·설명과 내용. 묶음 사이는 구분선으로 나눈다. */
function FormSection({
  title,
  desc,
  children,
}: {
  title: string
  desc?: string
  children: React.ReactNode
}) {
  return (
    <section className="cr-section">
      <div className="cr-section-head">
        <h4>{title}</h4>
        {desc && <p>{desc}</p>}
      </div>
      {children}
    </section>
  )
}

/** 기본 정보·기간·노출, 신청 폼, 스탬프 규칙 입력 칸. 신규 탭과 설정 섹션이 같이 쓴다. */
function ChallengeFields({
  values,
  options,
  onChange,
}: {
  values: ChallengeValues
  options: RuleOptions
  onChange: (patch: Partial<ChallengeValues>) => void
}) {
  const [courseQuery, setCourseQuery] = useState('')
  const setGoal = (i: number, patch: Partial<GoalValues>) =>
    onChange({ goals: values.goals.map((g, j) => (j === i ? { ...g, ...patch } : g)) })
  const shownCourses = options.courses.filter(
    (c) => values.courseIds.includes(c.id) || c.name.includes(courseQuery.trim()),
  )
  const nextCustomKey = () => {
    const used = values.customFields.map((c) => Number(c.key.replace('custom_', '')) || 0)
    return `custom_${Math.max(0, ...used) + 1}`
  }

  return (
    <div className="cr-form">
      <FormSection title="기본 정보">
        <Field label="제목" hint="앱 챌린지 화면 상단에 보여요" htmlFor="cr-title">
          <input id="cr-title" maxLength={200} value={values.title} onChange={(e) => onChange({ title: e.target.value })} />
        </Field>
        <Field label="소개" hint="앱 챌린지 화면 본문이에요. 선택" htmlFor="cr-description">
          <textarea
            id="cr-description"
            rows={4}
            value={values.description}
            onChange={(e) => onChange({ description: e.target.value })}
          />
        </Field>
        <div className="cr-grid cr-grid-2">
          <Field label="공개 범위" hint="운영자로 두면 role=admin 계정에만 보여요" htmlFor="cr-visibility">
            <select
              id="cr-visibility"
              value={values.visibility}
              onChange={(e) => onChange({ visibility: e.target.value as CourseVisibility })}
            >
              <option value="admin">운영자</option>
              <option value="public">전체 공개</option>
            </select>
          </Field>
          <Field label="노출" hint="끄면 기간과 관계없이 앱에서 숨겨요">
            <label className="cr-check">
              <input type="checkbox" checked={values.isActive} onChange={(e) => onChange({ isActive: e.target.checked })} />
              앱에 노출
            </label>
          </Field>
        </div>
      </FormSection>

      <FormSection title="기간" desc="신청 시작부터 진행 종료까지 앱에 보여요.">
        <div className="cr-grid cr-grid-2">
          <Field label="신청 시작" htmlFor="cr-apply-starts">
            <input
              id="cr-apply-starts"
              type="datetime-local"
              value={values.applyStartsAt}
              onChange={(e) => onChange({ applyStartsAt: e.target.value })}
            />
          </Field>
          <Field label="신청 마감" hint="비우면 진행 종료까지 받아요" htmlFor="cr-apply-ends">
            <input
              id="cr-apply-ends"
              type="datetime-local"
              value={values.applyEndsAt}
              onChange={(e) => onChange({ applyEndsAt: e.target.value })}
            />
          </Field>
          <Field label="진행 시작" hint="진행판·스탬프가 열려요. 운영자는 미리보기로 먼저 봐요" htmlFor="cr-starts">
            <input id="cr-starts" type="datetime-local" value={values.startsAt} onChange={(e) => onChange({ startsAt: e.target.value })} />
          </Field>
          <Field label="진행 종료" hint="이때 앱에서 내려가요" htmlFor="cr-ends">
            <input id="cr-ends" type="datetime-local" value={values.endsAt} onChange={(e) => onChange({ endsAt: e.target.value })} />
          </Field>
        </div>
      </FormSection>

      <FormSection title="신청 폼" desc="참가 신청 때 받을 항목이에요. 모두 필수이고, 동의 문구는 공용이라 여기서 바꾸지 않아요.">
        <Field label="기본 항목">
          <div className="cr-chips">
            {FORM_FIELD_KEYS.map((key) => (
              <label key={key} className={`cr-chip ${values.formFields.includes(key) ? 'on' : ''}`}>
                <input
                  type="checkbox"
                  checked={values.formFields.includes(key)}
                  onChange={(e) =>
                    onChange({
                      formFields: e.target.checked
                        ? [...values.formFields, key]
                        : values.formFields.filter((k) => k !== key),
                    })
                  }
                />
                {FIELD_LABEL[key]}
                {key === 'region' && <span className="cr-chip-sub">시·도/시·군</span>}
              </label>
            ))}
          </div>
        </Field>
        <Field label="직접 만든 질문" hint="자유롭게 답하는 칸이에요. 예) 티셔츠 사이즈">
          {values.customFields.map((c, i) => (
            <div className="cr-inline" key={c.key}>
              <input
                placeholder="질문 이름"
                maxLength={40}
                value={c.label}
                onChange={(e) =>
                  onChange({
                    customFields: values.customFields.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)),
                  })
                }
              />
              <button
                className="secondary small"
                onClick={() => onChange({ customFields: values.customFields.filter((_, j) => j !== i) })}
              >
                삭제
              </button>
            </div>
          ))}
          <button
            className="secondary small"
            onClick={() => onChange({ customFields: [...values.customFields, { key: nextCustomKey(), label: '' }] })}
          >
            + 질문 추가
          </button>
        </Field>
      </FormSection>

      <FormSection title="스탬프 규칙">
        <label className="cr-check cr-toggle">
          <input type="checkbox" checked={values.stamps} onChange={(e) => onChange({ stamps: e.target.checked })} />
          <strong>챌린지 전용 스탬프 지급</strong>
        </label>
        {values.stamps && (
          <>
            <Field label="인증 방식">
              <div className="cr-grid cr-grid-2">
                {(
                  [
                    ['distance', '거리 인증', "1회 n km 이상 달린 기록을 사용자가 '러닝 인증하기'로 올려요(앱 기록·가민·순토 링크)"],
                    ['course', '코스 인증', '지정 코스를 완주하면 자동으로 찍혀요. 코스마다 1개'],
                  ] as const
                ).map(([type, title, desc]) => (
                  <label key={type} className={`cr-option ${values.type === type ? 'on' : ''}`}>
                    <input type="radio" checked={values.type === type} onChange={() => onChange({ type })} />
                    <span>
                      <strong>{title}</strong>
                      <span className="cr-hint">{desc}</span>
                    </span>
                  </label>
                ))}
              </div>
            </Field>
            {values.type === 'distance' ? (
              <div className="cr-grid cr-grid-3">
                <Field label="인증 거리(km)" hint="한 번에 달린 거리. 이어달리기로 합친 기록은 합친 거리" htmlFor="cr-km">
                  <input
                    id="cr-km"
                    inputMode="decimal"
                    value={values.minDistanceKm}
                    onChange={(e) => onChange({ minDistanceKm: e.target.value })}
                  />
                </Field>
              </div>
            ) : (
              <Field label={`지정 코스 · ${values.courseIds.length}개`} htmlFor="cr-course-q">
                <input
                  id="cr-course-q"
                  placeholder="코스 이름으로 찾기"
                  value={courseQuery}
                  onChange={(e) => setCourseQuery(e.target.value)}
                />
                <div className="cr-course-list">
                  {shownCourses.map((c) => (
                    <label key={c.id} className="cr-check">
                      <input
                        type="checkbox"
                        checked={values.courseIds.includes(c.id)}
                        onChange={(e) =>
                          onChange({
                            courseIds: e.target.checked
                              ? [...values.courseIds, c.id]
                              : values.courseIds.filter((id) => id !== c.id),
                          })
                        }
                      />
                      {c.name} <span className="muted">{c.distance_km}km</span>
                    </label>
                  ))}
                </div>
              </Field>
            )}
            <div className="cr-grid cr-grid-3">
              <Field label="회차 길이(일)" hint="진행 시작부터 잘라요. 비우면 회차 없이 기간 전체" htmlFor="cr-period">
                <input
                  id="cr-period"
                  inputMode="numeric"
                  value={values.periodDays}
                  onChange={(e) => onChange({ periodDays: e.target.value })}
                />
              </Field>
              <Field label="하루 최대" hint="러닝 시작일(KST) 기준. 비우면 제한 없음" htmlFor="cr-per-day">
                <input id="cr-per-day" inputMode="numeric" value={values.perDay} onChange={(e) => onChange({ perDay: e.target.value })} />
              </Field>
              <Field label="회차 최대" hint="회차가 없으면 기간 전체. 비우면 제한 없음" htmlFor="cr-per-period">
                <input
                  id="cr-per-period"
                  inputMode="numeric"
                  value={values.perPeriod}
                  onChange={(e) => onChange({ perPeriod: e.target.value })}
                />
              </Field>
            </div>

            <Field
              label="달성 목표"
              hint="범위 안에서 스탬프 N개를 모으면 달성하고, 사람·회차당 한 번 보상해요. 보상 없음은 응모(CSV로 추첨)예요."
            >
              {values.goals.length > 0 && (
                <div className="cr-goals">
                  <div className="cr-goal cr-goal-head">
                    <span>이름</span>
                    <span>범위</span>
                    <span>개수</span>
                    <span>보상</span>
                    <span>보상 대상</span>
                    <span />
                  </div>
                  {values.goals.map((g, i) => (
                    <div className="cr-goal" key={i}>
                      <input
                        placeholder="예) 주간 응모"
                        maxLength={50}
                        value={g.label}
                        onChange={(e) => setGoal(i, { label: e.target.value })}
                      />
                      <select value={g.scope} onChange={(e) => setGoal(i, { scope: e.target.value as GoalValues['scope'] })}>
                        <option value="period">회차마다</option>
                        <option value="total">전체</option>
                      </select>
                      <input inputMode="numeric" value={g.count} onChange={(e) => setGoal(i, { count: e.target.value })} />
                      <select
                        value={g.rewardType}
                        onChange={(e) => setGoal(i, { rewardType: e.target.value as GoalValues['rewardType'], rewardId: '' })}
                      >
                        <option value="none">없음(응모)</option>
                        <option value="stamp">특별 스탬프</option>
                        <option value="coupon">쿠폰</option>
                      </select>
                      {g.rewardType === 'none' ? (
                        <span className="muted">—</span>
                      ) : (
                        <select value={g.rewardId} onChange={(e) => setGoal(i, { rewardId: e.target.value })}>
                          <option value="">{g.rewardType === 'stamp' ? '스탬프 고르기' : '쿠폰 고르기'}</option>
                          {(g.rewardType === 'stamp' ? options.stamps : options.coupons).map((o) => (
                            <option key={o.id} value={o.id}>
                              {o.name}
                            </option>
                          ))}
                        </select>
                      )}
                      <button
                        className="secondary small"
                        onClick={() => onChange({ goals: values.goals.filter((_, j) => j !== i) })}
                      >
                        삭제
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <button className="secondary small" onClick={() => onChange({ goals: [...values.goals, { ...EMPTY_GOAL }] })}>
                + 목표 추가
              </button>
              <p className="cr-note">
                목표 순서가 달성 기록의 기준이라 진행 중에는 목표를 지우거나 순서를 바꾸지 마세요. 특별 스탬프·쿠폰은
                스탬프·쿠폰 메뉴에 있는 것만 고를 수 있어요.
              </p>
            </Field>
          </>
        )}
      </FormSection>
    </div>
  )
}

function SettingsSection({
  challenge,
  options,
  onSaved,
}: {
  challenge: ChallengeRun
  options: RuleOptions
  onSaved: () => void
}) {
  const [values, setValues] = useState(() => valuesFrom(challenge))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  const dirty = snapshot(values) !== snapshot(valuesFrom(challenge))

  const save = async () => {
    setError(null)
    setMessage(null)
    const payload = toPayload(values, challenge.purchase_url)
    if (typeof payload === 'string') return setError(payload)
    setSaving(true)
    try {
      await updateChallengeRun(challenge.id, payload)
      setMessage('저장했어요.')
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '저장에 실패했어요.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="card cr-card">
      <h3 className="cr-card-title">챌린지 설정</h3>
      <ChallengeFields
        values={values}
        options={options}
        onChange={(patch) => {
          setValues((prev) => ({ ...prev, ...patch }))
          setMessage(null)
        }}
      />
      <div className="cr-footer">
        {error && <div className="error">{error}</div>}
        {message && <div className="notice">{message}</div>}
        <button onClick={save} disabled={!dirty || saving}>
          {saving ? '저장 중…' : '저장'}
        </button>
      </div>
    </div>
  )
}

/** '신규 챌린지런 추가' 탭. 규칙까지 정해 등록하고, 고른 그림이 있으면 이어서 올린다. */
function CreateTab({ options, onCreated }: { options: RuleOptions; onCreated: (challenge: ChallengeRun) => void }) {
  const [values, setValues] = useState(() => valuesFrom(null))
  const [boardFile, setBoardFile] = useState<File | null>(null)
  const [stampFile, setStampFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const save = async () => {
    setError(null)
    const payload = toPayload(values, null)
    if (typeof payload === 'string') return setError(payload)
    setSaving(true)
    try {
      let created = await createChallengeRun(payload)
      if (payload.rules) {
        if (boardFile) created = await uploadChallengeImage(created.id, 'board', boardFile)
        if (stampFile) created = await uploadChallengeImage(created.id, 'stamp', stampFile)
      }
      onCreated(created)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '등록에 실패했어요.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="card cr-card">
      <ChallengeFields
        values={values}
        options={options}
        onChange={(patch) => setValues((prev) => ({ ...prev, ...patch }))}
      />
      {values.stamps && (
        <div className="cr-form">
          <FormSection title="스탬프 이미지 설정" desc="등록한 뒤 '진행 중 챌린지' 탭에서 바꾸거나 칸 자리를 맞출 수 있어요.">
            <div className="cr-grid cr-grid-2">
              <Field label="보드 이미지" hint="회차 줄과 빈 칸이 그려진 배경. 비우면 앱이 진행판을 직접 그려요">
                <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => setBoardFile(e.target.files?.[0] ?? null)} />
              </Field>
              <Field label="스탬프 이미지" hint="배경이 투명한 정사각형 png가 좋아요">
                <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => setStampFile(e.target.files?.[0] ?? null)} />
              </Field>
            </div>
          </FormSection>
        </div>
      )}
      <div className="cr-footer">
        {error && <div className="error">{error}</div>}
        <button onClick={save} disabled={saving}>
          {saving ? '등록 중…' : '등록'}
        </button>
      </div>
    </div>
  )
}

const IMAGE_KINDS = [
  {
    kind: 'board' as const,
    key: 'board_image_url' as const,
    title: '보드 이미지',
    hint: '회차 줄과 빈 칸이 그려진 배경. 앱이 그 위 칸 자리에 스탬프 이미지를 찍어요. 비우면 앱이 진행판을 직접 그려요',
  },
  {
    kind: 'stamp' as const,
    key: 'stamp_image_url' as const,
    title: '스탬프 이미지',
    hint: '스탬프를 받으면 칸에 찍히는 그림. 배경이 투명한 정사각형 png가 좋아요',
  },
]

/**
 * 진행판 그림 두 장(배경·도장). 올리면 바로 저장되고 앱에 반영돼요.
 * 칸 자리는 NESCL 진행판 그림 기준 기본값이라, 칸 배치가 다른 그림이면 서버 rules.board_layout을 맞춰야 해요.
 */
function BoardImageSection({ challenge, onSaved }: { challenge: ChallengeRun; onSaved: () => void }) {
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const upload = async (kind: 'board' | 'stamp', file: File | undefined) => {
    if (!file) return
    setError(null)
    setBusy(kind)
    try {
      await uploadChallengeImage(challenge.id, kind, file)
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '그림을 올리지 못했어요.')
    } finally {
      setBusy(null)
    }
  }

  const remove = async (kind: 'board' | 'stamp') => {
    if (!window.confirm('이미지를 지울까요? 앱 진행판에서도 바로 빠져요.')) return
    setError(null)
    setBusy(kind)
    try {
      await deleteChallengeImage(challenge.id, kind)
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '그림을 지우지 못했어요.')
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="card cr-card">
      <h3 className="cr-card-title">스탬프 이미지 설정</h3>
      {error && <div className="error">{error}</div>}
      <div className="cr-grid cr-grid-2">
        {IMAGE_KINDS.map(({ kind, key, title, hint }) => {
          const url = challenge.rules?.[key] ?? null
          return (
            <Field key={kind} label={title} hint={hint}>
              <div className="cr-image">
                <div className={`cr-image-preview ${kind}`}>
                  {url ? <img src={url} alt={title} /> : <span className="muted">없음</span>}
                </div>
                <div className="cr-image-actions">
                  <label className={`cr-file-button ${busy != null ? 'disabled' : ''}`}>
                    {url ? '바꾸기' : '올리기'}
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      disabled={busy != null}
                      onChange={(e) => {
                        void upload(kind, e.target.files?.[0])
                        e.target.value = ''
                      }}
                    />
                  </label>
                  {url && (
                    <button className="secondary small" disabled={busy != null} onClick={() => remove(kind)}>
                      지우기
                    </button>
                  )}
                  {busy === kind && <span className="muted">처리 중…</span>}
                </div>
              </div>
            </Field>
          )
        })}
      </div>
      {challenge.rules?.board_image_url && (
        <LayoutEditor key={`${challenge.id}-${challenge.updated_at}`} challenge={challenge} onSaved={onSaved} />
      )}
    </div>
  )
}

/** 서버 ChallengeBoardLayout 기본값(NESCL 진행판 그림 1349x1354를 잰 값). */
const DEFAULT_LAYOUT: ChallengeBoardLayout = {
  aspect: 1349 / 1354,
  columns: [0.447, 0.6316, 0.8169],
  rows: [0.1514, 0.3778, 0.6082, 0.8372],
  stamp_size: 0.135,
}

/** 앱이 그릴 회차 수·회차당 칸 수(서버 challenge_stamps.schedule·_slots_per_period와 같은 계산). */
function expectedGrid(challenge: ChallengeRun): { rows: number; columns: number } {
  const rules = challenge.rules
  if (!rules) return { rows: 0, columns: 0 }
  const total = new Date(challenge.ends_at).getTime() - new Date(challenge.starts_at).getTime()
  const rows = rules.period_days ? Math.max(1, Math.ceil(total / (rules.period_days * 86_400_000))) : 1
  const periodGoals = rules.goals.filter((g) => g.scope === 'period').map((g) => g.count)
  const columns = rules.per_week ?? (periodGoals.length ? Math.max(...periodGoals) : 3)
  return { rows, columns }
}

const round4 = (n: number) => Math.round(Math.min(1, Math.max(0, n)) * 10000) / 10000
const listText = (values: number[]) => values.join(', ')
function parseList(text: string): number[] | null {
  const parts = text.split(',').map((t) => t.trim()).filter(Boolean)
  const values = parts.map(Number)
  return values.length && values.every((v) => v >= 0 && v <= 1) ? values : null
}

/**
 * 진행판 그림 위 칸 자리 맞추기. 그림을 깔고 모든 칸에 도장을 겹쳐 보여준다 — 앱과 같은 계산이라
 * 여기서 맞으면 앱에서도 맞는다. 도장을 끌면 그 칸의 열(가로)과 줄(세로)이 함께 움직인다.
 */
function LayoutEditor({ challenge, onSaved }: { challenge: ChallengeRun; onSaved: () => void }) {
  const stored = challenge.rules?.board_layout ?? null
  const start = stored ?? DEFAULT_LAYOUT
  const [columns, setColumns] = useState(start.columns)
  const [rows, setRows] = useState(start.rows)
  const [size, setSize] = useState(start.stamp_size)
  const [aspect, setAspect] = useState(start.aspect)
  const [columnsText, setColumnsText] = useState(listText(start.columns))
  const [rowsText, setRowsText] = useState(listText(start.rows))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const boxRef = useRef<HTMLDivElement>(null)
  const dragRef = useRef<{ row: number; column: number } | null>(null)

  const boardUrl = challenge.rules?.board_image_url ?? ''
  const stampUrl = challenge.rules?.stamp_image_url ?? null
  const expected = expectedGrid(challenge)

  const updateColumns = (next: number[]) => {
    setColumns(next)
    setColumnsText(listText(next))
    setMessage(null)
  }
  const updateRows = (next: number[]) => {
    setRows(next)
    setRowsText(listText(next))
    setMessage(null)
  }

  const onPointerMove = (e: React.PointerEvent) => {
    const drag = dragRef.current
    const box = boxRef.current
    if (!drag || !box) return
    const rect = box.getBoundingClientRect()
    updateColumns(columns.map((v, i) => (i === drag.column ? round4((e.clientX - rect.left) / rect.width) : v)))
    updateRows(rows.map((v, i) => (i === drag.row ? round4((e.clientY - rect.top) / rect.height) : v)))
  }

  const save = async (layout: ChallengeBoardLayout | null) => {
    setError(null)
    setMessage(null)
    setSaving(true)
    try {
      await setChallengeBoardLayout(challenge.id, layout)
      setMessage(layout ? '칸 자리를 저장했어요.' : '기본값으로 돌렸어요.')
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '저장하지 못했어요.')
    } finally {
      setSaving(false)
    }
  }

  const mismatch = rows.length !== expected.rows || columns.length !== expected.columns

  return (
    <div className="cr-subsection">
      <h4 className="cr-subtitle">칸 자리 맞추기</h4>
      <p className="cr-hint">
        모든 칸에 스탬프 이미지를 찍은 모습이에요. 스탬프를 끌면 그 열·줄이 함께 움직여요. 앱도 같은 계산으로 찍어요.
        {stored == null && ' 지금은 기본값(NESCL 보드 이미지 기준)이에요.'}
      </p>
      {error && <div className="error">{error}</div>}
      {message && <div className="notice">{message}</div>}
      {mismatch && (
        <div className="error">
          앱은 {expected.rows}줄 × {expected.columns}칸으로 찍어요. 지금 칸 자리는 {rows.length}줄 × {columns.length}칸이라
          넘치는 스탬프가 안 보이거나 빈 자리가 생겨요. 좌표 개수를 맞춰 주세요.
        </div>
      )}
      <div style={{ display: 'flex', gap: 24, flexWrap: 'wrap', alignItems: 'flex-start' }}>
        <div
          ref={boxRef}
          onPointerMove={onPointerMove}
          onPointerUp={() => (dragRef.current = null)}
          onPointerLeave={() => (dragRef.current = null)}
          style={{
            position: 'relative',
            width: 360,
            aspectRatio: String(aspect),
            background: '#111',
            borderRadius: 12,
            overflow: 'hidden',
            touchAction: 'none',
            userSelect: 'none',
          }}
        >
          <img
            src={boardUrl}
            alt="진행판"
            draggable={false}
            onLoad={(e) => setAspect(e.currentTarget.naturalWidth / e.currentTarget.naturalHeight)}
            style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }}
          />
          {rows.map((y, r) =>
            columns.map((x, c) => (
              <div
                key={`${r}-${c}`}
                title={`${r + 1}회차 ${c + 1}번째 칸`}
                onPointerDown={(e) => {
                  e.preventDefault()
                  dragRef.current = { row: r, column: c }
                }}
                style={{
                  position: 'absolute',
                  left: `${x * 100}%`,
                  top: `${y * 100}%`,
                  width: `${size * 100}%`,
                  aspectRatio: '1',
                  transform: 'translate(-50%, -50%)',
                  cursor: 'grab',
                  borderRadius: '50%',
                  outline: '1px dashed rgba(255,255,255,0.6)',
                  background: stampUrl ? undefined : 'rgba(160,201,116,0.85)',
                }}
              >
                {stampUrl && (
                  <img src={stampUrl} alt="" draggable={false} style={{ width: '100%', height: '100%', display: 'block' }} />
                )}
              </div>
            )),
          )}
        </div>
        <div style={{ flex: 1, minWidth: 240 }}>
          <div className="field">
            <label htmlFor="cl-columns">
              칸 가로 위치 <span className="hint">왼쪽부터, 그림 가로 대비 0~1</span>
            </label>
            <input
              id="cl-columns"
              value={columnsText}
              onChange={(e) => {
                setColumnsText(e.target.value)
                const parsed = parseList(e.target.value)
                if (parsed) setColumns(parsed)
              }}
            />
          </div>
          <div className="field">
            <label htmlFor="cl-rows">
              회차 줄 세로 위치 <span className="hint">위부터, 그림 세로 대비 0~1</span>
            </label>
            <input
              id="cl-rows"
              value={rowsText}
              onChange={(e) => {
                setRowsText(e.target.value)
                const parsed = parseList(e.target.value)
                if (parsed) setRows(parsed)
              }}
            />
          </div>
          <div className="field">
            <label htmlFor="cl-size">
              스탬프 크기 <span className="hint">지름, 그림 가로 대비 {Math.round(size * 1000) / 10}%</span>
            </label>
            <input
              id="cl-size"
              type="range"
              min={0.03}
              max={0.4}
              step={0.001}
              value={size}
              onChange={(e) => {
                setSize(Number(e.target.value))
                setMessage(null)
              }}
            />
          </div>
          <div className="submit-row" style={{ justifyContent: 'flex-start', gap: 8 }}>
            <button
              onClick={() =>
                save({ aspect, columns, rows, stamp_size: Math.round(size * 10000) / 10000 })
              }
              disabled={saving || !parseList(columnsText) || !parseList(rowsText)}
            >
              {saving ? '저장 중…' : '칸 자리 저장'}
            </button>
            <button className="secondary" onClick={() => save(null)} disabled={saving || stored == null}>
              기본값으로
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

/**
 * 참가자(= 신청자) 목록. 신청 폼 답변과 진행 현황(스탬프 수·인증 거리·순위·달성 목표)을 한 줄에 합친다.
 * 순위는 스탬프 수, 같으면 인증 거리 합 순이고 앱에는 안 보여요. 운영자 미리보기 스탬프는 빠져요.
 * 개인정보라 신청일로부터 1년이 지나면 폐기해야 해요(폐기 예정 열 참고).
 */
function ParticipantsSection({ challenge }: { challenge: ChallengeRun }) {
  const [applications, setApplications] = useState<{
    form: ApplicationForm
    applications: ChallengeRunApplication[]
  } | null>(null)
  const [progress, setProgress] = useState<ChallengeParticipant[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const hasStamps = challenge.rules != null

  useEffect(() => {
    listChallengeRunApplications(challenge.id)
      .then(setApplications)
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : '참가자를 불러오지 못했어요.'))
    if (hasStamps) {
      listChallengeParticipants(challenge.id)
        .then(setProgress)
        .catch((err: unknown) => setError(err instanceof ApiError ? err.message : '진행 현황을 불러오지 못했어요.'))
    }
  }, [challenge.id, hasStamps])

  const loaded = applications != null && (!hasStamps || progress != null)
  const fields = applications?.form.fields ?? []
  const consents = applications?.form.consents ?? []
  const labelOf = (key: string) => applications?.form.labels?.[key] ?? FIELD_LABEL[key] ?? key
  const byUser = new Map((progress ?? []).map((p) => [p.user_id, p]))
  // 진행 현황이 있으면 순위순, 없으면 신청순.
  const rows = (applications?.applications ?? [])
    .map((a) => ({ application: a, progress: byUser.get(a.user_id) ?? null }))
    .sort((x, y) => (hasStamps ? (x.progress?.rank ?? 1e9) - (y.progress?.rank ?? 1e9) : 0))
  const periodCount = progress?.[0]?.period_counts.length ?? 0
  const showPeriods = periodCount > 1

  const download = () => {
    const header = [
      ...(hasStamps ? ['순위'] : []),
      '닉네임',
      '이메일',
      '사용자 id',
      ...(hasStamps
        ? [
            '스탬프 수',
            '인증 거리(km)',
            ...(showPeriods ? Array.from({ length: periodCount }, (_, i) => `${i + 1}회차`) : []),
            '달성 목표',
            '마지막 스탬프',
          ]
        : []),
      '신청일',
      ...fields.map((key) => labelOf(key)),
      ...consents.map((c) => `${c.title} (버전)`),
      '폐기 예정',
    ]
    const body = rows.map(({ application: a, progress: p }) => [
      ...(hasStamps ? [p?.rank] : []),
      a.nickname,
      a.email,
      a.user_id,
      ...(hasStamps
        ? [
            p?.stamp_count ?? 0,
            ((p?.distance_meters ?? 0) / 1000).toFixed(2),
            ...(showPeriods ? (p?.period_counts ?? []) : []),
            (p?.goals ?? []).join(' / '),
            formatDateTime(p?.last_stamp_at ?? null),
          ]
        : []),
      formatDateTime(a.created_at),
      ...fields.map((key) => answerText(key, a.answers[key])),
      ...consents.map((c) => a.agreements[c.key]?.version),
      formatDateTime(a.expires_at),
    ])
    downloadCsv(`챌린지런_참가자_${challenge.title}.csv`, header, body)
  }

  return (
    <div className="card cr-card">
      <h3 className="cr-card-title">
        참가자
        {applications && <span className="muted"> · {applications.applications.length}명</span>}
      </h3>
      <p className="muted">
        참가 신청한 사람이에요.
        {hasStamps && ' 순위는 스탬프 수, 같으면 인증 거리 합 순이고 운영자 미리보기 스탬프는 빠져요.'} 개인정보라
        신청일로부터 1년이 지나면 폐기해야 해요(폐기 예정 열 참고).
      </p>
      {error && <div className="error">{error}</div>}
      {!loaded && !error && <p className="muted">불러오는 중…</p>}
      {loaded && rows.length === 0 && <p className="muted">아직 참가자가 없어요.</p>}
      {loaded && rows.length > 0 && (
        <>
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  {hasStamps && <th>순위</th>}
                  <th>닉네임</th>
                  <th>이메일</th>
                  {hasStamps && (
                    <>
                      <th>스탬프</th>
                      <th>인증 거리</th>
                      {showPeriods && <th>회차별</th>}
                      <th>달성 목표</th>
                      <th>마지막 스탬프</th>
                    </>
                  )}
                  <th>신청일</th>
                  {fields.map((key) => (
                    <th key={key}>{labelOf(key)}</th>
                  ))}
                  <th>폐기 예정</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(({ application: a, progress: p }) => (
                  <tr key={a.id}>
                    {hasStamps && <td>{p?.rank ?? '—'}</td>}
                    <td>{a.nickname ?? <span className="muted">(탈퇴/미설정)</span>}</td>
                    <td className="muted">{a.email ?? '—'}</td>
                    {hasStamps && (
                      <>
                        <td>{p?.stamp_count ?? 0}개</td>
                        <td>{((p?.distance_meters ?? 0) / 1000).toFixed(2)}km</td>
                        {showPeriods && <td className="muted">{(p?.period_counts ?? []).join(' · ')}</td>}
                        <td>{p?.goals.join(', ') || <span className="muted">—</span>}</td>
                        <td className="muted">{formatDateTime(p?.last_stamp_at ?? null)}</td>
                      </>
                    )}
                    <td className="muted">{formatDateTime(a.created_at)}</td>
                    {fields.map((key) => (
                      <td key={key}>{answerText(key, a.answers[key])}</td>
                    ))}
                    <td className="muted">{formatDateTime(a.expires_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="submit-row">
            <button className="secondary" onClick={download}>
              CSV 내려받기
            </button>
          </div>
        </>
      )}
    </div>
  )
}

const SOURCE_LABEL: Record<string, string> = { app: '앱 기록', garmin: '가민', suunto: '순토', course: '코스 완주' }

/** 챌린지 스탬프 전부. 잘못 인증된 것·오픈 전 테스트 스탬프는 지울 수 있어요(이미 준 목표 보상은 그대로). */
function StampSection({ challenge }: { challenge: ChallengeRun }) {
  const [stamps, setStamps] = useState<ChallengeStampRow[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    listChallengeStamps(challenge.id)
      .then((loaded) => {
        setStamps(loaded)
        setError(null)
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : '스탬프를 불러오지 못했어요.'))
  }, [challenge.id])

  useEffect(() => {
    load()
  }, [load])

  const remove = async (stamp: ChallengeStampRow) => {
    if (!window.confirm(`${stamp.nickname ?? stamp.user_id}의 ${stamp.run_date} 스탬프를 지울까요?`)) return
    try {
      await deleteChallengeStamp(challenge.id, stamp.id)
      load()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '지우지 못했어요.')
    }
  }

  return (
    <div className="card cr-card">
      <h3 className="cr-card-title">
        챌린지 스탬프
        {stamps && <span className="muted"> · {stamps.length}개</span>}
      </h3>
      {error && <div className="error">{error}</div>}
      {stamps == null && !error && <p className="muted">불러오는 중…</p>}
      {stamps && stamps.length === 0 && <p className="muted">아직 받은 사람이 없어요.</p>}
      {stamps && stamps.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>회차</th>
              <th>러닝 날짜</th>
              <th>닉네임</th>
              <th>근거</th>
              <th>거리</th>
              <th>받은 시각</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {stamps.map((s) => (
              <tr key={s.id}>
                <td>{s.week == null ? <span className="muted">미리보기</span> : `${s.week}회차`}</td>
                <td>{s.run_date}</td>
                <td>{s.nickname ?? <span className="muted">(탈퇴/미설정)</span>}</td>
                <td>
                  {s.url ? (
                    <a href={s.url} target="_blank" rel="noreferrer">
                      {SOURCE_LABEL[s.source] ?? s.source}
                    </a>
                  ) : (
                    (SOURCE_LABEL[s.source] ?? s.source)
                  )}
                  {s.course_name && <span className="muted"> · {s.course_name}</span>}
                </td>
                <td>{(s.distance_meters / 1000).toFixed(2)}km</td>
                <td className="muted">{formatDateTime(s.created_at)}</td>
                <td>
                  <button className="secondary" onClick={() => remove(s)}>
                    삭제
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
