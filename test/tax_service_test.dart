import 'package:flutter_test/flutter_test.dart';
import 'package:kbank_invest/api/mock_api.dart';
import 'package:kbank_invest/api/tax_service.dart';

void main() {
  test('50 Tawi certificate converts US dividends with the USDTHB rate', () {
    final assets = {
      'AAPL': Asset('AAPL', 'Apple', 'US', 100),
      'PTT': Asset('PTT', 'PTT', 'TH', 30),
    };
    final holdings = {
      'AAPL': Holding('AAPL', 10, 900),
      'PTT': Holding('PTT', 100, 2800),
    };

    final cert = TaxService.generate(
      taxYear: 2026,
      taxpayerName: 'Test',
      holdings: holdings,
      assets: assets,
      usdToThbRate: 34.03,
    );

    final aapl = cert.items.firstWhere((i) => i.symbol == 'AAPL');
    expect(aapl.dividendThb, closeTo(1000 * 0.012 * 34.03, 1e-9));
    expect(aapl.withholdingTaxThb, closeTo(1000 * 0.012 * 34.03 * 0.15, 1e-9));
    final ptt = cert.items.firstWhere((i) => i.symbol == 'PTT');
    expect(ptt.dividendThb, closeTo(3000 * 0.045, 1e-9));
  });

  test('generateTaxCertificate succeeds for the demo portfolio', () async {
    final m = MockApi(latency: Duration.zero, streaming: false, enableBackend: false);
    await m.requestOtp(MockApi.demoPhone);
    await m.verifyOtp(MockApi.demoOtp);
    await m.verifyPin(MockApi.demoPin);

    final cert = await m.generateTaxCertificate(2026);
    expect(cert.items, isNotEmpty);
    expect(m.callLog.first.status, 200);
  });
}
