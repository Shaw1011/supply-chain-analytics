# -*- coding: utf-8 -*-
"""
web_dashboard.py  --  DataLens Web Analytics Dashboard
Run:  python web_dashboard.py
Open: http://localhost:5050
"""

from flask import Flask, request, jsonify, render_template_string, send_from_directory
import pandas as pd
import numpy as np
import io, math, os

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAX_UPLOAD_ROWS = 200000
MAX_UPLOAD_COLUMNS = 300
MAX_ANALYSE_RECORDS = 200000

# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def safe_json(obj):
    if isinstance(obj, dict):  return {k: safe_json(v) for k, v in obj.items()}
    if isinstance(obj, list):  return [safe_json(v) for v in obj]
    if isinstance(obj, (np.integer,)): return int(obj)
    if isinstance(obj, (np.floating,)):
        f = float(obj)
        return None if math.isnan(f) else f
    if isinstance(obj, np.ndarray): return safe_json(obj.tolist())
    if isinstance(obj, pd.Timestamp): return obj.isoformat()
    try:
        if pd.isna(obj): return None
    except Exception:
        pass
    return obj

def validate_dataframe(df: pd.DataFrame, source: str) -> pd.DataFrame:
    if df is None:
        raise ValueError(f'{source} data could not be read.')
    if df.empty:
        raise ValueError(f'{source} dataset is empty.')
    if len(df.columns) == 0:
        raise ValueError(f'{source} dataset has no columns.')
    if len(df.columns) > MAX_UPLOAD_COLUMNS:
        raise ValueError(f'{source} dataset has too many columns ({len(df.columns)} > {MAX_UPLOAD_COLUMNS}).')
    if len(df) > MAX_UPLOAD_ROWS:
        raise ValueError(f'{source} dataset has too many rows ({len(df)} > {MAX_UPLOAD_ROWS}).')
    if df.columns.duplicated().any():
        dupes = df.columns[df.columns.duplicated()].tolist()
        raise ValueError(f'{source} dataset has duplicate column names: {dupes[:5]}')
    return df

