from .fusion import C,F,xyz,section,longitudinal,patch,require,slice_points,verify_points,value
from .skin import save
from .join import stitch
import json,math,traceback,time

def health(d):
    d.computeAll()
    r=d.rootComponent
    return dict(bodies=r.bRepBodies.count, faults=[f.name for f in r.features if f.healthState!=F.FeatureHealthStates.HealthyFeatureHealthState],
        roles=[[f.loftSections.count,f.centerLineOrRails.count] for f in r.features.loftFeatures])


from .join import linked_points
from .split_metrics import evaluate_split
from copy import deepcopy

def build(d,j,a):
    r=d.rootComponent
    groups=[[],[]]
    names=j['profiles']
    vectors=a['vectors']={}
    a['contacts']={}
    a['handles']={}
    def curve(n,pts,israil=False):
        vectors[n]=pts
        return (longitudinal if israil else section)(r,n,xyz(pts))
    master=curve('Chine',[j['sections'][n][j['chine'][n]] for n in names],True)
    ridge=curve('Shoulder',[j['shoulder'][n] for n in names],True)
    for pos,n in enumerate(names):
        ids=j['ids'][n]
        row=j['sections'][n]
        pts=[row[i] for i in ids]
        c=ids.index(j['chine'][n])
        for i,points in enumerate((pts[:c+1],pts[c:])):
            if i and n in j['poles']:
                groups[i].append(control(r,j['poles'][n],master,ridge,n,pos))
                continue
            if i:
                q=j['shoulder'][n]
                index=next(m for m,p in enumerate(points) if p[2]>=q[2])
                points.insert(index,q)
                a['contacts'][n]=index
            sp=curve(n+str(i),points)
            groups[i].append(sp)
            sk=sp.parentSketch
            fp=sp.fitPoints
            gc=sk.geometricConstraints
            link=linked_points(sk,[master.fitPoints.item(pos)])[0]
            endpoint=fp.item(0 if i else fp.count-1)
            require(link.isReference and gc.addCoincident(endpoint,link),'linked')
            if i:
                guide=linked_points(sk,[ridge.fitPoints.item(pos)])[0]
                require(guide.isReference and gc.addCoincident(fp.item(index),guide),'shoulder link')
                fp.item(fp.count-1).isFixed=True
                handles=a['handles'][n]=[fp.count-1]+[points.index(row[u]) for u in j['horizontal'].get(n,[])]
                for u in handles:
                    handle=sp.activateTangentHandle(fp.item(u))
                    require((gc.addHorizontal if abs(sk.xDirection.y)>.99 else gc.addVertical)(handle),'handle')
                verify_points(sp,xyz(points))
    lower=curve('Lower',sorted([j['sections'][n][0] for n in names]+j['Lower']),True)
    roof=curve('Upper',sorted([j['sections'][n][-1] for n in names]+j['Upper']),True)
    rails=[[lower,master],[master,ridge,roof]]
    bodies=[]
    for i,profiles in enumerate(groups):
        bodies.append(patch(r,profiles,rails[i],'Strip'+str(i)))
    a['built']=health(d)
    require(not a['built']['faults'],'loft')
    return bodies

def strips(faces,x,res):
    sets=[]
    for f in faces:
        pts=slice_points(f,x,res)
        if pts[0].z>pts[-1].z:pts.reverse()
        sets.append((pts,f))
    sets.sort(key=lambda pair:pair[0][0].z)
    return sets

def seams(faces,xx):
    samples=[]
    for x in xx:
        parts=strips(faces,x,8)
        stats=[]
        for (one,f),(two,g) in zip(parts,parts[1:]):
            p,q=one[-1],two[0]
            n=value(f.evaluator.getNormalAtPoint(p))
            m=value(g.evaluator.getNormalAtPoint(q))
            angle=math.degrees(n.angleTo(m))
            stats.append([10*p.distanceTo(q),min(angle,180-angle),10*p.y,10*p.z])
        samples.append([x,stats])
    return samples

