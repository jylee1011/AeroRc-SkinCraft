"""Opt-in Fusion operations for linked guides and multiple open bodies."""
from .fusion import C, F, require, val


def linked_points(sketch, source_points):
    """Project points individually so result order matches the rail stations."""
    result = []
    for point in source_points:
        projected = sketch.project2([point], True)
        require(len(projected) == 1, "ambiguous projection")
        result.append(projected[0])
    return result


def split_pair(root, body, axis, station_mm, names):
    """Split at an absolute coordinate, return the low and high side."""
    require(len(names) == 2 and names[0] != names[1], "two distinct names")
    plane = {"x": root.yZConstructionPlane, "y": root.xZConstructionPlane,
             "z": root.xYConstructionPlane}[axis]
    planes = root.constructionPlanes
    params = planes.createInput()
    params.setByOffset(plane, val(station_mm * getattr(plane.geometry.normal, axis) / 10))
    cutter = planes.add(params)
    cutter.isLightBulbOn = False
    splits = root.features.splitBodyFeatures
    feature = splits.add(splits.createInput(body, cutter, True))
    require(feature.healthState == F.FeatureHealthStates.HealthyFeatureHealthState, "split")
    pair = sorted(feature.bodies, key=lambda b: getattr(b.boundingBox.minPoint, axis))
    require(len(pair) == 2, "expected two bodies")
    for part, name in zip(pair, names):
        part.name = name
    return pair


def stitch(root, bodies, tolerance_mm=0.01):
    """Join only the supplied bodies and reject multiple remaining components."""
    items = C.ObjectCollection.create()
    for body in bodies:
        items.add(body)
    require(items.count >= 2 and tolerance_mm > 0, "stitch inputs")
    stitches = root.features.stitchFeatures
    feature = stitches.add(stitches.createInput(items, val(tolerance_mm / 10)))
    require(feature.healthState == F.FeatureHealthStates.HealthyFeatureHealthState, "stitch")
    require(feature.bodies.count == 1, "unjoined bodies")
    return feature.bodies.item(0)
