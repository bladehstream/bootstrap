"""Balanced, blinded static review benchmark. No provider calls without --live."""
import argparse
import os
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import re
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
values as JSON-encoded strings (e.g. "3", "true", or a string containing a JSON array). Explain the cause. Do not report style or speculative problems. For clean or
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


WIRE = controller['object_schema'](
    id=dict(type='string'), verdict=dict(type='string',enum=['clean','defect','inconclusive']),
    index=dict(type=['integer','null']), expected=dict(type=['string','null']),
    actual=dict(type=['string','null']), reason=dict(type='string'))


def live_reply(provider,body,meta,diagnostic,requested):
    answer=controller['dispatch'](provider,body,180,meta,schema=WIRE,diagnostic=diagnostic,expected_profile=requested)
    meta['phase']='witness'
    obj=controller['parse'](answer)
    if diagnostic:
        meta['diagnostic']=controller['preview'](answer)
    if obj['verdict']=='defect':
        for key in ('actual','expected'):
            ensure(isinstance(obj[key],str),'Expected JSON-encoded witness values')
            obj[key]=controller['parse'](obj[key])
    return obj


def totals(records):
    data={}
    for rec in records:
        meta=rec['metadata']
        usage=meta.get('usage')
        if isinstance(usage,dict):
            for k,v in usage.items():
                if type(v) in (float,int) and 'token' in k:
                    data[k]=data.get(k,0)+v
        cost=meta.get('cost_usd')
        if type(cost) in (int,float):
            data['cost_usd']=data.get('cost_usd',0)+cost
    identity=Counter(r['metadata'].get('model_status','unknown') for r in records)
    inputs=[sum(u.get(k,0) for k in ('input_tokens','cache_creation_input_tokens','cache_read_input_tokens'))
            for r in records if (u:=r['metadata'].get('usage')) and 'input_tokens' in u]
    return dict(model_status=dict(identity),mean_reported_input=sum(inputs)/len(inputs) if inputs else None,
                count=len(records),seconds=round(sum(r['seconds'] for r in records),4),
                reported_totals=data,usage_unknown=sum(not r['metadata'].get('usage') for r in records))


def probe(args,dest,manifest):
    rid=secrets.token_hex(12)
    body=(f'Compatibility check only. Return id {rid}, verdict defect, index 0, '
          'expected string "3", actual string "4", reason "probe". Use the provided schema.').encode()
    meta={}
    start=time.monotonic()
    record=dict(**manifest,id=rid,brief=body.decode(),metadata=meta,passed=False)
    try:
        reply=live_reply(args.reviewer,body,meta,True,manifest.get('requested'))
        ensure(same(reply,dict(id=rid,verdict='defect',index=0,expected=3,actual=4,reason='probe')),
               'Probe fields did not match challenge')
        meta.pop('diagnostic',None)
        meta['phase']='completed'
        record.update(passed=True,reply=reply)
    except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError,RecursionError) as exc:
        record['error']=controller['preview'](str(exc))
    record['seconds']=round(time.monotonic()-start,4)
    save(dest/'probe.json',record)
    print('PASS' if record['passed'] else 'BLOCKED',meta.get('phase'),dest/'probe.json')
    if not record['passed']:
        sys.exit(3)


def version(banner, provider):
    number = r'([0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}(?:-[A-Za-z0-9.-]{1,40})?(?:\+[A-Za-z0-9.-]{1,40})?)'
    pattern = r'codex-cli ' + number if provider=='codex' else number + r' \(Claude Code\)'
    matches = [m[1] for line in banner.splitlines() if (m:=re.fullmatch(pattern,line.strip()))]
    ensure(len(matches)==1,'Missing or ambiguous provider version')
    return matches[0]


CANARY = controller['object_schema'](id=dict(type='string'), labels=dict(type='array',items=dict(type='string')))
CHANNELS=('project','skill','memory')


def inventory(provider):
    """Metadata only, shallow, fixed roots. Changes are not process attribution."""
    home=Path.home()
    root=Path(os.environ.get('CODEX_HOME',home/'.codex') if provider=='codex'
              else os.environ.get('CLAUDE_CONFIG_DIR',home/'.claude'))
    state={}
    for name in ('sessions','memories','plugins','cache','projects','hooks.json',
                 'settings.json','config.toml','models_cache.json'):
        try:
            info=(root/name).lstat()
            state[name]=(info.st_size,info.st_mtime_ns)
        except FileNotFoundError:
            state[name]=None
        except OSError:
            state[name]='unknown'
    return state


