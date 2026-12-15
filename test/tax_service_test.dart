import 'package:flutter_test/flutter_test.dart';
import 'package:kbank_invest/api/mock_api.dart';

void main() {
  test('50 Tawi certificate converts US dividends to THB with the USD/THB rate', () async {
    final m = MockApi(latency: Duration.zero, streaming: false, enableBackend: false);
    await m.requestOtp(MockApi.demoPhone);
    await m.verifyOtp(MockApi.demoOtp);
    await m.verifyPin(MockApi.demoPin);
    m.fxSell = 33.76;

    final cert = await m.generateTaxCertificate(2026);

    expect(cert.items.map((i) => i.symbol), containsAll(['AAPL', 'NVDA', 'PTT', 'K-USA-A']));
    final aapl = cert.items.firstWhere((i) => i.symbol == 'AAPL');
    final aaplAsset = m.assets['AAPL']!;
    final expectedDiv = m.holdings['AAPL']!.qty * aaplAsset.price * 0.012 * 33.76;
    expect(aapl.dividendThb, closeTo(expectedDiv, 1e-9));
    expect(aapl.withholdingTaxThb, closeTo(expectedDiv * 0.15, 1e-9));
    expect(m.callLog.first.status, 200);
  });
}
