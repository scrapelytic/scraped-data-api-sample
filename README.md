# Scraped dataset API: sample server and Apidog test

Sample files for the Apidog blog article "How to Design a REST API for Scraped Data".

The sample server holds five products from an imaginary shop and three collection runs, six hours apart. It shows snapshot cursors for a full fetch, a time-based change feed that loses a row, and a change feed ordered by dataset version with a fixed upper bound for each sync.

## Files

- `server.py`: the sample API. Python 3 standard library only, data in memory, listens on 127.0.0.1:8791.
- `openapi.yaml`: the API description to import into Apidog.
- `sync-check.postman_collection.json`: the nine test requests and their scripts, to import into an Apidog project.
- `sync-check.apidog-cli.json`: the test scenario exported from Apidog ("Run exported data"), for Apidog CLI.
- `run.sh`: records the curl requests and responses shown in the article into `out/`, then stops the server.

## Run the test

Start a fresh server in one terminal:

```
python3 server.py
```

In a second terminal, install Apidog CLI and run the scenario:

```
npm install -g apidog-cli
apidog run sync-check.apidog-cli.json -n 1 -r cli
```

The scenario changes the server's data (the two POST steps play the next collection run), so restart `server.py` before each new run.

To record the curl examples instead, stop the server and run `./run.sh`. It starts and stops its own server.

## Note on the timings

The request times come from a server on the same machine, so they do not reflect real-world network or load conditions. The test checks the pass and fail results. In our runs with Apidog CLI 2.2.12, the summary's "Average Request Time" came out lower than the plain mean of the per-request times printed above it.

The cursor signing key in `server.py` is a sample value. A real server keeps its key out of the code.

## About

Built by [Scrapelytic](https://scrapelytic.com), a web scraping and automation agency.