def analyse_csv(df: pd.DataFrame) -> dict:
    result = {}

    # ── meta ──────────────────────────────────────────────────────────────
    result['meta'] = {
        'rows': int(len(df)), 'cols': int(len(df.columns)),
        'columns': df.columns.tolist(),
        'missing_pct': round(float(df.isnull().mean().mean() * 100), 2),
    }

    # ── classify columns ──────────────────────────────────────────────────
    num_cols = df.select_dtypes(include='number').columns.tolist()
    cat_cols = df.select_dtypes(include='object').columns.tolist()
    date_cols = []
    for c in cat_cols[:]:
        try:
            df[c] = pd.to_datetime(df[c])
            date_cols.append(c); cat_cols.remove(c)
        except Exception:
            pass
    date_cols += df.select_dtypes(include='datetime').columns.tolist()
    date_cols = list(dict.fromkeys(date_cols))
    result['col_types'] = {'numeric': num_cols, 'categorical': cat_cols, 'datetime': date_cols}

    # ── KPI cards ─────────────────────────────────────────────────────────
    kpis = []
    for c in num_cols[:6]:
        s = df[c].dropna()
        kpis.append({'label': c, 'value': round(float(s.sum()), 2),
                     'avg': round(float(s.mean()), 2),
                     'max': round(float(s.max()), 2),
                     'min': round(float(s.min()), 2)})
    result['kpis'] = kpis

    # ── histograms ────────────────────────────────────────────────────────
    num_charts = []
    for c in num_cols[:8]:
        s = df[c].dropna()
        counts, edges = np.histogram(s, bins=15)
        mean_val = float(s.mean()); std_val = float(s.std())
        x_pts = [(float(edges[i]) + float(edges[i+1])) / 2 for i in range(len(edges)-1)]
        # normal curve overlay values
        norm_curve = []
        for x in x_pts:
            y = (1/(std_val*math.sqrt(2*math.pi))) * math.exp(-0.5*((x-mean_val)/std_val)**2)
            norm_curve.append(round(y * len(s) * (edges[1]-edges[0]), 2))
        num_charts.append({'col': c,
            'labels': [f'{edges[i]:.1f}' for i in range(len(edges)-1)],
            'values': counts.tolist(), 'curve': norm_curve})
    result['numeric_charts'] = num_charts

    # ── categorical bar charts ────────────────────────────────────────────
    cat_charts = []
    for c in cat_cols[:8]:
        vc = df[c].value_counts().head(12)
        cat_charts.append({'col': c, 'labels': vc.index.tolist(), 'values': vc.values.tolist()})
    result['cat_charts'] = cat_charts

    # ── pie/doughnut ──────────────────────────────────────────────────────
    result['pie'] = None
    for c in cat_cols:
        vc = df[c].value_counts()
        if 2 <= len(vc) <= 8:
            result['pie'] = {'col': c, 'labels': vc.index.tolist(), 'values': vc.values.tolist()}
            break

    # ── polar area ────────────────────────────────────────────────────────
    result['polar'] = None
    for c in cat_cols:
        vc = df[c].value_counts().head(8)
        if 3 <= len(vc) <= 8:
            result['polar'] = {'col': c, 'labels': vc.index.tolist(), 'values': vc.values.tolist()}
            break


    # ── time series ───────────────────────────────────────────────────────
    result['timeseries'] = None
    if date_cols and num_cols:
        dc, nc = date_cols[0], num_cols[0]
        ts = df.set_index(dc)[nc].resample('ME').sum().dropna()
        if len(ts) >= 3:
            result['timeseries'] = {'x_label': dc, 'y_label': nc,
                'labels': [str(i.date()) for i in ts.index],
                'values': [round(float(v), 2) for v in ts.values]}

    # ── scatter ───────────────────────────────────────────────────────────
    result['scatter'] = None
    if len(num_cols) >= 2:
        samp = df[num_cols[:2]].dropna().sample(min(400, len(df)), random_state=42)
        result['scatter'] = {'x_label': num_cols[0], 'y_label': num_cols[1],
            'points': [{'x': round(float(r[num_cols[0]]), 2),
                        'y': round(float(r[num_cols[1]]), 2)} for _, r in samp.iterrows()]}

    # ── bubble chart ─────────────────────────────────────────────────────
    result['bubble'] = None
    if len(num_cols) >= 3:
        samp = df[num_cols[:3]].dropna().sample(min(200, len(df)), random_state=42)
        xc, yc, rc = num_cols[0], num_cols[1], num_cols[2]
        rmax = float(samp[rc].max()) or 1
        result['bubble'] = {'x_label': xc, 'y_label': yc, 'r_label': rc,
            'points': [{'x': round(float(r[xc]), 2), 'y': round(float(r[yc]), 2),
                        'r': round(float(r[rc]) / rmax * 18 + 3, 1)}
                       for _, r in samp.iterrows()]}

    # ── correlation ───────────────────────────────────────────────────────
    result['correlation'] = None
    if len(num_cols) >= 2:
        top = num_cols[:8]
        corr = df[top].corr().round(2)
        result['correlation'] = {'labels': top, 'matrix': corr.values.tolist()}

    # ── box plot stats ────────────────────────────────────────────────────
    box_data = []
    for c in num_cols[:7]:
        s = df[c].dropna()
        q1 = float(np.percentile(s, 25)); q2 = float(np.percentile(s, 50))
        q3 = float(np.percentile(s, 75)); iqr = q3 - q1
        lo = q1 - 1.5 * iqr; hi = q3 + 1.5 * iqr
        whisker_lo = float(s[s >= lo].min()); whisker_hi = float(s[s <= hi].max())
        outliers = s[(s < lo) | (s > hi)].sample(min(30, len(s[(s<lo)|(s>hi)])), random_state=42).tolist() if len(s[(s<lo)|(s>hi)]) > 0 else []
        box_data.append({'col': c, 'min': round(whisker_lo, 2), 'q1': round(q1, 2),
            'median': round(q2, 2), 'q3': round(q3, 2), 'max': round(whisker_hi, 2),
            'mean': round(float(s.mean()), 2),
            'outliers': [round(float(o), 2) for o in outliers]})
    result['box_data'] = box_data

    # ── radar chart ───────────────────────────────────────────────────────
    result['radar'] = None
    if cat_cols and len(num_cols) >= 3:
        cat = cat_cols[0]; axes = num_cols[:6]
        top_cats = df[cat].value_counts().head(5).index.tolist()
        sub = df[df[cat].isin(top_cats)]
        grp = sub.groupby(cat)[axes].mean()
        mn = grp.min(); mx = grp.max()
        norm = ((grp - mn) / (mx - mn + 1e-9)).round(3)
        result['radar'] = {'axes': axes,
            'series': [{'label': str(k), 'values': norm.loc[k].tolist()} for k in top_cats if k in norm.index]}


    # ── grouped bar ───────────────────────────────────────────────────────
    result['grouped'] = None
    if cat_cols and len(num_cols) >= 2:
        cat = cat_cols[0]; nums = num_cols[:3]
        grp = df.groupby(cat)[nums].mean().round(2)
        if 2 <= len(grp) <= 15:
            result['grouped'] = {'cat': cat, 'nums': nums,
                'labels': grp.index.tolist(),
                'series': [{'label': n, 'values': grp[n].tolist()} for n in nums]}

    # ── stacked bar ───────────────────────────────────────────────────────
    result['stacked'] = None
    if len(cat_cols) >= 2:
        c1, c2 = cat_cols[0], cat_cols[1]
        v1 = df[c1].value_counts().head(8).index.tolist()
        v2 = df[c2].value_counts().head(6).index.tolist()
        sub = df[df[c1].isin(v1) & df[c2].isin(v2)]
        ct = pd.crosstab(sub[c1], sub[c2])
        if len(ct) >= 2:
            result['stacked'] = {'x_label': c1, 'stack_label': c2,
                'labels': [str(x) for x in ct.index.tolist()],
                'series': [{'label': str(col), 'values': ct[col].tolist()} for col in ct.columns]}

    # ── funnel ────────────────────────────────────────────────────────────
    result['funnel'] = None
    for c in cat_cols:
        vc = df[c].value_counts().head(8)
        if 3 <= len(vc) <= 10:
            result['funnel'] = {'col': c, 'labels': vc.index.tolist(), 'values': vc.values.tolist()}
            break

    # ── waterfall (quarterly) ─────────────────────────────────────────────
    result['waterfall'] = None
    if date_cols and num_cols:
        dc, nc = date_cols[0], num_cols[0]
        try:
            ts = df.set_index(dc)[nc].resample('QE').sum().dropna().head(12)
            if len(ts) >= 3:
                vals = [round(float(v), 2) for v in ts.values]
                result['waterfall'] = {'label': nc,
                    'labels': [str(i.date()) for i in ts.index], 'values': vals}
        except Exception:
            pass

    # ── percentile bands (for numeric stats) ─────────────────────────────
    result['percentiles'] = None
    if num_cols:
        c = num_cols[0]; s = df[c].dropna()
        pcts = [5, 10, 25, 50, 75, 90, 95]
        result['percentiles'] = {'col': c,
            'labels': [f'P{p}' for p in pcts],
            'values': [round(float(np.percentile(s, p)), 2) for p in pcts]}

    # ── step / cumulative line ────────────────────────────────────────────
    result['cumulative'] = None
    if num_cols:
        c = num_cols[0]; s = df[c].dropna().sort_values()
        step = max(1, len(s) // 50)
        sampled = s.iloc[::step]
        cum = (np.arange(1, len(sampled)+1) / len(s) * 100).round(2)
        result['cumulative'] = {'col': c,
            'labels': [round(float(v), 2) for v in sampled.values],
            'values': cum.tolist()}

    # ── filter options (for slicer panel) ────────────────────────────────
    filter_opts = {}
    for c in cat_cols[:15]:
        vals = df[c].dropna().value_counts().head(50).index.tolist()
        filter_opts[c] = {'type': 'categorical', 'values': [str(v) for v in vals]}
    for c in num_cols[:10]:
        s = df[c].dropna()
        if len(s):
            filter_opts[c] = {'type': 'numeric',
                'min': round(float(s.min()), 2), 'max': round(float(s.max()), 2)}
    result['filter_opts'] = filter_opts

    # ── raw sample for data table (first 5 000 rows) ──────────────────────
    sdf = df.head(5000).copy()
    for col in sdf.select_dtypes(include='datetime').columns:
        sdf[col] = sdf[col].dt.strftime('%Y-%m-%d')
    result['raw_sample'] = sdf.fillna('').astype(str).to_dict(orient='records')
    result['all_cols']   = df.columns.tolist()

    return safe_json(result)


# ---------------------------------------------------------------------------
# FLASK ROUTES
# ---------------------------------------------------------------------------

@app.route('/')
def index():
    return render_template_string(HTML)

@app.route('/features.js')
def features_js():
    return send_from_directory(BASE_DIR, 'features.js', mimetype='application/javascript')

SUPPORTED_EXTS = {
    '.csv':  'csv',
    '.tsv':  'tsv',
    '.txt':  'tsv',       # tab-separated txt
    '.xlsx': 'excel',
    '.xls':  'excel',
    '.xlsm': 'excel',
    '.json': 'json',
}

def read_file_to_df(f):
    """Read an uploaded file into a DataFrame based on its extension."""
    if not f or not f.filename:
        raise ValueError('No file selected.')
    name = f.filename.lower()
    ext  = next((e for e in SUPPORTED_EXTS if name.endswith(e)), None)
    if ext is None:
        raise ValueError(f'Unsupported file type. Accepted: {", ".join(SUPPORTED_EXTS.keys())}')

    kind = SUPPORTED_EXTS[ext]

    if kind == 'csv':
        raw = f.read().decode('utf-8', errors='replace')
        return pd.read_csv(io.StringIO(raw))

    if kind == 'tsv':
        raw = f.read().decode('utf-8', errors='replace')
        return pd.read_csv(io.StringIO(raw), sep='\t')

    if kind == 'excel':
        return pd.read_excel(io.BytesIO(f.read()), engine='openpyxl')

    if kind == 'json':
        raw = f.read().decode('utf-8', errors='replace')
        try:
            return pd.read_json(io.StringIO(raw))
        except Exception:
            # try records / lines format
            return pd.read_json(io.StringIO(raw), lines=True)

@app.route('/upload', methods=['POST'])
def upload():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    f = request.files['file']
    try:
        df = validate_dataframe(read_file_to_df(f), 'Uploaded')
        return jsonify({'success': True, 'data': analyse_csv(df)})
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/analyse', methods=['POST'])
def analyse():
    """Re-analyse a filtered subset sent as JSON records from the browser."""
    try:
        body = request.get_json(force=True)
        if not isinstance(body, dict):
            return jsonify({'error': 'Malformed JSON payload.'}), 400
        records = body.get('records', [])
        if not isinstance(records, list):
            return jsonify({'error': '"records" must be a JSON array.'}), 400
        if not records:
            return jsonify({'error': 'No data provided'}), 400
        if len(records) > MAX_ANALYSE_RECORDS:
            return jsonify({'error': f'Too many records submitted ({len(records)} > {MAX_ANALYSE_RECORDS}).'}), 400
        df = pd.DataFrame(records)
        validate_dataframe(df, 'Analysis')
        # try to restore numeric columns
        for col in df.columns:
            try:
                df[col] = pd.to_numeric(df[col])
            except Exception:
                pass
        return jsonify({'success': True, 'data': analyse_csv(df)})
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ---------------------------------------------------------------------------
# HTML TEMPLATE
# ---------------------------------------------------------------------------

_HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1.0"/>
<title>DataLens Analytics</title>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@300;400;600&family=DM+Sans:wght@300;400;500&display=swap" rel="stylesheet"/>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
:root{
  --bg:#FDF6E3;--bg2:#FFFEF5;--card:rgba(255,254,245,0.82);
  --border:rgba(212,160,74,0.25);--border2:rgba(212,160,74,0.18);
  --accent:#D4A04A;--accent2:#B8864E;--accent3:#EED58A;
  --ink:#2C1F0E;--muted:#9E7E55;--sh:0 8px 40px rgba(90,55,15,0.12);
  --p0:#D4A04A;--p1:#B8864E;--p2:#EED58A;--p3:#8B5E2C;
  --p4:#E8C97A;--p5:#5C3D1E;--p6:#C9973B;--p7:#A0763A;--p8:#F5DEB3;--p9:#3D2810;
}
[data-theme="nature"]{
  --bg:#F0F7EE;--bg2:#F8FCF7;--card:rgba(240,247,238,0.85);
  --border:rgba(76,153,60,0.25);--border2:rgba(76,153,60,0.15);
  --accent:#4C993C;--accent2:#3A7A2C;--accent3:#A8D5A0;
  --ink:#1A2E18;--muted:#5A8050;--sh:0 8px 40px rgba(30,80,20,0.10);
  --p0:#4C993C;--p1:#3A7A2C;--p2:#A8D5A0;--p3:#2A5C20;
  --p4:#C8E8C0;--p5:#1E4018;--p6:#6DB860;--p7:#88C878;--p8:#D8F0D0;--p9:#152E10;
}
[data-theme="blossom"]{
  --bg:#FFF0F3;--bg2:#FFF8FA;--card:rgba(255,240,243,0.85);
  --border:rgba(220,100,130,0.25);--border2:rgba(220,100,130,0.15);
  --accent:#DC6482;--accent2:#C0405E;--accent3:#F4B8C8;
  --ink:#2E1018;--muted:#9A4060;--sh:0 8px 40px rgba(180,60,80,0.10);
  --p0:#DC6482;--p1:#C0405E;--p2:#F4B8C8;--p3:#A02848;
  --p4:#FFD0DC;--p5:#7A1830;--p6:#E88098;--p7:#F0A0B4;--p8:#FFE8EE;--p9:#500818;
}
[data-theme="mint"]{
  --bg:#EDF7F5;--bg2:#F5FFFE;--card:rgba(237,247,245,0.85);
  --border:rgba(80,185,170,0.25);--border2:rgba(80,185,170,0.15);
  --accent:#50B9AA;--accent2:#378A7C;--accent3:#A8E0D8;
  --ink:#0E2422;--muted:#40807A;--sh:0 8px 40px rgba(20,100,90,0.10);
  --p0:#50B9AA;--p1:#378A7C;--p2:#A8E0D8;--p3:#226058;
  --p4:#C8F0EC;--p5:#144038;--p6:#70CFC0;--p7:#90DDD4;--p8:#DCF8F4;--p9:#0A2820;
}
[data-theme="summer"]{
  --bg:#FDF3E0;--bg2:#FFFBF0;--card:rgba(253,243,224,0.85);
  --border:rgba(230,160,40,0.25);--border2:rgba(230,160,40,0.15);
  --accent:#E6A028;--accent2:#C07818;--accent3:#F8D888;
  --ink:#2A1E08;--muted:#906830;--sh:0 8px 40px rgba(180,110,20,0.12);
  --p0:#E6A028;--p1:#C07818;--p2:#F8D888;--p3:#904800;
  --p4:#FCE8A0;--p5:#603000;--p6:#D4880C;--p7:#E8B850;--p8:#FDF0C0;--p9:#402000;
}
[data-theme="classic"]{
  --bg:#F4F4F4;--bg2:#FFFFFF;--card:rgba(255,255,255,0.90);
  --border:rgba(80,80,80,0.18);--border2:rgba(80,80,80,0.10);
  --accent:#2563EB;--accent2:#1D4ED8;--accent3:#93C5FD;
  --ink:#111827;--muted:#6B7280;--sh:0 8px 40px rgba(0,0,0,0.10);
  --p0:#2563EB;--p1:#DC2626;--p2:#16A34A;--p3:#D97706;
  --p4:#7C3AED;--p5:#0891B2;--p6:#DB2777;--p7:#65A30D;--p8:#EA580C;--p9:#374151;
}
*{box-sizing:border-box;margin:0;padding:0;}
body{font-family:'DM Sans',sans-serif;background:var(--bg);color:var(--ink);min-height:100vh;overflow-x:hidden;transition:background .5s,color .5s;}
canvas#anim{position:fixed;inset:0;z-index:0;pointer-events:none;opacity:0.55;}
.shell{position:relative;z-index:1;padding:0 28px 60px;}
header{display:flex;align-items:center;justify-content:space-between;padding:26px 0 16px;border-bottom:1px solid var(--border2);}
.logo{font-family:'Cormorant Garamond',serif;font-size:2rem;font-weight:600;color:var(--ink);letter-spacing:-.5px;}
.logo span{color:var(--accent);}
/* ── THEME DROPDOWN ─────────────────────────────────────────── */
.theme-drop{position:relative;z-index:100;}
.theme-trigger{
  display:flex;align-items:center;gap:7px;
  cursor:pointer;border:none;outline:none;
  padding:8px 18px 8px 14px;border-radius:30px;
  background:var(--card);border:1px solid var(--border);
  backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);
  font-size:.78rem;font-weight:500;font-family:'DM Sans',sans-serif;
  color:var(--ink);letter-spacing:.03em;
  box-shadow:0 2px 10px rgba(0,0,0,.08);
  transition:box-shadow .2s,transform .2s;
  white-space:nowrap;
}
.theme-trigger:hover{box-shadow:0 4px 18px rgba(0,0,0,.14);transform:translateY(-1px);}
.theme-trigger .dot{
  width:10px;height:10px;border-radius:50%;
  background:var(--accent);display:inline-block;
  box-shadow:0 0 0 2px var(--accent3);
  transition:background .4s,box-shadow .4s;
}
.theme-trigger .arrow{
  font-size:.6rem;opacity:.5;
  transition:transform .25s;
  display:inline-block;
}
.theme-drop:hover .arrow{transform:rotate(180deg);}
.theme-menu{
  position:absolute;top:calc(100% + 8px);right:0;
  background:var(--card);backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);
  border:1px solid var(--border);border-radius:14px;
  box-shadow:0 12px 40px rgba(0,0,0,.16);
  min-width:180px;padding:6px;
  opacity:0;transform:translateY(-8px) scaleY(.96);
  transform-origin:top right;
  pointer-events:none;
  transition:opacity .22s ease,transform .22s ease;
}
.theme-drop:hover .theme-menu{
  opacity:1;transform:translateY(0) scaleY(1);
  pointer-events:auto;
}
.theme-item{
  display:flex;align-items:center;gap:10px;
  padding:9px 12px;border-radius:10px;cursor:pointer;
  font-size:.8rem;font-weight:500;color:var(--ink);
  transition:background .15s;white-space:nowrap;
}
.theme-item:hover{background:var(--border);}
.theme-item.active{background:var(--border2);}
.theme-item .swatch{
  width:14px;height:14px;border-radius:50%;flex-shrink:0;
  box-shadow:0 0 0 1.5px rgba(0,0,0,.12);
}
</style>
</head>
"""

_HEAD += """
<style>
#upload-zone{margin:52px auto 0;max-width:540px;text-align:center;padding:52px 40px;background:var(--card);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);border:1.5px dashed var(--accent);border-radius:20px;box-shadow:var(--sh);transition:transform .3s,box-shadow .3s,background .5s;}
#upload-zone:hover{transform:translateY(-3px);}
#upload-zone h2{font-family:'Cormorant Garamond',serif;font-size:1.9rem;font-weight:600;color:var(--ink);margin-bottom:10px;}
#upload-zone p{font-size:.9rem;color:var(--muted);margin-bottom:32px;line-height:1.65;}
.upload-btn{display:inline-block;cursor:pointer;padding:13px 38px;background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff;border-radius:40px;font-size:.88rem;font-weight:500;letter-spacing:.04em;box-shadow:0 4px 22px rgba(0,0,0,.18);transition:transform .2s,box-shadow .2s;}
.upload-btn:hover{transform:translateY(-2px);box-shadow:0 8px 30px rgba(0,0,0,.25);}
#file-input{display:none;}
.or-text{margin:18px 0;font-size:.78rem;color:var(--muted);}
.drop-hint{font-size:.75rem;color:var(--muted);}
#prog{display:none;margin-top:22px;height:4px;border-radius:4px;background:var(--border);overflow:hidden;}
#prog-bar{height:100%;width:0%;background:linear-gradient(90deg,var(--accent),var(--accent3));transition:width .4s ease;border-radius:4px;}
#ghost{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:16px;margin-top:40px;pointer-events:none;}
.gc{height:110px;background:var(--card);backdrop-filter:blur(14px);border-radius:18px;border:1px solid var(--border);filter:blur(2.5px);animation:gpulse 3s ease-in-out infinite;}
.gc:nth-child(2){animation-delay:.4s;}.gc:nth-child(3){animation-delay:.8s;height:130px;}.gc:nth-child(4){animation-delay:1.2s;}.gc:nth-child(5){animation-delay:1.6s;height:90px;}
@keyframes gpulse{0%,100%{opacity:.45}50%{opacity:.8}}
#dashboard{display:none;}
.kpi-row{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:14px;margin-top:36px;}
.kpi-card{background:var(--card);backdrop-filter:blur(18px);border-radius:18px;padding:18px 20px;border:1px solid var(--border);box-shadow:var(--sh);animation:fadeUp .5s ease both;transition:background .5s,border-color .5s;position:relative;overflow:hidden;}
.kpi-card:nth-child(2){animation-delay:.05s;}.kpi-card:nth-child(3){animation-delay:.1s;}.kpi-card:nth-child(4){animation-delay:.15s;}
.kpi-label{font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);}
.kpi-value{font-family:'Cormorant Garamond',serif;font-size:1.75rem;font-weight:600;color:var(--ink);margin:4px 0;}
.kpi-sub{font-size:.72rem;color:var(--muted);}
.kpi-gauge{position:absolute;bottom:0;right:0;opacity:.18;}
@keyframes fadeUp{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
.sec{font-family:'Cormorant Garamond',serif;font-size:1.3rem;font-weight:600;color:var(--ink);margin:38px 0 14px;border-left:3px solid var(--accent);padding-left:12px;transition:border-color .5s;}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:18px;}
.cc{background:var(--card);backdrop-filter:blur(18px);border-radius:18px;padding:20px 22px;border:1px solid var(--border);box-shadow:var(--sh);animation:fadeUp .6s ease both;transition:background .5s,border-color .5s;}
.cc h4{font-size:.72rem;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin-bottom:12px;}
.cw{position:relative;height:220px;}.cw canvas{width:100%!important;height:100%!important;}
.cc.wide{grid-column:1/-1;}.cw.tall{height:280px;}.cw.med{height:260px;}
#meta-bar{display:flex;gap:22px;flex-wrap:wrap;margin-top:28px;padding:14px 20px;background:var(--card);backdrop-filter:blur(14px);border-radius:16px;border:1px solid var(--border);font-size:.8rem;color:var(--muted);transition:background .5s,border-color .5s;}
#meta-bar strong{color:var(--ink);font-weight:500;}
#toast{position:fixed;bottom:26px;right:26px;z-index:999;padding:11px 22px;border-radius:40px;background:var(--ink);color:var(--bg2);font-size:.82rem;font-weight:500;box-shadow:0 6px 28px rgba(0,0,0,.22);opacity:0;transform:translateY(10px);transition:opacity .3s,transform .3s;pointer-events:none;}
#toast.show{opacity:1;transform:none;}
::-webkit-scrollbar{width:6px;}::-webkit-scrollbar-track{background:var(--bg);}::-webkit-scrollbar-thumb{background:var(--accent);border-radius:3px;}

