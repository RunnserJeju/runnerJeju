import 'package:flutter/material.dart';

import '../../models/application_form.dart';
import '../../services/service_locator.dart';
import '../../utils/transient_messenger.dart';
import '../../widgets/application_form.dart';
import 'challenge_run.dart';
import 'challenge_run_service.dart';

/// 챌린지런 참가 신청. 공용 신청 폼으로 받고, 저장되면 구매 링크가 담긴 챌린지를 들고 돌아간다.
class ChallengeRunApplyScreen extends StatefulWidget {
  const ChallengeRunApplyScreen({super.key, required this.challenge});

  final ChallengeRun challenge;

  @override
  State<ChallengeRunApplyScreen> createState() =>
      _ChallengeRunApplyScreenState();
}

class _ChallengeRunApplyScreenState extends State<ChallengeRunApplyScreen> {
  late ChallengeRun _challenge = widget.challenge;
  final _messenger = TransientMessenger();

  ChallengeRunService get _service => Services.instance.challengeRun;

  Future<void> _submit(ApplicationSubmission submission) async {
    try {
      final saved = await _service.apply(_challenge.id, submission);
      if (mounted) Navigator.of(context).pop(saved);
    } on ApplicationConflictException catch (e) {
      // 이미 신청했거나 동의 문구가 바뀌었다. 다시 받아 맞춘다.
      if (mounted) _messenger.show(context, e.message);
      await _reload();
    } catch (e) {
      if (mounted) _messenger.show(context, e.toString());
    }
  }

  Future<void> _reload() async {
    final ChallengeRun? fresh;
    try {
      fresh = await _service.load(_challenge.id);
    } catch (_) {
      return;
    }
    if (!mounted) return;
    if (fresh == null) {
      Navigator.of(context).pop();
    } else if (fresh.applied) {
      Navigator.of(context).pop(fresh);
    } else {
      setState(() => _challenge = fresh!);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('참가 신청')),
      body: ApplicationFormView(spec: _challenge.form, onSubmit: _submit),
    );
  }
}
