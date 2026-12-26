/// 공용 신청 폼 정보. 서버 app/forms.FormSpec.to_out()과 같다.
///
/// 어떤 항목을 받을지([fields])와 동의 문구([consents])는 서버가 정하고, 항목별 입력 칸은
/// 앱 공용 폼 위젯(widgets/application_form.dart)이 키로 그린다.
class ApplicationFormSpec {
  const ApplicationFormSpec({
    required this.fields,
    required this.consents,
    this.regions = const [],
    this.labels = const {},
  });

  /// 입력 항목 키(name, phone, gender, age, region …). 이 순서로 그린다.
  final List<String> fields;
  final List<FormConsent> consents;

  /// 운영자가 직접 만든 질문의 라벨(키 → 라벨). 자유 입력 칸으로 그린다.
  final Map<String, String> labels;

  /// 지역 선택지(region 항목을 받을 때만). 서버 app/forms.REGIONS와 같다.
  final List<RegionOption> regions;

  factory ApplicationFormSpec.fromJson(Map<String, dynamic> json) =>
      ApplicationFormSpec(
        fields: [
          for (final field in (json['fields'] as List? ?? const []))
            field as String,
        ],
        consents: [
          for (final consent in (json['consents'] as List? ?? const []))
            FormConsent.fromJson(consent as Map<String, dynamic>),
        ],
        labels: {
          for (final entry in ((json['labels'] as Map?) ?? const {}).entries)
            entry.key as String: entry.value as String,
        },
        regions: [
          for (final region
              in ((json['options'] as Map?)?['region'] as List? ?? const []))
            RegionOption.fromJson(region as Map<String, dynamic>),
        ],
      );
}

/// 시·도 하나와 그 아래 시·군. [children]이 비어 있으면(특별시·광역시) 시·도까지만 고른다.
class RegionOption {
  const RegionOption({required this.name, required this.children});

  final String name;
  final List<String> children;

  factory RegionOption.fromJson(Map<String, dynamic> json) => RegionOption(
    name: json['name'] as String,
    children: [
      for (final child in (json['children'] as List? ?? const []))
        child as String,
    ],
  );
}

/// 동의 항목 하나. 신청할 때 본 [version]을 함께 보낸다 — 그새 문구가 바뀌었으면 서버가 409로
/// 거절하고, 앱은 새 문구를 다시 받아 동의받는다.
class FormConsent {
  const FormConsent({
    required this.key,
    required this.version,
    required this.title,
    required this.text,
    required this.required,
  });

  final String key;
  final int version;
  final String title;
  final String text;
  final bool required;

  factory FormConsent.fromJson(Map<String, dynamic> json) => FormConsent(
    key: json['key'] as String,
    version: json['version'] as int,
    title: json['title'] as String,
    text: json['text'] as String,
    required: json['required'] as bool? ?? true,
  );
}

/// 폼 제출 값. 서버 ApplicationCreate와 같다.
class ApplicationSubmission {
  const ApplicationSubmission({
    required this.answers,
    required this.agreements,
  });

  /// 항목 키 → 값(문자열 또는 정수).
  final Map<String, Object> answers;

  /// 동의 키 → 본 버전. 동의한 것만 담는다.
  final Map<String, int> agreements;

  Map<String, dynamic> toJson() => {
    'answers': answers,
    'agreements': agreements,
  };
}
