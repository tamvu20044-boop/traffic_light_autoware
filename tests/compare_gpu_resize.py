"""Run on Ubuntu host from the project root. Requires Pillow and running traffic_light_dev."""
import csv, io, math, sqlite3, subprocess, tempfile, os
from pathlib import Path
from PIL import Image, ImageChops, ImageStat, ImageDraw
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))

from extract_failure_cases import camera

CPP=r'''
#include <autoware/tensorrt_yolox/preprocess.hpp>
#include <vector>
#include <iostream>
#include <fstream>
#include <algorithm>
#include <cmath>
using namespace autoware::tensorrt_yolox;
#define CK(x) do{auto e=(x); if(e!=cudaSuccess){std::cerr<<cudaGetErrorString(e);return 1;}}while(0)
int main(){
 std::string id; int w,h; Roi r;
 constexpr int N=416,P=N*N;
 while(std::cin>>id>>w>>h>>r.x>>r.y>>r.w>>r.h){
  std::vector<unsigned char> img(w*h*3),out(P*3),ref(P*3,114);
  if(!std::ifstream(id+".bgr",std::ios::binary).read((char*)img.data(),img.size())) return 2;
  unsigned char* d; float* dst; Roi* box;
  std::vector<float> host(P*3);
  CK(cudaMalloc(&d,img.size())); CK(cudaMalloc(&dst,P*3*sizeof(float))); CK(cudaMalloc(&box,sizeof(Roi)));
  CK(cudaMemcpy(d,img.data(),img.size(),cudaMemcpyHostToDevice));
  CK(cudaMemcpy(box,&r,sizeof(Roi),cudaMemcpyHostToDevice));
  multi_scale_resize_bilinear_letterbox_nhwc_to_nchw32_batch_gpu(dst,d,N,N,3,box,w,h,3,1,1.f,nullptr);
  CK(cudaDeviceSynchronize()); CK(cudaMemcpy(host.data(),dst,P*3*sizeof(float),cudaMemcpyDeviceToHost));
  CK(cudaFree(d)); CK(cudaFree(dst)); CK(cudaFree(box));
  float s=std::min(float(N)/r.w,float(N)/r.h);
  int W=int(s*r.w),H=int(s*r.h);
  std::cout<<id<<" "<<W<<" "<<H<<std::endl;
  for(int y=0;y<N;y++)for(int x=0;x<N;x++)for(int c=0;c<3;c++){
    int k=3*(y*N+x)+2-c;
    float v=host[c*P+y*N+x];
    if(!std::isfinite(v)||v<0||v>255||v!=std::round(v)) return 3;
    out[k]=v;
    if(x>=W||y>=H) continue;
    double u=std::clamp((x+.5)/s-.5,0.,r.w-1.);
    double z=std::clamp((y+.5)/s-.5,0.,r.h-1.);
    int i=int(u),j=int(z);
    auto f=[&](int a,int b){return img[3*((r.y+std::min(b,r.h-1))*w+r.x+std::min(a,r.w-1))+c];};
    double a=u-i,b=z-j;
    ref[k]=std::lround((1-b)*((1-a)*f(i,j)+a*f(i+1,j))+b*((1-a)*f(i,j+1)+a*f(i+1,j+1)));
  }
  if(!std::ofstream(id+".rgb",std::ios::binary).write((char*)out.data(),out.size()))return 4;
  if(!std::ofstream(id+".ref",std::ios::binary).write((char*)ref.data(),ref.size()))return 5;
 }
}
'''
SH=r'''
set -eo pipefail
source scripts/setup_env.sh
base=/opt/autoware/autoware_tensorrt_yolox/lib
localdir=$PWD/install_debug/autoware_tensorrt_yolox/lib
lib=libautoware_tensorrt_yolox_gpu_preprocess.so
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
g++ -x c++ -std=c++17 -O2 - -Isrc/autoware_universe/perception/autoware_tensorrt_yolox/include -I/usr/local/cuda/include -L"$base" -L/usr/local/cuda/lib64 -lautoware_tensorrt_yolox_gpu_preprocess -lcudart -o "$dir/run"
cd "$1"
for mode in Docker Local; do
  path=$base
  if [[ $mode == Local ]]; then path=$localdir; fi
  unset LD_PRELOAD
  export LD_LIBRARY_PATH="$path:/usr/local/cuda/lib64:${LD_LIBRARY_PATH:-}"
  ldd "$dir/run" | grep -F "$path/$lib" >&2
  "$dir/run" < frames > "$mode.sizes"
  while read -r id rest; do mv "$id.rgb" "$id.$mode"; done < frames
done
cmp Docker.sizes Local.sizes
'''
def metrics(a,b,box):
    s=ImageStat.Stat(ImageChops.difference(a,b).crop(box))
    return [round(sum(s.mean)/3,4),round(math.sqrt(sum(s.sum2)/(3*s.count[0])),4),max(v for _,v in s.extrema)]

