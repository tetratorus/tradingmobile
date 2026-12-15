import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

/// Single OHLC candle point returned by the K+ Invest microservices gateway.
class CandlePoint {
  final DateTime ts;
  final double open;
  final double high;
  final double low;
  final double close;

  const CandlePoint({
    required this.ts,
    required this.open,
    required this.high,
    required this.low,
    required this.close,
  });

  factory CandlePoint.fromJson(Map<String, dynamic> json) {
    final rawTs = json['ts'];
    DateTime parsedTs;
    if (rawTs is int) {
      parsedTs = rawTs > 1000000000000
          ? DateTime.fromMillisecondsSinceEpoch(rawTs)
          : DateTime.fromMillisecondsSinceEpoch(rawTs * 1000);
    } else if (rawTs is double) {
      final iv = rawTs.toInt();
      parsedTs = iv > 1000000000000
          ? DateTime.fromMillisecondsSinceEpoch(iv)
          : DateTime.fromMillisecondsSinceEpoch(iv * 1000);
    } else {
      parsedTs = DateTime.tryParse(rawTs?.toString() ?? '') ?? DateTime.now();
    }
    double d(dynamic v, [double fallback = 0]) =>
        (v is num) ? v.toDouble() : double.tryParse(v?.toString() ?? '') ?? fallback;
    final close = d(json['close']);
    return CandlePoint(
      ts: parsedTs.toLocal(),
      open: d(json['open'], close),
      high: d(json['high'], close),
      low: d(json['low'], close),
      close: close,
    );
  }
}

class BackendHttpException implements Exception {
  final int statusCode;
  final String detail;
  BackendHttpException(this.statusCode, this.detail);
  @override
  String toString() => detail;
}

/// Thin HTTP client for the K+ Invest API Gateway (port 8080).
///
/// Resolves `API_BASE_URL` from `--dart-define=API_BASE_URL=...`, defaulting to
/// `http://10.0.2.2:8080` on Android and `http://127.0.0.1:8080` on iOS/desktop.
/// Fails fast and cleanly when offline so the app can fall back to MockApi.
class BackendClient {
  static const _envBaseUrl = String.fromEnvironment('API_BASE_URL', defaultValue: '');

  final String baseUrl;
  final http.Client _http;
  final Duration timeout;

  bool _isConnected = false;
  String _token = 'demo-kinvest-token';

  BackendClient({
    String? baseUrl,
    http.Client? httpClient,
    this.timeout = const Duration(seconds: 3),
  })  : baseUrl = _resolveBaseUrl(baseUrl),
        _http = httpClient ?? http.Client();

  static String _resolveBaseUrl(String? override) {
    final chosen = (override != null && override.isNotEmpty)
        ? override
        : (_envBaseUrl.isNotEmpty
            ? _envBaseUrl
            : (!kIsWeb && defaultTargetPlatform == TargetPlatform.android
                ? 'http://10.0.2.2:8080'
                : 'http://127.0.0.1:8080'));
    return chosen.endsWith('/') ? chosen.substring(0, chosen.length - 1) : chosen;
  }

  bool get isConnected => _isConnected;
  String get token => _token;

  void setToken(String token) {
    if (token.isNotEmpty) _token = token;
  }

  Map<String, String> _headers({bool jsonBody = false}) => {
        'Accept': 'application/json',
        if (jsonBody) 'Content-Type': 'application/json',
        if (_token.isNotEmpty) 'Authorization': 'Bearer $_token',
      };

  /// Probes GET /health on the API Gateway. Never throws.
  Future<bool> probeHealth() async {
    try {
      final resp = await _http
          .get(Uri.parse('$baseUrl/health'), headers: _headers())
          .timeout(const Duration(milliseconds: 2500));
      if (resp.statusCode == 200) {
        final decoded = jsonDecode(resp.body);
        if (decoded is Map<String, dynamic> && decoded['service'] == 'gateway') {
          _isConnected = true;
          debugPrint('[BackendClient] Connected to gateway at $baseUrl');
          return true;
        }
      }
      debugPrint('[BackendClient] Health probe non-200 at $baseUrl: ${resp.statusCode}');
    } catch (e) {
      debugPrint('[BackendClient] Health probe failed at $baseUrl: $e');
    }
    _isConnected = false;
    return false;
  }

  Future<dynamic> getJson(String path) async {
    final resp = await _http
        .get(Uri.parse('$baseUrl$path'), headers: _headers())
        .timeout(timeout);
    return _decode(resp);
  }

  Future<dynamic> postJson(String path, [Map<String, dynamic>? body]) async {
    final resp = await _http
        .post(
          Uri.parse('$baseUrl$path'),
          headers: _headers(jsonBody: true),
          body: body == null ? null : jsonEncode(body),
        )
        .timeout(timeout);
    return _decode(resp);
  }

  Future<dynamic> patchJson(String path, [Map<String, dynamic>? body]) async {
    final resp = await _http
        .patch(
          Uri.parse('$baseUrl$path'),
          headers: _headers(jsonBody: true),
          body: body == null ? null : jsonEncode(body),
        )
        .timeout(timeout);
    return _decode(resp);
  }

  Future<dynamic> deleteJson(String path) async {
    final resp = await _http
        .delete(Uri.parse('$baseUrl$path'), headers: _headers())
        .timeout(timeout);
    return _decode(resp);
  }

  dynamic _decode(http.Response resp) {
    dynamic parsed;
    if (resp.body.isNotEmpty) {
      try {
        parsed = jsonDecode(resp.body);
      } catch (_) {
        parsed = resp.body;
      }
    }
    if (resp.statusCode >= 200 && resp.statusCode < 300) {
      _isConnected = true;
      return parsed;
    }
    String detail = 'Request failed (${resp.statusCode})';
    if (parsed is Map<String, dynamic> && parsed['detail'] != null) {
      detail = parsed['detail'].toString();
    }
    throw BackendHttpException(resp.statusCode, detail);
  }

  /// Fetches OHLC candles for an equity, mutual fund, or gold from the gateway.
  /// Returns null if offline or if the request fails so the UI can fall back.
  Future<List<CandlePoint>?> fetchCandles(
    String symbol, {
    required String market,
    required String range,
  }) async {
    if (!_isConnected) return null;
    final String path;
    if (market == 'GOLD' || symbol == 'GOLD') {
      path = '/public/gold/candles?range=$range';
    } else if (market == 'FUND') {
      path = '/public/funds/$symbol/candles?range=$range';
    } else {
      path = '/public/market/candles/$symbol?range=$range';
    }
    try {
      final data = await getJson(path);
      if (data is List && data.isNotEmpty) {
        return data
            .whereType<Map<String, dynamic>>()
            .map(CandlePoint.fromJson)
            .toList(growable: false);
      }
    } catch (_) {
      // Fall back to local synthetic series cleanly.
    }
    return null;
  }

  void close() => _http.close();
}
