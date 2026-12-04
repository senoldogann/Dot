# Roadmap items from 459 on

**For items after 458 run `uv run python scripts/roadmap_index.py`**: it writes `INDEX.md` here, a table of every item,
newest first. Git does not keep that file (item 2570), so items added side by side never conflict in it; run the script
again to bring it up to date. `scripts/check_item_records.py` (the gate's item-records check) fails an item file that
has no `### <item>. <title>` line of its own number.

[ROADMAP.md](../ROADMAP.md) holds the items up to 458 and the log up to then. From item 459 on, each item is a file of
its own here, `roadmap/<item>.md`: its section as ROADMAP.md writes one (`### <item>. <title>`, its status and how it was
built and checked), then the lines it adds to the log, under `Log:`. Pull requests made side by side then add files
instead of writing the same lines at the end of ROADMAP.md. A change takes its number by adding its file; the free
numbers come from `uv run python scripts/next_item.py <count>`, and the item-records check fails a branch that adds a
file main already holds (item 2595).