/* ══ TOOLBAR ══════════════════════════════════════════════════ */
#toolbar{display:none;align-items:center;gap:10px;flex-wrap:wrap;padding:12px 0 0;margin-bottom:4px;}
.tb-btn{display:flex;align-items:center;gap:6px;cursor:pointer;border:1px solid var(--border);border-radius:10px;padding:7px 14px;font-size:.78rem;font-weight:500;font-family:'DM Sans',sans-serif;color:var(--ink);background:var(--card);backdrop-filter:blur(12px);box-shadow:0 2px 8px rgba(0,0,0,.06);transition:all .18s;white-space:nowrap;}
.tb-btn:hover{background:var(--border);transform:translateY(-1px);}
.tb-btn.active{background:var(--accent);color:#fff;border-color:var(--accent);}
.tb-badge{background:var(--accent);color:#fff;font-size:.65rem;font-weight:700;padding:2px 6px;border-radius:20px;min-width:18px;text-align:center;}
.tb-btn.active .tb-badge{background:rgba(255,255,255,.3);}
.tb-right{margin-left:auto;}

/* ══ FILTER PANEL ═════════════════════════════════════════════ */
#main-layout{display:flex;gap:0;align-items:flex-start;}
#filter-panel{width:0;overflow:hidden;flex-shrink:0;transition:width .3s ease;}
#filter-panel.open{width:272px;}
#filter-inner{width:272px;padding:16px;background:var(--card);backdrop-filter:blur(18px);border-right:1px solid var(--border);min-height:60vh;overflow-y:auto;}
#filter-inner h3{font-family:'Cormorant Garamond',serif;font-size:1.05rem;font-weight:600;color:var(--ink);margin-bottom:12px;padding-bottom:8px;border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;}
#filter-inner h3 span{font-size:.7rem;color:var(--muted);font-family:'DM Sans',sans-serif;cursor:pointer;padding:3px 8px;border-radius:6px;transition:background .15s;}
#filter-inner h3 span:hover{background:var(--border);color:var(--accent);}
.filter-group{margin-bottom:14px;padding-bottom:14px;border-bottom:1px solid var(--border2);}
.filter-group:last-of-type{border-bottom:none;}
.filter-group-label{font-size:.68rem;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:6px;font-weight:500;}
.filter-search{width:100%;padding:5px 9px;border-radius:7px;border:1px solid var(--border);background:var(--bg2);font-size:.74rem;color:var(--ink);outline:none;margin-bottom:5px;font-family:'DM Sans',sans-serif;}
.filter-options{max-height:120px;overflow-y:auto;}
.filter-option{display:flex;align-items:center;gap:7px;padding:3px 2px;cursor:pointer;}
.filter-option input[type=checkbox]{accent-color:var(--accent);cursor:pointer;flex-shrink:0;}
.filter-option label{font-size:.76rem;color:var(--ink);cursor:pointer;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.range-inputs{display:flex;gap:6px;margin-top:5px;}
.range-inputs input[type=number]{width:50%;padding:4px 7px;border-radius:7px;border:1px solid var(--border);background:var(--bg2);font-size:.74rem;color:var(--ink);outline:none;font-family:'DM Sans',sans-serif;}
.filter-apply{width:100%;padding:9px;margin-top:10px;background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff;border:none;border-radius:10px;font-size:.82rem;font-weight:500;cursor:pointer;font-family:'DM Sans',sans-serif;box-shadow:0 3px 12px rgba(0,0,0,.15);transition:transform .15s;}
.filter-apply:hover{transform:translateY(-1px);}
#dashboard-content{flex:1;min-width:0;padding-left:0;transition:padding-left .3s;}
#filter-panel.open + #dashboard-content{padding-left:14px;}

/* ══ DATA TABLE ═══════════════════════════════════════════════ */
#table-overlay{position:fixed;inset:0;z-index:500;background:var(--bg);opacity:0;pointer-events:none;transition:opacity .3s ease;display:flex;flex-direction:column;}
#table-overlay.open{opacity:1;pointer-events:all;}
#table-header{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:16px 24px 12px;border-bottom:1px solid var(--border2);background:var(--card);backdrop-filter:blur(16px);flex-shrink:0;}
#table-search{padding:7px 13px;border-radius:10px;border:1px solid var(--border);background:var(--bg2);font-size:.8rem;color:var(--ink);outline:none;width:200px;font-family:'DM Sans',sans-serif;}
#table-info{font-size:.76rem;color:var(--muted);}
#table-body{flex:1;overflow:auto;}
#data-table{width:100%;border-collapse:collapse;font-size:.78rem;}
#data-table thead th{position:sticky;top:0;z-index:10;background:var(--card);backdrop-filter:blur(12px);padding:9px 13px;text-align:left;border-bottom:2px solid var(--border);font-size:.68rem;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);cursor:pointer;white-space:nowrap;user-select:none;}
#data-table thead th:hover{color:var(--accent);}
#data-table tbody tr{border-bottom:1px solid var(--border2);transition:background .1s;}
#data-table tbody tr:hover{background:var(--border2);}
#data-table tbody td{padding:7px 13px;color:var(--ink);max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
#table-pagination{display:flex;align-items:center;justify-content:center;gap:7px;padding:12px;border-top:1px solid var(--border2);background:var(--card);flex-shrink:0;}
.pg-btn{padding:5px 12px;border-radius:8px;border:1px solid var(--border);background:var(--bg2);color:var(--ink);font-size:.76rem;cursor:pointer;font-family:'DM Sans',sans-serif;transition:background .13s;}
.pg-btn:hover{background:var(--border);}
.pg-btn.active{background:var(--accent);color:#fff;border-color:var(--accent);}
.pg-btn:disabled{opacity:.35;cursor:default;pointer-events:none;}

/* ══ CHART SWITCHER & DOWNLOAD ════════════════════════════════ */
.cc{position:relative;}
.cc .dl-icon,.cc .switch-icon{position:absolute;top:16px;width:26px;height:26px;border-radius:8px;background:var(--border);border:1px solid var(--border2);display:flex;align-items:center;justify-content:center;cursor:pointer;opacity:0;transition:opacity .2s,background .2s;font-size:.72rem;color:var(--muted);z-index:5;}
.cc:hover .dl-icon,.cc:hover .switch-icon{opacity:1;}
.cc .dl-icon:hover,.cc .switch-icon:hover{background:var(--accent);color:#fff;}
.cc .dl-icon{right:76px;}
.cc .switch-icon{right:46px;}
.switch-menu{position:absolute;top:46px;right:36px;z-index:50;background:var(--card);backdrop-filter:blur(16px);border:1px solid var(--border);border-radius:12px;box-shadow:0 8px 30px rgba(0,0,0,.15);padding:5px;min-width:140px;display:none;}
.switch-menu.open{display:block;}
.switch-opt{padding:6px 11px;font-size:.76rem;color:var(--ink);cursor:pointer;border-radius:8px;transition:background .1s;}
.switch-opt:hover{background:var(--border);}

/* ── CARD EXPAND ICON ─────────────────────────────── */
.cc{position:relative;}
.cc .expand-icon{
  position:absolute;top:16px;right:16px;
  width:26px;height:26px;border-radius:8px;
  background:var(--border);border:1px solid var(--border2);
  display:flex;align-items:center;justify-content:center;
  cursor:pointer;opacity:0;
  transition:opacity .2s,background .2s,transform .15s;
  font-size:.75rem;color:var(--muted);z-index:5;
  backdrop-filter:blur(8px);
}
.cc:hover .expand-icon{opacity:1;}
.cc .expand-icon:hover{background:var(--accent);color:#fff;transform:scale(1.12);}

/* ── DETAIL OVERLAY ───────────────────────────────── */
#detail-overlay{
  position:fixed;inset:0;z-index:500;
  background:var(--bg);
  opacity:0;pointer-events:none;
  transition:opacity .3s ease;
  display:flex;flex-direction:column;
  overflow:hidden;
}
#detail-overlay.open{opacity:1;pointer-events:all;}
#detail-header{
  display:flex;align-items:center;gap:16px;
  padding:20px 28px 14px;
  border-bottom:1px solid var(--border2);
  background:var(--card);
  backdrop-filter:blur(16px);
  flex-shrink:0;
}
#back-btn{
  display:flex;align-items:center;gap:7px;
  cursor:pointer;border:none;outline:none;
  padding:9px 18px;border-radius:30px;
  background:var(--card);border:1px solid var(--border);
  font-size:.82rem;font-weight:500;font-family:'DM Sans',sans-serif;
  color:var(--ink);letter-spacing:.02em;
  box-shadow:0 2px 10px rgba(0,0,0,.08);
  transition:box-shadow .2s,transform .2s,background .2s;
}
#back-btn:hover{transform:translateX(-3px);box-shadow:0 4px 18px rgba(0,0,0,.14);background:var(--border);}
#back-btn .arrow{font-size:.9rem;}
#detail-title{
  font-family:'Cormorant Garamond',serif;
  font-size:1.4rem;font-weight:600;color:var(--ink);
  letter-spacing:-.2px;
}
#detail-stats{
  display:flex;gap:20px;flex-wrap:wrap;
  margin-left:auto;font-size:.78rem;color:var(--muted);
}
#detail-stats span strong{color:var(--ink);font-weight:500;}
#detail-body{
  flex:1;padding:28px;overflow:auto;
  display:flex;align-items:center;justify-content:center;
}
#detail-canvas-wrap{
  width:100%;height:100%;max-height:calc(100vh - 130px);
  background:var(--card);backdrop-filter:blur(18px);
  border-radius:20px;border:1px solid var(--border);
  box-shadow:var(--sh);padding:28px;
  display:flex;align-items:center;justify-content:center;
}
#detail-canvas-wrap canvas{width:100%!important;height:100%!important;}
</style>
<body data-theme="default">
"""

_BODY = """
<canvas id="anim"></canvas>
<div class="shell">
  <header>
    <div class="logo">Data<span>Lens</span> Analytics</div>
    <button id="home-btn" onclick="goHome()" title="Upload a new file" style="display:none;align-items:center;gap:7px;cursor:pointer;border:1px solid var(--border);outline:none;padding:8px 18px;border-radius:30px;background:var(--card);backdrop-filter:blur(12px);font-size:.8rem;font-weight:500;font-family:'DM Sans',sans-serif;color:var(--ink);box-shadow:0 2px 10px rgba(0,0,0,.08);transition:all .2s;white-space:nowrap;">
      &#8962; New File
    </button>
    <div class="theme-drop">
      <button class="theme-trigger">
        <span class="dot"></span>
        Themes
        <span class="arrow">&#9660;</span>
      </button>
      <div class="theme-menu">
        <div class="theme-item active" data-t="default">
          <span class="swatch" style="background:#D4A04A;"></span>Warm Cream
        </div>
        <div class="theme-item" data-t="nature">
          <span class="swatch" style="background:#4C993C;"></span>Lovely Nature
        </div>
        <div class="theme-item" data-t="blossom">
          <span class="swatch" style="background:#DC6482;"></span>Cherry Blossom
        </div>
        <div class="theme-item" data-t="mint">
          <span class="swatch" style="background:#50B9AA;"></span>Winter Mint
        </div>
        <div class="theme-item" data-t="summer">
          <span class="swatch" style="background:#E6A028;"></span>Golden Summer
        </div>
        <div class="theme-item" data-t="classic">
          <span class="swatch" style="background:#2563EB;"></span>Classic
        </div>
      </div>
    </div>
  </header>

  <div id="upload-zone">
    <h2>Upload Your Dataset</h2>
    <p>Drop any CSV and watch 15+ chart types auto-generate &mdash;<br/>
       KPIs, distributions, comparisons, flows &amp; advanced analytics.</p>
    <label class="upload-btn" for="file-input">&#8593;&nbsp; Choose File</label>
    <input type="file" id="file-input" accept=".csv,.tsv,.txt,.xlsx,.xls,.xlsm,.json"/>
    <div class="or-text">&mdash; or drag &amp; drop anywhere &mdash;</div>
    <div class="drop-hint">CSV &middot; Excel (.xlsx .xls) &middot; TSV &middot; JSON &middot; Max 50 MB</div>
    <div id="prog"><div id="prog-bar"></div></div>
  </div>

  <div id="ghost">
    <div class="gc"></div><div class="gc"></div><div class="gc"></div>
    <div class="gc"></div><div class="gc"></div><div class="gc"></div>
  </div>

  <div id="dashboard">
    <div id="meta-bar"></div>

    <!-- TOOLBAR -->
    <div id="toolbar">
      <button class="tb-btn" id="btn-filter" onclick="toggleFilter()">&#9776; Filters <span class="tb-badge" id="filter-badge" style="display:none">0</span></button>
      <button class="tb-btn" onclick="openTable()">&#9783; Data Table</button>
      <button class="tb-btn" onclick="exportCSV()">&#8595; Export CSV</button>
      <button class="tb-btn" onclick="exportPDF()">Print / PDF</button>
      <span style="font-size:.74rem;color:var(--muted);margin-left:4px;" id="filter-status"></span>
    </div>

    <!-- MAIN LAYOUT -->
    <div id="main-layout">
      <div id="filter-panel">
        <div id="filter-inner">
          <h3>Filters <span onclick="clearAllFilters()">Clear All</span></h3>
          <div id="filter-groups"></div>
          <button class="filter-apply" onclick="applyFilters()">&#10003; Apply Filters</button>
        </div>
      </div>
      <div id="dashboard-content">
        <div class="kpi-row" id="kpi-row"></div>
        <div class="sec">Distributions &amp; Histograms</div>
        <div class="grid" id="num-grid"></div>
        <div class="sec">Statistical Summary</div>
        <div class="grid" id="stats-grid"></div>
        <div class="sec">Category Breakdown</div>
        <div class="grid" id="cat-grid"></div>
        <div class="sec">Comparisons &amp; Relationships</div>
        <div class="grid" id="cmp-grid"></div>
        <div class="sec">Trends &amp; Time Series</div>
        <div class="grid" id="trend-grid"></div>
        <div class="sec">Advanced Analytics</div>
        <div class="grid" id="adv-grid"></div>
      </div>
    </div>
  </div>
