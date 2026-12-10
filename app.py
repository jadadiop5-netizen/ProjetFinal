import os
import sqlite3
import pandas as pd
import plotly.express as px
import streamlit as st

# ------------------------------------------------------------
# Configuration
# ------------------------------------------------------------
st.set_page_config(page_title="My Best Data App", page_icon="🚗", layout="wide")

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
@st.cache_data(show_spinner=False)
def charger_table(table):
    if not os.path.exists(DB):
        return pd.DataFrame()
    conn = sqlite3.connect(DB)
    try:
        return pd.read_sql(f"SELECT * FROM {table}", conn)
    except Exception:
        return pd.DataFrame()
    finally:
        conn.close()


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
    charger_table.clear()
    return len(df)


# ------------------------------------------------------------
# Petites fonctions d'affichage
# ------------------------------------------------------------
def afficher_dimension(df):
    st.subheader("Display data dimension")
    st.write(f"Data dimension: {df.shape[0]} rows and {df.shape[1]} columns.")


def choix_source(cle, defaut=None):
    """Deux boutons (Dakar-Auto / Gaaraas) ; le choix est memorise."""
    c1, c2 = st.columns(2)
    if c1.button("Dakar-Auto data", key=cle + "_d"):
        st.session_state[cle] = "Dakar-Auto"
    if c2.button("Gaaraas data", key=cle + "_g"):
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
    c1, c2 = st.columns(2)
    lancer = None
    if c1.button("Dakar-Auto data", key="scrape_d"):
        lancer = "Dakar-Auto"
    if c2.button("Gaaraas data", key="scrape_g"):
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

# ============================================================
# OPTION 3 : DASHBOARD (donnees nettoyees Selenium, lues en SQL)
# ============================================================
elif option == "Dashboard of the data":
    source = choix_source("src_dash", defaut="Dakar-Auto")
    st.subheader(f"Dashboard: {source}")
    df = charger_table(TABLES[source])

    if df.empty:
        st.warning("No data in the database for this source.")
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
    g1.plotly_chart(px.bar(top, x="marque", y="annonces", title="Top 5 brands"))

    seuil = d["prix"].quantile(0.99)
    g2.plotly_chart(px.histogram(d[d["prix"] <= seuil], x="prix", nbins=40,
                                 title="Price distribution (99 % of ads)"))

    g3, g4 = st.columns(2)
    par_annee = d.groupby("annee", as_index=False)["prix"].mean()
    g3.plotly_chart(px.line(par_annee, x="annee", y="prix", markers=True,
                            title="Average price by year"))

    if source == "Dakar-Auto":
        g4.plotly_chart(px.pie(d, names="carburant", title="Fuel type"))
        g5, g6 = st.columns(2)
        g5.plotly_chart(px.pie(d, names="transmission", title="Transmission"))
        cat = d["categorie"].value_counts().reset_index()
        cat.columns = ["categorie", "annonces"]
        g6.plotly_chart(px.bar(cat, x="categorie", y="annonces", title="Vehicle categories"))
        cols_tableau = [c for c in d.columns if c != "image_url"]
    else:
        g4.plotly_chart(px.pie(d, names="boite_vitesse", title="Gearbox"))
        reg = d["region"].value_counts().reset_index()
        reg.columns = ["region", "annonces"]
        st.plotly_chart(px.bar(reg, x="region", y="annonces", title="Ads by region"))
        cols_tableau = list(d.columns)

    st.caption(f"Preview of the first 1 000 rows out of {len(d):,}".replace(",", " "))
    st.dataframe(d[cols_tableau].head(1000))
    st.download_button("Download filtered data (CSV)",
                       d.to_csv(index=False).encode("utf-8"),
                       file_name=f"{TABLES[source]}_filtered.csv", mime="text/csv")

# ============================================================
# OPTION 4 : FORMULAIRES D'EVALUATION
# ============================================================
elif option == "Evaluate the App":
    st.subheader("Evaluate the App")
    st.write("Please give your feedback (5 to 10 minutes) with one of the two forms:")
    c1, c2 = st.columns(2)
    c1.link_button("📋 Kobo form", LIEN_KOBO)
    c2.link_button("📝 Google Forms", LIEN_GOOGLE)
