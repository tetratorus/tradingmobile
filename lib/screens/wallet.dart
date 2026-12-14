import 'package:flutter/material.dart';
import '../format.dart';
import '../main.dart';

class WalletScreen extends StatelessWidget {
  const WalletScreen({super.key});
  void _push(BuildContext c, Widget w) => kPush(c, w);

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) => ListView(padding: const EdgeInsets.all(12), children: [
        _account(context, 'K Save (THB)', '1.50% p.a. · 123-4-56789-0', thb(api.saveThb), 'saveBalance', [
          TextButton.icon(key: const Key('walletTransfer'), onPressed: () => _push(context, const TransferPage()), icon: const Icon(Icons.send), label: const Text('Transfer')),
        ]),
        const SizedBox(height: 10),
        _account(context, 'USD wallet (FCD)', 'Buy ${api.fxBuy.toStringAsFixed(2)} · Sell ${api.fxSell.toStringAsFixed(2)} THB', usd(api.fcdUsd), 'fcdBalance', [
          TextButton.icon(key: const Key('walletFx'), onPressed: () => _push(context, const FxPage()), icon: const Icon(Icons.currency_exchange), label: const Text('Exchange')),
        ]),
        const SizedBox(height: 10),
        _account(context, 'K Global Debit Mastercard', api.cardFrozen ? 'Frozen' : 'Active · •••• 4821', 'Limit ${thb(api.cardDailyLimit)}/day', 'cardStatus', [
          TextButton.icon(key: const Key('walletCard'), onPressed: () => _push(context, const CardPage()), icon: const Icon(Icons.credit_card), label: const Text('Manage')),
        ]),
        const SectionTitle('Recent activity'),
        for (final t in api.transactions.take(12))
          ListTile(
            tileColor: Colors.white,
            leading: Icon(t.amount >= 0 ? Icons.south_west : Icons.north_east, color: t.amount >= 0 ? kGreen : Colors.red),
            title: Text(t.title),
            subtitle: Text(t.account),
            trailing: Text('${t.amount >= 0 ? '+' : '-'}${t.currency == 'USD' ? usd(t.amount.abs()) : thb(t.amount.abs())}'),
          ),
      ]),
    );
  }

  Widget _account(BuildContext c, String title, String sub, String value, String key, List<Widget> actions) => Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
            Text(sub, style: const TextStyle(color: Colors.black54)),
            const SizedBox(height: 6),
            Text(value, key: Key(key), style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
            Row(mainAxisAlignment: MainAxisAlignment.end, children: actions),
          ]),
        ),
      );
}

class TransferPage extends StatefulWidget {
  const TransferPage({super.key});
  @override
  State<TransferPage> createState() => _TransferPageState();
}