def inspect(d,j,a,edit):
    r=d.rootComponent
    meta=health(d)
    require(not meta['faults'] and meta['bodies']==1,str(meta))
    b=r.bRepBodies.item(0)
    faces=list(b.faces)
    meta['types']=[f.geometry.objectType for f in faces]
    meta['shared']=sum(e.faces.count==2 for e in b.edges)
    require(not b.isSolid and len(faces)==len(meta['roles']) and meta['shared']>=len(faces)-1,'topology')
    require(meta['roles']==a['built']['roles'],'roles')

    vectors=expected(j,a,edit)
    for n,pts in vectors.items():
        verify_points(spline(r,n),xyz(pts))
    def cut(x,res):
        parts=strips(faces,x,res)
        return [[p.y*10,p.z*10] for pts,f in parts for p in pts],[[10*pts[-1].y,10*pts[-1].z] for pts,f in parts[:-1]]

    meta['tangents']=[]
    meta['poles']={}
    meta['fixed']={}
    for pos,n in enumerate(j['profiles']):
        if n in j['poles']:
            cp=r.sketches.itemByName(n+'1').sketchCurves.sketchControlPointSplines.item(0)
            poles=meta['poles'][n]=[[v*10 for v in p.worldGeometry.asArray()] for p in cp.controlPoints]
            if not edit or edit['station']!=n or edit['target']=='fit':
                require(len(poles)==len(j['poles'][n]) and max(math.dist(u,v) for u,v in zip(poles,j['poles'][n]))<.0001,'changed poles')
            require(math.dist(poles[0],vectors['Chine'][pos])<.0001 and math.dist(poles[-1],j['sections'][n][-1])<.0001,'pole endpoints')
            p=xyz([vectors['Shoulder'][pos]])[0]
            ev=cp.worldGeometry.evaluator
            t=value(ev.getParameterAtPoint(p))
            require(value(ev.getPointAtParameter(t)).distanceTo(p)<.00001,'rail contact')
            pt,qt=poles[-2:]
            meta['tangents'].append(math.degrees(math.atan2(abs(pt[2]-qt[2]),abs(pt[1]-qt[1]))))
        else:
            sp=spline(r,n+'1')
            meta['fixed'][n]=[p.isFixed for p in sp.fitPoints]
            for u in a['handles'][n]:
                h=sp.getTangentHandle(sp.fitPoints.item(u))
                require(h,'missing handle')
                v=h.startSketchPoint.worldGeometry.vectorTo(h.endSketchPoint.worldGeometry)
                meta['tangents'].append(math.degrees(math.atan2(abs(v.z),abs(v.y))))
    meta['sections']={}
    meta['joints']={}
    for name,x in j['stations'].items():
        meta['sections'][name],meta['joints'][name]=cut(x,384)
    meta['checks']=[]
    meta['upper']=[]
    for x in j['check_x']:
        pts,_=cut(x,192)
        y,z=max(pts,key=lambda v:v[1])
        meta['upper'].append([x,pts[-1][1],z,y])
        meta['checks'].append([x,max(z for y,z in pts),min(z for y,z in pts),max(y for y,z in pts)])

    require(max(meta['tangents'])<.01,'tangent loss')
    if not edit:
        meta['extra']=[]
        for x,z in j['extra']:
            pts,_=cut(x,384)
            meta['extra'].append([x,z,max(t[1] for t in pts)-z])
        lo,hi=a['xx'][0],a['xx'][-1]
        top=strips(faces,lo,8)[-1][1]
        meta['grid']=[]
        for i in range(101):
            x=lo+(hi-lo)*i/100
            pts=slice_points(top,x,192)
            peak=max(pts,key=lambda p:p.z)
            center=min([pts[0],pts[-1]],key=lambda p:abs(p.y))
            require(abs(center.y)<.0001,'not centre')
            meta['grid'].append([x,10*center.z,10*peak.z,10*peak.y])
        meta['dense']=[]
        for x in j['dense']:
            pts=slice_points(top,x,512)
            if pts[0].z>pts[-1].z:pts.reverse()
            peak=max(pts,key=lambda p:p.z)
            meta['dense'].append([x,10*pts[-1].z,10*peak.z,10*peak.y])
    meta['seams']=seams(faces,a['xx'])
    return meta

def spline(r,n):
    return r.sketches.itemByName(n).sketchCurves.sketchFittedSplines.item(0)


def move(sp,idx,goal):
    p=sp.fitPoints.item(idx)
    t=sp.parentSketch.modelToSketchSpace(goal)
    ok=p.move(p.geometry.vectorTo(t))
    return dict(ok=bool(ok),residual=10*p.worldGeometry.distanceTo(goal))


