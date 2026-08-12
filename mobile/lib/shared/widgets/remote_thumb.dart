import 'package:flutter/material.dart';

import '../../core/theme/palette.dart';
import '../utils/media_url.dart';

/// A square product/store image with a glyph where the image isn't.
///
/// Shopping without pictures is choosing dinner from a two-line text row, and
/// the catalog carried `photo_path` off the wire without ever drawing it. The
/// counter-argument — this app is built for expensive, intermittent data — is
/// real, so the thumbnail is built for that case rather than against it:
///
///  * **Decode at display size.** `cacheWidth` is set from the logical size and
///    the device pixel ratio, so a 2000 px seller upload is decoded to ~120 px
///    of bitmap instead of holding 16 MB of ARGB per row. This is the part that
///    keeps a long catalog scrolling on low-end hardware.
///  * **The fallback is the design, not an error.** No path, a dead link, a
///    404, a store that never uploaded anything: all land on the same tonal
///    chip and glyph the shop used before images existed. A row never collapses
///    or shifts because an image didn't arrive.
///  * **No layout shift.** The box is the same size in all three states, so the
///    list doesn't reflow as images land.
///
/// It cannot make the *download* smaller — that needs server-side thumbnails.
/// Until the backend grows an upload and serving path, every store renders the
/// fallback, which is exactly what it rendered before.
class RemoteThumb extends StatelessWidget {
  const RemoteThumb({
    super.key,
    required this.path,
    required this.fallbackIcon,
    this.size = 56,
    this.radius = 14,
  });

  /// The raw `logo_path` / `photo_path` from the API. Null is the common case.
  final String? path;

  final IconData fallbackIcon;
  final double size;
  final double radius;

  @override
  Widget build(BuildContext context) {
    final url = mediaUrl(path);
    final shape = BorderRadius.circular(radius);

    return SizedBox(
      width: size,
      height: size,
      child: ClipRRect(
        borderRadius: shape,
        child: url == null
            ? _Fallback(icon: fallbackIcon, size: size)
            : Image.network(
                url,
                width: size,
                height: size,
                fit: BoxFit.cover,
                // Decode to the pixels this box will actually paint.
                cacheWidth: _decodeWidth(context),
                // Keeps the last frame during a rebuild instead of flashing
                // back to the loading fill.
                gaplessPlayback: true,
                // The item's name sits immediately beside this; announcing the
                // image too would just make TalkBack say everything twice.
                excludeFromSemantics: true,
                loadingBuilder: (context, child, progress) =>
                    progress == null ? child : _Fallback(icon: fallbackIcon, size: size),
                errorBuilder: (context, _, __) =>
                    _Fallback(icon: fallbackIcon, size: size),
              ),
      ),
    );
  }

  /// Physical pixels across, so the decoder allocates for this box and not for
  /// whatever the seller uploaded. Clamped: a foldable at 3.5x shouldn't decode
  /// a thumbnail at 400 px either.
  int _decodeWidth(BuildContext context) {
    final ratio = MediaQuery.maybeDevicePixelRatioOf(context) ??
        View.maybeOf(context)?.devicePixelRatio ??
        1.0;
    return (size * ratio).clamp(size, 320).round();
  }
}

class _Fallback extends StatelessWidget {
  const _Fallback({required this.icon, required this.size});

  final IconData icon;
  final double size;

  @override
  Widget build(BuildContext context) {
    return ColoredBox(
      color: context.soma.surfaceRaised,
      child: Center(
        child: Icon(
          icon,
          // Roughly the proportion the 38 dp place-tile chip uses, so the
          // glyph looks like it belongs to the same family of chips.
          size: size * 0.46,
          color: context.soma.textSlate,
        ),
      ),
    );
  }
}
