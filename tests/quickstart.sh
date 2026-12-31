#!/usr/bin/env bash
# Run through make cli-demo with a fresh local JetStream store.
set -euo pipefail
[[ ${NATS_ADDR:-} == 127.0.0.1:* ]] || exit 2

./nats info
./nats demo
./nats js stream create ORDERS 'orders.>'
./nats js consumer create ORDERS worker
./nats js pub orders.created '{"id":42}' 'Nats-Msg-Id:order-42'
NATS_JSON=1 ./nats js fetch ORDERS worker 1 --ack

./nats kv create STATUS 5
./nats kv put STATUS order.42 paid
NATS_RAW=1 ./nats kv get STATUS order.42
printf '\n'

./nats obj create RECEIPTS
printf 'order 42' | ./nats obj put RECEIPTS 42.txt -
./nats obj get RECEIPTS 42.txt -
