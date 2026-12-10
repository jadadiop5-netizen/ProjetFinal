import os
import sqlite3
import pandas as pd
import plotly.express as px
import streamlit as st

# ------------------------------------------------------------
# Configuration
# ------------------------------------------------------------
st.set_page_config(page_title="Voitures au Sénégal", page_icon="🚗", layout="wide")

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
# Navigation
# ------------------------------------------------------------
st.sidebar.title("🚗 Voitures au Sénégal")
page = st.sidebar.radio(
    "Navigation",
    ["Accueil", "Scraper des données", "Données brutes (Web Scraper)",
     "Dashboard", "Évaluation"],
)

# ============================================================
# ACCUEIL
# ============================================================
if page == "Accueil":
    st.title("Collecte et analyse d'annonces de voitures au Sénégal")
    st.write(
        "Cette application permet de **scraper** des annonces (Dakar-Auto et Gaaraas), "
        "de **télécharger les données brutes** obtenues avec Web Scraper, "
        "de consulter un **dashboard** des données nettoyées et d'accéder aux "
        "**formulaires d'évaluation**."
    )
    c1, c2 = st.columns(2)
    for col, source in zip((c1, c2), TABLES):
        d = charger_table(TABLES[source])
        col.metric(f"Annonces en base ({source})", f"{len(d):,}".replace(",", " "))

# ============================================================
# SCRAPING EN DIRECT (Selenium)
# ============================================================
elif page == "Scraper des données":
    st.title("Scraper des données (Selenium)")
    st.info("Le scraping en direct est limité à quelques pages pour rester rapide.")

    source = st.selectbox("Source", list(TABLES))
    n_pages = st.number_input("Nombre de pages à scraper", min_value=1, max_value=5, value=2)

    if st.button("Lancer le scraping", type="primary"):
        try:
            with st.spinner("Scraping en cours..."):
                if source == "Dakar-Auto":
                    from scraping_dakar_auto import scrape_dakar_auto, nettoyer_dakar_auto
                    brut = scrape_dakar_auto(max_pages=int(n_pages))
                    propre = nettoyer_dakar_auto(brut) if not brut.empty else brut
                else:
                    from scraping_gaaraas import scrape_gaaraas, nettoyer_gaaraas
                    brut = scrape_gaaraas(max_pages=int(n_pages))
                    propre = nettoyer_gaaraas(brut)
            st.session_state["resultat"] = (source, brut, propre)
        except Exception as e:
            st.error(f"Erreur pendant le scraping : {e}")

    if "resultat" in st.session_state:
        src, brut, propre = st.session_state["resultat"]
        st.success(f"{src} : {len(brut)} annonces brutes, {len(propre)} après nettoyage.")
        onglet1, onglet2 = st.tabs(["Données nettoyées", "Données brutes Selenium"])
        with onglet1:
            st.dataframe(propre, use_container_width=True)
            st.download_button("Télécharger (CSV nettoyé)",
                               propre.to_csv(index=False).encode("utf-8"),
                               file_name=f"{TABLES[src]}_scrape.csv", mime="text/csv")
        with onglet2:
            st.dataframe(brut, use_container_width=True)

        if not propre.empty and st.button("Enregistrer dans la base SQL"):
            total = ajouter_sql(propre, TABLES[src])
            st.success(f"Base mise à jour : {total} annonces dans la table « {TABLES[src]} ».")

# ============================================================
# TELECHARGEMENT DES DONNEES BRUTES WEB SCRAPER
# ============================================================
elif page == "Données brutes (Web Scraper)":
    st.title("Données brutes (Web Scraper, sans nettoyage)")
    st.write("Fichiers obtenus avec l'extension Chrome **Web Scraper**, non nettoyés.")

    for source, chemin in FICHIERS_BRUTS.items():
        st.subheader(source)
        if not os.path.exists(chemin):
            st.warning(f"Fichier introuvable : {chemin}")
            continue
        brut = pd.read_csv(chemin)
        st.write(f"{len(brut):,} lignes × {brut.shape[1]} colonnes".replace(",", " "))
        st.dataframe(brut.head(50), use_container_width=True)
        with open(chemin, "rb") as f:
            st.download_button(f"Télécharger le CSV brut ({source})", f.read(),
                               file_name=os.path.basename(chemin), mime="text/csv",
                               key=f"dl_{source}")

