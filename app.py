import os
import sqlite3
import pandas as pd
import plotly.express as px
import streamlit as st

# ------------------------------------------------------------
# Configuration
# ------------------------------------------------------------
st.set_page_config(page_title="My Best Data App", page_icon="🚗", layout="wide")

# ------------------------------------------------------------
# Style identique a la demo du cours (fond turquoise, barre laterale bleue)
# ------------------------------------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:wght@400;600;800&display=swap');
.stApp, .stApp p, .stApp li, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp button, .stApp input, .stApp textarea, .stApp [data-baseweb="select"] div,
[data-testid="stSidebar"] * :not([data-testid="stIconMaterial"]) {
    font-family: 'Source Serif 4', Georgia, 'Times New Roman', serif;
}
/* Fond turquoise avec texture */
.stApp, [data-testid="stAppViewContainer"] {
    background-color: #007a85 !important;
    background-image:
        url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='220' height='220'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 0.14 0'/></filter><rect width='100%' height='100%' filter='url(%23n)'/></svg>"),
        radial-gradient(circle at 50% 55%, #00a8b0 0%, #00858f 45%, #00616a 100%) !important;
}
/* Barre du haut grise */
[data-testid="stHeader"] { background-color: #92979f !important; }
/* Barre laterale bleue */
[data-testid="stSidebar"] { background-color: #7ab5e8 !important; }
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3,
[data-testid="stSidebar"] label, [data-testid="stSidebar"] p { color: #ffffff !important; }
/* Listes deroulantes grises */
[data-testid="stSelectbox"] [data-baseweb="select"] div,
[data-baseweb="select"] > div { background-color: #9a9ca5 !important; border: none !important; }
[data-baseweb="select"] *, [data-baseweb="select"] svg { color: #ffffff !important; fill: #ffffff !important; }
[data-baseweb="popover"] ul, [data-baseweb="popover"] li, [data-baseweb="menu"] {
    background-color: #9a9ca5 !important; color: #ffffff !important; }
[data-baseweb="popover"] li:hover { background-color: #7f8189 !important; }
/* Boutons gris centres */
.stButton, .stDownloadButton { display: flex; justify-content: center; }
div[data-testid="stElementContainer"]:has(> div[data-testid="stButton"]),
div[data-testid="stElementContainer"]:has(> div[data-testid="stDownloadButton"]),
div[data-testid="stElementContainer"]:has(> div[data-testid="stLinkButton"]) {
    display: flex; justify-content: center; }
.stButton > button, .stDownloadButton > button, .stLinkButton a {
    background-color: #9a9ca5 !important; color: #ffffff !important;
    border: none !important; width: 100%;
}
.stButton > button:hover, .stDownloadButton > button:hover, .stLinkButton a:hover {
    background-color: #868891 !important;
}
.stLinkButton { display: flex; justify-content: center; }
/* Titre noir, gras, centre */
.stApp h1 { text-align: center; color: #000000 !important; font-weight: 800; }
.stApp h2, .stApp h3, .stApp p, .stApp li, .stApp label { color: #ffffff; }
.block-container { max-width: 1100px; }
</style>
""", unsafe_allow_html=True)

DB = "data/scraping.db"
FICHIERS_BRUTS = {
    "Dakar-Auto": "data/dakar_auto_webscraper.csv",
    "Gaaraas": "data/gaaraas_webscraper.csv",
}
TABLES = {"Dakar-Auto": "dakar_auto", "Gaaraas": "gaaraas"}

LIEN_KOBO = "https://ee.kobotoolbox.org/x/bqwNz9wo"
LIEN_GOOGLE = ("https://docs.google.com/forms/d/e/"
               "1FAIpQLSepQupEYiUeZ8M_3CqTolGE8CYFaLr9-vano49B-ZLT4-hyBg/viewform")


# ------------------------------------------------------------
# Base de donnees SQL
# ------------------------------------------------------------
def _version_base():
    """Date de modification de la base : si le fichier change, le cache est invalide."""
    return os.path.getmtime(DB) if os.path.exists(DB) else 0


@st.cache_data(show_spinner=False)
def _lire_table(table, version):
    if not os.path.exists(DB):
        return pd.DataFrame()
    conn = sqlite3.connect(DB)
    try:
        return pd.read_sql(f"SELECT * FROM {table}", conn)
    except Exception:
        return pd.DataFrame()
    finally:
        conn.close()


def charger_table(table):
    return _lire_table(table, _version_base())


@st.cache_data(show_spinner=False)
def _dump_sql(table, version):
    """Script SQL (CREATE TABLE + INSERT) d'une table de la base."""
    df = _lire_table(table, version)
    if df.empty:
        return b"-- no data"
    mem = sqlite3.connect(":memory:")
    df.to_sql(table, mem, index=False)
    script = "\n".join(mem.iterdump())
    mem.close()
    return script.encode("utf-8")


def boutons_sql(source, cle):
    """Deux boutons : script .sql de la table + fichier SQLite complet (.db)."""
    table = TABLES[source]
    st.download_button(f"Download {source} table as SQL script (.sql)",
                       _dump_sql(table, _version_base()),
                       file_name=f"{table}.sql", mime="text/plain", key=cle + "_sql")
    if os.path.exists(DB):
        with open(DB, "rb") as f:
            st.download_button("Download full SQLite database (.db)", f.read(),
                               file_name="scraping.db", mime="application/octet-stream",
                               key=cle + "_db")


def diagnostic_base():
    """Explique pourquoi la base est vide (fichier absent ou table absente)."""
    if not os.path.exists(DB):
        return f"File '{DB}' not found in the repository (check the data/ folder on GitHub)."
    try:
        conn = sqlite3.connect(DB)
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        conn.close()
        return f"File found. Tables inside: {tables if tables else 'none'}."
    except Exception as e:
        return f"File found but unreadable: {e}"


def ajouter_sql(df, table):
    """Ajoute les nouvelles annonces a la table (sans doublons sur l'URL)."""
    os.makedirs("data", exist_ok=True)
    conn = sqlite3.connect(DB)
    try:
        try:
            ancien = pd.read_sql(f"SELECT * FROM {table}", conn)
            df = pd.concat([ancien, df]).drop_duplicates("url", keep="last")
        except Exception:
            pass
        df.to_sql(table, conn, if_exists="replace", index=False)
    finally:
        conn.close()
    _lire_table.clear()
    return len(df)


# ------------------------------------------------------------
# Petites fonctions d'affichage
# ------------------------------------------------------------
def afficher_dimension(df):
    st.subheader("Display data dimension")
    st.write(f"Data dimension: {df.shape[0]} rows and {df.shape[1]} columns.")


def montrer(conteneur, fig):
    """Graphique sur fond blanc (lisible sur le fond turquoise)."""
    fig.update_layout(paper_bgcolor="white", plot_bgcolor="white", font_color="black")
    conteneur.plotly_chart(fig, theme=None)


def choix_source(cle, defaut=None):
    """Deux boutons empiles (Dakar-Auto / Gaaraas) ; le choix est memorise."""
    _, milieu, _ = st.columns([3, 2, 3])
    with milieu:
        if st.button("Dakar-Auto data", key=cle + "_d"):
            st.session_state[cle] = "Dakar-Auto"
        if st.button("Gaaraas data", key=cle + "_g"):
            st.session_state[cle] = "Gaaraas"
    return st.session_state.get(cle, defaut)


# ------------------------------------------------------------
# Barre laterale : "User Input Features"
# ------------------------------------------------------------
st.sidebar.header("User Input Features")
pages = st.sidebar.selectbox("Pages indexes", list(range(1, 11)))
option = st.sidebar.selectbox(
    "Options",
    ["Scrape data using Selenium", "Download scraped data",
     "Dashboard of the data", "Evaluate the App"],
)

# ------------------------------------------------------------
# En-tete
# ------------------------------------------------------------
st.title("MY BEST DATA APP")
st.markdown(
    "This app performs webscraping of data from Dakar-Auto and Gaaraas over multiple pages. "
    "And we can also download scraped data from the app directly without scraping them."
)
st.markdown(
    "* **Python libraries:** pandas, streamlit, selenium, plotly, sqlite3\n"
    "* **Data source:** [Dakar-Auto](https://dakar-auto.com/senegal/voitures-4?&page=1)"
    " – [Gaaraas](https://www.gaaraas.com/fr/users/dakar-auto?page=1)"
)

# ============================================================
# OPTION 1 : SCRAPING EN DIRECT (Selenium)
# ============================================================
if option == "Scrape data using Selenium":
    st.info(f"Pages to scrape: {pages}. Live scraping is limited to a few pages to stay fast.")
    lancer = None
    _, milieu, _ = st.columns([3, 2, 3])
    with milieu:
        if st.button("Dakar-Auto data", key="scrape_d"):
            lancer = "Dakar-Auto"
        if st.button("Gaaraas data", key="scrape_g"):
            lancer = "Gaaraas"

    if lancer:
        try:
            with st.spinner(f"Scraping {lancer} ({pages} page(s))..."):
                if lancer == "Dakar-Auto":
                    from scraping_dakar_auto import scrape_dakar_auto, nettoyer_dakar_auto
                    brut = scrape_dakar_auto(max_pages=int(pages))
                    propre = nettoyer_dakar_auto(brut) if not brut.empty else brut
                else:
                    from scraping_gaaraas import scrape_gaaraas, nettoyer_gaaraas
                    brut = scrape_gaaraas(max_pages=int(pages))
                    propre = nettoyer_gaaraas(brut)
            st.session_state["resultat"] = (lancer, brut, propre)
        except Exception as e:
            st.error(f"Error during scraping: {e}")

    if "resultat" in st.session_state:
        src, brut, propre = st.session_state["resultat"]
        st.success(f"{src}: {len(brut)} raw ads, {len(propre)} after cleaning.")
        afficher_dimension(propre)
        onglet1, onglet2 = st.tabs(["Cleaned data", "Raw Selenium data"])
        with onglet1:
            st.dataframe(propre)
            st.download_button("Download cleaned CSV",
                               propre.to_csv(index=False).encode("utf-8"),
                               file_name=f"{TABLES[src]}_scrape.csv", mime="text/csv")
        with onglet2:
            st.dataframe(brut)
        if not propre.empty and st.button("Save to SQL database"):
            total = ajouter_sql(propre, TABLES[src])
            st.success(f"Database updated: {total} ads in table '{TABLES[src]}'.")

# ============================================================
# OPTION 2 : TELECHARGER LES DONNEES BRUTES (Web Scraper)
# ============================================================
elif option == "Download scraped data":
    st.write("Raw data scraped with the **Web Scraper** Chrome extension (not cleaned).")
    source = choix_source("src_dl")
    if source:
        chemin = FICHIERS_BRUTS[source]
        if not os.path.exists(chemin):
            st.warning(f"File not found: {chemin}")
        else:
            brut = pd.read_csv(chemin)
            afficher_dimension(brut)
            st.dataframe(brut.head(100))
            with open(chemin, "rb") as f:
                st.download_button(f"Download raw CSV ({source})", f.read(),
                                   file_name=os.path.basename(chemin), mime="text/csv")
        st.subheader("Cleaned data as SQL database")
        boutons_sql(source, "dl")

# ============================================================
# OPTION 3 : DASHBOARD (donnees nettoyees Selenium, lues en SQL)
# ============================================================
elif option == "Dashboard of the data":
    source = choix_source("src_dash", defaut="Dakar-Auto")
    st.subheader(f"Dashboard: {source}")
    df = charger_table(TABLES[source])

    if df.empty:
        st.warning("No data in the database for this source.")
        st.caption(diagnostic_base())
        st.stop()

    with st.expander("Filters", expanded=False):
        f1, f2 = st.columns(2)
        marques = f1.multiselect("Brand", sorted(df["marque"].dropna().unique()))
        a_min, a_max = int(df["annee"].min()), int(df["annee"].max())
        annees = f2.slider("Year", a_min, a_max, (a_min, a_max)) if a_min < a_max else (a_min, a_max)
        p_min, p_max = int(df["prix"].min()), int(df["prix"].max())
        prix = st.slider("Price (FCFA)", p_min, p_max, (p_min, p_max), step=100_000) \
            if p_min < p_max else (p_min, p_max)

    d = df[df["annee"].between(*annees) & df["prix"].between(*prix)]
    if marques:
        d = d[d["marque"].isin(marques)]
    if d.empty:
        st.warning("No ads match these filters.")
        st.stop()

    afficher_dimension(d)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Ads", f"{len(d):,}".replace(",", " "))
    k2.metric("Average price", f"{d['prix'].mean():,.0f} FCFA".replace(",", " "))
    k3.metric("Median price", f"{d['prix'].median():,.0f} FCFA".replace(",", " "))
    k4.metric("Average year", f"{d['annee'].mean():.0f}")

    g1, g2 = st.columns(2)
    top = d["marque"].value_counts().head(5).reset_index()
    top.columns = ["marque", "annonces"]
    montrer(g1, px.bar(top, x="marque", y="annonces", title="Top 5 brands"))

    seuil = d["prix"].quantile(0.99)
    montrer(g2, px.histogram(d[d["prix"] <= seuil], x="prix", nbins=40,
                                 title="Price distribution (99 % of ads)"))

    g3, g4 = st.columns(2)
    par_annee = d.groupby("annee", as_index=False)["prix"].mean()
    montrer(g3, px.line(par_annee, x="annee", y="prix", markers=True,
                            title="Average price by year"))

    if source == "Dakar-Auto":
        montrer(g4, px.pie(d, names="carburant", title="Fuel type"))
        g5, g6 = st.columns(2)
        montrer(g5, px.pie(d, names="transmission", title="Transmission"))
        cat = d["categorie"].value_counts().reset_index()
        cat.columns = ["categorie", "annonces"]
        montrer(g6, px.bar(cat, x="categorie", y="annonces", title="Vehicle categories"))
        cols_tableau = [c for c in d.columns if c != "image_url"]
    else:
        montrer(g4, px.pie(d, names="boite_vitesse", title="Gearbox"))
        reg = d["region"].value_counts().reset_index()
        reg.columns = ["region", "annonces"]
        montrer(st, px.bar(reg, x="region", y="annonces", title="Ads by region"))
        cols_tableau = list(d.columns)

    st.caption(f"Preview of the first 1 000 rows out of {len(d):,}".replace(",", " "))
    st.dataframe(d[cols_tableau].head(1000))
    st.download_button("Download filtered data (CSV)",
                       d.to_csv(index=False).encode("utf-8"),
                       file_name=f"{TABLES[source]}_filtered.csv", mime="text/csv")
    boutons_sql(source, "dash")

# ============================================================
# OPTION 4 : FORMULAIRES D'EVALUATION
# ============================================================
elif option == "Evaluate the App":
    st.subheader("Evaluate the App")
    st.write("Please give your feedback (5 to 10 minutes) with one of the two forms:")
    _, milieu, _ = st.columns([3, 2, 3])
    with milieu:
        st.link_button("📋 Kobo form", LIEN_KOBO)
        st.link_button("📝 Google Forms", LIEN_GOOGLE)
