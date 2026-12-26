"""챌린지런 — 앱용 조회·참가 신청 API. 운영툴은 app.admin.challenge_runs에 있다.

신청 폼은 챌린지마다 고른 항목(challenge_runs.form, 비면 공용 기본 항목)이다. 러닝 인증(챌린지 스탬프)은
app.challenge_stamps가 판정하고, 여기서는 받고 돌려주기만 한다.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import challenge_stamps, external_run, forms
from app.db import get_db
from app.deps import current_user_id, current_user_is_admin
from app.models import ChallengeRun, ChallengeRunApplication, Run
from app.schemas import (
    ApplicationCreate,
    CertifiableRunOut,
    ChallengeCertificationCreate,
    ChallengeRunOut,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["challenge-runs"])

def form_of(challenge: ChallengeRun) -> forms.FormSpec:
    return forms.challenge_form(challenge.form)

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


def _to_out(
    db: Session, challenge: ChallengeRun, user_id: str, *, is_admin: bool, history: bool = False
) -> dict:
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
        "form": form_of(challenge).to_out(),
        "board": challenge_stamps.board(
            db,
            challenge,
            user_id,
            is_admin=is_admin,
            now=datetime.now(timezone.utc),
            history=history,
        ),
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
    return _to_out(db, challenge, user_id, is_admin=is_admin)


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
        form = form_of(challenge)
        answers = forms.validate_answers(form, payload.answers)
        agreements = forms.build_agreements(form, payload.agreements, now)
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

    return _to_out(db, challenge, user_id, is_admin=is_admin)


@router.get(
    "/challenge-runs/{challenge_id}/certifiable-runs", response_model=list[CertifiableRunOut]
)
def list_certifiable_runs(
    challenge_id: uuid.UUID,
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
    is_admin: bool = Depends(current_user_is_admin),
):
    """이번 회차에 신청 뒤 달린 내 앱 기록(최근순)과 각각 인증할 수 있는지."""
    challenge = _load_visible_or_404(db, challenge_id, is_admin=is_admin)
    return challenge_stamps.certifiable_runs(
        db, challenge, user_id, is_admin=is_admin, now=datetime.now(timezone.utc)
    )


@router.post(
    "/challenge-runs/{challenge_id}/certifications",
    response_model=ChallengeRunOut,
    status_code=201,
)
def certify(
    challenge_id: uuid.UUID,
    payload: ChallengeCertificationCreate,
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
    is_admin: bool = Depends(current_user_is_admin),
):
    """러닝 인증 — 앱 기록이나 가민·순토 링크로 챌린지 스탬프 하나. 통과하면 진행판이 바뀐 챌린지를 돌려준다.

    거절은 detail에 사용자에게 보여줄 문구를 담는다(규칙에 안 맞으면 422, 이미 했거나 다 모았으면 409).
    """
    challenge = _load_visible_or_404(db, challenge_id, is_admin=is_admin)
    now = datetime.now(timezone.utc)
    rules = challenge_stamps.rules_of(challenge)
    if rules is not None and rules.type != challenge_stamps.DISTANCE:
        # 링크를 받아 오기 전에 거른다(코스형은 완주 때 자동으로 찍힌다).
        raise HTTPException(status_code=409, detail="코스를 완주하면 스탬프가 자동으로 찍혀요.")
    try:
        if payload.run_id is not None:
            run = db.get(Run, payload.run_id)
            if run is None or run.user_id != user_id:
                raise HTTPException(status_code=404, detail="러닝 기록을 찾을 수 없어요.")
            if challenge_stamps.run_used(db, challenge.id, run.id):
                raise HTTPException(status_code=409, detail="이미 인증한 기록이에요.")
            challenge_stamps.certify(
                db,
                challenge,
                user_id,
                challenge_stamps.Candidate(run.started_at, run.distance_meters),
                is_admin=is_admin,
                now=now,
                source="app",
                run_id=run.id,
            )
        else:
            url = (payload.url or "").strip()
            ref = external_run.parse_url(url)
            if ref is None:
                raise HTTPException(
                    status_code=422, detail="가민 또는 순토의 활동 링크를 넣어 주세요."
                )
            if challenge_stamps.activity_used(db, challenge.id, ref.source, ref.activity_id):
                raise HTTPException(status_code=409, detail="이미 인증한 링크예요.")
            try:
                activity = external_run.fetch(ref)
            except external_run.ExternalRunError as e:
                logger.warning(
                    "챌린지 링크 추출 실패 %s %s: %s", ref.source, ref.activity_id, e.message
                )
                raise HTTPException(status_code=422, detail=e.message) from None
            if activity.started_at is None or activity.distance_meters is None:
                raise HTTPException(
                    status_code=422, detail="활동의 시작 시각이나 거리를 읽지 못했어요."
                )
            challenge_stamps.certify(
                db,
                challenge,
                user_id,
                challenge_stamps.Candidate(activity.started_at, activity.distance_meters),
                is_admin=is_admin,
                now=now,
                source=ref.source,
                activity_id=ref.activity_id,
                url=url[:500],
            )
        db.commit()
    except challenge_stamps.CertifyError as e:
        db.rollback()
        raise HTTPException(status_code=e.status, detail=e.message) from None
    except IntegrityError:
        # 같은 기록·링크가 동시에 두 번 들어왔다(uq_challenge_stamp_run / _activity).
        db.rollback()
        raise HTTPException(status_code=409, detail="이미 인증한 기록이에요.") from None

    return _to_out(db, challenge, user_id, is_admin=is_admin)


@router.get("/challenge-runs/{challenge_id}/my-board", response_model=ChallengeRunOut)
def get_my_board(
    challenge_id: uuid.UUID,
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
    is_admin: bool = Depends(current_user_is_admin),
):
    """참가한 챌린지의 내 진행판(마이페이지 이벤트 참여 기록). 노출 기간과 상관없이 참가자만.
    인증 버튼은 꺼서 준다."""
    challenge = db.get(ChallengeRun, challenge_id)
    if challenge is None or not applied(db, challenge_id, user_id):
        raise HTTPException(status_code=404, detail="참가한 챌린지가 아니에요.")
    return _to_out(db, challenge, user_id, is_admin=is_admin, history=True)
