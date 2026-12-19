"""운영자 전용 챌린지런 API — 목록/등록/수정 + 신청자 목록 + 챌린지 스탬프 목록(조회).
앱 조회·신청·인증은 app.routers.challenge_runs에 있다.

삭제는 없다 — 신청(개인정보 기록)이 걸려 있을 수 있어 is_active로 끈다.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import String, cast, func, select
from sqlalchemy.orm import Session

from app import challenge_stamps
from app.db import get_db
from app.models import ChallengeRun, ChallengeRunApplication, ChallengeStamp, User
from app.routers.challenge_runs import FORM
from app.schemas import (
    AdminApplicationListOut,
    AdminChallengeRunOut,
    AdminChallengeStampOut,
    ChallengeRunCreate,
    ChallengeRunUpdate,
)

router = APIRouter(tags=["challenge-runs"])


def _load_or_404(db: Session, challenge_id: uuid.UUID) -> ChallengeRun:
    challenge = db.get(ChallengeRun, challenge_id)
    if challenge is None:
        raise HTTPException(status_code=404, detail="챌린지를 찾을 수 없어요.")
    return challenge


def _apply(challenge: ChallengeRun, payload: ChallengeRunCreate) -> None:
    challenge.title = payload.title
    challenge.description = payload.description
    challenge.purchase_url = payload.purchase_url
    challenge.apply_starts_at = payload.apply_starts_at
    challenge.apply_ends_at = payload.apply_ends_at
    challenge.starts_at = payload.starts_at
    challenge.ends_at = payload.ends_at
    challenge.is_active = payload.is_active
    challenge.visibility = payload.visibility
    # 운영툴 화면은 아직 규칙을 다루지 않아 rules를 안 보낸다. 보낸 경우에만 바꾼다
    # (규칙·그림 편집 화면은 공용으로 뺄 범위를 정한 뒤 붙인다).
    if "rules" in payload.model_fields_set:
        challenge.rules = None if payload.rules is None else payload.rules.model_dump()


def _application_counts(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    rows = db.execute(
        select(ChallengeRunApplication.challenge_run_id, func.count())
        .where(ChallengeRunApplication.challenge_run_id.in_(ids))
        .group_by(ChallengeRunApplication.challenge_run_id)
    ).all()
    return dict(rows)


def _to_out(db: Session, challenge: ChallengeRun) -> AdminChallengeRunOut:
    out = AdminChallengeRunOut.model_validate(challenge)
    out.application_count = _application_counts(db, [challenge.id]).get(challenge.id, 0)
    return out


@router.get("/challenge-runs", response_model=list[AdminChallengeRunOut])
def list_challenge_runs(db: Session = Depends(get_db)):
    """전체(예약·종료·숨김 포함), 최신 등록순. 신청자 수를 같이 준다."""
    challenges = list(
        db.execute(select(ChallengeRun).order_by(ChallengeRun.created_at.desc())).scalars()
    )
    counts = _application_counts(db, [c.id for c in challenges])
    result = []
    for challenge in challenges:
        out = AdminChallengeRunOut.model_validate(challenge)
        out.application_count = counts.get(challenge.id, 0)
        result.append(out)
    return result


@router.post("/challenge-runs", response_model=AdminChallengeRunOut, status_code=201)
def create_challenge_run(payload: ChallengeRunCreate, db: Session = Depends(get_db)):
    challenge = ChallengeRun()
    _apply(challenge, payload)
    db.add(challenge)
    db.commit()
    db.refresh(challenge)
    return _to_out(db, challenge)


@router.patch("/challenge-runs/{challenge_id}", response_model=AdminChallengeRunOut)
def update_challenge_run(
    challenge_id: uuid.UUID, payload: ChallengeRunUpdate, db: Session = Depends(get_db)
):
    challenge = _load_or_404(db, challenge_id)
    _apply(challenge, payload)
    db.commit()
    db.refresh(challenge)
    return _to_out(db, challenge)


@router.get(
    "/challenge-runs/{challenge_id}/applications", response_model=AdminApplicationListOut
)
def list_applications(challenge_id: uuid.UUID, db: Session = Depends(get_db)):
    """신청자 목록(신청순). 앱 계정의 닉네임·이메일을 같이 준다.

    user_id는 users.id의 FK가 아니라 토큰 sub 문자열이라 캐스트해서 outer join한다
    (탈퇴해 행이 없으면 닉네임·이메일은 None). form으로 answers 항목 순서를 알려준다.
    """
    _load_or_404(db, challenge_id)
    rows = db.execute(
        select(ChallengeRunApplication, User.nickname, User.email)
        .outerjoin(User, cast(User.id, String) == ChallengeRunApplication.user_id)
        .where(ChallengeRunApplication.challenge_run_id == challenge_id)
        .order_by(ChallengeRunApplication.created_at)
    ).all()
    return {
        "form": FORM.to_out(),
        "applications": [
            {
                "id": a.id,
                "user_id": a.user_id,
                "nickname": nickname,
                "email": email,
                "answers": a.answers,
                "agreements": a.agreements,
                "expires_at": a.expires_at,
                "created_at": a.created_at,
            }
            for a, nickname, email in rows
        ],
    }


@router.get(
    "/challenge-runs/{challenge_id}/stamps", response_model=list[AdminChallengeStampOut]
)
def list_stamps(challenge_id: uuid.UUID, db: Session = Depends(get_db)):
    """챌린지 스탬프 전부(러닝 시각순). week가 None이면 운영자의 오픈 전 미리보기 스탬프다.

    응모 추첨 대상은 회차별로 per_week개를 모은 사람이다 — 운영툴이 이 목록으로 센다.
    """
    challenge = _load_or_404(db, challenge_id)
    rules = challenge_stamps.rules_of(challenge)
    starts = (
        {
            p.starts_at: p.index + 1
            for p in challenge_stamps.schedule(
                challenge, rules, now=challenge.starts_at, preview=False
            )
        }
        if rules is not None
        else {}
    )
    rows = db.execute(
        select(ChallengeStamp, User.nickname, User.email)
        .outerjoin(User, cast(User.id, String) == ChallengeStamp.user_id)
        .where(ChallengeStamp.challenge_run_id == challenge_id)
        .order_by(ChallengeStamp.run_started_at)
    ).all()
    return [
        {
            "id": s.id,
            "user_id": s.user_id,
            "nickname": nickname,
            "email": email,
            "source": s.source,
            "run_id": s.run_id,
            "url": s.url,
            "run_started_at": s.run_started_at,
            "run_date": s.run_date,
            "period_starts_at": s.period_starts_at,
            "week": starts.get(s.period_starts_at),
            "distance_meters": s.distance_meters,
            "created_at": s.created_at,
        }
        for s, nickname, email in rows
    ]
