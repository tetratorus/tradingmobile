import 'package:flutter/material.dart';
import '../api/mock_api.dart';
import '../main.dart';
import '../ui/dime.dart';

class InvestScreen extends StatefulWidget {
  const InvestScreen({super.key});
  @override
  State<InvestScreen> createState() => _InvestScreenState();
}

class _InvestScreenState extends State<InvestScreen> {
  int tab = 0;
  static const _tabs = [('itab_us', 'US Stock'), ('itab_th', 'Thai Stock'), ('itab_fund', 'Mutual Fund'), ('itab_gold', 'Gold')];

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) {
        final market = ['US', 'TH', 'FUND', 'GOLD'][tab];
        final list = api.assets.values.where((a) => a.market == market).toList();
        return SafeArea(
          bottom: false,
          child: ListView(padding: const EdgeInsets.only(bottom: 24), children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 12, 4),
              child: Row(children: [
                Text('Invest', style: ts(26, w: FontWeight.w700)),
                const Spacer(),
                IconButton(onPressed: () {}, icon: const Icon(DI.search, color: DC.ink)),
              ]),
            ),
            SizedBox(
              height: 44,
              child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 16), children: [
                for (final (i, t) in _tabs.indexed)
                  GestureDetector(
                    key: Key(t.$1),
                    onTap: () => setState(() => tab = i),
                    child: Container(
                      margin: const EdgeInsets.only(right: 8, top: 4, bottom: 4),
                      padding: const EdgeInsets.symmetric(horizontal: 16),
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: tab == i ? DC.ink : Colors.white,
                        border: Border.all(color: tab == i ? DC.ink : DC.line),
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: Text(t.$2, style: ts(13, w: FontWeight.w500, c: tab == i ? Colors.white : DC.ink)),
                    ),
                  ),
              ]),
            ),
            if (tab == 0) _promo('Dime! Guru Portfolios', 'Follow how top investors build their ports', DI.userGroup, 'openSocial',
                () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const GuruPage()))),
            if (tab == 2) _promo('E-Class funds', 'No front-end fee, start with just 1 THB', DI.fundBag, 'fundPromo', null),
            if (tab == 3)
              _goldCard(context)
            else ...[
              SectionHeader(tab == 2 ? 'Popular Funds' : 'Popular', trailing: Text('See All', style: ts(13, w: FontWeight.w600, c: DC.purple))),
              for (final a in list) _row(context, a),
            ],
          ]),
        );
      },
    );
  }

  Widget _promo(String title, String body, IconData icon, String key, VoidCallback? onTap) => GestureDetector(
        key: Key(key),
        onTap: onTap,
        child: Container(
          margin: const EdgeInsets.fromLTRB(16, 12, 16, 0),
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(16),
            gradient: const LinearGradient(colors: [Color(0xFF5A2DE0), Color(0xFF8B5CF6)]),
          ),
          child: Row(children: [
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(title, style: ts(16, w: FontWeight.w700, c: Colors.white)),
                const SizedBox(height: 2),
                Text(body, style: ts(12, c: Colors.white70)),
              ]),
            ),
            Icon(icon, color: DC.mint, size: 40),
          ]),
        ),
      );

  Widget _row(BuildContext context, Asset a) {
    final isFund = a.market == 'FUND';
    return InkWell(
      key: Key('asset_${a.symbol}'),
      onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => AssetDetailPage(symbol: a.symbol))),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
        child: Row(children: [
          isFund
              ? Container(
                  width: 40,
                  height: 40,
                  decoration: BoxDecoration(color: DC.purpleSoft, borderRadius: BorderRadius.circular(10)),
                  child: const Icon(DI.fundBag, color: DC.purple))
              : SymbolAvatar(a.symbol),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(a.symbol, style: ts(15, w: FontWeight.w600)),
              Text(a.name, maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(12, c: DC.grey)),
            ]),
          ),
          Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
            Text('${money(a.price, dp: isFund ? 4 : 2)} ${a.market == 'US' ? 'USD' : 'THB'}', style: ts(14, w: FontWeight.w600)),
            ChangeLine(isFund ? 12.4 : (a.changePct == 0 ? 0.95 : a.changePct), suffix: isFund ? '1Y' : null, size: 12),
          ]),
        ]),
      ),
    );
  }

  Widget _goldCard(BuildContext context) {
    final g = api.assets['GOLD']!;
    return Padding(
      padding: const EdgeInsets.only(top: 16),
      child: Column(children: [
        WhiteCard(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              const SymbolAvatar('GOLD', size: 40),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('YLG-GOLD', style: ts(18, w: FontWeight.w700, c: DC.gold)),
                  Text(g.name, style: ts(12, c: DC.grey)),
                ]),
              ),
              const DTag('Gold', fg: DC.gold, bg: DC.goldSoft),
            ]),
            const SizedBox(height: 12),
            Text('${money(g.price)} THB/g', style: ts(22, w: FontWeight.w700)),
            const ChangeLine(1.55, suffix: 'Today'),
            const SizedBox(height: 8),
            AreaChart(pricePath('gold', 5), height: 110, color: DC.up),
            const SizedBox(height: 8),
            Text('My Gold  ${api.goldGram.toStringAsFixed(4)} g  ≈ ${money(api.goldThb)} THB', key: const Key('goldHolding'), style: ts(13, w: FontWeight.w500)),
          ]),
        ),
        const SizedBox(height: 16),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Buy Amount (THB)', style: ts(13, c: DC.grey)),
            const SizedBox(height: 6),
            _GoldBuy(),
          ]),
        ),
      ]),
    );
  }
}

