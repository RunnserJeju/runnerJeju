"""챌린지런 러닝 인증 — 규칙, 회차 계산, 인증 판정.

사용자가 앱 기록이나 가민·순토 링크로 러닝 하나를 골라 인증하면 챌린지 스탬프가 찍힌다.
규칙은 챌린지마다 challenge_runs.rules(JSONB)에 두고, 앱은 판정하지 않고 서버가 내려준
진행판(board)만 그린다 — 규칙 숫자를 바꾸거나 새 챌린지를 열어도 앱 배포가 필요 없다.

회차는 starts_at부터 period_days일씩 자른다(NESCL: 1/3(일) 0시부터 7일씩 = 일~토 4주).
러닝이 속한 회차는 러닝을 시작한 시각으로 정하고, 인증은 그 회차 안에 해야 한다.

운영자는 오픈 전에도 진행판을 보고 인증해 볼 수 있다. 이때 회차는 '지금이 첫 회차'가
되도록 starts_at을 period 단위로 앞당겨 계산하고, 스탬프에 그 회차 시작 시각이 남는다.
실제 회차와 시작 시각이 겹치지 않으니 오픈 뒤 진행판·응모 집계에는 잡히지 않는다.
"""

import math
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChallengeRun, ChallengeRunApplication, ChallengeStamp, Run
from app.routers.courses import KST
from app.schemas import ChallengeBoardLayout as BoardLayout
from app.schemas import ChallengeRules as Rules


def rules_of(challenge: ChallengeRun) -> Rules | None:
    """인증을 받는 챌린지면 규칙, 신청만 받는 챌린지면 None."""
    return None if challenge.rules is None else Rules.model_validate(challenge.rules)


@dataclass(frozen=True)
class Period:
    index: int
    starts_at: datetime
    ends_at: datetime


def schedule(
    challenge: ChallengeRun, rules: Rules, *, now: datetime, preview: bool
) -> list[Period]:
    """회차 목록. [preview](운영자의 오픈 전 미리보기)면 지금이 첫 회차가 되도록 당긴다."""
    length = timedelta(days=rules.period_days)
    total = challenge.ends_at - challenge.starts_at
    count = max(1, math.ceil(total / length))
    origin = challenge.starts_at
    if preview and now < origin:
        origin -= length * math.ceil((origin - now) / length)
    return [
        Period(i, origin + length * i, origin + length * (i + 1)) for i in range(count)
    ]


def period_at(periods: list[Period], at: datetime) -> Period | None:
    return next((p for p in periods if p.starts_at <= at < p.ends_at), None)


def is_preview(challenge: ChallengeRun, now: datetime, *, is_admin: bool) -> bool:
    return is_admin and now < challenge.starts_at


def board_visible(challenge: ChallengeRun, now: datetime, *, is_admin: bool) -> bool:
    """진행판·인증을 열어 주는가. 오픈 뒤 모두, 그 전에는 운영자만."""
    return challenge.rules is not None and (now >= challenge.starts_at or is_admin)


