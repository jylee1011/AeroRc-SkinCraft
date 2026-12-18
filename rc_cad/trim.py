"""Horizontal trim, geometric child identification and existing loft repair."""
from .transition_plan import master_rows
import math,json,traceback
from .fusion import C,F,xyz,explicit_path,require,verify_points
from .skin import save
from .join import split_pair
from .split import health,move,spline
from .boundary import sample,at,order,edges,identify,borders,error

def trim(body,z,L,x0=0):
    parts=[]
    for p in edges(body,False):
        if max(abs(v.geometry.z*10-z) for v in p[2:4])>.001:continue
        line=sample(p[-1].evaluator)
        if max(abs(pt[2]-z) for pt in line)<.001:parts.append(p)
    parts=order(parts,L,x0)
    line=[pt for i,p in enumerate(parts) for pt in sample(p[-1].evaluator)[int(i>0):]]
    return parts,line

def named(r,n):
    candidates=[b for b in r.bRepBodies if b.name==n]
    require(len(candidates)==1,n+str([b.name for b in r.bRepBodies]))
    return candidates[0]

def attach(r,z,j):
    x0,L=j["profiles"][0][0][0],j["profiles"][-1][0][0]
    parts,_=trim(named(r,'Skin'),z,L,x0)
    lofts=r.features.loftFeatures
    inp=lofts.createInput(F.FeatureOperations.NewBodyFeatureOperation)
    inp.isSolid=False
    inp.loftSections.add(explicit_path([p[-1] for p in parts]))
    inp.loftSections.add(explicit_path([spline(r,'Outer')]))
    f=lofts.add(inp)
    f.name='TrimBand'
    split_pair(r,f.bodies.item(0),'x',j["trim"]["split_x_mm"],['BandFront','BandRear'])

def cut(d,j,z):
    r=d.rootComponent
    master=sample(spline(r,'Master').worldGeometry.evaluator)
    body,_,_=identify(list(r.bRepBodies),master)
    lo,hi=split_pair(r,body,'z',z,['Skin','Offcut'])
    plane=r.constructionPlanes.item(r.constructionPlanes.count-1)
    plane.name='TrimHeight'
    require(r.features.removeFeatures.add(hi),'remove')
    d.computeAll()
    return master[-1][0]

def setheight(r,z):
    plane=r.constructionPlanes.itemByName('TrimHeight')
    off=plane.definition.offset
    off.value=math.copysign(z/10,off.value)

def sections(b,lo,hi):
    pool=list(edges(b,False))
    paths=[]
    for start in pool:
        if abs(start[0]-lo)>.0001:continue
        path=[start]
        while path[-1][1]<hi-.0001:
            nxt=[p for p in pool if p[2]==path[-1][3]]
            require(len(nxt)==1,'band chain')
            path.append(nxt[0])
        require(abs(path[-1][1]-hi)<.0001,'end')
        paths.append([v for i,p in enumerate(path) for v in sample(p[-1].evaluator)[int(i>0):]])
    require(len(paths)==2,'band sides')
    return sorted(paths,key=lambda line:line[0][1])

def split_end(b,x):
    lines=[]
    for e in b.edges:
        if e.faces.count!=1:continue
        if max(abs(v.geometry.x*10-x) for v in [e.startVertex,e.endVertex])>.0001:continue
        ev=e.evaluator
        ok,a,z=ev.getParameterExtents()
        require(ok,'edge range')
        ok,pts=ev.getPointsAtParameters([a+(z-a)*i/128 for i in range(129)])
        require(ok and all(abs(p.x*10-x)<.0001 for p in pts),'split station')
        row=[[p.y*10,p.z*10] for p in pts]
        if row[0][0]>row[-1][0]:row.reverse()
        require(all(v[0]>u[0] for u,v in zip(row,row[1:])),'end not monotone')
        lines.append(row)
    require(len(lines)==1,'split end count')
    return lines[0]

def inspect(d,j,z,dy):
    r=d.rootComponent
    a=health(d)
    a['messages']=[[f.name,f.errorOrWarningMessage] for f in r.features if f.healthState!=F.FeatureHealthStates.HealthyFeatureHealthState]
    a['split_count']=r.features.splitBodyFeatures.count
    a['parts']=[[b.name,b.faces.count,b.isSolid] for b in r.bRepBodies]
    try:
        master=spline(r,'Master')
        expected=xyz(master_rows(j))
        expected[j['edit_index']].y+=dy/10
        verify_points(master,expected)
        ml=sample(master.worldGeometry.evaluator)
        x0,L=ml[0][0],ml[-1][0]
        a['trim_height']=r.constructionPlanes.itemByName('TrimHeight').geometry.origin.z*10
        parts,line=trim(named(r,'Skin'),z,L,x0)
        a['spans']=[p[:2] for p in parts]
        a['trim']=line
        outer=sample(spline(r,'Outer').worldGeometry.evaluator)
        old,oldout=borders(named(r,'Follower'),L,x0)
        verify_points(spline(r,'Outer'),xyz([[x,y+j['outer_offset_mm'],v] for x,y,v in master_rows(j)]))
        a['old_master']=error(old,ml)
        a['old_outer']=error(oldout,outer)
        a['old_trim']=error(old,line)
        a['master']=ml
        a['original']=old
        a['outer']=outer
        a['bands']=[]
        for name,lo,hi in [('BandFront',x0,j["trim"]["split_x_mm"]),('BandRear',j["trim"]["split_x_mm"],L)]:
            def extent(obj):
                xx=[v.geometry.x*10 for v in obj.vertices]
                return abs(min(xx)-lo)<.0001 and abs(max(xx)-hi)<.0001
            b,=[obj for obj in r.bRepBodies if extent(obj)]
            inner,edge=sections(b,lo,hi)
            a['bands'].append(dict(inner=inner,outer=edge,end=split_end(b,j["trim"]["split_x_mm"])))
    except Exception:a['inspection_error']=traceback.format_exc()
    return a

def rebind(d,a,j,z):
    r=d.rootComponent
    f=r.features.loftFeatures.itemByName('TrimBand')
    a['timeline_index']=f.timelineObject.index
    require(f.timelineObject.rollTo(True),'rollback')
    try:
        parts,line=trim(named(r,'Skin'),z,j['profiles'][-1][0][0],j['profiles'][0][0][0])
        a['available']=[p[:2] for p in parts]
        def ranges():
            path=f.loftSections.item(0).entity
            if hasattr(path,'startVertex'):return [sorted([10*v.geometry.x for v in [path.startVertex,path.endVertex]])]
            return [sorted([10*v.geometry.x for v in [p.entity.startVertex,p.entity.endVertex]]) for p in path]
        try:a['used']=ranges()
        except Exception:a['probe_error']=traceback.format_exc()
        if parts:
            f.loftSections.item(0).entity=explicit_path([p[-1] for p in parts])
            try:a['rebound']=ranges()
            except Exception:a['after_probe_error']=traceback.format_exc()
    finally:d.timeline.moveToEnd()
    d.computeAll()

