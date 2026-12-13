import 'dart:math';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../main.dart';

const _ranges = ['1D', '1W', '1M', '3M', '1Y', 'ALL'];
const _kDown = Color(0xFFE5484D);

class PriceChart extends StatefulWidget {
  final String symbol;
  final double price;
  final double changePct;
  const PriceChart({super.key, required this.symbol, required this.price, required this.changePct});
  @override
  State<PriceChart> createState() => _PriceChartState();
}

class _PriceChartState extends State<PriceChart> {
  int range = 0;
  int? scrubIdx;
  List<double>? _prevData;

  List<double> _series(int rIdx) {
    final r = Random('${widget.symbol}$rIdx'.hashCode);
    const n = 48;
    final pct = rIdx == 0 ? (widget.changePct.abs() < 0.2 ? 1.2 : widget.changePct) : (r.nextDouble() * 30 - 6) * (rIdx + 1) / 4;
    final start = widget.price / (1 + pct / 100);
    final vol = (widget.price - start).abs() * 0.18 + widget.price * 0.002;
    var v = 0.0, m = 0.0;
    final walk = <double>[];
    for (var i = 0; i < n; i++) {
      m = m * 0.7 + (r.nextDouble() - 0.5) * vol;
      v += m;
      walk.add(v);
    }
    return [for (var i = 0; i < n; i++) start + (widget.price - start) * i / (n - 1) + walk[i] - walk.last * i / (n - 1)];
  }

  String _timeLabel(int i, int total) {
    final frac = i / (total - 1);
    switch (range) {
      case 0:
        final mins = (9 * 60 + 30 + frac * 390).round();
        final h = (mins ~/ 60).toString().padLeft(2, '0');
        final m = (mins % 60).toString().padLeft(2, '0');
        return 'Today $h:$m';
      case 1:
        const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
        return days[(frac * (days.length - 1)).round()];
      case 2:
        final d = (1 + frac * 29).round();
        return 'Day $d of 30';
      case 3:
        final w = (1 + frac * 11).round();
        return 'Week $w of 12';
      case 4:
        const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
        return months[(frac * 11).round()];
      default:
        final yr = (2021 + frac * 5).round();
        return '$yr';
    }
  }

  void _updateScrub(double dx, double width, int len) {
    if (width <= 0) return;
    final idx = ((dx / width) * (len - 1)).round().clamp(0, len - 1);
    if (idx != scrubIdx) {
      HapticFeedback.selectionClick();
      setState(() => scrubIdx = idx);
    }
  }

  @override
  Widget build(BuildContext context) {
    final data = _series(range);
    final from = _prevData ?? data;
    final up = data.last >= data.first;
    final color = up ? kGreen : _kDown;
    final activeIdx = scrubIdx;
    final scrubPrice = activeIdx != null ? data[activeIdx] : null;
    final scrubPct = activeIdx != null ? (data[activeIdx] - data.first) / data.first * 100 : null;

    return Container(
      key: const Key('priceChart'),
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        boxShadow: const [BoxShadow(color: Color(0x0D064440), blurRadius: 12, offset: Offset(0, 4))],
      ),
      child: Column(children: [
        AnimatedSwitcher(
          duration: const Duration(milliseconds: 160),
          child: activeIdx != null
              ? Row(
                  key: ValueKey('scrub_$activeIdx'),
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Row(children: [
                      Text(
                        scrubPrice!.toStringAsFixed(scrubPrice < 50 ? 4 : 2),
                        style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800, color: kTealDark),
                      ),
                      const SizedBox(width: 8),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                        decoration: BoxDecoration(
                          color: (scrubPct! >= 0 ? kGreen : _kDown).withValues(alpha: 0.14),
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text(
                          '${scrubPct >= 0 ? '+' : ''}${scrubPct.toStringAsFixed(2)}%',
                          style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: scrubPct >= 0 ? kGreen : _kDown),
                        ),
                      ),
                    ]),
                    Text(_timeLabel(activeIdx, data.length), style: const TextStyle(fontSize: 11, color: Color(0xFF6B7C78), fontWeight: FontWeight.w600)),
                  ],
                )
              : Row(
                  key: const ValueKey('hint'),
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text('${_ranges[range]} range', style: const TextStyle(fontSize: 11, color: Color(0xFF6B7C78), fontWeight: FontWeight.w600)),
                    const Text('Drag chart to inspect', style: TextStyle(fontSize: 11, color: Color(0xFF8EA19C))),
                  ],
                ),
        ),
        const SizedBox(height: 6),
        LayoutBuilder(
          builder: (context, constraints) => GestureDetector(
            behavior: HitTestBehavior.opaque,
            onHorizontalDragStart: (d) => _updateScrub(d.localPosition.dx, constraints.maxWidth, data.length),
            onHorizontalDragUpdate: (d) => _updateScrub(d.localPosition.dx, constraints.maxWidth, data.length),
            onHorizontalDragEnd: (_) => setState(() => scrubIdx = null),
            onTapDown: (d) => _updateScrub(d.localPosition.dx, constraints.maxWidth, data.length),
            onTapUp: (_) => setState(() => scrubIdx = null),
            onTapCancel: () => setState(() => scrubIdx = null),
            child: TweenAnimationBuilder<double>(
              key: ValueKey('chart_${widget.symbol}_$range'),
              tween: Tween<double>(begin: 0, end: 1),
              duration: const Duration(milliseconds: 340),
              curve: Curves.easeOutCubic,
              builder: (_, t, _) {
                final interp = [
                  for (var i = 0; i < data.length; i++) from[i] + (data[i] - from[i]) * t,
                ];
                return SizedBox(
                  height: 170,
                  width: double.infinity,
                  child: CustomPaint(painter: _ChartPainter(interp, color, scrubIdx)),
                );
              },
            ),
          ),
        ),
        const SizedBox(height: 10),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            for (var i = 0; i < _ranges.length; i++)
              Material(
                color: Colors.transparent,
                borderRadius: BorderRadius.circular(20),
                clipBehavior: Clip.antiAlias,
                child: InkWell(
                  key: Key('range_${_ranges[i]}'),
                  borderRadius: BorderRadius.circular(20),
                  splashColor: color.withValues(alpha: 0.2),
                  onTap: () {
                    if (i == range) return;
                    HapticFeedback.selectionClick();
                    setState(() {
                      _prevData = data;
                      range = i;
                      scrubIdx = null;
                    });
                  },
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 200),
                    curve: Curves.easeOutCubic,
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    decoration: BoxDecoration(
                      color: i == range ? color.withValues(alpha: 0.14) : Colors.transparent,
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Text(
                      _ranges[i],
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: i == range ? FontWeight.w700 : FontWeight.w500,
                        color: i == range ? color : const Color(0xFF6B7570),
                      ),
                    ),
                  ),
                ),
              ),
          ],
        ),
      ]),
    );
  }
}

