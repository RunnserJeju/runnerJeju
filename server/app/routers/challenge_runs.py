"""챌린지런 — 앱용 조회·참가 신청 API. 운영툴은 app.admin.challenge_runs에 있다.

신청 폼은 공용 폼(app.forms.CHALLENGE_RUN_FORM)이다. 지금은 신청만 받고, 완주 판정·보상은
나중에 붙는다.
"""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import forms
from app.db import get_db
from app.deps import current_user_id, current_user_is_admin
from app.models import ChallengeRun, ChallengeRunApplication
from app.schemas import ApplicationCreate, ChallengeRunOut

router = APIRouter(tags=["challenge-runs"])

FORM = forms.CHALLENGE_RUN_FORM

# 신청 정보 보관 기간. 동의 문구(app.forms)와 같아야 한다. 지난 행은 운영자가 직접 지운다.
APPLICATION_RETENTION = timedelta(days=365)


def is_visible(challenge: ChallengeRun, now: datetime, *, is_admin: bool) -> bool:
    """앱에 보이는가. 꺼져 있거나 신청 시작 전·챌린지 종료 후면 안 보이고,
    visibility='admin'이면 운영자 계정에만 보인다."""
    if not challenge.is_active:
        return False
    if challenge.visibility != "public" and not is_admin:
        return False
    return challenge.apply_starts_at <= now < challenge.ends_at


def is_accepting(challenge: ChallengeRun, now: datetime) -> bool:
    """신청을 받는 중인가. 신청 마감이 비면 챌린지 종료까지 받는다. 노출 여부는 따로 본다."""
    closes_at = challenge.apply_ends_at or challenge.ends_at
    return challenge.apply_starts_at <= now < closes_at


def applied(db: Session, challenge_id: uuid.UUID, user_id: str) -> bool:
    return (
        db.execute(
            select(ChallengeRunApplication.id).where(
                ChallengeRunApplication.challenge_run_id == challenge_id,
                ChallengeRunApplication.user_id == user_id,
            )
        ).first()
        is not None
    )


def _to_out(db: Session, challenge: ChallengeRun, user_id: str) -> dict:
    has_applied = applied(db, challenge.id, user_id)
    return {
        "id": challenge.id,
        "title": challenge.title,
        "description": challenge.description,
        "apply_starts_at": challenge.apply_starts_at,
        "apply_ends_at": challenge.apply_ends_at,
        "starts_at": challenge.starts_at,
        "ends_at": challenge.ends_at,
        "applied": has_applied,
        "can_apply": is_accepting(challenge, datetime.now(timezone.utc)),
        # 신청한 사람만 받는 링크라 앱에서 숨기는 것으로는 부족하다 — 응답에서 뺀다.
        "purchase_url": challenge.purchase_url if has_applied else None,
        "form": FORM.to_out(),
    }


def _load_visible_or_404(
    db: Session, challenge_id: uuid.UUID, *, is_admin: bool
) -> ChallengeRun:
    challenge = db.get(ChallengeRun, challenge_id)
    if challenge is None or not is_visible(
        challenge, datetime.now(timezone.utc), is_admin=is_admin
    ):
        raise HTTPException(status_code=404, detail="진행 중인 챌린지가 아니에요.")
    return challenge


@router.get("/challenge-runs/{challenge_id}", response_model=ChallengeRunOut)
def get_challenge_run(
    challenge_id: uuid.UUID,
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
    is_admin: bool = Depends(current_user_is_admin),
):
    """챌린지 하나와 내 신청 여부, 신청 폼. 노출 중이 아니면 404."""
    challenge = _load_visible_or_404(db, challenge_id, is_admin=is_admin)
    return _to_out(db, challenge, user_id)


@router.post(
    "/challenge-runs/{challenge_id}/applications",
    response_model=ChallengeRunOut,
    status_code=201,
)
def apply(
    challenge_id: uuid.UUID,
    payload: ApplicationCreate,
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
    is_admin: bool = Depends(current_user_is_admin),
):
    """참가 신청. 노출 중인 챌린지만 받는다.

    - 이미 신청했거나 신청 기간이 끝났으면 409
    - 입력값·필수 동의가 틀리면 422
    - 앱이 보여준 동의 문구가 옛 버전이면 409 — 앱은 챌린지를 다시 받아 새 문구로 동의받는다
    """
    challenge = _load_visible_or_404(db, challenge_id, is_admin=is_admin)

    if applied(db, challenge.id, user_id):
        raise HTTPException(status_code=409, detail="이미 참가 신청을 했어요.")

    now = datetime.now(timezone.utc)
    if not is_accepting(challenge, now):
        raise HTTPException(status_code=409, detail="신청 기간이 끝났어요.")
    try:
        answers = forms.validate_answers(FORM, payload.answers)
        agreements = forms.build_agreements(FORM, payload.agreements, now)
    except forms.FormError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except forms.ConsentMismatch:
        raise HTTPException(
            status_code=409, detail="동의 내용이 바뀌었어요. 다시 확인해 주세요."
        ) from None

    db.add(
        ChallengeRunApplication(
            challenge_run_id=challenge.id,
            user_id=user_id,
            answers=answers,
            agreements=agreements,
            expires_at=now + APPLICATION_RETENTION,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        # 동시에 두 번 눌러 유일 조건에 걸린 경우.
        db.rollback()
        raise HTTPException(status_code=409, detail="이미 참가 신청을 했어요.") from None

    return _to_out(db, challenge, user_id)
