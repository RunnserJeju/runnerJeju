import 'package:flutter/material.dart';

import '../../services/service_locator.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../utils/transient_messenger.dart';
import '../../widgets/async_view.dart';
import '../challenge_run/challenge_board.dart';
import '../challenge_run/challenge_run.dart';
import '../running_week/running_week.dart';
import '../running_week/running_week_banner.dart';
import '../running_week/running_week_screen.dart';
import 'event_history.dart';

/// 마이페이지 '이벤트 참여 기록'. 참가한 이벤트를 최근 순으로, 누르면 종류별 상세.
class EventHistoryScreen extends StatefulWidget {
  const EventHistoryScreen({super.key, required this.onOpenCourse});

  /// 진행 중인 러닝위크 빙고 칸에서 코스로 보낼 때.
  final ValueChanged<String> onOpenCourse;

  @override
  State<EventHistoryScreen> createState() => _EventHistoryScreenState();
}

class _EventHistoryScreenState extends State<EventHistoryScreen> {
  late Future<List<EventHistoryItem>> _future = Services.instance.eventHistory
      .load();
  final _messenger = TransientMessenger();

  Future<void> _refresh() async {
    setState(() => _future = Services.instance.eventHistory.load());
    await _future.catchError((_) => <EventHistoryItem>[]);
  }

  Future<void> _open(EventHistoryItem item) async {
    switch (item.type) {
      case EventHistoryType.runningWeek:
        try {
          final week = await Services.instance.runningWeek.loadMyBingo(item.id);
          if (!mounted) return;
          await Navigator.of(context).push(
            MaterialPageRoute<void>(
              settings: const RouteSettings(name: 'event_history_running_week'),
              builder: (_) => RunningWeekScreen(
                week: week,
                onOpenCourse: widget.onOpenCourse,
                isHistory: true,
              ),
            ),
          );
        } catch (e) {
          if (mounted) _messenger.show(context, e.toString());
        }
      case EventHistoryType.challengeRun:
        try {
          final challenge = await Services.instance.challengeRun.loadMyBoard(
            item.id,
          );
          if (!mounted) return;
          await Navigator.of(context).push(
            MaterialPageRoute<void>(
              settings: const RouteSettings(
                name: 'event_history_challenge_run',
              ),
              builder: (_) => _ChallengeHistoryScreen(challenge: challenge),
            ),
          );
        } catch (e) {
          if (mounted) _messenger.show(context, e.toString());
        }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.paper,
      appBar: AppBar(title: const Text('이벤트 참여 기록')),
      body: RefreshIndicator(
        onRefresh: _refresh,
        child: FutureBuilder<List<EventHistoryItem>>(
          future: _future,
          builder: (context, snapshot) => AsyncView<List<EventHistoryItem>>(
            snapshot: snapshot,
            onRetry: _refresh,
            isEmpty: (items) => items.isEmpty,
            emptyTitle: '참여한 이벤트가 없어요',
            emptyIcon: Icons.emoji_events_outlined,
            builder: (context, items) => ListView.separated(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 40),
              itemCount: items.length,
              separatorBuilder: (_, _) => const SizedBox(height: 20),
              itemBuilder: (context, index) => _HistoryCard(
                item: items[index],
                onTap: () => _open(items[index]),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _HistoryCard extends StatelessWidget {
  const _HistoryCard({required this.item, required this.onTap});

  final EventHistoryItem item;
  final VoidCallback onTap;

  String? get _period {
    final start = item.startsAt;
    final end = item.endsAt;
    if (start == null || end == null) return null;
    return '${Formatters.date(start)} ~ ${Formatters.date(end)}';
  }

  @override
  Widget build(BuildContext context) {
    final period = _period;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // 러닝위크는 커뮤니티 배너 그림을, 챌린지런은 진행판 그림을 쓴다.
        if (item.type == EventHistoryType.runningWeek)
          RunningWeekBanner(
            week: RunningWeek(
              id: item.id,
              title: item.title,
              imageUrl: item.imageUrl,
              participated: true,
            ),
            onTap: onTap,
          )
        else
          _ChallengeThumb(imageUrl: item.imageUrl, onTap: onTap),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(child: Text(item.title, style: AppText.label)),
            _StatusChip(ended: item.ended),
          ],
        ),
        if (period != null || item.summary != null) ...[
          const SizedBox(height: 4),
          Text(
            [?period, ?item.summary].join(' · '),
            style: AppText.captionMuted,
          ),
        ],
      ],
    );
  }
}

class _StatusChip extends StatelessWidget {
  const _StatusChip({required this.ended});

  final bool ended;

  @override
  Widget build(BuildContext context) {
    final color = ended ? AppColors.muted : AppColors.accent;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.15),
        borderRadius: AppRadius.pill,
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        child: Text(
          ended ? '종료' : '진행 중',
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w700,
            color: ended ? AppColors.textSubtle : AppColors.accent,
          ),
        ),
      ),
    );
  }
}

/// 챌린지런 카드 그림. 진행판 그림이 있으면 그것을, 없으면 어두운 바탕에 도장 아이콘.
class _ChallengeThumb extends StatelessWidget {
  const _ChallengeThumb({required this.imageUrl, required this.onTap});

  final String? imageUrl;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final url = imageUrl;
    return ClipRRect(
      borderRadius: AppRadius.lg,
      child: Material(
        color: const Color(0xFF111416),
        child: InkWell(
          onTap: onTap,
          child: AspectRatio(
            aspectRatio: 2,
            child: url == null
                ? const Icon(
                    Icons.emoji_events_rounded,
                    color: Colors.white54,
                    size: 40,
                  )
                : Image.network(url, fit: BoxFit.cover),
          ),
        ),
      ),
    );
  }
}

/// 참가한 챌린지의 진행판(지난 기록). 인증 버튼 없이 진행판만.
class _ChallengeHistoryScreen extends StatelessWidget {
  const _ChallengeHistoryScreen({required this.challenge});

  final ChallengeRun challenge;

  @override
  Widget build(BuildContext context) {
    final board = challenge.board;
    return Scaffold(
      appBar: AppBar(title: Text(challenge.title)),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 40),
        children: [
          if (board != null)
            ChallengeBoardView(board: board)
          else
            Padding(
              padding: const EdgeInsets.only(top: 40),
              child: Text(
                '${challenge.startsAt.month}월 ${challenge.startsAt.day}일에 시작해요',
                textAlign: TextAlign.center,
                style: AppText.bodySubtle,
              ),
            ),
        ],
      ),
    );
  }
}