class CertifyError(Exception):
    """인증 거절. status는 HTTP 상태, message는 사용자에게 그대로 보여준다."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass(frozen=True)
class Candidate:
    """인증하려는 러닝 하나(앱 기록이든 링크든)."""

    started_at: datetime
    distance_meters: float


def application_of(
    db: Session, challenge_id: uuid.UUID, user_id: str, *, lock: bool = False
) -> ChallengeRunApplication | None:
    query = select(ChallengeRunApplication).where(
        ChallengeRunApplication.challenge_run_id == challenge_id,
        ChallengeRunApplication.user_id == user_id,
    )
    # 같은 사람의 인증 두 건이 동시에 와도 개수 제한을 넘지 않게 신청 행으로 줄 세운다.
    if lock:
        query = query.with_for_update()
    return db.execute(query).scalar_one_or_none()


def user_stamps(db: Session, challenge_id: uuid.UUID, user_id: str) -> list[ChallengeStamp]:
    return list(
        db.execute(
            select(ChallengeStamp)
            .where(
                ChallengeStamp.challenge_run_id == challenge_id,
                ChallengeStamp.user_id == user_id,
            )
            .order_by(ChallengeStamp.run_started_at)
        ).scalars()
    )


def run_date(at: datetime) -> date:
    return at.astimezone(KST).date()


def check(
    candidate: Candidate,
    *,
    rules: Rules,
    periods: list[Period],
    applied_at: datetime,
    stamps: list[ChallengeStamp],
    now: datetime,
) -> Period:
    """인증해도 되면 러닝이 속한 회차, 아니면 CertifyError. 순서는 사용자가 고칠 수 있는 것부터."""
    current = period_at(periods, now)
    if current is None:
        raise CertifyError(409, "지금은 인증 기간이 아니에요.")
    if candidate.started_at < applied_at:
        raise CertifyError(422, "참가 신청 전에 달린 기록은 인증할 수 없어요.")
    if not (current.starts_at <= candidate.started_at < current.ends_at):
        raise CertifyError(422, "이번 주에 달린 기록만 인증할 수 있어요.")
    if candidate.distance_meters < rules.min_distance_m:
        km = rules.min_distance_m / 1000
        raise CertifyError(422, f"한 번에 {km:g}km 이상 달린 기록만 인증할 수 있어요.")

    in_period = [s for s in stamps if s.period_starts_at == current.starts_at]
    if len(in_period) >= rules.per_week:
        raise CertifyError(409, "이번 주 스탬프를 모두 모았어요.")
    day = run_date(candidate.started_at)
    if sum(1 for s in in_period if s.run_date == day) >= rules.per_day:
        raise CertifyError(409, "이 날짜에는 이미 스탬프를 받았어요.")
    return current


def certify(
    db: Session,
    challenge: ChallengeRun,
    user_id: str,
    candidate: Candidate,
    *,
    is_admin: bool,
    now: datetime,
    source: str,
    run_id: uuid.UUID | None = None,
    activity_id: str | None = None,
    url: str | None = None,
) -> ChallengeStamp:
    """판정하고 통과하면 스탬프를 추가한다(commit은 부르는 쪽). 중복 근거는 부르는 쪽이 먼저 본다."""
    rules = rules_of(challenge)
    if rules is None or not board_visible(challenge, now, is_admin=is_admin):
        raise CertifyError(409, "지금은 인증 기간이 아니에요.")
    application = application_of(db, challenge.id, user_id, lock=True)
    if application is None:
        raise CertifyError(409, "참가 신청을 한 사람만 인증할 수 있어요.")

    periods = schedule(
        challenge, rules, now=now, preview=is_preview(challenge, now, is_admin=is_admin)
    )
    period = check(
        candidate,
        rules=rules,
        periods=periods,
        applied_at=application.created_at,
        stamps=user_stamps(db, challenge.id, user_id),
        now=now,
    )
    stamp = ChallengeStamp(
        challenge_run_id=challenge.id,
        user_id=user_id,
        source=source,
        run_id=run_id,
        activity_id=activity_id,
        url=url,
        run_started_at=candidate.started_at,
        run_date=run_date(candidate.started_at),
        period_starts_at=period.starts_at,
        distance_meters=candidate.distance_meters,
    )
    db.add(stamp)
    db.flush()
    return stamp


def run_used(db: Session, challenge_id: uuid.UUID, run_id: uuid.UUID) -> bool:
    return (
        db.execute(
            select(ChallengeStamp.id).where(
                ChallengeStamp.challenge_run_id == challenge_id,
                ChallengeStamp.run_id == run_id,
            )
        ).first()
        is not None
    )


def activity_used(db: Session, challenge_id: uuid.UUID, source: str, activity_id: str) -> bool:
    return (
        db.execute(
            select(ChallengeStamp.id).where(
                ChallengeStamp.challenge_run_id == challenge_id,
                ChallengeStamp.source == source,
                ChallengeStamp.activity_id == activity_id,
            )
        ).first()
        is not None
    )


def board(
    db: Session, challenge: ChallengeRun, user_id: str, *, is_admin: bool, now: datetime
) -> dict | None:
    """앱이 그리는 진행판. 보여줄 때가 아니면 None — 앱은 오픈 예정 안내를 그린다."""
    rules = rules_of(challenge)
    if rules is None or not board_visible(challenge, now, is_admin=is_admin):
        return None
    preview = is_preview(challenge, now, is_admin=is_admin)
    periods = schedule(challenge, rules, now=now, preview=preview)
    stamps = user_stamps(db, challenge.id, user_id)
    current = period_at(periods, now)
    applied = application_of(db, challenge.id, user_id) is not None

    weeks = []
    for period in periods:
        mine = [s for s in stamps if s.period_starts_at == period.starts_at][: rules.per_week]
        if period.ends_at <= now:
            state = "past"
        elif period.starts_at <= now:
            state = "current"
        else:
            state = "upcoming"
        weeks.append(
            {
                "index": period.index,
                "starts_at": period.starts_at,
                # 앱에 보여줄 마지막 날. ends_at은 다음 회차 시작(배타)이다.
                "ends_at": period.ends_at,
                "state": state,
                "stamps": [
                    {
                        "id": s.id,
                        "run_date": s.run_date,
                        "distance_meters": s.distance_meters,
                        "source": s.source,
                    }
                    for s in mine
                ],
                "completed": len(mine) >= rules.per_week,
            }
        )

    current_full = current is not None and any(
        w["completed"] for w in weeks if w["index"] == current.index
    )
    return {
        "preview": preview,
        "min_distance_m": rules.min_distance_m,
        "per_week": rules.per_week,
        "stamp_image_url": rules.stamp_image_url,
        "board_image_url": rules.board_image_url,
        "board_layout": (
            (rules.board_layout or BoardLayout()).model_dump()
            if rules.board_image_url
            else None
        ),
        "weeks": weeks,
        "can_certify": applied and current is not None and not current_full,
    }


def certifiable_runs(
    db: Session, challenge: ChallengeRun, user_id: str, *, is_admin: bool, now: datetime
) -> list[dict]:
    """이번 회차에 신청 뒤 달린 앱 기록과 각각 인증할 수 있는지(못 하면 이유)."""
    rules = rules_of(challenge)
    if rules is None or not board_visible(challenge, now, is_admin=is_admin):
        return []
    application = application_of(db, challenge.id, user_id)
    if application is None:
        return []
    periods = schedule(
        challenge, rules, now=now, preview=is_preview(challenge, now, is_admin=is_admin)
    )
    current = period_at(periods, now)
    if current is None:
        return []

    since = max(current.starts_at, application.created_at)
    runs = list(
        db.execute(
            select(Run)
            .where(Run.user_id == user_id, Run.started_at >= since, Run.started_at < current.ends_at)
            .order_by(Run.started_at.desc())
        ).scalars()
    )
    used = set(
        db.execute(
            select(ChallengeStamp.run_id).where(
                ChallengeStamp.challenge_run_id == challenge.id,
                ChallengeStamp.run_id.in_([r.id for r in runs] or [uuid.uuid4()]),
            )
        ).scalars()
    )
    stamps = user_stamps(db, challenge.id, user_id)

    result = []
    for run in runs:
        reason = None
        if run.id in used:
            reason = "인증한 기록이에요."
        else:
            try:
                check(
                    Candidate(run.started_at, run.distance_meters),
                    rules=rules,
                    periods=periods,
                    applied_at=application.created_at,
                    stamps=stamps,
                    now=now,
                )
            except CertifyError as e:
                reason = e.message
        result.append(
            {
                "id": run.id,
                "course_name": run.course.name if run.course else None,
                "started_at": run.started_at,
                "distance_meters": run.distance_meters,
                "duration_sec": run.duration_sec,
                "certifiable": reason is None,
                "reason": reason,
            }
        )
    return result
