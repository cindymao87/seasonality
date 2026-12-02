import hashlib, json, re
from rapidfuzz import fuzz
from models import Proposal

def norm(s):
    s = (s or "").lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()

def aid(a):
    return str(a.get("id") or a.get("account_id") or "")

def account_name(a):
    return str(a.get("name") or a.get("account_name") or "")

def _fp(action, community, account_id="", payload=None):
    raw = json.dumps([action, norm(community.name), account_id, payload or {}], sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]

def _score(c, a):
    nm = fuzz.token_set_ratio(norm(c.name), norm(account_name(a)))
    addr = fuzz.token_set_ratio(norm(c.address), norm(str(a.get("address") or ""))) if c.address else 0
    zip_match = bool(c.zip and c.zip in str(a.get("address") or ""))
    city_match = bool(c.city and norm(c.city) in norm(str(a.get("address") or "")))
    score = max(nm * .72 + addr * .28, nm * .85 + (15 if zip_match else 0) + (5 if city_match else 0))
    if norm(c.name) == norm(account_name(a)):
        score = max(score, 99)
    if zip_match:
        score = max(score, 96)
    return min(score, 100), {"name_similarity": round(nm,1), "address_similarity": round(addr,1), "zip_match": zip_match, "city_match": city_match}

def build_proposals(communities, accounts):
    by_id = {aid(a): a for a in accounts if aid(a)}
    bellhaven = [a for a in accounts if "bellhaven" in norm(account_name(a)) and not a.get("parent_id")]
    parent = next((a for a in bellhaven if any(x in norm(account_name(a)) for x in ["senior living", "holdings", "corporate"])), None)
    if parent is None:
        parent = next((a for a in bellhaven if not a.get("parent_id")), None)
    parent_id = aid(parent) if parent else ""
    proposals, matched_ids = [], set()
    for c in communities:
        ranked = sorted(((_score(c,a)[0], a) for a in accounts if aid(a)), key=lambda x:x[0], reverse=True)
        best_score, best = ranked[0] if ranked else (0, {})
        second_score = ranked[1][0] if len(ranked)>1 else 0
        evidence = {"website": c.to_dict(), "crm_candidate": best, "score_details": _score(c,best)[1] if best else {}, "second_best_score": second_score}
        if best and best_score >= 88 and best_score-second_score >= 5:
            matched_ids.add(aid(best))
            current_parent = str(best.get("parent_id") or "")
            name_wrong = norm(account_name(best)) != norm(c.name)
            parent_wrong = bool(parent_id and current_parent != parent_id)
            if name_wrong or parent_wrong:
                action = "reparent_account" if parent_wrong else "update_account"
                payload = {"name": c.name}
                if parent_wrong:
                    payload["parent_id"] = parent_id
                rationale = "Strong name/address match; " + ("CRM name differs from website." if name_wrong else "") + (" CRM parent differs from Bellhaven parent." if parent_wrong else "")
                proposals.append(Proposal(_fp(action,c,aid(best),payload), action, "match_needs_fix", best_score/100, c.name, aid(best), account_name(best), parent_id, rationale, evidence, payload))
            else:
                proposals.append(Proposal(_fp("matched",c,aid(best)), "no_change", "confident_match", best_score/100, c.name, aid(best), account_name(best), parent_id, "Name and ownership appear aligned; no CRM write recommended.", evidence, {}))
        elif best and best_score >= 70:
            proposals.append(Proposal(_fp("needs_review",c,aid(best)), "no_change", "ambiguous_match", best_score/100, c.name, aid(best), account_name(best), parent_id, "Potential match, but name/address evidence is not decisive. Review manually; no write is proposed.", evidence, {}))
        else:
            payload = {"name": c.name, "address": c.address or ", ".join(x for x in [c.city,c.state,c.zip] if x), "parent_id": parent_id, "status": "Active", "note": f"Created from Bellhaven website directory; care offerings: {c.care_offerings}"}
            proposals.append(Proposal(_fp("create_account",c,"",payload), "create_account", "missing_crm_account", .90 if parent_id else .65, c.name, "", "", parent_id, "No sufficiently similar CRM account found; create under the Bellhaven parent after verifying parent ID.", evidence, payload))
    if parent_id:
        website_names = {norm(c.name) for c in communities}
        for a in accounts:
            if aid(a) not in matched_ids and str(a.get("parent_id") or "") == parent_id and norm(account_name(a)) not in website_names and str(a.get("status","Active")).lower() != "inactive":
                evidence = {"crm_account": a, "website_directory_count": len(communities)}
                payload = {"status":"Inactive", "note": (str(a.get("note") or "") + "\nNot present in current Bellhaven public community directory as of latest audit; marked inactive for human review.").strip()}
                fp = hashlib.sha256(json.dumps(["mark_inactive",aid(a),payload],sort_keys=True).encode()).hexdigest()[:24]
                proposals.append(Proposal(fp,"mark_inactive","crm_not_on_website",.82,"",aid(a),account_name(a),parent_id,"Direct Bellhaven child account is absent from the current public directory. Verify acquisition/closure before approving inactive status.",evidence,payload))
    return proposals
