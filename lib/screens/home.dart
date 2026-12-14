import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../format.dart';
import '../main.dart';
import 'invest.dart';
import 'wallet.dart';
import 'portfolio.dart';
import 'tax_certificate.dart';

class HomeScreen extends StatelessWidget {
  final void Function(int) onNavigate;
  const HomeScreen({super.key, required this.onNavigate});

  void _push(BuildContext c, Widget w) => kPush(c, w);

  void _showNotifications(BuildContext context) {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
      builder: (c) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('แจ้งเตือน · Notifications', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: kTealDark)),
          const SizedBox(height: 12),
          const ListTile(
            contentPadding: EdgeInsets.zero,
            leading: CircleAvatar(backgroundColor: Color(0xFFDDF5EC), child: Icon(Icons.trending_up, color: kGreen)),
            title: Text('US Market is open', style: TextStyle(fontWeight: FontWeight.w700)),
            subtitle: Text('Fractional US stocks trading from \$1.50 · Zero commission promo'),
          ),
          const ListTile(
            contentPadding: EdgeInsets.zero,
            leading: CircleAvatar(backgroundColor: Color(0xFFFFF3DB), child: Icon(Icons.diamond_outlined, color: kGold)),
            title: Text('Gold 99.99% price alert', style: TextStyle(fontWeight: FontWeight.w700)),
            subtitle: Text('24/7 digital gold trading active in THB'),
          ),
          const ListTile(
            contentPadding: EdgeInsets.zero,
            leading: CircleAvatar(backgroundColor: Color(0xFFDDF5EC), child: Icon(Icons.emoji_events_outlined, color: kTeal)),
            title: Text('K Point mission ready', style: TextStyle(fontWeight: FontWeight.w700)),
            subtitle: Text('Complete a trade or DCA plan to claim bonus K Points'),
          ),
        ]),
      ),
    );
  }

  void _showInsight(BuildContext context, Map<String, String> b) {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
      builder: (c) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 4, 20, 28),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
            decoration: BoxDecoration(color: kTealDark, borderRadius: BorderRadius.circular(6)),
            child: const Text('K+ INSIGHT', style: TextStyle(color: Colors.white, fontSize: 10, fontWeight: FontWeight.w800)),
          ),
          const SizedBox(height: 10),
          Text(b['title']!, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800, color: kTealDark)),
          const SizedBox(height: 8),
          Text(b['body']!, style: const TextStyle(fontSize: 14, color: Color(0xFF3E5A55), height: 1.45)),
          const SizedBox(height: 18),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: () {
                Navigator.of(c).pop();
                onNavigate(1);
              },
              child: const Text('Explore investments'),
            ),
          ),
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Listenable.merge([api, kLang]),
      builder: (context, _) {
        final trending = ['NVDA', 'AAPL', 'TSLA', 'KBANK'].map((s) => api.assets[s]!).toList();
        return Stack(
          children: [
            ListView(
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
                  const SizedBox(width: 6),
                  KPressable(
                    borderRadius: BorderRadius.circular(20),
                    padding: const EdgeInsets.all(6),
                    onTap: () => _showNotifications(context),
                    child: const Icon(Icons.notifications_none, color: Colors.white, size: 22),
                  ),
                ]),
                const SizedBox(height: 14),
                Text(
                  'สวัสดี, ${api.customerName.split(' ').first} · Hi, ${api.customerName.split(' ').first}',
                  key: const Key('greeting'),
                  style: const TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 4),
                const Text('สินทรัพย์รวม · Total Assets', style: TextStyle(color: Color(0xFFB7DDD7), fontSize: 12)),
                AnimatedNumber(
                  value: api.totalThb,
                  format: thb,
                  textKey: const Key('totalAssets'),
                  style: const TextStyle(color: Colors.white, fontSize: 32, fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 8),
                Row(children: [
                  KPressable(
                    borderRadius: BorderRadius.circular(20),
                    onTap: () => _push(context, const MissionsPage()),
                    decoration: BoxDecoration(
                      color: kGold.withValues(alpha: 0.22),
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: kGold.withValues(alpha: 0.5)),
                    ),
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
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
              height: 114,
              child: ListView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 12),
                children: [
                  for (final b in api.banners)
                    Padding(
                      padding: const EdgeInsets.only(right: 10),
                      child: SizedBox(
                        width: 268,
                        child: KPressable(
                          borderRadius: BorderRadius.circular(16),
                          onTap: () => _showInsight(context, b),
                          decoration: BoxDecoration(
                            gradient: const LinearGradient(colors: [Color(0xFFC5F5E4), Color(0xFF8CE6C8)]),
                            borderRadius: BorderRadius.circular(16),
                          ),
                          padding: const EdgeInsets.all(14),
                          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                            Row(children: [
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                decoration: BoxDecoration(color: kTealDark, borderRadius: BorderRadius.circular(6)),
                                child: const Text('K+ INSIGHT', style: TextStyle(color: Colors.white, fontSize: 10, fontWeight: FontWeight.w800)),
                              ),
                              const Spacer(),
                              const Icon(Icons.arrow_forward_ios, size: 12, color: kTealDark),
                            ]),
                            const SizedBox(height: 6),
                            Text(b['title']!, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: kTealDark, fontWeight: FontWeight.w800, fontSize: 15)),
                            const SizedBox(height: 2),
                            Flexible(child: Text(b['body']!, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Color(0xFF1F544E), fontSize: 12))),
                          ]),
                        ),
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: KPressable(
                key: const Key('qa_tax'),
                color: Colors.white,
                borderRadius: BorderRadius.circular(14),
                onTap: () => _push(context, const TaxCertificatePage()),
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                child: Row(children: [
                  CircleAvatar(
                    backgroundColor: const Color(0xFFFFF3DB),
                    child: const Icon(Icons.receipt_long_outlined, color: kGold, size: 20),
                  ),
                  const SizedBox(width: 12),
                  const Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('หนังสือรับรองภาษี · Tax Certificate (50 Tawi)', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13.5, color: kTealDark)),
                      Text('Download 2026 dividend & withholding tax statement', style: TextStyle(color: Color(0xFF6B7C78), fontSize: 11.5)),
                    ]),
                  ),
                  const Icon(Icons.chevron_right, color: Color(0xFF6B7C78), size: 20),
                ]),
              ),
            ),
            const SectionTitle('หุ้นยอดนิยม · Trending now'),
            for (final a in trending)
              KPressable(
                margin: const EdgeInsets.fromLTRB(12, 0, 12, 8),
                color: Colors.white,
                borderRadius: BorderRadius.circular(14),
                onTap: () => _push(context, AssetDetailPage(symbol: a.symbol)),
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
                    Text(a.market == 'US' ? usd(a.price) : thb(a.price), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14)),
                    ChangeText(a.changePct),
                  ]),
                ]),
              ),
            const SizedBox(height: 48),
          ],
        ),
            Positioned(
              left: 12,
              bottom: 10,
              child: KPressable(
                key: const Key('resetStateHome'),
                pressedScale: 0.92,
                borderRadius: BorderRadius.circular(8),
                decoration: BoxDecoration(
                  color: Colors.white.withValues(alpha: 0.92),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: const Color(0xFFD0DEDB)),
                  boxShadow: const [BoxShadow(color: Color(0x14064440), blurRadius: 6, offset: Offset(0, 2))],
                ),
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
                onTap: () {
                  HapticFeedback.mediumImpact();
                  api.resetAll(keepSignedIn: true);
                  kLang.reset();
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('Demo state reset'), duration: Duration(seconds: 2)),
                  );
                },
                child: const Text(
                  'RESET',
                  style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, letterSpacing: 0.8, color: Color(0xFF56706B)),
                ),
              ),
            ),
          ],
        );
      },
    );
  }

  Widget _action(BuildContext c, String key, IconData icon, String th, String en, Color tint, VoidCallback onTap) => SizedBox(
        width: 104,
        child: KPressable(
          key: Key(key),
          onTap: onTap,
          pressedScale: 0.92,
          borderRadius: BorderRadius.circular(14),
          padding: const EdgeInsets.symmetric(vertical: 6),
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
      );
}
