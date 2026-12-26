# Monthly statements

The former v2 prototype has been adapted in `monthly.py`. Run `python office.py monthly` from the project root to request the previous month's exports. This creates real portal export tasks. Each attempt gets a new folder. In test mode only the test statement directory is used. No Neon connection is needed.

For offline checks, use `python -m unittest discover -s tests` with the private October samples. See [the handoff](../OFFICE_HANDOFF.md) for the schedule, checks and accounting archive.
