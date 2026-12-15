"""Course assumptions. All byte counts use decimal units."""

KEY_SIZE = 12
INTEGER_SIZE = 8
STRING_SIZE = 80
DATE_SIZE = 20
LONG_STRING_SIZE = 200
LONG_STRING_KEYS = ("description", "comment")
BYTES_PER_GB = 10**9

BANDWIDTH = 100 * 10**6  # B/s
RAM_SPEED = 25 * BYTES_PER_GB  # B/s
NETWORK_CARBON = 0.011 / BYTES_PER_GB  # kg CO2e/B
RAM_CARBON = 0.028 / BYTES_PER_GB
NETWORK_PRICE = 0.011 / BYTES_PER_GB  # EUR/B external traffic
INDEX_READ = 10**6
REDUCE_PASSES = 2  # one read and one write
