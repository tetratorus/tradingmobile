import 'package:flutter_test/flutter_test.dart';
import 'package:kbank_invest/api/mock_api.dart';
import 'package:kbank_invest/api/tax_service.dart';

void main() {
  test('50 Tawi converts US dividends with the USD/THB rate', () {
    const rate = 33.79;
    final cert = TaxService.generate(
      taxYear: 2026,
      taxpayerName: 'Test',
      holdings: {
        'AAPL': Holding('AAPL', 2.5, 520.0),
        'PTT': Holding('PTT', 300, 9900),
        'K-USA-A': Holding('K-USA-A', 820.5, 14000),
      },
      assets: {
        'AAPL': Asset('AAPL', 'Apple Inc.', 'US', 231.40),
        'PTT': Asset('PTT', 'PTT PCL', 'TH', 32.75),
        'K-USA-A': Asset('K-USA-A', 'K US Equity Fund', 'FUND', 18.4521),
      },
      usdToThbRate: rate,
    );

    final aapl = cert.items.firstWhere((i) => i.symbol == 'AAPL');
    expect(aapl.dividendThb, closeTo(2.5 * 231.40 * 0.012 * rate, 1e-9));
    expect(aapl.withholdingTaxThb, closeTo(aapl.dividendThb * 0.15, 1e-9));

    final ptt = cert.items.firstWhere((i) => i.symbol == 'PTT');
    expect(ptt.dividendThb, closeTo(300 * 32.75 * 0.045, 1e-9));
    expect(cert.items, hasLength(3));
  });

  test('MockApi.generateTaxCertificate succeeds for the demo portfolio', () async {
    final m = MockApi(latency: Duration.zero, streaming: false, enableBackend: false);
    await m.requestOtp(MockApi.demoPhone);
    await m.verifyOtp(MockApi.demoOtp);
    await m.verifyPin(MockApi.demoPin);

    final cert = await m.generateTaxCertificate(2026);
    expect(cert.items.map((i) => i.symbol), containsAll(['AAPL', 'NVDA']));
    expect(m.callLog.first.status, 200);
  });
}
