"""Offline audit of open skins, master followers and trimmed bands."""
import math,json,hashlib
from .boundary import at,error
from .plan import need
from .transition_plan import stages

def evaluate_stage(j,op,z,d):
    n=len(j['profiles'])
    k={'skin':0,'follow':1,'trim':2}[op]
    roles=[[n,2]]*2+[[2,0]]*k
    ok=not d['faults'] and d['bodies']==[1,2,4][k] and d['roles']==roles
    result=dict(healthy=ok,passed=False)
    if d.get('inspection_error'):
        return dict(result,unmeasured=True)
    line=d['trim' if k==2 else 'boundary']
    spans=d['spans']
    x0,x1=j['profiles'][0][0][0],j['profiles'][-1][0][0]
    need(spans and abs(spans[0][0]-x0)<.0001 and abs(spans[-1][1]-x1)<.0001
         and all(b>a for a,b in spans) and all(abs(a[1]-b[0])<.0001 for a,b in zip(spans,spans[1:])),'coverage')
    need(len(line)>=513 and len(d['master'])==513,'samples')
    result['edges']=len(spans)
    mm={}
    if k<2:
        mm['master']=error(line,d['master'])
    if k==0:
        rows=d['seams']
        need(len(rows)>=129 and all(len(v)==1 for x,v in rows) and len(d['cuts'])==33
             and all(len(c)==514 for c in d['cuts']),'seam samples')
        need(len(d['types'])==2 and all('NurbsSurface' in t for t in d['types']),'surfaces')
        start=j['profiles'][j['vertical'][0]][0][0]
        result['angle_deg']=max(v[0][1] for x,v in rows if x>=start)
        ok=ok and result['angle_deg']<=j['angle_limit_deg']
        mm['seam']=max(v[0][0] for x,v in rows)
    elif k==1:
        mm.update(inner=error(d['inner'],line),outer=error(d['outer'],d['guide']))
    else:
        ok=ok and d['split_count']==2 and len(d['parts'])==4 and not any(p[2] for p in d['parts'])
        mm.update(height=max(abs(d['trim_height']-z),max(abs(p[2]-z) for p in line)),
                  follower=error(d['original'],d['master']),guide=d['old_outer'])
        result['master_to_trim_mm']=error(d['original'],line)
        bands=d['bands']
        need(len(bands)==2,'children')
        for label,b in zip(('front','rear'),bands):
            need(len(b['inner'])>=513 and len(b['outer'])>=513 and len(b['end'])==129,'band coverage')
            mm[label+'_inner']=error(line,b['inner'])
            mm[label+'_outer']=error(d['outer'],b['outer'])
        a,b=[v['end'] for v in bands]
        x=j['trim']['split_x_mm']
        mm['split']=max(error(a,b),error(b,a))
        mm['contact']=max(math.dist(at(ref,x)[1:],end[i]) for end in (a,b)
                          for ref,i in [(line,0),(d['outer'],-1)])
        width=math.dist(bands[-1]['inner'][-1],bands[-1]['outer'][-1])
        mm['width']=abs(width-math.dist(line[-1],d['outer'][-1]))
    need(all(math.isfinite(v) for v in mm.values()),'nonfinite')
    return dict(result,errors_mm=mm,passed=ok and max(mm.values())<=.01)

def check_transition(out,j,r):
    need(list(r['steps'])==[s[0] for s in stages(j)],'stages')
    repaired=[]
    for name,_,op,z,dy in stages(j):
        step=r['steps'][name]
        if dy or name=='follow_back':
            need(step['move']['ok'] and step['move']['residual']<1e-5,'edit')
        if 'repair' in step:
            need(op=='trim' and name.startswith('cut_') and step['repair']['available'],'unexpected repair')
            repaired.append(name)
        for tag in (['failed','final'] if 'repair' in step else ['final']):
            stem=name+('_failed' if tag=='failed' else '')
            meta=step[tag]
            for ext in ('.f3d','.json'):
                buf=(out/(stem+ext)).read_bytes()
                need(buf and hashlib.sha256(buf).hexdigest()==meta[ext],stem+' hash')
            raw=json.loads(buf)
            for phase in ('live','reopen'):
                m=evaluate_stage(j,op,z,raw[phase])
                need(m==meta[phase] and m['passed']==(tag=='final'),stem+' '+phase)
    need(r['metrics']==dict(verified=len(r['steps']),repaired=repaired),'summary')
