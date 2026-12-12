import 'package:flutter/material.dart';
import '../main.dart';
import '../ui/dime.dart';

class MeScreen extends StatelessWidget {
  const MeScreen({super.key});
  @override
  Widget build(BuildContext context) {
    void push(Widget w) => Navigator.of(context).push(MaterialPageRoute(builder: (_) => w));
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) {
        final open = api.missions.where((m) => !m.claimed).length;
        return Container(
          color: DC.bg,
          child: SafeArea(
            bottom: false,
            child: ListView(padding: const EdgeInsets.only(bottom: 24), children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 16, 20, 8),
                child: Row(children: [
                  Container(
                    width: 64,
                    height: 64,
                    decoration: const BoxDecoration(color: DC.mintSoft, shape: BoxShape.circle),
                    child: ClipOval(child: Image.asset('assets/img/character_default.png', fit: BoxFit.cover)),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(api.customerName, key: const Key('profileName'), style: ts(18, w: FontWeight.w700)),
                      const SizedBox(height: 4),
                      const DTag('Dime! Club Lv.1', fg: DC.ink, bg: DC.mint, icon: DI.starFilled),
                    ]),
                  ),
                  const Icon(DI.setting),
                ]),
              ),
              Padding(padding: const EdgeInsets.fromLTRB(20, 12, 20, 8), child: Text('For You', style: ts(16, w: FontWeight.w600))),
              Row(children: [
                const SizedBox(width: 16),
                Expanded(
                  child: _widget('Dimefan', 'Invite friends, get up to 500 THB', DI.giftBox, const Color(0xFF6B3CE9), null),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _widget('Mission', '$open open · ${api.points} pts', DI.earn, DC.green, () => push(const MissionsPage()), key: 'openMissions'),
                ),
                const SizedBox(width: 16),
              ]),
              const SizedBox(height: 16),
              WhiteCard(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Column(children: [
                  _item('openKyc', DI.idCard, 'Personal Information', () => push(const KycPage())),
                  _item('meSecurity', DI.shield, 'Security & PIN', null),
                  _item('meInsurance', DI.shield, 'My Insurance', null, trailing: '1 active'),
                  _item('meSupport', DI.support, 'Customer Support', null),
                  _item('openApiLog', DI.technical, 'Developer: API Log', () => push(const ApiLogPage()), trailing: '${api.callLog.length}'),
                ]),
              ),
              const SizedBox(height: 16),
              WhiteCard(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: _item('signOut', DI.logout, 'Log Out', () => api.signOut(), color: DC.down),
              ),
              const SizedBox(height: 16),
              Center(child: Text('Version 8.12.0 (replica)', style: ts(11, c: DC.grey))),
            ]),
          ),
        );
      },
    );
  }

  Widget _widget(String title, String body, IconData icon, Color c, VoidCallback? onTap, {String? key}) => GestureDetector(
        key: key == null ? null : Key(key),
        onTap: onTap,
        child: Container(
          height: 110,
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(16)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Container(
              padding: const EdgeInsets.all(6),
              decoration: BoxDecoration(color: c.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(10)),
              child: Icon(icon, color: c, size: 22),
            ),
            const Spacer(),
            Text(title, style: ts(14, w: FontWeight.w600)),
            Text(body, maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(11, c: DC.grey)),
          ]),
        ),
      );

  Widget _item(String key, IconData icon, String title, VoidCallback? onTap, {String? trailing, Color color = DC.ink}) => ListTile(
        key: Key(key),
        onTap: onTap,
        leading: Icon(icon, color: color, size: 22),
        title: Text(title, style: ts(14, w: FontWeight.w500, c: color)),
        trailing: Row(mainAxisSize: MainAxisSize.min, children: [
          if (trailing != null) Text(trailing, style: ts(12, c: DC.grey)),
          const SizedBox(width: 4),
          const Icon(DI.chevronRight, size: 16, color: DC.grey),
        ]),
      );
}

class MissionsPage extends StatelessWidget {
  const MissionsPage({super.key});
  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: api,
        builder: (context, _) => Scaffold(
          backgroundColor: DC.bg,
          appBar: const DimeAppBar(title: 'Mission'),
          body: ListView(padding: const EdgeInsets.symmetric(vertical: 12), children: [
            Container(
              margin: const EdgeInsets.fromLTRB(16, 0, 16, 12),
              padding: const EdgeInsets.all(18),
              decoration: BoxDecoration(borderRadius: BorderRadius.circular(16), gradient: const LinearGradient(colors: [Color(0xFF0B8A3A), Color(0xFF29D765)])),
              child: Row(children: [
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('My Points', style: ts(13, c: Colors.white70)),
                    Text('${api.points}', key: const Key('pointsValue'), style: ts(30, w: FontWeight.w700, c: Colors.white)),
                  ]),
                ),
                const Icon(DI.earn, color: Colors.white, size: 48),
              ]),
            ),
            for (final m in api.missions)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: WhiteCard(
                  child: Row(children: [
                    Icon(m.done ? DI.done : DI.earn, color: m.done ? DC.green : DC.grey),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(m.title, style: ts(14, w: FontWeight.w600)),
                        Text('+${m.reward} points', style: ts(12, c: DC.grey)),
                      ]),
                    ),
                    SizedBox(
                      height: 34,
                      child: FilledButton(
                        key: Key('claim_${m.id}'),
                        style: FilledButton.styleFrom(backgroundColor: DC.ink, shape: const StadiumBorder()),
                        onPressed: m.done && !m.claimed ? () => dimeAction(context, () => api.claimMission(m.id), 'Claimed ${m.reward} points') : null,
                        child: Text(m.claimed ? 'Claimed' : m.done ? 'Claim' : 'Go', style: ts(12, w: FontWeight.w600, c: Colors.white)),
                      ),
                    ),
                  ]),
                ),
              ),
          ]),
        ),
      );
}

class KycPage extends StatefulWidget {
  const KycPage({super.key});
  @override
  State<KycPage> createState() => _KycPageState();
}

class _KycPageState extends State<KycPage> {
  late final Future<Map<String, String>> status = Future.microtask(api.getKycStatus);

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: DC.bg,
        appBar: const DimeAppBar(title: 'Personal Information'),
        body: FutureBuilder<Map<String, String>>(
          future: status,
          builder: (context, snap) {
            if (!snap.hasData) return const Center(child: CircularProgressIndicator(color: DC.ink));
            return ListView(padding: const EdgeInsets.symmetric(vertical: 12), children: [
              WhiteCard(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Column(children: [
                  for (final e in snap.data!.entries)
                    ListTile(
                      leading: const Icon(DI.done, color: DC.green),
                      title: Text(e.key, style: ts(14, w: FontWeight.w500)),
                      subtitle: Text(e.value, key: Key('kyc_${e.key}'), style: ts(13, w: FontWeight.w600, c: DC.up)),
                    ),
                ]),
              ),
            ]);
          },
        ),
      );
}

class ApiLogPage extends StatelessWidget {
  const ApiLogPage({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Colors.white,
        appBar: const DimeAppBar(title: 'API Log'),
        body: ListenableBuilder(
          listenable: api,
          builder: (context, _) => ListView(children: [
            for (final c in api.callLog)
              ListTile(
                dense: true,
                title: Text('${c.method} ${c.path}', style: const TextStyle(fontFamily: 'monospace', fontSize: 12)),
                trailing: Text('${c.status}', style: ts(12, w: FontWeight.w600, c: c.status == 200 ? DC.up : DC.down)),
              ),
          ]),
        ),
      );
}
