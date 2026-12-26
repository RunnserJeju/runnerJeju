import 'package:dio/dio.dart';

import '../../exceptions/app_exception.dart';
import '../../models/application_form.dart';
import '../../network/api_client.dart';
import 'challenge_run.dart';

/// 신청이 409로 거절됐다 — 이미 신청했거나, 그새 동의 문구가 바뀌었다. 어느 쪽이든
/// 챌린지를 다시 받으면 화면이 맞춰진다(신청했으면 구매 링크, 아니면 새 문구의 폼).
class ApplicationConflictException extends AppException {
  ApplicationConflictException(super.message, [super.cause]);
}

/// 챌린지런 조회·참가 신청. 러닝위크처럼 API 호출까지 이 폴더 안에 둔다.
class ChallengeRunService {
  ChallengeRunService(this._client);

  final ApiClient _client;

  /// 챌린지 하나. 신청 기간이 아니면(404) null.
  Future<ChallengeRun?> load(String id) async {
    try {
      final response = await _client.dio.get('/challenge-runs/$id');
      return ChallengeRun.fromJson(response.data as Map<String, dynamic>);
    } on DioException catch (e) {
      if (e.response?.statusCode == 404) return null;
      throw AppException('챌린지를 불러오지 못했어요.', e);
    } catch (e) {
      throw AppException('챌린지를 불러오지 못했어요.', e);
    }
  }

  /// 참가한 챌린지의 내 진행판(마이페이지 이벤트 참여 기록). 노출 기간과 상관없이 참가자만.
  Future<ChallengeRun> loadMyBoard(String id) async {
    try {
      final response = await _client.dio.get('/challenge-runs/$id/my-board');
      return ChallengeRun.fromJson(response.data as Map<String, dynamic>);
    } catch (e) {
      throw AppException('챌린지 기록을 불러오지 못했어요.', e);
    }
  }

  /// 참가 신청. 성공하면 구매 링크가 담긴 챌린지를 돌려준다.
  Future<ChallengeRun> apply(
    String id,
    ApplicationSubmission submission,
  ) async {
    try {
      final response = await _client.dio.post(
        '/challenge-runs/$id/applications',
        data: submission.toJson(),
      );
      return ChallengeRun.fromJson(response.data as Map<String, dynamic>);
    } on DioException catch (e) {
      final message = _serverMessage(e) ?? '참가 신청에 실패했어요.';
      if (e.response?.statusCode == 409) {
        throw ApplicationConflictException(message, e);
      }
      throw AppException(message, e);
    } catch (e) {
      throw AppException('참가 신청에 실패했어요.', e);
    }
  }

  /// 이번 회차에 인증할 수 있는 내 앱 기록(최근순). 못 하는 기록은 이유와 함께 온다.
  Future<List<CertifiableRun>> loadCertifiableRuns(String id) async {
    try {
      final response = await _client.dio.get(
        '/challenge-runs/$id/certifiable-runs',
      );
      return [
        for (final run in response.data as List)
          CertifiableRun.fromJson(run as Map<String, dynamic>),
      ];
    } catch (e) {
      throw AppException('기록을 불러오지 못했어요.', e);
    }
  }

  /// 러닝 인증 — 앱 기록([runId])이나 가민·순토 링크([url]) 하나. 통과하면 진행판이 바뀐 챌린지.
  /// 거절되면 서버 문구(거리 미달, 이번 주 아님 등)를 담은 [AppException].
  Future<ChallengeRun> certify(String id, {String? runId, String? url}) async {
    try {
      final response = await _client.dio.post(
        '/challenge-runs/$id/certifications',
        data: {'run_id': ?runId, 'url': ?url},
      );
      return ChallengeRun.fromJson(response.data as Map<String, dynamic>);
    } on DioException catch (e) {
      throw AppException(_serverMessage(e) ?? '인증에 실패했어요.', e);
    } catch (e) {
      throw AppException('인증에 실패했어요.', e);
    }
  }

  /// 서버가 사람에게 보여줄 문장을 준 경우(이미 신청함, 연락처 형식 등).
  static String? _serverMessage(DioException e) {
    final detail = (e.response?.data as Map?)?['detail'];
    return detail is String ? detail : null;
  }
}
