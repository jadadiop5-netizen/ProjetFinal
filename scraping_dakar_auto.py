# ============================================================
# DAKAR-AUTO : scraping (Selenium uniquement) + nettoyage + SQLite
# Dans Colab : !pip install google-colab-selenium  (une seule fois)
# ============================================================
import re
import sqlite3
import pandas as pd
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

URL = "https://dakar-auto.com/senegal/voitures-4?page={}"

# Une "carte" = le plus petit bloc contenant un titre d'annonce ET un lien vendeur
COND = "(.//h2/a[contains(@href,'/annonce-')] and .//a[contains(@href,'/vehicules-')])"
CARD = f"//*[{COND} and not(.//*[{COND}])]"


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
# 1) SCRAPING  (max_pages=None -> jusqu'a la derniere page)
# ------------------------------------------------------------
def scrape_dakar_auto(max_pages=None, driver=None):
    own_driver = driver is None
    if own_driver:
        driver = get_driver()
    rows, vus = [], set()
    p = 1
    try:
        while max_pages is None or p <= max_pages:
            driver.get(URL.format(p))
            try:
                WebDriverWait(driver, 15).until(
                    EC.presence_of_element_located((By.XPATH, CARD)))
            except Exception:
                print(f"Page {p} : plus d'annonces, arret.")
                break

            nouvelles = 0
            for c in driver.find_elements(By.XPATH, CARD):
                try:
                    a = c.find_element(By.CSS_SELECTOR, "h2 a")
                    href = a.get_attribute("href")
                    if href in vus:
                        continue
                    vus.add(href)
                    try:
                        img = c.find_element(By.TAG_NAME, "img")
                        image = img.get_attribute("src") or img.get_attribute("data-src") or ""
                    except Exception:
                        image = ""
                    rows.append({
                        "titre": a.get_attribute("textContent").strip(),
                        "url": href,
                        "prix": c.find_element(By.TAG_NAME, "h3").get_attribute("textContent"),
                        "infos": "|".join(li.get_attribute("textContent").strip()
                                          for li in c.find_elements(By.CSS_SELECTOR, "ul li")),
                        "proprietaire": c.find_element(
                            By.XPATH, ".//a[contains(@href,'/vehicules-')]").get_attribute("textContent"),
                        "image_url": image,
                    })
                    nouvelles += 1
                except Exception:
                    continue

            print(f"Page {p} -> {nouvelles} nouvelles annonces (total {len(rows)})")
            if nouvelles == 0:      # la page repete des annonces deja vues : fin
                break
            p += 1
    finally:
        if own_driver:
            driver.quit()
    return pd.DataFrame(rows)


# ------------------------------------------------------------
# 2) NETTOYAGE
# ------------------------------------------------------------
def lire_infos(s):
    d = {"kilometrage": None, "transmission": None, "carburant": None}
    for i in str(s).split("|"):
        l = i.strip().lower()
        if "km" in l:
            chiffres = re.sub(r"\D", "", l)
            d["kilometrage"] = int(chiffres) if chiffres else None
        elif l in ("automatique", "manuelle"):
            d["transmission"] = l.capitalize()
        elif l in ("essence", "diesel", "électrique", "electrique", "hybride",
                   "hybrides", "hybrides rechargeables"):
            d["carburant"] = l.capitalize()
    return pd.Series(d)


def nettoyer_dakar_auto(raw):
    df = raw.drop_duplicates("url").copy()

    # infos contenues dans l'URL : /voitures/<etat>/<categorie>/<marque>/<...>/annonce-<id>
    u = df["url"].str.extract(r"/voitures/([^/]+)/([^/]+)/([^/]+)/[^/]+/annonce-(\d+)")
    df["ref"] = u[3]
    df["etat"] = u[0].str.capitalize()
    df["categorie"] = (u[1].str.replace("-and-", " & ").str.replace("-", " ")
                       .str.title().replace({"4X4S & Suv": "4x4s & SUV"}))
    slug = u[2].str.replace("-", " ")
    df["marque"] = slug.str.title()

    # annee + modele a partir du titre
    df["annee"] = pd.to_numeric(
        df["titre"].str.extract(r"((?:19|20)\d{2})\s*$")[0], errors="coerce")
    sans_annee = (df["titre"].str.replace(r"\s*(?:19|20)\d{2}\s*$", "", regex=True)
                  .str.strip())
    df["modele"] = [t[len(m):].strip() if isinstance(m, str) and t.lower().startswith(m.lower()) else t
                    for t, m in zip(sans_annee, slug)]

    # prix, proprietaire
    df["prix"] = pd.to_numeric(df["prix"].str.replace(r"\D", "", regex=True), errors="coerce")
    df["proprietaire"] = (df["proprietaire"].str.replace(r"^\s*Par\s+", "", regex=True)
                          .str.strip())

    # kilometrage / transmission / carburant
    df = pd.concat([df, df["infos"].apply(lire_infos)], axis=1)

    # valeurs aberrantes et manquantes
    df.loc[~df["prix"].between(100_000, 500_000_000), "prix"] = None
    df = df.dropna(subset=["prix", "annee", "marque"])
    df[["transmission", "carburant"]] = df[["transmission", "carburant"]].fillna("Inconnu")
    df["annee"] = df["annee"].astype(int)

    colonnes = ["ref", "marque", "modele", "annee", "etat", "prix", "kilometrage",
                "transmission", "carburant", "proprietaire", "image_url", "categorie", "url"]
    return df[colonnes].reset_index(drop=True)


def sauver_sql(df, table, base="scraping.db"):
    conn = sqlite3.connect(base)
    df.to_sql(table, conn, if_exists="replace", index=False)
    conn.close()


# ------------------------------------------------------------
# 3) EXECUTION
# ------------------------------------------------------------
if __name__ == "__main__":
    raw = scrape_dakar_auto(max_pages=None)        # toutes les pages
    raw.to_csv("dakar_auto_brut.csv", index=False)

    df = nettoyer_dakar_auto(raw)
    df.to_csv("dakar_auto_propre.csv", index=False)
    sauver_sql(df, "dakar_auto")

    # controles
    print("Brut :", len(raw), "| Propre :", len(df))
    print(df.isna().sum())
    df.info()
    display(df.head(10))   # 'display' existe dans Colab/Jupyter
