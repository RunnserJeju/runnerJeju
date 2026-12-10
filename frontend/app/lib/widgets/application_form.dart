import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../models/application_form.dart';
import '../theme/app_theme.dart';

/// 공용 신청 폼. 서버가 정한 항목([ApplicationFormSpec.fields])을 키별 입력 칸으로 그리고,
/// 동의 문구마다 체크 칸을 둔다. 필수 항목·필수 동의가 다 채워져야 제출 버튼이 켜진다.
///
/// 항목 키와 값 형식은 서버 app/forms.FIELDS와 같아야 한다. 모르는 키(새 항목을 모르는
/// 옛 앱)는 글자 입력 칸으로 그린다.
///
/// 제출 실패 안내는 [onSubmit]을 넘긴 쪽이 맡는다. 이 위젯은 제출 중 표시만 한다.
class ApplicationFormView extends StatefulWidget {
  const ApplicationFormView({
    super.key,
    required this.spec,
    required this.onSubmit,
    this.submitLabel = '신청하기',
  });

  final ApplicationFormSpec spec;
  final Future<void> Function(ApplicationSubmission submission) onSubmit;
  final String submitLabel;

  @override
  State<ApplicationFormView> createState() => _ApplicationFormViewState();
}

/// 고르는 항목의 선택지. 값은 서버로 가는 문자열이다.
const _choices = <String, List<(String, String)>>{
  'gender': [('male', '남'), ('female', '여')],
  'residence': [('jeju', '도민'), ('non_jeju', '도외')],
};

const _labels = <String, String>{
  'name': '이름',
  'phone': '연락처',
  'gender': '성별',
  'age': '나이',
  'residence': '거주지',
};

class _ApplicationFormViewState extends State<ApplicationFormView> {
  final _formKey = GlobalKey<FormState>();
  final Map<String, TextEditingController> _text = {};
  final Map<String, String> _chosen = {};
  final Set<String> _agreed = {};
  bool _submitting = false;

  @override
  void didUpdateWidget(covariant ApplicationFormView old) {
    super.didUpdateWidget(old);
    // 동의 문구가 바뀌어 폼을 다시 받았으면 예전 동의는 무효다.
    if (!identical(old.spec, widget.spec)) _agreed.clear();
  }

  @override
  void dispose() {
    for (final controller in _text.values) {
      controller.dispose();
    }
    super.dispose();
  }

  TextEditingController _controller(String key) =>
      _text.putIfAbsent(key, TextEditingController.new);

  bool get _canSubmit =>
      !_submitting &&
      widget.spec.fields
          .where(_choices.containsKey)
          .every(_chosen.containsKey) &&
      widget.spec.consents
          .where((c) => c.required)
          .every((c) => _agreed.contains(c.key));

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate() || !_canSubmit) return;
    final answers = <String, Object>{};
    for (final key in widget.spec.fields) {
      if (_choices.containsKey(key)) {
        answers[key] = _chosen[key]!;
      } else if (key == 'age') {
        answers[key] = int.parse(_controller(key).text);
      } else {
        answers[key] = _controller(key).text.trim();
      }
    }
    setState(() => _submitting = true);
    try {
      await widget.onSubmit(
        ApplicationSubmission(
          answers: answers,
          agreements: {
            for (final consent in widget.spec.consents)
              if (_agreed.contains(consent.key)) consent.key: consent.version,
          },
        ),
      );
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Form(
      key: _formKey,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
        children: [
          for (final key in widget.spec.fields) ...[
            _label(_labels[key] ?? key),
            _field(key),
          ],
          for (final consent in widget.spec.consents) ...[
            const SizedBox(height: 24),
            _consentText(consent.text),
            CheckboxListTile(
              value: _agreed.contains(consent.key),
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              title: Text(
                '${consent.title}에 동의합니다 ${consent.required ? '(필수)' : '(선택)'}',
                style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
              ),
              onChanged: (v) => setState(
                () => v == true
                    ? _agreed.add(consent.key)
                    : _agreed.remove(consent.key),
              ),
            ),
          ],
          const SizedBox(height: 12),
          FilledButton(
            onPressed: _canSubmit ? _submit : null,
            child: _submitting
                ? const SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(strokeWidth: 2.5),
                  )
                : Text(widget.submitLabel),
          ),
        ],
      ),
    );
  }

  Widget _field(String key) {
    if (_choices[key] case final options?) {
      return SegmentedButton<String>(
        emptySelectionAllowed: true,
        showSelectedIcon: false,
        segments: [
          for (final (value, label) in options)
            ButtonSegment(value: value, label: Text(label)),
        ],
        selected: {?_chosen[key]},
        onSelectionChanged: (v) => setState(
          () => v.isEmpty ? _chosen.remove(key) : _chosen[key] = v.first,
        ),
      );
    }
    switch (key) {
      case 'phone':
        return TextFormField(
          controller: _controller(key),
          keyboardType: TextInputType.phone,
          textInputAction: TextInputAction.next,
          decoration: const InputDecoration(hintText: '010-0000-0000'),
          validator: (v) {
            final digits = (v ?? '').replaceAll(RegExp(r'\D'), '');
            return digits.length < 9 || digits.length > 11
                ? '연락처를 확인해 주세요.'
                : null;
          },
        );
      case 'age':
        return TextFormField(
          controller: _controller(key),
          keyboardType: TextInputType.number,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly],
          decoration: const InputDecoration(suffixText: '세'),
          validator: (v) {
            final age = int.tryParse(v ?? '');
            return age == null || age < 1 || age > 120 ? '나이를 확인해 주세요.' : null;
          },
        );
      default:
        // name과 모르는 키. 이름은 서버 상한(50자)에 맞춘다.
        return TextFormField(
          controller: _controller(key),
          maxLength: key == 'name' ? 50 : 200,
          textInputAction: TextInputAction.next,
          decoration: const InputDecoration(counterText: ''),
          validator: (v) => (v ?? '').trim().isEmpty
              ? (key == 'name' ? '이름을 입력해 주세요.' : '${_labels[key] ?? key}을(를) 입력해 주세요.')
              : null,
        );
    }
  }

  Widget _consentText(String text) => Container(
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(color: AppColors.paper, borderRadius: AppRadius.md),
    child: Text(
      text,
      style: const TextStyle(fontSize: 12, height: 1.5, color: AppColors.textBody),
    ),
  );

  Widget _label(String text) => Padding(
    padding: const EdgeInsets.only(top: 18, bottom: 8),
    child: Text(text, style: AppText.label),
  );
}