class _TransferPageState extends State<TransferPage> {
  String bank = 'KBANK';
  final acct = TextEditingController(text: '987-6-54321-0');
  final amount = TextEditingController();

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Transfer')),
      body: GestureDetector(
        behavior: HitTestBehavior.translucent,
        onTap: () => FocusScope.of(context).unfocus(),
        child: ListView(padding: const EdgeInsets.all(16), children: [
          ListenableBuilder(listenable: api, builder: (_, _) => Text('From K Save · ${thb(api.saveThb)}', key: const Key('transferFrom'))),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            initialValue: bank,
            decoration: const InputDecoration(labelText: 'Bank', border: OutlineInputBorder()),
            items: const ['KBANK', 'SCB', 'BBL', 'KTB', 'KKP', 'PromptPay'].map((b) => DropdownMenuItem(value: b, child: Text(b))).toList(),
            onChanged: (v) => setState(() => bank = v!),
          ),
          const SizedBox(height: 12),
          TextField(key: const Key('transferAccount'), controller: acct, decoration: const InputDecoration(labelText: 'Account / PromptPay ID', border: OutlineInputBorder())),
          const SizedBox(height: 12),
          TextField(
            key: const Key('transferAmount'),
            controller: amount,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            textInputAction: TextInputAction.done,
            decoration: const InputDecoration(labelText: 'Amount (THB)', border: OutlineInputBorder()),
          ),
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
                  key: const Key('transferConfirm'),
                  onPressed: () async {
                    FocusScope.of(context).unfocus();
                    final nav = Navigator.of(context);
                    final ok = await runAction(context,
                        () => api.transfer(bank: bank, account: acct.text, amount: double.tryParse(amount.text) ?? 0), 'Transfer successful');
                    if (ok) nav.pop();
                  },
                  child: const Text('Confirm transfer'),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class FxPage extends StatefulWidget {
  const FxPage({super.key});
  @override
  State<FxPage> createState() => _FxPageState();
}

class _FxPageState extends State<FxPage> {
  bool buyUsd = true;
  final amount = TextEditingController();

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Exchange THB ⇄ USD')),
      body: ListenableBuilder(
        listenable: api,
        builder: (context, _) {
          final v = double.tryParse(amount.text) ?? 0;
          final rate = buyUsd ? api.fxBuy : api.fxSell;
          return Column(children: [
            Expanded(
              child: GestureDetector(
                behavior: HitTestBehavior.translucent,
                onTap: () => FocusScope.of(context).unfocus(),
                child: ListView(padding: const EdgeInsets.all(16), children: [
                  Text('Rate: 1 USD = ${rate.toStringAsFixed(2)} THB', key: const Key('fxRate'), style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
                  Text('THB ${thb(api.saveThb)} · USD ${usd(api.fcdUsd)}', key: const Key('fxBalances')),
                  const SizedBox(height: 12),
                  SegmentedButton<bool>(
                    segments: const [ButtonSegment(value: true, label: Text('THB → USD')), ButtonSegment(value: false, label: Text('USD → THB', key: Key('fxSellUsd')))],
                    selected: {buyUsd},
                    onSelectionChanged: (s) => setState(() => buyUsd = s.first),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    key: const Key('fxAmount'),
                    controller: amount,
                    onChanged: (_) => setState(() {}),
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    textInputAction: TextInputAction.done,
                    decoration: const InputDecoration(labelText: 'Amount (USD)', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  Text(buyUsd ? 'You pay ${thb(v * rate)}' : 'You receive ${thb(v * rate)}'),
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
                      key: const Key('fxConfirm'),
                      onPressed: () async {
                        FocusScope.of(context).unfocus();
                        final nav = Navigator.of(context);
                        final ok = await runAction(context, () => api.exchange(buyUsd: buyUsd, amount: v), 'Exchange completed');
                        if (ok) nav.pop();
                      },
                      child: const Text('Confirm exchange'),
                    ),
                  ),
                ),
              ),
            ),
          ]);
        },
      ),
    );
  }
}

class CardPage extends StatelessWidget {
  const CardPage({super.key});
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('บัตรเดบิต · K Debit Card')),
      body: ListenableBuilder(
        listenable: api,
        builder: (context, _) => ListView(padding: const EdgeInsets.all(16), children: [
          AspectRatio(
            aspectRatio: 1.6,
            child: AnimatedScale(
              scale: api.cardFrozen ? 0.97 : 1.0,
              duration: const Duration(milliseconds: 280),
              curve: Curves.easeOutCubic,
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 350),
                curve: Curves.easeOutCubic,
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(18),
                  boxShadow: [BoxShadow(color: (api.cardFrozen ? Colors.black : kTealDark).withValues(alpha: 0.24), blurRadius: 18, offset: const Offset(0, 8))],
                  gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: api.cardFrozen ? [const Color(0xFF546266), const Color(0xFF333F42)] : [kTealDark, kTeal]),
                ),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
                  const Row(children: [KBankEmblem(size: 28), SizedBox(width: 8), Text('K Global Debit', style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w700)), Spacer(), KPlusWordmark(dark: true, size: 16)]),
                  const Text('5412 75•• •••• 4821', style: TextStyle(color: Colors.white, fontSize: 20, letterSpacing: 2)),
                  AnimatedSwitcher(
                    duration: const Duration(milliseconds: 220),
                    child: Row(
                      key: ValueKey(api.cardFrozen),
                      children: [
                        if (api.cardFrozen) const Padding(padding: EdgeInsets.only(right: 6), child: Icon(Icons.ac_unit, color: Colors.lightBlueAccent, size: 16)),
                        Text(api.cardFrozen ? 'FROZEN' : 'Mastercard · multi-currency', key: const Key('cardState'), style: TextStyle(color: api.cardFrozen ? Colors.lightBlueAccent : Colors.white70, fontWeight: api.cardFrozen ? FontWeight.w700 : FontWeight.w400)),
                      ],
                    ),
                  ),
                ]),
              ),
            ),
          ),
          const SizedBox(height: 16),
          SwitchListTile(
            key: const Key('cardFreeze'),
            tileColor: Colors.white,
            title: const Text('ระงับบัตรชั่วคราว · Freeze card'),
            value: api.cardFrozen,
            onChanged: (v) => runAction(context, () => api.setCardFrozen(v), v ? 'Card frozen' : 'Card unfrozen'),
          ),
          ListTile(tileColor: Colors.white, title: const Text('วงเงินใช้จ่ายต่อวัน · Daily limit'), trailing: Text(thb(api.cardDailyLimit))),
          const ListTile(tileColor: Colors.white, title: Text('Spend abroad in USD from your FCD wallet'), leading: Icon(Icons.flight)),
        ]),
      ),
    );
  }
}
