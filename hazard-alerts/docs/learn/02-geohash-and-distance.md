# 02. Geohash and distance

What you will learn:

- What latitude and longitude measure, and why a degree of longitude is not a fixed number of kilometres
- How to compute the distance between two places on a sphere with the haversine formula, on paper
- How a geohash turns a point into a short name for a rectangle, one bit at a time, and why four characters give cells of 0.3515625 by 0.17578125 degrees
- Why subscribers are filed under their cell, and how an event's area becomes a list of cells
- Why the cover must never miss a cell (no false negatives), and what the exact distance from a point to a cell costs to get right
- How the antimeridian, the poles, polygons and holes are handled
- Why privacy rounding widens every circle by 0.8 km and every polygon by 0.005 degrees
- What a property-based test is, and the boundary bug one of them found

Before this, read: [chapter 01](01-the-big-picture.md) (the journey of one event, and INV-3, INV-4 and INV-7).

Checked against commit `4e9201b` of the code repository. Every worked number in this chapter was computed with the project's own functions, and every code excerpt matches the files at that commit. Writing this chapter found several defects in the code, and `047aa1a` is the commit that fixed them. Section 11 tells the one that mattered. A second read of the code found one more, in the limit on the size of a cover, and `abb55c5` fixed it (section 6). The last commit, `4e9201b`, corrected that limit's comment and recorded what it means for polygons as GAP-18 (sections 6 and 9).

---

## 1. Latitude and longitude (CON-020)

### 1.1 The idea

A place on Earth is two angles. Latitude says how far north of the equator you are: 0 at the equator, 90 at the North Pole, -90 at the South Pole. Longitude says how far east of the line through Greenwich you are: 0 at Greenwich, positive to the east up to 180, negative to the west down to -180. Karachi is at latitude 24.86, longitude 67.01.

A degree of latitude is the same length everywhere. On the sphere this project uses it is 111.195 km (pi times the radius 6371.0088 km, divided by 180). A degree of longitude is not. The lines of longitude meet at the poles, so the distance between two of them shrinks as you go north or south. The factor is the cosine of the latitude:

| Latitude | cos(latitude) | One degree of longitude |
|---|---|---|
| 0 (equator) | 1.0000 | 111.195 km |
| 24.86 (Karachi) | 0.9073 | 100.89 km |
| 36.47 (Hindu Kush) | 0.8041 | 89.42 km |
| 60 | 0.5000 | 55.60 km |
| 90 (pole) | 0.0000 | 0 km |

This one fact is behind half of this chapter. A grid drawn in degrees is not a grid in kilometres.

### 1.2 Why it matters here

Every hazard arrives as a point (an epicentre, a cyclone position, a cell centre), and every subscriber is a point. "Is this person within 30 km of that earthquake" is a question about two pairs of angles.

### 1.3 How this project does it

The Earth is treated as a sphere. `src/hazards/common/haversine.py`:

```python
EARTH_RADIUS_KM = 6371.0088
KM_PER_DEGREE_LAT = math.pi * EARTH_RADIUS_KM / 180.0
```

The module docstring gives the cost of that choice: "The error against the real ellipsoid is below 0.6 %, far smaller than the uncertainty of any impact radius."

The ranges are enforced where data enters. `src/hazards/common/models.py`, class `NormalizedHazardEvent`:

```python
    lat: Annotated[float, Field(ge=-90.0, le=90.0)]
    lon: Annotated[float, Field(ge=-180.0, le=180.0)]
```

One trap is the order. Functions in this code take `(lat, lon)`. GeoJSON, the format USGS answers in, writes `[lon, lat]`. The adapter unpacks it in that order. `src/hazards/feeds/usgs.py`, function `normalize_feature`:

```python
    lon, lat, depth = (feature["geometry"]["coordinates"] + [None])[:3]
```

For the earthquake of chapter 01 the fixture holds `[70.7455, 36.4738, 203]`: longitude first, then latitude, then depth in km.

### 1.4 What goes wrong without it

Swap the two numbers for Karachi and you have latitude 67.01, longitude 24.86, a point inside the Arctic Circle. Nothing crashes, because both numbers are valid in both positions. Subscribers in Karachi would then never be near anything. Treating degrees as if they were kilometres fails more quietly: section 2 shows the size of that error.

## 2. Great-circle distance and the haversine formula (CON-021)

### 2.1 The idea

The shortest path between two points on a sphere is an arc of a great circle: a circle whose centre is the centre of the Earth. The equator is one. Every line of longitude (a meridian) is half of one. A line of latitude other than the equator is not, which matters in section 7.

The haversine formula gives the length of that arc from the two latitudes and longitudes. Write phi for latitude and lambda for longitude, both in radians (degrees times pi / 180):

```text
a = sin^2(dphi / 2) + cos(phi1) * cos(phi2) * sin^2(dlam / 2)
d = 2 * R * asin(sqrt(a))
```

`dphi` is the difference of the latitudes, `dlam` the difference of the longitudes, and `R` the radius of the Earth. The first term of `a` measures the north-south separation. The second measures the east-west separation, scaled by the two cosines for the reason in section 1.

Worked by hand, Karachi (24.86, 67.01) to Islamabad (33.69, 73.05). A calculator in degree mode can take the angles as they are:

```text
dphi = 33.69 - 24.86 = 8.83 degrees        half = 4.415
dlam = 73.05 - 67.01 = 6.04 degrees        half = 3.02

sin(4.415) = 0.076980      squared = 0.0059259
sin(3.02)  = 0.052685      squared = 0.0027757

cos(24.86) = 0.907338
cos(33.69) = 0.832051      product = 0.754951

a = 0.0059259 + 0.754951 * 0.0027757
  = 0.0059259 + 0.0020955
  = 0.0080214

sqrt(a) = 0.089562
asin(0.089562) = 0.089683 radians
d = 2 * 6371.0088 * 0.089683 = 1142.7 km
```

Two checks on the formula. Along the equator from longitude 0 to longitude 90, `a` is `sin^2(45) = 0.5`, `asin(sqrt(0.5))` is a quarter of pi, and the distance is 10,007.56 km: a quarter of the way round the Earth. From a point to itself, `a` is 0 and so is the distance.

Now the error from skipping the cosines. Treat the map as flat, call every degree 111.195 km, and use Pythagoras: `sqrt((6.04 * 111.195)^2 + (8.83 * 111.195)^2)` gives 1189.6 km, which is 47 km too many.

### 2.2 Why it matters here

The module docstring says it: "Everything in the matcher that says 'within R km' uses these functions, so the cell cover in `geohash.py` and the per-subscriber check agree on one model of the Earth." If two parts of the system measured distance differently, a cell could be judged out of range while a subscriber in it was judged in range.

### 2.3 How this project does it

`src/hazards/common/haversine.py`, function `haversine_km`:

```python
def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in km between two points given in decimal degrees."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = phi2 - phi1
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    # Rounding can push a just above 1 for antipodal points.
    return 2.0 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1.0, a)))
```

It is the hand calculation line for line. The one addition is `min(1.0, a)`. For two points exactly opposite each other on the globe `a` should be 1, and floating-point rounding can make it a hair more, for which `asin` has no answer. The guard caps it.

`tests/unit/test_geo.py`, function `test_haversine_known_distances`, pins three values:

```python
    assert haversine_km(24.86, 67.01, 33.69, 73.05) == pytest.approx(1142.74, abs=0.01)
    assert haversine_km(0.0, 0.0, 0.0, 90.0) == pytest.approx(
        math.pi * EARTH_RADIUS_KM / 2, rel=1e-9
    )
    assert haversine_km(10.0, 20.0, 10.0, 20.0) == 0.0
```

The first line is the hand calculation above: 1142.74 km, to within 10 metres. Until commit `047aa1a` that line read `pytest.approx(1143.6, abs=1.0)`: a reference value 0.86 km away from what the function returns, with a tolerance wide enough to hide the difference. Working the distance by hand for this chapter showed it, and the test now pins the function's real result.

### 2.4 What goes wrong without it

The earthquake of chapter 01 alerts everyone within 30 km. At its latitude a degree of longitude is 89.42 km, not 111.195. A matcher that counted degrees as flat would draw its "circle" too narrow east to west by a fifth, and subscribers 25 km east of the epicentre would be measured at 31 km and get nothing.

## 3. A geohash names a rectangle by halving the world (CON-022)

### 3.1 The idea

A geohash is the answer to twenty yes or no questions about a point (twenty at the precision this project uses). Start with the whole world: longitude from -180 to 180, latitude from -90 to 90. Cut the longitude range in half. Is the point in the upper half? Write 1 for yes, 0 for no, and keep that half. Then do the same to the latitude range. Then longitude again, and so on, taking turns, longitude first. Each answer halves the rectangle the point can be in.

Karachi, latitude 24.86, longitude 67.01. "Upper half" means the value is greater than or equal to the midpoint.

