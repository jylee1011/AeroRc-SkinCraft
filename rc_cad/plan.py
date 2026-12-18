"""Validate a half fuselage plan before opening any CAD document."""
import math,re
from .selection import choose,upper_reverse

def need(condition,message):
    if not condition:
        raise ValueError(message)

def numbers(row,size):
    return isinstance(row,list) and len(row)==size and all(type(v) in (int,float) and math.isfinite(v) for v in row)

def prepare(plan):
    if isinstance(plan,dict) and plan.get('version')==7:
        from .crown import prepare_crown
        return prepare_crown(plan)
    if isinstance(plan,dict) and plan.get('version')==6:
        from .screen import prepare_screened
        return prepare_screened(plan)
    if isinstance(plan,dict) and plan.get('version')==5:
        from .hull_plan import prepare_hull
        return prepare_hull(plan)
    if isinstance(plan,dict) and plan.get('version')==4:
        from .complex_plan import prepare_complex
        return prepare_complex(plan)
    if isinstance(plan,dict) and plan.get('version')==3:
        from .transition_plan import prepare_transition
        return prepare_transition(plan)
    if isinstance(plan,dict) and plan.get("version")==2:
        return split_plan(plan)
    return single_plan(plan)

def single_plan(plan):
    need(isinstance(plan,dict) and plan.get("version")==1 and plan.get("unit")=="mm","expected version 1 in mm")
    allowed = "version unit sections profiles rails count strategy protected Upper Lower width checks edit_mm layout rail_link rail_controls".split()
    need(not set(plan).difference(allowed), "unknown input key")
    if "layout" in plan:
        layout = plan["layout"]
        need(isinstance(layout,dict) and set(layout)<= {"canopy","foils","features","required"}, "layout keys")
        def ordered(rows,size):
            return (isinstance(rows,list) and len(rows)>=2 and all(numbers(r,size) for r in rows)
                    and all(b[0]>a[0] for a,b in zip(rows,rows[1:])))
        if "canopy" in layout:
            rows=layout["canopy"]
            need(ordered(rows,4) and all(y>0 and t>b for x,y,t,b in rows), "canopy")
        used=set()
        need(isinstance(layout.get("foils",[]),list),"foils")
        for foil in layout.get("foils",[]):
            need(isinstance(foil,dict) and set(foil)<= {"name","rows","vertical","straight","bend","camber","pattern"}, "foil keys")
            name=foil.get("name")
            need(isinstance(name,str) and name and name not in used and type(foil.get("vertical",False))==bool, "foil name or direction")
            used.add(name)
            rows=foil.get("rows")
            need(ordered(rows,5) and all(b>a and t>0 for v,a,b,h,t in rows), "foil rows")
        from .airframe import validate_layout
        validate_layout(layout)
    sections=plan.get("sections",{})
    names=plan.get("profiles",[])
    need(isinstance(names,list) and len(names)>=2 and all(isinstance(n,str) for n in names) and len(set(names))==len(names),"ordered profiles")
    need(isinstance(sections,dict) and set(names)<=set(sections),"missing profile")
    for name,row in sections.items():
        need(re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,31}',name) and name.lower() not in ('upper','lower','side'),"section name")
        need(isinstance(row,list) and len(row)>=3 and all(numbers(p,3) for p in row),name+" xyz")
        need(all(p[0]==row[0][0] and p[1]>=0 for p in row),name+" X plane or half-width")
        need(row[0][1]==row[-1][1]==0 and row[0][2]<row[-1][2] and max(p[1] for p in row)>0,name+" endpoints")
        need(len(set(map(tuple,row)))==len(row),name+" repeated point")
    stations={n:v[0][0] for n,v in sections.items()}
    xx=[stations[n] for n in names]
    need(all(y-x>1e-5 for x,y in zip(xx,xx[1:])),"non-increasing X")
    need(len(set(stations.values()))==len(stations) and all(xx[0]<=x<=xx[-1] for x in stations.values()),"station range")
    rails=plan.get("rails")
    need(type(rails)==int and rails in (0,2,3),"rails must be 0, 2 or 3")
    mode=plan.get("strategy","distance")
    need(mode in ("distance","upper_reverse"),"strategy")
    need(isinstance(plan.get("protected",{}),dict) and set(plan.get("protected",{}))<=set(names),"protected profiles")
    if isinstance(plan.get("count"),dict):
        need(set(plan["count"])==set(names),"count profiles")
    ids={}
    for n in names:
        row=sections[n]
        count=plan.get("count",len(row))
        if isinstance(count,dict):count=count[n]
        keep=plan.get("protected",{}).get(n,[])
        need(isinstance(keep,list) and all(type(i)==int and 0<=i<len(row) for i in keep),"protected index")
        fixed=upper_reverse(row,keep) if mode=="upper_reverse" else {0,len(row)-1,*keep}
        need(type(count)==int and 3<=count<=len(row),"point budget")
        ids[n]=choose(row,count,fixed)
    extras={}
    for label,size in (("Upper",3),("Lower",3),("width",2)):
        entries=plan.get(label,[])
        used=bool(rails) and (label!="width" or rails==3)
        extras[label]=entries if used else []
        seen=list(stations.values())
        for v in entries:
            need(numbers(v,size) and (v[1]>0 if size==2 else v[1]==0),label+" invalid guide")
            need(xx[0]<v[0]<xx[-1] and all(abs(v[0]-x)>1e-5 for x in seen),label+" duplicate or withheld X")
            seen.append(v[0])
    eligible = bool(plan.get("layout", {}).get("required")) and rails == 3 and not extras["width"]
    link = plan.get("rail_link", "P" if eligible else "independent")
    need(link == "independent" or (eligible and link == "P"), "invalid rail_link or unsupported layout")
    controls = plan.get("rail_controls", [])
    need(isinstance(controls, list) and (not controls or link == "P")
         and all(isinstance(c,list) and len(c)==2 and c[0] in names
                 and c[1] in ("X","Lower","Upper","Side") for c in controls)
         and len({tuple(c) for c in controls}) == len(controls), "invalid rail_controls")
    checks=plan.get("checks",[])
    known=list(xx)+[v[0] for rows in extras.values() for v in rows]
    seen=set()
    for item in checks:
        need(isinstance(item,list) and len(item)==3 and numbers([item[0],item[2]],2) and item[1] in ('upper','lower','top','belly','width'),"check [x,view,target]")
        x,view,_=item
        need(xx[0]<x<xx[-1] and all(abs(x-q)>1e-5 for q in known),"check reuses input X")
        need((x,view) not in seen,"duplicate check")
        seen.add((x,view))
    edit=plan.get('edit_mm',1)
    need(numbers([edit],1) and edit!=0,"edit_mm")
    return dict(ids=ids,stations=stations,sections=sections,profiles=names,rails=rails,edit_mm=edit,
                check_x=sorted({x for x,v,t in checks}),checks=checks,**({"rail_link":link,"rail_controls":controls} if eligible else {}),**extras)

