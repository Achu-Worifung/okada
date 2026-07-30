import 'package:flutter/material.dart';

import '../../../core/theme/typography.dart';
import '../../../shared/widgets/soma_back_button.dart';
import '../domain/legal_content.dart';

/// Renders a bundled legal document (Terms of Service / Privacy Policy) as a
/// scrollable page of headed sections.
class LegalScreen extends StatelessWidget {
  const LegalScreen({super.key, required this.doc});

  final LegalDoc doc;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(22, 6, 22, 0),
              child: Row(
                children: [
                  const SomaBackButton(),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Text(
                      doc.title,
                      style: context.text.h3,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(22, 20, 22, 30),
                children: [
                  Text(doc.updated, style: context.text.caption),
                  const SizedBox(height: 14),
                  Text(doc.intro, style: context.text.body),
                  for (final section in doc.sections) ...[
                    const SizedBox(height: 24),
                    Text(section.heading, style: context.text.labelBold),
                    const SizedBox(height: 8),
                    Text(section.body, style: context.text.body),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
