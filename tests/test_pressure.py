"""Verify push and concurrent pull delivery from receipt to server acknowledgment."""
import argparse
import json
import unittest
from pathlib import Path

from bench.run import check_outputs
from support import VERIFY, execute, server


def trial(binary, count, ack):
    with server(js=True) as env:
        result = execute(env, "push-pressure", binary=binary, timeout=120,
                         BLOOD_PUSH_MESSAGES=str(count), BLOOD_PUSH_ACK=ack)
    sample = json.loads(result.stdout)
    if any(sample[key] != count for key in ("stored", "delivered", "ack_floor")):
        raise AssertionError(f"incomplete delivery in {sample}")
    if sample["pending"] or sample["dropped"]:
        raise AssertionError(f"pending or dropped messages in {sample}")
    return dict(ack=ack, **sample)


def pull_trial(binary, count, ack):
    with server(js=True) as env:
        result = execute(env, "pull-pressure", binary=binary, timeout=120,
                         BLOOD_PULL_MESSAGES=str(count), BLOOD_PULL_ACK=ack)
    sample = json.loads(result.stdout)
    retries = (count + 256) // 257
    if (sample["stored"] != count or sample["stream_floor"] != count or
            sample["redelivered"] != retries or sample["delivered"] != count + retries or
            sample["ack_floor"] != count + retries):
        raise AssertionError(f"incomplete pull delivery in {sample}")
    if sample["pending"] or sample["dropped"] or not 0 < sample["peak_pending_memory"] <= 1 << 20:
        raise AssertionError(f"unexpected pull pressure in {sample}")
    return dict(ack=ack, **sample)


class PullPressure(unittest.TestCase):
    def test_workers_compete_and_redeliver_one_item_per_257(self):
        for count in (1, 257, 4097):
            for ack in ("single", "grouped"):
                with self.subTest(count=count, ack=ack):
                    pull_trial(VERIFY, count, ack)


class PushPressure(unittest.TestCase):
    def test_push_receipts_and_delivery_order(self):
        for ack in ("immediate", "buffered"):
            with self.subTest(ack=ack):
                trial(VERIFY, 2048, ack)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=VERIFY)
    parser.add_argument("--count", type=int, default=1_000_000)
    parser.add_argument("--pull", action="store_true", help="exercise four competing shared pull workers")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    check_outputs(parser, args.output)
    if not 1 <= args.count <= 1_000_000 or args.runs < 1:
        parser.error("require 1 to 1,000,000 messages and at least one run")
    samples = []
    measure = pull_trial if args.pull else trial
    modes = ("single", "grouped") if args.pull else ("immediate", "buffered")
    for run in range(args.runs):
        for ack in (modes if run % 2 == 0 else reversed(modes)):
            sample = measure(args.binary, args.count, ack)
            samples.append(dict(run=run + 1, **sample))
            detail = ""
            if args.pull:
                detail = f"retried {sample['redelivered']:,}  peak pending {sample['peak_pending_memory']:,} B  "
            print(f"{ack:9s}  stored {sample['stored']:,}  delivered {sample['delivered']:,}  "
                  f"confirmed {sample['ack_floor']:,}  dropped {sample['dropped']:,}  {detail}"
                  f"publish {sample['publish_ns']/1e9:.3f}s  "
                  f"consume {sample['consume_ns']/1e9:.3f}s  "
                  f"confirm {sample['confirm_ns']/1e9:.3f}s", flush=True)
    if args.output:
        args.output.write_text(json.dumps(samples, indent=2) + "\n")


if __name__ == "__main__":
    main()
