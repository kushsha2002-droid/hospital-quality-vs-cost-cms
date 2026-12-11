import json, pandas as pd
from pathlib import Path
R=Path(__file__).resolve().parents[1]
df=pd.read_csv(R/"data/hospital_metrics_clean.csv",dtype={"facility_id":str})
res=json.load(open(R/"outputs/results.json"))
rows=df[["facility_id","facility_name","state","mspb","readm_rate","quadrant","ownership","star_rating","mort_rate","psi90"]].round(3).fillna(0).to_dict("records")
html=open(R/"src/dashboard_template.html").read()
keys=("outcomes","n_joined","spearman","spearman_ci","state_fe","quartiles","medians","quadrants")
stars=pd.read_csv(R/"outputs/star_rating_summary.csv").to_dict("records")
html=html.replace("__DATA__",json.dumps(rows)).replace("__RES__",json.dumps({**{k:res[k] for k in keys},"stars":stars}))
(R/"docs").mkdir(exist_ok=True);(R/"docs/index.html").write_text(html)
