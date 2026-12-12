import 'dart:math';
import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

/// Dime! design tokens (from assets/config + app store captures).
class DC {
  static const ink = Color(0xFF111111);
  static const green = Color(0xFF00CA45);
  static const mint = Color(0xFF5CF28F);
  static const mintSoft = Color(0xFFC3FAD2);
  static const bg = Color(0xFFF6F8FB);
  static const grey = Color(0xFF8C919B);
  static const grey2 = Color(0xFFB9BEC7);
  static const line = Color(0xFFECEFF3);
  static const purple = Color(0xFF6B3CE9);
  static const purpleSoft = Color(0xFFEEE8FE);
  static const up = Color(0xFF15B857);
  static const down = Color(0xFFF0454B);
  static const gold = Color(0xFFC8961B);
  static const goldSoft = Color(0xFFFFF4D6);
  static const warn = Color(0xFFFAA21F);
}

/// Glyphs from the DimeIcons icon font.
class DI {
  static const _f = 'DimeIcons';
  static const activityFilled = IconData(0xe000, fontFamily: _f);
  static const activityOutlined = IconData(0xe001, fontFamily: _f);
  static const add = IconData(0xe002, fontFamily: _f);
  static const approx = IconData(0xe007, fontFamily: _f);
  static const arrowDownRight = IconData(0xe009, fontFamily: _f);
  static const arrowLeft = IconData(0xe00a, fontFamily: _f);
  static const arrowRight = IconData(0xe00b, fontFamily: _f);
  static const arrowUpRight = IconData(0xe010, fontFamily: _f);
  static const billpay = IconData(0xe018, fontFamily: _f);
  static const calendar = IconData(0xe01c, fontFamily: _f);
  static const cardLock = IconData(0xe01f, fontFamily: _f);
  static const cashExchange = IconData(0xe023, fontFamily: _f);
  static const chevronDown = IconData(0xe025, fontFamily: _f);
  static const chevronRight = IconData(0xe027, fontFamily: _f);
  static const close = IconData(0xe029, fontFamily: _f);
  static const copy = IconData(0xe030, fontFamily: _f);
  static const creditCard = IconData(0xe033, fontFamily: _f);
  static const deposit = IconData(0xe037, fontFamily: _f);
  static const done = IconData(0xe03d, fontFamily: _f);
  static const eyeOpen = IconData(0xe049, fontFamily: _f);
  static const faceID = IconData(0xe04a, fontFamily: _f);
  static const follow = IconData(0xe050, fontFamily: _f);
  static const following = IconData(0xe051, fontFamily: _f);
  static const fundBag = IconData(0xe053, fontFamily: _f);
  static const giftBox = IconData(0xe0a4, fontFamily: _f);
  static const homeFilled = IconData(0xe059, fontFamily: _f);
  static const homeOutlined = IconData(0xe05a, fontFamily: _f);
  static const idCard = IconData(0xe05b, fontFamily: _f);
  static const info = IconData(0xe05d, fontFamily: _f);
  static const interestBag = IconData(0xe05e, fontFamily: _f);
  static const lock = IconData(0xe061, fontFamily: _f);
  static const logout = IconData(0xe062, fontFamily: _f);
  static const notification = IconData(0xe069, fontFamily: _f);
  static const pieFilled = IconData(0xe071, fontFamily: _f);
  static const pieOutlined = IconData(0xe072, fontFamily: _f);
  static const qr = IconData(0xe075, fontFamily: _f);
  static const question = IconData(0xe077, fontFamily: _f);
  static const scan = IconData(0xe07e, fontFamily: _f);
  static const search = IconData(0xe080, fontFamily: _f);
  static const setting = IconData(0xe082, fontFamily: _f);
  static const share = IconData(0xe083, fontFamily: _f);
  static const shield = IconData(0xe0ad, fontFamily: _f);
  static const starFilled = IconData(0xe088, fontFamily: _f);
  static const stockGraph = IconData(0xe08b, fontFamily: _f);
  static const graphBox = IconData(0xe056, fontFamily: _f);
  static const support = IconData(0xe0a7, fontFamily: _f);
  static const technical = IconData(0xe08d, fontFamily: _f);
  static const transfer = IconData(0xe093, fontFamily: _f);
  static const userFilled = IconData(0xe09b, fontFamily: _f);
  static const userOutlined = IconData(0xe09d, fontFamily: _f);
  static const userGroup = IconData(0xe09c, fontFamily: _f);
  static const walletFilled = IconData(0xe0a0, fontFamily: _f);
  static const walletOutlined = IconData(0xe0a1, fontFamily: _f);
  static const voucher = IconData(0xe0b2, fontFamily: _f);
  static const earn = IconData(0xe0b4, fontFamily: _f);
  static const explore = IconData(0xe0b7, fontFamily: _f);
}

