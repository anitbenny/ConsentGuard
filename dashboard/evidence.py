"""Read historical results without regenerating or changing experiment records."""
import json
import xml.etree.ElementTree as ET

from config import ROOT
from docs.report_sources import campaign, read_csv, read_json, sha256


FILES = {
    'report': ROOT / 'REPORT.md',
    'acceptance': ROOT / 'reports/acceptance.md',
    'attacks': ROOT / 'reports/attack_matrix.md',
    'propagation': ROOT / 'reports/settled_time.png',
    'outage': ROOT / 'reports/outage_tradeoff.png',
    'keepalive': ROOT / 'reports/keepalive_repro.png',
    'policy': ROOT / 'docs/policy.md',
    'risk': ROOT / 'docs/risk_register.md',
    'incident': ROOT / 'docs/ir_drill_record.md',
}


def historical_summary(root=ROOT):
    propagation, outage = campaign(root, 'propagation'), campaign(root, 'outage')
    context = read_json(root / 'runs/report_context.json')
    xml = root / context['test_source']
    cases = list(ET.parse(xml).iter('testcase'))
    if not cases:
        raise ValueError('Historical full-suite evidence is empty')
    probe = read_json(root / 'runs/keepalive_repro/results.json')
    for source, digest in probe['inputs'].items():
        if sha256(root / source) != digest:
            raise ValueError('Historical keepalive input changed: ' + source)
    normal = [r for r in propagation['raw'] if r['design'] == 'h' and r['cond'] == 'normal']
    return dict(
        kind='preserved_historical_evidence',
        propagation=dict(configurations=len(propagation['manifest']['configurations']),
                         reps=propagation['manifest']['reps'], trials=len(propagation['raw']),
                         rows=propagation['summary']),
        outage=dict(configurations=len(outage['manifest']['configurations']),
                    reps=outage['manifest']['reps'], trials=len(outage['raw']), rows=outage['summary']),
        original_false_denials=sum(int(r['false_denials']) for r in normal),
        acceptance=read_json(root / 'reports/acceptance.json'),
        attacks=read_csv(root / 'reports/attack_matrix.csv'),
        keepalive=dict(pairs=probe['total_pairs'], exception_types=probe['observed_fetch_exceptions'],
                       rows=probe['summaries']),
        recorded_tests=dict(cases=len(cases), failures=sum(c.find('failure') is not None or c.find('error') is not None for c in cases),
                            source=context['test_source']),
        sources=['runs/propagation_full', 'runs/outage_full', 'runs/keepalive_repro/results.json', context['test_source']],
        limitation='Saved measurements are separate from live dashboard actions. Original acceptance findings remain unchanged.')
