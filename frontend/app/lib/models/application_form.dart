/// 공용 신청 폼 정보. 서버 app/forms.FormSpec.to_out()과 같다.
///
/// 어떤 항목을 받을지([fields])와 동의 문구([consents])는 서버가 정하고, 항목별 입력 칸은
/// 앱 공용 폼 위젯(widgets/application_form.dart)이 키로 그린다.
class ApplicationFormSpec {
  const ApplicationFormSpec({required this.fields, required this.consents});

  /// 입력 항목 키(name, phone, gender, age, residence …). 이 순서로 그린다.
  final List<String> fields;
  final List<FormConsent> consents;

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
  const ApplicationSubmission({required this.answers, required this.agreements});

  /// 항목 키 → 값(문자열 또는 정수).
  final Map<String, Object> answers;

  /// 동의 키 → 본 버전. 동의한 것만 담는다.
  final Map<String, int> agreements;

  Map<String, dynamic> toJson() => {
    'answers': answers,
    'agreements': agreements,
  };
}