class _GoldBuy extends StatefulWidget {
  @override
  State<_GoldBuy> createState() => _GoldBuyState();
}

class _GoldBuyState extends State<_GoldBuy> {
  final c = TextEditingController();
  @override
  Widget build(BuildContext context) => Column(children: [
        TextField(
          key: const Key('goldAmount'),
          controller: c,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          style: ts(18, w: FontWeight.w600),
          decoration: const InputDecoration(hintText: 'Min. 100 THB', suffixText: 'THB'),
        ),
        const SizedBox(height: 8),
        Row(children: [Text('Fee', style: ts(12, c: DC.grey)), const Spacer(), Text('0.00 THB', style: ts(12, w: FontWeight.w600, c: DC.up))]),
        const SizedBox(height: 16),
        DimeButton('Buy', key: const Key('goldSubmit'), onPressed: () async {
          final v = double.tryParse(c.text) ?? 0;
          if (await dimeAction(context, () => api.tradeGold(buy: true, thb: v), 'Bought ${money(v)} THB of YLG-GOLD')) c.clear();
        }),
      ]);
}

class AssetDetailPage extends StatelessWidget {
  final String symbol;
  const AssetDetailPage({super.key, required this.symbol});

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) {
        final a = api.assets[symbol]!;
        final isUs = a.market == 'US', isFund = a.market == 'FUND';
        final ccy = isUs ? 'USD' : 'THB';
        final tags = isUs
            ? [const DTag('US Stock'), const SizedBox(height: 4), const DTag('NASDAQ', fg: DC.ink, bg: DC.bg)]
            : isFund
                ? [const DTag('Mutual Fund'), const SizedBox(height: 4), const DTag('E-Class', fg: DC.up, bg: DC.mintSoft)]
                : [const DTag('Thai Stock'), const SizedBox(height: 4), const DTag('SET', fg: DC.ink, bg: DC.bg)];
        final today = a.changePct == 0 ? 0.95 : a.changePct;
        final h = api.holdings[symbol];
        return Scaffold(
          backgroundColor: Colors.white,
          appBar: const DimeAppBar(actions: [Padding(padding: EdgeInsets.only(right: 12), child: Icon(DI.share, color: DC.ink))]),
          body: ListView(padding: const EdgeInsets.fromLTRB(20, 4, 20, 20), children: [
            Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Expanded(child: Text(a.name.toUpperCase(), style: ts(12, c: DC.grey, h: 1.4))),
              Column(crossAxisAlignment: CrossAxisAlignment.end, children: tags),
            ]),
            Text(a.symbol, style: ts(isFund ? 24 : 30, w: FontWeight.w700, c: DC.purple)),
            const SizedBox(height: 6),
            Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
              Text(money(a.price, dp: isFund ? 4 : 2), style: ts(30, w: FontWeight.w700)),
              const SizedBox(width: 4),
              Padding(padding: const EdgeInsets.only(bottom: 6), child: Text(ccy, style: ts(12, w: FontWeight.w600))),
              if (isUs) ...[
                const SizedBox(width: 6),
                Flexible(child: Padding(padding: const EdgeInsets.only(bottom: 6), child: Text('≈ ${money(a.price * api.fxSell)} THB', maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(14, w: FontWeight.w600)))),
              ],
            ]),
            const SizedBox(height: 4),
            Text.rich(TextSpan(children: [
              TextSpan(text: isFund ? 'NAV at : ' : 'Price at : ', style: ts(12, w: FontWeight.w600)),
              TextSpan(text: '12 Dec 2026 - 11:45:50 AM', style: ts(12, c: DC.grey)),
            ])),
            Row(children: [
              Text(isUs ? 'NASDAQ: ' : isFund ? 'Fund: ' : 'SET: ', style: ts(12, w: FontWeight.w600)),
              Text(isFund ? 'Open for orders' : 'Market Open', style: ts(12, c: DC.grey)),
              const SizedBox(width: 4),
              const CircleAvatar(radius: 3, backgroundColor: DC.up),
            ]),
            const SizedBox(height: 14),
            ChangeLine(today, suffix: 'Today', size: 15),
            const SizedBox(height: 2),
            ChangeLine(isFund ? 12.4 : 2.06 + today * 10, suffix: 'Past 1 Y', size: 15),
            const SizedBox(height: 8),
            AreaChart(pricePath(symbol, 8), height: 200, bars: !isFund),
            const SizedBox(height: 12),
            Row(mainAxisAlignment: MainAxisAlignment.spaceAround, children: [
              for (final p in ['1D', '5D', '1M', '6M', 'YTD', '1Y', '5Y'])
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                  decoration: BoxDecoration(color: p == '1D' ? DC.purple : null, borderRadius: BorderRadius.circular(8)),
                  child: Text(p, style: ts(12, w: FontWeight.w500, c: p == '1D' ? Colors.white : DC.grey)),
                ),
            ]),
            const SizedBox(height: 18),
            if (h != null)
              WhiteCard(
                key: const Key('myPosition'),
                margin: EdgeInsets.zero,
                child: Row(children: [
                  Expanded(child: Text('My Position', style: ts(14, w: FontWeight.w600))),
                  Text('${h.qty.toStringAsFixed(isUs ? 4 : 2)} ${isFund ? 'units' : 'shares'}', style: ts(14)),
                ]),
              ),
            const SizedBox(height: 12),
            Row(children: [
              for (final f in isFund
                  ? [('E', 'E-Class'), ('RMF', 'Tax Saving'), ('5★', 'Morningstar'), ('Div', 'No Dividend')]
                  : [('CS', 'Common Stock'), ('', 'Mid Cap'), ('', 'Financials'), ('', 'Have Dividend')])
                Expanded(
                  child: Container(
                    margin: const EdgeInsets.symmetric(horizontal: 3),
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    decoration: BoxDecoration(border: Border.all(color: DC.line), borderRadius: BorderRadius.circular(10)),
                    child: Column(children: [
                      f.$1.isEmpty ? const Icon(DI.info, size: 18) : Text(f.$1, style: ts(13, w: FontWeight.w700)),
                      const SizedBox(height: 4),
                      Text(f.$2, textAlign: TextAlign.center, style: ts(10, c: DC.ink)),
                    ]),
                  ),
                ),
            ]),
          ]),
          bottomNavigationBar: SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 8),
              child: Row(children: [
                Container(
                  width: 52,
                  height: 52,
                  decoration: BoxDecoration(border: Border.all(color: DC.ink, width: 1.2), borderRadius: BorderRadius.circular(12)),
                  child: const Icon(DI.add, color: DC.ink),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: DimeButton('Buy', key: const Key('buyButton'), onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => OrderPage(symbol: symbol)))),
                ),
              ]),
            ),
          ),
        );
      },
    );
  }
}

