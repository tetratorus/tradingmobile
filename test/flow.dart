import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:dime_replica/api/mock_api.dart';
import 'package:dime_replica/main.dart';

typedef Shot = Future<void> Function(WidgetTester t, String name);

/// Full post-login journey shared by the widget test and the device test.
Future<void> runJourney(WidgetTester t, MockApi backend, Shot shot, {Duration pace = Duration.zero}) async {
  Future<void> settle() async {
    for (var i = 0; i < 15; i++) {
      await t.pump(const Duration(milliseconds: 100));
    }
    await t.pumpAndSettle();
    if (pace > Duration.zero) {
      await Future<void>.delayed(pace);
      await t.pump();
    }
  }

  Future<void> enter(String key, String text) async {
    final f = find.byKey(Key(key));
    await t.ensureVisible(f);
    await t.tap(f);
    await t.pump(const Duration(milliseconds: 200));
    await t.enterText(f, text);
    await t.pump(const Duration(milliseconds: 200));
    expect(t.widget<TextField>(f).controller!.text, text);
    FocusManager.instance.primaryFocus?.unfocus();
    await t.pumpAndSettle(const Duration(milliseconds: 300));
  }

  Future<void> tap(String key) async {
    final f = find.byKey(Key(key));
    await t.ensureVisible(f);
    ScaffoldMessenger.maybeOf(t.element(f))?.clearSnackBars();
    await t.pumpAndSettle();
    await t.tap(f);
    await settle();
  }

  Future<void> back() => tap('back');

  await t.pumpWidget(KApp(backend: backend));
  await settle();
  await tap('haveAccount');
  await shot(t, '01_login_phone');

  await tap('requestOtp');
  await enter('otpField', '000000');
  await tap('verifyOtp');
  expect(find.byKey(const Key('loginError')), findsOneWidget);
  await enter('otpField', MockApi.demoOtp);
  await shot(t, '02_login_otp');
  await tap('verifyOtp');
  for (final d in MockApi.demoPin.split('')) {
    await t.tap(find.byKey(Key('pin_$d')));
    await t.pump(const Duration(milliseconds: 120));
  }
  await settle();
  expect(backend.signedIn, isTrue);
  expect(find.byKey(const Key('totalAssets')), findsOneWidget);
  await shot(t, '03_home');

  final save0 = backend.saveThb;
  await tap('tab_cash');
  await tap('cashTransfer');
  await enter('transferAmount', '1500');
  await tap('transferConfirm');
  expect(backend.saveThb, closeTo(save0 - 1500, 0.001));
  await shot(t, '04_after_transfer');

  final usd0 = backend.fcdUsd;
  await tap('cashExchange');
  await enter('fxAmount', '300');
  await shot(t, '05_fx');
  await tap('fxConfirm');
  expect(backend.fcdUsd, closeTo(usd0 + 300, 0.001));

  await tap('tab_invest');
  await shot(t, '06_invest_us');
  await tap('asset_TSLA');
  await tap('buyButton');
  await enter('orderAmount', '25');
  await shot(t, '07_order_tsla');
  await tap('placeOrder');
  expect(backend.holdings['TSLA'], isNotNull);
  await back();

  await tap('itab_th');
  await tap('asset_KKP');
  await tap('buyButton');
  await enter('orderAmount', '150');
  await tap('placeOrder');
  expect(backend.holdings['KKP'], isNull);
  await enter('orderAmount', '100');
  await tap('placeOrder');
  expect(backend.holdings['KKP']!.qty, 100);
  await back();

  await tap('itab_fund');
  await tap('asset_SCBSEMI(E)');
  await tap('buyButton');
  await enter('orderAmount', '1000');
  await tap('setDca');
  expect(backend.dcaPlans.any((p) => p.symbol == 'SCBSEMI(E)'), isTrue);
  await shot(t, '08_fund_dca');
  await tap('placeOrder');
  expect(backend.holdings['SCBSEMI(E)'], isNotNull);
  await back();

  final g0 = backend.goldGram;
  await tap('itab_gold');
  await enter('goldAmount', '500');
  await tap('goldSubmit');
  expect(backend.goldGram, greaterThan(g0));
  await shot(t, '09_gold');

  await tap('tab_cash');
  await shot(t, '10_wallet');
  await tap('walletCard');
  await tap('cardFreeze');
  expect(backend.cardFrozen, isTrue);
  await shot(t, '11_card_frozen');
  await back();

  await tap('tab_assets');
  await t.scrollUntilVisible(find.byKey(const Key('holding_TSLA')), 200, scrollable: find.byType(Scrollable).first);
  await shot(t, '12_portfolio');

  await tap('tab_invest');
  await tap('itab_us');
  await tap('openSocial');
  await tap('follow_g2');
  expect(backend.gurus[1].following, isTrue);
  await shot(t, '13_social');
  await back();

  await tap('tab_me');
  final p0 = backend.points;
  await tap('openMissions');
  await tap('claim_m2');
  expect(backend.points, greaterThan(p0));
  await shot(t, '14_missions');
  await back();

  await tap('openKyc');
  expect(find.text('Verified'), findsWidgets);
  await shot(t, '15_kyc');
  await back();
  await tap('openApiLog');
  expect(find.textContaining('/secure/stock-order/orders'), findsWidgets);
  await shot(t, '16_api_log');
  await back();
  await tap('signOut');
  expect(find.byKey(const Key('haveAccount')), findsOneWidget);
  await tap('demoLogin');
  expect(backend.signedIn, isTrue);
}
