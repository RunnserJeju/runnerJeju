import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import challenge_stamps, coupon_rules, running_week, stamp_rules
from app import verification as verification_logic
from app.db import get_db
from app.deps import current_user_id
from app.models import (
    Coupon,
    CouponDraw,
    Course,
    Run,
    Stamp,
    StampDefinition,
    UserCoupon,
    Verification,
)
from app.schemas import VerificationCreate, VerificationOut

router = APIRouter(tags=["verifications"])


# 팝업은 이번 완주로 새로 받은 것만 띄운다 — 같은 코스를 다시 완주해도 다시 뜨지 않게.
# 러닝이면 발급 기록의 run_id로, 러닝 없는 완주(링크 인증)면 새로 생긴 id로 찾는다.
# 아래 조회들의 stamps/coupons/draws 인자는 그 범위를 정하는 SQL 조건이다.


def earned_stamp_id(db: Session, run_id: uuid.UUID, course_id: uuid.UUID) -> uuid.UUID | None:
    """이 러닝으로 받은 코스 스탬프. 여러 개면 처음 것."""
    return _earned_stamp_id(db, Stamp.run_id == run_id, course_id)


def _earned_stamp_id(db: Session, stamps, course_id: uuid.UUID) -> uuid.UUID | None:
    definition_ids = [d.id for d in stamp_rules.course_stamp_definitions(db, course_id)]
    if not definition_ids:
        return None

    return db.execute(
        select(Stamp.id)
        .where(stamps, Stamp.stamp_definition_id.in_(definition_ids))
        .order_by(Stamp.acquired_at)
        .limit(1)
    ).scalar_one_or_none()


def _earned_coupon_id(db: Session, coupons, course_id: uuid.UUID) -> uuid.UUID | None:
    """코스완료 쿠폰."""
    return db.execute(
        select(UserCoupon.id)
        .where(
            coupons,
            UserCoupon.grant_key == coupon_rules.course_grant_key(course_id),
        )
        .order_by(UserCoupon.issued_at)
        .limit(1)
    ).scalar_one_or_none()


def _running_week_stamp_ids(db: Session, stamps) -> list[uuid.UUID]:
    """러닝위크 스탬프. 코스 전용 스탬프 먼저, 빙고 스탬프는 줄 수 순."""
    rows = db.execute(
        select(Stamp.id, StampDefinition.condition_type, StampDefinition.condition_params)
        .join(StampDefinition, Stamp.stamp_definition_id == StampDefinition.id)
        .where(
            stamps,
            StampDefinition.condition_type.in_(
                (stamp_rules.RUNNING_WEEK_COURSE, stamp_rules.BINGO_LINES)
            ),
        )
    ).all()

    def order(row) -> int:
        _, condition_type, params = row
        return 0 if condition_type == stamp_rules.RUNNING_WEEK_COURSE else int(params["lines"])

    return [row[0] for row in sorted(rows, key=order)]


def _running_week_coupon_ids(db: Session, coupons) -> list[uuid.UUID]:
    """러닝위크 쿠폰. 줄 리워드는 줄 수 순, 스페셜 쿠폰이 마지막."""
    rows = db.execute(
        select(UserCoupon.id, Coupon.trigger_type, Coupon.trigger_params)
        .join(Coupon, UserCoupon.coupon_id == Coupon.id)
        .where(
            coupons,
            Coupon.trigger_type.in_((coupon_rules.BINGO_LINES, coupon_rules.BINGO_COMPLETE)),
        )
    ).all()

    def order(row) -> int:
        _, trigger_type, params = row
        if trigger_type == coupon_rules.BINGO_LINES:
            return int((params or {}).get("lines", 0))
        return 10_000

    return [row[0] for row in sorted(rows, key=order)]


def _coupon_draws(db: Session, draws) -> list[dict]:
    """추첨 전부. 코스완주 → 줄 리워드 줄 수 순 → 스페셜."""
    rows = db.execute(
        select(
            CouponDraw.coupon_id,
            Coupon.name,
            Coupon.benefit,
            CouponDraw.result,
            CouponDraw.user_coupon_id,
            Coupon.trigger_type,
            Coupon.trigger_params,
        )
        .join(Coupon, CouponDraw.coupon_id == Coupon.id)
        .where(draws)
    ).all()

    def order(row) -> int:
        trigger_type, params = row[5], row[6]
        if trigger_type == coupon_rules.COURSE_COMPLETE:
            return 0
        if trigger_type == coupon_rules.BINGO_LINES:
            return int((params or {}).get("lines", 0))
        return 10_000

    return [
        {
            "coupon_id": row[0],
            "trigger_type": row[5],
            "name": row[1],
            "benefit": row[2],
            "result": row[3],
            "user_coupon_id": row[4],
        }
        for row in sorted(rows, key=order)
    ]


