"""운영자 전용 러닝 기록 조회 — 모든 회원의 러닝을 기간별로, 시간순으로 한 행씩. 조회 전용.

기간(from/to)은 한국 날짜(KST) 기준 양끝 포함이다. 운영자가 "오늘"이라고 하면 KST 하루이고,
서버 지표의 '하루'도 KST라 같은 기준이다. runs.user_id는 users.id의 FK가 아니라 토큰 sub 문자열이라
캐스트해서 outer join한다(탈퇴해 행이 없으면 닉네임·이메일은 None).
"""

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, cast, func, or_, select, true
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Course, Run, User, UserLog, Verification
from app.schemas import AdminRunListOut

router = APIRouter(tags=["runs"])

KST = timezone(timedelta(hours=9))


def _kst_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=KST)


def _completion(course_id, status: str | None) -> str:
    """completed 완주 / pending 검증 중 / incomplete 미완주 / none 코스 없이 뛴 러닝."""
    if course_id is None:
        return "none"
    if status == "matched":
        return "completed"
    if status in ("pending", "inProgress"):
        return "pending"
    return "incomplete"


# run_recover가 기록을 올리기 전에 남으므로 기록 생성 뒤 이만큼까지만 본다(전송 지연 여유).
_RECOVER_LOG_SLACK = timedelta(minutes=5)
# run_finish는 종료 순간에 남는다. 기기 시계와 서버 수신 시각이 어긋나는 만큼의 여유.
_FINISH_LOG_SLACK = timedelta(minutes=2)
# run_finish의 시간과 기록의 시간은 따로 재서 1~2초 다를 수 있다.
_FINISH_ELAPSED_SLACK_SEC = 2


def _run_logs(db: Session, rows) -> dict[str, list]:
    """이 기록들의 회원이 남긴 run_recover·run_finish 로그를 회원별로."""
    if not rows:
        return {}
    logs = db.execute(
        select(UserLog.user_id, UserLog.log_name, UserLog.created_at, UserLog.detail).where(
            UserLog.user_id.in_({r.user_id for r in rows}),
            UserLog.log_name.in_(("run_recover", "run_finish")),
            UserLog.created_at >= min(r.started_at for r in rows) - _FINISH_LOG_SLACK,
            UserLog.created_at
            <= max(r.updated_at or r.created_at for r in rows) + _RECOVER_LOG_SLACK,
        )
    ).all()
    by_user: dict[str, list] = {}
    for log in logs:
        by_user.setdefault(log.user_id, []).append(log)
    return by_user


def _app_killed(logs, course_id, duration_sec: int, ended_at: datetime, saved_at: datetime) -> bool:
    """이 구간을 달리던 중 앱이 죽어 다음 실행 때 일지로 복구됐는지.

    기록에 표시가 없어 같은 코스·시간(초)의 run_recover 로그로 짝짓는다. 로그의 시간은
    구간 하나의 시간이라, 이어달리기는 합친 시간이 아니라 구간마다 따로 본다.
    정지를 누른 뒤 업로드 전에 죽어도 복구되므로, run_finish가 있으면 달리던 중이 아니다.
    """
    course = str(course_id) if course_id else ""
    recovered = False
    for log in logs:
        elapsed = log.detail.get("elapsed_sec")
        if not isinstance(elapsed, int) or (log.detail.get("course_id") or "") != course:
            continue
        if log.created_at > saved_at + _RECOVER_LOG_SLACK:
            continue
        if log.log_name == "run_finish":
            if (
                log.created_at >= ended_at - _FINISH_LOG_SLACK
                and abs(elapsed - duration_sec) <= _FINISH_ELAPSED_SLACK_SEC
            ):
                return False
        elif log.created_at >= ended_at and elapsed == duration_sec:
            recovered = True
    return recovered


def _client_log():
    """그 러닝을 하던 앱(플랫폼·빌드 버전)을 알 수 있는 행동 로그 한 줄.

    기록에는 버전이 없어, 러닝이 끝나기 전 그 회원이 마지막으로 남긴 로그에서 읽는다.
    행동 로그가 없던 옛 앱의 기록은 비어 있다.
    """
    return (
        select(UserLog.platform, UserLog.app_version)
        .where(
            UserLog.user_id == Run.user_id,
            UserLog.app_version.is_not(None),
            UserLog.created_at <= Run.ended_at,
        )
        .order_by(UserLog.created_at.desc())
        .limit(1)
        .lateral("client_log")
    )


