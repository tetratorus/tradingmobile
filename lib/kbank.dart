import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

// Official KBank / K PLUS / K-My Funds palette
const kTealDark = Color(0xFF064440);
const kTeal = Color(0xFF0A6B63);
const kGreen = Color(0xFF00A950);
const kAqua = Color(0xFF00A8A3);
const kGold = Color(0xFFF5A623);
const kRed = Color(0xFFE52521);
const kCanvas = Color(0xFFF0F7F5);

class KLang extends ChangeNotifier {
  bool thai = false; // false = bilingual EN+TH, true = Thai-first
  String t(String th, String en) => thai ? th : en;

  void toggle() {
    thai = !thai;
    notifyListeners();
  }

  void reset() {
    if (!thai) return;
    thai = false;
    notifyListeners();
  }
}

final kLang = KLang();

/// Circular KBank emblem (green disc + red ring accent + K monogram)
class KBankEmblem extends StatelessWidget {
  final double size;
  const KBankEmblem({super.key, this.size = 34});
  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: kGreen,
        shape: BoxShape.circle,
        border: Border.all(color: Colors.white, width: 2),
      ),
      child: Stack(alignment: Alignment.center, children: [
        Container(
          width: size * 0.72,
          height: size * 0.72,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            border: Border.all(color: kRed.withValues(alpha: 0.85), width: 1.4),
          ),
        ),
        Text('K', style: TextStyle(color: Colors.white, fontSize: size * 0.48, fontWeight: FontWeight.w900, height: 1)),
      ]),
    );
  }
}

/// Authentic K PLUS style "K+" wordmark + INVEST tag
class KPlusWordmark extends StatelessWidget {
  final bool dark;
  final double size;
  const KPlusWordmark({super.key, this.dark = false, this.size = 24});
  @override
  Widget build(BuildContext context) {
    final fg = dark ? Colors.white : const Color(0xFF102A27);
    return Row(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.center, children: [
      Text('K', style: TextStyle(color: fg, fontSize: size, fontWeight: FontWeight.w900, letterSpacing: -1, height: 1)),
      Text('+', style: TextStyle(color: kGreen, fontSize: size * 1.05, fontWeight: FontWeight.w900, height: 1)),
      const SizedBox(width: 6),
      Container(
        padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
        decoration: BoxDecoration(
          color: dark ? Colors.white.withValues(alpha: 0.16) : kTealDark,
          borderRadius: BorderRadius.circular(6),
        ),
        child: Text('INVEST', style: TextStyle(color: Colors.white, fontSize: size * 0.44, fontWeight: FontWeight.w800, letterSpacing: 1.1)),
      ),
    ]);
  }
}

/// Interactive TH | EN bilingual toggle pill
class LangToggle extends StatelessWidget {
  final bool dark;
  const LangToggle({super.key, this.dark = true});
  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: kLang,
      builder: (_, _) => Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(16),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          key: const Key('langToggle'),
          onTap: () {
            HapticFeedback.selectionClick();
            kLang.toggle();
          },
          splashColor: kGold.withValues(alpha: 0.25),
          borderRadius: BorderRadius.circular(16),
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 220),
            curve: Curves.easeOutCubic,
            padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
            decoration: BoxDecoration(
              color: dark
                  ? (kLang.thai ? kGold.withValues(alpha: 0.22) : Colors.white.withValues(alpha: 0.16))
                  : const Color(0xFFE1F2ED),
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: dark ? (kLang.thai ? kGold.withValues(alpha: 0.6) : Colors.white24) : const Color(0xFFB5DCD2)),
            ),
            child: Row(mainAxisSize: MainAxisSize.min, children: [
              AnimatedDefaultTextStyle(
                duration: const Duration(milliseconds: 180),
                style: TextStyle(fontSize: 11, fontWeight: kLang.thai ? FontWeight.w800 : FontWeight.w500, color: dark ? (kLang.thai ? kGold : Colors.white70) : (kLang.thai ? kTealDark : Colors.black45)),
                child: const Text('TH'),
              ),
              Text(' | ', style: TextStyle(fontSize: 11, color: dark ? Colors.white38 : Colors.black26)),
              AnimatedDefaultTextStyle(
                duration: const Duration(milliseconds: 180),
                style: TextStyle(fontSize: 11, fontWeight: !kLang.thai ? FontWeight.w800 : FontWeight.w500, color: dark ? (!kLang.thai ? Colors.white : Colors.white70) : (!kLang.thai ? kTealDark : Colors.black45)),
                child: const Text('EN'),
              ),
            ]),
          ),
        ),
      ),
    );
  }
}
