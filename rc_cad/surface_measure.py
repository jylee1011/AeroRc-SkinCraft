"""Forecast from sketches or measure plan and side envelopes on both faces, mm."""
from . import split,seam,fusion as f
import adsk.core as C

from .envelope import grid

def sketch(r,xs):
    def curve(name):
        line=seam.sample(split.spline(r,name).worldGeometry.evaluator,2048)
        return [seam.at(line,x) for x in xs]
    keel,chine=curve('Keel'),curve('Chine')
    return [[q[1],q[1],p[2],q[2],q[2]-p[2]] for p,q in zip(keel,chine)]

def interior(face,xs,n,m):
    ev=face.evaluator
    bounds=ev.parametricRange()
    a,b=bounds.minPoint,bounds.maxPoint
    def uv(u,v):return C.Point2D.create(a.x+(b.x-a.x)*u,a.y+(b.y-a.y)*v)
    p,q,t=f.value(ev.getPointsAtParameters([a,uv(1,0),uv(0,1)]))
    axial=abs(q.x-p.x)>abs(t.x-p.x)
    for k in range(1,m):
        points=f.value(ev.getPointsAtParameters([uv(i/n,k/m) if axial else uv(k/m,i/n) for i in range(n+1)]))
        line=[[p.x*10,p.y*10,p.z*10] for p in points]
        if line[0][0]>line[-1][0]:line.reverse()
        if any(a[0]>=b[0] for a,b in zip(line,line[1:])):raise ValueError('surface X')
        yield [seam.at(line,x) for x in xs]

def skin(r,xs,n=512,m=96):
    b=r.bRepBodies.itemByName('Hull')
    shared,=[e for e in b.edges if e.faces.count==2]
    spine=seam.sample(shared.evaluator,4096)
    rows=[[0,0,p[2],p[2],1e6] for p in (seam.at(spine,x) for x in xs)]
    for face in b.faces:
        side=0 if face.pointOnFace.y>0 else 1
        outer,=[e for e in face.edges if e.faces.count==1 and abs(e.startVertex.geometry.x-e.endVertex.geometry.x)*10>0.8*(xs[-1]-xs[0])]
        line=seam.sample(outer.evaluator,4096)
        for x,row in zip(xs,rows):
            _,y,z=seam.at(line,x)
            row[side]=abs(y)
            row[2]=min(row[2],z)
            row[3]=max(row[3],z)
            row[4]=min(row[4],z-seam.at(spine,x)[2])
        for strip in interior(face,xs,n,m):
            for row,(_,y,z) in zip(rows,strip):
                row[side]=max(row[side],abs(y))
                row[2]=min(row[2],z)
                row[3]=max(row[3],z)
    return rows

