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
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 56),
              decoration: const BoxDecoration(
                gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xFF00703C), kGreen, Color(0xFF3CC47C)]),
                borderRadius: BorderRadius.vertical(bottom: Radius.circular(28)),
              ),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Container(
                    width: 36,
                    height: 36,
                    alignment: Alignment.center,
                    decoration: const BoxDecoration(color: Colors.white, shape: BoxShape.circle),
                    child: const Text('K', style: TextStyle(color: kGreen, fontSize: 20, fontWeight: FontWeight.w900)),
                  ),
                  const SizedBox(width: 10),
                  Expanded(child: Text('Hi, ${api.customerName.split(' ').first}', key: const Key('greeting'), style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w700))),
                  const Icon(Icons.notifications_none, color: Colors.white),
                ]),
                const SizedBox(height: 18),
                const Text('Total assets', style: TextStyle(color: Colors.white70)),
                Text(thb(api.totalThb), key: const Key('totalAssets'), style: const TextStyle(color: Colors.white, fontSize: 32, fontWeight: FontWeight.w800)),
                const SizedBox(height: 6),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(color: Colors.white24, borderRadius: BorderRadius.circular(20)),
                  child: Text('K Points ${api.points}', style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600, fontSize: 12)),
                ),
              ]),
            ),
            Container(
              transform: Matrix4.translationValues(0, -36, 0),
              margin: const EdgeInsets.symmetric(horizontal: 16),
              padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 4),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(20),
                boxShadow: const [BoxShadow(color: Color(0x1A00502A), blurRadius: 18, offset: Offset(0, 6))],
              ),
              child: Wrap(
                runSpacing: 8,
                alignment: WrapAlignment.spaceAround,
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
                leading: CircleAvatar(
                  backgroundColor: const Color(0xFFDDF5E6),
                  child: Text(a.symbol.substring(0, 1), style: const TextStyle(color: kGreen, fontWeight: FontWeight.w800)),
                ),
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
        width: 104,
        child: InkWell(
          key: Key(key),
          onTap: onTap,
          borderRadius: BorderRadius.circular(12),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Column(children: [
              Container(
                width: 46,
                height: 46,
                decoration: BoxDecoration(color: const Color(0xFFE8F7EE), borderRadius: BorderRadius.circular(14)),
                child: Icon(icon, color: kGreen),
              ),
              const SizedBox(height: 6),
              Text(label, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
            ]),
          ),
        ),
      );
}
