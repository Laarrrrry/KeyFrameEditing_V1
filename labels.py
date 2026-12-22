"""Transparent mixed text and color emoji lines on the 1080 x 1920 design canvas."""
import re
import subprocess
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont

SYMBOL = r"[\U0001F000-\U0001FAFF\u2600-\u27bf]\ufe0f?[\U0001f3fb-\U0001f3ff]?"
EMOJI = re.compile("("+SYMBOL+"(?:\u200d"+SYMBOL+")*)")


@lru_cache(maxsize=48)
def font(name,size):
    path=subprocess.check_output(["fc-match","-f","%{file}",name],text=True)
    return ImageFont.truetype(path,size)


def graphics(plan):
    for i,c in enumerate(plan["editorial"]):
        if not c.get("disabled") and EMOJI.search(c["text"]):
            yield i,c


def paint(path,c,s):
    size=c.get("font_size",s["card_size"])
    face=font(c.get("font",s["card_font"])+(":bold" if s["bold"] else ""),size)
    emoji=font("Noto Color Emoji",109)
    if "Color Emoji" not in emoji.getname()[0]:
        raise ValueError("Install Noto Color Emoji to render graphical labels")
    side=round(size*c.get("emoji_scale",100)/100)
    height=max(size,side)+max(20,s["outline"]*2)
    lines=[[]]
    palette=dict(pair.split("=") for pair in s["palette"].split())
    index=0
    for para in c["text"].splitlines():
        if lines[-1]:
            lines.append([])
        for j,word in enumerate(para.split()):
            color=c.get("colors",{}).get(str(index),c.get("text_color",s["card_color"]))
            index+=1
            parts=[]
            for part in filter(None,EMOJI.split(word)):
                if EMOJI.fullmatch(part):
                    icon=Image.new("RGBA",(180,160))
                    ImageDraw.Draw(icon).text((0,0),part,font=emoji,embedded_color=True)
                    icon=icon.crop(icon.getbbox())
                    icon.thumbnail((side,side),Image.Resampling.LANCZOS)
                    parts.append((icon,side,color))
                else:
                    parts.append((part,face.getlength(part),palette.get(color,color)))
            row=lines[-1]
            if row and (j%s["words"]==0 or sum(x[1] for x in row+parts)>1000):
                lines.append([])
                row=lines[-1]
            if row:
                row.append((" ",face.getlength(" "),color))
            row.extend(parts)
    image=Image.new("RGBA",(1080,1920))
    draw=ImageDraw.Draw(image)
    y=round(c.get("caption_y",s["card_y"])*19.2-height*(len(lines)-1)/2)
    for row in lines:
        width=sum(x[1] for x in row)
        x=c.get("caption_x",48)*10.8-width/2
        if s["box"]:
            draw.rectangle((x-6,y-height/2,x+width+6,y+height/2),s["outline_color"])
        for value,w,color in row:
            if isinstance(value,str):
                if s["shadow"]:
                    draw.text((x+s["shadow"],y+s["shadow"]),value,font=face,anchor="lm",fill="black")
                draw.text((x,y),value,font=face,anchor="lm",fill=color,stroke_width=s["outline"],stroke_fill=s["outline_color"])
            else:
                image.alpha_composite(value,(round(x+(w-value.width)/2),round(y-value.height/2)))
            x+=w
        y+=height
    image.save(path)
