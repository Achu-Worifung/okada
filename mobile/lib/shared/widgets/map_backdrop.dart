import 'package:flutter/material.dart';

import '../../core/theme/colors.dart';

/// A lightweight stylised map background matching the design's illustrated map
/// (screens 04 / 10 / 11). Rendered with a [CustomPainter] so it needs no Maps
/// SDK or API key to display; real geocoding/distance still come from Google via
/// the backend. Drop in `google_maps_flutter` here to make it interactive.
class MapBackdrop extends StatelessWidget {
  const MapBackdrop({super.key, this.markerAlignment = const Alignment(0, -0.2)});

  final Alignment markerAlignment;

  @override
  Widget build(BuildContext context) {
    return ColoredBox(
      color: SomaColors.mapBase,
      child: Stack(
        children: [
          Positioned.fill(child: CustomPaint(painter: _MapPainter())),
          Align(
            alignment: markerAlignment,
            child: Container(
              width: 20,
              height: 20,
              decoration: BoxDecoration(
                color: SomaColors.primary,
                shape: BoxShape.circle,
                border: Border.all(color: Colors.white, width: 4),
                boxShadow: const [
                  BoxShadow(color: Color(0x40000000), blurRadius: 8, offset: Offset(0, 3)),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _MapPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final block = Paint()..color = SomaColors.mapBlock;
    final road = Paint()
      ..color = Colors.white
      ..strokeWidth = 14
      ..strokeCap = StrokeCap.round;

    // City blocks.
    void rect(double l, double t, double w, double h) => canvas.drawRRect(
          RRect.fromRectAndRadius(Rect.fromLTWH(l, t, w, h), const Radius.circular(8)),
          block,
        );
    rect(-10, size.height * 0.14, size.width * 0.4, size.height * 0.13);
    rect(size.width * 0.62, size.height * 0.10, size.width * 0.45, size.height * 0.15);
    rect(size.width * 0.08, size.height * 0.36, size.width * 0.4, size.height * 0.14);
    rect(size.width * 0.64, size.height * 0.38, size.width * 0.45, size.height * 0.14);

    // Roads.
    canvas.drawLine(Offset(0, size.height * 0.30), Offset(size.width, size.height * 0.30), road);
    canvas.drawLine(Offset(0, size.height * 0.56), Offset(size.width, size.height * 0.56), road);
    canvas.drawLine(Offset(size.width * 0.5, 0), Offset(size.width * 0.5, size.height), road);
    canvas.drawLine(Offset(size.width * 0.18, 0), Offset(size.width * 0.18, size.height),
        road..strokeWidth = 7);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
