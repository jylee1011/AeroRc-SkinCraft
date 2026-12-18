"""Single open, X-monotone, right half skin."""
from .fusion import F,xyz,section,patch,anchor,longitudinal,require,verify_points,slice_points

def build(d,job,a,*,controls=None):
    r=d.rootComponent
    profiles={}
    a['ids']={}
    curves=a['curves']={}
    for name in job['profiles']:
        row=job['sections'][name]
        ids=job['ids'][name]
        a['ids'][name]=ids
        curves[name]=[row[i] for i in ids]
        profiles[name]=section(r,name,xyz(curves[name]))
    rails=[]
    if job['rails']:
        for name,i in [('Lower',0),('Upper',-1)]:
            curves[name]=sorted([curves[p][i] for p in profiles]+job[name])
            rails.append(longitudinal(r,name,xyz(curves[name])))
    if job['rails']==3:
        pts=[anchor(obj,False) for obj in profiles.values()]
        extra=[]
        for x,w in job['width']:
            lo,hi=next((l,h) for l,h in zip(pts,pts[1:]) if l[0]<x<h[0])
            extra.append([x,w,lo[2]+(hi[2]-lo[2])*(x-lo[0])/(hi[0]-lo[0])])
        curves['Side']=sorted(pts+extra)
        rails.append(longitudinal(r,'Side',xyz(curves['Side'])))
    if controls is None:
        controls = job.get("rail_controls", ())
    if job.get("rail_link") == "P":
        from .rail_link import install
        a["linkage"] = install(d, job, controls=controls)
    elif controls:
        raise ValueError("controls require rail_link P")
    patch(r,list(profiles.values()),rails,'HalfSkin')
def health(d):
    d.computeAll()
    r=d.rootComponent
    f=r.features.loftFeatures.item(0)
    return {'healthy':f.healthState==F.FeatureHealthStates.HealthyFeatureHealthState,'message':f.errorOrWarningMessage,'bodies':r.bRepBodies.count,'roles':[f.loftSections.count,f.centerLineOrRails.count]}
def save(d,out,k):
    em=d.exportManager
    require(em.execute(em.createFusionArchiveExportOptions(str(out/(k+'.f3d')))),'export')
def inspect(d,job,a,edited=False):
    meta=health(d)
    require(meta['healthy'] and meta['bodies']==1,str(meta))
    require(meta['roles']==[len(job['profiles']),job['rails']],'roles')
    r=d.rootComponent
    b=r.bRepBodies.item(0)
    require(b.faces.count==1 and not b.isSolid,'topology')
    f=b.faces.item(0)
    meta['type']=f.geometry.objectType
    for name,pts in a['curves'].items():
        actual=r.sketches.itemByName(name).sketchCurves.sketchFittedSplines.item(0)
        target=xyz(pts)
        if edited and name==job['profiles'][0]:target[1].z+=job['edit_mm']/10
        if edited and name=='Side' and 'repair' in a:target[0]=xyz([a['repair']])[0]
        verify_points(actual,target)
    def cut(x,n):return [[p.y*10,p.z*10] for p in slice_points(f,x,n)]
    meta['sections']={n:cut(x,384) for n,x in job['stations'].items()}
    meta['checks']=[]
    for x in job['check_x']:
        row=cut(x,192)
        meta['checks'].append([x,max(z for y,z in row),min(z for y,z in row),max(y for y,z in row)])
    return meta