def _segments(r, logs) -> list[dict]:
    """이어달리기로 나눠 뛴 구간들(처음 뛴 것부터). 이어달리기가 없으면 빈 리스트.

    runs에는 합계만 남고 구간 메타는 continuations에 덧붙인 것만 있어, 처음 구간은
    합계에서 덧붙인 구간을 빼서 되살린다.
    """
    appended = r.continuations or []
    if not appended:
        return []
    first_sec = r.duration_sec - sum(c["duration_sec"] for c in appended)
    first = {
        "started_at": r.started_at,
        "distance_km": round(
            (r.distance_meters - sum(c["distance_meters"] for c in appended)) / 1000, 2
        ),
        "duration_sec": first_sec,
        # 처음 구간의 종료 시각은 남아 있지 않다(ended_at은 마지막 구간 것). 쉬지 않고
        # 달렸다고 본 시각은 실제보다 늦지 않다.
        "app_killed": _app_killed(
            logs, r.course_id, first_sec, r.started_at + timedelta(seconds=first_sec), r.created_at
        ),
    }
    rest = [
        {
            "started_at": c["started_at"],
            "distance_km": round(c["distance_meters"] / 1000, 2),
            "duration_sec": c["duration_sec"],
            "app_killed": _app_killed(
                logs,
                r.course_id,
                c["duration_sec"],
                datetime.fromisoformat(c["ended_at"]),
                datetime.fromisoformat(c["appended_at"]),
            ),
        }
        for c in appended
    ]
    return [first, *rest]


def _item(r, logs) -> dict:
    segments = _segments(r, logs)
    if segments:
        app_killed = any(s["app_killed"] for s in segments)
    else:
        app_killed = _app_killed(logs, r.course_id, r.duration_sec, r.ended_at, r.created_at)
    return {
        "id": r.id,
        "user_id": r.user_id,
        "nickname": r.nickname,
        "email": r.email,
        "course_id": r.course_id,
        "course_name": r.name,
        "distance_km": round(r.distance_meters / 1000, 2),
        "duration_sec": r.duration_sec,
        "started_at": r.started_at,
        "ended_at": r.ended_at,
        "match_rate": r.match_rate,
        "completion": _completion(r.course_id, r.verification_status),
        "app_killed": app_killed,
        "platform": r.platform,
        "app_version": r.app_version,
        "segments": segments,
    }


@router.get("/runs", response_model=AdminRunListOut)
def list_runs(
    date_from: date = Query(alias="from"),
    date_to: date = Query(alias="to"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """기간 안(시작 시각 기준)의 모든 러닝. 기본은 최신순."""
    since = _kst_start(date_from)
    until = _kst_start(date_to) + timedelta(days=1)  # to 당일 끝까지
    where = [Run.started_at >= since, Run.started_at < until]
    keyword = q.strip()
    if keyword:
        # LIKE 와일드카드는 이스케이프해 글자 그대로 찾는다.
        like = "%" + keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append(or_(User.nickname.ilike(like, escape="\\"), User.email.ilike(like, escape="\\")))

    user_join = cast(User.id, String) == Run.user_id
    total = db.scalar(
        select(func.count()).select_from(Run).outerjoin(User, user_join).where(*where)
    )

    client_log = _client_log()
    started = Run.started_at.asc() if order == "asc" else Run.started_at.desc()
    rows = db.execute(
        select(
            Run.id,
            Run.user_id,
            User.nickname,
            User.email,
            Run.course_id,
            Course.name,
            Run.distance_meters,
            Run.duration_sec,
            Run.started_at,
            Run.ended_at,
            Run.continuations,
            Run.created_at,
            Run.updated_at,
            Verification.status.label("verification_status"),
            Verification.match_rate,
            client_log.c.platform,
            client_log.c.app_version,
        )
        .outerjoin(User, user_join)
        .outerjoin(Course, Course.id == Run.course_id)
        # 완주 = 그 코스에 대해 통과(matched)한 검증이 있음. (run, course)는 유일해 행이 늘지 않는다.
        .outerjoin(
            Verification,
            (Verification.run_id == Run.id) & (Verification.course_id == Run.course_id),
        )
        .outerjoin(client_log, true())
        .where(*where)
        .order_by(started, Run.id)
        .limit(limit)
        .offset(offset)
    ).all()

    logs = _run_logs(db, rows)
    return {
        "total": total,
        "items": [_item(r, logs.get(r.user_id, [])) for r in rows],
    }
