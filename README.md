# ElectrumX - python electrum server

```
Licence: MIT
Original Author: Neil Booth
Current Maintainers: The Electrum developers
Language: Python (>= 3.10)
```

[![Latest PyPI package](https://badge.fury.io/py/e_x.svg)](https://pypi.org/project/e-x/)
[![Build Status](https://github.com/spesmilo/electrumx/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/spesmilo/electrumx/actions/workflows/ci.yml)

There is also a Rust implementation found here: https://github.com/vergecurrency/verge-mempool/tree/main/electrs

This project is a fork of [kyuupichan/electrumx](https://github.com/kyuupichan/electrumx).
The original author dropped support for Bitcoin, which we intend to keep.

ElectrumX allows users to run their own Electrum server. It connects to your
full node and indexes the blockchain, allowing efficient querying of the history of
arbitrary addresses. The server can be exposed publicly, and joined to the public network
of servers via peer discovery. As of May 2020, a significant chunk of the public
Electrum server network runs ElectrumX.

### Documentation

See [readthedocs](https://electrumx-spesmilo.readthedocs.io).

### Verge PoS and Post-Quantum Support

Install from this checkout with `pip install ".[scrypt,rocksdb]"` (or select
the `leveldb` extra instead of `rocksdb`). The `scrypt` extra is needed for
historical Verge block IDs, including on the PQ/PoS chain.

Set `COIN=Verge` and select `NET=mainnet`, `NET=testnet`, or `NET=regtest`.
Connect to an unpruned Verge Core daemon with `txindex=1`, using a separate
ElectrumX database for each network. Mainnet's configured PoS transition is
height 9,780,000; public testnet transitions at height 5,000. The server parses
the header marker together with zero `nBits`, matching Core's wire-format
discriminator rather than using that height to validate consensus. Legacy PoW
headers keep their 80-byte encoding and Scrypt block IDs, including headers
that set the PoS marker bit with nonzero `nBits`. PQPoS headers are 112 bytes
and use double SHA-256 block IDs.
Installing this server does not enable PQ consensus on the daemon.

Both legacy Base58 addresses and native PQ Bech32m addresses are supported.
Current PQ prefixes are `vergeqx1` (mainnet), `vergeqxtest1` (testnet), and
`vergeqxreg1` (regtest). PQ single-key and multisig destinations are distinct
script types; neither is SegWit. Previously issued PQ prefixes are accepted
only on their original networks, matching Core.

Mobile clients can use the existing `blockchain.scripthash.*` APIs for legacy
and PQ balances, history, notifications, and UTXOs. The Electrum script hash is
`SHA256(scriptPubKey)`, displayed in reversed byte order. Clients must derive
the correct locking script, implement PQ key management/signing and backups,
and understand 112-byte PoS headers and timestamped replay-protected
transactions. Updating ElectrumX alone does not add those wallet features.
Broadcasts remain subject to the daemon's activation and transaction rules.
`server.features.verge` advertises the public `getpqinfo` protocol contract
when supported by the backing Core daemon. The server shares a 30-second
cache across clients, caps each refresh at five seconds, and returns
`available=false` for unavailable, unsupported or incompatible responses.
Only the static network/protocol objects are forwarded, not wallet data,
peer information or potentially stale tip observations. Clients must pin
network/genesis and supported signing rules; this is not an algorithm or
key-derivation negotiation mechanism. Legacy queries remain available when
the optional capability RPC is absent.
PQ destinations can receive funds during the daemon's pre-PoS preparation
phase while blocks are still PoW; there is no separate ElectrumX activation
switch. Both single-key PQ and PQ multisig scripts are indexed before and
after the transition. A recovery phrase can support PQ keys only if the mobile
wallet implements a deterministic PQ derivation and recovery scheme; do not
send recovery phrases or private keys to ElectrumX.

Header subscriptions and single-header responses retain each block's actual
format. Protocol 1.6+ header batches return individual headers, including
batches crossing the PoW/PQPoS boundary. Older protocol versions retain the
concatenated-hex response; clients must split it using the same marker and
`nBits` discriminator, not a fixed 80-byte stride.

Bond and unbond outputs remain indexed under their complete locking scripts,
not the ordinary withdrawal address's script hash. Bond-aware clients must
track those scripts and enforce the confirmed unbonding delay when displaying
spendable balances. PoS votes, evidence, and off-chain SMSG message bodies are
not ordinary wallet transactions and are not indexed as payments.

The Verge response limit accommodates hex-encoded transactions up to the
8 MB block limit. PoS-era block fetches are limited to eight per RPC batch to
bound memory spikes when block sizes grow. Installations
upgrading from the old static-80-byte-header Verge implementation must rebuild
their ElectrumX database once for variable-length header storage; back up the
database first. A database already built with this branch's variable-header
support does not need a fresh rebuild for this update. Unmodified mobile
clients that assume all headers are 80 bytes still need a client upgrade.

#### StealthPQ discovery (Verge only)

The Verge block processor indexes **confirmed** public records for
[Verge Core StealthPQ](https://github.com/vergecurrency/verge/blob/master/doc/pq-stealth-addresses.md).
It uses the existing history store without creating spendable outputs or
changing ordinary balances. Other coins do not enable this processor or RPC.

**Operator upgrade.** Use the unpruned, transaction-indexed daemon described
above. No wallet RPC, extra database, or feature flag is required. A new
sync indexes records as it goes. On an existing variable-header database,
allow time before clients can connect: the first startup reads historical
blocks from the daemon starting at height **9,759,120 on mainnet** or **1 on
testnet and default regtest**. It verifies block and transaction IDs against
the local database and checkpoints completed batches. An interrupted scan
can resume from a matching checkpoint. Keep the upgraded processor enabled
with this database so reorgs also roll back the discovery index.

**Client discovery.** In the `server.features` result, check
`verge.stealthpq` for `version: 1`, `from_height`, `through_height` (a snapshot),
`max_blocks: 4096` and `page_size: 64`. Missing support or an RPC error is
**not** an empty scan. Request `blockchain.verge.stealthpq.get` with positional
parameters `[kind, start, end, cursor]`. Heights are inclusive; use at most
4,096 synced, eligible blocks per request. Start with cursor 0.

| Kind | Indexed transaction | Wallet use |
| --- | --- | --- |
| `SPR` | Zero-value v1 registration record | A sender looks up the single height encoded in the receiving code. |
| `SPQ` | Zero-value v1 announcement plus a positive native single-key PQ output | A receiver scans ranges for possible payments. |

Example testnet requests after syncing through height 250:

```json
{"jsonrpc":"2.0","id":1,"method":"blockchain.verge.stealthpq.get","params":["SPR",125,125,0]}
```

```json
{"jsonrpc":"2.0","id":2,"method":"blockchain.verge.stealthpq.get","params":["SPQ",125,250,0]}
```

The result echoes `kind`, `start`, and `end`, with the end block's `block_hash`,
up to 64 `transactions` (each with `tx_hash` and `height`), and `next`.
Repeat the **same range** with the returned cursor until `next` is null.
Restart the range if its block hash changes. Recheck saved anchors on
reconnect and rewind affected ranges after a reorg.

Fetch candidates with `blockchain.transaction.get`, check inclusion with
`blockchain.transaction.get_merkle` against trusted headers, and match
records locally. Never send receiving codes, read keys, scan secrets, or
seed phrases to the server. The server can observe requested heights and
transaction IDs. This index does not prove ownership or completeness, create
payments, or replace wallet backups. Broadcast signed transactions through
the existing `blockchain.transaction.broadcast` RPC under Core's relay rules.

### Releases

Running from the latest git tag is always a safe bet, for which there are also releases on PyPI:
```
$ pip install e-x
```