class OrderPage extends StatefulWidget {
  final String symbol;
  const OrderPage({super.key, required this.symbol});
  @override
  State<OrderPage> createState() => _OrderPageState();
}

class _OrderPageState extends State<OrderPage> {
  final amount = TextEditingController();

  @override
  Widget build(BuildContext context) {
    final a = api.assets[widget.symbol]!;
    final isUs = a.market == 'US', isTh = a.market == 'TH', isFund = a.market == 'FUND';
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) => Scaffold(
        backgroundColor: Colors.white,
        appBar: DimeAppBar(title: 'Buy ${a.symbol}', subtitle: isUs ? 'US Stock' : isTh ? 'Thai Stock' : 'Mutual Fund'),
        body: ListView(padding: const EdgeInsets.all(20), children: [
          Row(children: [
            isFund ? const Icon(DI.fundBag, color: DC.purple, size: 36) : SymbolAvatar(a.symbol, size: 36),
            const SizedBox(width: 10),
            Expanded(child: Text(a.name, style: ts(14, w: FontWeight.w500))),
            Text('${money(a.price, dp: isFund ? 4 : 2)} ${isUs ? 'USD' : 'THB'}', style: ts(14, w: FontWeight.w600)),
          ]),
          const SizedBox(height: 20),
          if (!isFund) ...[
            Text('Order Type', style: ts(13, c: DC.grey)),
            const SizedBox(height: 6),
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(color: DC.bg, borderRadius: BorderRadius.circular(12)),
              child: Row(children: [Text('Market Order', style: ts(15, w: FontWeight.w500)), const Spacer(), const Icon(DI.chevronDown, size: 18)]),
            ),
            const SizedBox(height: 16),
          ],
          Text(isTh ? 'Volume (Shares)' : isUs ? 'Amount (USD)' : 'Amount (THB)', style: ts(13, c: DC.grey)),
          const SizedBox(height: 6),
          TextField(
            key: const Key('orderAmount'),
            controller: amount,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            style: ts(22, w: FontWeight.w600),
            decoration: InputDecoration(hintText: isTh ? '100' : isUs ? 'Min. 1.50' : 'Min. 1', suffixText: isTh ? 'Shares' : isUs ? 'USD' : 'THB'),
          ),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(child: Text(isUs ? 'Buying Power' : 'Dime! Save Balance', style: ts(12, c: DC.grey))),
            Text(isUs ? '${money(api.fcdUsd)} USD' : '${money(api.saveThb)} THB', style: ts(12, w: FontWeight.w600)),
          ]),
          if (isTh) Padding(padding: const EdgeInsets.only(top: 6), child: Text('Board lot: 100 shares', style: ts(12, c: DC.grey))),
          if (isUs) Padding(padding: const EdgeInsets.only(top: 6), child: Text('Commission-free · fractional shares', style: ts(12, c: DC.up))),
          if (isFund) ...[
            const SizedBox(height: 20),
            WhiteCard(
              margin: EdgeInsets.zero,
              child: Row(children: [
                const Icon(DI.calendar, color: DC.purple),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('Investment Schedule', style: ts(14, w: FontWeight.w600)),
                    Text(
                      api.dcaPlans.any((p) => p.symbol == a.symbol) ? 'Monthly on day 25 · Active' : 'Invest automatically every month (DCA)',
                      key: const Key('dcaStatus'),
                      style: ts(12, c: DC.grey),
                    ),
                  ]),
                ),
                TextButton(
                  key: const Key('setDca'),
                  onPressed: () {
                    final v = double.tryParse(amount.text) ?? 0;
                    dimeAction(context, () => api.createDca(symbol: a.symbol, amount: v, day: 25), 'Schedule created: ${money(v)} THB monthly');
                  },
                  child: Text('Set Schedule', style: ts(13, w: FontWeight.w600, c: DC.purple)),
                ),
              ]),
            ),
          ],
        ]),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 8),
            child: DimeButton('Review Order', key: const Key('placeOrder'), onPressed: () => _submit(a)),
          ),
        ),
      ),
    );
  }

  Future<void> _submit(Asset a) async {
    final v = double.tryParse(amount.text) ?? 0;
    final ok = await dimeAction(
      context,
      () => switch (a.market) {
        'US' => api.orderUs(symbol: a.symbol, buy: true, usd: v),
        'TH' => api.orderTh(symbol: a.symbol, buy: true, qty: v.toInt()),
        _ => api.buyFund(symbol: a.symbol, thb: v),
      },
      'Order placed: Buy ${a.symbol}',
    );
    if (ok && mounted) Navigator.of(context).pop();
  }
}

