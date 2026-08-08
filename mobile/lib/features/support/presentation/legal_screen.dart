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
                      // Matches the consent gate's cascade — this screen and
                      // that one render the same document, so they can't
                      // disagree about what a document title looks like.
                      style: context.text.h2,
                      // Two lines, because one plus ellipsis truncated
                      // "Terms of Service" to "Terms of Se…" as soon as the
                      // system font size came up, which is the setting most
                      // likely to be on for someone reading terms.
                      maxLines: 2,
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
                  const SizedBox(height: 18),
                  Text(doc.intro, style: context.text.body),
                  // Same type and same rhythm as the consent gate: h3 headings
                  // (they were `labelBold`, two pixels under the body they
                  // head), 32 above against 10 below so a section break beats
                  // the 24dp body line box instead of losing to it.
                  for (final section in doc.sections) ...[
                    const SizedBox(height: 32),
                    Text(section.heading, style: context.text.h3),
                    const SizedBox(height: 10),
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