| Step | Axis | Range before | Midpoint | Value >= midpoint? | Bit |
|---|---|---|---|---|---|
| 1 | lon | -180 to 180 | 0 | 67.01 yes | 1 |
| 2 | lat | -90 to 90 | 0 | 24.86 yes | 1 |
| 3 | lon | 0 to 180 | 90 | no | 0 |
| 4 | lat | 0 to 90 | 45 | no | 0 |
| 5 | lon | 0 to 90 | 45 | yes | 1 |
| 6 | lat | 0 to 45 | 22.5 | yes | 1 |
| 7 | lon | 45 to 90 | 67.5 | no | 0 |
| 8 | lat | 22.5 to 45 | 33.75 | no | 0 |
| 9 | lon | 45 to 67.5 | 56.25 | yes | 1 |
| 10 | lat | 22.5 to 33.75 | 28.125 | no | 0 |
| 11 | lon | 56.25 to 67.5 | 61.875 | yes | 1 |
| 12 | lat | 22.5 to 28.125 | 25.3125 | no | 0 |
| 13 | lon | 61.875 to 67.5 | 64.6875 | yes | 1 |
| 14 | lat | 22.5 to 25.3125 | 23.90625 | yes | 1 |
| 15 | lon | 64.6875 to 67.5 | 66.09375 | yes | 1 |
| 16 | lat | 23.90625 to 25.3125 | 24.609375 | yes | 1 |
| 17 | lon | 66.09375 to 67.5 | 66.796875 | yes | 1 |
| 18 | lat | 24.609375 to 25.3125 | 24.9609375 | no | 0 |
| 19 | lon | 66.796875 to 67.5 | 67.1484375 | no | 0 |
| 20 | lat | 24.609375 to 24.9609375 | 24.78515625 | yes | 1 |

After twenty steps the point is known to lie in the rectangle with longitude 66.796875 to 67.1484375 and latitude 24.78515625 to 24.9609375. The twenty bits, in order, are:

```text
11001 10010 10111 11001
```

Section 4 turns them into the four characters `tkrt`.

### 3.2 Why it matters here

The rectangle is called a cell. Every point in the same cell gets the same twenty bits, so the bits are a name for the cell. A name is something a database can look up directly, which a pair of decimal numbers is not. That is section 5.

### 3.3 How this project does it

`src/hazards/common/geohash.py`, function `encode`, the loop:

```python
    even = True  # even bits refine longitude
    while len(chars) < precision:
        if even:
            mid = (lon_lo + lon_hi) / 2.0
            if lon >= mid:
                value = (value << 1) | 1
                lon_lo = mid
            else:
                value <<= 1
                lon_hi = mid
        else:
            mid = (lat_lo + lat_hi) / 2.0
            if lat >= mid:
                value = (value << 1) | 1
                lat_lo = mid
            else:
                value <<= 1
                lat_hi = mid
        even = not even
```

`value << 1` shifts the bits collected so far one place to the left, and `| 1` writes a 1 in the freed place. It is the table above, one row per turn of the loop.

Two details matter later. A value exactly on a midpoint goes to the upper half (`>=`), so each cell owns its lower and left edges and not its upper and right ones. And the function refuses coordinates outside the valid ranges, while latitude 90 and longitude 180 themselves fall into the last cell, because they are greater than or equal to every midpoint. The docstring: "Latitude 90 and longitude 180 are clamped into the last cell so that every valid coordinate has a cell."

`decode_bbox` runs the same halvings backwards from the characters and returns the rectangle. For `tkrt` it returns `(24.78515625, 24.9609375, 66.796875, 67.1484375)`, the last row of the table.

### 3.4 What goes wrong without it

Geohash is a public convention, and `test_encode_matches_published_vectors` in `tests/unit/test_geo.py` checks the encoder against known values, among them `geohash.encode(57.64911, 10.40744, 11) == "u4pruydqqvj"` and Karachi as `tkrt`. An encoder that started with latitude, or used `>` where the convention uses `>=`, would still give every point a cell. It would be a different grid from the one every other tool draws, and no outside map could be used to check it.

## 4. Base 32, precision and the size of a cell (CON-023)

### 4.1 The idea

Twenty bits are awkward to write, so they are cut into groups of five. Five bits make a number from 0 to 31, and each number has a character in this alphabet of 32:

```text
value  0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15
char   0 1 2 3 4 5 6 7 8 9  b  c  d  e  f  g

value 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31
char   h  j  k  m  n  p  q  r  s  t  u  v  w  x  y  z
```

The digits come first, then the letters, without a, i, l and o. For Karachi:

```text
11001 = 16 + 8 + 1         = 25 = t
10010 = 16 + 2             = 18 = k
10111 = 16 + 4 + 2 + 1     = 23 = r
11001 = 16 + 8 + 1         = 25 = t
```

The geohash is `tkrt`.

The number of characters is called the precision. Each character is five bits, so precision 4 is 20 bits. They alternate starting with longitude, so 10 bits are longitude and 10 are latitude. Ten halvings divide a range into 2^10 = 1024 parts. That fixes the cell size exactly:

```text
longitude: 360 / 1024 = 0.3515625 degrees
latitude:  180 / 1024 = 0.17578125 degrees
```

The world at precision 4 is a fixed grid of 1024 columns by 1024 rows, 1,048,576 cells. In kilometres a cell is 19.55 km tall everywhere (0.17578125 times 111.195). Its width depends on the latitude, as section 1 said: 39.09 km at the equator, 35.47 km at Karachi, 31.44 km in the Hindu Kush, 19.55 km at latitude 60.

The ten longitude bits, read as one binary number, are the column. The ten latitude bits are the row. For Karachi the longitude bits (steps 1, 3, 5 and so on) are `1010111110`, which is 702, and the latitude bits are `1010001101`, which is 653. You can check the column: -180 + 702 times 0.3515625 is 66.796875, the left edge of the cell.

One more property: a longer geohash of the same point starts with the shorter one. Karachi at precision 6 is `tkrtkv`. Each added character splits the cell into 32.

### 4.2 Why it matters here

Precision 4 is a trade. The weather and flood feeds are asked once per cell that has subscribers, never once per subscriber (INV-3), so the cell should be about the size over which one forecast is a fair answer. One step coarser, precision 3, gives cells of 1.40625 by 1.40625 degrees, about 156 km on a side at the equator: one temperature for a region that size says little. One step finer, precision 5, splits every cell into 32, so 32 times the weather calls for the same area, and 32 times the cells in every cover.

### 4.3 How this project does it

`src/hazards/common/geohash.py`:

```python
_BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"
_DECODE = {c: i for i, c in enumerate(_BASE32)}

GH4 = 4
_GH4_LON_CELLS = 1 << 10
_GH4_LAT_CELLS = 1 << 10
GH4_LON_SPAN = 360.0 / _GH4_LON_CELLS
GH4_LAT_SPAN = 180.0 / _GH4_LAT_CELLS
```

`1 << 10` is 1 shifted left ten places: 1024. The reverse direction, from a column and a row to the four characters, is `_cell_name`:

```python
def _cell_name(col: int, row: int) -> str:
    """Geohash of the cell at (col, row): interleave the bits, longitude first."""
    value = 0
    for bit in range(9, -1, -1):
        value = (value << 1) | ((col >> bit) & 1)
        value = (value << 1) | ((row >> bit) & 1)
    return "".join(_BASE32[(value >> shift) & 0x1F] for shift in (15, 10, 5, 0))
```

It takes one bit of the column, then one bit of the row, from the top bit down, which rebuilds the twenty bits of section 3. Then it reads them five at a time (`0x1F` is 31, a mask that keeps five bits). `_cell_name(702, 653)` is `tkrt`.

A subscriber is stored with both a precision-4 and a precision-6 geohash (`geohash4` and `geohash6` in the `Subscriber` model). Matching uses only the first. A precision-6 cell is 0.010986 by 0.005493 degrees.

`test_cell_size_is_what_the_plan_says` in `tests/unit/test_geo.py` decodes `tkrt` and checks the two spans and their size in km (39.1 and 19.5, each to 0.1).

### 4.4 What goes wrong without it

Because a, i, l and o are missing, a mistyped or corrupted cell name is often not a geohash at all, and the code can tell. `test_decode_rejects_bad_characters` checks that `geohash.decode_bbox("tkai")` raises. The event model refuses a cell list that contains anything other than four characters of the alphabet (`_cells_are_gh4` in `src/hazards/common/models.py`), so a malformed cell cannot travel down the pipeline and silently match nobody.

## 5. Filing subscribers under their cell (CON-024)

### 5.1 The idea

A library that shelves books in the order they arrived has to walk every shelf to find the books on one subject. A library that shelves by subject walks to one shelf. A database is the same. Reading every stored row to find the few you want is called a scan. Reading only the rows filed under one known key is called a query.

So each subscriber is filed under the name of the cell they are in. "Who is near this earthquake" then splits in two: which cells does the earthquake's area touch (geometry, no database), and who is filed under those cells (one query per cell).

### 5.2 Why it matters here

