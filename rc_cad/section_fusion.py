"""Fusion adapter for translating parallel sketch sections on an archive copy."""
import json
import re
import traceback
from .fusion import C,F
from . import section_roles as roles
from .section_plan import anchors, plan, issues, require
from .skin import save


def sample(root,body,sketch,axis,mirror):
    curves=[]
    for curve in sketch.sketchCurves:
        if curve.isConstruction:
            continue
        ev=curve.worldGeometry.evaluator
        ok,a,b=ev.getParameterExtents()
        require(ok and a<b,'curve domain')
        points=[]
        for j in range(21):
            ok,p=ev.getPointAtParameter(a+(b-a)*j/20)
            require(ok,'curve evaluation')
            xyz=list(p.asArray())
            hits=[]
            for sign in ([1,-1] if mirror else [1]):
                q=xyz.copy()
                q[axis]*=sign
                faces=root.findBRepUsingPoint(C.Point3D.create(*q),F.BRepEntityTypes.BRepFaceEntityType,.001,False)
                hits.append(any(f.body==body for f in faces))
            points.append(dict(mm=[v*10 for v in xyz],hits=hits))
        curves.append(points)
    return curves


def inspect_panels(root, config):
    box = config['roles'][config['wing']['role']]['box']
    rows, bodies = {}, {}
    for side, sign in [('left', -1), ('right', 1)]:
        pool = []
        for body in root.bRepBodies:
            if not body.isSolid:
                continue
            for edge in body.edges:
                b = roles.bounds(edge)
                if min(sign*p[1] for p in b) <= 0 or b[1][1]-b[0][1] >= .001:
                    continue
                if max(abs(a[i]-p[i]) for a,p in zip(b,box) for i in (0,2)) < .01:
                    pool.append((body,b))
        row = rows[side] = dict(candidates=len(pool))
        if len(pool) != 1:
            continue
        body, b = pool[0]
        bodies[side] = body
        exact = body.preciseBoundingBox
        extent = 10*(exact.maxPoint.y if sign>0 else -exact.minPoint.y)
        row.update(label=body.name, station_mm=[sign*p[1] for p in b],
                   envelope_mm=extent, volume_cm3=body.volume, sections={})
        for section in config['sections']:
            k = section['sketch']
            sketch, = [s for s in root.sketches if s.name == k]
            curves = sample(root,body,sketch,1,sign<0)
            pts = [p for c in curves for p in c]
            ys = [p['mm'][1] for p in pts]
            row['sections'][k] = dict(y=[min(ys),max(ys)], hits=sum(p['hits'][-1] for p in pts), n=len(pts))
    rows['distinct'] = len(bodies)==2 and bodies['left']!=bodies['right']
    return rows

def live_anchor(root, spec):
    """Bounds in mm of the current outer section, independent of BRep consumers."""
    wing = spec['wing']
    station = spec['roles'][wing['role']]['station']
    sketches = [s for s in root.sketches if s.name == station]
    require(len(sketches) == 1, 'expected one wing tip sketch')
    curves = [c for c in sketches[0].sketchCurves if not c.isConstruction]
    splines = [c for c in curves if F.SketchFittedSpline.cast(c)]
    require(len(splines) == 1 and all(F.SketchLine.cast(c) or F.SketchFittedSpline.cast(c)
                                      for c in curves), 'expected one fitted tip spline and lines')
    ev = splines[0].worldGeometry.evaluator
    ok, start, end = ev.getParameterExtents()
    require(ok and start < end, 'wing spline domain')
    ok, pts = ev.getStrokes(start, end, .00001)
    require(ok and len(pts) >= 2, 'wing spline sampling')
    axes = list(zip(*(p.asArray() for p in pts)))
    box = [[10*f(axis) for axis in axes] for f in (min,max)]
    require(box[1][1]-box[0][1] < .001, 'nonplanar wing station')
    return box


def check_wing(d, spec, index=0):
    """Inspect a current Fusion design after a profile edit, without binding a driver."""
    from .wing import assess
    job = plan(spec)
    require('wing' in job and 0 <= index < len(job['steps']), 'wing inspection step')
    expected = job['steps'][index]
    state = inspect(d, spec, expected)
    state['wing'] = assess(state['panels'], expected, job['wing'], index)
    return dict(state=state, errors=issues(spec, job, index, state))


