import 'package:flutter/material.dart';
import '../main.dart';
import '../ui/dime.dart';

class CashScreen extends StatefulWidget {
  const CashScreen({super.key});
  @override
  State<CashScreen> createState() => _CashScreenState();
}

class _CashScreenState extends State<CashScreen> {
  final pc = PageController(viewportFraction: 0.88);
  int page = 0;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: api,
      builder: (context, _) {
        final all = api.saveThb + api.fcdUsd * api.fxSell;
        void push(Widget w) => Navigator.of(context).push(MaterialPageRoute(builder: (_) => w));
        final actions = [
          ('cashTransfer', 'Transfer', DI.transfer, () => push(const TransferPage())),
          ('cashDeposit', 'Deposit', DI.deposit, () {}),
          ('cashExchange', 'Exchange', DI.cashExchange, () => push(const ExchangePage())),
          ('cashScan', 'Scan', DI.scan, () {}),
        ];
        return Container(
          color: DC.ink,
          child: SafeArea(
            bottom: false,
            child: ListView(padding: EdgeInsets.zero, children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 12, 20, 0),
                child: Row(children: [
                  Text('Cash', style: ts(26, w: FontWeight.w700, c: Colors.white)),
                  const Spacer(),
                  const Icon(DI.qr, color: Colors.white),
                ]),
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 14),
                child: Row(children: [
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('All Currencies\' Value', style: ts(12, c: Colors.white70)),
                      Text('As of 12 Dec 2026 - 11:45', style: ts(10, c: Colors.white38)),
                    ]),
                  ),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    decoration: BoxDecoration(color: const Color(0xFF2A2A2A), borderRadius: BorderRadius.circular(20)),
                    child: Text('${money(all)} THB', key: const Key('cashAll'), style: ts(13, w: FontWeight.w600, c: DC.mint)),
                  ),
                ]),
              ),
              SizedBox(
                height: 196,
                child: PageView(controller: pc, onPageChanged: (i) => setState(() => page = i), children: [
                  _account('Dime! Save', 'assets/icons/dime_save_icon.png', '567-123891-5', 'Withdrawable Balance', api.saveThb, 'THB', '🇹🇭',
                      const [Color(0xFF16C24F), Color(0xFF9BF5B5)], 'Buying Power', '${money(api.saveThb)} THB'),
                  _account('Dime! FCD', 'assets/icons/dime_fcd_icon.png', '567-123891-6', 'Withdrawable', api.fcdUsd, 'USD', '🇺🇸',
                      const [Color(0xFF9CDB2B), Color(0xFFF2F7A1)], '≈ THB', '${money(api.fcdUsd * api.fxSell)} THB'),
                ]),
              ),
              const SizedBox(height: 10),
              Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                for (var i = 0; i < 2; i++)
                  Container(
                    margin: const EdgeInsets.symmetric(horizontal: 3),
                    width: i == page ? 16 : 6,
                    height: 6,
                    decoration: BoxDecoration(color: i == page ? Colors.white : Colors.white24, borderRadius: BorderRadius.circular(3)),
                  ),
              ]),
              const SizedBox(height: 14),
              Row(mainAxisAlignment: MainAxisAlignment.spaceEvenly, children: [
                for (final a in actions)
                  InkWell(
                    key: Key(a.$1),
                    onTap: a.$4,
                    child: Padding(
                      padding: const EdgeInsets.all(6),
                      child: Column(children: [
                        Container(
                          width: 48,
                          height: 48,
                          decoration: BoxDecoration(color: const Color(0xFF262626), borderRadius: BorderRadius.circular(14)),
                          child: Icon(a.$3, color: DC.mint),
                        ),
                        const SizedBox(height: 6),
                        Text(a.$2, style: ts(12, c: Colors.white)),
                      ]),
                    ),
                  ),
              ]),
              const SizedBox(height: 16),
              Container(
                constraints: BoxConstraints(minHeight: MediaQuery.sizeOf(context).height * 0.45),
                decoration: const BoxDecoration(color: DC.bg, borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
                padding: const EdgeInsets.only(top: 16, bottom: 24),
                child: Column(children: [
                  WhiteCard(
                    child: Row(children: [
                      Image.asset('assets/icons/dime_save_icon.png', width: 28),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text('Accrued Interest', style: ts(13, w: FontWeight.w600)),
                          Text('Next payment in 19 day(s)', style: ts(11, c: DC.grey)),
                        ]),
                      ),
                      Text('208.19 THB', style: ts(14, w: FontWeight.w700)),
                    ]),
                  ),
                  const SizedBox(height: 10),
                  GestureDetector(
                    key: const Key('walletCard'),
                    onTap: () => push(const CardPage()),
                    child: WhiteCard(
                      child: Row(children: [
                        Container(
                          width: 44,
                          height: 28,
                          decoration: BoxDecoration(color: DC.ink, borderRadius: BorderRadius.circular(5)),
                          child: const Center(child: CircleAvatar(radius: 6, backgroundColor: DC.mint)),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                            Text('Dime! Travel Card', style: ts(14, w: FontWeight.w600)),
                            Text(api.cardFrozen ? 'Card locked' : 'Mastercard · Active', style: ts(11, c: api.cardFrozen ? DC.down : DC.grey)),
                          ]),
                        ),
                        const Icon(DI.chevronRight, size: 18),
                      ]),
                    ),
                  ),
                  SectionHeader('Dime! Save Transactions', trailing: Text('View All', style: ts(12, w: FontWeight.w600, c: DC.purple))),
                  for (final t in api.transactions.take(6))
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
                      child: Row(children: [
                        CircleAvatar(
                          radius: 18,
                          backgroundColor: Colors.white,
                          child: Icon(t.amount >= 0 ? DI.deposit : DI.transfer, size: 18, color: t.amount >= 0 ? DC.up : DC.ink),
                        ),
                        const SizedBox(width: 12),
                        Expanded(child: Text(t.title, maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(13, w: FontWeight.w500))),
                        Text('${t.amount >= 0 ? '+' : ''}${money(t.amount)} ${t.currency}', style: ts(13, w: FontWeight.w600, c: t.amount >= 0 ? DC.up : DC.ink)),
                      ]),
                    ),
                ]),
              ),
            ]),
          ),
        );
      },
    );
  }

  Widget _account(String name, String icon, String no, String label, double v, String ccy, String flag, List<Color> g, String l2, String v2) {
    final whole = money(v.truncateToDouble(), dp: 0);
    final dec = v.toStringAsFixed(2).split('.')[1];
    return Container(
      margin: const EdgeInsets.symmetric(horizontal: 6),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(borderRadius: BorderRadius.circular(20), gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: g)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Image.asset(icon, width: 30),
          const SizedBox(width: 8),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(name, maxLines: 1, style: ts(15, w: FontWeight.w700)),
              Text('Kiatnakin Phatra Bank', maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(10, c: DC.ink.withValues(alpha: 0.6))),
            ]),
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
            decoration: BoxDecoration(color: Colors.white.withValues(alpha: 0.6), borderRadius: BorderRadius.circular(8)),
            child: Row(children: [Text(no, style: ts(11, w: FontWeight.w600)), const SizedBox(width: 4), const Icon(DI.copy, size: 12)]),
          ),
        ]),
        const Spacer(),
        Row(children: [Text(label, style: ts(12, w: FontWeight.w500)), const SizedBox(width: 4), const Icon(DI.info, size: 12)]),
        Text.rich(TextSpan(children: [
          TextSpan(text: whole, style: ts(28, w: FontWeight.w700)),
          TextSpan(text: '.$dec $ccy', style: ts(16, w: FontWeight.w700)),
        ]), key: Key('balance_$ccy')),
        const SizedBox(height: 6),
        Row(children: [
          Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(l2, style: ts(11, c: DC.ink.withValues(alpha: 0.6))),
            Text(v2, style: ts(12, w: FontWeight.w600)),
          ]),
          const Spacer(),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
            decoration: BoxDecoration(color: Colors.white.withValues(alpha: 0.6), borderRadius: BorderRadius.circular(8)),
            child: Text('$flag $ccy', style: ts(11, w: FontWeight.w600)),
          ),
        ]),
      ]),
    );
  }
}

