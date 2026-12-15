import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../format.dart';
import '../main.dart';
import '../widgets/price_chart.dart';

class InvestScreen extends StatelessWidget {
  const InvestScreen({super.key});
  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: kLang,
      builder: (context, _) => DefaultTabController(
        length: 4,
        child: Column(children: [
          Material(
            color: Colors.white,
            child: TabBar(
              labelPadding: const EdgeInsets.symmetric(horizontal: 6),
              labelStyle: const TextStyle(fontFamily: 'NotoSansThai', fontSize: 13, fontWeight: FontWeight.w700),
              unselectedLabelStyle: const TextStyle(fontFamily: 'NotoSansThai', fontSize: 13, fontWeight: FontWeight.w500),
              tabs: [
                Tab(key: const Key('itab_us'), text: kLang.t('หุ้นสหรัฐ', 'US stocks')),
                Tab(key: const Key('itab_th'), text: kLang.t('หุ้นไทย', 'Thai stocks')),
                Tab(key: const Key('itab_fund'), text: kLang.t('กองทุน', 'Funds')),
                Tab(key: const Key('itab_gold'), text: kLang.t('ทองคำ', 'Gold')),
              ],
            ),
          ),
          Expanded(
            child: ListenableBuilder(
              listenable: api,
              builder: (context, _) => TabBarView(children: [
                _list(context, 'US'),
                _list(context, 'TH'),
                _list(context, 'FUND'),
                const GoldPanel(),
              ]),
            ),
          ),
        ]),
      ),
    );
  }

  Widget _list(BuildContext context, String market) {
    final items = api.assets.values.where((a) => a.market == market).toList();
    return ListView(children: [
      if (market == 'US')
        const Padding(
          padding: EdgeInsets.all(12),
          child: Text('Fractional US shares from \$1.50 · Zero commission promo', style: TextStyle(color: Colors.black54)),
        ),
      for (final a in items)
        KPressable(
          key: Key('asset_${a.symbol}'),
          margin: const EdgeInsets.fromLTRB(12, 4, 12, 4),
          color: Colors.white,
          borderRadius: BorderRadius.circular(14),
          onTap: () => kPush(context, AssetDetailPage(symbol: a.symbol)),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
          child: Row(children: [
            CircleAvatar(
              backgroundColor: const Color(0xFFDDF5EC),
              child: Text(a.symbol.substring(0, 1), style: const TextStyle(color: kTealDark, fontWeight: FontWeight.w800)),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(a.symbol, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                Text(a.name, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Color(0xFF6B7C78), fontSize: 12)),
              ]),
            ),
            Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
              Text(market == 'US' ? usd(a.price) : (market == 'FUND' ? 'NAV ${a.price.toStringAsFixed(4)}' : thb(a.price)), style: const TextStyle(fontWeight: FontWeight.w700)),
              ChangeText(a.changePct),
            ]),
          ]),
        ),
    ]);
  }
}

class AssetDetailPage extends StatefulWidget {
  final String symbol;
  const AssetDetailPage({super.key, required this.symbol});
  @override
  State<AssetDetailPage> createState() => _AssetDetailPageState();
}

class _AssetDetailPageState extends State<AssetDetailPage> {
  bool buy = true;
  final amount = TextEditingController();
  bool busy = false;

