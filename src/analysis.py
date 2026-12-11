"""Hospital quality vs. price: load CMS files, build SQL tables, run stats, save charts + tables."""
import sqlite3, sys, json, re
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
import statsmodels.formula.api as smf
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

RAW_U, RAW_M, RAW_G, RAW_C = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"outputs"; OUT.mkdir(exist_ok=True)

def snake(c): return re.sub(r"[^a-z0-9]+","_",c.lower()).strip("_")
u = pd.read_csv(RAW_U, dtype=str); u.columns=[snake(c) for c in u.columns]
m = pd.read_csv(RAW_M, dtype=str); m.columns=[snake(c) for c in m.columns]
g = pd.read_csv(RAW_G, dtype=str); g.columns=[snake(c) for c in g.columns]
cp = pd.read_csv(RAW_C, dtype=str); cp.columns=[snake(c) for c in cp.columns]
con = sqlite3.connect(":memory:")
u.to_sql("unplanned",con,index=False); m.to_sql("mspb",con,index=False); g.to_sql("geninfo",con,index=False); cp.to_sql("comp",con,index=False)
con.executescript((ROOT/"sql/01_build.sql").read_text())
df = pd.read_sql("select * from hospital_metrics",con)
df["facility_id"]=df.facility_id.str.zfill(6)
quart = pd.read_sql("select * from spend_quartiles",con)
state = pd.read_sql("select * from state_scorecard",con)

res = {}
res["n_hospitals_readm"]=int(u[u.measure_id=="Hybrid_HWR"].shape[0])
res["n_hospitals_mspb"]=int(m.shape[0])
res["n_joined"]=len(df)
rho,p = stats.spearmanr(df.mspb,df.readm_rate)
r,_ = stats.pearsonr(df.mspb,df.readm_rate)
rng=np.random.default_rng(7); bs=[]
for _ in range(2000):
    s=df.sample(len(df),replace=True,random_state=int(rng.integers(1e9)))
    bs.append(stats.spearmanr(s.mspb,s.readm_rate)[0])
res.update(spearman=rho,spearman_p=p,spearman_ci=[np.percentile(bs,2.5),np.percentile(bs,97.5)],pearson=r)
# regression: readmission ~ mspb, then with state fixed effects, weighted by discharges
d2=df.dropna(subset=["discharges"]).copy()
m1=smf.ols("readm_rate ~ mspb",df).fit(cov_type="HC3")
m2=smf.ols("readm_rate ~ mspb + C(state)",df).fit(cov_type="HC3")
m3=smf.wls("readm_rate ~ mspb + C(state)",d2,weights=d2.discharges).fit(cov_type="HC3")
for k,mm in (("ols",m1),("state_fe",m2),("state_fe_weighted",m3)):
    res[k]={"coef_per_0.10_mspb":mm.params["mspb"]/10,"ci":[mm.conf_int().loc["mspb",0]/10,mm.conf_int().loc["mspb",1]/10],"p":mm.pvalues["mspb"],"r2":mm.rsquared}
# peer-group analysis
peer={}
for nm,sub in (("acute_care",df[df.hospital_type=="Acute Care Hospitals"]),("critical_access",df[df.hospital_type=="Critical Access Hospitals"])):
    rr,pp=stats.spearmanr(sub.mspb,sub.readm_rate); peer[nm]={"n":len(sub),"spearman":rr,"p":pp}
for nm,sub in df[df.hospital_type=="Acute Care Hospitals"].groupby("ownership"):
    rr,pp=stats.spearmanr(sub.mspb,sub.readm_rate); peer["acute_"+nm]={"n":len(sub),"spearman":rr,"p":pp}
