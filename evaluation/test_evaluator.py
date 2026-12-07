"""Independent checks for COMP3110 evaluate.py. Does not alter dataset files."""
from pathlib import Path
from evaluate import Case, evaluate_case, parse_targets, normalized_predictions, custom_cases, eclipse_cases


def check(name, condition):
    if not condition:
        raise AssertionError(f"FAIL: {name}")
    print(f"PASS: {name}")


def example_case():
    return Case('verification', 'test', Path('old.py'), Path('new.py'), {
        1: {(1,)}, 2: {(3,)}, 3: {(-1,)}, 4: {(8, 9,)}
    })


def main():
    case = example_case()
    # (1) Wrong prediction is counted as an error.
    result, rows = evaluate_case(case, {1:(1,),2:(4,),3:(-1,),4:(8,9)})
    check('Wrong prediction: total=4, correct=3, incorrect=1, accuracy=75%',
          (result['total'], result['correct'], result['incorrect'], result['accuracy']) == (4,3,1,75.0))
    check('Wrong prediction is labeled change',
          next(r for r in rows if r['old']==2)['status']=='change')

    # (2) Missing prediction stays in denominator and is counted wrong.
    result, rows = evaluate_case(case, {1:(1,),3:(-1,),4:(8,9)})
    check('Missing prediction counts as incorrect, accuracy=75%',
          (result['total'],result['correct'],result['incorrect'],result['accuracy'])==(4,3,1,75.0))
    check('Missing prediction is labeled missing_prediction',
          next(r for r in rows if r['old']==2)['status']=='missing_prediction')

    # (3) Special mappings, including error categories.
    result, _ = evaluate_case(case, normalized_predictions({1:1,2:3,3:-1,4:[9,8]}))
    check('Correct deletion -1 and full split mapping (order-independent)',
          result['correct']==4 and result['accuracy']==100.0)
    result, rows = evaluate_case(case, {1:(1,),2:(3,),3:(5,),4:(8,)})
    check('Wrong deletion and incomplete split are incorrect', result['incorrect']==2)
    check('Wrong deletion is labeled spurious',
          next(r for r in rows if r['old']==3)['status']=='spurious')
    check('Incomplete split is labeled change',
          next(r for r in rows if r['old']==4)['status']=='change')
    check('Split notation parsed correctly', parse_targets('2,3,4')==(2,3,4))

    custom = Path(__file__).resolve().parent.parent / 'dataset'
    if custom.is_dir():
        cases = custom_cases(custom)
        split_cases = [c for c in cases if any(len(t)>1 for options in c.truth.values() for t in options)]
        check('Real custom dataset: 25 cases and 3 split cases', len(cases)==25 and len(split_cases)==3)
    else:
        print(f'SKIP: custom dataset directory not found at {custom} (use own folder path)')

    eclipse = Path(__file__).resolve().parent.parent / 'eclipseTest'
    if eclipse.is_dir():
        cases, _ = eclipse_cases(eclipse, False, False)
        with_alt = [(c,old,accepted) for c in cases for old,accepted in c.truth.items() if len(accepted)>1]
        check('Real Eclipse dataset contains acceptable alternative mappings', bool(with_alt))
        if with_alt:
            c,old,accepted=with_alt[0]
            first, alternative=sorted(accepted)[:2]
            baseline={k:sorted(opts)[0] for k,opts in c.truth.items()}
            baseline[old]=alternative
            result,_=evaluate_case(c,baseline)
            check('Real Eclipse alternative mapping is accepted',result['incorrect']==0)
    else:
        print(f'SKIP: Eclipse dataset not found at {eclipse} (use own folder path)')

    print('\nALL EXECUTED TESTS PASSED. This validates evaluator scoring, NOT team algorithm accuracy.')

if __name__=='__main__':
    main()