  @override
  void dispose() {
    amount.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Listenable.merge([api, kLang]),
      builder: (context, _) {
        final a = api.assets[widget.symbol]!;
        final h = api.holdings[a.symbol];
        final isUs = a.market == 'US', isTh = a.market == 'TH', isFund = a.market == 'FUND';
        final unit = isUs ? 'USD' : (isTh ? 'shares (lots of 100)' : 'THB');
        return Scaffold(
          appBar: AppBar(title: Text(a.symbol)),
          body: GestureDetector(
            behavior: HitTestBehavior.translucent,
            onTap: () => FocusScope.of(context).unfocus(),
            child: ListView(padding: const EdgeInsets.all(16), children: [
              Text(a.name, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
              const SizedBox(height: 8),
              Row(children: [
                Flexible(
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(
                      isUs ? usd(a.price) : (isFund ? a.price.toStringAsFixed(4) : thb(a.price)),
                      key: const Key('assetPrice'),
                      style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w800),
                    ),
                  ),
                ),
                const SizedBox(width: 12),
                ChangeText(a.changePct),
              ]),
              const SizedBox(height: 4),
              Text(kLang.t('ราคาเรียลไทม์ (K+ Market)', 'ราคาเรียลไทม์ · Live price (K+ Market)'), style: const TextStyle(color: Color(0xFF5B7470), fontSize: 12)),
              const SizedBox(height: 12),
              PriceChart(symbol: a.symbol, price: a.price, changePct: a.changePct),
              const SizedBox(height: 12),
              Card(
                child: ListTile(
                  title: Text(kLang.t('พอร์ตของคุณ', 'Your position')),
                  subtitle: Text(h == null ? 'None' : '${h.qty.toStringAsFixed(isTh ? 0 : 4)} units · ${thb(api.valueThb(a.symbol))}', key: const Key('positionText')),
                ),
              ),
              const SizedBox(height: 8),
              Card(
                child: ListTile(
                  title: Text(buy ? kLang.t('อำนาจซื้อเงินสด', 'Cash buying power') : kLang.t('ยอดที่ขายได้', 'Available to sell')),
                  subtitle: Text(
                    buy
                        ? (isUs ? usd(api.fcdUsd) : thb(api.saveThb))
                        : (h == null
                            ? 'No ${a.symbol} ${isFund ? 'units' : 'shares'} held'
                            : '${h.qty.toStringAsFixed(isTh ? 0 : 4)} ${isFund ? 'units' : 'shares'} · ${isUs ? usd(h.qty * a.price) : thb(h.qty * a.price)}'),
                  ),
                  trailing: (!buy && h != null && h.qty > 0)
                      ? TextButton(
                          key: const Key('sellAllBtn'),
                          onPressed: () {
                            final maxText = isTh ? h.qty.toInt().toString() : (h.qty * a.price).toStringAsFixed(2);
                            amount.text = maxText;
                          },
                          child: Text(kLang.t('ขายทั้งหมด', 'Sell all')),
                        )
                      : null,
                ),
              ),
              const SizedBox(height: 16),
              SegmentedButton<bool>(
                segments: [
                  ButtonSegment(value: true, label: Text(kLang.t('ซื้อ', 'Buy')), icon: const Icon(Icons.add)),
                  ButtonSegment(value: false, label: Text(isFund ? kLang.t('ขายคืน', 'Redeem') : kLang.t('ขาย', 'Sell'), key: const Key('sideSell')), icon: const Icon(Icons.remove)),
                ],
                selected: {buy},
                onSelectionChanged: (s) => setState(() => buy = s.first),
              ),
              const SizedBox(height: 12),
              TextField(
                key: const Key('orderAmount'),
                controller: amount,
                keyboardType: isTh ? TextInputType.number : const TextInputType.numberWithOptions(decimal: true),
                inputFormatters: isTh ? [FilteringTextInputFormatter.digitsOnly] : null,
                textInputAction: TextInputAction.done,
                decoration: InputDecoration(labelText: 'Amount ($unit)', border: const OutlineInputBorder()),
              ),
              if (isFund) ...[
                const SizedBox(height: 12),
                OutlinedButton.icon(
                  key: const Key('setDca'),
                  icon: const Icon(Icons.event_repeat),
                  label: Text(kLang.t('ลงทุนอัตโนมัติรายเดือน (DCA) วันที่ 25', 'Auto-invest monthly (DCA) on the 25th')),
                  onPressed: busy
                      ? null
                      : () async {
                          FocusScope.of(context).unfocus();
                          setState(() => busy = true);
                          final v = double.tryParse(amount.text) ?? 0;
                          await runAction(context, () => api.createDca(symbol: a.symbol, amount: v, day: 25), 'DCA plan created');
                          if (mounted) setState(() => busy = false);
                        },
                ),
                const SizedBox(height: 8),
                for (final p in api.dcaPlans.where((p) => p.symbol == a.symbol))
                  Card(
                    margin: const EdgeInsets.only(bottom: 6),
                    child: ListTile(
                      leading: Icon(Icons.event_repeat, color: p.isPaused ? Colors.grey : kGreen),
                      title: Text('DCA ${thb(p.amount)} on day ${p.dayOfMonth}'),
                      subtitle: Text(p.status, style: TextStyle(color: p.isPaused ? Colors.orange.shade800 : kGreen, fontWeight: FontWeight.w700, fontSize: 12)),
                      trailing: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          IconButton(
                            key: Key('dcaToggle_${p.id}'),
                            tooltip: p.isPaused ? 'Resume' : 'Pause',
                            icon: Icon(p.isPaused ? Icons.play_arrow : Icons.pause),
                            onPressed: busy
                                ? null
                                : () async {
                                    setState(() => busy = true);
                                    await runAction(context, () => api.toggleDcaStatus(p.id), p.isPaused ? 'DCA resumed' : 'DCA paused');
                                    if (mounted) setState(() => busy = false);
                                  },
                          ),
                          IconButton(
                            key: Key('dcaDelete_${p.id}'),
                            tooltip: 'Delete',
                            icon: const Icon(Icons.delete_outline, color: Colors.red),
                            onPressed: busy
                                ? null
                                : () async {
                                    setState(() => busy = true);
                                    await runAction(context, () => api.deleteDca(p.id), 'DCA plan deleted');
                                    if (mounted) setState(() => busy = false);
                                  },
                          ),
                        ],
                      ),
                    ),
                  ),
              ],
              const SizedBox(height: 16),
            ]),
          ),
          bottomNavigationBar: AnimatedPadding(
            duration: const Duration(milliseconds: 120),
            padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
            child: Material(
              color: Colors.white,
              elevation: 8,
              child: SafeArea(
                top: false,
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
                  child: SizedBox(
                    width: double.infinity,
                    child: FilledButton(
                      key: const Key('placeOrder'),
                      onPressed: busy
                          ? null
                          : () {
                              FocusScope.of(context).unfocus();
                              _submit(a.symbol, isUs, isTh);
                            },
                      child: Text(isFund ? (buy ? 'Buy fund' : 'Redeem fund') : (buy ? 'Buy ${a.symbol}' : 'Sell ${a.symbol}')),
                    ),
                  ),
                ),
              ),
            ),
          ),
        );
      },
    );
  }

  Future<void> _submit(String symbol, bool isUs, bool isTh) async {
    final raw = amount.text.trim();
    if (isTh && raw.contains('.')) {
      ScaffoldMessenger.of(context)
        ..clearSnackBars()
        ..showSnackBar(SnackBar(content: const Text('Enter whole share quantities in lots of 100'), backgroundColor: Colors.red.shade700));
      return;
    }
    final v = double.tryParse(raw) ?? 0;
    setState(() => busy = true);
    final nav = Navigator.of(context);
    final ok = await runAction(
      context,
      () => isUs
          ? api.orderUs(symbol: symbol, buy: buy, usd: v)
          : isTh
              ? api.orderTh(symbol: symbol, buy: buy, qty: int.tryParse(raw) ?? 0)
              : (buy ? api.buyFund(symbol: symbol, thb: v) : api.redeemFund(symbol: symbol, thb: v)),
      'Order filled: ${buy ? 'bought' : 'sold'} $symbol',
    );
    if (mounted) setState(() => busy = false);
    if (ok && mounted) {
      amount.clear();
      if (nav.canPop()) nav.pop();
    }
  }
}