ac=df[df.hospital_type=="Acute Care Hospitals"]
m4=smf.ols("readm_rate ~ mspb + C(state) + C(ownership)",ac).fit(cov_type="HC3")
peer["acute_fe_state_ownership"]={"coef_per_0.10_mspb":m4.params["mspb"]/10,"ci":[m4.conf_int().loc["mspb",0]/10,m4.conf_int().loc["mspb",1]/10],"p":m4.pvalues["mspb"],"n":len(ac)}
res["peer"]=peer
own=df.groupby("ownership").agg(hospitals=("mspb","size"),avg_mspb=("mspb","mean"),avg_readm=("readm_rate","mean")).round(3)
own.to_csv(OUT/"ownership_summary.csv")
typ=df.groupby("hospital_type").agg(hospitals=("mspb","size"),avg_mspb=("mspb","mean"),avg_readm=("readm_rate","mean")).round(3); typ.to_csv(OUT/"type_summary.csv")
st=df.dropna(subset=["star_rating"]); stars=st.groupby("star_rating").agg(hospitals=("mspb","size"),avg_mspb=("mspb","mean"),avg_readm=("readm_rate","mean")).round(3)
stars.to_csv(OUT/"star_rating_summary.csv"); res["star_spearman_mspb"]=stats.spearmanr(st.mspb,st.star_rating)[0]; res["star_spearman_readm"]=stats.spearmanr(st.readm_rate,st.star_rating)[0]; res["n_star"]=len(st)
print(own,typ,stars,sep="\n")
# second and third outcomes: mortality and patient safety
out={}
for col,label in (("mort_rate","hospital_wide_mortality"),("psi90","patient_safety_composite")):
    x=df.dropna(subset=[col]); rr,pp=stats.spearmanr(x.mspb,x[col])
    bs=[stats.spearmanr(*x.sample(len(x),replace=True,random_state=i)[["mspb",col]].T.values)[0] for i in range(500)]
    mm=smf.ols(f"{col} ~ mspb + C(state) + C(ownership)",x).fit(cov_type="HC3")
    out[label]={"n":len(x),"spearman":rr,"ci":[np.percentile(bs,2.5),np.percentile(bs,97.5)],"p":pp,"fe_coef_per_0.10":mm.params["mspb"]/10,"fe_ci":[mm.conf_int().loc["mspb",0]/10,mm.conf_int().loc["mspb",1]/10],"fe_p":mm.pvalues["mspb"]}
res["outcomes"]=out
mc=cp[cp.measure_id.str.startswith("MORT_30")].copy(); mc["score"]=pd.to_numeric(mc.score,errors="coerce"); mc["facility_id"]=mc.facility_id.str.zfill(6)
rows=[]
for mid,gq in mc.groupby("measure_id"):
    x=gq.dropna(subset=["score"]).merge(df[["facility_id","mspb"]],on="facility_id"); rr,pp=stats.spearmanr(x.mspb,x.score); rows.append((mid,gq.measure_name.iloc[0],len(x),rr,pp))
pd.DataFrame(rows,columns=["measure_id","measure","hospitals","spearman","p"]).to_csv(OUT/"mortality_condition_correlations.csv",index=False)
b=df.dropna(subset=["mort_rate"]); mxx=df.mspb.median()
res["no_better_on_both"]={"n":int(((b.mspb>mxx)&(b.readm_rate>b.readm_rate.median())&(b.mort_rate>b.mort_rate.median())).sum()),"of":len(b)}
# quadrants (median split)
mx,mr=df.mspb.median(),df.readm_rate.median()
df["quadrant"]=np.select([(df.mspb>mx)&(df.readm_rate>mr),(df.mspb>mx)&(df.readm_rate<=mr),(df.mspb<=mx)&(df.readm_rate>mr)],
                         ["High cost / High readmissions","High cost / Low readmissions","Low cost / High readmissions"],"Low cost / Low readmissions")
quad=df.quadrant.value_counts()
res["quadrants"]=quad.to_dict(); res["medians"]={"mspb":mx,"readm":mr}
# top-decile on both
t=df[(df.mspb>=df.mspb.quantile(.9))&(df.readm_rate>=df.readm_rate.quantile(.9))]
res["top_decile_both"]=len(t)
res["quartiles"]=quart.to_dict("records")
# condition-level (spending vs each readmission measure)
cond=u[u.measure_id.str.startswith("READM_30")].copy()
cond["score"]=pd.to_numeric(cond.score,errors="coerce"); cond["facility_id"]=cond.facility_id.str.zfill(6)
rows=[]
for mid,g in cond.groupby("measure_id"):
    x=g.dropna(subset=["score"]).merge(df[["facility_id","mspb"]],on="facility_id")
    if len(x)>100:
        rr,pp=stats.spearmanr(x.mspb,x.score); rows.append((mid,g.measure_name.iloc[0],len(x),rr,pp))
