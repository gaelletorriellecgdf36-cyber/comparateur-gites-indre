
import streamlit as st
import pandas as pd
import numpy as np
from math import radians, sin, cos, asin, sqrt

st.set_page_config(page_title="Comparateur tarifaire Gîtes", layout="wide")

st.title("🔍 Comparateur tarifaire — Gîtes (MVP)")

st.markdown("""
Cette application vous permet de **sélectionner un département**, choisir un **hébergement sujet**,
définir un **rayon (km)** et des **filtres** (type, capacité, épis), puis d'obtenir un **comp-set** et une
**recommandation de prix** (prix cible à la nuit).  
**NOTE** : Ce MVP utilise vos données locales (Excel/CSV) et n'appelle pas de services externes.
""")

# ---- Helpers ----
def haversine(lat1, lon1, lat2, lon2):
    # Distance en km
    if pd.isna(lat1) or pd.isna(lon1) or pd.isna(lat2) or pd.isna(lon2):
        return np.nan
    R = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a))
    return R * c

@st.cache_data
def load_data(file):
    file_name = file.name if hasattr(file, "name") else str(file)
    if file_name.lower().endswith(".xlsx"):
        try:
            df = pd.read_excel(file, sheet_name="Base hébergements")
        except Exception:
            df = pd.read_excel(file)
    elif file_name.lower().endswith(".csv"):
        df = pd.read_csv(file)
    else:
        st.error("Format non supporté. Utilisez .xlsx ou .csv")
        return pd.DataFrame()
    # normalise colonnes attendues
    expected = ["listing_id","listing_name","department","latitude","longitude","type","max_guests","epis_or_stars","base_rate","cleaning_fee","city","postcode"]
    for col in expected:
        if col not in df.columns:
            df[col] = np.nan
    # try convert
    for col in ["latitude","longitude","max_guests","base_rate","cleaning_fee"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df

# ---- Sidebar: data loading ----
st.sidebar.header("Données")
uploaded = st.sidebar.file_uploader("Chargez votre base (.xlsx ou .csv)", type=["xlsx","csv"])
default_path = "Modele_Pricing_Gites_Phase1_AVEC_PRIX.xlsx"
use_default = False
if uploaded is not None:
    data = load_data(uploaded)
else:
    # fallback to local sample path if present
    try:
        data = load_data(default_path)
        use_default = True
    except Exception:
        data = pd.DataFrame()

if data.empty:
    st.warning("Aucune donnée chargée pour l'instant.")
    st.stop()

st.sidebar.caption("✅ Données chargées" + (" (exemple local)" if use_default else ""))

# ---- Sidebar: config ----
st.sidebar.header("Paramètres de comparaison")
departments = sorted([str(x) for x in data["department"].dropna().unique()])
dep = st.sidebar.selectbox("Département", options=departments, index=0 if departments else None)
subset = data[data["department"] == dep].copy() if dep else data.copy()

# Subject selection
subject_id = st.sidebar.selectbox("Hébergement sujet (listing_id)", options=list(subset["listing_id"].astype(str).fillna("NA").unique()))
subject_row = subset[subset["listing_id"].astype(str) == str(subject_id)].head(1)

if subject_row.empty:
    st.warning("Sélectionnez un hébergement sujet valide.")
    st.stop()

lat0 = float(subject_row["latitude"].iloc[0]) if not pd.isna(subject_row["latitude"].iloc[0]) else None
lon0 = float(subject_row["longitude"].iloc[0]) if not pd.isna(subject_row["longitude"].iloc[0]) else None

if lat0 is None or lon0 is None:
    st.error("L'hébergement sujet n'a pas de coordonnées (latitude/longitude). Veuillez compléter vos données.")
    st.stop()

radius_km = st.sidebar.slider("Rayon de comparaison (km)", min_value=1, max_value=100, value=20, step=1)

# Filters
types = ["(Tous)"] + sorted([str(x) for x in subset["type"].dropna().unique()])
type_sel = st.sidebar.selectbox("Type", options=types, index=0)
epis_vals = ["(Tous)"] + sorted([str(x) for x in subset["epis_or_stars"].dropna().unique()])
epis_sel = st.sidebar.selectbox("Épis/étoiles", options=epis_vals, index=0)
cap_min, cap_max = st.sidebar.slider("Capacité (nb invités)", min_value=0, max_value=int(subset["max_guests"].fillna(0).max() or 20), value=(0, int(subset["max_guests"].fillna(0).max() or 20)))

markup_pct = st.sidebar.number_input("Markup (%) — part prise sur la réservation", min_value=0.0, max_value=50.0, value=0.0, step=0.5)

# ---- Build comparable set ----
cands = subset.copy()
cands["distance_km"] = cands.apply(lambda r: haversine(lat0, lon0, r.get("latitude"), r.get("longitude")), axis=1)
cands = cands[(cands["distance_km"] >= 0) & (cands["distance_km"] <= radius_km)]

if type_sel != "(Tous)":
    cands = cands[cands["type"].astype(str) == type_sel]
if epis_sel != "(Tous)":
    cands = cands[cands["epis_or_stars"].astype(str) == epis_sel]
cands = cands[(cands["max_guests"].fillna(0) >= cap_min) & (cands["max_guests"].fillna(0) <= cap_max)]

# Exclude the subject itself from comps when computing stats
cands_for_stats = cands[cands["listing_id"].astype(str) != str(subject_id)].copy()

# Pricing stats
def safemed(series):
    s = pd.to_numeric(series, errors="coerce").dropna()
    return float(s.median()) if len(s) else np.nan

p25 = safemed(cands_for_stats["base_rate"].quantile(0.25)) if not cands_for_stats.empty else np.nan
p50 = safemed(cands_for_stats["base_rate"].median()) if not cands_for_stats.empty else np.nan
p75 = safemed(cands_for_stats["base_rate"].quantile(0.75)) if not cands_for_stats.empty else np.nan

subject_price = float(subject_row["base_rate"].iloc[0]) if not pd.isna(subject_row["base_rate"].iloc[0]) else np.nan

# Suggested target: start at P50 comps; allow simple quality push/pull with epis difference
def parse_epis(x):
    try:
        return float(str(x).replace(",", ".").strip())
    except:
        return np.nan

subject_epis = parse_epis(subject_row["epis_or_stars"].iloc[0]) if not subject_row.empty else np.nan
avg_epis = parse_epis(cands_for_stats["epis_or_stars"].mode().iloc[0]) if not cands_for_stats["epis_or_stars"].dropna().empty else np.nan
epis_adj = 0.0
if not np.isnan(subject_epis) and not np.isnan(avg_epis):
    # +/- 3% per epis difference
    epis_adj = 0.03 * (subject_epis - avg_epis)

target_price = p50 * (1 + epis_adj) if not np.isnan(p50) else np.nan

# Apply markup (% retained): if markup is taken from customer gross, owner's net is target*(1 - markup)
gross_price = target_price if not np.isnan(target_price) else np.nan
owner_net = gross_price * (1 - markup_pct/100.0) if not np.isnan(gross_price) else np.nan

# Flag above/below market
flag = None
if not np.isnan(subject_price) and not np.isnan(p75) and not np.isnan(p50):
    if subject_price > p75:
        flag = "🔴 Au-dessus du marché (>{:.0f} €)".format(p75)
    elif subject_price < p25:
        flag = "🟡 En dessous du marché (<{:.0f} €)".format(p25)
    else:
        flag = "🟢 Dans le marché"

col1, col2, col3, col4 = st.columns(4)
col1.metric("Comps dans le rayon", len(cands_for_stats))
col2.metric("P25 (€/nuit)", f"{p25:.0f}" if not np.isnan(p25) else "—")
col3.metric("P50 (€/nuit)", f"{p50:.0f}" if not np.isnan(p50) else "—")
col4.metric("P75 (€/nuit)", f"{p75:.0f}" if not np.isnan(p75) else "—")

st.subheader("🎯 Recommandation")
st.write(f"**Prix cible (brut)** ≈ {gross_price:.0f} € / nuit" if not np.isnan(gross_price) else "—")
st.write(f"→ **Net propriétaire** (après markup {markup_pct:.1f} %) ≈ {owner_net:.0f} € / nuit" if not np.isnan(owner_net) else "—")
if flag:
    st.write(f"**Position actuelle** : {flag}")
if not np.isnan(subject_price):
    st.write(f"**Prix sujet actuel** : {subject_price:.0f} € / nuit")

st.divider()

st.subheader("📍 Comparables")
show_cols = ["listing_id","listing_name","city","department","type","max_guests","epis_or_stars","base_rate","distance_km"]
cands_display = cands[show_cols].sort_values("distance_km").reset_index(drop=True)
st.dataframe(cands_display, use_container_width=True)
