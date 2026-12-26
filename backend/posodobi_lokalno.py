"""
Ročni zagon tedenskega posodabljanja z lokalnega računalnika v produkcijsko (Azure) bazo.

GURS začasno blokira tuje in oblačne IP naslove (tudi Railway), z domačega slovenskega IP-ja pa prenos deluje.
Skripta požene isto kot nočni zagon na Railwayu (scheduler.weekly_update): KPP/NP, EI, deduplikacija, statistike.

Uporaba (iz mape backend):
    python posodobi_lokalno.py --check   # samo preveri povezavo z bazo in GURS, nič ne spreminja
    python posodobi_lokalno.py           # zažene celotno posodabljanje

Potrebuje DATABASE_URL_PROD v backend/.env in Azure firewall pravilo za trenutni IP.
"""
import argparse
import asyncio
import logging
import os
import sys
from datetime import datetime

import certifi
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

# V Windows shrambi lahko manjka korenski certifikat za GURS, zato aiohttp uporabi certifi.
# Nastavljeno mora biti pred uvozom aiohttp, ker ta SSL kontekst ustvari ob uvozu.
os.environ.setdefault("SSL_CERT_FILE", certifi.where())

import aiohttp

GURS_TEST_URL = "https://ipi.eprostor.gov.si/jgp-service-api/display-views/groups/127/composite-products/321/file"
GURS_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    "Accept": "*/*"
}


async def gurs_status() -> int:
    """Vrne HTTP status GURS API-ja. Uporablja aiohttp, enako kot dejanski uvoz."""
    params = {"filterParam": "DRZAVA", "filterValue": "1", "filterYear": str(datetime.now().year)}
    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(GURS_TEST_URL, params=params, headers=GURS_HEADERS) as response:
            return response.status


def check(prod_url: str) -> bool:
    """Preveri povezavo z bazo in dostop do GURS API-ja."""
    ok = True

    try:
        engine = create_engine(prod_url, connect_args={"connect_timeout": 30})
        with engine.connect() as conn:
            db_name = conn.execute(text("SELECT current_database()")).scalar()
            zadnje_leto = conn.execute(text("SELECT MAX(leto) FROM core.kpp_posel")).scalar()
        print(f"Baza: OK (baza: {db_name}, zadnje leto v core.kpp_posel: {zadnje_leto})")
    except Exception as e:
        print(f"Baza: NAPAKA - {e}")
        ok = False

    try:
        status = asyncio.run(gurs_status())
        if status == 200:
            print("GURS: OK (200)")
        else:
            print(f"GURS: NAPAKA - status {status}")
            ok = False
    except Exception as e:
        print(f"GURS: NAPAKA - {e}")
        ok = False

    return ok


def run() -> bool:
    """Zažene celotno posodabljanje in vrne True, če ni bilo napak."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - [%(name)s] - %(message)s")

    # uvoz šele tukaj, ker app.database ob uvozu ustvari engine iz DATABASE_URL
    from app.scheduler import weekly_update

    errors = asyncio.run(weekly_update())
    return not errors


def main():
    # Windows konzola (in preusmeritev v .log) privzeto ni UTF-8, zato logi s č/š/ž sicer vržejo "Logging error"
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Posodabljanje podatkov z lokalnega računalnika v produkcijsko bazo")
    parser.add_argument("--check", action="store_true", help="samo preveri povezavo z bazo in GURS")
    args = parser.parse_args()

    prod_url = os.environ.get("DATABASE_URL_PROD")
    if not prod_url:
        print("DATABASE_URL_PROD ni nastavljen v backend/.env")
        sys.exit(1)

    # app.database bere DATABASE_URL, load_dotenv pa obstoječih spremenljivk ne prepiše
    os.environ["DATABASE_URL"] = prod_url

    if args.check:
        sys.exit(0 if check(prod_url) else 1)

    sys.exit(0 if run() else 1)


if __name__ == "__main__":
    main()
