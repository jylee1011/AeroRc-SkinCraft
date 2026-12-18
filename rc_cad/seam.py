"""Ordered monotone curve coverage, model coordinates in millimetres."""
import math
from .boundary import at,order,edges

def sample(ev,n):
    ok,a,b=ev.getParameterExtents()
    if not ok or not b>a:raise ValueError('range')
    # Arithmetic on trimmed intervals can round the last sample outside the domain.
    params=[a]+[a+(b-a)*(i/n) for i in range(1,n)]+[b]
    ok,v=ev.getPointsAtParameters(params)
    if not ok or len(v)!=n+1:raise ValueError('samples')
    pts=[[p.x*10,p.y*10,p.z*10] for p in v]
    if pts[0][0]>pts[-1][0]:pts.reverse()
    if not all(math.isfinite(t) for p in pts for t in p):raise ValueError('nonfinite')
    if any(q[0]<=p[0] for p,q in zip(pts,pts[1:])):raise ValueError('nonmonotone')
    return pts

def flatten(lines,tol=1e-4):
    if not lines:raise ValueError('empty')
    lines=sorted(lines,key=lambda c:c[0][0])
    result=[]
    for line in lines:
        if len(line)<2 or any(a[0]>=b[0] for a,b in zip(line,line[1:])):
            raise ValueError('ambiguous direction')
        if result and math.dist(result[-1],line[0])>tol:raise ValueError('disconnected')
        result.extend(line[1:] if result else line)
    return result

def compare(line,master):
    """Endpoint agreement and bidirectional checks on the union of sampled X positions."""
    for i in (0,-1):
        if abs(line[i][0]-master[i][0])>1e-4:raise ValueError('partial coverage')
    return max(max(math.dist(at(a,p[0]),p) for p in b) for a,b in [(line,master),(master,line)])

def identify(bodies,master):
    matches=[]
    for body in bodies:
        if body.isSolid or body.faces.count!=2 or body.lumps.count!=1:continue
        try:
            parts=[p[-1] for p in order(edges(body,True),master[-1][0],master[0][0])]
            if len(parts)!=sum(e.faces.count==2 for e in body.edges):continue
            lines=[sample(e.evaluator,1024) for e in parts]
            line=flatten(lines)
            err=compare(line,master)
            if err<.001:matches.append((body,parts,line,err,[[s[0][0],s[-1][0]] for s in lines]))
        except ValueError:continue
    if len(matches)!=1:raise ValueError('keel candidates '+str(len(matches)))
    return matches[0]



def locate(bodies,y,lo,hi,*,clearance=10):
    if not (math.isfinite(y) and math.isfinite(lo) and math.isfinite(hi)
            and math.isfinite(clearance) and clearance>0 and lo<hi):
        raise ValueError('trim range')
    candidates=[]
    for b in bodies:
        if b.isSolid or b.faces.count!=1:continue
        ys=[v.geometry.y*10 for v in b.vertices]
        if abs(min(ys)-y)>.001 or max(ys)<y+clearance:continue
        inner,outer=[],[]
        for p in edges(b,False):
            s=sample(p[-1].evaluator,1024)
            (inner if max(abs(q[1]-y) for q in s)<.001 else outer).append(p)
        def chain(parts):
            es=[p[-1] for p in order(parts,hi,lo)]
            return es,flatten([sample(e.evaluator,1024) for e in es])
        try:candidates.append((*chain(inner),chain(outer)[1]))
        except ValueError:continue
    if len(candidates)!=1:raise ValueError('trim candidates '+str(len(candidates)))
    return candidates[0]