</div>
<div id="toast"></div>

<!-- DATA TABLE OVERLAY -->
<div id="table-overlay">
  <div id="table-header">
    <button style="display:flex;align-items:center;gap:7px;cursor:pointer;border:1px solid var(--border);outline:none;padding:8px 16px;border-radius:30px;background:var(--card);font-size:.8rem;font-weight:500;font-family:'DM Sans',sans-serif;color:var(--ink);" onclick="closeTable()">&#8592; Back</button>
    <span style="font-family:'Cormorant Garamond',serif;font-size:1.3rem;font-weight:600;color:var(--ink);">Data Table</span>
    <input type="text" id="table-search" placeholder="Search all columns..." oninput="tableSearch(this.value)" style="padding:7px 13px;border-radius:10px;border:1px solid var(--border);background:var(--bg2);font-size:.8rem;color:var(--ink);outline:none;width:200px;font-family:'DM Sans',sans-serif;"/>
    <span id="table-info" style="font-size:.76rem;color:var(--muted);"></span>
    <button class="tb-btn" style="margin-left:auto;" onclick="exportCSV()">&#8595; Export CSV</button>
  </div>
  <div id="table-body"><table id="data-table"><thead id="tbl-head"></thead><tbody id="tbl-body"></tbody></table></div>
  <div id="table-pagination"></div>
</div>

<!-- ── DETAIL OVERLAY ───────────────────────────── -->
<div id="detail-overlay">
  <div id="detail-header">
    <button id="back-btn" onclick="closeDetail()">
      <span class="arrow">&#8592;</span> Back to Dashboard
    </button>
    <div id="detail-title">Chart Detail</div>
    <div id="detail-stats"></div>
  </div>
  <div id="detail-body">
    <div id="detail-canvas-wrap">
      <canvas id="detail-canvas"></canvas>
    </div>
  </div>
</div>
"""

_SCRIPT_ANIM = r"""
<script>
const cv=document.getElementById('anim'),cx=cv.getContext('2d');
let W,H,particles=[],animId=null,currentTheme='default';
function resize(){W=cv.width=window.innerWidth;H=cv.height=window.innerHeight;}
window.addEventListener('resize',()=>{resize();initParticles(currentTheme);});resize();
function rnd(a,b){return Math.random()*(b-a)+a;}
function rndInt(a,b){return Math.floor(rnd(a,b));}

function initDefault(){particles=[];for(let i=0;i<55;i++)particles.push({x:rnd(0,W),y:rnd(0,H),r:rnd(1.5,4.5),vx:rnd(-.15,.15),vy:rnd(-.25,-.06),alpha:rnd(.15,.45),phase:rnd(0,Math.PI*2),col:['#D4A04A','#EED58A','#F5DEB3','#E8C97A'][rndInt(0,4)]});}
function drawDefault(){cx.clearRect(0,0,W,H);particles.forEach(p=>{p.x+=p.vx+Math.sin(p.phase)*.12;p.y+=p.vy;p.phase+=.012;if(p.y<-10){p.y=H+5;p.x=rnd(0,W);}const g=cx.createRadialGradient(p.x,p.y,0,p.x,p.y,p.r*2.5);g.addColorStop(0,p.col+'BB');g.addColorStop(1,p.col+'00');cx.beginPath();cx.fillStyle=g;cx.arc(p.x,p.y,p.r*2.5,0,Math.PI*2);cx.fill();});}

function initNature(){particles=[];for(let i=0;i<38;i++)particles.push({x:rnd(0,W),y:rnd(-H,H),r:rnd(5,11),vx:rnd(-.3,.3),vy:rnd(.4,1),rot:rnd(0,Math.PI*2),rotV:rnd(-.025,.025),sp:rnd(0,Math.PI*2),ss:rnd(.008,.02),col:['#4C993C','#6DB860','#A8D5A0','#3A7A2C','#88C878','#C8E8C0'][rndInt(0,6)]});}
function drawNature(){cx.clearRect(0,0,W,H);particles.forEach(p=>{p.y+=p.vy;p.x+=p.vx+Math.sin(p.sp)*.6;p.sp+=p.ss;p.rot+=p.rotV;if(p.y>H+20){p.y=-15;p.x=rnd(0,W);}cx.save();cx.translate(p.x,p.y);cx.rotate(p.rot);cx.globalAlpha=.55;cx.beginPath();cx.fillStyle=p.col;cx.ellipse(0,0,p.r,p.r*.5,0,0,Math.PI*2);cx.fill();cx.strokeStyle=p.col+'88';cx.lineWidth=.7;cx.beginPath();cx.moveTo(-p.r,0);cx.lineTo(p.r,0);cx.stroke();cx.globalAlpha=1;cx.restore();});}

function initBlossom(){particles=[];for(let i=0;i<50;i++)particles.push({x:rnd(0,W),y:rnd(-H*.5,H),r:rnd(4,9),vx:rnd(-.4,.4),vy:rnd(.5,1.2),rot:rnd(0,Math.PI*2),rotV:rnd(-.03,.03),sp:rnd(0,Math.PI*2),ss:rnd(.01,.025),col:['#FFD0DC','#F4B8C8','#E88098','#FFE8EE','#DC6482'][rndInt(0,5)]});}
function drawBlossom(){cx.clearRect(0,0,W,H);particles.forEach(p=>{p.y+=p.vy;p.x+=p.vx+Math.sin(p.sp)*.8;p.sp+=p.ss;p.rot+=p.rotV;if(p.y>H+15){p.y=-12;p.x=rnd(0,W);}cx.save();cx.translate(p.x,p.y);cx.rotate(p.rot);cx.globalAlpha=.6;cx.fillStyle=p.col;cx.beginPath();for(let k=0;k<5;k++){const a=(k*2*Math.PI)/5-Math.PI/2;cx.ellipse(Math.cos(a)*p.r*.55,Math.sin(a)*p.r*.55,p.r*.55,p.r*.3,a,0,Math.PI*2);}cx.fill();cx.globalAlpha=1;cx.restore();});}

function initMint(){particles=[];for(let i=0;i<60;i++)particles.push({x:rnd(0,W),y:rnd(-H,H),r:rnd(2,7),vx:rnd(-.2,.2),vy:rnd(.3,.9),rot:rnd(0,Math.PI),rotV:rnd(-.01,.01),sp:rnd(0,Math.PI*2),ss:rnd(.006,.015),type:Math.random()<.5?'flake':'crystal',col:['#C8F0EC','#A8E0D8','#DCF8F4','#50B9AA','#90DDD4'][rndInt(0,5)]});}
function drawMint(){cx.clearRect(0,0,W,H);particles.forEach(p=>{p.y+=p.vy;p.x+=p.vx+Math.sin(p.sp)*.4;p.sp+=p.ss;p.rot+=p.rotV;if(p.y>H+15){p.y=-12;p.x=rnd(0,W);}cx.save();cx.translate(p.x,p.y);cx.rotate(p.rot);cx.globalAlpha=.55;cx.strokeStyle=p.col;cx.fillStyle=p.col+'44';cx.lineWidth=.9;if(p.type==='flake'){for(let k=0;k<6;k++){cx.save();cx.rotate(k*Math.PI/3);cx.beginPath();cx.moveTo(0,0);cx.lineTo(0,-p.r);cx.moveTo(0,-p.r*.5);cx.lineTo(p.r*.25,-p.r*.7);cx.moveTo(0,-p.r*.5);cx.lineTo(-p.r*.25,-p.r*.7);cx.stroke();cx.restore();}}else{cx.beginPath();cx.arc(0,0,p.r,0,Math.PI*2);cx.fill();cx.stroke();}cx.globalAlpha=1;cx.restore();});}

function initSummer(){particles=[];for(let i=0;i<48;i++)particles.push({x:rnd(0,W),y:rnd(H*.3,H),r:rnd(2,5.5),vx:rnd(-.18,.18),vy:rnd(-.35,-.08),phase:rnd(0,Math.PI*2),gp:rnd(0,Math.PI*2),gs:rnd(.015,.04),col:['#E6A028','#F8D888','#FCE8A0','#FFEE60','#D4880C'][rndInt(0,5)]});}
function drawSummer(){cx.clearRect(0,0,W,H);particles.forEach(p=>{p.x+=p.vx+Math.sin(p.phase)*.3;p.y+=p.vy;p.phase+=.018;p.gp+=p.gs;if(p.y<-10){p.y=H+5;p.x=rnd(0,W);}const glow=p.r*(2.5+Math.sin(p.gp)*1.2);const g=cx.createRadialGradient(p.x,p.y,0,p.x,p.y,glow*2);g.addColorStop(0,p.col+'FF');g.addColorStop(.3,p.col+'AA');g.addColorStop(1,p.col+'00');cx.beginPath();cx.globalAlpha=.25+Math.sin(p.gp)*.18;cx.fillStyle=g;cx.arc(p.x,p.y,glow*2,0,Math.PI*2);cx.fill();cx.globalAlpha=1;});}

function initClassic(){
  particles=[];
  const colors=['#2563EB','#DC2626','#16A34A','#D97706','#7C3AED','#0891B2'];
  for(let i=0;i<30;i++)particles.push({
    x:rnd(0,W),y:rnd(0,H),
    size:rnd(14,36),col:colors[rndInt(0,colors.length)],
    vx:rnd(-.18,.18),vy:rnd(-.18,.18),
    phase:rnd(0,Math.PI*2),rotV:rnd(-.012,.012),rot:rnd(0,Math.PI*2),
    shape:rndInt(0,3) // 0=square,1=circle,2=triangle
  });
}
function drawClassic(){
  cx.clearRect(0,0,W,H);
  particles.forEach(p=>{
    p.x+=p.vx+Math.sin(p.phase)*.15;p.y+=p.vy;p.phase+=.008;p.rot+=p.rotV;
    if(p.x<-40)p.x=W+40;if(p.x>W+40)p.x=-40;
    if(p.y<-40)p.y=H+40;if(p.y>H+40)p.y=-40;
    cx.save();cx.translate(p.x,p.y);cx.rotate(p.rot);cx.globalAlpha=.08;
    cx.fillStyle=p.col;cx.strokeStyle=p.col;cx.lineWidth=1.5;
    if(p.shape===0){cx.fillRect(-p.size/2,-p.size/2,p.size,p.size);cx.strokeRect(-p.size/2,-p.size/2,p.size,p.size);}
    else if(p.shape===1){cx.beginPath();cx.arc(0,0,p.size/2,0,Math.PI*2);cx.fill();cx.stroke();}
    else{cx.beginPath();cx.moveTo(0,-p.size/2);cx.lineTo(p.size/2,p.size/2);cx.lineTo(-p.size/2,p.size/2);cx.closePath();cx.fill();cx.stroke();}
    cx.globalAlpha=1;cx.restore();
  });
}

const inits={default:initDefault,nature:initNature,blossom:initBlossom,mint:initMint,summer:initSummer,classic:initClassic};
const draws={default:drawDefault,nature:drawNature,blossom:drawBlossom,mint:drawMint,summer:drawSummer,classic:drawClassic};
function initParticles(t){if(animId)cancelAnimationFrame(animId);inits[t]();(function loop(){draws[t]();animId=requestAnimationFrame(loop);})();}
initParticles('default');
</script>
"""

_SCRIPT_CHARTS = r"""
<script>
// ── Palette (reads from body where data-theme lives) ──────────────────────
function cssVar(n){return getComputedStyle(document.body).getPropertyValue(n).trim();}
function getPal(){return['--p0','--p1','--p2','--p3','--p4','--p5','--p6','--p7','--p8','--p9'].map(v=>cssVar(v));}
function getPalA(){return getPal().map(c=>c+'CC');}
function gridCol(){return cssVar('--border')||'rgba(120,120,120,0.1)';}
function mutedCol(){return cssVar('--muted')||'#888';}
function inkCol(){return cssVar('--ink')||'#222';}
function bgCol(){return cssVar('--bg2')||'#fff';}

// ── Registry (destroy + recreate on theme switch) ─────────────────────────
let chartRegistry=[], liveInstances={}, _corrData=null, _boxData=null;
function mkChart(id,cfg){const el=document.getElementById(id);if(!el)return null;if(liveInstances[id]){try{liveInstances[id].destroy();}catch(e){}}const ch=new Chart(el,cfg);liveInstances[id]=ch;return ch;}
function regChart(id,kind,labels,values,extra={}){chartRegistry.push({id,kind,labels,values,extra});requestAnimationFrame(()=>mkChart(id,buildCfg({id,kind,labels,values,extra})));}

function scaleOpts(){const gc=gridCol(),mc=mutedCol();return{grid:{color:gc},ticks:{color:mc}};}

