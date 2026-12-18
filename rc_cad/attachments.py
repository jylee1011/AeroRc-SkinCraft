"""Fusion construction for external, named features. No case scripts."""
import math
from .fusion import C,F,val,require,patch,section,xyz


def guide(root, name, points):
    s=root.sketches.add(root.xZConstructionPlane)
    s.name=name
    cloud=C.ObjectCollection.create()
    for p in points:
        cloud.add(s.modelToSketchSpace(p))
    curve=s.sketchCurves.sketchFittedSplines.add(cloud)
    s.isVisible=False
    return curve


def bend(root,name,loft,curves,row):
    x,y,top,base=row
    for index,label,z in [(2,'Upper',top),(8,'Lower',base)]:
        pts=[c.fitPoints.item(index).worldGeometry for c in curves]
        pts.insert(1,C.Point3D.create(x/10,y/10,z/10))
        rail=guide(root,name+label,pts)
        require(loft.centerLineOrRails.addRail(root.features.createPath(rail,False)),label)


def pattern(root,b,n):
    coll=C.ObjectCollection.create()
    coll.add(b)
    patterns=root.features.circularPatternFeatures
    p=patterns.createInput(coll,root.xConstructionAxis)
    p.quantity=val(n)
    p.totalAngle=val(2*math.pi)
    p.isSymmetric=False
    before=root.bRepBodies.count
    patterns.add(p)
    require(root.bRepBodies.count==before+n-1,"pattern count")
    for i in range(n-1):
        root.bRepBodies.item(before+i).name=b.name+str(i+2)


def turn(root,name,rows):
    sk=root.sketches.add(root.xYConstructionPlane)
    sk.name=name+' outline'
    pts=xyz([[x,y,0] for x,y in rows])
    lines=sk.sketchCurves.sketchLines
    edge=lines.addByTwoPoints(pts[0],pts[1])
    first=edge.startSketchPoint
    for p in pts[2:]:
        edge=lines.addByTwoPoints(edge.endSketchPoint,p)
    lines.addByTwoPoints(edge.endSketchPoint,first)
    require(sk.profiles.count==1,name+" outline")
    rev=root.features.revolveFeatures
    inp=rev.createInput(sk.profiles.item(0),root.xConstructionAxis,F.FeatureOperations.NewBodyFeatureOperation)
    inp.setAngleExtent(False,val(2*math.pi))
    b=rev.add(inp).bodies.item(0)
    b.name=name
    sk.isVisible=False
    return b


def surface(root,f):
    from .airframe import profiles
    name=f["name"]
    if f["kind"]=="revolve":
        return turn(root,name,f["rows"])
    curves=[section(root,name+str(i),xyz(row)) for i,row in enumerate(profiles(f))]
    rails=[]
    if f.get("crown"):
        rails.append(guide(root,name+' crown',[c.fitPoints.item(4).worldGeometry for c in curves]))
    return patch(root,curves,rails,name)
