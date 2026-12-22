"""Bundle only the Babel data the service can read. Replaces PyInstaller's hook-babel.py.

FlightSweep reads territory currencies from global.dat. fli formats prices only in its
command-line tool, in en_US, so that locale stays as a safeguard. The other 1,100 locale
files would add about 30 MB.
"""

from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files(
    "babel",
    includes=[
        "global.dat",
        "locale-data/root.dat",
        "locale-data/en.dat",
        "locale-data/en_US.dat",
    ],
)
hiddenimports = ["babel.dates", "babel.localedata", "babel.plural", "babel.numbers"]
