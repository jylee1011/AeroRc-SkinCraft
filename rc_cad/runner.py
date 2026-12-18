"""Fusion entry point for a frozen input. Only documents created here are closed."""
import json
import math
import time
import traceback
from .fusion import C, F, anchor, xyz, require
from .skin import build, health, inspect, save
from .plan import prepare
from .metrics import evaluate
from .layout import assemble


def execute(out):
    if json.loads((out/'job.json').read_bytes()).get('section_edit'):
        from .section_fusion import execute as edit_sections
        return edit_sections(out)
    if json.loads((out/'job.json').read_bytes()).get('closure'):
        from .closure import execute as close_exterior
        return close_exterior(out)
    if json.loads((out/'job.json').read_text()).get("preview"):
        return preview_layout(out)
    if json.loads((out/'job.json').read_text()).get('version') in (5,6,7):
        from .hull import execute_hull
        return execute_hull(out)
    if json.loads((out/'job.json').read_text()).get('version')==4:
        from .complex_run import execute_complex
        return execute_complex(out)
    if json.loads((out/'job.json').read_text()).get('version')==3:
        from .transition import execute_transition
        return execute_transition(out)
    if json.loads((out/'job.json').read_text()).get('version')==2:
        from .split import execute_split
        return execute_split(out)
    app = C.Application.get()
    manager = app.importManager
    result = {"version": app.version, "stage": "input"}
    doc = None

    def record(name, data):
        (out / name).write_text(json.dumps(data, indent=2), encoding="utf8")

    def reopen(name):
        options = manager.createFusionArchiveImportOptions(str(out / (name + ".f3d")))
        loaded = manager.importToNewDocument(options)
        require(loaded and loaded == app.activeDocument, "unexpected import")
        return loaded

    try:
        plan = json.loads((out / "input.json").read_text(encoding="utf-8-sig"))
        job = prepare(plan)
        result["stage"] = "build"
        doc = app.documents.add(C.DocumentTypes.FusionDesignDocumentType)
        design = F.Design.cast(app.activeProduct)
        design.designType = F.DesignTypes.ParametricDesignType
        start = time.perf_counter()
        build(design, job, result)
        result["initial"] = health(design)
        result["seconds"] = time.perf_counter() - start
        require(result["initial"]["healthy"], result["initial"]["message"])
        save(design, out, "skin")
        doc.close(False)
        doc = None

        result["stage"] = "reopen"
        doc = reopen("skin")
        design = F.Design.cast(app.activeProduct)
        raw = inspect(design, job, result)
        record("skin.json", raw)
        result["metrics"] = evaluate(job, raw)
        record("results.json", result)

        result["stage"] = "edit"
        def spline(name):
            sk = design.rootComponent.sketches.itemByName(name)
            return sk.sketchCurves.sketchFittedSplines.item(0)

        def move(curve, index, target):
            pt = curve.fitPoints.item(index)
            destination = curve.parentSketch.modelToSketchSpace(target)
            require(pt.move(pt.geometry.vectorTo(destination)), "move failed")

        front = spline(job["profiles"][0])
        target = front.fitPoints.item(1).worldGeometry
        target.z += job["edit_mm"] / 10
        move(front, 1, target)
        result["direct"] = health(design)
        if not result["direct"]["healthy"]:
            save(design, out, "failed")
            require("linkage" not in result, "linked rail edit failed")
            require(job["rails"] == 3, "edit failure without width rail")
            result["stage"] = "repair"
            point = anchor(front, False)
            result["repair"] = point
            result["shift_mm"] = math.dist(point, result["curves"]["Side"][0])
            move(spline("Side"), 0, xyz([point])[0])
            require(health(design)["healthy"], "width rail repair failed")
        save(design, out, "edited")
        doc.close(False)
        doc = None
        result["stage"] = "edited reopen"
        doc = reopen("edited")
        raw = inspect(F.Design.cast(app.activeProduct), job, result, True)
        record("edited.json", raw)
        result["edit_metrics"] = evaluate(job, raw, True)
        doc.close(False)
        doc = None

        if "layout" in plan:
            result["stage"] = "layout"
            doc = reopen("skin")
            design = F.Design.cast(app.activeProduct)
            assemble(design.rootComponent, plan["layout"])
            design.computeAll()
            save(design, out, "layout")
            doc.close(False)
            doc = None
            doc = reopen("layout")
            design = F.Design.cast(app.activeProduct)
            design.computeAll()
            root = design.rootComponent
            if "linkage" in result:
                from .rail_link import verify
                result["reopened_links"] = verify(root, job, result["linkage"])
            for f in root.features:
                require(f.healthState == F.FeatureHealthStates.HealthyFeatureHealthState, f.name)
            result["layout"] = [dict(name=b.name, solid=b.isSolid,
                lo=[10*x for x in b.preciseBoundingBox.minPoint.asArray()],
                hi=[10*x for x in b.preciseBoundingBox.maxPoint.asArray()]) for b in root.bRepBodies]
        result["stage"] = "complete"
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        record("results.json", result)
        if doc:
            doc.close(False)


