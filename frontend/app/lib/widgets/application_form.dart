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
///
/// 키보드: 모바일 Flutter 입력칸은 바깥을 눌러도 포커스를 놓지 않고, iOS 숫자 패드(연락처·
/// 나이)에는 완료 키가 없다. 그래서 빈 곳을 누르거나 스크롤하거나 다른 칸(성별·지역·동의·
/// 신청)을 누르면 이 위젯이 직접 키보드를 내린다.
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
  'region': '지역',
};

class _ApplicationFormViewState extends State<ApplicationFormView> {
  final _formKey = GlobalKey<FormState>();
  final Map<String, TextEditingController> _text = {};
  final Map<String, String> _chosen = {};

  /// 지역: 고른 시·도와 시·군. 시·군이 없는 시·도면 시·도만으로 완성이다.
  RegionOption? _sido;
  String? _sigungu;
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

  /// 직접 만든 질문은 서버가 준 라벨, 기본 항목은 앱 라벨.
  String _labelOf(String key) => widget.spec.labels[key] ?? _labels[key] ?? key;

  TextEditingController _controller(String key) =>
      _text.putIfAbsent(key, TextEditingController.new);

  /// 저장할 지역 값('서울특별시', '경기도 화성시'). 아직 다 고르지 않았으면 null.
  String? get _region {
    final sido = _sido;
    if (sido == null) return null;
    if (sido.children.isEmpty) return sido.name;
    final sigungu = _sigungu;
    return sigungu == null ? null : '${sido.name} $sigungu';
  }

  bool get _canSubmit =>
      !_submitting &&
      widget.spec.fields
          .where(_choices.containsKey)
          .every(_chosen.containsKey) &&
      (!widget.spec.fields.contains('region') || _region != null) &&
      widget.spec.consents
          .where((c) => c.required)
          .every((c) => _agreed.contains(c.key));

  /// 떠 있는 키보드를 내린다.
  void _hideKeyboard() => FocusManager.instance.primaryFocus?.unfocus();

  /// 글자를 입력하는 칸(키보드가 뜨는 칸) 중 마지막. 이 칸의 키보드 동작 키는 '완료'다.
  String? get _lastTypedField => widget.spec.fields.lastWhere(
    (key) => !_choices.containsKey(key) && key != 'region',
    orElse: () => '',
  );

  TextInputAction _actionFor(String key) =>
      key == _lastTypedField ? TextInputAction.done : TextInputAction.next;

  Future<void> _submit() async {
    _hideKeyboard();
    if (!_formKey.currentState!.validate() || !_canSubmit) return;
    final answers = <String, Object>{};
    for (final key in widget.spec.fields) {
      if (_choices.containsKey(key)) {
        answers[key] = _chosen[key]!;
      } else if (key == 'region') {
        answers[key] = _region!;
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
      // 빈 곳을 누르면 키보드를 내린다. 버튼·입력칸을 누른 건 그쪽이 먼저 받는다.
      child: GestureDetector(
        behavior: HitTestBehavior.translucent,
        onTap: _hideKeyboard,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
          keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
          children: [
            for (final key in widget.spec.fields) ...[
              _label(_labelOf(key)),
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
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                onChanged: (v) {
                  _hideKeyboard();
                  setState(
                    () => v == true
                        ? _agreed.add(consent.key)
                        : _agreed.remove(consent.key),
                  );
                },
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
        onSelectionChanged: (v) {
          _hideKeyboard();
          setState(
            () => v.isEmpty ? _chosen.remove(key) : _chosen[key] = v.first,
          );
        },
      );
    }
    switch (key) {
      case 'region':
        return _regionField();
      case 'phone':
        return TextFormField(
          controller: _controller(key),
          keyboardType: TextInputType.phone,
          textInputAction: _actionFor(key),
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
          textInputAction: _actionFor(key),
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
          textInputAction: _actionFor(key),
          decoration: const InputDecoration(counterText: ''),
          validator: (v) => (v ?? '').trim().isEmpty
              ? (key == 'name'
                    ? '이름을 입력해 주세요.'
                    : '${_labelOf(key)}을(를) 입력해 주세요.')
              : null,
        );
    }
  }

  /// 지역: 시·도를 고르고, 도면 시·군까지 고른다. 목록은 아래에서 올라오는 시트로 보여준다.
  Widget _regionField() {
    final sido = _sido;
    return Row(
      children: [
        Expanded(
          child: _PickerButton(
            text: sido?.name,
            hint: '시·도',
            onTap: () async {
              final picked = await _pick('시·도', [
                for (final region in widget.spec.regions) region.name,
              ]);
              if (picked == null || picked == sido?.name) return;
              setState(() {
                _sido = widget.spec.regions.firstWhere((r) => r.name == picked);
                _sigungu = null;
              });
            },
          ),
        ),
        if (sido != null && sido.children.isNotEmpty) ...[
          const SizedBox(width: 8),
          Expanded(
            child: _PickerButton(
              text: _sigungu,
              hint: '시·군',
              onTap: () async {
                final picked = await _pick('시·군', sido.children);
                if (picked != null) setState(() => _sigungu = picked);
              },
            ),
          ),
        ],
      ],
    );
  }

  Future<String?> _pick(String title, List<String> options) {
    // 키보드가 떠 있으면 시트가 그 위에 겹친다. 먼저 내린다.
    _hideKeyboard();
    return showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      builder: (sheetContext) => SafeArea(
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxHeight: MediaQuery.sizeOf(sheetContext).height * 0.6,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 8),
                child: Text(title, style: AppText.sectionTitle),
              ),
              Flexible(
                child: ListView(
                  shrinkWrap: true,
                  children: [
                    for (final option in options)
                      ListTile(
                        title: Text(option),
                        onTap: () => Navigator.of(sheetContext).pop(option),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _consentText(String text) => Container(
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: AppColors.paper,
      borderRadius: AppRadius.md,
    ),
    child: Text(
      text,
      style: const TextStyle(
        fontSize: 12,
        height: 1.5,
        color: AppColors.textBody,
      ),
    ),
  );

  Widget _label(String text) => Padding(
    padding: const EdgeInsets.only(top: 18, bottom: 8),
    child: Text(text, style: AppText.label),
  );
}

/// 지역 고르기 칸. 고른 값이 없으면 [hint]를 흐리게 보여준다.
class _PickerButton extends StatelessWidget {
  const _PickerButton({
    required this.text,
    required this.hint,
    required this.onTap,
  });

  final String? text;
  final String hint;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return OutlinedButton(
      onPressed: onTap,
      style: OutlinedButton.styleFrom(
        minimumSize: const Size.fromHeight(48),
        alignment: Alignment.centerLeft,
        padding: const EdgeInsets.symmetric(horizontal: 14),
      ),
      child: Row(
        children: [
          Expanded(
            child: Text(
              text ?? hint,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                color: text == null ? AppColors.textFaint : AppColors.ink,
                fontSize: 15,
              ),
            ),
          ),
          const Icon(Icons.expand_more, color: AppColors.iconSubtle),
        ],
      ),
    );
  }
}