def main():
    times=[138443128610,138543128611,138643128613,138743128614,138843128615]
    rois={}
    with open('results/baseline_3x_20261229_024929/rois.csv') as f:
        for row in csv.DictReader(f):
            t=int(row['stamp_ns'])
            if t in times and row['stage']=='rough' and row['traffic_light_id']=='43769' and row['traffic_light_type']=='0':
                if t in rois: raise ValueError('duplicate ROI')
                rois[t]=tuple(int(row[k]) for k in ('x_offset','y_offset','width','height'))
    if set(times)!=set(rois): raise ValueError('Missing Rough ROI')
    out=Path('results/bilinear_investigation')
    out.mkdir(exist_ok=True)
    root=Path(tempfile.mkdtemp(prefix='resize_',dir=str(out))).resolve().relative_to(Path.cwd())
    print(root,flush=True)
    db=sqlite3.connect('file:rosbags/tlr_town01_20261228/tlr_town01_0.db3?mode=ro',uri=True)
    seen=set()
    with (root/'frames').open('w') as f:
        for blob, in db.execute('select data from messages where topic_id in (select id from topics where name=?)',('/sensing/camera/traffic_light/image_raw/compressed',)):
            t,data=camera(blob)
            if t not in rois: continue
            if t in seen: raise ValueError('duplicate camera timestamp')
            seen.add(t)
            im=Image.open(io.BytesIO(data)).convert('RGB')
            x,y,w,h=rois[t]
            if not (0<=x<x+w<=im.width and 0<=y<y+h<=im.height): raise ValueError('ROI outside image')
            (root/f'{t}.bgr').write_bytes(im.tobytes('raw','BGR'))
            im.crop((x,y,x+w,y+h)).save(root/f'{t}_crop.png')
            print(t,*im.size,*rois[t],file=f)
    db.close()
    if seen!=set(times): raise ValueError('Missing camera timestamps')
    subprocess.run(['sudo','docker','exec','-i','--user',f'{os.getuid()}:{os.getgid()}','-e','HOME=/tmp','traffic_light_dev','bash','-c',SH,'bash',str(root)],input=CPP,text=True,check=True)
    with (root/'metrics.csv').open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['stamp_ns','source','MAE','RMSE','max_abs'])
        for line in (root/'Local.sizes').read_text().splitlines():
            t,w,h=map(int,line.split())
            def read(k): return Image.frombytes('RGB',(416,416),(root/f'{t}.{k}').read_bytes())
            ref=read('ref')
            sheet=Image.new('RGB',(416*3,450),'#172332')
            for i,k in enumerate(('Docker','Local','ref')):
                im=read(k)
                vals=metrics(im,ref,(0,0,w,h))
                if i<2:
                    writer.writerow([t,k,*vals])
                    print(t,k,'MAE RMSE Max',*vals)
                sheet.paste(im,(416*i,34))
                ImageDraw.Draw(sheet).text((416*i+8,8),f'{k}   {t}   MAE {vals[0]}',fill='white')
            sheet.save(root/f'{t}_compare.png')
    print('Saved:',root)
if __name__=='__main__': main()
