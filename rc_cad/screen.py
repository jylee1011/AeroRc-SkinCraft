"""Single-valued rising half-beam. All lengths and sample coordinates in mm."""
from copy import deepcopy
from math import isfinite
from .hull_plan import protected_profile, prepare_hull
from .plan import need, numbers
from .hull_metrics import height

def rear(nodes,method='H'):
    """Only the last three generating chine points. Midspan X and linear Y."""
    need(len(nodes)==3 and all(numbers(list(q),3) for q in nodes),'three finite chine anchors')
    (a,_,f),(b,y,g),(c,w,h)=nodes
    if not a<b<c:raise ValueError('unordered X')
    u,v=b-a,c-b
    l,r=(g-f)/u,(h-g)/v
    z=(g+h)/2
    if method=='Q':
        z-=(r-l)*v*v/(4*(u+v))
    elif method=='H':
        # Interior tangent is a weighted harmonic mean, end tangent one-sided.
        m=0 if l*r<=0 else 3*(u+v)/((2*v+u)/l+(v+2*u)/r)
        n=((2*v+u)*r-v*l)/(u+v)
        if n*r<=0:n=0
        elif l*r<0 and abs(n)>3*abs(r):n=3*r
        z+=v*(m-n)/8
    elif method!='L':raise ValueError('method')
    return [(b+c)/2,(y+w)/2,z]




def spaced_profile(r,gap,minimum=1.,inset=2.):
    """Preserve the sampled datums separately, including a displaced chine neighbour."""
    need(len(r)>=2 and all(numbers(q,2) for q in r) and r[0][0]==0 and
         all(a[0]<b[0] for a,b in zip(r,r[1:])),'ordered section')
    need(numbers([gap,minimum,inset],3) and min(gap,minimum,inset)>0,'spacing')
    a=protected_profile(deepcopy(r),r,(r[1][1]-r[0][1])/r[1][0],spacing=gap)
    row,i=a['yz'],a['mid']
    others=[k for k in range(1,len(row)-1) if k!=i]
    nearest=min(others,key=lambda k:abs(row[k][0]-row[i][0]))
    if abs(row[nearest][0]-row[i][0])<minimum:
        row.pop(i)
        a['mid']=nearest-int(nearest>i)
    if row[-1][0]-row[-2][0]<minimum:
        u,v=row[-2:]
        row[-2]=[u[0]-inset,u[1]-inset*(v[1]-u[1])/(v[0]-u[0])]
    need(all(a[0]<b[0] for a,b in zip(row,row[1:])),'inset crosses neighbour')
    return a


def prepare_screened(p):
    fields='version unit stations xs edit fade step stitch limits targets common spacing prediction adjust'.split()
    need(set(p)==set(fields) and p['version']==6,'v6 fields')
    ids=p['stations']
    need(isinstance(ids,list) and all(isinstance(n,str) for n in ids) and len(set(ids))==len(ids)>=3 and
         set(ids)<=set(p['targets']) and set(ids)<=set(p['xs']),'generating stations')
    sections={n:spaced_profile(p['targets'][n],p['spacing']) for n in ids}
    nodes=sorted((p['xs'][n],*s['yz'][-1]) for n,s in sections.items())
    extra=[rear(nodes[-3:],p['prediction'])]
    q={k:v for k,v in p.items() if k not in ('stations','spacing','prediction','adjust')}
    j=prepare_hull(dict(q,sections=sections,extra=extra))
    n=p['adjust']
    if n is not None:
        need(n in ids and sections[n]['yz'][-2][0]<p['targets'][n][-2][0]
             and sections[n]['mid']!=len(sections[n]['yz'])-2,'only a displaced non-rail neighbour')
    j['adjust']=n
    return j


def shifted(j,dz):
    need(j['adjust'] is not None and -.2<=dz<=0,'adjust bracket')
    q=deepcopy(j)
    q['profiles'][q['ids'].index(q['adjust'])][-2][2]+=dz
    q['sections'][q['adjust']]['yz'][-2][1]+=dz
    return q


def bracket(e,b):
    need(numbers([e,b],2) and e*b<0,'no sign change')
    return .2*(-b)/(e-b)-.2


def measure(j,curves,rails,base):
    need(len(curves)==len(j['ids']) and len(rails)==3,'curve count')
    for line in curves+rails:
        need(len(line)==2049 and all(all(isfinite(v) for v in pt) for pt in line),'curve samples')
    def step(line,i):
        return min(b[i]-a[i] for a,b in zip(line,line[1:]))
    lower=min(step(c,1) for c in curves)
    axial=min(step(c,0) for c in rails)
    lateral=step(rails[-1],1)
    width=max(q[1] for q in rails[-1])
    errors=[]
    residual=None
    if base and lower>0:
        for n,c in zip(j['ids'],curves):
            row=[[y,z] for _,y,z in c]
            for y,z in j['targets'][n][:-1]:
                e=height(row,y)-z
                errors.append(abs(e))
            if j['adjust']==n:residual=e
    return dict(minY=lower,minX=axial,chine=lateral,width=width,
                peak=max(errors,default=None),residual=residual)


def passed(j,record):
    return (set(record)=={'base','negative','combo'} and
            all(min(h['minY'],h['minX'],h['chine'])>0 and h['width']<=j['limits']['width']+1e-7
                for h in record.values()) and record['base']['peak'] is not None and
            record['base']['peak']<.8*j['limits']['input'])


def selected(j,records):
    """Replay the single permitted bracket from stored pre-Loft measurements."""
    need(1<=len(records)<=3,'screen count')
    if len(records)==1:q=j
    else:
        need(not passed(j,records[0]),'unneeded adjustment')
        dz=-.2
        if len(records)==3:
            need(not passed(j,records[1]),'unneeded interpolation')
            dz=bracket(*(r['base']['residual'] for r in records[:2]))
        q=shifted(j,dz)
    need(passed(q,records[-1]),'sketch preflight failed')
    return q


