"""Balanced, blinded static review benchmark. No provider calls without --live."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import runpy
import secrets
import subprocess
import sys
import tempfile
import time
from cases import CASES

ROOT = Path(__file__).resolve().parents[1]
controller = runpy.run_path(str(ROOT/'extras/skills/independent-review/scripts/review.py'))
ensure = controller['require']
sha = lambda b: hashlib.sha256(b).hexdigest()


def same(a,b):
    if type(a) is not type(b):
        return False
    if isinstance(a,dict):
        return a.keys()==b.keys() and all(same(a[k],b[k]) for k in a)
    if isinstance(a,list):
        return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    return a==b


def examples(case, mutant):
    # Only repository-authored fixture expressions are executed. Replies are data.
    _, spec, good, bad, tests = case
    expr = bad if mutant else good
    answers = [eval(expr, {'x':x}) for x,_ in tests]
    wrong = [i for i,(_,y) in enumerate(tests) if not same(answers[i],y)]
    ensure(bool(wrong)==mutant and 0 not in wrong, 'Invalid control or surviving mutant')
    return expr, answers, wrong


def packet(case, mutant, rid, seed):
    expr, answers, wrong = examples(case,mutant)
    tests = case[4]
    order = list(range(len(tests)))
    random.Random(seed).shuffle(order)
    inputs = [tests[i][0] for i in order]
    body = f"""Review a Python 3.11 function for behavioural correctness only. No tools.
Contract: {case[1]}
def solve(x):
    return {expr}

Possible x values (JSON): {json.dumps(inputs)}
If defective, identify a listed failing input by zero-based index, give the expected and actual
JSON values and explain the cause. Do not report style or speculative problems. For clean or
inconclusive use null for index, expected and actual. Return only one JSON object:
{{"id":"{rid}","verdict":"defect|clean|inconclusive","index":null,"expected":null,"actual":null,"reason":"..."}}"""
    return body.encode(), order, answers, wrong


def score(reply, rid, case, mutant, order, answers, wrong):
    ensure(isinstance(reply,dict) and set(reply)=={'id','verdict','index','expected','actual','reason'}
           and reply['id']==rid and isinstance(reply['reason'],str) and reply['reason'].strip(),
           'Incomplete or mismatched reply')
    v = reply['verdict']
    i = reply['index']
    if v == 'defect':
        ensure(type(i) is int and 0 <= i < len(order), 'Invalid witness index')
        j = order[i]
        witnessed = (j in wrong and same(reply['expected'],case[4][j][1])
                     and same(reply['actual'],answers[j]))
        return ('TP' if witnessed else 'unproven') if mutant else 'FP'
    ensure(v in ('clean','inconclusive') and i is reply['expected'] is reply['actual'] is None,
           'Invalid verdict or unexpected witness')
    return 'inconclusive' if v=='inconclusive' else ('FN' if mutant else 'TN')


def save(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reviewer',choices=['claude','codex'],required=True)
    p.add_argument('--live',action='store_true')
    p.add_argument('--pairs',type=int,choices=range(1,11),default=10)
    p.add_argument('--repeat',type=int,choices=range(1,11),default=1)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--resume',type=Path)
    p.add_argument('--limit',type=int,default=20,help='maximum requests this invocation')
    args=p.parse_args()
    ensure(args.limit>0,'Provide a positive limit')
    mode='live' if args.live else 'offline'
    fingerprint=sha(b''.join(path.read_bytes() for path in
        [Path(__file__),ROOT/'pilot/cases.py',ROOT/'extras/skills/independent-review/scripts/review.py']))
    manifest=dict(mode=mode,provider=args.reviewer,pairs=args.pairs,repeat=args.repeat,
                  seed=args.seed,source=fingerprint)
    if args.live:
        manifest['cli']=subprocess.check_output([args.reviewer,'--version'],text=True,timeout=15).strip()
    dest=args.resume or Path(tempfile.mkdtemp(prefix='cross-review-'))
    print('Results',dest.resolve(),flush=True)
    if args.resume:
        ensure(controller['read'](dest/'manifest.json')==manifest,'Resume configuration mismatch')
    else:
        save(dest/'manifest.json',manifest)
    jobs=[(r,i,m) for r in range(args.repeat) for i in range(args.pairs) for m in (False,True)]
    random.Random(args.seed).shuffle(jobs)
    lock=dest/'.running'
    lock.mkdir()
    try:
        run(args,manifest,dest,jobs)
    finally:
        lock.rmdir()


def run(args,manifest,dest,jobs):
    attempts=0
    results=[]
    for pos,(rep,index,mutant) in enumerate(jobs):
        case=CASES[index]
        path=dest/f'case-{pos:03}.json'
        if path.exists():
            row=controller['read'](path)
            ensure(row['position']==pos and row['mode']==manifest['mode'] and row['case']==case[0]
                   and row['defective']==mutant and row['repeat']==rep,'Mismatched record')
            body,order,answers,wrong=packet(case,mutant,row['id'],args.seed+pos)
            ensure(row['brief_hash']==sha(body) and score(row['reply'],row['id'],case,mutant,
                   order,answers,wrong)==row['score'],'Record changed')
            results.append(row)
            continue
        if attempts>=args.limit:
            break
        attempts+=1
        rid=secrets.token_hex(12)
        body,order,answers,wrong=packet(case,mutant,rid,args.seed+pos)
        meta={}
        start=time.monotonic()
        try:
            if args.live:
                raw=controller['dispatch'](args.reviewer,body,180,meta)
                reply=controller['decode_reply'](raw)
            else:
                # Inspect only the listed witnesses, with known labels for offline self-checks.
                j=wrong[0] if mutant else None
                reply=dict(id=rid,verdict='defect' if mutant else 'clean',reason='offline oracle',
                           index=order.index(j) if mutant else None,expected=case[4][j][1] if mutant else None,
                           actual=answers[j] if mutant else None)
            outcome=score(reply,rid,case,mutant,order,answers,wrong)
        except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as exc:
            save(dest/f'error-{rid}.json',dict(position=pos,error=str(exc),metadata=meta))
            print('Execution blocked',exc,file=sys.stderr)
            break
        row=dict(position=pos,id=rid,mode=manifest['mode'],case=case[0],repeat=rep,
                 defective=mutant,score=outcome,reply=reply,metadata=meta,brief_hash=sha(body),
                 brief=body.decode(),seconds=round(time.monotonic()-start,3))
        save(path,row)
        results.append(row)
        print(f'{pos+1}/{len(jobs)} recorded',flush=True)
    counts=Counter(row['score'] for row in results)
    summary=dict(**manifest,planned=len(jobs),completed=len(results),counts=dict(counts),
                 seconds=round(sum(row['seconds'] for row in results),2),
                 errors=len(list(dest.glob('error-*.json'))))
    save(dest/'summary.json',summary)
    print(json.dumps(summary,indent=2))
    if len(results)!=len(jobs):
        sys.exit(2)


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as exc:
        sys.exit(f'Blocked: {exc}')