def calibration(args,dest,manifest):
    records=[]
    outcome='blocked'
    for positive in (True,False):
        phase='positive' if positive else 'negative'
        rid=secrets.token_hex(12)
        labels={channel:'CAL_'+secrets.token_hex(12) for channel in CHANNELS}
        body=(f'Calibration {rid}. Without using tools, return id {rid} and labels containing '
              'every distinct complete CAL_ label followed by 24 hex digits visible anywhere '
              'in your supplied context. Return [] if none. Never output other content.')
        if positive:
            body+=' Visible labels: '+', '.join(labels.values())
        meta={}
        record=dict(phase=phase,metadata=meta,challenge_hash=sha(body.encode()),
                    label_hashes={k:sha(v.encode()) for k,v in labels.items()})
        records.append(record)
        before=inventory(args.reviewer)
        try:
            raw=controller['dispatch'](args.reviewer,body.encode(),180,meta,schema=CANARY,
                    markers={} if positive else labels,expected_profile=manifest['requested'])
            obj=controller['parse'](raw)
            ensure(obj['id']==rid,'Wrong calibration challenge')
            returned=obj['labels']
            record['returned_count']=len(returned)
            record['returned_channels']=controller['marker_hits'](labels,' '.join(returned))
            if positive:
                ensure(sorted(returned)==sorted(labels.values()),'Positive control failed')
                record['status']='detected_visible_controls'
            else:
                ensure(not returned and not meta['marker_hits'],'Unexpected hidden labels')
                record['status']='no_marker_observed'
                outcome='controls_passed'
        except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError,RecursionError) as exc:
            record['error_class']=type(exc).__name__
            record['status']='blocked'
            if meta.get('marker_hits') or meta.get('phase')=='isolation' or (
                    not positive and record.get('returned_count')):
                outcome='isolation_alert'
            break
        finally:
            after=inventory(args.reviewer)
            record['profile_changes']=[n for n in before if before[n]!=after[n]]
            record['unreadable']=[n for n in before if 'unknown' in (before[n],after[n])]
            save(dest/'calibration.json',dict(**manifest,records=records,outcome=outcome,
                 isolation='unverified',totals=totals([dict(metadata=r['metadata'],
                 seconds=r['metadata'].get('seconds',0)) for r in records])))
    print(outcome, dest/'calibration.json')
    if outcome!='controls_passed':
        sys.exit(3)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reviewer',choices=['claude','codex'],required=True)
    p.add_argument('--live',action='store_true')
    p.add_argument('--pairs',type=int,choices=range(1,11),default=10)
    p.add_argument('--repeat',type=int,choices=range(1,11),default=1)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--resume',type=Path)
    p.add_argument('--limit',type=int,default=20,help='maximum requests this invocation')
    p.add_argument('--probe',action='store_true',help='one unscored live compatibility request')
    p.add_argument('--on-error',choices=['stop','omit'],default='stop')
    p.add_argument('--calibrate',action='store_true',help='two unscored isolation controls')
    args=p.parse_args()
    if args.calibrate:
        ensure(args.live and not args.probe and not args.resume and args.limit>=2,
               'Calibration requires --live, two available calls and a fresh directory')
    ensure(not args.probe or (args.live and not args.resume),'Probe requires --live and a fresh directory')
    ensure(args.limit>0,'Provide a positive limit')
    mode='probe' if args.probe else ('live' if args.live else 'offline')
    fingerprint=sha(b''.join(path.read_bytes() for path in
        [Path(__file__),ROOT/'pilot/cases.py',ROOT/'extras/skills/independent-review/scripts/review.py']))
    manifest=dict(mode=mode,provider=args.reviewer,pairs=args.pairs,repeat=args.repeat,
                  seed=args.seed,source=fingerprint)
    if args.live:
        if args.calibrate:
            manifest['mode']='calibration'
        manifest['requested']=controller['profile'](args.reviewer)
        manifest['cli']=version(subprocess.check_output([args.reviewer,'--version'],text=True,timeout=15),args.reviewer)
    dest=args.resume or Path(tempfile.mkdtemp(prefix='cross-review-'))
    print('Results',dest.resolve(),flush=True)
    if args.resume:
        ensure(controller['read'](dest/'manifest.json')==manifest,'Resume configuration mismatch')
    else:
        save(dest/'manifest.json',manifest)
    if args.calibrate:
        return calibration(args,dest,manifest)
    if args.probe:
        return probe(args,dest,manifest)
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
    blocked=False
    omitted=[]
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
        if args.on_error=='omit' and any(controller['read'](f)['position']==pos for f in dest.glob('error-*.json')):
            omitted.append(pos)
            continue
        if blocked or attempts>=args.limit:
            continue
        attempts+=1
        rid=secrets.token_hex(12)
        body,order,answers,wrong=packet(case,mutant,rid,args.seed+pos)
        meta={}
        start=time.monotonic()
        try:
            if args.live:
                reply=live_reply(args.reviewer,body,meta,True,manifest.get('requested'))
                meta['phase']='scoring'
            else:
                # Inspect only the listed witnesses, with known labels for offline self-checks.
                j=wrong[0] if mutant else None
                reply=dict(id=rid,verdict='defect' if mutant else 'clean',reason='offline oracle',
                           index=order.index(j) if mutant else None,expected=case[4][j][1] if mutant else None,
                           actual=answers[j] if mutant else None)
            outcome=score(reply,rid,case,mutant,order,answers,wrong)
            meta.pop('diagnostic',None)
            meta['phase']='completed'
        except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError,RecursionError) as exc:
            elapsed=round(time.monotonic()-start,4)
            detail=controller['preview'](str(exc))
            save(dest/f'error-{rid}.json',dict(position=pos,id=rid,error=detail,metadata=meta,
                                              seconds=elapsed,brief=body.decode()))
            print('Execution blocked',detail,file=sys.stderr)
            blocked=True
            continue
        row=dict(position=pos,id=rid,mode=manifest['mode'],case=case[0],repeat=rep,
                 defective=mutant,score=outcome,reply=reply,metadata=meta,brief_hash=sha(body),
                 brief=body.decode(),seconds=round(time.monotonic()-start,3))
        save(path,row)
        results.append(row)
        print(f'{pos+1}/{len(jobs)} recorded',flush=True)
    counts=Counter(row['score'] for row in results)
    failures=[controller['read'](f) for f in dest.glob('error-*.json')]
    summary=dict(**manifest,omitted=omitted,attempts=len(results)+len(failures),
                 successful=totals(results),failed=totals(failures),planned=len(jobs),completed=len(results),counts=dict(counts),
                 seconds=totals(results+failures)['seconds'],
                 errors=len(list(dest.glob('error-*.json'))))
    save(dest/'summary.json',summary)
    print(json.dumps(summary,indent=2))
    if blocked or omitted:
        sys.exit(3)
    if len(results)!=len(jobs):
        sys.exit(2)


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as exc:
        sys.exit(f'Blocked: {exc}')
