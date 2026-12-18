"""v7 Fusion execution. All edits use a fresh import of the verified base file."""
import adsk.core as C
import adsk.fusion as F
from . import peak,split,seam,surface_measure as surface,fusion as f
from .crown import assess,bounds,NAMES,replay
from .skin import save

def geometry(d,j):
    from .crown import needs_cut
    r=d.rootComponent
    b=r.bRepBodies.itemByName('Hull')
    span=max(j['xs'].values())-min(j['xs'].values())
    edge,=[e for e in b.edges if e.faces.count==1 and e.pointOnEdge.y>0 and
           abs(e.startVertex.geometry.x-e.endVertex.geometry.x)*10>.8*span]
    p=peak.measure(b,split.spline(r,'Chine'),j,edge)
    data=dict(peak=p,line=seam.sample(edge.evaluator,2048))
    if needs_cut(p,d.userParameters.itemByName(NAMES[0]).value*10):
        x=p['right']['x']
        sides=[max(abs(q.y*10) for q in f.slice_points(face,x,768)) for face in b.faces]
        f.require(len(sides)==2,'recut faces')
        data['cut']=dict(x=x,sides=sides)
    return data

def at(ev,x):
    ok,a,b=ev.getParameterExtents()
    def point(t):return f.value(ev.getPointAtParameter(t))
    if point(a).x>point(b).x:a,b=b,a
    for _ in range(40):
        m=(a+b)/2
        if point(m).x*10<x:a=m
        else:b=m
    p=point(m)
    f.require(abs(p.x*10-x)<.0001,'X coverage')
    return [v*10 for v in p.asArray()]

def values(d):
    return [d.userParameters.itemByName(n).value*10 for n in NAMES]

def section_at(b,x,count):
    curves=[]
    for face in b.faces:
        pts=f.slice_points(face,x,count)
        side=1 if face.pointOnFace.y>0 else -1
        row=[(side*p.y*10,p.z*10) for p in pts]
        if row[0][0]>row[-1][0]:row.reverse()
        curves.append((side,row))
    curves.sort(reverse=True)
    f.require([s for s,_ in curves]==[1,-1],'cut sides')
    step=min(q[0]-p[0] for _,line in curves for p,q in zip(line,line[1:]))
    z=[v for _,line in curves for y,v in line]
    return dict(x=x,count=count+1,minY=step,
                row=[max(y for y,v in line) for _,line in curves]+[min(z),max(z),
                     min(line[-1][1]-line[0][1] for _,line in curves)])

def inspect(d,j,goal,early):
    r=d.rootComponent
    i=j['ids'].index(j['apex'])
    x=j['xs'][j['apex']]
    xs=surface.grid(j)
    sp=split.spline(r,'Chine')
    p=sp.fitPoints.item(i)
    sec=split.spline(r,'Sec'+str(i))
    faults=[s.name for s in r.sketches if s.healthState!=0]
    h=dict(goal=goal,actual=values(d),faults=faults,anchor=[v*10 for v in p.worldGeometry.asArray()],
           length=sp.getTangentHandle(p).length*10)
    if early:
        f.require(r.bRepBodies.count==0,'rollback')
        ev=sec.worldGeometry.evaluator
        ok,a,b=ev.getParameterExtents()
        pts=f.value(ev.getPointsAtParameters([a]+[a+(b-a)*k/2048 for k in range(1,2048)]+[b]))
        if pts[0].y>pts[-1].y:pts.reverse()
        if any(q.y<=p.y for p,q in zip(pts,pts[1:])):return dict(h,failure='section')
        ev=sp.worldGeometry.evaluator
        try:h['line']=seam.sample(ev,2048)
        except ValueError as exc:
            if str(exc)=='nonmonotone':return dict(h,failure='axis')
            raise
        from .crown import directions
        if not directions(j,h['line'],goal[0]):return dict(h,failure='turn')
        h['maximum']=peak.peak(ev,x,1)
        h['rows']=surface.sketch(r,xs)
        return h
    health=split.health(d)
    faults.extend(health['faults'])
    b=r.bRepBodies.itemByName('Hull')
    if (health['bodies']!=2 or health['roles']!=[[len(j['ids']),3]] or faults or not b or
        b.faces.count!=2 or sum(e.faces.count==2 for e in b.edges)!=1):
        return dict(h,failure='health')
    h.update(geometry(d,j))
    h['crown']=seam.at(h['line'],x)
    h['section']=[v*10 for v in sec.fitPoints.item(sec.fitPoints.count-1).worldGeometry.asArray()]
    h['refs']=[]
    for name,axis in [('WidthY',1),('OuterZ',2)]:
        c=r.sketches.itemByName('Ref'+name).sketchCurves.item(0)
        h['refs'].append([bool(c.isReference),at(c.worldGeometry.evaluator,x)[axis]])
    wall=r.bRepBodies.itemByName('Witness')
    h['wall']=[at(e.evaluator,x)[2] for e in wall.edges if abs(e.startVertex.geometry.x-e.endVertex.geometry.x)*10>.8*(xs[-1]-xs[0])]
    h['rows']=surface.skin(r,xs)
    # End point of the moving section is a known candidate for a silhouette limit.
    from .crown import resolution
    h['cross']=section_at(b,x,resolution(j,goal))
    h['rows'][xs.index(x)]=h['cross']['row']
    return h

def run(out,j,raw):
    app=C.Application.get()
    im=app.importManager
    val=raw['validation']=dict(records=[])
    def opened(file):
        doc=im.importToNewDocument(im.createFusionArchiveImportOptions(str(out/file)))
        f.require(doc and app.activeDocument==doc,'import crest')
        return doc,F.Design.cast(app.activeProduct)
    def trial(goal,export=False):
        rec={}
        doc,d=opened('model.f3d')
        try:
            if goal is None:goal=values(d)
            rec['goal']=goal
            f.require(d.rootComponent.features.loftFeatures.item(0).timelineObject.rollTo(True),'rollback')
            for n,v in zip(NAMES,goal):
                param=d.userParameters.itemByName(n)
                if abs(param.value*10-v)>1e-7:param.value=v/10
            d.computeAll()
            rec['screen']=inspect(d,j,goal,True)
            base=val['records'][0] if val['records'] else rec
            verdict=assess(j,rec['screen'],base['screen'])
            if verdict=='accept':
                d.timeline.moveToEnd()
                d.computeAll()
                rec['direct']=inspect(d,j,goal,False)
                verdict=assess(j,rec['direct'],base['direct'])
            if export and verdict=='accept':
                label='candidate%03d'%len(val['records'])
                save(d,out,label)
                doc.close(False)
                doc=None
                doc,d=opened(label+'.f3d')
                d.computeAll()
                rec['reopen']=inspect(d,j,goal,False)
                f.require(assess(j,rec['reopen'],base['direct'])=='accept','reopen failed')
                rec['file']=label+'.f3d'
            rec['result']=verdict
            val['records'].append(rec)
            return verdict=='accept'
        finally:
            if doc:doc.close(False)
    f.require(trial(None),'initial crest rejected')
    for g in j['trials']:trial(g,True)
    val['ranges']=bounds(val['records'][0]['goal'],j['search'],trial)
    replay(j,val,out)

