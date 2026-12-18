"""Pixel to mm transforms. Pixel Y increases down the page."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class View:
    nose: float
    tail: float
    length_mm: float
    mm_per_pixel: float
    datum: float=0.0

    def __post_init__(self):
        if not all(map(math.isfinite,vars(self).values())) or self.tail==self.nose or min(self.length_mm,self.mm_per_pixel)<=0:
            raise ValueError("invalid registration")

    def x(self,column):
        return (column-self.nose)*self.length_mm/(self.tail-self.nose)

    def z(self,row):
        return (self.datum-row)*self.mm_per_pixel

    def width(self,a,b):
        return abs(a-b)*self.mm_per_pixel/2

    def section(self,column,upper,lower,center,pixels,correct_height=False):
        mid=(pixels[0][1]+pixels[-1][1])/2
        height=pixels[0][1]-pixels[-1][1]
        if height<=0 or lower<=upper:
            raise ValueError("expected bottom to top")
        factor=(lower-upper)/height if correct_height else 1
        return [[self.x(column),(u-center)*self.mm_per_pixel*factor,
                 self.z((upper+lower)/2)+(mid-v)*self.mm_per_pixel*factor] for u,v in pixels]

def ellipse(x,upper,lower,half_width,count=9):
    if upper<=lower or half_width<=0 or count<3:
        raise ValueError("ellipse inputs")
    return [[x,0 if j in (0,count-1) else half_width*math.sin(j*math.pi/(count-1)),
             (upper+lower)/2-(upper-lower)*math.cos(j*math.pi/(count-1))/2] for j in range(count)]
