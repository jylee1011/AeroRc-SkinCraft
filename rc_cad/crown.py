"""v7 single-crest hull. Pure preparation, acceptance and bracket search in mm."""
import math
from .plan import numbers,need
from .screen import prepare_screened
from .turn import trend
from .envelope import evaluate,grid

NAMES=('MaxBeam','CrownZ','TangentSpan')

def prepare_crown(plan):
    p=plan.copy()
    for key in ('apex','policy','trials','search'):
        need(key in p,'missing '+key)
    apex,policy,trials,search=[p.pop(k) for k in ('apex','policy','trials','search')]
    need('prediction' not in p and 'adjust' not in p,'no rear guard or adjustment')
    j=prepare_screened(dict(p,version=6,prediction='H',adjust=None))
    ids=j['ids']
    need(apex in ids[1:-1] and apex!=j['edit'],'distinct interior apex')
    i=ids.index(apex)
    widths=[a[-1][1] for a in j['profiles']]
    need(all((b-a)*(1 if k<i else -1)>0 for k,(a,b) in enumerate(zip(widths,widths[1:])))
         and abs(widths[i]-j['limits']['width'])<=1e-7,'single maximum')
    need(all(a[-1][2]>a[0][2] and a[-1][2]>0 for a in j['profiles']),'chine above keel')
    need(isinstance(policy,dict) and set(policy)=={'gap','peak','rms','band'}
         and numbers(list(policy.values()),4) and min(policy.values())>0 and policy['rms']<=policy['peak'],'policy')
    need(isinstance(trials,list) and all(numbers(v,3) and min(v)>0 for v in trials),'positive edit triple')
    need(isinstance(search,dict) and set(search)<=set(NAMES),'search axes')
    for name,spec in search.items():
        need(numbers(spec,3) and 0<spec[0]<spec[1] and spec[2]>0,'search [min,max,resolution]')
        if name!='TangentSpan':
            ref=2*widths[i] if name=='MaxBeam' else j['targets'][apex][-1][1]
            need(spec[0]<ref<spec[1],'search must bracket nominal')
    j.update(version=7,extra=[],chine=list(range(len(ids))),apex=apex,policy=policy,trials=trials,search=search)
    return j

def directions(j,line,w):
    t=trend(j,line,w)
    return t['valid']

def sketch_ok(j,rec):
    return (set(rec)=={'base','negative','combo'} and all(
        min(h['minX'],h['minY'])>0 and directions(j,h['points'],2*j['limits']['width'])
        for h in rec.values()) and rec['base']['peak'] is not None and
        rec['base']['peak']<.8*j['limits']['input'])

def width_check(peak,w):
    return math.isfinite(peak['box']) and all(abs(peak[k]['dx'])<=.001 and abs(peak[k]['slope'])<=1e-6 and
               abs(2*peak[k]['y']-w)<=1e-6 for k in ('left','right','rail'))

def needs_cut(peak,w):
    return abs(peak['box']-w)>1e-6 or not width_check(peak,w)

def width_ok(peak,w,section):
    if needs_cut(peak,w):
        if not section or not numbers(section.get('sides'),2) or not math.isfinite(section['x']):return False
        if any(abs(2*v-w)>1e-6 for v in section['sides']):return False
        if abs(section['x']-peak['right']['x'])>.0001:return False
    return width_check(peak,w)

def resolution(j,goal):
    p=j['policy']['peak']
    z0=j['targets'][j['apex']][-1][1]
    shifts=[goal[0]/2-j['limits']['width'],goal[1]-z0]
    return 768 if any(abs(abs(v)-p)<=.0001 for v in shifts) else 384

def assess(j,data,base):
    w,z,l=data['goal']
    if data.get('failure'):return data['failure']
    expected=[j['xs'][j['apex']],w/2,z]
    if (math.dist(data['actual'],data['goal'])>.001 or math.dist(data['anchor'],expected)>.001 or
        abs(data['length']-l)>.001):return 'drive'
    if data['faults']:return 'health'
    if 'peak' in data:
        cross=data['cross']
        need(cross['count']==resolution(j,data['goal'])+1 and cross['x']==expected[0] and
             cross['row']==data['rows'][grid(j).index(expected[0])],'cross replay')
        if cross['minY']<=0:return 'section'
        if not width_ok(data['peak'],w,data.get('cut')):return 'width'
        if (len(data['refs'])!=2 or not all(a for a,v in data['refs']) or
            math.dist([v for a,v in data['refs']],[w/2,z])>.001 or
            len(data['wall'])!=2 or max(abs(v-z) for v in data['wall'])>.001 or
            math.dist(data['section'],expected)>.001 or math.dist(data['crown'],expected)>.001):return 'links'
    else:
        q=data['maximum']
        if abs(q['dx'])>.001 or abs(q['slope'])>1e-6 or abs(2*q['y']-w)>1e-6:return 'peak'
    if not directions(j,data['line'],w):return 'turn'
    metrics=evaluate(grid(j),data['rows'],base['rows'],j['policy'])
    if not metrics['above']:return 'gap'
    return 'accept' if metrics['outline'] else 'outline'

def bounds(base,search,test):
    """Follow each single-axis ray outward. No unchecked extrapolation."""
    out={}
    for name,(lo,hi,tol) in search.items():
        i=NAMES.index(name)
        need(lo<base[i]<hi,'range must surround initial '+name)
        sides=out[name]=[]
        for target in [lo,hi]:
            good=base[i]
            stop=None
            def run(value):
                g=list(base)
                g[i]=value
                return test(g)
            for k in range(1,5):
                x=base[i]+(target-base[i])*k/4
                if not run(x):
                    stop=x
                    break
                good=x
            if stop is not None:
                for _ in range(32):
                    if abs(good-stop)<=tol:break
                    mid=(good+stop)/2
                    if run(mid):good=mid
                    else:stop=mid
            sides.append(dict(accepted=good,rejected=stop))
    return out


def replay(j,val,out):
    records=val['records']
    base=records[0]
    need(numbers(base['goal'],3) and abs(base['goal'][0]-2*j['limits']['width'])<=1e-6 and
         abs(base['goal'][1]-j['targets'][j['apex']][-1][1])<.001,'base dimensions')
    iterator=iter(enumerate(records))
    def consume(goal,export=False):
        i,h=next(iterator,(-1,None))
        need(h and h['goal']==goal and h['screen']['goal']==goal,'missing or reordered trial')
        verdict=assess(j,h['screen'],base['screen'])
        need(('direct' in h)==(verdict=='accept'),'screen bypass')
        if verdict=='accept':
            need(h['direct']['goal']==goal,'direct target')
            verdict=assess(j,h['direct'],base['direct'])
        if export and verdict=='accept':
            need(h['file']=='candidate%03d.f3d'%i and (out/h['file']).stat().st_size>0 and
                 h['reopen']['goal']==goal and assess(j,h['reopen'],base['direct'])=='accept','archive')
        else:need('file' not in h and 'reopen' not in h,'unexpected export')
        need(verdict==h['result'],'trial mismatch')
        return verdict=='accept'
    need(consume(base['goal']),'initial')
    for g in j['trials']:consume(g,True)
    need(bounds(base['goal'],j['search'],consume)==val['ranges'] and next(iterator,None) is None,'ranges')
