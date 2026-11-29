import 'package:flutter/material.dart';
import 'package:pilotiq/src/localization/generated/app_localizations.dart';
import 'package:pilotiq/src/materials/materials_models.dart';

/// The sources of an explanation or a summary section: a collapsed area
/// ("Sources (N)", N points) with one line per document: its title once,
/// then its points separated by commas.
class MaterialSources extends StatelessWidget {
  const MaterialSources({super.key, required this.refs});

  final List<RefGroup> refs;

  @override
  Widget build(BuildContext context) {
    final style = Theme.of(context).textTheme.bodySmall
        ?.copyWith(fontStyle: FontStyle.italic);
    final points = refs.fold<int>(0, (n, g) => n + g.locs.length);
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      childrenPadding: const EdgeInsetsDirectional.only(start: 8, bottom: 4),
      dense: true,
      shape: const Border(),
      collapsedShape: const Border(),
      expandedCrossAxisAlignment: CrossAxisAlignment.start,
      expandedAlignment: AlignmentDirectional.centerStart,
      title: Text(
        AppLocalizations.of(context)!.materialsSourcesTitle(points),
        style: style,
      ),
      children: [
        for (final group in refs)
          Padding(
            padding: const EdgeInsets.only(bottom: 4),
            child: Text.rich(
              TextSpan(
                children: [
                  TextSpan(
                    text: group.title,
                    style: const TextStyle(fontWeight: FontWeight.bold),
                  ),
                  TextSpan(text: ': ${group.locs.join(', ')}'),
                ],
              ),
              style: style,
            ),
          ),
      ],
    );
  }
}
