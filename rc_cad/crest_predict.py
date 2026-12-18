"""Section sampling and upper envelope prediction for single-crest hulls, mm."""
from bisect import bisect_right

def section(run,d,j):
    i=j['ids'].index(j['apex'])
    ev=run.split.spline(d.rootComponent,'Sec'+str(i)).worldGeometry.evaluator
    ok,a,b=ev.getParameterExtents()
    run.f.require(ok,'section domain')
    ts=[a]+[a+(b-a)*k/256 for k in range(1,256)]+[b]
    pts=run.f.value(ev.getPointsAtParameters(ts))
    k=max(range(len(ts)),key=lambda n:pts[n].z)
    lo,hi=ts[max(0,k-1)],ts[min(256,k+1)]
    def at(t):return run.f.value(ev.getPointAtParameter(t))
    for _ in range(20):
        u,v=(2*lo+hi)/3,(lo+2*hi)/3
        if at(u).z<at(v).z:lo=u
        else:hi=v
    peak=max((pts[k],at((lo+hi)/2)),key=lambda p:p.z)
    return dict(top=10*peak.z,y=10*peak.y,coarse=10*pts[k].z,chine=10*max((pts[0],pts[-1]),key=lambda p:p.y).z)




def natural(x,y,grid):
    """Natural cubic spline. Tridiagonal solve for second derivatives."""
    n=len(x)
    h=[b-a for a,b in zip(x,x[1:])]
    assert n>=3 and min(h)>0 and len(y)==n and x[0]<=min(grid)<=max(grid)<=x[-1]
    u=[0.]*n
    m=[0.]*n
    for i in range(1,n-1):
        a,b=h[i-1],h[i]
        den=2*(a+b)-a*u[i-1]
        u[i]=b/den
        m[i]=(6*((y[i+1]-y[i])/b-(y[i]-y[i-1])/a)-a*m[i-1])/den
    for i in range(n-2,0,-1):
        m[i]-=u[i]*m[i+1]
    result=[]
    for t in grid:
        k=min(n-2,bisect_right(x,t)-1)
        b=(t-x[k])/h[k]
        a=1-b
        result.append(a*y[k]+b*y[k+1]+((a*a*a-a)*m[k]+(b*b*b-b)*m[k+1])*h[k]**2/6)
    return result

def sample(run,d,j,k,section,full):
    a=section(run,d,dict(j,apex=k))
    if full:
        name='Sec'+str(j['ids'].index(k))
        ev=run.split.spline(d.rootComponent,name).worldGeometry.evaluator
        ok,t0,t1=ev.getParameterExtents()
        assert ok
        params=[t0]+[t0+(t1-t0)*i/1024 for i in range(1,1024)]+[t1]
        pts=run.f.value(ev.getPointsAtParameters(params))
        if pts[0].y>pts[-1].y:pts.reverse()
        ys=[p.y for p in pts]
        zs=[p.z*10 for p in pts]
        assert all(b>a for a,b in zip(ys,ys[1:])) and abs(zs[-1]-a['chine'])<1e-5
        # Uniform span fractions plus a fine grid near the chine.
        a['strip']=[]
        for f in [i/128 for i in range(112)]+[1-i/1024 for i in range(128,-1,-1)]:
            t=ys[0]+f*(ys[-1]-ys[0])
            i=min(len(ys)-2,max(0,bisect_right(ys,t)-1))
            w=(t-ys[i])/(ys[i+1]-ys[i])
            a['strip'].append(zs[i]+w*(zs[i+1]-zs[i])-a['chine'])
    return a

def inspect(run,d,j,mode,section):
    ids=j['ids']
    i=ids.index(j['apex'])
    keys={'H':[j['apex']],'N':ids[i-1:i+2],'M':ids}[mode]
    return {k:sample(run,d,j,k,section,mode=='M') for k in keys}

def excess(s):return max(0.,s['top']-s['chine'])

def reach(j,base,h,mode):
    k=j['apex']
    i=j['ids'].index(k)
    a,b=base[k],h[k]
    step=max(.001,abs(b['chine']-a['chine']))
    ratio=min(1.,abs(excess(b)-excess(a))/step)
    spans=[]
    for sign in (-1,1):
        side=j['ids'][i+sign]
        gap=abs(j['xs'][k]-j['xs'][side])
        f=.25
        if mode=='N':
            visible=max(excess(base[side]),excess(h[side]))/step
            f=min(1.,max(.25,(ratio+visible)**.5))
        spans.append(f*gap)
    return spans

def correction(j,mode,sections,grid,spans):
    k=j['apex']
    x0=j['xs'][k]
    if mode=='M':
        ids=j['ids']
        xs=[j['xs'][n] for n in ids]
        peaks=[0.]*len(grid)
        for row in zip(*(sections[n]['strip'] for n in ids)):
            peaks=list(map(max,peaks,natural(xs,row,grid)))
        for n,x in zip(ids,xs):
            peaks[grid.index(x)]=excess(sections[n])
        return peaks
    return [excess(sections[k])*max(0.,1-((x-x0)/spans[int(x>x0)])**2) for x in grid]

