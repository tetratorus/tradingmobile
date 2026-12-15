import 'package:flutter_test/flutter_test.dart';
import 'package:kbank_invest/api/mock_api.dart';
import 'package:kbank_invest/api/tax_service.dart';

void main() {
  test('50 Tawi certificate converts US dividends with the USD->THB rate', () {
    const rate = 33.76;
    final cert = TaxService.generate(
      taxYear: 2026,
      taxpayerName: 'Test',
      holdings: {
        'AAPL': Holding('AAPL', 10, 1500),
        'PTT': Holding('PTT', 100, 3400),
      },
      assets: {
        'AAPL': Asset('AAPL', 'Apple', 'US', 200),
        'PTT': Asset('PTT', 'PTT', 'TH', 34),
      },
      usdToThbRate: rate,
    );

    final aapl = cert.items.firstWhere((i) => i.symbol == 'AAPL');
    expect(aapl.dividendThb, closeTo(10 * 200 * 0.012 * rate, 1e-9));
    expect(aapl.withholdingTaxThb, closeTo(aapl.dividendThb * 0.15, 1e-9));

    final ptt = cert.items.firstWhere((i) => i.symbol == 'PTT');
    expect(ptt.dividendThb, closeTo(100 * 34 * 0.045, 1e-9));
    expect(ptt.withholdingTaxThb, closeTo(ptt.dividendThb * 0.10, 1e-9));
  });

  test('generateTaxCertificate succeeds for the demo portfolio with US holdings', () async {
    final m = MockApi(latency: Duration.zero, streaming: false, enableBackend: false);
    await m.requestOtp(MockApi.demoPhone);
    await m.verifyOtp(MockApi.demoOtp);
    await m.verifyPin(MockApi.demoPin);

    final cert = await m.generateTaxCertificate(2026);
    expect(cert.items.any((i) => i.market == 'US'), isTrue);
    expect(cert.totalWithholdingTaxThb, greaterThan(0));
    expect(m.callLog.first.status, 200);
  });
}
