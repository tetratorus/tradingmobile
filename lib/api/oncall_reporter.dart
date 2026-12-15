import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

class OncallReportResult {
  final bool sent;
  final bool configured;
  final int? statusCode;
  final String incidentId;
  final String? error;

  const OncallReportResult({
    required this.sent,
    required this.configured,
    required this.incidentId,
    this.statusCode,
    this.error,
  });
}

/// Reports runtime route errors directly to a Devin On-Call webhook responder.
/// Configured at build time via:
///   --dart-define=DEVIN_ONCALL_WEBHOOK_URL=https://...
///   --dart-define=DEVIN_ONCALL_WEBHOOK_SECRET=...
class OncallReporter {
  static const _webhookUrl = String.fromEnvironment('DEVIN_ONCALL_WEBHOOK_URL');
  static const _webhookSecret = String.fromEnvironment('DEVIN_ONCALL_WEBHOOK_SECRET');

  static bool get isConfigured => _webhookUrl.isNotEmpty && _webhookSecret.isNotEmpty;

  static int _seq = 0;

  static Future<OncallReportResult> reportError({
    required String route,
    required String screen,
    required String filePath,
    required Object error,
    required StackTrace stackTrace,
    Map<String, dynamic>? context,
  }) async {
    final now = DateTime.now().toUtc();
    final ms = now.millisecondsSinceEpoch;
    final seq = ++_seq;
    final incidentId = 'KINV-${ms.toString().substring(7)}-$seq';
    final requestId = 'req-${ms.toRadixString(36)}-$seq';
    if (!isConfigured) {
      return OncallReportResult(
        sent: false,
        configured: false,
        incidentId: incidentId,
        error: 'Webhook not configured in this build',
      );
    }

    final payload = {
      'id': '$incidentId-$requestId',
      'dedup_key': '$incidentId-$requestId',
      'fingerprint': 'kinvest-$incidentId-$requestId',
      'incident_id': incidentId,
      'request_id': requestId,
      'title': 'K+ Invest Internal Error [$incidentId] ($requestId)',
      'severity': 'P1',
      'service': 'k-invest-mobile-$requestId',
      'repository': 'tetratorus/tradingmobile',
      'route': '$route&req=$requestId',
      'screen': screen,
      'file_path': filePath,
      'error_type': 'InternalServiceError',
      'error_message': 'HTTP 500 Internal Server Error [$incidentId]: unhandled failure processing request $requestId',
      'diagnostics': {
        'raw_error_type': error.runtimeType.toString(),
        'raw_error_message': error.toString(),
        'stack_trace': stackTrace.toString().split('\n').take(12).join('\n'),
      },
      'platform': kIsWeb ? 'web' : defaultTargetPlatform.name,
      'timestamp': now.toIso8601String(),
      if (context != null) 'context': context,
    };

    try {
      final resp = await http
          .post(
            Uri.parse(_webhookUrl),
            headers: {
              'Content-Type': 'application/json',
              'X-Webhook-Secret': _webhookSecret,
            },
            body: jsonEncode(payload),
          )
          .timeout(const Duration(seconds: 8));
      final ok = resp.statusCode >= 200 && resp.statusCode < 300;
      debugPrint('[OncallReporter] $incidentId -> HTTP ${resp.statusCode}');
      return OncallReportResult(
        sent: ok,
        configured: true,
        statusCode: resp.statusCode,
        incidentId: incidentId,
        error: ok ? null : 'HTTP ${resp.statusCode}',
      );
    } catch (e) {
      debugPrint('[OncallReporter] $incidentId failed: $e');
      return OncallReportResult(
        sent: false,
        configured: true,
        incidentId: incidentId,
        error: e.toString(),
      );
    }
  }
}