function buildCfg(e){
  const pal=getPal(),palA=getPalA(),sc=scaleOpts(),mc=mutedCol();
  switch(e.kind){
    case 'bar': return{type:'bar',data:{labels:e.labels,datasets:[{label:e.extra.label,data:e.values,backgroundColor:palA,borderColor:pal,borderWidth:1.5,borderRadius:6}]},options:{indexAxis:'x',responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{...sc,ticks:{...sc.ticks,maxRotation:35}},y:{...sc}}}};
    case 'barH': return{type:'bar',data:{labels:e.labels,datasets:[{label:e.extra.label,data:e.values,backgroundColor:palA,borderColor:pal,borderWidth:1.5,borderRadius:6}]},options:{indexAxis:'y',responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{...sc},y:{...sc}}}};
    case 'line': return{type:'line',data:{labels:e.labels,datasets:[{label:e.extra.label,data:e.values,borderColor:pal[0],backgroundColor:pal[0]+'28',borderWidth:2.5,pointRadius:3,pointBackgroundColor:pal[0],fill:true,tension:.4}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{...sc,ticks:{...sc.ticks,maxTicksLimit:8,maxRotation:30}},y:{...sc}}}};
    case 'stepLine': return{type:'line',data:{labels:e.labels,datasets:[{label:e.extra.label,data:e.values,borderColor:pal[1],backgroundColor:pal[1]+'22',borderWidth:2,pointRadius:2,fill:true,stepped:true}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{...sc,ticks:{...sc.ticks,maxTicksLimit:10}},y:{...sc}}}};
    case 'doughnut': return{type:'doughnut',data:{labels:e.labels,datasets:[{label:e.extra.label,data:e.values,backgroundColor:palA,borderColor:pal,borderWidth:1.5}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:'right',labels:{padding:14,color:mc}}}}};
    case 'pie': return{type:'pie',data:{labels:e.labels,datasets:[{label:e.extra.label,data:e.values,backgroundColor:palA,borderColor:pal,borderWidth:1.5}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:'right',labels:{padding:12,color:mc}}}}};
    case 'polar': return{type:'polarArea',data:{labels:e.labels,datasets:[{label:e.extra.label,data:e.values,backgroundColor:palA,borderColor:pal,borderWidth:1.5}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:'right',labels:{padding:12,color:mc}}},scales:{r:{...sc,ticks:{...sc.ticks,backdropColor:'transparent'}}}}};
    case 'scatter': return{type:'scatter',data:{datasets:[{label:e.extra.label,data:e.values,backgroundColor:pal[0]+'55',borderColor:pal[1],borderWidth:.8,pointRadius:3}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{...sc,title:{display:true,text:e.extra.xl,color:mc}},y:{...sc,title:{display:true,text:e.extra.yl,color:mc}}}}};
    case 'bubble': return{type:'bubble',data:{datasets:[{label:e.extra.label,data:e.values,backgroundColor:pal[0]+'66',borderColor:pal[1],borderWidth:1}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{x:{...sc,title:{display:true,text:e.extra.xl,color:mc}},y:{...sc,title:{display:true,text:e.extra.yl,color:mc}}}}};
    case 'radar': return{type:'radar',data:{labels:e.labels,datasets:e.extra.series.map((s,i)=>({label:s.label,data:s.values,borderColor:pal[i%10],backgroundColor:pal[i%10]+'33',borderWidth:2,pointRadius:3,pointBackgroundColor:pal[i%10]}))},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{color:mc,padding:10}}},scales:{r:{grid:{color:gridCol()},ticks:{color:mc,backdropColor:'transparent'},pointLabels:{color:mc}}}}};
    case 'groupedBar': return{type:'bar',data:{labels:e.labels,datasets:e.extra.series.map((s,i)=>({label:s.label,data:s.values,backgroundColor:palA[i],borderColor:pal[i],borderWidth:1.5,borderRadius:4}))},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{color:mc,padding:10}}},scales:{x:{...sc,ticks:{...sc.ticks,maxRotation:30}},y:{...sc}}}};
    case 'stackedBar': return{type:'bar',data:{labels:e.labels,datasets:e.extra.series.map((s,i)=>({label:s.label,data:s.values,backgroundColor:palA[i],borderColor:pal[i],borderWidth:1}))},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{color:mc,padding:10}}},scales:{x:{...sc,stacked:true,ticks:{...sc.ticks,maxRotation:30}},y:{...sc,stacked:true}}}};
    case 'histCurve': return{type:'bar',data:{labels:e.labels,datasets:[{type:'bar',label:'Count',data:e.values,backgroundColor:pal[0]+'99',borderColor:pal[0],borderWidth:1,borderRadius:4,order:2},{type:'line',label:'Normal Curve',data:e.extra.curve,borderColor:pal[1],borderWidth:2,pointRadius:0,fill:false,tension:.4,order:1}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{color:mc,padding:10}}},scales:{x:{...sc,ticks:{...sc.ticks,maxRotation:30}},y:{...sc}}}};
  }
}
</script>
"""

_SCRIPT_CUSTOM = r"""
<script>
// ══════════════════════════════════════════════════════════════
//  CUSTOM CANVAS VISUALIZATIONS  (all theme-aware)
// ══════════════════════════════════════════════════════════════

// ── Box Plots ────────────────────────────────────────────────
function drawBoxPlots(boxes){
  _boxData=boxes;_renderBoxPlots();
}
function _renderBoxPlots(){
  if(!_boxData)return;
  const el=document.getElementById('box-cv');
  if(!el)return;
  const W=el.parentElement.offsetWidth,H=el.parentElement.offsetHeight||260;
  el.width=W;el.height=H;
  const cx2=el.getContext('2d');
  const pal=getPal(),mc=mutedCol(),ink=inkCol(),bg=bgCol();
  const n=_boxData.length,pad=50,bw=Math.min(40,(W-pad*2)/n-20);
  const allVals=_boxData.flatMap(b=>[b.min,b.max]);
  const gMin=Math.min(...allVals),gMax=Math.max(...allVals),range=gMax-gMin||1;
  function yt(v){return pad+((gMax-v)/range)*(H-pad*2);}
  // grid lines
  cx2.strokeStyle=gridCol();cx2.lineWidth=.7;
  for(let i=0;i<=4;i++){const y=pad+i*(H-pad*2)/4;cx2.beginPath();cx2.moveTo(pad,y);cx2.lineTo(W-20,y);cx2.stroke();
    cx2.fillStyle=mc;cx2.font='9px DM Sans';cx2.textAlign='right';
    cx2.fillText((gMax-i*(gMax-gMin)/4).toFixed(1),pad-4,y+3);}
  _boxData.forEach((b,i)=>{
    const cx_=pad+(i+.5)*(W-pad*2)/n;
    const col=pal[i%10];
    // whisker line
    cx2.strokeStyle=col;cx2.lineWidth=1.5;
    cx2.beginPath();cx2.moveTo(cx_,yt(b.min));cx2.lineTo(cx_,yt(b.max));cx2.stroke();
    // whisker caps
    [b.min,b.max].forEach(v=>{cx2.beginPath();cx2.moveTo(cx_-bw/4,yt(v));cx2.lineTo(cx_+bw/4,yt(v));cx2.stroke();});
    // IQR box
    const y1=yt(b.q3),y2=yt(b.q1),h2=y2-y1;
    cx2.fillStyle=col+'44';cx2.strokeStyle=col;cx2.lineWidth=1.5;
    cx2.fillRect(cx_-bw/2,y1,bw,h2);cx2.strokeRect(cx_-bw/2,y1,bw,h2);
    // median line
    cx2.strokeStyle=col;cx2.lineWidth=2.5;
    cx2.beginPath();cx2.moveTo(cx_-bw/2,yt(b.median));cx2.lineTo(cx_+bw/2,yt(b.median));cx2.stroke();
    // mean dot
    cx2.fillStyle=ink;cx2.beginPath();cx2.arc(cx_,yt(b.mean),3.5,0,Math.PI*2);cx2.fill();
    // label
    cx2.fillStyle=mc;cx2.font='9px DM Sans';cx2.textAlign='center';
    const lbl=b.col.length>10?b.col.slice(0,9)+'~':b.col;
    cx2.fillText(lbl,cx_,H-8);
  });
}

// ── Funnel ───────────────────────────────────────────────────
function drawFunnel(data){
  const el=document.getElementById('funnel-cv');if(!el)return;
  const W=el.parentElement.offsetWidth,H=el.parentElement.offsetHeight||260;
  el.width=W;el.height=H;
  const cx2=el.getContext('2d'),pal=getPal(),mc=mutedCol(),ink=inkCol();
  const n=data.labels.length,rowH=(H-40)/n,maxV=data.values[0]||1;
  data.labels.forEach((lbl,i)=>{
    const ratio=data.values[i]/maxV;
    const barW=(W-80)*ratio,x=(W-barW)/2,y=20+i*rowH;
    const col=pal[i%10];
    cx2.fillStyle=col+'CC';cx2.beginPath();
    cx2.roundRect(x,y+3,barW,rowH-6,5);cx2.fill();
    cx2.fillStyle=ink;cx2.font='bold 11px DM Sans';cx2.textAlign='center';
    cx2.fillText(lbl,W/2,y+rowH/2+4);
    cx2.fillStyle=mc;cx2.font='10px DM Sans';cx2.textAlign='right';
    cx2.fillText(data.values[i].toLocaleString(),W-8,y+rowH/2+4);
  });
}

// ── Waterfall ─────────────────────────────────────────────────
function drawWaterfall(data){
  const el=document.getElementById('wfall-cv');if(!el)return;
  const W=el.parentElement.offsetWidth,H=el.parentElement.offsetHeight||260;
  el.width=W;el.height=H;
  const cx2=el.getContext('2d'),pal=getPal(),mc=mutedCol(),ink=inkCol();
  const n=data.labels.length,pad=50;
  const vals=data.values;
  let running=0,bars=[];
  vals.forEach(v=>{bars.push({start:running,end:running+v,val:v});running+=v;});
  const allY=bars.flatMap(b=>[b.start,b.end]);
  const gMin=Math.min(0,...allY),gMax=Math.max(...allY),range=gMax-gMin||1;
  function yt(v){return pad+((gMax-v)/range)*(H-pad*2);}
  const bw=(W-pad*2)/n-6;
  cx2.strokeStyle=gridCol();cx2.lineWidth=.7;
  for(let i=0;i<=4;i++){const y=pad+i*(H-pad*2)/4;cx2.beginPath();cx2.moveTo(pad,y);cx2.lineTo(W-10,y);cx2.stroke();
    cx2.fillStyle=mc;cx2.font='9px DM Sans';cx2.textAlign='right';
    cx2.fillText((gMax-i*(gMax-gMin)/4).toFixed(0),pad-3,y+3);}
  bars.forEach((b,i)=>{
    const x=pad+i*(bw+6);const y1=yt(b.end),y2=yt(b.start),h2=Math.abs(y2-y1)||1;
    const col=b.val>=0?pal[0]:pal[5];
    cx2.fillStyle=col+'CC';cx2.strokeStyle=col;cx2.lineWidth=1;
    cx2.fillRect(x,Math.min(y1,y2),bw,h2);cx2.strokeRect(x,Math.min(y1,y2),bw,h2);
    // connector
    if(i<n-1){cx2.strokeStyle=mc+'88';cx2.lineWidth=.8;cx2.setLineDash([3,3]);cx2.beginPath();cx2.moveTo(x+bw,yt(b.end));cx2.lineTo(x+bw+6,yt(b.end));cx2.stroke();cx2.setLineDash([]);}
    cx2.fillStyle=mc;cx2.font='8px DM Sans';cx2.textAlign='center';
    const lbl=data.labels[i].slice(0,8);cx2.fillText(lbl,x+bw/2,H-6);
  });
}

// ── Gauge KPI Row ──────────────────────────────────────────────
function drawGauges(kpis){
  kpis.slice(0,6).forEach((k,i)=>{
    const el=document.getElementById(`gauge-${i}`);if(!el)return;
    const sz=Math.min(el.parentElement.offsetWidth,el.offsetHeight||160);
    el.width=sz;el.height=sz*.65;
    const cx2=el.getContext('2d'),pal=getPal(),mc=mutedCol(),ink=inkCol();
    const cx_=sz/2,cy=sz*.6,r=sz*.38,pct=Math.min(k.avg/k.max,1)||.5;
    const startA=Math.PI,endA=Math.PI+Math.PI*pct;
    cx2.strokeStyle=gridCol();cx2.lineWidth=sz*.07;cx2.lineCap='round';
    cx2.beginPath();cx2.arc(cx_,cy,r,Math.PI,Math.PI*2);cx2.stroke();
    cx2.strokeStyle=pal[i%10];
    cx2.beginPath();cx2.arc(cx_,cy,r,startA,endA);cx2.stroke();
    cx2.fillStyle=ink;cx2.font=`bold ${Math.round(sz*.1)}px Cormorant Garamond`;cx2.textAlign='center';
    cx2.fillText(fmtN(k.avg),cx_,cy+sz*.04);
    cx2.fillStyle=mc;cx2.font=`${Math.round(sz*.065)}px DM Sans`;
    const lbl=k.label.length>12?k.label.slice(0,11)+'~':k.label;
    cx2.fillText(lbl,cx_,cy+sz*.14);
  });
}

// ── Percentile Bar ────────────────────────────────────────────
function drawPercentiles(data){
  const el=document.getElementById('pct-cv');if(!el)return;
  const W=el.parentElement.offsetWidth,H=el.parentElement.offsetHeight||180;
  el.width=W;el.height=H;
  const cx2=el.getContext('2d'),pal=getPal(),mc=mutedCol(),ink=inkCol();
  const n=data.labels.length,pad=40,bw=(W-pad*2)/n-8;
  const gMax=Math.max(...data.values)||1;
  function yt(v){return pad+(1-v/gMax)*(H-pad*2);}
  data.labels.forEach((lbl,i)=>{
    const x=pad+i*(bw+8),y=yt(data.values[i]),h2=H-pad-y;
    const col=pal[Math.floor(i/data.labels.length*10)%10];
    const g=cx2.createLinearGradient(0,y,0,H-pad);
    g.addColorStop(0,col+'EE');g.addColorStop(1,col+'44');
    cx2.fillStyle=g;cx2.beginPath();cx2.roundRect(x,y,bw,h2,4);cx2.fill();
    cx2.fillStyle=mc;cx2.font='9px DM Sans';cx2.textAlign='center';
    cx2.fillText(lbl,x+bw/2,H-pad+12);
    cx2.fillStyle=ink;cx2.font='bold 9px DM Sans';
    cx2.fillText(fmtN(data.values[i]),x+bw/2,y-4);
  });
}

