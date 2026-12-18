"""Root-component solid and edge roles. Never use consumers to break ties."""
import adsk.core as C

def bounds(e):
    box=e.boundingBox
    return [[round(x*10,6) for x in pt.asArray()] for pt in (box.minPoint,box.maxPoint)]

def delta(a,b):
    return max(abs(x-y) for l,r in zip(a,b) for x,y in zip(l,r))

def identify(root,anchors,tol=.01):
    pool=[]
    log=[]
    for body in root.bRepBodies:
        if not body.isSolid:continue
        row=dict(label=body.name,visible=body.isVisible,box=bounds(body))
        log.append(row)
        if body.lumps.count!=1 or body.shells.count!=1 or any(e.faces.count!=2 for e in body.edges):
            row['excluded']='topology'
            continue
        edges=[(e,bounds(e)) for e in body.edges]
        pairs={}
        row['counts']={}
        for k,target in anchors.items():
            hits=[e for e,box in edges if delta(box,target)<=tol]
            row['counts'][k]=len(hits)
            if len(hits)!=1:continue
            faces=list(hits[0].faces)
            curved=[f for f in faces if f.geometry.objectType==C.NurbsSurface.classType()]
            if len(curved)==1 and sum(f.geometry.objectType==C.Plane.classType() for f in faces)==1:
                pairs[k]=(hits[0],curved[0])
        if len(pairs)==len(anchors):pool.append((body,pairs))
    n=len(pool)
    info=dict(solids=log,candidates=n,status='unique' if n==1 else 'missing' if not n else 'ambiguous')
    return info,pool[0] if n==1 else None

def inspect(d,anchors,roles):
    root=d.rootComponent
    info,found=identify(root,anchors)
    if not found:return info
    body,pairs=found
    info.update(selected=body.name,volume=body.volume,faces=body.faces.count,roles={})
    for k,(e,f) in pairs.items():
        a=info['roles'][k]=dict(edge_box=bounds(e),area=f.area)
        sketches=[s for s in root.sketches if s.name==roles[k]['projection']]
        if len(sketches)!=1 or sketches[0].sketchCurves.count!=1:
            a['edge']='missing' if not sketches or not sketches[0].sketchCurves.count else 'ambiguous'
            continue
        s=sketches[0]
        c=s.sketchCurves.item(0)
        try:
            actual=c.referencedEntity if c.isReference else None
        except RuntimeError as exc:
            a.update(edge='unresolved',error=str(exc))
            continue
        ev=c.worldGeometry.evaluator
        ok,lo,hi=ev.getParameterExtents()
        assert ok
        pts=[]
        for n in range(5):
            ok,pt=ev.getPointAtParameter(lo+(hi-lo)*n/4)
            assert ok
            pts.append([round(v*10,6) for v in pt.asArray()])
        a.update(link=c.isLinked,reference=c.isReference,sketch_health=s.healthState,
                 actual_edge=bounds(actual) if actual else None,projection_mm=pts)
        a['edge']=('unlinked' if not (c.isLinked and c.isReference and actual) else
                   'wrong' if actual!=e else 'warning' if s.healthState else 'ok')
    token=body.entityToken
    marker=d.timeline.markerPosition
    try:
        for k in reversed(list(anchors)):
            a=info['roles'][k]
            features=[f for f in root.features.offsetFeatures if f.name==roles[k]['offset']]
            if len(features)!=1:
                a['face']='ambiguous' if features else 'missing'
                continue
            t=features[0]
            a['feature_health']=t.healthState
            i=t.timelineObject.index
            d.timeline.markerPosition=i
            pre,target=identify(root,anchors)
            if not target:
                a['face']='blocked'
                continue
            try:
                lineage=list(d.findEntityByToken(token))
            except RuntimeError as exc:
                return dict(status='unresolved',solids=info['solids'],candidates=1,at=k,error=str(exc))
            a['lineage']=len(lineage)==1 and lineage[0]==target[0]
            if not a['lineage']:
                return dict(status='disconnected',solids=info['solids'],candidates=1,at=k)
            entities=list(d.timeline.item(i).entity.entities)
            a['actual_faces']=[bounds(f) for f in entities]
            a['face']=('missing' if not entities else 'ambiguous' if len(entities)>1 else
                       'wrong' if entities[0]!=target[1][k][1] else
                       'warning' if a['feature_health'] else 'ok')
    finally:d.timeline.markerPosition=marker
    return info
