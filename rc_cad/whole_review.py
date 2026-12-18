"""Offline display-mesh checks, never BRep or drawing accuracy. Requires NumPy/Pillow."""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw


def meshes(folder):
    source=json.loads((Path(folder)/"projection.json").read_bytes())
    return {key:np.reshape(v,(-1,3))[np.reshape(f,(-1,3))] for key,(v,f) in source.items()}


def section(triangles,x):
    t=triangles[(triangles[:,:,0].min(1)<x)&(triangles[:,:,0].max(1)>=x)]
    a=t.reshape(-1,3)
    b=np.roll(t,1,axis=1).reshape(-1,3)
    mask=(a[:,0]<x)!=(b[:,0]<x)
    a,b=a[mask],b[mask]
    xyz=a+(b-a)*((x-a[:,0])/(b[:,0]-a[:,0]))[:,None]
    return xyz[:,1:].reshape(-1,2,2)


def crossings(left,right,x):
    """Intersect two collections of segments. Coincident portions are not counted."""
    def cross(u,v):return u[...,0]*v[...,1]-u[...,1]*v[...,0]
    p,q=section(left,x).transpose(1,0,2)[:, :, None, :]
    a,b=section(right,x).transpose(1,0,2)
    with np.errstate(invalid="ignore",divide="ignore"):
        t=cross(a-p,b-a)/cross(q-p,b-a)
        u=cross(a-p,q-p)/cross(q-p,b-a)
    i,j=np.where((t>=0)&(t<=1)&(u>=0)&(u<=1))
    return np.unique((p[i,0]+(q-p)[i,0]*t[i,j,None]).round(3),axis=0).tolist()


def compare(left,right,px_per_mm=2):
    """Shared axes and bounds. Never resize or align each aircraft independently."""
    old,new=(np.vstack(list(m.values())) for m in (left,right))
    report={}
    images=[]
    for view,axes in [('plan',[0,1]),('side',[0,2]),('front',[1,2])]:
        a,b=(v[:,:,axes]*[1,-1] for v in (old,new))
        lo=np.minimum(a.min((0,1)),b.min((0,1)))
        hi=np.maximum(a.max((0,1)),b.max((0,1)))
        size=np.ceil((hi-lo)*px_per_mm).astype(int)+12
        def raster(t):
            image=Image.new("L",tuple(size))
            draw=ImageDraw.Draw(image)
            for xy in np.rint((t-lo)*px_per_mm+6).astype(int).reshape(-1,6).tolist():
                draw.polygon(xy,fill=1)
            return np.asarray(image,dtype=bool)
        p,q=raster(a),raster(b)
        report[view]=dict(iou=float((p&q).sum()/(p|q).sum()),removed_px=int((p&~q).sum()),
                          added_px=int((q&~p).sum()))
        rgb=np.full((*p.shape,3),255,dtype=np.uint8)
        rgb[p&q]=[159,191,202]
        rgb[p&~q]=[202,72,30]
        rgb[q&~p]=[26,79,170]
        images.append(Image.fromarray(rgb))
    canvas=Image.new("RGB",(max(i.width for i in images),sum(i.height for i in images)),"white")
    y=0
    for im in images:
        canvas.paste(im,((canvas.width-im.width)//2,y))
        y+=im.height
    return report,canvas


def main():
    p=argparse.ArgumentParser()
    p.add_argument("reference",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    report,overlay=compare(meshes(args.reference),meshes(args.candidate))
    args.out.mkdir(parents=True,exist_ok=False)
    overlay.save(args.out/"overlay.png")
    (args.out/"comparison.json").write_text(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
