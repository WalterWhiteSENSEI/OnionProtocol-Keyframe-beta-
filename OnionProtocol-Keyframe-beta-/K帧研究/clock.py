"""Collect timing edge cases in the original XML, comparing float32 times in one track only."""
from collections import Counter
from xml.etree import ElementTree as ET
from survey import index, raw_xml, single, write_csv, write_json

def main():
    close=[]
    stats=Counter()
    cards=set()
    for row in index:
        if row['Status']!='tracks':
            continue
        xml=ET.fromstring(raw_xml(row))
        duration=single(xml.get('duration'))
        for number,track in enumerate(xml.iter('interpolable')):
            keys=track.findall('keyframe')
            times=[single(k.get('time')) for k in keys]
            assert times and all(a<b for a,b in zip(times,times[1:]))
            stats['ends_at_duration']+=times[-1]==duration
            stats['entirely_after']+=times[0]>duration
            stats['includes_negative']+=times[0]<0
            if times[-1]>duration:
                stats['has_time_after_end']+=1
                if times[0]<duration and duration not in times:
                    stats['segment_spans_end']+=1
                    cards.add(row['Code'])
            stats['submillisecond_pairs']+=sum(b-a<.001 for a,b in zip(times,times[1:]))
            for i,(a,b) in enumerate(zip(times,times[1:])):
                # Local UnityEngine.Mathf::Approximately IL. All nonzero deltas
                # here exceed both possible 8*Epsilon values by many orders.
                diff=single(b-a)
                assert diff>1e-35
                threshold=single(single(1e-6)*max(abs(a),abs(b)))
                if diff<threshold:
                    close.append(dict(scene=row['Code'],track=number,owner=track.get('owner'),
                                model=track.get('id'),left_key=i,left_s=a,right_s=b,
                                delta_s=diff,relative_threshold=threshold,
                                different_xml_values={k:v for k,v in keys[i].attrib.items() if k!='time'}!=
                                                     {k:v for k,v in keys[i+1].attrib.items() if k!='time'}))
    stats.update(end_span_cards=len(cards),approximately_equal_pairs=len(close),
                 approximately_equal_cards=len({r['scene'] for r in close}),
                 approximately_equal_tracks=len({(r['scene'],r['track']) for r in close}),
                 different_xml_values=sum(r['different_xml_values'] for r in close))
    if close:
        write_csv('near-times.csv',close)
    write_json('clock-audit.json',stats)
    print(dict(stats))
    print(close[:1])

if __name__=='__main__':
    main()