class GoldPanel extends StatefulWidget {
  const GoldPanel({super.key});
  @override
  State<GoldPanel> createState() => _GoldPanelState();
}

class _GoldPanelState extends State<GoldPanel> {
  bool buy = true;
  bool busy = false;
  final amount = TextEditingController();

  @override
  void dispose() {
    amount.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Listenable.merge([api, kLang]),
      builder: (context, _) {
        final g = api.assets['GOLD']!;
        final parsed = double.tryParse(amount.text) ?? 0;
        final estGrams = (parsed.isFinite && parsed > 0 && g.price > 0) ? parsed / g.price : 0.0;
        return Column(children: [
          Expanded(
            child: GestureDetector(
              behavior: HitTestBehavior.translucent,
              onTap: () => FocusScope.of(context).unfocus(),
              child: ListView(padding: const EdgeInsets.all(16), children: [
                Text(kLang.t('ทองคำ 99.99%', 'ทองคำ 99.99% · Gold 99.99%'), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: kTealDark)),
                Row(children: [
                  Flexible(
                    child: FittedBox(
                      fit: BoxFit.scaleDown,
                      alignment: Alignment.centerLeft,
                      child: Text('${thb(g.price)}/g', style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w800)),
                    ),
                  ),
                  const SizedBox(width: 10),
                  ChangeText(g.changePct),
                ]),
                const SizedBox(height: 12),
                PriceChart(symbol: 'GOLD', price: g.price, changePct: g.changePct),
                const SizedBox(height: 12),
                Card(
                  child: ListTile(
                    title: Text(kLang.t('ทองคำของคุณ', 'Your gold')),
                    subtitle: Text('${api.goldGram.toStringAsFixed(4)} g · ${thb(api.goldThb)}', key: const Key('goldHolding')),
                    trailing: (!buy && api.goldGram > 0)
                        ? TextButton(
                            key: const Key('goldSellAll'),
                            onPressed: () => setState(() => amount.text = api.goldThb.toStringAsFixed(2)),
                            child: Text(kLang.t('ขายทั้งหมด', 'Sell all')),
                          )
                        : null,
                  ),
                ),
                const SizedBox(height: 8),
                Card(
                  child: ListTile(
                    title: Text(kLang.t('ยอดเงิน K Save ที่ใช้ได้', 'Cash buying power (K Save)')),
                    subtitle: Text(thb(api.saveThb)),
                  ),
                ),
                const SizedBox(height: 12),
                SegmentedButton<bool>(
                  segments: [ButtonSegment(value: true, label: Text(kLang.t('ซื้อ', 'Buy'))), ButtonSegment(value: false, label: Text(kLang.t('ขาย', 'Sell'), key: const Key('goldSell')))],
                  selected: {buy},
                  onSelectionChanged: (s) => setState(() => buy = s.first),
                ),
                const SizedBox(height: 12),
                TextField(
                  key: const Key('goldAmount'),
                  controller: amount,
                  onChanged: (_) => setState(() {}),
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  textInputAction: TextInputAction.done,
                  decoration: const InputDecoration(labelText: 'Amount (THB, min 100)', border: OutlineInputBorder()),
                ),
                if (estGrams > 0)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text('≈ ${estGrams.toStringAsFixed(4)} g', style: const TextStyle(color: kTealDark, fontWeight: FontWeight.w600, fontSize: 12)),
                  ),
                const SizedBox(height: 8),
                const Text('Physical bar redemption at partner branches (MTS/YLG-style) — mocked.', style: TextStyle(color: Colors.black45)),
              ]),
            ),
          ),
          Material(
            color: Colors.white,
            elevation: 8,
            child: SafeArea(
              top: false,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
                child: SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    key: const Key('goldSubmit'),
                    onPressed: busy
                        ? null
                        : () async {
                            FocusScope.of(context).unfocus();
                            setState(() => busy = true);
                            final ok = await runAction(context, () => api.tradeGold(buy: buy, thb: double.tryParse(amount.text) ?? 0), buy ? 'Gold bought' : 'Gold sold');
                            if (mounted) setState(() => busy = false);
                            if (ok) amount.clear();
                          },
                    child: Text(buy ? kLang.t('ซื้อทองคำ', 'Buy gold') : kLang.t('ขายทองคำ', 'Sell gold')),
                  ),
                ),
              ),
            ),
          ),
        ]);
      },
    );
  }
}

class GoldPage extends StatelessWidget {
  const GoldPage({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(appBar: AppBar(title: const Text('Gold')), body: const GoldPanel());
}
