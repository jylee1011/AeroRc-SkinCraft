"""Offline planning for ordered parallel sections. All public distances are mm."""
from math import isfinite
import re


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(x):
    return type(x) in (float, int) and isfinite(x)


def plan(spec):
    """Resolve the connected component of constant-gap intervals around the driver."""
    required = {'axis','driver','parameter','sections','gaps','fixed','targets_mm','mirror'}
    require(isinstance(spec,dict) and required <= set(spec) <= required | {'roles','wing'}, 'intent fields')
    axis = spec['axis']
    require(axis in ('x','y','z') and type(spec['mirror']) is bool, 'axis or mirror')
    rows = spec['sections']
    require(isinstance(rows,list) and len(rows)>=2, 'ordered sections required')
    for s in rows:
        require(isinstance(s,dict) and {'sketch','mm'} <= set(s) <= {'sketch','mm','dimension'}
                and isinstance(s['sketch'],str) and s['sketch'].strip() and number(s['mm']), 'section')
    ids = [s['sketch'] for s in rows]
    require(len(set(ids))==len(ids) and spec['driver'] in ids, 'ambiguous sketch or driver')
    fixed = spec['fixed']
    require(isinstance(fixed,list) and set(fixed)<=set(ids), 'fixed sections')
    gaps = spec['gaps']
    require(isinstance(gaps,list) and len(gaps)==len(rows)-1
            and all(g in ('preserve','independent') for g in gaps), 'declare every gap')
    require(isinstance(spec['parameter'],str) and re.fullmatch('[A-Za-z][A-Za-z0-9_]*',spec['parameter']), 'parameter')
    a=b=i=ids.index(spec['driver'])
    while a and gaps[a-1]=='preserve':
        a-=1
    while b<len(gaps) and gaps[b]=='preserve':
        b+=1
    moving=ids[a:b+1]
    require(not set(moving).intersection(fixed),'fixed section inside linked group')
    require(all(s.get('dimension') for s in rows[a:b+1]),'missing moving dimension')
    dims=[s['dimension'] for s in rows if 'dimension' in s]
    require(all(isinstance(d,str) and d.strip() for d in dims)
            and len(set(dims+[spec['parameter']]))==len(dims)+1,'dimension collision')
    base={s['sketch']:s['mm'] for s in rows}
    direction=1 if rows[1]['mm']>rows[0]['mm'] else -1
    targets=spec['targets_mm']
    require(isinstance(targets,list) and targets and all(number(t) for t in targets),'finite targets')
    steps=[]
    for t in [base[ids[i]],*targets]:
        positions={k:(t+(v-base[ids[i]]) if k in moving else v) for k,v in base.items()}
        values=list(positions.values())
        require(all(number(v) for v in values) and all((v-u)*direction>1e-6
                for u,v in zip(values,values[1:])), 'section order or coincidence')
        if spec['mirror']:
            require(all(v*rows[-1]['mm']>=0 for v in values) and rows[-1]['mm']!=0,
                    'crosses mirror plane')
        steps.append(positions)
    roles=spec.get('roles',{})
    require(isinstance(roles,dict),'role map')
    for key,r in roles.items():
        require(key and isinstance(r,dict) and {'box','offset','projection'} <= set(r)
                <= {'box','offset','projection','station'},'role keys')
        require(all(isinstance(r[n],str) and r[n] for n in ('projection','offset')), 'feature name')
        box=r['box']
        require(isinstance(box,list) and len(box)==2 and all(len(p)==3 and all(number(v) for v in p)
                for p in box) and all(x<=y for x,y in zip(*box)), 'reference bounds')
        if 'station' in r:
            k=r['station']
            require(k in ids and all(abs(p['xyz'.index(axis)]-base[k])<.0001 for p in box),
                    'reference outside station')
    for field in ('offset','projection'):
        require(len({r[field] for r in roles.values()})==len(roles),'duplicate reference')
    job=dict(moving=moving,stationary=[k for k in ids if k not in moving],
                offsets_mm={k:base[k]-base[ids[i]] for k in moving},steps=steps)
    if 'wing' in spec:
        from .wing import contract
        job['wing']=contract(spec,steps)
    return job


