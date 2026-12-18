"""Fusion-only primitives. Points passed to section and longitudinal are native cm."""
import adsk.core as C
import adsk.fusion as F
from pathlib import Path
import json, math, time, traceback

P = C.Point3D.create
V = C.Vector3D.create
val = C.ValueInput.createByReal
clock = time.perf_counter


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def value(result):
    require(result[0], 'Evaluator failed')
    return result[1]


def section(root, name, pts):
    planes = root.constructionPlanes
    pi = planes.createInput()
    pi.setByOffset(root.yZConstructionPlane, val(pts[0].x))
    plane = planes.add(pi)
    plane.isLightBulbOn = False
    sk = root.sketches.add(plane)
    sk.name = name
    coll = C.ObjectCollection.create()
    for p in pts:
        coll.add(sk.modelToSketchSpace(p))
    spline = sk.sketchCurves.sketchFittedSplines.add(coll)
    sk.isVisible = False
    return spline


def verify_points(spline, pts):
    fp = spline.fitPoints
    require(fp.count == len(pts), 'point count')
    for i,p in enumerate(pts):
        require(fp.item(i).worldGeometry.distanceTo(p)<1e-6, 'station mismatch '+str(i))


def xyz(row):
    return [P(*(v/10 for v in pt)) for pt in row]

def longitudinal(root,name,pts):
    sk=root.sketches.add(root.xZConstructionPlane)
    sk.name=name
    oc=C.ObjectCollection.create()
    for pt in pts:
        oc.add(sk.modelToSketchSpace(pt))
    curve=sk.sketchCurves.sketchFittedSplines.add(oc)
    sk.isVisible=False
    return curve

def patch(root,profiles,rails,label):
    lofts=root.features.loftFeatures
    inp=lofts.createInput(F.FeatureOperations.NewBodyFeatureOperation)
    inp.isSolid=False
    for curve in profiles:
        inp.loftSections.add(root.features.createPath(curve,False))
    for curve in rails:
        require(inp.centerLineOrRails.addRail(root.features.createPath(curve,False)),label+' rail')
    f=lofts.add(inp)
    f.name=label
    body=f.bodies.item(0)
    body.name=label
    return body

def slice_points(face,x,n):
    ev=face.evaluator
    r=ev.parametricRange()
    a,b=r.minPoint,r.maxPoint
    uv=C.Point2D.create
    p,q,h=value(ev.getPointsAtParameters([a,uv(b.x,a.y),uv(a.x,b.y)]))
    axial=abs(q.x-p.x)>abs(h.x-p.x)
    def sample(ts):
        pars=[]
        for i,t in enumerate(ts):
            u,v=(t,i/n) if axial else (i/n,t)
            pars.append(uv(a.x+u*(b.x-a.x),a.y+v*(b.y-a.y)))
        return value(ev.getPointsAtParameters(pars))
    lo,hi=[0.]*(n+1),[1.]*(n+1)
    if sample(lo)[0].x>sample(hi)[0].x:
        lo,hi=hi,lo
    for _ in range(25):
        mid=[(l+h)*.5 for l,h in zip(lo,hi)]
        pts=sample(mid)
        for i,p in enumerate(pts):
            (lo if p.x*10<x else hi)[i]=mid[i]
    require(max(abs(p.x*10-x) for p in pts)<.0001,'X mismatch')
    return pts

def curve_eval(curve):
    ev=curve.worldGeometry.evaluator
    ok,a,b=ev.getParameterExtents()
    require(ok,'parameter range')
    def at(t):
        return value(ev.getPointAtParameter(a+(b-a)*t))
    return at

def anchor(curve,shoulder):
    at=curve_eval(curve)
    pts=[at(i/256) for i in range(257)]
    require(pts[0].z<pts[-1].z,'section order')
    if shoulder:
        target=pts[0].z+.75*(pts[-1].z-pts[0].z)
        i=next(j for j,p in enumerate(pts) if p.z>=target)
        lo,hi=(i-1)/256,i/256
        for _ in range(35):
            t=(lo+hi)/2
            if at(t).z<target:lo=t
            else:hi=t
    else:
        i=max(range(257),key=lambda j:pts[j].y)
        require(0<i<256,'max width endpoint')
        lo,hi=(i-1)/256,(i+1)/256
        for _ in range(40):
            a,b=(2*lo+hi)/3,(lo+2*hi)/3
            if at(a).y<at(b).y:lo=a
            else:hi=b
    return [v*10 for v in at((lo+hi)/2).asArray()]

def condition(s,t,w):
    if t==1:require(s.setTangentEndCondition(val(w)),'tangent')
    if t==2:require(s.setSmoothEndCondition(val(w)),'smooth')

def normal_curvature(f,p,t):
    ev=f.evaluator
    uv=value(ev.getParameterAtPoint(p))
    n=value(ev.getNormalAtPoint(p))
    a=n.crossProduct(t)
    require(a.normalize(),'degenerate seam tangent')
    ok,u,v=ev.getFirstDerivative(uv)
    ok2,uu,uv2,vv=ev.getSecondDerivative(uv)
    require(ok and ok2,'derivatives')
    det=u.crossProduct(v).dotProduct(n)
    require(abs(det)>1e-14,'singular parameterization')
    x=a.crossProduct(v).dotProduct(n)/det
    y=u.crossProduct(a).dotProduct(n)/det
    return n,(x*x*uu.dotProduct(n)+2*x*y*uv2.dotProduct(n)+y*y*vv.dotProduct(n))/10

def explicit_path(items):
    oc=C.ObjectCollection.create()
    for e in items:oc.add(e)
    p=F.Path.create(oc,F.ChainedCurveOptions.noChainedCurves)
    require(p.count==len(items),'path')
    return p

