#!/bin/bash
# Double-click me on a Mac. Starts PlateWatch and the plates desk and opens them in the browser.
cd "$(dirname "$0")"
exec /bin/bash ./start_demo.sh "$@"
