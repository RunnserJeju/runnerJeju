"""챌린지런 — 규칙, 회차 계산, 스탬프 판정, 달성 목표와 보상.

규칙은 챌린지마다 challenge_runs.rules(JSONB, schemas.ChallengeRules)에 두고, 앱은 판정하지
않고 서버가 내려준 진행판(board)만 그린다 — 규칙을 바꾸거나 새 챌린지를 열어도 앱 배포가 필요 없다.

- 거리형: 사용자가 '러닝 인증하기'로 앱 기록이나 가민·순토 링크를 올린다(certify). 1회 n km 이상.
- 코스형: 지정 코스를 완주하면 완주 처리 흐름에서 자동으로 준다(on_course_completed). 코스마다 1개.

공통: 참가 신청한 사람만, 챌린지 시작·신청 뒤에 시작한 러닝만. 하루·회차 최대 개수는 비우면 없다.

회차는 starts_at부터 period_days일씩 자른다(NESCL: 1/3(일) 0시부터 7일씩 = 일~토 4주). 회차가
없으면 기간 전체가 한 회차다. 러닝이 속한 회차는 러닝을 시작한 시각으로 정하고, 거리형 인증은
그 회차 안에 해야 한다.

운영자는 오픈 전에도 진행판을 보고 스탬프를 받아 볼 수 있다. 이때 회차는 '지금이 첫 회차'가
되도록 앞당겨 계산하고, 스탬프에 그 회차 시작 시각이 남는다. 실제 회차와 겹치지 않으니(시작
시각이 starts_at보다 이르다) 오픈 뒤 진행판·집계에 안 잡히고, 목표 보상도 주지 않는다.

스탬프가 쌓여 목표(rules.goals)를 넘기면 달성을 기록하고 보상(스탬프·쿠폰·없음)을 준다.
"""

import math
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import coupon_rules, stamp_rules
from app.models import (
    ChallengeGoalAchievement,
    ChallengeRun,
    ChallengeRunApplication,
    ChallengeStamp,
    Coupon,
    Course,
    Run,
    StampDefinition,
    User,
)
from app.routers.courses import KST
from app.schemas import ChallengeBoardLayout as BoardLayout
from app.schemas import ChallengeRules as Rules

DISTANCE = "distance"
COURSE = "course"

# 거리형 인증 허용 오차. GPS 오차·앱 표시 반올림(4,995m → "5.00km")으로 화면엔 다 채웠는데
# 거절되지 않게, 기준보다 이만큼 모자란 기록까지 인정한다.
DISTANCE_TOLERANCE_M = 100


def rules_of(challenge: ChallengeRun) -> Rules | None:
    """스탬프를 받는 챌린지면 규칙, 신청만 받는 챌린지면 None."""
    return None if challenge.rules is None else Rules.model_validate(challenge.rules)


@dataclass(frozen=True)
class Period:
    index: int
    starts_at: datetime
    ends_at: datetime


def schedule(
    challenge: ChallengeRun, rules: Rules, *, now: datetime, preview: bool
) -> list[Period]:
    """회차 목록. 회차가 없으면 기간 전체 하나. [preview]면 지금이 첫 회차가 되도록 당긴다."""
    total = challenge.ends_at - challenge.starts_at
    length = timedelta(days=rules.period_days) if rules.period_days else total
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
    """진행판·스탬프를 열어 주는가. 오픈 뒤 모두, 그 전에는 운영자만."""
    return challenge.rules is not None and (now >= challenge.starts_at or is_admin)


def is_real(challenge: ChallengeRun, stamp: ChallengeStamp) -> bool:
    """운영자의 오픈 전 미리보기 스탬프가 아니다(집계·보상 대상)."""
    return stamp.period_starts_at >= challenge.starts_at


