# ElectrumX - python electrum server

```
Licence: MIT
Original Author: Neil Booth
Current Maintainers: The Electrum developers
Language: Python (>= 3.10)
```

[![Latest PyPI package](https://badge.fury.io/py/e_x.svg)](https://pypi.org/project/e-x/)
[![Build Status](https://github.com/spesmilo/electrumx/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/spesmilo/electrumx/actions/workflows/ci.yml)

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
bound memory spikes when block sizes grow. These changes do not add an index
or change the transaction/script-hash database format. However, installations
upgrading from the old static-80-byte-header Verge implementation must rebuild
their ElectrumX database once for variable-length header storage; back up the
database first. A database already built with this branch's variable-header
support does not need a fresh rebuild for this update. Unmodified mobile
clients that assume all headers are 80 bytes still need a client upgrade.

### Releases

Running from the latest git tag is always a safe bet, for which there are also releases on PyPI:
```
$ pip install e-x
```
