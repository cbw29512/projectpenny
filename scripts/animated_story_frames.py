"""Original 2D character rigs and shot composition."""
import math
from PIL import Image, ImageDraw
from animated_story_sets import W, H, INK, TEAL, GOLD, label, rect, background

MAYA = ("#257b78", "#b87553", "#342d32")
LEO = ("#d59142", "#e1b68e", "#524132")
OTHER = ("#647b9f", "#c89773", "#2b3541")


def character(d, x, y, t, palette, action, direction=1, scale=1):
    """Rig: walking legs, gesturing arms, blinking eyes and speaking mouth."""
    shirt, skin, hair = palette
    def p(dx, dy):
        return (round(x+dx*scale*direction), round(y+dy*scale))
    def line(points, fill=INK, width=9):
        d.line([p(*q) for q in points], fill=fill, width=max(2, round(width*scale)), joint="curve")
    def ellipse(dx, dy, rx, ry, fill):
        a, b = p(dx-rx, dy-ry), p(dx+rx, dy+ry)
        d.ellipse((min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])), fill=fill)
    stride = 21*math.sin(t*5) if action=="walk" else 3*math.sin(t*2)
    line([(0,-64),(-17,-32),(-20+stride,0)], width=11)
    line([(0,-64),(17,-32),(20-stride,0)], width=11)
    ellipse(-20+stride, 0, 12, 5, INK)
    ellipse(20-stride, 0, 12, 5, INK)
    a, b = p(-29,-126), p(29,-60)
    rect(d,(min(a[0],b[0]),a[1],max(a[0],b[0]),b[1]),shirt,11)
    gesture = 16*math.sin(t*3)
    line([(-25,-117),(-42,-93),(-38,-70+gesture)], skin)
    if action in ("phone","wake"):
        line([(25,-117),(43,-95),(43,-131)], skin)
        a,b=p(32,-155),p(53,-123)
        rect(d,(min(a[0],b[0]),a[1],max(a[0],b[0]),b[1]),INK,3)
    else:
        lift = 28 if action in ("talk","react") else 0
        line([(25,-117),(43,-97),(56,-78-lift+gesture)],skin)
    ellipse(0,-151,31,34,skin)
    ellipse(0,-171,31,15,hair)
    blink = t%4.7 < .13
    for eye in (-11,11):
        ellipse(eye,-153,2.6,0.7 if blink else 3.2,INK)
    mouth = 2+3*abs(math.sin(t*10)) if action=="talk" else 2
    ellipse(0,-137,6,mouth,INK)


def frame(scene, t, caption, shot, index, total, duration):
    """Actual motion and alternating camera framing; subtitles are burned in."""
    night = scene["title"].startswith(("19:","20:","21:","23:","00:"))
    img = background(scene["location"], night)
    d = ImageDraw.Draw(img)
    action = scene["action"]
    hero = LEO if "Leo" in scene["narration"] and "Maya" not in scene["narration"] else MAYA
    companion = MAYA if hero == LEO else OTHER
    # Establishing shot, moving two-shot, then a close-up per caption beat.
    if action == "walk":
        x = 200 + 440*((t/max(duration,.1))%1)
    else:
        x = 335 + 12*math.sin(t*.8)
    y = 386 + (3*abs(math.sin(t*5)) if action=="walk" else 0)
    d.ellipse((x-50,385,x+50,400),fill="#64717b")
    character(d,x,y,t,hero,action,1,1.15)
    character(d,650,387,t+.6,companion,"react" if action=="talk" else "talk",-1,.95)
    if action=="react":
        pulse=7*math.sin(t*4)
        label(d,(x+8,145+pulse),"!",42,"#9d3c36","mm")
    if shot%3==1:
        img=img.crop((110,60,810,454)).resize((W,H),Image.Resampling.LANCZOS)
    elif shot%3==2:
        center=max(300,min(660,int(x)))
        img=img.crop((center-280,75,center+280,390)).resize((W,H),Image.Resampling.LANCZOS)
    d=ImageDraw.Draw(img)
    rect(d,(18,15,670,54),"#16283b",8)
    label(d,(32,26),scene["title"],22,"#ffffff")
    rect(d,(775,15,941,54),"#16283b",8)
    label(d,(858,35),f"{index:02d} / {total:02d}",18,"#ffffff","mm")
    d.rectangle((0,532,W,540),fill="#293a48")
    d.rectangle((0,532,int(W*((index-1+t/max(duration,.1))/total)),540),fill=TEAL)
    if caption:
        import textwrap
        lines=textwrap.wrap(caption, width=48)
        height=31*len(lines)+18
        rect(d,(55,510-height,905,510),"#152437",12)
        for j,line in enumerate(lines):
            label(d,(480,510-height+9+j*31),line,25,"#ffffff","ma")
    return img