The database is DynamoDB with a small fixed read capacity (INV-2). A scan of every subscriber for every event would spend it. [Chapter 04](04-the-pipeline-and-the-ledger.md) explains the tables. This section only needs the key.

The same filing serves INV-3. The system keeps a list of cells that have at least one subscriber (the active cells), and the weather and flood feeds are asked about those cells only. A thousand subscribers in one cell cost one request, the same as one subscriber. `tests/invariants/test_poll_batching.py`, function `test_one_city_costs_one_weather_and_one_flood_request`, runs exactly that with 1 and with 1,000 subscribers.

### 5.3 How this project does it

The layout is stated at the top of `src/hazards/common/dynamo.py`:

```text
    ``GH4#<cell> / SUB#<id>``    one subscriber, stored under its cell, so the
                                 matcher reads a cell with one Query
```

When someone subscribes, the cell is computed from the rounded coordinates (section 11). `src/hazards/common/dynamo.py`, method `upsert_subscriber`:

```python
        lat_r = min(90.0, max(-90.0, round_coordinate(lat)))
        lon_r = min(180.0, max(-180.0, round_coordinate(lon)))
        cell = geohash.encode(lat_r, lon_r, 4)
```

When an event arrives, the matcher intersects the event's cells with the active cells and reads each remaining cell. `src/hazards/handlers/match_and_dedupe.py`, function `process_event`:

```python
    for cell in sorted(event.affected_cells() & active_cells):
        for subscriber in deps.repo.subscribers_in_cell(cell):
            if subscriber.min_severity > event.severity:
                continue
            if not event.affects(subscriber.lat, subscriber.lon, subscriber.geohash4):
                continue
```

`&` between two sets keeps what is in both. A cell with no subscribers is never read. The earthquake of chapter 01 touches 13 cells; if two of them are active, the matcher makes two queries.

`event.affected_cells()` is the cover (sections 6 and 9). `event.affects(...)` is the precise test on one subscriber. `src/hazards/common/models.py` holds both, and each has three cases: an explicit cell list, a polygon, or a circle.

```python
    def affected_cells(self) -> frozenset[str]:
        """Every precision-4 cell that may hold an affected subscriber."""
        if self.cells is not None:
            return frozenset(self.cells)
        if self.polygon is not None:
            return geohash.cells_covering_geometry(self.polygon, ROUNDING_MARGIN_DEG)
        return geohash.cells_covering_circle(self.lat, self.lon, self.radius_km + ROUNDING_SLACK_KM)
```

`ROUNDING_MARGIN_DEG` and `ROUNDING_SLACK_KM` make each area a little larger than the feed said. Section 11 explains why.

### 5.4 What goes wrong without it

Without cells, each event reads every subscriber. That is correct and slow, and on a table with a few read units a second it is throttled as soon as the list grows. Without the active-cell list, the weather feed would be asked once per subscriber, and the plan's own arithmetic says a few hundred sign-ups would then pass Open-Meteo's daily limit.

## 6. Covering a circle, and the no false negatives rule (CON-025)

### 6.1 The idea

The cover of a circle is the set of cells that have at least one point inside the circle. Finding people is then two stages: a coarse stage (the cover) that says which cells might hold an affected subscriber, and a precise stage that measures each subscriber in those cells.

The two possible mistakes of the coarse stage are not equal. An extra cell in the cover (a false positive) costs one small query, and the precise stage then rejects everyone in it. A missing cell (a false negative) means a person inside the circle is never looked at. The module docstring of `geohash.py` puts it this way: "Extra cells are harmless, because the matcher checks every subscriber precisely afterwards. A missing cell means a person in danger gets no alert." So the rule is: no false negatives, ever. Spare cells are allowed.

A real cover: a circle of 30 km around Karachi (24.86, 67.01). The grid below shows the 30 candidate cells with the distance in km from Karachi to the nearest point of each. Cells marked with a star are within 30 km and form the cover.

```text
row 655   tkrp 64.7   tkrr 37.5   tkrx 30.8   tkrz 33.8   ts2p 58.2
row 654   tkrn 58.0   tkrq*24.2   tkrw*11.2   tkry*17.9   ts2n 50.7
row 653   tkrj 57.0   tkrm*21.5   tkrt* 0.0   tkrv*14.0   ts2j 49.4
row 652   tkrh 57.6   tkrk*23.1   tkrs* 8.3   tkru*16.3   ts2h 50.1
row 651   tkr5 63.5   tkr7 35.2   tkre*27.9   tkrg 31.2   ts25 56.8
row 650   tkr4 74.2   tkr6 52.1   tkrd 47.4   tkrf 49.4   ts24 68.6
          col 700     col 701     col 702     col 703     col 704
```

Ten cells. Karachi is in `tkrt`, nearer its east edge than its west, which is why the east neighbour is 14.0 km away and the west one 21.5.

### 6.2 Why it matters here

Every earthquake, and every GDACS event, is a circle (GDACS by decision D-07, section 9). The cover is computed for each one before any database read.

### 6.3 How this project does it

`src/hazards/common/geohash.py`, function `cells_covering_circle`, has two parts. The first builds a list of candidates that is certainly large enough. The second tests each candidate exactly.

Candidates, north to south:

```python
    radius = radius_km + _EPSILON_KM
    dlat = radius / KM_PER_DEGREE_LAT
    # One spare row on each side: the exact test below decides, this only
    # has to make sure no candidate is left out.
    row_lo = max(0, _row_of_lat(max(-90.0, lat - dlat)) - 1)
    row_hi = min(_GH4_LAT_CELLS - 1, _row_of_lat(min(90.0, lat + dlat)) + 1)
```

`_EPSILON_KM` is 0.001, one metre, added "so that floating-point rounding at a cell edge can only add a cell, never drop one". For Karachi and 30 km, `dlat` is 30.001 / 111.195 = 0.2698 degrees. The circle spans latitudes 24.5902 to 25.1298, which are rows 651 to 654. With the spare row on each side: 650 to 655.

Candidates, east to west. How far in longitude does a circle reach? Not `radius / (km per degree of longitude at the centre)`: the circle's widest point is slightly poleward of the centre, where the degrees are shorter. The exact answer is in the code:

```python
        dlon = math.degrees(math.asin(math.sin(angular) / cos_lat))
        col_centre = _col_of_lon(lon)
        half = math.ceil(dlon / GH4_LON_SPAN) + 1
```

`angular` is the radius as an angle at the Earth's centre: 30.001 / 6371.0088 = 0.004709 radians. Divided by cos(24.86) = 0.9073 and passed through `asin`, that is 0.2974 degrees. It is less than one cell width, so `ceil` gives 1, plus the spare column: 2 columns each side of column 702. Columns 700 to 704, six rows, 30 candidates: the grid above.

The exact test:

```python
    cover: set[str] = set()
    for row in range(row_lo, row_hi + 1):
        for col in cols:
            lat_min, lat_max, lon_min, lon_max = _cell_box(col, row)
            if min_distance_to_box_km(lat, lon, lat_min, lat_max, lon_min, lon_max) <= radius:
                cover.add(_cell_name(col, row))
```

A cell is in the cover if the minimum distance from the centre to the cell's rectangle is at most the radius. That function is section 7. The docstring's claim, "the cover has no false negatives and almost no spare cells", rests on it being exact.

There is a size limit. `src/hazards/common/geohash.py`:

```python
# Refuse to enumerate covers bigger than this. The largest circle the event
# model allows (1,000 km) needs about 4,300 cells at the equator and about
# 8,500 at 60 degrees north. Centred on a pole it reaches every longitude and
# needs about 53,000, the largest cover of any valid circle. A circle beyond
# the cap means a corrupt radius. A polygon has no size limit of its own, so
# a very large real one could reach the cap (GAP-18).
MAX_COVER_CELLS = 60_000
```

A cover larger than that raises `CoverTooLargeError`. The function checks twice. Before the exact test it counts the candidates, and refuses if there are more than four times the limit:

```python
    if (row_hi - row_lo + 1) * len(cols) > MAX_COVER_CELLS * 4:
        raise CoverTooLargeError(f"circle of {radius_km} km at ({lat}, {lon}) is too large")
```

And during the exact test it stops as soon as the cover itself passes `MAX_COVER_CELLS`. The first check turns away an absurd circle before more than 240,000 candidates are tested one by one; the second is the limit itself.

Note what the comment promises and what it does not. A circle's size is bounded, because the event record refuses a radius above 1,000 km, so for circles the limit can only be reached by a corrupt radius. A polygon has no such bound: the record accepts any outline, so a real footprint drawn large enough would reach the limit and be treated as corrupt. That is GAP-18 in `docs/PROGRESS.md`, and section 9 shows how the polygon cover applies the limit.

The numbers in the comment can be checked. For a circle of 1,000 km the function returns 4,276 cells at the equator, 8,514 at latitude 60, and 53,248 centred on either pole. The same circle needs more cells further north because the cells are narrower there. At a pole it needs the most of all: the circle contains the pole, so every one of the 1,024 columns is a candidate (section 8), and the 52 rows nearest the pole are covered all the way round, 52 times 1,024 cells.

