#!/usr/bin/env python3
"""COMP 3110 reproducible line-tracking evaluator (standard library only).

Use `python evaluate.py --help` for CLI. This script does NOT implement line matching;
it scores predictions made by the team's independently implemented tracker.
"""
from __future__ import annotations
import argparse
import csv
import importlib
import inspect
import json
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

@dataclass
class Case:
    case_id: str
    dataset: str
    old_file: Path
    new_file: Path
    # Each old line has a set of accepted target tuples; alternatives are accepted.
    truth: dict[int, set[tuple[int, ...]]]
    note: str = ""


def parse_targets(raw: Any) -> tuple[int, ...]:
    if isinstance(raw, (list, tuple, set)):
        vals = [int(x) for x in raw]
    elif isinstance(raw, int):
        vals = [raw]
    elif isinstance(raw, str):
        raw = raw.strip().strip('[](){}')
        if not raw:
            raise ValueError('empty mapping target')
        vals = [int(p.strip()) for p in raw.split(',')]
    else:
        raise ValueError(f'unsupported mapping target: {raw!r}')
    if not vals or any(x == 0 or x < -1 for x in vals) or (-1 in vals and len(vals) > 1):
        raise ValueError(f'invalid target lines: {vals}')
    if len(vals) != len(set(vals)):
        raise ValueError(f'duplicate target lines: {vals}')
    return tuple(sorted(vals)) if vals != [-1] else (-1,)


def source_line_count(path: Path) -> int:
    # Keep physical newline positions, including an intentionally final blank line.
    data = path.read_bytes()
    if not data:
        return 0
    return len(data.splitlines())


def validate_case(c: Case) -> None:
    n_old = source_line_count(c.old_file)
    n_new = source_line_count(c.new_file)
    for old, options in c.truth.items():
        if old < 1 or old > n_old:
            raise ValueError(f'{c.case_id}: old line {old} outside 1..{n_old}')
        for target in options:
            for new in target:
                if new != -1 and not (1 <= new <= n_new):
                    raise ValueError(f'{c.case_id}: new line {new} outside 1..{n_new}')


def custom_cases(folder: Path) -> list[Case]:
    cases = []
    for xml in sorted(folder.glob('pair_*/mappings.xml')):
        root = ET.parse(xml).getroot()
        if root.tag != 'mappings':
            raise ValueError(f'{xml}: expected <mappings>')
        truth: dict[int, set[tuple[int, ...]]] = {}
        for mapping in root.findall('mapping'):
            old, target = int(mapping.attrib['old']), parse_targets(mapping.attrib['new'])
            if old in truth:
                raise ValueError(f'{xml}: duplicate old line {old}; review it manually')
            truth[old] = {target}
        case = Case(xml.parent.name, 'new_dataset', xml.parent / root.attrib.get('old_file', 'old.py'),
                    xml.parent / root.attrib.get('new_file', 'new.py'), truth)
        validate_case(case)
        cases.append(case)
    if not cases:
        raise ValueError(f'No pair_*/mappings.xml found in {folder}')
    return cases