def predict(c,j,mode,h,base):
    if h['sketch'] not in ('accept','outline'):
        return dict(result=h['sketch'],check=False)
    xs=c.grid(j)
    spans=None if mode=='M' else reach(j,base['sections'],h['sections'],mode)
    def rows(q):
        r=q['screen']['rows']
        offsets=correction(j,mode,q['sections'],xs,spans)
        if mode=='H':
            # Match the original offset definition, including X sampling precision.
            x=j['xs'][j['apex']]
            z=q['sections'][j['apex']]['top']
            offsets=[max(0,z-r[xs.index(x)][3])*max(0,1-((t-x)/spans[int(t>x)])**2) for t in xs]
        return [a[:3]+[a[3]+v,a[4]] for a,v in zip(r,offsets)]
    a,b=rows(h),rows(base)
    p=j['policy']
    stats=c.evaluate(xs,a,b,p)
    check=any(abs(v['peak']-p['peak'])<=(.002 if n=='top' else .003) or
              abs(v['rms']-p['rms'])<=(.002 if n=='top' else .0015)
              for n,v in stats['curves'].items())
    return dict(result='accept' if stats['outline'] else 'outline',check=check,
                top=stats['curves']['top'],spans=spans,delta=[u[3]-v[3] for u,v in zip(a,b)])

def choose(c,j,mode,h,base,run=None,d=None):
    n=predict(c,j,'N',h,base)
    if mode=='N' or 'top' not in n:
        return n
    out=dict(n,check=False,requested=n['check'])
    if mode=='S' and not n['check']:
        return out
    if run and mode=='S':
        h['sections']=inspect(run,d,j,'M',section)
    m=predict(c,j,'M',h,base)
    disagree=n['result']!=m['result']
    opposite=n['top']['signed']*m['top']['signed']<0
    near=abs(max(n['top']['peak'],m['top']['peak'])-j['policy']['peak'])<=.01
    return dict(out,second=m,disagree=disagree,opposite=opposite,near=near,
                check=disagree or (opposite and near))

def guard(c,j,h,base,n):
    p=j['policy']
    limit=p['peak']+1e-6
    half=abs(h['screen']['anchor'][1]-base['screen']['anchor'][1])
    top=abs(h['sections'][j['apex']]['top']-base['sections'][j['apex']]['top'])
    curves=c.evaluate(c.grid(j),h['screen']['rows'],base['screen']['rows'],p)['curves']
    curves['top']=n['top']
    triggers=[]
    if abs(top-limit)<=.000005 or abs(n['top']['peak']-limit)<=.000005:
        triggers.append('top')
    if abs(curves['bottom']['peak']-limit)<=.000005:
        triggers.append('bottom')
    for k,v in curves.items():
        if abs(v['rms']-p['rms']-1e-6)<=.001:
            triggers.append(k+'RMS')
    return dict(half=half,apexTop=top,block=half>limit+1e-8,triggers=triggers)

def decide54(c,j,mode,h,base,run=None,d=None):
    q=choose(c,j,'S',h,base,run,d)
    if mode=='S' or 'top' not in q:
        return q
    a=guard(c,j,h,base,q)
    return dict(q,guard=a,original=q['result'],prior=q['check'],
                result='outline' if a['block'] else q['result'],
                check=False if a['block'] else q['check'] or bool(a['triggers']))

BAND=1.1e-06
"""T55. Keep G unless a rising endpoint is the sole reason to recheck."""
def can_skip(q,a,b,limit,band,x):
    if not q['check'] or q['prior'] or q['guard']['triggers']!=['top']:
        return False
    if not (0<band<.000005) or any(abs(t['top']-t['chine'])>1e-8 for t in (a,b)):
        return False
    if a['top']<=b['top'] or abs(q['top']['x']-x)>1e-6:
        return False
    diff=a['top']-b['top']-limit
    side=1 if q['result']=='outline' else -1
    return side*diff>band and side*(q['top']['peak']-limit)>0

def guarded(c,j,mode,h,base,run=None,d=None):
    q=decide54(c,j,'G',h,base,run,d)
    if mode=='G' or 'guard' not in q:
        return q
    k=j['apex']
    skip=can_skip(q,h['sections'][k],base['sections'][k],j['policy']['peak']+1e-6,
                  BAND,j['xs'][k])
    return dict(q,skip=skip,check=q['check'] and not skip)

def locate(c,j,h,base,q,profile):
    import math
    k=j['apex']
    xs=c.grid(j)
    x0=j['xs'][k]
    peak=excess(h['sections'][k])
    if peak<=1e-8 or excess(base['sections'][k])>1e-8:
        return dict(active=False,top=q['top'])
    z=h['screen']['rows']
    ref=base['screen']['rows']
    ids=j['ids']
    i=ids.index(k)
    lo,hi=(j['xs'][ids[i+t]] for t in [-1,1])
    delta=[]
    for x,a,b,loss in zip(xs,z,ref,profile['loss'],strict=True):
        offset=max(0.,math.sqrt(peak)-loss)**2 if lo<x<hi else 0.
        if x==x0:offset=peak
        delta.append(a[3]-b[3]+offset)
    def largest(left,right):
        n=max((i for i,x in enumerate(xs) if left<=x<=right),key=lambda v:abs(delta[v]))
        return dict(x=xs[n],signed=delta[n],peak=abs(delta[n]))
    top=largest(xs[0],xs[-1])
    top['rms']=math.sqrt(sum(v*v for v in delta)/len(delta))
    return dict(active=True,top=top,front=largest(lo,x0),rear=largest(x0,hi))
