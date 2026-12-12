import 'dart:math';
import 'package:flutter/material.dart';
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

  List<double> _series() {
    final r = Random('${widget.symbol}$range'.hashCode);
    const n = 48;
    final pct = range == 0 ? (widget.changePct.abs() < 0.2 ? 1.2 : widget.changePct) : (r.nextDouble() * 30 - 6) * (range + 1) / 4;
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

  @override
  Widget build(BuildContext context) {
    final data = _series();
    final up = data.last >= data.first;
    final color = up ? kGreen : _kDown;
    return Container(
      key: const Key('priceChart'),
      padding: const EdgeInsets.fromLTRB(12, 14, 12, 10),
      decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(16)),
      child: Column(children: [
        SizedBox(height: 170, width: double.infinity, child: CustomPaint(painter: _ChartPainter(data, color))),
        const SizedBox(height: 10),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            for (var i = 0; i < _ranges.length; i++)
              GestureDetector(
                key: Key('range_${_ranges[i]}'),
                onTap: () => setState(() => range = i),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                  decoration: BoxDecoration(
                    color: i == range ? color.withValues(alpha: 0.12) : Colors.transparent,
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(_ranges[i],
                      style: TextStyle(
                          fontSize: 12,
                          fontWeight: i == range ? FontWeight.w700 : FontWeight.w500,
                          color: i == range ? color : const Color(0xFF6B7570))),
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
  _ChartPainter(this.d, this.c);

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
    final last = p(d.length - 1);
    canvas.drawCircle(last, 7, Paint()..color = c.withValues(alpha: 0.2));
    canvas.drawCircle(last, 4, Paint()..color = c);
  }

  @override
  bool shouldRepaint(_ChartPainter o) => o.d != d || o.c != c;
}