def eclipse_cases(folder: Path, include_v1: bool, include_unchecked: bool) -> tuple[list[Case], list[str]]:
    cases, skipped = [], []
    for xml in sorted(folder.glob('*.xml')):
        root = ET.parse(xml).getroot()
        if root.tag != 'TEST':
            skipped.append(f'{xml.name}: non-benchmark XML')
            continue
        stem = xml.stem
        old_path = folder / f'{stem}_1.java'
        if not old_path.exists():
            skipped.append(f'{stem}: no _1.java baseline')
            continue
        for version in root.findall('VERSION'):
            version_no = int(version.attrib['NUMBER'])
            new_path = folder / f'{stem}_{version_no}.java'
            case_id = f'{stem}_v{version_no}'
            if version_no == 1 and not include_v1:
                skipped.append(f'{case_id}: self-comparison v1 excluded')
                continue
            if version.attrib.get('CHECKED','').upper() != 'TRUE' and not include_unchecked:
                skipped.append(f'{case_id}: CHECKED is not TRUE')
                continue
            if not new_path.exists():
                skipped.append(f'{case_id}: missing source file')
                continue
            truth: dict[int, set[tuple[int, ...]]] = {}
            for loc in version.findall('LOCATION'):
                old = int(loc.attrib['ORIG'])
                candidates = {parse_targets(loc.attrib['NEW'])}
                for alt in loc.findall('ALT'):
                    candidates.add(parse_targets(alt.attrib['NEW']))
                # Repeated ORIG entries in benchmark represent alternative acceptable correspondences.
                truth.setdefault(old, set()).update(candidates)
            case = Case(case_id, 'professor_eclipse', old_path, new_path, truth,
                        f'checked={version.attrib.get("CHECKED", "unknown")}')
            validate_case(case)
            cases.append(case)
    if not cases:
        raise ValueError(f'No eligible Eclipse test cases found in {folder}')
    return cases, skipped


def normalized_predictions(raw: Any) -> dict[int, tuple[int, ...]]:
    if not isinstance(raw, dict):
        raise ValueError('tracker must return a dictionary {old_line: new_line_or_list}')
    result = {}
    for k, v in raw.items():
        old = int(k)
        if old < 1:
            raise ValueError(f'invalid old line {old}')
        result[old] = parse_targets(v)
    return result


def csv_predictions(path: Path) -> dict[int, tuple[int, ...]]:
    with path.open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not {'old','new'} <= set(reader.fieldnames):
            raise ValueError(f'{path}: CSV must have columns old,new')
        output = {}
        for row in reader:
            old = int(row['old'])
            if old in output:
                raise ValueError(f'{path}: duplicate prediction for old line {old}')
            output[old] = parse_targets(row['new'])
        return output


def tracker_function(spec: str):
    if ':' not in spec:
        raise ValueError('Use --tracker module:function, e.g. tracker:track_lines')
    module, func = spec.split(':', 1)
    fn = getattr(importlib.import_module(module), func)
    if not callable(fn):
        raise ValueError('Tracker function is not callable')
    return fn


def evaluate_case(c: Case, predictions: dict[int, tuple[int, ...]]):
    rows, correct = [], 0
    for old, accepted in sorted(c.truth.items()):
        pred = predictions.get(old)
        ok = pred in accepted
        correct += bool(ok)
        if ok:
            status = 'correct'
        elif pred is None:
            status = 'missing_prediction'
        elif pred == (-1,):
            status = 'eliminate'
        elif (-1,) in accepted:
            status = 'spurious'
        else:
            status = 'change'
        rows.append({'dataset':c.dataset,'case':c.case_id,'old':old,
                     'expected':' | '.join(','.join(map(str,a)) for a in sorted(accepted)),
                     'predicted':'' if pred is None else ','.join(map(str,pred)),
                     'status':status})
    extra = set(predictions) - set(c.truth)
    # Unannotated lines are NOT part of accuracy; report extras for transparency.
    return {'dataset':c.dataset,'case':c.case_id,'total':len(c.truth),'correct':correct,
            'incorrect':len(c.truth)-correct,
            'accuracy':100*correct/len(c.truth) if c.truth else 0,
            'unannotated_predictions':len(extra)}, rows


def aggregate(rows: list[dict], label: str) -> dict:
    total = sum(r['total'] for r in rows)
    good = sum(r['correct'] for r in rows)
    return {'dataset':label,'cases':len(rows),'total':total,'correct':good,
            'incorrect':total-good,'accuracy':round(100*good/total,2) if total else 0}


def save_csv(dest: Path, rows: list[dict], columns: list[str]):
    with dest.open('w', encoding='utf-8', newline='') as f:
        out = csv.DictWriter(f, fieldnames=columns)
        out.writeheader()
        out.writerows(rows)


