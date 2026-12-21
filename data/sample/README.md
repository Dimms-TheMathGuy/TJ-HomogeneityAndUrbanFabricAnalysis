# Data samples

The full AFC and RUJT datasets were provided by TransJakarta for restricted research use and are not public. This folder holds small anonymised samples so that the data format and the notebooks' input handling can be inspected.

## `afc_sample.csv`

- Source: AFC tap records, 14 May 2025 (an ordinary Wednesday).
- 1,000 cards drawn at random from that day, with all of their taps on the day (2,721 rows). Each card keeps its full sequence, so tap-in and tap-out pairing can be tried on the sample.
- `card_number_var` holds a random pseudonym (`C0001` to `C1000`). The link to the real card number was not kept.
- Columns: `gate_in_boo` (True = tap-in, False = tap-out), `waktu_transaksi` (local time), `card_number_var`, `corridor_code`, `corridor_name`, `shelter_code`, `shelter_name`, `tap` (always 1).

## `rujt_sample.csv`

- Source: RUJT pilot OD survey at 34 BRT stops (September to November 2025, 2,598 respondents).
- 3 respondents drawn at random from each survey stop (`LOKASI`), 102 rows in total. `sample_id` replaces the respondent ID.
- Removed: map points and all coordinate columns, street or building names of the trip origin and destination, kelurahan, respondent and surveyor IDs, and KoboToolbox record metadata (IDs, submission time, status).
- Kept: survey stop, origin and destination city and kecamatan, boarding and alighting stops as typed by the respondent, routes, access and egress modes, travel times, fares, number of boardings and transfers, walking safety, feeder familiarity, gender, age, and `jarak_perjalanan` (trip distance in metres, computed by the survey form).
