# Copyright (c) 2026 Verge
# See the file "LICENCE" for copyright and warranty information.

'''Verge-only discovery of confirmed StealthPQ v1 records (never wallet keys).'''

from aiorpcx import run_in_thread

from electrumx.lib.hash import HASHX_LEN, hash_to_hex_str, sha256
from electrumx.server.block_processor import BlockProcessor, ChainError
from electrumx.server.db_util import pack_block_height, unpack_block_height


# History-only labels. Never add these as spendable outputs. A seek to the
# first transaction number of a block skips all earlier announcements.
LABELS = {kind: sha256(b'Verge/StealthPQ/index/v1/' + kind.encode())[:HASHX_LEN]
          for kind in ('SPR', 'SPQ')}
CHECKPOINT = b'verge-stealthpq-v1'
PAGE_SIZE = 64
MAX_BLOCKS = 4096


def frame_kind(script):
    # Match Core's script/stealthpq.h, including canonical 520-byte pushes.
    if len(script) == 4186 and script.startswith(b'\x6a\x04SPR\x01'):
        kind, chunks, tail = 'SPR', 7, b'\x4d\x04\x02'
    elif len(script) == 1101 and script.startswith(b'\x6a\x04SPQ\x01'):
        kind, chunks, tail = 'SPQ', 2, b'\x30'
    else:
        return None
    offset = 6
    for _ in range(chunks):
        if not script.startswith(b'\x4d\x08\x02', offset):
            return None
        offset += 523
    return kind if script.startswith(tail, offset) else None


def labels(tx):
    kinds = {frame_kind(out.pk_script) for out in tx.outputs if out.value == 0}
    if 'SPR' in kinds:
        yield LABELS['SPR']
    if 'SPQ' in kinds and any(
            out.value > 0 and len(out.pk_script) == 35
            and out.pk_script.startswith(b'\x53\x20') and out.pk_script[-1] == 0xb3
            and any(out.pk_script[2:34]) for out in tx.outputs):
        yield LABELS['SPQ']


def read_page(db, kind, first, stop):
    rows = []
    for number in db.history.get_txnums(LABELS[kind], PAGE_SIZE + 1, start=first):
        if number >= stop:
            break
        if len(rows) == PAGE_SIZE:
            return rows, number
        txid, height = db.fs_txid_rev(number)
        if not txid or len(txid) != 32:
            raise db.DBError('missing indexed transaction')
        rows.append({'tx_hash': hash_to_hex_str(txid), 'height': height})
    return rows, None


class VergeBlockProcessor(BlockProcessor):
    stealth_ready = False

    def _index(self, txs, height):
        first = self.db.tx_counts[height - 1]
        by_tx = [list(labels(tx)) for tx in txs]
        self.db.history.add_unflushed(by_tx, first)

    def advance_txs_process_outputs(self, txs, *, height):
        super().advance_txs_process_outputs(txs, height=height)
        if height >= self.coin.STEALTHPQ_HEIGHT:
            self._index(txs, height)
            self.touched_hashxs.update(LABELS.values())

    def backup_txs(self, txs, is_unspendable):
        super().backup_txs(txs, is_unspendable)
        # History.backup removes all entries >= the rolled-back tx count.
        if self.height >= self.coin.STEALTHPQ_HEIGHT:
            self.touched_hashxs.update(LABELS.values())

    def _checkpoint(self, height, block_hash):
        self.db.history.db.put(CHECKPOINT, pack_block_height(height) + block_hash)

    async def flush(self, flush_utxos):
        await super().flush(flush_utxos)
        if self.stealth_ready and flush_utxos and self.db.db_height >= self.coin.STEALTHPQ_HEIGHT:
            await run_in_thread(self._checkpoint, self.db.db_height, self.db.db_tip)

    def _backfill_batch(self, first, hashes, blocks):
        if len(blocks) != len(hashes):
            raise ChainError('incomplete Verge StealthPQ backfill batch')
        for height, expected, raw in zip(range(first, first + len(hashes)), hashes, blocks):
            block = self.coin.block(raw, height)
            txs = block.transactions
            if (self.coin.header_hash_rev(block.header) != expected or
                    [tx.txid_rev for tx in txs] != list(self.db.fs_txids_rev_at_blockheight(height))):
                raise ChainError('Verge StealthPQ backfill does not match indexed block')
            self._index(txs, height)
        # Replaying a batch is idempotent: keys include the chain transaction
        # number. Persist progress only after all its history entries are durable.
        self.db.history.flush()
        self._checkpoint(first + len(hashes) - 1, hashes[-1])

    async def _first_open_dbs(self):
        await super()._first_open_dbs()
        first = self.coin.STEALTHPQ_HEIGHT
        mark = await run_in_thread(self.db.history.db.get, CHECKPOINT)
        if mark and len(mark) == 36:
            height = unpack_block_height(mark[:4])
            if first <= height <= self.height and self.db.get_blockheight_from_blockhash(
                    hash_to_hex_str(mark[4:])) == height:
                first = height + 1
        self.stealth_ready = first > self.height
        self._backfill_start = first
        self._old_tip = self.height

    async def _first_caught_up(self):
        await super()._first_caught_up()
        if self.stealth_ready:
            return
        first = self._backfill_start
        last = min(self.height, self._old_tip)
        self.logger.info(f'Backfilling Verge StealthPQ from {first} to {last}')
        while first <= last:
            count = min(8, last - first + 1)
            hashes = await self.db.fs_block_hashes_rev(first, count)
            blocks = await self.daemon.raw_blocks([hash_to_hex_str(h) for h in hashes])
            await run_in_thread(self._backfill_batch, first, hashes, blocks)
            first += count
        self.stealth_ready = True
