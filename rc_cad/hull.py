"""Parametric three-rail half skin with post-stitch dependent geometry."""
import json
import traceback
import time
import adsk.core as C
import adsk.fusion as F
from . import fusion as f, split, join
from .references import plane as station_plane
from .skin import save
from . import seam as roles, screen
from .hull_metrics import evaluate_hull

PARAMS = ['KeelLift','ChineWidth','ChineLift']


def execute_hull(out):
    app=C.Application.get()
    j=json.loads((out/'job.json').read_text())
    dest=out
    screened=j.get('version') in (6,7)
    crest=j.get('version')==7
    index=j['station']
    outer_index=j['chine'][index]
    start=time.perf_counter()
    def longitudinal(edge):
        a,b=edge.startVertex.geometry,edge.endVertex.geometry
        return abs(abs(a.x-b.x)*10-(max(j['xs'].values())-min(j['xs'].values())))<1e-4

    def params(d):
        for n in PARAMS:
            d.userParameters.add(n,f.val(0),'mm','Station '+j['edit']+' delta')
    def drive(p,x,z):
        sk=p.parentSketch
        pos=p.geometry
        for horiz,expr,v in [(True,z,pos.x),(False,x,pos.y)]:
            if expr is None:continue
            orient=F.DimensionOrientations.HorizontalDimensionOrientation if horiz else F.DimensionOrientations.VerticalDimensionOrientation
            a=sk.sketchDimensions.addDistanceDimension(sk.originPoint,p,orient,C.Point3D.create(pos.x-.3,pos.y+.5,0))
            a.parameter.expression=('%.12f mm'%abs(v*10))+' + '+expr
    def rail(r,name,arr,idx):
        plane=station_plane(r,j['xs'][j['edit']])
        sk=r.sketches.add(plane)
        sk.name=name
        oc=C.ObjectCollection.create()
        for pt in f.xyz(arr):oc.add(sk.modelToSketchSpace(pt))
        sp=sk.sketchCurves.sketchFittedSplines.add(oc)
        sk.isVisible=False
        p=sp.fitPoints.item(idx)
        if name=='Keel':drive(p,None,'KeelLift')
        elif name=='Chine':drive(p,'ChineWidth','ChineLift')
        if crest and name=='Chine':
            from . import peak
            peak.constrain(sp,j)
        return sp
    def mirror(r):
        obj=C.ObjectCollection.create()
        obj.add(r.bRepBodies.item(0))
        ms=r.features.mirrorFeatures
        mi=ms.createInput(obj,r.xZConstructionPlane)
        mi.isCombine=False
        ms.add(mi)
    def measure(d,stations,count):
        h=split.health(d)
        r=d.rootComponent
        bodies=list(r.bRepBodies)
        h['faces']=[b.faces.count for b in bodies]
        h['shared']=[e.length*10 for b in bodies for e in b.edges if e.faces.count==2]
        h['lumps']=[b.lumps.count for b in bodies]
        h['cuts']={}
        for b in bodies:
            for face in b.faces:
                side='R' if face.pointOnFace.y>0 else 'L'
                h['cuts'][side]={n:[[q.y*10,q.z*10] for q in f.slice_points(face,j['xs'][n],count)] for n in stations}
        return h
    def write(p,a):p.write_text(json.dumps(a))
    def linked(r,probe=False):
        arr=j['profiles']
        mid=j['middle']
        keel=rail(r,'Keel',[a[0] for a in arr],index)
        spine=rail(r,'Middle',[a[i] for a,i in zip(arr,mid)],index)
        chine=rail(r,'Chine',sorted([a[-1] for a in arr]+j['extra']),outer_index)
        profiles=[]
        for n,row in enumerate(arr):
            sp=f.section(r,'Sec'+str(n),f.xyz(row))
            sk=sp.parentSketch
            for i,curve,b in [(0,keel,n),(mid[n],spine,n),(len(row)-1,chine,j['chine'][n])]:
                p=join.linked_points(sk,[curve.fitPoints.item(b)])[0]
                f.require(sk.geometricConstraints.addCoincident(sp.fitPoints.item(i),p),'link')
            if n==index:
                lo,hi=j['fade']
                for i,(_,y,z) in enumerate(row[1:mid[n]],1):
                    if y>=hi:break
                    w=min(1,(hi-y)/(hi-lo))
                    drive(sp.fitPoints.item(i),'0 mm','%.10f * KeelLift'%w)
            profiles.append(sp)
        if probe:return profiles,[keel,spine,chine]
        f.patch(r,profiles,[keel,spine,chine],'Skin')
        mirror(r)
        b=join.stitch(r,list(r.bRepBodies),j["stitch"])
        b.name='Hull'
    def follow(r):
        b=r.bRepBodies.itemByName('Hull')
        shared=[e for e in b.edges if e.faces.count==2]
        outer=[e for e in b.edges if e.faces.count==1 and longitudinal(e) and e.pointOnEdge.y>0]
        if screened:
            guide=split.spline(r,'Keel')
            roles.identify(list(r.bRepBodies),roles.sample(guide.worldGeometry.evaluator,2048))
            shared=[guide]
        f.require(len(shared)==1 and len(outer)==1,'edge counts '+str([len(shared),len(outer)]))
        for name,edge,plane in [('KeelZ',shared[0],r.xZConstructionPlane),('WidthY',outer[0],r.xYConstructionPlane),('OuterZ',outer[0],r.xZConstructionPlane)]:
            sk=r.sketches.add(plane)
            sk.name='Ref'+name
            a=sk.project2([edge],True)
            f.require(len(a)==1 and a[0].isReference,'projection')
            sk.isVisible=False
        ext=r.features.extrudeFeatures
        inp=ext.createInput(r.features.createPath(a[0],False),F.FeatureOperations.NewBodyFeatureOperation)
        inp.isSolid=False
        inp.setOneSideExtent(F.DistanceExtentDefinition.create(f.val(.2)),F.ExtentDirections.PositiveExtentDirection)
        ft=ext.add(inp)
        ft.name='ChineWitness'
        ft.bodies.item(0).name='Witness'
        ft.bodies.item(0).isLightBulbOn=False
    def sample(ev,x):
        ok,lo,hi=ev.getParameterExtents()
        def pt(t):return f.value(ev.getPointAtParameter(t))
        if pt(lo).x>pt(hi).x:lo,hi=hi,lo
        for _ in range(38):
            mid=(lo+hi)/2
            p=pt(mid)
            if p.x*10<x:lo=mid
            else:hi=mid
        f.require(abs(p.x*10-x)<.0001,'station not found')
        return [v*10 for v in p.asArray()]
    def edges(r):
        b=r.bRepBodies.itemByName('Hull')
        seam=[e for e in b.edges if e.faces.count==2]
        chain=[e for e in b.edges if e.faces.count==1 and longitudinal(e) and e.pointOnEdge.y>0]
        if screened:
            guide=split.spline(r,'Keel')
            body,seam,_,_,_=roles.identify(list(r.bRepBodies),roles.sample(guide.worldGeometry.evaluator,2048))
            f.require(body==b,'wrong hull')
        return seam,chain
    def inspect(d,tokens):
        h=split.health(d)
        r=d.rootComponent
        x=j['xs'][j['edit']]
        seam,chain=edges(r)
        b=r.bRepBodies.itemByName('Hull')
        h.update(faces=b.faces.count,seams=len(seam),chains=len(chain))
        h['tokens']=[len(ts)==len(seq) and all(list(d.findEntityByToken(t))==[e]
                     for t,e in zip(ts,seq)) for ts,seq in zip(tokens,[seam,chain])]
        h['actual']=[sample(e.evaluator,x) for e in [seam[0],chain[0]]] if len(seam)==len(chain)==1 else []
        if screened:
            guide=split.spline(r,'Keel')
            shared=[roles.sample(e.evaluator,1024) for e in seam]
            line=roles.flatten(shared)
            keel=r.sketches.itemByName('RefKeelZ').sketchCurves.item(0)
            h['seam_error']=roles.compare(line,roles.sample(guide.worldGeometry.evaluator,2048))
            h['projected_error']=roles.compare(line,roles.sample(keel.worldGeometry.evaluator,2048))
            h['ranges']=[[q[0][0],q[-1][0]] for q in shared]
            h['actual']=[roles.at(line,x),sample(chain[0].evaluator,x)]
            h['sketch_faults']=[sk.name for sk in r.sketches if sk.healthState!=0]
        h['refs']=[]
        for n,a in [('KeelZ',2),('WidthY',1),('OuterZ',2)]:
            sk=r.sketches.itemByName('Ref'+n)
            f.require(sk.sketchCurves.count==1,'ambiguous projection '+n)
            sp=sk.sketchCurves.item(0)
            h['refs'].append([sp.isReference,sample(sp.worldGeometry.evaluator,x)[a]])
        w=r.bRepBodies.itemByName('Witness')
        h['witness']=[sample(e.evaluator,x)[2] for e in w.edges if longitudinal(e)]
        h['ctrl']=[list(v*10 for v in split.spline(r,n).fitPoints.item(i).worldGeometry.asArray()) for n,i in [('Keel',index),('Chine',outer_index)]]
        h['section']=[[v*10 for v in p.worldGeometry.asArray()] for p in split.spline(r,'Sec'+str(index)).fitPoints]
        h['cuts']={('R' if face.pointOnFace.y>0 else 'L'):[[q.y*10,q.z*10] for q in f.slice_points(face,x,384)] for face in b.faces}
        return h
    def setparam(d,v):
        for name,value in zip(PARAMS,v):
            p=d.userParameters.itemByName(name)
            if abs(p.value*10-value)>1e-8:p.expression=str(value)+' mm'
        d.computeAll()
    def near(d):
        # Examine transverse Y increments close to the centre, on both actual face evaluators.
        result=[]
        for face in d.rootComponent.bRepBodies.itemByName("Hull").faces:
            ev=face.evaluator
            rng=ev.parametricRange()
            a,b=rng.minPoint,rng.maxPoint
            def uv(u,v):return C.Point2D.create(a.x+u*(b.x-a.x),a.y+v*(b.y-a.y))
            p,q,h=f.value(ev.getPointsAtParameters([uv(0,0),uv(1,0),uv(0,1)]))
            axial=abs(q.x-p.x)>abs(h.x-p.x)
            rev=abs(p.y)>abs((h if axial else q).y)
            def at(t,w):
                u=1-w if rev else w
                return uv(t,u) if axial else uv(u,t)
            side=1 if face.pointOnFace.y>0 else -1
            pts=f.value(ev.getPointsAtParameters([at(i/100,u) for i in range(101) for u in [0,.0001,.0002,.0005,.001,.002,.004,.008,.016,.032,.064,.125]]))
            ys=[q.y*10*side for q in pts]
            result.append(dict(minY=min(ys),minStep=min(y-x for i,(x,y) in enumerate(zip(ys,ys[1:])) if i%12!=11),maxSeam=max(map(abs,ys[::12]))))
        return result

    def review(d,dest,step,tokens):
        r=d.rootComponent
        h=inspect(d,tokens)
        h['near']=near(d)
        if crest:
            from . import crest_run
            h['crest']=crest_run.geometry(d,j)
        ev=split.spline(r,'Chine').worldGeometry.evaluator
        ok,lo,hi=ev.getParameterExtents()
        pts=f.value(ev.getPointsAtParameters([lo+(hi-lo)*i/1000 for i in range(1001)]))
        h['maxY']=max(p.y*10 for p in pts)
        h['back']=sum(a.y>b.y for a,b in zip(pts,pts[1:]))
        if step=='base':
            import adsk
            vp=app.activeViewport
            cam=vp.camera
            cam.cameraType=C.CameraTypes.OrthographicCameraType
            cam.isSmoothTransition=False
            cam.target=C.Point3D.create(j['xs'][j['edit']]/10,0,1)
            cam.eye=C.Point3D.create(cam.target.x-14,10,-16)
            cam.upVector=C.Vector3D.create(0,0,1)
            cam.isFitView=True
            vp.camera=cam
            vp.fit()
            vp.refresh()
            adsk.doEvents()
            h['saved']=vp.saveAsImageFile(str(dest/'view.png'),1100,640)
        return h

    def sample_sketch(sp):
        ev=sp.worldGeometry.evaluator
        ok,a,b=ev.getParameterExtents()
        f.require(ok and b>a,'sketch interval')
        pts=f.value(ev.getPointsAtParameters([a]+[a+(b-a)*i/2048 for i in range(1,2048)]+[b]))
        return [[p.x*10,p.y*10,p.z*10] for p in pts]

    def probe():
        test=app.documents.add(C.DocumentTypes.FusionDesignDocumentType)
        try:
            design=F.Design.cast(app.activeProduct)
            design.designType=F.DesignTypes.ParametricDesignType
            params(design)
            profiles,rails=linked(design.rootComponent,True)
            record={}
            for key in ('base','negative','combo'):
                setparam(design,j['commands'][key])
                f.require(all(s.healthState==0 for s in design.rootComponent.sketches),'sketch health')
                record[key]=screen.measure(j,[sample_sketch(s) for s in profiles],
                                           [sample_sketch(s) for s in rails],key=='base')
                if crest:record[key]['points']=sample_sketch(rails[-1])
            return record
        finally:test.close(False)

    res=dict(version=app.version,ids=j['ids'],stage='build')
    raw=dict(edits={})
    doc=None
    try:
        if screened:
            res['stage']='screen'
            nominal=j
            records=raw['screen']=[]
            records.append(probe())
            if not screen.passed(j,records[0]) and j['adjust'] is not None:
                j=screen.shifted(nominal,-.2)
                records.append(probe())
                if not screen.passed(j,records[1]):
                    dz=screen.bracket(*(r['base']['residual'] for r in records))
                    j=screen.shifted(nominal,dz)
                    records.append(probe())
            if crest:
                from .crown import sketch_ok
                f.require(sketch_ok(j,records[0]),'crest preflight failed')
            else:j=screen.selected(nominal,records)
            raw['selected']=j
            res['stage']='build'
        doc=app.documents.add(C.DocumentTypes.FusionDesignDocumentType)
        d=F.Design.cast(app.activeProduct)
        d.designType=F.DesignTypes.ParametricDesignType
        params(d)
        linked(d.rootComponent)
        d.computeAll()
        raw['joined']=measure(d,j['xs'],768)
        follow(d.rootComponent)
        save(d,dest,'model')
        res['build_s']=time.perf_counter()-start
        doc.close(False)
        doc=None
        for file in ('model','combined'):
            res['stage']='import '+file
            im=app.importManager
            doc=im.importToNewDocument(im.createFusionArchiveImportOptions(str(dest/(file+'.f3d'))))
            f.require(doc and doc==app.activeDocument,'import')
            d=F.Design.cast(app.activeProduct)
            d.computeAll()
            pair=edges(d.rootComponent)
            f.require((screened and len(pair[1])==1) or all(len(v)==1 for v in pair),'ambiguous imported boundary')
            tokens=[[e.entityToken for e in seq] for seq in pair]
            for step,v in j['commands'].items():
                if (step in ('reopen','restore')) != (file=='combined'):continue
                res['stage']=step
                if step not in ('base','reopen'):setparam(d,v)
                h=raw['edits'][step]=review(d,dest,step,tokens)
                h['params']=[d.userParameters.itemByName(n).value*10 for n in PARAMS]
                if step=='combo':save(d,dest,'combined')
            doc.close(False)
            doc=None
        res['stage']='audit'
        res['metrics']=evaluate_hull(j,raw)
        if crest:
            from . import crest_run
            res['stage']='crest'
            crest_run.run(out,j,raw)
        res['stage']='complete'
    except Exception:
        res['error']=traceback.format_exc()
        raise
    finally:
        res['seconds']=time.perf_counter()-start
        write(dest/'raw.json',raw)
        write(dest/'results.json',res)
        if doc:doc.close(False)