def validate(plan):
    prepare(plan)
    return True

def split_plan(plan):
    """Two strips sharing a chine, with a linked upper guide."""
    fields='chine shoulder horizontal poles edits dense extra'.split()
    need(plan.get('rails')==2 and not {'width','layout','edit_mm'}.intersection(plan),'split rails')
    j=single_plan(dict({k:v for k,v in plan.items() if k not in fields},version=1))
    j.pop('edit_mm')
    j.update(version=2)
    names=j['profiles']
    for key in fields[:4]:
        rows=j[key]=plan.get(key,{})
        expected=set(j['sections'] if key=='chine' else names)
        need(isinstance(rows,dict) and (set(rows)==expected if key in fields[:2] else set(rows)<=expected),key)
    for n,row in j['sections'].items():
        c=j['chine'][n]
        need(type(c)==int and 0<c<len(row)-1 and row[c][1]>0 and row[0][2]<row[c][2]<row[-1][2],'chine point')
        if n not in names:continue
        ids=j['ids'][n]
        need(c in ids and 1<=ids.index(c)<=len(ids)-2,'split budget')
        q=j['shoulder'][n]
        need(numbers(q,3) and q[0]==row[0][0] and q[1]>0 and row[c][2]<q[2]<row[-1][2]
             and all(abs(q[2]-row[i][2])>1e-5 for i in ids if i>c),'shoulder point')
        h=j['horizontal'].get(n,[])
        need(isinstance(h,list) and all(type(i)==int and i in ids and c<i<len(row)-1 for i in h)
             and len(set(h))==len(h),'horizontal index')
        if n in j['poles']:
            p=j['poles'][n]
            need(not h and isinstance(p,list) and len(p)>=4 and all(numbers(v,3) and v[0]==q[0] and v[1]>=0 for v in p)
                 and p[0]==row[c] and p[-1]==row[-1] and p[-2][2]==p[-1][2] and p[-2][1]>0,'pole constraints')
    lo,hi=min(j['stations'].values()),max(j['stations'].values())
    dense=j['dense']=plan.get('dense',[])
    need(isinstance(dense,list) and numbers(dense,len(dense)) and dense==sorted(set(dense)) and all(lo<=x<=hi for x in dense),'dense')
    extra=j['extra']=plan.get('extra',[])
    forbidden=list(j['stations'].values())+[v[0] for v in j['Upper']+j['Lower']]
    need(isinstance(extra,list) and all(numbers(v,2) and lo<v[0]<hi and all(abs(v[0]-x)>1e-5 for x in forbidden) for v in extra)
         and len({v[0] for v in extra})==len(extra),'extra')
    edits=j['edits']=plan.get('edits')
    need(isinstance(edits,list) and edits,'edits')
    used=set()
    for e in edits:
        need(isinstance(e,dict) and e.get('target') in ('fit','chine','shoulder'),'edit target')
        fit=e['target']=='fit'
        need(set(e)==set('name target station axis delta_mm'.split())|({'index'} if fit else set()),'edit fields')
        n=e['station']
        need(n in names and isinstance(e['name'],str) and re.fullmatch('[a-z][a-z0-9_]{0,30}',e['name']) and e['name'] not in used,'edit name or station')
        used.add(e['name'])
        need(e['axis'] in ('y','z') and numbers([e['delta_mm']],1) and e['delta_mm']!=0,'edit delta')
        if fit:
            i=e['index']
            need(type(i)==int and i in j['ids'][n][1:-1] and i!=j['chine'][n] and (n not in j['poles'] or i<j['chine'][n]),'fit target')
    return j
