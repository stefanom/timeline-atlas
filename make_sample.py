#!/usr/bin/env python3
"""Write a Google Maps Timeline export for a person who does not exist.

    python3 make_sample.py [out.json] [--ios]

By default it writes sample/Timeline.json beside this file, in the format the
Google Maps app exports on Android. --ios writes the iPhone format instead
(sample/location-history.json by default).

The made-up traveller lived in Wellington, New Zealand, from 2016 to early 2019,
spent most of 2019 going around the world, then settled in Copenhagen, Denmark,
with weekends away and a few long trips every year. Every place, time and route
is drawn from the tables below with a fixed random seed, so the same life comes
out on every run. Nothing here is derived from anyone's real location history:
the only real-world facts are rough coordinates of city centres and airports,
and the points scattered around them are random (a few land in the water).
Standard library only.
"""
import datetime
import hashlib
import json
import math
import os
import random
import sys

SEED = 20160206
HERE = os.path.dirname(os.path.abspath(__file__))
EPOCH = datetime.date(1970, 1, 1)
DAY = 86400
START = datetime.date(2016, 2, 6)
END = datetime.date(2024, 12, 14)
NOTE = "Made-up data written by make_sample.py. This is not a real person's location history."

# ---------------------------------------------------------------- time zones
# zone: (standard, daylight) minutes from UTC, and the rule that switches between them
TZ = {
    'nz': (720, 780, 'nz'), 'au': (600, 660, 'au'), 'aq': (600, 600, None), 'fj': (720, 720, None),
    'jp': (540, 540, None), 'sg': (480, 480, None), 'th': (420, 420, None), 'np': (345, 345, None),
    'in': (330, 330, None), 'tr': (180, 180, None), 'ke': (180, 180, None), 'za': (120, 120, None),
    'ma': (60, 60, None), 'cet': (60, 120, 'eu'), 'eet': (120, 180, 'eu'), 'is': (0, 0, None),
    'ar': (-180, -180, None), 'cl': (-240, -180, 'cl'), 'pe': (-300, -300, None), 'cu': (-300, -240, 'us'),
    'us_e': (-300, -240, 'us'), 'us_c': (-360, -300, 'us'), 'us_m': (-420, -360, 'us'),
    'us_ak': (-540, -480, 'us'), 'hi': (-600, -600, None),
}
_tz_cache = {}


def sunday(year, month, nth):
    """The nth Sunday of a month; nth = -1 for the last one."""
    if nth > 0:
        d = datetime.date(year, month, 1)
        return d + datetime.timedelta(days=(6 - d.weekday()) % 7 + 7 * (nth - 1))
    d = datetime.date(year + (month == 12), month % 12 + 1, 1) - datetime.timedelta(days=1)
    return d - datetime.timedelta(days=(d.weekday() + 1) % 7)