def inspect(d,spec,expected):
    root=d.rootComponent
    boxes=anchors(spec,expected)
    dynamic = spec.get('wing', {}).get('dynamic')
    if dynamic:
        from copy import deepcopy
        spec = deepcopy(spec)
        w = spec['wing']
        role = w['role']
        box = live_anchor(root, spec)
        boxes[role] = spec['roles'][role]['box'] = box
        panels = inspect_panels(root, spec)
        # Reject ambiguous geometry before inspecting either downstream reference.
        if not panels['distinct']:
            return dict(panels=panels, live_box=box, warnings=[], match=dict(status='blocked'))
        if 'left' in w:
            reflected = [[p[0], -box[1-i][1], p[2]] for i,p in enumerate(box)]
            left = roles.inspect(d, {role:reflected}, {role:w['left']})
    match,found=roles.identify(root,boxes)
    if boxes and found:
        match=roles.inspect(d,boxes,spec['roles'])
    result=dict(match=match,dimensions={},expressions={},samples={},
                warnings=[[f.name,f.errorOrWarningMessage] for group in
                    (root.features,root.sketches,root.constructionPlanes) for f in group if f.healthState])
    if dynamic:
        result.update(panels=panels, live_box=box)
        if 'left' in w:
            result['left_match'] = left
    elif 'wing' in spec:
        result['panels']=inspect_panels(root,spec)
    if match['status']!='unique':
        return result
    # Reacquire after timeline changes, without relying on a saved body name.
    current,found=roles.identify(root,boxes)
    require(found is not None,'body no longer unique')
    body=found[0]
    result.update(volume=body.volume,box=roles.bounds(body),visible=body.isVisible)
    for row in spec['sections']:
        k=row['sketch']
        sketches=[s for s in root.sketches if s.name==k]
        require(len(sketches)==1,'ambiguous or missing sketch '+k)
        if 'dimension' in row:
            p=d.allParameters.itemByName(row['dimension'])
            require(p is not None,'missing dimension for '+k)
            result['dimensions'][k]=p.value*10
            result['expressions'][k]=p.expression
        result['samples'][k]=sample(root,body,sketches[0],'xyz'.index(spec['axis']),spec['mirror'])
    return result


def bind(d,spec,job):
    name=spec['parameter']
    require(not d.allParameters.itemByName(name),'driver name collision')
    bindings=[]
    for row in spec['sections']:
        if row['sketch'] not in job['moving']:
            continue
        p=d.allParameters.itemByName(row['dimension'])
        require(re.fullmatch(r'\s*[+-]?\d+(?:[.,]\d+)?\s*mm\s*',p.expression),
                'refusing to replace existing expression '+p.expression)
        offset=job['offsets_mm'][row['sketch']]
        expr=name if not offset else '{} {} {:.10f} mm'.format(name,'+' if offset>0 else '-',abs(offset))
        bindings.append((p,expr))
    y=job['steps'][0][spec['driver']]
    d.userParameters.add(name,C.ValueInput.createByReal(y/10),'mm','Section position')
    for p,expr in bindings:
        p.expression=expr
    d.computeAll()


def execute(out):
    app=C.Application.get()
    im=app.importManager
    spec=json.loads((out/'intent.json').read_text(encoding='utf-8-sig'))
    job=plan(spec)
    doc=None
    record=dict(stage='section-edit',version=app.version,status='incomplete',checks=[])
    def persist():
        (out/'results.json').write_text(json.dumps(record,indent=1))
    def load(path):
        nonlocal doc
        doc=im.importToNewDocument(im.createFusionArchiveImportOptions(str(path)))
        require(doc and doc==app.activeDocument,'archive import')
        d=F.Design.cast(doc.products.item(0))
        d.computeAll()
        return d
    def check(label,i):
        state=inspect(d,spec,job['steps'][i])
        if label!='source':
            driver=d.userParameters.itemByName(spec['parameter'])
            state['driver_mm']=driver.value*10 if driver else None
        baseline=record['checks'][0]['state'] if record['checks'] else None
        if 'wing' in job:
            from .wing import assess
            state['wing']=assess(state['panels'],job['steps'][i],job['wing'],i)
        errors=issues(spec,job,i,state,baseline)
        record['checks'].append(dict(label=label,index=i,state=state,errors=errors))
        persist()
        if errors:
            record['status']='rejected'
            return False
        return True
    try:
        d=load(out/'source.f3d')
        if not check('source',0):return
        bind(d,spec,job)
        if not check('bound',0):return
        for i,step in enumerate(job['steps'][1:],1):
            d.userParameters.itemByName(spec['parameter']).value=step[spec['driver']]/10
            d.computeAll()
            if not check('edited',i):return
            final=i==len(job['steps'])-1
            stem='layout' if final else 'step_'+str(i)
            save(d,out,stem)
            doc.close(False)
            doc=None
            d=load(out/(stem+'.f3d'))
            if not check('reopened',i):return
        record['status']='verified'
    except Exception:
        record['error']=traceback.format_exc()
        raise
    finally:
        persist()
        if doc:doc.close(False)
