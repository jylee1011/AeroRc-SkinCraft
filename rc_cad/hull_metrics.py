"""Replay checks from raw cuts and actual downstream references. No CAD imports."""
import json
import math
from bisect import bisect_left
from .plan import need


def height(row,y):
    """Input ordered from seam to chine. Reject ambiguous or missing samples."""
    need(all(a[0]<b[0] for a,b in zip(row,row[1:])), 'Y reversal')
    need(row[0][0]-1e-6<=y<=row[-1][0]+1e-6,'outside cut')
    i=bisect_left([p[0] for p in row],y)
    if i==0 or i==len(row):
        return row[0 if i==0 else -1][1]
    (a,h),(b,k)=row[i-1:i+1]
    return h+(k-h)*(y-a)/(b-a)


def stages(y,z,curves):
    """Signed successive errors at constant Y, in process order."""
    values=[z]+[height(c,y) for c in curves]
    return [b-a for a,b in zip(values,values[1:])]


def ordered(cut,side=1):
    row=[[side*y,z] for y,z in cut]
    return row if row[0][0]<row[-1][0] else row[::-1]


def delta(a,b):
    need(len(a)==len(b)>0,'sample count')
    return max(math.dist(p,q) for p,q in zip(a,b))


def audit_edit(j,h,base,v):
    v6=j.get('version') in (6,7)
    need(h['chains']==1 and h['faces']==h['bodies']==2 and not h['faults'],'topology')
    if v6:
        ranges=h['ranges']
        need(len(ranges)==h['seams']>=1 and all(a<b for a,b in ranges) and
             abs(ranges[0][0]-min(j['xs'].values()))<1e-4 and
             abs(ranges[-1][1]-max(j['xs'].values()))<1e-4 and
             all(abs(a[1]-b[0])<1e-4 for a,b in zip(ranges,ranges[1:])) and
             not h['sketch_faults'] and max(h['seam_error'],h['projected_error'])<.001,'seam role')
    else:need(h['seams']==1,'topology')
    need((h['tokens']==[True,True] or v6 and h['tokens']==[False,True]) and len(h['refs'])==3 and all(t for t,z in h['refs'])
         and len(h['witness'])==2,'reference loss')
    if j.get('version')==7:
        from .crown import width_ok,directions
        c=h['crest']
        w=2*j['limits']['width']
        need(width_ok(c['peak'],w,c.get('cut')) and directions(j,c['line'],w),'crest width')
    else:need(h['back']==0 and h['maxY']<=j['limits']['width']+1e-7,'chine reversal or width')
    need(len(h['near'])==2 and all(a['minStep']>0 and a['minY']>=-1e-6 and a['maxSeam']<1e-6
                                   for a in h['near']),'seam crossing')
    i=j['station']
    row=j['profiles'][i]
    a,b=h['actual']
    lo,hi=j['fade']
    expected=[p[:] for p in row]
    for x in expected[:j['middle'][i]]:
        x[2]+=min(1,max(0,(hi-x[1])/(hi-lo)))*v[0]
    expected[-1][1]+=v[1]
    expected[-1][2]+=v[2]
    r=ordered(h['cuts']['R'])
    l=ordered(h['cuts']['L'],-1)
    errors=dict(params=math.dist(v,h['params']),target=delta([a,b],[expected[0],expected[-1]]),
                rail=delta(h['ctrl'],[a,b]),section=delta(h['section'],expected),
                refs=math.dist([z for t,z in h['refs']],[a[2],b[1],b[2]]),
                wall=max(abs(z-b[2]) for z in h['witness']),symmetry=delta(r,l),
                restore=0 if any(v) else delta(r,ordered(base['cuts']['R'])))
    need(all(e<j['limits']['tol'] for e in errors.values()),str(errors))
    return errors


def evaluate_hull(j,raw):
    h=raw['joined']
    need(h['faces']==[2] and h['lumps']==[1] and (len(h['shared'])==1 or j.get('version') in (6,7) and len(h['shared'])>1) and not h['faults'],'stitch')
    sections={}
    for n,target in j['targets'].items():
        r=ordered(h['cuts']['R'][n])
        l=ordered(h['cuts']['L'][n],-1)
        need(len(r)==769 and abs(r[0][0])<1e-6 and delta(r,l)<j['limits']['tol'],'cut symmetry')
        sections[n]=dict(errors=[height(r,y)-z for y,z in target[:-1]],
                         cy=r[-1][0]-target[-1][0],cz=r[-1][1]-target[-1][1])
    def group(ids):
        errors=[v for n in ids for v in sections[n]['errors']]
        return dict(count=len(errors),rms=math.sqrt(sum(e*e for e in errors)/len(errors)),
                    peak=max(map(abs,errors)),**{k:max(abs(sections[n][k]) for n in ids) for k in ('cy','cz')})
    inputs=group(j['ids'])
    common=group(j['common'])
    other=group([n for n in sections if n not in j['ids']])
    for k,v in dict(input=inputs['peak'],common=common['rms'],**other).items():
        if k!='count':
            need(v<=j['limits'][k],k+' limit')
    edits=raw['edits']
    need(set(edits)==set(j['commands']),'edit states')
    checks={k:audit_edit(j,edits[k],edits['base'],v) for k,v in j['commands'].items()}
    return dict(inputs=inputs,common=common,other=other,sections=sections,checks=checks)


def check_hull(out,j,result):
    raw=json.loads((out/'raw.json').read_text())
    if j.get('version') in (6,7):
        if j['version']==7:
            from .crown import sketch_ok,replay
            need(sketch_ok(j,raw['screen'][0]),'crest preflight')
            replay(j,raw['validation'],out)
        else:
            from .screen import selected
            j=selected(j,raw['screen'])
        need(raw['selected']==j,'screen replay mismatch')
    need(evaluate_hull(j,raw)==result['metrics'],'audit mismatch')
    for file in ('model.f3d','combined.f3d'):
        need((out/file).stat().st_size>0,file)