function fmtN(n){if(n==null)return'—';if(Math.abs(n)>=1e9)return(n/1e9).toFixed(1)+'B';if(Math.abs(n)>=1e6)return(n/1e6).toFixed(1)+'M';if(Math.abs(n)>=1e3)return(n/1e3).toFixed(1)+'K';return parseFloat(n.toFixed(2)).toLocaleString();}
</script>
"""

_SCRIPT_THEME = r"""
<script>
// ── Correlation Heatmap ───────────────────────────────────────
function drawCorr(corr){_corrData=corr;_renderCorr();}
function _renderCorr(){
  if(!_corrData)return;
  const corr=_corrData,el=document.getElementById('corr-cv');if(!el)return;
  const W=el.parentElement.offsetWidth,H=el.parentElement.offsetHeight||280;
  el.width=W;el.height=H;
  const cx2=el.getContext('2d'),n=corr.labels.length,pad=64;
  const cW=(W-pad*2)/n,cH=(H-pad*2)/n;
  const pal=getPal(),mc=mutedCol(),ink=inkCol(),bg=bgCol();
  corr.matrix.forEach((row,i)=>row.forEach((v,j)=>{
    const x=pad+j*cW,y=pad+i*cH,t=(v+1)/2;
    cx2.globalAlpha=.18+t*.78;cx2.fillStyle=pal[0];cx2.fillRect(x,y,cW-2,cH-2);cx2.globalAlpha=1;
    cx2.fillStyle=t>.6?bg:ink;
    cx2.font=`${Math.max(9,Math.min(13,cW*.28))}px DM Sans`;
    cx2.textAlign='center';cx2.textBaseline='middle';cx2.fillText(v.toFixed(2),x+cW/2,y+cH/2);
  }));
  cx2.fillStyle=mc;cx2.font='10px DM Sans';cx2.textAlign='right';
  corr.labels.forEach((l,i)=>cx2.fillText(l.length>12?l.slice(0,11)+'~':l,pad-4,pad+i*cH+cH/2));
  cx2.textAlign='center';
  corr.labels.forEach((l,i)=>{cx2.save();cx2.translate(pad+i*cW+cW/2,pad-4);cx2.rotate(-Math.PI/5);cx2.fillText(l.length>10?l.slice(0,9)+'~':l,0,0);cx2.restore();});
}

// ── Theme Switcher ────────────────────────────────────────────
document.querySelectorAll('.theme-item').forEach(item=>{
  item.addEventListener('click',()=>{
    const t=item.dataset.t;
    document.body.setAttribute('data-theme',t);
    document.querySelectorAll('.theme-item').forEach(b=>b.classList.remove('active'));
    item.classList.add('active');
    // update the dot colour on the trigger button
    const dot=document.querySelector('.theme-trigger .dot');
    if(dot) dot.style.background=item.querySelector('.swatch').style.background;
    currentTheme=t;
    initParticles(t);
    setTimeout(()=>{
      chartRegistry.forEach(e=>{        const el=document.getElementById(e.id);if(!el)return;
        if(liveInstances[e.id]){try{liveInstances[e.id].destroy();}catch(x){}delete liveInstances[e.id];}
        mkChart(e.id,buildCfg(e));
      });
      _renderCorr();
      _renderBoxPlots();
      if(_boxData)drawGauges(document.getElementById('kpi-row')?currentKpis:[]);
      const fi=document.getElementById('funnel-cv');if(fi&&currentFunnel)drawFunnel(currentFunnel);
      const wi=document.getElementById('wfall-cv');if(wi&&currentWfall)drawWaterfall(currentWfall);
      const pi=document.getElementById('pct-cv');if(pi&&currentPct)drawPercentiles(currentPct);
      window.dispatchEvent(new Event('themeChanged'));
    },30);
  });
});

Chart.defaults.font.family="'DM Sans',sans-serif";
Chart.defaults.font.size=11;

// storage for theme-redraw
let currentKpis=[],currentFunnel=null,currentWfall=null,currentPct=null;
</script>
"""

_SCRIPT_DASH = r"""
<script>
// ── Utilities ─────────────────────────────────────────────────
function toast(msg,dur=2800){const t=document.getElementById('toast');t.textContent=msg;t.classList.add('show');setTimeout(()=>t.classList.remove('show'),dur);}
function fmt(n){if(n>=1e9)return(n/1e9).toFixed(1)+'B';if(n>=1e6)return(n/1e6).toFixed(1)+'M';if(n>=1e3)return(n/1e3).toFixed(1)+'K';return n.toLocaleString();}
function addCard(cont,title,id,wide,tall,med){
  const d=document.createElement('div');d.className='cc'+(wide?' wide':'');
  const switchable=['bar','barH','line','doughnut','pie','polar','scatter'];
  const swHtml=`<div class="switch-icon" title="Change chart type" onclick="openSwitcher(event,'${id}')">&#8645;</div>
    <div class="switch-menu" id="sw-${id}"></div>`;
  d.innerHTML=`<h4>${title}</h4>
    <div class="cw${tall?' tall':med?' med':''}"><canvas id="${id}"></canvas></div>
    <div class="dl-icon" title="Download" onclick="downloadChart('${id}','${title.replace(/'/g,"\\'")}')">&#8681;</div>
    ${swHtml}
    <div class="expand-icon" title="Expand" onclick="openDetail('${id}','${title.replace(/'/g,"\\'")}')">&#x26F6;</div>`;
  document.getElementById(cont).appendChild(d);
}

// ── DETAIL VIEW ────────────────────────────────────────────────
let _detailChart = null;
let _detailCustom = null; // {type, data} for canvas-drawn charts

function openDetail(srcId, title){
  const overlay = document.getElementById('detail-overlay');
  const wrap    = document.getElementById('detail-canvas-wrap');
  document.getElementById('detail-title').textContent = title;

  // destroy previous detail chart
  if(_detailChart){try{_detailChart.destroy();}catch(e){} _detailChart=null;}
  _detailCustom=null;

  // check if this is a Chart.js chart
  const reg = chartRegistry.find(e=>e.id===srcId);
  if(reg){
    // build a fresh Chart.js chart in the detail canvas
    wrap.innerHTML='<canvas id="detail-canvas"></canvas>';
    const cfg = buildCfg({...reg, id:'detail-canvas'});
    // boost font sizes for big view
    if(cfg.options && cfg.options.plugins && cfg.options.plugins.legend)
      cfg.options.plugins.legend.labels = {...(cfg.options.plugins.legend.labels||{}), font:{size:13}};
    if(cfg.options && cfg.options.scales){
      Object.values(cfg.options.scales).forEach(ax=>{
        if(ax.ticks) ax.ticks.font={size:12};
        if(ax.title) ax.title.font={size:13};
      });
    }
    _detailChart = new Chart(document.getElementById('detail-canvas'), cfg);
    // populate stats
    const stats = buildDetailStats(reg);
    document.getElementById('detail-stats').innerHTML = stats;
  } else {
    // custom canvas chart — store type and redraw
    const customMap = {
      'box-cv':    {type:'box'},
      'corr-cv':   {type:'corr'},
      'funnel-cv': {type:'funnel'},
      'wfall-cv':  {type:'waterfall'},
      'pct-cv':    {type:'pct'},
    };
    const info = customMap[srcId];
    if(info){
      _detailCustom = info.type;
      wrap.innerHTML='<canvas id="detail-canvas"></canvas>';
      document.getElementById('detail-stats').innerHTML='';
      requestAnimationFrame(()=>redrawCustomDetail(info.type));
    }
  }

  overlay.classList.add('open');
  document.body.style.overflow='hidden';

  // keyboard ESC
  document._detailEsc = (e)=>{ if(e.key==='Escape') closeDetail(); };
  document.addEventListener('keydown', document._detailEsc);
}

function redrawCustomDetail(type){
  const el=document.getElementById('detail-canvas');
  if(!el)return;
  const W=el.parentElement.offsetWidth-56, H=el.parentElement.offsetHeight-56;
  el.width=W; el.height=H;
  if(type==='box'    && _boxData)     { _boxDataDetail(el,W,H); }
  if(type==='corr'   && _corrData)    { _corrDetail(el,W,H); }
  if(type==='funnel' && currentFunnel){ _funnelDetail(el,W,H); }
  if(type==='waterfall'&&currentWfall){ _wfallDetail(el,W,H); }
  if(type==='pct'    && currentPct)   { _pctDetail(el,W,H); }
}

// scaled-up redraw helpers (same logic, bigger canvas)
function _boxDataDetail(el,W,H){ const tmp=_boxData; _boxData=tmp; const orig=document.getElementById('box-cv'); el.width=W;el.height=H; const cx2=el.getContext('2d'),pal=getPal(),mc=mutedCol(),ink=inkCol(); const n=_boxData.length,pad=60,bw=Math.min(60,(W-pad*2)/n-24); const allVals=_boxData.flatMap(b=>[b.min,b.max]); const gMin=Math.min(...allVals),gMax=Math.max(...allVals),range=gMax-gMin||1; function yt(v){return pad+((gMax-v)/range)*(H-pad*2);} cx2.strokeStyle=gridCol();cx2.lineWidth=.7; for(let i=0;i<=4;i++){const y=pad+i*(H-pad*2)/4;cx2.beginPath();cx2.moveTo(pad,y);cx2.lineTo(W-20,y);cx2.stroke();cx2.fillStyle=mc;cx2.font='11px DM Sans';cx2.textAlign='right';cx2.fillText((gMax-i*(gMax-gMin)/4).toFixed(1),pad-5,y+4);} _boxData.forEach((b,i)=>{const cx_=pad+(i+.5)*(W-pad*2)/n,col=pal[i%10];cx2.strokeStyle=col;cx2.lineWidth=2;cx2.beginPath();cx2.moveTo(cx_,yt(b.min));cx2.lineTo(cx_,yt(b.max));cx2.stroke();[b.min,b.max].forEach(v=>{cx2.beginPath();cx2.moveTo(cx_-bw/4,yt(v));cx2.lineTo(cx_+bw/4,yt(v));cx2.stroke();});const y1=yt(b.q3),y2=yt(b.q1),h2=y2-y1;cx2.fillStyle=col+'44';cx2.strokeStyle=col;cx2.lineWidth=2;cx2.fillRect(cx_-bw/2,y1,bw,h2);cx2.strokeRect(cx_-bw/2,y1,bw,h2);cx2.strokeStyle=col;cx2.lineWidth=3;cx2.beginPath();cx2.moveTo(cx_-bw/2,yt(b.median));cx2.lineTo(cx_+bw/2,yt(b.median));cx2.stroke();cx2.fillStyle=ink;cx2.beginPath();cx2.arc(cx_,yt(b.mean),4.5,0,Math.PI*2);cx2.fill();cx2.fillStyle=mc;cx2.font='11px DM Sans';cx2.textAlign='center';cx2.fillText(b.col.length>12?b.col.slice(0,11)+'~':b.col,cx_,H-10);}); }
function _corrDetail(el,W,H){ el.width=W;el.height=H; const cx2=el.getContext('2d'),corr=_corrData,n=corr.labels.length,pad=80; const cW=(W-pad*2)/n,cH=(H-pad*2)/n,pal=getPal(),mc=mutedCol(),ink=inkCol(),bg=bgCol(); corr.matrix.forEach((row,i)=>row.forEach((v,j)=>{const x=pad+j*cW,y=pad+i*cH,t=(v+1)/2;cx2.globalAlpha=.18+t*.78;cx2.fillStyle=pal[0];cx2.fillRect(x,y,cW-3,cH-3);cx2.globalAlpha=1;cx2.fillStyle=t>.6?bg:ink;cx2.font=`bold ${Math.max(11,Math.min(15,cW*.28))}px DM Sans`;cx2.textAlign='center';cx2.textBaseline='middle';cx2.fillText(v.toFixed(2),x+cW/2,y+cH/2);})); cx2.fillStyle=mc;cx2.font='12px DM Sans';cx2.textAlign='right'; corr.labels.forEach((l,i)=>cx2.fillText(l.length>14?l.slice(0,13)+'~':l,pad-6,pad+i*cH+cH/2)); cx2.textAlign='center'; corr.labels.forEach((l,i)=>{cx2.save();cx2.translate(pad+i*cW+cW/2,pad-6);cx2.rotate(-Math.PI/5);cx2.fillText(l.length>12?l.slice(0,11)+'~':l,0,0);cx2.restore();}); }
function _funnelDetail(el,W,H){ el.width=W;el.height=H; const cx2=el.getContext('2d'),data=currentFunnel,pal=getPal(),mc=mutedCol(),ink=inkCol(); const n=data.labels.length,rowH=(H-60)/n,maxV=data.values[0]||1; data.labels.forEach((lbl,i)=>{const ratio=data.values[i]/maxV,barW=(W-100)*ratio,x=(W-barW)/2,y=30+i*rowH,col=pal[i%10];cx2.fillStyle=col+'CC';cx2.beginPath();cx2.roundRect(x,y+4,barW,rowH-8,7);cx2.fill();cx2.fillStyle=ink;cx2.font=`bold 13px DM Sans`;cx2.textAlign='center';cx2.fillText(lbl,W/2,y+rowH/2+5);cx2.fillStyle=mc;cx2.font='12px DM Sans';cx2.textAlign='right';cx2.fillText(data.values[i].toLocaleString(),W-12,y+rowH/2+5);}); }
function _wfallDetail(el,W,H){ el.width=W;el.height=H; const cx2=el.getContext('2d'),data=currentWfall,pal=getPal(),mc=mutedCol(); const n=data.labels.length,pad=60; let running=0,bars=[];data.values.forEach(v=>{bars.push({start:running,end:running+v,val:v});running+=v;}); const allY=bars.flatMap(b=>[b.start,b.end]);const gMin=Math.min(0,...allY),gMax=Math.max(...allY),range=gMax-gMin||1; function yt(v){return pad+((gMax-v)/range)*(H-pad*2);}const bw=(W-pad*2)/n-8; for(let i=0;i<=4;i++){const y=pad+i*(H-pad*2)/4;cx2.strokeStyle=gridCol();cx2.lineWidth=.7;cx2.beginPath();cx2.moveTo(pad,y);cx2.lineTo(W-10,y);cx2.stroke();cx2.fillStyle=mc;cx2.font='11px DM Sans';cx2.textAlign='right';cx2.fillText((gMax-i*(gMax-gMin)/4).toFixed(0),pad-4,y+4);} bars.forEach((b,i)=>{const x=pad+i*(bw+8),y1=yt(b.end),y2=yt(b.start),h2=Math.abs(y2-y1)||1,col=b.val>=0?pal[0]:pal[5];cx2.fillStyle=col+'CC';cx2.strokeStyle=col;cx2.lineWidth=1.5;cx2.fillRect(x,Math.min(y1,y2),bw,h2);cx2.strokeRect(x,Math.min(y1,y2),bw,h2);if(i<n-1){cx2.strokeStyle=mc+'88';cx2.lineWidth=1;cx2.setLineDash([4,4]);cx2.beginPath();cx2.moveTo(x+bw,yt(b.end));cx2.lineTo(x+bw+8,yt(b.end));cx2.stroke();cx2.setLineDash([]);}cx2.fillStyle=mc;cx2.font='10px DM Sans';cx2.textAlign='center';cx2.fillText(data.labels[i].slice(0,8),x+bw/2,H-8);}); }
function _pctDetail(el,W,H){ el.width=W;el.height=H; const cx2=el.getContext('2d'),data=currentPct,pal=getPal(),mc=mutedCol(),ink=inkCol(); const n=data.labels.length,pad=50,bw=(W-pad*2)/n-12; const gMax=Math.max(...data.values)||1; function yt(v){return pad+(1-v/gMax)*(H-pad*2);} data.labels.forEach((lbl,i)=>{const x=pad+i*(bw+12),y=yt(data.values[i]),h2=H-pad-y,col=pal[Math.floor(i/n*10)%10]; const g=cx2.createLinearGradient(0,y,0,H-pad);g.addColorStop(0,col+'EE');g.addColorStop(1,col+'44');cx2.fillStyle=g;cx2.beginPath();cx2.roundRect(x,y,bw,h2,5);cx2.fill();cx2.fillStyle=mc;cx2.font='11px DM Sans';cx2.textAlign='center';cx2.fillText(lbl,x+bw/2,H-pad+14);cx2.fillStyle=ink;cx2.font='bold 11px DM Sans';cx2.fillText(fmtN(data.values[i]),x+bw/2,y-6);}); }

