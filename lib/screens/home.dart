import 'package:flutter/material.dart';
import '../main.dart';
import '../ui/dime.dart';
import 'invest.dart';

class HomeScreen extends StatefulWidget {
  final void Function(int) onNavigate;
  const HomeScreen({super.key, required this.onNavigate});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final pc = PageController(viewportFraction: 0.9);
  int page = 0;
  int watchTab = 0;

  static const _gradients = [
    [Color(0xFF0B8A3A), Color(0xFF29D765)],
    [Color(0xFF3A1E9C), Color(0xFF7B4CF5)],
    [Color(0xFF6B4A0F), Color(0xFFD9A62A)],
  ];

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) {
        final indices = [
          ('SET', '1,190.06', 0.29, const Color(0xFF1F4E9E)),
          ('BTCUSD', '87,283.00', 1.44, const Color(0xFFF7931A)),
          ('ETHUSD', '2,078.35', 3.61, const Color(0xFF627EEA)),
          ('USDTHB', api.fxBuy.toStringAsFixed(2), -0.12, const Color(0xFF2E7D32)),
        ];
        final watch = api.assets.values.where((a) => a.market == (watchTab == 0 ? 'US' : watchTab == 1 ? 'TH' : 'FUND')).toList();
        return SafeArea(
          bottom: false,
          child: ListView(padding: const EdgeInsets.only(bottom: 24), children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 12, 8),
              child: Row(children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: const BoxDecoration(color: DC.mintSoft, shape: BoxShape.circle),
                  child: ClipOval(child: Image.asset('assets/img/character_default.png', fit: BoxFit.cover)),
                ),
                const SizedBox(width: 10),
                Expanded(child: Text('Hi, ${api.customerName.split(' ').first}!', maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(20, w: FontWeight.w700))),
                IconButton(onPressed: () {}, icon: const Icon(DI.search, color: DC.ink)),
                Stack(children: [
                  IconButton(onPressed: () {}, icon: const Icon(DI.notification, color: DC.ink)),
                  const Positioned(right: 12, top: 12, child: CircleAvatar(radius: 4, backgroundColor: DC.down)),
                ]),
              ]),
            ),
            SizedBox(
              height: 140,
              child: PageView.builder(
                controller: pc,
                itemCount: api.banners.length,
                onPageChanged: (i) => setState(() => page = i),
                itemBuilder: (_, i) {
                  final b = api.banners[i];
                  return Container(
                    key: Key('banner_$i'),
                    margin: const EdgeInsets.symmetric(horizontal: 6),
                    padding: const EdgeInsets.fromLTRB(18, 16, 18, 16),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(16),
                      gradient: LinearGradient(colors: _gradients[i % 3]),
                    ),
                    child: Row(children: [
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.center, children: [
                          Text(b['title']!, maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(17, w: FontWeight.w700, c: Colors.white)),
                          Text(b['body']!, maxLines: 2, overflow: TextOverflow.ellipsis, style: ts(13, c: Colors.white.withValues(alpha: 0.9))),
                          const SizedBox(height: 10),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                            decoration: BoxDecoration(color: DC.mint, borderRadius: BorderRadius.circular(20)),
                            child: Text('อ่านเลย', style: ts(12, w: FontWeight.w600)),
                          ),
                        ]),
                      ),
                      Icon([DI.explore, DI.interestBag, DI.starFilled][i % 3], size: 64, color: Colors.white.withValues(alpha: 0.85)),
                    ]),
                  );
                },
              ),
            ),
            const SizedBox(height: 8),
            Row(mainAxisAlignment: MainAxisAlignment.center, children: [
              for (var i = 0; i < api.banners.length; i++)
                AnimatedContainer(
                  duration: const Duration(milliseconds: 200),
                  margin: const EdgeInsets.symmetric(horizontal: 3),
                  width: i == page ? 16 : 6,
                  height: 6,
                  decoration: BoxDecoration(color: i == page ? DC.ink : DC.grey2, borderRadius: BorderRadius.circular(3)),
                ),
            ]),
            const SizedBox(height: 14),
            SizedBox(
              height: 96,
              child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 16), children: [
                for (final ix in indices)
                  Container(
                    width: 112,
                    margin: const EdgeInsets.only(right: 8),
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(border: Border.all(color: DC.line), borderRadius: BorderRadius.circular(12)),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Row(children: [CircleAvatar(radius: 6, backgroundColor: ix.$4), const SizedBox(width: 6), Flexible(child: Text(ix.$1, maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(12, w: FontWeight.w600)))]),
                      const SizedBox(height: 6),
                      ChangeLine(ix.$3, size: 12),
                      Text(ix.$2, style: ts(12, c: DC.grey)),
                    ]),
                  ),
              ]),
            ),
            const SizedBox(height: 12),
            GestureDetector(
              key: const Key('homeMyAssets'),
              onTap: () => widget.onNavigate(3),
              child: WhiteCard(
                child: Row(children: [
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('My Assets', style: ts(13, c: DC.grey)),
                      const SizedBox(height: 4),
                      Text('${money(api.totalThb)} THB', key: const Key('totalAssets'), style: ts(22, w: FontWeight.w700)),
                      const SizedBox(height: 2),
                      const ChangeLine(0.84, suffix: 'Today', size: 12),
                    ]),
                  ),
                  const Icon(DI.chevronRight, color: DC.ink),
                ]),
              ),
            ),
            const SectionHeader('Top Stories', trailing: Icon(DI.chevronDown, color: DC.ink)),
            WhiteCard(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  const SymbolAvatar('VOO', size: 22),
                  const SizedBox(width: 6),
                  Text('VOO', style: ts(14, w: FontWeight.w600)),
                  const SizedBox(width: 6),
                  const DTag('Hot!', fg: Color(0xFFB45309), bg: Color(0xFFFFE7B3)),
                  const Spacer(),
                  const Icon(DI.arrowRight, size: 18),
                ]),
                const SizedBox(height: 8),
                Text('ดัชนี S&P 500 บวก 1.1% ทำสถิติสูงสุดใหม่ หลังตัวเลขเงินเฟ้อ CPI ต่ำกว่าที่คาด ช่วยหนุนความหวังการลดดอกเบี้ย',
                    style: ts(14, h: 1.5), maxLines: 3, overflow: TextOverflow.ellipsis),
                const SizedBox(height: 8),
                Text('investors.com · 2 ชั่วโมง', style: ts(12, c: DC.grey)),
              ]),
            ),
            SectionHeader('Watchlist', trailing: Row(children: [const Icon(DI.add, size: 22), const SizedBox(width: 16), const Icon(DI.chevronDown, size: 22)])),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Wrap(children: [
                for (final (i, l) in ['US Stock', 'Thai Stock', 'Mutual Fund'].indexed)
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(l, style: ts(12, w: FontWeight.w500, c: watchTab == i ? Colors.white : DC.ink)),
                      selected: watchTab == i,
                      showCheckmark: false,
                      selectedColor: DC.ink,
                      backgroundColor: Colors.white,
                      side: BorderSide(color: watchTab == i ? DC.ink : DC.line),
                      shape: const StadiumBorder(),
                      onSelected: (_) => setState(() => watchTab = i),
                    ),
                  ),
              ]),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 10, 20, 4),
              child: Row(children: [Text('${watch.length} Items', style: ts(12, c: DC.grey)), const Spacer(), Text('Daily Percent Change', style: ts(12, c: DC.grey))]),
            ),
            for (final a in watch)
              InkWell(
                key: Key('watch_${a.symbol}'),
                onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => AssetDetailPage(symbol: a.symbol))),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 10),
                  child: Row(children: [
                    SizedBox(
                      width: 110,
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        DTag(a.market == 'US' ? 'US Stock' : a.market == 'TH' ? 'Thai Stock' : 'Fund'),
                        const SizedBox(height: 4),
                        Text(a.symbol, maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(14, w: FontWeight.w600)),
                      ]),
                    ),
                    Expanded(child: AreaChart(pricePath(a.symbol, a.changePct, n: 30), height: 28, fill: false, color: a.changePct >= 0 ? DC.up : DC.down)),
                    const SizedBox(width: 12),
                    Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                      ChangeLine(a.changePct == 0 ? 1.08 : a.changePct, size: 12),
                      Text(money(a.price), style: ts(14, w: FontWeight.w600)),
                    ]),
                  ]),
                ),
              ),
          ]),
        );
      },
    );
  }

  @override
  void dispose() {
    pc.dispose();
    super.dispose();
  }
}

