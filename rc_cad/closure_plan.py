"""Offline checks for an explicit exterior-only sequence. No CAD imports."""
from .plan import need, numbers
from .airframe import check_roles

# Inputs consumed by these operations must not be referenced afterwards.
CONSUME={"join","stitch","union_cells"}


def validate_recipe(recipe, roles):
    need(isinstance(recipe,dict) and set(recipe)=={"version","steps","output"} and
         recipe["version"]==1 and isinstance(recipe["steps"],list) and recipe["steps"],"closure recipe")
    check_roles(roles,roles)
    live=set(roles)
    used=set(live)
    for step in recipe["steps"]:
        need(isinstance(step,dict),"step")
        op=step.get("op")
        extra={"join":set(),"stitch":set(),"union_cells":{"cells","gain_cm3"},
               "bridge":set(),"plane":{"end"},"cap":{"end"}}
        need(op in extra and set(step)=={"op","parts","name"}|extra[op],"unknown closure operation or arguments")
        name=step["name"]
        need(isinstance(name,str) and name.strip() and name not in used,"duplicate closure role")
        parts=step["parts"]
        need(isinstance(parts,list) and parts and all(isinstance(k,str) for k in parts)
             and len(set(parts))==len(parts),"step parts")
        need(set(parts)<=live,"missing or consumed parts: "+str(sorted(set(parts)-live)))
        if op in CONSUME:
            need(len(parts)>=2,"expected multiple parts")
            live.difference_update(parts)
        if op in ("plane","bridge"):
            need(len(parts)==1,"one source required")
        if op in ("plane","cap"):
            need(step["end"] in ("front","rear"),"unknown end")
        if op=="union_cells":
            need(type(step["cells"]) is int and step["cells"]>=2,"expected cell count")
            need(numbers(step["gain_cm3"],2) and 0<=step["gain_cm3"][0]<step["gain_cm3"][1],
                 "expected volume gain range")
        live.add(name)
        used.add(name)
    need(live=={recipe["output"]},"unconsumed closure roles: "+str(sorted(live)))
    return recipe


def check_cells(step, volumes):
    need(numbers(volumes,step["cells"]) and all(v>0 for v in volumes),
         step["name"]+": ambiguous cells; inspect log before changing recipe")


def check_gain(step,gain):
    lo,hi=step["gain_cm3"]
    need(numbers([gain],1) and lo<gain<=hi,step["name"]+": unexpected volume gain")


def check_solid(rows,name):
    need(len(rows)==1 and rows[0]["name"]==name and rows[0]["solid"] and
         rows[0]["lumps"]==rows[0]["shells"]==1 and rows[0]["free"]==0 and
         rows[0]["volume"]>0 and rows[0]["visible"],"expected one visible closed solid")
