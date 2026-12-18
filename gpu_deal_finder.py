"""Find training-ready cloud GPU offers under an hourly budget.

Defaults: H100 or A100, USD 4.00/hour or less, top 5. Change them with the
GPU_TYPES, MAX_HOURLY_RATE and LIMIT environment variables.
"""

import os

from kaizen import EnzanPricingSearchRequest, KaizenClient, KaizenError


def settings() -> tuple[list[str], float, int]:
    # A blank or missing variable means "use the default".
    names = os.getenv("GPU_TYPES") or "H100,A100"
    gpu_types = [name.strip() for name in names.split(",") if name.strip()]
    try:
        max_hourly_rate = float(os.getenv("MAX_HOURLY_RATE") or "4.0")
        limit = int(os.getenv("LIMIT") or "5")
    except ValueError:
        raise SystemExit("MAX_HOURLY_RATE must be a number and LIMIT a whole number.") from None
    if not gpu_types or not 0 < max_hourly_rate < float("inf") or not 1 <= limit <= 100:
        raise SystemExit("Use a GPU type, a MAX_HOURLY_RATE above 0 and a LIMIT from 1 to 100.")
    return gpu_types, max_hourly_rate, limit


def main() -> None:
    if not os.getenv("KAIZEN_API_KEY"):
        raise SystemExit("Set KAIZEN_API_KEY first.")
    gpu_types, max_hourly_rate, limit = settings()

    # Rates apply to a whole instance, which may contain several GPUs.
    search = EnzanPricingSearchRequest(
        gpu_types=gpu_types,
        training_ready=True,
        ranking_mode="best_training_fit",
        max_hourly_rate=max_hourly_rate,
        limit=limit,
    )
    with KaizenClient() as client:
        if base_url := os.getenv("KAIZEN_API_BASE_URL"):
            client.set_base_url(base_url)
        report = client.enzan.search_pricing(search)

    if not report.results:
        print("No matching offers. Try raising the hourly limit.")
        return

    # Keep the server's ranking. A fast interconnect can matter more than price.
    for rank, offer in enumerate(report.results, start=1):
        print(f"{rank}. {offer.provider} — {offer.gpu_type}")
        print(f"   USD {offer.hourly_rate_usd:.2f}/hour per instance")
        print(f"   Interconnect: {offer.interconnect_class}")
        print(f"   Freshness: {offer.freshness} (fetched {offer.fetched_at})")
        for reason in offer.reasons:
            print(f"   - {reason}")


if __name__ == "__main__":
    try:
        main()
    except KaizenError as error:
        if error.status in (403, 404):
            raise SystemExit(f"Check access to live GPU pricing ({error.status}).") from None
        raise SystemExit(f"Pricing search failed: {error}") from None
