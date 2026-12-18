"""Projection migration in fresh parametric documents. Never use display names as keys.

Supported scope: root sketch curves, single paths and simple sweeps. Callers
must exclude untracked dependencies (constraints, components, other features).
On any exception discard the working copy. No implicit document save.
"""
from dataclasses import dataclass
from .plan import need


def descendants(pairs, root):
    """Breadth first, using live object equality rather than token strings."""
    todo = [root]
    out = []
    for node in todo:
        for src, curve in pairs:
            if src == node:
                need(curve not in todo, 'cycle or multiple parents')
                todo.append(curve)
                out.append((src, curve))
    return out


@dataclass
class Graph:
    links: list
    slots: list
    faults: list

    def clean(self):
        need(not self.faults, 'unreadable or unhealthy inputs: '+str(self.faults))

    def users(self, curve):
        return [(ft, slot) for ft, slot, entities in self.slots if curve in entities]

    def unused(self, curve):
        self.clean()
        return not self.users(curve) and not descendants(self.links, curve)

    def inventory(self, root):
        """Record every edge and terminal input, including its original branch."""
        self.clean()
        edges = descendants(self.links, root)
        depths = [(root, 0)]
        for parent, child in edges:
            depth = next(d for c,d in depths if c == parent)+1
            need(depth <= 2, 'unsupported depth')
            depths.append((child, depth))
        endpoints = []
        leaves = []
        for curve, depth in depths:
            children = [c for src,c in edges if src == curve]
            users = self.users(curve)
            if children:
                need(not depth or not users, 'mixed intermediate')
            else:
                leaves.append(depth)
                need(users and (not depth or len(users)==1), 'unused or shared leaf')
            for ft, slot in users:
                need(slot in ('extrude','section0','sweep'), 'unsupported input '+slot)
                need(not any(ft==other for other,_,_ in endpoints), 'converging branches')
                need(any(f==ft and s==slot and len(v)==1 for f,s,v in self.slots), 'multi entity path')
                endpoints.append((ft,slot,curve))
        need(len(set(leaves))==1 and len(leaves)<=3, 'asymmetric or excessive branching')
        return edges, endpoints


def mismatches(graph, routes):
    """A count cannot distinguish a permutation of otherwise identical curves."""
    graph.clean()
    wrong = []
    for ft,slot,expected in routes:
        actual = [v for f,s,v in graph.slots if f==ft and s==slot]
        need(len(actual)==1 and len(actual[0])==1, 'missing or composite input')
        if actual[0][0] != expected:
            wrong.append((ft,slot,expected))
    return wrong


def read_inputs(obj):
    import adsk.fusion as F
    if isinstance(obj,F.Path):
        return [q.entity for q in obj]
    if isinstance(obj,F.Profile):
        return [q.sketchEntity for loop in obj.profileLoops for q in loop.profileCurves]
    if isinstance(obj,(F.SketchCurve,F.BRepEdge)):
        return [obj]
    raise ValueError('unsupported profile')


def read_sweep(design, ft):
    try:
        need(ft.timelineObject.rollTo(True),'sweep rollback')
        return read_inputs(ft.path)
    finally:
        design.timeline.moveToEnd()


def scan(design):
    """End-of-timeline scan. Reacquire BRep edges after this call."""
    design.timeline.moveToEnd()
    design.computeAll()
    r=design.rootComponent
    fs=r.features
    g=Graph([],[],[])

    def read(ft,slot,get):
        try:
            values=read_sweep(design,ft) if slot=='sweep' else read_inputs(get())
            need(values and all(v is not None for v in values),'empty input')
            g.slots.append((ft,slot,values))
        except Exception as exc:
            g.faults.append([ft.name,slot,str(exc)])

    for ft in fs.extrudeFeatures:
        read(ft,'extrude',lambda:ft.profile)
    for ft in fs.loftFeatures:
        for i,q in enumerate(ft.loftSections):
            read(ft,'section'+str(i),lambda:q.entity)
        for i,q in enumerate(ft.centerLineOrRails):
            read(ft,'rail'+str(i),lambda:q.entity)
    for ft in fs.sweepFeatures:
        read(ft,'profile',lambda:ft.profile)
        read(ft,'sweep',None)
    design.computeAll()
    for obj in list(fs)+list(r.sketches):
        if obj.healthState!=0:
            g.faults.append([obj.name,'health',obj.errorOrWarningMessage])
    for sk in r.sketches:
        for curve in sk.sketchCurves:
            try:
                if curve.isReference:
                    source=curve.referencedEntity
                    need(source is not None,'missing source')
                    g.links.append((source,curve))
            except Exception as exc:
                g.faults.append([sk.name,'projection',str(exc)])
    return g


def bind(design, routes):
    for ft,slot,curve in routes:
        try:
            need(ft.timelineObject.rollTo(True),'input rollback')
            path=design.rootComponent.features.createPath(curve,False)
            if slot=='extrude':
                ft.profile=path
            elif slot=='section0':
                ft.loftSections.item(0).entity=path
            elif slot=='sweep':
                ft.path=path
            else:
                raise ValueError('unsupported slot '+slot)
        finally:
            design.timeline.moveToEnd()


def delete_unused(design,curve):
    need(scan(design).unused(curve),'still referenced')
    need(curve.deleteMe(),'curve not removed')

def paired(a,b):
    return len(a)==len(b) and all(row in b for row in a)


