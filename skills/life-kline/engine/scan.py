"""为资料文件夹做一份只读选图索引，文件名和顺序仅供检索。"""
import csv
from pathlib import Path
from PIL import Image,ImageDraw,ImageOps,ImageFont
from tempfile import TemporaryDirectory
from intake import _jpeg,_cell

def inventory(src,out):
    paths=[]
    for f in src.rglob("*"):
        rel=f.relative_to(src)
        if f.is_symlink() or not f.is_file() or any(p.startswith(".") for p in rel.parts) or not f.resolve().is_relative_to(src):
            continue
        paths.append(f)
    pics={".png",".jpg",".jpeg",".heif",".heic",".bmp",".tiff",".tif",".webp",".gif",".avif",".jp2"}
    paths=sorted(paths,key=lambda f:(f.suffix.lower() not in pics,f.as_posix()))
    out.mkdir(parents=True,exist_ok=False)
    font=ImageFont.truetype("/System/Library/Fonts/Supplemental/Songti.ttc",20,index=1)
    with (out/"素材清单.csv").open("w",encoding="utf-8-sig",newline="") as stream, TemporaryDirectory(dir=out) as td:
        writer=csv.writer(stream)
        writer.writerow(["序号","文件路径","类别","像素"])
        count=0
        sheet=None
        for f in paths:
            rel=f.relative_to(src).as_posix()
            if f.suffix.lower() not in pics:
                writer.writerow(["",_cell(rel),f.suffix[1:] or "其他",""])
                continue
            if count%20==0:
                sheet=Image.new("RGB",(1440,1275),"#0a111c")
                draw=ImageDraw.Draw(sheet)
            x,y=(count%4)*360,(count%20//4)*255
            count+=1
            dim=""
            try:
                target=Path(td)/"photo.jpg"
                w,h=_jpeg(f,target)
                dim=f"{w}×{h}"
                with Image.open(target) as im:
                    tile=ImageOps.contain(im,(344,196))
                    sheet.paste(tile,(x+180-tile.width//2,y+105-tile.height//2))
            except ValueError:
                dim="需检查"
            writer.writerow([count,_cell(rel),"图片",dim])
            draw.text((x+13,y+212),f"{count:03d}   {dim}",font=font,fill="#f4cf8e")
            if count%20==0 or count==len(paths) or paths[count].suffix.lower() not in pics:
                sheet.save(out/f"选图-{(count-1)//20+1:02d}.jpg",quality=92)
    print(f"已索引 {count} 张图，另有 {len(paths)-count} 个文件。请按图片内容和资料来源配图。")
