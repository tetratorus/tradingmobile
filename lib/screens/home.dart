import 'package:flutter/material.dart';
import '../format.dart';
import '../main.dart';
import 'invest.dart';
import 'wallet.dart';
import 'portfolio.dart';

class HomeScreen extends StatelessWidget {
  final void Function(int) onNavigate;
  const HomeScreen({super.key, required this.onNavigate});

  void _push(BuildContext c, Widget w) => Navigator.of(c).push(MaterialPageRoute(builder: (_) => w));

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) {
        final trending = ['NVDA', 'AAPL', 'TSLA', 'KBANK'].map((s) => api.assets[s]!).toList();
        return ListView(
          key: const Key('homeList'),
          children: [
            Container(
              color: kGreen,
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('Hi, ${api.customerName.split(' ').first}', key: const Key('greeting'), style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w700)),
                const SizedBox(height: 12),
                const Text('Total assets', style: TextStyle(color: Colors.white70)),
                Text(thb(api.totalThb), key: const Key('totalAssets'), style: const TextStyle(color: Colors.white, fontSize: 30, fontWeight: FontWeight.w800)),
                Text('K Points ${api.points}', style: const TextStyle(color: Colors.white70)),
              ]),
            ),
            Padding(
              padding: const EdgeInsets.all(12),
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                alignment: WrapAlignment.spaceBetween,
                children: [
                  _action(context, 'qa_transfer', Icons.send, 'Transfer', () => _push(context, const TransferPage())),
                  _action(context, 'qa_fx', Icons.currency_exchange, 'Exchange', () => _push(context, const FxPage())),
                  _action(context, 'qa_gold', Icons.diamond_outlined, 'Gold', () => _push(context, const GoldPage())),
                  _action(context, 'qa_card', Icons.credit_card, 'Card', () => _push(context, const CardPage())),
                  _action(context, 'qa_missions', Icons.emoji_events_outlined, 'Missions', () => _push(context, const MissionsPage())),
                  _action(context, 'qa_social', Icons.groups_outlined, 'Gurus', () => _push(context, const SocialPage())),
                ],
              ),
            ),
            SizedBox(
              height: 112,
              child: ListView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 12),
                children: [
                  for (final b in api.banners)
                    Container(
                      width: 260,
                      margin: const EdgeInsets.only(right: 10),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        gradient: const LinearGradient(colors: [Color(0xFF0B7A3E), kGreen]),
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(b['title']!, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 16)),
                        const SizedBox(height: 4),
                        Flexible(child: Text(b['body']!, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white70))),
                      ]),
                    ),
                ],
              ),
            ),
            const SectionTitle('Trending now'),
            for (final a in trending)
              ListTile(
                tileColor: Colors.white,
                title: Text(a.symbol, style: const TextStyle(fontWeight: FontWeight.w700)),
                subtitle: Text(a.name),
                trailing: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.end, children: [
                  Text(a.market == 'US' ? usd(a.price) : thb(a.price)),
                  ChangeText(a.changePct),
                ]),
                onTap: () => _push(context, AssetDetailPage(symbol: a.symbol)),
              ),
            const SizedBox(height: 16),
          ],
        );
      },
    );
  }

  Widget _action(BuildContext c, String key, IconData icon, String label, VoidCallback onTap) => SizedBox(
        width: 100,
        child: InkWell(
          key: Key(key),
          onTap: onTap,
          borderRadius: BorderRadius.circular(12),
          child: Container(
            padding: const EdgeInsets.symmetric(vertical: 12),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12)),
            child: Column(children: [Icon(icon, color: kGreen), const SizedBox(height: 4), Text(label)]),
          ),
        ),
      );
}
