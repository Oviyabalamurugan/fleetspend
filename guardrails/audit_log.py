"""Simple hash-chained audit log (in-memory for prototype).
Each entry stores: timestamp, event_type, payload, prev_hash, hash
"""
import hashlib
import json
from datetime import datetime
from typing import List, Dict, Any, Optional


class AuditLog:
    def __init__(self):
        self.chain: List[Dict[str, Any]] = []

    def _hash_entry(self, entry: Dict[str, Any]) -> str:
        # deterministic serialization
        s = json.dumps(entry, sort_keys=True, default=str)
        return hashlib.sha256(s.encode('utf-8')).hexdigest()

    def append(self, event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        prev_hash = self.chain[-1]['hash'] if self.chain else None
        entry = {
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'event_type': event_type,
            'payload': payload,
            'prev_hash': prev_hash,
        }
        entry['hash'] = self._hash_entry(entry)
        self.chain.append(entry)
        return entry

    def verify(self) -> bool:
        prev = None
        for e in self.chain:
            # copy without hash to recompute
            hv = e.get('hash')
            entry_copy = {k: v for k, v in e.items() if k != 'hash'}
            if self._hash_entry(entry_copy) != hv:
                return False
            if e.get('prev_hash') != prev:
                return False
            prev = hv
        return True

    def to_list(self) -> List[Dict[str, Any]]:
        return list(self.chain)
