import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// 앱의 가운데 팝업 틀. 흰 카드에 제목·내용을 가운데로 놓고, 맨 아래에 같은 너비의
/// 버튼 줄([AppDialogActions])을 둔다.
///
/// 묻고 답만 받는 팝업은 [showConfirmDialog]·[showAlertDialog]를 쓴다. 입력칸처럼
/// 내용이 따로 있는 팝업만 이 위젯을 직접 쓴다.
class AppDialog extends StatelessWidget {
  const AppDialog({
    super.key,
    required this.title,
    this.message,
    this.content,
    required this.actions,
  });

  final String title;

  /// 제목 아래 설명 한두 줄.
  final String? message;

  /// 설명 아래에 놓는 내용(입력칸 등).
  final Widget? content;

  /// 맨 아래 버튼 줄. 보통 [AppDialogActions].
  final Widget actions;

  @override
  Widget build(BuildContext context) {
    return Dialog(
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.transparent,
      insetPadding: const EdgeInsets.symmetric(horizontal: 40, vertical: 24),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 28, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              title,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 17,
                fontWeight: FontWeight.w800,
                color: AppColors.ink,
              ),
            ),
            if (message case final message?) ...[
              const SizedBox(height: 8),
              Text(
                message,
                textAlign: TextAlign.center,
                style: const TextStyle(
                  fontSize: 14,
                  height: 1.5,
                  color: AppColors.textSubtle,
                ),
              ),
            ],
            if (content case final content?) ...[
              const SizedBox(height: 16),
              content,
            ],
            const SizedBox(height: 24),
            actions,
          ],
        ),
      ),
    );
  }
}

/// 팝업 아래 버튼 줄. 왼쪽이 거절(흰 바탕·테두리), 오른쪽이 확인(검정)이고 너비가 같다.
/// [cancelLabel]이 없으면 확인 버튼 하나가 줄을 다 채운다.
class AppDialogActions extends StatelessWidget {
  const AppDialogActions({
    super.key,
    this.cancelLabel,
    this.onCancel,
    required this.confirmLabel,
    required this.onConfirm,
    this.destructive = false,
  });

  final String? cancelLabel;
  final VoidCallback? onCancel;
  final String confirmLabel;
  final VoidCallback? onConfirm;

  /// 탈퇴처럼 되돌릴 수 없는 동작이면 확인 버튼을 빨갛게 그린다.
  final bool destructive;

  static const _minimumSize = Size.fromHeight(48);
  static const _padding = EdgeInsets.symmetric(horizontal: 8);
  static const _textStyle = TextStyle(
    fontSize: 15,
    fontWeight: FontWeight.w700,
  );
  static final _shape = RoundedRectangleBorder(
    borderRadius: BorderRadius.circular(12),
  );

  @override
  Widget build(BuildContext context) {
    final confirm = FilledButton(
      onPressed: onConfirm,
      style: FilledButton.styleFrom(
        backgroundColor: destructive ? AppColors.danger : AppColors.ink,
        foregroundColor: Colors.white,
        minimumSize: _minimumSize,
        padding: _padding,
        shape: _shape,
        textStyle: _textStyle,
      ),
      child: Text(confirmLabel, maxLines: 1),
    );
    final cancelLabel = this.cancelLabel;
    if (cancelLabel == null) return confirm;

    return Row(
      children: [
        Expanded(
          child: OutlinedButton(
            onPressed: onCancel,
            style: OutlinedButton.styleFrom(
              backgroundColor: Colors.white,
              foregroundColor: AppColors.ink,
              minimumSize: _minimumSize,
              padding: _padding,
              side: const BorderSide(color: AppColors.line),
              shape: _shape,
              textStyle: _textStyle,
            ),
            child: Text(cancelLabel, maxLines: 1),
          ),
        ),
        const SizedBox(width: 10),
        Expanded(child: confirm),
      ],
    );
  }
}

/// 둘 중 하나를 고르게 하는 팝업. 오른쪽(확인)이면 true, 왼쪽(거절)이면 false,
/// 바깥을 눌러 닫으면 null이다.
Future<bool?> showConfirmDialog(
  BuildContext context, {
  required String title,
  String? message,
  String cancelLabel = '취소',
  String confirmLabel = '확인',
  bool destructive = false,
}) {
  return showDialog<bool>(
    context: context,
    builder: (dialogContext) => AppDialog(
      title: title,
      message: message,
      actions: AppDialogActions(
        cancelLabel: cancelLabel,
        onCancel: () => Navigator.of(dialogContext).pop(false),
        confirmLabel: confirmLabel,
        onConfirm: () => Navigator.of(dialogContext).pop(true),
        destructive: destructive,
      ),
    ),
  );
}

/// 알리기만 하는 팝업. 버튼은 확인 하나다.
Future<void> showAlertDialog(
  BuildContext context, {
  required String title,
  String? message,
  String confirmLabel = '확인',
}) {
  return showDialog<void>(
    context: context,
    builder: (dialogContext) => AppDialog(
      title: title,
      message: message,
      actions: AppDialogActions(
        confirmLabel: confirmLabel,
        onConfirm: () => Navigator.of(dialogContext).pop(),
      ),
    ),
  );
}
