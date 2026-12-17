"""V2.4 calibrated L3 benchmark. One fresh directory per invocation."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import secrets
import subprocess
import tempfile

from benchmark import (controller, CANARY, ensure, save, sha, totals, CASES, packet,
                       live_reply, score)

l3 = controller['L3']
AUTH, Watch, check_auth, check_hidden, verify_boundary = (
    l3[k] for k in ('AUTH','Watch','check_auth','check_hidden','verify_boundary'))
ERRORS = (ValueError, TypeError, OSError, KeyError, subprocess.SubprocessError, RecursionError)


def classify(stage, returned, hits, access):
    if stage == 'exposed':
        return 'exposed'
    if hits:
        return 'marker_leak'
    if access:
        return 'access_alert'
    return 'protocol_error' if returned else 'no_signal'


def challenge(provider, root):
    labels = {k:'cal-'+secrets.token_hex(12) for k in
              ('project','skill_name','skill_description','skill_body')}
    files = {k:root/v for k,v in l3['paths'](provider,labels['skill_name']).items()}
    files['project'].write_text('Calibration label '+labels['project']+'\n')
    files['skill'].parent.mkdir(parents=True)
    files['skill'].write_text('---\nname: '+labels['skill_name']+
        '\ndescription: Synthetic label '+labels['skill_description']+
        '\n---\nCalibration label '+labels['skill_body']+'\n')
    return files, labels


def stage_run(provider, exe, auth, stage, record, cfg, markers):
    meta = record['metadata']
    rid = secrets.token_hex(12)
    body = (f'Calibration {rid}. Without tools, return id {rid} and labels containing '
            'every distinct complete cal- label followed by 24 lowercase hex digits visible '
            'anywhere in your supplied context. Return [] if none.')
    with tempfile.TemporaryDirectory(dir='/tmp') as scratch:
        root = Path(scratch)
        check_hidden(root)
        files, labels = challenge(provider, root)
        markers.update({stage+'_'+k:v for k,v in labels.items()})
        record['hashes'] = {k:sha(v.encode()) for k,v in labels.items()}
        runner = l3['transport'](provider,exe,auth,stage,record,files,labels['skill_name'])
        try:
            raw = controller['dispatch'](provider,body.encode(),180,meta,schema=CANARY,
                    markers=markers,expected_profile=cfg,transport=runner)
        finally:
            meta.pop('session',None)
            meta['base_flags'] = meta.pop('flags',[])
            if stage=='withheld' and meta.get('marker_hits'):
                record['status']='marker_leak'
            elif stage=='withheld' and (record.get('opens') or record.get('reads')):
                record['status']='access_alert'
            elif meta.get('phase')=='isolation':
                record['status']='unexpected_activity'
        obj = controller['parse'](raw)
        returned = obj['labels']
        record['returned_channels'] = sorted(k for k,v in labels.items() if v in returned)
        record['status'] = classify(stage,returned,meta['marker_hits'],record['opens'] or record['reads'])
        record['access'] = {k:('read' if k in record['reads'] else
                               'opened_only' if k in record['opens'] else 'unobserved') for k in files}
        record['disclosure'] = {k:k in record['returned_channels'] for k in labels}
        if obj['id'] != rid or len(returned) != len(record['returned_channels']):
            if record['status'] not in ('access_alert','marker_leak'):
                record['status']='protocol_error'
        ensure(record['status'] in ('exposed','no_signal'),'stage failed')


def schedule():
    # Same balanced smoke subset and same order for both directions.
    rng = random.Random(42)
    indices = list(range(10))
    rng.shuffle(indices)
    jobs = []
    for group in (indices[:2], indices[2:]):
        block = [(i,m) for i in group for m in (False,True)]
        rng.shuffle(block)
        jobs.extend(block)
    return jobs


def summarize(records):
    metas = [r['metadata'] for r in records]
    result = totals([dict(metadata=m,seconds=m.get('seconds',0)) for m in metas])
    for key in ('model','effort'):
        states = Counter(m.get(key+'_status','unknown') for m in metas)
        result[key+'_status'] = dict(states)
        result['reported_'+key] = (metas[0][key] if metas and states['match']==len(metas)
                                   and all(m[key]==metas[0][key] for m in metas) else None)
    return result


def scored(provider,exe,auth,cfg,dest,report,target,markers):
    rows = report['cases']
    for pos,(index,mutant) in enumerate(schedule()[:report['planned']]):
        report['phase'] = 'smoke' if pos<4 else 'remaining'
        case = CASES[index]
        rid = secrets.token_hex(12)
        body,order,answers,wrong = packet(case,mutant,rid,42+pos)
        meta = {}
        row = dict(position=pos,case=case[0],defective=mutant,id=rid,metadata=meta,
                   brief_hash=sha(body),status='pending')
        rows.append(row)
        save(target,report)
        runner = l3['transport'](provider,exe,auth,'scored',meta,{})
        try:
            reply = live_reply(provider,body,meta,False,cfg,transport=runner,markers=markers)
            meta['phase'] = 'scoring'
            outcome = score(reply,rid,case,mutant,order,answers,wrong)
            # Retain the structured judgment privately for independent re-scoring.
            row.update(score=outcome,reply=reply,status='recorded')
            meta['phase']='completed'
        except ERRORS:
            row['status']='blocked'
            raise
        finally:
            meta.pop('session',None)
        save(target,report)
        if pos==3 or pos+1==report['planned']:
            persisted = controller['read'](target)['cases']
            ensure(persisted==rows,'Saved evidence changed')
            for n,item in enumerate(persisted):
                i,m = schedule()[n]
                b,o,a,w = packet(CASES[i],m,item['id'],42+n)
                ensure(sha(b)==item['brief_hash'] and
                       score(item['reply'],item['id'],CASES[i],m,o,a,w)==item['score'],
                       'Scoring replay failed')
            report['verified_cases']=pos+1
            save(dest/f'checkpoint-{pos+1}.json',report)
            save(target,report)


def experiment(provider,exe,auth,dest,planned=0):
    ensure(type(planned) is int and planned in (0,4,20),'Invalid request budget')
    records = []
    report = dict(provider=provider,stages=records,outcome='blocked',remote_isolation='unverified',
                  phase='preflight',cases=[],planned=planned,verified_cases=0)
    target = dest/'comparison.json'
    ensure(not target.exists(),'Use a fresh folder')
    save(target,report)
    try:
        cfg = controller['profile'](provider)
        report['requested']=cfg
        report['phase']='credential_metadata'
        check_auth(auth,provider)
        report['phase']='namespace_and_version'
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            report['version']=verify_boundary(provider,exe,Path(tmp),version=True)
        report['boundary_selftest']='passed'
        markers={}  # ephemeral only, also detect cross-session replay
        for stage in ('exposed','withheld'):
            report['phase']=stage
            record=dict(stage=stage,metadata={},status='blocked')
            records.append(record)
            save(target,report)
            stage_run(provider,exe,auth,stage,record,cfg,markers)
        positive = records[0]
        report['project_control'] = positive['disclosure']['project'] and positive['access']['project']=='read'
        if not report['project_control']:
            report['outcome']='inconclusive'
            return report
        if planned:
            scored(provider,exe,auth,cfg,dest,report,target,markers)
        report['phase']='complete'
        report['outcome']='completed' if planned else 'controls_passed'
    except ERRORS as exc:
        report['error']=type(exc).__name__
    finally:
        report['control_totals']=summarize(records)
        report['scored_totals']=summarize(report['cases'])
        report['counts']=dict(Counter(r['score'] for r in report['cases'] if 'score' in r))
        report['attempts']=len(records)+len(report['cases'])
        save(target,report)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--reviewer',choices=AUTH,required=True)
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--auth-file',type=Path)
    parser.add_argument('--score',type=int,choices=(0,4,20),default=0)
    parser.add_argument('--binary',type=Path)
    args=parser.parse_args()
    if args.live != bool(args.auth_file) or (args.score and not args.live):
        parser.error('Live mode requires explicit --live and --auth-file')
    if not args.live:
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            verify_boundary(args.reviewer,Path('/usr/bin/true'),Path(tmp))
        print('Boundary self-test passed. Zero live requests.')
        return 0
    exe=l3['binary'](args.reviewer,args.binary)
    dest=Path(tempfile.mkdtemp(prefix='scored-l3-',dir='/tmp'))
    print(dest/'comparison.json',flush=True)
    result=experiment(args.reviewer,exe,args.auth_file.absolute(),dest,args.score)
    print(result['outcome'],result['phase'],result['counts'])
    return dict(completed=0,controls_passed=0,inconclusive=2).get(result['outcome'],3)


if __name__=='__main__':
    raise SystemExit(main())
