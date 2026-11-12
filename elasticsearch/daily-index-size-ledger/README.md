# Daily data stream size ledger (Elasticsearch 8.19 + Kibana)

Every day at a fixed time (for example 8 PM), this records the size of every
data stream and every one of its backing indices in an index called
`ds-size-ledger`. You can then see in Kibana how much each data stream grows
per day, per month, and which ones grow or shrink.

Elasticsearch does not keep a history of index sizes. `_cat/indices`,
`_data_stream/_stats` and Index Management only show sizes **now**, and Stack
Monitoring keeps index stats for only a few days. So you need to save a copy
each day yourself, and Watcher can do that inside the cluster.

## Files

| File | What it is |
|---|---|
| `setup.kibana` | Paste into **Kibana → Dev Tools**: API key, ledger index, the watch, a test run |
| `queries.esql` | ES\|QL queries for **Discover** / **Lens** / dashboards |

## How it works

```
Watcher, cron (e.g. 14:30 UTC = 8 PM IST)
  ├─ http input   GET /_data_stream/*         -> which backing indices belong to which data stream
  ├─ http input   GET /_cat/indices?bytes=b   -> size, docs and creation date of every index
  ├─ search input ds-size-ledger              -> the previous day's totals, used for the deltas
  ├─ painless transform                       -> builds the ledger rows
  └─ index action -> ds-size-ledger
```

* **Which data stream an index belongs to** comes from the `_data_stream` API,
  not from the index name. In 8.x the backing indices are named
  `.ds-abcd-2026.11.22-000045`, while the data stream is `abcd`. The script
  works with any naming.
* **"Today's index"** is decided by the index's `creation.date` in your time
  zone (`params.tz`), not by the date in its name. ILM rollover (`max_age: 1d`,
  `max_primary_shard_size`) does not happen at midnight, and the date in a
  `.ds-` name is in UTC.
* **Plain daily indices** that are not in a data stream (e.g. `abcd_20261122`,
  `abcd-2026.11.22`) are grouped by their prefix (`abcd`) and stored with
  `group_type: daily_index_pattern`. Turn this off with
  `include_plain_daily_indices: false`.

### What gets stored

`record_type: "group"`: one row per data stream per day

| field | meaning |
|---|---|
| `snapshot_date` | day of the run, in your time zone |
| `data_stream`, `group_type` | `abcd`, `data_stream` or `daily_index_pattern` |
| `latest_index`, `latest_index_pri_store_bytes`, `latest_index_docs` | newest backing index and its size |
| `today_index_count`, `today_pri_store_bytes`, `today_docs` | all indices created today (more than one if rollover happens by size) |
| `backing_index_count`, `total_pri_store_bytes`, `total_store_bytes`, `total_docs` | the whole data stream |
| `delta_pri_store_bytes`, `delta_store_bytes`, `delta_docs`, `days_since_prev` | change since the previous run |

`record_type: "index"`: one row per backing index per day (`index`,
`index_created_date`, `created_today`, `is_write_index`, `pri_store_bytes`,
`store_bytes`, `docs_count`, `health`, `status`).

Use `pri_*` (primary shards only) for growth. `store_*` includes replicas, and
is what actually uses disk.

## Setup

1. Check the license: `GET _license`. **Watcher needs a paid subscription or
   a trial, not Basic.** If you are on Basic, see *Without Watcher* below.
2. Open `setup.kibana` in Kibana Dev Tools and run the requests in order:
   1. Create the API key and copy its `encoded` value.
   2. Create the `ds-size-ledger` index.
   3. Edit the watch:
      * replace `<ENCODED_API_KEY>` (it appears twice)
      * set `host`/`port`/`scheme` to an address of your cluster that the
        Elasticsearch nodes can reach. Self-managed: `localhost:9200`. Elastic
        Cloud: the deployment's Elasticsearch endpoint, port `443`.
      * set the cron. **Watcher cron is in UTC**, so 8 PM IST is
        `0 30 14 * * ?`.
      * set `params.tz` to your time zone, e.g. `Asia/Kolkata`, `UTC` or
        `Europe/Berlin`.
   4. Run `_execute` once and check that rows appear in `ds-size-ledger`.
3. In Kibana create a data view `ds-size-ledger` with time field
   `snapshot_date`. Then build Lens panels or a dashboard, or use the
   ES|QL in `queries.esql`.

The user who saves the watch (the one logged in to Dev Tools) must be able to
read and write `ds-size-ledger`. The search input and the index action run
with that user's privileges, and the http inputs use the API key.

## Answering your questions

| Question | Query in `queries.esql` |
|---|---|
| What is the latest index of data stream X and its size each day? | **A** / **B** |
| How much data arrived per calendar day (the complete size, not the 8 PM size)? | **C** |
| Growth over one month? | **D** |
| Which data streams grow the fastest? | **E** |
| Which ones shrink? | **F** |
| Total for the whole cluster per day? | **G** |

In Lens you can also plot `total_pri_store_bytes` (Last value) over
`snapshot_date`, broken down by `data_stream`. Use the formula
`differences(last_value(total_pri_store_bytes))` for the day-over-day change.

## Notes and limits

* **The 8 PM size of today's index is partial.** The index keeps growing
  until it rolls over. Every backing index is recorded every day, so query
  **C** uses the largest size recorded for each index as its final size.
* The size can go **down** without data being deleted, because segment
  merges and force-merge make indices smaller. Small negative deltas are
  normal.
* Re-running on the same day overwrites that day's rows, because document
  `_id` = `<date>|...`. The delta always compares with the previous *day*.
* The watch `http` input reads at most `xpack.http.max_response_size`
  (default 10 MB). That is enough for tens of thousands of indices.
* Each run saves its input in `.watcher-history-*`, which is cleaned up
  automatically after 7 days by default.
* Rows per day = number of backing indices + number of data streams, so the
  ledger stays small. Delete old rows with `_delete_by_query` if you ever
  need to.
* Hidden or system data streams (names starting with `.`) are skipped. Set
  `include_hidden: true` to include them. Set `include_failure_store: true` to
  count failure-store indices too.
* You cannot get past days' sizes from the cluster. The ledger starts on the
  day you create the watch. If Stack Monitoring is on, `.monitoring-es-*`
  (`index_stats`) holds the last few days.

## Without Watcher (Basic license)

The same two API calls can run on a schedule outside Elasticsearch, and the
rows can be written with `_bulk`:

* **Logstash** `http_poller` input (with `schedule => { cron => "0 20 * * *" }`)
  calling `/_cat/indices?format=json&bytes=b&expand_wildcards=all` and
  `/_data_stream/*`, then an `elasticsearch` output; or
* a cron job running `curl` and `jq` that does the same.

The `queries.esql` file works the same as long as the documents have the same
fields.
