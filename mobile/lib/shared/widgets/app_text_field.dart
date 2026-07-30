import 'package:flutter/material.dart';

import '../../core/theme/spacing.dart';
import '../../core/theme/typography.dart';
import '../../core/theme/palette.dart';

/// A bordered text field matching the design's input style (14px radius).
class AppTextField extends StatelessWidget {
  const AppTextField({
    super.key,
    this.controller,
    this.focusNode,
    this.hintText,
    this.keyboardType,
    this.textCapitalization = TextCapitalization.none,
    this.autofocus = false,
    this.prefix,
    this.maxLines = 1,
    this.onChanged,
    this.onTap,
  });

  final TextEditingController? controller;
  final FocusNode? focusNode;
  final String? hintText;
  final TextInputType? keyboardType;
  final TextCapitalization textCapitalization;
  final bool autofocus;
  final Widget? prefix;
  final int maxLines;
  final ValueChanged<String>? onChanged;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final singleLine = maxLines == 1;
    final field = TextField(
      controller: controller,
      focusNode: focusNode,
      keyboardType: keyboardType,
      textCapitalization: textCapitalization,
      autofocus: autofocus,
      maxLines: maxLines,
      onChanged: onChanged,
      onTap: onTap,
      style: context.text.label,
      textAlignVertical: singleLine ? TextAlignVertical.center : null,
      decoration: InputDecoration(
        hintText: hintText,
        hintStyle: context.text.label.copyWith(color: context.soma.textMuted),
        prefixIcon: prefix,
        prefixIconConstraints: const BoxConstraints(minWidth: 0, minHeight: 0),
        contentPadding: EdgeInsets.symmetric(
          horizontal: 16,
          vertical: singleLine ? 0 : 16,
        ),
        filled: true,
        fillColor: context.soma.surface,
        enabledBorder: _border(context.soma.border),
        focusedBorder: _border(context.soma.primary),
      ),
    );
    // Pin single-line fields to the shared field height so forms line up.
    return singleLine
        ? SizedBox(height: SomaSpacing.fieldHeight, child: field)
        : field;
  }

  OutlineInputBorder _border(Color color) => OutlineInputBorder(
    borderRadius: BorderRadius.circular(SomaSpacing.radiusField),
    borderSide: BorderSide(color: color, width: 1.5),
  );
}
