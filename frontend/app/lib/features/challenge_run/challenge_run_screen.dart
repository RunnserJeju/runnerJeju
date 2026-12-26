import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../services/service_locator.dart';
import '../../theme/app_theme.dart';
import '../../utils/transient_messenger.dart';
import 'challenge_board.dart';
import 'challenge_certify_sheet.dart';
import 'challenge_run.dart';
import 'challenge_run_apply_screen.dart';

/// 챌린지런 화면. 커뮤니티 배너(app:challenge-run/{id})로 들어온다.
///
/// 소개, 진행판(서버가 보여줄 때) 또는 오픈 예정 안내, '러닝 인증하기', 신청 버튼, 신청 뒤 구매 링크.
/// 진행판은 오픈 뒤 모두에게, 그 전에는 운영자 계정에만 서버가 내려준다.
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

  Future<void> _certify(ChallengeRun challenge) async {
    final updated = await showChallengeCertifySheet(context, challenge);
    if (updated == null || !mounted) return;
    setState(() => _challenge = updated);
    _messenger.show(context, '챌린지 스탬프를 받았어요.');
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
        if (challenge.board case final board?) ...[
          const SizedBox(height: 24),
          if (board.preview) ...[
            const _PreviewNotice(),
            const SizedBox(height: 10),
          ],
          ChallengeBoardView(board: board),
          if (!board.manualCertify) ...[
            const SizedBox(height: 10),
            const Text('지정 코스를 완주하면 스탬프가 자동으로 찍혀요.', style: AppText.bodySubtle),
          ] else if (challenge.applied) ...[
            const SizedBox(height: 12),
            FilledButton(
              onPressed: board.canCertify ? () => _certify(challenge) : null,
              child: Text(_certifyLabel(board)),
            ),
          ],
        ] else if (!challenge.isOpen) ...[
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
          // 진행판이 뜨면 신청 완료 안내는 뺀다 — 인증 버튼이 있으면 신청한 것이 드러난다.
          if (challenge.board == null) ...[
            const _AppliedBadge(),
            const SizedBox(height: 12),
          ],
          if (challenge.purchaseUrl case final url?) ...[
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

String _certifyLabel(ChallengeBoard board) {
  if (board.canCertify) return '러닝 인증하기';
  final week = board.currentWeek;
  if (week == null) return '인증 기간이 아니에요';
  if (week.completed) return '이번 주 스탬프를 모두 모았어요';
  return '러닝 인증하기';
}

/// 운영자의 오픈 전 미리보기 표시. 여기서 받은 스탬프는 실제 집계에 안 잡힌다.
class _PreviewNotice extends StatelessWidget {
  const _PreviewNotice();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: AppColors.tintAmber.withValues(alpha: 0.12),
        borderRadius: AppRadius.md,
      ),
      child: const Text(
        '운영자용 미리보기 입니다.',
        style: TextStyle(fontSize: 12, height: 1.4, color: AppColors.textBody),
      ),
    );
  }
}

/// 챌린지 시작 전 안내. 스탬프판 미리보기 그림을 어둡게 깔고 오픈 날짜를 얹는다.
///
/// 그림은 이번 챌린지(NESCL) 시안을 앱 에셋으로 넣어 둔 것이다. 오픈 뒤(운영자는 오픈 전에도)
/// 보이는 진행판은 서버가 내려주는 그림(rules.board_image_url)으로 그린다.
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
