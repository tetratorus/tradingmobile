import 'package:flutter_test/flutter_test.dart';
import 'package:kbank_invest/api/mock_api.dart';
import 'package:kbank_invest/api/tax_service.dart';

void main() {
  test('TaxService.generate converts US dividends to THB with the USD/THB rate', () {
    final cert = TaxService.generate(
      taxYear: 2026,
      taxpayerName: 'Somchai Jaidee',
      holdings: {
        'AAPL': Holding('AAPL', 2.5, 520.0),
        'PTT': Holding('PTT', 300, 9900),
      },
      assets: {
        'AAPL': Asset('AAPL', 'Apple Inc.', 'US', 231.40),
        'PTT': Asset('PTT', 'PTT PCL', 'TH', 32.75),
      },
      usdToThbRate: 34.06,
    );

    final aapl = cert.items.singleWhere((i) => i.symbol == 'AAPL');
    expect(aapl.dividendThb, closeTo(2.5 * 231.40 * 0.012 * 34.06, 1e-9));
    expect(aapl.withholdingTaxThb, closeTo(aapl.dividendThb * 0.15, 1e-9));

    final ptt = cert.items.singleWhere((i) => i.symbol == 'PTT');
    expect(ptt.dividendThb, closeTo(300 * 32.75 * 0.045, 1e-9));
    expect(ptt.withholdingTaxThb, closeTo(ptt.dividendThb * 0.10, 1e-9));

    expect(cert.totalDividendThb, closeTo(aapl.dividendThb + ptt.dividendThb, 1e-9));
  });

  test('GET /secure/tax/certificate?year=2026 succeeds for the default portfolio', () async {
    final api = MockApi(latency: Duration.zero, streaming: false, enableBackend: false)
      ..signedIn = true;

    final cert = await api.generateTaxCertificate(2026);

    expect(cert.taxYear, 2026);
    expect(cert.items.map((i) => i.symbol), containsAll(['AAPL', 'NVDA', 'PTT', 'K-USA-A']));
    expect(cert.totalWithholdingTaxThb, greaterThan(0));
    expect(api.callLog.first.path, '/secure/tax/certificate?year=2026');
    expect(api.callLog.first.status, 200);
    api.dispose();
  });
}