function buildDetailStats(reg){
  if(!reg||!reg.values||!reg.values.length) return '';
  const vals = reg.kind==='scatter'
    ? reg.values.map(p=>p.y).filter(v=>v!=null)
    : reg.values.filter(v=>v!=null);
  if(!vals.length) return '';
  const sum=vals.reduce((a,b)=>a+b,0), avg=sum/vals.length;
  const mn=Math.min(...vals), mx=Math.max(...vals);
  return `<span><strong>${vals.length.toLocaleString()}</strong> pts</span>
    <span>avg <strong>${fmtN(avg)}</strong></span>
    <span>min <strong>${fmtN(mn)}</strong></span>
    <span>max <strong>${fmtN(mx)}</strong></span>`;
}

function closeDetail(){
  const overlay=document.getElementById('detail-overlay');
  overlay.classList.remove('open');
  document.body.style.overflow='';
  if(_detailChart){try{_detailChart.destroy();}catch(e){} _detailChart=null;}
  if(document._detailEsc){document.removeEventListener('keydown',document._detailEsc);}
}

// theme switch also redraws detail if open
const _origThemeSwitcher = document.querySelectorAll.bind(document);
window.addEventListener('themeChanged',()=>{
  if(_detailCustom && document.getElementById('detail-overlay').classList.contains('open'))
    requestAnimationFrame(()=>redrawCustomDetail(_detailCustom));
});

// ── Main Render ───────────────────────────────────────────────
function renderDash(d, isFirstLoad=true){
  chartRegistry=[];Object.values(liveInstances).forEach(ch=>{try{ch.destroy();}catch(e){}});liveInstances={};
  _corrData=null;_boxData=null;currentFunnel=null;currentWfall=null;currentPct=null;currentKpis=d.kpis||[];
  if(isFirstLoad){
    _rawRecords=d.raw_sample||[]; _allCols=d.all_cols||[];
    if(d.filter_opts) buildFilterPanel(d.filter_opts, _allCols);
    document.getElementById('toolbar').style.display='flex';
  }

  // META BAR
  document.getElementById('meta-bar').innerHTML=
    `<div><strong>${d.meta.rows.toLocaleString()}</strong> rows</div>
     <div><strong>${d.meta.cols}</strong> columns</div>
     <div>Missing: <strong>${d.meta.missing_pct}%</strong></div>
     <div>Numeric cols: <strong>${d.col_types.numeric.length}</strong></div>
     <div>Categorical: <strong>${d.col_types.categorical.length}</strong></div>
     <div>DateTime: <strong>${d.col_types.datetime.length}</strong></div>`;

  // KPI CARDS + GAUGES
  const kr=document.getElementById('kpi-row');kr.innerHTML='';
  d.kpis.forEach((k,i)=>{
    const c=document.createElement('div');c.className='kpi-card';
    c.innerHTML=`<div class="kpi-label">${k.label}</div>
      <div class="kpi-value">${fmt(k.value)}</div>
      <div class="kpi-sub">avg ${fmt(k.avg)} &middot; max ${fmt(k.max)}</div>
      <canvas class="kpi-gauge" id="gauge-${i}" style="width:80px;height:52px;"></canvas>`;
    kr.appendChild(c);
  });
  requestAnimationFrame(()=>drawGauges(d.kpis));

  // ── DISTRIBUTIONS ──────────────────────────────────────────
  const ng=document.getElementById('num-grid');ng.innerHTML='';
  d.numeric_charts.forEach((c,i)=>{
    // histogram with normal curve
    addCard('num-grid',c.col+' — Distribution','hc'+i);
    regChart('hc'+i,'histCurve',c.labels,c.values,{label:c.col,curve:c.curve||[]});
  });

  // ── STATISTICAL SUMMARY ────────────────────────────────────
  const sg=document.getElementById('stats-grid');sg.innerHTML='';
  if(d.box_data && d.box_data.length){
    addCard('stats-grid','Box Plots — IQR & Outliers','box-cv',true,false,true);
    requestAnimationFrame(()=>drawBoxPlots(d.box_data));
  }
  if(d.percentiles){
    addCard('stats-grid','Percentile Distribution — '+d.percentiles.col,'pct-cv');
    currentPct=d.percentiles;
    requestAnimationFrame(()=>drawPercentiles(d.percentiles));
  }
  if(d.cumulative){
    addCard('stats-grid','Cumulative Distribution — '+d.cumulative.col,'cdf0');
    regChart('cdf0','stepLine',d.cumulative.labels,d.cumulative.values,{label:d.cumulative.col});
  }

  // ── CATEGORY BREAKDOWN ─────────────────────────────────────
  const cg=document.getElementById('cat-grid');cg.innerHTML='';
  d.cat_charts.slice(0,4).forEach((c,i)=>{
    addCard('cat-grid',c.col,'cat'+i);
    regChart('cat'+i,'barH',c.labels,c.values,{label:c.col});
  });
  if(d.pie){addCard('cat-grid',d.pie.col+' — Doughnut','pie0');regChart('pie0','doughnut',d.pie.labels,d.pie.values,{label:d.pie.col});}
  if(d.pie){addCard('cat-grid',d.pie.col+' — Pie','pie1');regChart('pie1','pie',d.pie.labels,d.pie.values,{label:d.pie.col});}
  if(d.polar){addCard('cat-grid',d.polar.col+' — Polar Area','pol0');regChart('pol0','polar',d.polar.labels,d.polar.values,{label:d.polar.col});}
  if(d.funnel){
    addCard('cat-grid',d.funnel.col+' — Funnel','funnel-cv',false,false,true);
    currentFunnel=d.funnel;
    requestAnimationFrame(()=>drawFunnel(d.funnel));
  }

  // ── COMPARISONS ────────────────────────────────────────────
  const cmg=document.getElementById('cmp-grid');cmg.innerHTML='';
  if(d.scatter){
    addCard('cmp-grid',`${d.scatter.x_label} vs ${d.scatter.y_label} — Scatter`,'sc0');
    regChart('sc0','scatter',[],d.scatter.points,{label:'',xl:d.scatter.x_label,yl:d.scatter.y_label});
  }
  if(d.bubble){
    addCard('cmp-grid',`${d.bubble.x_label} vs ${d.bubble.y_label} (size=${d.bubble.r_label}) — Bubble`,'bb0');
    regChart('bb0','bubble',[],d.bubble.points,{label:'',xl:d.bubble.x_label,yl:d.bubble.y_label});
  }
  if(d.grouped){
    addCard('cmp-grid',`${d.grouped.cat} — Grouped Bar`,'grp0',true);
    regChart('grp0','groupedBar',d.grouped.labels,[],{series:d.grouped.series});
  }
  if(d.stacked){
    addCard('cmp-grid',`${d.stacked.x_label} by ${d.stacked.stack_label} — Stacked Bar`,'stk0',true);
    regChart('stk0','stackedBar',d.stacked.labels,[],{series:d.stacked.series});
  }
  if(d.radar){
    addCard('cmp-grid',`${d.radar.axes.slice(0,3).join(', ')}… — Radar`,'rad0');
    regChart('rad0','radar',d.radar.axes,[],{series:d.radar.series});
  }

  // ── TRENDS ────────────────────────────────────────────────
  const tg=document.getElementById('trend-grid');tg.innerHTML='';
  if(d.timeseries){
    addCard('trend-grid',`${d.timeseries.y_label} over Time — Line`,'ts0',true,true);
    regChart('ts0','line',d.timeseries.labels,d.timeseries.values,{label:d.timeseries.y_label});
  }
  if(d.waterfall){
    addCard('trend-grid',`${d.waterfall.label} — Quarterly Waterfall`,'wfall-cv',false,false,true);
    currentWfall=d.waterfall;
    requestAnimationFrame(()=>drawWaterfall(d.waterfall));
  }

  // ── ADVANCED ──────────────────────────────────────────────
  const ag=document.getElementById('adv-grid');ag.innerHTML='';
  if(d.correlation){
    addCard('adv-grid','Correlation Heatmap','corr-cv',true,true);
    requestAnimationFrame(()=>drawCorr(d.correlation));
  }
}

// ══════════════════════════════════════════════════════════════
//  FEATURE 1: FILTER / SLICER PANEL
// ══════════════════════════════════════════════════════════════
let _rawRecords=[], _filterOpts={}, _allCols=[], _activeFilters={};

function buildFilterPanel(opts, cols){
  _filterOpts=opts; _allCols=cols;
  const fg=document.getElementById('filter-groups'); fg.innerHTML='';
  Object.entries(opts).forEach(([col, opt])=>{
    const g=document.createElement('div'); g.className='filter-group';
    if(opt.type==='categorical'){
      g.innerHTML=`<div class="filter-group-label">${col}</div>
        <input class="filter-search" placeholder="Search ${col}..." oninput="filterSearch(this,'fopt-${col}')"/>
        <div class="filter-options" id="fopt-${col}">
          ${opt.values.map(v=>`<div class="filter-option">
            <input type="checkbox" id="fc-${col}-${v}" data-col="${col}" data-val="${v}" onchange="updateFilterBadge()"/>
            <label for="fc-${col}-${v}">${v}</label>
          </div>`).join('')}
        </div>`;
    } else {
      g.innerHTML=`<div class="filter-group-label">${col}</div>
        <div class="range-inputs">
          <input type="number" id="fmin-${col}" value="${opt.min}" step="any" placeholder="Min"/>
          <input type="number" id="fmax-${col}" value="${opt.max}" step="any" placeholder="Max"/>
        </div>`;
    }
    fg.appendChild(g);
  });
}

function filterSearch(inp, containerId){
  const q=inp.value.toLowerCase();
  document.querySelectorAll(`#${containerId} .filter-option`).forEach(el=>{
    el.style.display=el.querySelector('label').textContent.toLowerCase().includes(q)?'':'none';
  });
}

function updateFilterBadge(){
  const checked=document.querySelectorAll('#filter-groups input[type=checkbox]:checked').length;
  const badge=document.getElementById('filter-badge');
  badge.textContent=checked; badge.style.display=checked?'inline':'none';
}

function toggleFilter(){
  const panel=document.getElementById('filter-panel');
  const btn=document.getElementById('btn-filter');
  panel.classList.toggle('open');
  btn.classList.toggle('active');
}

function clearAllFilters(){
  document.querySelectorAll('#filter-groups input[type=checkbox]').forEach(cb=>cb.checked=false);
  Object.entries(_filterOpts).forEach(([col,opt])=>{
    if(opt.type==='numeric'){
      const mi=document.getElementById(`fmin-${col}`), ma=document.getElementById(`fmax-${col}`);
      if(mi) mi.value=opt.min; if(ma) ma.value=opt.max;
    }
  });
  updateFilterBadge();
  applyFilters();
}

