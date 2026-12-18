"""Construct and verify a transition in a new or self-exported Fusion document."""
import json,math,traceback
from .fusion import C,F,xyz,section,longitudinal,patch,require,value,verify_points
from .join import linked_points,stitch
from .split import spline,health,strips,move
from .skin import save
from .transition_plan import master_rows,stages
from .boundary import sample,identify,borders
from .split import seams
from .fusion import explicit_path
from .audit import evaluate_stage
from .trim import attach,cut,setheight,rebind,inspect
from hashlib import sha256

def build(d,j):
    r=d.rootComponent
    rows=j['profiles']
    def rail(n,i):return longitudinal(r,n,xyz([row[i] for row in rows]))
    master=longitudinal(r,'Master',xyz(master_rows(j)))
    groups=[[],[]]
    for i,row in enumerate(rows):
        c=j['joint'][i]
        for g,pts in enumerate([row[:c+1],row[c:]]):
            sp=section(r,'P%d_%d'%(i,g),xyz(pts))
            groups[g].append(sp)
            sk=sp.parentSketch
            gc=sk.geometricConstraints
            fp=sp.fitPoints
            joint=fp.item(0 if g else c)
            link=linked_points(sk,[master.fitPoints.item(i)])[0]
            require(link.isReference and gc.addCoincident(joint,link),'joint link')
            last=fp.item(fp.count-1)
            if not g:fp.item(0).isFixed=True
            if g:
                last.isFixed=True
                h=sp.activateTangentHandle(last)
                require((gc.addHorizontal if abs(sk.xDirection.y)>.99 else gc.addVertical)(h),'top')
            if i in j['vertical']:
                h=sp.activateTangentHandle(joint)
                require((gc.addVertical if abs(sk.xDirection.y)>.99 else gc.addHorizontal)(h),'vertical')
            verify_points(sp,xyz(pts))
    lo,hi=rail('Keel',0),rail('Deck',-1)
    guides=[[lo,master],[master,hi]]
    bodies=[patch(r,s,gs,'Band'+str(g)) for g,(s,gs) in enumerate(zip(groups,guides))]
    if len(bodies)>1:stitch(r,bodies)

def add_follower(r,j):
    pts=[[x,y+j['outer_offset_mm'],z] for x,y,z in master_rows(j)]
    outer=longitudinal(r,'Outer',xyz(pts))
    lofts=r.features.loftFeatures
    inp=lofts.createInput(F.FeatureOperations.NewBodyFeatureOperation)
    inp.isSolid=False
    inp.loftSections.add(explicit_path([spline(r,'Master')]))
    inp.loftSections.add(explicit_path([outer]))
    f=lofts.add(inp)
    f.name='ReferenceStrip'
    f.bodies.item(0).name='Follower'

def measure(d,j,op,z,dy):
    if op=='trim':return inspect(d,j,z,dy)
    a=health(d)
    r=d.rootComponent
    master=spline(r,'Master')
    refs=xyz(master_rows(j))
    refs[j['edit_index']].y+=dy/10
    verify_points(master,refs)
    for i,(row,c) in enumerate(zip(j['profiles'],j['joint'])):
        pts=xyz(row)
        pts[c]=refs[i]
        for g,part in enumerate([pts[:c+1],pts[c:]]):
            verify_points(spline(r,'P%d_%d'%(i,g)),part)
    line=a['master']=sample(master.worldGeometry.evaluator)
    body,segments,a['boundary']=identify(list(r.bRepBodies),line)
    a['spans']=sorted(sorted([e.startVertex.geometry.x*10,e.endVertex.geometry.x*10]) for e in segments)
    x0,x1=line[0][0],line[-1][0]
    if op=='follow':
        child,=[b for b in r.bRepBodies if b!=body]
        require(not child.isSolid,'closed follower')
        a['inner'],a['outer']=borders(child,x1,x0)
        a['guide']=sample(spline(r,'Outer').worldGeometry.evaluator)
        verify_points(spline(r,'Outer'),xyz([[x,y+j['outer_offset_mm'],z] for x,y,z in master_rows(j)]))
    else:
        faces=list(body.faces)
        a['types']=[f.geometry.objectType for f in faces]
        xx=sorted(set([x0+(x1-x0)*i/128 for i in range(129)]+[row[0][0] for row in j['profiles']]))
        a['seams']=seams(faces,xx)
        a['cuts']=[]
        for i in range(33):
            x=x0+(x1-x0)*i/32
            a['cuts'].append([[p.y*10,p.z*10] for row,f in strips(faces,x,256) for p in row])
    return a


def execute_transition(out):
    app=C.Application.get()
    im=app.importManager
    j=json.loads((out/'job.json').read_text())
    result=dict(version=app.version,ids=j['ids'],stage='input',steps={})
    doc=None
    def record():
        (out/'results.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    def reopen(name):
        loaded=im.importToNewDocument(im.createFusionArchiveImportOptions(str(out/(name+'.f3d'))))
        require(loaded and loaded==app.activeDocument,'import')
        return loaded
    repaired=[]
    try:
        for name,src,op,z,dy in stages(j):
            result['stage']=name
            step=result['steps'][name]={}
            doc=reopen(src) if src else app.documents.add(C.DocumentTypes.FusionDesignDocumentType)
            d=F.Design.cast(app.activeProduct)
            r=d.rootComponent
            if not src:
                d.designType=F.DesignTypes.ParametricDesignType
                build(d,j)
            elif dy or name=='follow_back':
                idx=j['edit_index']
                goal=xyz(master_rows(j))[idx]
                goal.y+=dy/10
                m=step['move']=move(spline(r,'Master'),idx,goal)
                require(m['ok'] and m['residual']<1e-5,'move')
            elif name=='follower':add_follower(r,j)
            elif name=='trim':
                cut(d,j,z)
                attach(r,z,j)
            else:setheight(r,z)
            for attempt in range(2):
                raw={'live':measure(d,j,op,z,dy)}
                live=evaluate_stage(j,op,z,raw['live'])
                failed=not live['passed']
                tag='failed' if failed else 'final'
                stem=name+('_failed' if failed else '')
                require(not (out/(stem+'.f3d')).exists(),'repeated failure')
                meta=step[tag]=dict(live=live)
                save(d,out,stem)
                doc.close(False)
                doc=None
                doc=reopen(stem)
                d=F.Design.cast(app.activeProduct)
                raw['reopen']=measure(d,j,op,z,dy)
                (out/(stem+'.json')).write_text(json.dumps(raw,allow_nan=False),encoding='utf8')
                for ext in ('.f3d','.json'):
                    meta[ext]=sha256((out/(stem+ext)).read_bytes()).hexdigest()
                meta['reopen']=evaluate_stage(j,op,z,raw['reopen'])
                record()
                require(meta['reopen']['passed']==live['passed'],'reopen changed verdict')
                if not failed:break
                require(not attempt and name.startswith('cut_') and not live.get('unmeasured'),'audit failed')
                trace=step['repair']={}
                rebind(d,trace,j,z)
                repaired.append(name)
            doc.close(False)
            doc=None
        result.update(stage='complete',metrics=dict(verified=len(result['steps']),repaired=repaired))
    except Exception:
        result['error']=traceback.format_exc()
        raise
    finally:
        record()
        if doc:doc.close(False)
