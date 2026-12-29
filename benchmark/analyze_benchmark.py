#!/usr/bin/env python3
"""Offline, single-camera, single-pass Town01 analysis. Python standard library."""
import argparse, csv, json, statistics, math
from collections import Counter, defaultdict
from pathlib import Path

def stats(values):
    a=sorted(x for x in values if math.isfinite(x))
    if not a: return {"n":0}
    return dict(n=len(a),mean=round(statistics.mean(a),3),median=round(statistics.median(a),3),
                p95=round(a[math.ceil(.95*len(a))-1],3),maximum=round(a[-1],3))

def analyze(folder):
    def read(name):
        with (folder/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
            return list(csv.DictReader(f))
    def write(name,fields,rows):
        with (folder/(name+'.csv')).open('w',encoding='utf-8',newline='') as f:
            writer=csv.writer(f);writer.writerow(fields);writer.writerows(rows)
    stages=['input_compressed','expected','rough','fine','car','pedestrian','merged']
    events={s:defaultdict(list) for s in stages}
    for row in read('events'):
        if row['stage'] in events:
            events[row['stage']][int(row['stamp_ns'])].append(int(row['receive_monotonic_ns']))
    inp=events['input_compressed']
    if not inp: raise ValueError('No input_compressed messages')
    stamps=set(inp)
    result={}
    for s,d in events.items():
        result[s]={'messages':sum(map(len,d.values())),'distinct_stamps':len(d),
          'duplicate_messages':sum(len(v)-1 for v in d.values()),
          'missing_input_stamps':len(stamps-d.keys()),'extra_stamps':len(d.keys()-stamps),
          'input_stamp_coverage_pct':round(100*len(stamps & d.keys())/len(stamps),3)}
    all_stamps=sorted(set().union(*events.values()))
    write('frame_audit',['stamp_ns']+stages,([t]+[len(events[s].get(t,[])) for s in stages] for t in all_stamps))
    for s in ['fine','merged']:
        print(s,'missing stamp_ns (first 20):',sorted(stamps-events[s].keys())[:20])
    result['same_fine_merged_stamp_sets']=events['fine'].keys()==events['merged'].keys()
    def unique(s,t): return len(events[s].get(t,[]))==1
    delta=[(events['merged'][t][0]-inp[t][0])/1e6 for t in stamps
           if unique('input_compressed',t) and unique('merged',t)]
    result['logger_input_to_merged_ms']=stats(delta)
    result['negative_deltas']=sum(x<0 for x in delta)
    result['fine_exec_ms']=stats(float(r['exe_time_ms']) for r in read('timing') if r['exe_time_ms'].strip())
    groups=defaultdict(lambda:defaultdict(list))
    for file in ['rois','signals']:
        for r in read(file):
            key=(int(r['stamp_ns']),r['traffic_light_id'],r['traffic_light_type'])
            groups[r['stage']][key].append(r)
    roi=Counter();colors=Counter();link=Counter();details=[]
    def color(rows):
        c={r['color'] for r in rows if r['color']}
        if not c:return 'empty_elements'
        if len(c)>1:return 'multiple_colors'
        v=c.pop()
        return {'1':'RED','2':'AMBER','3':'GREEN','4':'WHITE','18':'UNKNOWN'}.get(v,'other_'+v)
    for key,rows in groups['merged'].items():
        for row in rows:
            if row['color']: colors[color([row])]+=1
    for key,rows in sorted(groups['expected'].items()):
        t,ident,typ=key
        f=groups['fine'].get(key,[])
        m=groups['merged'].get(key,[])
        if len(rows)!=1 or not unique('expected',t) or not unique('input_compressed',t):
            state='ambiguous_or_unmatched_input'
        elif t not in events['fine']:state='no_fine_message'
        elif not unique('fine',t) or len(f)>1:state='ambiguous_fine'
        elif not f:state='missing_id'
        elif int(f[0]['width'])>0 and int(f[0]['height'])>0:state='nonempty'
        else:state='zero_area'
        label=(color(m) if m else 'missing_signal') if unique('merged',t) else 'missing_or_duplicate_message'
        roi[state]+=1
        if label=='UNKNOWN':link[state]+=1
        details.append([t,ident,typ,rows[0]['width'],rows[0]['height'],state,label])
    write('roi_audit',['stamp_ns','id','type','expected_width','expected_height','fine_state','merged_color'],details)
    result['expected_unique_keys']=len(details)
    result['fine_by_expected_key']=dict(roi)
    result['unknown_only_by_fine_state']=dict(link)
    result['merged_element_colors']=dict(colors)
    total=sum(colors.values())
    result['unknown_element_pct']=round(100*colors['UNKNOWN']/total,3) if total else None
    n=roi['nonempty']+roi['zero_area']
    result['nonempty_pct_of_unambiguous_matched_rois']=round(100*roi['nonempty']/n,3) if n else None
    data=json.dumps(result,ensure_ascii=False,indent=2)
    (folder/'analysis.json').write_text(data+'\n',encoding='utf-8')
    print(data)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    analyze(p.parse_args().folder)