class GuruPage extends StatelessWidget {
  const GuruPage({super.key});
  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: api,
        builder: (context, _) => Scaffold(
          backgroundColor: DC.bg,
          appBar: const DimeAppBar(title: 'Guru Portfolios'),
          body: ListView(padding: const EdgeInsets.symmetric(vertical: 12), children: [
            for (final g in api.gurus)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: WhiteCard(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Row(children: [
                      CircleAvatar(radius: 20, backgroundColor: DC.purpleSoft, child: Text(g.owner[0], style: ts(16, w: FontWeight.w700, c: DC.purple))),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(g.title, style: ts(15, w: FontWeight.w600)),
                          Text('by ${g.owner} · ${money(g.followers, dp: 0)} followers', style: ts(12, c: DC.grey)),
                        ]),
                      ),
                      OutlinedButton.icon(
                        key: Key('follow_${g.id}'),
                        style: OutlinedButton.styleFrom(
                          backgroundColor: g.following ? DC.ink : Colors.white,
                          side: const BorderSide(color: DC.ink),
                          shape: const StadiumBorder(),
                        ),
                        onPressed: () => dimeAction(context, () => api.toggleFollow(g.id), g.following ? 'Unfollowed ${g.title}' : 'Following ${g.title}'),
                        icon: Icon(g.following ? DI.following : DI.follow, size: 16, color: g.following ? Colors.white : DC.ink),
                        label: Text(g.following ? 'Following' : 'Follow', style: ts(12, w: FontWeight.w600, c: g.following ? Colors.white : DC.ink)),
                      ),
                    ]),
                    const SizedBox(height: 12),
                    Row(children: [
                      ChangeLine(g.ytd, suffix: 'YTD', size: 14),
                      const Spacer(),
                      for (final s in g.top) Padding(padding: const EdgeInsets.only(left: 4), child: SymbolAvatar(s, size: 26)),
                    ]),
                  ]),
                ),
              ),
          ]),
        ),
      );
}
