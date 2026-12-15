String _group(String digits) {
  final b = StringBuffer();
  for (var i = 0; i < digits.length; i++) {
    if (i > 0 && (digits.length - i) % 3 == 0) b.write(',');
    b.write(digits[i]);
  }
  return b.toString();
}

String num2(double v, [int dp = 2]) {
  final neg = v < 0;
  final s = v.abs().toStringAsFixed(dp);
  final parts = s.split('.');
  final out = _group(parts[0]) + (parts.length > 1 ? '.${parts[1]}' : '');
  return neg ? '-$out' : out;
}

String thb(double v) => v < 0 ? '-฿${num2(v.abs())}' : '฿${num2(v)}';
String usd(double v) => v < 0 ? '-\$${num2(v.abs())}' : '\$${num2(v)}';
String pct(double v) => '${v >= 0 ? '+' : ''}${v.toStringAsFixed(2)}%';
