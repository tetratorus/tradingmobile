import 'package:flutter/material.dart';
import '../format.dart';
import '../main.dart';
import '../widgets/price_chart.dart';

class InvestScreen extends StatelessWidget {
  const InvestScreen({super.key});
  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 4,
      child: Column(children: [
        const Material(
          color: Colors.white,
          child: TabBar(
            labelPadding: EdgeInsets.symmetric(horizontal: 6),
            labelStyle: TextStyle(fontFamily: 'NotoSansThai', fontSize: 13, fontWeight: FontWeight.w700),
            unselectedLabelStyle: TextStyle(fontFamily: 'NotoSansThai', fontSize: 13, fontWeight: FontWeight.w500),
            tabs: [
              Tab(key: Key('itab_us'), text: 'US stocks'),
              Tab(key: Key('itab_th'), text: 'Thai stocks'),
              Tab(key: Key('itab_fund'), text: 'Funds'),
              Tab(key: Key('itab_gold'), text: 'Gold'),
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
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: api,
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
              Text(isUs ? usd(a.price) : (isFund ? a.price.toStringAsFixed(4) : thb(a.price)),
                  key: const Key('assetPrice'), style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w800)),
              const SizedBox(width: 12),
              ChangeText(a.changePct),
            ]),
            const SizedBox(height: 4),
            const Text('ราคาเรียลไทม์ · Live price (K+ Market)', style: TextStyle(color: Color(0xFF5B7470), fontSize: 12)),
            const SizedBox(height: 12),
            PriceChart(symbol: a.symbol, price: a.price, changePct: a.changePct),
            const SizedBox(height: 12),
            Card(
              child: ListTile(
                title: const Text('Your position'),
                subtitle: Text(h == null ? 'None' : '${h.qty.toStringAsFixed(isTh ? 0 : 4)} units · ${thb(api.valueThb(a.symbol))}', key: const Key('positionText')),
              ),
            ),
            const SizedBox(height: 8),
            Card(
              child: ListTile(
                title: Text(buy || isFund ? 'Cash buying power' : 'Available to sell'),
                subtitle: Text(
                  buy || isFund
                      ? (isUs ? usd(api.fcdUsd) : thb(api.saveThb))
                      : (h == null
                          ? 'No ${a.symbol} shares held'
                          : '${h.qty.toStringAsFixed(isTh ? 0 : 4)} shares · ${isUs ? usd(h.qty * a.price) : thb(h.qty * a.price)}'),
                ),
              ),
            ),
            const SizedBox(height: 16),
            if (!isFund)
              SegmentedButton<bool>(
                segments: const [
                  ButtonSegment(value: true, label: Text('Buy'), icon: Icon(Icons.add)),
                  ButtonSegment(value: false, label: Text('Sell', key: Key('sideSell')), icon: Icon(Icons.remove)),
                ],
                selected: {buy},
                onSelectionChanged: (s) => setState(() => buy = s.first),
              ),
            const SizedBox(height: 12),
            TextField(
              key: const Key('orderAmount'),
              controller: amount,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              textInputAction: TextInputAction.done,
              decoration: InputDecoration(labelText: 'Amount ($unit)', border: const OutlineInputBorder()),
            ),
            if (isFund) ...[
              const SizedBox(height: 12),
              OutlinedButton.icon(
                key: const Key('setDca'),
                icon: const Icon(Icons.event_repeat),
                label: const Text('Auto-invest monthly (DCA) on the 25th'),
                onPressed: busy
                    ? null
                    : () async {
                        FocusScope.of(context).unfocus();
                        final v = double.tryParse(amount.text) ?? 0;
                        await runAction(context, () => api.createDca(symbol: a.symbol, amount: v, day: 25), 'DCA plan created');
                      },
              ),
              const SizedBox(height: 8),
              for (final p in api.dcaPlans.where((p) => p.symbol == a.symbol))
                ListTile(leading: const Icon(Icons.event_repeat), title: Text('DCA ${thb(p.amount)} on day ${p.dayOfMonth}')),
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
                      child: Text(isFund ? 'Buy fund' : (buy ? 'Buy ${a.symbol}' : 'Sell ${a.symbol}')),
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
    final v = double.tryParse(amount.text) ?? 0;
    setState(() => busy = true);
    final nav = Navigator.of(context);
    final ok = await runAction(
      context,
      () => isUs
          ? api.orderUs(symbol: symbol, buy: buy, usd: v)
          : isTh
              ? api.orderTh(symbol: symbol, buy: buy, qty: v.toInt())
              : api.buyFund(symbol: symbol, thb: v),
      'Order filled: ${buy ? 'bought' : 'sold'} $symbol',
    );
    if (mounted) setState(() => busy = false);
    if (ok) {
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
  final amount = TextEditingController();

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) {
        final g = api.assets['GOLD']!;
        return Column(children: [
          Expanded(
            child: GestureDetector(
              behavior: HitTestBehavior.translucent,
              onTap: () => FocusScope.of(context).unfocus(),
              child: ListView(padding: const EdgeInsets.all(16), children: [
                const Text('ทองคำ 99.99% · Gold 99.99%', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: kTealDark)),
                Row(children: [
                  Text('${thb(g.price)}/g', style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w800)),
                  const SizedBox(width: 10),
                  ChangeText(g.changePct),
                ]),
                const SizedBox(height: 12),
                PriceChart(symbol: 'GOLD', price: g.price, changePct: g.changePct),
                const SizedBox(height: 12),
                Card(child: ListTile(title: const Text('Your gold'), subtitle: Text('${api.goldGram.toStringAsFixed(4)} g · ${thb(api.goldThb)}', key: const Key('goldHolding')))),
                const SizedBox(height: 12),
                SegmentedButton<bool>(
                  segments: const [ButtonSegment(value: true, label: Text('Buy')), ButtonSegment(value: false, label: Text('Sell', key: Key('goldSell')))],
                  selected: {buy},
                  onSelectionChanged: (s) => setState(() => buy = s.first),
                ),
                const SizedBox(height: 12),
                TextField(
                  key: const Key('goldAmount'),
                  controller: amount,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  textInputAction: TextInputAction.done,
                  decoration: const InputDecoration(labelText: 'Amount (THB, min 100)', border: OutlineInputBorder()),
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
                    onPressed: () async {
                      FocusScope.of(context).unfocus();
                      final ok = await runAction(context, () => api.tradeGold(buy: buy, thb: double.tryParse(amount.text) ?? 0), buy ? 'Gold bought' : 'Gold sold');
                      if (ok) amount.clear();
                    },
                    child: Text(buy ? 'Buy gold' : 'Sell gold'),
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
