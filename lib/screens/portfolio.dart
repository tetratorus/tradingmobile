import 'package:flutter/material.dart';
import '../format.dart';
import '../main.dart';
import 'invest.dart';

class PortfolioScreen extends StatelessWidget {
  const PortfolioScreen({super.key});
  static const colors = [kAqua, kGold, kGreen, kTeal, Color(0xFF5B8DEF), Color(0xFFE56B55)];

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Listenable.merge([api, kLang]),
      builder: (context, _) {
        final alloc = api.allocation.entries.where((e) => e.value.isFinite && e.value > 0).toList();
        final rawTotal = api.totalThb;
        final total = (rawTotal.isFinite && rawTotal > 0) ? rawTotal : 1.0;
        return ListView(padding: const EdgeInsets.all(12), children: [
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: const Color(0xFFD7ECE6)),
            ),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                const KPlusWordmark(dark: false, size: 18),
                const Spacer(),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(color: const Color(0xFFE0F5EE), borderRadius: BorderRadius.circular(12)),
                  child: Text(kLang.t('สินทรัพย์ของฉัน', 'My Assets'), style: const TextStyle(color: kTealDark, fontSize: 11, fontWeight: FontWeight.w700)),
                ),
              ]),
              const SizedBox(height: 10),
              Text(kLang.t('มูลค่าสินทรัพย์รวม', 'มูลค่าสินทรัพย์รวม · Net worth'), style: const TextStyle(color: Color(0xFF5B7470), fontSize: 12)),
              AnimatedNumber(
                value: rawTotal.isFinite ? rawTotal : 0,
                format: thb,
                textKey: const Key('netWorth'),
                style: const TextStyle(color: kTealDark, fontSize: 28, fontWeight: FontWeight.w800),
              ),
                const SizedBox(height: 10),
                ClipRRect(
                  borderRadius: BorderRadius.circular(6),
                  child: Row(children: [
                    for (var i = 0; i < alloc.length; i++)
                      Expanded(flex: (alloc[i].value / total * 1000).round().clamp(1, 1000), child: Container(height: 14, color: colors[i % colors.length])),
                  ]),
                ),
                const SizedBox(height: 8),
                for (var i = 0; i < alloc.length; i++)
                  Row(children: [
                    Container(width: 10, height: 10, color: colors[i % colors.length]),
                    const SizedBox(width: 6),
                    Expanded(child: Text(alloc[i].key)),
                    Text('${(alloc[i].value / total * 100).toStringAsFixed(1)}%  ${thb(alloc[i].value)}'),
                  ]),
            ]),
          ),
          const SectionTitle('พอร์ตการลงทุน · Holdings'),
          for (final k in api.holdings.keys)
            Builder(builder: (context) {
              final a = api.assets[k]!;
              final v = api.valueThb(k), c = api.costThb(k);
              final pl = c == 0 ? 0.0 : (v - c) / c * 100;
              return KPressable(
                key: Key('holding_$k'),
                margin: const EdgeInsets.only(bottom: 8),
                color: Colors.white,
                borderRadius: BorderRadius.circular(14),
                onTap: () => kPush(context, AssetDetailPage(symbol: k)),
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                child: Row(children: [
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(k, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                      Text('${api.holdings[k]!.qty.toStringAsFixed(a.market == 'TH' ? 0 : 4)} · ${a.market}', style: const TextStyle(color: Color(0xFF6B7C78), fontSize: 12)),
                    ]),
                  ),
                  Column(crossAxisAlignment: CrossAxisAlignment.end, children: [Text(thb(v), style: const TextStyle(fontWeight: FontWeight.w700)), ChangeText(pl)]),
                ]),
              );
            }),
          const SectionTitle('รายการคำสั่ง · Orders'),
          if (api.orders.isEmpty) const ListTile(tileColor: Colors.white, title: Text('No orders yet')),
          for (final o in api.orders.take(10))
            ListTile(
              tileColor: Colors.white,
              title: Text('${o['side']} ${o['symbol']}'),
              subtitle: Text('${(o['qty'] as double).toStringAsFixed(4)} @ ${(o['price'] as double).toStringAsFixed(2)} ${o['ccy']}'),
              trailing: const Text('FILLED', style: TextStyle(color: kGreen, fontWeight: FontWeight.w700)),
            ),
          const SizedBox(height: 12),
          Row(children: [
            Expanded(child: OutlinedButton.icon(key: const Key('openSocial'), onPressed: () => kPush(context, const SocialPage()), icon: const Icon(Icons.groups), label: const Text('Guru portfolios'))),
            const SizedBox(width: 8),
            Expanded(child: OutlinedButton.icon(key: const Key('openMissions'), onPressed: () => kPush(context, const MissionsPage()), icon: const Icon(Icons.emoji_events), label: const Text('Missions'))),
          ]),
        ]);
      },
    );
  }
}

class SocialPage extends StatelessWidget {
  const SocialPage({super.key});
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Guru portfolios')),
      body: ListenableBuilder(
        listenable: api,
        builder: (context, _) => ListView(padding: const EdgeInsets.all(12), children: [
          for (final g in api.gurus)
            Card(
              margin: const EdgeInsets.only(bottom: 10),
              child: ListTile(
                title: Text('${g.title} · ${g.owner}', style: const TextStyle(fontWeight: FontWeight.w700)),
                subtitle: Text('YTD ${pct(g.ytd)} · ${g.top.join(', ')} · ${g.followers} followers', key: Key('guruInfo_${g.id}')),
                trailing: FilledButton.tonal(
                  key: Key('follow_${g.id}'),
                  onPressed: () => runAction(context, () => api.toggleFollow(g.id), g.following ? 'Unfollowed' : 'Following ${g.owner}'),
                  child: Text(g.following ? 'Following' : 'Follow'),
                ),
              ),
            ),
        ]),
      ),
    );
  }
}

class MissionsPage extends StatefulWidget {
  const MissionsPage({super.key});
  @override
  State<MissionsPage> createState() => _MissionsPageState();
}

class _MissionsPageState extends State<MissionsPage> {
  String? _claimingId;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(kLang.t('ภารกิจและรางวัล', 'Missions & rewards'))),
      body: ListenableBuilder(
        listenable: api,
        builder: (context, _) => ListView(padding: const EdgeInsets.all(12), children: [
          Text('K Points: ${api.points}', key: const Key('pointsText'), style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
          const SizedBox(height: 10),
          for (final m in api.missions)
            Card(
              margin: const EdgeInsets.only(bottom: 8),
              child: ListTile(
                leading: Icon(m.done ? Icons.check_circle : Icons.radio_button_unchecked, color: m.done ? kGreen : Colors.grey),
                title: Text(m.title),
                subtitle: Text('+${m.reward} points'),
                trailing: m.claimed
                    ? Text(kLang.t('รับแล้ว', 'Claimed'))
                    : FilledButton(
                        key: Key('claim_${m.id}'),
                        onPressed: (m.done && _claimingId == null)
                            ? () async {
                                setState(() => _claimingId = m.id);
                                await runAction(context, () => api.claimMission(m.id), '+${m.reward} points');
                                if (mounted) setState(() => _claimingId = null);
                              }
                            : null,
                        child: Text(kLang.t('รับรางวัล', 'Claim')),
                      ),
              ),
            ),
        ]),
      ),
    );
  }
}