class TransferPage extends StatefulWidget {
  const TransferPage({super.key});
  @override
  State<TransferPage> createState() => _TransferPageState();
}

class _TransferPageState extends State<TransferPage> {
  final amount = TextEditingController();
  final acct = TextEditingController(text: '123-4-56789-0');
  String bank = 'Kasikornbank';

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Colors.white,
        appBar: const DimeAppBar(title: 'Transfer', subtitle: 'From Dime! Save'),
        body: ListenableBuilder(
          listenable: api,
          builder: (context, _) => ListView(padding: const EdgeInsets.all(20), children: [
            WhiteCard(
              margin: EdgeInsets.zero,
              child: Row(children: [
                Image.asset('assets/icons/dime_save_icon.png', width: 32),
                const SizedBox(width: 10),
                Expanded(child: Text('Dime! Save\n567-123891-5', style: ts(13, w: FontWeight.w500))),
                Text('${money(api.saveThb)} THB', key: const Key('transferBalance'), style: ts(14, w: FontWeight.w700)),
              ]),
            ),
            const SizedBox(height: 20),
            Text('To', style: ts(13, c: DC.grey)),
            const SizedBox(height: 6),
            DropdownButtonFormField<String>(
              initialValue: bank,
              items: [for (final b in ['Kasikornbank', 'Bangkok Bank', 'SCB', 'Krungthai', 'PromptPay']) DropdownMenuItem(value: b, child: Text(b, style: ts(15)))],
              onChanged: (v) => setState(() => bank = v!),
            ),
            const SizedBox(height: 12),
            TextField(controller: acct, style: ts(15), decoration: const InputDecoration(hintText: 'Account number')),
            const SizedBox(height: 20),
            Text('Amount', style: ts(13, c: DC.grey)),
            const SizedBox(height: 6),
            TextField(
              key: const Key('transferAmount'),
              controller: amount,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              style: ts(24, w: FontWeight.w700),
              decoration: const InputDecoration(hintText: '0.00', suffixText: 'THB'),
            ),
            const SizedBox(height: 8),
            Text('Free transfer · Limit 200,000.00 THB/day', style: ts(12, c: DC.grey)),
          ]),
        ),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 8),
            child: DimeButton('Continue', key: const Key('transferConfirm'), onPressed: () async {
              final v = double.tryParse(amount.text) ?? 0;
              final ok = await dimeAction(context, () => api.transfer(bank: bank, account: acct.text, amount: v), 'Transferred ${money(v)} THB to $bank');
              if (ok && context.mounted) Navigator.of(context).pop();
            }),
          ),
        ),
      );
}

