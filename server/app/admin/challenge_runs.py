"""운영자 전용 챌린지런 API — 목록/등록/수정(규칙 포함) + 진행판 그림 + 신청자 목록 +
참가자 현황(순위) + 챌린지 스탬프 목록·삭제.
앱 조회·신청·인증은 app.routers.challenge_runs에 있다.

삭제는 없다 — 신청(개인정보 기록)이 걸려 있을 수 있어 is_active로 끈다.
"""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import String, cast, func, select
from sqlalchemy.orm import Session

from app import challenge_stamps, storage
from app.admin.images import read_image_or_raise
from app.db import get_db
from app.models import ChallengeRun, ChallengeRunApplication, ChallengeStamp, Course, User
from app.routers.challenge_runs import form_of
from app.schemas import (
    AdminApplicationListOut,
    AdminChallengeParticipantOut,
    AdminChallengeRunOut,
    AdminChallengeStampOut,
    ChallengeBoardLayout,
    ChallengeRunCreate,
    ChallengeRunUpdate,
)

router = APIRouter(tags=["challenge-runs"])

# 업로드 종류 → rules 안의 키. 그림은 업로드 API만 바꾼다(설정 저장은 저장된 값을 지킨다).
_IMAGE_KEYS = {"board": "board_image_url", "stamp": "stamp_image_url"}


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
    # rules를 보낸 경우에만 바꾼다. 그림·칸 자리는 저장된 값을 지킨다(그림은 업로드 API가,
    # 칸 자리는 운영툴에 칸이 없어 비어 온다).
    if "form" in payload.model_fields_set:
        challenge.form = None if payload.form is None else payload.form.model_dump()
    if "rules" in payload.model_fields_set:
        if payload.rules is None:
            challenge.rules = None
        else:
            stored = challenge.rules or {}
            rules = payload.rules.model_dump(mode="json")
            rules.update({k: stored.get(k) for k in _IMAGE_KEYS.values()})
            if rules.get("board_layout") is None:
                rules["board_layout"] = stored.get("board_layout")
            challenge.rules = rules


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
    challenge = _load_or_404(db, challenge_id)
    rows = db.execute(
        select(ChallengeRunApplication, User.nickname, User.email)
        .outerjoin(User, cast(User.id, String) == ChallengeRunApplication.user_id)
        .where(ChallengeRunApplication.challenge_run_id == challenge_id)
        .order_by(ChallengeRunApplication.created_at)
    ).all()
    return {
        "form": form_of(challenge).to_out(),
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

    참가자별 집계·순위는 /participants가 맡는다.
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
        select(ChallengeStamp, User.nickname, User.email, Course.name)
        .outerjoin(User, cast(User.id, String) == ChallengeStamp.user_id)
        .outerjoin(Course, Course.id == ChallengeStamp.course_id)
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
            "course_name": course_name,
            "created_at": s.created_at,
        }
        for s, nickname, email, course_name in rows
    ]


@router.get(
    "/challenge-runs/{challenge_id}/participants",
    response_model=list[AdminChallengeParticipantOut],
)
def list_participants(challenge_id: uuid.UUID, db: Session = Depends(get_db)):
    """참가자(신청자) 진행 현황, 순위순 — 스탬프 수 → 인증 거리 합. 미리보기 스탬프는 뺀다."""
    return challenge_stamps.participants(db, _load_or_404(db, challenge_id))


@router.delete("/challenge-runs/{challenge_id}/stamps/{stamp_id}", status_code=204)
def delete_stamp(challenge_id: uuid.UUID, stamp_id: uuid.UUID, db: Session = Depends(get_db)):
    """스탬프 하나를 지운다(잘못 인증된 것, 오픈 전 테스트 스탬프 정리). 이미 준 목표 보상은 그대로."""
    stamp = db.get(ChallengeStamp, stamp_id)
    if stamp is None or stamp.challenge_run_id != challenge_id:
        raise HTTPException(status_code=404, detail="스탬프를 찾을 수 없어요.")
    db.delete(stamp)
    db.commit()


@router.put("/challenge-runs/{challenge_id}/images/{kind}", response_model=AdminChallengeRunOut)
def set_image(
    challenge_id: uuid.UUID,
    kind: Literal["board", "stamp"],
    file: UploadFile = File(..., description="진행판 배경(board) 또는 도장(stamp) 그림"),
    db: Session = Depends(get_db),
):
    """진행판 그림을 올린다(교체 포함). 규칙이 있는 챌린지만. 옛 파일은 새로 올린 뒤 지운다."""
    challenge = _load_or_404(db, challenge_id)
    if challenge.rules is None:
        raise HTTPException(status_code=409, detail="챌린지 규칙을 먼저 저장해 주세요.")
    content, extension = read_image_or_raise(file)
    try:
        new_url = storage.upload_image(
            content,
            content_type=file.content_type,
            extension=extension,
            bucket=storage.SUPABASE_STORAGE_BUCKET,
        )
    except storage.StorageUploadError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    key = _IMAGE_KEYS[kind]
    old_url = challenge.rules.get(key)
    # JSONB는 제자리 수정을 감지하지 못하므로 새 dict를 대입한다.
    challenge.rules = {**challenge.rules, key: new_url}
    db.commit()
    db.refresh(challenge)
    if old_url:
        storage.delete_image(old_url, bucket=storage.SUPABASE_STORAGE_BUCKET)
    return _to_out(db, challenge)


@router.delete(
    "/challenge-runs/{challenge_id}/images/{kind}", response_model=AdminChallengeRunOut
)
def delete_image(
    challenge_id: uuid.UUID, kind: Literal["board", "stamp"], db: Session = Depends(get_db)
):
    challenge = _load_or_404(db, challenge_id)
    key = _IMAGE_KEYS[kind]
    old_url = (challenge.rules or {}).get(key)
    if old_url:
        challenge.rules = {**challenge.rules, key: None}
        db.commit()
        db.refresh(challenge)
        storage.delete_image(old_url, bucket=storage.SUPABASE_STORAGE_BUCKET)
    return _to_out(db, challenge)


@router.put(
    "/challenge-runs/{challenge_id}/board-layout", response_model=AdminChallengeRunOut
)
def set_board_layout(
    challenge_id: uuid.UUID,
    payload: ChallengeBoardLayout | None = None,
    db: Session = Depends(get_db),
):
    """진행판 그림 위 칸 자리(운영툴 미리보기에서 맞춘 값). 비우면 기본값(NESCL 그림)으로 돌아간다."""
    challenge = _load_or_404(db, challenge_id)
    if challenge.rules is None:
        raise HTTPException(status_code=409, detail="챌린지 규칙을 먼저 저장해 주세요.")
    challenge.rules = {
        **challenge.rules,
        "board_layout": None if payload is None else payload.model_dump(),
    }
    db.commit()
    db.refresh(challenge)
    return _to_out(db, challenge)
