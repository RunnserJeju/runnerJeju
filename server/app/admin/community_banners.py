"""운영자 전용 커뮤니티 배너 API — 목록/등록/수정/삭제/순서 + 이미지. 앱 조회는
app.routers.community_banners에 있다. 이벤트 운영 API와 같은 구조다."""

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import storage
from app.admin.images import read_image_or_raise
from app.db import get_db
from app.models import CommunityBanner
from app.schemas import (
    AdminCommunityBannerOut,
    CommunityBannerCreate,
    CommunityBannerOrder,
    CommunityBannerUpdate,
)

router = APIRouter(tags=["community-banners"])


def _load_or_404(db: Session, banner_id: uuid.UUID) -> CommunityBanner:
    banner = db.get(CommunityBanner, banner_id)
    if banner is None:
        raise HTTPException(status_code=404, detail="배너를 찾을 수 없어요.")
    return banner


def _apply(banner: CommunityBanner, payload: CommunityBannerCreate) -> None:
    banner.title = payload.title
    banner.link_url = payload.link_url
    banner.starts_at = payload.starts_at
    banner.ends_at = payload.ends_at
    banner.is_active = payload.is_active
    banner.visibility = payload.visibility


@router.get("/community-banners", response_model=list[AdminCommunityBannerOut])
def list_banners(db: Session = Depends(get_db)):
    """전체 목록(숨김·예약·만료 포함). 정렬은 앱과 같다 — sort_order, 같으면 최신순."""
    return list(
        db.execute(
            select(CommunityBanner).order_by(
                CommunityBanner.sort_order, CommunityBanner.created_at.desc()
            )
        ).scalars()
    )


@router.put("/community-banners/order", response_model=list[AdminCommunityBannerOut])
def reorder_banners(payload: CommunityBannerOrder, db: Session = Depends(get_db)):
    """순서를 통째로 다시 매긴다. 전부를 받고, 그새 목록이 바뀌었으면 409(이벤트와 같다)."""
    ids = payload.ids
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=422, detail="같은 배너가 두 번 들어 있어요.")

    banners = {banner.id: banner for banner in db.execute(select(CommunityBanner)).scalars()}
    if set(ids) != set(banners):
        raise HTTPException(
            status_code=409,
            detail="그새 배너 목록이 바뀌었어요. 새로고침한 뒤 다시 정해 주세요.",
        )

    for order, banner_id in enumerate(ids):
        banners[banner_id].sort_order = order
    db.commit()

    return [banners[banner_id] for banner_id in ids]


@router.post("/community-banners", response_model=AdminCommunityBannerOut, status_code=201)
def create_banner(payload: CommunityBannerCreate, db: Session = Depends(get_db)):
    """배너를 등록한다. 맨 앞에 붙는다. 이미지를 올리기 전까지는 앱에 안 뜬다."""
    first = db.execute(select(func.min(CommunityBanner.sort_order))).scalar()
    banner = CommunityBanner(sort_order=(first if first is not None else 0) - 1)
    _apply(banner, payload)
    db.add(banner)
    db.commit()
    db.refresh(banner)
    return banner


@router.patch("/community-banners/{banner_id}", response_model=AdminCommunityBannerOut)
def update_banner(
    banner_id: uuid.UUID, payload: CommunityBannerUpdate, db: Session = Depends(get_db)
):
    banner = _load_or_404(db, banner_id)
    _apply(banner, payload)
    db.commit()
    db.refresh(banner)
    return banner


@router.delete("/community-banners/{banner_id}", status_code=204)
def delete_banner(banner_id: uuid.UUID, db: Session = Depends(get_db)):
    """삭제. 이미지 파일도 함께 지운다."""
    banner = _load_or_404(db, banner_id)
    image_url = banner.image_url
    db.delete(banner)
    db.commit()
    if image_url:
        storage.delete_image(image_url, bucket=storage.SUPABASE_STORAGE_BUCKET)


@router.put("/community-banners/{banner_id}/image", response_model=AdminCommunityBannerOut)
def set_banner_image(
    banner_id: uuid.UUID,
    file: UploadFile = File(..., description="배너 이미지 (jpg/png/webp)"),
    db: Session = Depends(get_db),
):
    """이미지를 올린다(교체 포함). 옛 파일은 새로 올린 뒤 지운다."""
    banner = _load_or_404(db, banner_id)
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

    old_url = banner.image_url
    banner.image_url = new_url
    db.commit()
    db.refresh(banner)

    if old_url:
        storage.delete_image(old_url, bucket=storage.SUPABASE_STORAGE_BUCKET)
    return banner


@router.delete("/community-banners/{banner_id}/image", response_model=AdminCommunityBannerOut)
def delete_banner_image(banner_id: uuid.UUID, db: Session = Depends(get_db)):
    banner = _load_or_404(db, banner_id)
    image_url = banner.image_url
    if image_url:
        banner.image_url = None
        db.commit()
        db.refresh(banner)
        storage.delete_image(image_url, bucket=storage.SUPABASE_STORAGE_BUCKET)
    return banner
