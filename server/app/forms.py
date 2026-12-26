"""공용 신청 폼 — 기본 입력 항목과 동의 항목의 정의·검증.

신청을 받는 기능(지금은 챌린지런)은 쓸 항목과 동의를 골라 FormSpec 하나를 만들고,
신청이 오면 validate_answers / build_agreements로 저장할 값을 만든다. 저장은 기능별
테이블이 한다(answers, agreements JSONB — models.ChallengeRunApplication 참고).

- 입력 항목(FIELDS)은 키로 고른다. 라벨·입력 칸은 앱 공용 폼 위젯에 있고, 서버는 키와
  검증 규칙만 안다. 선택지가 긴 항목(지역)은 서버가 목록을 내려준다(FIELD_OPTIONS).
  키를 바꾸면 앱과 이미 쌓인 answers가 같이 깨진다.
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


# 지역 선택지. 시·도 → 시·군. 특별시·광역시·세종은 시·도까지만 받고(시·군 목록이 비어 있다),
# 도는 시·군까지 받는다. 제주는 제주시·서귀포시로 나눈다. 사용자 대부분이 제주라 맨 앞에 둔다.
# 앱은 이 목록을 폼 정보(options.region)로 받아 그린다 — 행정구역이 바뀌면 여기만 고친다.
REGIONS: dict[str, tuple[str, ...]] = {
    "제주특별자치도": ("제주시", "서귀포시"),
    "서울특별시": (),
    "부산광역시": (),
    "대구광역시": (),
    "인천광역시": (),
    "광주광역시": (),
    "대전광역시": (),
    "울산광역시": (),
    "세종특별자치시": (),
    "경기도": (
        "수원시", "고양시", "용인시", "성남시", "부천시", "화성시", "안산시", "남양주시",
        "안양시", "평택시", "시흥시", "파주시", "의정부시", "김포시", "광주시", "광명시",
        "군포시", "하남시", "오산시", "양주시", "이천시", "구리시", "안성시", "포천시",
        "의왕시", "양평군", "여주시", "동두천시", "가평군", "과천시", "연천군",
    ),
    "강원특별자치도": (
        "춘천시", "원주시", "강릉시", "동해시", "태백시", "속초시", "삼척시", "홍천군",
        "횡성군", "영월군", "평창군", "정선군", "철원군", "화천군", "양구군", "인제군",
        "고성군", "양양군",
    ),
    "충청북도": (
        "청주시", "충주시", "제천시", "보은군", "옥천군", "영동군", "증평군", "진천군",
        "괴산군", "음성군", "단양군",
    ),
    "충청남도": (
        "천안시", "공주시", "보령시", "아산시", "서산시", "논산시", "계룡시", "당진시",
        "금산군", "부여군", "서천군", "청양군", "홍성군", "예산군", "태안군",
    ),
    "전북특별자치도": (
        "전주시", "군산시", "익산시", "정읍시", "남원시", "김제시", "완주군", "진안군",
        "무주군", "장수군", "임실군", "순창군", "고창군", "부안군",
    ),
    "전라남도": (
        "목포시", "여수시", "순천시", "나주시", "광양시", "담양군", "곡성군", "구례군",
        "고흥군", "보성군", "화순군", "장흥군", "강진군", "해남군", "영암군", "무안군",
        "함평군", "영광군", "장성군", "완도군", "진도군", "신안군",
    ),
    "경상북도": (
        "포항시", "경주시", "김천시", "안동시", "구미시", "영주시", "영천시", "상주시",
        "문경시", "경산시", "의성군", "청송군", "영양군", "영덕군", "청도군", "고령군",
        "성주군", "칠곡군", "예천군", "봉화군", "울진군", "울릉군",
    ),
    "경상남도": (
        "창원시", "진주시", "통영시", "사천시", "김해시", "밀양시", "거제시", "양산시",
        "의령군", "함안군", "창녕군", "고성군", "남해군", "하동군", "산청군", "함양군",
        "거창군", "합천군",
    ),
}


def _region(value: object) -> str:
    """'서울특별시'처럼 시·도만, 또는 '경기도 화성시'처럼 시·도와 시·군을 띄어 쓴 값."""
    if isinstance(value, str):
        sido, _, sigungu = value.strip().partition(" ")
        children = REGIONS.get(sido)
        if children is not None and (sigungu in children if children else not sigungu):
            return value.strip()
    raise FormError("지역을 골라 주세요.")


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
    "region": (_region, "지역을 골라 주세요."),
}

# 서버가 선택지를 내려주는 항목. 앱은 이 목록대로 고르게 한다.
FIELD_OPTIONS: dict[str, object] = {
    "region": [{"name": sido, "children": list(children)} for sido, children in REGIONS.items()],
}


# --- 동의 ------------------------------------------------------------------


@dataclass(frozen=True)
class Consent:
    key: str
    version: int
    title: str
    text: str
    required: bool = True


# 운영자가 직접 만든 질문(자유 입력)의 키 접두사. 'custom_1'처럼 쓴다.
CUSTOM_PREFIX = "custom_"
CUSTOM_MAX_LENGTH = 200


@dataclass(frozen=True)
class FormSpec:
    """한 기능이 받는 신청 폼. fields는 FIELDS의 키 또는 직접 만든 질문 키(모두 필수),
    custom은 직접 만든 질문 키 → 라벨, consents는 받을 동의."""

    fields: tuple[str, ...]
    consents: tuple[Consent, ...]
    custom: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        custom = dict(self.custom)
        unknown = [key for key in self.fields if key not in FIELDS and key not in custom]
        if unknown:
            raise ValueError(f"정의되지 않은 입력 항목: {unknown}")

    def to_out(self) -> dict:
        """앱에 내려주는 폼 정보. 앱은 fields 순서대로 입력 칸을, consents를 동의 칸으로 그린다.
        labels는 직접 만든 질문의 라벨(기본 항목 라벨은 앱에 있다)."""
        return {
            "fields": list(self.fields),
            "labels": dict(self.custom),
            # 이 폼이 쓰는 항목 중 선택지를 서버가 정하는 것만.
            "options": {key: FIELD_OPTIONS[key] for key in self.fields if key in FIELD_OPTIONS},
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
    custom = dict(spec.custom)
    for key in spec.fields:
        value = answers.get(key)
        if key in custom:
            if not isinstance(value, str) or not value.strip():
                raise FormError(f"{custom[key]}을(를) 입력해 주세요.")
            if len(value.strip()) > CUSTOM_MAX_LENGTH:
                raise FormError(f"{custom[key]}은(는) {CUSTOM_MAX_LENGTH}자 이하로 입력해 주세요.")
            result[key] = value.strip()
            continue
        check, missing_message = FIELDS[key]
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

# 챌린지 폼 설정(challenge_runs.form)이 비었을 때 받는 항목. NESCL이 받던 그대로다.
CHALLENGE_RUN_FIELDS = ("name", "phone", "gender", "age", "region")
# 운영툴에서 고를 수 있는 기본 항목. 거주지(도민/도외)는 지역에 포함되는 개념이라 뺐다.
CHALLENGE_RUN_CHOICES = CHALLENGE_RUN_FIELDS

CHALLENGE_RUN_FORM = FormSpec(
    fields=CHALLENGE_RUN_FIELDS,
    consents=(
        Consent(
            key="privacy",
            version=1,
            title="개인정보 수집·이용 동의",
            text=(
                "챌린지런 운영(참가 확인, 혜택·경품 안내)을 위해 이름, 연락처, 성별, 나이, "
                "지역을 수집·이용합니다. 수집한 정보는 참가 신청일로부터 최대 1년 보관 후 "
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


def challenge_form(config: dict | None) -> FormSpec:
    """챌린지 하나의 신청 폼. config(challenge_runs.form)가 비면 기본 항목, 동의는 언제나 공용.

    config = {"fields": [키…], "custom": [{"key": "custom_1", "label": "티셔츠 사이즈"}, …]}
    """
    if not config:
        return CHALLENGE_RUN_FORM
    custom = tuple((c["key"], c["label"]) for c in config.get("custom") or [])
    return FormSpec(
        fields=tuple(config.get("fields") or ()),
        consents=CHALLENGE_RUN_FORM.consents,
        custom=custom,
    )
