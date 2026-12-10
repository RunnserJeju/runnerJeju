"""공용 신청 폼 — 기본 입력 항목과 동의 항목의 정의·검증.

신청을 받는 기능(지금은 챌린지런)은 쓸 항목과 동의를 골라 FormSpec 하나를 만들고,
신청이 오면 validate_answers / build_agreements로 저장할 값을 만든다. 저장은 기능별
테이블이 한다(answers, agreements JSONB — models.ChallengeRunApplication 참고).

- 입력 항목(FIELDS)은 키로 고른다. 라벨·입력 칸은 앱 공용 폼 위젯에 있고, 서버는 키와
  검증 규칙만 안다. 키를 바꾸면 앱과 이미 쌓인 answers가 같이 깨진다.
- 동의(Consent)는 문구가 서버에 있고 앱은 받은 문구를 그대로 보여준다. 문구를 고치면
  version을 올린다 — 신청 행에 남은 version으로 그 사람이 어떤 문구에 동의했는지 안다.
  옛 문구를 보고 있던 앱이 보낸 신청은 ConsentMismatch로 거절해 새 문구를 다시 받게 한다.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime


class FormError(ValueError):
    """입력값이 규칙에 맞지 않는다. 메시지는 사용자에게 그대로 보인다(422)."""


class ConsentMismatch(Exception):
    """앱이 보여준 동의 문구가 지금 버전이 아니다(409). 앱은 폼을 다시 받아야 한다."""


# --- 입력 항목 -------------------------------------------------------------


def _name(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FormError("이름을 입력해 주세요.")
    value = value.strip()
    if len(value) > 50:
        raise FormError("이름은 50자 이하로 입력해 주세요.")
    return value


def _phone(value: object) -> str:
    # 숫자만 남겨 저장한다. 국내 휴대폰·일반 전화 길이(9~11자리)만 받는다(러닝위크와 같다).
    digits = "".join(ch for ch in value if ch.isdigit()) if isinstance(value, str) else ""
    if not 9 <= len(digits) <= 11:
        raise FormError("연락처를 확인해 주세요.")
    return digits


def _choice(*allowed: str, message: str) -> Callable[[object], str]:
    def check(value: object) -> str:
        if value not in allowed:
            raise FormError(message)
        return value  # type: ignore[return-value]

    return check


def _age(value: object) -> int:
    # bool은 int의 하위 타입이라 따로 막는다.
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 120:
        raise FormError("나이를 확인해 주세요.")
    return value


# 키 → (검증·정규화 함수, 비었을 때 메시지). 키는 앱 공용 폼 위젯의 항목 키와 같아야 한다.
FIELDS: dict[str, tuple[Callable[[object], object], str]] = {
    "name": (_name, "이름을 입력해 주세요."),
    "phone": (_phone, "연락처를 입력해 주세요."),
    "gender": (_choice("male", "female", message="성별을 골라 주세요."), "성별을 골라 주세요."),
    "age": (_age, "나이를 입력해 주세요."),
    "residence": (
        _choice("jeju", "non_jeju", message="거주지를 골라 주세요."),
        "거주지를 골라 주세요.",
    ),
}


# --- 동의 ------------------------------------------------------------------


@dataclass(frozen=True)
class Consent:
    key: str
    version: int
    title: str
    text: str
    required: bool = True


@dataclass(frozen=True)
class FormSpec:
    """한 기능이 받는 신청 폼. fields는 FIELDS의 키(모두 필수), consents는 받을 동의."""

    fields: tuple[str, ...]
    consents: tuple[Consent, ...]

    def __post_init__(self):
        unknown = [key for key in self.fields if key not in FIELDS]
        if unknown:
            raise ValueError(f"정의되지 않은 입력 항목: {unknown}")

    def to_out(self) -> dict:
        """앱에 내려주는 폼 정보. 앱은 fields 순서대로 입력 칸을, consents를 동의 칸으로 그린다."""
        return {
            "fields": list(self.fields),
            "consents": [
                {
                    "key": c.key,
                    "version": c.version,
                    "title": c.title,
                    "text": c.text,
                    "required": c.required,
                }
                for c in self.consents
            ],
        }


def validate_answers(spec: FormSpec, answers: dict) -> dict:
    """폼에 맞게 검증·정규화한 answers. 폼에 없는 키가 오거나 값이 틀리면 FormError."""
    extra = set(answers) - set(spec.fields)
    if extra:
        raise FormError("받지 않는 항목이 들어 있어요.")
    result = {}
    for key in spec.fields:
        check, missing_message = FIELDS[key]
        value = answers.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise FormError(missing_message)
        result[key] = check(value)
    return result


def build_agreements(spec: FormSpec, agreed: dict[str, int], now: datetime) -> dict:
    """앱이 보낸 {동의 키: 본 버전}으로 저장할 agreements를 만든다.

    필수 동의가 빠졌으면 FormError, 앱이 본 버전이 지금과 다르면 ConsentMismatch.
    폼에 없는 동의 키는 무시한다.
    """
    result = {}
    for consent in spec.consents:
        version = agreed.get(consent.key)
        if version is None:
            if consent.required:
                raise FormError(f"{consent.title}에 동의해야 신청할 수 있어요.")
            continue
        if version != consent.version:
            raise ConsentMismatch(consent.key)
        result[consent.key] = {"version": consent.version, "agreed_at": now.isoformat()}
    return result


# --- 기능별 폼 ---------------------------------------------------------------

BASIC_FIELDS = ("name", "phone", "gender", "age", "residence")

CHALLENGE_RUN_FORM = FormSpec(
    fields=BASIC_FIELDS,
    consents=(
        Consent(
            key="privacy",
            version=1,
            title="개인정보 수집·이용 동의",
            text=(
                "챌린지런 운영(참가 확인, 혜택·경품 안내)을 위해 이름, 연락처, 성별, 나이, "
                "거주지를 수집·이용합니다. 수집한 정보는 참가 신청일로부터 최대 1년 보관 후 "
                "폐기합니다. 동의하지 않을 수 있으며, 동의하지 않으면 챌린지런에 참가할 수 "
                "없습니다."
            ),
        ),
        Consent(
            key="location",
            version=1,
            title="위치정보 수집·이용 동의",
            text=(
                "챌린지런 기록 확인(달린 거리·경로 확인, 완주 판정)을 위해 러닝 중 위치정보를 "
                "수집·이용합니다. 위치정보는 러닝 기록과 함께 보관되며 회원 탈퇴 시 "
                "파기합니다. 동의하지 않을 수 있으며, 동의하지 않으면 챌린지런에 참가할 수 "
                "없습니다."
            ),
        ),
    ),
)
