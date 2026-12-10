"""커뮤니티 상단 배너 — 앱용 목록. 운영툴은 app.admin.community_banners에 있다."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user_id, current_user_is_admin
from app.models import CommunityBanner
from app.schemas import CommunityBannerOut

router = APIRouter(tags=["community-banners"])


def is_visible(banner: CommunityBanner, now: datetime, *, is_admin: bool) -> bool:
    """이벤트와 같은 노출 규칙에, 그릴 이미지가 있어야 한다는 조건이 더해진다."""
    if not banner.is_active or banner.image_url is None:
        return False
    if banner.visibility != "public" and not is_admin:
        return False
    if banner.starts_at is not None and banner.starts_at > now:
        return False
    if banner.ends_at is not None and banner.ends_at < now:
        return False
    return True


@router.get("/community-banners", response_model=list[CommunityBannerOut])
def list_community_banners(
    db: Session = Depends(get_db),
    user_id: str = Depends(current_user_id),
    is_admin: bool = Depends(current_user_is_admin),
):
    """지금 노출 중인 배너. sort_order 오름차순, 같으면 최신순. 소량이라 전부 읽어 거른다."""
    now = datetime.now(timezone.utc)
    banners = db.execute(
        select(CommunityBanner).order_by(
            CommunityBanner.sort_order, CommunityBanner.created_at.desc()
        )
    ).scalars()
    return [banner for banner in banners if is_visible(banner, now, is_admin=is_admin)]
