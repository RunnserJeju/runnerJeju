import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';

import '../../theme/app_theme.dart';
import 'challenge_run.dart';

/// 챌린지 진행판. 회차마다 한 줄, 줄마다 [ChallengeBoard.perWeek]칸이고 찍힌 칸에 도장.
///
/// 서버가 준 대로만 그린다(판정 없음). 진행판 그림([ChallengeBoard.boardImageUrl])이 있으면
/// 그 위 칸 자리에 도장만 찍고, 없으면 줄과 칸을 직접 그린다. 도장 그림은
/// [ChallengeBoard.stampImageUrl], 없으면 기본 도장이다.
class ChallengeBoardView extends StatelessWidget {
  const ChallengeBoardView({super.key, required this.board});

  final ChallengeBoard board;

  static const _background = Color(0xFF111416);
  static const _rowLine = Color(0xFF3A4045);
  static const _label = Color(0xFF3FA7A0);

  @override
  Widget build(BuildContext context) {
    final image = board.boardImageUrl;
    final layout = board.layout;
    if (image != null && layout != null) {
      return _ImageBoard(board: board, imageUrl: image, layout: layout);
    }
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 14, 14, 6),
      decoration: const BoxDecoration(
        color: _background,
        borderRadius: AppRadius.lg,
      ),
      child: Column(
        children: [
          for (final week in board.weeks)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: _WeekRow(week: week, board: board),
            ),
        ],
      ),
    );
  }
}

/// 진행판 그림을 깔고 [layout] 자리에 받은 도장을 겹친다. 그림에 회차 줄·빈 칸이 이미 있다.
class _ImageBoard extends StatelessWidget {
  const _ImageBoard({
    required this.board,
    required this.imageUrl,
    required this.layout,
  });

  final ChallengeBoard board;
  final String imageUrl;
  final ChallengeBoardLayout layout;

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: AppRadius.lg,
      child: AspectRatio(
        aspectRatio: layout.aspect,
        child: LayoutBuilder(
          builder: (context, constraints) {
            final width = constraints.maxWidth;
            final height = constraints.maxHeight;
            final size = width * layout.stampSize;
            // 판 그림이 뜬 뒤에 도장을 얹는다. 도장이 먼저 떠 빈 바탕에 떠 있지 않게.
            return CachedNetworkImage(
              imageUrl: imageUrl,
              placeholder: (_, _) =>
                  const ColoredBox(color: ChallengeBoardView._background),
              errorWidget: (_, _, _) =>
                  const ColoredBox(color: ChallengeBoardView._background),
              imageBuilder: (context, provider) => Stack(
                children: [
                  Positioned.fill(
                    child: Image(image: provider, fit: BoxFit.fill),
                  ),
                  for (final week in board.weeks)
                    if (week.index < layout.rows.length)
                      for (
                        var i = 0;
                        i < week.stamps.length && i < layout.columns.length;
                        i++
                      )
                        Positioned(
                          left: width * layout.columns[i] - size / 2,
                          top: height * layout.rows[week.index] - size / 2,
                          width: size,
                          height: size,
                          child: _StampImage(url: board.stampImageUrl),
                        ),
                ],
              ),
            );
          },
        ),
      ),
    );
  }
}

class _StampImage extends StatelessWidget {
  const _StampImage({required this.url});

  final String? url;

  @override
  Widget build(BuildContext context) {
    final url = this.url;
    if (url == null) return const _DefaultStamp();
    return CachedNetworkImage(
      imageUrl: url,
      fit: BoxFit.contain,
      placeholder: (_, _) => const SizedBox.shrink(),
      errorWidget: (_, _, _) => const _DefaultStamp(),
    );
  }
}

class _WeekRow extends StatelessWidget {
  const _WeekRow({required this.week, required this.board});

  final ChallengeWeek week;
  final ChallengeBoard board;

  @override
  Widget build(BuildContext context) {
    final current = week.state == ChallengeWeekState.current;
    final dimmed = week.state == ChallengeWeekState.upcoming;

    return Opacity(
      opacity: dimmed ? 0.5 : 1,
      child: Container(
        padding: const EdgeInsets.fromLTRB(14, 10, 10, 8),
        decoration: BoxDecoration(
          borderRadius: AppRadius.md,
          border: Border.all(
            color: current ? Colors.white : ChallengeBoardView._rowLine,
            width: current ? 1.5 : 1,
          ),
        ),
        child: Row(
          children: [
            SizedBox(
              width: 82,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'WEEK ${week.index + 1}',
                    style: const TextStyle(
                      color: ChallengeBoardView._label,
                      fontSize: 17,
                      fontWeight: FontWeight.w900,
                      fontStyle: FontStyle.italic,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    week.completed
                        ? '응모 완료'
                        : '${_md(week.startsAt)}~${_md(week.lastDay)}',
                    style: TextStyle(
                      color: week.completed ? AppColors.accent : Colors.white54,
                      fontSize: 11,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ],
              ),
            ),
            Expanded(
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: [
                  for (var i = 0; i < board.perWeek; i++)
                    _Slot(
                      stamp: i < week.stamps.length ? week.stamps[i] : null,
                      imageUrl: board.stampImageUrl,
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Slot extends StatelessWidget {
  const _Slot({required this.stamp, required this.imageUrl});

  final ChallengeStamp? stamp;
  final String? imageUrl;

  static const double _size = 46;

  @override
  Widget build(BuildContext context) {
    final stamp = this.stamp;
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        SizedBox.square(
          dimension: _size,
          child: stamp == null ? const _EmptyStamp() : _filled(),
        ),
        const SizedBox(height: 3),
        Text(
          stamp == null ? '' : _md(stamp.runDate),
          style: const TextStyle(
            color: Colors.white70,
            fontSize: 10,
            fontWeight: FontWeight.w600,
          ),
        ),
      ],
    );
  }

  Widget _filled() => _StampImage(url: imageUrl);
}

class _EmptyStamp extends StatelessWidget {
  const _EmptyStamp();

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: Colors.white.withValues(alpha: 0.08),
        border: Border.all(color: Colors.white24),
      ),
    );
  }
}

class _DefaultStamp extends StatelessWidget {
  const _DefaultStamp();

  @override
  Widget build(BuildContext context) {
    return const DecoratedBox(
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: AppColors.accent,
      ),
      child: Icon(Icons.check_rounded, color: AppColors.ink, size: 26),
    );
  }
}

String _md(DateTime d) => '${d.month}/${d.day}';
