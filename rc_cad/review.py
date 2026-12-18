"""Selective review. A requested check always supersedes the provisional label."""
import hashlib
import json
import math
from . import crown as c
from .crest_predict import guarded, locate, inspect, section
from .plan import need

def signature(job):
    return hashlib.sha256(json.dumps(job, sort_keys=True, allow_nan=False).encode()).hexdigest()

def screen(run, design, job, goal, base=None, shift=0):
    """Call after rolling the design back to just before Loft."""
    h = dict(goal=goal, shift=shift)
    h['screen'] = run.inspect(design, job, goal, True)
    h['sketch'] = c.assess(job, h['screen'], (base or h)['screen'])
    if h['sketch'] in ('accept','outline'):
        h['sections'] = inspect(run, design, job, 'N' if base else 'M', section)
    return h

def decide(j, h, base, calibration=None, run=None, design=None):
    """Run and design supply additional section samples on predictor conflict.
    For offline replay the record must already contain those samples.
    """
    if h['sketch'] not in ('accept','outline'):
        return dict(result=h['sketch'],check=False,mode='invalid')
    if not calibration or calibration.get('job') != signature(j) or base['goal'] != calibration.get('base'):
        return dict(result='review',check=True,mode='unverified')
    p=calibration
    shift=h.get('shift',0.)
    if not math.isfinite(shift) or abs(shift)>p['span'] or j['policy']['peak']!=1 or j['policy']['rms']!=.5:
        return dict(result='review',check=True,mode='unverified')
    for key in ('loss','plus','minus'):
        need(len(p[key])==len(c.grid(j)) and all(math.isfinite(x) and x>=0 for x in p[key]),'invalid loss')
    q=guarded(c,j,'U',h,base,run,design)
    loc=locate(c,j,h,base,q,p)
    if not loc['active']:
        return dict(q,mode='U')
    ratio=abs(shift)/p['span']
    other=p['plus' if shift>0 else 'minus']
    blend=[a*(1-ratio)+b*ratio for a,b in zip(p['loss'],other)]
    t=locate(c,j,h,base,q,dict(loss=blend))['top']
    check=q['check']
    if not check and min(t['peak'],loc['top']['peak'])>1.020:
        q['result']='outline'
    elif q['result']=='accept':
        check=check or t['peak']>=.990 or t['rms']>=.495
    else:
        check=check or t['peak']<=1.020
    w=dict(q,mode='W',local=loc,estimate=t,check=check)
    width,z,length=h['goal']
    bw,bz,bl=base['goal']
    if (abs(width-bw)>1e-6 or abs(length-bl)>1e-6 or abs(shift) not in p['shifts']
        or not p['drop'][0]-1e-6<=bz-z<=p['drop'][1]+1e-6):
        return w
    if not check or q['check'] or t['rms']>=.495 or q['guard']['block']:
        return w
    stats=c.evaluate(c.grid(j),h['screen']['rows'],base['screen']['rows'],j['policy'])
    if not stats['above'] or any(v['peak']>=.99 or v['rms']>=.495
            for k,v in stats['curves'].items() if k!='top'):
        return w
    low,high=p['band']
    need(0<low<1<high,'invalid release band')
    if t['peak']<low or t['peak']>high:
        return dict(w,mode='Q',check=False,result='accept' if t['peak']<low else 'outline')
    return w

def neighborhood(x, step, limits, divisions=8):
    """Two original grid steps forward and one aft, clipped to the hull."""
    need(step>0 and isinstance(divisions,int) and divisions>0 and limits[0]<=x<=limits[1],'window')
    return [x+step*i/divisions for i in range(-2*divisions,divisions+1)
            if limits[0]<=x+step*i/divisions<=limits[1]]

def paired_peak(original, candidate):
    need(len(original)==len(candidate)>0,'unpaired cuts')
    values=[]
    for a,b in zip(original,candidate):
        need(a['x']==b['x'] and a['count']==b['count'] and min(a['minY'],b['minY'])>0,'cut mismatch')
        value=abs(a['row'][3]-b['row'][3])
        need(math.isfinite(value),'invalid cut')
        values.append((value,a['x']))
    peak,x=max(values)
    return dict(x=x,peak=peak)

def recheck(cut_pair, x, step, limits, limit, margin, initial):
    """cut_pair(xs, divisions) returns two ordered lists of section_at records.
    This checks the top only. Retain independent width, RMS, link and gap gates.
    """
    need(limit>0 and margin>=0 and math.isfinite(initial),'thresholds')
    if abs(initial-limit)>margin:
        return dict(status='outside-band',peak=initial,x=x)
    def measure(xs,n):
        a,b=cut_pair(xs,n)
        need([r['x'] for r in a]==xs and all(r['count']==n+1 for r in a),'sampling')
        return paired_peak(a,b)
    xs=neighborhood(x,step,limits)
    coarse=measure(xs,3072)
    i=xs.index(coarse['x'])
    fine=measure(xs[max(0,i-1):i+2],12288)
    tol=limit+1e-6
    edge=i in (0,len(xs)-1) and coarse['x'] not in limits
    unstable=edge or (coarse['peak']>tol)!=(fine['peak']>tol)
    return dict(status='review' if unstable else ('outline' if fine['peak']>tol else 'within'),
                coarse=coarse,fine=fine,changed=(initial>tol)!=(fine['peak']>tol))