**Until commit `abb55c5` the limit was 50,000.** The comment then stopped at 60 degrees north, and nobody had asked what the largest valid event needs at a pole. The answer, 53,248, is above 50,000, so a 1,000 km circle centred on a pole raised `CoverTooLargeError`: the largest event the record accepts as valid was treated as corrupt. In the matcher that error is raised by `affected_cells`, so the event would have failed on every attempt, gone to the dead-letter queue after three, and alerted nobody. A radius of 1,000 km needs a magnitude of about 9.8 (below), so this was never a likely event, but the limit's own comment promised that only a corrupt event could pass it, and that was not true. (The comment at `4e9201b`, quoted above, makes that promise for circles only.) It is BUG-018 in [chapter 08](08-bugs-and-known-gaps.md). `abb55c5` raised the limit to 60,000 and added a test that asks the question for the whole Earth, `test_the_largest_valid_event_can_be_covered_anywhere_on_earth` in `tests/unit/test_geo.py`:

```python
def test_the_largest_valid_event_can_be_covered_anywhere_on_earth() -> None:
    """A 1,000 km circle is the largest an event may carry. Centred on a pole
    it reaches every longitude, which is the biggest cover there is."""
    from hazards.common.models import ROUNDING_SLACK_KM

    sizes = {
        lat: len(geohash.cells_covering_circle(lat, 0.0, 1000.0 + ROUNDING_SLACK_KM))
        for lat in (0.0, 60.0, 85.0, 90.0, -90.0)
    }
    assert max(sizes.values()) <= geohash.MAX_COVER_CELLS
    assert sizes[90.0] == sizes[-90.0] > sizes[60.0] > sizes[0.0]
    with pytest.raises(geohash.CoverTooLargeError):
        geohash.cells_covering_circle(90.0, 0.0, 1300.0)
```

It covers the circle at 1,000 km plus the rounding slack of section 11, because that is the radius `affected_cells` really asks for. The sizes it gets are 4,288 at the equator, 8,522 at latitude 60, 48,704 at latitude 85 (a little under the old limit) and 53,248 at each pole. The first assertion is the fix: even the largest fits. The second pins the order, so the pole is known to be the worst case. The last line checks the limit still does its job: a 1,300 km circle at the pole, larger than any valid event, is refused.

The 1,000 km ceiling is on the event record (`radius_km` in `NormalizedHazardEvent` may not exceed it), and the earthquake formula of chapter 01 is capped to match. `src/hazards/common/config.py`, function `quake_radius_km`:

```python
    radius = max(QUAKE_MIN_RADIUS_KM, 10.0 ** (0.43 * min(magnitude, 12.0) - 1.2))
    return float(min(QUAKE_MAX_RADIUS_KM, radius))
```

Uncapped, the formula passes 1,000 km at about magnitude 9.8. Before commit `047aa1a` there was no cap, so an earthquake that large, or a wrong magnitude in the feed, would have produced a radius the record refuses, and the event would have been rejected as malformed and alerted nobody. `test_the_quake_radius_never_exceeds_what_an_event_may_carry` in `tests/unit/test_geo.py` pins 767.36 km for magnitude 9.5 and exactly 1,000 km for 9.9.

Two property tests guard the function (section 12 explains the kind). `test_circle_cover_has_no_false_negatives` picks a random centre, a radius up to 800 km and a random point inside the circle, and checks the point's cell is in the cover. `test_circle_cover_is_tight` checks the other direction: every covered cell is within the radius. `test_circle_cover_sizes_are_plausible` pins examples: radius 0 at Karachi gives exactly `{"tkrt"}`, and 300 km around (36.47, 70.75) gives between 400 and 620 cells. The function returns 510.

### 6.4 What goes wrong without it

Two tempting shortcuts, both measured on the Karachi example.

Take every cell in the bounding box: 30 cells, of which 20 are useless. That is safe, and it wastes queries. On a 300 km circle the waste is hundreds of cells.

Take every cell whose centre is within the radius: only `tkrt`, `tkrs` and `tkrw` have their centres within 30 km (4.0, 18.5 and 21.3 km). The other seven cells of the cover would be dropped, although each has points inside the circle. `tkrv` begins 14 km from the centre of the circle. A subscriber there, 15 km from the earthquake, would get nothing.

The size limit can fail in both directions too. Without one, a corrupt area could have the matcher test all of the planet's 1,048,576 cells for one event. Set below the largest valid cover, as it was until `abb55c5`, it turns a real event into an error, and an error in the cover alerts nobody at all.

## 7. The exact distance from a point to a cell (CON-026)

### 7.1 The idea

A cell is a rectangle in degrees. Its left and right edges are pieces of meridians. Its top and bottom edges are pieces of lines of latitude (parallels). The question is: what is the nearest point of that rectangle to a given point P?

Case one: P's longitude lies within the cell's longitude range. Then the nearest point is straight north or south of P, on P's own meridian, and the distance is the latitude gap times 111.195 km (or zero if P is inside the cell).

Case two: P is to the east or west of the cell. The argument is in the docstring of `min_distance_to_box_km`, and it has three steps:

1. Walk along a parallel away from P's longitude, and you only get farther from P. (The spherical law of cosines gives the distance to a point at latitude phi2 as `cos d = sin(phi1) sin(phi2) + cos(phi1) cos(phi2) cos(dlam)`. With the latitudes fixed, a larger longitude difference makes `cos(dlam)` smaller, so `d` larger.)
2. So on the top edge and on the bottom edge, the nearest point is the end nearest in longitude: a corner.
3. The corners belong to the left and right edges. So the nearest point of the whole rectangle is on one of the two meridian edges.

That leaves the distance from P to a piece of a meridian. A meridian is a great circle, and the nearest point of a great circle to P (the foot of the perpendicular) has a closed form. Its latitude is:

```text
tan(foot_lat) = tan(lat_P) / cos(dlam)
```

where `dlam` is the longitude difference between P and the meridian. If the foot lies within the edge, the distance is `R * asin(|sin(dlam)| * cos(lat_P))`. If it lies above or below the edge, the nearest point is the nearer end of the edge.

Here is the surprise. `cos(dlam)` is less than 1, so `tan(foot_lat)` is larger than `tan(lat_P)`: **the foot is always nearer the pole than P is**. The nearest point of a meridian to you is not the point at your own latitude. Great circles bow towards the pole, which is also why long flights do.

### 7.2 Why it matters here

There is an obvious shortcut for the nearest point of a rectangle: clamp. Take P's latitude, pushed into the cell's latitude range, and P's longitude, pushed into the cell's longitude range, and measure to that point. On a flat map that is exact. On a sphere it is wrong in case two, because it picks the point of the edge at P's own latitude, and the true nearest point is poleward of it. The clamp can only overstate the distance, never understate it. An overstated distance is the dangerous direction: it removes cells from the cover.

A real example. P is Karachi (24.86, 67.01). The cell is `ts3v`, in the same row, eight columns east: latitude 24.78515625 to 24.9609375, longitude 69.9609375 to 70.3125.

```text
dlam = 69.9609375 - 67.01 = 2.9509375 degrees

Clamp:   nearest point taken as (24.86, 69.9609375)
         haversine distance              = 297.719 km

Exact:   tan(24.86) / cos(2.9509375)     = 0.463336 / 0.998674
         foot_lat                        = 24.889 degrees (inside the edge)
         sin(2.9509375) * cos(24.86)     = 0.051481 * 0.907338 = 0.046710
         asin(0.046710)                  = 0.046727 radians
         0.046727 * 6371.0088            = 297.701 km
```

The clamp is 17 metres too long. For a circle of radius 297.71 km around Karachi, the clamp says the cell is outside and the truth is that a strip of it is inside. The error is small, tens of metres at these distances, and that is exactly what makes it hard to notice. The rule in section 6 has no tolerance in it.

### 7.3 How this project does it

`src/hazards/common/haversine.py`, function `min_distance_to_box_km`:

```python
    width = lon_max - lon_min
    offset = (lon - lon_min) % 360.0
    if offset <= width:
        if lat < lat_min:
            return (lat_min - lat) * KM_PER_DEGREE_LAT
        if lat > lat_max:
            return (lat - lat_max) * KM_PER_DEGREE_LAT
        return 0.0
    return min(
        _distance_to_meridian_segment_km(lat, lon, lon_min, lat_min, lat_max),
        _distance_to_meridian_segment_km(lat, lon, lon_max, lat_min, lat_max),
    )
```

`offset` is how far east of the cell's left edge P is, wrapped into 0 to 360. If that is within the cell's width, it is case one. Otherwise it is case two: the smaller of the distances to the two meridian edges.

The edge distance, same file, function `_distance_to_meridian_segment_km`:

```python
    dlam = math.radians(_lon_delta(lon, edge_lon))
    phi = math.radians(lat)
    if abs(dlam) < math.pi / 2.0:
        foot_lat = math.degrees(math.atan2(math.sin(phi), math.cos(phi) * math.cos(dlam)))
        if lat_min <= foot_lat <= lat_max:
            cross = abs(math.sin(dlam)) * math.cos(phi)
            return EARTH_RADIUS_KM * math.asin(min(1.0, cross))
    return min(
        haversine_km(lat, lon, lat_min, edge_lon),
        haversine_km(lat, lon, lat_max, edge_lon),
    )
```

`atan2(sin(phi), cos(phi) * cos(dlam))` is the foot's latitude, the formula of 7.1 written so that it cannot divide by zero. If the foot is on the edge, the perpendicular distance is returned. In every other case (the foot is off the edge, or the meridian is more than a quarter of the way round the globe) the answer is the nearer of the edge's two ends.

Two property tests in `tests/unit/test_geo.py` pin the function from both sides. `test_box_distance_is_a_lower_bound` picks a random point inside a random cell and checks that it is not closer than the reported minimum, to within one millimetre (`1e-6` km). `test_box_distance_is_reached_on_the_boundary` walks 401 points along each of the four edges and checks that the closest of them is within 50 metres of the reported minimum. The first says the function never overstates. The second says it does not understate either.

### 7.4 What goes wrong without it

With the clamp, the first of those tests fails: in the `ts3v` example, the point of the cell at latitude 24.889 on its west edge is 17 metres closer than the clamp's "minimum". In production the effect would be a cover that drops, now and then, a cell whose nearest strip lies a few tens of metres inside a circle. Nobody would see it happen. A subscriber in that strip would not be alerted, and no log line would say why.

## 8. The antimeridian and the poles (CON-027)

### 8.1 The idea

Longitude 180 and longitude -180 are the same line, the antimeridian, on the far side of the world from Greenwich. Numbers jump there: a point at 179.95 and a point at -179.9 look 359.85 degrees apart and are in fact 0.15 degrees apart, 16.7 km at the equator.

No geohash cell crosses that line, because the grid's outer edges are at -180 and 180. A circle can cross it.

At a pole every line of longitude meets. Cells in the top row are slivers, 19.55 km tall and narrowing to nothing. A circle that contains a pole touches every longitude.

### 8.2 Why it matters here

Feeds are global. USGS reports earthquakes everywhere, and a subscriber may choose any place. The cover has to be right in the awkward places as well as in Pakistan.

### 8.3 How this project does it

Three pieces handle the wrap.

Columns are counted round the globe. `src/hazards/common/geohash.py`, function `cells_covering_circle`:

```python
            cols = [(col_centre + k) % _GH4_LON_CELLS for k in range(-half, half + 1)]
```

`% 1024` wraps the column number: column 1024 is column 0. Candidates east of column 1023 continue at the western edge of the map.

The distance to a cell is measured the short way round. `offset = (lon - lon_min) % 360.0` in `min_distance_to_box_km` (section 7), and in `src/hazards/common/haversine.py`:

```python
def _lon_delta(lon_a: float, lon_b: float) -> float:
    """Signed shortest difference lon_a - lon_b in degrees, in [-180, 180)."""
    return (lon_a - lon_b + 180.0) % 360.0 - 180.0
```

`_lon_delta(-179.9, 179.95)` is 0.15, not -359.85. (`haversine_km` needs no such care: it uses the sine of half the difference, squared, which is the same for 0.15 and for -359.85.)

For the poles, the cover gives up on a longitude range and takes every column:

```python
    reaches_pole = abs(lat) + dlat >= 90.0
    if reaches_pole or cos_lat <= 0.0 or angular >= math.pi / 2.0 or math.sin(angular) >= cos_lat:
        cols: Sequence[int] = range(_GH4_LON_CELLS)
```

The exact test of section 7 then decides cell by cell, as everywhere else.

`test_circle_cover_wraps_the_antimeridian_and_the_pole` pins both. A 50 km circle at (0.0, 179.95) must contain the cell of (0.0, 179.95), which is `xbpb`, and the cell of (0.0, -179.9), which is `8000`. The function returns 20 cells, on both sides of the line. A 50 km circle at (89.9, 0.0) must contain cells at five longitudes right round the pole. That cover has 3,204 cells, because near the pole every row has 1,024 slivers.

Polygons are different: the polygon cover does not wrap. Its docstring says "Polygons that cross the antimeridian must be split at 180 degrees first, as RFC 7946 section 3.1.9 requires", and a position outside -180 to 180 is refused (`test_geometry_rejects_malformed_input` feeds it a longitude of 200).

The exact poles are tested too. The random tests draw latitudes from -90 to 90, both ends included, and `test_circles_at_the_exact_poles_are_covered` puts a 30 km circle on each pole and checks that it contains the cell of the pole at longitude 0, the cell of the pole at longitude 180, and the cell of a point about 15 km from the pole at longitude -123.4. Each of those covers has 2,048 cells: the two rows nearest the pole, all the way round. The same rule makes a circle on a pole the largest cover of all, which is why the size limit of section 6 is set by a 1,000 km circle there. (Until commit `047aa1a` the random latitudes stopped at 89.9 on each side and no circle was tested on a pole itself. That gap was noticed while this section was being written.)

### 8.4 What goes wrong without it

Without the wrap, an earthquake at longitude 179.95 would alert people to its west and nobody 17 km to its east, because their cells have column numbers near 0 and the candidate list would stop at column 1023. Without the pole rule the longitude reach `asin(sin(angular) / cos_lat)` has no answer when the circle contains the pole (the fraction passes 1), and the function would crash on an event at a very high latitude.

## 9. Covering a polygon (CON-028)

### 9.1 The idea

Some hazard areas are not circles: a flood plain, a cyclone's wind field. GeoJSON describes such an area as a polygon: a list of rings, each ring a list of `[lon, lat]` positions whose last position repeats the first. The first ring is the outline. Any further rings are holes cut out of it. A MultiPolygon is a list of polygons.

A cell belongs to the cover if its rectangle touches the outline's area. There are three ways two shapes can touch, and the code tests all three:

1. a vertex of the ring lies inside the cell,
2. a corner of the cell lies inside the ring,
3. an edge of the ring crosses an edge of the cell.

Each is needed. A cell deep inside a large polygon has no vertex in it and no edge through it: only test 2 finds it. A polygon smaller than a cell has no cell corner inside it: only test 1 finds it. A long thin sliver can cross a cell with no vertex in the cell and no cell corner in the sliver: only test 3 finds it.

Holes are ignored when covering. A cell that lies wholly in a hole ends up in the cover although nobody in it is affected. That is a spare cell, which the rule of section 6 allows, and it keeps the cover from ever being too small.

### 9.2 Why it matters here

> **Docs and code differ.** The plan's feed table has GDACS events "intersecting subscriber polygon/radius". No feed delivers a polygon at this commit. The GDACS feed gives one point per event, so a radius per hazard type stands in for the footprint (decision D-07 in `docs/DECISIONS.md`). The polygon cover and the point-in-polygon test are written and tested, and the event model accepts a polygon, "so real footprints can be added without touching the matcher". Until then this code runs only in tests.

### 9.3 How this project does it

`src/hazards/common/geohash.py`, function `cells_covering_geometry`, for each polygon:

```python
        outer = polygon[0]
        lons = [pos[0] for pos in outer]
        lats = [pos[1] for pos in outer]
        col_lo = max(0, _col_of_lon(min(lons) - margin_deg) - 1)
        col_hi = min(_GH4_LON_CELLS - 1, _col_of_lon(max(lons) + margin_deg) + 1)
        row_lo = max(0, _row_of_lat(min(lats) - margin_deg) - 1)
        row_hi = min(_GH4_LAT_CELLS - 1, _row_of_lat(max(lats) + margin_deg) + 1)
```

`polygon[0]` is the outline, so the holes are never looked at. The candidates are the cells of the outline's bounding box plus one spare on every side. `margin_deg` is an optional extra width, 0 unless the caller asks for one. Section 11 says who asks and why. For now read it as 0.

The size limit of section 6 comes next, and it is applied differently from the circle's:

```python
        if (col_hi - col_lo + 1) * (row_hi - row_lo + 1) > MAX_COVER_CELLS:
            raise CoverTooLargeError("polygon is too large to cover with precision-4 cells")
```

The polygon is refused on the size of its bounding box alone, before any cell is tested, and against `MAX_COVER_CELLS` itself, where the circle allows four times as many candidates and then counts the real cover. A long thin polygon can therefore be refused although it touches few cells. Run on a sliver from (latitude 0, longitude 60) to a point 60 degrees north and 60 degrees east, 0.01 degrees (about a kilometre) wide at its thick end, the function returns a cover of 514 cells. The same sliver stretched to 60.5 degrees each way has a bounding box above 60,000 candidates and raises `CoverTooLargeError`, although it is only half a degree longer. This is GAP-18 in `docs/PROGRESS.md`: "A large polygon can exceed the cover limit (60,000 cells) and be treated as corrupt; the polygon cover also refuses on its bounding box alone, where the circle cover allows four times as many candidates. No feed sends polygons yet (D-07)." Its proposed remedy is to size the polygon limit from real footprints before GDACS footprints are used (GAP-09). An event whose cover is refused fails in the matcher on every attempt and alerts nobody, as section 6 described for the circle at the pole.

