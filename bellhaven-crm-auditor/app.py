import json, os
import streamlit as st
from dotenv import load_dotenv
from store import Store
from crm_client import CRMClient

load_dotenv()
st.set_page_config(page_title="Bellhaven CRM Review", layout="wide")
st.title("Bellhaven ownership review")
st.caption("Nothing is written to the CRM until you approve an individual proposal.")
db = Store(os.getenv("DATABASE_PATH","review_queue.sqlite3"))
rows = db.rows()
pending = [r for r in rows if r["decision"]=="pending"]
a,b,c = st.columns(3)
a.metric("Pending review",len(pending))
b.metric("Approved / applied",sum(r["decision"]=="approved" for r in rows))
c.metric("Rejected",sum(r["decision"]=="rejected" for r in rows))
if not rows:
    st.warning("No proposals yet. Run `python pipeline.py` first.")
    st.stop()
flt = st.selectbox("Queue",["Pending","All","Approved","Rejected"])
shown = pending if flt=="Pending" else rows if flt=="All" else [r for r in rows if r["decision"]==flt.lower()]
for r in shown:
    with st.expander(f'{r["classification"]} · {r["community_name"] or r["account_name"]} · {r["confidence"]:.0%} · {r["decision"]}', expanded=(r["decision"]=="pending")):
        left,right = st.columns(2)
        evidence = json.loads(r["evidence_json"] or "{}")
        payload = json.loads(r["payload_json"] or "{}")
        with left:
            st.markdown("**Why this was proposed**")
            st.write(r["rationale"])
            st.json(evidence)
        with right:
            st.markdown("**Proposed CRM operation**")
            st.write(r["action"])
            st.json(payload)
            if r["action"]=="reparent_account":
                acct = evidence.get("crm_candidate",{})
                rev = float(acct.get("lifetime_revenue") or 0)
                ar = float(acct.get("outstanding_ar") or 0)
                st.info(f"Billing guardrail: lifetime_revenue={rev:g}; outstanding_ar={ar:g}. Both must be > 0 to trigger CHOW preservation.")
        if r["decision"]=="pending":
            x,y = st.columns(2)
            with x:
                if st.button("Approve and apply",key="approve_"+r["fingerprint"],type="primary"):
                    token=os.getenv("CRM_API_TOKEN")
                    if not token:
                        st.error("CRM_API_TOKEN is missing from .env.")
                    else:
                        client=CRMClient(os.getenv("CRM_API_BASE","https://analyst-assessment-production.up.railway.app/api/v1"),token)
                        action=r["action"]; account_id=r["account_id"]; result={}
                        try:
                            if action=="no_change":
                                result={"message":"No CRM write required."}
                            elif action=="create_account":
                                if not r["target_parent_id"]:
                                    raise RuntimeError("Bellhaven parent account could not be resolved. Do not create an unparented facility; inspect the CRM parent account and correct the matcher first.")
                                marker=f"AUDIT_PROPOSAL:{r['fingerprint']}"
                                safe_payload={**payload,"note":(str(payload.get("note") or "") + "\n" + marker).strip()}
                                existing=next((a for a in client.list_accounts() if marker in str(a.get("note") or "")),None)
                                result=existing or client.create_account(safe_payload)
                            elif action in {"update_account","mark_inactive"}:
                                result=client.update_account(account_id,payload)
                            elif action=="reparent_account":
                                acct=client.get_account(account_id)
                                revenue=float(acct.get("lifetime_revenue") or 0)
                                ar=float(acct.get("outstanding_ar") or 0)
                                if revenue>0 and ar>0:
                                    marker=f"CHOW_SOURCE:{account_id}:PROPOSAL:{r['fingerprint']}"
                                    new_payload={k:v for k,v in payload.items() if k!="parent_id"}
                                    new_payload.update({"parent_id":r["target_parent_id"],"status":"Active","note":f"New Bellhaven account created under new ownership. {marker}"})
                                    existing=next((a for a in client.list_accounts() if marker in str(a.get("note") or "")),None)
                                    created=existing or client.create_account(new_payload)
                                    new_id=str(created.get("id") or created.get("account_id") or (created.get("account") or {}).get("id") or "")
                                    if not new_id: raise RuntimeError(f"Create response did not include new account ID: {created}")
                                    client.update_account(account_id,{"chow_current_account":new_id})
                                    result={"mode":"CHOW","new_account":created,"old_account_id":account_id,"chow_current_account":new_id}
                                else:
                                    result=client.update_account(account_id,payload)
                            else:
                                raise RuntimeError(f"Unsupported action: {action}")
                            db.decide(r["fingerprint"],"approved",result)
                            st.success("Approved and applied. Refresh the CRM browser to verify.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Write failed; proposal remains pending: {e}")
            with y:
                if st.button("Reject",key="reject_"+r["fingerprint"]):
                    db.decide(r["fingerprint"],"rejected",{"reason":"Rejected by reviewer"})
                    st.warning("Proposal rejected and recorded.")
                    st.rerun()
