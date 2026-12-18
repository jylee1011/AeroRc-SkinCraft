"""Run a frozen v4 job, reopening each source in isolation."""
import json,traceback,math
from .fusion import C,F,P,V,require,value
from .split import health,spline
from .skin import save
from .boundary import edges,order,sample,error
from .trim import named,sections,split_end,trim
from .references import inventory,extent
from .complex_skin import change
from .complex_plan import bounds,stages,evaluate_complex
from .plan import prepare


def seam(parts,x):
    e=next(p[-1] for p in parts if p[0]-1e-6<=x<=p[1]+1e-6)
    ev=e.evaluator
    ok,a,b=ev.getParameterExtents()
    require(ok,'range')
    if value(ev.getPointAtParameter(a)).x>value(ev.getPointAtParameter(b)).x:a,b=b,a
    for _ in range(27):
        t=(a+b)/2
        p=value(ev.getPointAtParameter(t))
        if p.x<x/10:a=t
        else:b=t
    require(abs(p.x*10-x)<.00001,'station')
    n=[value(f.evaluator.getNormalAtPoint(p)) for f in e.faces]
    return [p.y*10,p.z*10,math.degrees(n[0].angleTo(n[1])),n[0].y,n[1].y]

def ray(r,x,z):
    pts=C.ObjectCollection.create()
    r.findBRepUsingRay(P(x/10,12,z/10),V(0,-1,0),F.BRepEntityTypes.BRepFaceEntityType,.00001,False,pts)
    return max((p.y*10 for p in pts),default=None)

def measure(d,j,key,a):
    r=d.rootComponent
    a.update(health(d))
    bodies=list(r.bRepBodies)
    a['faces']=[extent(f) for b in bodies for f in b.faces]
    a['solid']=any(b.isSolid or b.lumps.count!=1 for b in bodies)
    a['normals']=[value(f.evaluator.getNormalAtPoint(f.pointOnFace)).y for b in bodies for f in b.faces]
    c=j['checks']
    a['widths']=[[ray(r,x,h) for h in c['levels']] for x in c['xs']]
    if key=='skin':return
    (lo,x,y,hi),z,top=bounds(j,key)
    guide=spline(r,'Outer')
    a['outer']=[[10*v for v in p.worldGeometry.asArray()] for p in guide.fitPoints]
    if key=='trim':
        line=trim(named(r,'Skin'),z,hi,lo)[1]
        upper=sample(guide.worldGeometry.evaluator)
        ends=[]
        gaps=[]
        for name,l,h in [('BandFront',lo,x),('BandRear',x,hi)]:
            b=named(r,name)
            u,v=sorted(sections(b,l,h),key=lambda q:q[0][2])
            gaps.extend([error(line,u),error(upper,v)])
            ends.append(split_end(b,x))
        p,q=ends
        a['gap']=max(*gaps,error(p,q),error(q,p))
        return
    t,a['references']=inventory(d)
    a['coords']=[t[n].geometry.origin.x*10 for n in ('band','panel')]
    a['outputs']={n:[extent(f) for f in t[n].faces] for n in ('restore','rear')}
    b=bodies[0]
    parts=order([p for p in edges(b,True) if all(abs(v.geometry.z*10-z)<.001 for v in p[2:4])],hi,lo)
    a['seam']=[seam(parts,u) for u in c['xs']]
    a['lines']=[]
    for station in (x,y):
        pool=[e for e in b.edges if e.faces.count==2 and
              all(abs(v.geometry.x*10-station)<.001 for v in [e.startVertex,e.endVertex])]
        require(len(pool)==1,'shared edge')
        ev=pool[0].evaluator
        ok,l,h=ev.getParameterExtents()
        require(ok,'range')
        row=[[v*10 for v in value(ev.getPointAtParameter(l+(h-l)*i/64)).asArray()] for i in range(65)]
        a['lines'].append(sorted(row,key=lambda p:p[2]))


def execute_complex(out):
    app=C.Application.get()
    im=app.importManager
    j=prepare(json.loads((out/'input.json').read_text(encoding='utf-8-sig')))
    result=dict(version=app.version,ids=j['ids'],metrics={})
    def load(name):
        doc=im.importToNewDocument(im.createFusionArchiveImportOptions(str(out/(name+'.f3d'))))
        require(doc and doc==app.activeDocument,'import')
        return doc
    def record(name,data):
        (out/(name+'.json')).write_text(json.dumps(data),encoding='utf8')
    for key,source in stages(j):
        doc=None
        a={}
        try:
            result['stage']=key
            doc=load(source) if source else app.documents.add(C.DocumentTypes.FusionDesignDocumentType)
            d=F.Design.cast(app.activeProduct)
            if not source:d.designType=F.DesignTypes.ParametricDesignType
            change(d,j,key,a)
            a['before']=health(d)
            save(d,out,key)
            doc.close(False)
            doc=None
            doc=load(key)
            measure(F.Design.cast(app.activeProduct),j,key,a)
            record(key,a)
            result['metrics'][key]=evaluate_complex(j,key,a,out)
            record('results',result)
        except Exception:
            result['error']=traceback.format_exc()
            record(key,a)
            record('results',result)
            raise
        finally:
            if doc:doc.close(False)
    result['stage']='complete'
    record('results',result)
