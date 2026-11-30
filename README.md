# Timeline Atlas

Turn your Google Maps Timeline export into one web page that answers "when was I in that city?"

![The page built from the sample data: a list of cities by days spent, a world map, and a calendar with one row per year](docs/home.png)

The page above is built from the sample that ships with this project: a made-up traveller who lived in Wellington, then went around the world, then settled in Copenhagen. No real location history is stored in this repository.

## What you can ask it

- **When was I in a city?** Search for it, or pick it from the list. You get a plain answer ("21 days, in 3 stays, from Jul 2017 to Sep 2021") and every stay by year.
- **Where was I on a day?** Select a day on the calendar, or type a date. You get each stop and each journey in order, drawn on the map.
- **Which countries and regions, and for how long?**
- **What trips did I take?** A trip is any stretch spent more than 60 km from home.
- **When was I near this spot?** "Search around a point" lists every time you were within a radius of where you click.

![A city page with one stay selected](docs/city.png)

![A trip around the world, drawn on the map](docs/trip.png)

## Try it with the sample

You need Python 3.9 or newer and a current browser. Nothing else is installed.

```sh
git clone https://github.com/stefanom/timeline-atlas.git
cd timeline-atlas
python3 build.py
open sample-atlas.html        # macOS. Linux: xdg-open. Windows: start
```

The first run downloads about 40 MB of public reference data (city names and boundaries) into `geo/`. Later builds take about 20 seconds.

## Use your own Timeline

### 1. Export it from Google Maps

Google now stores Timeline on your phone, so the export happens on the phone and not through Google Takeout.

**Android**

1. Open the phone's **Settings** app.
2. Tap **Location**, then **Location services**, then **Timeline**.
3. Tap **Export Timeline data**, then **Continue**.
4. Choose where to save the file and tap **Save**.

You get a file named `Timeline.json`.

**iPhone and iPad**

1. Open the **Google Maps** app.
2. Tap your profile picture, then **Settings**.
3. Tap **Personal content**. Some versions call it **Location & privacy**.
4. Tap **Export Timeline data**.
5. Tap **Save to Files**, choose a folder and tap **Save**.

You get a file named `location-history.json`.

Menu names move between app versions. If these steps do not match your phone, Google's help page has the current ones for [Android](https://support.google.com/maps/answer/6258979?co=GENIE.Platform%3DAndroid) and for [iPhone and iPad](https://support.google.com/maps/answer/6258979?co=GENIE.Platform%3DiOS).

Things to know before you export:

- **Timeline has to be on.** It is off unless you turned it on, and then there is nothing to export.
- **Each phone has its own history.** The export holds what is on that phone. If you have used several, export from each.
- **Auto-delete shortens it.** If Timeline is set to delete data older than 3, 18 or 36 months, the older days are gone.
- **There are no place names in it.** The export has coordinates and Google place IDs only. The page names the city, and links each place to Google Maps so you can see what it is.

### 2. Copy the file to your computer

Use whatever you use to move files: a cable, a cloud drive, AirDrop. The file can be tens of megabytes. Put it in a folder named `data` inside this project:

```sh
mkdir -p data
cp ~/Downloads/Timeline.json data/
```

### 3. Build your page

```sh
python3 build.py
open timeline-atlas.html
```

`build.py` uses the export in `data/` when there is one, and the sample when there is not. To build from a file somewhere else: `python3 build.py path/to/Timeline.json`. To build the sample again: `python3 build.py --sample`.

After a new export, replace the file in `data/` and run `python3 build.py` again.

### If the file was cut off on the way

A copy or a download that stops early leaves a file that ends in the middle of a record. `build.py` still reads it: it uses every whole record before the cut and says so in the page under "About this data". Other tools will reject the file. To make the file itself valid:

```sh
python3 repair_export.py --check     # says what it would do
python3 repair_export.py             # does it
```

It keeps every whole record, drops the partial one at the cut and closes the file. It cannot bring back what was never copied, so export or copy the file again if you can.

## Your privacy

- **Everything runs on your computer.** `build.py` reads your export from disk and writes one HTML file. It downloads public reference data and uploads nothing.
- **The page is your history.** `timeline-atlas.html` holds every place in your export. Treat it like the export itself.
- **Git ignores both.** `data/` and the built pages are in `.gitignore`, so a fork does not pick them up by accident.
- **Map tiles are the one thing fetched while you browse.** With "Street map" on, the page asks Esri's servers for tiles of the areas you look at. Turn it off and the page draws country outlines it already holds.
- **Check before you publish a fork.** `python3 tools/privacy_check.py` fails if a file git tracks holds an export, a built page, a name from your computer, or a coordinate near a place in your own history. To run it on every push: `git config core.hooksPath tools/hooks`.

## How a place gets its city

- **In the US:** the Census Bureau city limits that contain the place. Airports and suburbs often sit in the next town over, so each city page has a slider to widen the search to nearby towns.
- **Everywhere else:** the closest town in GeoNames, with big cities reaching further than small ones. Suburbs inside a big city's footprint count as that city, and so does an airport on its outskirts.
- A stop more than 10 km from any town counts as open country.
- A stay ends when you are away for more than a day. Times are local to where you were.

## Limits

- It was developed against an Android export. The iPhone format is read as well, but it has only been tested with a file generated in that format (`python3 make_sample.py --ios`), not with a real iPhone export.
- Older Google Takeout files (`Records.json`, Semantic Location History) are a different format and are not read.
- Outside the US there are no city boundaries, only the closest-town rule above. A village next to a city may or may not count as the city.
- Built and tested on macOS with Python 3.9 and 3.15, and in Chrome.

## What is in here

| File | What it does |
|---|---|
| `build.py` | Reads the export, works out the city of every place, writes the page |
| `make_sample.py` | Writes the sample export: a made-up traveller, the same on every run |
| `repair_export.py` | Makes a cut-off export valid JSON |
| `src/` | The page: `app.html`, `app.css` and three scripts. `build.py` packs them with the data |
| `vendor/` | Leaflet and the fonts, copied into the page. Their licences are in that folder |
| `tools/privacy_check.py` | Checks that nothing personal is tracked by git |
| `tools/shot.mjs` | Screenshots a view of a built page in headless Chrome, for checking changes |

Not in git, made on your computer: `data/` (your export), `sample/` (the generated sample export), `geo/` (downloaded reference data), and the built pages.

## Credits and licence

The code is under the MIT licence: see `LICENSE`.

The page is drawn with [Leaflet](https://leafletjs.com) and set in Fraunces and IBM Plex. City names come from [GeoNames](https://www.geonames.org) (CC BY 4.0), US city limits from the US Census Bureau, country outlines from [Natural Earth](https://www.naturalearthdata.com), and street map tiles from Esri. Details and licence texts are in `vendor/README.md`.

Google Maps is a trademark of Google LLC. This project is not affiliated with Google.