def main() -> int:
    p = argparse.ArgumentParser(description='Score COMP3110 predictions against the two XML ground-truth datasets.')
    p.add_argument('--custom', type=Path, help='Path to your dataset/ folder')
    p.add_argument('--eclipse', type=Path, help='Path to extracted eclipseTest/ folder')
    inputs = p.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--tracker', help='Importable tracker function module:function; accepts two file paths')
    inputs.add_argument('--predictions-dir', type=Path, help='Directory of predictions named <case_id>.csv with old,new columns')
    inputs.add_argument('--self-test', action='store_true', help='Demonstration only: use ground truth as predictions, not a real evaluation')
    p.add_argument('--out', type=Path, default=Path('results'), help='Output results directory')
    p.add_argument('--include-v1', action='store_true', help='Include version-1 self-comparison cases')
    p.add_argument('--include-unchecked', action='store_true', help='Include CHECKED=FALSE benchmark cases')
    args = p.parse_args()
    if not args.custom and not args.eclipse:
        p.error('Provide at least one of --custom or --eclipse')
    cases: list[Case] = []
    skipped: list[str] = []
    if args.custom:
        cases.extend(custom_cases(args.custom))
    if args.eclipse:
        more, reasons = eclipse_cases(args.eclipse,args.include_v1,args.include_unchecked)
        cases.extend(more)
        skipped.extend(reasons)
    tracker = tracker_function(args.tracker) if args.tracker else None
    per_case, mapping_rows, missing = [], [], []
    for c in cases:
        if args.self_test:
            preds = {line: sorted(expected)[0] for line, expected in c.truth.items()}
        elif tracker:
            preds = normalized_predictions(tracker(str(c.old_file),str(c.new_file)))
        else:
            path = args.predictions_dir / (c.case_id + '.csv')
            if not path.exists():
                missing.append(c.case_id)
                continue
            preds = csv_predictions(path)
        row, individual = evaluate_case(c,preds)
        per_case.append(row)
        mapping_rows.extend(individual)
    args.out.mkdir(parents=True,exist_ok=True)
    if per_case:
        save_csv(args.out/'per_case.csv',per_case,list(per_case[0]))
    if mapping_rows:
        save_csv(args.out/'mapping_details.csv',mapping_rows,list(mapping_rows[0]))
        errors = [r for r in mapping_rows if r['status']!='correct']
        save_csv(args.out/'errors.csv',errors,list(mapping_rows[0]))
    summary = [aggregate([x for x in per_case if x['dataset']==ds],ds) for ds in ('new_dataset','professor_eclipse') if any(x['dataset']==ds for x in per_case)]
    if summary:
        summary.append(aggregate(per_case,'combined'))
        save_csv(args.out/'summary.csv',summary,list(summary[0]))
    metadata = {'mode':'SELF-TEST: NOT ALGORITHM ACCURACY' if args.self_test else 'real_predictions',
                'evaluated_cases':len(per_case),'missing_prediction_cases':missing,
                'skipped_eclipse_cases':skipped,
                'scoring':'one annotated old-line decision; accepted ALT or duplicate ORIG targets allowed; -1 correct only when ground truth -1',
                'limitations':'unannotated old lines are excluded from the accuracy denominator; split lines require explicit multiple targets'}
    (args.out/'evaluation_notes.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    print(metadata['mode'])
    for row in summary:
        print(f"{row['dataset']:19} cases={row['cases']:2} mapped={row['total']:3} correct={row['correct']:3} incorrect={row['incorrect']:3} accuracy={row['accuracy']:.2f}%")
    if missing:
        print(f'WARNING: {len(missing)} cases missing prediction CSV files; see evaluation_notes.json')
    if skipped:
        print(f'NOTE: {len(skipped)} Eclipse records excluded; see evaluation_notes.json')
    print(f'Reports saved in {args.out.resolve()}')
    return 0 if not missing else 2

if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError,FileNotFoundError,ImportError,AttributeError,ET.ParseError) as exc:
        print(f'ERROR: {exc}',file=sys.stderr)
        sys.exit(1)
