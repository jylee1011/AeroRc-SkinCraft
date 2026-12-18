"""Close an accepted preview in a separate document, using its original faces."""
import json
import time
import traceback
from .fusion import C,F,val,require
from .join import stitch
from .skin import save
from .airframe import check_roles
from .closure_plan import validate_recipe,check_cells,check_gain,check_solid

NEW=F.FeatureOperations.NewBodyFeatureOperation


def collection(items):
    coll=C.ObjectCollection.create()
    for item in items:
        coll.add(item)
    return coll


def free_edges(b):
    return [e for e in b.edges if e.faces.count==1]


def rim(b,end):
    """Existing constant-X boundary edges at the requested end, in native cm."""
    edges=free_edges(b)
    require(edges,b.name+" has no open boundary")
    x=(min(e.boundingBox.minPoint.x for e in edges) if end=="front"
       else max(e.boundingBox.maxPoint.x for e in edges))
    chosen=[e for e in edges if max(abs(e.boundingBox.minPoint.x-x),
                                   abs(e.boundingBox.maxPoint.x-x))<1e-5]
    require(chosen,b.name+" has no transverse "+end+" rim")
    return chosen


def info(b):
    return dict(name=b.name,solid=b.isSolid,faces=b.faces.count,
                volume=round(b.volume,6) if b.isSolid else None)


def inspect(root):
    return [dict(**info(b),shells=b.shells.count,lumps=b.lumps.count,
                 free=sum(e.faces.count!=2 for e in b.edges),visible=b.isVisible)
            for b in root.bRepBodies]


def single(feature,name):
    feature.name="Exterior "+name
    require(feature.bodies.count==1 and
            feature.healthState==F.FeatureHealthStates.HealthyFeatureHealthState,
            name+": "+feature.errorOrWarningMessage)
    return feature.bodies.item(0)


def union_cells(root,parts,step,record):
    """Explicit union of all bounded cells, subject to a case-supplied contract."""
    name=step["name"]
    require(parts[0].isSolid,"first tool must be the reference solid")
    base=parts[0].volume
    tools=root.features.boundaryFillFeatures
    inp=tools.createInput(collection(parts),NEW)
    try:
        cells=inp.bRepCells
        candidates=[info(c.cellBody) for c in cells]
        record(name+" cells",cells=candidates)
        check_cells(step,[c["volume"] for c in candidates])
        for c in cells:
            c.isSelected=True
        inp.isRemoveTools=True
        feature=tools.add(inp)
        inp=None
        result=single(feature,name)
        require(result.isSolid and result.lumps.count==1 and result.shells.count==1,name+" topology")
        gain=result.volume-base
        record(name+" gain",gain_cm3=gain)
        check_gain(step,gain)
        return result
    finally:
        if inp:
            inp.cancel()


def apply(root,step,objects,record):
    op,name=step["op"],step["name"]
    parts=[objects[k] for k in step["parts"]]
    require(all(x and x.isValid for x in parts),name+" lost reference")
    fs=root.features
    if op=="stitch":
        result=stitch(root,parts)
    elif op=="join":
        require(all(b.isSolid for b in parts),name+" requires solids")
        tools=fs.combineFeatures
        p=tools.createInput(parts[0],collection(parts[1:]))
        p.operation=F.FeatureOperations.JoinFeatureOperation
        p.isKeepToolBodies=False
        result=single(tools.add(p),name)
    elif op=="cap":
        edges=[e for b in parts for e in rim(b,step["end"])]
        tools=fs.patchFeatures
        result=single(tools.add(tools.createInput(collection(edges),NEW)),name)
    elif op=="plane":
        x=rim(parts[0],step["end"])[0].startVertex.geometry.x
        planes=root.constructionPlanes
        p=planes.createInput()
        p.setByOffset(root.yZConstructionPlane,val(x))
        plane=planes.add(p)
        plane.isLightBulbOn=False
        plane.name=name
        record(name,x_mm=x*10)
        return plane
    elif op=="bridge":
        src=parts[0]
        ends=rim(src,"front")+rim(src,"rear")
        edges=[e for e in free_edges(src) if e not in ends]
        require(len(edges)==2,name+" needs two longitudinal edges")
        tools=fs.loftFeatures
        p=tools.createInput(NEW)
        p.isSolid=False
        for edge in edges:
            p.loftSections.add(fs.createPath(edge,False))
        result=single(tools.add(p),name)
    else:
        result=union_cells(root,parts,step,record)
    result.name=name
    record(name,body=info(result))
    return result


def execute(out):
    from .runner import capture,projection
    start=time.perf_counter()
    app=C.Application.get()
    im=app.importManager
    log=[]
    doc=None
    result=dict(stage="closure",version=app.version)
    def record(event,**fields):
        log.append(dict(event=event,seconds=time.perf_counter()-start,**fields))
        (out/"log.json").write_text(json.dumps(log,indent=2))
    try:
        job=json.loads((out/"job.json").read_bytes())
        recipe=validate_recipe(json.loads((out/"recipe.json").read_bytes()),job["roles"])
        for stage,file in [("source","source.f3d"),("reopen","layout.f3d")]:
            result["stage"]=stage
            doc=im.importToNewDocument(im.createFusionArchiveImportOptions(str(out/file)))
            require(doc and doc==app.activeDocument,"unexpected import")
            d=F.Design.cast(doc.products.item(0))
            d.computeAll()
            root=d.rootComponent
            if stage=="source":
                objects={b.name:b for b in root.bRepBodies}
                check_roles(job["roles"],[b.name for b in root.bRepBodies])
                for step in recipe["steps"]:
                    result["stage"]=step["name"]
                    objects[step["name"]]=apply(root,step,objects,record)
                d.computeAll()
                result["before"]=inspect(root)
                check_solid(result["before"],recipe["output"])
                save(d,out,"layout")
                result["save_seconds"]=time.perf_counter()-start
                doc.close(False)
                doc=None
            else:
                result["bodies"]=inspect(root)
                check_solid(result["bodies"],recipe["output"])
                result["warnings"]=[f.name for f in root.features if
                                    f.healthState!=F.FeatureHealthStates.HealthyFeatureHealthState]
                require(not result["warnings"],str(result["warnings"]))
                projection(root,out)
                capture(app,root,out)
                result.update(stage="closed",elapsed_seconds=time.perf_counter()-start)
    except Exception:
        result["error"]=traceback.format_exc()
        raise
    finally:
        if doc:
            doc.close(False)
        (out/"results.json").write_text(json.dumps(result,indent=2))
