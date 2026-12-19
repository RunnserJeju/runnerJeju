import 'package:flutter/material.dart';

import '../../exceptions/app_exception.dart';
import '../../models/user_log.dart';
import '../../services/service_locator.dart';
import '../../services/user_log_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import 'challenge_run.dart';

/// '러닝 인증하기' 시트. 앱 기록을 고르거나 가민·순토 링크를 넣어 챌린지 스탬프를 받는다.
/// 통과하면 진행판이 바뀐 챌린지를 돌려주며 닫힌다(그냥 닫으면 null).
///
/// 판정은 전부 서버가 한다. 앱 기록 목록도 서버가 인증할 수 있는지와 이유를 붙여 준다.
Future<ChallengeRun?> showChallengeCertifySheet(
  BuildContext context,
  ChallengeRun challenge,
) {
  return showModalBottomSheet<ChallengeRun>(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppColors.paper,
    builder: (_) => _CertifySheet(challenge: challenge),
  );
}

enum _Mode { app, link }

class _CertifySheet extends StatefulWidget {
  const _CertifySheet({required this.challenge});

  final ChallengeRun challenge;

  @override
  State<_CertifySheet> createState() => _CertifySheetState();
}

class _CertifySheetState extends State<_CertifySheet> {
  _Mode _mode = _Mode.app;
  late Future<List<CertifiableRun>> _runs = _loadRuns();
  final _url = TextEditingController();

  /// 인증 요청 중인 기록 id(링크면 'link'). 그동안 다른 버튼을 막는다.
  String? _submitting;
  String? _error;

  Future<List<CertifiableRun>> _loadRuns() =>
      Services.instance.challengeRun.loadCertifiableRuns(widget.challenge.id);

  @override
  void dispose() {
    _url.dispose();
    super.dispose();
  }