class ExchangePage extends StatefulWidget {
  const ExchangePage({super.key});
  @override
  State<ExchangePage> createState() => _ExchangePageState();
}

class _ExchangePageState extends State<ExchangePage> {
  final amount = TextEditingController();
  bool buyUsd = true;

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Colors.white,
        appBar: const DimeAppBar(title: 'Exchange', subtitle: 'Dime! FAST'),
        body: ListenableBuilder(
          listenable: api,
          builder: (context, _) {
            final v = double.tryParse(amount.text) ?? 0;
            final rate = buyUsd ? api.fxBuy : api.fxSell;
            return ListView(padding: const EdgeInsets.all(20), children: [
              Container(
                padding: const EdgeInsets.all(4),
                decoration: BoxDecoration(color: DC.bg, borderRadius: BorderRadius.circular(12)),
                child: Row(children: [
                  for (final (i, l) in ['Exchange In', 'Exchange Out'].indexed)
                    Expanded(
                      child: GestureDetector(
                        onTap: () => setState(() => buyUsd = i == 0),
                        child: Container(
                          padding: const EdgeInsets.symmetric(vertical: 10),
                          alignment: Alignment.center,
                          decoration: BoxDecoration(color: (i == 0) == buyUsd ? Colors.white : null, borderRadius: BorderRadius.circular(10)),
                          child: Text(l, style: ts(13, w: FontWeight.w600, c: (i == 0) == buyUsd ? DC.ink : DC.grey)),
                        ),
                      ),
                    ),
                ]),
              ),
              const SizedBox(height: 20),
              Text(buyUsd ? 'You get (USD)' : 'You sell (USD)', style: ts(13, c: DC.grey)),
              const SizedBox(height: 6),
              TextField(
                key: const Key('fxAmount'),
                controller: amount,
                onChanged: (_) => setState(() {}),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                style: ts(24, w: FontWeight.w700),
                decoration: const InputDecoration(hintText: '0.00', prefixText: '🇺🇸  ', suffixText: 'USD'),
              ),
              const SizedBox(height: 14),
              Row(children: [
                const Icon(DI.cashExchange, size: 18, color: DC.purple),
                const SizedBox(width: 6),
                Expanded(child: Text('1 USD = ${rate.toStringAsFixed(2)} THB', style: ts(13, w: FontWeight.w600))),
                const DTag('Real-time', fg: DC.up, bg: DC.mintSoft),
              ]),
              const SizedBox(height: 14),
              WhiteCard(
                margin: EdgeInsets.zero,
                child: Column(children: [
                  Row(children: [Expanded(child: Text(buyUsd ? 'Pay from Dime! Save' : 'Receive to Dime! Save', style: ts(13, c: DC.grey))), Text('${money(v * rate)} THB', style: ts(15, w: FontWeight.w700))]),
                  const SizedBox(height: 8),
                  Row(children: [Expanded(child: Text('Dime! FCD balance', style: ts(13, c: DC.grey))), Text('${money(api.fcdUsd)} USD', key: const Key('fxBalance'), style: ts(13, w: FontWeight.w600))]),
                  const SizedBox(height: 8),
                  Row(children: [Expanded(child: Text('Fee', style: ts(13, c: DC.grey))), Text('0.00 THB', style: ts(13, w: FontWeight.w600, c: DC.up))]),
                ]),
              ),
            ]);
          },
        ),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 8),
            child: DimeButton('Exchange', key: const Key('fxConfirm'), onPressed: () async {
              final v = double.tryParse(amount.text) ?? 0;
              final ok = await dimeAction(context, () => api.exchange(buyUsd: buyUsd, amount: v), '${buyUsd ? 'Exchanged in' : 'Exchanged out'} ${money(v)} USD');
              if (ok && context.mounted) Navigator.of(context).pop();
            }),
          ),
        ),
      );
}

