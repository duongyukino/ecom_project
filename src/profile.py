from __future__ import annotations

import html
import os
from pathlib import Path

import numpy as np
import pandas as pd
os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parents[1] / "reports" / ".mplconfig"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.stats import chi2_contingency, kruskal

from src.utils import FIGURES_DIR, TABLES_DIR, load_rules
from src.standardize import EXTRA_CATEGORY_MAP, _map_category_group


def save(df: pd.DataFrame, name: str) -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(TABLES_DIR / f"{name}.csv", index=False, encoding="utf-8-sig")


def translated_products(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    products = tables["olist_products_dataset"].copy()
    products["product_category_name"] = (
        products["product_category_name"]
        .astype("string")
        .str.strip()
        .str.lower()
        .fillna("unknown")
    )
    if "product_category_name_english" not in products:
        if "product_category_name_translation" in tables:
            trans = tables["product_category_name_translation"][
                ["product_category_name", "product_category_name_english"]
            ].copy()
            trans["product_category_name"] = (
                trans["product_category_name"].astype("string").str.strip().str.lower()
            )
            trans["product_category_name_english"] = (
                trans["product_category_name_english"].astype("string").str.strip().str.lower()
            )
            trans = trans.drop_duplicates("product_category_name")
            products = products.merge(trans, on="product_category_name", how="left", validate="m:1")
        else:
            products["product_category_name_english"] = pd.Series(
                pd.NA, index=products.index, dtype="string"
            )

    products["product_category_name_english"] = (
        products["product_category_name_english"]
        .astype("string")
        .str.strip()
        .str.lower()
        .fillna(products["product_category_name"].map(EXTRA_CATEGORY_MAP))
        .fillna(products["product_category_name"])
    )
    products["category_group"] = products["product_category_name_english"].map(_map_category_group)
    return products


def profiling(tables: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    table_rows, col_rows, top_rows = [], [], []
    for table, df in tables.items():
        data = df.drop(columns=[c for c in ["_source_file", "_source_row"] if c in df])
        n = len(data)
        table_rows.append({"table": table, "rows": n, "columns": len(data.columns), "memory_mb": round(data.memory_usage(deep=True).sum()/1e6, 3),
                           "null_cells": int(data.isna().sum().sum()), "null_pct_cells": round(100*data.isna().sum().sum()/max(1,data.size), 4)})
        for col in data.columns:
            s = data[col]; vc = s.value_counts(dropna=True).head(5)
            rec = {"table": table, "column": col, "dtype": str(s.dtype), "null_count": int(s.isna().sum()), "null_pct": round(100*s.isna().mean(), 4),
                   "distinct": int(s.nunique(dropna=True)), "cardinality_ratio": round(s.nunique(dropna=True)/max(1,n), 6),
                   "min": np.nan, "max": np.nan, "mean": np.nan, "median": np.nan, "std": np.nan}
            if pd.api.types.is_numeric_dtype(s):
                rec.update({"min": s.min(), "max": s.max(), "mean": s.mean(), "median": s.median(), "std": s.std()})
            col_rows.append(rec)
            for rank, (value, count) in enumerate(vc.items(), start=1):
                top_rows.append({"table": table, "column": col, "rank": rank, "value": str(value), "count": int(count), "pct_non_null": round(100*count/max(1,int(s.notna().sum())),4)})
    table_profile, col_profile = pd.DataFrame(table_rows), pd.DataFrame(col_rows)
    save(table_profile,"table_overview"); save(col_profile,"column_profile"); save(pd.DataFrame(top_rows),"top5_values")
    return table_profile, col_profile


def missing_report(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    config=load_rules(); rows=[]; cross=[]
    for name,df in tables.items():
        for col in df.columns:
            n=int(df[col].isna().sum())
            if not n: continue
            classification="needs_review"
            rationale="Thiếu chưa phân loại; cần kiểm tra nghiệp vụ"
            if name=="olist_orders_dataset" and col in config["date_columns"].get(name,[]):
                classification="status_dependent"
                rationale="Ngày giao thiếu có thể hợp lệ với đơn chưa giao/hủy; cần đối chiếu order_status"
            elif name=="olist_order_reviews_dataset" and col in {"review_comment_title","review_comment_message"}:
                classification="structurally_optional"
                rationale="Khách hàng không bắt buộc nhập nội dung review"
            elif name=="olist_products_dataset" and col in {"product_category_name","product_name_lenght","product_description_lenght","product_photos_qty"}:
                classification="clustered_missing"
                rationale="Các thuộc tính mô tả sản phẩm có thể cùng thiếu theo cụm"
            rows.append({"table":name,"column":col,"null_count":n,"null_pct":round(100*n/max(1,len(df)),4),"classification":classification,"interpretation":rationale})
        if name=="olist_orders_dataset" and "order_status" in df:
            cols=[c for c in config["date_columns"][name] if c in df]
            m=df[cols].isna().assign(order_status=df.order_status).groupby("order_status",dropna=False).sum(numeric_only=True)
            for status,row in m.iterrows():
                for col,count in row.items(): cross.append({"table":name,"order_status":status,"column":col,"null_count":int(count),"status_rows":int((df.order_status==status).sum())})
        if name=="olist_products_dataset":
            cluster=[c for c in ["product_category_name","product_name_lenght","product_description_lenght","product_photos_qty"] if c in df]
            if cluster:
                n=int(df[cluster].isna().all(axis=1).sum())
                cross.append({"table":name,"order_status":"all_description_fields_missing","column":";".join(cluster),"null_count":n,"status_rows":len(df)})
    miss=pd.DataFrame(rows); save(miss,"missing_values"); save(pd.DataFrame(cross),"missingness_crosstab")
    # Missingness overview heatmap from column null percentages.
    if len(miss):
        pivot=miss.pivot(index="table",columns="column",values="null_pct").fillna(0)
        fig,ax=plt.subplots(figsize=(max(8,min(18,0.7*len(pivot.columns))),max(3,0.5*len(pivot.index))))
        im=ax.imshow(pivot.values,aspect="auto",cmap="magma",vmin=0)
        ax.set_yticks(range(len(pivot.index)),pivot.index); ax.set_xticks(range(len(pivot.columns)),pivot.columns,rotation=70,ha="right",fontsize=7)
        ax.set_title("Missingness theo bảng/cột (% rows)"); fig.colorbar(im,ax=ax,label="% null"); fig.tight_layout(); fig.savefig(FIGURES_DIR/"missingness_heatmap.png"); plt.close(fig)
    # Use missingno when installed; keep the custom heatmap as a no-extra-dependency fallback.
    try:
        import missingno as msno
        for name in ("olist_orders_dataset", "olist_products_dataset"):
            if name not in tables: continue
            sample=tables[name].drop(columns=[c for c in ["_source_file","_source_row"] if c in tables[name]]).sample(min(5000,len(tables[name])),random_state=13)
            fig,ax=plt.subplots(figsize=(10,4)); msno.matrix(sample,ax=ax, sparkline=False); fig.tight_layout(); fig.savefig(FIGURES_DIR/f"missingno_{name}.png"); plt.close(fig)
    except ImportError:
        pass
    return miss


def duplicate_and_relations(tables: dict[str,pd.DataFrame]) -> None:
    config=load_rules(); rows=[]; rel=[]
    for name,df in tables.items():
        business=df.drop(columns=[c for c in ["_source_file","_source_row"] if c in df])
        rows.append({"table":name,"level":"full_row","key":"all business columns","duplicate_rows":int(business.duplicated().sum()),"distinct_keys":int(len(business.drop_duplicates()))})
        keys=config["primary_keys"].get(name,[])
        if keys:
            rows.append({"table":name,"level":"primary_key","key":"+".join(keys),"duplicate_rows":int(df.duplicated(keys).sum()),"distinct_keys":int(df[keys].drop_duplicates().shape[0])})
        if name=="olist_customers_dataset":
            rows.append({"table":name,"level":"business_near_duplicate","key":"customer_unique_id","duplicate_rows":int(df.duplicated(["customer_unique_id"]).sum()),"distinct_keys":int(df.customer_unique_id.nunique())})
    for child,col,parent,pcol in config["foreign_keys"]:
        c=tables[child]; p=tables[parent]
        freq=c.groupby(col,dropna=False).size()
        rel.append({"child_table":child,"child_key":col,"parent_table":parent,"parent_key":pcol,"child_rows":len(c),"parent_rows":len(p),"orphan_rows":int((~c[col].isin(p[pcol]) & c[col].notna()).sum()),"rows_per_parent_mean":round(float(freq.mean()),4),"rows_per_parent_median":round(float(freq.median()),4),"max_rows_per_parent":int(freq.max()) if len(freq) else 0,"relationship":"1-to-many"})
    for parent,child,key in [("orders","olist_order_items_dataset","order_id"),("orders","olist_order_payments_dataset","order_id"),("orders","olist_order_reviews_dataset","order_id")]:
        if child in tables:
            f=tables[child].groupby(key).size(); rel.append({"child_table":child,"child_key":key,"parent_table":"olist_orders_dataset","parent_key":key,"child_rows":len(tables[child]),"parent_rows":len(tables["olist_orders_dataset"]),"orphan_rows":int((~tables[child][key].isin(tables["olist_orders_dataset"][key])).sum()),"rows_per_parent_mean":round(float(f.mean()),4),"rows_per_parent_median":round(float(f.median()),4),"max_rows_per_parent":int(f.max()),"relationship":"1-to-many; cardinality distribution shown"})
    save(pd.DataFrame(rows),"duplicate_report"); save(pd.DataFrame(rel),"relationship_cardinality")


def datatype_formats(tables:dict[str,pd.DataFrame])->None:
    config=load_rules(); rows=[]
    for table,df in tables.items():
        for col in [c for c in df if c not in {"_source_file","_source_row"}]:
            expected="string"
            if col in config["date_columns"].get(table,[]): expected="datetime %Y-%m-%d %H:%M:%S"
            elif col in config["identifier_columns"].get(table,[]) or "zip" in col.lower(): expected="string identifier / preserve leading zero"
            elif pd.api.types.is_numeric_dtype(df[col]): expected="numeric"
            actual=str(df[col].dtype); invalid=0; detail=""
            if "datetime" in expected:
                invalid=int((df[col].notna() & pd.to_datetime(df[col],errors="coerce").isna()).sum())
            elif expected=="string identifier / preserve leading zero" and "zip" in col.lower():
                invalid=int((df[col].notna() & ~df[col].astype("string").str.fullmatch(r"\d{5}",na=False)).sum()); detail="zip prefix phải là 5 chữ số"
            elif col.endswith("_state"):
                invalid=int((df[col].notna() & ~df[col].astype("string").str.fullmatch(r"[A-Za-z]{2}",na=False)).sum()); detail="state code 2 chữ cái"
            rows.append({"table":table,"column":col,"actual_dtype":actual,"expected_format":expected,"invalid_format_count":invalid,"format_note":detail})
    save(pd.DataFrame(rows),"datatype_format_report")


def outliers_anomalies(tables:dict[str,pd.DataFrame])->None:
    rows=[]
    for table,df in tables.items():
        numeric=df.drop(columns=[c for c in ["_source_file","_source_row"] if c in df]).select_dtypes(include=np.number)
        for col in numeric:
            x=numeric[col].dropna()
            if len(x)<10 or x.nunique()<2: continue
            q1,q3=x.quantile([.25,.75]); iqr=q3-q1
            med=x.median(); mad=float((x-med).abs().median())
            robust_z=(0.6745*(x-med)/mad) if mad else pd.Series(0,index=x.index)
            transformed=np.log1p(x) if x.min()>=0 and x.skew()>1 else x
            transformed_mad=float((transformed-transformed.median()).abs().median())
            transformed_z=(0.6745*(transformed-transformed.median())/transformed_mad) if transformed_mad else pd.Series(0,index=transformed.index)
            iqr_mask=(x<q1-1.5*iqr)|(x>q3+1.5*iqr)
            rows.append({"table":table,"column":col,"method":"IQR 1.5x","lower_bound":q1-1.5*iqr,"upper_bound":q3+1.5*iqr,"outlier_count":int(iqr_mask.sum()),"outlier_pct":round(100*iqr_mask.mean(),4),"median":med,"mad":mad,"robust_z_abs_gt_3_5":int((robust_z.abs()>3.5).sum()),"log1p_robust_z_abs_gt_3_5":int((transformed_z.abs()>3.5).sum()),"robust_z_transform":"log1p" if transformed is not x else "raw","handling":"flag only; do not delete valid long-tail records"})
    save(pd.DataFrame(rows),"outlier_report")
    anomalies=[]; anomaly_rows=[]; items=tables["olist_order_items_dataset"]
    freight=items.freight_value > 3*items.price
    anomalies.append({"anomaly":"freight > 3x price","table":"olist_order_items_dataset","rows":int(freight.sum()),"pct":round(100*freight.mean(),4),"severity":"review"})
    freight_rows=items.loc[freight,[c for c in ["_source_file","_source_row","order_id","order_item_id","product_id","seller_id","price","freight_value"] if c in items]].copy(); freight_rows["anomaly"]="freight > 3x price"; anomaly_rows.append(freight_rows)
    order_counts=items.groupby("order_id").size()
    anomalies.append({"anomaly":"order has >= 20 items","table":"olist_order_items_dataset","rows":int((order_counts>=20).sum()),"pct":round(100*(order_counts>=20).mean(),4),"severity":"review"})
    large_orders=order_counts[order_counts>=20].rename("item_count").reset_index(); large_orders["anomaly"]="order has >= 20 items"; anomaly_rows.append(large_orders)
    o=tables["olist_orders_dataset"]
    purchase=pd.to_datetime(o.order_purchase_timestamp,errors="coerce"); delivery=pd.to_datetime(o.order_delivered_customer_date,errors="coerce")
    days=(delivery-purchase).dt.total_seconds()/86400
    anomalies.append({"anomaly":"delivery duration < 0 or > 200 days","table":"olist_orders_dataset","rows":int(((days<0)|(days>200)).sum()),"pct":round(100*((days<0)|(days>200)).mean(),4),"severity":"review"})
    duration_mask=(days<0)|(days>200)
    duration_rows=o.loc[duration_mask,[c for c in ["_source_file","_source_row","order_id","order_status","order_purchase_timestamp","order_delivered_customer_date"] if c in o]].copy(); duration_rows["delivery_days"]=days.loc[duration_mask]; duration_rows["anomaly"]="delivery duration < 0 or > 200 days"; anomaly_rows.append(duration_rows)
    # Daily order count anomaly screen using robust MAD score.
    daily=purchase.dropna().dt.floor("D").value_counts().sort_index()
    if len(daily):
        dmed=daily.median(); dmad=(daily-dmed).abs().median(); score=(.6745*(daily-dmed)/dmad) if dmad else daily*0
        anomalies.append({"anomaly":"daily order volume robust z > 3.5","table":"olist_orders_dataset","rows":int((score.abs()>3.5).sum()),"pct":round(100*(score.abs()>3.5).mean(),4),"severity":"review"})
        abnormal_days=score[score.abs()>3.5].rename("orders").reset_index(); abnormal_days["anomaly"]="daily order volume robust z > 3.5"; anomaly_rows.append(abnormal_days)
        daily.rename_axis("date").rename("orders").reset_index().to_csv(TABLES_DIR/"daily_order_volume.csv",index=False)
        fig,ax=plt.subplots(figsize=(11,4)); daily.plot(ax=ax,color="#4C78A8",lw=1)
        ax.set_title("Đơn hàng theo ngày"); ax.set_ylabel("Số đơn"); ax.grid(alpha=.2); fig.tight_layout(); fig.savefig(FIGURES_DIR/"daily_order_volume.png"); plt.close(fig)
    save(pd.DataFrame(anomalies),"business_anomaly_report")
    # Multivariate anomaly screen, subsampled for predictable runtime; flagged only.
    try:
        from sklearn.ensemble import IsolationForest
        products=translated_products(tables)
        features=items.merge(products[["product_id","product_weight_g","product_length_cm","product_height_cm","product_width_cm"]],on="product_id",how="left")
        features["volume_cm3"]=features["product_length_cm"]*features["product_height_cm"]*features["product_width_cm"]
        x=features[["price","freight_value","product_weight_g","volume_cm3"]].dropna()
        if len(x)>100_000: x=x.sample(100_000,random_state=17)
        if len(x)>100:
            model=IsolationForest(contamination="auto",random_state=17,n_estimators=100,n_jobs=-1).fit(x)
            pred=model.predict(x)
            save(pd.DataFrame([{"table":"olist_order_items_dataset + products","features":"price,freight_value,product_weight_g,volume_cm3","method":"IsolationForest","sample_size":len(x),"anomaly_count":int((pred<0).sum()),"anomaly_pct":round(100*(pred<0).mean(),4),"handling":"flag only"}]),"multivariate_anomaly_report")
            flagged=x.loc[pred<0].copy(); flagged["_sampled_row_index"]=flagged.index
            context=features.loc[flagged.index,[c for c in ["_source_file","_source_row","order_id","order_item_id","product_id","seller_id"] if c in features]]
            flagged=pd.concat([context,flagged],axis=1); flagged["anomaly"]="IsolationForest multivariate"; anomaly_rows.append(flagged.reset_index(drop=True))
    except ImportError:
        pass
    if anomaly_rows:
        save(pd.concat(anomaly_rows,ignore_index=True,sort=False),"anomaly_records")


def distributions(tables:dict[str,pd.DataFrame])->None:
    rows=[]
    for table,df in tables.items():
        df=df.drop(columns=[c for c in ["_source_file","_source_row"] if c in df])
        for col in df.select_dtypes(include=np.number):
            x=df[col].dropna()
            if not len(x): continue
            sample=x.sample(min(len(x),5000),random_state=7)
            if len(sample)>=8 and sample.nunique()>1:
                from scipy.stats import normaltest
                normal_stat,normal_p=normaltest(sample)
            else: normal_stat,normal_p=np.nan,np.nan
            rows.append({"table":table,"column":col,"count":len(x),"mean":x.mean(),"median":x.median(),"std":x.std(),"skewness":x.skew(),"kurtosis":x.kurt(),"dagostino_stat_sampled":normal_stat,"dagostino_p_sampled":normal_p,"normality_sample_size":len(sample),"suggest_log1p":bool(x.min()>=0 and x.skew()>1)})
            if x.nunique()>1:
                from scipy.stats import gaussian_kde
                fig,(ax,bx)=plt.subplots(2,1,figsize=(6,4.8),gridspec_kw={"height_ratios":[4,1]})
                plot_sample=x.sample(min(len(x),100_000),random_state=7)
                ax.hist(plot_sample,bins=40,density=True,color="#4C78A8",alpha=.6)
                if sample.std()>0:
                    grid=np.linspace(sample.quantile(.01),sample.quantile(.99),180)
                    try: ax.plot(grid,gaussian_kde(sample)(grid),color="#E15759",lw=1.5)
                    except (ValueError,np.linalg.LinAlgError): pass
                bx.boxplot(plot_sample,vert=False,showfliers=False); bx.set_yticks([])
                ax.set_title(f"{table}: {col} — histogram + KDE + boxplot"); ax.set_xlabel(col); ax.set_ylabel("Density"); fig.tight_layout(); fig.savefig(FIGURES_DIR/f"dist_{table}_{col}.png"); plt.close(fig)
        for col in df.select_dtypes(include=["object","string"]):
            if df[col].nunique(dropna=True)>100: continue
            counts=df[col].value_counts(dropna=False)
            values=counts.head(14).copy()
            if len(counts)>14: values.loc["Other (remaining)"]=int(counts.iloc[14:].sum())
            if len(values):
                fig,ax=plt.subplots(figsize=(7,3.5)); values.sort_values().plot.barh(ax=ax,color="#F28E2B")
                ax.set_title(f"{table}: {col} (top 15)"); ax.set_xlabel("Count"); fig.tight_layout(); fig.savefig(FIGURES_DIR/f"dist_{table}_{col}.png"); plt.close(fig)
    save(pd.DataFrame(rows),"numeric_distribution_stats")
    # Review score skew/J-shape as a highlighted distribution.
    score=tables["olist_order_reviews_dataset"].review_score.value_counts().sort_index()
    score.rename_axis("review_score").rename("reviews").reset_index().to_csv(TABLES_DIR/"review_score_distribution.csv",index=False)
    fig,ax=plt.subplots(figsize=(5,3.5)); score.plot.bar(ax=ax,color="#E15759"); ax.set_title("Review score distribution"); ax.set_xlabel("Score"); ax.set_ylabel("Reviews"); fig.tight_layout(); fig.savefig(FIGURES_DIR/"review_score_distribution.png"); plt.close(fig)


def pareto(tables: dict[str, pd.DataFrame]) -> None:
    products = translated_products(tables)
    items = tables["olist_order_items_dataset"].merge(
        products[["product_id", "product_category_name_english", "category_group"]],
        on="product_id",
        how="left",
    )
    orders = tables["olist_orders_dataset"]
    customer = tables["olist_customers_dataset"][["customer_id", "customer_unique_id", "customer_state"]]
    enriched = (
        items.merge(orders[["order_id", "customer_id"]], on="order_id", how="left")
        .merge(customer, on="customer_id", how="left")
    )
    dims = [
        ("product_category_name_english", "category"),
        ("category_group", "category_group"),
        ("seller_id", "seller"),
        ("customer_unique_id", "customer"),
        ("customer_state", "state"),
    ]
    summary = []
    for col, label in dims:
        p = (
            enriched.groupby(col, dropna=False)
            .agg(revenue=("price", "sum"), orders=("order_id", "nunique"), items=("order_id", "size"))
            .reset_index()
            .sort_values("revenue", ascending=False)
        )
        p["revenue_share_pct"] = 100 * p.revenue / p.revenue.sum()
        p["cumulative_revenue_pct"] = p.revenue_share_pct.cumsum()
        p["cumulative_entity_pct"] = 100 * np.arange(1, len(p) + 1) / max(1, len(p))
        p["at_or_before_80pct"] = p.cumulative_revenue_pct.shift(fill_value=0) < 80
        target = int(np.searchsorted(p.cumulative_revenue_pct.to_numpy(), 80, side="left") + 1) if len(p) else 0
        top20_k = max(1, round(len(p) * 0.2)) if len(p) else 0
        summary.append({
            "dimension": label,
            "entities": len(p),
            "entities_to_reach_80pct": target,
            "entity_share_to_reach_80pct_pct": round(100 * target / max(1, len(p)), 2),
            "top_20pct_revenue_share_pct": round(float(p.iloc[:top20_k].revenue_share_pct.sum()), 2) if len(p) else np.nan,
            "top_entity": str(p.iloc[0][col]) if len(p) else "",
            "top_entity_revenue_share_pct": float(p.iloc[0].revenue_share_pct) if len(p) else np.nan,
        })
        save(p, f"pareto_{label}")
    save(pd.DataFrame(summary), "pareto_summary")


def cramers_v(x:pd.Series,y:pd.Series)->float:
    tab=pd.crosstab(x,y).to_numpy(); n=tab.sum()
    if n==0 or min(tab.shape)<2:return np.nan
    expected=np.outer(tab.sum(axis=1),tab.sum(axis=0))/n
    chi2=np.divide((tab-expected)**2,expected,out=np.zeros_like(expected,dtype=float),where=expected>0).sum()
    phi2=chi2/n; r,k=tab.shape
    phi2corr=max(0,phi2-((k-1)*(r-1))/(n-1)) if n>1 else phi2
    rcorr=r-((r-1)**2)/(n-1) if n>1 else r; kcorr=k-((k-1)**2)/(n-1) if n>1 else k
    return float(np.sqrt(phi2corr/max(1e-12,min(kcorr-1,rcorr-1))))


def correlations(tables:dict[str,pd.DataFrame])->None:
    orders=tables["olist_orders_dataset"]; items=tables["olist_order_items_dataset"]; products=tables["olist_products_dataset"]
    customers=tables["olist_customers_dataset"]; sellers=tables["olist_sellers_dataset"]; products=translated_products(tables)
    # Dimension-dimension Cramer's V, joining at the appropriate shared grain.
    item_geo=items.merge(orders[["order_id","customer_id"]],on="order_id",how="inner").merge(customers[["customer_id","customer_state"]],on="customer_id",how="left").merge(sellers[["seller_id","seller_state"]],on="seller_id",how="left").merge(products[["product_id","product_category_name_english"]],on="product_id",how="left")
    payment=tables["olist_order_payments_dataset"]
    item_geo=item_geo.merge(payment[["order_id","payment_type"]],on="order_id",how="left")
    pairs=[("customer_state","seller_state"),("product_category_name_english","payment_type"),("product_category_name_english","customer_state"),("product_category_name_english","seller_state")]
    rows=[]; matrix=pd.DataFrame(np.eye(len(pairs)),index=[f"{x} × {y}" for x,y in pairs],columns=[f"{x} × {y}" for x,y in pairs])
    for a,b in pairs:
        data=item_geo[[a,b]].dropna(); contingency=pd.crosstab(data[a],data[b])
        _,pvalue,_,_=chi2_contingency(contingency) if min(contingency.shape)>1 else (np.nan,np.nan,0,None)
        rows.append({"dimension_1":a,"dimension_2":b,"measure":"bias-corrected Cramer's V","value":cramers_v(data[a],data[b]),"n":len(data),"chi_square_p_value":pvalue})
    save(pd.DataFrame(rows),"correlation_dimension_dimension")
    vmat=pd.DataFrame(np.nan,index=sorted({p[0] for p in pairs}|{p[1] for p in pairs}),columns=sorted({p[0] for p in pairs}|{p[1] for p in pairs}))
    for row in rows:
        vmat.loc[row["dimension_1"],row["dimension_2"]]=row["value"]
        vmat.loc[row["dimension_2"],row["dimension_1"]]=row["value"]
    arr = vmat.to_numpy(copy=True)
    np.fill_diagonal(arr, 1.0)
    vmat = pd.DataFrame(arr, index=vmat.index, columns=vmat.columns)
    fig,ax=plt.subplots(figsize=(7,5)); im=ax.imshow(vmat.values,vmin=0,vmax=1,cmap="viridis")
    ax.set_xticks(range(len(vmat.columns)),vmat.columns,rotation=35,ha="right"); ax.set_yticks(range(len(vmat.index)),vmat.index)
    for i in range(len(vmat.index)):
        for j in range(len(vmat.columns)):
            if pd.notna(vmat.iloc[i,j]): ax.text(j,i,f"{vmat.iloc[i,j]:.2f}",ha="center",va="center",color="white" if vmat.iloc[i,j]<.65 else "black")
    ax.set_title("Cramer's V — Dimension × Dimension"); fig.colorbar(im,ax=ax); fig.tight_layout(); fig.savefig(FIGURES_DIR/"cramers_v_heatmap.png"); plt.close(fig)
    # Dimension-fact group tests; eta-squared accompanies Kruskal-Wallis p-value.
    dimfact=item_geo[["product_category_name_english","customer_state","seller_state","price","freight_value"]].dropna()
    tests=[]
    for dim,fact in [("product_category_name_english","price"),("customer_state","freight_value"),("seller_state","freight_value")]:
        groups=[g[fact].to_numpy() for _,g in dimfact.groupby(dim) if len(g)>1]
        if len(groups)<2:continue
        h,p=kruskal(*groups)
        means=dimfact.groupby(dim)[fact].mean()
        grand=dimfact[fact].mean(); total=((dimfact[fact]-grand)**2).sum(); between=sum(len(g)*(g[fact].mean()-grand)**2 for _,g in dimfact.groupby(dim))
        tests.append({"dimension":dim,"fact":fact,"test":"Kruskal-Wallis","groups":len(groups),"n":len(dimfact),"statistic":h,"p_value":p,"eta_squared_approx":between/total if total else np.nan,"group_mean_min":means.min(),"group_mean_max":means.max()})
    payments=tables["olist_order_payments_dataset"]
    groups=[g.payment_value.to_numpy() for _,g in payments.groupby("payment_type") if len(g)>1]
    if len(groups)>1:
        h,p=kruskal(*groups); tests.append({"dimension":"payment_type","fact":"payment_value","test":"Kruskal-Wallis","groups":len(groups),"n":len(payments),"statistic":h,"p_value":p,"eta_squared_approx":np.nan,"group_mean_min":payments.groupby("payment_type").payment_value.mean().min(),"group_mean_max":payments.groupby("payment_type").payment_value.mean().max()})
    # Delivery delay versus review score: negative delay denotes arriving before the estimate.
    review=tables["olist_order_reviews_dataset"].merge(orders[["order_id","order_purchase_timestamp","order_delivered_customer_date","order_estimated_delivery_date"]],on="order_id",how="left")
    delay=(pd.to_datetime(review.order_delivered_customer_date,errors="coerce")-pd.to_datetime(review.order_estimated_delivery_date,errors="coerce")).dt.total_seconds()/86400
    review["delivery_late_group"]=np.where(delay>0,"late",np.where(delay.notna(),"on_time_or_early",None))
    review=review.dropna(subset=["delivery_late_group","review_score"])
    groups=[g.review_score.to_numpy() for _,g in review.groupby("delivery_late_group") if len(g)>1]
    if len(groups)>1:
        h,p=kruskal(*groups); means=review.groupby("delivery_late_group").review_score.mean()
        tests.append({"dimension":"delivery_late_group","fact":"review_score","test":"Kruskal-Wallis","groups":len(groups),"n":len(review),"statistic":h,"p_value":p,"eta_squared_approx":np.nan,"group_mean_min":means.min(),"group_mean_max":means.max()})
    save(pd.DataFrame(tests),"correlation_dimension_fact")
    # Fact-fact Spearman correlations for measures sharing order/item grain.
    order_fact=items.groupby("order_id").agg(price=("price","sum"),freight=("freight_value","sum"),item_count=("order_item_id","count")).reset_index()
    payments_agg=payments.groupby("order_id").agg(payment_value=("payment_value","sum"),installments=("payment_installments","max")).reset_index()
    order_fact=order_fact.merge(payments_agg,on="order_id",how="left").merge(orders[["order_id","order_purchase_timestamp","order_delivered_customer_date"]],on="order_id",how="left")
    order_fact["delivery_days"]=(pd.to_datetime(order_fact.order_delivered_customer_date,errors="coerce")-pd.to_datetime(order_fact.order_purchase_timestamp,errors="coerce")).dt.total_seconds()/86400
    save(order_fact.select_dtypes(include=np.number).corr(method="spearman").rename_axis("measure").reset_index(),"correlation_fact_fact")


def summary(tables:dict[str,pd.DataFrame])->None:
    profile=pd.read_csv(TABLES_DIR/"table_overview.csv"); missing=pd.read_csv(TABLES_DIR/"missing_values.csv"); rules=pd.read_csv(TABLES_DIR/"business_rules_result.csv") if (TABLES_DIR/"business_rules_result.csv").exists() else pd.DataFrame()
    pareto_df=pd.read_csv(TABLES_DIR/"pareto_summary.csv"); rejects=0
    try:
        from src.utils import REJECTED_DIR,read_table
        rejects=len(read_table(REJECTED_DIR,"rejected_records"))
    except (FileNotFoundError,ValueError): pass
    md=["# EDA Summary — Olist", "", f"- Số bảng nguồn: **{len(tables)}**; tổng dòng trước ETL: **{int(profile.rows.sum()):,}**.",
        f"- Số cột có missing: **{len(missing)}**; thiếu được phân loại theo status/optional/clustered/needs review.",
        f"- Số dòng reject: **{rejects:,}**; xem `data/rejected/` và `reports/etl_issue_log.csv`.",
        "- Raw giữ nguyên; chỉ exact duplicate và lỗi khóa chính cấu trúc bị reject. Business outlier được flag, không xóa tự động.", "",
        "## Pareto doanh thu", ""]
    for row in pareto_df.to_dict("records"):
        md.append(f"- **{row['dimension']}**: {row['entity_share_to_reach_80pct_pct']}% entities đầu tiên tạo 80% doanh thu (top entity: `{row['top_entity']}`, share {row['top_entity_revenue_share_pct']:.2f}%).")
    md += ["", "## Correlation / inference", "", "- Biến phân loại được so sánh bằng Cramer's V; biến chiều với measure số dùng Kruskal-Wallis và eta-squared xấp xỉ.",
           "- Kết quả là liên hệ thống kê, không khẳng định quan hệ nhân quả. Dùng p-value cùng effect size và kích thước mẫu.", "",
           "## Hạn chế diễn giải", "", "- Null trong review comment và ngày giao phụ thuộc trạng thái không đồng nghĩa lỗi dữ liệu.",
           "- IQR/Isolation Forest chỉ gắn cờ; các giá trị doanh thu/phí lệch phải được kiểm tra ngữ cảnh nghiệp vụ.",
           "- Bounding box địa lý là quy tắc gần đúng, có thể gắn cờ điểm biên ngoài Brazil.", "",
           "## Báo cáo", "", "Các bảng CSV nằm trong `reports/tables/`; hình trong `reports/figures/`; profiling HTML là `reports/profiling.html`.",
           "Issue Log và quyết định ETL: `reports/etl_issue_log.csv` và `reports/EDA_to_ETL_decisions.md`."]
    (Path(__file__).resolve().parents[1]/"reports"/"EDA_summary.md").write_text("\n".join(md),encoding="utf-8")
    # Lightweight, dependency-free HTML profiling report.
    html_profile=profile.to_html(index=False,border=0,classes="data")
    html_cols=pd.read_csv(TABLES_DIR/"column_profile.csv").to_html(index=False,border=0,classes="data")
    html_top5=pd.read_csv(TABLES_DIR/"top5_values.csv").to_html(index=False,border=0,classes="data")
    document="<!doctype html><html lang='vi'><meta charset='utf-8'><title>Olist EDA profiling</title><style>body{font:15px system-ui;margin:32px;color:#182230}table{border-collapse:collapse;font-size:12px}th,td{padding:5px 8px;border-bottom:1px solid #ddd;text-align:left}th{background:#eef3f8;position:sticky;top:0}section{margin:28px 0;overflow:auto}h1,h2{color:#163a5f}</style><h1>Olist EDA Profile</h1><p>Generated by the local EDA pipeline. Raw source files were not modified.</p><section><h2>Table overview</h2>"+html_profile+"</section><section><h2>Column profile</h2>"+html_cols+"</section><section><h2>Top 5 values</h2>"+html_top5+"</section></html>"
    (Path(__file__).resolve().parents[1]/"reports"/"profiling.html").write_text(document,encoding="utf-8")


def run_eda(tables:dict[str,pd.DataFrame])->None:
    FIGURES_DIR.mkdir(parents=True,exist_ok=True); TABLES_DIR.mkdir(parents=True,exist_ok=True)
    _,_=profiling(tables)
    missing_report(tables)
    duplicate_and_relations(tables)
    datatype_formats(tables)
    outliers_anomalies(tables)
    distributions(tables)
    pareto(tables)
    correlations(tables)
    summary(tables)


# EDA-to-ETL handoff and Issue Log generation.

from src.utils import REPORT_DIR, TABLES_DIR


def build_issue_log(rule_results: pd.DataFrame, rejected: pd.DataFrame) -> pd.DataFrame:
    findings: list[dict] = []
    table_rows: dict[str, int] = {}
    overview_path = TABLES_DIR / "table_overview.csv"
    if overview_path.exists():
        overview = pd.read_csv(overview_path)
        table_rows = dict(zip(overview.table, overview.rows))

    def add(area, kind, table, field, finding, count, pct, severity, cause, decision, action, destination, disposition="retain", status="implemented"):
        if int(count) <= 0:
            return
        findings.append({"eda_area": area, "issue_type": kind, "table": table, "field_or_key": field,
                         "finding": finding, "evidence_count": int(count), "evidence_pct": round(float(pct), 4),
                         "severity": severity, "likely_cause_or_context": cause, "decision": decision,
                         "etl_action": action, "output_location": destination,
                         "record_disposition": disposition, "status": status})

    # Missingness decisions.
    p = TABLES_DIR / "missing_values.csv"
    if p.exists():
        for r in pd.read_csv(p).fillna("").itertuples(index=False):
            if r.classification == "structurally_optional":
                cause, decision, action, severity = ("Comment is optional", "Giữ null; không điền nội dung giả", "Không impute", "info")
            elif r.classification == "status_dependent":
                cause, decision, action, severity = ("Timestamp phụ thuộc order_status", "Giữ null và đối chiếu trạng thái", "Không impute; dùng crosstab", "review")
            elif r.classification == "clustered_missing":
                cause, decision, action, severity = ("Thuộc tính mô tả thiếu theo cụm", "Giữ sản phẩm; không loại vì thiếu mô tả", "Giữ null; category unknown khi phân tích", "review")
            else:
                cause, decision, action, severity = ("Chưa xác định cơ chế missing", "Giữ null và theo dõi", "Không impute tự động", "review")
            add("Missing values", r.classification, r.table, r.column,
                f"Thiếu {int(r.null_count):,} giá trị ({float(r.null_pct):.2f}%). {r.interpretation}",
                r.null_count, r.null_pct, severity, cause, decision, action,
                "data/clean/; reports/tables/missing_values.csv")

    # Full-row, primary-key and business-level duplicate observations.
    p = TABLES_DIR / "duplicate_report.csv"
    if p.exists():
        for r in pd.read_csv(p).itertuples(index=False):
            n = int(r.duplicate_rows)
            if not n:
                continue
            pct = 100 * n / max(1, int(table_rows.get(r.table, n)))
            if r.level == "full_row":
                add("Duplicate", "exact_duplicate", r.table, r.key, f"{n:,} dòng trùng toàn bộ business columns.", n, pct, "medium",
                    "Bản ghi giống hệt trong nguồn.", "Reject bản sao sau lần xuất hiện đầu; giữ dòng rejected để audit.",
                    "drop_duplicates toàn dòng; lưu _source_file/_source_row", "data/rejected/rejected_records.*", "reject_duplicate")
            elif r.level == "primary_key":
                add("Duplicate", "duplicate_primary_key", r.table, r.key, f"{n:,} dòng lặp primary key.", n, pct, "high",
                    "Khóa không duy nhất ở grain cấu hình.", "Giữ dòng đầu; reject các lần lặp tiếp theo.",
                    "Validate PK trước khi load clean", "data/rejected/rejected_records.*", "reject_duplicate")
            else:
                add("Duplicate", "business_near_duplicate", r.table, r.key, f"{n:,} dòng lặp customer_unique_id.", n, pct, "info",
                    "Một người mua có thể có nhiều customer_id/địa chỉ.", "Không gộp; dùng customer_unique_id làm grain phân tích khách hàng.",
                    "Giữ các customer_id riêng biệt", "data/clean/olist_customers_dataset.*", "retain_distinct_rows")

    # Format failures.
    p = TABLES_DIR / "datatype_format_report.csv"
    if p.exists():
        for r in pd.read_csv(p).fillna("").itertuples(index=False):
            n = int(r.invalid_format_count)
            if not n:
                continue
            pct = 100*n/max(1,int(table_rows.get(r.table,0)))
            if "datetime" in str(r.expected_format):
                decision, action = ("Parse timestamp; lỗi parse thành NaT, không reject cả dòng.", "to_datetime(errors='coerce'); ghi nhận format issue")
            elif "zip" in str(r.column):
                decision, action = ("Giữ zip dạng string; flag format sai.", "Không ép numeric hoặc tự thêm/bớt số")
            else:
                decision, action = ("Chuẩn hóa case/space nếu hợp lệ; flag giá trị ngoài format.", "Giữ giá trị nguồn để audit")
            add("Datatype & Format", "invalid_format", r.table, r.column,
                f"{n:,} giá trị sai format mong đợi ({r.expected_format}).", n, pct, "warning",
                "Giá trị nguồn không khớp schema.", decision, action, "data/clean/; reports/tables/datatype_format_report.csv")

    # Business-rule results with an explicit row disposition.
    for r in rule_results.itertuples(index=False):
        n = int(r.violations)
        if not n:
            continue
        rid = str(r.rule_id)
        if rid.startswith("PRIMARY_KEY_UNIQUE") or (rid.startswith("REQUIRED_") and str(r.severity) == "error"):
            decision, action, disposition = ("Reject dòng lỗi khóa; lưu lý do và lineage.", "Không sinh khóa thay thế hoặc giá trị giả.", "reject_invalid_key")
        elif rid.startswith("FK_"):
            decision, action, disposition = ("Giữ orphan để audit; không làm rơi khi join.", "Flag; dùng left join trong mart.", "retain_flag")
        elif rid == "PAYMENT_RECONCILIATION_DIFF_GT_1":
            decision, action, disposition = ("Không ép tổng payment bằng item + freight.", "Giữ payment_reconciliation_diff; flag lệch > 1 BRL.", "retain_with_measure")
        elif rid == "DELIVERED_HAS_DELIVERY_DATE":
            decision, action, disposition = ("Không điền ngày giao giả.", "Giữ null; phân loại theo order_status.", "retain_status_dependent_null")
        elif rid.startswith("CANCELED_"):
            decision, action, disposition = ("Flag status/timestamp bất thường; giữ nguồn.", "Không tự đổi status hoặc xóa ngày.", "retain_flag")
        elif rid.startswith("GEO_BRAZIL"):
            decision, action, disposition = ("Chỉ flag; bounding box gần đúng không đủ căn cứ reject.", "Giữ tọa độ để rà soát địa lý.", "retain_flag")
        elif rid.startswith("STATE_BRAZIL") or rid.startswith("ALLOWED_"):
            decision, action, disposition = ("Flag mã ngoài miền; không tự map.", "Chuẩn hóa trim/case; giữ source value.", "retain_flag")
        elif rid.startswith("TIME_") or rid.startswith("REVIEW_ANSWER"):
            decision, action, disposition = ("Flag thứ tự timestamp bất thường.", "Parse ngày; không tự hoán đổi mốc.", "retain_flag")
        else:
            decision, action, disposition = ("Flag vi phạm; không tự xóa giao dịch.", "Giữ dòng và ghi quality report.", "retain_flag")
        add("Business rules", rid, r.table, r.column,
            f"{r.rule}: {n:,} dòng ({float(r.violation_pct):.4f}%). {r.description}",
            n, r.violation_pct, r.severity, r.description, decision, action,
            "data/clean/ hoặc data/rejected/ theo disposition", disposition,
            "investigate" if rid == "PAYMENT_RECONCILIATION_DIFF_GT_1" else "implemented")

    # Statistical/business anomaly flags remain review candidates.
    for filename, label in [("outlier_report.csv", "IQR/robust-Z outlier"),
                            ("business_anomaly_report.csv", "business/time anomaly"),
                            ("multivariate_anomaly_report.csv", "Isolation Forest multivariate anomaly")]:
        p = TABLES_DIR / filename
        if not p.exists():
            continue
        for r in pd.read_csv(p).fillna("").itertuples(index=False):
            count = int(getattr(r, "outlier_count", getattr(r, "rows", getattr(r, "anomaly_count", 0))))
            if not count:
                continue
            pct = float(getattr(r, "outlier_pct", getattr(r, "pct", getattr(r, "anomaly_pct", 0))))
            table = getattr(r, "table", "")
            field = getattr(r, "column", getattr(r, "anomaly", getattr(r, "features", "")))
            method = getattr(r, "method", "business rule")
            add("Outlier & Anomaly", label, table, field,
                f"{method}: {count:,} dòng được gắn cờ ({pct:.4f}%).", count, pct, "review",
                "Có thể là long-tail hợp lệ hoặc lỗi cần xác minh nghiệp vụ.",
                "Giữ dòng; chỉ gắn cờ để analyst kiểm tra.",
                "reports/tables/outlier_report.csv; business_anomaly_report.csv; anomaly_records.csv",
                "retain_flag")

    columns = ["issue_id", "eda_area", "issue_type", "table", "field_or_key", "finding", "evidence_count",
               "evidence_pct", "severity", "likely_cause_or_context", "decision", "etl_action",
               "output_location", "record_disposition", "status"]
    result = pd.DataFrame(findings)
    if result.empty:
        result = pd.DataFrame(columns=columns)
    else:
        result = result.sort_values(["severity", "eda_area", "table", "field_or_key"], kind="stable").reset_index(drop=True)
        result.insert(0, "issue_id", [f"ISS-{i:03d}" for i in range(1, len(result)+1)])
        result = result[columns]
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    result.to_csv(TABLES_DIR / "issue_log.csv", index=False)
    result.to_csv(REPORT_DIR / "etl_issue_log.csv", index=False)
    write_decision_summary(result, rejected)
    return result


def write_decision_summary(issue_log: pd.DataFrame, rejected: pd.DataFrame) -> None:
    rejected_issues = int(issue_log.record_disposition.str.startswith("reject").sum()) if len(issue_log) else 0
    lines = ["# Tổng kết EDA chuyển sang ETL", "",
             f"Issue Log có **{len(issue_log)} phát hiện**; **{rejected_issues} nhóm issue** dẫn tới reject. Số dòng bị reject thực tế: **{len(rejected):,}**.",
             "Mỗi dòng trong `reports/etl_issue_log.csv` ghi evidence, mức độ, nguyên nhân/ngữ cảnh, quyết định, hành động ETL và vị trí đầu ra.", "",
             "## Chính sách xử lý", "",
             "| Phát hiện | Quyết định ETL | Đầu ra |",
             "|---|---|---|",
             "| Missing ở comment/status-dependent | Giữ null; không điền giả; diễn giải theo nghiệp vụ | `data/clean/`, `missing_values.csv` |",
             "| Trùng toàn dòng / trùng PK | Reject bản sao; lưu reason và lineage | `data/rejected/rejected_records.*` |",
             "| Vi phạm FK, format, miền giá trị, timestamp | Giữ và flag; không tự sửa/mapping không có căn cứ | Issue Log và quality reports |",
             "| Outlier/anomaly | Giữ; chỉ gắn cờ chờ xem xét | `anomaly_records.csv` |",
             "| Payment reconciliation lệch | Giữ chênh lệch thành measure; không ép bằng nhau | `fact_orders.payment_reconciliation_diff` |", "",
             "## Chi tiết phát hiện", "",
             "| ID | Mức | Bảng/trường | Bằng chứng | Quyết định | Hành động ETL |",
             "|---|---|---|---:|---|---|"]
    for r in issue_log.itertuples(index=False):
        decision = str(r.decision).replace("|", "/")
        action = str(r.etl_action).replace("|", "/")
        lines.append(f"| {r.issue_id} | {r.severity} | `{r.table}.{r.field_or_key}` | {r.evidence_count:,} ({r.evidence_pct:.3f}%) | {decision} | {action} |")
    lines += ["", "## Nguyên tắc chuyển đổi", "",
              "- `data/raw/` luôn read-only; record có `_source_file` và `_source_row` để truy vết.",
              "- Chỉ lỗi cấu trúc khóa và duplicate theo grain cấu hình bị reject tự động.",
              "- Missing hợp lệ, orphan, anomaly và outlier không bị xóa/impute tự động.",
              "- Rule và quyết định xử lý được cấu hình/ghi log để có thể rà soát lại.", ""]
    (REPORT_DIR / "EDA_to_ETL_decisions.md").write_text("\n".join(lines), encoding="utf-8")
