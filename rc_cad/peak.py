"""3-D fitted rail tangent and independent BRep extrema, mm."""
import adsk.core as C
import adsk.fusion as F
from . import fusion as f

def constrain(sp,j):
    p=sp.fitPoints.item(j['chine'][j['ids'].index(j['apex'])])
    p.isFixed=True
    handle=sp.activateTangentHandle(p)
    tip=handle.endSketchPoint
    goal=tip.worldGeometry.copy()
    goal.y=p.worldGeometry.y
    local=sp.parentSketch.modelToSketchSpace(goal)
    f.require(tip.move(tip.geometry.vectorTo(local)),'move 3D handle')
    tip.isFixed=True
    f.require(abs(tip.worldGeometry.y-goal.y)<1e-8,'tip drift')

    install(C.Application.get().activeProduct,sp,j)

def peak(ev,x,side):
    ok,a,b=ev.getParameterExtents()
    f.require(ok,'domain')
    def pt(t):return f.value(ev.getPointAtParameter(t))
    def slope(t):
        v=f.value(ev.getFirstDerivative(t))
        return v.y*side/v.x
    if pt(a).x>pt(b).x:a,b=b,a
    u,v=a,b
    for _ in range(42):
        m=(u+v)/2
        if pt(m).x*10<x:u=m
        else:v=m
    datum=(u+v)/2
    # Bracket the global sampled maximum, then locate its zero derivative.
    ts=[a]+[a+(b-a)*i/4096 for i in range(1,4096)]+[b]
    pts=f.value(ev.getPointsAtParameters(ts))
    f.require(all(q.x>p.x for p,q in zip(pts,pts[1:])),'rail direction')
    i=max(range(len(pts)),key=lambda k:side*pts[k].y)
    f.require(0<i<4096 and slope(ts[i-1])>0>slope(ts[i+1]),'peak bracket')
    u,v=ts[i-1],ts[i+1]
    for _ in range(36):
        m=(u+v)/2
        if slope(m)>0:u=m
        else:v=m
    p=pt((u+v)/2)
    return dict(x=p.x*10,y=p.y*10*side,dx=p.x*10-x,station=pt(datum).y*10*side,
                slope=slope(datum),residual=slope((u+v)/2),sample=pts[i].y*10*side)

def measure(b,sp,j,right):
    x=j['xs'][j['apex']]
    left,=[e for e in b.edges if e.faces.count==1 and e.pointOnEdge.y<0
        and abs(e.startVertex.geometry.x-e.endVertex.geometry.x)*10>.8*(max(j['xs'].values())-min(j['xs'].values()))]
    box=b.preciseBoundingBox
    return dict(rail=peak(sp.worldGeometry.evaluator,x,1),right=peak(right.evaluator,x,1),
        left=peak(left.evaluator,x,-1),box=(box.maxPoint.y-box.minPoint.y)*10)


def install(d,sp,j):
    s=sp.parentSketch
    p=sp.fitPoints.item(j['ids'].index(j['apex']))
    h=sp.getTangentHandle(p)
    tip=h.endSketchPoint
    a=p.worldGeometry
    b=tip.worldGeometry
    L=20*a.distanceTo(b)
    for name,val in [('MaxBeam',20*a.y),('CrownZ',10*a.z),('TangentSpan',L)]:
        d.userParameters.add(name,C.ValueInput.createByReal(val/10),'mm','Crest '+j['apex'])
    tip.isFixed=False
    p.isFixed=False
    O=F.DimensionOrientations
    def dim(t,orient,expr,start=None):
        pos=t.geometry.copy()
        pos.x-=1
        pos.y+=.7
        m=s.sketchDimensions.addDistanceDimension(start or s.originPoint,t,orient,pos)
        m.parameter.expression=expr
    dim(p,O.VerticalDimensionOrientation,'MaxBeam / 2')
    dim(p,O.HorizontalDimensionOrientation,'CrownZ')
    dim(tip,O.VerticalDimensionOrientation,'MaxBeam / 2')
    dim(tip,O.HorizontalDimensionOrientation,'CrownZ + (%.15f) * TangentSpan'%((b.z-a.z)*10/L))
    dim(tip,O.AlignedDimensionOrientation,'TangentSpan / 2',p)

    gap=abs(p.geometry.z*10)
    dim(p,O.AlignedDimensionOrientation,'sqrt((%.15f mm)^2 + (MaxBeam / 2)^2 + CrownZ^2)'%gap)
