"""Retarget a dedicated open trim witness inside a disposable Fusion copy."""
from .plan import need
from . import seam, projections


def retarget(design, witness, plane, y, lo, hi, diagnostics, *, clearance=10):
    """Timeline must be between the cut and witness. Only terminal sketches may be reset."""
    r=design.rootComponent
    diagnostics=list(diagnostics)
    need(not r.occurrences.count and abs(abs(plane.geometry.normal.y)-1)<1e-7 and
         abs(plane.geometry.origin.y*10-y)<1e-4, 'cut plane')
    edges,_,_=seam.locate(r.bRepBodies,y,lo,hi,clearance=clearance)
    need(len(edges)==1,'split trim projection unsupported')
    sk=r.sketches.add(plane)
    sk.name='CutRef'
    curves=sk.project2(edges,True)
    sk.isVisible=False
    need(len(curves)==1 and curves[0].isReference,'cut projection')
    projections.bind(design,[(witness,'extrude',curves[0])])
    design.computeAll()
    graph=projections.scan(design)
    need(all(any(name==s.name for s in diagnostics) for name,_,_ in graph.faults),'unrelated damage')
    need(witness.healthState==0 and (witness,'extrude') in graph.users(curves[0]),'input')
    repairs=[]
    for s in diagnostics:
        need(s.sketchCurves.count==1,'not dedicated')
        c=s.sketchCurves.item(0)
        need(c.isReference and not graph.users(c) and not projections.descendants(graph.links,c),
             'downstream dependency')
        token=s.entityToken
        before=s.healthState
        border=[p[-1] for p in seam.edges(witness.bodies.item(0),False)
                if abs(p[0]-lo)<.0001 and abs(p[1]-hi)<.0001 and
                max(abs(q[1]-y) for q in seam.sample(p[-1].evaluator,256))<.001]
        need(len(border)==1,'ambiguous witness')
        if before!=0 or c.referencedEntity!=border[0]:
            need(c.deleteMe(),'remove obsolete projection')
            s.project2(border,True)
        design.computeAll()
        need(s.healthState==0 and s.sketchCurves.count==1 and
             s.sketchCurves.item(0).isReference and list(design.findEntityByToken(token))==[s],
             'diagnostic recovery')
        repairs.append(dict(name=s.name,before=before,after=s.healthState))
    projections.scan(design).clean()
    return repairs