String money(num v, {int dp = 2}) {
  final neg = v < 0;
  final s = v.abs().toStringAsFixed(dp);
  final parts = s.split('.');
  final i = parts[0].replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (_) => ',');
  return '${neg ? '-' : ''}$i${dp > 0 ? '.${parts[1]}' : ''}';
}

String pct(double v) => '${v >= 0 ? '+' : ''}${v.toStringAsFixed(2)}%';

TextStyle ts(double size, {FontWeight w = FontWeight.w400, Color c = DC.ink, double? h}) =>
    TextStyle(fontSize: size, fontWeight: w, color: c, height: h, fontFamily: 'Poppins', fontFamilyFallback: const ['NotoSansThai']);

class DimeLogo extends StatelessWidget {
  final double height;
  final bool invert;
  const DimeLogo({super.key, this.height = 24, this.invert = false});
  @override
  Widget build(BuildContext context) =>
      SvgPicture.asset(invert ? 'assets/img/dime_logo_invert.svg' : 'assets/img/dime_logo.svg', height: height);
}

class DimeButton extends StatelessWidget {
  final String label;
  final VoidCallback? onPressed;
  final bool outlined;
  final Color color;
  const DimeButton(this.label, {super.key, this.onPressed, this.outlined = false, this.color = DC.ink});
  @override
  Widget build(BuildContext context) {
    final shape = RoundedRectangleBorder(borderRadius: BorderRadius.circular(12));
    final child = Text(label, style: ts(16, w: FontWeight.w600, c: outlined ? DC.ink : Colors.white));
    return SizedBox(
      height: 52,
      width: double.infinity,
      child: outlined
          ? OutlinedButton(onPressed: onPressed, style: OutlinedButton.styleFrom(shape: shape, side: const BorderSide(color: DC.ink, width: 1.2)), child: child)
          : FilledButton(
              onPressed: onPressed,
              style: FilledButton.styleFrom(backgroundColor: color, disabledBackgroundColor: DC.grey2, shape: shape),
              child: child),
    );
  }
}

class DTag extends StatelessWidget {
  final String label;
  final Color fg;
  final Color bg;
  final IconData? icon;
  const DTag(this.label, {super.key, this.fg = DC.purple, this.bg = DC.purpleSoft, this.icon});
  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(20)),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          if (icon != null) ...[Icon(icon, size: 12, color: fg), const SizedBox(width: 4)],
          Text(label, style: ts(11, w: FontWeight.w500, c: fg)),
        ]),
      );
}

class ChangeLine extends StatelessWidget {
  final double value;
  final String? suffix;
  final double size;
  const ChangeLine(this.value, {super.key, this.suffix, this.size = 13});
  @override
  Widget build(BuildContext context) {
    final c = value >= 0 ? DC.up : DC.down;
    return Row(mainAxisSize: MainAxisSize.min, children: [
      Icon(value >= 0 ? DI.arrowUpRight : DI.arrowDownRight, size: size + 1, color: c),
      const SizedBox(width: 4),
      Text('${value.abs().toStringAsFixed(2)}%', style: ts(size, w: FontWeight.w600, c: c)),
      if (suffix != null) ...[const SizedBox(width: 6), Text(suffix!, style: ts(size - 2, c: DC.grey))],
    ]);
  }
}

/// Deterministic pseudo price path ending at the current change.
List<double> pricePath(String seed, double changePct, {int n = 60}) {
  final r = Random(seed.hashCode);
  final pts = <double>[];
  var v = 100.0;
  for (var i = 0; i < n; i++) {
    v += (r.nextDouble() - 0.47) * 2.2;
    pts.add(v);
  }
  final drift = (changePct.abs() < 0.3 ? 4 : changePct * 3) - (pts.last - pts.first);
  return [for (var i = 0; i < n; i++) pts[i] + drift * i / n];
}

class AreaChart extends StatelessWidget {
  final List<double> data;
  final Color color;
  final double height;
  final bool fill;
  final bool bars;
  const AreaChart(this.data, {super.key, this.color = DC.up, this.height = 180, this.fill = true, this.bars = false});
  @override
  Widget build(BuildContext context) =>
      SizedBox(height: height, width: double.infinity, child: CustomPaint(painter: _AreaPainter(data, color, fill, bars)));
}

