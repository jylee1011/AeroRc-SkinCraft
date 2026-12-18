"""Version 4. Ordered open right-side sections, all input distances in mm."""
import json
import math
from bisect import bisect_right
from .plan import need, numbers
from .selection import segdist


def resample(points, segments):
    lengths = [0.]
    for a, b in zip(points, points[1:]):
        lengths.append(lengths[-1] + math.dist(a, b))
        need(lengths[-1] > lengths[-2], "duplicate section point")
    result = [points[0]]
    for i in range(1, segments):
        s = lengths[-1]*i/segments
        k = bisect_right(lengths, s)
        u = (s-lengths[k-1])/(lengths[k]-lengths[k-1])
        result.append([a+(b-a)*u for a,b in zip(points[k-1],points[k])])
    return result + [points[-1]]


def landmarks(row, y, intervals):
    """First rising Y crossing, preceding knee, then maximum width."""
    i = next((i for i,p in enumerate(row) if p[0]>=y), None)
    need(i is not None and i>=2, "missing rising crossing or knee")
    a,b = row[i-1:i+1]
    mid = [y,a[1]+(b[1]-a[1])*(y-a[0])/(b[0]-a[0])]
    first = row[:i]+[mid]
    last = [mid]+row[i+int(b[0]==y):]
    k = max(range(len(first)), key=lambda n:segdist(first[n],first[0],mid))
    m = max(range(len(last)), key=lambda n:last[n][0])
    need(0<k<len(first)-1 and 0<m<len(last)-1, "ambiguous knee or crest")
    paths = first[:k+1],first[k:],last[:m+1],last[m:]
    return [row[0]]+[p for path,n in zip(paths,intervals) for p in resample(path,n)[1:]]


def ordered(seq):
    return all(b>a for a,b in zip(seq,seq[1:]))


def prepare_complex(plan):
    required = set('version unit mode sections rail_ids checks'.split())
    need(required<=set(plan)<=required|{'cross_y','intervals','band','edit','exercise'},'v4 keys')
    need(plan['unit']=='mm' and plan['mode'] in ('split','linked'),'v4 mode or unit')
    auto = 'cross_y' in plan
    need(auto==('intervals' in plan),'feature selection pair')
    if auto:
        ns=plan['intervals']
        need(numbers([plan['cross_y']],1) and numbers(ns,4) and
             all(type(n)==int and n>0 for n in ns),'feature budget')
    rows=[]
    for s in plan['sections']:
        need(set(s)=={'x','yz'} and numbers([s['x']],1),'station')
        yz=s['yz']
        need(len(yz)>=3 and all(numbers(p,2) and p[0]>=0 for p in yz),'right section')
        need(all(math.dist(p,q)>1e-8 for p,q in zip(yz,yz[1:])),'repeated points')
        if auto:yz=landmarks(yz,plan['cross_y'],ns)
        rows.append([[s['x'],*p] for p in yz])
    xs=[r[0][0] for r in rows]
    need(len(rows)>=2 and ordered(xs) and len({len(r) for r in rows})==1,'station order or count')
    ids=plan['rail_ids']
    need(len(ids)>=2 and all(type(n)==int for n in ids) and ids[0]==0 and
         ids[-1]==len(rows[0])-1 and ordered(ids),'rail indices')
    if plan['mode']=='split':
        need(all(b-a>=2 for a,b in zip(ids,ids[1:])),'strip needs three points')
    c=plan['checks']
    need(set(c)=={'xs','levels','edge_mm','angle_deg','drift_mm'},'checks')
    for key in ('xs','levels'):
        arr=c[key]
        need(arr and numbers(arr,len(arr)) and ordered(arr),'check stations')
    need(xs[0]<c['xs'][0]<=c['xs'][-1]<xs[-1],'check X range')
    for key in ('edge_mm','angle_deg','drift_mm'):
        need(numbers([c[key]],1) and c[key]>0,'limits')
    b=plan.get('band')
    e=plan.get('edit')
    exercise=plan.get('exercise',False)
    need(type(exercise)==bool and (not exercise or e is not None),'exercise requires edits')
    need(b is not None or e is None,'edit requires band')
    top=rows[0][-1][2]
    if b is not None:
        need(set(b)=={'x','panel','z','middle'} and numbers(list(b.values()),4),'band')
        need(all(abs(row[-1][2]-top)<1e-7 and max(p[2] for p in row)<=top for row in rows),'level upper rail')
        need(max(max(p[2] for p in row[:ids[-2]+1]) for row in rows)<b['z']<b['middle']<top,'trim order')
        if e is not None:
            need(set(e)=={'x','panel','z','point','dy'} and numbers(list(e.values()),5),'edit')
            need(type(e['point'])==int and 0<=e['point']<len(rows) and e['dy']!=0 and
                 max(max(p[2] for p in row[:ids[-2]+1]) for row in rows)<e['z']<b['middle'],'edit limits')
        for g in (b,e) if e else (b,):
            need(xs[0]<g['x']<g['panel']<xs[-1],'panel order')
    return dict(version=4,mode=plan['mode'],ids=ids,rows=rows,span=[xs[0],xs[-1]],top=top,
                band=b,edit=e,checks=c,exercise=exercise)


