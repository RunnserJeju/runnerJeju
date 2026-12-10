import { useCallback, useEffect, useState } from 'react'

import {
  ApiError,
  createChallengeRun,
  listChallengeRunApplications,
  listChallengeRuns,
  updateChallengeRun,
  type ApplicationForm,
  type ChallengeRun,
  type ChallengeRunApplication,
  type ChallengeRunPayload,
  type CourseVisibility,
} from '../api'
import Modal from '../components/Modal'
import SaveFooter from '../components/SaveFooter'
import { downloadCsv } from '../utils/csv'
import { runSteps, snapshot, type SaveStep } from '../utils/saveSteps'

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
 * 챌린지런 관리. 신청 시작부터 종료까지 앱에 보이고 신청을 받는다. 커뮤니티 상단에 띄우려면
 * '커뮤니티(이벤트)' 메뉴의 커뮤니티 배너에서 이 챌린지로 연결한 배너를 따로 만든다. 표에서 고른 챌린지의 신청자가 아래에 나온다.
 */
export default function ChallengeRunListPage({ onUnauthorized }: Props) {
  const [challenges, setChallenges] = useState<ChallengeRun[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const [selectedId, setSelectedId] = useState<string | null>(null)

  const reload = useCallback(() => {
    listChallengeRuns()
      .then((loaded) => {
        setChallenges(loaded)
        setError(null)
        setSelectedId((prev) => prev ?? loaded[0]?.id ?? null)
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
  const selected = challenges?.find((c) => c.id === selectedId) ?? null

  return (
    <>
      <div className="page-head">
        <h2>챌린지런</h2>
        <button onClick={() => setCreating(true)}>+ 챌린지 추가</button>
      </div>
      {error && <div className="error">{error}</div>}
      {challenges == null && !error && <p className="muted">불러오는 중…</p>}
      {challenges && challenges.length === 0 && <p className="muted">등록된 챌린지가 없어요.</p>}
      {challenges && challenges.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>제목</th>
              <th>상태</th>
              <th>신청 기간</th>
              <th>진행 기간</th>
              <th>신청자</th>
            </tr>
          </thead>
          <tbody>
            {challenges.map((challenge) => {
              const status = statusOf(challenge, now)
              return (
                <tr
                  key={challenge.id}
                  className={challenge.id === selectedId ? 'selected' : undefined}
                  onClick={() => setSelectedId(challenge.id)}
                >
                  <td>
                    <strong>{challenge.title}</strong>
                    {challenge.visibility === 'admin' && <div className="muted">운영자만</div>}
                  </td>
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

      {selected && (
        <SettingsSection
          key={`settings-${selected.id}-${selected.updated_at}`}
          challenge={selected}
          onSaved={reload}
        />
      )}
      {selected && (
        <SecretLinkSection
          key={`link-${selected.id}-${selected.updated_at}`}
          challenge={selected}
          onSaved={reload}
        />
      )}
      {selected && <ApplicationSection key={selected.id} challenge={selected} />}

      {creating && (
        <CreateModal
          onClose={() => setCreating(false)}
          onCreated={(created) => {
            setCreating(false)
            setSelectedId(created.id)
            reload()
          }}
        />
      )}
    </>
  )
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
}

function valuesFrom(challenge: ChallengeRun | null): ChallengeValues {
  return {
    title: challenge?.title ?? '',
    description: challenge?.description ?? '',
    applyStartsAt: toLocalInput(challenge?.apply_starts_at ?? null),
    applyEndsAt: toLocalInput(challenge?.apply_ends_at ?? null),
    startsAt: toLocalInput(challenge?.starts_at ?? null),
    endsAt: toLocalInput(challenge?.ends_at ?? null),
    isActive: challenge?.is_active ?? true,
    visibility: challenge?.visibility ?? 'admin',
  }
}

/**
 * 입력값을 검사해 페이로드로 만든다. 틀리면 사용자에게 보일 문장. 서버 ChallengeRunCreate와 같은 규칙.
 * 구매 링크는 이 폼에서 다루지 않는다 — 시크릿 링크 섹션이 맡고, 여기서는 지금 값을 그대로 보낸다.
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
  }
}

/** 제목·소개·신청 기간·진행 기간·노출 입력 칸. 등록 모달과 설정 섹션이 같이 쓴다. */
function ChallengeFields({
  values,
  onChange,
}: {
  values: ChallengeValues
  onChange: (patch: Partial<ChallengeValues>) => void
}) {
  return (
    <>
      <div className="field">
        <label htmlFor="cr-title">
          제목 <span className="hint">앱 챌린지 화면 상단에 보여요</span>
        </label>
        <input
          id="cr-title"
          maxLength={200}
          value={values.title}
          onChange={(e) => onChange({ title: e.target.value })}
        />
      </div>
      <div className="field">
        <label htmlFor="cr-description">
          소개 <span className="hint">앱 챌린지 화면 본문. 선택</span>
        </label>
        <textarea
          id="cr-description"
          rows={6}
          value={values.description}
          onChange={(e) => onChange({ description: e.target.value })}
        />
      </div>
      <div className="row">
        <div className="field">
          <label htmlFor="cr-apply-starts">
            신청 시작 <span className="hint">이때부터 앱에 보여요</span>
          </label>
          <input
            id="cr-apply-starts"
            type="datetime-local"
            value={values.applyStartsAt}
            onChange={(e) => onChange({ applyStartsAt: e.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="cr-apply-ends">
            신청 마감 <span className="hint">비우면 진행 종료까지 받아요</span>
          </label>
          <input
            id="cr-apply-ends"
            type="datetime-local"
            value={values.applyEndsAt}
            onChange={(e) => onChange({ applyEndsAt: e.target.value })}
          />
        </div>
      </div>
      <div className="row">
        <div className="field">
          <label htmlFor="cr-starts">
            진행 시작 <span className="hint">앱에 'O월 O일 오픈 예정'으로 보여요</span>
          </label>
          <input
            id="cr-starts"
            type="datetime-local"
            value={values.startsAt}
            onChange={(e) => onChange({ startsAt: e.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="cr-ends">
            진행 종료 <span className="hint">앱에서 내려가요</span>
          </label>
          <input
            id="cr-ends"
            type="datetime-local"
            value={values.endsAt}
            onChange={(e) => onChange({ endsAt: e.target.value })}
          />
        </div>
      </div>
      <div className="row">
        <div className="field">
          <label>
            <input
              type="checkbox"
              checked={values.isActive}
              onChange={(e) => onChange({ isActive: e.target.checked })}
            />{' '}
            앱에 노출
          </label>
        </div>
        <div className="field">
          <label htmlFor="cr-visibility">
            공개 범위 <span className="hint">운영자: role=admin 계정에만 보여요</span>
          </label>
          <select
            id="cr-visibility"
            value={values.visibility}
            onChange={(e) => onChange({ visibility: e.target.value as CourseVisibility })}
          >
            <option value="admin">운영자</option>
            <option value="public">전체 공개</option>
          </select>
        </div>
      </div>
    </>
  )
}

/** 고른 챌린지의 설정. 페이지에 바로 두고 저장한다. */
function SettingsSection({ challenge, onSaved }: { challenge: ChallengeRun; onSaved: () => void }) {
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
    <div className="card" style={{ marginTop: 16 }}>
      <h3 style={{ marginTop: 0 }}>챌린지 설정 — {challenge.title}</h3>
      {error && <div className="error">{error}</div>}
      {message && <div className="notice">{message}</div>}
      <ChallengeFields
        values={values}
        onChange={(patch) => {
          setValues((prev) => ({ ...prev, ...patch }))
          setMessage(null)
        }}
      />
      <div className="submit-row">
        <button onClick={save} disabled={!dirty || saving}>
          {saving ? '저장 중…' : '저장'}
        </button>
      </div>
    </div>
  )
}

function CreateModal({
  onClose,
  onCreated,
}: {
  onClose: () => void
  onCreated: (challenge: ChallengeRun) => void
}) {
  const [values, setValues] = useState(() => valuesFrom(null))
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const save = async () => {
    setError(null)
    const payload = toPayload(values, null)
    if (typeof payload === 'string') return setError(payload)
    let created: ChallengeRun | null = null
    const steps: SaveStep[] = [
      {
        label: '등록',
        run: async () => {
          created = await createChallengeRun(payload)
        },
      },
    ]
    setSaving(true)
    const failure = await runSteps(steps)
    setSaving(false)
    if (failure) return setError(failure)
    if (created) onCreated(created)
  }

  return (
    <Modal
      title="새 챌린지"
      onClose={onClose}
      closable={!saving}
      footer={
        <SaveFooter dirty={[]} saving={saving} error={error} onSave={save} label="등록" alwaysEnabled />
      }
    >
      <div className="card">
        <ChallengeFields values={values} onChange={(patch) => setValues((prev) => ({ ...prev, ...patch }))} />
      </div>
      <p className="muted">시크릿 링크는 등록한 뒤 아래 '시크릿 링크' 칸에서 넣어 주세요.</p>
    </Modal>
  )
}

/** 챌린지 저장 값 그대로에 구매 링크만 바꾼 페이로드. 수정 API가 전체 교체라 나머지도 같이 보낸다. */
function payloadWithLink(challenge: ChallengeRun, purchaseUrl: string | null): ChallengeRunPayload {
  return {
    title: challenge.title,
    description: challenge.description,
    purchase_url: purchaseUrl,
    apply_starts_at: challenge.apply_starts_at,
    apply_ends_at: challenge.apply_ends_at,
    starts_at: challenge.starts_at,
    ends_at: challenge.ends_at,
    is_active: challenge.is_active,
    visibility: challenge.visibility,
  }
}

/**
 * 시크릿 링크(신청을 마친 사람에게만 앱에서 보이는 구매 링크)를 바로 넣고 바꾸는 칸.
 * 설정 섹션은 이 값을 건드리지 않는다(지금 값을 그대로 보낸다).
 */
function SecretLinkSection({ challenge, onSaved }: { challenge: ChallengeRun; onSaved: () => void }) {
  const [value, setValue] = useState(challenge.purchase_url ?? '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  const trimmed = value.trim()
  const dirty = trimmed !== (challenge.purchase_url ?? '')

  const save = async () => {
    setError(null)
    setMessage(null)
    if (trimmed && !/^https?:\/\//.test(trimmed)) {
      setError('링크는 https://로 시작해야 해요.')
      return
    }
    setSaving(true)
    try {
      await updateChallengeRun(challenge.id, payloadWithLink(challenge, trimmed || null))
      setMessage(trimmed ? '저장했어요. 신청자 앱에 바로 보여요.' : '링크를 비웠어요.')
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : '저장에 실패했어요.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="card" style={{ marginTop: 16 }}>
      <h3 style={{ marginTop: 0 }}>시크릿 링크 — {challenge.title}</h3>
      <p className="muted">
        참가 신청을 마친 사람에게만 앱에서 '네스클 시크릿 구매 링크' 버튼으로 보여요. 비우면 버튼이 사라져요.
      </p>
      {error && <div className="error">{error}</div>}
      {message && <div className="notice">{message}</div>}
      <div className="row">
        <div className="field" style={{ flex: 1 }}>
          <input
            aria-label="시크릿 링크"
            maxLength={500}
            placeholder="https://"
            value={value}
            onChange={(e) => {
              setValue(e.target.value)
              setMessage(null)
            }}
          />
        </div>
        <button onClick={save} disabled={!dirty || saving}>
          {saving ? '저장 중…' : '저장'}
        </button>
      </div>
    </div>
  )
}

function ApplicationSection({ challenge }: { challenge: ChallengeRun }) {
  const [data, setData] = useState<{
    form: ApplicationForm
    applications: ChallengeRunApplication[]
  } | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    listChallengeRunApplications(challenge.id)
      .then(setData)
      .catch((err: unknown) =>
        setError(err instanceof ApiError ? err.message : '신청자를 불러오지 못했어요.'),
      )
  }, [challenge.id])

  const fields = data?.form.fields ?? []
  const consents = data?.form.consents ?? []

  const download = () => {
    if (!data) return
    const header = [
      '신청일',
      '닉네임',
      '이메일',
      ...fields.map((key) => FIELD_LABEL[key] ?? key),
      ...consents.map((c) => `${c.title} (버전)`),
      '폐기 예정',
    ]
    const rows = data.applications.map((a) => [
      formatDateTime(a.created_at),
      a.nickname,
      a.email,
      ...fields.map((key) => answerText(key, a.answers[key])),
      ...consents.map((c) => a.agreements[c.key]?.version),
      formatDateTime(a.expires_at),
    ])
    downloadCsv(`챌린지런_신청자_${challenge.title}.csv`, header, rows)
  }

  return (
    <div className="card" style={{ marginTop: 16 }}>
      <h3 style={{ marginTop: 0 }}>
        신청자 — {challenge.title}
        {data && <span className="muted"> · {data.applications.length}명</span>}
      </h3>
      <p className="muted">
        위 표에서 챌린지를 누르면 바뀌어요. 개인정보라 신청일로부터 1년이 지나면 폐기해야 해요(폐기 예정 열 참고).
      </p>
      {error && <div className="error">{error}</div>}
      {data == null && !error && <p className="muted">불러오는 중…</p>}
      {data && data.applications.length === 0 && <p className="muted">아직 신청자가 없어요.</p>}
      {data && data.applications.length > 0 && (
        <>
          <table>
            <thead>
              <tr>
                <th>신청일</th>
                <th>닉네임</th>
                <th>이메일</th>
                {fields.map((key) => (
                  <th key={key}>{FIELD_LABEL[key] ?? key}</th>
                ))}
                <th>폐기 예정</th>
              </tr>
            </thead>
            <tbody>
              {data.applications.map((a) => (
                <tr key={a.id}>
                  <td className="muted">{formatDateTime(a.created_at)}</td>
                  <td>{a.nickname ?? <span className="muted">(탈퇴/미설정)</span>}</td>
                  <td className="muted">{a.email ?? '—'}</td>
                  {fields.map((key) => (
                    <td key={key}>{answerText(key, a.answers[key])}</td>
                  ))}
                  <td className="muted">{formatDateTime(a.expires_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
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
