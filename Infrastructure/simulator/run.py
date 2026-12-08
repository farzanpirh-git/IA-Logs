"""Emit live, timestamped synthetic logs until Kubernetes stops the pod."""
import argparse
from datetime import UTC, datetime
import math
from time import sleep

from logsynth.core.generator import create_generator


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template")
    parser.add_argument("--interval-seconds", type=float, default=10)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    if not math.isfinite(args.interval_seconds) or args.interval_seconds <= 0:
        parser.error("--interval-seconds must be finite and positive")
    generator = create_generator(args.template, format_override="plain", seed=args.seed)
    timestamp = generator.field_generators["ts"]
    while True:
        timestamp.current = datetime.now(UTC)
        print(generator.generate(), flush=True)
        sleep(args.interval_seconds)


if __name__ == "__main__":
    main()