@dataclass
class Migration:
    design: object
    pairs: list
    original: list
    target: list
    edges: list

    def audit(self):
        """Reject changed inventory, unknown consumers and off-tree assignments."""
        g=scan(self.design)
        g.clean()
        before,after=self.pairs[0]
        for root,edges in ((before,self.edges),(after,[(self.peer(a),self.peer(b)) for a,b in self.edges])):
            need(paired(edges,descendants(g.links,root)),'tree changed')
        slots=[(ft,slot) for ft,slot,_ in self.original]
        actual=[pair for pairset in self.pairs for c in pairset for pair in g.users(c)]
        need(paired(slots,actual),'consumer set changed')
        return g

    def peer(self,old):
        matches=[n for c,n in self.pairs if c==old]
        need(len(matches)==1,'ambiguous replacement')
        return matches[0]

    def finish(self, *, rollback=False):
        """Rebind missing or crossed inputs. Prune leaves first, rechecking each."""
        wanted=self.original if rollback else self.target
        wrong=mismatches(self.audit(),wanted)
        bind(self.design,wrong)
        g=self.audit()
        need(not mismatches(g,wanted),'wrong assignment after repair')
        keep=int(not rollback)
        for pair in reversed(self.pairs):
            obsolete=pair[1-keep]
            owner=obsolete.parentSketch
            name=owner.name
            delete_unused(self.design,obsolete)
            if not rollback:
                owner.name='Retired_'+name
                pair[keep].parentSketch.name=name
        g=scan(self.design)
        _,actual=g.inventory(self.pairs[0][keep])
        need(paired(actual,wanted) and not mismatches(g,wanted),'final mismatch')
        return [ft.name for ft,_,_ in wrong]


def stage(design, root):
    """Copy a dedicated XZ projection tree. Keep old routes until finish()."""
    from .seam import sample,compare
    r=design.rootComponent
    graph=scan(design)
    edges,original=graph.inventory(root)
    need(not r.occurrences.count,'root component only')
    need(root.isReference and original,'expected linked source')
    first=min((ft for ft,_,_ in original),key=lambda ft:ft.timelineObject.index)
    pairs=[]
    migration=Migration(design,pairs,original,[],edges)
    templates=[]
    for parent,c in [(None,root)]+edges:
        owner=c.parentSketch
        need(owner.sketchCurves.count==1 and c.isReference and c.isLinked,'dedicated linked curve')
        need(abs(owner.referencePlane.geometry.normal.y)>.999999 and
             abs(owner.referencePlane.geometry.origin.y)<1e-7,'XZ origin plane only')
        templates.append((parent,c,owner.name,sample(c.worldGeometry.evaluator,1024)))
    try:
        need(first.timelineObject.rollTo(True),'insert before consumers')
        for parent,c,name,master in templates:
            src=c.referencedEntity if parent is None else migration.peer(parent)
            new=r.sketches.add(r.xZConstructionPlane)
            new.name=name+'_Next'
            new.isVisible=False
            curves=new.project2([src],True)
            need(len(curves)==1 and curves[0].isReference and curves[0].referencedEntity==src,
                 'unverified projection')
            replacement=curves[0]
            err=compare(master,
                        sample(replacement.worldGeometry.evaluator,1024))
            need(err<.001,'replacement deviates')
            pairs.append((c,replacement))
    finally:
        design.timeline.moveToEnd()
    migration.target=[(ft,s,migration.peer(c)) for ft,s,c in original]
    migration.audit()
    return migration

def repair_terminals(design, specs):
    """Rebuild explicitly disposable, positive, open single-path extrusions only.

    Each tuple is (terminal feature, verified source curve, distance_mm).
    Caller must establish that the diagnostics have no downstream consumers.
    Rebuilt features get new identities.
    """
    from math import isfinite
    import adsk.core as C
    import adsk.fusion as F
    specs=list(specs)
    r=design.rootComponent
    ext=r.features.extrudeFeatures
    g=scan(design)
    need(not r.occurrences.count and specs,'root terminals only')
    names=[ft.name for ft,_,_ in specs]
    need(len(set(names))==len(names),'ambiguous roles')
    need(all(name in names and slot in ('extrude','health') for name,slot,_ in g.faults),
         'other damage')
    missing=[]
    for ft,c,width in specs:
        need(ext.itemByName(ft.name)==ft and ft.bodies.count==1 and
             not ft.bodies.item(0).isSolid and isfinite(width) and width>0,'not an open terminal')
        need(c.isReference and c.referencedEntity is not None and
             c.parentSketch.healthState==0,'source')
        if ft.healthState!=0 or (ft,'extrude') not in g.users(c):
            missing.append((ft,c,width))
    changed=[]
    for ft,c,width in missing:
        name=ft.name
        need(ft.deleteMe(),'remove broken diagnostic')
        inp=ext.createInput(r.features.createPath(c,False),F.FeatureOperations.NewBodyFeatureOperation)
        inp.isSolid=False
        distance=F.DistanceExtentDefinition.create(C.ValueInput.createByReal(width/10))
        inp.setOneSideExtent(distance,F.ExtentDirections.PositiveExtentDirection)
        new=ext.add(inp)
        new.name=name
        new.bodies.item(0).isLightBulbOn=False
        changed.append(name)
    after=scan(design)
    expected=[(ext.itemByName(name),'extrude',c) for name,(_,c,_) in zip(names,specs)]
    need(not mismatches(after,expected),'terminal verification')
    return changed
