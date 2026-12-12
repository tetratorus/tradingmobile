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
      listenable: Listenable.merge([api, kLang]),
      builder: (context, _) {
        final trending = ['NVDA', 'AAPL', 'TSLA', 'KBANK'].map((s) => api.assets[s]!).toList();
        return ListView(
          key: const Key('homeList'),
          children: [
            Container(
              padding: const EdgeInsets.fromLTRB(18, 14, 18, 56),
              decoration: const BoxDecoration(
                gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [kTealDark, kTeal]),
                borderRadius: BorderRadius.vertical(bottom: Radius.circular(28)),
              ),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  const KBankEmblem(size: 34),
                  const SizedBox(width: 10),
                  const KPlusWordmark(dark: true, size: 22),
                  const Spacer(),
                  const LangToggle(dark: true),
                  const SizedBox(width: 8),
                  const Icon(Icons.notifications_none, color: Colors.white, size: 22),
                ]),
                const SizedBox(height: 14),
                Text(
                  'สวัสดี, ${api.customerName.split(' ').first} · Hi, ${api.customerName.split(' ').first}',
                  key: const Key('greeting'),
                  style: const TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 4),
                const Text('สินทรัพย์รวม · Total Assets', style: TextStyle(color: Color(0xFFB7DDD7), fontSize: 12)),
                Text(thb(api.totalThb), key: const Key('totalAssets'), style: const TextStyle(color: Colors.white, fontSize: 32, fontWeight: FontWeight.w800)),
                const SizedBox(height: 8),
                Row(children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                    decoration: BoxDecoration(color: kGold.withValues(alpha: 0.22), borderRadius: BorderRadius.circular(20), border: Border.all(color: kGold.withValues(alpha: 0.5))),
                    child: Text('K Point ${api.points}', style: const TextStyle(color: kGold, fontWeight: FontWeight.w700, fontSize: 12)),
                  ),
                  const SizedBox(width: 8),
                  const Text('ธนาคารกสิกรไทย · KASIKORNBANK', style: TextStyle(color: Colors.white60, fontSize: 11)),
                ]),
              ]),
            ),
            Container(
              transform: Matrix4.translationValues(0, -36, 0),
              margin: const EdgeInsets.symmetric(horizontal: 16),
              padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 4),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(20),
                boxShadow: const [BoxShadow(color: Color(0x1A064440), blurRadius: 18, offset: Offset(0, 6))],
              ),
              child: Wrap(
                runSpacing: 8,
                alignment: WrapAlignment.spaceAround,
                children: [
                  _action(context, 'qa_transfer', Icons.send, 'โอนเงิน', 'Transfer', kGreen, () => _push(context, const TransferPage())),
                  _action(context, 'qa_fx', Icons.currency_exchange, 'แลกเงิน', 'Exchange', kAqua, () => _push(context, const FxPage())),
                  _action(context, 'qa_gold', Icons.diamond_outlined, 'ทองคำ', 'Gold', kGold, () => _push(context, const GoldPage())),
                  _action(context, 'qa_card', Icons.credit_card, 'บัตรเดบิต', 'Card', kTealDark, () => _push(context, const CardPage())),
                  _action(context, 'qa_missions', Icons.emoji_events_outlined, 'ภารกิจ', 'Missions', kGreen, () => _push(context, const MissionsPage())),
                  _action(context, 'qa_social', Icons.groups_outlined, 'กูรูพอร์ต', 'Gurus', kAqua, () => _push(context, const SocialPage())),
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
                      width: 268,
                      margin: const EdgeInsets.only(right: 10),
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        gradient: const LinearGradient(colors: [Color(0xFFC5F5E4), Color(0xFF8CE6C8)]),
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Row(children: [
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                            decoration: BoxDecoration(color: kTealDark, borderRadius: BorderRadius.circular(6)),
                            child: const Text('K+ INSIGHT', style: TextStyle(color: Colors.white, fontSize: 10, fontWeight: FontWeight.w800)),
                          ),
                        ]),
                        const SizedBox(height: 6),
                        Text(b['title']!, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: kTealDark, fontWeight: FontWeight.w800, fontSize: 15)),
                        const SizedBox(height: 2),
                        Flexible(child: Text(b['body']!, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Color(0xFF1F544E), fontSize: 12))),
                      ]),
                    ),
                ],
              ),
            ),
            const SectionTitle('หุ้นยอดนิยม · Trending now'),
            for (final a in trending)
              ListTile(
                leading: CircleAvatar(
                  backgroundColor: const Color(0xFFDDF5EC),
                  child: Text(a.symbol.substring(0, 1), style: const TextStyle(color: kTealDark, fontWeight: FontWeight.w800)),
                ),
                tileColor: Colors.white,
                title: Text(a.symbol, style: const TextStyle(fontWeight: FontWeight.w700)),
                subtitle: Text(a.name),
                trailing: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.end, children: [
                  Text(a.market == 'US' ? usd(a.price) : thb(a.price), style: const TextStyle(fontWeight: FontWeight.w600)),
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

  Widget _action(BuildContext c, String key, IconData icon, String th, String en, Color tint, VoidCallback onTap) => SizedBox(
        width: 104,
        child: InkWell(
          key: Key(key),
          onTap: onTap,
          borderRadius: BorderRadius.circular(12),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 4),
            child: Column(children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(color: tint.withValues(alpha: 0.14), shape: BoxShape.circle),
                child: Icon(icon, color: tint, size: 22),
              ),
              const SizedBox(height: 5),
              Text(th, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: kTealDark)),
              Text(en, style: const TextStyle(fontSize: 10, color: Color(0xFF6B7C78))),
            ]),
          ),
        ),
      );
}