# ============================================================
# DASHBOARD
# ============================================================
elif page == "Dashboard":
    st.title("Dashboard des données nettoyées (Selenium)")
    source = st.radio("Source", list(TABLES), horizontal=True)
    df = charger_table(TABLES[source])

    if df.empty:
        st.warning("Aucune donnée en base pour cette source.")
        st.stop()

    # ----- filtres -----
    with st.expander("Filtres", expanded=True):
        f1, f2 = st.columns(2)
        marques = f1.multiselect("Marque", sorted(df["marque"].dropna().unique()))
        a_min, a_max = int(df["annee"].min()), int(df["annee"].max())
        annees = f2.slider("Année", a_min, a_max, (a_min, a_max)) if a_min < a_max else (a_min, a_max)
        p_min, p_max = int(df["prix"].min()), int(df["prix"].max())
        prix = st.slider("Prix (FCFA)", p_min, p_max, (p_min, p_max), step=100_000) \
            if p_min < p_max else (p_min, p_max)

    d = df[df["annee"].between(*annees) & df["prix"].between(*prix)]
    if marques:
        d = d[d["marque"].isin(marques)]
    if d.empty:
        st.warning("Aucune annonce avec ces filtres.")
        st.stop()

    # ----- indicateurs -----
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Annonces", f"{len(d):,}".replace(",", " "))
    k2.metric("Prix moyen", f"{d['prix'].mean():,.0f} FCFA".replace(",", " "))
    k3.metric("Prix médian", f"{d['prix'].median():,.0f} FCFA".replace(",", " "))
    k4.metric("Année moyenne", f"{d['annee'].mean():.0f}")

    # ----- graphiques -----
    g1, g2 = st.columns(2)
    top = d["marque"].value_counts().head(15).reset_index()
    top.columns = ["marque", "annonces"]
    g1.plotly_chart(px.bar(top, x="annonces", y="marque", orientation="h",
                           title="Top 15 des marques").update_yaxes(autorange="reversed"),
                    use_container_width=True)

    seuil = d["prix"].quantile(0.99)
    g2.plotly_chart(px.histogram(d[d["prix"] <= seuil], x="prix", nbins=40,
                                 title="Distribution des prix (99 % des annonces)"),
                    use_container_width=True)

    g3, g4 = st.columns(2)
    par_annee = d.groupby("annee", as_index=False)["prix"].mean()
    g3.plotly_chart(px.line(par_annee, x="annee", y="prix", markers=True,
                            title="Prix moyen par année"), use_container_width=True)

    if source == "Dakar-Auto":
        g4.plotly_chart(px.pie(d, names="carburant", title="Carburant"),
                        use_container_width=True)
        g5, g6 = st.columns(2)
        g5.plotly_chart(px.pie(d, names="transmission", title="Transmission"),
                        use_container_width=True)
        cat = d["categorie"].value_counts().reset_index()
        cat.columns = ["categorie", "annonces"]
        g6.plotly_chart(px.bar(cat, x="categorie", y="annonces",
                               title="Catégories de véhicules"), use_container_width=True)
        cols_tableau = [c for c in d.columns if c != "image_url"]
    else:
        g4.plotly_chart(px.pie(d, names="boite_vitesse", title="Boîte de vitesse"),
                        use_container_width=True)
        reg = d["region"].value_counts().reset_index()
        reg.columns = ["region", "annonces"]
        st.plotly_chart(px.bar(reg, x="region", y="annonces", title="Annonces par région"),
                        use_container_width=True)
        cols_tableau = list(d.columns)

    st.subheader("Données filtrées")
    st.dataframe(d[cols_tableau], use_container_width=True)
    st.download_button("Télécharger les données filtrées (CSV)",
                       d.to_csv(index=False).encode("utf-8"),
                       file_name=f"{TABLES[source]}_filtre.csv", mime="text/csv")

# ============================================================
# FORMULAIRES D'EVALUATION
# ============================================================
elif page == "Évaluation":
    st.title("Évaluer l'application")
    st.write("Merci de donner votre avis (5 à 10 minutes), via l'un des deux formulaires :")
    c1, c2 = st.columns(2)
    c1.link_button("📋 Formulaire Kobo", LIEN_KOBO, use_container_width=True)
    c2.link_button("📝 Formulaire Google Forms", LIEN_GOOGLE, use_container_width=True)
