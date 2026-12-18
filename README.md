# Enzan GPU Deal Finder (Python)

Find **live cloud GPU prices** for **H100** and **A100** instances from your terminal. One small Python script asks Kaizen's Enzan pricing search for training-ready offers under your hourly budget and prints the provider, price, **interconnect** and data freshness of each one.

All you need is an API key. **No database, no cloud account, no setup.**

Built with the published [`kaizen-ai-sdk`](https://pypi.org/project/kaizen-ai-sdk/) (0.25.0 or newer). The whole thing is one file: [`gpu_deal_finder.py`](gpu_deal_finder.py).

## 1. What you need

- **Python 3.9 or newer.**
- **A Kaizen API key.** Create one in the [Kaizen dashboard](https://www.kaizenaisystems.com/dashboard).

No key yet? `pytest` runs the script against a local mock. See [Test it](#5-test-it).

## 2. Install and run

```bash
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
export KAIZEN_API_KEY='your-api-key'
python gpu_deal_finder.py
```

Prefer a file to `export`? Copy [`.env.example`](.env.example) to `.env`, fill it in, and load it with `set -a; source .env; set +a`. On Windows PowerShell, use `$env:KAIZEN_API_KEY = 'your-api-key'`.

## 3. Read the output

The output looks like this. These providers and prices are made up; yours are live.

```text
1. example-cloud — H100
   USD 2.49/hour per instance
   Interconnect: infiniband
   Freshness: fresh (fetched 2026-12-01T12:00:00Z)
   - verified source
   - fast network
2. sample-gpu-co — A100
   USD 1.10/hour per instance
   Interconnect: standard
   Freshness: stale (fetched 2026-12-01T12:00:00Z)
   - lowest price
```

| Line | Meaning |
| --- | --- |
| `1.`, `2.`, ... | Kaizen's ranking for training (`best_training_fit`). The script keeps that order: a fast interconnect can matter more than a lower price |
| `USD .../hour per instance` | The price of one whole instance for one hour. An instance can hold several GPUs: a GPU type ending in `-8x` means 8 GPUs per instance |
| `Interconnect` | How the GPUs are networked: `standard`, `high_speed`, `infiniband`, `nvlink` or `unknown` |
| `Freshness` | How recent the price is: `fresh`, `stale` or `dead`, with the time it was fetched. Check this before you compare offers |
| `- ...` | Kaizen's reasons for the ranking |

If nothing matches, the script prints `No matching offers. Try raising the hourly limit.`

## 4. Change the search

Set any of these before you run the script. A blank or missing value uses the default.

| Variable | Default | Meaning |
| --- | --- | --- |
| `GPU_TYPES` | `H100,A100` | GPU types to look for, separated by commas |
| `MAX_HOURLY_RATE` | `4.0` | The most you will pay, in USD per instance per hour |
| `LIMIT` | `5` | How many offers to print, from 1 to 100 |

```bash
GPU_TYPES=H100 MAX_HOURLY_RATE=2.5 LIMIT=10 python gpu_deal_finder.py
```

The script always asks for training-ready offers only. To change that, edit `EnzanPricingSearchRequest(...)` in [`gpu_deal_finder.py`](gpu_deal_finder.py).

## 5. Test it

```bash
pytest
```

This runs the real script against a local mock of the Kaizen API. It needs no account, key or internet connection. It checks:

- the exact search the script sends, with the defaults and with your own settings
- the printed offers: provider, GPU, hourly rate, interconnect, freshness and reasons
- the "no matching offers" message
- errors: a missing key, a bad setting, HTTP 403 and 404, other API errors, and an unreachable API
- that your API key is never printed

The mock stands in for Kaizen, so the test proves the script's wiring, not live prices.

## Troubleshooting

| Message | What to do |
| --- | --- |
| `Set KAIZEN_API_KEY first.` | Export your key in this terminal (section 2) |
| `Check access to live GPU pricing (403).` or `(404)` | Your key cannot use live GPU pricing. Check the key and that the feature is available on your account |
| `Pricing search failed: ...` | Kaizen answered with another error, or could not be reached. The text after the colon says which |

Keep your API key out of git: `.env` is already in [`.gitignore`](.gitignore).

## License

[MIT](LICENSE) © 2026 Kaizen AI Systems
