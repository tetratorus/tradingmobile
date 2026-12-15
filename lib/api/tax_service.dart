import 'mock_api.dart';

class TaxLineItem {
  final String symbol;
  final String market;
  final double dividendThb;
  final double withholdingTaxThb;

  const TaxLineItem({
    required this.symbol,
    required this.market,
    required this.dividendThb,
    required this.withholdingTaxThb,
  });
}

class TaxCertificate {
  final int taxYear;
  final String certificateNo;
  final String taxpayerName;
  final List<TaxLineItem> items;
  final double totalDividendThb;
  final double totalWithholdingTaxThb;

  const TaxCertificate({
    required this.taxYear,
    required this.certificateNo,
    required this.taxpayerName,
    required this.items,
    required this.totalDividendThb,
    required this.totalWithholdingTaxThb,
  });
}

/// Generates the Thai 50 Tawi (หนังสือรับรองการหักภาษี ณ ที่จ่าย) dividend
/// withholding tax certificate across US, Thai, and Mutual Fund holdings.
class TaxService {
  static String _fxKey(String currency) => '${currency}THB';

  static TaxCertificate generate({
    required int taxYear,
    required String taxpayerName,
    required Map<String, Holding> holdings,
    required Map<String, Asset> assets,
    required double usdToThbRate,
  }) {
    final fxRates = <String, double>{
      _fxKey('THB'): 1.0,
      _fxKey('USD'): usdToThbRate,
    };

    final items = <TaxLineItem>[];
    var totalDiv = 0.0;
    var totalTax = 0.0;

    for (final entry in holdings.entries) {
      final symbol = entry.key;
      final holding = entry.value;
      final asset = assets[symbol];
      if (asset == null || holding.qty <= 0) continue;

      final positionValue = holding.qty * asset.price;
      final yieldRate = asset.market == 'US'
          ? 0.012
          : (asset.market == 'TH' ? 0.045 : 0.025);
      final rawDividend = positionValue * yieldRate;

      final rateKey = _fxKey(asset.market == 'US' ? 'USD' : 'THB');
      final fx = fxRates[rateKey];
      if (fx == null) {
        throw StateError(
          'Missing FX rate "$rateKey" while computing 50 Tawi dividend withholding tax for $symbol (available keys: ${fxRates.keys.join(", ")})',
        );
      }

      final dividendThb = rawDividend * fx;
      final whtRate = asset.market == 'US' ? 0.15 : 0.10;
      final whtThb = dividendThb * whtRate;

      items.add(TaxLineItem(
        symbol: symbol,
        market: asset.market,
        dividendThb: dividendThb,
        withholdingTaxThb: whtThb,
      ));
      totalDiv += dividendThb;
      totalTax += whtThb;
    }

    return TaxCertificate(
      taxYear: taxYear,
      certificateNo: 'KBANK-50TAWI-$taxYear-004821',
      taxpayerName: taxpayerName,
      items: items,
      totalDividendThb: totalDiv,
      totalWithholdingTaxThb: totalTax,
    );
  }
}