def _to_out(db: Session, verification: Verification) -> dict:
    run_id = verification.run_id
    rewards = (
        rewards_out(
            db,
            verification.course_id,
            stamps=Stamp.run_id == run_id,
            coupons=UserCoupon.run_id == run_id,
            draws=CouponDraw.run_id == run_id,
        )
        if verification.status == "matched"
        else NO_REWARDS
    )

    return {
        "id": verification.id,
        "run_id": verification.run_id,
        "course_id": verification.course_id,
        "status": verification.status,
        "match_rate": verification.match_rate,
        "detail": verification.detail,
        "completed_at": verification.completed_at,
        **rewards,
    }


NO_REWARDS: dict = {
    "earned_stamp_id": None,
    "earned_coupon_id": None,
    "earned_running_week_stamp_ids": [],
    "earned_running_week_coupon_ids": [],
    "earned_bingo_coupon_id": None,
    "coupon_draws": [],
}


def rewards_out(db: Session, course_id: uuid.UUID, *, stamps, coupons, draws) -> dict:
    """완주 한 번으로 받은 보상(VerificationOut의 earned_*·coupon_draws 필드)."""
    week_coupon_ids = _running_week_coupon_ids(db, coupons)
    return {
        "earned_stamp_id": _earned_stamp_id(db, stamps, course_id),
        "earned_coupon_id": _earned_coupon_id(db, coupons, course_id),
        "earned_running_week_stamp_ids": _running_week_stamp_ids(db, stamps),
        "earned_running_week_coupon_ids": week_coupon_ids,
        "earned_bingo_coupon_id": week_coupon_ids[0] if week_coupon_ids else None,
        "coupon_draws": _coupon_draws(db, draws),
    }


def verify_run(db: Session, user_id: str, run: Run, course: Course) -> Verification:
    """러닝 한 건을 코스와 대조해 verification을 만들고, matched면 스탬프·쿠폰·빙고를 지급한다.

    같은 (러닝, 코스)는 한 번만 계산한다 — 이미 있으면 그대로 돌려준다. commit은 호출자가 한다.
    업로드(POST /runs)와 검증 요청(POST /runs/{id}/verification) 둘 다 여길 탄다.
    """
    existing = db.execute(
        select(Verification).where(
            Verification.run_id == run.id, Verification.course_id == course.id
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    # 러닝 경로만 구간으로 나눈다. 일시정지 동안 이동한 구간을 달린 것으로 세지
    # 않으려는 것이고(to_segments), 코스 경로는 끊기는 자리가 없다.
    outcome = verification_logic.verify_segments(
        course_path=verification_logic.to_points(course.path or []),
        run_segments=verification_logic.to_segments(run.path or []),
    )

    record = Verification(
        run_id=run.id,
        course_id=course.id,
        status=outcome.status,
        match_rate=outcome.match_rate,
        detail=outcome.detail,
        completed_at=datetime.now(timezone.utc),
    )
    db.add(record)

    if outcome.status == "matched":
        # 코스 스탬프는 상시, 쿠폰·빙고는 러닝위크일 때만(running_week가 판단).
        stamp_rules.on_course_completed(db, user_id, course.id, run.id)
        running_week.on_course_completed(db, user_id, course.id, run.id)
        challenge_stamps.on_course_completed(
            db,
            user_id,
            course.id,
            started_at=run.started_at,
            distance_meters=run.distance_meters,
            run_id=run.id,
        )

    return record


@router.post("/runs/{run_id}/verification", response_model=VerificationOut, status_code=201)
def request_verification(
    run_id: uuid.UUID,
    payload: VerificationCreate,
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
):
    """경로 검증 요청.

    업로드 시점에 서버가 이미 검증해 두므로(#104) 보통은 그 결과를 그대로 돌려준다.
    업로드 때 검증이 빠진 기록(옛 데이터·장애)만 여기서 새로 계산된다.
    """
    run = db.get(Run, run_id)
    if run is None or run.user_id != user_id:
        raise HTTPException(status_code=404, detail="러닝 기록을 찾을 수 없어요.")

    course = db.get(Course, payload.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="코스를 찾을 수 없어요.")

    record = verify_run(db, user_id, run, course)
    db.commit()
    db.refresh(record)

    return _to_out(db, record)


@router.get("/verifications/{verification_id}", response_model=VerificationOut)
def get_verification(
    verification_id: uuid.UUID,
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
):
    """검증 진행 상태 조회(폴링용)."""
    record = db.get(Verification, verification_id)
    if record is None:
        raise HTTPException(status_code=404, detail="검증 정보를 찾을 수 없어요.")

    if record.run.user_id != user_id:
        raise HTTPException(status_code=404, detail="검증 정보를 찾을 수 없어요.")

    return _to_out(db, record)