def tz_offset(zone, t):
    """Minutes ahead of UTC in a zone at epoch second t. Daylight time switches at midnight, which is close enough."""
    std, dst, rule = TZ[zone]
    if rule is None:
        return std
    key = (zone, (t + std * 60) // DAY)
    if key not in _tz_cache:
        d = EPOCH + datetime.timedelta(days=key[1])
        y = d.year
        if rule == 'eu':
            on = sunday(y, 3, -1) <= d < sunday(y, 10, -1)
        elif rule == 'us':
            on = sunday(y, 3, 2) <= d < sunday(y, 11, 1)
        elif rule == 'nz':
            on = d >= sunday(y, 9, -1) or d < sunday(y, 4, 1)
        elif rule == 'au':
            on = d >= sunday(y, 10, 1) or d < sunday(y, 4, 1)
        else:                                   # cl
            on = d >= sunday(y, 9, 1) or d < sunday(y, 4, 1)
        _tz_cache[key] = dst if on else std
    return _tz_cache[key]


def stamp(t, zone):
    off = tz_offset(zone, t)
    d = datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=t + off * 60)
    return '%s.000%s%02d:%02d' % (d.strftime('%Y-%m-%dT%H:%M:%S'), '-' if off < 0 else '+', abs(off) // 60, abs(off) % 60)


def num(x):
    return ('%.7f' % x).rstrip('0').rstrip('.')


def deg(p):
    return '%s\u00b0, %s\u00b0' % (num(p[0]), num(p[1]))


def km(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(x))


# ---------------------------------------------------------------- the world
# key: (latitude, longitude of the centre, time zone, airport or None, 1 for a big city with trains and trams)
CITIES = {
    # New Zealand
    'wellington': (-41.2889, 174.7772, 'nz', (-41.3272, 174.8053), 1),
    'lower_hutt': (-41.2127, 174.9081, 'nz', None, 0), 'porirua': (-41.1339, 174.8406, 'nz', None, 0),
    'upper_hutt': (-41.1244, 175.0708, 'nz', None, 0), 'paraparaumu': (-40.9147, 175.0056, 'nz', None, 0),
    'martinborough': (-41.2183, 175.4597, 'nz', None, 0), 'masterton': (-40.9597, 175.6575, 'nz', None, 0),
    'auckland': (-36.8485, 174.7633, 'nz', (-37.0082, 174.7850), 1),
    'christchurch': (-43.5321, 172.6362, 'nz', (-43.4894, 172.5320), 1),
    'queenstown': (-45.0312, 168.6626, 'nz', (-45.0211, 168.7392), 0),
    'arrowtown': (-44.9380, 168.8320, 'nz', None, 0), 'wanaka': (-44.7000, 169.1320, 'nz', None, 0),
    'nelson': (-41.2706, 173.2840, 'nz', (-41.2983, 173.2211), 0),
    'rotorua': (-38.1368, 176.2497, 'nz', (-38.1092, 176.3172), 0),
    'napier': (-39.4928, 176.9120, 'nz', (-39.4658, 176.8700), 0), 'hastings': (-39.6381, 176.8492, 'nz', None, 0),
    'dunedin': (-45.8788, 170.5028, 'nz', (-45.9281, 170.1983), 0),
    'taupo': (-38.6857, 176.0702, 'nz', None, 0),
    # Australia and the Pacific
    'sydney': (-33.8688, 151.2093, 'au', (-33.9399, 151.1753), 1),
    'manly': (-33.7969, 151.2840, 'au', None, 0), 'katoomba': (-33.7120, 150.3120, 'au', None, 0),
    'melbourne': (-37.8136, 144.9631, 'au', (-37.6690, 144.8410), 1),
    'hobart': (-42.8821, 147.3272, 'au', (-42.8361, 147.5103), 0),
    'brisbane': (-27.4698, 153.0251, 'aq', (-27.3842, 153.1175), 1),
    'nadi': (-17.7765, 177.4356, 'fj', (-17.7554, 177.4434), 0), 'denarau': (-17.7720, 177.3800, 'fj', None, 0),
    'honolulu': (21.2793, -157.8292, 'hi', (21.3187, -157.9225), 1),
    'haleiwa': (21.5928, -158.1034, 'hi', None, 0), 'kailua': (21.4022, -157.7394, 'hi', None, 0),
    # Asia
    'tokyo': (35.6812, 139.7671, 'jp', (35.5494, 139.7798), 1),
    'kyoto': (35.0116, 135.7681, 'jp', None, 1), 'nara': (34.6851, 135.8048, 'jp', None, 0),
    'seoul': (37.5665, 126.9780, 'jp', (37.4602, 126.4407), 1),
    'singapore': (1.2903, 103.8520, 'sg', (1.3644, 103.9915), 1),
    'bangkok': (13.7563, 100.5018, 'th', (13.6900, 100.7501), 1),
    'chiang_mai': (18.7883, 98.9853, 'th', (18.7668, 98.9626), 0),
    'hanoi': (21.0285, 105.8542, 'th', (21.2187, 105.8042), 1),
    'da_nang': (16.0680, 108.2120, 'th', (16.0439, 108.1994), 0), 'hoi_an': (15.8801, 108.3380, 'th', None, 0),
    'siem_reap': (13.3618, 103.8590, 'th', (13.4107, 103.8128), 0),
    'kathmandu': (27.7172, 85.3240, 'np', (27.6966, 85.3591), 1), 'bhaktapur': (27.6710, 85.4298, 'np', None, 0),
    'pokhara': (28.2096, 83.9856, 'np', (28.2009, 83.9821), 0),
    'delhi': (28.6315, 77.2167, 'in', (28.5562, 77.1000), 1),
    'jaipur': (26.9124, 75.7873, 'in', (26.8242, 75.8122), 1),
    'istanbul': (41.0082, 28.9784, 'tr', (41.2753, 28.7519), 1),
    # Africa
    'nairobi': (-1.2864, 36.8172, 'ke', (-1.3192, 36.9278), 1),
    'cape_town': (-33.9249, 18.4241, 'za', (-33.9715, 18.6021), 1),
    'stellenbosch': (-33.9321, 18.8602, 'za', None, 0),
    'marrakech': (31.6295, -7.9811, 'ma', (31.6069, -8.0363), 1),
    # The Americas
    'buenos_aires': (-34.6037, -58.3816, 'ar', (-34.8222, -58.5358), 1),
    'tigre': (-34.4264, -58.5796, 'ar', None, 0), 'colonia': (-34.4720, -57.8440, 'ar', None, 0),
    'santiago': (-33.4372, -70.6506, 'cl', (-33.3930, -70.7858), 1),
    'valparaiso': (-33.0472, -71.6127, 'cl', None, 0),
    'lima': (-12.1211, -77.0297, 'pe', (-12.0219, -77.1143), 1),
    'cusco': (-13.5170, -71.9785, 'pe', (-13.5357, -71.9388), 0), 'ollantaytambo': (-13.2584, -72.2633, 'pe', None, 0),
    'bogota': (4.5981, -74.0760, 'pe', (4.7016, -74.1469), 1),
    'cartagena': (10.4236, -75.5253, 'pe', (10.4424, -75.5130), 0),
    'havana': (23.1367, -82.3589, 'cu', (22.9892, -82.4091), 1),
    'new_orleans': (29.9584, -90.0644, 'us_c', (29.9934, -90.2580), 1),
    'nashville': (36.1627, -86.7816, 'us_c', (36.1263, -86.6774), 1),
    'savannah': (32.0809, -81.0912, 'us_e', (32.1276, -81.2021), 0),
    'charleston': (32.7765, -79.9311, 'us_e', (32.8986, -80.0405), 0),
    'anchorage': (61.2181, -149.9003, 'us_ak', (61.1743, -149.9962), 0),
    'girdwood': (60.9426, -149.1663, 'us_ak', None, 0), 'seward': (60.1042, -149.4422, 'us_ak', None, 0),
    'santa_fe': (35.6870, -105.9378, 'us_m', (35.0402, -106.6090), 0), 'taos': (36.4072, -105.5731, 'us_m', None, 0),
    'austin': (30.2672, -97.7431, 'us_c', (30.1975, -97.6664), 1),
    # Europe
    'copenhagen': (55.6761, 12.5683, 'cet', (55.6180, 12.6508), 1),
    'malmo': (55.6050, 13.0038, 'cet', None, 0), 'lund': (55.7047, 13.1910, 'cet', None, 0),
    'roskilde': (55.6415, 12.0803, 'cet', None, 0), 'helsingor': (56.0361, 12.6136, 'cet', None, 0),
    'hillerod': (55.9267, 12.3091, 'cet', None, 0), 'dragor': (55.5930, 12.6720, 'cet', None, 0),
    'koge': (55.4580, 12.1821, 'cet', None, 0), 'lyngby': (55.7704, 12.5038, 'cet', None, 0),
    'aarhus': (56.1572, 10.2107, 'cet', None, 1), 'odense': (55.3959, 10.3883, 'cet', None, 0),
    'gothenburg': (57.7089, 11.9746, 'cet', None, 1),
    'stockholm': (59.3293, 18.0686, 'cet', (59.6498, 17.9238), 1), 'uppsala': (59.8586, 17.6389, 'cet', None, 0),
    'vilnius': (54.6872, 25.2797, 'eet', (54.6341, 25.2858), 1),
    'warsaw': (52.2297, 21.0122, 'cet', (52.1657, 20.9671), 1),
    'gdansk': (54.3520, 18.6466, 'cet', (54.3776, 18.4662), 1),
    'riga': (56.9496, 24.1052, 'eet', (56.9236, 23.9711), 1),
    'amsterdam': (52.3676, 4.9041, 'cet', (52.3105, 4.7683), 1),
    'haarlem': (52.3874, 4.6462, 'cet', None, 0), 'utrecht': (52.0907, 5.1214, 'cet', None, 0),
    'brussels': (50.8467, 4.3525, 'cet', (50.9014, 4.4844), 1), 'ghent': (51.0543, 3.7174, 'cet', None, 0),
    'prague': (50.0875, 14.4213, 'cet', (50.1008, 14.2600), 1),
    'vienna': (48.2082, 16.3738, 'cet', (48.1103, 16.5697), 1), 'bratislava': (48.1486, 17.1077, 'cet', None, 0),
    'budapest': (47.4979, 19.0402, 'cet', (47.4369, 19.2556), 1),
    'krakow': (50.0614, 19.9366, 'cet', (50.0777, 19.7848), 1),
    'ljubljana': (46.0514, 14.5060, 'cet', (46.2237, 14.4576), 0), 'bled': (46.3683, 14.1146, 'cet', None, 0),
    'dubrovnik': (42.6410, 18.1080, 'cet', (42.5614, 18.2682), 0),
    'athens': (37.9755, 23.7348, 'eet', (37.9364, 23.9445), 1), 'piraeus': (37.9420, 23.6465, 'eet', None, 0),
    'palma': (39.5696, 2.6502, 'cet', (39.5517, 2.7388), 1),
    'valencia': (39.4699, -0.3763, 'cet', (39.4893, -0.4816), 1),
    'seville': (37.3891, -5.9845, 'cet', (37.4180, -5.8931), 1),
    'reykjavik': (64.1466, -21.9426, 'is', (63.9850, -22.6056), 0),
    'selfoss': (63.9331, -20.9971, 'is', None, 0), 'vik': (63.4186, -19.0060, 'is', None, 0),
    'akureyri': (65.6835, -18.1002, 'is', None, 0),
}
# a day out from a city: (where, how to get there)
SIDE = {
    'sydney': [('manly', 'IN_FERRY'), ('katoomba', 'IN_TRAIN')], 'queenstown': [('arrowtown', 'IN_PASSENGER_VEHICLE'), ('wanaka', 'IN_PASSENGER_VEHICLE')],
    'napier': [('hastings', 'IN_PASSENGER_VEHICLE')], 'nadi': [('denarau', 'IN_BUS')], 'kyoto': [('nara', 'IN_TRAIN')],
    'honolulu': [('haleiwa', 'IN_PASSENGER_VEHICLE'), ('kailua', 'IN_BUS')], 'da_nang': [('hoi_an', 'IN_PASSENGER_VEHICLE')],
    'kathmandu': [('bhaktapur', 'IN_BUS')], 'cape_town': [('stellenbosch', 'IN_PASSENGER_VEHICLE')],
    'buenos_aires': [('tigre', 'IN_TRAIN'), ('colonia', 'IN_FERRY')], 'santiago': [('valparaiso', 'IN_BUS')],
    'cusco': [('ollantaytambo', 'IN_TRAIN')],
    'anchorage': [('girdwood', 'IN_PASSENGER_VEHICLE'), ('seward', 'IN_TRAIN')], 'santa_fe': [('taos', 'IN_PASSENGER_VEHICLE')],
    'stockholm': [('uppsala', 'IN_TRAIN')], 'amsterdam': [('haarlem', 'IN_TRAIN'), ('utrecht', 'IN_TRAIN')],
    'brussels': [('ghent', 'IN_TRAIN')], 'vienna': [('bratislava', 'IN_TRAIN')], 'ljubljana': [('bled', 'IN_BUS')],
    'athens': [('piraeus', 'IN_SUBWAY')],
    'reykjavik': [('selfoss', 'IN_PASSENGER_VEHICLE'), ('vik', 'IN_PASSENGER_VEHICLE')],
}
# between these, overland instead of by air
LAND = {
    ('tokyo', 'kyoto'): 'IN_TRAIN', ('vilnius', 'riga'): 'IN_BUS', ('kathmandu', 'pokhara'): 'IN_BUS',
    ('delhi', 'jaipur'): 'IN_TRAIN', ('seville', 'valencia'): 'IN_TRAIN', ('palma', 'valencia'): 'IN_FERRY',
    ('copenhagen', 'aarhus'): 'IN_TRAIN', ('copenhagen', 'odense'): 'IN_TRAIN', ('copenhagen', 'gothenburg'): 'IN_TRAIN',
    ('wellington', 'taupo'): 'IN_PASSENGER_VEHICLE', ('wellington', 'napier'): 'IN_PASSENGER_VEHICLE',
    ('wellington', 'martinborough'): 'IN_PASSENGER_VEHICLE', ('queenstown', 'dunedin'): 'IN_PASSENGER_VEHICLE',
    ('savannah', 'charleston'): 'IN_PASSENGER_VEHICLE', ('reykjavik', 'akureyri'): 'IN_PASSENGER_VEHICLE',
}
# the two places this person called home: neighbourhood centres to scatter everyday places around
HOMES = {
    'wellington': dict(
        home=(-41.3128, 174.7791), work=(-41.2841, 174.7755), commute='IN_BUS', ride=['IN_BUS', 'IN_BUS', 'IN_PASSENGER_VEHICLE'],
        anchors=[(-41.2865, 174.7762), (-41.2950, 174.7790), (-41.3135, 174.7800), (-41.2850, 174.7650), (-41.2760, 174.7770),
                 (-41.2850, 174.7380), (-41.3180, 174.7960), (-41.3000, 174.7740)],
        outings=[('lower_hutt', 'IN_PASSENGER_VEHICLE', 4), ('porirua', 'IN_PASSENGER_VEHICLE', 3), ('paraparaumu', 'IN_TRAIN', 2),
                 ('martinborough', 'IN_PASSENGER_VEHICLE', 2), ('upper_hutt', 'IN_TRAIN', 1), ('masterton', 'IN_PASSENGER_VEHICLE', 1)]),
    'copenhagen': dict(
        home=(55.6935, 12.5482), work=(55.6795, 12.5761), commute='CYCLING', ride=['CYCLING', 'CYCLING', 'IN_SUBWAY', 'IN_BUS'],
        anchors=[(55.6790, 12.5770), (55.6690, 12.5500), (55.6940, 12.5490), (55.7060, 12.5770), (55.6790, 12.5310),
                 (55.6610, 12.5800), (55.6730, 12.5940), (55.6610, 12.5140)],
        outings=[('malmo', 'IN_TRAIN', 4), ('roskilde', 'IN_TRAIN', 3), ('helsingor', 'IN_TRAIN', 3), ('dragor', 'CYCLING', 2),
                 ('lyngby', 'CYCLING', 2), ('lund', 'IN_TRAIN', 2), ('hillerod', 'IN_TRAIN', 1), ('koge', 'IN_TRAIN', 1)]),
}
ROUND_THE_WORLD = [
    ('sydney', 4), ('singapore', 6), ('bangkok', 9), ('chiang_mai', 14), ('hanoi', 9), ('da_nang', 10), ('siem_reap', 6),
    ('kathmandu', 12), ('pokhara', 11), ('delhi', 6), ('jaipur', 5), ('istanbul', 12), ('athens', 10), ('nairobi', 7),
    ('cape_town', 19), ('marrakech', 11), ('seville', 6), ('valencia', 11), ('buenos_aires', 16), ('santiago', 8),
    ('lima', 4), ('cusco', 12), ('bogota', 7), ('cartagena', 9), ('havana', 9), ('new_orleans', 9), ('nashville', 8),
    ('reykjavik', 8)]
# the day each trip starts, and where it goes for how many nights
TRIPS = [
    ('2016-03-25', [('taupo', 3)]), ('2016-05-13', [('auckland', 2)]), ('2016-07-02', [('queenstown', 8)]),
    ('2016-09-16', [('nelson', 2)]), ('2016-10-21', [('christchurch', 3)]),
    ('2016-12-23', [('sydney', 5), ('melbourne', 5), ('hobart', 5)]),
    ('2017-02-03', [('napier', 3)]), ('2017-04-14', [('nadi', 9)]), ('2017-06-02', [('rotorua', 3)]),
    ('2017-07-21', [('tokyo', 8), ('kyoto', 6), ('tokyo', 2)]), ('2017-09-29', [('auckland', 2)]),
    ('2017-11-10', [('martinborough', 2)]), ('2017-12-26', [('queenstown', 5), ('dunedin', 3)]),
    ('2018-02-09', [('christchurch', 2)]), ('2018-03-30', [('nelson', 3)]), ('2018-05-18', [('honolulu', 15)]),
    ('2018-07-13', [('auckland', 2)]), ('2018-08-24', [('melbourne', 5), ('sydney', 4)]), ('2018-10-19', [('taupo', 3)]),
    ('2018-11-23', [('napier', 2)]), ('2018-12-22', [('brisbane', 8)]), ('2019-02-01', [('auckland', 2)]),
    ('2019-03-31', ROUND_THE_WORLD),
    ('2020-02-07', [('stockholm', 2)]), ('2020-03-13', [('aarhus', 2)]), ('2020-04-09', [('amsterdam', 4)]),
    ('2020-05-21', [('gothenburg', 3)]), ('2020-07-04', [('athens', 8), ('dubrovnik', 7)]), ('2020-08-14', [('odense', 2)]),
    ('2020-09-11', [('prague', 3)]), ('2020-10-16', [('palma', 5), ('valencia', 4)]),
    ('2020-11-27', [('vilnius', 2), ('riga', 2)]), ('2020-12-19', [('wellington', 21)]),
    ('2021-02-12', [('riga', 2)]), ('2021-03-26', [('vienna', 3)]), ('2021-05-13', [('krakow', 3)]),
    ('2021-06-18', [('reykjavik', 6), ('akureyri', 5), ('reykjavik', 4)]), ('2021-08-13', [('gothenburg', 2)]),
    ('2021-09-03', [('seoul', 7), ('tokyo', 8)]), ('2021-10-15', [('brussels', 2)]), ('2021-11-19', [('budapest', 3)]),
    ('2021-12-27', [('seville', 6)]),
    ('2022-01-28', [('stockholm', 2)]), ('2022-03-04', [('cape_town', 16)]), ('2022-04-14', [('ljubljana', 4)]),
    ('2022-05-26', [('amsterdam', 3)]), ('2022-07-08', [('savannah', 8), ('charleston', 7)]), ('2022-09-09', [('aarhus', 2)]),
    ('2022-10-14', [('marrakech', 9)]), ('2022-11-25', [('prague', 2)]), ('2022-12-17', [('wellington', 14), ('queenstown', 7)]),
    ('2023-02-10', [('warsaw', 2)]), ('2023-03-31', [('istanbul', 10)]), ('2023-05-18', [('vienna', 3)]),
    ('2023-06-23', [('buenos_aires', 16)]), ('2023-08-18', [('gothenburg', 2)]), ('2023-09-15', [('anchorage', 9)]),
    ('2023-10-27', [('krakow', 2)]), ('2023-12-22', [('valencia', 10)]),
    ('2024-02-02', [('gdansk', 2)]), ('2024-03-28', [('budapest', 4)]), ('2024-05-09', [('singapore', 6), ('hanoi', 10)]),
    ('2024-06-21', [('odense', 2)]), ('2024-07-26', [('santa_fe', 9), ('austin', 7)]), ('2024-09-13', [('stockholm', 2)]),
    ('2024-10-18', [('athens', 9)]), ('2024-11-22', [('riga', 2)]),
]
SPEED = {'WALKING': 4.6, 'RUNNING': 9.5, 'CYCLING': 15, 'IN_BUS': 19, 'IN_TRAM': 17, 'IN_SUBWAY': 30, 'IN_TRAIN': 85,
         'IN_PASSENGER_VEHICLE': 34, 'IN_FERRY': 28}
BIG_RIDE = ['IN_SUBWAY', 'IN_SUBWAY', 'IN_BUS', 'IN_PASSENGER_VEHICLE', 'IN_TRAM']
SMALL_RIDE = ['IN_PASSENGER_VEHICLE']


GRID = 0.0025      # degrees of latitude between the made-up streets, about 280 m


def route(a, b):
    """The line a journey follows, as a list of points, and its length in km.

    Real routes follow roads, so the same journey made twice draws the same line. In town these run along a
    made-up street grid; between towns they follow one gentle curve per pair of places, the same in both directions.
    """
    d = km(a, b)
    if d < 0.45:
        line = [a, b]
    elif d < 25:
        k = GRID / max(0.2, math.cos(math.radians(round(a[0] / 5.0) * 5)))

        def corner_of(p):
            return (round(p[0] / GRID) * GRID, round(p[1] / k) * k)

        lo, hi = sorted((corner_of(a), corner_of(b)))
        turn = (hi[0], lo[1]) if int(round(lo[0] / GRID) + round(lo[1] / k) + round(hi[0] / GRID)) % 2 == 0 else (lo[0], hi[1])
        mid = [lo, turn, hi] if corner_of(a) == lo else [hi, turn, lo]
        line = [a] + mid + [b]
    else:
        lo, hi = sorted((a, b))
        seed = '%.1f,%.1f,%.1f,%.1f' % (lo[0], lo[1], hi[0], hi[1])
        bend = (int(hashlib.sha1(seed.encode()).hexdigest()[:6], 16) / float(0xffffff) - 0.5) * 0.22
        cos = max(0.2, math.cos(math.radians((lo[0] + hi[0]) / 2)))
        c = ((lo[0] + hi[0]) / 2 - (hi[1] - lo[1]) * cos * bend, (lo[1] + hi[1]) / 2 + (hi[0] - lo[0]) / cos * bend)
        line = [((1 - u) ** 2 * lo[0] + 2 * u * (1 - u) * c[0] + u * u * hi[0], (1 - u) ** 2 * lo[1] + 2 * u * (1 - u) * c[1] + u * u * hi[1])
                for u in [i / 24.0 for i in range(25)]]
        if a != lo:
            line.reverse()
    line = [p for i, p in enumerate(line) if i == 0 or p != line[i - 1]]
    return line, sum(km(line[i], line[i + 1]) for i in range(len(line) - 1))


def along(line, n):
    """Every turn of a line plus n evenly spaced points on it, in order, each with how far along it is (0 to 1)."""
    steps = [km(line[i], line[i + 1]) for i in range(len(line) - 1)]
    total = sum(steps) or 1e-9
    marks, run = [(0.0, line[0])], 0.0
    for i, step in enumerate(steps):
        run += step
        marks.append((run / total, line[i + 1]))
    out = list(marks)
    for j in range(1, n):
        u = j / float(n)
        for i in range(len(marks) - 1):
            (u0, p), (u1, q) = marks[i], marks[i + 1]
            if u0 <= u <= u1 and u1 > u0:
                f = (u - u0) / (u1 - u0)
                out.append((u, (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)))
                break
    return sorted(out)


def stopover(a, b):
    """Very long flights change planes somewhere."""
    pa, pb = CITIES[a], CITIES[b]
    if km(pa, pb) < 10500:
        return None
    south_pacific = [p[1] > 110 and p[0] < -8 for p in (pa, pb)]
    south_america = [-85 < p[1] < -30 and p[0] < 13 for p in (pa, pb)]
    if south_pacific[0] != south_pacific[1] and 'singapore' not in (a, b):
        return 'singapore'
    if south_america[0] != south_america[1] and 'amsterdam' not in (a, b):
        return 'amsterdam'
    return None


class Place(object):
    __slots__ = ('id', 'lat', 'lng', 'kind', 'zone')

    def __init__(self, lat, lng, zone, kind='UNKNOWN'):
        self.lat, self.lng, self.zone, self.kind = round(lat, 7), round(lng, 7), zone, kind
        # real exports carry Google place IDs here; these are plainly not that
        self.id = 'SAMPLE' + hashlib.sha1(('%.7f,%.7f' % (self.lat, self.lng)).encode()).hexdigest()[:21]

    @property
    def ll(self):
        return (self.lat, self.lng)


def near(rng, lat, lng, spread_km, zone, kind='UNKNOWN'):
    r = abs(rng.gauss(0, spread_km))
    a = rng.uniform(0, 2 * math.pi)
    return Place(lat + r * math.cos(a) / 110.57, lng + r * math.sin(a) / (111.32 * math.cos(math.radians(lat))), zone, kind)


class Life(object):
    """Walks one made-up person through the years and writes down what a phone would have recorded."""

    def __init__(self, seed=SEED):
        self.rng = random.Random(seed)
        self.out = []          # (start second, 0 visit / 1 other, record)
        self.points = []       # (second, lat, lng, zone)
        self.known = {}
        self.home = self.here = None
        self.t = self.since = 0
        self.ride = SMALL_RIDE

    # ---- places
    def spots(self, key):
        """What a visitor goes to see in a city: made once, so return visits find the same places."""
        if key not in self.known:
            lat, lng, zone, air, big = CITIES[key]
            rng = random.Random('%d/%s' % (SEED, key))
            spread = 1.1 if big else 0.4
            self.known[key] = dict(
                sights=[near(rng, lat, lng, spread, zone) for _ in range(12 if big else 6)],
                food=[near(rng, lat, lng, spread * 0.7, zone) for _ in range(9 if big else 5)],
                air=Place(air[0], air[1], zone) if air else None)
        return self.known[key]

    def lodging(self, key):
        lat, lng, zone, air, big = CITIES[key]
        return near(self.rng, lat, lng, 0.7 if big else 0.3, zone)

    def settle(self, key):
        h = HOMES[key]
        zone = CITIES[key][2]
        rng = random.Random('%d/home/%s' % (SEED, key))

        def some(n, spread=0.42, around=None, kind='UNKNOWN'):
            out = []
            for _ in range(n):
                c = around or rng.choice(h['anchors'])
                out.append(near(rng, c[0], c[1], spread, zone, kind))
            return out

        H = dict(key=key, commute=h['commute'], ride=h['ride'], outings=h['outings'],
                 home=Place(h['home'][0], h['home'][1], zone, 'HOME'), work=Place(h['work'][0], h['work'][1], zone, 'WORK'),
                 lunch=some(5, 0.35, h['work']), cafe=some(6), eat=some(12), bar=some(5), market=some(2, 0.35, h['home']),
                 gym=some(1, 0.5, h['home']), park=some(5, 0.6), culture=some(6), shop=some(8),
                 friend=some(4, 0.8, kind='SEARCHED_ADDRESS'), mall=some(1, 0.4))
        H['stalls'] = some(4, 0.03, H['mall'][0].ll)
        return H

    # ---- the clock
    def today(self):
        return EPOCH + datetime.timedelta(seconds=self.t + tz_offset(self.here.zone, self.t) * 60)

    def at(self, d, hh, mm=0):
        base = (d - EPOCH).days * DAY
        return base + hh * 3600 + mm * 60 - tz_offset(self.here.zone, base + 43200) * 60

    def hour(self):
        return ((self.t + tz_offset(self.here.zone, self.t) * 60) % DAY) / 3600.0

    def until(self, t):
        """Stay where we are until then, and for a couple of minutes at least."""
        self.t = max(self.t + 120, t)

    def wait(self, lo, hi=None):
        self.t += self.rng.randint(lo, hi) if hi else lo

    def pick(self, places):
        return self.rng.choices(places, [1.0 / (i + 1.6) for i in range(len(places))])[0]

    # ---- what the phone writes down
    def visit(self, p, t0, t1, level=0):
        r = self.rng
        self.out.append((t0, 0, {
            'startTime': stamp(t0, p.zone), 'endTime': stamp(t1, p.zone),
            'startTimeTimezoneUtcOffsetMinutes': tz_offset(p.zone, t0), 'endTimeTimezoneUtcOffsetMinutes': tz_offset(p.zone, t1),
            'visit': {'hierarchyLevel': level, 'probability': round(r.uniform(0.45, 0.97), 6),
                      'topCandidate': {'placeId': p.id, 'semanticType': p.kind, 'probability': round(r.uniform(0.3, 0.999), 6),
                                       'placeLocation': {'latLng': deg(p.ll)}}}}))

    def depart(self):
        """Close the stay at the current place. A phone that is not moving still logs a point now and then."""
        if self.t - self.since < 90:
            return
        p, r = self.here, self.rng
        self.visit(p, self.since, self.t)
        t = self.since + r.randint(300, 1500)
        for _ in range(5):
            if t >= self.t:
                break
            self.points.append((t, p.lat + r.gauss(0, 0.00012), p.lng + r.gauss(0, 0.00016), p.zone))
            t += r.randint(5400, 12600)

    def go(self, dest, mode=None):
        if dest is self.here:
            return
        self.depart()
        r = self.rng
        a, b = self.here.ll, dest.ll
        d = km(a, b)
        if mode is None:
            mode = 'WALKING' if d < 1.4 else 'IN_PASSENGER_VEHICLE' if d > 9 else r.choice(self.ride)
        if mode == 'FLYING':
            line, dist = None, d
            secs = d / 800.0 * 3600 + r.randint(1500, 2400)
        else:
            line, dist = route(a, b)
            if d >= 25 and mode != 'IN_FERRY':
                dist *= 1.2                                 # roads wind more than the line drawn for them
            v = SPEED[mode]
            if mode == 'IN_PASSENGER_VEHICLE' and d > 12:
                v = 62 if d < 60 else 82
            elif mode == 'IN_TRAIN' and d > 150:
                v = 135
            elif mode == 'IN_BUS' and d > 25:
                v = 40
            secs = dist / v * 3600 + r.randint(60, 240)
        t0, t1 = self.t, self.t + int(secs)
        z0, z1 = self.here.zone, dest.zone
        self.out.append((t0, 1, {
            'startTime': stamp(t0, z0), 'endTime': stamp(t1, z1),
            'startTimeTimezoneUtcOffsetMinutes': tz_offset(z0, t0), 'endTimeTimezoneUtcOffsetMinutes': tz_offset(z1, t1),
            'activity': {'start': {'latLng': deg(a)}, 'end': {'latLng': deg(b)}, 'distanceMeters': float(round(dist * 1000)),
                         'topCandidate': {'type': mode, 'probability': round(r.uniform(0.55, 0.99), 6)}}}))
        if line:
            for u, (lat, lng) in along(line, max(2, min(40, (t1 - t0) // 150))):
                self.points.append((t0 + int(u * (t1 - t0)), lat + r.gauss(0, 0.00003), lng + r.gauss(0, 0.00004), z0 if u < 0.5 else z1))
        self.here = dest
        self.t = self.since = t1

    # ---- days at home
    def home_day(self, d):
        H, r = self.home, self.rng
        self.ride = H['ride']

        def at(hh, mm=0):
            return self.at(d, hh, mm)

        if self.t > at(10):
            return                                              # back late last night: a day in
        holiday = d.month == 12 and d.day > 23
        if d.weekday() < 5 and not holiday:
            if r.random() < 0.09:                               # working from home
                if r.random() < 0.6:
                    self.until(at(11) + r.randint(0, 4 * 3600))
                    self.go(self.pick(H['cafe']))
                    self.wait(1500, 4200)
                    self.go(H['home'])
                return
            self.until(at(7, 25) + r.randint(0, 3300))
            self.go(H['work'], H['commute'])
            if r.random() < 0.72:
                self.until(at(12) + r.randint(0, 2400))
                self.go(self.pick(H['lunch']), 'WALKING')
                self.wait(1500, 3300)
                self.go(H['work'], 'WALKING')
            self.until(at(16, 40) + r.randint(0, 5400))
            if r.random() < 0.4:
                kind = r.choices(['market', 'gym', 'eat', 'bar', 'friend', 'culture'], [30, 22, 18, 10, 10, 10])[0]
                self.go(self.pick(H[kind]))
                self.wait(*((1200, 2700) if kind == 'market' else (3000, 8400)))
                if kind in ('eat', 'culture') and r.random() < 0.3:
                    self.go(self.pick(H['bar']))
                    self.wait(2400, 5400)
                self.go(H['home'])
            else:
                self.go(H['home'], H['commute'])
            return
        x = r.random()
        if x < 0.16:
            return                                              # a day in
        if x < 0.30:                                            # a run or a ride, then the shopping
            mode = r.choice(['RUNNING', 'CYCLING'])
            self.until(at(8) + r.randint(0, 5400))
            self.go(self.pick(H['park']), mode)
            self.wait(240, 900)
            self.go(H['home'], mode)
            self.wait(3600, 9000)
            self.go(self.pick(H['market']))
            self.wait(1200, 2700)
            self.go(H['home'])
            return
        if x < 0.74:                                            # out in town
            self.until(at(9, 30) + r.randint(0, 7200))
            for _ in range(r.randint(2, 4)):
                kind = r.choices(['cafe', 'shop', 'park', 'culture', 'mall', 'friend'], [25, 20, 20, 15, 10, 10])[0]
                self.go(self.pick(H[kind]))
                t0 = self.t
                self.wait(1800, 6600)
                if kind == 'mall':                              # a shop inside the shopping centre
                    a = t0 + r.randint(300, 900)
                    b = min(self.t - 120, a + r.randint(600, 1800))
                    if b > a + 240:
                        self.visit(r.choice(H['stalls']), a, b, 1)
            self.go(H['home'])
            if r.random() < 0.5 and self.t < at(19):
                self.until(max(self.t + 2400, at(18, 40) + r.randint(0, 3600)))
                self.go(self.pick(H['eat']))
                self.wait(3600, 7200)
                self.go(H['home'])
            return
        key, mode, _ = r.choices(H['outings'], [w for _, _, w in H['outings']])[0]      # a day out of town
        S = self.spots(key)
        self.ride = SMALL_RIDE
        self.until(at(8, 45) + r.randint(0, 5400))
        for i, p in enumerate(r.sample(S['sights'] + S['food'], r.randint(2, 4))):
            self.go(p, mode if i == 0 else None)
            self.wait(2400, 6600)
        self.go(H['home'], mode)

    # ---- days away
    def tourist_day(self, d, key, bed):
        S, r = self.spots(key), self.rng
        self.ride = BIG_RIDE if CITIES[key][4] else SMALL_RIDE

        def at(hh, mm=0):
            return self.at(d, hh, mm)

        if self.t > at(13):
            return
        if r.random() < 0.1:                                    # a slow day
            self.until(at(11) + r.randint(0, 3 * 3600))
            self.go(self.pick(S['food']))
            self.wait(2400, 6000)
            self.go(bed)
            return
        self.until(at(8, 30) + r.randint(0, 6000))
        if key in SIDE and r.random() < 0.28:                   # a day out
            where, mode = r.choice(SIDE[key])
            T = self.spots(where)
            self.ride = SMALL_RIDE
            for i, p in enumerate(r.sample(T['sights'] + T['food'], r.randint(2, 3))):
                self.go(p, mode if i == 0 else None)
                self.wait(2700, 7200)
            self.go(bed, mode)
            return
        lunched = False
        for p in r.sample(S['sights'], r.randint(2, 4)):
            self.go(p)
            self.wait(2400, 7800)
            if not lunched and 11.75 <= self.hour() < 14.5:
                lunched = True
                self.go(self.pick(S['food']))
                self.wait(2400, 4800)
        self.go(bed)
        if self.t < at(19, 30):
            self.until(max(self.t + 1800, at(18, 45) + r.randint(0, 4500)))
            self.go(self.pick(S['food']))
            self.wait(3300, 6600)
            self.go(bed)

    def at_airport(self, lo, hi):
        t0, r = self.t, self.rng
        self.wait(lo, hi)
        if r.random() < 0.35:                                   # a shop inside the terminal
            a = t0 + r.randint(600, 1500)
            b = min(self.t - 300, a + r.randint(600, 1800))
            if b > a + 240:
                self.visit(near(r, self.here.lat, self.here.lng, 0.05, self.here.zone), a, b, 1)

    def transfer(self, a, b, dest):
        """From city a to a place in city b, by land where that is what people do."""
        mode = LAND.get((a, b)) or LAND.get((b, a))
        if a == b:
            mode = 'IN_PASSENGER_VEHICLE'
        elif not mode and (km(CITIES[a], CITIES[b]) < 260 or not CITIES[a][3] or not CITIES[b][3]):
            mode = 'IN_PASSENGER_VEHICLE'
        if mode:
            if mode == 'IN_PASSENGER_VEHICLE' and km(self.here.ll, dest.ll) > 900:
                raise SystemExit('No way to fly from %s to %s: one of them has no airport in the table' % (a, b))
            self.go(dest, mode)
            return
        r = self.rng
        self.go(self.spots(a)['air'], r.choice(['IN_PASSENGER_VEHICLE', 'IN_PASSENGER_VEHICLE', 'IN_TRAIN', 'IN_BUS']))
        self.at_airport(5400, 9000)
        hub = stopover(a, b)
        if hub:
            self.go(self.spots(hub)['air'], 'FLYING')
            self.at_airport(4500, 14400)
        self.go(self.spots(b)['air'], 'FLYING')
        self.wait(1500, 3300)
        self.go(dest, r.choice(['IN_PASSENGER_VEHICLE', 'IN_PASSENGER_VEHICLE', 'IN_TRAIN', 'IN_BUS']))

    def trip(self, d, legs, new_home=None):
        home, r = self.home, self.rng
        one = datetime.timedelta(days=1)
        self.until(self.at(d, 5, 30) + r.randint(0, 9 * 3600))
        began, farthest, stops, city = self.t, 0, [], home['key']
        for key, nights in legs:
            bed = self.lodging(key)
            self.transfer(city, key, bed)
            city = key
            farthest = max(farthest, km(home['home'].ll, bed.ll))
            stops.append(bed)
            first = self.today()
            S = self.spots(key)
            self.ride = BIG_RIDE if CITIES[key][4] else SMALL_RIDE
            if self.hour() < 20.5 and self.hour() > 5:          # the evening of arrival
                self.wait(1800, 3600)
                if self.hour() < 15:
                    self.go(r.choice(S['sights']))
                    self.wait(2400, 6000)
                self.go(self.pick(S['food']))
                self.wait(3000, 6000)
                self.go(bed)
            for n in range(1, nights):
                self.tourist_day(first + n * one, key, bed)
            self.until(self.at(first + nights * one, 6, 30) + r.randint(0, 5 * 3600))
        target = new_home or home
        self.transfer(city, target['key'], target['home'])
        self.home = target
        z = home['home'].zone
        self.out.append((began, 1, {
            'startTime': stamp(began, z), 'endTime': stamp(self.t, target['home'].zone),
            'startTimeTimezoneUtcOffsetMinutes': tz_offset(z, began),
            'endTimeTimezoneUtcOffsetMinutes': tz_offset(target['home'].zone, self.t),
            'timelineMemory': {'trip': {'distanceFromOriginKms': int(round(farthest)),
                                        'destinations': [{'identifier': {'placeId': p.id}} for p in stops]}}}))


def generate(seed=SEED):
    """The whole export as a dict, in the Android format."""
    life = Life(seed)
    first, second = life.settle('wellington'), life.settle('copenhagen')
    life.home, life.here = first, first['home']
    life.t = life.since = life.at(START, 9, 40)
    trips = {datetime.date(*[int(x) for x in day.split('-')]): legs for day, legs in TRIPS}
    one = datetime.timedelta(days=1)
    d = START
    while d <= END:
        legs = trips.pop(d, None)
        if legs:
            life.trip(d, legs, second if legs is ROUND_THE_WORLD else None)
            d = life.today() + one
        else:
            life.home_day(d)
            d += one
    if any(day <= END for day in trips):
        raise SystemExit('These trips start while another is still under way: %s' % sorted(str(k) for k in trips))
    life.until(life.at(END, 21, 0))
    life.depart()

    # the phone keeps route points in two-hour blocks
    blocks = {}
    for t, lat, lng, zone in sorted(life.points):
        blocks.setdefault(t // 7200, []).append((t, lat, lng, zone))
    for b, pts in blocks.items():
        zone = pts[0][3]
        life.out.append((b * 7200, -1, {
            'startTime': stamp(b * 7200, zone), 'endTime': stamp(b * 7200 + 7200, zone),
            'timelinePath': [{'point': deg((lat, lng)), 'time': stamp(t, z)} for t, lat, lng, z in pts]}))
    life.out.sort(key=lambda x: (x[0], x[1]))

    # raw signals cover only the last weeks, as they do in a real export
    r = random.Random('%d/raw' % seed)
    raw = []
    for t, lat, lng, zone in sorted(life.points):
        if t < life.t - 21 * DAY:
            continue
        raw.append({'position': {'LatLng': deg((lat, lng)), 'accuracyMeters': r.randint(4, 60), 'altitudeMeters': round(r.uniform(2, 40), 1),
                                 'source': r.choice(['WIFI', 'GPS', 'CELL']), 'timestamp': stamp(t, zone),
                                 'speedMetersPerSecond': round(abs(r.gauss(0, 1.2)), 2)}})
        if r.random() < 0.4:
            still = round(r.uniform(0.5, 0.98), 2)
            raw.append({'activityRecord': {'probableActivities': [{'type': 'STILL', 'confidence': still},
                                                                  {'type': 'ON_FOOT', 'confidence': round(1 - still, 2)}],
                                           'timestamp': stamp(t + r.randint(5, 50), zone)}})
    return {
        'syntheticData': NOTE,
        'semanticSegments': [rec for _, _, rec in life.out],
        'rawSignals': raw,
        'userLocationProfile': {'frequentPlaces': [
            {'placeId': second['home'].id, 'placeLocation': deg(second['home'].ll), 'label': 'HOME'},
            {'placeId': second['work'].id, 'placeLocation': deg(second['work'].ll), 'label': 'WORK'}]},
    }


def as_ios(doc):
    """The same life the way the iPhone app writes it: a bare list, geo: points, numbers as text, minute offsets."""
    def geo(s):
        a, b = s.replace('\u00b0', '').split(',')
        return 'geo:%.6f,%.6f' % (float(a), float(b))

    def secs(s):
        d = datetime.datetime.strptime(s[:19], '%Y-%m-%dT%H:%M:%S')
        off = (int(s[24:26]) * 60 + int(s[27:29])) * (-1 if s[23] == '-' else 1)
        return (d - datetime.datetime(1970, 1, 1)).total_seconds() - off * 60

    out = []
    for seg in doc['semanticSegments']:
        rec = {'startTime': seg['startTime'], 'endTime': seg['endTime']}
        if 'visit' in seg:
            v, c = seg['visit'], seg['visit']['topCandidate']
            rec['visit'] = {'hierarchyLevel': str(v['hierarchyLevel']), 'probability': '%.6f' % v['probability'],
                            'topCandidate': {'probability': '%.6f' % c['probability'], 'semanticType': c['semanticType'].replace('_', ' ').title(),
                                             'placeID': c['placeId'], 'placeLocation': geo(c['placeLocation']['latLng'])}}
        elif 'activity' in seg:
            a = seg['activity']
            rec['activity'] = {'probability': '%.6f' % a['topCandidate']['probability'], 'start': geo(a['start']['latLng']),
                               'end': geo(a['end']['latLng']), 'distanceMeters': '%.6f' % a['distanceMeters'],
                               'topCandidate': {'type': a['topCandidate']['type'].replace('_', ' ').lower(),
                                                'probability': '%.6f' % a['topCandidate']['probability']}}
        elif 'timelinePath' in seg:
            t0 = secs(seg['startTime'])
            rec['timelinePath'] = [{'point': geo(p['point']), 'durationMinutesOffsetFromStartTime': str(int((secs(p['time']) - t0) // 60))}
                                   for p in seg['timelinePath']]
        else:
            continue
        out.append(rec)
    return out


def write(path=None, ios=False):
    path = path or os.path.join(HERE, 'sample', 'location-history.json' if ios else 'Timeline.json')
    doc = generate()
    folder = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(as_ios(doc) if ios else doc, f, indent=2, ensure_ascii=False)
        f.write('\n')
    return path, doc


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    out, doc = write(os.path.expanduser(args[0]) if args else None, '--ios' in sys.argv[1:])
    segs = doc['semanticSegments']
    print('%s: %s segments (%s visits, %s journeys), %s to %s, %.1f MB' % (
        out, format(len(segs), ','), format(sum('visit' in s for s in segs), ','), format(sum('activity' in s for s in segs), ','),
        segs[0]['startTime'][:10], segs[-1]['startTime'][:10], os.path.getsize(out) / 1e6))
