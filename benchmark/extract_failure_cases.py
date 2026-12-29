#!/usr/bin/env python3
"""Offline Town01 inspection. Read-only SQLite, uncompressed ROS 2 CDR1 CompressedImage."""
import argparse, csv, io, sqlite3, struct
from pathlib import Path
from collections import defaultdict, Counter
from PIL import Image, ImageDraw

def camera(blob):
    if blob[:2] not in (b'\x00\x01', b'\x00\x00'):
        raise ValueError("Expected CDR1")
    endian = '<' if blob[1] else '>'
    sec, ns = struct.unpack_from(endian+'iI', blob, 4)
    pos = 12
    for _ in range(2):  # frame_id and format, including NUL
        n, = struct.unpack_from(endian+'I', blob, pos)
        pos = (pos+4+n+3) & ~3
    n, = struct.unpack_from(endian+'I', blob, pos)
    data = blob[pos+4:pos+4+n]
    if len(data)!=n or ns>=10**9:
        raise ValueError("Malformed camera record")
    return sec*10**9+ns, data

def rows(path):
    with path.open(newline='',encoding='utf-8-sig') as f:
        yield from csv.DictReader(f)

def key(r):
    return int(r['stamp_ns']),r['id'],r['type']

def group(r):
    s=r['fine_state']
    if s=='no_fine_message': return 'F_missing'
    if s=='zero_area':
        h=int(r['expected_height'])
        return 'A_large' if h>=50 else 'B_medium' if h>=10 else 'C_small'
    if s=='nonempty':
        if r['merged_color']=='UNKNOWN': return 'D_unknown'
        if r['merged_color'] in ('RED','GREEN','AMBER','WHITE'): return 'E_color'
    return 'X_review'

def render(im,k,r,boxes):
    w,h=im.size
    sheet=Image.new('RGB',(2*w,h+90),'#162130')
    sheet.paste(im,(0,90))
    overlay=im.copy()
    d=ImageDraw.Draw(overlay)
    info=ImageDraw.Draw(sheet)
    t,i,typ=k
    info.text((8,3),f'ID {i}   type {typ}   stamp_ns {t}   {r["fine_state"]}   merged {r["merged_color"]}',fill='white')
    for j,(stage,color) in enumerate([('rough','#ffdf00'),('expected','#238aff'),('fine','#00ff57')]):
        b=boxes.get(stage)
        info.text((8,20+j*15),stage+'  '+(str(b) if b else 'NO ROW'),fill=color)
        if b:
            x,y,a,bh=b
            if a>0 and bh>0:
                d.rectangle((x,y,x+a-1,y+bh-1),outline=color,width=1)
    if r['fine_state']=='zero_area' and 'expected' in boxes:
        x,y,_,_=boxes['expected']
        # Marker outside the ROI where possible; never invent a fine box.
        x,y=max(5,x-6),max(5,y-6)
        for sign in (-1,1):
            d.line((x-4,y-4*sign,x+4,y+4*sign),fill='#ff3030',width=2)
        info.text((w,43),'Red X = zero-area fine ROI',fill='#ff7777')
    info.text((8,70),'ORIGINAL',fill='white')
    info.text((w,70),'OVERLAY    (x, y, width, height)',fill='white')
    sheet.paste(overlay,(w,90))
    return sheet

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('db',type=Path)
    p.add_argument('--topic',default='/sensing/camera/traffic_light/image_raw/compressed')
    p.add_argument('--limit',type=int,default=15,help='Target per group; 0 selects all')
    args=p.parse_args()
    root=args.folder
    audit={}
    groups=defaultdict(list)
    for r in rows(root/'roi_audit.csv'):
        k=key(r)
        if k in audit: raise ValueError(f'Duplicate audit key {k}')
        audit[k]=r
        groups[group(r)].append(k)
    chosen={key(r) for r in rows(root/'review_samples.csv')}
    if not chosen<=audit.keys(): raise ValueError('Samples do not match audit')
    for name,ks in groups.items():
        ks.sort()
        n=args.limit
        if name=='F_missing' or n<=0 or len(ks)<=n: chosen.update(ks)
        else: chosen.update(ks[round(j*(len(ks)-1)/max(1,n-1))] for j in range(n))
    seq=sorted(k for k in audit if k[1:] == ('43769','0'))
    context=set()
    for j in range(1,len(seq)):
        a,b=seq[j-1:j+1]
        if b[0]-a[0]<=150000000 and {audit[a]['fine_state'],audit[b]['fine_state']}=={'nonempty','zero_area'}:
            context.update(seq[max(0,j-3):j+3])
    chosen.update(context)
    boxes=defaultdict(dict)
    for r in rows(root/'rois.csv'):
        k=int(r['stamp_ns']),r['traffic_light_id'],r['traffic_light_type']
        if k not in chosen: continue
        s=r['stage']
        if s in boxes[k]: raise ValueError(f'Duplicate {k} {s}')
        boxes[k][s]=tuple(int(r[x]) for x in ('x_offset','y_offset','width','height'))
    wanted=defaultdict(list)
    for k in sorted(chosen): wanted[k[0]].append(k)
    db=sqlite3.connect(args.db.resolve().as_uri()+'?mode=ro',uri=True)
    topics=db.execute('SELECT id,type,serialization_format FROM topics WHERE name=?',(args.topic,)).fetchall()
    if len(topics)!=1 or topics[0][1:]!=('sensor_msgs/msg/CompressedImage','cdr'):
        raise ValueError(f'Check camera topic and format: {topics}')
    images={}
    for blob, in db.execute('SELECT data FROM messages WHERE topic_id=?',(topics[0][0],)):
        stamp,data=camera(blob)
        if stamp in wanted:
            if stamp in images: raise ValueError(f'Duplicate camera stamp {stamp}')
            images[stamp]=data
    db.close()
    out=root/('inspection_all' if args.limit==0 else 'inspection')
    out.mkdir(exist_ok=True)
    count=Counter()
    with (out/'index.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['stamp_ns','id','type','group','fine_state','merged_color','transition_context','file'])
        for stamp,keys in sorted(wanted.items()):
            im=Image.open(io.BytesIO(images[stamp])).convert('RGB') if stamp in images else None
            for k in keys:
                r=audit[k]
                name=group(r)
                path=''
                if im is not None:
                    path=Path(name)/f'{k[1]}_{stamp:018d}_{k[2]}.png'
                    (out/name).mkdir(exist_ok=True)
                    sheet=render(im,k,r,boxes[k])
                    sheet.save(out/path,compress_level=2)
                    count[name]+=1
                    if k in context:
                        folder=out/'timeline_43769'
                        folder.mkdir(exist_ok=True)
                        link=folder/path.name
                        if not link.exists(): link.symlink_to(Path('..')/path)
                writer.writerow([*k,name,r['fine_state'],r['merged_color'],int(k in context),path])
    print('Matched camera timestamps:',len(images),'/',len(wanted))
    print('Saved cases:',dict(sorted(count.items())))
    print('43769 context cases:',len(context))
    print('Index:',out/'index.csv')
    if len(images)!=len(wanted):
        raise SystemExit('Missing camera timestamps. Check empty file entries in index.csv')
if __name__=='__main__': main()
