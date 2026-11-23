# Vendored front-end libraries

Kept here so the system no longer needs a CDN for its scripts, styles and fonts. The map tiles still come from
OpenStreetMap and Esri, so the Atlas map itself needs internet access.

Each file was downloaded from cdn.jsdelivr.net and checked against jsDelivr's published SHA-256 hash.
Only the trailing `sourceMappingURL` comments were removed (the .map files aren't kept).

| Library | Version | Files |
|---|---|---|
| Bootstrap | 5.3.0 | bootstrap/ |
| Chart.js | 4.4.0 | chartjs/chart.umd.min.js (the package's own chart.umd.js, already minified) |
| Leaflet | 1.9.4 | leaflet/ |
| Leaflet.markercluster | 1.5.3 | markercluster/ |
| Leaflet.heat | 0.2.0 | leaflet-heat/ |
| flatpickr | 4.6.13 | flatpickr/ |
| html2canvas | 1.4.1 | html2canvas/ |
| Inter (variable) | @fontsource-variable/inter 5.0.16 | fonts/inter-latin-wght-normal.woff2 |
| Poppins | @fontsource/poppins 5.0.8 | fonts/poppins-latin-*-normal.woff2 |

To upgrade one, download the new version to the same file names and update this table.
