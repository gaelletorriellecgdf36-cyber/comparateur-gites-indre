
import streamlit as st
import pandas as pd
import numpy as np
from math import radians, sin, cos, asin, sqrt

st.set_page_config(page_title="Comparateur tarifaire — Indre (36)", layout="wide")
st.title("🔍 Comparateur tarifaire — Indre (36)")

st.markdown("""
Chargez votre base (.xlsx ou .csv). Si la colonne **department** est absente, l'app la déduit du **code postal** (les 2 premiers chiffres).
La sélection du **36 - Indre** est proposée par défaut.
""")

def haversine(lat1, lon1, lat2, lon2):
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

    # Normaliser les colonnes minimales
    for col in ["listing_id","listing_name","latitude","longitude","type","max_guests","epis_or_stars","base_rate","cleaning_fee","city","postcode"]:
        if col not in df.columns:
            df[col] = np.nan

    # Déduire 'department' si manquant à partir du code postal
    if "department" not in df.columns:
        def cp_to_dep(cp):
            try:
                s = str(cp).strip()
                code = "".join(ch for ch in s if ch.isdigit())[:2]
                mapping = {
                    "36": "36 - Indre","88":"88 - Vosges","43":"43 - Haute-Loire","55":"55 - Meuse",
                    "54":"54 - Meurthe-et-Moselle","70":"70 - Haute-Saône","45":"45 - Loiret"
                }
                return mapping.get(code, code)
            except:
                return np.nan
        df["department"] = df["postcode"].apply(cp_to_dep)

    # Coercition numérique
    for col in ["latitude","longitude","max_guests","base_rate","cleaning_fee"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df

st.sidebar.header("Données")
uploaded = st.sidebar.file_uploader("Chargez votre base (.xlsx ou .csv)", type=["xlsx","csv"])
if not uploaded:
    st.info("Chargez un fichier pour commencer.")
    st.stop()

data = load_data(uploaded)
if data.empty:
    st.warning("Fichier vide ou non reconnu.")
    st.stop()

st.sidebar.header("Paramètres de comparaison")
departments = sorted([str(x) for x in data["department"].dropna().unique()])
# Index par défaut : 36 - Indre si présent
default_idx = departments.index("36 - Indre") if "36 - Indre" in departments else 0
dep = st.sidebar.selectbox("Département", options=departments, index=default_idx if departments else 0)
subset = data[data["department"] == dep].copy() if dep else data.copy()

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

types = ["(Tous)"] + sorted([str(x) for x in subset["type"].dropna().unique()])
type_sel = st.sidebar.selectbox("Type", options=types, index=0)
epis_vals = ["(Tous)"] + sorted([str(x) for x in subset["epis_or_stars"].dropna().unique()])
epis_sel = st.sidebar.selectbox("Épis/étoiles", options=epis_vals, index=0)
cap_min, cap_max = st.sidebar.slider("Capacité (nb invités)", min_value=0, max_value=int(subset["max_guests"].fillna(0).max() or 20), value=(0, int(subset["max_guests"].fillna(0).max() or 20)))

markup_pct = st.sidebar.number_input("Markup (%) — part prise sur la réservation", min_value=0.0, max_value=50.0, value=0.0, step=0.5)

# Construire comp-set
def safemed(series):
    s = pd.to_numeric(series, errors="coerce").dropna()
    return float(s.median()) if len(s) else np.nan

def parse_epis(x):
    try:
        return float(str(x).replace(",", ".").strip())
    except:
        return np.nan

cands = subset.copy()
cands["distance_km"] = cands.apply(lambda r: haversine(lat0, lon0, r.get("latitude"), r.get("longitude")), axis=1)
cands = cands[(cands["distance_km"] >= 0) & (cands["distance_km"] <= radius_km)]

if type_sel != "(Tous)":
    cands = cands[cands["type"].astype(str) == type_sel]
if epis_sel != "(Tous)":
    cands = cands[cands["epis_or_stars"].astype(str) == epis_sel]
cands = cands[(cands["max_guests"].fillna(0) >= cap_min) & (cands["max_guests"].fillna(0) <= cap_max)]

cands_for_stats = cands[cands["listing_id"].astype(str) != str(subject_id)].copy()
p25 = safemed(cands_for_stats["base_rate"].quantile(0.25)) if not cands_for_stats.empty else np.nan
p50 = safemed(cands_for_stats["base_rate"].median()) if not cands_for_stats.empty else np.nan
p75 = safemed(cands_for_stats["base_rate"].quantile(0.75)) if not cands_for_stats.empty else np.nan

subject_price = float(subject_row["base_rate"].iloc[0]) if not pd.isna(subject_row["base_rate"].iloc[0]) else np.nan
subject_epis = parse_epis(subject_row["epis_or_stars"].iloc[0]) if not subject_row.empty else np.nan
avg_epis = parse_epis(cands_for_stats["epis_or_stars"].mode().iloc[0]) if not cands_for_stats["epis_or_stars"].dropna().empty else np.nan
epis_adj = 0.0
if not np.isnan(subject_epis) and not np.isnan(avg_epis):
    epis_adj = 0.03 * (subject_epis - avg_epis)

target_price = p50 * (1 + epis_adj) if not np.isnan(p50) else np.nan
gross_price = target_price if not np.isnan(target_price) else np.nan
owner_net = gross_price * (1 - markup_pct/100.0) if not np.isnan(gross_price) else np.nan

flag = None
if not np.isnan(subject_price) and not np.isnan(p75) and not np.isnan(p50):
    if subject_price > p75:
        flag = "🔴 Au-dessus du marché"
    elif subject_price < p25:
        flag = "🟡 En dessous du marché"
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
for col in show_cols:
    if col not in cands.columns:
        cands[col] = np.nan
cands_display = cands[show_cols].sort_values("distance_km").reset_index(drop=True)
st.dataframe(cands_display, use_container_width=True)
