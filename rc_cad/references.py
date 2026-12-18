"""Read-only inspection and explicit repair of two successive plane splits."""
from .fusion import C,F,require,val
from .complex_plan import bounds, classify, band_faces
from .split import health

GROUP='rc_cad.T16'  # Preserve roles registered on existing designs.
LINKS={'split':'band','restore':'band','rear':'panel'}


def tag(obj,label):
    require(obj.attributes.add(GROUP,'role',label),'role attribute')


def role(obj):
    attr=obj.attributes.itemByName(GROUP,'role')
    return attr.value if attr else None


def tool(d,f):
    marker=d.timeline.markerPosition
    try:
        require(f.timelineObject.rollTo(True),'tool rollback')
        t=f.splittingTool
        if isinstance(t,C.ObjectCollection):
            require(t.count==1,'multiple tools')
            t=t.item(0)
        require(t and t.objectType==F.ConstructionPlane.classType(),'expected plane')
        return t
    finally:
        d.timeline.markerPosition=marker


def inventory(d):
    r=d.rootComponent
    pools={'band':r.constructionPlanes,'panel':r.constructionPlanes,
           'split':r.features.splitBodyFeatures,'restore':r.features.splitFaceFeatures,
           'rear':r.features.splitFaceFeatures}
    refs={}
    counts={}
    for label,pool in pools.items():
        items=[o for o in pool if role(o)==label]
        counts[label]=len(items)
        if len(items)==1:refs[label]=items[0]
    matches={f:tool(d,refs[f])==refs[p] for f,p in LINKS.items() if f in refs and p in refs}
    return refs,dict(counts=counts,matches=matches,action=classify(counts,matches))


def extent(face):
    return sorted([[round(v.geometry.x*10,6),round(v.geometry.z*10,6)] for v in face.vertices])


def plane(r,x):
    pi=r.constructionPlanes.createInput()
    pi.setByOffset(r.yZConstructionPlane,val(x*r.yZConstructionPlane.geometry.normal.x/10))
    p=r.constructionPlanes.add(pi)
    p.isLightBulbOn=False
    return p


def split_face(r,label,p,lo,hi,z,top):
    faces=[f for f in r.bRepBodies.item(0).faces if band_faces(extent(f),lo,hi,z,top)]
    require(len(faces)==1,'ambiguous band face')
    col=C.ObjectCollection.create()
    col.add(faces[0])
    fs=r.features.splitFaceFeatures
    f=fs.add(fs.createInput(col,p,True))
    f.name={'restore':'RestoreBand','rear':'RearPanel'}[label]
    tag(f,label)
    return f


def repair(d,j,expected,key='joined'):
    """Only repair an explicitly selected diagnosis on a verified working copy."""
    r=d.rootComponent
    require(d.timeline.markerPosition==d.timeline.count and r.bRepBodies.count==1,'history end / body')
    t,diag=inventory(d)
    action=diag['action']
    require(action==expected and action in ('local','chain','retarget'),'rejected repair '+action)
    (lo,x,y,hi),z,top=bounds(j,key)
    for label,station in [('band',x),('panel',y)]:
        g=t[label].geometry
        require(abs(g.normal.x)>.999999 and abs(g.origin.x*10-station)<.001,'plane intent')
    if action=='retarget':
        f=t['rear']
        try:
            require(f.timelineObject.rollTo(True),'retarget rollback')
            require(f.setSplittingTool(t['panel'],True),'retarget')
        finally:d.timeline.moveToEnd()
    else:
        if action=='chain':split_face(r,'restore',t['band'],lo,hi,z,top)
        split_face(r,'rear',t['panel'],x,hi,z,top)
    require(not health(d)['faults'] and inventory(d)[1]['action']=='healthy','repair failed')
    return diag

