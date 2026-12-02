import json, sqlite3
from dataclasses import asdict
from pathlib import Path

class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute('''CREATE TABLE IF NOT EXISTS proposals (
            fingerprint TEXT PRIMARY KEY, action TEXT NOT NULL, classification TEXT NOT NULL,
            confidence REAL NOT NULL, community_name TEXT, account_id TEXT, account_name TEXT,
            target_parent_id TEXT, rationale TEXT, evidence_json TEXT, payload_json TEXT,
            decision TEXT NOT NULL DEFAULT 'pending', decision_at TEXT, result_json TEXT)''')
        self.db.commit()

    def upsert_proposals(self, proposals):
        for p in proposals:
            d = asdict(p)
            self.db.execute('''INSERT OR IGNORE INTO proposals
            (fingerprint,action,classification,confidence,community_name,account_id,account_name,target_parent_id,rationale,evidence_json,payload_json)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
            (d["fingerprint"],d["action"],d["classification"],d["confidence"],d["community_name"],d["account_id"],d["account_name"],d["target_parent_id"],d["rationale"],json.dumps(d["evidence"] or {}),json.dumps(d["payload"] or {})))
        self.db.commit()

    def rows(self, decision=None):
        q = "SELECT * FROM proposals"
        args = ()
        if decision:
            q += " WHERE decision=?"; args=(decision,)
        q += " ORDER BY CASE decision WHEN 'pending' THEN 0 ELSE 1 END, confidence DESC"
        return [dict(x) for x in self.db.execute(q,args).fetchall()]

    def decide(self, fp, decision, result=None):
        self.db.execute("UPDATE proposals SET decision=?, decision_at=datetime('now'), result_json=? WHERE fingerprint=? AND decision='pending'",
                        (decision,json.dumps(result or {}),fp))
        self.db.commit()