def stages(j):
    yield 'skin',None
    if not j['band']:return
    yield 'trim','skin'
    yield 'joined','trim'
    if j['edit']:
        yield 'height','joined'
        yield 'outer','height'
        yield 'moved','joined'
        yield 'back','moved'
    if j['exercise']:
        for key in ('local','chain','retarget'):
            yield key,'joined'
            yield key+'_edit',key


def bounds(j,key):
    b=j['band']
    edit=key in ('height','outer')
    g=j['edit'] if key=='moved' or key.endswith('_edit') else b
    return [j['span'][0],g['x'],g['panel'],j['span'][1]],j['edit']['z'] if edit else b['z'],j['top']


def classify(counts,matches):
    """Missing or ambiguous primary references never trigger automatic edits."""
    if any(counts.get(n)!=1 for n in ('band','panel','split')) or not matches.get('split'):
        return 'reject'
    pair=counts.get('restore'),counts.get('rear')
    if pair==(0,0):return 'chain'
    if not matches.get('restore'):return 'reject'
    if pair==(1,0):return 'local'
    if pair!=(1,1) or 'rear' not in matches:return 'reject'
    return 'healthy' if matches['rear'] else 'retarget'


def band_faces(vertices,lo,hi,z,top,tol=1e-5):
    corners=[(x,h) for x in (lo,hi) for h in (z,top)]
    return (all(any(math.dist(p,c)<=tol for p in vertices) for c in corners)
            and all(lo-tol<=x<=hi+tol and min(abs(h-z),abs(h-top))<=tol for x,h in vertices))

def evaluate_complex(j,key,a,out):
    c=j['checks']
    n=1 if j['mode']=='linked' else len(j['ids'])-1
    count=3 if key=='trim' else 1
    for r in (a,a['before']):
        need(r['bodies']==count and not r['faults'],'body count or unhealthy features')
    expected=n+(0 if key=='skin' else 2 if key=='trim' else 3)
    need(not a['solid'] and len(a['faces'])==expected,'surface topology')
    need(len(a['normals'])==expected and min(a['normals'])>0,'inverted surface')
    need(len(a['widths'])==len(c['xs']) and all(numbers(row,len(c['levels'])) for row in a['widths']),'ray coverage')
    m=dict(faces=expected,samples=len(c['xs'])*len(c['levels']))
    if key=='skin':return m
    tol=c['edge_mm']
    points=[list(row[-1]) for row in j['rows']]
    if key=='outer':points[j['edit']['point']][1]+=j['edit']['dy']
    need(len(points)==len(a['outer']) and max(map(math.dist,points,a['outer']))<=tol,'outer guide')
    if key=='trim':
        need(a['gap']<=tol,'band gap')
        return dict(m,gap=a['gap'])
    xs,z,top=bounds(j,key)
    status=a['references']
    need(classify(status['counts'],status['matches'])=='healthy','broken references')
    if key in ('local','chain','retarget'):
        damage=a['damage']
        need(classify(damage['counts'],damage['matches'])==key,'damage not detected')
        need(a['damage_faces']==expected-{'local':1,'chain':2,'retarget':0}[key],'unexpected loss')
    for name,spans in [('restore',list(zip(xs,xs[1:]))[:2]),('rear',list(zip(xs,xs[1:]))[1:])]:
        outputs=a['outputs'][name]
        need(len(outputs)==2 and all(f in a['faces'] for f in outputs),'face references')
        for l,h in spans:
            need(sum(band_faces(f,l,h,z,top) for f in outputs)==1,'wrong panel')
    need(len(a['lines'])==len(a['coords'])==2,'split count')
    residual=[abs(v-x) for v,x in zip(a['coords'],xs[1:3])]
    for x,row in zip(xs[1:3],a['lines']):
        need(len(row)==65 and all(numbers(p,3) for p in row),'edge samples')
        residual.extend(abs(p[0]-x) for p in row)
        residual.extend([abs(row[0][2]-z),abs(row[-1][2]-top)])
    need(len(a['seam'])==len(c['xs']) and all(numbers(p,5) and min(p[3:])>0 for p in a['seam']),'seam normals')
    residual.extend(abs(p[1]-z) for p in a['seam'])
    m.update(angle=max(p[2] for p in a['seam']),edge=max(residual))
    need(m['angle']<=c['angle_deg'] and m['edge']<=tol,'seam deviation')
    if key not in ('height','outer'):
        ref=json.loads((out/'trim.json').read_text())['widths']
        m['drift']=max(abs(v-w) for row,b in zip(a['widths'],ref) for v,w in zip(row,b))
        need(m['drift']<=c['drift_mm'],'stitch drift')
    return m


def check_complex(out,j,result):
    metrics={}
    for key,_ in stages(j):
        need((out/(key+'.f3d')).stat().st_size>0,'archive')
        metrics[key]=evaluate_complex(j,key,json.loads((out/(key+'.json')).read_text()),out)
    need(metrics==result['metrics'],'metrics mismatch')
