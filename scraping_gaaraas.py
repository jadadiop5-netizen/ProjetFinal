# ============================================================
# GAARAAS : scraping (Selenium uniquement) + nettoyage + SQLite
# ============================================================
import re
import sqlite3
import pandas as pd
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

URL = "https://www.gaaraas.com/fr/users/dakar-auto?page={}"
CARD = "a[href*='/vehicle_listings/annonce-']"


def get_driver():
    """Colab : google_colab_selenium. Ailleurs (Streamlit Cloud, PC) : Chrome headless."""
    try:
        import google_colab_selenium as gs
        return gs.Chrome()
    except ImportError:
        from selenium import webdriver
        opts = webdriver.ChromeOptions()
        opts.add_argument("--headless=new")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--window-size=1920,1080")
        import shutil
        from selenium.webdriver.chrome.service import Service
        chromium = shutil.which("chromium") or shutil.which("chromium-browser")
        chromedriver = shutil.which("chromedriver")
        if chromium and chromedriver:          # Streamlit Cloud (packages.txt)
            opts.binary_location = chromium
            return webdriver.Chrome(service=Service(chromedriver), options=opts)
        return webdriver.Chrome(options=opts)  # PC local


# ------------------------------------------------------------
# 1) SCRAPING  (100 pages au maximum)
# ------------------------------------------------------------
def scrape_gaaraas(max_pages=100, driver=None):
    own_driver = driver is None
    if own_driver:
        driver = get_driver()
    rows, vus = [], set()
    try:
        for p in range(1, max_pages + 1):
            driver.get(URL.format(p))
            try:
                WebDriverWait(driver, 15).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, CARD)))
            except Exception:
                print(f"Page {p} vide : arret.")
                break

            nouvelles = 0
            for c in driver.find_elements(By.CSS_SELECTOR, CARD):
                try:
                    href = c.get_attribute("href")
                    if href in vus:
                        continue
                    vus.add(href)
                    try:
                        alt = c.find_element(By.TAG_NAME, "img").get_attribute("alt") or ""
                    except Exception:
                        alt = ""
                    rows.append({"url": href,
                                 "texte": c.get_attribute("textContent"),
                                 "alt": alt})
                    nouvelles += 1
                except Exception:
                    continue
            print(f"Page {p} -> {nouvelles} nouvelles annonces (total {len(rows)})")
    finally:
        if own_driver:
            driver.quit()
    return pd.DataFrame(rows, columns=["url", "texte", "alt"])


# ------------------------------------------------------------
# 2) NETTOYAGE
# ------------------------------------------------------------
def nombre(motif, t):
    m = re.search(motif, t)
    if not m:
        return None
    chiffres = re.sub(r"\D", "", m.group(1))
    return int(chiffres) if chiffres else None


def lire(r):
    t = re.sub(r"\s+", " ", str(r["texte"]).replace("\xa0", " "))

    # annee : on la cherche uniquement AVANT le mot "Prix" (evite de confondre avec le prix)
    avant_prix = t.split("Prix")[0]
    m_annee = re.search(r"\b(19[89]\d|20[0-2]\d)\b", avant_prix)
    annee = int(m_annee.group(1)) if m_annee else None

    # titre = texte entre l'annee et "Prix"
    titre = ""
    if annee:
        m_titre = re.search(rf"{annee}\s*(.*?)\s*(?:Dakar)?Prix", t)
        if m_titre:
            titre = m_titre.group(1).strip()

    # ville / region a partir du alt de l'image : "... a <ville>, <region>"
    ville = region = None
    a = re.search(r"\sà\s([^,]+),\s*(.+)$", str(r["alt"]))
    if a:
        ville, region = a.group(1).strip(), a.group(2).strip()
    if ville and titre.endswith(ville):
        titre = titre[:-len(ville)].strip()

    # marque / modele
    marque = modele = None
    if titre:
        marque = next((b for b in ["Land Rover", "Alfa Romeo", "Aston Martin", "Mercedes Benz"]
                       if titre.lower().startswith(b.lower())), titre.split(" ")[0])
        modele = titre[len(marque):].strip()

    bv = re.search(r"Transmission\s+(?:xs\s+)?([A-Za-zéè]+)", t)
    return pd.Series({
        "marque": marque.title() if marque else None,
        "modele": modele,
        "annee": annee,
        "prix": nombre(r"Prix\s*CFA\s*([\d\s]+)", t),
        "kilometrage": nombre(r"Kilométrage\s*([\d\s]+)\s*km", t),
        "boite_vitesse": bv.group(1).capitalize() if bv else None,
        "region": region,
    })


COLONNES = ["annonce_id", "marque", "modele", "annee", "prix", "kilometrage",
            "boite_vitesse", "region", "url"]


def nettoyer_gaaraas(raw):
    if raw.empty:
        return pd.DataFrame(columns=COLONNES)
    raw = raw.drop_duplicates("url")
    df = pd.concat([raw, raw.apply(lire, axis=1)], axis=1)
    df["annonce_id"] = df["url"].str.extract(r"-(\d+)$")[0]
    df.loc[~df["prix"].between(100_000, 500_000_000), "prix"] = None
    df[["boite_vitesse", "region"]] = df[["boite_vitesse", "region"]].fillna("Inconnu")
    df = df.dropna(subset=["prix", "annee", "marque"])
    df["annee"] = df["annee"].astype(int)
    return df[COLONNES].reset_index(drop=True)


def sauver_sql(df, table, base="scraping.db"):
    conn = sqlite3.connect(base)
    df.to_sql(table, conn, if_exists="replace", index=False)
    conn.close()


# ------------------------------------------------------------
# 3) EXECUTION
# ------------------------------------------------------------
if __name__ == "__main__":
    raw = scrape_gaaraas(max_pages=100)
    raw.to_csv("gaaraas_brut.csv", index=False)

    df = nettoyer_gaaraas(raw)
    df.to_csv("gaaraas_propre.csv", index=False)
    sauver_sql(df, "gaaraas")

    # controles
    print("Brut :", len(raw), "| Propre :", len(df))
    print(df.isna().sum())
    df.info()
    display(df.head(10))
