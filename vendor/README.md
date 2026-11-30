# Third-party files

These are copied into every page the build writes. They are not covered by this project's MIT licence.

| Files | What | Licence |
|---|---|---|
| `leaflet.js`, `leaflet.css` | [Leaflet](https://leafletjs.com) 1.9.4, the map library | BSD 2-Clause: `LICENSE-Leaflet.txt` |
| `Fraunces-*.woff2` | [Fraunces](https://github.com/undercasetype/Fraunces), the serif | SIL Open Font License 1.1: `LICENSE-Fraunces-OFL.txt` |
| `IBMPlexSans-*.woff2`, `IBMPlexMono-*.woff2` | [IBM Plex](https://github.com/IBM/plex) Sans and Mono | SIL Open Font License 1.1: `LICENSE-IBM-Plex-OFL.txt` |
| `fonts.css` | The Google Fonts stylesheet the font files were fetched from; the build reads their character ranges from it | |

The build also downloads public data into `geo/` and embeds what it needs in the page. None of it is stored in this repository.

| Data | From | Terms |
|---|---|---|
| Cities, regions and countries | [GeoNames](https://www.geonames.org) `cities500`, `admin1CodesASCII`, `countryInfo` | CC BY 4.0 |
| US city limits | [US Census Bureau](https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html) cartographic boundary file, places, 2024 | Public domain |
| Country outlines | [Natural Earth](https://www.naturalearthdata.com), packaged by [world-atlas](https://github.com/topojson/world-atlas) | Public domain; world-atlas is ISC |

Street map tiles are requested from Esri's Light Gray and Dark Gray Canvas services when "Street map" is on in the page. They are not stored anywhere.