Each candidate is then tested by `_ring_touches_box`. The three tests of 9.1 are spread over two functions, and the comments name them. Test 2 is in `_ring_touches_box` itself:

```python
    """The ring's area and the box share at least one point."""
    corners = [(lon_min, lat_min), (lon_max, lat_min), (lon_max, lat_max), (lon_min, lat_max)]
    # A corner of the box inside the ring.
    if any(_point_in_ring(cx, cy, ring) for cx, cy in corners):
        return True
    return _ring_boundary_crosses_box(ring, lat_min, lat_max, lon_min, lon_max)
```

Tests 1 and 3 are in `_ring_boundary_crosses_box`, whose docstring is "The ring's outline (not its inside) has a point in the box":

```python
    # A vertex of the ring inside the box.
    for pos in ring:
        if lon_min <= pos[0] <= lon_max and lat_min <= pos[1] <= lat_max:
            return True
    # An edge of the ring crossing an edge of the box.
```

The split has a reason: tests 1 and 3 are about the outline alone, and section 11 needs that question on its own.

The geometry here is flat: positions are treated as points on a plane with longitude as x and latitude as y, and edges as straight lines. That is how GeoJSON defines a polygon's edges, so it is the correct reading and not an approximation.

`test_polygon_cover_includes_cells_wholly_inside_and_thin_slivers` in `tests/unit/test_geo.py` has one case for test 2 and one for test 3. A square from longitude 66 to 70 and latitude 24 to 28 must include the cell of (26.0, 68.0), deep inside, and must not include the cell of (30.0, 68.0). The function covers the square with 312 cells. A sliver from (60.0, 25.0) to (72.0, 25.001) and (72.0, 25.002), about a hundred metres wide at its thick end, must include the cell of (25.001, 66.0), which it only passes through. Its cover has 35 cells.

### 9.4 What goes wrong without it

Drop test 2 and the square loses its whole interior: only the cells along its border remain, and everyone in the middle of the flooded area is skipped. Drop test 3 and the sliver loses most of its length. Each failure is a false negative, and the two tests above exist to make each one loud.

## 10. Point in polygon, and why holes count here (CON-029)

### 10.1 The idea

To decide whether a point is inside a ring, draw a ray from the point due east and count how many edges of the ring it crosses. An odd count means inside, an even count outside. This is the even-odd rule.

By hand, with the polygon from the tests: a square with corners (0, 0), (10, 0), (10, 10), (0, 10), written as x (longitude) then y (latitude), and the point x = 2, y = 2.

| Edge | Does it span y = 2? | Where it crosses y = 2 | East of x = 2? |
|---|---|---|---|
| (0, 0) to (10, 0), bottom | no, both ends at y = 0 | | |
| (10, 0) to (10, 10), right | yes | x = 10 | yes: count 1 |
| (10, 10) to (0, 10), top | no, both ends at y = 10 | | |
| (0, 10) to (0, 0), left | yes | x = 0 | no, it is to the west |

One crossing. Odd. Inside.

The test polygon also has a hole, a smaller square from (4, 4) to (6, 6). The point (5, 5) is inside the outline (one crossing, at x = 10) and inside the hole, so it is not in the polygon.

The precise test honours holes and the cover does not. The cover answers "who might be affected", where too many is safe. The precise test answers "is this person affected", where a person in a hole (an island of high ground in a flood map, say) should not be alerted.

### 10.2 Why it matters here

For an event with a polygon, this is the test underneath the decision whether a subscriber gets a message. `affects` in `src/hazards/common/models.py` calls `geometry_near_point`, which applies this test to the subscriber's stored point and to the corners of a small box around it. The box is section 11. The test itself is this section.

### 10.3 How this project does it

`src/hazards/common/geohash.py`, function `_point_in_ring`, the counting part:

```python
        if (y1 > y) != (y2 > y):
            x_cross = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < x_cross:
                inside = not inside
```

`(y1 > y) != (y2 > y)` is true when one end of the edge is above the point and the other is not: the edge spans the point's latitude. `x_cross` is where it does so. If that is east of the point, `inside` flips. Flipping a true or false value once per crossing is the same as counting and asking if the count is odd.

Before counting, each edge is checked for the point lying on it, and such a point is inside at once. The docstring gives the reason: "Points on the boundary count as inside, so that the boundary can never fall between two tests."

`point_in_geometry` puts outline and holes together:

```python
    for polygon in _polygons_of(geometry):
        if _point_in_ring(lon, lat, polygon[0]) and not any(
            _strictly_inside_ring(lon, lat, hole) for hole in polygon[1:]
        ):
            return True
    return False
```

Inside the outline, and not strictly inside any hole. "Strictly" matters: `_strictly_inside_ring` returns false for a point on the hole's edge, because "the boundary of a hole still belongs to the polygon". Note the argument order: this function takes `(lat, lon)` and passes `(lon, lat)` on as x and y.

`test_point_in_geometry_honours_holes_and_multipolygons` checks all of it on the square with the hole: (2, 2) is in, (5, 5) is out, the rim of the hole (4.0, 5.0) is in, the outer boundary (0.0, 5.0) is in, and (11.0, 5.0) is out. Its last line checks the other half of the bargain: the cell of (5.0, 5.0), the middle of the hole, is in the cover.

### 10.4 What goes wrong without it

If boundary points were left to the crossing count, a point exactly on an edge could come out inside or outside depending on rounding in `x_cross`. A subscriber whose rounded coordinates fall on the boundary of a flood polygon would be alerted on some events and not on others, for no reason anyone could reconstruct. If the precise test ignored holes, as the cover does, people on the high ground the polygon was drawn to exclude would be told they are in the flood.

## 11. The rounding slack: privacy must never remove an alert (CON-030)

### 11.1 The idea

INV-7 says a subscriber's coordinates are rounded to 0.01 degrees before they are stored, so the database never holds anyone's exact position. Rounding to 0.01 moves a coordinate by at most 0.005 degrees. On the ground:

```text
north-south: 0.005 * 111.195 km               = 0.556 km
east-west:   0.005 * 111.195 km at the equator = 0.556 km
both at once: sqrt(0.556^2 + 0.556^2)          = 0.786 km
```

So the stored point can be up to 0.786 km from the true one (less away from the equator, where the east-west part shrinks).

Now the conflict. A person truly inside a 30 km circle can be stored outside it. A real case from the earthquake of chapter 01, epicentre (36.4738, 70.7455): a subscriber at (36.254988, 70.554942) is 29.72 km away. Their stored position is (36.25, 70.55), which is 30.43 km away. Measured from the stored position, they are outside.

The fix is to widen every area by an allowance at least as large as the worst rounding error. Then rounding can add someone at the very edge. It can never remove someone.

The same conflict exists for a polygon. Take a rectangle whose east edge is at longitude 70.007. A subscriber at (26.0, 70.006) is inside it. Their stored position is (26.0, 70.01), which is outside, by 0.003 degrees (about 300 metres there).

### 11.2 Why it matters here

Two invariants meet here. INV-7 (privacy) changes the data, and the purpose of the system (alert the people inside the area) must survive the change. The system chooses to err outward: a person up to 0.8 km outside the nominal circle, or up to 0.005 degrees outside a polygon, may get an alert.

### 11.3 How this project does it

There are two allowances, one for each kind of area. `src/hazards/common/models.py`:

```python
# Stored coordinates are rounded to 0.01 degrees for privacy (INV-7), which
# can move a subscriber by up to 0.79 km (half a step on both axes at the
# equator). Every circle is widened by this much, so rounding can add an alert
# at the very edge of a circle but never remove one.
ROUNDING_SLACK_KM = 0.8
# The same allowance for polygons, in degrees: half a rounding step on each
# axis. The place a subscriber really chose is within this of the stored one.
ROUNDING_MARGIN_DEG = 0.005
```

**Circles.** The slack is applied in both stages, and it has to be. In the cover (`affected_cells`, quoted in section 5) the circle is covered at `self.radius_km + ROUNDING_SLACK_KM`. In the precise test, the last line of `affects`:

```python
        return self.distance_km(lat, lon) <= self.radius_km + ROUNDING_SLACK_KM
```

If only the precise test were widened, a subscriber stored 30.4 km away could sit in a cell the 30 km cover never listed, and the precise test would never be run on them. For the chapter 01 earthquake the cover has 11 cells at 30 km and 13 at 30.8 km.

The size of the slack is itself tested, and so is the claim that rounding moves a coordinate by at most 0.005 degrees, which the polygon margin relies on. `tests/invariants/test_privacy.py`, function `test_t_priv_1_rounding_keeps_two_decimals_and_moves_less_than_800_m`, takes random coordinates, rounds them, and ends with:

