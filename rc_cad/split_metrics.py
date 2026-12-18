"""Offline two-strip measurements in mm and degrees."""
import math,json
from .metrics import distance,stats
from .plan import need
def turn(a,b,c):
    t=lambda p,q: math.atan2(q[1]-p[1],q[0]-p[0])
    return abs(math.degrees(math.remainder(t(b,c)-t(a,b),2*math.pi)))

def corner(poly,p):
    # Closest point on each chord, then interpolate along 5 mm of arc.
    def projection(a,b):
        d=math.dist(a,b)
        f=max(0,min(1,sum((u-v)*(w-v) for u,v,w in zip(p,a,b))/d**2)) if d else 0
        return [v+f*(w-v) for v,w in zip(a,b)]
    err,i,q=min((math.dist(p,q),i,q) for i,(a,b) in enumerate(zip(poly,poly[1:])) for q in [projection(a,b)])
    def away(seq):
        prev=q
        remain=5
        for pt in seq:
            d=math.dist(pt,prev)
            if d>=remain:return [v+(w-v)*remain/d for v,w in zip(prev,pt)]
            remain-=d
            prev=pt
        raise ValueError('arc too short')
    return err,turn(away(poly[i::-1]),q,away(poly[i+1:]))


def sag(row):
    high=row[0][1]
    drop=0
    for y,z in row:
        high=max(high,z)
        drop=max(drop,min(high,row[-1][1])-z)
    return drop

def evaluate_split(j,d,e=None):
    count=len(j['profiles'])
    need(not d['faults'] and d['bodies']==1 and d['shared']==1 and len(d['types'])==2
         and all('NurbsSurface' in t for t in d['types']) and d['roles']==[[count,2],[count,3]],'split topology')
    need(len(d['tangents'])==count+sum(map(len,j['horizontal'].values())) and max(d['tangents'])<.01,'tangency')
    need(len(d['seams'])==21 and all(len(s)==1 for x,s in d['seams']),'seams')
    gap=max(s[0][0] for x,s in d['seams'])
    need(gap<.01,'seam gap')
    cuts={x:v for x,*v in d['checks']}
    need(sorted(cuts)==j['check_x'],'cuts')
    errors=[abs(cuts[x][{'upper':0,'lower':1,'top':2,'belly':2,'width':2}[view]]-z) for x,view,z in j['checks']]
    edge={}
    groups={k:[] for k in ('held','selected','omitted','replaced')}
    drops={}
    for n,row in j['sections'].items():
        poly=d['sections'][n]
        need(len(poly)==770,'section samples')
        c=j['chine'][n]
        drops[n]=sag(poly[385:])
        if n not in j['ids']:
            p=d['joints'][n][0]
            edge[n]=[math.dist(p,row[c][1:]),abs(corner(poly,p)[1]-turn(*[q[1:] for q in row[c-1:c+2]]))]
        for i,pt in enumerate(row):
            q=pt[1:]
            if e and e['station']==n and (e['target']=='chine' and i==c or e.get('index')==i):
                q['yz'.index(e['axis'])]+=e['delta_mm']
            label='held' if n not in j['ids'] else ('selected' if i in j['ids'][n] else 'omitted')
            if n in j['poles'] and c<i<len(row)-1:label='replaced'
            groups[label].append(distance(q,poly))
    need(max(groups['selected'])<.01,'fit misses skin')
    m=dict(silhouette=stats(errors),edge=edge,sag=drops,gap=gap,tangent=max(d['tangents']),
           **{k:stats(v) for k,v in groups.items()})
    if not e:
        need(len(d['grid'])==101 and [r[0] for r in d['dense']]==j['dense'] and
             [r[:2] for r in d['extra']]==j['extra'],'sampling')
        m['extra']=stats([abs(r[2]) for r in d['extra']])
        for key in ('grid','dense'):
            m[key]=stats([h-z for x,z,h,y in d[key]])
    return m

def check_split(out,j,a):
    need(set(a['edits'])=={e['name'] for e in j['edits']},'edit set')
    for e in [None]+j['edits']:
        name='skin' if not e else 'edit_'+e['name']
        r=a if not e else a['edits'][e['name']]
        if e:need(r['move']['ok'] and r['move']['residual']<1e-5,'blocked')
        need((out/(name+'.f3d')).stat().st_size>0,'archive')
        need(evaluate_split(j,json.loads((out/(name+'.json')).read_text()),e)==r['metrics'],'metrics')
