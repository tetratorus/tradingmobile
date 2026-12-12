import 'package:flutter/material.dart';
import '../main.dart';
import '../ui/dime.dart';

class ActivityScreen extends StatefulWidget {
  const ActivityScreen({super.key});
  @override
  State<ActivityScreen> createState() => _ActivityScreenState();
}

class _ActivityScreenState extends State<ActivityScreen> {
  int tab = 0;
  static const _tabs = [('All', null), ('Investment', 'INVEST'), ('Cash', 'SAVE'), ('Exchange', 'FCD'), ('Card', 'CARD')];

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: api,
        builder: (context, _) {
          final f = _tabs[tab].$2;
          final list = api.transactions.where((t) => f == null || t.account == f).toList();
          return SafeArea(
            bottom: false,
            child: ListView(padding: const EdgeInsets.only(bottom: 24), children: [
              Padding(padding: const EdgeInsets.fromLTRB(20, 12, 20, 8), child: Text('Activity', style: ts(26, w: FontWeight.w700))),
              SizedBox(
                height: 40,
                child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 16), children: [
                  for (final (i, t) in _tabs.indexed)
                    GestureDetector(
                      key: Key('atab_$i'),
                      onTap: () => setState(() => tab = i),
                      child: Container(
                        margin: const EdgeInsets.only(right: 8),
                        padding: const EdgeInsets.symmetric(horizontal: 16),
                        alignment: Alignment.center,
                        decoration: BoxDecoration(
                          color: tab == i ? DC.ink : Colors.white,
                          border: Border.all(color: tab == i ? DC.ink : DC.line),
                          borderRadius: BorderRadius.circular(20),
                        ),
                        child: Text(t.$1, style: ts(13, w: FontWeight.w500, c: tab == i ? Colors.white : DC.ink)),
                      ),
                    ),
                ]),
              ),
              Padding(padding: const EdgeInsets.fromLTRB(20, 16, 20, 4), child: Text('Today', style: ts(13, w: FontWeight.w600, c: DC.grey))),
              for (final t in list)
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 10),
                  child: Row(children: [
                    Container(
                      width: 40,
                      height: 40,
                      decoration: BoxDecoration(color: DC.bg, borderRadius: BorderRadius.circular(12)),
                      child: Icon(
                          switch (t.account) { 'INVEST' => DI.stockGraph, 'FCD' => DI.cashExchange, 'CARD' => DI.creditCard, _ => t.amount >= 0 ? DI.deposit : DI.transfer },
                          size: 20),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(t.title, maxLines: 1, overflow: TextOverflow.ellipsis, style: ts(14, w: FontWeight.w500)),
                        Text('${t.at.hour.toString().padLeft(2, '0')}:${t.at.minute.toString().padLeft(2, '0')} · Completed', style: ts(11, c: DC.grey)),
                      ]),
                    ),
                    Text('${t.amount >= 0 ? '+' : ''}${money(t.amount)} ${t.currency}', style: ts(13, w: FontWeight.w600, c: t.amount >= 0 ? DC.up : DC.ink)),
                  ]),
                ),
            ]),
          );
        },
      );
}