condr=pd.DataFrame(rows,columns=["measure_id","measure","hospitals","spearman","p"])
state["rank_cost"]=state.avg_mspb.rank(ascending=False).astype(int)
df.to_csv(ROOT/"data/hospital_metrics_clean.csv",index=False)
quart.to_csv(OUT/"spend_quartiles.csv",index=False); state.sort_values("avg_mspb",ascending=False).to_csv(OUT/"state_scorecard.csv",index=False)
condr.to_csv(OUT/"condition_correlations.csv",index=False)
df[df.quadrant=="High cost / High readmissions"].sort_values(["mspb"],ascending=False).to_csv(OUT/"high_cost_high_readmit_hospitals.csv",index=False)
json.dump(res,open(OUT/"results.json","w"),indent=2,default=float)

fig,axs=plt.subplots(1,3,figsize=(13,4))
for ax,(col,lab) in zip(axs,(("readm_rate","Readmission rate (%)"),("mort_rate","Hospital-wide 30-day death rate (%)"),("psi90","Patient safety index (PSI 90)"))):
    x=df.dropna(subset=[col]); ax.scatter(x.mspb,x[col],s=6,alpha=.3,c="#2c6fbb",lw=0); bb=np.polyfit(x.mspb,x[col],1); xs=np.linspace(x.mspb.min(),x.mspb.max(),50); ax.plot(xs,np.polyval(bb,xs),c="k")
    ax.set_xlabel("Spending index"); ax.set_ylabel(lab); ax.set_title(f"rho = {stats.spearmanr(x.mspb,x[col])[0]:.2f}",loc="left")
fig.tight_layout(); fig.savefig(OUT/"spending_vs_three_outcomes.png",dpi=160); plt.close()
# charts
plt.rcParams.update({"font.size":11,"axes.spines.top":False,"axes.spines.right":False})
fig,ax=plt.subplots(figsize=(8,5.5))
cols={"High cost / High readmissions":"#c0392b","High cost / Low readmissions":"#e08e0b","Low cost / High readmissions":"#7f8c8d","Low cost / Low readmissions":"#1f7a5a"}
for q,g in df.groupby("quadrant"): ax.scatter(g.mspb,g.readm_rate,s=9,alpha=.45,c=cols[q],label=f"{q} ({len(g)})",lw=0)
ax.axvline(mx,c="k",lw=.6,ls="--");ax.axhline(mr,c="k",lw=.6,ls="--")
b=np.polyfit(df.mspb,df.readm_rate,1);xs=np.linspace(df.mspb.min(),df.mspb.max(),50);ax.plot(xs,np.polyval(b,xs),c="k",lw=1.5)
ax.set_xlabel("Medicare spending per beneficiary (1.00 = national median)");ax.set_ylabel("Hospital-wide 30-day readmission rate (%)")
ax.set_title("Hospitals that cost Medicare more do not have fewer readmissions",loc="left",fontweight="bold");ax.legend(fontsize=8,frameon=False)
fig.tight_layout();fig.savefig(OUT/"scatter_cost_vs_readmissions.png",dpi=160);plt.close()
fig,ax=plt.subplots(figsize=(6.5,4.2))
ax.bar(["Q1\nlowest cost","Q2","Q3","Q4\nhighest cost"],quart.avg_readm_rate,color=["#1f7a5a","#7aa89a","#c9a37a","#c0392b"])
for i,v in enumerate(quart.avg_readm_rate): ax.text(i,v+.03,f"{v:.2f}%",ha="center")
ax.set_ylim(15,17);ax.set_ylabel("Avg readmission rate (%)");ax.set_title("Readmissions rise with spending quartile",loc="left",fontweight="bold")
fig.tight_layout();fig.savefig(OUT/"readmissions_by_spend_quartile.png",dpi=160);plt.close()
s2=state.sort_values("avg_mspb")
fig,ax=plt.subplots(figsize=(7,8));ax.scatter(s2.avg_mspb,s2.avg_readm_rate,s=s2.hospitals*3,alpha=.5,c="#2c6fbb")
for _,rw in s2.iterrows(): ax.annotate(rw.state,(rw.avg_mspb,rw.avg_readm_rate),fontsize=8,ha="center",va="center")
ax.set_xlabel("Avg MSPB");ax.set_ylabel("Avg readmission rate (%)");ax.set_title("States (15+ hospitals)",loc="left",fontweight="bold")
fig.tight_layout();fig.savefig(OUT/"state_map_scatter.png",dpi=160);plt.close()
print(json.dumps(res,indent=1,default=float));print(condr.to_string());print(state.sort_values("avg_mspb").head(5).to_string());print(state.sort_values("avg_mspb").tail(5).to_string())