```python
    # The matcher widens every circle by this slack, so rounding can never
    # take a subscriber out of an alert.
    assert haversine_km(lat, lon, lat_r, lon_r) <= ROUNDING_SLACK_KM
```

**Polygons.** A circle is measured in kilometres, so its allowance is a distance. A polygon is drawn in degrees (section 9), and rounding is done in degrees, so here the allowance can be exact. The place the subscriber really chose lies somewhere in a square around the stored point, 0.005 degrees to each side. The question becomes: does any part of that square lie inside the polygon? `affects` asks it:

```python
        if self.polygon is not None:
            return geohash.geometry_near_point(lat, lon, self.polygon, ROUNDING_MARGIN_DEG)
```

`src/hazards/common/geohash.py`, function `geometry_near_point`:

```python
    lat_min, lat_max = lat - margin_deg, lat + margin_deg
    lon_min, lon_max = lon - margin_deg, lon + margin_deg
    if point_in_geometry(lat, lon, geometry):
        return True
    if any(
        point_in_geometry(corner_lat, corner_lon, geometry)
        for corner_lat in (max(-90.0, lat_min), min(90.0, lat_max))
        for corner_lon in (max(-180.0, lon_min), min(180.0, lon_max))
    ):
        return True
    return any(
        _ring_boundary_crosses_box(ring, lat_min, lat_max, lon_min, lon_max)
        for polygon in _polygons_of(geometry)
        for ring in polygon
    )
```

Three checks. Is the stored point itself in the polygon (the test of section 10, holes honoured)? Is any corner of the square? Does the outline of any ring, the outer one or a hole, pass through the square? The third check is why `_ring_boundary_crosses_box` was split out in section 9. Together they are complete: if no outline passes through the square, the square is all on one side of every outline, so its centre speaks for the whole of it. If an outline does pass through, the square contains points of the outline, and an outline belongs to the polygon (section 10). The docstring puts the intent in one line: "the subscriber may be inside it, and may is enough to alert". It also keeps the hole rule: "a box wholly inside a hole is outside".

For the rectangle of 11.1: the stored point (26.0, 70.01) fails the plain test and passes this one, because the edge at 70.007 runs through its square. A point stored at (26.0, 70.02) fails both.

The cover is widened to match, for the same reason as with circles. `affected_cells` calls `cells_covering_geometry(self.polygon, ROUNDING_MARGIN_DEG)`, and inside it each cell's rectangle is grown by the margin on every side before it is tested against the outline:

```python
                if _ring_touches_box(
                    outer,
                    lat_min - margin_deg,
                    lat_max + margin_deg,
                    lon_min - margin_deg,
                    lon_max + margin_deg,
                ):
                    cover.add(_cell_name(col, row))
```

A cell that the polygon stops 0.003 degrees short of is now in the cover, so a subscriber stored there is read and tested.

Two tests in `tests/unit/test_geo.py` hold the polygon allowance. `test_a_subscriber_inside_a_polygon_is_still_matched_after_rounding` is a property test (section 12): a random triangle, a random true position inside it, the position rounded as the database would round it, and then both stages must still say yes: the stored point's cell is in `affected_cells()`, and `affects` is true. `test_the_rounding_margin_does_not_reach_into_a_hole_or_far_outside` checks the allowance is no wider than intended, on the square with the hole from section 10: 0.004 degrees outside the edge is near, 0.006 is not; the middle of the hole is not; 0.004 degrees inside the hole's rim is near, 0.006 is not.

**How this was found.** At commit `1f9b81d` only circles had an allowance. The polygon branch of `affects` called `point_in_geometry` on the stored point and nothing else, and the polygon cover had no margin. The subscriber of 11.1 at (26.0, 70.006) would have been missed. Nobody had noticed, because no feed sends a polygon yet (section 9) and the existing tests used exact positions. It was noticed while this section was being written, when the claim that rounding never removes an alert was checked against each of the three branches of `affects`. Commit `047aa1a` added the margin and the two tests. It is BUG-013 in [chapter 08](08-bugs-and-known-gaps.md).

**The third kind of area has no allowance, on purpose.** For events that list cells (weather and river floods), `affects` is `cell in self.cells`, and a subscriber's cell is the cell of their rounded position (section 5). Someone within 0.005 degrees of a cell edge can therefore be filed under the neighbouring cell, and will get that cell's heat, rain and flood alerts and not those of the cell their true position is in. This is unchanged at `4e9201b` and accepted. The reasoning: a weather or flood alert is a statement about a whole cell of some 39 by 20 km, made from a forecast at one point in it, so half a kilometre either side of a cell edge neither cell's forecast is the better one. And nobody is left without a cell: the subscriber is always filed under exactly one, and a cell with a subscriber is always polled.

### 11.4 What goes wrong without it

The subscriber in 11.1 gets no earthquake alert, and the cause is a privacy feature they were never told could cost them one. With the slack, they are tested at 30.43 km against a limit of 30.8 km and are alerted. The Gate B replay places its test subscribers at 29 km (must be alerted) and 33 km (must not), on either side of the widened limit.

The polygon case shows how such a gap survives. The comment above `ROUNDING_SLACK_KM` was accurate: it promised this for circles, and circles were the only shape any feed sent. The polygon code was written for later and tested for geometry, and nobody had asked the rounding question of it. What closes the gap for good is the property test, which states the rule (inside before rounding means matched after rounding) and runs it through the same two functions the matcher calls.

## 12. Property-based testing with hypothesis (CON-031)

### 12.1 The idea

An ordinary test checks one example: this input gives that output. It can only catch the mistakes its author thought of. A property-based test states a rule that must hold for every input, and a library generates the inputs. The library here is `hypothesis`.

The rule of section 6 is a natural property: for any centre, any radius, and any point inside the circle, the point's cell is in the cover. Nobody can write that as a list of examples.

Hypothesis does two things a random number generator would not. It deliberately tries awkward values: zero, the ends of each range, numbers very close to zero, very large ones. And when it finds a failing input it tries to reduce it to a simpler one that still fails, and reports that.

### 12.2 Why it matters here

The plan's task P1-01 is done when "property tests prove zero false negatives for points inside radius/polygon". Everything in sections 6 to 9 is geometry with edges and special cases (cell boundaries, the antimeridian, the poles), which is where hand-picked examples miss things.

### 12.3 How this project does it

`tests/unit/test_geo.py`, function `test_circle_cover_has_no_false_negatives`:

```python
@given(lats, lons, st.floats(0.0, 800.0), st.floats(0, 360), st.floats(0, 1))
def test_circle_cover_has_no_false_negatives(
    lat: float, lon: float, radius: float, bearing: float, fraction: float
) -> None:
    """INV: any point within the radius lies in a covered cell."""
    cover = geohash.cells_covering_circle(lat, lon, radius)
    point = destination(lat, lon, bearing, radius * fraction)
    # Rounding in the destination formula can land a hair outside the range.
    point_lat = max(-90.0, min(90.0, point[0]))
    assert geohash.encode(point_lat, point[1]) in cover
```

`@given(...)` lists what to generate: a latitude, a longitude, a radius from 0 to 800 km, a compass bearing, and a fraction from 0 to 1. The test needs a point that is certainly inside the circle, and it makes one with `destination` from `tests/support.py`: the point reached from a start after a given distance on a given bearing. Travelling `radius * fraction` km from the centre lands inside the circle by construction. Then the one assertion: that point's cell is in the cover.

`destination` is the reverse of haversine, and it is tested against it: `test_destination_is_at_the_asked_distance` checks that the point it returns is at the asked distance, to within a millimetre.

The polygon version, `test_polygon_cover_has_no_false_negatives`, builds a random triangle, picks a random point inside it, and makes the same assertion.

How many inputs: `tests/conftest.py` sets `max_examples=200` for every property test. `tests/unit/test_geo.py` has nine of them, and their latitudes run from -90 to 90, the poles included.

One honest word on "prove". Two hundred random inputs per run are strong evidence and are not a mathematical proof. The argument that the cover is right is the reasoning in section 7. The property tests are what checks that the code matches the reasoning.

### 12.4 What goes wrong without it

The next section is the answer: a bug that no example in the test file would have found, on an input no person would have typed.

## 13. The boundary bug: one way to find a cell (CON-032)

### 13.1 The idea

This is BUG-001 in [chapter 08](08-bugs-and-known-gaps.md). The lesson is general: if two pieces of code answer the same question by different arithmetic, they will disagree somewhere, and floating-point numbers make "somewhere" real.

The question was "which column is this longitude in". The encoder answers it by ten halvings (section 3). The cover needs the same answer as a number, and there is a formula that looks equivalent:

```text
column = floor((lon + 180) / 0.3515625)
```

For Karachi it gives floor(702.6) = 702, the right answer. It gives the right answer almost everywhere.

