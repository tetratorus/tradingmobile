import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kbank_invest/api/mock_api.dart';
import 'package:kbank_invest/api/oncall_reporter.dart';
import 'package:kbank_invest/api/tax_service.dart';
import 'package:kbank_invest/format.dart';
import 'package:kbank_invest/main.dart';
import 'package:kbank_invest/screens/wallet.dart';

Future<MockApi> _signedInApi() async {
  final m = MockApi(latency: Duration.zero, streaming: false, enableBackend: false);
  await m.requestOtp(MockApi.demoPhone);
  await m.verifyOtp(MockApi.demoOtp);
  await m.verifyPin(MockApi.demoPin);
  return m;
}

void main() {
  test('P0: NaN and Infinity are rejected across transfer, FX, stocks, funds, gold, DCA, card', () async {
    final m = await _signedInApi();
    final save0 = m.saveThb;
    final usd0 = m.fcdUsd;
    final gold0 = m.goldGram;

    for (final bad in [double.nan, double.infinity, double.negativeInfinity, -10.0, 0.0]) {
      await expectLater(m.transfer(bank: 'KBANK', account: '987-6-54321-0', amount: bad), throwsA(isA<ApiException>()));
      await expectLater(m.exchange(buyUsd: true, amount: bad), throwsA(isA<ApiException>()));
      await expectLater(m.orderUs(symbol: 'AAPL', buy: true, usd: bad), throwsA(isA<ApiException>()));
      await expectLater(m.buyFund(symbol: 'K-USA-A', thb: bad), throwsA(isA<ApiException>()));
      await expectLater(m.redeemFund(symbol: 'K-USA-A', thb: bad), throwsA(isA<ApiException>()));
      await expectLater(m.createDca(symbol: 'K-USA-A', amount: bad, day: 25), throwsA(isA<ApiException>()));
      await expectLater(m.tradeGold(buy: true, thb: bad), throwsA(isA<ApiException>()));
      await expectLater(m.setCardDailyLimit(bad), throwsA(isA<ApiException>()));
    }

    expect(m.saveThb, save0);
    expect(m.fcdUsd, usd0);
    expect(m.goldGram, gold0);
    expect(m.totalThb.isFinite, isTrue);
  });

  test('P1: Transfer validates 10-13 digit account / PromptPay IDs', () async {
    final m = await _signedInApi();
    await expectLater(m.transfer(bank: 'KBANK', account: '', amount: 100), throwsA(isA<ApiException>()));
    await expectLater(m.transfer(bank: 'KBANK', account: 'abc-def', amount: 100), throwsA(isA<ApiException>()));
    await expectLater(m.transfer(bank: 'KBANK', account: '12345', amount: 100), throwsA(isA<ApiException>()));
    await m.transfer(bank: 'PromptPay', account: '081-234-5678', amount: 100);
    expect(m.transactions.first.title, contains('PromptPay'));
  });

  test('P1: US stock full-sell with rounded display USD clears holding cleanly without dust', () async {
    final m = await _signedInApi();
    final aapl = m.assets['AAPL']!;
    final roundedDisplay = double.parse((m.holdings['AAPL']!.qty * aapl.price).toStringAsFixed(2));
    await m.orderUs(symbol: 'AAPL', buy: false, usd: roundedDisplay);
    expect(m.holdings['AAPL'], isNull);
  });

  test('P1: Gold full-sell & sub-100 THB dust sell zero out holding cleanly and record order', () async {
    final m = await _signedInApi();
    // Sell almost all gold leaving <100 THB dust
    final leaveDust = m.goldThb - 40.0;
    await m.tradeGold(buy: false, thb: leaveDust);
    expect(m.goldGram, greaterThan(0));
    expect(m.goldThb, lessThan(100));
    // Now sell the remaining dust using rounded display amount
    final roundedDust = double.parse(m.goldThb.toStringAsFixed(2));
    await m.tradeGold(buy: false, thb: roundedDust);
    expect(m.goldGram, 0.0);
    expect(m.orders.any((o) => o['symbol'] == 'GOLD'), isTrue);
  });

  test('P1: Thai stock, Mutual Fund buy/redeem, DCA pause/resume/delete, Card limit', () async {
    final m = await _signedInApi();

    // Thai stock records transaction + order
    await m.orderTh(symbol: 'KBANK', buy: true, qty: 100);
    expect(m.transactions.first.title, contains('KBANK'));
    expect(m.orders.first['symbol'], 'KBANK');

    // Fund buy records transaction + order; redeem clears full position cleanly
    await m.buyFund(symbol: 'K-GTECH', thb: 1000);
    expect(m.transactions.first.title, contains('K-GTECH'));
    expect(m.orders.first['symbol'], 'K-GTECH');
    final fundVal = double.parse((m.holdings['K-GTECH']!.qty * m.assets['K-GTECH']!.price).toStringAsFixed(2));
    await m.redeemFund(symbol: 'K-GTECH', thb: fundVal);
    expect(m.holdings['K-GTECH'], isNull);

    // DCA create, duplicate prevention, pause/resume, delete
    await m.createDca(symbol: 'K-GTECH', amount: 1500, day: 25);
    await expectLater(m.createDca(symbol: 'K-GTECH', amount: 1500, day: 25), throwsA(isA<ApiException>()));
    final created = m.dcaPlans.firstWhere((p) => p.symbol == 'K-GTECH');
    expect(created.isPaused, isFalse);
    await m.toggleDcaStatus(created.id);
    expect(created.isPaused, isTrue);
    await m.toggleDcaStatus(created.id);
    expect(created.isPaused, isFalse);
    await m.deleteDca(created.id);
    expect(m.dcaPlans.any((p) => p.id == created.id), isFalse);

    // Card daily limit update
    await m.setCardDailyLimit(200000);
    expect(m.cardDailyLimit, 200000);
  });

  test('P1: OncallReporter produces unique incident IDs even within same millisecond', () async {
    final r1 = await OncallReporter.reportError(
      route: '/secure/tax/certificate',
      screen: 'TaxCertificatePage',
      filePath: 'lib/api/tax_service.dart',
      error: Exception('boom1'),
      stackTrace: StackTrace.current,
    );
    final r2 = await OncallReporter.reportError(
      route: '/secure/tax/certificate',
      screen: 'TaxCertificatePage',
      filePath: 'lib/api/tax_service.dart',
      error: Exception('boom2'),
      stackTrace: StackTrace.current,
    );
    expect(r1.incidentId, isNot(equals(r2.incidentId)));
  });

  test('P2: Negative currency formatting places minus sign before currency symbol', () {
    expect(thb(-100), '-฿100.00');
    expect(usd(-42.5), '-\$42.50');
    expect(thb(0), '฿0.00');
  });

  testWidgets('P2: Narrow screen renders CardPage without RenderFlex overflow', (tester) async {
    api = await _signedInApi();
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(const MaterialApp(home: CardPage()));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.byKey(const Key('cardDailyLimitTile')), findsOneWidget);
  });

  test('P1: 50 Tawi tax certificate converts US dividends with the USDTHB rate', () async {
    final m = await _signedInApi();
    final cert = await m.generateTaxCertificate(2026);
    expect(cert.items.map((i) => i.symbol), containsAll(['AAPL', 'NVDA', 'PTT', 'K-USA-A']));

    final aapl = cert.items.firstWhere((i) => i.symbol == 'AAPL');
    final expectedDiv = m.holdings['AAPL']!.qty * m.assets['AAPL']!.price * 0.012 * m.fxSell;
    expect(aapl.dividendThb, closeTo(expectedDiv, 1e-9));
    expect(aapl.withholdingTaxThb, closeTo(expectedDiv * 0.15, 1e-9));
    expect(m.callLog.first.status, 200);

    final direct = TaxService.generate(
      taxYear: 2026,
      taxpayerName: 'x',
      holdings: m.holdings,
      assets: m.assets,
      usdToThbRate: 33.7,
    );
    expect(direct.totalWithholdingTaxThb.isFinite, isTrue);
  });
}