function getFilteredRecords(){
  if(!_rawRecords.length) return [];
  return _rawRecords.filter(row=>{
    for(const [col, opt] of Object.entries(_filterOpts)){
      if(opt.type==='categorical'){
        const checked=[...document.querySelectorAll(`#filter-groups input[data-col="${col}"]:checked`)].map(c=>c.dataset.val);
        if(checked.length && !checked.includes(String(row[col]))) return false;
      } else {
        const mi=parseFloat(document.getElementById(`fmin-${col}`)?.value);
        const ma=parseFloat(document.getElementById(`fmax-${col}`)?.value);
        const v=parseFloat(row[col]);
        if(!isNaN(mi) && v < mi) return false;
        if(!isNaN(ma) && v > ma) return false;
      }
    }
    return true;
  });
}

function applyFilters(){
  const filtered=getFilteredRecords();
  const total=_rawRecords.length;
  const status=document.getElementById('filter-status');
  if(filtered.length===total){ status.textContent=''; }
  else { status.textContent=`Showing ${filtered.length.toLocaleString()} of ${total.toLocaleString()} rows`; }
  if(!filtered.length){ toast('No rows match the current filters'); return; }
  toast('Applying filters...');
  fetch('/analyse',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({records:filtered})})
    .then(r=>r.json()).then(res=>{
      if(res.success){ renderDash(res.data,false); toast(`Filtered: ${filtered.length.toLocaleString()} rows`); }
      else toast('Filter error: '+res.error);
    }).catch(e=>toast('Error: '+e.message));
}

// ══════════════════════════════════════════════════════════════
//  FEATURE 2: DATA TABLE
// ══════════════════════════════════════════════════════════════
let _tableRows=[], _tableSorted=[], _tableQuery='', _tablePage=0, _tableSort={col:null,dir:1};
const PAGE_SIZE=50;

function openTable(){
  _tableSorted=[...getFilteredRecords()];
  _tableQuery=''; _tablePage=0; _tableSort={col:null,dir:1};
  document.getElementById('table-search').value='';
  renderTableHead(); renderTableBody(); renderTablePages();
  document.getElementById('table-overlay').classList.add('open');
  document.body.style.overflow='hidden';
}
function closeTable(){
  document.getElementById('table-overlay').classList.remove('open');
  document.body.style.overflow='';
}
function renderTableHead(){
  if(!_tableSorted.length) return;
  const cols=Object.keys(_tableSorted[0]);
  document.getElementById('tbl-head').innerHTML=`<tr>${cols.map(c=>`
    <th onclick="tableSort('${c}')" class="${_tableSort.col===c?(_tableSort.dir===1?'sort-asc':'sort-desc'):''}">
      ${c}<span class="sort-arrow"></span>
    </th>`).join('')}</tr>`;
}
function renderTableBody(){
  const start=_tablePage*PAGE_SIZE, rows=_tableSorted.slice(start,start+PAGE_SIZE);
  const cols=_tableSorted.length?Object.keys(_tableSorted[0]):[];
  document.getElementById('tbl-body').innerHTML=rows.map(r=>`<tr>${cols.map(c=>`<td title="${r[c]}">${r[c]}</td>`).join('')}</tr>`).join('');
  document.getElementById('table-info').textContent=`${_tableSorted.length.toLocaleString()} rows · ${cols.length} cols`;
}
function renderTablePages(){
  const total=Math.ceil(_tableSorted.length/PAGE_SIZE);
  const pg=document.getElementById('table-pagination'); pg.innerHTML='';
  const mkBtn=(lbl,pg2,disabled,active)=>{
    const b=document.createElement('button'); b.className='pg-btn'+(active?' active':'');
    b.textContent=lbl; b.disabled=disabled;
    b.onclick=()=>{_tablePage=pg2;renderTableBody();renderTablePages();};
    pg.appendChild(b);
  };
  mkBtn('«',0,_tablePage===0,false);
  mkBtn('‹',_tablePage-1,_tablePage===0,false);
  const lo=Math.max(0,_tablePage-2), hi=Math.min(total,lo+5);
  for(let i=lo;i<hi;i++) mkBtn(i+1,i,false,i===_tablePage);
  mkBtn('›',_tablePage+1,_tablePage>=total-1,false);
  mkBtn('»',total-1,_tablePage>=total-1,false);
}
function tableSearch(q){
  _tableQuery=q.toLowerCase(); _tablePage=0;
  const src=getFilteredRecords();
  _tableSorted=q?src.filter(r=>Object.values(r).some(v=>String(v).toLowerCase().includes(_tableQuery))):src;
  if(_tableSort.col) doSort();
  renderTableBody(); renderTablePages();
}
function tableSort(col){
  if(_tableSort.col===col) _tableSort.dir*=-1; else {_tableSort.col=col;_tableSort.dir=1;}
  _tablePage=0; doSort(); renderTableHead(); renderTableBody(); renderTablePages();
}
function doSort(){
  const {col,dir}=_tableSort;
  _tableSorted.sort((a,b)=>{
    const va=isNaN(a[col])?a[col]:parseFloat(a[col]);
    const vb=isNaN(b[col])?b[col]:parseFloat(b[col]);
    return va<vb?-dir:va>vb?dir:0;
  });
}

// ══════════════════════════════════════════════════════════════
//  FEATURE 3: EXPORT
// ══════════════════════════════════════════════════════════════
function exportCSV(){
  const rows=getFilteredRecords();
  if(!rows.length){toast('No data to export');return;}
  const cols=Object.keys(rows[0]);
  const csv=[cols.join(','),...rows.map(r=>cols.map(c=>`"${String(r[c]).replace(/"/g,'""')}"`).join(','))].join('\n');
  const a=document.createElement('a');
  a.href='data:text/csv;charset=utf-8,'+encodeURIComponent(csv);
  a.download='datalens_export.csv'; a.click();
  toast('CSV exported!');
}

function exportPDF(){
  window.print();
}

function downloadChart(id, title){
  // try Chart.js instance first
  const inst=liveInstances[id];
  if(inst){
    const url=inst.toBase64Image('image/png',1);
    const a=document.createElement('a'); a.href=url;
    a.download=(title||id).replace(/[^a-z0-9]/gi,'_')+'.png'; a.click();
    toast('Chart downloaded!'); return;
  }
  // custom canvas
  const el=document.getElementById(id);
  if(el && el.tagName==='CANVAS'){
    const a=document.createElement('a'); a.href=el.toDataURL('image/png');
    a.download=(title||id).replace(/[^a-z0-9]/gi,'_')+'.png'; a.click();
    toast('Chart downloaded!');
  }
}

// ══════════════════════════════════════════════════════════════
//  FEATURE 4: CHART TYPE SWITCHER
// ══════════════════════════════════════════════════════════════
const SWITCH_OPTS={
  bar:['bar','barH','line','histCurve'],
  barH:['barH','bar','doughnut','pie','polar'],
  line:['line','stepLine','bar'],
  histCurve:['histCurve','bar','line'],
  doughnut:['doughnut','pie','polar','barH'],
  pie:['pie','doughnut','polar','barH'],
  polar:['polar','pie','doughnut'],
  scatter:['scatter','bubble'],
  bubble:['bubble','scatter'],
  radar:['radar','groupedBar'],
  groupedBar:['groupedBar','stackedBar','radar'],
  stackedBar:['stackedBar','groupedBar'],
  stepLine:['stepLine','line','bar'],
};
const KIND_LABELS={bar:'Bar',barH:'Horiz Bar',line:'Line',stepLine:'Step Line',histCurve:'Histogram',
  doughnut:'Doughnut',pie:'Pie',polar:'Polar',scatter:'Scatter',bubble:'Bubble',
  radar:'Radar',groupedBar:'Grouped Bar',stackedBar:'Stacked Bar'};

function openSwitcher(evt, id){
  evt.stopPropagation();
  // close all others
  document.querySelectorAll('.switch-menu.open').forEach(m=>{if(m.id!=='sw-'+id)m.classList.remove('open');});
  const menu=document.getElementById('sw-'+id);
  if(!menu) return;
  const reg=chartRegistry.find(e=>e.id===id);
  if(!reg){menu.style.display='none';return;}
  const opts=SWITCH_OPTS[reg.kind]||[];
  menu.innerHTML=opts.map(k=>`<div class="switch-opt${k===reg.kind?' active':''}" onclick="switchChart('${id}','${k}')">${KIND_LABELS[k]||k}</div>`).join('');
  menu.classList.toggle('open');
}
function switchChart(id, newKind){
  const reg=chartRegistry.find(e=>e.id===id);
  if(!reg) return;
  reg.kind=newKind;
  if(liveInstances[id]){try{liveInstances[id].destroy();}catch(e){} delete liveInstances[id];}
  mkChart(id, buildCfg(reg));
  document.getElementById('sw-'+id)?.classList.remove('open');
  toast('Chart type changed to '+KIND_LABELS[newKind]);
}
// close switcher menus on outside click
document.addEventListener('click',()=>document.querySelectorAll('.switch-menu.open').forEach(m=>m.classList.remove('open')));

// ══════════════════════════════════════════════════════════════
//  FEATURE 5: CROSS-CHART CLICK FILTERING
// ══════════════════════════════════════════════════════════════
Chart.defaults.onClick = function(evt, elements, chart){
  if(!elements.length) return;
  const idx=elements[0].index;
  const label=chart.data.labels?.[idx];
  if(label==null) return;
  // find which column this chart represents
  const reg=chartRegistry.find(e=>liveInstances[e.id]===chart);
  if(!reg||!['bar','barH','doughnut','pie','polar'].includes(reg.kind)) return;
  const col=reg.extra?.label||reg.id;
  // check if this col is in filter opts
  const opt=_filterOpts[col];
  if(!opt||opt.type!=='categorical') return;
  // toggle the checkbox
  const cb=document.getElementById(`fc-${col}-${label}`);
  if(cb){ cb.checked=!cb.checked; updateFilterBadge(); applyFilters();
    toast(`Filter: ${col} = ${label}`); }
};
const zone=document.getElementById('upload-zone');
zone.addEventListener('dragover',e=>{e.preventDefault();zone.style.borderStyle='solid';});
zone.addEventListener('dragleave',()=>zone.style.borderStyle='dashed');
zone.addEventListener('drop',e=>{e.preventDefault();zone.style.borderStyle='dashed';const f=e.dataTransfer.files[0];if(f)go(f);});
document.getElementById('file-input').addEventListener('change',e=>{if(e.target.files[0])go(e.target.files[0]);});

function go(file){
  const ok=['.csv','.tsv','.txt','.xlsx','.xls','.xlsm','.json'];
  const ext=file.name.toLowerCase().slice(file.name.lastIndexOf('.'));
  if(!ok.includes(ext)){toast('Unsupported file. Use CSV, Excel, TSV or JSON.');return;}
  const pb=document.getElementById('prog'),bar=document.getElementById('prog-bar');
  pb.style.display='block';bar.style.width='0%';
  const fd=new FormData();fd.append('file',file);
  const xhr=new XMLHttpRequest();
  xhr.upload.onprogress=e=>{if(e.lengthComputable)bar.style.width=(e.loaded/e.total*100)+'%';};
  xhr.onload=()=>{
    bar.style.width='100%';setTimeout(()=>pb.style.display='none',400);
    try{
      const res=JSON.parse(xhr.responseText);
      if(res.success){
        document.getElementById('upload-zone').style.display='none';
        document.getElementById('ghost').style.display='none';
        document.getElementById('dashboard').style.display='block';
        document.getElementById('home-btn').style.display='flex';
        renderDash(res.data, true);
        toast('Loaded '+res.data.meta.rows.toLocaleString()+' rows, '+res.data.meta.cols+' columns');
      }else{toast('Error: '+res.error);}
    }catch(ex){toast('Parse error: '+ex.message);}
  };
  xhr.onerror=()=>toast('Upload failed');
  xhr.open('POST','/upload');xhr.send(fd);
}

function goHome(){
  document.getElementById('dashboard').style.display='none';
  document.getElementById('toolbar').style.display='none';
  document.getElementById('home-btn').style.display='none';
  document.getElementById('filter-panel').classList.remove('open');
  document.getElementById('btn-filter')?.classList.remove('active');
  const badge=document.getElementById('filter-badge');
  if(badge){badge.textContent='0';badge.style.display='none';}
  document.getElementById('filter-status').textContent='';
  closeTable();
  if(typeof closeDetail==='function') closeDetail();
  document.getElementById('ghost').style.display='grid';
  const uz=document.getElementById('upload-zone');
  uz.style.display='block';uz.style.borderStyle='dashed';
  document.getElementById('file-input').value='';
  chartRegistry=[];
  Object.values(liveInstances).forEach(ch=>{try{ch.destroy();}catch(e){}});
  liveInstances={};
  _rawRecords=[];_filterOpts={};_allCols=[];
  _corrData=null;_boxData=null;currentFunnel=null;currentWfall=null;currentPct=null;currentKpis=[];
  window.scrollTo({top:0,behavior:'smooth'});
}
</script>
<script src="/features.js"></script>
</body></html>
"""

# ---------------------------------------------------------------------------
# ASSEMBLE
# ---------------------------------------------------------------------------
HTML = _HEAD + _BODY + _SCRIPT_ANIM + _SCRIPT_CHARTS + _SCRIPT_CUSTOM + _SCRIPT_THEME + _SCRIPT_DASH

# ---------------------------------------------------------------------------
# ENTRY POINT
# ---------------------------------------------------------------------------
if __name__ == '__main__':
    host = os.getenv('HOST', '127.0.0.1')
    port = int(os.getenv('PORT', '5050'))
    debug = os.getenv('FLASK_DEBUG', '0').strip().lower() in {'1', 'true', 'yes', 'on'}
    print("=" * 46)
    print("  DataLens Web Dashboard")
    print(f"  Open: http://{host}:{port}")
    print(f"  Debug: {'ON' if debug else 'OFF'}")
    print("=" * 46)
    app.run(debug=debug, port=port, host=host)
