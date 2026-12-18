"""Native section-driven rail constraints. Use a new document or an archive copy."""
from .fusion import C, F, require
from .rail_map import RAILS, match


def _points(root, name):
    curves = root.sketches.itemByName(name).sketchCurves.sketchFittedSplines
    require(curves.count == 1, "expected one spline " + name)
    return list(curves.item(0).fitPoints)


def snapshot(root, job):
    points = {k: _points(root, k) for k in (*job["profiles"], *RAILS)}
    data = {k: dict(points=[[10*x for x in p.worldGeometry.asArray()] for p in row])
            for k, row in points.items()}
    for k in RAILS:
        sk = root.sketches.itemByName(k)
        links = data[k]["links"] = []
        for g in sk.geometricConstraints:
            if "Coincident" not in g.objectType:
                continue
            a, b = g.point, g.entity
            if a.isReference:
                a, b = b, a
            require(b.isReference and b.isLinked, "unlinked coincidence " + k)
            source = b.referencedEntity
            owner = source.parentSketch.name
            links.append([points[k].index(a), owner, points[owner].index(source), True])
        refs = [p for p in sk.sketchPoints if p.isReference]
        require(len(refs) == len(links) and all(p.isLinked for p in refs), "unexpected reference " + k)
    return data


def verify(root, job, record):
    pairs, extra = match(snapshot(root, job), job)
    def signature(rows):
        return [(p["rail"], p["station"], p["node"], p["profile"]) for p in rows]
    require(signature(pairs) == signature(record["pairs"]) and extra == record["extra"]
            and all(p["existing"] for p in pairs), "rail source mismatch")
    return len(pairs)


def _dimension(design, data, pairs, station, role):
    root = design.rootComponent
    sk = root.sketches.itemByName(station)
    if role == "X":
        x = data[station]["points"][0][0]
        param, = [p for p in design.allParameters if p.createdBy == sk.referencePlane
                  and p.unit == "mm" and abs(p.value*10-x) < .00001]
        return param, 1
    pair, = [p for p in pairs if p["station"] == station and p["rail"] == role]
    point = _points(root, station)[pair["profile"]]
    axis = 1 if role == "Side" else 2
    value = point.worldGeometry.asArray()[axis]
    require(abs(value) > 1e-8, "unsigned dimension at origin")
    origin = sk.modelToSketchSpace(C.Point3D.create(0, 0, 0))
    local = sk.modelToSketchSpace(C.Point3D.create(0, int(axis == 1), int(axis == 2)))
    orientation = F.DimensionOrientations
    direction = (orientation.HorizontalDimensionOrientation if abs(local.x-origin.x) > .99
                 else orientation.VerticalDimensionOrientation)
    pos = point.geometry
    label = C.Point3D.create(pos.x-.7, pos.y+.8, 0)
    param = sk.sketchDimensions.addDistanceDimension(sk.originPoint, point, direction, label).parameter
    require(abs(param.value-abs(value)) < 1e-5, "unexpected dimension")
    return param, 1 if value > 0 else -1


def install(design, job, *, controls=(), retrofit=False):
    """Match before writing. On failure discard the working copy. Units of parameters are cm."""
    root = design.rootComponent
    data = snapshot(root, job)
    pairs, extra = match(data, job)
    lofts = root.features.loftFeatures
    record = dict(pairs=pairs, extra=extra, lofts_before_link=lofts.count, controls=[])
    controls = [tuple(c) for c in controls]
    require(len(set(controls)) == len(controls) and all(
        s in job["profiles"] and k in ("X", *RAILS) for s, k in controls), "invalid controls")
    if all(p["existing"] for p in pairs) and not controls:
        return record
    require(bool(lofts.count) == retrofit, "use retrofit only after assembly")
    if retrofit:
        require(design.timeline.markerPosition == design.timeline.count, "expected end of timeline")
        design.timeline.markerPosition = lofts.item(0).timelineObject.index
    try:
        for s, k in controls:
            param, sign = _dimension(design, data, pairs, s, k)
            record["controls"].append([s, k, param.name, param.value, sign])
        for pair in pairs:
            if pair["existing"]:
                continue
            sk = root.sketches.itemByName(pair["rail"])
            source = _points(root, pair["station"])[pair["profile"]]
            node = _points(root, pair["rail"])[pair["node"]]
            linked = sk.include(source)
            require(linked.count == 1 and linked.item(0).isReference, "3D include")
            require(sk.geometricConstraints.addCoincident(node, linked.item(0)), "coincident")
    finally:
        design.timeline.moveToEnd()
        design.computeAll()
    verify(root, job, record)
    return record
