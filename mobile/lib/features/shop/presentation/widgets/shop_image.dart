import 'package:flutter/material.dart';

import '../../../../core/theme/palette.dart';

/// A network image for shop content (store logos/banners, item photos) that
/// degrades gracefully: a tinted placeholder with a glyph while loading, on
/// error, or when there is no image at all. Keeps every shop surface consistent
/// and never shows a broken-image icon on the intermittent data this app targets.
class ShopImage extends StatelessWidget {
  const ShopImage({
    super.key,
    required this.url,
    required this.width,
    required this.height,
    this.borderRadius = 14,
    this.icon = Icons.storefront_outlined,
    this.fit = BoxFit.cover,
  });

  final String? url;
  final double width;
  final double height;
  final double borderRadius;
  final IconData icon;
  final BoxFit fit;

  @override
  Widget build(BuildContext context) {
    final radius = BorderRadius.circular(borderRadius);
    return ClipRRect(
      borderRadius: radius,
      child: SizedBox(
        width: width,
        height: height,
        child: url == null
            ? _placeholder(context)
            : Image.network(
                url!,
                width: width,
                height: height,
                fit: fit,
                loadingBuilder: (context, child, progress) =>
                    progress == null ? child : _placeholder(context),
                errorBuilder: (context, _, __) => _placeholder(context),
              ),
      ),
    );
  }

  Widget _placeholder(BuildContext context) => Container(
        width: width,
        height: height,
        color: context.soma.surfaceRaised,
        alignment: Alignment.center,
        child: Icon(icon, color: context.soma.textSlate, size: width * 0.42),
      );
}
