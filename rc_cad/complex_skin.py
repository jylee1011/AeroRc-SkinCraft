"""Feature-guided open skins and horizontal replacement bands. Native Fusion only."""
import math
from .fusion import F,P,xyz,section,longitudinal,patch,verify_points,require,explicit_path,condition
from .join import linked_points,stitch,split_pair
from .trim import trim,named,setheight
from .split import spline,move,health
from .references import tag,inventory,split_face,plane,repair,extent
from .complex_plan import bounds,band_faces


def build(d,j):
    r=d.rootComponent
    require(r.bRepBodies.count==0,'empty component required')
    rows,ids=j['rows'],j['ids']
    names=['Bottom']+['Rail'+str(i) for i in ids[1:-1]]+['Outer']
    rails=[longitudinal(r,n,xyz([row[i] for row in rows])) for n,i in zip(names,ids)]
    linked=j['mode']=='linked'
    cuts=[ids[0],ids[-1]] if linked else ids
    groups=[[] for _ in cuts[1:]]
    for i,row in enumerate(rows):
        for g,(a,b) in enumerate(zip(cuts,cuts[1:])):
            pts=xyz(row[a:b+1])
            sp=section(r,'s%d_%d'%(i,g),pts)
            groups[g].append(sp)
            sk=sp.parentSketch
            for u,v in (enumerate(ids) if linked else [(g,0),(g+1,b-a)]):
                q=linked_points(sk,[rails[u].fitPoints.item(i)])[0]
                require(q.isReference and sk.geometricConstraints.addCoincident(sp.fitPoints.item(v),q),'rail contact')
            verify_points(sp,pts)
    bodies=[patch(r,group,rails if linked else rails[g:g+2],'Strip'+str(g)) for g,group in enumerate(groups)]
    if len(bodies)>1:stitch(r,bodies)


def replace_band(d,j):
    r=d.rootComponent
    (lo,x,_,hi),z,top=bounds(j,'trim')
    mid=j['band']['middle']
    def path(name,h):
        parts,_=trim(named(r,name),h,hi,lo)
        return explicit_path([p[-1] for p in parts])
    _,offcut=split_pair(r,r.bRepBodies.item(0),'z',z,['Skin','Offcut'])
    r.constructionPlanes.item(r.constructionPlanes.count-1).name='TrimHeight'
    split_pair(r,offcut,'z',mid,['Support','Cap'])
    d.computeAll()
    lofts=r.features.loftFeatures
    inp=lofts.createInput(F.FeatureOperations.NewBodyFeatureOperation)
    inp.isSolid=False
    inp.loftSections.add(explicit_path([spline(r,'Outer')]))
    inp.loftSections.add(path('Cap',mid))
    condition(inp.loftSections.add(path('Skin',z)),1,1.)
    f=lofts.add(inp)
    f.name='TrimBand'
    f.bodies.item(0).name='Bridge'
    for name in ('Support','Cap'):require(r.features.removeFeatures.add(named(r,name)),name)
    split_pair(r,named(r,'Bridge'),'x',x,['BandFront','BandRear'])
    tag(r.constructionPlanes.item(r.constructionPlanes.count-1),'band')
    fs=r.features.splitBodyFeatures
    tag(fs.item(fs.count-1),'split')


def join_panel(d,j):
    r=d.rootComponent
    (lo,x,y,hi),z,top=bounds(j,'joined')
    b=stitch(r,[named(r,n) for n in ('Skin','BandFront','BandRear')])
    b.name='Joined'
    p=plane(r,y)
    p.name='PanelStation'
    tag(p,'panel')
    # Restore only a genuinely merged strip. Never split an unknown face.
    require(any(band_faces(extent(f),lo,hi,z,top) for f in b.faces),'unexpected stitch topology')
    repair(d,j,'chain')


def change(d,j,key,a):
    r=d.rootComponent
    if key=='skin':return build(d,j)
    if key=='trim':return replace_band(d,j)
    if key=='joined':return join_panel(d,j)
    t,diag=inventory(d)
    require(diag['action']=='healthy','source references')
    if key=='height':setheight(r,j['edit']['z'])
    elif key=='outer':
        e=j['edit']
        i=e['point']
        x,y,h=j['rows'][i][-1]
        require(move(spline(r,'Outer'),i,P(x/10,(y+e['dy'])/10,h/10))['residual']<1e-5,'edit blocked')
    elif key in ('local','chain','retarget'):
        require(j['exercise'],'fixture only')
        require(t['restore' if key=='chain' else 'rear'].deleteMe(),'delete')
        d.computeAll()
        if key=='retarget':
            (_,x,y,hi),z,top=bounds(j,key)
            split_face(r,'rear',plane(r,y),x,hi,z,top)
        a['damage_faces']=r.bRepBodies.item(0).faces.count
        a['damage']=repair(d,j,key)
    else:
        (_,x,y,_),_,_=bounds(j,key)
        for label,target in [('band',x),('panel',y)]:
            off=t[label].definition.offset
            off.value=math.copysign(target/10,off.value)