  Future<void> _certify({String? runId, String? url}) async {
    FocusScope.of(context).unfocus();
    setState(() {
      _submitting = runId ?? 'link';
      _error = null;
    });
    final detail = {
      LogKeys.challengeId: widget.challenge.id,
      LogKeys.source: runId != null ? 'app' : 'link',
      LogKeys.runId: ?runId,
      LogKeys.url: ?url,
    };
    try {
      final updated = await Services.instance.challengeRun.certify(
        widget.challenge.id,
        runId: runId,
        url: url,
      );
      writeLog(LogName.challengeCertify, detail: detail);
      if (mounted) Navigator.of(context).pop(updated);
    } on AppException catch (e) {
      writeLog(
        LogName.challengeCertifyFailed,
        detail: {...detail, LogKeys.error: e.message},
      );
      if (!mounted) return;
      setState(() {
        _submitting = null;
        _error = e.message;
        // 거절 사유가 바뀌었을 수 있다(그새 다른 기록으로 받음 등).
        if (runId != null) _runs = _loadRuns();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final board = widget.challenge.board;
    final week = board?.currentWeek;
    final km = (board?.minDistanceMeters ?? 5000) / 1000;

    return SafeArea(
      child: Padding(
        padding: EdgeInsets.fromLTRB(
          20,
          20,
          20,
          16 + MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxHeight: MediaQuery.sizeOf(context).height * 0.75,
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text('러닝 인증하기', style: AppText.sectionTitle),
              const SizedBox(height: 6),
              Text(
                [
                  if (week != null)
                    '이번 주(${week.startsAt.month}/${week.startsAt.day}~'
                        '${week.lastDay.month}/${week.lastDay.day})에',
                  '한 번에 ${km.toStringAsFixed(km % 1 == 0 ? 0 : 1)}km 이상 달린 기록을 인증해요.',
                ].join(' '),
                style: AppText.bodySubtle,
              ),
              const SizedBox(height: 14),
              SegmentedButton<_Mode>(
                segments: const [
                  ButtonSegment(value: _Mode.app, label: Text('앱 기록')),
                  ButtonSegment(value: _Mode.link, label: Text('가민·순토 링크')),
                ],
                selected: {_mode},
                showSelectedIcon: false,
                onSelectionChanged: _submitting != null
                    ? null
                    : (value) => setState(() {
                        _mode = value.first;
                        _error = null;
                      }),
              ),
              if (_error case final error?) ...[
                const SizedBox(height: 12),
                Text(
                  error,
                  style: const TextStyle(
                    color: AppColors.danger,
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
              const SizedBox(height: 12),
              Flexible(child: _mode == _Mode.app ? _runList() : _linkForm()),
            ],
          ),
        ),
      ),
    );
  }

  Widget _runList() {
    return FutureBuilder<List<CertifiableRun>>(
      future: _runs,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Padding(
            padding: EdgeInsets.all(24),
            child: Center(child: CircularProgressIndicator()),
          );
        }
        if (snapshot.hasError) {
          return _Empty(
            text: '기록을 불러오지 못했어요.',
            action: TextButton(
              onPressed: () => setState(() => _runs = _loadRuns()),
              child: const Text('다시 시도'),
            ),
          );
        }
        final runs = snapshot.data ?? const [];
        if (runs.isEmpty) {
          return const _Empty(text: '이번 주에 달린 앱 기록이 없어요.');
        }
        return ListView.separated(
          shrinkWrap: true,
          itemCount: runs.length,
          separatorBuilder: (_, _) => const SizedBox(height: 8),
          itemBuilder: (context, i) => _RunTile(
            run: runs[i],
            submitting: _submitting == runs[i].id,
            onCertify: _submitting == null
                ? () => _certify(runId: runs[i].id)
                : null,
          ),
        );
      },
    );
  }

  Widget _linkForm() {
    final busy = _submitting == 'link';
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          controller: _url,
          enabled: _submitting == null,
          keyboardType: TextInputType.url,
          textInputAction: TextInputAction.done,
          decoration: const InputDecoration(
            hintText: '가민·순토 활동 공유 링크를 붙여 넣어 주세요',
          ),
        ),
        const SizedBox(height: 6),
        const Text('활동을 공개로 설정해야 인증할 수 있어요.', style: AppText.smallSubtle),
        const SizedBox(height: 14),
        ListenableBuilder(
          listenable: _url,
          builder: (context, _) => FilledButton(
            onPressed: _submitting != null || _url.text.trim().isEmpty
                ? null
                : () => _certify(url: _url.text.trim()),
            child: busy
                ? const SizedBox.square(
                    dimension: 20,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Text('인증하기'),
          ),
        ),
      ],
    );
  }
}

class _RunTile extends StatelessWidget {
  const _RunTile({
    required this.run,
    required this.submitting,
    required this.onCertify,
  });

  final CertifiableRun run;
  final bool submitting;
  final VoidCallback? onCertify;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
      decoration: const BoxDecoration(
        color: Colors.white,
        borderRadius: AppRadius.md,
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  run.courseName ?? '자유 러닝',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: AppText.label,
                ),
                const SizedBox(height: 2),
                Text(
                  '${Formatters.dateTime(run.startedAt)} · '
                  '${Formatters.distanceKm(run.distanceMeters)}km',
                  style: AppText.smallSubtle,
                ),
                if (!run.certifiable && run.reason != null) ...[
                  const SizedBox(height: 2),
                  Text(
                    run.reason!,
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppColors.textSubtle,
                    ),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(width: 8),
          if (run.certifiable)
            FilledButton(
              onPressed: onCertify,
              style: FilledButton.styleFrom(
                minimumSize: const Size(0, 36),
                visualDensity: VisualDensity.compact,
                padding: const EdgeInsets.symmetric(horizontal: 14),
              ),
              child: submitting
                  ? const SizedBox.square(
                      dimension: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Text('인증'),
            ),
        ],
      ),
    );
  }
}

class _Empty extends StatelessWidget {
  const _Empty({required this.text, this.action});

  final String text;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 24),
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
