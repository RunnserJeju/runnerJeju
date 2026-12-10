import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../services/service_locator.dart';
import '../../theme/app_theme.dart';
import '../../utils/transient_messenger.dart';
import 'challenge_run.dart';
import 'challenge_run_apply_screen.dart';

/// 챌린지런 화면. 커뮤니티 배너(app:challenge-run/{id})로 들어온다.
///
/// 지금은 신청만 받는다 — 소개, 오픈 예정 안내, 신청 버튼, 신청 뒤 구매 링크.
/// 스탬프판 등 화면 구성은 신청 작업 뒤에 채운다.
class ChallengeRunScreen extends StatefulWidget {
  const ChallengeRunScreen({super.key, required this.challengeId});

  final String challengeId;

  @override
  State<ChallengeRunScreen> createState() => _ChallengeRunScreenState();
}

class _ChallengeRunScreenState extends State<ChallengeRunScreen> {
  ChallengeRun? _challenge;
  bool _loading = true;
  Object? _error;
  final _messenger = TransientMessenger();

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final challenge = await Services.instance.challengeRun.load(
        widget.challengeId,
      );
      if (mounted) setState(() => _challenge = challenge);
    } catch (e) {
      if (mounted) setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _apply(ChallengeRun challenge) async {
    final saved = await Navigator.of(context).push<ChallengeRun>(
      MaterialPageRoute(
        settings: const RouteSettings(name: 'challenge_run_apply'),
        builder: (_) => ChallengeRunApplyScreen(challenge: challenge),
      ),
    );
    if (!mounted) return;
    if (saved != null) {
      setState(() => _challenge = saved);
      _messenger.show(context, '참가 신청이 완료됐어요.');
    } else {
      // 신청 화면에서 기간이 끝났거나 문구가 바뀌었을 수 있다.
      _load();
    }
  }

  Future<void> _openPurchase(String url) async {
    final uri = Uri.tryParse(url);
    final opened =
        uri != null &&
        await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!opened && mounted) _messenger.show(context, '링크를 열지 못했어요.');
  }

  @override
  Widget build(BuildContext context) {
    final challenge = _challenge;
    return Scaffold(
      appBar: AppBar(title: Text(challenge?.title ?? '챌린지런')),
      body: _body(challenge),
    );
  }

  Widget _body(ChallengeRun? challenge) {
    if (_loading && challenge == null) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_error != null && challenge == null) {
      return _Message(
        text: '챌린지를 불러오지 못했어요.',
        action: TextButton(onPressed: _load, child: const Text('다시 시도')),
      );
    }
    if (challenge == null) {
      return const _Message(text: '진행 중인 챌린지가 아니에요.');
    }

    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 16, 20, 40),
      children: [
        // 제목은 상단바에 있다 — 본문에 다시 쓰지 않는다.
        if (challenge.description case final description?) ...[
          Text(
            description,
            style: const TextStyle(
              fontSize: 15,
              height: 1.5,
              color: AppColors.textBody,
            ),
          ),
        ],
        if (!challenge.isOpen) ...[
          const SizedBox(height: 24),
          _OpenNotice(startsAt: challenge.startsAt),
        ],
        const SizedBox(height: 32),
        if (!challenge.applied)
          FilledButton(
            onPressed: challenge.canApply ? () => _apply(challenge) : null,
            child: Text(challenge.canApply ? '참가 신청하기' : '신청이 마감되었습니다'),
          )
        else ...[
          const _AppliedBadge(),
          if (challenge.purchaseUrl case final url?) ...[
            const SizedBox(height: 12),
            FilledButton(
              onPressed: () => _openPurchase(url),
              child: const Text('네스클 시크릿 구매 링크'),
            ),
          ],
        ],
      ],
    );
  }
}

/// 챌린지 시작 전 안내. 스탬프판 미리보기 그림을 어둡게 깔고 오픈 날짜를 얹는다.
///
/// 그림은 이번 챌린지(NESCL) 시안을 앱 에셋으로 넣어 둔 임시본이다. 실제 스탬프판(배경·도장
/// 이미지를 데이터로 받아 앱이 칸을 그림)은 완주 판정과 함께 만든다.
class _OpenNotice extends StatelessWidget {
  const _OpenNotice({required this.startsAt});

  static const _previewAsset = 'assets/images/challenge_run_board_preview.png';

  final DateTime startsAt;

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: AppRadius.lg,
      child: Stack(
        alignment: Alignment.center,
        children: [
          Image.asset(_previewAsset, width: double.infinity, fit: BoxFit.cover),
          // 그림이 흐릿한 시안이라 음영을 짙게 둔다 — 무엇이 있는지만 보이면 된다.
          Positioned.fill(
            child: ColoredBox(color: Colors.black.withValues(alpha: 0.6)),
          ),
          Text(
            '${startsAt.month}월 ${startsAt.day}일 오픈 예정입니다',
            style: const TextStyle(
              color: Colors.white,
              fontSize: 18,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

class _AppliedBadge extends StatelessWidget {
  const _AppliedBadge();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 14),
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: AppColors.paper,
        borderRadius: AppRadius.md,
      ),
      child: const Text(
        '신청이 완료되었습니다',
        style: TextStyle(
          fontSize: 15,
          fontWeight: FontWeight.w700,
          color: AppColors.success,
        ),
      ),
    );
  }
}

class _Message extends StatelessWidget {
  const _Message({required this.text, this.action});

  final String text;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(text, style: AppText.bodySubtle),
          ?action,
        ],
      ),
    );
  }
}
