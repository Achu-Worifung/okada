import 'package:flutter/material.dart';

import '../theme/typography.dart';
import '../../core/theme/palette.dart';

/// Shown while the stored session is being restored: the brand mark front and
/// center, with a quiet spinner so a slow network never looks like a freeze.
class SplashScreen extends StatelessWidget {
  const SplashScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Stack(
          children: [
            Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    width: 64,
                    height: 64,
                    decoration: BoxDecoration(
                      color: context.soma.primary,
                      borderRadius: BorderRadius.circular(19),
                    ),
                    child: Icon(
                      Icons.inventory_2_outlined,
                      color: context.soma.onPrimary,
                      size: 34,
                    ),
                  ),
                  const SizedBox(height: 16),
                  Text('OkadaDrop', style: context.text.h1),
                ],
              ),
            ),
            Align(
              alignment: Alignment.bottomCenter,
              child: Padding(
                padding: EdgeInsets.only(bottom: 40),
                child: SizedBox(
                  width: 22,
                  height: 22,
                  child: CircularProgressIndicator(
                    strokeWidth: 2.4,
                    color: context.soma.primary,
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
