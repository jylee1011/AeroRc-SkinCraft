"""Geometry-only matching on open, X-monotone edges. Units mm."""
from bisect import bisect_left
import math

def sample(ev,n=512):
    ok,a,b=ev.getParameterExtents()
    if not ok:raise ValueError('parameter range')
    ok,v=ev.getPointsAtParameters([a+(b-a)*i/n for i in range(n+1)])
    if not ok or len(v)!=n+1:raise ValueError('curve samples')
    pts=[[p.x*10,p.y*10,p.z*10] for p in v]
    if pts[0][0]>pts[-1][0]:pts.reverse()
    if not all(math.isfinite(c) for p in pts for c in p):raise ValueError('nonfinite')
    if any(q[0]<=p[0] for p,q in zip(pts,pts[1:])):raise ValueError('non-monotone')
    return pts

def at(line,x):
    if not line[0][0]-.0001<=x<=line[-1][0]+.0001:raise ValueError('outside')
    i=min(len(line)-1,max(1,bisect_left(line,[x])))
    a,b=line[i-1:i+1]
    t=(x-a[0])/(b[0]-a[0])
    return [v+(w-v)*t for v,w in zip(a,b)]

def order(parts,L,start=0):
    parts=sorted(parts,key=lambda v:v[0])
    if not parts or abs(parts[0][0]-start)>.0001 or abs(parts[-1][1]-L)>.0001:raise ValueError('coverage')
    for a,b in zip(parts,parts[1:]):
        if abs(a[1]-b[0])>.0001 or a[3]!=b[2]:raise ValueError('broken chain')
    return parts

def edges(body,shared):
    for e in body.edges:
        if e.faces.count!=1+int(shared):continue
        a,b=sorted([e.startVertex,e.endVertex],key=lambda v:v.geometry.x)
        x,y=a.geometry.x*10,b.geometry.x*10
        if y-x>.0001:yield (x,y,a,b,e)

def chain(body,L,start=0):
    parts=order(edges(body,True),L,start)
    lines=[sample(t[-1].evaluator) for t in parts]
    return [p[-1] for p in parts], [pt for i,line in enumerate(lines) for pt in line[int(i>0):]]

def error(line,ref):
    return max(math.dist(at(line,p[0]),p) for p in ref)

def identify(bodies,master):
    candidates=[]
    for b in bodies:
        if b.isSolid or b.faces.count!=2:continue
        try:
            segments,line=chain(b,master[-1][0],master[0][0])
            if error(line,master)<=.01:candidates.append((b,segments,line))
        except ValueError:continue
    if len(candidates)!=1:raise ValueError('boundary candidates '+str(len(candidates)))
    return candidates[0]

def borders(body,L,x0=0):
    parts=list(edges(body,False))
    paths=[]
    for start in parts:
        if abs(start[0]-x0)>.0001:continue
        path=[start]
        while path[-1][1]<L-.0001:
            following=[p for p in parts if p[2]==path[-1][3]]
            if len(following)!=1:raise ValueError('ambiguous border')
            path.append(following[0])
        lines=[sample(p[-1].evaluator) for p in order(path,L,x0)]
        paths.append([pt for i,line in enumerate(lines) for pt in line[int(i>0):]])
    if len(paths)!=2:raise ValueError('expected two borders')
    return sorted(paths,key=lambda p:p[0][1])