class _ChartPainter extends CustomPainter {
  final List<double> d;
  final Color c;
  final int? scrubIdx;
  _ChartPainter(this.d, this.c, this.scrubIdx);

  @override
  void paint(Canvas canvas, Size s) {
    final lo = d.reduce(min), hi = d.reduce(max);
    final span = hi - lo == 0 ? 1 : hi - lo;
    Offset p(int i) => Offset(s.width * i / (d.length - 1), s.height * 0.92 - (d[i] - lo) / span * s.height * 0.82);
    final grid = Paint()
      ..color = const Color(0xFFEDF1EE)
      ..strokeWidth = 1;
    for (var g = 1; g < 4; g++) {
      canvas.drawLine(Offset(0, s.height * g / 4), Offset(s.width, s.height * g / 4), grid);
    }
    final base = p(0).dy;
    final dash = Paint()
      ..color = const Color(0xFFB8C2BC)
      ..strokeWidth = 1;
    for (var x = 0.0; x < s.width; x += 8) {
      canvas.drawLine(Offset(x, base), Offset(x + 4, base), dash);
    }
    final line = Path()..moveTo(p(0).dx, p(0).dy);
    for (var i = 1; i < d.length; i++) {
      final a = p(i - 1), b = p(i), mx = (a.dx + b.dx) / 2;
      line.cubicTo(mx, a.dy, mx, b.dy, b.dx, b.dy);
    }
    final area = Path.from(line)
      ..lineTo(s.width, s.height)
      ..lineTo(0, s.height)
      ..close();
    canvas.drawPath(
        area,
        Paint()
          ..shader = LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [c.withValues(alpha: 0.28), c.withValues(alpha: 0.0)],
          ).createShader(Offset.zero & s));
    canvas.drawPath(
        line,
        Paint()
          ..color = c
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.4
          ..strokeCap = StrokeCap.round);

    final focus = scrubIdx != null ? p(scrubIdx!) : p(d.length - 1);
    if (scrubIdx != null) {
      final vLine = Paint()
        ..color = c.withValues(alpha: 0.45)
        ..strokeWidth = 1.2;
      for (var y = 0.0; y < s.height; y += 6) {
        canvas.drawLine(Offset(focus.dx, y), Offset(focus.dx, min(y + 3, s.height)), vLine);
      }
      canvas.drawCircle(focus, 9, Paint()..color = c.withValues(alpha: 0.22));
      canvas.drawCircle(focus, 5, Paint()..color = Colors.white);
      canvas.drawCircle(focus, 3.6, Paint()..color = c);
    } else {
      canvas.drawCircle(focus, 7, Paint()..color = c.withValues(alpha: 0.2));
      canvas.drawCircle(focus, 4, Paint()..color = c);
    }
  }

  @override
  bool shouldRepaint(_ChartPainter o) => o.d != d || o.c != c || o.scrubIdx != scrubIdx;
}
