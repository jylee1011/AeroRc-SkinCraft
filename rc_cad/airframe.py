"""Pure geometry and contracts for the whole-aircraft v1 layout (mm)."""
import math
import re
from .plan import need, numbers


def straight(rows, anchors):
    """Extend the two visible section rows, including height and thickness."""
    need(isinstance(anchors, list) and len(anchors) == 2 and
         all(type(i) is int for i in anchors) and 0 <= anchors[0] < anchors[1] < len(rows),
         "straight requires two ordered row indices")
    a, b = [rows[i] for i in anchors]
    return [[v] + [x+(y-x)*(v-a[0])/(b[0]-a[0]) for x,y in zip(a[1:],b[1:])]
            for v,*_ in rows]


def foil_rows(item):
    rows = item["rows"]
    return straight(rows, item["straight"]) if "straight" in item else rows


def ordinate(u, z, camber):
    le, te = camber
    return z + le*max(0, 1-u/.32) + te*max(0, (u-.32)/.68)


def profiles(feature):
    """Return full XYZ rows. Arches span both sides; side arcs run top to bottom."""
    kind = feature["kind"]
    result = []
    for row in feature["rows"]:
        if kind == "arch":
            x,w,t,b = row
            power = feature.get("power", 1)
            points = [[x, -w*math.cos(a), b+(t-b)*math.sin(a)**power]
                      for a in (j*math.pi/8 for j in range(9))]
        elif kind == "side":
            x,y,w,t,b,tilt = row
            if feature.get("reverse"):
                y,tilt,t,b=y+tilt,-tilt,b,t
            n=feature.get("intervals",8)
            points = [[x, y+tilt*j/n+w*math.sin(j*math.pi/n),
                       (t+b+(t-b)*math.cos(j*math.pi/n))/2] for j in range(n+1)]
        elif kind == "glazing":
            x,center,w,h,angle = row
            points = [[x,w*math.sin(a),center+h*math.cos(a)]
                      for a in (math.radians(j*angle/5) for j in range(-5,6))]
        else:
            raise ValueError("not an open profile: "+kind)
        result.append(points)
    return result


def expected(layout):
    """Enumerate every role, including explicit names for reflected/pattern copies."""
    roles = ["HalfSkin","HalfSkinMirror"]
    if "canopy" in layout:
        roles.append("Canopy")
    for item in layout.get("foils",[]):
        name = item["name"]
        roles.append(name)
        if not item.get("vertical"):
            roles.append(name+"Mirror")
        roles.extend(name+str(j) for j in range(2,item.get("pattern",1)+1))
    for f in layout.get("features",[]):
        roles.append(f["name"])
        if f.get("mirror"):
            roles.append(f["name"]+"Mirror")
    return roles


def check_roles(wanted, found):
    need(isinstance(wanted,list) and wanted and all(isinstance(k,str) for k in wanted),
         "required part list")
    need(len(set(wanted))==len(wanted) and len(set(found))==len(found),"duplicate body role")
    missing,extra = set(wanted)-set(found),set(found)-set(wanted)
    need(not missing and not extra, f"missing parts {sorted(missing)}, unexpected {sorted(extra)}")


def validate_layout(layout):
    for f in layout.get("foils",[]):
        need(all(x2>x1 and t>0 for _,x1,x2,_,t in foil_rows(f)), "invalid projected foil")
        need(numbers(f.get("camber",[0,0]),2),"foil camber")
        if "pattern" in f:
            need(f.get("vertical") and type(f["pattern"]) is int and 2<=f["pattern"]<=32,
                 "axial pattern requires a vertical seed")
        if "bend" in f:
            g=f["bend"]
            need(not f.get("vertical") and numbers(g,4) and g[2]>g[3]
                 and f["rows"][0][0]<g[1]<f["rows"][1][0], "bend guide placement")
    features=layout.get("features",[])
    need(isinstance(features,list),"features list")
    widths={"arch":4,"side":6,"glazing":5,"revolve":2}
    for f in features:
        need(isinstance(f,dict) and isinstance(f.get("name"),str)
             and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}",f["name"]), "feature role")
        kind=f.get("kind")
        need(isinstance(kind,str) and kind in widths, "unsupported feature "+str(kind))
        allowed={"kind","name","rows"}|{"arch":{"power","crown"},"side":{"mirror","intervals","reverse"}}.get(kind,set())
        need(set(f)<=allowed and type(f.get("mirror",False)) is bool
             and type(f.get("reverse",False)) is bool and type(f.get("crown",False)) is bool,"feature options "+f["name"])
        rows=f.get("rows")
        need(isinstance(rows,list) and len(rows)>=2 and all(numbers(r,widths[kind]) for r in rows),
             "invalid rows "+f["name"])
        if kind=="revolve":
            need(len(rows)>=3 and all(y>=0 for x,y in rows) and
                 len(set(map(tuple,rows)))==len(rows),"revolution outline")
            continue
        need(all(a[0]<b[0] for a,b in zip(rows,rows[1:])),"feature station order")
        if kind=="arch":
            need(numbers([f.get("power",1)],1) and f.get("power",1)>0 and
                 all(w>0 and t>b for x,w,t,b in rows),"arch")
        elif kind=="side":
            need(type(f.get("intervals",8)) is int and 2<=f.get("intervals",8)<=128,"intervals")
            need(all(w!=0 and t>b for x,y,w,t,b,tilt in rows),"side arc")
        else:
            need(all(w>0 and h>0 and 0<a<180 for x,c,w,h,a in rows),"glazing")
    if "required" in layout:
        check_roles(layout["required"],expected(layout))
    else:
        need("features" not in layout and all(set(f)<={"name","rows","vertical"}
             for f in layout.get("foils",[])), "extended layout requires required part list")
