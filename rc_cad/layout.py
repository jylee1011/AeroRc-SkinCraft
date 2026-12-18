"""Layout parts in millimetres. Approximated sections only."""
from .fusion import C,F,P,val,require,section,patch
import math

def point_mm(x,y,z):
    return P(x/10,y/10,z/10)

def mirror(r,b,explicit=False):
    coll=C.ObjectCollection.create()
    coll.add(b)
    ms=r.features.mirrorFeatures
    mi=ms.createInput(coll,r.xZConstructionPlane)
    mi.isCombine=False
    f=ms.add(mi)
    require(f.healthState==F.FeatureHealthStates.HealthyFeatureHealthState,'mirror')
    if explicit:
        f.bodies.item(0).name=b.name+'Mirror'


def foil(r,name,rows,fin=False,options=None,explicit=False):
    from .airframe import ordinate
    from .attachments import pattern,bend
    options=options or {}
    curves=[]
    lofts=r.features.loftFeatures
    inp=lofts.createInput(F.FeatureOperations.NewBodyFeatureOperation)
    inp.isSolid=True
    for i,(v,x1,x2,h,t) in enumerate(rows):
        pl=r.xYConstructionPlane if fin else r.xZConstructionPlane
        p=r.constructionPlanes.createInput()
        p.setByOffset(pl,val(v/10*(1 if fin else pl.geometry.normal.y)))
        plane=r.constructionPlanes.add(p)
        plane.isLightBulbOn=False
        s=r.sketches.add(plane)
        s.name=name+'-'+str(i)
        pts=C.ObjectCollection.create()
        for u,z in [(1,.04),(.65,.56),(.32,1),(.1,.76),(.02,.37),(0,0),(.02,-.37),(.1,-.76),(.32,-1),(.65,-.56),(1,-.04)]:
            x=x1+(x2-x1)*u
            w=h+t*ordinate(u,z,options.get("camber",(0,0)))
            pt=point_mm(x,w,v) if fin else point_mm(x,v,w)
            loc=s.modelToSketchSpace(pt)
            require(abs(loc.z)<1e-5,'plane')
            pts.add(loc)
        f=s.sketchCurves.sketchFittedSplines.add(pts)
        s.sketchCurves.sketchLines.addByTwoPoints(f.endSketchPoint,f.startSketchPoint)
        require(s.profiles.count==1,name+' section count '+str(s.profiles.count))
        curves.append(f)
        inp.loftSections.add(s.profiles.item(0))
        s.isVisible=False
    if "bend" in options:
        bend(r,name,inp,curves,options["bend"])
    feature=lofts.add(inp)
    require(feature.healthState==F.FeatureHealthStates.HealthyFeatureHealthState,name+' loft')
    b=feature.bodies.item(0)
    b.name=name
    require(b.isSolid,'solid')
    if not fin:mirror(r,b,explicit)
    if "pattern" in options:pattern(r,b,options["pattern"])

def canopy(root,rows):
    profiles=[]
    for i,(x,y,top,bot) in enumerate(rows):
        pts=[point_mm(x,-y*math.cos(j*math.pi/8),bot+(top-bot)*math.sin(j*math.pi/8)) for j in range(9)]
        profiles.append(section(root,'Hood-'+str(i),pts))
    return patch(root,profiles,[],'Canopy')

def assemble(root,layout):
    from .airframe import foil_rows
    from .attachments import surface
    explicit="required" in layout
    mirror(root,root.bRepBodies.item(0),explicit)
    if 'canopy' in layout:canopy(root,layout['canopy'])
    for item in layout.get('foils',[]):
        foil(root,item['name'],foil_rows(item),item.get('vertical',False),item,explicit)
    for f in layout.get('features',[]):
        b=surface(root,f)
        if f.get('mirror'):mirror(root,b,True)
