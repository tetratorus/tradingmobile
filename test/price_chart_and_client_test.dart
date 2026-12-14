import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart' as http_testing;
import 'package:kbank_invest/api/mock_api.dart';
import 'package:kbank_invest/main.dart';
import 'package:kbank_invest/widgets/price_chart.dart';

void main() {
  testWidgets('PriceChart supports sticky drag scrubbing and clears on range change or badge tap', (t) async {
    api = MockApi(latency: Duration.zero, streaming: false, enableBackend: false);
    await t.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: Padding(
            padding: EdgeInsets.all(16),
            child: PriceChart(symbol: 'NVDA', price: 142.85, changePct: 2.5),
          ),
        ),
      ),
    );
    await t.pumpAndSettle();

    expect(find.byKey(const Key('priceChart')), findsOneWidget);
    expect(find.byKey(const Key('chartScrubBadge')), findsNothing);

    final canvas = find.byKey(const Key('priceChartCanvas'));
    final rect = t.getRect(canvas);
    final gesture = await t.startGesture(rect.centerLeft + const Offset(20, 0));
    await t.pump();
    expect(find.byKey(const Key('chartScrubBadge')), findsOneWidget);

    await gesture.moveBy(const Offset(120, 0));
    await t.pump();
    expect(find.byKey(const Key('chartScrubBadge')), findsOneWidget);

    await gesture.up();
    await t.pump();
    expect(find.byKey(const Key('chartScrubBadge')), findsOneWidget);

    await t.tap(find.byKey(const Key('chartScrubBadge')));
    await t.pump();
    expect(find.byKey(const Key('chartScrubBadge')), findsNothing);

    await t.tap(find.byKey(const Key('range_1M')));
    await t.pumpAndSettle();
    expect(find.byKey(const Key('priceChart')), findsOneWidget);
  });

  testWidgets('PriceChart loads live candles from BackendClient when connected', (t) async {
    final mockHttp = http_testing.MockClient((req) async {
      if (req.url.path == '/health') {
        return http.Response(jsonEncode({'status': 'ok', 'service': 'gateway'}), 200);
      }
      if (req.url.path == '/public/market/candles/NVDA') {
        return http.Response(
          jsonEncode([
            {'ts': '2026-12-13T10:00:00Z', 'open': 140.0, 'high': 141.0, 'low': 139.5, 'close': 140.5},
            {'ts': '2026-12-13T11:00:00Z', 'open': 140.5, 'high': 143.0, 'low': 140.2, 'close': 142.8},
            {'ts': '2026-12-13T12:00:00Z', 'open': 142.8, 'high': 145.5, 'low': 142.0, 'close': 145.25},
          ]),
          200,
        );
      }
      return http.Response(jsonEncode([]), 200);
    });

    final client = BackendClient(baseUrl: 'http://127.0.0.1:8080', httpClient: mockHttp);
    expect(await client.probeHealth(), isTrue);

    api = MockApi(latency: Duration.zero, streaming: false, client: client, enableBackend: false);

    await t.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: Padding(
            padding: EdgeInsets.all(16),
            child: PriceChart(symbol: 'NVDA', price: 145.25, changePct: 3.1),
          ),
        ),
      ),
    );
    await t.pumpAndSettle();

    expect(find.byKey(const Key('chartLiveBadge')), findsOneWidget);

    final rect = t.getRect(find.byKey(const Key('priceChartCanvas')));
    final gesture = await t.startGesture(rect.centerRight - const Offset(2, 0));
    await t.pump();
    expect(find.byKey(const Key('chartScrubBadge')), findsOneWidget);
    expect(find.text('145.25'), findsOneWidget);
    await gesture.up();
    await t.pump();
  });

  test('BackendClient falls back cleanly when offline', () async {
    final mockHttp = http_testing.MockClient((_) async => throw Exception('Connection refused'));
    final client = BackendClient(baseUrl: 'http://127.0.0.1:8080', httpClient: mockHttp);
    expect(await client.probeHealth(), isFalse);
    expect(client.isConnected, isFalse);
    final candles = await client.fetchCandles('AAPL', market: 'US', range: '1D');
    expect(candles, isNull);
  });
}
