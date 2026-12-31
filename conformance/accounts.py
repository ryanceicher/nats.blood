# Copyright 2012-2026 The NATS Authors. Apache-2.0. Adapted for local fixtures.
"""Account configurations from the corresponding Go import and permissions tests."""

ACCOUNT_CASES = {
    "js-import": """
accounts: {
  JS: {
    jetstream: enabled
    users: [ {user: dlc, password: foo} ]
    exports [ { service: "$JS.API.>" },  { service: "foo" }]
  },
  U: {
    users: [ {user: rip, password: bar} ]
    imports [
      { service: { subject: "$JS.API.>", account: JS } , to: "dlc.>" }
      { service: { subject: "foo", account: JS } }
    ]
  },
}
no_auth_user: rip
""",
    "js-direct": """
accounts: {
  JS: {
    jetstream: enabled
    users: [ {user: dlc, password: foo} ]
    exports [
      { service: "$JS.API.INFO" }
      { service: "ORDERS" }
      { service: "$JS.API.CONSUMER.INFO.ORDERS.d1", response: stream }
      { service: "$JS.API.CONSUMER.MSG.NEXT.ORDERS.d1", response: stream }
      { stream: "p.d" }
      { stream: "p.d3" }
      { service: "$JS.ACK.ORDERS.*.>" }
      { service: "$JS.ACK.*.*.ORDERS.*.>" }

      { service: "$JS.API.CONSUMER.INFO.ORDERS.d4", response: stream }
      { stream: "p.d4" }
    ]
  },
  U: {
    users: [ { user: rip, password: bar } ]
    imports [
      { service: { subject: "$JS.API.INFO", account: JS } }
      { service: { subject: "ORDERS", account: JS } , to: "orders" }
      { service: { subject: "$JS.API.CONSUMER.INFO.ORDERS.d4", account: JS } }
      { service: { subject: "$JS.API.CONSUMER.MSG.NEXT.ORDERS.d1", account: JS } }
      { stream:  { subject: "p.d", account: JS } }
      { stream:  { subject: "p.d3", account: JS } }
      { stream:  { subject: "p.d4", account: JS } }
      { service: { subject: "$JS.ACK.ORDERS.*.>", account: JS } }
      { service: { subject: "$JS.ACK.*.*.ORDERS.*.>", account: JS } }
    ]
  },
  V: {
    users: [ {
      user: v,
      password: quux,
      permissions: { publish: {deny: ["$JS.API.CONSUMER.INFO.ORDERS.d1"]} }
    } ]
    imports [
      { service: { subject: "$JS.API.INFO", account: JS } }
      { service: { subject: "ORDERS", account: JS } , to: "orders" }
      { service: { subject: "$JS.API.CONSUMER.INFO.ORDERS.d1", account: JS } }
      { service: { subject: "$JS.API.CONSUMER.INFO.ORDERS.d4", account: JS } }
      { service: { subject: "$JS.API.CONSUMER.MSG.NEXT.ORDERS.d1", account: JS } }
      { stream:  { subject: "p.d", account: JS } }
      { stream:  { subject: "p.d3", account: JS } }
      { stream:  { subject: "p.d4", account: JS } }
      { service: { subject: "$JS.ACK.ORDERS.*.>", account: JS } }
      { service: { subject: "$JS.ACK.*.*.ORDERS.*.>", account: JS } }
    ]
  },
}
no_auth_user: rip
""",
    "js-external": """
accounts {
  JS {
    jetstream: enabled
    users = [ { user: "rip", pass: "pass" } ]
    exports [
      { service: "$JS.API.CONSUMER.>" } # To create internal consumers to mirror/source.
      { stream: "RI.DELIVER.SYNC.>" }   # For the mirror/source consumers sending to IA via delivery subject.
    ]
  }
  IA {
    jetstream: enabled
    users = [ { user: "dlc", pass: "pass" } ]
    imports [
      { service: { account: JS, subject: "$JS.API.CONSUMER.>"}, to: "RI.JS.API.CONSUMER.>" }
      { stream: { account: JS, subject: "RI.DELIVER.SYNC.>"} }
    ]
  }
  $SYS { users = [ { user: "admin", pass: "test-password" } ] }
}
no_auth_user: rip
system_account: "$SYS"
""",
    "js-stall": """
accounts: {
  JS: {jetstream: enabled, users: [{user: pc, password: foo}]}
}
no_auth_user: pc
""",
    "js-no-delete": """
accounts: {
  JS: {   # User should not be able to delete consumer.
    jetstream: enabled
    users: [ {user: guest, password: "", permissions: {
      publish: { deny: "$JS.API.CONSUMER.DELETE.>" }
    }}]
  }
}
no_auth_user: guest
""",
}