def control(root,polys,master,ridge,n,pos):
    from .fusion import val
    x=polys[0][0]
    skpl=root.constructionPlanes.createInput()
    skpl.setByOffset(root.yZConstructionPlane,val(x/10))
    plane=root.constructionPlanes.add(skpl)
    plane.isLightBulbOn=False
    sk=root.sketches.add(plane)
    sk.name=n+'1'
    sp=sk.sketchCurves.sketchControlPointSplines.add([sk.modelToSketchSpace(pt) for pt in xyz(polys)],F.SplineDegrees.SplineDegreeThree)
    require(sp,'native control spline')
    gc=sk.geometricConstraints
    p,q=linked_points(sk,[master.fitPoints.item(pos),ridge.fitPoints.item(pos)])
    require(p.isReference and q.isReference and gc.addCoincident(sp.startSketchPoint,p),'link bottom')
    sp.endSketchPoint.isFixed=True
    require(gc.addCoincident(q,sp),'link shoulder')
    v,w=sp.controlPoints[-2:]
    require((gc.addHorizontalPoints if abs(sk.xDirection.y)>.99 else gc.addVerticalPoints)(v,w),'flat poles')

    sk.isVisible=False
    return sp

def locations(j,a,e):
    n=e['station']
    k=j['profiles'].index(n)
    if e['target']=='fit':
        i=e['index']
        key=n+str(int(i>j['chine'][n]))
        return [(key,a['vectors'][key].index(j['sections'][n][i]))]
    if e['target']=='chine':
        links=[('Chine',k),(n+'0',-1)]
        u=0
    else:
        links=[('Shoulder',k)]
        u=a['contacts'].get(n)
    if n not in j['poles']:links.append((n+'1',u))
    return links

def expected(j,a,e):
    v=deepcopy(a['vectors'])
    if e:
        for key,i in locations(j,a,e):
            # Split aliases before moving each reference independently.
            pt=v[key][i]=v[key][i].copy()
            pt['xyz'.index(e['axis'])]+=e['delta_mm']
    return v

def execute_split(out):
    app=C.Application.get()
    im=app.importManager
    j=json.loads((out/'job.json').read_text())
    lo,hi=min(j['stations'].values()),max(j['stations'].values())
    a=dict(version=app.version,ids=j['ids'],stage='build',xx=[lo+(hi-lo)*i/20 for i in range(21)],edits={})
    def record(name,v):
        (out/(name+'.json')).write_text(json.dumps(v,indent=2),encoding='utf8')
    def reopen(name):
        loaded=im.importToNewDocument(im.createFusionArchiveImportOptions(str(out/(name+'.f3d'))))
        require(loaded and loaded==app.activeDocument,'unexpected import')
        return loaded
    doc=None
    try:
        doc=app.documents.add(C.DocumentTypes.FusionDesignDocumentType)
        d=F.Design.cast(app.activeProduct)
        d.designType=F.DesignTypes.ParametricDesignType
        bodies=build(d,j,a)
        a['stage']='stitch'
        stitch(d.rootComponent,bodies)
        save(d,out,'skin')
        doc.close(False)
        doc=None
        for e in [None]+j['edits']:
            name='skin'
            result=a
            if e:
                name='edit_'+e['name']
                a['stage']='move '+name
                result=a['edits'][e['name']]={}
                doc=reopen('skin')
                d=F.Design.cast(app.activeProduct)
                key,i=locations(j,a,e)[0]
                goal=xyz([expected(j,a,e)[key][i]])[0]
                m=result['move']=move(spline(d.rootComponent,key),i,goal)
                require(m['ok'] and m['residual']<1e-5 and not health(d)['faults'],'edit failed')
                save(d,out,name)
                doc.close(False)
                doc=None
            a['stage']='inspect '+name
            doc=reopen(name)
            raw=inspect(F.Design.cast(app.activeProduct),j,a,e)
            record(name,raw)
            doc.close(False)
            doc=None
            result['metrics']=evaluate_split(j,raw,e)
            record('results',a)
        a['stage']='complete'
    except Exception:
        a['error']=traceback.format_exc()
        raise
    finally:
        record('results',a)
        if doc:doc.close(False)
