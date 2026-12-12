import 'package:flutter/material.dart';
import '../main.dart';
import '../ui/dime.dart';
import 'invest.dart';

class AssetsScreen extends StatelessWidget {
  const AssetsScreen({super.key});

  static const _colors = {
    'Cash (THB)': Color(0xFF00CA45),
    'Cash (USD)': Color(0xFFB5E61D),
    'US stocks': Color(0xFF6B3CE9),
    'Thai stocks': Color(0xFF1E7BFE),
    'Funds': Color(0xFFFF7A45),
    'Gold': Color(0xFFC8961B),
  };

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) {
        final alloc = api.allocation;
        final total = alloc.values.fold(0.0, (s, v) => s + v);
        final pl = api.holdings.keys.fold(0.0, (s, k) => s + api.valueThb(k) - api.costThb(k));
        final groups = {'US': 'US Stock', 'TH': 'Thai Stock', 'FUND': 'Mutual Fund'};
        return SafeArea(
          bottom: false,
          child: ListView(padding: const EdgeInsets.only(bottom: 24), children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 0),
              child: Row(children: [Text('My Assets', style: ts(26, w: FontWeight.w700)), const Spacer(), const Icon(DI.eyeOpen)]),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 0),
              child: Row(children: [
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('Total Asset Value', style: ts(13, c: DC.grey)),
                    Text('${money(total)} THB', key: const Key('assetsTotal'), style: ts(26, w: FontWeight.w700)),
                    const SizedBox(height: 4),
                    Row(children: [
                      Text('Unrealized P/L ', style: ts(12, c: DC.grey)),
                      Flexible(child: Text('${pl >= 0 ? '+' : ''}${money(pl)} THB', maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(12, w: FontWeight.w600, c: pl >= 0 ? DC.up : DC.down))),
                    ]),
                  ]),
                ),
                Image.asset('assets/img/my_assets_1d_change_b_boy_character.png', width: 90),
              ]),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 8),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(6),
                child: SizedBox(
                  height: 12,
                  child: Row(children: [
                    for (final e in alloc.entries)
                      if (e.value > 0) Expanded(flex: (e.value / total * 1000).round().clamp(1, 1000), child: Container(color: _colors[e.key])),
                  ]),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: Wrap(spacing: 14, runSpacing: 6, children: [
                for (final e in alloc.entries)
                  Row(mainAxisSize: MainAxisSize.min, children: [
                    CircleAvatar(radius: 4, backgroundColor: _colors[e.key]),
                    const SizedBox(width: 5),
                    Text('${e.key} ${(e.value / total * 100).toStringAsFixed(1)}%', style: ts(11, c: DC.grey)),
                  ]),
              ]),
            ),
            const SizedBox(height: 8),
            for (final g in groups.entries)
              if (api.holdings.keys.any((k) => api.assets[k]!.market == g.key)) ...[
                SectionHeader(g.value),
                WhiteCard(
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  child: Column(children: [
                    for (final k in api.holdings.keys.where((k) => api.assets[k]!.market == g.key))
                      InkWell(
                        key: Key('holding_$k'),
                        onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => AssetDetailPage(symbol: k))),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
                          child: Row(children: [
                            g.key == 'FUND' ? const Icon(DI.fundBag, color: DC.purple, size: 32) : SymbolAvatar(k, size: 32),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                Text(k, style: ts(14, w: FontWeight.w600)),
                                Text('${api.holdings[k]!.qty.toStringAsFixed(g.key == 'US' ? 4 : 2)} ${g.key == 'FUND' ? 'units' : 'shares'}', style: ts(11, c: DC.grey)),
                              ]),
                            ),
                            Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
                              Text('${money(api.valueThb(k))} THB', style: ts(13, w: FontWeight.w600)),
                              Builder(builder: (_) {
                                final c = api.costThb(k);
                                final p = c == 0 ? 0.0 : (api.valueThb(k) - c) / c * 100;
                                return Text(pct(p), style: ts(11, w: FontWeight.w600, c: p >= 0 ? DC.up : DC.down));
                              }),
                            ]),
                          ]),
                        ),
                      ),
                  ]),
                ),
              ],
            const SectionHeader('Gold'),
            WhiteCard(
              child: Row(children: [
                const SymbolAvatar('GOLD', size: 32),
                const SizedBox(width: 10),
                Expanded(child: Text('YLG-GOLD\n${api.goldGram.toStringAsFixed(4)} g', style: ts(13, w: FontWeight.w600))),
                Text('${money(api.goldThb)} THB', style: ts(13, w: FontWeight.w600)),
              ]),
            ),
          ]),
        );
      },
    );
  }
}
