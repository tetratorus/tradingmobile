import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api/oncall_reporter.dart';
import '../api/tax_service.dart';
import '../format.dart';
import '../main.dart';

/// 50 Tawi Dividend & Withholding Tax Certificate (GET /secure/tax/certificate).
/// Automatically reports unexpected 500 errors to Devin On-Call.
class TaxCertificatePage extends StatefulWidget {
  const TaxCertificatePage({super.key});
  @override
  State<TaxCertificatePage> createState() => _TaxCertificatePageState();
}

class _TaxCertificatePageState extends State<TaxCertificatePage> {
  static const _taxYear = 2026;
  static const _route = 'GET /secure/tax/certificate?year=2026';

  bool _loading = true;
  bool _reporting = false;
  int _loadGen = 0;
  TaxCertificate? _certificate;
  String? _errorMessage;
  OncallReportResult? _report;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final gen = ++_loadGen;
    setState(() {
      _loading = true;
      _reporting = false;
      _certificate = null;
      _errorMessage = null;
      _report = null;
    });
    try {
      final cert = await api.generateTaxCertificate(_taxYear);
      if (!mounted || gen != _loadGen) return;
      setState(() {
        _certificate = cert;
        _loading = false;
      });
    } catch (e, st) {
      HapticFeedback.heavyImpact();
      if (!mounted || gen != _loadGen) return;
      setState(() {
        _errorMessage = e.toString();
        _loading = false;
        _reporting = true;
      });
      final res = await OncallReporter.reportError(
        route: _route,
        screen: 'TaxCertificatePage',
        filePath: 'lib/api/tax_service.dart',
        error: e,
        stackTrace: st,
        context: {
          'tax_year': _taxYear,
          'holdings_count': api.holdings.length,
          'usd_thb_rate': api.fxSell,
        },
      );
      if (!mounted || gen != _loadGen) return;
      setState(() {
        _reporting = false;
        _report = res;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('หนังสือรับรองภาษี · Tax Certificate')),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: kGreen))
          : _certificate != null
              ? _buildCertificate(_certificate!)
              : _buildError(),
    );
  }

  Widget _buildError() {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: kRed.withValues(alpha: 0.25)),
          ),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: kRed.withValues(alpha: 0.12),
                  shape: BoxShape.circle,
                ),
                child: const Icon(Icons.error_outline, color: kRed, size: 24),
              ),
              const SizedBox(width: 12),
              const Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('HTTP 500 · Service Error', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: kRed)),
                  Text(_route, style: TextStyle(fontSize: 12, color: Color(0xFF6B7C78))),
                ]),
              ),
            ]),
            const SizedBox(height: 14),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xFFFAF2F2),
                borderRadius: BorderRadius.circular(10),
              ),
              child: Text(
                _errorMessage ?? 'Unexpected internal error',
                key: const Key('taxErrorMessage'),
                style: const TextStyle(fontSize: 12.5, fontFamily: 'monospace', color: Color(0xFF7A1A18)),
              ),
            ),
            const SizedBox(height: 16),
            _buildOncallStatus(),
            const SizedBox(height: 18),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                key: const Key('taxRetry'),
                onPressed: (_loading || _reporting) ? null : _load,
                icon: const Icon(Icons.refresh),
                label: Text(kLang.t('ลองอีกครั้ง', 'Retry')),
              ),
            ),
          ]),
        ),
      ],
    );
  }

  Widget _buildOncallStatus() {
    if (_reporting) {
      return Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(color: const Color(0xFFEAF7F3), borderRadius: BorderRadius.circular(12)),
        child: const Row(children: [
          SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: kTeal)),
          SizedBox(width: 10),
          Expanded(
            child: Text('Paging Devin On-Call with stack trace...', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: kTealDark)),
          ),
        ]),
      );
    }
    final r = _report;
    if (r == null) return const SizedBox.shrink();
    if (r.sent) {
      return Container(
        key: const Key('oncallSentBadge'),
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: const Color(0xFFDDF5EC),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: kGreen.withValues(alpha: 0.4)),
        ),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Icon(Icons.bolt, color: kGreen, size: 20),
          const SizedBox(width: 8),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(
                'Devin On-Call triggered · ${r.incidentId}',
                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: kTealDark),
              ),
              const SizedBox(height: 2),
              const Text(
                'Incident dispatched to Devin On-Call to investigate lib/api/tax_service.dart and open a fix PR.',
                style: TextStyle(fontSize: 12, color: Color(0xFF1F544E)),
              ),
            ]),
          ),
        ]),
      );
    }
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: const Color(0xFFFFF6E6), borderRadius: BorderRadius.circular(12)),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Icon(Icons.info_outline, color: kGold, size: 18),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            r.configured
                ? 'Devin On-Call alert failed (${r.error}) · ${r.incidentId}'
                : 'Devin On-Call webhook not configured in this build (${r.incidentId})',
            style: const TextStyle(fontSize: 12, color: Color(0xFF6B4E16)),
          ),
        ),
      ]),
    );
  }

  Widget _buildCertificate(TaxCertificate cert) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Container(
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
            gradient: const LinearGradient(colors: [kTealDark, kTeal]),
            borderRadius: BorderRadius.circular(18),
          ),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('50 TAWI · TAX YEAR ${cert.taxYear}', style: const TextStyle(color: Color(0xFFB7DDD7), fontSize: 11, fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            Text(cert.taxpayerName, style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800)),
            Text(cert.certificateNo, style: const TextStyle(color: Colors.white70, fontSize: 12)),
            const SizedBox(height: 14),
            Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                const Text('Total Dividends', style: TextStyle(color: Colors.white70, fontSize: 11)),
                Text(thb(cert.totalDividendThb), style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800)),
              ]),
              Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                const Text('Withholding Tax', style: TextStyle(color: Colors.white70, fontSize: 11)),
                Text(thb(cert.totalWithholdingTaxThb), style: const TextStyle(color: kGold, fontSize: 18, fontWeight: FontWeight.w800)),
              ]),
            ]),
          ]),
        ),
        const SizedBox(height: 14),
        for (final item in cert.items)
          Card(
            child: ListTile(
              title: Text('${item.symbol} (${item.market})', style: const TextStyle(fontWeight: FontWeight.w700)),
              subtitle: Text('Dividend: ${thb(item.dividendThb)}'),
              trailing: Text('WHT ${thb(item.withholdingTaxThb)}', style: const TextStyle(fontWeight: FontWeight.w700, color: kTealDark)),
            ),
          ),
      ],
    );
  }
}
