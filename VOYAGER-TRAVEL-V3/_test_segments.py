import urllib.request, json

url = "http://127.0.0.1:8000/api/routes/all-segments?from_lat=13.1007&from_lng=77.5963&from_name=Yelahanka&dest_lat=12.9716&dest_lng=77.5946&dest_name=MG%20Road&group_size=1"
resp = urllib.request.urlopen(url, timeout=120)
data = json.load(resp)

print("Status:", data.get("status"))
d = data.get("data", {})
print("Total Segments:", d.get("total_segments"))

segs = d.get("segments", [])
for s in segs:
    print(f'Seg {s["segment_index"]}: from={s["from"]["name"]}, direct={len(s.get("direct_options",[]))}, dests={len(s.get("destinations",[]))}')

if segs:
    first = segs[0]
    ds = first.get("destinations", [])
    for dstop in ds[:5]:
        s = dstop["stop"]
        print(f'  Dest: {s["name"]} ({s["type"]}) reach={len(dstop.get("reach_options",[]))} transit={len(dstop.get("transit_options",[]))}')
        trans = dstop.get("transit_options", [])
        for t in trans[:3]:
            print(f'    Transit: {t.get("mode")} {t.get("route_number","")} -> {t.get("to","")} fare={t.get("fare")} dur={t.get("duration_minutes")}')
            if t.get("next_transit"):
                print(f'      next_transit: {len(t["next_transit"])} options')
            if t.get("final_options"):
                print(f'      final: {len(t["final_options"])} options')