def anchors(spec,positions):
    boxes={}
    for key,role in spec.get('roles',{}).items():
        boxes[key]=[list(p) for p in role['box']]
        if 'station' in role:
            for p in boxes[key]:
                p['xyz'.index(spec['axis'])]=positions[role['station']]
    return boxes

def issues(spec,job,index,state,base=None):
    """Reject stale section geometry even when the body and end references survive."""
    errors=[]
    expected=job['steps'][index]
    axis='xyz'.index(spec['axis'])
    if 'wing' in job:
        from .wing import assess
        report=assess(state['panels'],expected,job['wing'],index)
        require(report==state.get('wing'),'wing verdict mismatch')
        errors.extend(report['errors'])
        if 'left' in job['wing'] and state['panels']['distinct']:
            from .wing import reference_errors
            errors.extend(reference_errors(state['left_match'], job['wing']['role']))
    match=state['match']
    if state['warnings']:
        errors.append('fusion-warning')
    if match['status']!='unique':
        return errors+['body:'+match['status']]
    if not state['visible'] or not number(state['volume']) or state['volume']<=0:
        errors.append('solid')
    for k in spec.get('roles',{}):
        row=match['roles'][k]
        if row.get('face')!='ok' or not row.get('lineage'):
            errors.append('face:'+k)
        if row.get('edge')!='ok' or not row.get('link') or not row.get('reference'):
            errors.append('edge:'+k)
    if base is not None:
        x=state.get('driver_mm')
        if not number(x) or abs(x-expected[spec['driver']])>1e-5:
            errors.append('driver')
        if expected==job['steps'][0] and abs(state['volume']-base['volume'])>1e-5:
            errors.append('restore-volume')
    for row in spec['sections']:
        k=row['sketch']
        if 'dimension' in row:
            value=state['dimensions'][k]
            if not number(value) or abs(value-expected[k])>1e-5:
                errors.append('dimension:'+k)
        if base and k in job['moving'] and spec['parameter'] not in state['expressions'][k]:
            errors.append('binding:'+k)
        curves=state['samples'][k]
        ref=base['samples'][k] if base else curves
        require(curves and len(curves)==len(ref),'section curve count '+k)
        for curve,original in zip(curves,ref):
            require(len(curve)==len(original)==21,'incomplete section samples')
            for point,prior in zip(curve,original):
                xyz=point['mm']
                require(len(xyz)==3 and all(number(x) for x in xyz),'bad sample')
                if abs(xyz[axis]-expected[k])>1e-5:
                    errors.append('plane:'+k)
                if any(abs(xyz[j]-prior['mm'][j])>1e-5 for j in range(3) if j!=axis):
                    errors.append('profile:'+k)
                if point['hits']!=[True]*(2 if spec['mirror'] else 1):
                    errors.append('skin:'+k)
    return sorted(set(errors))


def verify(out,spec,result):
    job=plan(spec)
    require(result['stage']=='section-edit' and result['status']=='verified',
            result.get('error') or 'unverified edit, inspect results.json')
    expected=[('source',0),('bound',0)]
    for i in range(1,len(job['steps'])):
        expected.extend([('edited',i),('reopened',i)])
        stem='layout' if i==len(job['steps'])-1 else 'step_'+str(i)
        require((out/(stem+'.f3d')).stat().st_size>0,'missing archive')
    records=result['checks']
    require([(r['label'],r['index']) for r in records]==expected,'incomplete run')
    for j,r in enumerate(records):
        base=records[0]['state'] if j else None
        require(not r['errors'] and not issues(spec,job,r['index'],r['state'],base),'failed geometry check')
