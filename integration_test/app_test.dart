import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:kbank_invest/api/mock_api.dart';
import 'package:kbank_invest/main.dart';

/// Drives every main flow past login on a real simulator/emulator.
/// Screenshots are taken by the driver script between steps.
const _pace = int.fromEnvironment('PACE_MS');

void main() {
  final binding = IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  Future<void> shot(WidgetTester t, String name) async {
    await t.pumpAndSettle();
    final steps = ((binding.reportData ??= {})['steps'] ??= <Map<String, Object>>[]) as List;
    steps.add({'name': name, 'ms': DateTime.now().millisecondsSinceEpoch});
    try {
      await binding.takeScreenshot(name);
    } catch (_) {}
  }

  Future<void> settle(WidgetTester t) async {
    for (var i = 0; i < 15; i++) {
      await t.pump(const Duration(milliseconds: 100));
    }
    await t.pumpAndSettle();
    if (_pace > 0) {
      await Future<void>.delayed(const Duration(milliseconds: _pace));
      await t.pump();
    }
  }

  Future<Finder> reveal(WidgetTester t, String key) async {
    final f = find.byKey(Key(key));
    if (f.evaluate().isEmpty) {
      await t.scrollUntilVisible(f, 150, scrollable: find.byType(Scrollable).last);
    }
    await t.ensureVisible(f);
    return f;
  }

  Future<void> enter(WidgetTester t, String key, String text) async {
    final f = await reveal(t, key);
    await t.tap(f);
    await t.pumpAndSettle();
    await reveal(t, key);
    await t.enterText(f, text);
    await t.pump(const Duration(milliseconds: 200));
    FocusManager.instance.primaryFocus?.unfocus();
    await t.pumpAndSettle(const Duration(milliseconds: 300));
    await reveal(t, key);
    expect((t.widget<TextField>(f)).controller!.text, text);
  }

  Future<void> tap(WidgetTester t, String key) async {
    final f = await reveal(t, key);
    ScaffoldMessenger.maybeOf(t.element(f))?.clearSnackBars();
    await t.pumpAndSettle();
    await t.tap(f);
    await settle(t);
  }

  Future<void> back(WidgetTester t) async {
    await t.pageBack();
    await settle(t);
  }

  testWidgets('full journey past login', (t) async {
    final backend = MockApi(latency: const Duration(milliseconds: 50), streaming: false);
    await t.pumpWidget(KApp(backend: backend));
    await settle(t);
    try {
      await binding.convertFlutterSurfaceToImage();
    } catch (_) {}
    await shot(t, '01_login_phone');

    // Real login path: phone -> OTP -> PIN (wrong OTP first to prove validation).
    await tap(t, 'requestOtp');
    await enter(t, 'otpField', '000000');
    await tap(t, 'verifyOtp');
    expect(find.byKey(const Key('loginError')), findsOneWidget);
    await enter(t, 'otpField', MockApi.demoOtp);
    await shot(t, '02_login_otp');
    await tap(t, 'verifyOtp');
    for (final d in MockApi.demoPin.split('')) {
      await t.ensureVisible(find.byKey(Key('pin_$d')));
      await t.tap(find.byKey(Key('pin_$d')));
      await t.pump(const Duration(milliseconds: 30));
    }
    await settle(t);
    expect(backend.signedIn, isTrue);
    expect(find.byKey(const Key('totalAssets')), findsOneWidget);
    await shot(t, '03_home');

    // Transfer from K Save
    final save0 = backend.saveThb;
    await tap(t, 'qa_transfer');
    await enter(t, 'transferAmount', '1500');
    await tap(t, 'transferConfirm');
    expect(backend.saveThb, closeTo(save0 - 1500, 0.001));
    await shot(t, '04_after_transfer');

    // FX: buy USD
    final usd0 = backend.fcdUsd;
    await tap(t, 'qa_fx');
    await enter(t, 'fxAmount', '300');
    await shot(t, '05_fx');
    await tap(t, 'fxConfirm');
    expect(backend.fcdUsd, closeTo(usd0 + 300, 0.001));

    // Invest: US fractional buy
    await tap(t, 'tab_invest');
    await shot(t, '06_invest_us');
    await tap(t, 'asset_TSLA');
    await enter(t, 'orderAmount', '25');
    await shot(t, '07_order_tsla');
    await tap(t, 'placeOrder');
    expect(backend.holdings['TSLA'], isNotNull);

    // Thai stock: board-lot validation then valid order
    await tap(t, 'itab_th');
    await tap(t, 'asset_KBANK');
    await enter(t, 'orderAmount', '150');
    await tap(t, 'placeOrder');
    expect(backend.holdings['KBANK'], isNull);
    await enter(t, 'orderAmount', '100');
    await tap(t, 'placeOrder');
    expect(backend.holdings['KBANK']!.qty, 100);

    // Fund buy + DCA
    await tap(t, 'itab_fund');
    await tap(t, 'asset_K-GTECH');
    await enter(t, 'orderAmount', '1000');
    await tap(t, 'setDca');
    expect(backend.dcaPlans.any((p) => p.symbol == 'K-GTECH'), isTrue);
    await shot(t, '08_fund_dca');
    await tap(t, 'placeOrder');
    expect(backend.holdings['K-GTECH'], isNotNull);

    // Gold buy
    final g0 = backend.goldGram;
    await tap(t, 'itab_gold');
    await enter(t, 'goldAmount', '500');
    await tap(t, 'goldSubmit');
    expect(backend.goldGram, greaterThan(g0));
    await shot(t, '09_gold');

    // Wallet + card freeze
    await tap(t, 'tab_wallet');
    await shot(t, '10_wallet');
    await tap(t, 'walletCard');
    await tap(t, 'cardFreeze');
    expect(backend.cardFrozen, isTrue);
    await shot(t, '11_card_frozen');
    await back(t);

    // Portfolio, social, missions
    await tap(t, 'tab_portfolio');
    await shot(t, '12_portfolio');
    await t.scrollUntilVisible(find.byKey(const Key('holding_TSLA')), 200, scrollable: find.byType(Scrollable).first);
    expect(find.byKey(const Key('holding_TSLA')), findsOneWidget);
    await tap(t, 'openSocial');
    await tap(t, 'follow_g2');
    expect(backend.gurus[1].following, isTrue);
    await shot(t, '13_social');
    await back(t);
    final p0 = backend.points;
    await tap(t, 'openMissions');
    await tap(t, 'claim_m2');
    expect(backend.points, greaterThan(p0));
    await shot(t, '14_missions');
    await back(t);

    // Me: KYC + API log + sign out
    await tap(t, 'tab_me');
    await tap(t, 'openKyc');
    expect(find.text('Verified'), findsWidgets);
    await shot(t, '15_kyc');
    await back(t);
    await tap(t, 'openApiLog');
    expect(find.textContaining('/secure/stock-order/orders'), findsWidgets);
    await shot(t, '16_api_log');
    await back(t);
    await tap(t, 'signOut');
    expect(find.byKey(const Key('requestOtp')), findsOneWidget);

    // Demo shortcut also works
    await tap(t, 'demoLogin');
    expect(backend.signedIn, isTrue);
  });
}