def preview_layout(out):
    """Keep independent bodies. Do not run dimensional or edit qualification."""
    import adsk
    app = C.Application.get()
    doc = None
    start=time.perf_counter()
    result = dict(stage="build", version=app.version, qualification="not assessed")
    try:
        plan = json.loads((out / "input.json").read_text(encoding="utf-8-sig"))
        doc = app.documents.add(C.DocumentTypes.FusionDesignDocumentType)
        design = F.Design.cast(app.activeProduct)
        design.designType = F.DesignTypes.ParametricDesignType
        build(design, prepare(plan), result)
        result["stage"] = "layout"
        assemble(design.rootComponent, plan["layout"])
        design.computeAll()
        for sketch in design.rootComponent.sketches:
            sketch.isVisible = False
        save(design, out, "layout")
        result["save_seconds"]=time.perf_counter()-start
        doc.close(False)
        doc = None
        result["stage"] = "reopen"
        manager = app.importManager
        opts = manager.createFusionArchiveImportOptions(str(out / "layout.f3d"))
        doc = manager.importToNewDocument(opts)
        require(doc and doc == app.activeDocument, "unexpected preview import")
        design = F.Design.cast(app.activeProduct)
        design.computeAll()
        root = design.rootComponent
        if "linkage" in result:
            from .rail_link import verify
            result["reopened_links"] = verify(root, prepare(plan), result["linkage"])
        adsk.doEvents()
        result["bodies"] = [dict(name=b.name, solid=b.isSolid) for b in root.bRepBodies]
        result["warnings"] = [f.name for f in root.features
                              if f.healthState != F.FeatureHealthStates.HealthyFeatureHealthState]
        result["stage"] = "views"
        if 'required' in plan['layout']:
            from .airframe import check_roles
            check_roles(plan['layout']['required'], [b.name for b in root.bRepBodies])
            projection(root,out)
        capture(app,root,out)
        result["elapsed_seconds"]=time.perf_counter()-start
        result["stage"] = "preview"
    except Exception:
        result["error"] = traceback.format_exc()
        raise
    finally:
        if doc:
            doc.close(False)
        (out/"results.json").write_text(json.dumps(result, indent=2), encoding="utf8")


def capture(app,root,out):
    import adsk
    vp = app.activeViewport
    box = root.boundingBox
    center = box.minPoint.copy()
    delta = center.vectorTo(box.maxPoint)
    distance = max(delta.length * 2, 1)
    delta.scaleBy(.5)
    center.translateBy(delta)
    for name, direction, up in [
            ("side", (0,-1,0), (0,0,1)), ("front", (-1,0,0), (0,0,1)),
            ("plan", (0,0,1), (0,1,0)), ("view", (-.7,-1,.6), (0,0,1))]:
        cam = vp.camera
        cam.isSmoothTransition = False
        cam.cameraType = C.CameraTypes.OrthographicCameraType
        cam.target = center
        cam.eye = C.Point3D.create(*(x + distance*k for x,k in zip(center.asArray(),direction)))
        cam.upVector = C.Vector3D.create(*up)
        cam.isFitView = True
        vp.camera = cam
        vp.fit()
        vp.refresh()
        adsk.doEvents()
        require(vp.saveAsImageFile(str(out/(name+".png")), 1200, 900), name)


def projection(root,out):
    mesh={}
    for b in root.bRepBodies:
        calc=b.meshManager.createMeshCalculator()
        calc.surfaceTolerance=.009
        m=calc.calculate()
        mesh[b.name]=[[round(q*10,6) for q in m.nodeCoordinatesAsDouble],list(m.nodeIndices)]
    (out/'projection.json').write_text(json.dumps(mesh,separators=(',',':')))
