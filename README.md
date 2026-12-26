# devperks-map

Free plans, student offers and credits for developers, with the countries where they work.

**Site:** https://brishabkc24.github.io/devperks-map/

Most lists tell you an offer exists. This one also records:

- whether it reaches **your country**, from official lists and from people who tried it
- whether it asks for a **card**
- the **limits**, and what happens when they run out
- the **date** someone last read the official page
- offers that are **closed or were never real**, so nobody chases them

## Help out

Three ways to add something, all from the browser with no setup:

1. **Report your country.** Pick an offer on the site and press "Works for me" or "Didn't work".
2. **Add or recheck an offer.** Each offer is one short file in [`offers/`](offers).
3. **Add an official country list** to [`country-lists/`](country-lists), so many offers get country data at once.

[CONTRIBUTING.md](CONTRIBUTING.md) explains all three. Download [the full data set as JSON](https://brishabkc24.github.io/devperks-map/offers.json) or [the offers as a CSV spreadsheet](https://brishabkc24.github.io/devperks-map/offers.csv).

## Run it on your computer

Needs Python 3.11 or newer.

```
pip install -r requirements.txt
python check.py
python build.py
python -m http.server 8000 --directory dist
```

| File | What it does |
|---|---|
| `offers/*.yml` | One file per offer |
| `reports/<offer>/<country>-<username>.yml` | One file per country report |
| `country-lists/*.yml` | Official lists of served countries, shared by offers |
| `check.py` | Checks the format of all three |
| `links.py` | Looks for dead source links, weekly |
| `build.py` | Builds the site into `dist/` |

## License

[MIT](LICENSE). Offers belong to the companies that run them, and this project is not affiliated with any of them.