A property test over random triangles (today's `test_polygon_cover_has_no_false_negatives`) produced a triangle with a vertex at longitude `-3.3644315676664387e-129`. That is a negative number with 128 zeros after the decimal point before its first digit: a point west of the Greenwich line by far less than the width of an atom. Work both methods by hand:

```text
Formula:  -3.36e-129 + 180.0  =  180.0 exactly
          (a floating-point number holds about 16 significant digits;
           the tiny part is lost in the addition)
          180.0 / 0.3515625   =  512
          column 512: longitude 0 to 0.3515625, east of Greenwich

Encoder:  step 1, midpoint 0.0: is -3.36e-129 >= 0.0?  No.
          The point goes to the western half, and stays at its top
          through the other nine steps.
          column 511: longitude -0.3515625 to 0, west of Greenwich
```

The formula put the vertex in column 512. The encoder put the point in column 511. At latitude 10 those are the cells `s1b0` and `eczb`. A cover built from the formula's column did not contain the cell the encoder names for the point, and that is a false negative: a subscriber filed under `eczb` at that spot would not be found.

### 13.2 Why it matters here

The chance of a real coordinate being that number is nil. The bug still mattered, for two reasons. The same rounding happens to any value a hair below any of the 1,023 column boundaries or 1,023 row boundaries, not only at zero. And the rule "no false negatives" was supposed to be unconditional. A cover that is right except in rare cases is a cover nobody can reason about.

### 13.3 How this project does it

The fix is to stop having two methods. `src/hazards/common/geohash.py`:

```python
def _bisect_index(value: float, low: float, high: float) -> int:
    """Index of the cell holding a value, found by the same ten halvings that
    ``encode`` uses. Computing it as floor((value - low) / span) instead looks
    equivalent but is not: for a value a hair below a cell boundary the
    addition rounds up and names the neighbouring cell, and a cover built on
    that would miss the cell the encoder puts the point in."""
    index = 0
    for _ in range(10):
        mid = (low + high) / 2.0
        if value >= mid:
            index = (index << 1) | 1
            low = mid
        else:
            index <<= 1
            high = mid
    return index
```

It is the encoder's loop for one axis, with the same comparison (`>=`) against the same midpoints, computed the same way. Whatever the encoder decides about a value, this decides too, because it is the same sequence of operations. `_col_of_lon` and `_row_of_lat` call it, and both covers use those two functions for every index they compute.

The current code has a second defence as well: both covers take one spare row and column of candidates on each side (sections 6 and 9), and let the exact test decide.

The repository does not keep the failing run. What survives is this docstring and the fix. The property test that found the input still runs on every `make check`.

### 13.4 What goes wrong without it

With the formula, the cover and the encoder disagree at cell boundaries, in the direction that loses people. It would never show in a demonstration, and it could not be found by reading alert logs, because a missed alert leaves no log line. It was found because the test asked a library to try inputs nobody would think of.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-020 | Latitude and longitude, and the shrinking degree of longitude | [Section 1](#1-latitude-and-longitude-con-020) |
| CON-021 | Great-circle distance and the haversine formula | [Section 2](#2-great-circle-distance-and-the-haversine-formula-con-021) |
| CON-022 | Geohash encoding by alternate halving | [Section 3](#3-a-geohash-names-a-rectangle-by-halving-the-world-con-022) |
| CON-023 | Base 32, precision, and the precision-4 grid of 1024 by 1024 cells | [Section 4](#4-base-32-precision-and-the-size-of-a-cell-con-023) |
| CON-024 | Subscribers filed under their cell: a query per cell, not a scan | [Section 5](#5-filing-subscribers-under-their-cell-con-024) |
| CON-025 | Covering a circle with cells, and the no false negatives rule | [Section 6](#6-covering-a-circle-and-the-no-false-negatives-rule-con-025) |
| CON-026 | Exact minimum distance from a point to a latitude/longitude box | [Section 7](#7-the-exact-distance-from-a-point-to-a-cell-con-026) |
| CON-027 | The antimeridian and the poles | [Section 8](#8-the-antimeridian-and-the-poles-con-027) |
| CON-028 | Covering a GeoJSON polygon, ignoring holes | [Section 9](#9-covering-a-polygon-con-028) |
| CON-029 | Point in polygon by the even-odd rule, honouring holes | [Section 10](#10-point-in-polygon-and-why-holes-count-here-con-029) |
| CON-030 | The rounding allowance: 0.8 km for circles, 0.005 degrees for polygons | [Section 11](#11-the-rounding-slack-privacy-must-never-remove-an-alert-con-030) |
| CON-031 | Property-based testing with hypothesis | [Section 12](#12-property-based-testing-with-hypothesis-con-031) |
| CON-032 | One method for the cell index (the boundary bug, BUG-001) | [Section 13](#13-the-boundary-bug-one-way-to-find-a-cell-con-032) |

## Check your understanding

1. Sukkur is at latitude 27.71, longitude 68.85. Without running anything, work out the first five bits of its geohash and the first character. (The test file gives the full answer, so you can check.)
2. Two towns are on the same line of latitude, 60 degrees north, one degree of longitude apart. Roughly how far apart are they, and why is the answer not 111 km?
3. A cover function returns 40 cells where 25 would do. Another returns 24 where 25 are needed. Which one may ship, and what does each mistake cost?
4. You are west of a cell, at a latitude inside its latitude range. Is the nearest point of the cell at your own latitude? Which way is it from there, and what does getting this wrong do to a cover?
5. The polygon cover ignores holes and the point-in-polygon test honours them. Explain why both choices are right.
6. The rounding allowance (`ROUNDING_SLACK_KM` for a circle, `ROUNDING_MARGIN_DEG` for a polygon) is applied in `affected_cells` and again in `affects`. What breaks if it is applied only in `affects`? And which kind of event has no allowance at all?
7. Why does `floor((lon + 180) / 0.3515625)` give a different column from the encoder for a longitude of -3.36e-129, and what is the general rule the fix follows?
8. A property test passes 200 random examples. What has been shown, and what has not?

<details>
<summary>Answers</summary>

1. Step 1, longitude against 0: yes, 1. Step 2, latitude against 0: yes, 1. Step 3, longitude against 90: no, 0. Step 4, latitude against 45: no, 0. Step 5, longitude against 45: yes, 1. Bits `11001` = 25 = `t`. `test_encode_matches_published_vectors` in `tests/unit/test_geo.py` has Sukkur as `tsbv` (CON-022, CON-023, `encode` in `src/hazards/common/geohash.py`).
2. About 55.6 km. A degree of longitude is 111.195 km times the cosine of the latitude, and cos(60) is 0.5, because the lines of longitude converge towards the poles (CON-020).
3. The one with 40. Fifteen spare cells cost fifteen small queries whose subscribers the precise test then rejects. One missing cell means the people in it are never tested and get no alert. That is the no false negatives rule in the module docstring of `src/hazards/common/geohash.py` (CON-025).
4. No. The nearest point of the cell's west edge is the foot of the perpendicular to that meridian, at `tan(foot_lat) = tan(lat) / cos(dlam)`, which is nearer the pole than you are (or the edge's poleward corner if the foot is beyond it). Clamping to your own latitude overstates the distance, and an overstated distance drops cells from a cover. `min_distance_to_box_km` and `_distance_to_meridian_segment_km` in `src/hazards/common/haversine.py` (CON-026).
5. The cover answers "which cells might hold an affected subscriber", where an extra cell is harmless and a missing one is not, so the simplest safe answer is the outline alone (`cells_covering_geometry` reads only `polygon[0]`). The precise test answers "is this person affected", where a person inside a hole is not, so `point_in_geometry` excludes points strictly inside a hole, and `geometry_near_point`, which `affects` calls, keeps that rule for the rounding box (CON-028, CON-029).
6. A subscriber whose rounded position is, say, 30.4 km from the centre of a 30 km circle can lie in a cell that the 30 km cover does not include. That cell is never queried, so the widened precise test never runs on them. For the Hindu Kush earthquake the cover grows from 11 to 13 cells with the slack. The same holds for a polygon: a subscriber stored up to 0.005 degrees outside it can be in a cell the polygon does not touch, which is why `cells_covering_geometry` takes the margin too. Events that list cells (weather and river floods) have no allowance: the subscriber is matched by the cell of their rounded position, and that is accepted (CON-030, `affected_cells` and `affects` in `src/hazards/common/models.py`).
7. The addition `lon + 180` loses the tiny negative part, because a floating-point number keeps about 16 significant digits, so the formula sees exactly 180 and answers column 512. The encoder's first comparison, `lon >= 0.0`, is false for any negative number however small, so it answers column 511. The fix, `_bisect_index` in `src/hazards/common/geohash.py`, computes the index by the same ten halvings as `encode`: one question, one method (CON-032, BUG-001).
8. It has been shown that the property held on 200 inputs chosen by a library that goes looking for awkward values, which is far more than a few hand-written examples would show. It has not been shown that the property holds for every input. The reasoning in the code (for example the docstring of `min_distance_to_box_km`) is the argument, and the tests check the code against it (CON-031, `tests/conftest.py` for the count).

</details>