class _AreaPainter extends CustomPainter {
  final List<double> d;
  final Color c;
  final bool fill;
  final bool bars;
  _AreaPainter(this.d, this.c, this.fill, this.bars);
  @override
  void paint(Canvas canvas, Size s) {
    if (d.length < 2) return;
    final lo = d.reduce(min), hi = d.reduce(max);
    final span = (hi - lo) == 0 ? 1 : hi - lo;
    final chartH = bars ? s.height * 0.78 : s.height;
    Offset p(int i) => Offset(s.width * i / (d.length - 1), chartH - (d[i] - lo) / span * (chartH * 0.86) - chartH * 0.04);
    if (bars) {
      final r = Random(d.length);
      final bp = Paint()..color = const Color(0xFFE6E8EC);
      for (var i = 0; i < d.length; i++) {
        final bh = (0.25 + r.nextDouble() * 0.75) * s.height * 0.2;
        canvas.drawRect(Rect.fromLTWH(s.width * i / d.length, s.height - bh, s.width / d.length * 0.6, bh), bp);
      }
    }
    final path = Path()..moveTo(p(0).dx, p(0).dy);
    for (var i = 1; i < d.length; i++) {
      path.lineTo(p(i).dx, p(i).dy);
    }
    if (fill) {
      final area = Path.from(path)
        ..lineTo(s.width, chartH)
        ..lineTo(0, chartH)
        ..close();
      canvas.drawPath(
          area,
          Paint()
            ..shader = LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [c.withValues(alpha: 0.28), c.withValues(alpha: 0.0)])
                .createShader(Offset.zero & s));
    }
    canvas.drawPath(path, Paint()
      ..color = c
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8
      ..strokeJoin = StrokeJoin.round);
  }

  @override
  bool shouldRepaint(covariant _AreaPainter o) => o.d != d;
}

/// Circular symbol badge used in lists in place of remote logos.
class SymbolAvatar extends StatelessWidget {
  final String symbol;
  final double size;
  const SymbolAvatar(this.symbol, {super.key, this.size = 40});
  static const _colors = {
    'AAPL': Color(0xFF111111),
    'NVDA': Color(0xFF76B900),
    'TSLA': Color(0xFFE31937),
    'MSFT': Color(0xFF00A4EF),
    'VOO': Color(0xFF96151D),
    'PTT': Color(0xFF1F4E9E),
    'CPALL': Color(0xFF00843D),
    'KKP': Color(0xFF5B2C83),
    'AOT': Color(0xFF7A5C2E),
    'GOLD': Color(0xFFC8961B),
  };
  @override
  Widget build(BuildContext context) {
    final c = _colors[symbol] ?? DC.purple;
    return Container(
      width: size,
      height: size,
      alignment: Alignment.center,
      decoration: BoxDecoration(color: c, shape: BoxShape.circle),
      child: Text(symbol.length > 4 ? symbol.substring(0, 3) : symbol, style: ts(symbol.length > 3 ? size * 0.24 : size * 0.3, w: FontWeight.w700, c: Colors.white)),
    );
  }
}

class DimeAppBar extends StatelessWidget implements PreferredSizeWidget {
  final String? title;
  final String? subtitle;
  final List<Widget> actions;
  const DimeAppBar({super.key, this.title, this.subtitle, this.actions = const []});
  @override
  Size get preferredSize => const Size.fromHeight(56);
  @override
  Widget build(BuildContext context) => AppBar(
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
        elevation: 0,
        centerTitle: true,
        leading: IconButton(key: const Key('back'), icon: const Icon(DI.arrowLeft, color: DC.ink, size: 22), onPressed: () => Navigator.of(context).maybePop()),
        title: title == null
            ? null
            : Column(mainAxisSize: MainAxisSize.min, children: [
                Text(title!, style: ts(16, w: FontWeight.w600)),
                if (subtitle != null) Text(subtitle!, style: ts(11, c: DC.grey)),
              ]),
        actions: actions,
      );
}

class SectionHeader extends StatelessWidget {
  final String title;
  final Widget? trailing;
  const SectionHeader(this.title, {super.key, this.trailing});
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 10),
        child: Row(children: [Expanded(child: Text(title, style: ts(18, w: FontWeight.w600))), ?trailing]),
      );
}

class WhiteCard extends StatelessWidget {
  final Widget child;
  final EdgeInsets padding;
  final EdgeInsets margin;
  const WhiteCard({super.key, required this.child, this.padding = const EdgeInsets.all(16), this.margin = const EdgeInsets.symmetric(horizontal: 16)});
  @override
  Widget build(BuildContext context) => Container(
        margin: margin,
        padding: padding,
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(16),
          boxShadow: const [BoxShadow(color: Color(0x0F1B2A4A), blurRadius: 16, offset: Offset(0, 4))],
        ),
        child: Material(type: MaterialType.transparency, child: child),
      );
}

Future<bool> dimeAction(BuildContext context, Future<void> Function() fn, String success) async {
  final m = ScaffoldMessenger.of(context);
  try {
    await fn();
    m.showSnackBar(SnackBar(
      behavior: SnackBarBehavior.floating,
      backgroundColor: DC.ink,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      content: Row(children: [const Icon(DI.done, color: DC.mint, size: 20), const SizedBox(width: 10), Expanded(child: Text(success, style: ts(14, c: Colors.white)))]),
    ));
    return true;
  } catch (e) {
    m.showSnackBar(SnackBar(
      behavior: SnackBarBehavior.floating,
      backgroundColor: DC.down,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      content: Text('$e', style: ts(14, c: Colors.white)),
    ));
    return false;
  }
}