class CertifyError(Exception):
    """인증 거절. status는 HTTP 상태, message는 사용자에게 그대로 보여준다."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass(frozen=True)
class Candidate:
    """스탬프 근거가 되는 러닝 하나(앱 기록·링크·코스 완주)."""

    started_at: datetime
    distance_meters: float


def application_of(
    db: Session, challenge_id: uuid.UUID, user_id: str, *, lock: bool = False
) -> ChallengeRunApplication | None:
    query = select(ChallengeRunApplication).where(
        ChallengeRunApplication.challenge_run_id == challenge_id,
        ChallengeRunApplication.user_id == user_id,
    )
    # 같은 사람의 스탬프 두 건이 동시에 와도 개수 제한을 넘지 않게 신청 행으로 줄 세운다.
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


def _period_word(rules: Rules) -> str:
    if rules.period_days is None:
        return "챌린지 기간"
    return "이번 주" if rules.period_days == 7 else "이번 회차"


def check(
    candidate: Candidate,
    *,
    rules: Rules,
    periods: list[Period],
    applied_at: datetime,
    stamps: list[ChallengeStamp],
    now: datetime,
    current_only: bool,
) -> Period:
    """스탬프를 줘도 되면 러닝이 속한 회차, 아니면 CertifyError. 순서는 사용자가 고칠 수 있는 것부터.

    current_only면 지금 회차에 시작한 러닝만 받는다(거리형 직접 인증). 코스형 자동 발급은
    늦게 올라온 기록도 그 러닝의 회차로 넣는다.
    """
    if candidate.started_at < applied_at:
        raise CertifyError(422, "참가 신청 전에 달린 기록은 인정되지 않아요.")
    if current_only:
        period = period_at(periods, now)
        if period is None:
            raise CertifyError(409, "지금은 인증 기간이 아니에요.")
        if not (period.starts_at <= candidate.started_at < period.ends_at):
            raise CertifyError(422, f"{_period_word(rules)}에 달린 기록만 인증할 수 있어요.")
    else:
        period = period_at(periods, candidate.started_at)
        if period is None:
            raise CertifyError(422, "챌린지 기간에 달린 기록이 아니에요.")
    if rules.type == DISTANCE and (
        candidate.distance_meters < (rules.min_distance_m or 0) - DISTANCE_TOLERANCE_M
    ):
        km = (rules.min_distance_m or 0) / 1000
        raise CertifyError(422, f"한 번에 {km:g}km 이상 달린 기록만 인증할 수 있어요.")

    in_period = [s for s in stamps if s.period_starts_at == period.starts_at]
    if rules.per_week is not None and len(in_period) >= rules.per_week:
        raise CertifyError(409, f"{_period_word(rules)} 스탬프를 모두 모았어요.")
    day = run_date(candidate.started_at)
    if rules.per_day is not None and (
        sum(1 for s in in_period if s.run_date == day) >= rules.per_day
    ):
        raise CertifyError(409, "이 날짜에는 이미 스탬프를 받았어요.")
    return period


def _issue(
    db: Session,
    challenge: ChallengeRun,
    rules: Rules,
    user_id: str,
    candidate: Candidate,
    *,
    is_admin: bool,
    now: datetime,
    current_only: bool,
    source: str,
    run_id: uuid.UUID | None = None,
    activity_id: str | None = None,
    url: str | None = None,
    course_id: uuid.UUID | None = None,
) -> ChallengeStamp:
    application = application_of(db, challenge.id, user_id, lock=True)
    if application is None:
        raise CertifyError(409, "참가 신청을 한 사람만 인증할 수 있어요.")
    preview = is_preview(challenge, now, is_admin=is_admin)
    periods = schedule(challenge, rules, now=now, preview=preview)
    period = check(
        candidate,
        rules=rules,
        periods=periods,
        applied_at=application.created_at,
        stamps=user_stamps(db, challenge.id, user_id),
        now=now,
        current_only=current_only,
    )
    stamp = ChallengeStamp(
        challenge_run_id=challenge.id,
        user_id=user_id,
        source=source,
        run_id=run_id,
        activity_id=activity_id,
        url=url,
        course_id=course_id,
        run_started_at=candidate.started_at,
        run_date=run_date(candidate.started_at),
        period_starts_at=period.starts_at,
        distance_meters=candidate.distance_meters,
    )
    db.add(stamp)
    db.flush()
    if is_real(challenge, stamp):
        grant_goals(db, challenge, rules, user_id, stamp)
    return stamp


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
    """거리형 직접 인증. 통과하면 스탬프를 추가한다(commit은 부르는 쪽). 중복 근거는 부르는 쪽이 먼저 본다."""
    rules = rules_of(challenge)
    if rules is None or not board_visible(challenge, now, is_admin=is_admin):
        raise CertifyError(409, "지금은 인증 기간이 아니에요.")
    if rules.type != DISTANCE:
        raise CertifyError(409, "코스를 완주하면 스탬프가 자동으로 찍혀요.")
    return _issue(
        db,
        challenge,
        rules,
        user_id,
        candidate,
        is_admin=is_admin,
        now=now,
        current_only=True,
        source=source,
        run_id=run_id,
        activity_id=activity_id,
        url=url,
    )


def _is_admin(db: Session, user_id: str) -> bool:
    try:
        uid = uuid.UUID(user_id)
    except ValueError:
        return False
    return db.scalar(select(User.role).where(User.id == uid)) == "admin"


def on_course_completed(
    db: Session,
    user_id: str,
    course_id: uuid.UUID,
    *,
    started_at: datetime | None,
    distance_meters: float | None,
    run_id: uuid.UUID | None = None,
) -> None:
    """코스 완주가 인정됐을 때(앱 기록·가민·순토 링크·운영자 인정). 이 코스를 지정한 진행 중
    코스형 챌린지마다 스탬프를 준다. 조건에 안 맞으면 조용히 건너뛴다 — 완주 처리는 그대로 간다."""
    now = datetime.now(timezone.utc)
    started_at = started_at or now
    challenges = db.execute(
        select(ChallengeRun).where(
            ChallengeRun.is_active.is_(True),
            ChallengeRun.rules.is_not(None),
            ChallengeRun.ends_at > now,
        )
    ).scalars()
    is_admin: bool | None = None
    for challenge in challenges:
        rules = rules_of(challenge)
        if rules is None or rules.type != COURSE or course_id not in rules.course_ids:
            continue
        if is_admin is None:
            is_admin = _is_admin(db, user_id)
        if not board_visible(challenge, now, is_admin=is_admin):
            continue
        already = db.execute(
            select(ChallengeStamp.id).where(
                ChallengeStamp.challenge_run_id == challenge.id,
                ChallengeStamp.user_id == user_id,
                ChallengeStamp.course_id == course_id,
            )
        ).first()
        if already is not None:
            continue
        # 오픈 전 운영자 미리보기는 회차를 지금으로 당겨 계산하므로 지금 시각으로 넣는다.
        at = now if is_preview(challenge, now, is_admin=is_admin) else started_at
        try:
            with db.begin_nested():
                _issue(
                    db,
                    challenge,
                    rules,
                    user_id,
                    Candidate(at, distance_meters or 0.0),
                    is_admin=is_admin,
                    now=now,
                    current_only=False,
                    source="course",
                    run_id=run_id,
                    course_id=course_id,
                )
        except CertifyError:
            continue


def _scope_start(challenge: ChallengeRun, goal_scope: str, stamp: ChallengeStamp) -> datetime:
    return stamp.period_starts_at if goal_scope == "period" else challenge.starts_at


def grant_goals(
    db: Session, challenge: ChallengeRun, rules: Rules, user_id: str, stamp: ChallengeStamp
) -> None:
    """새 스탬프로 넘긴 목표를 달성 처리하고 보상을 준다. 사람·목표·회차당 한 번."""
    stamps = [s for s in user_stamps(db, challenge.id, user_id) if is_real(challenge, s)]
    for index, goal in enumerate(rules.goals):
        scope_start = _scope_start(challenge, goal.scope, stamp)
        count = sum(
            1 for s in stamps if goal.scope == "total" or s.period_starts_at == scope_start
        )
        if count < goal.count:
            continue
        exists = db.execute(
            select(ChallengeGoalAchievement.id).where(
                ChallengeGoalAchievement.challenge_run_id == challenge.id,
                ChallengeGoalAchievement.user_id == user_id,
                ChallengeGoalAchievement.goal_index == index,
                ChallengeGoalAchievement.period_starts_at == scope_start,
            )
        ).first()
        if exists is not None:
            continue
        achievement = ChallengeGoalAchievement(
            challenge_run_id=challenge.id,
            user_id=user_id,
            goal_index=index,
            label=goal.label,
            period_starts_at=scope_start,
            reward_type=goal.reward_type,
        )
        if goal.reward_type == "stamp" and goal.stamp_definition_id is not None:
            definition = db.get(StampDefinition, goal.stamp_definition_id)
            if definition is not None:
                stamp_rules.grant(db, user_id, definition, run_id=stamp.run_id)
        elif goal.reward_type == "coupon" and goal.coupon_id is not None:
            coupon = db.get(Coupon, goal.coupon_id)
            if coupon is not None:
                issued = coupon_rules.draw(
                    db,
                    coupon,
                    user_id,
                    f"challenge:{challenge.id}:goal:{index}:{scope_start.isoformat()}",
                    stamp.run_id,
                )
                achievement.user_coupon_id = issued.id if issued is not None else None
        db.add(achievement)
        db.flush()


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


def _slots_per_period(rules: Rules, stamps: list[ChallengeStamp]) -> int:
    """회차마다 그릴 칸 수: 회차 최대 개수 → 회차 목표 중 큰 값 → 받은 만큼(최소 3)."""
    if rules.per_week is not None:
        return rules.per_week
    period_goals = [g.count for g in rules.goals if g.scope == "period"]
    if period_goals:
        return max(period_goals)
    most = max(
        (sum(1 for t in stamps if t.period_starts_at == s.period_starts_at) for s in stamps),
        default=0,
    )
    return max(3, most)


def board(
    db: Session,
    challenge: ChallengeRun,
    user_id: str,
    *,
    is_admin: bool,
    now: datetime,
    history: bool = False,
) -> dict | None:
    """앱이 그리는 진행판. 보여줄 때가 아니면 None — 앱은 오픈 예정 안내를 그린다.

    history면 마이페이지 기록용이라 인증 버튼을 끈다.
    """
    rules = rules_of(challenge)
    if rules is None or not board_visible(challenge, now, is_admin=is_admin):
        return None
    preview = is_preview(challenge, now, is_admin=is_admin)
    periods = schedule(challenge, rules, now=now, preview=preview)
    stamps = user_stamps(db, challenge.id, user_id)
    current = period_at(periods, now)
    applied = application_of(db, challenge.id, user_id) is not None
    per_period = _slots_per_period(rules, stamps)

    weeks = []
    for period in periods:
        mine = [s for s in stamps if s.period_starts_at == period.starts_at][:per_period]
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
                "completed": rules.per_week is not None and len(mine) >= rules.per_week,
            }
        )

    if rules.type == COURSE:
        kind = "courses"
    elif rules.period_days is None:
        kind = "slots"
    else:
        kind = "periods"

    courses = []
    if rules.type == COURSE:
        names = dict(
            db.execute(select(Course.id, Course.name).where(Course.id.in_(rules.course_ids))).all()
        )
        done = {s.course_id: s.run_date for s in stamps if s.course_id is not None}
        courses = [
            {
                "id": cid,
                "name": names.get(cid, "(삭제된 코스)"),
                "completed": cid in done,
                "run_date": done.get(cid),
            }
            for cid in rules.course_ids
        ]

    total_goals = [g.count for g in rules.goals if g.scope == "total"]
    current_full = current is not None and any(
        w["completed"] for w in weeks if w["index"] == current.index
    )
    return {
        "preview": preview,
        "kind": kind,
        "certify": "manual" if rules.type == DISTANCE else "auto",
        "min_distance_m": rules.min_distance_m if rules.type == DISTANCE else 0,
        "per_week": per_period,
        "slot_count": max(total_goals) if kind == "slots" and total_goals else None,
        "courses": courses,
        "stamp_image_url": rules.stamp_image_url,
        "board_image_url": rules.board_image_url,
        "board_layout": (
            (rules.board_layout or BoardLayout()).model_dump()
            if rules.board_image_url
            else None
        ),
        "weeks": weeks,
        "can_certify": (
            not history
            and rules.type == DISTANCE
            and applied
            and current is not None
            and not current_full
            and now < challenge.ends_at
        ),
    }


def certifiable_runs(
    db: Session, challenge: ChallengeRun, user_id: str, *, is_admin: bool, now: datetime
) -> list[dict]:
    """이번 회차에 신청 뒤 달린 앱 기록과 각각 인증할 수 있는지(못 하면 이유). 거리형만."""
    rules = rules_of(challenge)
    if rules is None or rules.type != DISTANCE:
        return []
    if not board_visible(challenge, now, is_admin=is_admin):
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
                    current_only=True,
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


def participants(db: Session, challenge: ChallengeRun) -> list[dict]:
    """참가자(신청자) 진행 현황, 순위순. 순위는 스탬프 수 → 인증 거리 합(같으면 같은 순위).

    운영자 미리보기 스탬프는 뺀다. 탈퇴해 계정이 없으면 닉네임·이메일이 비어 있다.
    """
    rules = rules_of(challenge)
    periods = (
        schedule(challenge, rules, now=challenge.starts_at, preview=False) if rules else []
    )
    period_index = {p.starts_at: p.index for p in periods}
    applications = db.execute(
        select(ChallengeRunApplication).where(
            ChallengeRunApplication.challenge_run_id == challenge.id
        )
    ).scalars()
    stamps = [
        s
        for s in db.execute(
            select(ChallengeStamp).where(ChallengeStamp.challenge_run_id == challenge.id)
        ).scalars()
        if is_real(challenge, s)
    ]
    achievements = list(
        db.execute(
            select(ChallengeGoalAchievement)
            .where(ChallengeGoalAchievement.challenge_run_id == challenge.id)
            .order_by(ChallengeGoalAchievement.achieved_at)
        ).scalars()
    )
    app_list = list(applications)
    user_ids = [u for u in (_uuid_or_none(a.user_id) for a in app_list) if u is not None]
    users = (
        {str(u.id): u for u in db.execute(select(User).where(User.id.in_(user_ids))).scalars()}
        if user_ids
        else {}
    )

    rows = []
    for application in app_list:
        mine = [s for s in stamps if s.user_id == application.user_id]
        counts = [0] * max(1, len(periods))
        for s in mine:
            index = period_index.get(s.period_starts_at)
            if index is not None:
                counts[index] += 1
        goals = []
        for a in achievements:
            if a.user_id != application.user_id:
                continue
            index = period_index.get(a.period_starts_at)
            is_period_goal = (
                rules is not None
                and a.goal_index < len(rules.goals)
                and rules.goals[a.goal_index].scope == "period"
                and len(periods) > 1
            )
            goals.append(
                f"{a.label} {index + 1}회차" if is_period_goal and index is not None else a.label
            )
        user = users.get(application.user_id)
        rows.append(
            {
                "user_id": application.user_id,
                "nickname": user.nickname if user else None,
                "email": user.email if user else None,
                "applied_at": application.created_at,
                "stamp_count": len(mine),
                "distance_meters": sum(s.distance_meters for s in mine),
                "period_counts": counts,
                "goals": goals,
                "last_stamp_at": max((s.created_at for s in mine), default=None),
            }
        )

    rows.sort(key=lambda r: (-r["stamp_count"], -r["distance_meters"]))
    previous = None
    for position, row in enumerate(rows, start=1):
        key = (row["stamp_count"], round(row["distance_meters"], 1))
        row["rank"] = previous[1] if previous and previous[0] == key else position
        previous = (key, row["rank"])
    return rows


def _uuid_or_none(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except ValueError:
        return None