class CardPage extends StatelessWidget {
  const CardPage({super.key});
  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: api,
        builder: (context, _) => Scaffold(
          backgroundColor: Colors.white,
          appBar: const DimeAppBar(title: 'Dime! Travel Card'),
          body: ListView(padding: const EdgeInsets.all(20), children: [
            AspectRatio(
              aspectRatio: 1.586,
              child: Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(18),
                  gradient: LinearGradient(colors: api.cardFrozen ? [const Color(0xFF8C919B), const Color(0xFFB9BEC7)] : [DC.ink, const Color(0xFF2B2B2B)]),
                ),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    const DimeLogo(height: 22, invert: true),
                    const Spacer(),
                    if (api.cardFrozen) const DTag('Locked', fg: Colors.white, bg: DC.down, icon: DI.lock),
                  ]),
                  const Spacer(),
                  Text('5288  ••••  ••••  4021', style: ts(18, w: FontWeight.w600, c: Colors.white).copyWith(letterSpacing: 1.5)),
                  const SizedBox(height: 8),
                  Row(children: [
                    Text(api.customerName.toUpperCase(), style: ts(12, c: Colors.white70)),
                    const Spacer(),
                    const CircleAvatar(radius: 12, backgroundColor: Color(0xFFEB001B)),
                    Transform.translate(offset: const Offset(-8, 0), child: const CircleAvatar(radius: 12, backgroundColor: Color(0xCCF79E1B))),
                  ]),
                ]),
              ),
            ),
            const SizedBox(height: 20),
            WhiteCard(
              margin: EdgeInsets.zero,
              child: Column(children: [
                Row(children: [
                  const Icon(DI.cardLock),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('Lock Card', style: ts(14, w: FontWeight.w600)),
                      Text('Temporarily lock all card transactions', style: ts(11, c: DC.grey)),
                    ]),
                  ),
                  Switch(
                    key: const Key('cardFreeze'),
                    value: api.cardFrozen,
                    activeThumbColor: Colors.white,
                    activeTrackColor: DC.green,
                    onChanged: (v) => dimeAction(context, () => api.setCardFrozen(v), v ? 'Card locked' : 'Card unlocked'),
                  ),
                ]),
                const Divider(height: 24, color: DC.line),
                Row(children: [
                  const Icon(DI.creditCard),
                  const SizedBox(width: 12),
                  Expanded(child: Text('Daily Spending Limit', style: ts(14, w: FontWeight.w600))),
                  Text('${money(api.cardDailyLimit)} THB', style: ts(13, w: FontWeight.w600)),
                ]),
                const Divider(height: 24, color: DC.line),
                Row(children: [
                  const Icon(DI.cashExchange),
                  const SizedBox(width: 12),
                  Expanded(child: Text('Pay abroad with no FX fee', style: ts(14, w: FontWeight.w600))),
                  const DTag('0% fee', fg: DC.up, bg: DC.mintSoft),
                ]),
              ]),
            ),
          ]),
        ),
      );
}
